"""Pure release-evidence checks for the existing Publication Validator (no I/O).

Input is normalized, private evidence supplied by an authorized runner. This
module does not authenticate an observation, access ASC, approve declarations,
authorize writes, or determine public distribution. Never feed raw API bodies,
tokens, signed URLs, contact details or journals into shared reports.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from publication_guidelines import report_for, RULES

SCHEMA = 1
GROUPS = ("identity", "appInfo", "productPage", "availability", "accessibility", "media")
MANUAL = ("exactSourceToBinary", "nativeAcceptance", "ageRatings", "complianceBusiness",
          "privacyRuntimeAndRetention", "accessibilityActualFunctionality",
          "pricingAndDistributionApproval", "appReviewAndSubmission", "publicStorefrontAndNews")
KNOWN = {"draft": "PREPARE_FOR_SUBMISSION", "submitted": "WAITING_FOR_REVIEW"}
READY = {"ACTIVE", "PARENT_PREPARE_FOR_SUBMISSION"}
FEATURES = {"supportsDarkInterface", "supportsDifferentiateWithoutColorAlone",
            "supportsSufficientContrast", "supportsVoiceOver", "supportsVoiceControl",
            "supportsLargerText", "supportsReducedMotion", "supportsCaptions",
            "supportsAudioDescriptions"}
FIELDS = ("name", "subtitle", "shortDescription", "promotionalText", "description", "notes", "keywords")

class Invalid(ValueError):
    pass

def need(ok):
    if not ok:
        raise Invalid("Invalid or incomplete normalized evidence")

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode()).hexdigest()

def time_at(value):
    need(isinstance(value, str) and len(value) <= 64)
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    need(t.tzinfo is not None)
    return t

def ident(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9._-]{1,160}", value))

def sha(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value))

def locale(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}", value))

def url(value):
    need(isinstance(value, str) and 0 < len(value) <= 2048 and not any(ord(c)<33 for c in value))
    u = urlsplit(value)
    need(u.scheme == "https" and u.hostname and not u.username and not u.password
         and not u.fragment and u.port in (None, 443) and "\\" not in value)
    return u

def safe_url(value, expected):
    # Report only approved public URL paths; never echo query, userinfo,
    # unexpected path or host (which could contain private data).
    try:
        u, e = url(value), url(expected)
        if u.hostname != e.hostname:
            return "[unexpected host]"
        if u.path != e.path:
            return "https://" + e.hostname + "/[unexpected path]"
        return "https://" + e.hostname + e.path + ("?[redacted]" if u.query else "")
    except (ValueError, TypeError):
        return "[missing or invalid URL]"

def row_index(rows, key, valid=ident):
    need(isinstance(rows, list) and len(rows) <= 10000)
    out = {}
    for row in rows:
        need(isinstance(row, dict))
        k = row.get(key)
        need(valid(k) and k not in out)
        out[k] = row
    return out

def result(status, reason, **details):
    return dict(status=status, reason=reason, **details)

def profile_check(p):
    need(isinstance(p, dict) and p.get("schemaVersion") == SCHEMA)
    i = p["identity"]
    need(isinstance(i, dict) and set(i)=={"appStoreId","bundleId","platform","version","build"})
    need(all(ident(i[k]) for k in i) and i["appStoreId"].isdigit())
    need(p["phase"] in KNOWN and ident(p["releaseType"]))
    locales = p["locales"]
    need(isinstance(locales, dict) and 0 < len(locales) <= 100)
    for k, v in locales.items():
        need(locale(k) and isinstance(v, dict))
        for f in ("privacyPolicyUrl", "supportUrl"):
            url(v[f])
        need(isinstance(v["requiredText"], list) and len(set(v["requiredText"]))==len(v["requiredText"])
             and set(v["requiredText"]) <= set(FIELDS))
    ts = p["territories"]
    need(isinstance(ts, dict) and 0<len(ts)<=300 and all(re.fullmatch(r"[A-Z]{3}", k) and type(v) is bool for k,v in ts.items()))
    access = p["accessibility"]
    need(isinstance(access, dict) and len(access)<=20)
    for k, v in access.items():
        need(ident(k) and isinstance(v, dict) and bool(v) and set(v)<=FEATURES
             and all(type(x) is bool for x in v.values()))
    media = p["media"]
    need(isinstance(media, dict) and set(media)=={"expected","protected"})
    for key in media:
        rows = row_index(media[key], "placementId")
        for r in rows.values():
            media_key(r, locales)
    expected, protected = media["expected"], media["protected"]
    need(bool(expected) and not set(r["placementId"] for r in expected)&set(r["placementId"] for r in protected))
    need(len({r["imageId"] for r in expected})==len(expected))
    need(len({(r["locale"],r["group"],r["position"]) for r in expected+protected})==len(expected+protected))

def media_key(row, locales):
    need(locale(row.get("locale")) and row["locale"] in locales and ident(row.get("group"))
         and ident(row.get("placementId")) and ident(row.get("imageId"))
         and type(row.get("position")) is int and 0 <= row["position"] <= 1000)
    return tuple(row[k] for k in ("locale","group","position","placementId","imageId"))

def evaluate_identity(p, d):
    need(isinstance(d, dict))
    if d.get("identity") != p["identity"]:
        return result("HOLD", "identity-mismatch")
    if (d.get("appVersionState"), d.get("appStoreState")) != (KNOWN[p["phase"]],)*2:
        return result("HOLD", "unmatched-or-unsupported-lifecycle")
    if d.get("releaseType") != p["releaseType"] or d.get("processingState") != "VALID" or d.get("expired") is not False:
        return result("HOLD", "release-plan-or-build-mismatch")
    return result("PASS", "exact-build-and-phase-match")

def evaluate_locales(p, d, app_info):
    rows = row_index(d, "locale", locale)
    if set(rows) != set(p["locales"]):
        return result("HOLD", "locale-inventory-mismatch",
                      missing=sorted(set(p["locales"])-set(rows)), unexpectedCount=len(set(rows)-set(p["locales"])))
    issues, reports = [], {}
    field = "privacyPolicyUrl" if app_info else "supportUrl"
    for l, rule in sorted(p["locales"].items()):
        row = rows[l]
        actual, expected = row.get(field), rule[field]
        if actual != expected:
            issues.append({"locale":l,"field":field,"reason":"url-mismatch",
                           "expected":safe_url(expected,expected),"observed":safe_url(actual,expected)})
        keys = ("name","subtitle") if app_info else ("shortDescription","promotionalText","description","notes","keywords")
        if app_info and (not isinstance(row.get("name"),str) or not row["name"].strip()):
            issues.append({"locale":l,"field":"name","reason":"required-text-missing"})
        for key in set(rule["requiredText"]) & set(keys):
            if not isinstance(row.get(key),str) or not row[key].strip():
                issues.append({"locale":l,"field":key,"reason":"required-text-missing"})
        for key in keys:
            if key in row and row[key] is not None and not isinstance(row[key],str):
                issues.append({"locale":l,"field":key,"reason":"invalid-text-type"})
        reports[l] = report_for({k:row[k] for k in keys if k in row})
    warnings = any(r["warnings"] or r["recommendations"] for r in reports.values())
    return result("HOLD" if issues else "WARNING" if warnings else "PASS",
                  "locale-check", issues=issues, editorial=reports)

def evaluate_availability(p, d):
    rows = row_index(d, "territory", lambda k: isinstance(k,str) and bool(re.fullmatch(r"[A-Z]{3}",k)))
    if any(type(r.get("available")) is not bool for r in rows.values()):
        return result("HOLD", "invalid-territory-flag")
    expected = p["territories"]
    differences = sorted(k for k in expected if k in rows and expected[k] != rows[k]["available"])
    missing = sorted(set(expected)-set(rows))
    extra = sorted(set(rows)-set(expected))
    return result("HOLD" if differences or missing or extra else "PASS", "configuration-only",
                  differing=differences, missing=missing, unexpected=extra,
                  selected=sum(r["available"] for r in rows.values()), total=len(rows))

def evaluate_accessibility(p, d):
    if not p["accessibility"]:
        return result("MANUAL", "no-approved-device-declaration-plan")
    need(isinstance(d,list) and len(d)<=100)
    differences=[]
    for family, expected in sorted(p["accessibility"].items()):
        rows=[r for r in d if isinstance(r,dict) and r.get("deviceFamily")==family]
        published=[r for r in rows if r.get("state")=="PUBLISHED"]
        if len(published)!=1 or len(rows)!=1:
            differences.append({"deviceFamily":family,"reason":"missing-ambiguous-or-unreviewed-state"})
            continue
        for key, value in sorted(expected.items()):
            if published[0].get(key) is not value:
                differences.append({"deviceFamily":family,"field":key,"reason":"declaration-mismatch"})
    if any(not isinstance(r,dict) or r.get("deviceFamily") not in p["accessibility"] for r in d):
        differences.append({"reason":"unreviewed-device-family"})
    return result("HOLD" if differences else "PASS","declaration-only-not-functional-proof", differences=differences)

def evaluate_media(p, d):
    need(isinstance(d,dict))
    plan=p["media"]
    expected=row_index(plan["expected"],"placementId")
    protected=row_index(plan["protected"],"placementId")
    listed=row_index(d.get("placements"),"placementId")
    direct=row_index(d.get("direct"),"placementId")
    if set(listed)!=set(expected)|set(protected) or set(direct)!=set(expected):
        return result("HOLD","placement-inventory-mismatch")
    for k,r in protected.items():
        if media_key(r,p["locales"])!=media_key(listed[k],p["locales"]):
            return result("HOLD","protected-placement-drift")
    pending=0
    for k,r in expected.items():
        ls, gs=listed[k],direct[k]
        if any(media_key(x,p["locales"])!=media_key(r,p["locales"]) for x in (ls,gs)):
            return result("HOLD","placement-identity-or-order-mismatch")
        need(sha(r.get("sourceSha256")) and ident(r.get("specId")) and
             all(type(r.get(f)) is int and 0<r[f]<=20000 for f in ("width","height")))
        if (gs.get("assetState") not in ("COMPLETE","PREPARE_FOR_SUBMISSION")
                or gs.get("sourceSha256")!=r["sourceSha256"] or gs.get("specId")!=r["specId"]
                or any(gs.get(f)!=r[f] for f in ("width","height"))
                or any(x.get("stateDetailsPresent") is not False for x in (ls,gs))):
            return result("HOLD","asset-or-processing-evidence-mismatch")
        if ls.get("state") not in READY|{"ASSET_PROCESSING"} or gs.get("state") not in READY|{"ASSET_PROCESSING"}:
            return result("HOLD","unknown-placement-state")
        if ls["state"]!=gs["state"] or ls["state"] not in READY:
            pending+=1
    return result("PENDING" if pending else "PASS","list-get-readback", verified=len(expected)-pending,
                  pending=pending, protected=len(protected))

def evaluate(profile, snapshot, now=None):
    """Return redacted internal report. Caller must authenticate source and plan."""
    now=now or datetime.now(timezone.utc)
    out={"schemaVersion":SCHEMA,"policyVersion":RULES["policyVersion"],
         "scope":"private-normalized-evidence","authorization":False,
         "publicReleaseVerified":False,"manualRequired":list(MANUAL),"checks":{}}
    try:
        profile_check(profile)
        need(now.tzinfo is not None and isinstance(snapshot,dict) and snapshot.get("schemaVersion")==SCHEMA)
        need(snapshot.get("identity")==profile["identity"] and snapshot.get("phase")==profile["phase"])
        need(snapshot.get("profileSha256")==digest(profile))
        need(snapshot.get("source") in ("fixture","asc-normalized"))
        groups=snapshot["groups"]
        need(isinstance(groups,dict) and set(groups)<=set(GROUPS))
        out.update(identity=profile["identity"],phase=profile["phase"],
                   provenance=snapshot["source"],profileSha256=digest(profile))
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError):
        out.update(status="HOLD",reason="invalid-profile-or-evidence-envelope",automaticStatus="HOLD")
        return out
    functions={"identity":evaluate_identity,"appInfo":lambda p,d:evaluate_locales(p,d,True),
               "productPage":lambda p,d:evaluate_locales(p,d,False),"availability":evaluate_availability,
               "accessibility":evaluate_accessibility,"media":evaluate_media}
    for group in GROUPS:
        check=groups.get(group)
        try:
            if not isinstance(check,dict) or check.get("complete") is not True:
                out["checks"][group]=result("UNKNOWN","missing-or-incomplete-observation")
                continue
            observed=time_at(check["observedAt"])
            age=(now-observed).total_seconds()
            if age<0 or age>3600:
                out["checks"][group]=result("STALE","observation-outside-one-hour-window")
                continue
            if group!="identity" and out["checks"]["identity"]["status"]!="PASS":
                out["checks"][group]=result("HOLD","identity-not-confirmed")
                continue
            item=functions[group](profile,check["data"])
            item["observedAt"]=observed.astimezone(timezone.utc).isoformat()
            out["checks"][group]=item
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError):
            out["checks"][group]=result("HOLD","invalid-normalized-observation")
    statuses={r["status"] for r in out["checks"].values()}
    out["automaticStatus"]="HOLD" if statuses-{"PASS","WARNING"} else "WARNING" if "WARNING" in statuses else "PASS"
    # Matching configuration and editorial checks are not legal or release approval.
    out["status"]="HOLD"
    out["reason"]="manual-and-public-gates-not-evaluated"
    return out
