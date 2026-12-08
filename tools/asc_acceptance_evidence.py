#!/usr/bin/env python3
"""Read-only acceptance evidence validator. No network, secrets or publication."""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from asc_localization_preview import BASE, PUBLIC_IDS, LANGUAGES
from language_profile import load_profile
from asc_diagnostics import diagnostic_stage, diagnostic_record

MAX_JSON = 16 * 1024 * 1024

def require(condition):
    if not condition:
        raise ValueError("Acceptance evidence incomplete or inconsistent")

def load(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_JSON + 1)
    require(len(raw) <= MAX_JSON)
    return json.loads(raw)

def codes(items, allowed=None):
    require(isinstance(items, list) and all(isinstance(v,str) for v in items))
    result=set(items)
    require(len(result)==len(items))
    if allowed is not None: require(result<=allowed)
    return result

def release_stamp(row):
    version, date = row["version"], row["date"]
    require(isinstance(version,str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",version))
    require(isinstance(date,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z",date))
    datetime.fromisoformat(date.replace("Z","+00:00"))
    return version,date

def current(row, stamp):
    return isinstance(row,dict) and (row.get("version"),row.get("date"))==stamp

def validate_evidence(report, public, candidate, cfg=None, *, require_app_info=False):
    """Check current exact source, not a held historical cache; return redacted facts."""
    if cfg is None: cfg=load_profile()
    active=set(LANGUAGES)
    pending={k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending"}
    require(type(report.get("appleWrites")) is int and report["appleWrites"]==0)
    require(report.get("mediaCandidatePrepared") is True and report.get("catalogUpdatedLocally") is False)
    apps=report["apps"]
    for document in (public,candidate):
        require(document.get("schemaVersion")==1 and set(document["apps"])==set(PUBLIC_IDS))
    require(set(apps)==set(PUBLIC_IDS))
    summary={}
    for slug, app_id in PUBLIC_IDS.items():
        with diagnostic_stage("evidence-app", slug, None):
            a=apps[slug]; before=public["apps"][slug]; after=candidate["apps"][slug]
            require(before["id"]==after["id"]==app_id)
            stamp=release_stamp(before["locales"]["sk"])
            require(release_stamp(after["locales"]["sk"])==stamp and before["locales"]==after["locales"])
            verified=codes(a["verified"],active); missing=codes(a["missing"],active)
            require("sk" in verified and not verified & missing and verified|missing==active)
            inventory=a["languageInventory"]
            require(set(inventory)=={"observedActive","missingActive","observedPendingWeb","unmappedASC"})
            observed=codes(inventory["observedActive"],active); absent=codes(inventory["missingActive"],active)
            pending_seen=codes(inventory["observedPendingWeb"],pending)
            unmapped=codes(inventory["unmappedASC"])
            require(len(unmapped)<=200 and all(re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}",v) for v in unmapped))
            # Locale exists but text is incomplete is a HOLD, not a missing localization.
            require(observed==verified and absent==missing)
        with diagnostic_stage("evidence-app-info", slug, None):
            fields={"appInfoRead","appInfoNames","appInfoMissingNames"}
            present=fields & set(a)
            if require_app_info or present:
                require(present==fields and a["appInfoRead"] is True)
                names=codes(a["appInfoNames"],verified)
                missing_names=codes(a["appInfoMissingNames"],verified)
                require(not names & missing_names and names|missing_names==verified)
                name_status="COMPLETE" if not missing_names else "PARTIAL"
            else:
                names=set()
                missing_names=set()
                name_status="NOT_RUN"
        for lang in active:
            with diagnostic_stage("evidence-text", slug, lang):
                record=after.get("verifiedLocalizations",{}).get(lang,{}).get(stamp[0])
                if lang in verified:
                    require(current(record,stamp) and record.get("source")=="app-store-connect" and record.get("language")==lang)
                    for key in ("notes","description"):
                        require(isinstance(record.get(key),str) and bool(record[key].strip()) and len(record[key])<=4000)
                    if name_status!="NOT_RUN":
                        from asc_localization_preview import app_info_text
                        require(("name" in record)==(lang in names))
                        if lang in names:
                            require(app_info_text(record["name"]))
                        if "subtitle" in record:
                            require(lang in names and app_info_text(record["subtitle"]))
                else: require(record is None)
        with diagnostic_stage("evidence-media", slug, None):
            media=a["media"]
            require(media.get("icon")=="verified" and "held" not in media and set(media["locales"])==active)
            records=after["verifiedMedia"]
            icon=records["icon"]
            require(current(icon,stamp) and icon.get("source")=="public-app-store")
            galleries=records.get("galleries",{})
            images=0
            for lang,status in media["locales"].items():
                gallery=galleries.get(lang)
                if lang in verified:
                    require(status.get("status")=="verified" and type(status.get("count")) is int and 1<=status["count"]<=8)
                    require(current(gallery,stamp) and gallery.get("source")=="app-store-connect" and gallery.get("language")==lang)
                    require(isinstance(gallery.get("images"),list) and len(gallery["images"])==status["count"])
                    require(gallery.get("method")==status.get("method") and gallery.get("displayGroup")==status.get("group"))
                    images+=status["count"]
                else:
                    require(status.get("status")=="missing" and not current(gallery,stamp))
            require(not (set(after.get("verifiedLocalizations",{}))|set(galleries)) - active)
        summary[slug]={"version":stamp[0],"date":stamp[1],"verified":sorted(verified),"missing":sorted(missing),
                       "observedPendingWebCount":len(pending_seen),"unmappedASCCount":len(unmapped),
                       "observedPendingWeb":sorted(pending_seen),
                       "notObservedPendingWeb":sorted(pending-pending_seen),
                       "verifiedGalleryCounts":{lang:media["locales"][lang]["count"] for lang in sorted(verified)},
                       "verifiedGalleryImages":images,"iconVerified":True,
                       "verifiedAppInfoNames":len(names),
                       "verifiedAppInfoNameLocales":sorted(names),
                       "appInfoEvidence":name_status,
                       "missingAppInfoNames":sorted(missing_names)}
    return summary


def cache_state(row, stamp):
    """Compare with the catalog's own Slovak release stamp, never a live read."""
    if row is None:
        return "NOT_CACHED"
    require(isinstance(row, dict))
    return "CACHED_EXACT" if release_stamp(row) == stamp else "STALE"


def catalog_coverage(catalog, cfg, readiness):
    """Offline evidence matrix. Missing cache is not proof of unavailability."""
    from asc_localization_preview import app_info_text
    from asc_media_sync import capacity_plan, MAX_GALLERY_IMAGES
    from language_profile import active_asc_languages

    profiles = cfg["languageProfile"]
    active = set(active_asc_languages(cfg))
    pending = set(profiles) - active
    require(set(readiness) == set(profiles) and active == set(cfg["storefronts"]))
    require(all(readiness[l]["webStatus"] == p["webStatus"] for l,p in profiles.items()))
    require(catalog.get("schemaVersion") == 1 and set(catalog["apps"]) == set(PUBLIC_IDS))
    app_cfg = {a["slug"]: a for a in cfg["apps"]}
    require(len(cfg["apps"]) == len(app_cfg) and set(app_cfg) == set(PUBLIC_IDS))
    apps = {}
    totals = dict(appLanguagePairs=0, activePairs=0, pendingPairs=0, exactTextPairs=0,
                  exactNamePairs=0, exactSubtitlePairs=0, exactGalleryPairs=0,
                  exactGalleryImages=0, exactIcons=0, sameReleaseStorefrontCachePairs=0)
    for slug, app_id in PUBLIC_IDS.items():
        app = catalog["apps"][slug]
        require(app["id"] == app_cfg[slug]["id"] == app_id)
        stamp = release_stamp(app["locales"]["sk"])
        ver, date = stamp
        text = app.get("verifiedLocalizations", {})
        media = app.get("verifiedMedia", {})
        galleries = media.get("galleries", {})
        require(all(isinstance(rows, dict) for rows in (text, media, galleries)))
        require((set(app["locales"]) | set(text) | set(galleries)) <= active)
        icon = media.get("icon")
        icon_state = cache_state(icon, stamp)
        if icon is not None:
            require(icon.get("source") == "public-app-store")
        totals["exactIcons"] += int(icon_state == "CACHED_EXACT")
        ui = app_cfg[slug].get("uiLanguageEvidence", {})
        ui_known = ui.get("status") == "source-inventory"
        ui_state = ("SOURCE_SAME_VERSION" if ui.get("version") == ver else
                    "SOURCE_OTHER_VERSION") if ui_known else "UNKNOWN"
        ui_languages = set(ui.get("languages", [])) if ui_known else set()
        matrix = {}
        for lang, profile in sorted(profiles.items()):
            versions = text.get(lang, {})
            require(isinstance(versions, dict))
            row = versions.get(ver)
            text_state = cache_state(row, stamp)
            if row is None and versions:
                text_state = "HISTORICAL_ONLY"
            if row is not None:
                require(row.get("language") == lang and row.get("source") == "app-store-connect"
                        and row["version"] == ver)
                for key in ("notes", "description"):
                    require(isinstance(row.get(key), str) and bool(row[key].strip()) and len(row[key]) <= 4000)
                if "name" in row:
                    require(app_info_text(row["name"]))
                if "subtitle" in row:
                    require("name" in row and app_info_text(row["subtitle"]))
            name_state = text_state if row is not None and "name" in row else "NOT_CACHED"
            subtitle_state = text_state if row is not None and "subtitle" in row else "NOT_CACHED"
            gallery = galleries.get(lang)
            gallery_state = cache_state(gallery, stamp)
            if gallery is not None:
                require(gallery.get("source") == "app-store-connect" and gallery.get("language") == lang
                        and isinstance(gallery.get("images"), list)
                        and 1 <= len(gallery["images"]) <= MAX_GALLERY_IMAGES)
            images = len(gallery["images"]) if gallery_state == "CACHED_EXACT" else 0
            store_state = cache_state(app["locales"].get(lang), stamp)
            matrix[lang] = {
                "webStatus": profile["webStatus"], "ascLocale": profile["ascLocale"],
                "storefront": cfg["storefronts"].get(lang),
                "proposedStorefront": cfg["proposedStorefronts"].get(lang),
                "storefrontCache": store_state, "liveStorefrontAvailability": "NOT_VERIFIED",
                "liveASCVersionLocale": "NOT_OBSERVED",
                "versionTextCache": text_state, "appNameCache": name_state,
                "subtitleCache": subtitle_state, "galleryCache": gallery_state,
                "exactGalleryImages": images, "webStructuralGaps": list(readiness[lang]["missing"]),
                "nativeUISource": ("LISTED" if lang in ui_languages else "NOT_LISTED")
                                  if ui_known else "UNKNOWN",
            }
            totals["appLanguagePairs"] += 1
            totals["activePairs" if lang in active else "pendingPairs"] += 1
            for key, state in (("exactTextPairs", text_state), ("exactNamePairs", name_state),
                               ("exactSubtitlePairs", subtitle_state), ("exactGalleryPairs", gallery_state),
                               ("sameReleaseStorefrontCachePairs", store_state)):
                totals[key] += int(state == "CACHED_EXACT")
            totals["exactGalleryImages"] += images
        apps[slug] = {"catalogVersion": ver, "catalogReleaseDate": date,
                      "iconCache": icon_state, "nativeUIEvidence": ui_state, "locales": matrix}
    plan = capacity_plan(profiles)
    return {
        "scope": "offline-catalog-coverage", "liveASCRead": False,
        "liveAvailabilityVerified": False, "privacyApproved": False, "publicationAuthorized": False,
        "registeredLanguages": len(profiles), "activeLanguages": len(active),
        "pendingLanguages": len(pending), "totals": totals,
        "capacityPlanningOnly": {"worstCaseImages": plan["images"], "worstCaseBytes": plan["maxBytes"],
                                 "worstCaseBatches": len(plan["batches"]),
                                 "singleRunGuaranteed": plan["singleRunGuaranteed"]},
        "apps": apps,
    }


def committed_inventory():
    """Validate local source and media without credentials or network."""
    import hashlib
    from asc_localization_preview import ROOT
    from asc_media_optimize import checked_media_records, verify_media_bytes
    from asc_media_sync import MAX_BYTES
    from language_profile import validate

    path = BASE / "catalog.json"
    with path.open("rb") as stream:
        raw = stream.read(MAX_JSON + 1)
    require(len(raw) <= MAX_JSON)
    catalog = json.loads(raw)
    cfg = load_profile(ROOT)
    report = catalog_coverage(catalog, cfg, validate(ROOT))
    records = checked_media_records(catalog)
    seen = {}
    for _, _, item in records:
        name = item["path"]
        if name in seen:
            require(seen[name] == item)
            continue
        file = ROOT / name
        require(file.resolve() == file and file.is_file())
        with file.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        require(len(data) <= MAX_BYTES)
        verify_media_bytes(item, data)
        seen[name] = item
    report["catalogSHA256"] = hashlib.sha256(raw).hexdigest()
    report["mediaIntegrity"] = {"status": "PASS", "references": len(records), "uniqueFiles": len(seen)}
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--committed-inventory", action="store_true",
                        help="Offline coverage of checked-out catalog and media; no live ASC read")
    args = parser.parse_args()
    if args.committed_inventory:
        print(json.dumps(committed_inventory(), ensure_ascii=False, sort_keys=True))
        return
    temp=Path(os.environ["RUNNER_TEMP"])
    summary=validate_evidence(load(temp/"asc-acceptance.json"),load(BASE/"catalog.json"),
                              load(temp/"asc-media-candidate/catalog.json"),require_app_info=True)
    names_complete=all(a["appInfoEvidence"]=="COMPLETE" for a in summary.values())
    print(json.dumps({"acceptanceEvidence":"PASS","appInfoCoverage":"COMPLETE" if names_complete else "PARTIAL",
                      "scope":"local-read-only-candidate","apps":summary,
                      "publicationAuthorized":False},ensure_ascii=False,sort_keys=True))

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("ASC acceptance evidence HOLD "+json.dumps(diagnostic_record(exc,"acceptance-evidence"),sort_keys=True),file=sys.stderr)
        sys.exit(1)
