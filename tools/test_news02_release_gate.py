#!/usr/bin/env python3
"""Private receipt packet regression tests. All receipts here are synthetic."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from news02_release_gate import (InvalidPacket, MAX_EVIDENCE, bounded_read,
    evaluate, gates, private_dir, read_packet, snapshot, template)


def source():
    return {"head": "1"*40, "tree": "2"*40, "policyDigest": "3"*64,
            "releases": {"jurajcalc":{"version":"1.0","date":"2026-01-01T00:00:00Z"}},
            "active": ["sk", "en"], "pending": ["fr"], "structuralGaps": []}


DATA = b"SYNTHETIC_PRIVATE_FIXTURE"


def full_packet(s):
    p = template(s)
    p["receipts"] = {k: {"reviewed": True, "date": "2026-12-09",
                        "sha256": hashlib.sha256(DATA).hexdigest()} for k in gates(s)}
    return p


class Tests(unittest.TestCase):
    def test_blank_packet_is_hold(self):
        s = source()
        p = template(s)
        self.assertEqual(p["receipts"], {})
        r = evaluate(s)
        self.assertEqual(r["status"], "HOLD")
        self.assertEqual(set(r["receiptStates"]), set(gates(s)))
        self.assertTrue(all(v == "MISSING" for v in r["receiptStates"].values()))
        self.assertFalse(r["privacyPacketComplete"])

    def test_complete_privacy_packet_cannot_activate_pending(self):
        s = source()
        p = full_packet(s)
        r = evaluate(s, p, lambda _: DATA)
        self.assertTrue(r["privacyPacketComplete"])
        self.assertFalse(r["mergeReviewPacketComplete"])
        self.assertFalse(r["productionReviewPacketComplete"])
        self.assertFalse(r["publicationAuthorized"])

    def test_even_complete_packet_does_not_authorize_publication(self):
        s = source()
        s["active"].append(s["pending"].pop())
        r = evaluate(s, full_packet(s), lambda _: DATA)
        self.assertTrue(r["productionReviewPacketComplete"])
        self.assertEqual(r["status"], "PACKET_COMPLETE_FOR_HUMAN_REVIEW")
        for key in ("privacyApproved", "liveASCVerifiedByThisTool",
                    "publicationAuthorized", "evidenceAuthenticityVerified"):
            self.assertFalse(r[key])
        self.assertEqual(r["appleWrites"], 0)
        self.assertNotIn(DATA.decode(), json.dumps(r))

    def test_missing_asc_blocks_production_packet(self):
        s = source()
        s["active"].append(s["pending"].pop())
        p = full_packet(s)
        del p["receipts"]["ASC-01"]
        r = evaluate(s, p, lambda _: DATA)
        self.assertTrue(r["mergeReviewPacketComplete"])
        self.assertFalse(r["productionReviewPacketComplete"])

    def test_structural_gap_blocks_privacy(self):
        s = source()
        s["structuralGaps"] = ["fr"]
        self.assertFalse(evaluate(s, full_packet(s), lambda _: DATA)["privacyPacketComplete"])

    def test_source_drift(self):
        for key in ("head", "tree", "policyDigest", "releases", "pending"):
            with self.subTest(key=key):
                s = source()
                p = full_packet(s)
                p = copy.deepcopy(p)
                p["source"][key] = "drift"
                with self.assertRaisesRegex(InvalidPacket, "PACKET_SOURCE_MISMATCH"):
                    evaluate(s, p, lambda _: DATA)

    def test_untrusted_receipts_fail_closed(self):
        for mutation in ("wrongSchema", "extraGate", "extraField", "fakeBool", "false",
                         "date", "badHash", "badBytes"):
            with self.subTest(mutation=mutation):
                s = source()
                p = full_packet(s)
                row = p["receipts"]["LD-01"]
                raw = DATA
                if mutation == "wrongSchema": p["schema"] = True
                elif mutation == "extraGate": p["receipts"]["../../secret"] = row
                elif mutation == "extraField": row["privateText"] = DATA.decode()
                elif mutation == "fakeBool": row["reviewed"] = 1
                elif mutation == "false": row["reviewed"] = False
                elif mutation == "date": row["date"] = "2026-02-30"
                elif mutation == "badHash": row["sha256"] = "0"*64
                elif mutation == "badBytes": raw = b"changed"
                with self.assertRaises(InvalidPacket):
                    evaluate(s, p, lambda _: raw)

    def test_missing_independent_evidence_reader(self):
        s = source()
        with self.assertRaisesRegex(InvalidPacket, "EVIDENCE_READER_REQUIRED"):
            evaluate(s, full_packet(s))

    def test_private_file_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo = root/"repo"; repo.mkdir()
            outside = root/"private"; outside.mkdir()
            self.assertEqual(private_dir(outside, repo), outside)
            with self.assertRaises(InvalidPacket): private_dir(repo, repo)
            path = outside/"LD-01.evidence"
            path.write_bytes(DATA)
            self.assertEqual(bounded_read(path, MAX_EVIDENCE), DATA)
            with self.assertRaises(InvalidPacket): bounded_read(path, 1)
            alias = outside/"alias.evidence"; alias.symlink_to(path)
            with self.assertRaises(InvalidPacket): bounded_read(alias, MAX_EVIDENCE)
            with self.assertRaises(InvalidPacket): private_dir(Path("relative"), repo)

    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp).resolve()
            (d/"review.json").write_text('{"schema":1,"schema":1}')
            with self.assertRaisesRegex(InvalidPacket, "DUPLICATE_JSON_KEY"):
                read_packet(d)

    def test_dirty_source_rejected_before_review(self):
        with patch("news02_release_gate.git", return_value=" M privacy.html"):
            with self.assertRaisesRegex(InvalidPacket, "TRACKED_WORKTREE_DIRTY"):
                snapshot()


if __name__ == "__main__":
    unittest.main()
