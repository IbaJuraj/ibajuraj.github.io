"""Synthetic integration tests; invoke the pinned, existing Web implementations."""
import copy
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
from publication_release_checks import digest
from public_release_observation import observation, stamp
from telegram_release import APPS, BASELINES
from news05_publication_status import project_review

NOW = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)
SLUG = "jurajcalc"
FIXTURE_VERSION = "99.0.1"
DRAFT_VERSION = "99.0.2"
ID = str(APPS[SLUG][0])
FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def fixture():
    projection = json.loads((FIXTURE_DIR / "web_projection.json").read_text())
    config = {"apps": [{"slug": slug, "id": app_id} for slug, app_id in projection["apps"].items()]}
    ledger = {"schemaVersion": 1, "apps": {k: {"last": v.copy(), "pending": None} for k, v in BASELINES.items()}}
    release = {"version": FIXTURE_VERSION, "date": "2026-12-04T06:00:00Z", "notes": "SYNTHETIC-NOT-PUBLIC-TEXT"}
    catalog = {"schemaVersion": 1, "apps": {k: {"id": APPS[k][0], "locales": {"sk": v.copy()}} for k, v in BASELINES.items()}}
    catalog["apps"][SLUG]["locales"]["sk"] = release.copy()
    catalog["apps"][SLUG]["verifiedLocalizations"] = {"sk": {FIXTURE_VERSION: dict(release, source="app-store-connect", language="sk")}}
    obs = observation("synthetic-run", "1", {k: stamp(APPS[k][0], v["locales"]["sk"], NOW) for k,v in catalog["apps"].items()})
    ident = {"appStoreId": ID, "bundleId": "example.synthetic", "platform": "IOS", "version": DRAFT_VERSION, "build": "4242"}
    m = {"locale":"sk","group":"MEDIUM","position":0,"placementId":"synthetic-placement","imageId":"synthetic-image",
         "sourceSha256":"a"*64,"specId":"synthetic-spec","width":1206,"height":2622}
    protected = {"locale":"sk","group":"LARGE","position":0,"placementId":"synthetic-old","imageId":"synthetic-oldimage"}
    url, support = "https://example.test/privacy.html", "https://example.test/support.html"
    profile = {"schemaVersion":1,"identity":ident,"phase":"draft","releaseType":"AFTER_APPROVAL",
               "locales":{l:{"privacyPolicyUrl":url,"supportUrl":support,"requiredText":["name","description","notes"]} for l in ("sk","en-US")},
               "territories":{"SVK":True,"USA":True},"accessibility":{"IPHONE":{"supportsDarkInterface":True}},
               "media":{"expected":[m],"protected":[protected]}}
    data = {"identity":{"identity":ident.copy(),"appVersionState":"PREPARE_FOR_SUBMISSION","appStoreState":"PREPARE_FOR_SUBMISSION",
                        "releaseType":"AFTER_APPROVAL","processingState":"VALID","expired":False},
            "appInfo":[{"locale":l,"name":"Example app","privacyPolicyUrl":url} for l in profile["locales"]],
            "productPage":[{"locale":l,"description":"Example description","notes":"\n".join(["• Example improvement"]*4),"supportUrl":support} for l in profile["locales"]],
            "availability":[{"territory":k,"available":v} for k,v in profile["territories"].items()],
            "accessibility":[{"deviceFamily":"IPHONE","state":"PUBLISHED","supportsDarkInterface":True}],
            "media":{"placements":[dict(m,state="ACTIVE",stateDetailsPresent=False),protected.copy()],
                     "direct":[dict(m,state="ACTIVE",stateDetailsPresent=False,assetState="COMPLETE")]}}
    snap = {"schemaVersion":1,"identity":ident.copy(),"phase":"draft","profileSha256":digest(profile),"source":"fixture",
            "groups":{k:{"complete":True,"observedAt":NOW.isoformat(),"data":v} for k,v in data.items()}}
    return dict(environment="synthetic", config=config, catalog=catalog, ledger=ledger, observation=obs,
                run_id="synthetic-run", run_attempt="1", candidates={SLUG:{"profile":profile,"snapshot":snap}}, now=NOW)
