#!/usr/bin/env python3
"""Explicitly gated GitHub Actions ASC refresh. GET only; atomic local catalog replacement."""
import json
import os
import sys
import tempfile
from pathlib import Path
from asc_localization_preview import BASE, preview, scoped_signer

def refresh(path, signer, request=None, include_media=False):
    """No mutation unless all apps have passed public release and ASC checks."""
    cache = json.loads(path.read_text(encoding="utf-8"))
    out, counts = preview(cache, signer) if request is None else preview(cache, signer, request)
    if any("sk" not in app["verified"] for app in counts.values()):
        raise ValueError("Missing current Slovak release metadata")
    if include_media:
        from asc_media_sync import collect, persist
        out, blobs, media_report = collect(out, signer)
        persist(path.resolve().parents[2], blobs)
        for slug in counts:counts[slug]["media"]=media_report[slug]
    # Keep all existing verified history and storefront entries; only change after success.
    data = json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if data != path.read_text(encoding="utf-8"):
        fd, tmp = tempfile.mkstemp(prefix=".asc-catalog-", dir=path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                f.write(data)
            os.chmod(tmp,0o644)
            os.replace(tmp,path)
        finally:
            Path(tmp).unlink(missing_ok=True)
    return counts

def main():
    if os.environ.get("ENABLE_ASC_METADATA_SYNC") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("ASC automation not authorized")
    # Remove credentials from the environment before launching child processes.
    pem = os.environ.pop("ASC_PRIVATE_KEY","")
    kid = os.environ.pop("ASC_KEY_ID","")
    issuer = os.environ.pop("ASC_ISSUER_ID","")
    if not pem or not kid or not issuer:
        raise ValueError("ASC credentials not configured")
    if not pem.startswith("-----BEGIN PRIVATE KEY-----") or not pem.strip().endswith("-----END PRIVATE KEY-----") or len(pem)>16384:
        raise ValueError("Invalid private key format")
    with tempfile.TemporaryDirectory(prefix="asc-private-") as directory:
        path = Path(directory)/"auth.p8"
        fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            f.write(pem.strip()+"\n")
        del pem
        signer = scoped_signer(path,kid,issuer)
        counts = refresh(BASE/"catalog.json",signer,include_media=os.environ.get("ENABLE_ASC_MEDIA_SYNC")=="true")
    print(json.dumps({"appleWrites":0,"catalogUpdatedLocally":True,"apps":counts},ensure_ascii=False))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print secret values, HTTP response bodies or raw exceptions.
        print("ASC sync stopped ("+type(exc).__name__+"); deploy not authorized",file=sys.stderr)
        sys.exit(1)
