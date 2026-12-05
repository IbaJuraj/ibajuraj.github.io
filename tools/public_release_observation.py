"""Run-local public release observation; not a substitute for ASC locale provenance."""
from datetime import datetime, timezone

def observation(run_id, run_attempt, apps):
    return {"schemaVersion": 1, "source": "itunes-public-sk",
            "runId": str(run_id), "runAttempt": str(run_attempt), "apps": apps}

def stamp(app_id, release, now=None):
    now = now or datetime.now(timezone.utc)
    date = datetime.fromisoformat(release["date"].replace("Z", "+00:00"))
    if now.tzinfo is None or date.tzinfo is None or date > now:
        raise ValueError("Invalid public observation time")
    return {"appStoreId": app_id, "version": release["version"],
            "date": release["date"], "observedAt": now.isoformat()}

def require_current(evidence, slug, app_id, release, run_id, run_attempt, now=None):
    now = now or datetime.now(timezone.utc)
    if (not run_id or not run_attempt or evidence.get("schemaVersion") != 1
            or evidence.get("source") != "itunes-public-sk"
            or evidence.get("runId") != str(run_id)
            or evidence.get("runAttempt") != str(run_attempt)):
        raise ValueError("Public release observation missing or from another run")
    item = evidence.get("apps", {}).get(slug, {})
    if (item.get("appStoreId"), item.get("version"), item.get("date")) != (
            app_id, release["version"], release["date"]):
        raise ValueError("Public release not observed in this run")
    observed = datetime.fromisoformat(item["observedAt"].replace("Z", "+00:00"))
    release_date = datetime.fromisoformat(release["date"].replace("Z", "+00:00"))
    if (now.tzinfo is None or observed.tzinfo is None or release_date.tzinfo is None
            or release_date > observed or not 0 <= (now - observed).total_seconds() <= 3600):
        raise ValueError("Public release observation stale or invalid")
