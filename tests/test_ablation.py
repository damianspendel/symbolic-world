#!/usr/bin/env python3
"""The stage table reproduces from its records.

tools/findings/expected_ablation_<release>.json is written with
`ablation.py --release <tag> --write-expected`. This test reruns ablation.py
against the same tag and the tracked ablation_counts.json and requires the same
JSON. A tag missing from the clone skips with the reason. Where the gitignored
pipeline/work exists, the extractor must also reproduce ablation_counts.json
from it byte for byte.
"""
import glob
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FINDINGS = os.path.join(ROOT, "tools", "findings")
sys.path.insert(0, FINDINGS)
import ablation  # noqa: E402


def tag_exists(tag):
    return subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                          cwd=ROOT, capture_output=True).returncode == 0


class AblationReproduces(unittest.TestCase):
    def test_expected_file_reproduces(self):
        files = sorted(glob.glob(os.path.join(FINDINGS, "expected_ablation_*.json")))
        self.assertTrue(files, "no expected ablation file")
        for path in files:
            with open(path, encoding="utf-8") as f:
                expected = json.load(f)
            release = expected["release"]
            if not tag_exists(release):
                self.skipTest(f"tag {release} not in this clone; fetch tags to run")
            got = json.loads(json.dumps(ablation.run(release)))
            self.assertEqual(got["inputs"], expected["inputs"], f"{release}: an input changed")
            for key in expected:
                with self.subTest(release=release, key=key):
                    self.assertEqual(got[key], expected[key])

    def test_counts_file_holds_counts_only(self):
        with open(ablation.COUNTS, encoding="utf-8") as f:
            doc = json.load(f)
        banned = {"quote", "text", "paragraph_text", "reason", "note", "gloss"}

        def walk(x, where):
            if isinstance(x, dict):
                for k, v in x.items():
                    # a correction kind may be called "note"; its value is a count
                    if isinstance(v, str):
                        self.assertNotIn(k, banned, f"{where}/{k}")
                    walk(v, f"{where}/{k}")
            elif isinstance(x, list):
                for v in x:
                    walk(v, where)
            elif isinstance(x, str):
                self.assertLessEqual(len(x), 120, f"{where}: a string this long is not a count or a label")
                self.assertNotRegex(x, r"[\"“”]", f"{where}: quotation marks")

        walk(doc["batches"], "batches")
        for name, digest in doc["sha256"].items():
            self.assertRegex(digest, r"^[0-9a-f]{64}$", name)

    def test_extractor_reproduces_counts_where_records_exist(self):
        if not os.path.isdir(os.path.join(ROOT, "pipeline", "work")):
            self.skipTest("pipeline/work is local-only and absent here")
        r = subprocess.run([sys.executable, os.path.join(FINDINGS, "extract_ablation_counts.py"), "--check"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
