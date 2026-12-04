import copy
import json
import unittest
from datetime import datetime, timezone, timedelta
from news_delivery_monitor import inspect_delivery, inspect_ack, inspect_receipt_recovery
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

class ReceiptRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.target={k:NEW[k] for k in ("version","date")}
        self.record={"last":BASELINES[SLUG].copy(),"pending":self.target.copy()}
        self.chat=-1001234567890
        self.text="Synthetic fixture only"
        self.start=NOW-timedelta(seconds=5)
        self.message={"chat":{"id":self.chat,"type":"channel"},"message_id":7,
                      "date":int((NOW-timedelta(seconds=2)).timestamp()),"text":self.text}
    def ack(self, message=None, chat=None, text=None, start=None, end=None):
        return inspect_ack(self.message if message is None else message,
                           self.chat if chat is None else chat,
                           self.text if text is None else text,
                           self.start if start is None else start,
                           NOW if end is None else end)
    def recovery(self, label, record=None, target=None):
        r=inspect_receipt_recovery(self.record if record is None else record,
                                   self.target if target is None else target,label,NOW)
        for key in ("authorization","deliveryConfirmed","resendAllowed","finalizeAllowed","clearPendingAllowed"):
            self.assertIs(r[key],False)
        return r
    def test_ack_match_not_durable_receipt(self):
        r=self.ack()
        self.assertEqual(r["status"],"PENDING")
        self.assertFalse(r["authorization"])
        self.assertFalse(r["deliveryConfirmed"])
    def test_wrong_channel_or_type(self):
        for chat in ({"id":-1001,"type":"channel"},{"id":self.chat,"type":"private"},{"id":str(self.chat),"type":"channel"}):
            self.assertEqual(self.ack(dict(self.message,chat=chat))["status"],"HOLD")
    def test_message_id_strict(self):
        for mid in (0,-1,True,"7",None,2**63):
            self.assertEqual(self.ack(dict(self.message,message_id=mid))["reason"],"invalid-message-id")
    def test_ack_content_exact(self):
        self.assertEqual(self.ack(dict(self.message,text="Changed"))["reason"],"message-content-mismatch")
    def test_ack_time_bounds(self):
        for date in (int(self.start.timestamp())-1,int(NOW.timestamp())+1):
            self.assertEqual(self.ack(dict(self.message,date=date))["reason"],"server-time-outside-request-window")
        for date in (True,0,"123",None):
            self.assertEqual(self.ack(dict(self.message,date=date))["status"],"HOLD")
    def test_bad_expected_context(self):
        for chat in (1,True,str(self.chat)):
            self.assertEqual(self.ack(chat=chat)["status"],"HOLD")
        self.assertEqual(self.ack(start=NOW+timedelta(seconds=1))["status"],"HOLD")
        self.assertEqual(self.ack(start=NOW.replace(tzinfo=None))["status"],"HOLD")
        self.assertEqual(self.ack(text="x"*4097)["status"],"HOLD")
    def test_ack_redacted_and_immutable(self):
        before=copy.deepcopy(self.message)
        r=self.ack(dict(self.message,extra="SECRET-FIXTURE"))
        self.assertEqual(before,self.message)
        for value in (str(self.chat),self.text,"SECRET-FIXTURE"):
            self.assertNotIn(value,json.dumps(r))
    def test_lost_ack_and_store_outage(self):
        for label in ("ABSENT","UNAVAILABLE"):
            self.assertEqual(self.recovery(label)["status"],"UNCERTAIN")
    def test_receipt_saved_finalize_lost(self):
        self.assertEqual(self.recovery("MATCHED")["reason"],"owner-review-finalization-only")
    def test_finalize_readback_matching_not_live_confirmation(self):
        self.record={"last":self.target.copy(),"pending":None}
        self.assertEqual(self.recovery("MATCHED")["status"],"PENDING")
        self.assertEqual(self.recovery("ABSENT")["status"],"UNKNOWN")
    def test_conflicting_receipt(self):
        self.assertEqual(self.recovery("CONFLICT")["status"],"HOLD")
    def test_lost_reservation_push(self):
        self.record["pending"]=None
        self.assertEqual(self.recovery("ABSENT")["status"],"UNKNOWN")
        self.assertEqual(self.recovery("MATCHED")["reason"],"receipt-without-matching-ledger-state")
    def test_other_reservation(self):
        self.record["pending"]={"version":"1.16.0","date":NEW["date"]}
        self.assertEqual(self.recovery("MATCHED")["reason"],"different-reservation")
    def test_invalid_reservation_and_bad_input(self):
        self.record["pending"]=self.record["last"].copy()
        self.assertEqual(self.recovery("MATCHED")["reason"],"invalid-reservation")
        self.assertEqual(self.recovery("unrecognized")["status"],"HOLD")
    def test_historical_target(self):
        self.record={"last":{"version":"1.16.0","date":"2026-12-04T07:00:00Z"},"pending":None}
        self.assertEqual(self.recovery("MATCHED")["reason"],"historical-or-conflicting-target")
    def test_recovery_redacted_and_immutable(self):
        before=copy.deepcopy((self.record,self.target))
        r=self.recovery("MATCHED")
        self.assertEqual((self.record,self.target),before)
        self.assertNotIn(self.target["version"],json.dumps(r))

if __name__=="__main__":
    unittest.main()
