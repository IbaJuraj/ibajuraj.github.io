#!/usr/bin/env python3
import json, unittest, tempfile
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit
from sync_appstore import entry_from, apple_image
from publication_guidelines import warnings_for, report_for, RULES
from asc_catalog_sync import refresh
from asc_localization_preview import published_version, select_localizations, current_public, preview, PUBLIC_IDS, LANGUAGES, scope_for, raw_es256

ROOT=Path(__file__).resolve().parents[1]
class Links(HTMLParser):
    def __init__(self):super().__init__();self.refs=[]
    def handle_starttag(self,tag,attrs):
        self.refs.extend(v for k,v in attrs if k in ("src","href") and v)
class Tests(unittest.TestCase):
    def test_links(self):
        for path in ROOT.rglob("*.html"):
            p=Links();p.feed(path.read_text(encoding="utf-8"))
            for value in p.refs:
                u=urlsplit(value)
                if u.scheme or u.netloc or not u.path:continue
                target=(ROOT/u.path.lstrip("/")) if u.path.startswith("/") else (path.parent/u.path)
                if target.is_dir():target=target/"index.html"
                self.assertTrue(target.exists(),(path,value))
    def test_news_channel(self):
        for filename in ("index.html", "news.html"):
            parser = Links()
            parser.feed((ROOT / filename).read_text(encoding="utf-8"))
            self.assertIn("https://t.me/IbaJurajAppsNews", parser.refs)
            self.assertNotIn("https://t.me/IbaJurajAppsNovinky", parser.refs)
    def test_catalog(self):
        cfg=json.loads((ROOT/"assets/appstore/config.json").read_text())
        self.assertEqual({a["id"] for a in cfg["apps"]},{6779741336,6794546464,6777232702,6779166726})
        self.assertEqual(set(cfg["storefronts"]),{"sk","cs","en","de","pl","hu"})
        home=(ROOT/"index.html").read_text()
        self.assertNotIn('data-gallery=',home)
        for app in cfg["apps"]:
            slug=app["slug"]
            self.assertIn("/apps/"+slug+"/",home)
            self.assertTrue((ROOT/"apps"/slug/"index.html").is_file())
        cache=json.loads((ROOT/"assets/appstore/catalog.json").read_text())
        for slug,app in cache["apps"].items():
            self.assertEqual(app["id"],next(a["id"] for a in cfg["apps"] if a["slug"]==slug))
            for data in app["locales"].values():
                for path in data["images"]:
                    self.assertTrue((ROOT/path).is_file(),path)
    def test_verified_catalog_records(self):
        cache=json.loads((ROOT/"assets/appstore/catalog.json").read_text())
        for slug, app in cache["apps"].items():
            for lang, versions in app.get("verifiedLocalizations",{}).items():
                self.assertIn(lang,LANGUAGES)
                for version, record in versions.items():
                    self.assertEqual(set(record),{"source","language","version","date","notes","description"})
                    self.assertEqual((record["source"],record["language"],record["version"]),("app-store-connect",lang,version))
                    for key in ("notes","description"):
                        self.assertTrue(record[key].strip())
                        self.assertLessEqual(len(record[key]),4000)
        # Public lookup updates only storefront data, not verified language records.
        app=cache["apps"]["jurajcalc"]
        verified=json.dumps(app["verifiedLocalizations"],sort_keys=True)
        old=app["locales"]["sk"]
        app["locales"]["sk"]=entry_from({"version":old["version"],"currentVersionReleaseDate":old["date"],"releaseNotes":"unverified storefront text"},old,[])
        self.assertEqual(json.dumps(app["verifiedLocalizations"],sort_keys=True),verified)
    def test_history(self):
        first=entry_from({"version":"1.0","currentVersionReleaseDate":"2026-01-01T00:00:00Z","releaseNotes":"First"},{},[])
        second=entry_from({"version":"1.1","currentVersionReleaseDate":"2026-02-01T00:00:00Z","releaseNotes":"Second"},first,[])
        self.assertEqual([x["version"] for x in second["history"]],["1.1","1.0"])
        again=entry_from({"version":"1.1","currentVersionReleaseDate":"2026-02-01T00:00:00Z"},second,[])
        self.assertEqual(again["notes"],"Second")
        self.assertEqual(len(again["history"]),2)
        with self.assertRaises(ValueError):
            entry_from({"version":"1.0","currentVersionReleaseDate":"2026-01-01T00:00:00Z"},again,[])
    def test_privacy_web_disclosure(self):
        self.assertIn("Verejné informácie o aplikáciách", (ROOT/"privacy.html").read_text())
        for lang in ("cs","en","de","pl","hu"):
            data=json.loads((ROOT/f"locales/privacy-{lang}.json").read_text())
            self.assertEqual(len(data["cards"]["web"]["paragraphs"]),3)
            self.assertIn("Apple",data["cards"]["web"]["paragraphs"][2])
    def test_publication_length_warnings(self):
        fields = {"notes": "• " + "x" * 401, "description": "x" * 801}
        original = fields.copy()
        self.assertEqual(len(warnings_for(fields)), 3)
        self.assertEqual(fields, original)
        self.assertEqual(warnings_for({"notes": "• Nová funkcia"}), [])
    def test_asc_preview_release_and_language_gate(self):
        release = {"version":"1.0", "date":"2026-01-01T00:00:00Z"}
        def version(state, number="1.0", platform="IOS"):
            return {"type":"appStoreVersions","id":"v1","attributes":{"platform":platform,
                "versionString":number,"appVersionState":state}}
        for state in ("PREPARE_FOR_SUBMISSION","IN_REVIEW","PENDING_DEVELOPER_RELEASE"):
            with self.assertRaises(ValueError):
                published_version([version(state)], "1.0")
        self.assertEqual(published_version([version("READY_FOR_DISTRIBUTION"),version("PREPARE_FOR_SUBMISSION","1.1")],"1.0"),"v1")
        self.assertEqual(published_version([version("REPLACED_WITH_NEW_VERSION","0.9")],"0.9",historical=True),"v1")
        for state in ("IN_REVIEW","PREPARE_FOR_SUBMISSION","READY_FOR_DISTRIBUTION"):
            with self.assertRaises(ValueError):
                published_version([version(state,"0.9")],"0.9",historical=True)
        older_ready = version("READY_FOR_DISTRIBUTION","0.9")
        older_ready["id"] = "v0"
        older_ready["attributes"]["appStoreState"] = "READY_FOR_SALE"
        self.assertEqual(published_version([older_ready],"0.9",historical=True),"v0")
        for state in ("IN_REVIEW","PREPARE_FOR_SUBMISSION","PENDING_DEVELOPER_RELEASE"):
            bad = version(state,"0.9")
            bad["attributes"]["appStoreState"] = "READY_FOR_SALE"
            with self.assertRaises(ValueError):
                published_version([bad],"0.9",historical=True)
        with self.assertRaises(ValueError):
            published_version([older_ready,version("IN_REVIEW","0.9")],"0.9",historical=True)
        def loc(code):
            return {"type":"appStoreVersionLocalizations","attributes":{"locale":code,
                "whatsNew":"Notes "+code,"description":"Description "+code}}
        rows = [loc(x) for x in LANGUAGES.values()]
        selected = select_localizations(rows, release)
        self.assertEqual(set(selected),set(LANGUAGES))
        self.assertEqual(selected["de"]["notes"],"Notes de-DE")
        self.assertEqual(selected["sk"]["source"],"app-store-connect")
        self.assertNotIn("en",select_localizations([loc("en-GB")],release))
        with self.assertRaises(ValueError):
            select_localizations([loc("sk"),loc("sk")],release)
        self.assertFalse(current_public({"trackId":1,"version":"1.1","currentVersionReleaseDate":release["date"]},1,release))
        cache={"schemaVersion":1,"apps":{slug:{"id":app_id,"locales":{"sk":release.copy()}}
                                      for slug,app_id in PUBLIC_IDS.items()}}
        def request(host,path,query,token=None):
            if host=="itunes.apple.com":
                self.assertIsNone(token)
                return {"results":[{"trackId":query["id"],"version":"1.0","currentVersionReleaseDate":release["date"]}]}
            self.assertEqual(token,"mock")
            if path.endswith("/appStoreVersions"):
                return {"data":[version("READY_FOR_DISTRIBUTION"),version("IN_REVIEW","1.1")]}
            return {"data":rows}
        out,counts=preview(cache,"mock",request)
        self.assertEqual(len(counts),4)
        self.assertEqual(sum(len(x["verified"]) for x in counts.values()),24)
        self.assertNotIn("verifiedLocalizations",cache["apps"]["jurajcalc"])
        self.assertEqual(out["apps"]["jurajcalc"]["verifiedLocalizations"]["sk"]["1.0"]["notes"],"Notes sk")
        cache["apps"]["strazca-terminov"]["locales"]["sk"]["history"]=[{"version":"0.9","date":"2025-12-01T00:00:00Z","notes":"unverified archive"}]
        def historic_request(host,path,query,token=None):
            if path.endswith("/appStoreVersions") and query["filter[versionString]"]=="0.9":
                return {"data":[older_ready]}
            return request(host,path,query,token)
        historic, history_counts=preview(cache,"mock",historic_request,include_history=True)
        self.assertEqual(historic["apps"]["strazca-terminov"]["verifiedLocalizations"]["sk"]["0.9"]["notes"],"Notes sk")
        self.assertEqual(len(history_counts["strazca-terminov"]["history"]["0.9"]["verified"]),6)
        def same_resource_request(host,path,query,token=None):
            if path.endswith("/appStoreVersions") and query["filter[versionString]"]=="0.9":
                return {"data":[{**older_ready,"id":"v1"}]}
            return request(host,path,query,token)
        held, held_counts=preview(cache,"mock",same_resource_request,include_history=True)
        self.assertEqual(held_counts["strazca-terminov"]["history"]["0.9"]["stage"],"published-version-check")
        self.assertNotIn("0.9",held["apps"]["strazca-terminov"]["verifiedLocalizations"]["sk"])
        cache["apps"]["strazca-terminov"]["locales"]["sk"]["history"][0]["date"]=release["date"]
        held, held_counts=preview(cache,"mock",historic_request,include_history=True)
        self.assertEqual(held_counts["strazca-terminov"]["history"]["0.9"]["stage"],"archive-date-check")
        self.assertNotIn("0.9",held["apps"]["strazca-terminov"]["verifiedLocalizations"]["sk"])
        cache["apps"]["strazca-terminov"]["locales"]["sk"].pop("history")
        def stale(host,path,query,token=None):
            return {"results":[]}
        with self.assertRaises(ValueError):
            preview(cache,"mock",stale)
        # A complete inventory removing a locale invalidates that version only.
        def sk_only(host,path,query,token=None):
            data=request(host,path,query,token)
            if path.endswith("/appStoreVersionLocalizations"):
                return {"data":[loc("sk")]}
            return data
        out2,counts2=preview(out,"mock",sk_only)
        self.assertEqual(set(out2["apps"]["jurajcalc"]["verifiedLocalizations"]),{"sk"})
        self.assertEqual(counts2["jurajcalc"]["verified"],["sk"])
        # Automated local update is atomic; a failed refresh preserves original bytes.
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"catalog.json"
            original=json.dumps(cache)
            p.write_text(original)
            with self.assertRaises(ValueError):
                refresh(p,"mock",stale)
            self.assertEqual(p.read_text(),original)
            counts3=refresh(p,"mock",request)
            self.assertEqual(sum(len(x["verified"]) for x in counts3.values()),24)
            self.assertEqual(json.loads(p.read_text()),out)
    def test_asc_scopes_and_signature_encoding(self):
        path = "/v1/apps/123/appStoreVersions"
        query = {"filter[platform]":"IOS","filter[versionString]":"1.0","limit":200}
        self.assertEqual(scope_for(path,query),"GET "+path+"?filter[platform]=IOS&filter[versionString]=1.0")
        self.assertEqual(scope_for("/v1/appStoreVersions/v1/appStoreVersionLocalizations",{"limit":200}),
                         "GET /v1/appStoreVersions/v1/appStoreVersionLocalizations")
        for p,q in (("/v1/apps",{}),(path,dict(query,include="build")),(path,dict(query,**{"filter[versionString]":"1.0&x=y"}))):
            with self.assertRaises(ValueError):scope_for(p,q)
        self.assertEqual(raw_es256(bytes.fromhex("3006020101020102")),bytes(31)+b"\x01"+bytes(31)+b"\x02")
        for bad in ("3006020180020102","3006020100020102","300702020001020102"):
            with self.assertRaises(ValueError):raw_es256(bytes.fromhex(bad))
    def test_shared_publication_policy(self):
        self.assertEqual(RULES["fields"]["description"]["max"],800)
        self.assertEqual(RULES["fields"]["notes"]["max"],400)
        self.assertEqual(RULES["fields"]["keywords"]["unit"],"utf8-bytes")
        self.assertEqual(warnings_for({"keywords":"á"*50}),[])
        self.assertTrue(warnings_for({"keywords":"á"*51}))
        self.assertEqual(warnings_for({"privacyPolicy":"x"*10000}),[])
        self.assertEqual(report_for({"description":"x"*501})["fields"]["description"]["status"],"above-recommended")
        self.assertEqual(report_for({"description":"x"*801})["fields"]["description"]["status"],"over-limit")
        self.assertTrue(warnings_for({"notes":"a\n\n\nb"}))
        self.assertTrue(warnings_for({"description":"\n".join(["• text"]*13)}))
    def test_media_host(self):
        self.assertTrue(apple_image(urlsplit("https://is1-ssl.mzstatic.com/a.jpg")))
        self.assertFalse(apple_image(urlsplit("https://mzstatic.com.evil.example/a.jpg")))
        self.assertFalse(apple_image(urlsplit("http://is1-ssl.mzstatic.com/a.jpg")))
    def test_locales(self):
        for lang in ("cs","en","de","pl","hu"):
            data=json.loads((ROOT/f"locales/{lang}.json").read_text())
            for key in ("Najnovšie aktualizácie","História aktualizácií","Centrum podpory","Ukážky aplikácie"):
                self.assertTrue(data["strings"].get(key),(lang,key))
if __name__=="__main__":unittest.main()
