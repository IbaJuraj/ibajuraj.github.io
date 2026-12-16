#!/usr/bin/env python3
"""Check the 14-language candidate without activating public locales or contacting Apple."""
import json
import re
import unittest
from unittest.mock import patch
from pathlib import Path
import asc_localization_preview as asc
from language_profile import load_profile, validate, active_asc_languages
from stage_public_site import allowed

ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.config = load_profile(ROOT)
        self.plan = read("tools/language-candidate.json")
        self.pending = {l for l,p in self.config["languageProfile"].items() if p["webStatus"] == "pending"}

    def test_candidate_does_not_activate_public_surface(self):
        self.assertIs(self.plan["activationAuthorized"], False)
        self.assertIs(self.plan["privacyApproved"], False)
        self.assertEqual(len(self.config["languageProfile"]), 14)
        self.assertEqual(set(self.plan["storefronts"]), self.pending)
        self.assertEqual(set(active_asc_languages(self.config)), {"sk","cs","en","de","pl","hu"})
        self.assertEqual(self.plan["exactLocales"], {k:v["ascLocale"] for k,v in self.config["languageProfile"].items()})
        self.assertEqual(self.plan["storefronts"]["pt"], "br")
        self.assertEqual(self.plan["exactLocales"]["pt"], "pt-BR")
        self.assertFalse(allowed("tools/language-candidate.json"))
        self.assertFalse(allowed("tools/language-review/privacy-en.json"))
        self.assertFalse(allowed("tools/language-review/privacy-source.html.txt"))
        for lang in self.pending:
            self.assertFalse(allowed(f"locales/{lang}.json"))
            self.assertFalse(allowed(f"locales/privacy-{lang}.json"))

    def test_complete_dictionaries_and_unapproved_privacy(self):
        self.assertTrue(all(not v["missing"] for v in validate(ROOT).values()))
        en=read("locales/en.json")
        for lang in set(self.config["languageProfile"])-{"sk"}:
            d=read(f"locales/{lang}.json")
            self.assertEqual(set(d["strings"]), set(en["strings"]))
            self.assertIn("Svoje údaje máte pod kontrolou.", d["strings"])
            self.assertNotIn("Vaše údaje. Vaša kontrola.", d["strings"])
            if lang in self.pending:
                p=read(f"locales/privacy-{lang}.json")
                self.assertEqual(p["review"]["status"], "draft")
                self.assertIs(p["review"]["privacyApproved"], False)
                self.assertIs(p["review"]["translationApproved"], False)
                for card in p["cards"].values():
                    for fragment in card.get("paragraphs",[])+card.get("items",[]):
                        self.assertNotRegex(fragment, r"<(script|iframe|img|object|embed)\b|on[a-z]+\s*=",)
        self.assertIn("Svoje údaje máte pod kontrolou.",(ROOT/"index.html").read_text(encoding="utf-8"))
        self.assertIn("Kde nájdem históriu najazdených kilometrov?",(ROOT/"support.html").read_text(encoding="utf-8"))

    def test_asc_exact_locales_candidate_no_region_guess(self):
        mapping=self.plan["exactLocales"]
        release={"version":"99.0.0","date":"2026-12-01T00:00:00Z"}
        def row(code):
            return {"type":"appStoreVersionLocalizations","attributes":{"locale":code,"whatsNew":"Fixture "+code,"description":"Fixture "+code}}
        with patch.object(asc,"LANGUAGES",mapping):
            selected=asc.select_localizations([row(c) for c in mapping.values()]+[row("pt-PT"),row("en-GB")],release)
            self.assertEqual(set(selected),set(mapping))
            for lang,code in mapping.items():
                self.assertEqual(selected[lang]["notes"],"Fixture "+code)
                self.assertEqual(selected[lang]["language"],lang)
                self.assertEqual(selected[lang]["source"],"app-store-connect")
            self.assertEqual(asc.select_localizations([row("pt-PT"),row("en-GB")],release),{})
            with self.assertRaises(ValueError):
                asc.select_localizations([row("pt-BR"),row("pt-BR")],release)
        self.assertEqual(asc.LANGUAGES,active_asc_languages(self.config))

if __name__=="__main__":
    unittest.main()
