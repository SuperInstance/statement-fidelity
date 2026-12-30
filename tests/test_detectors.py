"""Tests for the four general detector families.

Every test asserts on a *pattern* the detector claims to find, and on the
typed refusals it emits when it cannot decide. No test asserts that a
statement is faithful or vacuous -- the tool never says that.
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from statement_fidelity.parser import Document
from statement_fidelity import detectors as det
from statement_fidelity.cli import run_audit

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def kinds(findings):
    return [f["kind"] for f in findings]


def findings_for(doc, path="t.lean", detector=None):
    out = []
    if detector in (None, "restatement"):
        out += det.detect_restatement(doc, path)
    if detector in (None, "bundled_hypothesis"):
        props = det.prop_definitions([(path, doc)])
        out += det.detect_bundled_hypothesis(doc, path, props)
    if detector in (None, "vacuity"):
        out += det.detect_vacuity(doc, path)
    if detector in (None, "escape_hatch"):
        out += det.detect_escape_hatches(doc, path)
    return out


class SplitterTest(unittest.TestCase):
    def test_conjunction_inside_binder_type_is_not_top_level(self):
        doc = Document(load("binder_scope.lean"))
        header = det.header_of(doc, doc.decls[0])
        self.assertEqual(len(det.conjuncts_of(header)), 1)
        header2 = det.header_of(doc, doc.decls[1])
        self.assertEqual(len(det.conjuncts_of(header2)), 1)

    def test_binder_types_are_extracted(self):
        doc = Document(load("binder_scope.lean"))
        binders = det.binder_region_of(doc, doc.decls[0])
        self.assertEqual(det.binder_types(binders), ["P \u2227 Q"])

    def test_implication_split_is_right_associative(self):
        ante, conc = det.implication_split("A \u2192 B \u2192 C")
        self.assertEqual(ante, "A")
        self.assertEqual(conc, "B \u2192 C")

    def test_no_arrow_means_no_antecedent(self):
        ante, conc = det.implication_split("P \u2227 Q")
        self.assertEqual(ante, "")
        self.assertEqual(conc, "P \u2227 Q")


class RestatementTest(unittest.TestCase):
    def test_type_of_wrapper(self):
        doc = Document(load("restatement.lean"))
        fs = det.detect_restatement(doc, "t.lean")
        self.assertIn("TYPE_OF_WRAPPER", kinds(fs))
        wrapper = [f for f in fs if f["kind"] == "TYPE_OF_WRAPPER"][0]
        self.assertEqual(wrapper["verdict"], det.DETECTED)
        self.assertIn("base_a", wrapper["detail"])

    def test_proof_echo(self):
        doc = Document(load("proof_echo.lean"))
        fs = det.detect_restatement(doc, "t.lean")
        echo = [f for f in fs if f["kind"] == "PROOF_ECHO"]
        self.assertEqual(len(echo), 1)
        self.assertEqual(echo[0]["decl"], "echo")

    def test_multi_step_proof_is_not_a_restatement(self):
        doc = Document(load("proof_echo.lean"))
        fs = det.detect_restatement(doc, "t.lean")
        self.assertNotIn("real_proof", [f["decl"] for f in fs])


class BundledHypothesisTest(unittest.TestCase):
    def setUp(self):
        self.doc = Document(load("bundled.lean"))
        self.fs = det.detect_bundled_hypothesis(
            self.doc, "t.lean", det.prop_definitions([("t.lean", self.doc)]))

    def test_bundled_hypothesis_detected(self):
        hits = [f for f in self.fs if f["kind"] == "BUNDLED_HYPOTHESIS"]
        self.assertIn("conditional", [f["decl"] for f in hits])

    def test_bundled_assertion_detected(self):
        hits = [f for f in self.fs if f["kind"] == "BUNDLED_ASSERTION"]
        self.assertEqual([f["decl"] for f in hits], ["asserts_package"])

    def test_conjuncted_hypothesis_only_for_a_single_blob(self):
        hits = [f for f in self.fs if f["kind"] == "CONJUNCTED_HYPOTHESIS"]
        self.assertEqual([f["decl"] for f in hits], ["blob_hypothesis"])

    def test_strength_refusal_is_typed(self):
        hits = [f for f in self.fs if f["kind"] == "BUNDLE_STRENGTH_UNRESOLVED"]
        self.assertTrue(hits)
        for h in hits:
            self.assertEqual(h["verdict"], det.INCONCLUSIVE)


class VacuityTest(unittest.TestCase):
    def setUp(self):
        self.doc = Document(load("vacuous.lean"))
        self.fs = det.detect_vacuity(self.doc, "t.lean")

    def test_empty_quantifier(self):
        self.assertIn("EMPTY_QUANTIFIER", kinds(self.fs))

    def test_false_hypothesis_and_true_conclusion(self):
        self.assertIn("FALSE_HYPOTHESIS", kinds(self.fs))
        self.assertIn("TRUE_CONCLUSION", kinds(self.fs))

    def test_empty_binder_type(self):
        doc = Document(load("binder_scope.lean"))
        src = "theorem v (x : Empty) : R x := sorry\n"
        doc2 = Document(src)
        fs = det.detect_vacuity(doc2, "t.lean")
        self.assertIn("EMPTY_BINDER_TYPE", kinds(fs))

    def test_tautological_conjunct(self):
        taut = [f for f in self.fs if f["kind"] == "TAUTOLOGICAL_CONJUNCT"]
        self.assertEqual(sorted(f["decl"] for f in taut), ["tautology", "tautology3"])

    def test_carrier_emptiness_is_refused_not_guessed(self):
        hits = [f for f in self.fs if f["kind"] == "CARRIER_EMPTYNESS_UNKNOWN"]
        for h in hits:
            self.assertEqual(h["verdict"], det.INCONCLUSIVE)


class EscapeHatchTest(unittest.TestCase):
    def setUp(self):
        self.doc = Document(load("escape.lean"))
        self.fs = det.detect_escape_hatches(self.doc, "t.lean")

    def test_constructs(self):
        ks = kinds(self.fs)
        for k in ("SORRY", "AXIOM_DECL", "NATIVE_DECIDE", "UNSAFE", "SKIP_KERNEL_TC"):
            self.assertIn(k, ks)

    def test_epsilon_as_assertion(self):
        doc = Document(load("epsilon_assert.lean"))
        fs = det.detect_escape_hatches(doc, "t.lean")
        self.assertIn("EPSILON_AS_ASSERTION", kinds(fs))
        self.assertIn("EPSILON_PREDICATE_UNRESOLVED", kinds(fs))

    def test_comments_and_strings_are_not_escapes(self):
        src = ("-- native_decide\n"
               "-- axiom sorry : Nat\n"
               "theorem t : True := by\n"
               "  sorry\n")
        doc = Document(src)
        fs = det.detect_escape_hatches(doc, "t.lean")
        # the axiom/sorry on the comment line are stripped; only the real
        # sorry inside the proof counts
        self.assertEqual(len([f for f in fs if f["kind"] == "SORRY"]), 1)


class RefusalTest(unittest.TestCase):
    def test_no_verdict_is_ever_a_pass(self):
        doc = Document(load("bundled.lean"))
        fs = findings_for(doc)
        verdicts = set(f["verdict"] for f in fs)
        self.assertTrue(verdicts <= {det.DETECTED, det.INCONCLUSIVE, det.COULD_NOT_LOOK})
        self.assertNotIn("PASS", verdicts)

    def test_every_finding_has_a_reason(self):
        for name in os.listdir(FIX):
            if not name.endswith(".lean"):
                continue
            doc = Document(load(name))
            for f in findings_for(doc, name):
                self.assertTrue(f["reason"], f)
                self.assertTrue(f["kind"])


class AuditTest(unittest.TestCase):
    def test_directory_audit_is_json_serialisable(self):
        res = run_audit([FIX])
        json.dumps(res)
        self.assertEqual(res["schema"], "statement-fidelity/2")
        self.assertGreater(res["summary"]["files"], 1)
        self.assertGreater(res["summary"]["findings"], 0)
        self.assertGreater(res["summary"]["refusals"], 0)

    def test_single_file_audit(self):
        res = run_audit([os.path.join(FIX, "restatement.lean")])
        self.assertEqual(res["summary"]["files"], 1)
        self.assertTrue(res["inputs"][0]["sha256"])

    def test_cli_writes_json_and_markdown(self):
        out_json = os.path.join(FIX, "_tmp_report.json")
        out_md = os.path.join(FIX, "_tmp_report.md")
        try:
            p = subprocess.run(
                [sys.executable, "-m", "statement_fidelity", FIX,
                 "--json", out_json, "--markdown", out_md, "--quiet"],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            with open(out_json, encoding="utf-8") as f:
                data = json.load(f)
            self.assertIn("findings", data)
            with open(out_md, encoding="utf-8") as f:
                md = f.read()
            self.assertIn("Typed refusals", md)
        finally:
            for pth in (out_json, out_md):
                if os.path.exists(pth):
                    os.remove(pth)


if __name__ == "__main__":
    unittest.main()
