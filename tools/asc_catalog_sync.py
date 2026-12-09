#!/usr/bin/env python3
"""Explicitly gated GitHub Actions ASC refresh. GET only; atomic local catalog replacement."""
import json
import os
import sys
import tempfile
from pathlib import Path
from asc_localization_preview import BASE, ROOT, preview, scoped_signer
from asc_diagnostics import diagnostic_stage, diagnostic_record

def refresh(path, signer, request=None, include_media=False, media_output=None, include_app_info=False):
    """No mutation unless all apps have passed public release and ASC checks."""
    with diagnostic_stage("catalog-read", None, None):
        cache = json.loads(path.read_text(encoding="utf-8"))
    out, counts = preview(cache, signer, include_app_info=include_app_info) if request is None else preview(cache, signer, request, include_app_info=include_app_info)
    for slug, app in counts.items():
        with diagnostic_stage("slovak-required",slug,"sk"):
            if "sk" not in app["verified"]:
                raise ValueError("Missing current Slovak release metadata")
    if include_media:
        from asc_media_sync import collect, persist, capacity_plan
        from asc_localization_preview import LANGUAGES
        with diagnostic_stage("media-stage", None, None):
            if media_output is None:raise ValueError("Missing isolated media staging directory")
            stage = Path(media_output).resolve()
            if stage.is_relative_to(ROOT) or stage.exists():raise ValueError("Unsafe media staging directory")
        # Advisory worst-case batch plan; actual bytes still use the unchanged hard cap.
        plan=capacity_plan(LANGUAGES)
        with diagnostic_stage("media-budget",None,None):
            out, blobs, media_report = collect(out, signer)
        for slug in counts:counts[slug]["mediaCapacity"]={"languages":plan["languages"],"worstCaseBatches":len(plan["batches"]),"maxBytes":plan["maxBytes"]}
        with diagnostic_stage("media-persist", None, None):
            stage.mkdir(mode=0o700)
            persist(stage, blobs)
            (stage/"catalog.json").write_text(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
        for slug in counts:counts[slug]["media"]=media_report[slug]
        # Do not publish the raw catalog. The credential-free stage validates,
        # optimizes and applies it only after this process destroys the key.
        return counts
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
    with diagnostic_stage("authorization", None, None):
        if os.environ.get("ENABLE_ASC_METADATA_SYNC") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/main":
            raise ValueError("ASC automation not authorized")
    # Remove credentials from the environment before launching child processes.
    with diagnostic_stage("credential-config", None, None):
        pem = os.environ.pop("ASC_PRIVATE_KEY","")
        kid = os.environ.pop("ASC_KEY_ID","")
        issuer = os.environ.pop("ASC_ISSUER_ID","")
        if not pem or not kid or not issuer:
            raise ValueError("ASC credentials not configured")
        if not pem.startswith("-----BEGIN PRIVATE KEY-----") or not pem.strip().endswith("-----END PRIVATE KEY-----") or len(pem)>16384:
            raise ValueError("Invalid private key format")
    with tempfile.TemporaryDirectory(prefix="asc-private-") as directory:
        with diagnostic_stage("credential-file", None, None):
            path = Path(directory)/"auth.p8"
            fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                f.write(pem.strip()+"\n")
            del pem
        with diagnostic_stage("signer", None, None):
            signer = scoped_signer(path,kid,issuer)
        include_media = os.environ.get("ENABLE_ASC_MEDIA_SYNC")=="true"
        stage = Path(os.environ["RUNNER_TEMP"])/"asc-media-candidate" if include_media else None
        counts = refresh(BASE/"catalog.json",signer,include_media=include_media,media_output=stage,include_app_info=True)
    print(json.dumps({"appleWrites":0,"catalogUpdatedLocally":not include_media,"mediaCandidatePrepared":include_media,"apps":counts},ensure_ascii=False))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print secret values, HTTP response bodies or raw exceptions.
        print("ASC sync HOLD "+json.dumps(diagnostic_record(exc),sort_keys=True)+"; deploy not authorized",file=sys.stderr)
        sys.exit(1)
