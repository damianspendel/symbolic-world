#!/usr/bin/env python3
"""Every finding script reproduces its recorded output from the release tag.

tools/findings/expected_<release>.json is written once, at the freeze, with
`findings.py --release <tag> --write-expected`. This test reruns each finding
against the same tag and requires the same JSON. A tag missing from the clone
(a shallow checkout) skips with the reason, never passes silently.
"""
import glob
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "findings"))
import findings  # noqa: E402


def tag_exists(tag):
    return subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                          cwd=ROOT, capture_output=True).returncode == 0


class FindingsReproduce(unittest.TestCase):
    def test_each_expected_file_reproduces(self):
        files = sorted(glob.glob(os.path.join(ROOT, "tools", "findings", "expected_v*.json")))
        self.assertTrue(files, "no expected findings file")
        for path in files:
            expected = json.load(open(path))
            release = expected["release"]
            needed = [release, findings.FIRST_PASS_RELEASE]
            missing = [t for t in needed if not tag_exists(t)]
            if missing:
                self.skipTest(f"tags {missing} not in this clone; fetch tags to run")
            got = json.loads(json.dumps(findings.run(release, list(expected["findings"]))))
            self.assertEqual(got["seed_sha256"], expected["seed_sha256"], f"{release}: seed changed under the tag")
            for name, value in expected["findings"].items():
                with self.subTest(release=release, finding=name):
                    self.assertEqual(got["findings"][name], value)

    def test_every_finding_has_expected_output(self):
        for path in glob.glob(os.path.join(ROOT, "tools", "findings", "expected_v*.json")):
            names = set(json.load(open(path))["findings"])
            self.assertEqual(names, set(findings.FINDINGS), os.path.basename(path))


if __name__ == "__main__":
    unittest.main()
