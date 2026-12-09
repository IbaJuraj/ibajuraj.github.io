#!/usr/bin/env python3
import json, unittest, tempfile, hashlib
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
        from language_profile import load_profile
        self.assertEqual(set(cfg["storefronts"]),set(load_profile(ROOT)["storefronts"]))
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
                    required={"source","language","version","date","notes","description"}
                    self.assertTrue(required<=set(record)<=required|{"name","subtitle"})
                    from asc_localization_preview import app_info_text
                    if "name" in record:self.assertTrue(app_info_text(record["name"]))
                    if "subtitle" in record:self.assertTrue("name" in record and app_info_text(record["subtitle"]))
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
    def test_platform_probe_is_evidence_only(self):
        from inspect_platforms import platform_evidence, inspect
        release={"version":"1.0","date":"2026-01-01T00:00:00Z"}
        row={"trackId":6794546464,"version":"1.0","currentVersionReleaseDate":release["date"],
             "supportedDevices":["iPhone14-iPhone14","iPadPro-iPadPro"],"features":[],"minimumOsVersion":"17.0"}
        seen=platform_evidence([row],6794546464,release)
        self.assertEqual(seen["status"],"observed")
        self.assertEqual(seen["deviceSignals"]["ipad"],1)
        self.assertFalse(seen["iosUniversalFeature"])
        self.assertFalse(seen["nativeFamiliesVerified"])
        self.assertFalse(seen["macAvailabilityVerified"])
        self.assertTrue(platform_evidence([dict(row,features=["iosUniversal"])],6794546464,release)["iosUniversalFeature"])
        for rows in ([row,row],[dict(row,version="1.1")],[]):
            self.assertEqual(platform_evidence(rows,6794546464,release)["status"],"held")
        self.assertEqual(platform_evidence([dict(row,supportedDevices=["bad/path"])],6794546464,release)["status"],"held")
        cache={"apps":{slug:{"id":i,"locales":{"sk":dict(release)}} for slug,i in PUBLIC_IDS.items()}}
        before=json.dumps(cache,sort_keys=True)
        def request(host,path,query):
            self.assertEqual((host,path),("itunes.apple.com","/lookup"))
            self.assertEqual(set(query),{"id","country","entity"})
            return {"results":[dict(row,trackId=query["id"])]}
        report=inspect(cache,request)
        self.assertEqual(json.dumps(cache,sort_keys=True),before)
        self.assertEqual(report["catalogWrites"],0)
        self.assertFalse(report["credentialsUsed"])
        self.assertFalse(report["platformBadgesAuthorized"])
        self.assertTrue(all(x["status"]=="observed" for x in report["apps"].values()))

    def test_published_build_evidence_is_read_only(self):
        from inspect_published_builds import diagnostic_scope, BUILD_FIELDS, BUNDLE_FIELDS, bundle_evidence, inspect
        from urllib.error import HTTPError
        self.assertTrue(diagnostic_scope("/v1/appStoreVersions/v1/build",BUILD_FIELDS).startswith("GET "))
        self.assertTrue(diagnostic_scope("/v1/builds/b1",BUNDLE_FIELDS).startswith("GET "))
        for path,query in [("/v1/builds",{}),("/v1/builds/b1",{}),("/v1/apps/123/appStoreVersions",{"filter[platform]":"IOS","filter[versionString]":"1.0","limit":200}),("/v1/builds/b1/relationships/buildBundles",{}),("/v1/appStoreVersions/v1/build",{"fields[builds]":"app"})]:
            with self.assertRaises(ValueError):diagnostic_scope(path,query)
        # Production signer remains unchanged: the additional scope is owner diagnostic only.
        with self.assertRaises(ValueError):scope_for("/v1/appStoreVersions/v1/build",BUILD_FIELDS)
        bundle={"type":"buildBundles","id":"z1","attributes":{"bundleType":"APP","isIosBuildMacAppStoreCompatible":True}}
        detail={"data":{"type":"builds","id":"b1","attributes":{"version":"3","processingState":"VALID"},"relationships":{"buildBundles":{"data":[{"type":"buildBundles","id":"z1"}]}}},"included":[bundle]}
        self.assertEqual(bundle_evidence(detail,"b1","3"),{"APP":{"true":1,"false":0,"unknown":0}})
        with self.assertRaises(ValueError):bundle_evidence(dict(detail,included=[]),"b1","3")
        with self.assertRaises(ValueError):bundle_evidence(detail,"other","3")
        release={"version":"1.0","date":"2026-01-01T00:00:00Z"}
        cache={"schemaVersion":1,"apps":{s:{"id":i,"locales":{"sk":dict(release)}} for s,i in PUBLIC_IDS.items()}}
        before=json.dumps(cache,sort_keys=True)
        def request(host,path,query,token=None):
            if host=="itunes.apple.com":
                self.assertIsNone(token)
                return {"results":[{"trackId":query["id"],"version":"1.0","currentVersionReleaseDate":release["date"]}]}
            diagnostic_scope(path,query)
            if path.endswith("/appStoreVersions"):
                return {"data":[{"type":"appStoreVersions","id":"v1","attributes":{"platform":"IOS","versionString":"1.0","appVersionState":"READY_FOR_DISTRIBUTION"}}]}
            if path.endswith("/build"):
                return {"data":{"type":"builds","id":"b1","attributes":{"version":"3","processingState":"VALID","computedMinMacOsVersion":"14.0"}}}
            return detail
        report=inspect(cache,"mock",request)
        self.assertEqual(json.dumps(cache,sort_keys=True),before)
        self.assertEqual(report["appleWrites"],0)
        self.assertFalse(report["platformBadgesAuthorized"])
        self.assertTrue(all(x["status"]=="observed" for x in report["apps"].values()))
        calls=[]
        def forbidden(host,path,query,token=None):
            calls.append(path)
            if path.endswith("/build"):raise HTTPError("https://example.invalid",403,"Forbidden",{},None)
            return request(host,path,query,token)
        held=inspect(cache,"mock",forbidden)
        self.assertTrue(all(x["status"]=="held" and x["http"]==403 for x in held["apps"].values()))
        self.assertNotIn("/v1/builds/b1",calls)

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
        # Check the substance of the current disclosure in every supported language,
        # not the obsolete opening sentence of the public-lookup-only wording.
        html=(ROOT/"privacy.html").read_text(encoding="utf-8")
        web=html.split('id="web">',1)[1].split("</article>",1)[0]
        phrases={
            "sk":("verejného rozhrania App Store","autorizované rozhranie App Store Connect na čítanie","nemení údaje v App Store Connect","lokálne uložených súborov","nevyvoláva požiadavky návštevníkov na Apple API","neposielajú používateľské údaje"),
            "cs":("veřejného rozhraní App Store","autorizované rozhraní App Store Connect ke čtení","nemění údaje v App Store Connect","lokálně uložených souborů","nevyvolává požadavky návštěvníků na Apple API","neposílají uživatelské údaje"),
            "en":("public App Store interface","authorized read-only access to App Store Connect","does not modify data in App Store Connect","locally stored copies","does not send visitor requests to the Apple API","does not send app users"),
            "de":("öffentliche App-Store-Schnittstelle","autorisierten Lesezugriff auf App Store Connect","ändert keine Daten in App Store Connect","lokal gespeicherte Kopien","keine Besucheranfragen an die Apple-API","keine Nutzerdaten"),
            "pl":("publicznego interfejsu App Store","autoryzowanego dostępu tylko do odczytu do App Store Connect","nie zmienia danych w App Store Connect","lokalnie zapisane kopie","nie powoduje wysyłania żądań odwiedzających do API Apple","dane użytkowników aplikacji ani dane z formularzy kontaktowych nie są przekazywane"),
            "hu":("App Store nyilvános felületéről","App Store Connect engedélyezett, csak olvasási hozzáférését","nem módosít adatokat az App Store Connect","helyben tárolt másolatokat","nem küld látogatói kéréseket az Apple API","nem kerülnek az Apple-hez")
        }
        for lang,expected in phrases.items():
            with self.subTest(language=lang):
                if lang=="sk":
                    paragraph=web
                else:
                    data=json.loads((ROOT/f"locales/privacy-{lang}.json").read_text(encoding="utf-8"))
                    self.assertEqual(len(data["cards"]["web"]["paragraphs"]),3)
                    paragraph=data["cards"]["web"]["paragraphs"][2]
                for phrase in expected:
                    self.assertIn(phrase,paragraph)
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
        self.assertEqual(sum(len(x["verified"]) for x in counts.values()),len(PUBLIC_IDS)*len(LANGUAGES))
        self.assertNotIn("verifiedLocalizations",cache["apps"]["jurajcalc"])
        self.assertEqual(out["apps"]["jurajcalc"]["verifiedLocalizations"]["sk"]["1.0"]["notes"],"Notes sk")
        cache["apps"]["strazca-terminov"]["locales"]["sk"]["history"]=[{"version":"0.9","date":"2025-12-01T00:00:00Z","notes":"unverified archive"}]
        def historic_request(host,path,query,token=None):
            if path.endswith("/appStoreVersions") and query["filter[versionString]"]=="0.9":
                return {"data":[older_ready]}
            return request(host,path,query,token)
        historic, history_counts=preview(cache,"mock",historic_request,include_history=True)
        self.assertEqual(historic["apps"]["strazca-terminov"]["verifiedLocalizations"]["sk"]["0.9"]["notes"],"Notes sk")
        self.assertEqual(len(history_counts["strazca-terminov"]["history"]["0.9"]["verified"]),len(LANGUAGES))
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
            self.assertEqual(sum(len(x["verified"]) for x in counts3.values()),len(PUBLIC_IDS)*len(LANGUAGES))
            self.assertEqual(json.loads(p.read_text()),out)
    def test_published_app_info_names(self):
        from asc_localization_preview import published_app_info, select_app_info_localizations, read_app_info, app_info_text
        def row(rid,state=None,legacy=None):
            return {"type":"appInfos","id":rid,"attributes":{"state":state,"appStoreState":legacy}}
        current=row("public","READY_FOR_DISTRIBUTION","READY_FOR_SALE")
        draft=row("draft","PREPARE_FOR_SUBMISSION")
        self.assertEqual(published_app_info([draft,current]),"public")
        self.assertEqual(published_app_info([row("legacy",None,"READY_FOR_SALE")]),"legacy")
        for bad in ([draft],[current,row("other",None,"READY_FOR_SALE")],[row("conflict","IN_REVIEW","READY_FOR_SALE")],[current,current]):
            with self.assertRaises(ValueError):published_app_info(bad)
        def loc(code,name,subtitle=None):
            return {"type":"appInfoLocalizations","attributes":{"locale":code,"name":name,"subtitle":subtitle}}
        eligible={"sk":{},"en":{}}
        localizations=[loc("sk","Kalkulačka"),loc("en-US","Calculator 2 in 1","Quick calculations"),loc("en-GB","Wrong dialect"),loc("de-DE","Not eligible")]
        names=select_app_info_localizations(localizations,eligible)
        self.assertEqual(names,{"sk":{"name":"Kalkulačka"},"en":{"name":"Calculator 2 in 1","subtitle":"Quick calculations"}})
        self.assertFalse(app_info_text("a"*31))
        self.assertFalse(app_info_text("bad"+chr(10)+"name"))
        self.assertEqual(select_app_info_localizations([loc("en-US","", "Not a name")],eligible),{})
        with self.assertRaises(ValueError):select_app_info_localizations(localizations+[loc("en-US","duplicate")],eligible)
        app_id=PUBLIC_IDS["jurajcalc"]
        def request(host,path,query,token):
            self.assertEqual(host,"api.appstoreconnect.apple.com")
            self.assertEqual(token,"mock")
            self.assertEqual(query,{"limit":200})
            if path==f"/v1/apps/{app_id}/appInfos":return {"data":[draft,current]}
            self.assertEqual(path,"/v1/appInfos/public/appInfoLocalizations")
            return {"data":localizations}
        self.assertEqual(read_app_info(app_id,eligible,"mock",request),names)
        stamp={"version":"1.0","date":"2026-12-04T13:50:39Z"}
        cache={"schemaVersion":1,"apps":{slug:{"id":aid,"locales":{"sk":dict(stamp)}} for slug,aid in PUBLIC_IDS.items()}}
        def full_request(host,path,query,token=None):
            if host=="itunes.apple.com":
                return {"results":[{"trackId":query["id"],"version":stamp["version"],"currentVersionReleaseDate":stamp["date"]}]}
            if path.endswith("/appStoreVersions"):
                return {"data":[{"type":"appStoreVersions","id":"v1","attributes":{"platform":"IOS","versionString":stamp["version"],"appVersionState":"READY_FOR_DISTRIBUTION"}}]}
            if path.endswith("/appStoreVersionLocalizations"):
                return {"data":[{"type":"appStoreVersionLocalizations","attributes":{"locale":LANGUAGES[l],"whatsNew":"Notes","description":"Description"}} for l in eligible]}
            if path.endswith("/appInfos"):
                return {"data":[draft,current]}
            self.assertEqual(path,"/v1/appInfos/public/appInfoLocalizations")
            return {"data":localizations}
        out,report=preview(cache,"mock",full_request,include_app_info=True)
        for slug in PUBLIC_IDS:
            record=out["apps"][slug]["verifiedLocalizations"]["en"][stamp["version"]]
            self.assertEqual(record["name"],"Calculator 2 in 1")
            self.assertEqual(record["subtitle"],"Quick calculations")
            self.assertEqual(record["date"],stamp["date"])
            self.assertIs(report[slug]["appInfoRead"],True)
            self.assertEqual(report[slug]["appInfoNames"],["en","sk"])
            self.assertEqual(report[slug]["appInfoMissingNames"],[])
            self.assertNotIn("verifiedLocalizations",cache["apps"][slug])
        self.assertEqual(scope_for(f"/v1/apps/{app_id}/appInfos",{"limit":200}),f"GET /v1/apps/{app_id}/appInfos")
        self.assertEqual(scope_for("/v1/appInfos/public/appInfoLocalizations",{"limit":200}),"GET /v1/appInfos/public/appInfoLocalizations")
        for p,q in (("/v1/apps/123/appInfos",{"limit":200}),("/v1/appInfos/public",{"limit":200}),("/v1/appInfos/public/appInfoLocalizations",{"include":"app","limit":200})):
            with self.assertRaises(ValueError):scope_for(p,q)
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
    def test_media_candidate_gates(self):
        import struct,zlib,copy
        from urllib.error import HTTPError
        from asc_media_sync import collect, modern_assets, localized_assets, image_info, image_url, PLACEMENTS, persist
        def png(w,h,value):
            def chunk(kind,data):
                return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
            return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress((b"\x00"+bytes([value])*w*3)*h))+chunk(b"IEND",b"")
        icon=png(128,128,50);shot=png(240,480,100);second=png(240,480,120)
        asset=lambda name:{"templateUrl":"https://is1.mzstatic.com/image/"+name+"/{w}x{h}bb.{f}","width":240,"height":480}
        def placements():
            return {"data":[{"type":"appAssetLibraryPlacements","id":f"p{i}","attributes":{"placementType":"APP_SCREENSHOT","mediaType":"IMAGE","placementGroup":"IPHONE_DYNAMIC_ISLAND_LARGE_PROFILE","state":"PARENT_APPROVED"},"relationships":{"image":{"data":{"type":"appAssetLibraryImages","id":f"im{i}"}}}} for i in (1,2)],
                    "included":[{"type":"appAssetLibraryImages","id":f"im{i}","attributes":{"state":"APPROVED","imageAsset":asset(f"s{i}")}} for i in (1,2)]}
        self.assertEqual(len(modern_assets(placements())[1]),2)
        observed=placements()
        for row in observed["data"]:
            row["attributes"].update(placementGroup="IPHONE_FACE_ID_LARGE_PROFILE",state="ACTIVE")
        self.assertEqual(modern_assets(observed)[0],"IPHONE_FACE_ID_LARGE_PROFILE")
        self.assertEqual(len(modern_assets(observed)[1]),2)
        # Exact B66 medium placement must win over the preserved older Face ID gallery.
        modern=placements()
        for row in modern["data"]:
            row["id"]="new-"+row["id"]
            row["attributes"].update(placementGroup="IPHONE_DYNAMIC_ISLAND_MEDIUM_PROFILE",state="ACTIVE")
        for i,row in enumerate(modern["included"]):
            row["id"]="new-"+row["id"]
            row["attributes"]["imageAsset"]=asset("medium"+str(i))
        for row in modern["data"]:
            linked=row["relationships"]["image"]["data"]
            linked["id"]="new-"+linked["id"]
        mixed={"data":observed["data"]+modern["data"],"included":observed["included"]+modern["included"]}
        for document in (modern,mixed):
            group,urls=modern_assets(document)
            self.assertEqual(group,"IPHONE_DYNAMIC_ISLAND_MEDIUM_PROFILE")
            self.assertEqual(len(urls),2)
            self.assertTrue(all("/medium" in url for url in urls))
        held_medium=copy.deepcopy(mixed)
        held_medium["included"][-1]["attributes"]["state"]="PREPARE_FOR_SUBMISSION"
        with self.assertRaises(ValueError):modern_assets(held_medium)
        observed["included"][0]["attributes"]["state"]="PREPARE_FOR_SUBMISSION"
        with self.assertRaises(ValueError):modern_assets(observed)
        bad=placements();bad["data"][0]["attributes"]["state"]="PARENT_PREPARE_FOR_SUBMISSION"
        with self.assertRaises(ValueError):modern_assets(bad)
        bad=placements();bad["links"]={"next":"https://example.invalid"}
        with self.assertRaises(ValueError):modern_assets(bad)
        with self.assertRaises(ValueError):image_info(shot[:-1])
        for url in ("http://is1.mzstatic.com/a","https://is1.mzstatic.com.evil.example/a","https://is1.mzstatic.com:444/a","https://is1.mzstatic.com/a?token=x"):
            with self.assertRaises(ValueError):image_url(url)
        path="/v1/appStoreVersionLocalizations/l1/placements"
        self.assertTrue(scope_for(path,dict(PLACEMENTS)).startswith("GET "+path+"?"))
        with self.assertRaises(ValueError):scope_for(path,dict(PLACEMENTS,include="video"))
        with self.assertRaises(ValueError):scope_for("/v1/appAssetLibraryImages",{})
        date="2026-01-01T00:00:00Z";release={"version":"1.0","date":date}
        cache={"schemaVersion":1,"apps":{slug:{"id":app_id,"locales":{"sk":dict(release)}} for slug,app_id in PUBLIC_IDS.items()}}
        def request(host,path,query,token=None):
            if host=="itunes.apple.com":
                self.assertIsNone(token)
                return {"results":[{"trackId":query["id"],"version":"1.0","currentVersionReleaseDate":date,"artworkUrl512":"https://is1.mzstatic.com/icon.png"}]}
            self.assertEqual(token,"mock")
            if path.endswith("/appStoreVersions"):
                return {"data":[{"type":"appStoreVersions","id":"v1","attributes":{"versionString":"1.0","platform":"IOS","appVersionState":"READY_FOR_DISTRIBUTION"}}]}
            if path.endswith("/appStoreVersionLocalizations"):
                return {"data":[{"type":"appStoreVersionLocalizations","id":"l1","attributes":{"locale":"sk"}}]}
            if path.endswith("/placements"):return placements()
            self.fail("Unexpected endpoint "+path)
        def fetch(url):return icon if url.endswith("/icon.png") else second if "/s2/" in url else shot
        out,blobs,report=collect(cache,"mock",request,fetch)
        self.assertEqual(len(blobs),12)
        for slug in PUBLIC_IDS:
            self.assertEqual(report[slug]["icon"],"verified")
            self.assertEqual(report[slug]["locales"]["en"]["status"],"missing")
            self.assertEqual(report[slug]["locales"]["sk"]["count"],2)
            self.assertEqual(set(out["apps"][slug]["verifiedMedia"]["galleries"]),{"sk"})
        self.assertNotIn("verifiedMedia",cache["apps"]["lexdrive"])
        with tempfile.TemporaryDirectory() as directory:
            persist(Path(directory),blobs)
            persist(Path(directory),blobs)
            self.assertEqual(len(list(Path(directory).rglob("*.png"))),12)
        def broken(url):
            if "/s2/" in url:raise ValueError("bad second image")
            return fetch(url)
        import io
        from contextlib import redirect_stderr
        diagnostics=io.StringIO()
        with redirect_stderr(diagnostics):
            retained,_,held=collect(out,"mock",request,broken)
        self.assertEqual(held["lexdrive"]["locales"]["sk"]["status"],"held")
        self.assertEqual(held["lexdrive"]["locales"]["sk"]["diagnostic"],
                         {"stage":"media-gallery","app":"lexdrive","language":"sk","code":"VALIDATION_FAILED"})
        self.assertIn("ASC media HOLD ",diagnostics.getvalue())
        self.assertNotIn("bad second image",diagnostics.getvalue())
        self.assertEqual(retained["apps"]["lexdrive"]["verifiedMedia"]["galleries"],out["apps"]["lexdrive"]["verifiedMedia"]["galleries"])
        def mismatch(host,path,query,token=None):
            if host=="itunes.apple.com":return {"results":[]}
            self.fail("ASC read before public validation")
        with redirect_stderr(io.StringIO()):
            unchanged,files,report=collect(out,"mock",mismatch,fetch)
        self.assertEqual(unchanged,out);self.assertEqual(files,{})
        def ambiguous(host,path,query,token=None):
            if host=="itunes.apple.com":
                row=request(host,path,query,token)["results"][0]
                return {"results":[row,{**row,"version":"0.9"}]}
            self.fail("ASC read after conflicting public rows")
        with redirect_stderr(io.StringIO()):
            unchanged,files,report=collect(out,"mock",ambiguous,fetch)
        self.assertEqual(unchanged,out);self.assertEqual(files,{})
        self.assertTrue(all(r["diagnostic"]["code"]=="PUBLIC_RELEASE_MISMATCH" for r in report.values()))
        def legacy(host,path,query,token=None):
            if path.endswith("/placements"):raise HTTPError("https://example.invalid",404,"",{},None)
            if path.endswith("/appScreenshotSets"):return {"data":[{"type":"appScreenshotSets","id":"s1","attributes":{"screenshotDisplayType":"APP_IPHONE_67"}}]}
            return {"data":[{"type":"appScreenshots","id":"i1","attributes":{"assetDeliveryState":{"state":"COMPLETE"},"imageAsset":asset("s1")}}]}
        self.assertEqual(localized_assets("l1","mock",legacy)[:2],("screenshot-sets","APP_IPHONE_67"))
        def forbidden(host,path,query,token=None):
            if path.endswith("/placements"):raise HTTPError("https://example.invalid",403,"",{},None)
            self.fail("Do not bypass permission failure")
        with self.assertRaises(HTTPError):localized_assets("l1","mock",forbidden)
    def test_verified_media_files(self):
        from asc_media_sync import image_info, media_path, same_release
        cache=json.loads((ROOT/"assets/appstore/catalog.json").read_text())
        for slug, app in cache["apps"].items():
            media=app.get("verifiedMedia",{})
            records=[]
            if "icon" in media:
                self.assertEqual(media["icon"]["source"],"public-app-store")
                records.append(media["icon"]["image"])
                self.assertEqual(records[-1]["width"],records[-1]["height"])
            for lang,gallery in media.get("galleries",{}).items():
                self.assertIn(lang,LANGUAGES)
                self.assertEqual((gallery["source"],gallery["language"]),("app-store-connect",lang))
                self.assertIn(gallery["method"],("asset-library","screenshot-sets"))
                self.assertTrue(1<=len(gallery["images"])<=8)
                for image in gallery["images"]:
                    self.assertLess(image["width"],image["height"])
                    records.append(image)
            for image in records:
                ext=Path(image["path"]).suffix[1:]
                self.assertEqual(image["path"],media_path(slug,image["sha256"],ext))
                if ext=="webp":
                    self.assertEqual(image["encoding"],"webp-lossless-v1")
                    self.assertRegex(image["sourceSha256"],r"^[a-f0-9]{64}$")
                data=(ROOT/image["path"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(),image["sha256"])
                self.assertEqual(image_info(data),(ext,image["width"],image["height"]))
    def test_media_host(self):
        self.assertTrue(apple_image(urlsplit("https://is1-ssl.mzstatic.com/a.jpg")))
        self.assertFalse(apple_image(urlsplit("https://mzstatic.com.evil.example/a.jpg")))
        self.assertFalse(apple_image(urlsplit("http://is1-ssl.mzstatic.com/a.jpg")))
    def test_locales(self):
        for lang in sorted(set(LANGUAGES)-{"sk"}):
            data=json.loads((ROOT/f"locales/{lang}.json").read_text())
            for key in ("Najnovšie aktualizácie","História aktualizácií","Centrum podpory","Ukážky aplikácie"):
                self.assertTrue(data["strings"].get(key),(lang,key))

    def test_language_profile_projection_and_readiness(self):
        from language_profile import load_profile, validate, active_asc_languages
        cfg=load_profile(ROOT)
        report=validate(ROOT)
        self.assertEqual(set(report),set(cfg["languageProfile"]))
        self.assertGreaterEqual(len(report),14)  # Existing baseline, not a maximum.
        self.assertEqual(active_asc_languages(cfg),LANGUAGES)
        pending={lang for lang,r in report.items() if r["webStatus"]=="pending"}
        from language_profile import BASELINE_ACTIVE
        self.assertEqual(set(report)-pending,BASELINE_ACTIVE|set(cfg["activationApprovals"]))
        self.assertTrue(all(not report[lang]["missing"] for lang in pending))
        # Structural completion does not activate or approve a draft.
        self.assertTrue(all(not report[lang]["missing"] for lang in LANGUAGES))
        self.assertEqual(cfg["languageProfile"]["pt"]["ascLocale"],"pt-BR")
        if "pt" in pending:self.assertIsNone(cfg["languageProfile"]["pt"]["storefront"])
        self.assertEqual(set(cfg["proposedStorefronts"]),pending)
        for k,v in {"es":"es","fr":"fr","hr":"hr","it":"it","nl":"nl","pt":"br","ro":"ro","ru":"ru"}.items():
            if k in pending:self.assertEqual(cfg["proposedStorefronts"][k],v)
        self.assertFalse(set(cfg["proposedStorefronts"]) & set(cfg["storefronts"]))
        for a in cfg["apps"]:
            if a["slug"]=="jurajcalc":
                self.assertTrue(set(a["uiLanguageEvidence"]["languages"])<=set(report))

    def test_exact_locale_inventory_reports_without_activation(self):
        from language_profile import observed_locale_inventory, load_profile
        def row(code):return {"type":"appStoreVersionLocalizations","attributes":{"locale":code}}
        result=observed_locale_inventory([row(x) for x in ("sk","en-US","pt-BR","es-ES","ja","pt-PT")])
        inventory={"sk","en-US","pt-BR","es-ES","ja","pt-PT"}
        seen={k for k,v in load_profile(ROOT)["languageProfile"].items() if v["ascLocale"] in inventory}
        self.assertEqual(result["observedActive"],sorted(seen&set(LANGUAGES)))
        self.assertEqual(result["observedPendingWeb"],sorted(seen-set(LANGUAGES)))
        self.assertEqual(result["unmappedASC"],sorted({"sk","en-US","pt-BR","es-ES","ja","pt-PT"}-{p["ascLocale"] for p in load_profile(ROOT)["languageProfile"].values()}))
        for codes in (["sk","sk"],["es-ES","es-ES"],["<script>"],[None]):
            with self.assertRaises(ValueError):
                observed_locale_inventory([row(x) for x in codes])

    def test_support_language_policy_and_pending_help(self):
        from language_profile import load_profile, POLICY_KEYS
        cfg=load_profile(ROOT)
        support=(ROOT/"support.html").read_text(encoding="utf-8")
        home=(ROOT/"index.html").read_text(encoding="utf-8")
        news=(ROOT/"news.html").read_text(encoding="utf-8")
        for page in (home,news):self.assertIn(POLICY_KEYS[0],page)
        for page in (home,support):
            self.assertIn(POLICY_KEYS[1],page)
            self.assertIn(POLICY_KEYS[2],page)
        pending={k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending"}
        import re
        # No-JS HTML retains the fallback notice; actual runtime removes active entries.
        # Optional legacy translated support hints need not be added for every new locale.
        self.assertTrue(set(re.findall(r'data-support-language="([a-z]+)"',support))<=set(cfg["languageProfile"]))
        self.assertIn('lang="pt-BR" data-fixed-language',support)
        self.assertIn('href="#contact-form"',support)
        self.assertIn('id="contact-form"',support)
        for lang in sorted(set(LANGUAGES)-{"sk"}):
            strings=json.loads((ROOT/f"locales/{lang}.json").read_text(encoding="utf-8"))["strings"]
            self.assertTrue(all(strings.get(key) and strings[key]!=key for key in POLICY_KEYS[:4]))


    def test_pending_web_and_auxiliary_dictionaries_complete_but_inactive(self):
        from language_profile import load_profile, active_asc_languages, POLICY_KEYS
        from stage_public_site import allowed
        import re
        cfg=load_profile(ROOT)
        pending={k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending"}
        en=json.loads((ROOT/"locales/en.json").read_text(encoding="utf-8"))
        aux=json.loads((ROOT/"locales/auxiliary-source.json").read_text(encoding="utf-8"))
        runtime_text=(ROOT/"link-i18n.js").read_text(encoding="utf-8")
        runtime=json.loads(re.search(r"const data=(\{[^\n]*\});",runtime_text).group(1))
        self.assertEqual(set(aux),set(cfg["languageProfile"])-{"sk"})
        self.assertFalse(set(runtime)&pending)
        self.assertEqual(set(runtime),set(active_asc_languages(cfg))-{"sk"})
        self.assertFalse(allowed("locales/auxiliary-source.json"))
        self.assertEqual(runtime,{lang:aux[lang] for lang in active_asc_languages(cfg) if lang!="sk"})
        for lang in pending:
            with self.subTest(lang=lang):
                d=json.loads((ROOT/f"locales/{lang}.json").read_text(encoding="utf-8"))
                self.assertEqual(set(d),set(en))
                for section in ("meta","strings"):
                    self.assertEqual(set(d[section]),set(en[section]))
                    self.assertTrue(all(isinstance(v,str) and v.strip() for v in d[section].values()))
                self.assertEqual(d["meta"]["siteTitle"],"IbaJuraj Apps")
                self.assertTrue(all(d["strings"][key]!=key for key in POLICY_KEYS))
                for k,entry in aux[lang].items():
                    self.assertEqual(set(entry),set(runtime["en"][k]))
                    self.assertTrue(all(isinstance(v,str) and v.strip() for v in entry.values()))
                self.assertFalse(allowed(f"locales/{lang}.json"))
                self.assertFalse(allowed(f"locales/privacy-{lang}.json"))
                self.assertIsNone(cfg["languageProfile"][lang]["storefront"])
        self.assertTrue(en["strings"] and en["meta"] and runtime["en"])
        self.assertEqual(json.loads((ROOT/"locales/pt.json").read_text())["meta"]["ogLocale"],"pt_BR")


    def test_pending_privacy_drafts_fail_closed(self):
        import copy
        import tempfile
        import shutil
        from language_profile import load_profile, privacy_draft_valid, privacy_source_blob, web_readiness, validate, activation_identity, browser_projection
        from stage_public_site import allowed
        cfg=load_profile(ROOT)
        pending={k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending"}
        reference_path=ROOT/"locales/privacy-en.json"
        reference=json.loads(reference_path.read_text(encoding="utf-8"))
        source_blob=privacy_source_blob(reference_path)
        for lang in sorted(pending):
            with self.subTest(lang=lang):
                d=json.loads((ROOT/f"locales/privacy-{lang}.json").read_text(encoding="utf-8"))
                self.assertTrue(privacy_draft_valid(reference,d,source_blob))
                self.assertFalse(allowed(f"locales/privacy-{lang}.json"))
                for mutation in ("stale","approved","fake_bool","blank","missing","extra","link","markup","english","hero","wrong_type","extra_key"):
                    with self.subTest(mutation=mutation):
                        candidate=copy.deepcopy(d)
                        p=candidate["cards"]["strazca-terminov"]["paragraphs"]
                        if mutation=="stale":candidate["review"]["sourceBlob"]="0"*40
                        elif mutation=="approved":candidate["review"]["privacyApproved"]=True
                        elif mutation=="fake_bool":candidate["review"]["translationApproved"]=0
                        elif mutation=="blank":p[0]=" "
                        elif mutation=="missing":p.pop()
                        elif mutation=="extra":p.append("duplicate")
                        elif mutation=="link":p[1]=p[1].replace("https://www.apple.com/","https://invalid.example/")
                        elif mutation=="markup":p[0]+="<img src=x onerror=alert(1)>"
                        elif mutation=="english":p[0]=reference["cards"]["strazca-terminov"]["paragraphs"][0]
                        elif mutation=="hero":candidate["hero"]["intro"]=""
                        elif mutation=="wrong_type":candidate["cards"]["strazca-terminov"]["paragraphs"]="invalid"
                        elif mutation=="extra_key":candidate["cards"]["strazca-terminov"]["extra"]="unexpected"
                        self.assertFalse(privacy_draft_valid(reference,candidate,source_blob))
        if not pending:return
        # Use a disposable copy, never modify the real source or enable a language.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"assets/appstore").mkdir(parents=True)
            shutil.copyfile(ROOT/"assets/appstore/config.json",root/"assets/appstore/config.json")
            for name in ("i18n.js","link-i18n.js","privacy.html"):
                shutil.copyfile(ROOT/name,root/name)
            shutil.copytree(ROOT/"locales",root/"locales")
            en=root/"locales/privacy-en.json"
            en.write_text(en.read_text(encoding="utf-8")+"\n",encoding="utf-8")
            self.assertTrue(all("privacy-draft-invalid-or-stale" in web_readiness(root)[l]["missing"] for l in pending))
            with self.assertRaisesRegex(ValueError,"Pending privacy draft invalid or stale|Active web language structurally incomplete"):
                validate(root)
            shutil.copyfile(reference_path,en)
            config_path=root/"assets/appstore/config.json"
            activated=json.loads(config_path.read_text(encoding="utf-8"))
            lang=sorted(pending)[0]
            store=activated["proposedStorefronts"].pop(lang)
            activated["languageProfile"][lang]["webStatus"]="active"
            activated["languageProfile"][lang]["storefront"]=store
            activated["storefronts"][lang]=store
            config_path.write_text(json.dumps(activated),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"explicit approval record"):
                load_profile(root)
            activated["activationApprovals"][lang]={}
            config_path.write_text(json.dumps(activated),encoding="utf-8")
            # The canonical private dictionary is unchanged. The generator alone
            # selects approved active runtime copy; no manual JS insertion.
            values=json.loads((root/"locales/auxiliary-source.json").read_text(encoding="utf-8"))
            self.assertIn("privacy-review-not-accepted",web_readiness(root)[lang]["missing"])
            # Removing the draft tag alone must not permit activation.
            policy=root/f"locales/privacy-{lang}.json"
            content=json.loads(policy.read_text(encoding="utf-8"))
            del content["review"]
            policy.write_text(json.dumps(content,ensure_ascii=False),encoding="utf-8")
            self.assertIn("activation-approval-invalid-or-stale",web_readiness(root)[lang]["missing"])
            activated["activationApprovals"][lang]={**activation_identity(root,lang,activated,values),
                "translationApproved":True,"privacyApproved":True}
            config_path.write_text(json.dumps(activated),encoding="utf-8")
            from language_profile import write_browser_projections
            self.assertEqual(set(write_browser_projections(root)),{"i18n.js","link-i18n.js"})
            self.assertEqual(write_browser_projections(root),[])
            self.assertFalse(validate(root)[lang]["missing"])
            # Exact approval is revoked by a change to any pinned text, including SK source.
            canonical=root/"privacy.html"
            canonical.write_text(canonical.read_text(encoding="utf-8")+"\n",encoding="utf-8")
            self.assertIn("activation-approval-invalid-or-stale",web_readiness(root)[lang]["missing"])


    def test_cloud_acceptance_evidence_is_current_and_redacted(self):
        import copy
        from asc_acceptance_evidence import validate_evidence
        from language_profile import load_profile
        public={"schemaVersion":1,"apps":{}}
        staged={"schemaVersion":1,"apps":{}}
        report={"appleWrites":0,"mediaCandidatePrepared":True,"catalogUpdatedLocally":False,"apps":{}}
        stamp={"version":"1.0.0","date":"2026-12-01T10:00:00Z"}
        missing=sorted(set(LANGUAGES)-{"sk"})
        cfg=load_profile(ROOT)
        observed_pending=sorted(k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending")[:1]
        for slug,aid in PUBLIC_IDS.items():
            public["apps"][slug]={"id":aid,"locales":{"sk":dict(stamp)}}
            a=copy.deepcopy(public["apps"][slug])
            a["verifiedLocalizations"]={"sk":{stamp["version"]:{**stamp,"source":"app-store-connect","language":"sk",
                    "notes":"SECRET_FIXTURE_NOTE","description":"SECRET_FIXTURE_DESCRIPTION"}}}
            a["verifiedMedia"]={"icon":{**stamp,"source":"public-app-store","image":{}},
                "galleries":{"sk":{**stamp,"source":"app-store-connect","language":"sk","method":"asset-library",
                                   "displayGroup":"fixture-group","images":[{}]}}}
            staged["apps"][slug]=a
            report["apps"][slug]={"verified":["sk"],"missing":missing,
                "languageInventory":{"observedActive":["sk"],"missingActive":missing,
                                     "observedPendingWeb":observed_pending,"unmappedASC":["ja"]},
                "media":{"icon":"verified","locales":{lang:({"status":"verified","count":1,"method":"asset-library","group":"fixture-group"} if lang=="sk" else {"status":"missing"}) for lang in LANGUAGES}}}
        summary=validate_evidence(report,public,staged,cfg)
        self.assertEqual(set(summary),set(PUBLIC_IDS))
        self.assertEqual(summary["jurajcalc"]["version"],"1.0.0")
        self.assertEqual(summary["jurajcalc"]["observedPendingWebCount"],len(observed_pending))
        self.assertEqual(summary["jurajcalc"]["observedPendingWeb"],observed_pending)
        self.assertEqual(set(summary["jurajcalc"]["notObservedPendingWeb"]),
                         {k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending"}-set(observed_pending))
        self.assertEqual(summary["jurajcalc"]["verifiedGalleryCounts"],{"sk":1})
        self.assertNotIn("SECRET_FIXTURE",json.dumps(summary))
        self.assertTrue(all(v["appInfoEvidence"]=="NOT_RUN" for v in summary.values()))
        with self.assertRaises(ValueError):
            validate_evidence(report,public,staged,cfg,require_app_info=True)
        for slug in PUBLIC_IDS:
            report["apps"][slug].update(appInfoRead=True,appInfoNames=["sk"],appInfoMissingNames=[])
            staged["apps"][slug]["verifiedLocalizations"]["sk"][stamp["version"]].update(
                name="SECRET_FIXTURE_NAME",subtitle="SECRET_FIXTURE_SUBTITLE")
        names=validate_evidence(report,public,staged,cfg,require_app_info=True)
        self.assertTrue(all(v["appInfoEvidence"]=="COMPLETE" and v["verifiedAppInfoNames"]==1 for v in names.values()))
        self.assertTrue(all(v["verifiedAppInfoNameLocales"]==["sk"] for v in names.values()))
        self.assertNotIn("SECRET_FIXTURE",json.dumps(names))
        a=report["apps"]["jurajcalc"]
        row=staged["apps"]["jurajcalc"]["verifiedLocalizations"]["sk"][stamp["version"]]
        for mutation in ("notRead","noPartition","overlap","notVerified","invalidName","subtitleOnly","missingReadMarker"):
            with self.subTest(appInfoMutation=mutation):
                rr,cc=copy.deepcopy((report,staged))
                ar=rr["apps"]["jurajcalc"]
                cr=cc["apps"]["jurajcalc"]["verifiedLocalizations"]["sk"][stamp["version"]]
                if mutation=="notRead":ar["appInfoRead"]=False
                elif mutation=="noPartition":ar["appInfoNames"]=[]
                elif mutation=="overlap":ar["appInfoMissingNames"]=["sk"]
                elif mutation=="notVerified":ar["appInfoNames"].append("en")
                elif mutation=="invalidName":cr["name"]="x"*31
                elif mutation=="subtitleOnly":ar["appInfoNames"]=[];ar["appInfoMissingNames"]=["sk"];cr.pop("name")
                elif mutation=="missingReadMarker":ar.pop("appInfoRead")
                with self.assertRaises(ValueError):
                    validate_evidence(rr,public,cc,cfg,require_app_info=True)
        a.update(appInfoNames=[],appInfoMissingNames=["sk"])
        row.pop("name");row.pop("subtitle")
        partial=validate_evidence(report,public,staged,cfg,require_app_info=True)
        self.assertEqual(partial["jurajcalc"]["appInfoEvidence"],"PARTIAL")
        self.assertEqual(partial["jurajcalc"]["missingAppInfoNames"],["sk"])
        for mutation in ("appleWrite","staleText","staleIcon","staleGallery","held","missingSK","incompleteLocale","extraLocale","wrongID","duplicate","galleryCount","changedStorefront"):
            with self.subTest(mutation=mutation):
                r,p,c=copy.deepcopy((report,public,staged))
                a=r["apps"]["jurajcalc"]; row=c["apps"]["jurajcalc"]
                if mutation=="appleWrite":r["appleWrites"]=1
                elif mutation=="staleText":row["verifiedLocalizations"]["sk"]["1.0.0"]["date"]="2026-11-01T00:00:00Z"
                elif mutation=="staleIcon":row["verifiedMedia"]["icon"]["version"]="0.9"
                elif mutation=="staleGallery":row["verifiedMedia"]["galleries"]["sk"]["version"]="0.9"
                elif mutation=="held":a["media"]["held"]="ValueError"
                elif mutation=="missingSK":a["verified"]=[];a["missing"]=sorted(LANGUAGES)
                elif mutation=="incompleteLocale":a["languageInventory"]["observedActive"].append("en");a["languageInventory"]["missingActive"].remove("en")
                elif mutation=="extraLocale":row["verifiedLocalizations"]["xx"]={}
                elif mutation=="wrongID":row["id"]=123
                elif mutation=="duplicate":a["verified"].append("sk")
                elif mutation=="galleryCount":a["media"]["locales"]["sk"]["count"]=2
                elif mutation=="changedStorefront":row["locales"]["sk"]["date"]="2026-12-02T00:00:00Z"
                with self.assertRaises((ValueError,KeyError,TypeError)):
                    validate_evidence(r,p,c,cfg)


    def test_committed_coverage_exact_stale_unobserved_and_redacted(self):
        import copy
        from asc_acceptance_evidence import catalog_coverage
        from language_profile import load_profile
        cfg=load_profile(ROOT)
        readiness={lang:{"webStatus":p["webStatus"],"missing":[]}
                   for lang,p in cfg["languageProfile"].items()}
        stamp={"version":"2.0","date":"2026-12-01T10:00:00Z"}
        old={"version":"1.0","date":"2026-11-01T10:00:00Z"}
        def metadata(lang, release, **fields):
            return {**release,"source":"app-store-connect","language":lang,
                    "notes":"SECRET_FIXTURE_NOTE","description":"SECRET_FIXTURE_DESCRIPTION",**fields}
        def gallery(lang, release):
            return {**release,"source":"app-store-connect","language":lang,
                    "images":[{"path":"SECRET_FIXTURE_PATH"}]}
        catalog={"schemaVersion":1,"apps":{}}
        for slug,aid in PUBLIC_IDS.items():
            catalog["apps"][slug]={"id":aid,"locales":{"sk":dict(stamp),"cs":dict(old)},
                "verifiedLocalizations":{"sk":{"2.0":metadata("sk",stamp,name="SECRET_FIXTURE_NAME")},
                    "cs":{"1.0":metadata("cs",old)},
                    "en":{"2.0":metadata("en",{**stamp,"date":old["date"]})}},
                "verifiedMedia":{"icon":{**stamp,"source":"public-app-store"},
                                 "galleries":{"sk":gallery("sk",stamp),"cs":gallery("cs",old)}}}
        baseline=copy.deepcopy((catalog,cfg,readiness))
        report=catalog_coverage(catalog,cfg,readiness)
        self.assertEqual((catalog,cfg,readiness),baseline)
        self.assertEqual(report["totals"]["appLanguagePairs"],len(PUBLIC_IDS)*len(cfg["languageProfile"]))
        for key in ("exactTextPairs","exactNamePairs","exactGalleryImages","exactIcons"):
            self.assertEqual(report["totals"][key],len(PUBLIC_IDS))
        self.assertFalse(any(report[key] for key in
            ("liveASCRead","liveAvailabilityVerified","privacyApproved","publicationAuthorized")))
        cells=report["apps"]["jurajcalc"]["locales"]
        self.assertEqual(cells["sk"]["versionTextCache"],"CACHED_EXACT")
        self.assertEqual(cells["sk"]["appNameCache"],"CACHED_EXACT")
        self.assertEqual(cells["sk"]["subtitleCache"],"NOT_CACHED")
        self.assertEqual(cells["cs"]["versionTextCache"],"HISTORICAL_ONLY")
        self.assertEqual(cells["cs"]["galleryCache"],"STALE")
        self.assertEqual(cells["cs"]["exactGalleryImages"],0)
        self.assertEqual(cells["cs"]["storefrontCache"],"STALE")
        self.assertEqual(cells["en"]["versionTextCache"],"STALE")
        pending=sorted(k for k,v in cfg["languageProfile"].items() if v["webStatus"]=="pending")
        for lang in pending:
            self.assertEqual(cells[lang]["webStatus"],"pending")
            self.assertIsNone(cells[lang]["storefront"])
            self.assertEqual(cells[lang]["versionTextCache"],"NOT_CACHED")
            self.assertEqual(cells[lang]["liveASCVersionLocale"],"NOT_OBSERVED")
            self.assertEqual(cells[lang]["liveStorefrontAvailability"],"NOT_VERIFIED")
        self.assertNotIn("SECRET_FIXTURE",json.dumps(report))
        for mutation in ("wrongID","pendingText","pendingGallery","pendingStorefront","wrongSource",
                         "subtitleWithoutName","invalidStamp","wrongReadiness"):
            if mutation.startswith("pending") and not pending:
                continue
            with self.subTest(mutation=mutation):
                c,g,r=copy.deepcopy(baseline)
                app=c["apps"]["jurajcalc"]
                if mutation=="wrongID":app["id"]=0
                elif mutation=="pendingText":app["verifiedLocalizations"][pending[0]]={}
                elif mutation=="pendingGallery":app["verifiedMedia"]["galleries"][pending[0]]=gallery(pending[0],stamp)
                elif mutation=="pendingStorefront":app["locales"][pending[0]]=dict(stamp)
                elif mutation=="wrongSource":app["verifiedLocalizations"]["sk"]["2.0"]["source"]="public-lookup"
                elif mutation=="subtitleWithoutName":
                    rec=app["verifiedLocalizations"]["sk"]["2.0"]
                    rec.pop("name");rec["subtitle"]="TEST"
                elif mutation=="invalidStamp":app["locales"]["sk"]["date"]="not-a-date"
                elif mutation=="wrongReadiness":r["sk"]["webStatus"]="pending"
                with self.assertRaises((ValueError,KeyError,TypeError)):
                    catalog_coverage(c,g,r)

    def test_cloud_acceptance_workflow_is_pinned_and_nonpublishing(self):
        w=(ROOT/".github/workflows/asc-readonly-acceptance.yml").read_text()
        self.assertIn("workflow_dispatch:",w)
        self.assertIn("expected_sha:",w)
        self.assertIn('test "$GITHUB_SHA" = "$EXPECTED_SHA"',w)
        self.assertIn("contents: read",w)
        self.assertIn("persist-credentials: false",w)
        for flag in ("DEPLOY_ENABLED","METADATA_ENABLED","MEDIA_ENABLED","NEWS_ENABLED"):
            self.assertIn('test "$'+flag+'" = false',w)
        for prohibited in ("git push","deploy-pages@","upload-pages-artifact@","upload-artifact@","--mode publish","contents: write"):
            self.assertNotIn(prohibited,w)
        self.assertIn("python3 tools/asc_acceptance_evidence.py",w)


    def test_asc_diagnostics_redacted_and_stage_specific(self):
        from asc_diagnostics import ASCFailure, diagnostic_record, diagnostic_stage
        from urllib.error import HTTPError
        from unittest.mock import patch
        import os
        from asc_catalog_sync import main as sync_main
        for env,code in (
            ({"ENABLE_ASC_METADATA_SYNC":"true","GITHUB_REF":"refs/heads/main"},"CREDENTIALS_MISSING"),
            ({"ENABLE_ASC_METADATA_SYNC":"true","GITHUB_REF":"refs/heads/main",
              "ASC_PRIVATE_KEY":"SECRET_FIXTURE_BAD_PEM","ASC_KEY_ID":"SECRET_FIXTURE_ID",
              "ASC_ISSUER_ID":"SECRET_FIXTURE_ISSUER"},"PEM_FORMAT")):
            with patch.dict(os.environ,env,clear=True):
                with self.assertRaises(ASCFailure) as caught:sync_main()
                self.assertEqual(caught.exception.record(),{"stage":"credential-config","app":None,"language":None,"code":code})
        for failure,code in ((ValueError("SECRET_FIXTURE_RAW_PAYLOAD"),"VALIDATION_FAILED"),
                             (HTTPError("https://example.invalid/SECRET_FIXTURE_URL",403,"SECRET_FIXTURE_BODY",None,None),"HTTP_403"),
                             (ValueError("Pagination requires review"),"PAGINATION_HOLD")):
            with self.assertRaises(ASCFailure) as caught:
                with diagnostic_stage("localization-list","jurajcalc"):
                    raise failure
            record=caught.exception.record()
            self.assertEqual(record["stage"],"localization-list")
            self.assertEqual(record["app"],"jurajcalc")
            self.assertEqual(record["code"],code)
            self.assertNotIn("SECRET_FIXTURE",json.dumps(record))
        self.assertEqual(diagnostic_record(ValueError("SECRET_FIXTURE"),"SECRET_FIXTURE","SECRET_FIXTURE","SECRET_FIXTURE"),
                         {"stage":"unknown","app":None,"language":None,"code":"VALIDATION_FAILED"})

    def test_asc_public_duplicate_and_locale_failure_hold(self):
        from asc_diagnostics import ASCFailure
        release={"version":"1.0","date":"2026-01-01T00:00:00Z"}
        cache={"schemaVersion":1,"apps":{slug:{"id":aid,"locales":{"sk":dict(release)}} for slug,aid in PUBLIC_IDS.items()}}
        def request(mode):
            def read(host,path,query,token=None):
                if host=="itunes.apple.com":
                    row={"trackId":query["id"],"version":"1.0","currentVersionReleaseDate":release["date"]}
                    return {"results":[row,{**row,"version":"0.9"}] if mode=="duplicate" else [row]}
                if path.endswith("/appStoreVersions"):
                    return {"data":[{"type":"appStoreVersions","id":"v1","attributes":{"platform":"IOS","versionString":"1.0","appVersionState":"READY_FOR_DISTRIBUTION"}}]}
                return {"data":[{"type":"appStoreVersionLocalizations","attributes":{"locale":"sk","whatsNew":"test","description":"test"}}]*2}
            return read
        before=json.dumps(cache,sort_keys=True)
        for mode,stage,code in (("duplicate","public-release","PUBLIC_RELEASE_MISMATCH"),
                                ("locale","locale-inventory","LOCALE_INVENTORY_INVALID")):
            with self.assertRaises(ASCFailure) as caught:
                preview(cache,"mock",request(mode))
            self.assertEqual(caught.exception.record()["stage"],stage)
            self.assertEqual(caught.exception.record()["code"],code)
            self.assertEqual(caught.exception.record()["app"],next(iter(PUBLIC_IDS)))
            self.assertEqual(json.dumps(cache,sort_keys=True),before)

from test_language_expansion import LanguageExpansionTests

if __name__=="__main__":unittest.main()
