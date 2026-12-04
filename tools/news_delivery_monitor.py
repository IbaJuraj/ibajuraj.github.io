"""NEWS-03/04 candidate: offline diagnostics, not a send or recovery authority.

Inputs are existing schema-1 catalog/ledger and optional same-run observation.
No I/O, network, mutation, credential use, receipt inference or public export.
Caller must authenticate all inputs and establish live deployment separately.
"""
from datetime import datetime, timezone
from telegram_release import APPS, BASELINES, candidate, timestamp, version_key
from public_release_observation import require_current

def outcome(status, reason, **details):
    return {"status": status, "reason": reason, **details}

def release_identity(record):
    if not isinstance(record, dict):
        raise ValueError("Invalid release identity")
    version, date = record["version"], record["date"]
    if not isinstance(version, str) or len(version) > 40 or not isinstance(date, str) or len(date) > 64:
        raise ValueError("Invalid release identity")
    return version_key(version), timestamp(date)

def classify(catalog, state, slug, observation, run_id, run_attempt, now):
    record = state["apps"][slug]
    floor = release_identity(record["last"])
    minimum = release_identity(BASELINES[slug])
    if floor[0] < minimum[0] or floor[1] < minimum[1] or floor[1] > now:
        return outcome("HOLD", "invalid-ledger-floor")
    pending = record["pending"]
    if pending is not None:
        reserved = release_identity(pending)
        if reserved[0] <= floor[0] or reserved[1] <= floor[1] or reserved[1] > now:
            return outcome("HOLD", "invalid-reservation")
        # A reservation cannot establish whether Telegram accepted the request.
        return outcome("UNCERTAIN", "reservation-unresolved", recovery="owner-reconciliation-required")
    app = catalog["apps"].get(slug, {})
    if app.get("id") != APPS[slug][0]:
        return outcome("HOLD", "app-identity-mismatch")
    release = app.get("locales", {}).get("sk")
    if release is None:
        return outcome("UNKNOWN", "public-catalog-missing")
    current = release_identity(release)
    if current[1] > now:
        return outcome("HOLD", "future-release-date")
    if current[0] < floor[0] or current[1] < floor[1] or ((current[0] == floor[0]) != (current[1] == floor[1])):
        return outcome("HOLD", "catalog-ledger-drift")
    if current == floor:
        # Even a higher historical floor is not a message receipt.
        return outcome("UNKNOWN", "ledger-floor-without-receipt", historical=True)
    try:
        selected = candidate(catalog, state, slug)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return outcome("HOLD", "release-content-not-verified")
    if selected is None:
        return outcome("HOLD", "candidate-inconsistent")
    if observation is None:
        return outcome("UNKNOWN", "current-public-observation-missing")
    try:
        require_current(observation, slug, APPS[slug][0], selected[0], run_id, run_attempt, now)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return outcome("HOLD", "current-public-observation-invalid")
    return outcome("PENDING", "verified-candidate-deployment-and-receipt-not-established")

def inspect_delivery(catalog, state, observation=None, run_id=None, run_attempt=None, now=None):
    """Report only allowlisted app codes and reasons; never expose text/IDs/URLs."""
    now = now or datetime.now(timezone.utc)
    result = {"scope": "offline-delivery-diagnostics", "authorization": False,
              "deliveryConfirmed": False, "deploymentVerified": False, "apps": {}}
    try:
        if (now.tzinfo is None or not isinstance(catalog, dict) or not isinstance(state, dict)
                or type(catalog.get("schemaVersion")) is not int or catalog["schemaVersion"] != 1
                or type(state.get("schemaVersion")) is not int or state["schemaVersion"] != 1
                or not isinstance(catalog.get("apps"), dict) or not isinstance(state.get("apps"), dict)
                or set(state["apps"]) != set(APPS) or set(catalog["apps"]) - set(APPS)):
            raise ValueError("Unsupported inventory")
    except (ValueError, KeyError, TypeError, AttributeError):
        result.update(status="HOLD", reason="invalid-inventory-or-schema")
        return result
    for slug in APPS:
        try:
            result["apps"][slug] = classify(catalog, state, slug, observation, run_id, run_attempt, now)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            result["apps"][slug] = outcome("HOLD", "invalid-app-evidence")
    statuses = {row["status"] for row in result["apps"].values()}
    result["status"] = "HOLD" if statuses & {"HOLD", "UNCERTAIN"} else "UNKNOWN" if "UNKNOWN" in statuses else "PENDING"
    return result
