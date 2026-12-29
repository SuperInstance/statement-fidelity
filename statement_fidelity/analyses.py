"""The six required analyses plus the probe battery, each a testable function.

Every function takes a Document (from .parser) and returns plain dicts/lists so
the JSON and Markdown renderers stay trivial.
"""

import hashlib
import re
from bisect import bisect_right
from collections import Counter

from .lexer import BRACKETS, CLOSERS
from .parser import (
    Document,
    find_namespace_declarations,
    KW_RE,
    strip_attr_prefix,
    scan_depth0,
)

# --------------------------------------------------------------------------
# shared text helpers
# --------------------------------------------------------------------------

AND = "\u2227"  # logical and


def split_top_level(text, sep=AND):
    """Split *text* on *sep* at bracket depth 0. Returns (start, end) offsets.

    This is a lexical split, not a Lean parse: it does not model forall/arrow
    binder scoping, so a *sep* inside a binder type would be mis-split (none
    occur in the target statements).
    """
    segs = []
    i = 0
    n = len(text)
    start = 0
    stack = []
    while i < n:
        c = text[i]
        if c in BRACKETS:
            stack.append(BRACKETS[c])
            i += 1
            continue
        if c in CLOSERS:
            if stack:
                stack.pop()
            i += 1
            continue
        if not stack and text[i:i + len(sep)] == sep:
            segs.append((start, i))
            i += len(sep)
            start = i
            continue
        i += 1
    segs.append((start, n))
    return segs


def has_depth0_char(text, ch):
    """True if *ch* occurs at bracket depth 0 in *text*."""
    stack = []
    for i, c in enumerate(text):
        if c in BRACKETS:
            stack.append(BRACKETS[c])
        elif c in CLOSERS:
            if stack:
                stack.pop()
        elif not stack and c == ch:
            return True
    return False


def strip_outer_parens(t):
    s = t.strip()
    while len(s) >= 2 and s[0] == "(" and s[-1] == ")":
        depth = 0
        ok = True
        for i, c in enumerate(s):
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0 and i != len(s) - 1:
                    ok = False
                    break
        if ok:
            s = s[1:-1].strip()
        else:
            break
    return s


_PROP_OPS = "\u2227\u2228\u2200\u2203\u2192\u2194\u00ac"  # and or forall exists imp iff not
_BARE = re.compile(r"^[\w.]+$")
_TYPEOF = re.compile(r"^type_of%\s*@\s*([\w.]+)$")
_APPLIED = re.compile(r"^([\w.]+)\s+")


def classify_conjunct(text):
    """Classify one conjunct; returns (label, reference_or_None).

    Labels: NAMED-DEF, NAMED-DEF-APPLIED, type_of%-RESTATEMENT, EXTERNAL,
    UNPARSED. This is structural, not name resolution.
    """
    t = strip_outer_parens(text)
    for ch in _PROP_OPS:
        if has_depth0_char(t, ch):
            return ("UNPARSED", None)
    if t.startswith("_root_."):
        return ("EXTERNAL", t)
    m = _TYPEOF.match(t)
    if m:
        return ("type_of%-RESTATEMENT", m.group(1))
    if _BARE.match(t):
        return ("NAMED-DEF", t)
    m = _APPLIED.match(t)
    if m:
        return ("NAMED-DEF-APPLIED", m.group(1))
    return ("UNPARSED", None)


# --------------------------------------------------------------------------
# 1. conjunct inventory
# --------------------------------------------------------------------------

def conjunct_inventory(doc, ns="Results"):
    """For each theorem in namespace *ns*, split into conjuncts and classify."""
    out = []
    for d in find_namespace_declarations(doc, ns):
        if d.kind != "theorem":
            continue
        stmt = doc.sanitized[d.sig_char:d.type_end_char] if d.sig_char >= 0 else ""
        segs = split_top_level(stmt)
        conjuncts = []
        for (s, e) in segs:
            seg = stmt[s:e]
            first_ns = len(seg) - len(seg.lstrip())
            start_char = d.sig_char + s + first_ns
            end_char = d.sig_char + e
            label, ref = classify_conjunct(seg)
            conjuncts.append({
                "index": len(conjuncts) + 1,
                "text": seg.strip(),
                "start_line": doc.char_line(start_char),
                "end_line": doc.char_line(max(start_char, end_char - 1)),
                "classification": label,
                "reference": ref,
            })
        restates = [c["reference"] for c in conjuncts
                    if c["classification"] == "type_of%-RESTATEMENT"]
        is_restatement = (len(conjuncts) >= 1
                          and all(c["classification"] == "type_of%-RESTATEMENT"
                                  for c in conjuncts))
        out.append({
            "name": d.name,
            "start_line": d.start,
            "end_line": d.end,
            "logical_file": d.logical_file,
            "conjunct_count": len(conjuncts),
            "conjuncts": conjuncts,
            "is_restatement": is_restatement,
            "restates": restates,
        })
    return out


# --------------------------------------------------------------------------
# 2. restatement (type_of%) detection
# --------------------------------------------------------------------------

def restatement_sites(doc, ns="Results"):
    """Count type_of% sites and separate wrapper theorems from term sites."""
    sites = []
    for m in re.finditer(r"type_of%", doc.sanitized):
        pos = m.start()
        rest = doc.sanitized[pos + len("type_of%"):]
        mm = re.match(r"\s*@\s*([\w.]+)", rest)
        if mm:
            sites.append({
                "line": doc.char_line(pos),
                "kind": "restatement",
                "target": mm.group(1),
                "context": doc.san_lines[doc.char_line(pos) - 1].strip()[:120],
            })
        else:
            # term site: capture balanced parens
            j = pos + len("type_of%")
            while j < len(doc.sanitized) and doc.sanitized[j] in " \t":
                j += 1
            term = ""
            if j < len(doc.sanitized) and doc.sanitized[j] == "(":
                depth = 0
                k = j
                while k < len(doc.sanitized):
                    ch = doc.sanitized[k]
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            term = doc.sanitized[j:k + 1]
                            break
                    k += 1
            sites.append({
                "line": doc.char_line(pos),
                "kind": "term",
                "target": term,
                "context": doc.san_lines[doc.char_line(pos) - 1].strip()[:120],
            })
    lines = len({s["line"] for s in sites})
    wrapper_theorems = []
    term_sites = [s for s in sites if s["kind"] == "term"]
    for t in conjunct_inventory(doc, ns):
        if t["is_restatement"]:
            wrapper_theorems.append({
                "name": t["name"],
                "line": t["start_line"],
                "restates": t["restates"],
            })
    return {
        "total_sites": len(sites),
        "distinct_lines": lines,
        "restatement_site_count": sum(1 for s in sites if s["kind"] == "restatement"),
        "term_site_count": len(term_sites),
        "sites": sites,
        "wrapper_theorems": wrapper_theorems,
        "term_sites": term_sites,
    }


# --------------------------------------------------------------------------
# 3. mathlib shadow detection (typed refusals only)
# --------------------------------------------------------------------------

_DECL = (r"(?:@\[[^\]]*\]\s*)?(?:noncomputable\s+|unsafe\s+|private\s+|protected\s+|scoped\s+|local\s+)*"
         r"(?:def|theorem|lemma|structure|class|inductive|abbrev|axiom|opaque|instance)\b")


def shadow_check(doc, entries):
    """For each curated name, report lexical facts + a typed refusal.

    entries: list of dicts with keys 'short_name' (required), 'namespace'
    (optional dotted prefix), 'mathlib', 'why'.
    Never emits a pass: every verdict is INCONCLUSIVE or COULD-NOT-LOOK.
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
            # find declared name after keyword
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
                "shadows the Mathlib name without full name resolution."
            ),
        })
    return out


# --------------------------------------------------------------------------
# 4. degeneracy heuristics (candidates, never proof)
# --------------------------------------------------------------------------

_FUN_TRUE = re.compile(r"^fun\s+.*=>\s*True\s*$", re.S)


def degeneracy_candidates(doc):
    """Return a list of candidate degeneracies, each with kind/line/name/text."""
    cands = []
    for d in doc.decls:
        body = strip_outer_parens(d.body_san).strip()
        if body == "True":
            cands.append(_cand("predicate-is-True", d, "body is literally 'True'"))
        elif _FUN_TRUE.match(body):
            cands.append(_cand("predicate-fun-True", d, "body is 'fun _ => True'"))
        if (d.kind in ("structure", "class") and ":" not in d.body_san
                and "extends" not in doc.sanitized[d.start_char:d.end_char]):
            cands.append(_cand("empty-structure", d, "no fields (no ':' in body)"))
        # uninhabited carrier via result type / body
        for pat in ("Empty", "PEmpty", "Fin 0"):
            if re.search(r"\b" + re.escape(pat) + r"\b", d.type_san + " " + d.body_san):
                # only flag when it looks like a carrier (heuristic: type mentions it)
                if re.search(r"\b" + re.escape(pat) + r"\b", d.type_san):
                    cands.append(_cand("uninhabited-carrier", d, "type mentions " + pat))
    # whole-text probes: empty quantifier, False hypothesis, True conclusion
    probes = [
        ("empty-quantifier", r"\u2200[^,]*:\s*(Empty|PEmpty|Fin\s*0)\b", "forall over Empty/PEmpty/Fin 0"),
        ("false-hypothesis", r"(False\s*\u2192|\([^)]*:\s*False\)|:\s*False\b)", "literal False hypothesis"),
        ("true-conclusion", r"(\u2192\s*True\b|:\s*True\b|:=\s*True\b)", "literal True conclusion"),
    ]
    for label, pat, note in probes:
        for i, line in enumerate(doc.san_lines, 1):
            for m in re.finditer(pat, line):
                cands.append({
                    "kind": label,
                    "line": i,
                    "name": None,
                    "note": note,
                    "text": line.strip()[:120],
                })
    return cands


def _cand(kind, d, note):
    return {
        "kind": kind,
        "line": d.start,
        "name": d.name,
        "keyword": d.keyword,
        "note": note,
        "text": d.body_san.strip()[:120],
    }


# --------------------------------------------------------------------------
# 5. escape / option inventory
# --------------------------------------------------------------------------

_ESCAPES = [
    ("#eval", r"#eval\b"),
    ("run_cmd", r"\brun_cmd\b"),
    ("elab", r"\belab\b"),
    ("elab_rules", r"\belab_rules\b"),
    ("macro", r"\bmacro\b"),
    ("syntax", r"\bsyntax\b"),
    ("initialize", r"\binitialize\b"),
    ("native_decide", r"\bnative_decide\b"),
    ("unsafe", r"\bunsafe\b"),
    ("implemented_by", r"\bimplemented_by\b"),
    ("extern", r"\bextern\b"),
    ("axiom", r"\baxiom\b"),
    ("opaque", r"\bopaque\b"),
    ("partial", r"\bpartial\b"),
    ("sorry", r"\bsorry\b"),
]


def escape_inventory(doc):
    """Count escape constructs and every distinct set_option with its value."""
    counts = {}
    sites = {}
    for name, pat in _ESCAPES:
        rx = re.compile(pat)
        n = 0
        locs = []
        for i, line in enumerate(doc.san_lines, 1):
            for m in rx.finditer(line):
                n += 1
                locs.append(i)
        counts[name] = n
        sites[name] = locs
    counts["partial_substring"] = doc.sanitized.count("partial")
    set_options = Counter()
    for i, line in enumerate(doc.san_lines, 1):
        s = line.strip()
        if not re.match(r"^set_option\b", s):
            continue
        m = re.match(r"^set_option\s+(\S+)\s+(\S+)", s)
        if m:
            set_options[(m.group(1), m.group(2) or "")] += 1
    distinct = [{"option": k[0], "value": k[1], "count": v}
                for k, v in sorted(set_options.items(), key=lambda kv: -kv[1])]
    return {
        "counts": counts,
        "sites": sites,
        "set_option_total": sum(set_options.values()),
        "set_option_distinct": distinct,
    }


# --------------------------------------------------------------------------
# 5b. sorry-by-kind (attribute/modifier aware)
# --------------------------------------------------------------------------

def sorry_by_kind(doc):
    buckets = Counter()
    SORRY = re.compile(r"\bsorry\b")
    for ln, line in enumerate(doc.san_lines, 1):
        if not SORRY.search(line):
            continue
        owner = None
        for d in doc.decls:
            if d.start <= ln <= d.end:
                owner = d
                break
        buckets[owner.keyword if owner else "UNASSIGNED"] += 1
    return dict(sorted(buckets.items()))


# --------------------------------------------------------------------------
# 5c. Classical.epsilon inventory
# --------------------------------------------------------------------------

def epsilon_inventory(doc):
    out = []
    for m in re.finditer(r"Classical\.epsilon", doc.sanitized):
        pos = m.end()
        while pos < len(doc.sanitized) and doc.sanitized[pos] in " \t":
            pos += 1
        line = doc.char_line(pos)
        rest = doc.sanitized[pos:doc.char_offset(line)] if line <= doc.total_lines else ""
        if pos < len(doc.sanitized) and doc.sanitized[pos] == "(":
            depth = 0
            k = pos
            pred = ""
            while k < len(doc.sanitized):
                ch = doc.sanitized[k]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        pred = doc.sanitized[pos:k + 1]
                        break
                k += 1
            kind = "paren"
        else:
            tail = doc.san_lines[line - 1][doc.san_lines[line - 1].find("Classical.epsilon"):] \
                if "Classical.epsilon" in doc.san_lines[line - 1] else ""
            pred = tail[len("Classical.epsilon"):].strip()[:160]
            if pred.startswith("fun"):
                kind = "fun"
            elif re.match(r"^[\w.]+", pred):
                kind = "ident"
            else:
                kind = "other"
        out.append({
            "line": doc.char_line(m.start()),
            "kind": kind,
            "predicate": pred[:200],
        })
    return out


# --------------------------------------------------------------------------
# 5d. _root_. inventory
# --------------------------------------------------------------------------

_ROOT_DECL = re.compile(r"^(?:@\[[^\]]*\]\s*)?(?:noncomputable\s+)?(theorem|abbrev|def|structure|class|inductive|instance|axiom|opaque|lemma)\s+_root_\.")


def root_inventory(doc):
    declaring = []
    opening = []
    referencing = []
    for i, line in enumerate(doc.san_lines, 1):
        s = line.strip()
        for m in re.finditer(r"_root_\.", s):
            if _ROOT_DECL.match(s):
                declaring.append({"line": i, "text": s[:100]})
            elif re.match(r"^open\s+_root_\.", s):
                opening.append({"line": i, "text": s[:100]})
            else:
                referencing.append({"line": i, "text": s[:100]})
    return {
        "total": len(declaring) + len(opening) + len(referencing),
        "declaring": declaring,
        "open": opening,
        "referencing": referencing,
    }


# --------------------------------------------------------------------------
# 6. coverage accounting (a number)
# --------------------------------------------------------------------------

def coverage(doc, conjuncts, escape_sites, epsilon, root, degeneracy):
    total = doc.total_lines
    touched = set()
    # Results theorem statement lines
    for t in conjuncts:
        for ln in range(t["start_line"], t["end_line"] + 1):
            touched.add(ln)
        for c in t["conjuncts"]:
            for ln in range(c["start_line"], c["end_line"] + 1):
                touched.add(ln)
    # declaration start lines (manifest headers)
    for d in doc.decls:
        touched.add(d.start)
    # escape / option / epsilon / root / degeneracy site lines
    for name, locs in escape_sites.items():
        for ln in locs:
            touched.add(ln)
    for e in epsilon:
        touched.add(e["line"])
    for r in root["declaring"] + root["open"] + root["referencing"]:
        touched.add(r["line"])
    for c in degeneracy:
        touched.add(c["line"])
    touched.discard(total + 1)
    touched = {ln for ln in touched if 1 <= ln <= total}
    untouched = total - len(touched)
    total_conj = sum(t["conjunct_count"] for t in conjuncts)
    classified = 0
    refused = 0
    for t in conjuncts:
        for c in t["conjuncts"]:
            if c["classification"] == "UNPARSED":
                refused += 1
            else:
                classified += 1
    return {
        "lines_total": total,
        "lines_touched": len(touched),
        "lines_untouched": untouched,
        "coverage_percent": round(100.0 * len(touched) / total, 2),
        "conjuncts_total": total_conj,
        "conjuncts_classified": classified,
        "conjuncts_refused": refused,
    }


# --------------------------------------------------------------------------
# regression: reproduce the hand audit's quoted declaration lines
# --------------------------------------------------------------------------

REGRESSION = [
    ("normalizedHaar", 81),
    ("Ramanujan", 23632),
    ("RiemannHypothesis", 23778),
    ("Functorial", 25200),
    ("SectionConjecture", 29499),
    ("GrothendieckConjecture", 35887),
]


def regression_check(doc):
    by_name = {}
    for d in doc.decls:
        by_name.setdefault(d.name, []).append(d.start)
    out = []
    for name, expected in REGRESSION:
        got = by_name.get(name, [])
        out.append({
            "name": name,
            "expected_line": expected,
            "actual_lines": got,
            "match": expected in got,
        })
    return out
