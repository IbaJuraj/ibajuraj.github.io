#!/usr/bin/env python3
"""Public, read-only platform evidence probe. No credentials, writes, or badges."""
import json
import re
from asc_localization_preview import BASE, PUBLIC_IDS, current_public, get_json


def platform_evidence(rows, app_id, release):
    matches = [r for r in rows if isinstance(r, dict) and current_public(r, app_id, release)]
    if len(matches) != 1:
        return {"status": "held", "reason": "public-release-mismatch"}
    row = matches[0]
    devices = row.get("supportedDevices")
    features = row.get("features")
    if (not isinstance(devices, list) or not devices or len(devices) > 5000 or
            any(not isinstance(s, str) or not re.fullmatch(r"[A-Za-z0-9._,-]{1,100}", s) for s in devices)
            or not isinstance(features, list) or len(features) > 100 or
            any(not isinstance(s, str) or len(s) > 100 for s in features)):
        return {"status": "held", "reason": "unsupported-public-evidence"}
    devices = set(devices)
    minimum = row.get("minimumOsVersion")
    if not isinstance(minimum, str) or not re.fullmatch(r"\d+(?:\.\d+){0,3}", minimum):
        minimum = None
    # These are observed signals, not availability or native-family decisions.
    # An iPhone-only build may be compatible with iPad. A computed OS version
    # or generic family identifier is not evidence of Mac/vision distribution.
    return {"status": "observed", "version": release["version"],
            "date": release["date"], "minimumOsVersion": minimum,
            "iosUniversalFeature": "iosUniversal" in features,
            "deviceSignals": {prefix: sum(s.lower().startswith(prefix) for s in devices)
                              for prefix in ("iphone", "ipad", "ipod", "mac", "realitydevice", "watch", "appletv")},
            "deviceCount": len(devices),
            "nativeFamiliesVerified": False, "macAvailabilityVerified": False}


def inspect(catalog, request=get_json):
    out = {}
    for slug, app_id in PUBLIC_IDS.items():
        try:
            app = catalog["apps"][slug]
            if app["id"] != app_id:
                raise ValueError("app identity")
            release = app["locales"]["sk"]
            data = request("itunes.apple.com", "/lookup",
                           {"id": app_id, "country": "sk", "entity": "software"})
            rows = data.get("results", [])
            if not isinstance(rows, list) or len(rows) > 100:
                raise ValueError("unexpected public inventory")
            out[slug] = platform_evidence(rows, app_id, release)
        except Exception as exc:
            out[slug] = {"status": "held", "reason": type(exc).__name__}
    return {"readOnly": True, "credentialsUsed": False, "catalogWrites": 0,
            "platformBadgesAuthorized": False, "apps": out}


if __name__ == "__main__":
    cache = json.loads((BASE / "catalog.json").read_text(encoding="utf-8"))
    print(json.dumps(inspect(cache), ensure_ascii=False))
