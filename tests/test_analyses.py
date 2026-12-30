"""Tests for the generic probes that sit beside the four detector families."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from statement_fidelity.parser import Document
from statement_fidelity import analyses as an

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


class ShadowTest(unittest.TestCase):
    def test_refusal_never_pass(self):
        doc = Document(load("shadow.lean"))
        res = an.shadow_check(doc, [{"short_name": "RiemannHypothesis"}])
        self.assertEqual(res[0]["verdict"], "INCONCLUSIVE")
        self.assertEqual(res[0]["declaring_sites"], [1])
        self.assertEqual(res[0]["occurrences"], 1)


class ExpectationsTest(unittest.TestCase):
    def test_match_and_mismatch(self):
        doc = Document(load("manifest.lean"))
        res = an.expectations_check(doc, [
            {"name": "foo", "line": 1},
            {"name": "bar", "line": 2},
            {"name": "bar", "line": 99},
            {"name": "missing", "line": 3},
        ])
        by = {(r["name"], r["expected_line"]): r for r in res}
        self.assertTrue(by[("foo", 1)]["match"])
        self.assertTrue(by[("bar", 2)]["match"])
        self.assertFalse(by[("bar", 99)]["match"])
        self.assertFalse(by[("missing", 3)]["match"])


class CoverageTest(unittest.TestCase):
    def test_touched_lines(self):
        doc = Document(load("manifest.lean"))
        cov = an.coverage(doc, [{"file": "manifest.lean", "line": 2}])
        self.assertEqual(cov["lines_total"], 2)
        self.assertEqual(cov["lines_touched"], 2)
        self.assertEqual(cov["lines_untouched"], 0)


class ManifestTest(unittest.TestCase):
    def test_ranges_and_hashes(self):
        doc = Document(load("manifest.lean"))
        d = doc.decl_by_start[1]
        self.assertEqual((d.name, d.kind, d.end), ("foo", "def", 1))
        self.assertTrue(d.span_sha256)
        self.assertTrue(d.body_sha256)

    def test_body_marker_ignores_later_assignments(self):
        src = "theorem t (h : P) : Q := by\n  have step : P := h\n  exact step\n"
        doc = Document(src)
        d = doc.decls[0]
        self.assertEqual(d.type_san.strip(), "Q")
        self.assertIn("exact step", d.body_san)


if __name__ == "__main__":
    unittest.main()
