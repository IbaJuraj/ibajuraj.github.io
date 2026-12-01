#!/usr/bin/env python3
"""Read-only ASC candidate export. Never modifies Apple, GitHub or production catalog."""
import argparse
import copy
import getpass
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from publication_guidelines import warnings_for

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "assets/appstore"
LANGUAGES = {"sk":"sk", "cs":"cs", "en":"en-US", "de":"de-DE", "pl":"pl", "hu":"hu"}
PUBLIC_IDS = {"strazca-terminov":6779741336, "lexdrive":6794546464,
              "jurajcalc":6777232702, "penazenka-kariet":6779166726}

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
        headers["Authorization"] = "Bearer " + token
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

def published_version(rows, version):
    matches = []
    for row in rows:
        a = row.get("attributes", {})
        state = a.get("appVersionState")
        ready = state == "READY_FOR_DISTRIBUTION" or (state is None and a.get("appStoreState") == "READY_FOR_SALE")
        if (row.get("type") == "appStoreVersions" and a.get("platform") == "IOS"
                and a.get("versionString") == version and ready):
            matches.append(row)
    if len(matches) != 1:
        raise ValueError("No unique published iOS version")
    value = matches[0].get("id")
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,100}", value):
        raise ValueError("Invalid version resource")
    return value

def select_localizations(rows, release):
    selected = {}
    seen = set()
    for row in rows:
        if row.get("type") != "appStoreVersionLocalizations":
            raise ValueError("Unexpected localization resource")
        a = row.get("attributes", {})
        lang = next((k for k,v in LANGUAGES.items() if v == a.get("locale")), None)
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

def preview(cache, token, request=get_json):
    out = copy.deepcopy(cache)
    if cache.get("schemaVersion") != 1 or set(cache["apps"]) != set(PUBLIC_IDS):
        raise ValueError("Unexpected catalog inventory")
    counts = {}
    for slug, app_id in PUBLIC_IDS.items():
        app = out["apps"][slug]
        if app.get("id") != app_id:
            raise ValueError("App ID mismatch")
        release = app["locales"].get("sk")
        if not release:
            raise ValueError("Missing Slovak public release")
        data = request("itunes.apple.com", "/lookup", {"id":app_id,"country":"sk","entity":"software"})
        rows = data.get("results", [])
        if len([r for r in rows if current_public(r,app_id,release)]) != 1:
            raise ValueError("Public release and catalog differ; refresh first")
        versions = request("api.appstoreconnect.apple.com", f"/v1/apps/{app_id}/appStoreVersions",
                           {"filter[platform]":"IOS","filter[versionString]":release["version"],
                            "fields[appStoreVersions]":"platform,versionString,appVersionState,appStoreState","limit":200}, token)
        vid = published_version(get_complete(versions), release["version"])
        locs = request("api.appstoreconnect.apple.com", f"/v1/appStoreVersions/{vid}/appStoreVersionLocalizations",
                       {"fields[appStoreVersionLocalizations]":"locale,description,whatsNew","limit":200}, token)
        selected = select_localizations(get_complete(locs), release)
        for lang, record in selected.items():
            app.setdefault("verifiedLocalizations", {}).setdefault(lang, {})[release["version"]] = record
        counts[slug] = {"verified": sorted(selected), "missing": sorted(set(LANGUAGES)-set(selected)),
                        "editorialWarnings": sum(len(warnings_for(r)) for r in selected.values())}
    return out, counts

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New candidate JSON file outside repository")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT) or output.exists():
        raise ValueError("Choose a new file outside the repository")
    token = os.environ.get("ASC_PREVIEW_TOKEN") or getpass.getpass("Short-lived ASC bearer token (hidden): ")
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",token):
        raise ValueError("Invalid token format")
    cache = json.loads((BASE/"catalog.json").read_text())
    out, counts = preview(cache, token)
    with output.open("x", encoding="utf-8") as f:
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
