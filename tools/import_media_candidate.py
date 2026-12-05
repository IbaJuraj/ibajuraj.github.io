#!/usr/bin/env python3
"""Offline import of an owner-reviewed optimized media bundle, never network/write API."""
import argparse
import copy
import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import Path
from asc_localization_preview import BASE, ROOT, PUBLIC_IDS, LANGUAGES
from asc_media_sync import MAX_BYTES, RUN_BYTES, persist
from asc_media_optimize import checked_media_records, verify_media_bytes, atomic_catalog


def require(condition, reason):
    if not condition:raise ValueError(reason)


def read_bundle(archive, expected_sha, base_bytes):
    require(re.fullmatch(r"[a-f0-9]{64}",expected_sha), "Invalid bundle SHA-256")
    archive=Path(archive)
    require(archive.is_file() and archive.stat().st_size<=RUN_BYTES,"Invalid bundle size")
    raw=archive.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==expected_sha,"Bundle SHA-256 mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        require(len(names)==len(set(names)) and len(names)<=202,"Duplicate or excessive bundle entries")
        require(all(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1
                    and i.file_size<=MAX_BYTES for i in infos),"Unsafe bundle entry")
        require(sum(i.file_size for i in infos)<=RUN_BYTES,"Bundle decompression budget exceeded")
        require({"catalog.json","import-manifest.json"}<=set(names),"Missing bundle metadata")
        candidate=json.loads(z.read("catalog.json"))
        manifest=json.loads(z.read("import-manifest.json"))
        require(manifest.get("schemaVersion")==1 and manifest.get("kind")=="NEWS02-verified-media-import",
                "Unknown import manifest")
        require(re.fullmatch(r"[a-f0-9]{64}",manifest.get("sourceArchiveSha256","")),
                "Missing source archive digest")
        git_sha=hashlib.sha1(b"blob "+str(len(base_bytes)).encode()+b"\0"+base_bytes).hexdigest()
        require(git_sha==manifest.get("baseCatalogGitBlob"),"Base catalog identity mismatch")
        base=json.loads(base_bytes)
        stripped=copy.deepcopy(candidate)
        for app in stripped.get("apps",{}).values():app.pop("verifiedMedia",None)
        require(stripped==base,"Import would change existing non-media catalog data")
        records=checked_media_records(candidate)
        report=manifest["sourceReport"]
        require(report.get("readOnly") is True and report.get("productionWrite") is False
                and report.get("files")==manifest["sourceFiles"] and report.get("bytes")==manifest["sourceBytes"],
                "Unverified source report")
        require(set(report["apps"])==set(PUBLIC_IDS),"Invalid source report app inventory")
        icons=0;galleries=0;screenshots=0;converted=0
        for slug,app in candidate["apps"].items():
            media=app["verifiedMedia"]; icon=media["icon"];release=app["locales"]["sk"]
            stamp=(release["version"],release["date"])
            observed=report["apps"][slug]
            require(observed.get("icon")=="verified" and (icon["version"],icon["date"])==stamp,
                    "Icon is not verified for current release")
            icons+=1
            require("sk" in media["galleries"] and set(observed["locales"])==set(LANGUAGES),
                    "Incomplete locale inventory")
            for lang in LANGUAGES:
                g=media["galleries"].get(lang); evidence=observed["locales"][lang]
                if g is None:
                    require(evidence.get("status")=="missing","Unresolved gallery import")
                    continue
                require((g["version"],g["date"])==stamp and evidence=={
                    "status":"verified","count":len(g["images"]),"method":g["method"],"group":g["displayGroup"]},
                    "Gallery evidence mismatch")
                text=app.get("verifiedLocalizations",{}).get(lang,{}).get(release["version"],{})
                require(text.get("source")=="app-store-connect" and text.get("language")==lang
                        and text.get("date")==release["date"],"Unverified localization identity")
                galleries+=1;screenshots+=len(g["images"])
                converted+=sum(i.get("encoding")=="webp-lossless-v1" for i in g["images"])
        paths={item["path"] for _,_,item in records}
        require(set(names)==paths|{"catalog.json","import-manifest.json"},"Unexpected bundle file")
        blobs={p:z.read(p) for p in paths}
        source_count=len({(slug,i.get("sourceSha256",i["sha256"])) for slug,_,i in records})
        for _,_,item in records:verify_media_bytes(item,blobs[item["path"]])
        require((icons,galleries,screenshots,converted,len(blobs),sum(map(len,blobs.values())),source_count)==
                tuple(manifest[k] for k in ("icons","galleries","screenshots","losslessConverted","optimizedFiles","optimizedBytes","sourceFiles")),
                "Manifest totals mismatch")
        return candidate,blobs,manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--check-only",action="store_true")
    args=parser.parse_args()
    base=BASE/"catalog.json"
    old=base.read_bytes()
    catalog,blobs,manifest=read_bundle(args.archive,args.sha256,old)
    if not args.check_only:
        require(base.read_bytes()==old,"Catalog changed during verification")
        persist(ROOT,blobs)
        require(base.read_bytes()==old,"Catalog changed before import")
        atomic_catalog(base,catalog)
    print(json.dumps({"status":"PASS","checkOnly":args.check_only,"appleWrites":0,
                      "gitWrites":0,"files":len(blobs),"bytes":manifest["optimizedBytes"],
                      "icons":manifest["icons"],"galleries":manifest["galleries"],
                      "screenshots":manifest["screenshots"]}))


if __name__=="__main__":
    import sys
    try:main()
    except Exception as exc:
        # Owner-reviewed bundle only; avoid echoing paths or untrusted metadata.
        print("Offline media import HOLD ("+type(exc).__name__+")",file=sys.stderr)
        sys.exit(1)
