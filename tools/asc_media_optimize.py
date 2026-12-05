#!/usr/bin/env python3
"""Lossless derived web assets; raw ASC exports remain untouched."""
import copy
import hashlib
import io
import re
from pathlib import Path

ENCODING = "webp-lossless-v1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def derived_path(slug, value):
    if not re.fullmatch(r"[a-z0-9-]+", slug) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("Invalid derived media identity")
    return f"assets/appstore/verified-media/{slug}/{value}.webp"


def encode_png(data, item, slug):
    from PIL import Image
    if len(data) > 5 * 1024 * 1024 or digest(data) != item["sha256"]:
        raise ValueError("Source image integrity failure")
    with Image.open(io.BytesIO(data)) as original:
        if original.format != "PNG" or original.size != (item["width"], item["height"]):
            raise ValueError("Source image identity failure")
        if not (200 <= original.width < original.height <= 4096 and original.width * original.height <= 12_000_000):
            raise ValueError("Invalid source dimensions")
        original.load()
        # Do not silently reduce high-bit-depth, orientation or other unusual input.
        if original.mode not in ("RGB", "RGBA") or original.getexif().get(274, 1) != 1:
            return item, data
        profile = original.info.get("icc_profile")
        params = dict(lossless=True, method=2, exact=True)
        if profile is not None:
            params["icc_profile"] = profile
        target = io.BytesIO()
        original.save(target, format="WEBP", **params)
        encoded = target.getvalue()
        if len(encoded) >= len(data):
            return item, data
        with Image.open(io.BytesIO(encoded)) as decoded:
            decoded.load()
            if (decoded.format != "WEBP" or decoded.size != original.size or
                    decoded.info.get("icc_profile") != profile or
                    decoded.convert("RGBA").tobytes() != original.convert("RGBA").tobytes()):
                raise ValueError("Lossless media verification failed")
    sha = digest(encoded)
    record = dict(item, path=derived_path(slug, sha), sha256=sha,
                  sourceSha256=item["sha256"], encoding=ENCODING)
    return record, encoded


def optimize_media(catalog, blobs, cache=None, root=None, workers=1):
    """Convert fresh PNG screenshots, deduplicate by source, preserve held galleries.

    Previous optimized files are reusable only for the same source hash and
    verified derived bytes. Icons are untouched. No network or Apple writes.
    """
    from concurrent.futures import ThreadPoolExecutor
    out = copy.deepcopy(catalog)
    result = dict(blobs)
    pending = {}
    previous = {}
    if cache is not None and root is not None:
        for slug, app in cache.get("apps", {}).items():
            for gallery in app.get("verifiedMedia", {}).get("galleries", {}).values():
                for item in gallery.get("images", []):
                    if item.get("encoding") == ENCODING:
                        previous[(slug, item.get("sourceSha256"))] = item
    for slug, app in out["apps"].items():
        for gallery in app.get("verifiedMedia", {}).get("galleries", {}).values():
            for index, item in enumerate(gallery.get("images", [])):
                path = item["path"]
                if path in blobs and path.endswith(".png"):
                    pending.setdefault((slug, path), []).append((gallery, index, item))

    def convert(entry):
        (slug, path), refs = entry
        item = refs[0][2]
        data = blobs[path]
        prior = previous.get((slug, item["sha256"]))
        if prior is not None:
            try:
                expected = derived_path(slug, prior["sha256"])
                base = Path(root).resolve()
                file = (base / expected).resolve()
                if (prior["path"] == expected and file.is_relative_to(base) and
                        (prior["width"], prior["height"]) == (item["width"], item["height"]) and
                        file.is_file() and file.stat().st_size <= 5 * 1024 * 1024):
                    cached = file.read_bytes()
                    if digest(data) == item["sha256"] and digest(cached) == prior["sha256"]:
                        return refs, prior, cached
            except (OSError, KeyError, ValueError, TypeError):
                pass
        record, encoded = encode_png(data, item, slug)
        return refs, record, encoded

    with ThreadPoolExecutor(max_workers=max(1, min(workers, 4))) as pool:
        for refs, record, encoded in pool.map(convert, pending.items()):
            result[record["path"]] = encoded
            for gallery, index, item in refs:
                gallery["images"][index] = dict(record)
    referenced = set()
    for app in out["apps"].values():
        media = app.get("verifiedMedia", {})
        if "icon" in media:
            referenced.add(media["icon"]["image"]["path"])
        for gallery in media.get("galleries", {}).values():
            referenced.update(item["path"] for item in gallery["images"])
    return out, {path: data for path, data in result.items() if path in referenced}


def checked_media_records(catalog):
    """Validate identities and image references; return slug, kind, item."""
    from asc_localization_preview import PUBLIC_IDS, LANGUAGES
    from asc_media_sync import GROUPS, LEGACY, media_path, same_release
    if catalog.get("schemaVersion")!=1 or set(catalog.get("apps",{}))!=set(PUBLIC_IDS):
        raise ValueError("Invalid media catalog")
    records=[]
    for slug, app_id in PUBLIC_IDS.items():
        app=catalog["apps"][slug]
        if app.get("id")!=app_id:raise ValueError("App identity mismatch")
        media=app.get("verifiedMedia",{})
        if not isinstance(media,dict) or set(media)-{"icon","galleries"}:
            raise ValueError("Invalid media fields")
        icon=media.get("icon")
        if icon is not None:
            if set(icon)!={"version","date","source","image"} or icon["source"]!="public-app-store":
                raise ValueError("Invalid icon provenance")
            records.append((slug,"icon",icon["image"]))
        for lang,g in media.get("galleries",{}).items():
            if (lang not in LANGUAGES or set(g)!={"version","date","source","language","method","displayGroup","images"}
                    or g["language"]!=lang or g["source"]!="app-store-connect"
                    or g["method"] not in ("asset-library","screenshot-sets")
                    or g["displayGroup"] not in (GROUPS if g["method"]=="asset-library" else LEGACY)
                    or not isinstance(g["images"],list) or not 1<=len(g["images"])<=8
                    or len({i["sha256"] for i in g["images"]})!=len(g["images"])):
                raise ValueError("Invalid gallery provenance")
            records.extend((slug,"screenshot",i) for i in g["images"])
        # Old verified media may be retained, but a release stamp must refer to
        # an observed release in this app's existing current/history records.
        stamps={(r["version"],r["date"]) for r in app["locales"].values()}
        for r in app["locales"].values():
            stamps.update((x["version"],x["date"]) for x in r.get("history",[]))
        for r in ([icon] if icon is not None else [])+list(media.get("galleries",{}).values()):
            if (r["version"],r["date"]) not in stamps:
                raise ValueError("Unknown media release stamp")
    for slug,kind,item in records:
        ext=Path(item["path"]).suffix[1:]
        fields={"path","sha256","width","height"}
        if ext=="webp":
            fields|={"encoding","sourceSha256"}
            if kind!="screenshot" or item.get("encoding")!=ENCODING or not re.fullmatch(r"[a-f0-9]{64}",item.get("sourceSha256","")):
                raise ValueError("Invalid derived image provenance")
        if set(item)!=fields or item["path"]!=media_path(slug,item["sha256"],ext):
            raise ValueError("Invalid media reference")
        if type(item["width"])!=int or type(item["height"])!=int or not 64<=item["width"]<=4096 or not 64<=item["height"]<=4096 or item["width"]*item["height"]>12_000_000:
            raise ValueError("Invalid media dimensions")
        if kind=="icon" and item["width"]!=item["height"]:raise ValueError("Invalid icon dimensions")
        if kind=="screenshot" and not 200<=item["width"]<item["height"]:raise ValueError("Invalid screenshot dimensions")
    return records


def verify_media_bytes(item, data):
    from asc_media_sync import image_info
    if digest(data)!=item["sha256"] or image_info(data)!=(Path(item["path"]).suffix[1:],item["width"],item["height"]):
        raise ValueError("Media file integrity failure")


def atomic_catalog(path, catalog):
    import json
    import os
    import tempfile
    fd,tmp=tempfile.mkstemp(prefix=".asc-catalog-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            f.write(json.dumps(catalog,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
        os.chmod(tmp,0o644);os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def apply_staged(root,stage):
    import json
    from asc_media_sync import persist, MAX_BYTES, RUN_BYTES
    root=Path(root).resolve();stage=Path(stage).resolve()
    if stage.is_relative_to(root) or not stage.is_dir():raise ValueError("Unsafe stage")
    path=root/"assets/appstore/catalog.json"
    old=json.loads(path.read_text(encoding="utf-8"))
    candidate=json.loads((stage/"catalog.json").read_text(encoding="utf-8"))
    def storefronts(c):
        return {slug:{k:v for k,v in app.items() if k not in ("verifiedLocalizations","verifiedMedia")}
                for slug,app in c["apps"].items()}
    if storefronts(old)!=storefronts(candidate):raise ValueError("Stale staged storefront data")
    records=checked_media_records(candidate)
    by_path={i["path"]:i for _,_,i in records}
    blobs={};total=0
    for p in (stage/"assets/appstore/verified-media").rglob("*"):
        if p.is_symlink():raise ValueError("Unsafe staged media")
        if not p.is_file():continue
        rel=p.relative_to(stage).as_posix()
        if rel not in by_path or p.stat().st_size>MAX_BYTES:raise ValueError("Unexpected staged media")
        total+=p.stat().st_size
        if total>RUN_BYTES:raise ValueError("Staged media budget")
        data=p.read_bytes()
        verify_media_bytes(by_path[rel],data);blobs[rel]=data
    out,optimized=optimize_media(candidate,blobs,cache=old,root=root,workers=4)
    for _,_,item in checked_media_records(out):
        rel=item["path"]
        if rel in optimized:
            data=optimized[rel]
        else:
            p=(root/rel).resolve()
            if not p.is_relative_to(root) or not p.is_file() or p.stat().st_size>MAX_BYTES:
                raise ValueError("Missing retained media")
            data=p.read_bytes()
        verify_media_bytes(item,data)
    persist(root,optimized)
    atomic_catalog(path,out)
    return {"sourceBytes":total,"storedBytes":sum(map(len,optimized.values())),"storedFiles":len(optimized),"appleWrites":0}


def main():
    import json
    import os
    from asc_localization_preview import ROOT
    if os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_ACTIONS")!="true":
        raise ValueError("Only authorized main workflow may apply staged media")
    if any(os.environ.get(k) for k in ("ASC_PRIVATE_KEY","ASC_KEY_ID","ASC_ISSUER_ID")):
        raise ValueError("Media converter must not have ASC credentials")
    print(json.dumps(apply_staged(ROOT,Path(os.environ["RUNNER_TEMP"])/"asc-media-candidate")))


if __name__=="__main__":
    import sys
    try:main()
    except Exception as exc:
        print("Media optimization stopped ("+type(exc).__name__+"); deploy not authorized",file=sys.stderr)
        sys.exit(1)
