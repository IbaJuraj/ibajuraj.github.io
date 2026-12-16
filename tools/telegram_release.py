#!/usr/bin/env python3
"""Publish a verified Slovak App Store release, with a durable pre-send reservation."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from public_release_observation import require_current
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".github/telegram-release-state.json"
CATALOG = ROOT / "assets/appstore/catalog.json"
PRODUCTION_USERNAME = "ibajurajappsnews"
PUBLIC_CATALOG_URL = "https://ibajuraj.github.io/assets/appstore/catalog.json"
MAX_PUBLIC_CATALOG_BYTES = 8 * 1024 * 1024
# Explicit public app allowlist. Baselines suppress historical releases, not receipts.
APPS = {
    "strazca-terminov": (6779741336, "Strážca Termínov"),
    "lexdrive": (6794546464, "Lex Drive"),
    "jurajcalc": (6777232702, "Kalkulačka 2v1"),
    "penazenka-kariet": (6779166726, "Peňaženka Kariet"),
}
# Preserve the original pilot floor; new apps start at the reviewed cached releases.
BASELINE = {"version": "1.61.0", "date": "2026-10-08T15:10:35Z"}
BASELINES = {
    "strazca-terminov": BASELINE,
    "lexdrive": {"version":"1.25.0","date":"2026-11-15T20:48:14Z"},
    "jurajcalc": {"version":"1.14.0","date":"2026-09-05T01:33:49Z"},
    "penazenka-kariet": {"version":"1.5.4","date":"2026-09-17T14:42:59Z"},
}

def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt

def version_key(value):
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}", value):
        raise ValueError("Invalid release version")
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (4 - len(parts))

def candidate(catalog, state, slug):
    app_id, name = APPS[slug]
    if state["schemaVersion"] != 1 or catalog["schemaVersion"] != 1:
        raise ValueError("Unsupported schema")
    record = state["apps"][slug]
    if record["pending"] is not None:
        raise ValueError("Unresolved delivery reservation; inspect channel before retry")
    last = record["last"]
    baseline = BASELINES[slug]
    if version_key(last["version"]) < version_key(baseline["version"]) or timestamp(last["date"]) < timestamp(baseline["date"]):
        raise ValueError("Invalid release baseline")
    app = catalog["apps"].get(slug, {})
    if app.get("id") != app_id:
        raise ValueError("Missing or mismatched App Store ID")
    release = app.get("locales", {}).get("sk")
    if not release:
        raise ValueError("Slovak storefront unavailable")
    version, date = release["version"], release["date"]
    if version_key(version) <= version_key(last["version"]) or timestamp(date) <= timestamp(last["date"]):
        return None
    verified = app.get("verifiedLocalizations", {}).get("sk", {}).get(version, {})
    if (verified.get("source"), verified.get("language"), verified.get("version"), verified.get("date")) != ("app-store-connect", "sk", version, date):
        raise ValueError("Verified Slovak localization missing; notification held")
    notes = verified.get("notes")
    if not isinstance(notes, str) or not notes.strip():
        raise ValueError("Missing release notes; no notification sent")
    # Keep the published text verbatim; do not translate, truncate or summarize.
    # Compact bullet format is an editorial policy, not a delivery prerequisite.
    text = (f"{name} {version}\n\n{notes}\n\n"
            f"App Store: https://apps.apple.com/sk/app/id{app_id}\n"
            f"Web: https://ibajuraj.github.io/apps/{slug}/")
    if len(text.encode("utf-16-le")) // 2 > 4096:
        raise ValueError("Release notes exceed Telegram message limit")
    return {"version": version, "date": date}, text

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def credentials(chat_var):
    token, chat = os.environ.get("TELEGRAM_RELEASE_BOT_TOKEN", ""), os.environ.get(chat_var, "")
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"(?:-?\d+|@[A-Za-z0-9_]+)", chat):
        raise ValueError("Telegram credentials missing or invalid")
    return token, chat

def api(token, method, payload):
    req = Request("https://api.telegram.org/bot" + token + "/" + method,
                  data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                  headers={"Content-Type": "application/json"}, method="POST")
    try:
        with build_opener(NoRedirect()).open(req, timeout=25) as response:
            result = json.loads(response.read(262145))
        if result.get("ok") is not True or not isinstance(result.get("result"), dict):
            raise ValueError("Invalid Telegram response")
        return result["result"]
    except Exception:
        # Exceptions can contain a URL with the bot token. Never log them.
        raise RuntimeError("Telegram request failed or delivery is uncertain") from None

def positive_id(value):
    return type(value) is int and value > 0

def production_destination(token, configured_chat):
    """Read-only identity and posting permission check; send only to resolved ID."""
    info = api(token, "getChat", {"chat_id": configured_chat})
    chat_id = info.get("id")
    username = info.get("username")
    if (info.get("type") != "channel" or type(chat_id) is not int or chat_id >= 0
            or not isinstance(username, str) or username.casefold() != PRODUCTION_USERNAME):
        raise ValueError("Unexpected production channel")
    if configured_chat.startswith("@"):
        if configured_chat[1:].casefold() != PRODUCTION_USERNAME:
            raise ValueError("Unexpected configured channel username")
    elif not re.fullmatch(r"-[0-9]+", configured_chat) or int(configured_chat) != chat_id:
        raise ValueError("Configured channel ID mismatch")
    bot = api(token, "getMe", {})
    if bot.get("is_bot") is not True or not positive_id(bot.get("id")):
        raise ValueError("Bot identity unavailable")
    member = api(token, "getChatMember", {"chat_id": chat_id, "user_id": bot["id"]})
    user = member.get("user")
    if (not isinstance(user, dict) or type(user.get("id")) is not int
            or user["id"] != bot["id"] or member.get("status") != "administrator"
            or member.get("can_post_messages") is not True):
        raise ValueError("Bot posting permission unavailable")
    return chat_id

def verify_public_catalog(expected, opener=None):
    """Compare actual public Pages bytes with the reviewed committed catalog."""
    if not isinstance(expected, bytes) or not 0 < len(expected) <= MAX_PUBLIC_CATALOG_BYTES:
        raise ValueError("Invalid expected public catalog")
    digest = hashlib.sha256(expected).hexdigest()
    request = Request(PUBLIC_CATALOG_URL + "?revision=" + digest,
                      headers={"Cache-Control": "no-cache", "Accept-Encoding": "identity"})
    try:
        transport = opener if opener is not None else build_opener(NoRedirect())
        with transport.open(request, timeout=25) as response:
            if response.status != 200 or response.geturl() != request.full_url:
                raise ValueError("Unexpected public catalog response")
            actual = response.read(MAX_PUBLIC_CATALOG_BYTES + 1)
        if actual != expected:
            raise ValueError("Public catalog does not match deployed revision")
    except Exception:
        raise RuntimeError("Public catalog readback not confirmed; no notification sent") from None

def send(token, chat, text):
    # The caller resolves the channel before reservation. Never send by alias.
    if type(chat) is not int or chat == 0:
        raise ValueError("Numeric Telegram destination required")
    result = api(token, "sendMessage", {"chat_id": chat, "text": text,
                 "link_preview_options": {"is_disabled": True}})
    target = result.get("chat")
    if (not positive_id(result.get("message_id")) or not isinstance(target, dict)
            or type(target.get("id")) is not int or target["id"] != chat
            or result.get("text") != text):
        raise RuntimeError("Telegram delivery confirmation missing or mismatched")
    return result["message_id"]

def git(*args):
    subprocess.run(["git", *args], cwd=ROOT, check=True)

def persist(state, message):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)
    git("add", str(STATE.relative_to(ROOT)))
    git("commit", "-m", message)
    # No force and no retry. A racing update must stop before sending.
    git("push", "origin", "HEAD:main")

def deliver(state, slug, release, text, persist_fn, send_fn):
    record = state["apps"][slug]
    record["pending"] = release.copy()
    persist_fn(state, "Reserve Telegram release notification")
    if not positive_id(send_fn(text)):
        raise RuntimeError("Telegram delivery confirmation missing")
    record["last"] = release.copy()
    record["pending"] = None
    persist_fn(state, "Confirm Telegram release notification")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["preview", "publish", "private-test", "channel-check"], default="preview")
    args = parser.parse_args()
    if args.mode == "channel-check":
        token, chat = credentials("TELEGRAM_RELEASE_CHAT_ID")
        production_destination(token, chat)
        verify_public_catalog(CATALOG.read_bytes())
        print("Production channel identity, bot posting rights and public catalog: PASS; no message sent")
        return
    if args.mode == "private-test":
        token, chat = credentials("TELEGRAM_TEST_CHAT_ID")
        if not re.fullmatch(r"-?\d+", chat):
            raise ValueError("Test destination must be a numeric private chat ID")
        info = api(token, "getChat", {"chat_id": chat})
        if info.get("type") != "private" and not (info.get("type") == "channel" and not info.get("username") and not info.get("active_usernames")):
            raise ValueError("Test destination must be a private chat or non-public channel")
        if type(info.get("id")) is not int or info["id"] != int(chat):
            raise ValueError("Test destination ID mismatch")
        send(token, info["id"], "Strážca Termínov TEST\n\n• Skúšobná správa – nejde o vydanie aplikácie.")
        print("Private test delivered")
        return
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    state = json.loads(STATE.read_text(encoding="utf-8"))
    if set(state["apps"]) != set(APPS):
        raise ValueError("Unexpected release state inventory")
    blocked = False
    public_catalog_verified = False
    for slug in APPS:
        try:
            selected = candidate(catalog, state, slug)
        except (ValueError, KeyError, TypeError):
            # A malformed or pending app must not suppress unrelated releases.
            print(f"{slug}: release held; inspect state and metadata", file=sys.stderr)
            blocked = True
            continue
        if selected is None:
            print(f"{slug}: no newer release")
            continue
        release, text = selected
        if args.mode == "preview":
            # Do not echo external release notes to CI logs (workflow-command injection).
            print(f"{slug}: preview only; version {release['version']}; {len(text)} characters")
            continue
        if os.environ.get("ENABLE_TELEGRAM_RELEASES") != "true":
            raise ValueError("Public publishing is disabled")
        try:
            require_current(json.loads(os.environ.get("PUBLIC_RELEASE_OBSERVATION", "{}")),
                            slug, APPS[slug][0], release, os.environ.get("GITHUB_RUN_ID"),
                            os.environ.get("GITHUB_RUN_ATTEMPT"))
        except (ValueError, KeyError, TypeError, AttributeError):
            # A stale/missing observation must hold only this app; never advance its ledger.
            print(f"{slug}: release held; current public observation required", file=sys.stderr)
            blocked = True
            continue
        token, chat = credentials("TELEGRAM_RELEASE_CHAT_ID")
        if not public_catalog_verified:
            verify_public_catalog(CATALOG.read_bytes())
            public_catalog_verified = True
        destination = production_destination(token, chat)
        deliver(state, slug, release, text, persist, lambda message: send(token, destination, message))
        print(f"{slug}: delivery confirmed")
    if blocked:
        raise ValueError("One or more app releases held")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Do not print arbitrary exception contents or remote data.
        print(f"Telegram release step stopped ({type(exc).__name__}); inspect state and configuration", file=sys.stderr)
        sys.exit(1)
