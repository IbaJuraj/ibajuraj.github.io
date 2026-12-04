import copy
import json
import unittest
from datetime import datetime, timezone, timedelta
from news_delivery_monitor import inspect_delivery
from telegram_release import APPS, BASELINES
from public_release_observation import observation, stamp

SLUG = "jurajcalc"
NOW = datetime(2026, 12, 4, 8, tzinfo=timezone.utc)
NEW = {"version": "1.15.0", "date": "2026-12-04T06:00:00Z", "notes": "Synthetic notes"}
RUN = "123"
ATTEMPT = "1"

def fixture():
    state = {"schemaVersion": 1, "apps": {k: {"last": v.copy(), "pending": None} for k, v in BASELINES.items()}}
    catalog = {"schemaVersion": 1, "apps": {k: {"id": APPS[k][0], "locales": {"sk": v.copy()}}
                                          for k, v in BASELINES.items()}}
    catalog["apps"][SLUG]["locales"]["sk"] = NEW.copy()
    catalog["apps"][SLUG]["verifiedLocalizations"] = {"sk": {NEW["version"]: dict(NEW, source="app-store-connect", language="sk")}}
    obs = observation(RUN, ATTEMPT, {SLUG: stamp(APPS[SLUG][0], NEW, NOW)})
    return catalog, state, obs

class Tests(unittest.TestCase):
    def inspect(self, data, state, obs=None, attempt=ATTEMPT):
        return inspect_delivery(data, state, obs, RUN, attempt, NOW)
    def row(self, data, state, obs=None, attempt=ATTEMPT):
        return self.inspect(data, state, obs, attempt)["apps"][SLUG]
    def test_candidate_not_delivery_or_deployment(self):
        c,s,o=fixture()
        r=self.inspect(c,s,o)
        self.assertEqual(r["apps"][SLUG]["status"],"PENDING")
        self.assertFalse(r["authorization"])
        self.assertFalse(r["deliveryConfirmed"])
        self.assertFalse(r["deploymentVerified"])
    def test_existing_floor_not_receipt(self):
        c,s,o=fixture()
        s["apps"][SLUG]["last"]={k:NEW[k] for k in ("version","date")}
        self.assertEqual(self.row(c,s,o)["reason"],"ledger-floor-without-receipt")
    def test_pending_blocks_recovery(self):
        c,s,o=fixture()
        s["apps"][SLUG]["pending"]={k:NEW[k] for k in ("version","date")}
        r=self.row(c,s,o)
        self.assertEqual(r["status"],"UNCERTAIN")
        self.assertEqual(r["recovery"],"owner-reconciliation-required")
    def test_other_app_isolated(self):
        c,s,o=fixture()
        s["apps"]["lexdrive"]["pending"]={"version":"99.0.0","date":NEW["date"]}
        r=self.inspect(c,s,o)
        self.assertEqual(r["apps"]["lexdrive"]["status"],"UNCERTAIN")
        self.assertEqual(r["apps"][SLUG]["status"],"PENDING")
        self.assertEqual(r["status"],"HOLD")
    def test_invalid_pending(self):
        c,s,o=fixture()
        s["apps"][SLUG]["pending"]=BASELINES[SLUG].copy()
        self.assertEqual(self.row(c,s,o)["reason"],"invalid-reservation")
    def test_missing_observation(self):
        c,s,o=fixture()
        self.assertEqual(self.row(c,s)["status"],"UNKNOWN")
    def test_stale_and_future_observation(self):
        for delta in (-3601,1):
            c,s,o=fixture()
            o["apps"][SLUG]["observedAt"]=(NOW+timedelta(seconds=delta)).isoformat()
            self.assertEqual(self.row(c,s,o)["status"],"HOLD")
    def test_other_attempt(self):
        c,s,o=fixture()
        self.assertEqual(self.row(c,s,o,"2")["status"],"HOLD")
    def test_unverified_content(self):
        c,s,o=fixture()
        del c["apps"][SLUG]["verifiedLocalizations"]
        self.assertEqual(self.row(c,s,o)["reason"],"release-content-not-verified")
    def test_wrong_identity(self):
        c,s,o=fixture()
        c["apps"][SLUG]["id"]=1
        self.assertEqual(self.row(c,s,o)["reason"],"app-identity-mismatch")
    def test_date_version_drift(self):
        c,s,o=fixture()
        c["apps"][SLUG]["locales"]["sk"]["date"]=BASELINES[SLUG]["date"]
        self.assertEqual(self.row(c,s,o)["reason"],"catalog-ledger-drift")
    def test_rollback_floor(self):
        c,s,o=fixture()
        s["apps"][SLUG]["last"]={"version":"0.0.1","date":"2000-01-01T00:00:00Z"}
        self.assertEqual(self.row(c,s,o)["reason"],"invalid-ledger-floor")
    def test_future_release(self):
        c,s,o=fixture()
        c["apps"][SLUG]["locales"]["sk"]["date"]="2099-01-01T00:00:00Z"
        self.assertEqual(self.row(c,s,o)["reason"],"future-release-date")
    def test_inventory_and_schema(self):
        c,s,o=fixture()
        c["apps"]["private-fixture"]={}
        self.assertEqual(self.inspect(c,s,o)["apps"],{})
        c,s,o=fixture()
        s["schemaVersion"]=True
        self.assertEqual(self.inspect(c,s,o)["status"],"HOLD")
    def test_malformed_app_isolated(self):
        c,s,o=fixture()
        s["apps"]["lexdrive"]["last"]=None
        r=self.inspect(c,s,o)
        self.assertEqual(r["apps"]["lexdrive"]["status"],"HOLD")
        self.assertEqual(r["apps"][SLUG]["status"],"PENDING")
    def test_readonly_and_redacted(self):
        c,s,o=fixture()
        c["apps"][SLUG]["privateFixture"]="SECRET-FIXTURE"
        before=copy.deepcopy((c,s,o))
        r=self.inspect(c,s,o)
        self.assertEqual((c,s,o),before)
        rendered=json.dumps(r)
        self.assertNotIn("SECRET-FIXTURE",rendered)
        self.assertNotIn(NEW["notes"],rendered)
        self.assertNotIn(str(APPS[SLUG][0]),rendered)
if __name__=="__main__":
    unittest.main()
