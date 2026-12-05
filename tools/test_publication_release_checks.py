import copy
import unittest
from datetime import datetime, timezone, timedelta
from publication_release_checks import evaluate, digest

NOW=datetime(2026,12,4,0,0,tzinfo=timezone.utc)
ID={"appStoreId":"12345","bundleId":"test.example","platform":"IOS","version":"2.0.0","build":"42"}
URL="https://example.test/privacy.html"
SUPPORT="https://example.test/support.html"
def fixtures():
    m={"locale":"sk","group":"MEDIUM","position":0,"placementId":"p1","imageId":"i1",
       "sourceSha256":"a"*64,"specId":"spec1","width":1206,"height":2622}
    protected={"locale":"sk","group":"LARGE","position":0,"placementId":"old","imageId":"oldimage"}
    p={"schemaVersion":1,"identity":ID.copy(),"phase":"draft","releaseType":"AFTER_APPROVAL",
       "locales":{l:{"privacyPolicyUrl":URL,"supportUrl":SUPPORT,"requiredText":["name","description","notes"]} for l in ("sk","en-US")},
       "territories":{"SVK":True,"USA":True,"CHN":False},"accessibility":{"IPHONE":{"supportsDarkInterface":True,"supportsSufficientContrast":False}},
       "media":{"expected":[m],"protected":[protected]}}
    data={"identity":{"identity":ID.copy(),"appVersionState":"PREPARE_FOR_SUBMISSION","appStoreState":"PREPARE_FOR_SUBMISSION",
                      "releaseType":"AFTER_APPROVAL","processingState":"VALID","expired":False},
          "appInfo":[{"locale":l,"name":"Example app","privacyPolicyUrl":URL} for l in p["locales"]],
          "productPage":[{"locale":l,"description":"Example description","notes":"\n".join(["• Example improvement"]*4),"supportUrl":SUPPORT} for l in p["locales"]],
          "availability":[{"territory":k,"available":v} for k,v in p["territories"].items()],
          "accessibility":[{"deviceFamily":"IPHONE","state":"PUBLISHED","supportsDarkInterface":True,"supportsSufficientContrast":False}],
          "media":{"placements":[dict(m,state="ACTIVE",stateDetailsPresent=False),protected.copy()],
                   "direct":[dict(m,state="ACTIVE",stateDetailsPresent=False,assetState="COMPLETE")]}}
    s={"schemaVersion":1,"identity":ID.copy(),"phase":"draft","profileSha256":digest(p),"source":"fixture",
       "groups":{k:{"complete":True,"observedAt":NOW.isoformat(),"data":v} for k,v in data.items()}}
    return p,s

class Tests(unittest.TestCase):
    def setUp(self):
        self.p,self.s=fixtures()
    def report(self):
        return evaluate(self.p,self.s,NOW)
    def data(self,key):
        return self.s["groups"][key]["data"]
    def status(self,key):
        return self.report()["checks"][key]["status"]
    def test_baseline_not_release(self):
        r=self.report()
        self.assertEqual(r["automaticStatus"],"PASS")
        self.assertEqual(r["status"],"HOLD")
        self.assertFalse(r["authorization"])
        self.assertFalse(r["publicReleaseVerified"])
        self.assertEqual(r["provenance"],"fixture")
        self.assertTrue(r["manualRequired"])
    def test_per_locale_url_not_set(self):
        self.data("appInfo")[1]["privacyPolicyUrl"]="https://example.test/?secret=TOKEN"
        r=self.report()
        self.assertEqual(r["checks"]["appInfo"]["status"],"HOLD")
        self.assertEqual(r["checks"]["appInfo"]["issues"][0]["locale"],"en-US")
        self.assertNotIn("TOKEN",str(r))
    def test_wrong_territories_same_count(self):
        self.data("availability")[1]["available"]=False
        self.data("availability")[2]["available"]=True
        self.assertEqual(self.report()["checks"]["availability"]["differing"],["CHN","USA"])
        self.assertEqual(self.status("availability"),"HOLD")
    def test_duplicate_territory(self):
        self.data("availability").append(self.data("availability")[0].copy())
        self.assertEqual(self.status("availability"),"HOLD")
    def test_missing_territory(self):
        self.data("availability").pop()
        self.assertEqual(self.status("availability"),"HOLD")
    def test_not_boolean(self):
        self.data("availability")[0]["available"]=1
        self.assertEqual(self.status("availability"),"HOLD")
    def test_missing_locale_and_text(self):
        self.data("productPage")[0]["notes"]=""
        self.assertEqual(self.status("productPage"),"HOLD")
        self.data("productPage").pop()
        self.assertEqual(self.status("productPage"),"HOLD")
    def test_editorial_reuses_existing_rules(self):
        self.data("productPage")[0]["notes"]="x"*401
        r=self.report()["checks"]["productPage"]
        self.assertEqual(r["status"],"WARNING")
        self.assertEqual(r["editorial"]["sk"]["policyVersion"],"1.1")
    def test_identity_drift(self):
        self.data("identity")["identity"]["build"]="43"
        self.assertEqual(self.status("identity"),"HOLD")
        self.assertEqual(self.status("availability"),"HOLD")
    def test_profile_drift(self):
        self.p["territories"]["CHN"]=True
        self.assertEqual(self.report()["reason"],"invalid-profile-or-evidence-envelope")
    def test_phase_conflict(self):
        self.data("identity")["appStoreState"]="WAITING_FOR_REVIEW"
        self.assertEqual(self.status("identity"),"HOLD")
    def test_postsubmit_not_public(self):
        self.p["phase"]="submitted"
        self.s["phase"]="submitted"
        self.s["profileSha256"]=digest(self.p)
        self.data("identity").update(appVersionState="WAITING_FOR_REVIEW",appStoreState="WAITING_FOR_REVIEW")
        self.assertEqual(self.status("identity"),"PASS")
        self.assertFalse(self.report()["publicReleaseVerified"])
    def test_missing_and_stale(self):
        self.s["groups"]["availability"]["complete"]=False
        self.assertEqual(self.status("availability"),"UNKNOWN")
        self.s["groups"]["media"]["observedAt"]=(NOW-timedelta(seconds=3601)).isoformat()
        self.assertEqual(self.status("media"),"STALE")
    def test_future(self):
        self.s["groups"]["identity"]["observedAt"]=(NOW+timedelta(seconds=1)).isoformat()
        self.assertEqual(self.status("identity"),"STALE")
    def test_accessibility_draft(self):
        self.data("accessibility").append(dict(self.data("accessibility")[0],state="DRAFT"))
        self.assertEqual(self.status("accessibility"),"HOLD")
    def test_accessibility_mismatch(self):
        self.data("accessibility")[0]["supportsSufficientContrast"]=True
        self.assertEqual(self.status("accessibility"),"HOLD")
    def test_complete_not_placement(self):
        self.data("media")["direct"][0]["state"]="ASSET_PROCESSING"
        self.assertEqual(self.status("media"),"PENDING")
        self.data("media")["direct"][0]["state"]="UNKNOWN"
        self.assertEqual(self.status("media"),"HOLD")
    def test_media_identity_and_protected(self):
        self.data("media")["placements"][1]["imageId"]="changed"
        self.assertEqual(self.status("media"),"HOLD")
    def test_media_wrong_dimensions(self):
        self.data("media")["direct"][0]["width"]=999
        self.assertEqual(self.status("media"),"HOLD")
    def test_media_details(self):
        self.data("media")["direct"][0]["stateDetailsPresent"]=True
        self.assertEqual(self.status("media"),"HOLD")
    def test_no_direct_readback(self):
        self.data("media")["direct"]=[]
        self.assertEqual(self.status("media"),"HOLD")
    def test_malformed(self):
        self.s["groups"]["identity"]["observedAt"]="not-a-date"
        self.assertEqual(self.status("identity"),"HOLD")
        self.p["identity"]={}
        self.assertEqual(self.report()["automaticStatus"],"HOLD")

if __name__=="__main__":
    unittest.main()
