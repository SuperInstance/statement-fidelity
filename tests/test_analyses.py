import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from statement_fidelity.parser import Document
from statement_fidelity import analyses as an

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


class ConjunctInventoryTest(unittest.TestCase):
    def test_count_and_source_lines(self):
        doc = Document(load("conjunct_chain.lean"))
        inv = an.conjunct_inventory(doc, "Results")
        t1 = [t for t in inv if t["name"] == "t1"][0]
        t2 = [t for t in inv if t["name"] == "t2"][0]
        self.assertEqual(t1["conjunct_count"], 3)
        self.assertEqual(t2["conjunct_count"], 3)
        self.assertEqual([c["start_line"] for c in t2["conjuncts"]], [3, 4, 5])


class RestatementTest(unittest.TestCase):
    def test_wrapper_detected(self):
        doc = Document(load("restatement.lean"))
        inv = an.conjunct_inventory(doc, "Results")
        wrapper = [t for t in inv if t["name"] == "wrapper"][0]
        self.assertTrue(wrapper["is_restatement"])
        self.assertEqual(wrapper["restates"], ["base_a", "base_b"])
    def test_term_site_not_wrapper(self):
        doc = Document(load("restatement.lean"))
        inv = an.conjunct_inventory(doc, "Results")
        uses = [t for t in inv if t["name"] == "uses_term"][0]
        self.assertFalse(uses["is_restatement"])
        rs = an.restatement_sites(doc, "Results")
        self.assertEqual(rs["total_sites"], 3)
        self.assertEqual(rs["term_site_count"], 1)


class DegeneracyTest(unittest.TestCase):
    def test_flags_all_heuristics(self):
        doc = Document(load("vacuous.lean"))
        kinds = {c["kind"] for c in an.degeneracy_candidates(doc)}
        for k in ("predicate-fun-True", "empty-structure", "empty-quantifier",
                  "false-hypothesis", "true-conclusion"):
            self.assertIn(k, kinds)


class ShadowTest(unittest.TestCase):
    def test_refusal_never_pass(self):
        doc = Document(load("shadow.lean"))
        res = an.shadow_check(doc, [{"short_name": "RiemannHypothesis"}])
        self.assertEqual(res[0]["verdict"], "INCONCLUSIVE")
        self.assertEqual(res[0]["declaring_sites"], [1])
        self.assertEqual(res[0]["occurrences"], 1)


class EscapeTest(unittest.TestCase):
    def test_counts(self):
        doc = Document(load("escape.lean"))
        esc = an.escape_inventory(doc)
        self.assertEqual(esc["counts"]["#eval"], 1)
        self.assertEqual(esc["counts"]["run_cmd"], 1)
        self.assertEqual(esc["counts"]["native_decide"], 1)
        self.assertEqual(esc["counts"]["axiom"], 1)
        self.assertEqual(esc["counts"]["partial"], 1)
        self.assertEqual(esc["counts"]["sorry"], 1)
        self.assertEqual(esc["set_option_total"], 2)


class RootAndEpsilonTest(unittest.TestCase):
    def test_root_split(self):
        doc = Document(load("root_and_epsilon.lean"))
        r = an.root_inventory(doc)
        self.assertEqual(r["total"], 3)
        self.assertEqual(len(r["declaring"]), 1)
        self.assertEqual(len(r["open"]), 1)
        self.assertEqual(len(r["referencing"]), 1)
    def test_epsilon(self):
        doc = Document(load("root_and_epsilon.lean"))
        eps = an.epsilon_inventory(doc)
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0]["kind"], "fun")


class ManifestTest(unittest.TestCase):
    def test_ranges_and_hashes(self):
        doc = Document(load("manifest.lean"))
        d = doc.decl_by_start[1]
        self.assertEqual((d.name, d.kind, d.end), ("foo", "def", 1))
        self.assertTrue(d.span_sha256)
        self.assertTrue(d.body_sha256)


if __name__ == "__main__":
    unittest.main()
