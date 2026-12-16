import copy
import json
import unittest
from unittest.mock import patch, Mock
import telegram_release as release_module
from telegram_release import candidate, deliver, BASELINE, BASELINES, APPS, ROOT, STATE, version_key, timestamp

SLUG = "strazca-terminov"
NEW = {"version": "1.62.0", "date": "2026-11-28T12:00:00Z", "notes": "• Tachometer\n• Kniha jázd"}
def state():
    return {"schemaVersion": 1, "apps": {SLUG: {"last": BASELINE.copy(), "pending": None}}}
def verified(release):
    return {"sk": {release["version"]: dict(release, source="app-store-connect", language="sk")}}
def catalog(release=NEW):
    return {"schemaVersion": 1, "apps": {SLUG: {"id": 6779741336, "locales": {"sk": release.copy()}, "verifiedLocalizations": verified(release)},
            "lexdrive": {"id": 6794546464, "locales": {"sk": NEW.copy()}}}}

class Tests(unittest.TestCase):
    def test_format(self):
        release, text = candidate(catalog(), state(), SLUG)
        self.assertEqual(text, "Strážca Termínov 1.62.0\n\n• Tachometer\n• Kniha jázd\n\nApp Store: https://apps.apple.com/sk/app/id6779741336\nWeb: https://ibajuraj.github.io/apps/strazca-terminov/")
        self.assertEqual(release["version"], "1.62.0")
    def test_baseline_and_rollback(self):
        self.assertIsNone(candidate(catalog(dict(BASELINE, notes="old")), state(), SLUG))
        self.assertIsNone(candidate(catalog(dict(NEW, version="1.60.0")), state(), SLUG))
        self.assertIsNone(candidate(catalog(dict(NEW, date=BASELINE["date"])), state(), SLUG))
    def test_missing_notes_and_limit(self):
        for notes in ("", " ", "x" * 4097):
            with self.assertRaises(ValueError):
                candidate(catalog(dict(NEW, notes=notes)), state(), SLUG)
    def test_no_locale_fallback(self):
        data = catalog()
        data["apps"][SLUG]["locales"] = {"cs": NEW}
        with self.assertRaises(ValueError):
            candidate(data, state(), SLUG)
    def test_id(self):
        data = catalog()
        data["apps"][SLUG]["id"] = 0
        with self.assertRaises(ValueError):
            candidate(data, state(), SLUG)
    def test_delivery_and_duplicate(self):
        st, events = state(), []
        release, message = candidate(catalog(), st, SLUG)
        deliver(st, SLUG, release, message, lambda s, m: events.append(copy.deepcopy(s)), lambda t: (events.append(t), 42)[1])
        self.assertEqual(events[0]["apps"][SLUG]["pending"], release)
        self.assertEqual(events[1], message)
        self.assertIsNone(events[2]["apps"][SLUG]["pending"])
        self.assertEqual(events[2]["apps"][SLUG]["last"], release)
        self.assertIsNone(candidate(catalog(), st, SLUG))
    def test_failed_reservation_prevents_send(self):
        st, events = state(), []
        release, message = candidate(catalog(), st, SLUG)
        def fail(*args): raise RuntimeError()
        with self.assertRaises(RuntimeError):
            deliver(st, SLUG, release, message, fail, events.append)
        self.assertEqual(events, [])
    def test_ambiguous_send_blocks_retry(self):
        st, durable = state(), []
        release, message = candidate(catalog(), st, SLUG)
        def fail(text): raise RuntimeError()
        with self.assertRaises(RuntimeError):
            deliver(st, SLUG, release, message, lambda s, m: durable.append(copy.deepcopy(s)), fail)
        with self.assertRaises(ValueError):
            candidate(catalog(), durable[-1], SLUG)
    def test_failed_confirmation_blocks_retry(self):
        st, durable = state(), []
        release, message = candidate(catalog(), st, SLUG)
        def persist(s, m):
            if durable: raise RuntimeError()
            durable.append(copy.deepcopy(s))
        with self.assertRaises(RuntimeError):
            deliver(st, SLUG, release, message, persist, lambda t: 42)
        with self.assertRaises(ValueError):
            candidate(catalog(), durable[-1], SLUG)


    def test_all_apps_have_independent_baselines(self):
        for slug, (app_id, name) in APPS.items():
            with self.subTest(slug=slug):
                baseline = BASELINES[slug]
                st = {"schemaVersion": 1, "apps": {k: {"last": v.copy(), "pending": None}
                      for k, v in BASELINES.items()}}
                before = copy.deepcopy(st)
                data = {"schemaVersion": 1, "apps": {slug: {"id": app_id, "locales": {
                    "sk": dict(baseline, notes="old")}}}}
                self.assertIsNone(candidate(data, st, slug))
                data["apps"][slug]["locales"]["sk"] = dict(NEW, version="99.0.0",
                    date="2099-01-01T00:00:00Z", notes="• Nová funkcia")
                data["apps"][slug]["verifiedLocalizations"] = verified(data["apps"][slug]["locales"]["sk"])
                release, message = candidate(data, st, slug)
                self.assertEqual(message, name + f" 99.0.0\n\n• Nová funkcia\n\nApp Store: https://apps.apple.com/sk/app/id{app_id}\nWeb: https://ibajuraj.github.io/apps/{slug}/")
                events = []
                deliver(st, slug, release, message,
                        lambda s, m: events.append(copy.deepcopy(s)), lambda t: (events.append(t), 42)[1])
                self.assertEqual(events[0]["apps"][slug]["pending"], release)
                self.assertIsNone(candidate(data, st, slug))
                for other in APPS.keys() - {slug}:
                    self.assertEqual(st["apps"][other], before["apps"][other])

    def test_pending_app_does_not_change_other_candidate(self):
        st = {"schemaVersion": 1, "apps": {k: {"last": v.copy(), "pending": None}
              for k, v in BASELINES.items()}}
        st["apps"]["jurajcalc"]["pending"] = {"version": "1.15.0", "date": "2026-12-01T12:00:00Z"}
        with self.assertRaises(ValueError):
            candidate(catalog(), st, "jurajcalc")
        self.assertIsNotNone(candidate(catalog(), st, SLUG))

    def test_baseline_floor_is_per_app(self):
        for slug, (app_id, _) in APPS.items():
            with self.subTest(slug=slug):
                st = {"schemaVersion": 1, "apps": {slug: {"last": {
                    "version": "0.0.1", "date": "2000-01-01T00:00:00Z"}, "pending": None}}}
                data = {"schemaVersion": 1, "apps": {slug: {"id": app_id, "locales": {"sk": NEW}}}}
                with self.assertRaises(ValueError):
                    candidate(data, st, slug)

    def test_unverified_or_wrong_locale_holds_new_release(self):
        for change in (None, {"language": "en"}, {"version": "1.61.0"}, {"date": "2026-10-01T00:00:00Z"}):
            data = catalog()
            app = data["apps"][SLUG]
            if change is None:
                del app["verifiedLocalizations"]
            else:
                app["verifiedLocalizations"]["sk"][NEW["version"]].update(change)
            with self.assertRaises(ValueError):
                candidate(data, state(), SLUG)
        data = catalog()
        data["apps"][SLUG]["locales"]["sk"]["notes"] = "English fallback"
        self.assertIn("Tachometer", candidate(data, state(), SLUG)[1])

    def test_committed_inventory_matches_public_config(self):
        cfg = json.loads((ROOT / "assets/appstore/config.json").read_text())
        st = json.loads(STATE.read_text())
        self.assertEqual(APPS, {a["slug"]: (a["id"], a["name"]) for a in cfg["apps"]})
        self.assertEqual(set(st["apps"]), set(BASELINES))
        for slug, record in st["apps"].items():
            self.assertGreaterEqual(version_key(record["last"]["version"]), version_key(BASELINES[slug]["version"]))
            self.assertGreaterEqual(timestamp(record["last"]["date"]), timestamp(BASELINES[slug]["date"]))


    def test_reconciled_calculator_release_is_not_resent(self):
        # The production ledger already recorded this public release. Keep its
        # floor even though exact Slovak metadata for it still needs ASC review.
        st = json.loads(STATE.read_text())
        recorded = {"version": "1.15.0", "date": "2026-12-04T13:50:39Z"}
        last = st["apps"]["jurajcalc"]["last"]
        self.assertGreaterEqual(version_key(last["version"]), version_key(recorded["version"]))
        self.assertGreaterEqual(timestamp(last["date"]), timestamp(recorded["date"]))
        snapshot = {"schemaVersion": 1, "apps": {"jurajcalc": {
            "id": APPS["jurajcalc"][0], "locales": {"sk": dict(recorded, notes="unverified storefront fallback")},
            "verifiedLocalizations": {"sk": {"1.14.0": {
                "source": "app-store-connect", "language": "sk", "version": "1.14.0",
                "date": "2026-09-05T01:33:49Z", "notes": "historical exact notes"}}}}}}
        # Never clear the real ledger; use a synthetic copy for the pure test.
        copy_state = json.loads(json.dumps(st))
        copy_state["apps"]["jurajcalc"]["pending"] = None
        before = json.dumps(copy_state, sort_keys=True)
        self.assertIsNone(candidate(snapshot, copy_state, "jurajcalc"))
        self.assertEqual(json.dumps(copy_state, sort_keys=True), before)
        # A later version without exact current Slovak evidence still holds.
        snapshot["apps"]["jurajcalc"]["locales"]["sk"] = {
            "version": "9999.0.0", "date": "2099-01-01T00:00:00Z", "notes": "unverified"}
        with self.assertRaises(ValueError):
            candidate(snapshot, copy_state, "jurajcalc")

class ProductionSafetyTests(unittest.TestCase):
    CHAT = -1001234567890
    BOT = 123456
    def destination_responses(self):
        return [
            {"type": "channel", "id": self.CHAT, "username": "IbaJurajAppsNews"},
            {"is_bot": True, "id": self.BOT},
            {"status": "administrator", "can_post_messages": True, "user": {"id": self.BOT}},
        ]

    def test_channel_check_is_read_only_and_resolves_numeric_id(self):
        for configured in ("@IbaJurajAppsNews", str(self.CHAT)):
            with self.subTest(configured=configured), patch.object(release_module, "api", side_effect=self.destination_responses()) as call:
                self.assertEqual(release_module.production_destination("fixture", configured), self.CHAT)
                self.assertEqual([c.args[1] for c in call.call_args_list], ["getChat", "getMe", "getChatMember"])
                self.assertEqual(call.call_args_list[-1].args[2], {"chat_id": self.CHAT, "user_id": self.BOT})

    def test_wrong_channel_and_config_hold(self):
        for idx, change, configured in (
            (0, {"username": "OtherChannel"}, str(self.CHAT)),
            (0, {"type": "private"}, str(self.CHAT)),
            (0, {"id": -100999}, str(self.CHAT)),
            (0, {"id": True}, str(self.CHAT)),
            (0, {}, "@OtherChannel"),
        ):
            responses = self.destination_responses()
            responses[idx].update(change)
            with self.subTest(change=change), patch.object(release_module, "api", side_effect=responses) as call:
                with self.assertRaises(ValueError):
                    release_module.production_destination("fixture", configured)
                self.assertEqual(call.call_count, 1)

    def test_missing_bot_posting_rights_hold(self):
        for idx, change in (
            (1, {"is_bot": False}), (1, {"id": True}),
            (2, {"status": "member"}), (2, {"can_post_messages": False}),
            (2, {"user": {"id": 999}}),
        ):
            responses = self.destination_responses()
            responses[idx].update(change)
            with self.subTest(change=change), patch.object(release_module, "api", side_effect=responses):
                with self.assertRaises(ValueError):
                    release_module.production_destination("fixture", str(self.CHAT))

    def test_exact_delivery_confirmation(self):
        message = "Skúšobný text"
        with patch.object(release_module, "api", return_value={"message_id": 42, "chat": {"id": self.CHAT}, "text": message}) as call:
            self.assertEqual(release_module.send("fixture", self.CHAT, message), 42)
            self.assertEqual(call.call_args.args[2]["chat_id"], self.CHAT)
            self.assertEqual(call.call_args.args[2]["text"], message)

    def test_mismatched_confirmation_holds_reservation(self):
        for change in ({"message_id": True}, {"message_id": 0}, {"chat": {"id": -999}}, {"chat": None}, {"text": "Other"}):
            st, durable = state(), []
            release, message = candidate(catalog(), st, SLUG)
            response = {"message_id": 42, "chat": {"id": self.CHAT}, "text": message}
            response.update(change)
            with self.subTest(change=change), patch.object(release_module, "api", return_value=response):
                with self.assertRaises(RuntimeError):
                    deliver(st, SLUG, release, message, lambda s, m: durable.append(copy.deepcopy(s)),
                            lambda t: release_module.send("fixture", self.CHAT, t))
                self.assertEqual(len(durable), 1)
                self.assertEqual(durable[-1]["apps"][SLUG]["pending"], release)
                with self.assertRaises(ValueError):
                    candidate(catalog(), durable[-1], SLUG)

    def test_missing_ack_does_not_finalize(self):
        for ack in (None, False, True, 0, -1):
            st, durable = state(), []
            release, message = candidate(catalog(), st, SLUG)
            with self.subTest(ack=ack), self.assertRaises(RuntimeError):
                deliver(st, SLUG, release, message, lambda s, m: durable.append(copy.deepcopy(s)), lambda t: ack)
            self.assertEqual(len(durable), 1)
            self.assertEqual(durable[0]["apps"][SLUG]["pending"], release)

    def test_public_readback_exact_and_stale(self):
        for actual, status, redirected in ((b"catalog", 200, False), (b"old", 200, False),
                                            (b"catalog", 503, False), (b"catalog", 200, True)):
            transport, response = Mock(), Mock()
            response.status = status
            response.read.return_value = actual
            response.geturl.side_effect = lambda: ("https://example.invalid/" if redirected else transport.open.call_args.args[0].full_url)
            transport.open.return_value.__enter__ = Mock(return_value=response)
            transport.open.return_value.__exit__ = Mock(return_value=False)
            with self.subTest(actual=actual, status=status, redirected=redirected):
                if actual == b"catalog" and status == 200 and not redirected:
                    release_module.verify_public_catalog(b"catalog", transport)
                else:
                    with self.assertRaises(RuntimeError):
                        release_module.verify_public_catalog(b"catalog", transport)

if __name__ == "__main__":
    unittest.main()
