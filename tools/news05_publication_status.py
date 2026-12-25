"""NEWS-05 v0 review projection; candidate only, synthetic inputs only.

Reuse existing validation/delivery/observation functions. No provider, storage,
transport, credentials, permission decision, public export or publication action.
The caller must supply trusted, bounded synthetic fixtures. A synthetic label is
not an authentication mechanism. Do not wire this module into live workflows.
"""
from datetime import datetime, timedelta, timezone
import json
import re
from publication_release_checks import evaluate, digest, GROUPS, MANUAL
from news_delivery_monitor import inspect_delivery
from public_release_observation import require_current
from telegram_release import APPS, timestamp

MAX_INPUT_BYTES = 512 * 1024
MAX_OUTPUT_BYTES = 16 * 1024
CHECK_STATES = frozenset(("PASS", "WARNING", "HOLD", "UNKNOWN", "STALE", "PENDING", "MANUAL"))
NEWS_STATES = frozenset(("HOLD", "UNKNOWN", "PENDING", "UNCERTAIN"))
VERSION = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,9}){1,3}\Z")
BUILD = re.compile(r"[0-9]{1,12}\Z")
# Strictly allowlisted, no free-form reasons, text, URLs, credentials or IDs.
NEWS_REASONS = frozenset(("invalid-ledger-floor", "invalid-reservation", "reservation-unresolved",
    "app-identity-mismatch", "public-catalog-missing", "future-release-date", "catalog-ledger-drift",
    "ledger-floor-without-receipt", "release-content-not-verified", "candidate-inconsistent",
    "current-public-observation-missing", "current-public-observation-invalid",
    "verified-candidate-deployment-and-receipt-not-established", "invalid-app-evidence"))


def _status(status, reason):
    return {"status": status, "reason": reason}


def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("time")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _date(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise ValueError("date")
    return timestamp(value)


def _version(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise ValueError("version")
    return value


def _state(value, allowed):
    if not isinstance(value, str) or value not in allowed:
        return "HOLD"
    return value


def _envelope():
    return {"schemaVersion": 0, "producer": "ibajuraj-web", "environment": "synthetic",
            "provenance": "synthetic", "reviewOnly": True, "notApprovedWireSchema": True,
            "authorization": False, "releaseAllowed": False, "sendAllowed": False,
            "resendAllowed": False, "clearPendingAllowed": False,
            "status": "HOLD", "reason": "review-only", "publicPreview": [], "operatorPreview": []}


def _inventory(config):
    rows = config["apps"]
    if not isinstance(rows, list) or len(rows) != len(APPS):
        raise ValueError("inventory")
    seen = {}
    for row in rows:
        slug, app_id = row["slug"], row["id"]
        if not isinstance(slug, str) or slug in seen or slug not in APPS or type(app_id) is not int:
            raise ValueError("inventory")
        if app_id != APPS[slug][0]:
            raise ValueError("inventory")
        seen[slug] = app_id
    if set(seen) != set(APPS) or len(set(seen.values())) != len(seen):
        raise ValueError("inventory")
    return seen


def _public(slug, app_id, catalog, observation, run_id, run_attempt, now):
    """Public observation is independent of draft, delivery and deploy state."""
    try:
        app = catalog["apps"].get(slug)
        if app is None:
            return _status("UNKNOWN", "public-catalog-missing")
        if type(app.get("id")) is not int or app["id"] != app_id:
            return _status("HOLD", "app-identity-mismatch")
        release = app.get("locales", {}).get("sk")
        if release is None:
            return _status("UNKNOWN", "public-catalog-missing")
        v = _version(release["version"])
        d = _date(release["date"])
        if d > now:
            return _status("HOLD", "future-release-date")
        if observation is None or slug not in observation.get("apps", {}):
            return _status("UNKNOWN", "current-public-observation-missing")
        # Do not extend or replace the existing one-hour, exact-run evidence gate.
        require_current(observation, slug, app_id, release, run_id, run_attempt, now)
        observed = _date(observation["apps"][slug]["observedAt"])
        return dict(_status("PASS", "synthetic-same-run-observation"),
                    version=v, date=_utc(d), storefront="sk", observedAt=_utc(observed),
                    validUntil=_utc(observed + timedelta(hours=1)))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return _status("HOLD", "invalid-public-observation")


def _candidate(app_id, pair, now):
    """Internal synthetic view: delegate all actual validation to evaluate()."""
    if pair is None:
        return _status("UNKNOWN", "no-candidate-evidence")
    try:
        if not isinstance(pair, dict) or set(pair) != {"profile", "snapshot"}:
            raise ValueError("candidate")
        p, s = pair["profile"], pair["snapshot"]
        if not isinstance(p, dict) or not isinstance(s, dict) or s.get("source") != "fixture":
            raise ValueError("fixture-only")
        ident = p["identity"]
        if ident.get("appStoreId") != str(app_id):
            raise ValueError("identity")
        version, build = _version(ident["version"]), ident["build"]
        if not isinstance(build, str) or not BUILD.fullmatch(build):
            raise ValueError("build")
        report = evaluate(p, s, now)
        if (report.get("authorization") is not False or report.get("publicReleaseVerified") is not False
                or report.get("status") != "HOLD" or report.get("provenance") != "fixture"
                or report.get("identity") != ident):
            raise ValueError("unexpected validator report")
        statuses = {}
        for name in GROUPS:
            row = report.get("checks", {}).get(name, {})
            item = {"status": _state(row.get("status"), CHECK_STATES)}
            if "observedAt" in row:
                observed = _date(row["observedAt"])
                if observed > now:
                    raise ValueError("future check")
                item["observedAt"] = _utc(observed)
            statuses[name] = item
        return {"status": "HOLD", "reason": "manual-and-public-gates-not-evaluated",
                "version": version, "build": build, "phase": report["phase"],
                "policyVersion": report["policyVersion"],
                "automaticStatus": _state(report.get("automaticStatus"), CHECK_STATES),
                "checks": statuses, "manualRequiredCount": len(MANUAL),
                "syntheticReportSha256": digest(report), "provenance": "synthetic"}
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return _status("HOLD", "invalid-or-nonfixture-candidate")


def project_review(*, environment, config, catalog, ledger, observation, run_id, run_attempt, candidates, now):
    """Return separate public-preview and operator-preview arrays; no real export.

    This is not a consumer or transport contract. All supplied evidence must be
    synthetic, bounded and created by a trusted local test runner; production
    and staging are deliberately rejected. Returned PASS is a component result,
    never the overall state. No timestamp or report digest authenticates data.
    """
    out = _envelope()
    if environment != "synthetic":
        out["reason"] = "environment-not-approved"
        return out
    try:
        out["observedAt"] = _utc(now)
        # Bound local structured fixture size (not a hardened untrusted JSON parser).
        encoded = json.dumps([config, catalog, ledger, observation, candidates, run_id, run_attempt],
                             ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(encoded) > MAX_INPUT_BYTES:
            raise ValueError("size")
        ids = _inventory(config)
        if (not isinstance(candidates, dict) or set(candidates) - set(ids)
                or not isinstance(catalog, dict) or type(catalog.get("schemaVersion")) is not int
                or catalog["schemaVersion"] != 1 or not isinstance(catalog.get("apps"), dict)
                or set(catalog["apps"]) - set(ids)
                or (observation is not None and (not isinstance(observation, dict)
                    or not isinstance(observation.get("apps"), dict) or set(observation["apps"]) - set(ids)
                    or type(observation.get("schemaVersion")) is not int))):
            raise ValueError("inventory")
        delivery = inspect_delivery(catalog, ledger, observation, run_id, run_attempt, now)
        if (delivery.get("authorization") is not False or delivery.get("deliveryConfirmed") is not False
                or delivery.get("deploymentVerified") is not False or set(delivery.get("apps", {})) != set(ids)):
            raise ValueError("delivery inventory")
        public, operator = [], []
        for slug, app_id in sorted(ids.items()):
            identity = {"slug": slug, "appStoreId": app_id}
            pub = _public(slug, app_id, catalog, observation, run_id, run_attempt, now)
            public.append({"app": identity.copy(), "publicRelease": pub,
                           "webDeployment": _status("UNKNOWN", "no-deployment-evidence")})
            row = delivery["apps"][slug]
            reason = row.get("reason")
            news = _status(_state(row.get("status"), NEWS_STATES), reason if isinstance(reason, str) and reason in NEWS_REASONS else "unrecognized-diagnostic")
            operator.append({"app": identity.copy(), "publicationValidator": _candidate(app_id, candidates.get(slug), now),
                             "newsDelivery": news, "deliveryConfirmed": False,
                             "webDeployment": _status("UNKNOWN", "no-deployment-evidence"),
                             "privacyAcceptance": _status("UNKNOWN", "manual-review-required")})
        out["publicPreview"], out["operatorPreview"] = public, operator
        if len(json.dumps(out, ensure_ascii=True, allow_nan=False).encode()) > MAX_OUTPUT_BYTES:
            raise ValueError("output size")
        return out
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        out["reason"] = "invalid-or-oversized-fixture"
        out["publicPreview"], out["operatorPreview"] = [], []
        return out
