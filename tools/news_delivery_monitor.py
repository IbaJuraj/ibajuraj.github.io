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


def inspect_ack(message, expected_channel_id, expected_text, request_started, response_observed):
    """Pure check of an already received Bot API Message; never a durable receipt.

    Expected destination must be independently pinned by a future authorized
    runner, not copied from the response. Datetimes are trusted caller
    observations; Telegram date is a whole-second Unix timestamp.
    """
    def hold(reason):
        return outcome("HOLD", reason, authorization=False, deliveryConfirmed=False)
    try:
        if (type(expected_channel_id) is not int or expected_channel_id >= 0
                or not isinstance(expected_text, str) or not expected_text.strip()
                or len(expected_text.encode("utf-16-le")) // 2 > 4096
                or not isinstance(request_started, datetime)
                or not isinstance(response_observed, datetime)
                or request_started.tzinfo is None or response_observed.tzinfo is None
                or response_observed < request_started):
            return hold("invalid-expected-context")
        if not isinstance(message, dict):
            return hold("missing-message-ack")
        chat = message.get("chat")
        if (not isinstance(chat, dict) or type(chat.get("id")) is not int
                or chat["id"] != expected_channel_id or chat.get("type") != "channel"):
            return hold("destination-mismatch")
        mid, sent = message.get("message_id"), message.get("date")
        if type(mid) is not int or mid <= 0 or mid > 2**63-1:
            return hold("invalid-message-id")
        if type(sent) is not int or sent <= 0:
            return hold("invalid-server-time")
        # Reject events outside the actual request window, allowing only
        # whole-second truncation. No arbitrary clock-skew allowance.
        if not int(request_started.timestamp()) <= sent <= int(response_observed.timestamp()):
            return hold("server-time-outside-request-window")
        if message.get("text") != expected_text:
            return hold("message-content-mismatch")
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError):
        return hold("invalid-ack-evidence")
    return outcome("PENDING", "ack-fields-match-durable-receipt-not-established",
                   authorization=False, deliveryConfirmed=False)


def inspect_receipt_recovery(record, target, receipt_observation, now=None):
    """Offline decision rehearsal for one app's EXISTING ledger record.

    receipt_observation is an internal scenario label, NOT a receipt schema,
    authentication proof, transport or a live write authorization. A future
    authorized adapter must establish exact receipt identity/integrity itself.
    Even matching evidence requires owner review; no action is executable here.
    """
    def report(status, reason):
        return outcome(status, reason, authorization=False, deliveryConfirmed=False,
                       resendAllowed=False, finalizeAllowed=False, clearPendingAllowed=False)
    now = now or datetime.now(timezone.utc)
    try:
        if (not isinstance(now, datetime) or now.tzinfo is None
                or not isinstance(record, dict) or set(record) != {"last", "pending"}
                or receipt_observation not in ("MATCHED", "ABSENT", "UNAVAILABLE", "CONFLICT")):
            return report("HOLD", "invalid-recovery-input")
        last, wanted = release_identity(record["last"]), release_identity(target)
        if last[1] > now or wanted[1] > now:
            return report("HOLD", "future-release-identity")
        pending = record["pending"]
        if pending is not None:
            reserved = release_identity(pending)
            if reserved[0] <= last[0] or reserved[1] <= last[1] or reserved[1] > now:
                return report("HOLD", "invalid-reservation")
            if pending != target:
                return report("HOLD", "different-reservation")
            if receipt_observation == "CONFLICT":
                return report("HOLD", "receipt-conflict")
            if receipt_observation == "MATCHED":
                return report("HOLD", "owner-review-finalization-only")
            return report("UNCERTAIN", "reservation-without-verified-receipt")
        if receipt_observation == "CONFLICT":
            return report("HOLD", "receipt-conflict")
        if record["last"] == target:
            if receipt_observation == "MATCHED":
                return report("PENDING", "matching-scenario-requires-authenticated-readback")
            return report("UNKNOWN", "floor-without-verified-receipt")
        if wanted[0] <= last[0] or wanted[1] <= last[1]:
            return report("HOLD", "historical-or-conflicting-target")
        if receipt_observation == "MATCHED":
            return report("HOLD", "receipt-without-matching-ledger-state")
        # A lost reservation write or missing receipt cannot grant permission.
        return report("UNKNOWN", "no-matching-reservation-or-receipt")
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return report("HOLD", "invalid-recovery-input")
