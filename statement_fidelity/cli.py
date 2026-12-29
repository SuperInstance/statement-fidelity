"""Command-line entry and orchestration."""

import argparse
import hashlib
import json
import os
import sys

from . import __version__
from .parser import Document
from . import analyses as an
from .report import render_markdown

DEFAULT_SHADOW_DATA = os.path.join(os.path.dirname(__file__), "data", "mathlib_shadow.json")


def _load_shadow(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["entries"], data.get("provenance", ""), data.get("limits", "")


def run_analysis(input_path, ns="Results", shadow_data=None, names_path=None,
                 with_scope_sim=False):
    with open(input_path, encoding="utf-8") as f:
        raw = f.read()
    input_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    doc = Document(raw)
    entries, provenance, limits = _load_shadow(shadow_data or DEFAULT_SHADOW_DATA)

    conjuncts = an.conjunct_inventory(doc, ns)
    restatements = an.restatement_sites(doc, ns)
    shadow = an.shadow_check(doc, entries)
    degeneracy = an.degeneracy_candidates(doc)
    escape = an.escape_inventory(doc)
    sorry = an.sorry_by_kind(doc)
    epsilon = an.epsilon_inventory(doc)
    root = an.root_inventory(doc)
    coverage = an.coverage(doc, conjuncts, escape["sites"], epsilon, root, degeneracy)
    regression = an.regression_check(doc)

    kind_counts = {}
    for d in doc.decls:
        kind_counts[d.kind] = kind_counts.get(d.kind, 0) + 1

    manifest = {
        "counts": kind_counts,
        "total": len(doc.decls),
        "declarations": [
            {
                "logical_file": d.logical_file,
                "start": d.start,
                "end": d.end,
                "kind": d.kind,
                "keyword": d.keyword,
                "name": d.name,
                "span_sha256": d.span_sha256,
                "body_sha256": d.body_sha256,
            }
            for d in doc.decls
        ],
    }

    scope_sim = None
    if with_scope_sim and names_path:
        from . import scopesim as ss
        gt = ss.load_ground_truth(names_path)
        scope_sim = ss.score(doc, gt)

    result = {
        "meta": {
            "tool": "statement-fidelity",
            "version": __version__,
            "input_file": input_path,
            "input_basename": os.path.basename(input_path),
            "input_sha256": input_sha,
            "namespace": ns,
            "name_resolution": "NOT-ATTEMPTED (typed refusals emitted instead)",
        },
        "scope_balance": {
            "namespace_lines": sum(1 for i, l in enumerate(doc.san_lines, 1)
                                   if l and not l[0].isspace() and l.strip().startswith("namespace ")),
            "end_named_lines": sum(1 for i, l in enumerate(doc.san_lines, 1)
                                   if l and not l[0].isspace() and l.strip().startswith("end ")),
            "end_bare_lines": sum(1 for i, l in enumerate(doc.san_lines, 1)
                                  if l and not l[0].isspace() and l.strip() == "end"),
            "section_lines": sum(1 for i, l in enumerate(doc.san_lines, 1)
                                 if l and not l[0].isspace() and l.strip().startswith("section")),
            "new_file_lines": len(doc.new_file_lines),
        },
        "declaration_manifest": manifest,
        "results": {"theorems": conjuncts},
        "restatement_sites": restatements,
        "shadow": shadow,
        "shadow_data_provenance": provenance,
        "shadow_data_limits": limits,
        "degeneracy_candidates": degeneracy,
        "escape_inventory": escape,
        "sorry_by_kind": sorry,
        "epsilon": epsilon,
        "root_inventory": root,
        "coverage": coverage,
        "regression": regression,
        "scope_sim": scope_sim,
    }
    return result


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="statement-fidelity",
        description="Resolution-free anatomy probe for Lean 4 files.")
    p.add_argument("file", nargs="?", help="Lean 4 source file to analyse")
    p.add_argument("--namespace", default="Results", help="target namespace (default Results)")
    p.add_argument("--json", help="write JSON report to this path")
    p.add_argument("--markdown", help="write Markdown report to this path")
    p.add_argument("--shadow-data", help="override the curated Mathlib shadow list")
    p.add_argument("--names", help="names-Results.txt (ground truth) for optional scope-sim")
    p.add_argument("--scope-sim", action="store_true", help="score a naive scope simulator")
    p.add_argument("--self-test", action="store_true", help="run unit tests and exit")
    args = p.parse_args(argv)

    if args.self_test:
        import unittest
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        suite = unittest.defaultTestLoader.discover(os.path.join(here, "tests"))
        runner = unittest.TextTestRunner(verbosity=2)
        ok = runner.run(suite).wasSuccessful()
        return 0 if ok else 1

    if not args.file:
        p.error("a Lean 4 file is required (or use --self-test)")

    result = run_analysis(args.file, ns=args.namespace,
                          shadow_data=args.shadow_data,
                          names_path=args.names,
                          with_scope_sim=args.scope_sim)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8") as f:
            f.write(render_markdown(result))
    if not args.json and not args.markdown:
        print(render_markdown(result))
    return 0
