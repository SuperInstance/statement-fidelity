"""Generic, project-independent probes that are not part of the four detector
families: a lexical name-shadow probe, a declaration-expectation check, and
coverage accounting.

Every probe here is resolution-free. The shadow probe never emits a pass;
it emits lexical facts plus an INCONCLUSIVE verdict.
"""

import re

from .parser import strip_attr_prefix

_DECL = (r"(?:@\[[^\]]*\]\s*)?(?:noncomputable\s+|unsafe\s+|private\s+|protected\s+|scoped\s+|local\s+)*"
         r"(?:def|theorem|lemma|structure|class|inductive|abbrev|axiom|opaque|instance)\b")


def shadow_check(doc, entries):
    """For each curated name, report lexical facts plus a typed refusal.

    entries: list of dicts with keys 'short_name' (required), optional
    'namespace', 'mathlib', 'why'. Never emits a pass: every verdict is
    INCONCLUSIVE.
    """
    out = []
    for e in entries:
        short = e["short_name"]
        dotted = e.get("namespace") + "." + short if e.get("namespace") else None
        occ = len(re.findall(r"\b" + re.escape(short) + r"\b", doc.sanitized))
        dotted_occ = doc.sanitized.count(dotted) if dotted else None
        declaring = []
        for i, line in enumerate(doc.san_lines, 1):
            s = strip_attr_prefix(line.strip())
            m = re.match(_DECL + r"\s+", s)
            if not m:
                continue
            rest = s[m.end():].lstrip()
            nm = re.match(r"[^\W\d][\w']*", rest)
            if nm and nm.group(0) == short:
                declaring.append(i)
        out.append({
            "short_name": short,
            "namespace": e.get("namespace"),
            "mathlib": e.get("mathlib", ""),
            "why": e.get("why", ""),
            "occurrences": occ,
            "dotted_occurrences": dotted_occ,
            "declaring_sites": declaring,
            "verdict": "INCONCLUSIVE",
            "reason": (
                "Lexical facts only; cannot resolve whether any declaring site "
                "shadows the upstream name without full name resolution."
            ),
        })
    return out


def expectations_check(doc, expectations):
    """Check declared expectations (name -> expected line) against the file.

    expectations: list of dicts with 'name' and 'line'. Returns one record
    per expectation. A missing declaration is a mismatch, never a pass.
    """
    by_name = {}
    for d in doc.decls:
        by_name.setdefault(d.name, []).append(d.start)
    out = []
    for exp in expectations:
        name = exp["name"]
        expected = exp["line"]
        got = by_name.get(name, [])
        out.append({
            "name": name,
            "expected_line": expected,
            "actual_lines": got,
            "match": expected in got,
        })
    return out


def coverage(doc, findings):
    """Lines referenced by any finding, plus declaration header lines."""
    total = doc.total_lines
    touched = set()
    for d in doc.decls:
        touched.add(d.start)
    for f in findings:
        if f.get("line"):
            touched.add(f["line"])
    touched = {ln for ln in touched if 1 <= ln <= total}
    return {
        "lines_total": total,
        "lines_touched": len(touched),
        "lines_untouched": total - len(touched),
        "coverage_percent": round(100.0 * len(touched) / total, 2) if total else 0.0,
    }
