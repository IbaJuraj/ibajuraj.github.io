#!/usr/bin/env python3
"""Read only published App Store images; local candidate or gated scheduled refresh."""
import argparse
import copy
import getpass
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from asc_localization_preview import (ROOT, BASE, PUBLIC_IDS, LANGUAGES, NoRedirect,
    current_public, published_version, get_complete, get_json, scoped_signer)

MAX_BYTES = 5 * 1024 * 1024
RUN_BYTES = 100 * 1024 * 1024
MAX_GALLERY_IMAGES = 8

class MediaBudgetHold(ValueError):
    pass

def capacity_plan(language_codes, app_slugs=PUBLIC_IDS, images_per_gallery=MAX_GALLERY_IMAGES):
    """Worst-case complete-gallery batches; planning only, never provider operations."""
    from language_profile import MAX_LANGUAGES, WEB_KEY
    codes=list(language_codes);apps=list(app_slugs)
    if (not 1<=len(codes)<=MAX_LANGUAGES or any(not isinstance(c,str) or not WEB_KEY.fullmatch(c) for c in codes)
            or len(codes)!=len(set(codes)) or not apps or len(apps)!=len(set(apps))
            or not set(apps)<=set(PUBLIC_IDS) or type(images_per_gallery) is not int or not 1<=images_per_gallery<=MAX_GALLERY_IMAGES):
        raise ValueError("Invalid media capacity inventory")
    jobs=[(slug,None,1) for slug in apps]+[(slug,lang,images_per_gallery) for slug in apps for lang in codes]
    batches=[];batch=[];used=0
    for slug,lang,count in jobs:
        size=count*MAX_BYTES
        if size>RUN_BYTES:raise MediaBudgetHold("Run byte budget exceeded")
        if batch and used+size>RUN_BYTES:
            batches.append({"items":batch,"maxBytes":used});batch=[];used=0
        batch.append({"app":slug,"language":lang,"images":count});used+=size
    if batch:batches.append({"items":batch,"maxBytes":used})
    return {"languages":len(codes),"apps":len(apps),"images":sum(x[2] for x in jobs),"maxBytes":sum(b["maxBytes"] for b in batches),"batches":batches,"singleRunGuaranteed":len(batches)==1}
ASC = "api.appstoreconnect.apple.com"
PLACEMENTS = {"filter[placementType]":"APP_SCREENSHOT","sort":"placementGroupPosition",
              "include":"image","fields[appAssetLibraryImages]":"state,imageAsset","limit":200}
# Prefer modern Dynamic Island galleries over older Face ID/Notch profiles.
# MEDIUM is the exact published placement profile used by Kalkulačka B66 (1206x2622).
GROUPS = ("IPHONE_DYNAMIC_ISLAND_LARGE_PROFILE","IPHONE_DYNAMIC_ISLAND_MEDIUM_PROFILE","IPHONE_DYNAMIC_ISLAND_PROFILE",
          "IPHONE_FACE_ID_LARGE_PROFILE","IPHONE_NOTCH_LARGE_PROFILE","IPHONE_FACE_ID_PROFILE","IPHONE_NOTCH_PROFILE")
LEGACY = ("APP_IPHONE_69","APP_IPHONE_67","APP_IPHONE_65","APP_IPHONE_61",
          "APP_IPHONE_58","APP_IPHONE_55","APP_IPHONE_47","APP_IPHONE_40")

def resource_id(row, kind):
    value = row.get("id")
    if row.get("type") != kind or not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9-]{1,100}",value):
        raise ValueError("Invalid resource")
    return value

def image_url(url):
    if not isinstance(url,str) or len(url)>2048:
        raise ValueError("Invalid media URL")
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or not p.hostname.endswith(".mzstatic.com") or p.username or p.password or p.port not in (None,443) or p.fragment or p.query:
        raise ValueError("Untrusted media URL")
    if any(c in url for c in "{}\\\r\n"):
        raise ValueError("Unresolved media URL")
    return url

def download(url):
    # No JWT, no cookies, no redirects and no visitor-side Apple requests.
    req=Request(image_url(url),method="GET",headers={"Accept":"image/png,image/jpeg"})
    with build_opener(NoRedirect()).open(req,timeout=25) as resp:
        image_url(resp.geturl())
        data=resp.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("Media too large")
    return data

def webp_lossless_dimensions(data):
    """Bounded RIFF/VP8L container checks; complete decode checked at conversion/browser."""
    if len(data)<26 or data[:4]!=b"RIFF" or data[8:12]!=b"WEBP" or struct.unpack_from("<I",data,4)[0]!=len(data)-8:
        raise ValueError("Invalid WebP container")
    pos=12; dims=None; canvas=None; flags=0; seen=set()
    while pos+8<=len(data):
        kind=data[pos:pos+4]; n=struct.unpack_from("<I",data,pos+4)[0]
        start=pos+8; end=start+n; padded=end+(n&1)
        if padded>len(data) or kind in seen or (n&1 and data[end]!=0) or dims is not None:
            raise ValueError("Invalid WebP chunk")
        if kind==b"VP8X":
            if pos!=12 or n!=10:raise ValueError("Invalid WebP extended header")
            flags=data[start]
            if flags&~0x30 or data[start+1:start+4]!=b"\0\0\0":raise ValueError("Unsupported WebP feature")
            canvas=(1+int.from_bytes(data[start+4:start+7],"little"),1+int.from_bytes(data[start+7:start+10],"little"))
        elif kind==b"ICCP":
            if canvas is None or not flags&0x20 or n==0:raise ValueError("Unexpected WebP profile")
        elif kind==b"VP8L":
            if n<=5 or data[start]!=0x2f:raise ValueError("Invalid lossless WebP")
            bits=struct.unpack_from("<I",data,start+1)[0]
            if bits>>29:raise ValueError("Unsupported lossless WebP version")
            dims=(1+(bits&0x3fff),1+((bits>>14)&0x3fff))
        else:
            raise ValueError("Not a supported lossless WebP")
        seen.add(kind); pos=padded
    if pos!=len(data) or dims is None or (canvas is not None and canvas!=dims) or bool(flags&0x20)!=(b"ICCP" in seen):
        raise ValueError("Incomplete lossless WebP")
    return dims

def image_info(data):
    # Bounded container validation; browser decode is a further acceptance gate.
    if not isinstance(data,bytes) or not 32<=len(data)<=MAX_BYTES:
        raise ValueError("Invalid media size")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        pos=8; dims=None; idat=False; ended=False
        while pos+12<=len(data):
            size=struct.unpack_from(">I",data,pos)[0]; kind=data[pos+4:pos+8]; end=pos+12+size
            if end>len(data) or zlib.crc32(data[pos+4:end-4])!=struct.unpack_from(">I",data,end-4)[0]:
                raise ValueError("Invalid PNG chunk")
            if pos==8:
                if kind!=b"IHDR" or size!=13: raise ValueError("Invalid PNG header")
                dims=struct.unpack_from(">II",data,pos+8)
            if kind==b"IDAT": idat=True
            if kind==b"IEND":
                ended=(size==0 and end==len(data)); break
            pos=end
        if not (dims and idat and ended): raise ValueError("Incomplete PNG")
        w,h=dims; ext="png"
    elif data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
        pos=2; dims=None; scan=False
        while pos+4<=len(data):
            if data[pos]!=255: raise ValueError("Invalid JPEG marker")
            while pos<len(data) and data[pos]==255:pos+=1
            if pos>=len(data): break
            marker=data[pos];pos+=1
            if marker==0xDA: scan=True;break
            if marker in (0xD8,0xD9,0x00) or pos+2>len(data):break
            size=struct.unpack_from(">H",data,pos)[0]
            if size<2 or pos+size>len(data):raise ValueError("Invalid JPEG segment")
            if marker in (0xC0,0xC1,0xC2) and size>=8:
                h,w=struct.unpack_from(">HH",data,pos+3);dims=(w,h)
            pos+=size
        if not dims or not scan: raise ValueError("Incomplete JPEG")
        w,h=dims;ext="jpg"
    elif data[:4]==b"RIFF" and data[8:12]==b"WEBP":
        w,h=webp_lossless_dimensions(data);ext="webp"
    else: raise ValueError("Unsupported image")
    if not 64<=w<=4096 or not 64<=h<=4096 or w*h>12_000_000:raise ValueError("Invalid dimensions")
    return ext,w,h

def screenshot_url(asset):
    w,h=asset.get("width"),asset.get("height")
    if type(w)!=int or type(h)!=int or not 200<=w<=4096 or not w<h<=4096:
        raise ValueError("Not a portrait screenshot")
    width=min(w,820);height=round(h*width/w)
    template=asset.get("templateUrl")
    if not isinstance(template,str) or not all(t in template for t in ("{w}","{h}","{f}")):
        raise ValueError("Unknown image template")
    return image_url(template.replace("{w}",str(width)).replace("{h}",str(height)).replace("{f}","png"))

from asc_diagnostics import diagnostic_record

def media_diagnostic(exc,stage,slug,lang=None):
    record=diagnostic_record(exc,stage,slug,lang)
    # The private report remains on the runner; expose only finite safe codes
    # so a later acceptance HOLD can be diagnosed without uploading that report.
    print("ASC media HOLD "+json.dumps(record,sort_keys=True),file=sys.stderr)
    return record

class MediaHold(ValueError):
    def __init__(self, stage, state):
        super().__init__(stage)
        self.stage=stage
        self.state=state if isinstance(state,str) and re.fullmatch(r"[A-Z0-9_]{1,60}",state) else "UNKNOWN"

def modern_assets(doc):
    rows=get_complete(doc)
    included={}
    for item in doc.get("included",[]):
        if item.get("type")!="appAssetLibraryImages":continue
        rid=resource_id(item,"appAssetLibraryImages")
        if rid in included:raise ValueError("Duplicate included image")
        included[rid]=item.get("attributes",{})
    grouped={}
    seen=set()
    for row in rows:
        rid=resource_id(row,"appAssetLibraryPlacements")
        if rid in seen:raise ValueError("Duplicate placement")
        seen.add(rid)
        a=row.get("attributes",{})
        if a.get("placementType")!="APP_SCREENSHOT" or a.get("mediaType")!="IMAGE":raise ValueError("Unexpected placement")
        group=a.get("placementGroup")
        if group not in GROUPS:continue
        grouped.setdefault(group,[]).append(row)
    for group in GROUPS:
        if group not in grouped:continue
        result=[]
        for row in grouped[group]:
            # ACTIVE observed on exact current published iOS localizations (2026-12-01).
            # Keep approval and active placement checks separate from image approval.
            if row["attributes"].get("state") not in ("PARENT_APPROVED","ACTIVE"):raise ValueError("Placement not approved")
            linked=row.get("relationships",{}).get("image",{}).get("data",{})
            rid=resource_id(linked,"appAssetLibraryImages")
            a=included.get(rid,{})
            if a.get("state")!="APPROVED":raise MediaHold("asset-state",a.get("state"))
            result.append(screenshot_url(a.get("imageAsset") or {}))
        if not 1<=len(result)<=MAX_GALLERY_IMAGES:raise ValueError("Invalid placement count")
        return group,result[:8]
    return None,[]

def legacy_assets(localization,signer,request):
    rows=get_complete(request(ASC,f"/v1/appStoreVersionLocalizations/{localization}/appScreenshotSets",{"limit":200},signer))
    groups={}
    for row in rows:
        rid=resource_id(row,"appScreenshotSets")
        group=row.get("attributes",{}).get("screenshotDisplayType")
        if group in LEGACY:
            if group in groups:raise ValueError("Duplicate screenshot set")
            groups[group]=rid
    for group in LEGACY:
        if group not in groups:continue
        rows=get_complete(request(ASC,f"/v1/appScreenshotSets/{groups[group]}/appScreenshots",{"limit":200},signer))
        result=[];seen=set()
        for row in rows:
            rid=resource_id(row,"appScreenshots")
            if rid in seen:raise ValueError("Duplicate screenshot")
            seen.add(rid)
            a=row.get("attributes",{})
            if a.get("assetDeliveryState",{}).get("state")!="COMPLETE":raise ValueError("Screenshot incomplete")
            result.append(screenshot_url(a.get("imageAsset") or {}))
        if not result:continue
        if len(result)>MAX_GALLERY_IMAGES:raise ValueError("Invalid screenshot count")
        return group,result[:8]
    return None,[]

def localized_assets(localization,signer,request):
    try:
        doc=request(ASC,f"/v1/appStoreVersionLocalizations/{localization}/placements",dict(PLACEMENTS),signer)
        group,urls=modern_assets(doc)
        if urls:return "asset-library",group,urls
        if doc.get("data"):
            return "asset-library",None,[]
    except HTTPError as exc:
        # Only explicit endpoint unavailability permits the compatibility reader.
        if exc.code not in (404,410):raise
    group,urls=legacy_assets(localization,signer,request)
    return "screenshot-sets",group,urls

def same_release(record,release):
    return record.get("version")==release["version"] and record.get("date")==release["date"]

def media_path(slug,digest,ext):
    if slug not in PUBLIC_IDS or not re.fullmatch(r"[a-f0-9]{64}",digest) or ext not in ("png","jpg","webp"):
        raise ValueError("Invalid media path")
    return f"assets/appstore/verified-media/{slug}/{digest}.{ext}"

def media_record(slug, data, kind):
    ext,w,h=image_info(data)
    if ext not in ("png","jpg"):raise ValueError("Unexpected upstream media encoding")
    if kind=="icon" and w!=h:raise ValueError("Non-square icon")
    if kind=="screenshot" and not 200<=w<h:raise ValueError("Non-portrait screenshot")
    digest=hashlib.sha256(data).hexdigest()
    return {"path":media_path(slug,digest,ext),"sha256":digest,"width":w,"height":h}

def collect(cache, signer, request=get_json, fetch=download):
    """Only public current version, exact ASC locale, ordered complete galleries."""
    out=copy.deepcopy(cache); blobs={}; report={}; used=0
    if out.get("schemaVersion")!=1 or set(out.get("apps",{}))!=set(PUBLIC_IDS):raise ValueError("Invalid catalog")
    def fetch_record(slug,url,kind):
        nonlocal used
        if used>=RUN_BYTES:raise MediaBudgetHold("Run byte budget exceeded")
        data=fetch(image_url(url))
        if not isinstance(data,bytes):raise ValueError("Invalid image bytes")
        used+=len(data)
        if used>RUN_BYTES:raise MediaBudgetHold("Run byte budget exceeded")
        item=media_record(slug,data,kind)
        return item,data
    for slug,app_id in PUBLIC_IDS.items():
        app=out["apps"][slug]; release=app["locales"]["sk"]
        if app["id"]!=app_id:raise ValueError("App ID mismatch")
        status={"icon":"held","locales":{}};report[slug]=status
        try:
            rows=request("itunes.apple.com","/lookup",{"id":app_id,"country":"sk","entity":"software"}).get("results",[])
            public=[x for x in rows if isinstance(x,dict) and current_public(x,app_id,release)] if isinstance(rows,list) else []
            if len(public)!=1 or sum(isinstance(x,dict) and x.get("trackId")==app_id for x in rows)!=1:
                raise ValueError("Public release mismatch")
            versions=get_complete(request(ASC,f"/v1/apps/{app_id}/appStoreVersions",
                        {"filter[platform]":"IOS","filter[versionString]":release["version"],"limit":200},signer))
            vid=published_version(versions,release["version"])
            localizations=get_complete(request(ASC,f"/v1/appStoreVersions/{vid}/appStoreVersionLocalizations",{"limit":200},signer))
            exact={}
            for loc in localizations:
                rid=resource_id(loc,"appStoreVersionLocalizations")
                lang=next((k for k,v in LANGUAGES.items() if v==loc.get("attributes",{}).get("locale")),None)
                if lang is None:continue
                if lang in exact:raise ValueError("Duplicate locale")
                exact[lang]=rid
        except Exception as exc:
            status["held"]=type(exc).__name__
            status["diagnostic"]=media_diagnostic(exc,"media-inventory",slug)
            if isinstance(exc,HTTPError):status["http"]=exc.code
            continue
        media=app.setdefault("verifiedMedia",{})
        stamp={"version":release["version"],"date":release["date"]}
        try:
            item,data=fetch_record(slug,public[0].get("artworkUrl512"),"icon")
            media["icon"]={**stamp,"source":"public-app-store","image":item}
            blobs[item["path"]]=data;status["icon"]="verified"
        except MediaBudgetHold:
            raise
        except Exception as exc:
            status["icon"]="held:"+type(exc).__name__
            status["iconDiagnostic"]=media_diagnostic(exc,"media-icon",slug)
        galleries=media.setdefault("galleries",{})
        for lang in LANGUAGES:
            if lang not in exact:
                # Definitive complete inventory: no stale claimed exact localization.
                if same_release(galleries.get(lang,{}),release):galleries.pop(lang,None)
                status["locales"][lang]={"status":"missing"}
                continue
            try:
                method,group,urls=localized_assets(exact[lang],signer,request)
                if not urls:
                    if same_release(galleries.get(lang,{}),release):galleries.pop(lang,None)
                    status["locales"][lang]={"status":"no-supported-iphone-gallery"}
                    continue
                batch=[fetch_record(slug,url,"screenshot") for url in urls]
                if len({x[0]["sha256"] for x in batch})!=len(batch):raise ValueError("Duplicate gallery image")
                galleries[lang]={**stamp,"source":"app-store-connect","language":lang,
                                 "method":method,"displayGroup":group,"images":[x[0] for x in batch]}
                blobs.update({item["path"]:data for item,data in batch})
                status["locales"][lang]={"status":"verified","count":len(batch),"method":method,"group":group}
            except MediaBudgetHold:
                raise
            except Exception as exc:
                result={"status":"held","reason":type(exc).__name__,
                        "diagnostic":media_diagnostic(exc,"media-gallery",slug,lang)}
                if isinstance(exc,HTTPError):result["http"]=exc.code
                if isinstance(exc,MediaHold):result.update(stage=exc.stage,state=exc.state)
                status["locales"][lang]=result
    return out,blobs,report

def persist(root, blobs):
    for relative,data in blobs.items():
        path=root/relative
        if not path.resolve().is_relative_to(root.resolve()):raise ValueError("Unsafe output")
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():
            if path.read_bytes()!=data:raise ValueError("Media digest collision")
            continue
        fd,tmp=tempfile.mkstemp(prefix=".media-",dir=path.parent)
        try:
            with os.fdopen(fd,"wb") as stream:stream.write(data)
            os.chmod(tmp,0o644);os.replace(tmp,path)
        finally:Path(tmp).unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,help="New candidate directory outside repository")
    args=parser.parse_args();output=args.output.resolve()
    if output.is_relative_to(ROOT) or output.exists():raise ValueError("Choose new outside directory")
    signer=scoped_signer(getpass.getpass("Local private key path (hidden): ").strip(),
        getpass.getpass("Key ID (hidden): ").strip(),getpass.getpass("Issuer ID (hidden): ").strip())
    cache=json.loads((BASE/"catalog.json").read_text())
    out,blobs,report=collect(cache,signer)
    output.mkdir(mode=0o700)
    persist(output,blobs)
    (output/"catalog.json").write_text(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    summary={"readOnly":True,"productionWrite":False,"files":len(blobs),"bytes":sum(map(len,blobs.values())),"apps":report}
    (output/"report.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":
    try:main()
    except Exception as exc:
        print("Media preview stopped ("+type(exc).__name__+"); no production changes",file=sys.stderr)
        sys.exit(1)
