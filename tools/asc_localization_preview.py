#!/usr/bin/env python3
"""Read-only ASC candidate export. Never modifies Apple, GitHub or production catalog."""
import argparse
import base64
import copy
import getpass
import json
import os
import re
import sys
import stat
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from publication_guidelines import warnings_for
from asc_diagnostics import diagnostic_stage
from language_profile import active_asc_languages, observed_locale_inventory

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "assets/appstore"
LANGUAGES = active_asc_languages()
PUBLIC_IDS = {"strazca-terminov":6779741336, "lexdrive":6794546464,
              "jurajcalc":6777232702, "penazenka-kariet":6779166726}

def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")

def scope_for(path, query):
    # Narrow GET-only media scopes; neither upload nor library-wide browsing is permitted.
    rid = r"[A-Za-z0-9-]{1,100}"
    if re.fullmatch(r"/v1/appStoreVersionLocalizations/"+rid+r"/placements",path):
        required = {"filter[placementType]":"APP_SCREENSHOT","sort":"placementGroupPosition",
                    "include":"image","fields[appAssetLibraryImages]":"state,imageAsset","limit":200}
        if query != required:
            raise ValueError("Unapproved placement query")
        items = [f"{k}={v}" for k,v in query.items() if k not in ("limit","sort")]
        return "GET "+path+"?"+"&".join(items)
    if (re.fullmatch(r"/v1/appStoreVersionLocalizations/"+rid+r"/appScreenshotSets",path)
            or re.fullmatch(r"/v1/appScreenshotSets/"+rid+r"/appScreenshots",path)):
        if query != {"limit":200}:
            raise ValueError("Unapproved screenshot query")
        return "GET "+path
    # App-info names are a distinct, narrowly scoped read of published app info.
    if re.fullmatch(r"/v1/apps/[0-9]+/appInfos", path):
        if int(path.split("/")[3]) not in PUBLIC_IDS.values() or query != {"limit":200}:
            raise ValueError("Unapproved app info query")
        return "GET "+path
    if re.fullmatch(r"/v1/appInfos/"+rid+r"/appInfoLocalizations", path):
        if query != {"limit":200}:
            raise ValueError("Unapproved app info localization query")
        return "GET "+path
    # Proven metadata reads; resource IDs cannot contain path separators.
    if not (re.fullmatch(r"/v1/apps/[0-9]+/appStoreVersions", path) or
            re.fullmatch(r"/v1/appStoreVersions/[A-Za-z0-9-]{1,100}/appStoreVersionLocalizations", path)):
        raise ValueError("Unapproved ASC path")
    allowed = {"filter[platform]", "filter[versionString]", "limit"}
    if set(query) - allowed:
        raise ValueError("Unapproved ASC query")
    if path.endswith("/appStoreVersions"):
        if query.get("filter[platform]") != "IOS" or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",query.get("filter[versionString]","")):
            raise ValueError("Unapproved version filter")
    elif set(query) - {"limit"}:
        raise ValueError("Unapproved localization query")
    items = [f"{k}={v}" for k,v in query.items() if k != "limit"]
    return "GET " + path + ("?" + "&".join(items) if items else "")

def raw_es256(der):
    if len(der) < 8 or der[0] != 0x30 or der[1] != len(der)-2:
        raise ValueError("Invalid ECDSA signature")
    pos = 2
    parts = []
    for _ in range(2):
        if pos+2 > len(der) or der[pos] != 2:
            raise ValueError("Invalid ECDSA integer")
        size = der[pos+1]
        pos += 2
        if not 1 <= size <= 33 or pos+size > len(der):
            raise ValueError("Invalid ECDSA length")
        part = der[pos:pos+size]
        if part[0] & 128 or (len(part)>1 and part[0]==0 and not part[1]&128):
            raise ValueError("Invalid ECDSA encoding")
        value = int.from_bytes(part,"big")
        if not 0 < value < 2**256:
            raise ValueError("Invalid ECDSA value")
        parts.append(value.to_bytes(32,"big"))
        pos += size
    if pos != len(der):
        raise ValueError("Invalid ECDSA trailing data")
    return b"".join(parts)

def scoped_signer(key, kid, issuer, *, scope_policy=scope_for):
    key = Path(key).expanduser().resolve(strict=True)
    if not key.is_file() or key.stat().st_uid != os.getuid() or stat.S_IMODE(key.stat().st_mode) != 0o600:
        raise ValueError("Private key must be owner-only (0600)")
    if stat.S_IMODE(key.parent.stat().st_mode) != 0o700 or key.is_relative_to(ROOT):
        raise ValueError("Private key must be outside repository in 0700 directory")
    if not re.fullmatch(r"[A-Z0-9]{10}",kid) or not re.fullmatch(r"[0-9a-fA-F-]{36}",issuer):
        raise ValueError("Invalid key identifiers")
    def sign(path, query):
        scope = scope_policy(path,query)
        now = int(time.time())
        header = {"alg":"ES256","kid":kid,"typ":"JWT"}
        payload = {"iss":issuer,"iat":now,"exp":now+300,"aud":"appstoreconnect-v1","scope":[scope]}
        msg = b".".join(b64(json.dumps(x,separators=(",",":")).encode()) for x in (header,payload))
        der = subprocess.run(["/usr/bin/openssl","dgst","-sha256","-sign",str(key)],
                             input=msg,capture_output=True,check=True,timeout=10).stdout
        return (msg+b"."+b64(raw_es256(der))).decode()
    return sign

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def get_json(host, path, query, token=None):
    if host not in ("api.appstoreconnect.apple.com", "itunes.apple.com") or not path.startswith("/"):
        raise ValueError("Unexpected endpoint")
    url = "https://" + host + path + "?" + urlencode(query)
    headers = {"Accept":"application/json"}
    if token:
        if host != "api.appstoreconnect.apple.com":
            raise ValueError("Credential destination mismatch")
        headers["Authorization"] = "Bearer " + (token(path, query) if callable(token) else token)
    req = Request(url, method="GET", headers=headers)
    with build_opener(NoRedirect()).open(req, timeout=30) as resp:
        u = urlsplit(resp.geturl())
        if u.scheme != "https" or u.hostname != host:
            raise ValueError("Unexpected endpoint")
        raw = resp.read(4*1024*1024+1)
        if len(raw) > 4*1024*1024:
            raise ValueError("Oversized response")
    return json.loads(raw)

def current_public(row, app_id, release):
    return (row.get("trackId") == app_id and row.get("version") == release["version"]
            and row.get("currentVersionReleaseDate") == release["date"])

def unique_public_row(data, app_id):
    """Require one exact app identity; never choose from ambiguous results."""
    rows = data.get("results", [])
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Public release and catalog differ; refresh first")
    matches = [r for r in rows if r.get("trackId") == app_id]
    if len(matches) != 1:
        raise ValueError("Public release and catalog differ; refresh first")
    return matches[0]

def read_public_sk(app_id, request=get_json):
    # Identical individual lookup for discovery and independent verification.
    return unique_public_row(request("itunes.apple.com", "/lookup",
                            {"id":app_id,"country":"sk","entity":"software"}), app_id)

def verify_public_sk(app_id, release, request=get_json, retry_delays=(), sleep=time.sleep):
    """Retry only a public snapshot mismatch; never use an unverified release."""
    for delay in (0, *retry_delays):
        if delay:
            sleep(delay)
        try:
            row = read_public_sk(app_id, request)
            if current_public(row, app_id, release):
                return
        except ValueError as exc:
            if str(exc) != "Public release and catalog differ; refresh first":
                raise
    raise ValueError("Public release and catalog differ; refresh first")

def published_version(rows, version, historical=False):
    matches = []
    for row in rows:
        a = row.get("attributes", {})
        state = a.get("appVersionState")
        ready = state == "READY_FOR_DISTRIBUTION" or (state is None and a.get("appStoreState") == "READY_FOR_SALE")
        if historical:
            # Historical caller must first verify the live current public release
            # and select only an older version from the existing public archive.
            # Apple may still report a replaced public record as distribution-ready.
            legacy = a.get("appStoreState")
            ready = (state == "REPLACED_WITH_NEW_VERSION"
                     or (state is None and legacy == "REPLACED_WITH_NEW_VERSION")
                     or (state == "READY_FOR_DISTRIBUTION" and legacy == "READY_FOR_SALE"))
        if (row.get("type") == "appStoreVersions" and a.get("platform") == "IOS"
                and a.get("versionString") == version):
            matches.append((row, ready))
    if len(matches) != 1 or not matches[0][1]:
        raise ValueError("No unique published iOS version")
    value = matches[0][0].get("id")
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,100}", value):
        raise ValueError("Invalid version resource")
    return value

def published_app_info(rows):
    """Select a single explicitly published app-info resource; never a draft."""
    ready = {"READY_FOR_DISTRIBUTION", "READY_FOR_SALE"}
    matches = []
    seen = set()
    for row in rows:
        rid = row.get("id")
        if (row.get("type") != "appInfos" or not isinstance(rid,str)
                or not re.fullmatch(r"[A-Za-z0-9-]{1,100}",rid) or rid in seen):
            raise ValueError("Invalid app info resource")
        seen.add(rid)
        attrs = row.get("attributes",{})
        state, legacy = attrs.get("state"), attrs.get("appStoreState")
        if ((state in ready and (legacy is None or legacy in ready))
                or (state is None and legacy in ready)):
            matches.append(rid)
    if len(matches) != 1:
        raise ValueError("No unique published app info")
    return matches[0]

def app_info_text(value):
    return (isinstance(value,str) and 1 <= len(value) <= 30
            and bool(value.strip()) and not any(ord(c)<32 or ord(c)==127 for c in value))

def select_app_info_localizations(rows, eligible):
    """Return only exact locale app names for verified version metadata."""
    reverse = {value:key for key,value in LANGUAGES.items()}
    seen = set()
    names = {}
    for row in rows:
        if row.get("type") != "appInfoLocalizations":
            raise ValueError("Unexpected app info localization resource")
        a = row.get("attributes",{})
        locale = a.get("locale")
        if not isinstance(locale,str) or not re.fullmatch(r"[A-Za-z0-9-]{2,24}",locale) or locale in seen:
            raise ValueError("Invalid or duplicate app info locale")
        seen.add(locale)
        lang = reverse.get(locale)
        if lang not in eligible:
            continue
        if not app_info_text(a.get("name")):
            continue
        record = {"name":a["name"]}
        if app_info_text(a.get("subtitle")):
            record["subtitle"] = a["subtitle"]
        names[lang] = record
    return names

def read_app_info(app_id, selected, token, request):
    info = request("api.appstoreconnect.apple.com",f"/v1/apps/{app_id}/appInfos",{"limit":200},token)
    rid = published_app_info(get_complete(info))
    rows = request("api.appstoreconnect.apple.com",f"/v1/appInfos/{rid}/appInfoLocalizations",{"limit":200},token)
    return select_app_info_localizations(get_complete(rows),selected)

def select_localizations(rows, release):
    selected = {}
    seen = set()
    reverse = {value:key for key,value in LANGUAGES.items()}
    for row in rows:
        if row.get("type") != "appStoreVersionLocalizations":
            raise ValueError("Unexpected localization resource")
        a = row.get("attributes", {})
        lang = reverse.get(a.get("locale"))
        if lang is None:
            continue
        if lang in seen:
            raise ValueError("Duplicate locale")
        seen.add(lang)
        notes, description = a.get("whatsNew"), a.get("description")
        if not isinstance(notes, str) or not notes.strip() or not isinstance(description,str) or not description.strip():
            continue
        if len(notes) > 4000 or len(description) > 4000:
            raise ValueError("Unexpected metadata size")
        selected[lang] = dict(source="app-store-connect", language=lang,
                              version=release["version"], date=release["date"],
                              notes=notes, description=description)
    return selected

def get_complete(doc):
    # A partial response is not a trusted complete locale inventory.
    if doc.get("links", {}).get("next"):
        raise ValueError("Pagination requires review")
    rows = doc.get("data")
    if not isinstance(rows, list):
        raise ValueError("Invalid Apple response")
    return rows

def preview(cache, token, request=get_json, include_history=False, include_app_info=False, public_retry_delays=(), sleep=time.sleep):
    out = copy.deepcopy(cache)
    with diagnostic_stage("catalog-inventory", None, None):
        if cache.get("schemaVersion") != 1 or set(cache["apps"]) != set(PUBLIC_IDS):
            raise ValueError("Unexpected catalog inventory")
    counts = {}
    for slug, app_id in PUBLIC_IDS.items():
        with diagnostic_stage("app-identity", slug, None):
            app = out["apps"][slug]
            if app.get("id") != app_id:
                raise ValueError("App ID mismatch")
            release = app["locales"].get("sk")
            if not release:
                raise ValueError("Missing Slovak public release")
        with diagnostic_stage("public-release", slug, None):
            verify_public_sk(app_id, release, request, public_retry_delays, sleep)
        with diagnostic_stage("version-list", slug, None):
            versions = request("api.appstoreconnect.apple.com", f"/v1/apps/{app_id}/appStoreVersions",
                               {"filter[platform]":"IOS","filter[versionString]":release["version"],
                                "limit":200}, token)
        with diagnostic_stage("version-selection", slug, None):
            vid = published_version(get_complete(versions), release["version"])
        with diagnostic_stage("localization-list", slug, None):
            locs = request("api.appstoreconnect.apple.com", f"/v1/appStoreVersions/{vid}/appStoreVersionLocalizations",
                           {"limit":200}, token)
            locale_rows = get_complete(locs)
        with diagnostic_stage("locale-inventory", slug, None):
            locale_inventory = observed_locale_inventory(locale_rows)
        with diagnostic_stage("locale-text", slug, None):
            selected = select_localizations(locale_rows, release)
        names = {}
        if include_app_info:
            with diagnostic_stage("app-info", slug, None):
                names = read_app_info(app_id, selected, token, request)
                for lang, fields in names.items():
                    selected[lang].update(fields)
        # A complete, successful locale inventory is authoritative for this version.
        # Keep older verified history; never remove records on a failed API request.
        verified = app.setdefault("verifiedLocalizations", {})
        for lang in LANGUAGES:
            if lang not in selected and lang in verified:
                verified[lang].pop(release["version"], None)
                if not verified[lang]:
                    del verified[lang]
        for lang, record in selected.items():
            verified.setdefault(lang, {})[release["version"]] = record
        counts[slug] = {"verified": sorted(selected), "missing": sorted(set(LANGUAGES)-set(selected)),
                        "editorialWarnings": sum(len(warnings_for(r)) for r in selected.values()),
                        "languageInventory": locale_inventory}
        if include_app_info:
            counts[slug]["appInfoRead"] = True
            counts[slug]["appInfoNames"] = sorted(names)
            counts[slug]["appInfoMissingNames"] = sorted(set(selected)-set(names))
        if include_history:
            # Only previously recorded public versions, never an arbitrary ASC draft.
            restored = {}
            for historic in release.get("history", []):
                version = historic["version"]
                if version == release["version"]:
                    continue
                stage = "archive-date-check"
                diagnostic = {}
                try:
                    older = datetime.fromisoformat(historic["date"].replace("Z","+00:00"))
                    current = datetime.fromisoformat(release["date"].replace("Z","+00:00"))
                    if older.tzinfo is None or current.tzinfo is None or older >= current:
                        raise ValueError("Not a strictly older dated public archive record")
                    stage = "version-list"
                    versions = request("api.appstoreconnect.apple.com", f"/v1/apps/{app_id}/appStoreVersions",
                        {"filter[platform]":"IOS","filter[versionString]":version,"limit":200},token)
                    version_rows = get_complete(versions)
                    matching = [r for r in version_rows if r.get("type") == "appStoreVersions"
                        and r.get("attributes",{}).get("platform") == "IOS"
                        and r.get("attributes",{}).get("versionString") == version]
                    # Report only counts and recognized state names, never metadata or IDs.
                    known_states = {"REPLACED_WITH_NEW_VERSION","READY_FOR_DISTRIBUTION","READY_FOR_SALE",
                        "PREPARE_FOR_SUBMISSION","IN_REVIEW","WAITING_FOR_REVIEW","NOT_APPLICABLE",
                        "REMOVED_FROM_SALE","DEVELOPER_REMOVED_FROM_SALE","ACCEPTED"}
                    def safe_state(value):
                        return value if isinstance(value,str) and value in known_states else ("absent" if value is None else "other")
                    diagnostic = {"matchingRows":len(matching),
                        "states":[{k:safe_state(r["attributes"].get(k)) for k in ("appVersionState","appStoreState")} for r in matching]}
                    stage = "published-version-check"
                    historic_id = published_version(version_rows,version,historical=True)
                    if historic_id == vid:
                        raise ValueError("Historical resource must differ from current public version")
                    stage = "localization-list"
                    rows = request("api.appstoreconnect.apple.com",f"/v1/appStoreVersions/{historic_id}/appStoreVersionLocalizations",{"limit":200},token)
                    stage = "localization-validation"
                    records = select_localizations(get_complete(rows),historic)
                    for lang, record in records.items():
                        verified.setdefault(lang,{})[version] = record
                    restored[version] = {"verified":sorted(records)}
                except Exception as exc:
                    restored[version] = {"held":type(exc).__name__,"stage":stage,**diagnostic}
            counts[slug]["history"] = restored
    return out, counts

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New candidate JSON file outside repository")
    parser.add_argument("--include-history", action="store_true", help="Verify only older public versions already recorded in the catalog")
    parser.add_argument("--include-app-info", action="store_true", help="Read exact published localized app names and subtitles")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT) or output.exists():
        raise ValueError("Choose a new file outside the repository")
    key = getpass.getpass("Local private key path (hidden): ").strip()
    kid = getpass.getpass("Key ID (hidden): ").strip()
    issuer = getpass.getpass("Issuer ID (hidden): ").strip()
    token = scoped_signer(key,kid,issuer)
    cache = json.loads((BASE/"catalog.json").read_text())
    out, counts = preview(cache, token, include_history=args.include_history, include_app_info=args.include_app_info)
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"readOnly":True,"productionWrite":False,"apps":counts},ensure_ascii=False))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never echo credential-bearing URLs, response content or raw exceptions.
        print("ASC preview stopped ("+type(exc).__name__+"); no production changes",file=sys.stderr)
        sys.exit(1)
