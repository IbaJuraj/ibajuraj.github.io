#!/usr/bin/env python3
"""Offline expansion acceptance. All extra registrations and approvals are disposable fixtures."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from language_profile import (
    ROOT, MAX_LANGUAGES, AUX_SOURCE, activation_identity, active_asc_languages,
    auxiliary_source, browser_projection, load_profile, observed_locale_inventory,
    privacy_source_blob, validate, web_readiness, write_browser_projections,
)
from stage_public_site import allowed, locale_paths
from asc_media_sync import capacity_plan, collect, MediaBudgetHold, MAX_BYTES, RUN_BYTES, MAX_GALLERY_IMAGES
from asc_localization_preview import PUBLIC_IDS, select_localizations, select_app_info_localizations

def put(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def disposable(root):
    (root/"assets/appstore").mkdir(parents=True)
    shutil.copyfile(ROOT/"assets/appstore/config.json",root/"assets/appstore/config.json")
    for name in ("i18n.js","link-i18n.js","privacy.html"):
        shutil.copyfile(ROOT/name,root/name)
    shutil.copytree(ROOT/"locales",root/"locales")
    return root/"assets/appstore/config.json"

def synthetic_profile(base,tag,direction="ltr"):
    return {**base,"name":"TEST "+tag,"ascLocale":tag,"webTag":tag,
            "formatLocale":tag,"appleLanguage":tag,"direction":direction,"aliases":[],
            "webStatus":"pending","storefront":None,"mappingEvidence":"disposable-test-only"}

def register_pending(cfg,code,tag,base="pt",direction="ltr",storefront="pt"):
    cfg["languageProfile"][code]=synthetic_profile(cfg["languageProfile"][base],tag,direction)
    cfg["proposedStorefronts"][code]=storefront

class LanguageExpansionTests(unittest.TestCase):
    def test_new_variant_complete_registration_generation_and_approval_boundary(self):
        with tempfile.TemporaryDirectory(prefix="language-expansion-test-") as directory:
            root=Path(directory);config_path=disposable(root)
            cfg=load_profile(root);original=set(cfg["languageProfile"])
            # Preserve the long-term test even if pt-PT is later registered for real.
            code,tag=("pt-pt","pt-PT") if "pt-pt" not in original else ("qaa-latn-001","qaa-Latn-001")
            self.assertNotIn(code,original)
            register_pending(cfg,code,tag);put(config_path,cfg)
            self.assertEqual(len(load_profile(root)["languageProfile"]),len(original)+1)
            self.assertNotIn(code,active_asc_languages(cfg))
            self.assertIn("web-dictionary",web_readiness(root)[code]["missing"])
            shutil.copyfile(root/"locales/pt.json",root/f"locales/{code}.json")
            policy=json.loads((root/"locales/privacy-pt.json").read_text(encoding="utf-8"))
            policy["review"]={"status":"draft","sourceBlob":privacy_source_blob(root/"locales/privacy-en.json"),
                              "translationApproved":False,"privacyApproved":False}
            put(root/f"locales/privacy-{code}.json",policy)
            aux=auxiliary_source(root,cfg);aux[code]=copy.deepcopy(aux["pt"]);put(root/AUX_SOURCE,aux)
            self.assertEqual(validate(root)[code]["missing"],[])
            self.assertEqual(write_browser_projections(root),[])
            self.assertFalse(allowed(f"locales/{code}.json",set(active_asc_languages(cfg))))
            self.assertFalse(allowed(AUX_SOURCE,set(active_asc_languages(cfg))))
            self.assertNotIn(code,browser_projection(cfg))
            inv=observed_locale_inventory([{"type":"appStoreVersionLocalizations","attributes":{"locale":tag}}],cfg)
            self.assertEqual(inv["observedPendingWeb"],[code])
            # Only the disposable fixture simulates a reviewed activation.
            before={p:(root/p).read_bytes() for p in ("i18n.js","link-i18n.js")}
            cfg["languageProfile"][code].update(webStatus="active",storefront=cfg["proposedStorefronts"].pop(code))
            cfg["storefronts"][code]=cfg["languageProfile"][code]["storefront"];put(config_path,cfg)
            with self.assertRaisesRegex(ValueError,"explicit approval record"):
                write_browser_projections(root)
            cfg["activationApprovals"][code]={};put(config_path,cfg)
            with self.assertRaises(ValueError):write_browser_projections(root)
            del policy["review"];put(root/f"locales/privacy-{code}.json",policy)
            with self.assertRaises(ValueError):write_browser_projections(root)
            self.assertEqual({p:(root/p).read_bytes() for p in before},before)
            cfg["activationApprovals"][code]={**activation_identity(root,code,cfg,aux),
                "translationApproved":True,"privacyApproved":True}
            put(config_path,cfg)
            self.assertEqual(set(write_browser_projections(root)),set(before))
            self.assertEqual(write_browser_projections(root),[])
            self.assertEqual(validate(root)[code]["missing"],[])
            self.assertEqual(browser_projection(cfg)[code]["webTag"],tag)
            self.assertTrue(allowed(f"locales/{code}.json",set(active_asc_languages(cfg))))
            self.assertTrue(allowed(f"locales/privacy-{code}.json",set(active_asc_languages(cfg))))
            self.assertFalse(allowed(AUX_SOURCE,set(active_asc_languages(cfg))))
            stamp={"version":"1.0","date":"2026-01-02T00:00:00Z"}
            rows=[{"type":"appStoreVersionLocalizations","attributes":{"locale":t,"whatsNew":"Synthetic notes "+t,"description":"Synthetic description "+t}} for t in (tag,"pt-BR")]
            names=[{"type":"appInfoLocalizations","attributes":{"locale":t,"name":"TEST "+t}} for t in (tag,"pt-BR")]
            with patch("asc_localization_preview.LANGUAGES",active_asc_languages(cfg)):
                records=select_localizations(rows,stamp)
                exact=select_app_info_localizations(names,records)
            self.assertIn(code,records);self.assertEqual(exact[code]["name"],"TEST "+tag)
            if "pt" not in active_asc_languages(cfg):
                self.assertNotIn("pt",records)
            else:
                self.assertNotEqual(records[code]["notes"],records["pt"]["notes"])
            # A mapping/direction/alias change invalidates exact approval.
            cfg["languageProfile"][code]["direction"]="rtl";put(config_path,cfg)
            self.assertIn("activation-approval-invalid-or-stale",web_readiness(root)[code]["missing"])
            with self.assertRaises(ValueError):write_browser_projections(root)

    def test_registry_rejects_ambiguous_or_unsafe_variant_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=disposable(root);baseline=load_profile(root)
            for mutation in ("duplicateAlias","duplicateTag","duplicateASC","badDirection","badWebTag","pathKey","badAlias"):
                with self.subTest(mutation=mutation):
                    cfg=copy.deepcopy(baseline)
                    code="qaa-latn-001";register_pending(cfg,code,"qaa-Latn-001")
                    row=cfg["languageProfile"][code]
                    if mutation=="duplicateAlias":row["aliases"]=["cz"]
                    elif mutation=="duplicateTag":row["webTag"]="sk"
                    elif mutation=="duplicateASC":row["ascLocale"]="en-us"
                    elif mutation=="badDirection":row["direction"]="auto"
                    elif mutation=="badWebTag":row["webTag"]="bad/../../x"
                    elif mutation=="badAlias":row["aliases"]=["../sk"]
                    elif mutation=="pathKey":
                        cfg["languageProfile"]["../qaa"]=cfg["languageProfile"].pop(code)
                        cfg["proposedStorefronts"]["../qaa"]=cfg["proposedStorefronts"].pop(code)
                    put(p,cfg)
                    with self.assertRaises(ValueError):load_profile(root)
            with self.assertRaises(ValueError):locale_paths({"sk","../qaa"})

    def test_capacity_30_50_80_and_bounded_complete_gallery_batches(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=disposable(root);baseline=load_profile(root)
            for count in (30,50,80):
                with self.subTest(count=count):
                    if count<len(baseline["languageProfile"]):continue
                    cfg=copy.deepcopy(baseline)
                    for i in range(520):
                        if len(cfg["languageProfile"])>=count:break
                        code="q"+chr(97+i//26)+chr(97+i%26)
                        if code in cfg["languageProfile"]:continue
                        register_pending(cfg,code,code,storefront="us")
                    put(p,cfg)
                    self.assertEqual(len(load_profile(root)["languageProfile"]),count)
                    plan=capacity_plan(cfg["languageProfile"])
                    jobs=[j for b in plan["batches"] for j in b["items"]]
                    self.assertEqual(plan["images"],len(PUBLIC_IDS)*(1+count*MAX_GALLERY_IMAGES))
                    self.assertEqual(plan["maxBytes"],plan["images"]*MAX_BYTES)
                    self.assertEqual(len({(j["app"],j["language"]) for j in jobs}),len(jobs))
                    self.assertEqual(len(jobs),len(PUBLIC_IDS)*(count+1))
                    self.assertTrue(all(b["maxBytes"]<=RUN_BYTES and b["maxBytes"]==sum(j["images"]*MAX_BYTES for j in b["items"]) for b in plan["batches"]))
                    self.assertTrue(all(j["images"]==(1 if j["language"] is None else MAX_GALLERY_IMAGES) for j in jobs))
                    self.assertFalse(plan["singleRunGuaranteed"])
            cfg=load_profile(root)
            code=next(k for k in ("qzz","qzy","qzx") if k not in cfg["languageProfile"])
            register_pending(cfg,code,code,storefront="us");put(p,cfg)
            self.assertEqual(len(cfg["languageProfile"]),MAX_LANGUAGES+1)
            with self.assertRaises(ValueError):load_profile(root)
            with self.assertRaises(ValueError):capacity_plan(cfg["languageProfile"])
            with self.assertRaises(ValueError):capacity_plan(["sk","sk"])
            with self.assertRaises(ValueError):capacity_plan(["../sk"])

    def test_media_budget_overflow_aborts_before_any_candidate_stage(self):
        stamp={"version":"1.0","date":"2026-01-02T00:00:00Z"}
        cache={"schemaVersion":1,"apps":{s:{"id":i,"locales":{"sk":dict(stamp)}} for s,i in PUBLIC_IDS.items()}}
        before=copy.deepcopy(cache)
        def request(host,path,query,token=None):
            if host=="itunes.apple.com":
                return {"results":[{"trackId":query["id"],"version":stamp["version"],"currentVersionReleaseDate":stamp["date"],"artworkUrl512":"https://is1.mzstatic.com/icon.png"}]}
            if path.endswith("/appStoreVersions"):
                return {"data":[{"type":"appStoreVersions","id":"v1","attributes":{"versionString":stamp["version"],"platform":"IOS","appVersionState":"READY_FOR_DISTRIBUTION"}}]}
            if path.endswith("/appStoreVersionLocalizations"):
                return {"data":[{"type":"appStoreVersionLocalizations","id":"l1","attributes":{"locale":"sk"}}]}
            self.fail("Unexpected provider call "+path)
        with patch("asc_media_sync.RUN_BYTES",1):
            with self.assertRaises(MediaBudgetHold):
                collect(cache,"synthetic",request,lambda _:b"xx")
        self.assertEqual(cache,before)
        from asc_catalog_sync import refresh
        from asc_diagnostics import ASCFailure
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"catalog.json";put(path,cache);raw=path.read_bytes()
            stage=Path(directory)/"isolated-stage"
            counts={slug:{"verified":["sk"]} for slug in PUBLIC_IDS}
            with patch("asc_catalog_sync.preview",return_value=(copy.deepcopy(cache),counts)), \
                 patch("asc_media_sync.collect",side_effect=MediaBudgetHold("Run byte budget exceeded")):
                with self.assertRaises(ASCFailure) as caught:
                    refresh(path,"synthetic",include_media=True,media_output=stage)
            self.assertEqual(caught.exception.record()["stage"],"media-budget")
            self.assertEqual(caught.exception.record()["code"],"MEDIA_BUDGET")
            self.assertFalse(stage.exists());self.assertEqual(path.read_bytes(),raw)

if __name__=="__main__":
    unittest.main()
