#!/usr/bin/env python3
"""Owner-local, read-only evidence for builds attached to verified published versions.

Does not modify the catalog, request draft builds, broaden Apple key roles,
or turn compatibility hints into platform availability. Never prints resource IDs.
"""
import argparse
import getpass
import json
import re
from urllib.error import HTTPError
from asc_localization_preview import (
    BASE, PUBLIC_IDS, current_public, get_json, get_complete,
    published_version, scoped_signer, scope_for,
)

RID = r"[A-Za-z0-9-]{1,100}"
BUILD_FIELDS = {"fields[builds]": "version,processingState,minOsVersion,computedMinMacOsVersion,computedMinVisionOsVersion"}
BUNDLE_FIELDS = {"include": "buildBundles", "fields[builds]": "version,processingState,buildBundles",
                 "fields[buildBundles]": "bundleType,isIosBuildMacAppStoreCompatible", "limit[buildBundles]": 50}


def diagnostic_scope(path, query):
    if re.fullmatch(r"/v1/appStoreVersions/"+RID+r"/build", path) and query == BUILD_FIELDS:
        return "GET "+path+"?fields[builds]="+BUILD_FIELDS["fields[builds]"]
    if re.fullmatch(r"/v1/builds/"+RID, path) and query == BUNDLE_FIELDS:
        return "GET "+path+"?"+"&".join(k+"="+str(v) for k,v in query.items() if k != "limit[buildBundles]")
    if any(path == f"/v1/apps/{app_id}/appStoreVersions" for app_id in PUBLIC_IDS.values()):
        return scope_for(path, query)
    raise ValueError("Unapproved build evidence request")


def os_version(value):
    return value if isinstance(value,str) and re.fullmatch(r"\d+(?:\.\d+){0,3}",value) else None


def one_build(doc):
    row=doc.get("data")
    if not isinstance(row,dict) or row.get("type")!="builds" or not re.fullmatch(RID,str(row.get("id",""))):
        raise ValueError("Unexpected build resource")
    attrs=row.get("attributes",{})
    if attrs.get("processingState")!="VALID":
        raise ValueError("Build not valid")
    return row


def bundle_evidence(doc, build_id, build_number):
    row=one_build(doc)
    if row["id"]!=build_id or row["attributes"].get("version")!=build_number:
        raise ValueError("Build identity mismatch")
    relation=row.get("relationships",{}).get("buildBundles",{})
    if relation.get("links",{}).get("next") or doc.get("links",{}).get("next"):
        raise ValueError("Partial bundle inventory")
    links=relation.get("data")
    included=doc.get("included")
    if not isinstance(links,list) or not 1<=len(links)<=50 or not isinstance(included,list):
        raise ValueError("Missing complete bundle linkage")
    ids=set()
    for item in links:
        if item.get("type")!="buildBundles" or not re.fullmatch(RID,str(item.get("id",""))) or item["id"] in ids:
            raise ValueError("Invalid bundle linkage")
        ids.add(item["id"])
    found={}
    for item in included:
        if item.get("type")!="buildBundles" or item.get("id") not in ids or item["id"] in found:
            raise ValueError("Unexpected included bundle")
        found[item["id"]]=item.get("attributes",{})
    if set(found)!=ids:
        raise ValueError("Incomplete bundle evidence")
    # Report the observed types without assuming a main-bundle enum value.
    types={}
    for a in found.values():
        k=a.get("bundleType")
        if not isinstance(k,str) or not re.fullmatch(r"[A-Z0-9_]{1,80}",k):
            k="UNKNOWN"
        v=a.get("isIosBuildMacAppStoreCompatible")
        counts=types.setdefault(k,{"true":0,"false":0,"unknown":0})
        counts["true" if v is True else "false" if v is False else "unknown"]+=1
    return types


def inspect(cache, signer, request=get_json):
    if cache.get("schemaVersion")!=1 or set(cache.get("apps",{}))!=set(PUBLIC_IDS):
        raise ValueError("Unexpected catalog inventory")
    result={}
    for slug, app_id in PUBLIC_IDS.items():
        stage="public-release"
        try:
            app=cache["apps"][slug]
            if app.get("id")!=app_id:raise ValueError("App ID mismatch")
            release=app["locales"]["sk"]
            public=request("itunes.apple.com","/lookup",{"id":app_id,"country":"sk","entity":"software"})
            if sum(current_public(r,app_id,release) for r in public.get("results",[]))!=1:
                raise ValueError("Public release mismatch")
            stage="published-version"
            version=published_version(get_complete(request(
                "api.appstoreconnect.apple.com",f"/v1/apps/{app_id}/appStoreVersions",
                {"filter[platform]":"IOS","filter[versionString]":release["version"],"limit":200},signer)),release["version"])
            stage="attached-build"
            row=one_build(request("api.appstoreconnect.apple.com",
                f"/v1/appStoreVersions/{version}/build",dict(BUILD_FIELDS),signer))
            a=row["attributes"];number=a.get("version")
            if not isinstance(number,str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,3}",number):
                raise ValueError("Unexpected build number")
            evidence={"version":release["version"],"date":release["date"],"build":number,
                "minOsVersion":os_version(a.get("minOsVersion")),
                "computedMinMacOsVersion":os_version(a.get("computedMinMacOsVersion")),
                "computedMinVisionOsVersion":os_version(a.get("computedMinVisionOsVersion"))}
            stage="included-bundles"
            evidence["bundleSignals"]=bundle_evidence(request("api.appstoreconnect.apple.com",
                f"/v1/builds/{row['id']}",dict(BUNDLE_FIELDS),signer),row["id"],number)
            result[slug]=dict(evidence,status="observed")
        except Exception as exc:
            value={"status":"held","stage":stage,"reason":type(exc).__name__}
            if isinstance(exc,HTTPError):value["http"]=exc.code
            result[slug]=value
    return {"readOnly":True,"catalogWrites":0,"appleWrites":0,
            "platformBadgesAuthorized":False,"apps":result}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-path",required=True)
    parser.add_argument("--key-id",required=True)
    parser.add_argument("--issuer-id",required=True)
    args=parser.parse_args()
    cache=json.loads((BASE/"catalog.json").read_text(encoding="utf-8"))
    signer=scoped_signer(args.key_path,args.key_id,args.issuer_id,scope_policy=diagnostic_scope)
    print(json.dumps(inspect(cache,signer),ensure_ascii=False,indent=2))


if __name__=="__main__":
    import sys
    try:main()
    except Exception as exc:
        print("Build evidence stopped ("+type(exc).__name__+"); no writes",file=sys.stderr)
        sys.exit(1)
