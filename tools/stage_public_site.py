#!/usr/bin/env python3
"""Build a public Pages artifact from an explicit allowlist at committed HEAD."""
import argparse
import json
import re
import subprocess
import tempfile
from language_profile import BASELINE_ACTIVE, WEB_KEY, AUX_SOURCE, load_profile, validate
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
APPS = ("strazca-terminov", "lexdrive", "jurajcalc", "penazenka-kariet")
STATIC = {
    "index.html", "404.html", "invite.html", "news.html", "privacy.html",
    "support.html", "card/index.html", "standard/index.html",
    "style.css", "i18n.css", "script.js", "portal.js", "appearance.js",
    "i18n.js", "link-i18n.js", "robots.txt", "sitemap.xml",
    "apple-app-site-association", ".well-known/apple-app-site-association",
    "assets/apple-touch-icon.png", "assets/favicon.svg",
    "assets/ibajuraj-apps-social.png", "assets/ibajuraj-logo.svg",
    "assets/telegram-support.webp", "assets/kalkulacka-2v1.webp",
    "assets/lexdrive.webp", "assets/penazenka-kariet.webp",
    "assets/strazca-terminov.webp", "assets/screenshots/manifest.json",
    "assets/appstore/catalog.json",
    "lexdrive/legal/production/manifest.json",
    "lexdrive/legal/staging/manifest.json",
}
STATIC.update(f"apps/{slug}/index.html" for slug in APPS)
STATIC.update(f"assets/screenshots/{slug}-{i}.webp" for slug in APPS for i in (1, 2))
APP_PATTERN = "(?:" + "|".join(APPS) + ")"

def locale_paths(languages):
    languages=set(languages)
    if any(not isinstance(lang,str) or not WEB_KEY.fullmatch(lang) for lang in languages):
        raise ValueError("Invalid locale path key")
    return {f"locales/{prefix}{lang}.json" for prefix in ("","privacy-")
            for lang in languages if lang!="sk"}


def allowed(path, languages=BASELINE_ACTIVE):
    if path in STATIC or path in locale_paths(languages):
        return True
    if re.fullmatch(r"assets/appstore/verified-media/" + APP_PATTERN + r"/[0-9a-f]{64}\.(?:png|jpg|webp)", path):
        return True
    codes="(?:"+"|".join(re.escape(lang) for lang in sorted(languages))+")"
    if re.fullmatch(r"assets/appstore/media/" + APP_PATTERN + r"/"+codes+r"-[0-7]-[0-9a-f]{12}\.(?:jpg|png|webp)", path):
        return True
    # Preserve the existing public legal endpoints, including staging and old
    # packages, without including upload instructions or unrelated project files.
    return bool(re.fullmatch(
        r"lexdrive/legal/(production|staging)/packages/SK-[0-9]{4}\.[0-9]{2}\.[0-9]{2}-\1\.[0-9]+-\1\.(?:zip|lexlegal\.json)", path))

def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])

def committed_languages(root, entries):
    # The allowlist is derived only from committed, validated registry and
    # dictionary blobs, never from untracked or modified working-tree input.
    def copy_blob(path, snapshot):
        if path not in entries:return
        mode,kind,oid=entries[path]
        if mode not in ("100644","100755") or kind!="blob":
            raise ValueError("Non-regular language source")
        target=snapshot/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(git(root,"cat-file","blob",oid))
    with tempfile.TemporaryDirectory(prefix="ibajuraj-public-language-") as tmp:
        snapshot=Path(tmp)
        copy_blob("assets/appstore/config.json",snapshot)
        cfg=load_profile(snapshot)
        for path in {"i18n.js","link-i18n.js","privacy.html",AUX_SOURCE}|locale_paths(cfg["languageProfile"]):
            copy_blob(path,snapshot)
        validate(snapshot)
        return frozenset(cfg["storefronts"])


def inventory(root):
    entries={}
    for entry in git(root, "ls-tree", "-r", "-z", "HEAD").split(b"\0"):
        if not entry:
            continue
        meta,name=entry.split(b"\t",1)
        entries[name.decode("utf-8")]=meta.decode("ascii").split()
    languages=committed_languages(root,entries)
    selected={}
    for path,(mode,kind,oid) in entries.items():
        if not allowed(path,languages):
            continue
        if mode not in ("100644","100755") or kind!="blob":
            raise ValueError("Non-regular public entry")
        selected[path]=oid
    if not (STATIC|locale_paths(languages))<=set(selected):
        raise ValueError("Required public path missing")
    return selected

def stage(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.is_relative_to(root) or output.exists():
        raise ValueError("Output must be a new directory outside the repository")
    selected = inventory(root)
    # Copy committed blobs, not untracked or modified working-tree content.
    output.mkdir(parents=True)
    for path, oid in sorted(selected.items()):
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(root, "cat-file", "blob", oid))
    for channel in ("production", "staging"):
        rel = f"lexdrive/legal/{channel}"
        manifest = json.loads((output / rel / "manifest.json").read_text())
        archive = manifest.get("archivePath", "")
        if manifest.get("channel") != channel or not isinstance(archive, str):
            raise ValueError("Invalid public legal manifest")
        if not allowed(rel + "/" + archive) or rel + "/" + archive not in selected:
            raise ValueError("Referenced legal package missing")
    catalog = json.loads((output / "assets/appstore/catalog.json").read_text())
    if set(catalog["apps"]) != set(APPS):
        raise ValueError("Unexpected public app inventory")
    for app in catalog["apps"].values():
        paths = [p for locale in app["locales"].values() for p in locale.get("images", [])]
        media = app.get("verifiedMedia", {})
        if media.get("icon"):
            paths.append(media["icon"]["image"]["path"])
        for gallery in media.get("galleries", {}).values():
            # Gallery structure is verified independently by test_portal.
            if isinstance(gallery, dict) and "images" in gallery:
                paths.extend(i["path"] for i in gallery["images"])
            elif isinstance(gallery, dict):
                for record in gallery.values():
                    if isinstance(record, dict):
                        paths.extend(i["path"] for i in record.get("images", []))
        if any(p not in selected for p in paths):
            raise ValueError("Catalog references a non-public or absent file")
    return selected

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print("Public committed files:", len(stage(ROOT, args.output)))
