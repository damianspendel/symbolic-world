#!/usr/bin/env python3
"""The per-item stage table agrees with the per-window stage counts.

tools/findings/stage_items.json has one row per proposed reference.
tools/findings/ablation.py counts the same records window by window. For every
window and stage where both give a number, the rows must add up to ablation's
count. Two kinds of stage are excluded by rule, each named in the window's
`missing` list: a gate recorded only as a tally (b-cw9ii-3 to -7), which has no
per-item verdicts to count; and stamped references at the tag that match no row,
which the table reports in `merged_unmatched` and which ablation.py counts as
merged (b-cw11-14 carries one).

Where pipeline/work exists, the extractor must reproduce the file byte for byte.
"""
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FINDINGS = os.path.join(ROOT, "tools", "findings")
sys.path.insert(0, FINDINGS)
import ablation  # noqa: E402

PATH = os.path.join(FINDINGS, "stage_items.json")
FIELDS = {"id", "batch", "volume", "paragraph", "era", "generation", "proposal_record", "proposal_index",
          "precheck", "gate", "gate_corrections", "gate_kept", "audit", "adjudication", "kept", "merged",
          "claim_id", "dropped_at"}


def tag_exists(tag):
    return subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                          cwd=ROOT, capture_output=True).returncode == 0


class StageItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PATH, encoding="utf-8") as f:
            cls.doc = json.load(f)

    def test_rows_hold_no_text(self):
        for r in self.doc["items"]:
            self.assertEqual(set(r), FIELDS, r["id"])
            self.assertRegex(r["id"], r"^[0-9a-f]{16}$")
            for k, v in r.items():
                if isinstance(v, str) and k not in ("proposal_record", "claim_id"):
                    self.assertRegex(v, r"^[A-Za-z0-9][A-Za-z0-9_ :.#-]{0,39}$", f"{r['id']}/{k}")
            self.assertRegex(r["proposal_record"], r"^pipeline/(work|batches)/[A-Za-z0-9_.@#-]+$")
        self.assertEqual(len({r["id"] for r in self.doc["items"]}), len(self.doc["items"]))
        self.assertEqual(self.doc["rows"], len(self.doc["items"]))

    def test_totals_equal_ablation_counts(self):
        release = self.doc["release"]
        if not tag_exists(release):
            self.skipTest(f"tag {release} not in this clone")
        rows = {r["id"]: r for r in ablation.run(release)["windows"]}
        tot = {}
        for it in self.doc["items"]:
            c = tot.setdefault(it["batch"], {k: 0 for k in ablation.STAGES})
            c["proposed"] += 1
            c["after_precheck"] += it["precheck"] == "pass"
            c["gate_records"] += it["gate"] is not None
            c["after_gate"] += it["gate_kept"] is True
            c["audit_records"] += it["audit"] is not None
            c["after_audit"] += it["audit"] in ablation.AUDIT_PASS
            c["after_adjudication"] += it["kept"] is True
            c["merged"] += it["merged"] is True
        self.assertEqual(set(tot), set(rows), "windows differ")
        compared = 0
        for bid, r in rows.items():
            w = self.doc["windows"][bid]
            self.assertEqual(w["era"], r["era"], bid)
            tally_gate = any(m.startswith("gate: no per-item") for m in w.get("missing", []))
            rebuilt = any(m.startswith("proposals:") for m in w.get("missing", []))
            for s in ablation.STAGES:
                if r[s] is None:
                    continue
                if s in ("gate_records", "after_gate") and tally_gate:
                    continue
                if s == "proposed" and rebuilt:
                    continue
                want = r[s]
                if s == "merged":
                    want -= (w.get("merged_unmatched") or {}).get("stamped_references", 0)
                with self.subTest(window=bid, stage=s):
                    self.assertEqual(tot[bid][s], want)
                compared += 1
        self.assertGreaterEqual(compared, 890)  # 893 window-stage pairs at v2.4.0

    def test_eras_follow_the_rule(self):
        seen = {}
        for it in self.doc["items"]:
            seen.setdefault(it["batch"], it["era"])
            self.assertEqual(seen[it["batch"]], it["era"])
        for bid, era in seen.items():
            if bid.endswith("-pass2") or re.match(r"b-cw14-\d+$", bid):
                self.assertEqual(era, "second-pass", bid)
            elif not bid.startswith("b-"):
                self.assertEqual(era, "july", bid)
        self.assertEqual(seen["b-cw12-1"], "windowed-pre-form-rule")
        self.assertEqual(seen["b-cw9ii-2"], "windowed-pre-form-rule")
        self.assertEqual(seen["b-cw9ii-3"], "form-rule")
        self.assertEqual(seen["b-cw6-5"], "form-rule")

    def test_extractor_reproduces_where_records_exist(self):
        if not os.path.isdir(os.path.join(ROOT, "pipeline", "work")):
            self.skipTest("pipeline/work is local-only and absent here")
        r = subprocess.run([sys.executable, os.path.join(FINDINGS, "extract_stage_items.py"), "--check"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
