"""Command-line entry and orchestration for the general formal-claim audit."""

import argparse
import hashlib
import json
import os
import sys
import time

from . import __version__
from .parser import Document
from . import analyses as an
from . import detectors as det
from .report import render_markdown

DEFAULT_SHADOW_DATA = os.path.join(os.path.dirname(__file__), "data", "shadow_names.json")
SKIP_DIRS = {".git", ".lake", ".elan", "__pycache__", "build", ".venv", "node_modules"}


def _load_shadow(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("entries", []), data.get("provenance", ""), data.get("limits", "")


def _collect(paths):
    """Expand the given paths into a sorted list of Lean source files."""
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for nm in sorted(names):
                    if nm.endswith(".lean"):
                        files.append(os.path.join(root, nm))
        else:
            files.append(p)
    seen = set()
    out = []
    for f in sorted(files):
        ap = os.path.abspath(f)
        if ap in seen:
            continue
        seen.add(ap)
        out.append(f)
    return out


def run_audit(paths, shadow_data=None, expectations=None, base=None):
    """Audit a Lean 4 file or project and return the report dict."""
    files = _collect(paths)
    if not files:
        raise SystemExit("no Lean files found in: " + ", ".join(paths))
    if base is None:
        dirs = [os.path.dirname(os.path.abspath(f)) for f in files]
        base = os.path.commonpath(dirs) if len(dirs) > 1 else dirs[0]
        if not os.path.isdir(base):
            base = os.path.dirname(base) or os.getcwd()

    docs = []
    inputs = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        doc = Document(raw)
        rel = os.path.relpath(os.path.abspath(path), base)
        docs.append((rel, doc))
        inputs.append({
            "path": rel,
            "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "lines": doc.total_lines,
            "declarations": len(doc.decls),
        })

    props = det.prop_definitions(docs)

    findings = []
    for rel, doc in docs:
        findings.extend(det.detect_restatement(doc, rel))
        findings.extend(det.detect_bundled_hypothesis(doc, rel, props))
        findings.extend(det.detect_vacuity(doc, rel))
        findings.extend(det.detect_escape_hatches(doc, rel))

    findings.sort(key=lambda f: (f["file"], f["line"], f["detector"], f["kind"]))

    declarations = []
    for rel, doc in docs:
        for d in doc.decls:
            declarations.append({
                "file": rel,
                "logical_file": d.logical_file,
                "start": d.start,
                "end": d.end,
                "kind": d.kind,
                "keyword": d.keyword,
                "name": d.name,
                "span_sha256": d.span_sha256,
                "body_sha256": d.body_sha256,
            })

    entries, provenance, limits = _load_shadow(shadow_data or DEFAULT_SHADOW_DATA)
    shadow = []
    for rel, doc in docs:
        for e in an.shadow_check(doc, entries):
            e["file"] = rel
            shadow.append(e)

    expectations_out = []
    if expectations:
        exp = _load_expectations(expectations)
        for rel, doc in docs:
            for r in an.expectations_check(doc, exp):
                r["file"] = rel
                expectations_out.append(r)

    coverage = {"lines_total": 0, "lines_touched": 0, "lines_untouched": 0,
                "coverage_percent": 0.0}
    for rel, doc in docs:
        c = an.coverage(doc, [f for f in findings if f["file"] == rel])
        coverage["lines_total"] += c["lines_total"]
        coverage["lines_touched"] += c["lines_touched"]
        coverage["lines_untouched"] += c["lines_untouched"]
    if coverage["lines_total"]:
        coverage["coverage_percent"] = round(
            100.0 * coverage["lines_touched"] / coverage["lines_total"], 2)

    refusals = [f for f in findings if f["verdict"] != det.DETECTED]
    detected = [f for f in findings if f["verdict"] == det.DETECTED]

    by_detector = {}
    by_verdict = {}
    by_severity = {}
    by_kind = {}
    for f in findings:
        by_detector[f["detector"]] = by_detector.get(f["detector"], 0) + 1
        by_verdict[f["verdict"]] = by_verdict.get(f["verdict"], 0) + 1
        by_severity[f["severity"]] = by_severity.get(f["severity"], 0) + 1
        by_kind[f["kind"]] = by_kind.get(f["kind"], 0) + 1

    return {
        "schema": "statement-fidelity/2",
        "meta": {
            "tool": "statement-fidelity",
            "version": __version__,
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "inputs": [i["path"] for i in inputs],
            "name_resolution": "NOT-ATTEMPTED (typed refusals emitted instead)",
            "scope": "declaration-level, resolution-free, stdlib-only",
        },
        "inputs": inputs,
        "summary": {
            "files": len(inputs),
            "declarations": len(declarations),
            "findings": len(findings),
            "detected": len(detected),
            "refusals": len(refusals),
            "by_detector": by_detector,
            "by_verdict": by_verdict,
            "by_severity": by_severity,
            "by_kind": by_kind,
        },
        "findings": findings,
        "refusals": refusals,
        "declarations": declarations,
        "shadow": shadow,
        "shadow_data_provenance": provenance,
        "shadow_data_limits": limits,
        "coverage": coverage,
        "expectations": expectations_out,
    }


def _load_expectations(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("declarations", data if isinstance(data, list) else [])


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="statement-fidelity",
        description="General formal-claim audit instrument for Lean 4 projects.")
    p.add_argument("path", nargs="*", help="Lean 4 source file or project directory")
    p.add_argument("--json", help="write the JSON report to this path")
    p.add_argument("--markdown", help="write the Markdown report to this path")
    p.add_argument("--shadow-data", help="override the curated upstream-name list")
    p.add_argument("--expectations", help="JSON file with expected declaration name/line pairs")
    p.add_argument("--fail-on", choices=["none", "findings", "refusals"], default="none",
                   help="exit non-zero when findings/refusals are present")
    p.add_argument("--quiet", action="store_true", help="do not print the Markdown report")
    p.add_argument("--self-test", action="store_true", help="run unit tests and exit")
    args = p.parse_args(argv)

    if args.self_test:
        import unittest
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        suite = unittest.defaultTestLoader.discover(os.path.join(here, "tests"))
        runner = unittest.TextTestRunner(verbosity=2)
        ok = runner.run(suite).wasSuccessful()
        return 0 if ok else 1

    if not args.path:
        p.error("a Lean 4 file or project directory is required (or use --self-test)")

    result = run_audit(args.path, shadow_data=args.shadow_data,
                       expectations=args.expectations)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8") as f:
            f.write(render_markdown(result))
    if not args.quiet and not args.json and not args.markdown:
        print(render_markdown(result))

    if args.fail_on == "findings" and result["findings"]:
        return 1
    if args.fail_on == "refusals" and result["refusals"]:
        return 2
    return 0
