import copy
import json
import unittest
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
        self.assertEqual(text, "Strážca Termínov 1.62.0\n\n• Tachometer\n• Kniha jázd")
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
        deliver(st, SLUG, release, message, lambda s, m: events.append(copy.deepcopy(s)), lambda t: events.append(t))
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
                self.assertEqual(message, name + " 99.0.0\n\n• Nová funkcia")
                events = []
                deliver(st, slug, release, message,
                        lambda s, m: events.append(copy.deepcopy(s)), lambda t: events.append(t))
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

if __name__ == "__main__":
    unittest.main()
