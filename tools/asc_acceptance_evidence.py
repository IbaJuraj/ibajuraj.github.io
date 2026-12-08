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
                       "verifiedGalleryImages":images,"iconVerified":True,
                       "verifiedAppInfoNames":len(names),
                       "appInfoEvidence":name_status,
                       "missingAppInfoNames":sorted(missing_names)}
    return summary

def main():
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
