import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from stage_public_site import ROOT, allowed, stage, locale_paths
from public_release_observation import observation, stamp, require_current
from publication_guidelines import RULES, report_for, warnings_for

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
    def handle_starttag(self, tag, attrs):
        self.refs.extend(v for k, v in attrs if k in ("src", "href") and v)

class Tests(unittest.TestCase):
    def test_allowed_paths(self):
        for path in ("README.md", "docs/NEWS-02.md", "tools/sync_appstore.py",
                     ".github/telegram-release-state.json", "assets/appstore/config.json",
                     "assets/private.json", "assets/appstore/verified-media/private/"+"a"*64+".png",
                     "lexdrive/legal/staging/UPLOAD_TO_GITHUB.md", "lexdrive/legal/production/packages/SK-2026.07.30-staging.1-staging.zip"):
            self.assertFalse(allowed(path), path)
        self.assertTrue(allowed(".well-known/apple-app-site-association"))
        self.assertTrue(allowed("lexdrive/legal/production/packages/SK-2026.09.01-production.1-production.lexlegal.json"))
        self.assertTrue(allowed("lexdrive/legal/staging/packages/SK-2026.07.30-staging.1-staging.zip"))
        self.assertEqual(locale_paths({"sk","es"}),{"locales/es.json","locales/privacy-es.json"})
        self.assertFalse(allowed("locales/es.json"))
        self.assertTrue(allowed("locales/es.json",{"sk","es"}))
        self.assertFalse(allowed("locales/privacy-fr.json",{"sk","es"}))
        self.assertFalse(allowed("locales/auxiliary-pending.json",{"sk","es"}))
        self.assertFalse(allowed("locales/auxiliary-source.json",{"sk","es"}))
    def test_committed_public_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"site"
            selected = stage(ROOT, out)
            self.assertEqual(set(selected), {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()})
            for page in out.rglob("*.html"):
                parser = Links()
                parser.feed(page.read_text(encoding="utf-8"))
                for ref in parser.refs:
                    u = urlsplit(ref)
                    if u.scheme or u.netloc or not u.path:
                        continue
                    target = out/u.path.lstrip("/") if u.path.startswith("/") else page.parent/u.path
                    if target.is_dir():
                        target = target/"index.html"
                    self.assertTrue(target.is_file(), (page.relative_to(out),ref))
            self.assertFalse((out/"tools").exists())
            self.assertFalse((out/".github").exists())
            self.assertFalse((out/"docs").exists())
            # Unapproved translations remain in the candidate source only.
            from language_profile import load_profile
            profile=load_profile(ROOT)["languageProfile"]
            for lang,p in profile.items():
                if lang=="sk":continue
                for prefix in ("","privacy-"):
                    self.assertEqual((out/f"locales/{prefix}{lang}.json").is_file(),p["webStatus"]=="active")
            self.assertEqual({p.name for p in (out/"locales").glob("*.json")},
                {Path(p).name for p in locale_paths({k for k,v in profile.items() if v["webStatus"]=="active"})})
            self.assertFalse((out/"locales/auxiliary-pending.json").exists())
            self.assertFalse((out/"locales/auxiliary-source.json").exists())
    def test_freshness(self):
        now = datetime(2026,12,2,12,tzinfo=timezone.utc)
        release = {"version":"1.62.0","date":"2026-11-28T12:00:00Z"}
        item = stamp(6779741336, release, now)
        evidence = observation("123", "1", {"strazca-terminov":item})
        require_current(evidence,"strazca-terminov",6779741336,release,"123","1",now)
        for ev, slug, ident, rel, run, attempt, t in [
            ({}, "strazca-terminov", 6779741336, release, "123", "1", now),
            (evidence, "lexdrive", 6779741336, release, "123", "1", now),
            (evidence, "strazca-terminov", 0, release, "123", "1", now),
            (evidence, "strazca-terminov", 6779741336, dict(release,version="1.63.0"), "123", "1", now),
            (evidence, "strazca-terminov", 6779741336, release, "124", "1", now),
            (evidence, "strazca-terminov", 6779741336, release, "123", "2", now),
            (evidence, "strazca-terminov", 6779741336, release, "123", "1", now+timedelta(seconds=3601)),
            (evidence, "strazca-terminov", 6779741336, release, "123", "1", now-timedelta(seconds=1)),
        ]:
            with self.assertRaises((ValueError, KeyError)):
                require_current(ev,slug,ident,rel,run,attempt,t)
        with self.assertRaises(ValueError):
            stamp(6779741336,dict(release,date="2027-01-01T00:00:00Z"),now)
    def test_editorial_recommendation(self):
        self.assertEqual((RULES["notes"]["recommendedBulletMin"],RULES["notes"]["recommendedBulletMax"],RULES["notes"]["maxBullets"]),(4,7,8))
        notes = "\n".join("• Test" for _ in range(7))
        self.assertEqual(report_for({"notes":notes})["recommendations"],[])
        self.assertTrue(report_for({"notes":"• Test"})["recommendations"])
        self.assertEqual(warnings_for({"notes":"• Test"}),[])
        self.assertTrue(warnings_for({"notes":"x"*401}))

if __name__ == "__main__":
    unittest.main()
