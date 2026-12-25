#!/usr/bin/env python3
"""NEWS-02 consolidated private release-review packet; offline, no authorization or writes."""
import argparse
import hashlib
import json
import re
import stat
import subprocess
import sys
from datetime import date
from pathlib import Path

from asc_acceptance_evidence import release_stamp, load
from asc_localization_preview import PUBLIC_IDS
from language_profile import ROOT, AUX_SOURCE, load_profile, validate

PRIVACY_GATES = (
    "LD-01", "RA-01", "ST-01", "JC-01", "PK-01", "ALL-01",
    "SUPPORT-01", "HOST-01", "CONTROLLER-01",
)
MERGE_GATES = ("CI-01",)
MAIN_GATES = ("ASC-01", "RELEASE-01")
MAX_RECEIPT = 64 * 1024
MAX_EVIDENCE = 16 * 1024 * 1024
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")


class InvalidPacket(ValueError):
    """Fixed diagnostic codes only; never emit contents of private files."""


def need(ok, code):
    if not ok:
        raise InvalidPacket(code)


def canonical_digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL).decode("ascii").strip()


def snapshot(root=ROOT):
    root = Path(root).resolve()
    need(not git(root, "status", "--porcelain", "--untracked-files=no"),
         "TRACKED_WORKTREE_DIRTY")
    head = git(root, "rev-parse", "HEAD")
    tree = git(root, "rev-parse", "HEAD^{tree}")
    need(HEX40.fullmatch(head) and HEX40.fullmatch(tree), "INVALID_GIT_IDENTITY")
    cfg = load_profile(root)
    readiness = validate(root)
    profiles = cfg["languageProfile"]
    active = sorted(k for k, v in profiles.items() if v["webStatus"] == "active")
    pending = sorted(set(profiles) - set(active))
    catalog = load(root / "assets/appstore/catalog.json")
    need(catalog.get("schemaVersion") == 1 and set(catalog["apps"]) == set(PUBLIC_IDS),
         "APP_INVENTORY_MISMATCH")
    releases = {}
    for slug, aid in PUBLIC_IDS.items():
        app = catalog["apps"][slug]
        need(app["id"] == aid, "APP_IDENTITY_MISMATCH")
        version, stamp = release_stamp(app["locales"]["sk"])
        releases[slug] = {"version": version, "date": stamp}
    # Exact raw bytes for every reviewed language and relevant shared web source.
    # A source change invalidates receipts; no approval is inferred from this hash.
    paths = {"privacy.html", "support.html", "script.js", "portal.js", "i18n.js",
             "link-i18n.js", "assets/appstore/config.json", AUX_SOURCE,
             "docs/NEWS-02-PRIVACY-ACCEPTANCE.md"}
    for lang in profiles:
        if lang != "sk":
            paths.update((f"locales/{lang}.json", f"locales/privacy-{lang}.json"))
    hashes = {}
    for path in sorted(paths):
        file = root / path
        need(file.resolve() == file and file.is_file(), "SOURCE_NOT_REGULAR")
        hashes[path] = hashlib.sha256(file.read_bytes()).hexdigest()
    need(not git(root, "status", "--porcelain", "--untracked-files=no")
         and git(root, "rev-parse", "HEAD") == head, "CHECKOUT_CHANGED")
    return {"head": head, "tree": tree, "policyDigest": canonical_digest(hashes),
            "releases": releases, "active": active, "pending": pending,
            "structuralGaps": sorted(k for k, v in readiness.items() if v["missing"])}


def gates(source):
    translations = tuple("LANG-" + k for k in sorted(source["active"] + source["pending"]))
    return PRIVACY_GATES + translations + MERGE_GATES + MAIN_GATES


def template(source):
    # This never creates accepted receipts. Stdout can be saved outside the repo.
    return {"schema": 1, "source": source, "receipts": {}}


def private_dir(directory, root):
    d = Path(directory).expanduser()
    need(d.is_absolute() and d.resolve() == d and d.is_dir(), "PRIVATE_DIR_INVALID")
    need(not d.is_relative_to(Path(root).resolve()), "PRIVATE_DIR_IN_REPOSITORY")
    return d


def bounded_read(path, limit):
    need(path.resolve() == path and path.is_file(), "EVIDENCE_NOT_REGULAR")
    need(stat.S_ISREG(path.stat().st_mode), "EVIDENCE_NOT_REGULAR")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(0 < len(raw) <= limit, "EVIDENCE_SIZE_INVALID")
    return raw


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out, "DUPLICATE_JSON_KEY")
        out[key] = value
    return out


def read_packet(directory):
    raw = bounded_read(directory / "review.json", MAX_RECEIPT)
    return json.loads(raw, object_pairs_hook=unique_object)


def evaluate(source, packet=None, evidence_reader=None):
    """Check receipt completeness/integrity, not authenticity or legal correctness."""
    all_gates = gates(source)
    privacy = PRIVACY_GATES + tuple(k for k in all_gates if k.startswith("LANG-"))
    receipts = {}
    if packet is not None:
        need(isinstance(packet, dict) and set(packet) == {"schema", "source", "receipts"}
             and type(packet["schema"]) is int and packet["schema"] == 1,
             "PACKET_SCHEMA_INVALID")
        need(packet["source"] == source, "PACKET_SOURCE_MISMATCH")
        receipts = packet["receipts"]
        need(isinstance(receipts, dict) and set(receipts) <= set(all_gates),
             "UNKNOWN_RECEIPT")
        need(not receipts or evidence_reader is not None, "EVIDENCE_READER_REQUIRED")
    checked = {}
    for gate in all_gates:
        if gate not in receipts:
            checked[gate] = "MISSING"
            continue
        row = receipts[gate]
        need(isinstance(row, dict) and set(row) == {"reviewed", "date", "sha256"},
             "RECEIPT_FIELDS_INVALID")
        need(row["reviewed"] is True, "RECEIPT_NOT_ACCEPTED")
        day, digest = row["date"], row["sha256"]
        need(isinstance(day, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day),
             "REVIEW_DATE_INVALID")
        try:
            date.fromisoformat(day)
        except ValueError:
            raise InvalidPacket("REVIEW_DATE_INVALID") from None
        need(isinstance(digest, str) and HEX64.fullmatch(digest), "EVIDENCE_DIGEST_INVALID")
        raw = evidence_reader(gate)
        need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_EVIDENCE, "EVIDENCE_SIZE_INVALID")
        need(hashlib.sha256(raw).hexdigest() == digest, "EVIDENCE_HASH_MISMATCH")
        checked[gate] = "RECEIPT_MATCH"
    missing = lambda keys: [k for k in keys if checked[k] != "RECEIPT_MATCH"]
    privacy_missing = missing(privacy)
    merge_missing = missing(MERGE_GATES)
    main_missing = missing(MAIN_GATES)
    # Pending languages are never promoted by a private receipt. Existing registry
    # approval identities and generated public projections must be updated separately.
    privacy_packet_complete = not privacy_missing and not source["structuralGaps"]
    merge_packet_complete = privacy_packet_complete and not merge_missing and not source["pending"]
    main_packet_complete = merge_packet_complete and not main_missing
    return {
        "scope": "offline-review-packet-integrity-only",
        "source": source,
        "receiptStates": checked,
        "missingPrivacyReceipts": privacy_missing,
        "missingMergeReceipts": merge_missing,
        "missingMainReceipts": main_missing,
        "privacyPacketComplete": privacy_packet_complete,
        "mergeReviewPacketComplete": merge_packet_complete,
        "productionReviewPacketComplete": main_packet_complete,
        "status": "PACKET_COMPLETE_FOR_HUMAN_REVIEW" if main_packet_complete else "HOLD",
        # Hash validation of user-supplied documents is NOT factual or legal verification.
        "evidenceAuthenticityVerified": False,
        "privacyApproved": False,
        "liveASCVerifiedByThisTool": False,
        "publicationAuthorized": False,
        "appleWrites": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, help="Absolute private directory outside the repo")
    parser.add_argument("--template", action="store_true", help="Print blank receipt template")
    parser.add_argument("--require-complete", choices=("privacy", "merge", "production"),
                        help="Exit 2 on missing receipts or applicable structural gates")
    args = parser.parse_args()
    need(not args.template or not (args.evidence_dir or args.require_complete), "INVALID_ARGUMENTS")
    source = snapshot()
    if args.template:
        print(json.dumps(template(source), indent=2, sort_keys=True))
        return 0
    packet = reader = None
    if args.evidence_dir:
        directory = private_dir(args.evidence_dir, ROOT)
        packet = read_packet(directory)
        reader = lambda gate: bounded_read(directory / (gate + ".evidence"), MAX_EVIDENCE)
    report = evaluate(source, packet, reader)
    print(json.dumps(report, indent=2, sort_keys=True))
    phase = {"privacy": "privacyPacketComplete", "merge": "mergeReviewPacketComplete",
             "production": "productionReviewPacketComplete"}
    return 2 if args.require_complete and not report[phase[args.require_complete]] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except InvalidPacket as exc:
        print("NEWS-02 review HOLD: " + str(exc), file=sys.stderr)
        sys.exit(2)
    except Exception:
        print("NEWS-02 review HOLD: INVALID_OR_UNAVAILABLE_INPUT", file=sys.stderr)
        sys.exit(2)
