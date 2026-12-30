"""General formal-claim detectors for Lean 4 projects.

Four detector families, each resolution-free by construction:

1. "restatement"       -- a theorem whose statement is not the claim it is
   named for: type_of% wrappers, statements that merely echo a hypothesis
   in the proof term, statements that are another declaration's type.
2. "bundled_hypothesis" -- a Prop definition whose body packages a
   conjunction or an existential (the "bundled-Prop pattern") used as a
   hypothesis or asserted as a conclusion.
3. "vacuity"           -- empty quantifiers, empty carriers, tautological
   conjuncts, False hypotheses, True conclusions.
4. "escape_hatch"      -- sorry, axiom, native_decide, unsafe,
   skipKernelTC, Classical.epsilon used as an assertion, and the softer
   options (partial, implemented_by, opaque).

Every finding is either

* DETECTED      -- a mechanical, local fact (file, line, evidence text);
* INCONCLUSIVE  -- the detector looked and could not decide;
* COULD-NOT-LOOK -- the detector had no input to look at.

Refusals are first-class output. The tool never emits a "pass" and never
asserts that a statement is faithful, vacuous, or proved.
"""

import re

# ------------------------------------------------------------------ verdicts

DETECTED = "DETECTED"
INCONCLUSIVE = "INCONCLUSIVE"
COULD_NOT_LOOK = "COULD-NOT-LOOK"

# -------------------------------------------------------------- logical ops

AND = "\u2227"
IMPL = "\u2192"
EXISTS = "\u2203"
FORALL = "\u2200"

IDENT_RE = re.compile(r"[^\W\d][\w']*")
TYPEOF_RE = re.compile(r"^type_of%\s*@\s*([\w.]+)$")
EMPTY_CARRIERS = ("Empty", "PEmpty", "Fin 0", "False")


def _f(detector, kind, verdict, severity, path, line, decl, evidence, detail, reason):
    """Build one finding record."""
    return {
        "detector": detector,
        "kind": kind,
        "verdict": verdict,
        "severity": severity,
        "file": path,
        "line": line,
        "decl": decl,
        "evidence": (evidence or "")[:240],
        "detail": detail,
        "reason": reason,
    }


# ------------------------------------------------------------------- lexing

def _skip_ws(t, i):
    while i < len(t) and t[i].isspace():
        i += 1
    return i


def _skip_balanced(t, i):
    """Skip a bracketed group starting at *i*; return the index after it."""
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = [t[i]]
    i += 1
    while i < len(t) and stack:
        c = t[i]
        if c in "([{":
            stack.append(c)
        elif c in ")]}":
            if stack and stack[-1] == pairs.get(c):
                stack.pop()
            else:
                return i
        i += 1
    return i


def binder_body_start(t, i):
    """Index where the body of the forall-binder starting at t[i] begins.

    t[i] is the position of a U+2200. Binder regions are treated as opaque
    by the splitter so that a logical-and inside a binder *type*
    (forall x : A and B, P x) is never mistaken for a top-level conjunct.
    The scan is lexical; it does not model Lean's binder precedences, so
    exotic binder lists may be split imperfectly -- the detectors that
    depend on it emit INCONCLUSIVE rather than guessing.
    """
    n = len(t)
    j = i + 1
    while True:
        j = _skip_ws(t, j)
        if j >= n:
            return n
        c = t[j]
        comma = None
        if c == "(":
            j = _skip_balanced(t, j)
        else:
            m = IDENT_RE.match(t, j)
            if not m:
                return j
            j = m.end()
            j2 = _skip_ws(t, j)
            typed = j2 < n and t[j2] == ":"
            k = j2 + 1 if typed else j
            depth = 0
            while k < n:
                ch = t[k]
                if ch in "([{":
                    depth += 1
                elif ch in ")]}":
                    depth -= 1
                elif ch == "," and depth == 0:
                    break
                k += 1
            if k >= n:
                return n
            comma = k
            j = k
        if comma is None:
            p = _skip_ws(t, j)
            if p < n and t[p] == ",":
                q = _skip_ws(t, p + 1)
                m2 = IDENT_RE.match(t, q)
                if m2:
                    r = _skip_ws(t, m2.end())
                    if r < n and t[r] == ":":
                        j = p + 1
                        continue
                return p + 1
            if p < n and (t[p] == "(" or IDENT_RE.match(t, p)):
                continue
            return j
        p = _skip_ws(t, comma + 1)
        m2 = IDENT_RE.match(t, p)
        if m2:
            r = _skip_ws(t, m2.end())
            if r < n and t[r] == ":":
                j = comma + 1
                continue
        return comma + 1


def split_segments(text, seps):
    """Split *text* at bracket-depth-0 occurrences of any separator in *seps*.

    Binder regions introduced by U+2200 are opaque. Returns a list of
    (start, end, sep_after) triples covering the whole text.
    """
    segs = []
    n = len(text)
    stack = []
    start = 0
    i = 0
    binder_end = 0
    while i < n:
        c = text[i]
        if c in "([{":
            stack.append(c)
            i += 1
            continue
        if c in ")]}":
            if stack:
                stack.pop()
            i += 1
            continue
        if not stack:
            if i >= binder_end and text.startswith(FORALL, i) and (
                    i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
                binder_end = binder_body_start(text, i)
                i = max(binder_end, i + 1)
                continue
            if i >= binder_end:
                hit = None
                for s in seps:
                    if text.startswith(s, i):
                        hit = s
                        break
                if hit is not None:
                    segs.append((start, i, hit))
                    i += len(hit)
                    start = i
                    continue
        i += 1
    segs.append((start, n, None))
    return segs


def statement_of(doc, d):
    """The statement (type ascription) text of a declaration."""
    if d.sig_char < 0:
        return ""
    return doc.sanitized[d.sig_char:d.type_end_char].strip()


def body_of(doc, d):
    """The proof/body text of a declaration."""
    return doc.sanitized[d.body_char:d.end_char]


def header_of(doc, d):
    """Everything from the declaration keyword to the end of the type ascription."""
    return doc.sanitized[d.start_char:d.type_end_char]


def binder_region_of(doc, d):
    """The declaration header up to (not including) the type ascription colon.

    This is where a theorem's hypotheses live: "theorem foo (h : P) : Q" has
    the hypothesis in the binder region and only "Q" in the type ascription.
    """
    if d.sig_char < 0:
        return ""
    return doc.sanitized[d.start_char:d.sig_char]


def conjuncts_of(text):
    """Split a statement into top-level conjuncts (U+2227)."""
    segs = split_segments(text, [AND])
    out = []
    for (s, e, _sep) in segs:
        out.append(text[s:e].strip())
    return [c for c in out if c]


def implication_split(text):
    """Split a statement into (antecedent, conclusion) at the first top-level
    U+2192. Lean is right-associative, so the first arrow is the outermost."""
    segs = split_segments(text, [IMPL])
    if segs[0][2] is None:
        return "", text.strip()
    cut = segs[0][1] + len(segs[0][2])
    return text[:segs[0][1]].strip(), text[cut:].strip()


def binder_types(text):
    """Types of the parenthesised binders in a declaration header.

    "theorem foo (h : P and Q) : R" yields ["P and Q"].
    """
    out = []
    for m in re.finditer(r"\(([^()]*)\)", text):
        inner = m.group(1)
        idx = inner.find(":")
        if idx >= 0:
            out.append(inner[idx + 1:].strip())
    return out


def binder_names(text):
    """Identifiers used as binder names (the name immediately left of a ':')."""
    names = set()
    for m in re.finditer(r"([^\W\d][\w']*)\s*:(?!=)", text):
        names.add(m.group(1))
    for m in re.finditer(r"\(([^():]*):", text):
        nm = re.search(r"([^\W\d][\w']*)\s*$", m.group(1))
        if nm:
            names.add(nm.group(1))
    return names


def norm(text):
    """Whitespace-insensitive normalisation used for tautology comparison."""
    return re.sub(r"\s+", " ", text).strip()


def strip_outer_parens(text):
    """Remove redundant outer parentheses from a conjunct."""
    s = text.strip()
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
        if not ok:
            break
        s = s[1:-1].strip()
    return s


def word_present(text, name):
    """True if *name* occurs in *text* as a whole identifier."""
    if not name:
        return False
    return re.search(r"(?<![\w'.])" + re.escape(name) + r"(?![\w'])", text) is not None


def enclosing_decl(doc, line):
    """The declaration whose line range covers *line* (or None)."""
    for d in doc.decls:
        if d.start <= line <= d.end:
            return d
    return None


# =====================================================================
# 1. restatement
# =====================================================================

_PROOF_TACTIC_RE = re.compile(
    r"^\s*(exact|apply|assumption|rfl|trivial)\b\s*(.*)$", re.M)


def _tactic_lines(body):
    """(keyword, rest) for each tactic-looking line of a proof body.

    A tactic-looking line starts with a lowercase identifier. This is how the
    proof shape is counted: a body with several such lines is not a
    single-term proof, whatever its first line looks like.
    """
    out = []
    for line in body.split("\n"):
        s = line.strip()
        if not s or s == "by":
            continue
        m = re.match(r"^([a-z_][\w']*)\b(.*)$", s)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def detect_restatement(doc, path, known_names=None):
    """Detect theorems whose statement is not the claim they are named for."""
    known = set(known_names or ())
    known.update(d.name for d in doc.decls)
    out = []
    for d in doc.decls:
        if d.kind not in ("theorem", "lemma"):
            continue
        stmt = statement_of(doc, d)
        conj = conjuncts_of(stmt)
        labels = []
        for c in conj:
            m = TYPEOF_RE.match(norm(strip_outer_parens(c)))
            labels.append(m.group(1) if m else None)
        if conj and all(l is not None for l in labels):
            out.append(_f(
                "restatement", "TYPE_OF_WRAPPER", DETECTED, "high", path, d.start, d.name,
                stmt,
                "the statement is a conjunction of type_of% wrappers: "
                + ", ".join(labels),
                "a type_of% wrapper states the type of other declarations and "
                "carries no mathematics of its own"))
        elif any(l is not None for l in labels):
            out.append(_f(
                "restatement", "TYPE_OF_RESTATEMENT_CONJUNCT", DETECTED, "medium",
                path, d.start, d.name, stmt,
                "the statement contains a type_of% conjunct: "
                + ", ".join(l for l in labels if l),
                "this conjunct restates another declaration rather than "
                "asserting a new claim"))
        if len(conj) == 1 and IMPL not in stmt and FORALL not in stmt:
            only = norm(strip_outer_parens(conj[0]))
            if IDENT_RE.fullmatch(only) and only in known:
                out.append(_f(
                    "restatement", "STATEMENT_MIRRORS_DECL", DETECTED, "medium",
                    path, d.start, d.name, stmt,
                    "the whole statement is the name of another declaration: " + only,
                    "the statement is that declaration's type, so the theorem "
                    "restates it"))
        body = body_of(doc, d)
        if norm(body).startswith("sorry"):
            continue
        bn = binder_names(header_of(doc, d))
        tl = _tactic_lines(body)
        target = None
        if len(tl) == 1 and tl[0][0] in ("exact", "apply", "assumption", "rfl", "trivial"):
            kw, rest = tl[0]
            m = re.match(r"([\w.]+)", rest.strip())
            target = (kw, m.group(1) if m else None)
        elif len(tl) == 1 and not body.strip().startswith("by"):
            m = re.match(r"([\w.]+)\s*$", body.strip())
            if m:
                target = ("term", m.group(1))
        if target is not None:
            kw, name = target
            if name and name in bn:
                out.append(_f(
                    "restatement", "PROOF_ECHO", DETECTED, "high", path, d.start,
                    d.name, (body.strip() or stmt)[:160],
                    "the proof is a single %s of the hypothesis %r" % (kw, name),
                    "the proof term is one of the statement's own hypotheses, so "
                    "the theorem adds nothing to it"))
            elif name and name in known:
                out.append(_f(
                    "restatement", "SINGLE_TERM_PROOF", DETECTED, "low", path,
                    d.start, d.name, (body.strip() or stmt)[:160],
                    "the proof is a single term (%s %s)" % (kw, name),
                    "a one-term proof may still be a real proof (e.g. by "
                    "definition); this is a reading prompt, not a defect"))
            else:
                out.append(_f(
                    "restatement", "SINGLE_TERM_PROOF", INCONCLUSIVE, "low", path,
                    d.start, d.name, (body.strip() or stmt)[:160],
                    "the proof is a single %s term" % kw,
                    "the term cannot be resolved here, so whether it replays a "
                    "hypothesis cannot be decided"))
    return out


# =====================================================================
# 2. bundled hypotheses
# =====================================================================

def prop_definitions(docs):
    """Collect Prop-valued definitions across a project.

    *docs* is a list of (path, doc) pairs. Returns {name: [entry, ...]} where
    each entry carries the defining file, line, body text and a bundle score.
    """
    props = {}
    for path, doc in docs:
        for d in doc.decls:
            if d.kind not in ("def", "abbrev", "opaque"):
                continue
            t = (d.type_san or "").strip()
            if t != "Prop" and not t.endswith(" Prop"):
                continue
            body = (d.body_san or "").strip()
            top_ands = len(conjuncts_of(body))
            ands = body.count(AND)
            exs = body.count(EXISTS)
            if top_ands > 1:
                tier = "conjunction"
            elif exs > 0:
                tier = "existential"
            elif ands > 0:
                tier = "conjunction"
            else:
                tier = "plain"
            props.setdefault(d.name, []).append({
                "name": d.name,
                "file": path,
                "line": d.start,
                "body": body,
                "conjuncts": ands,
                "top_level_conjuncts": top_ands,
                "existentials": exs,
                "tier": tier,
                "bundled": tier != "plain",
            })
    return props


def detect_bundled_hypothesis(doc, path, props):
    """Detect hypotheses that package the conclusion, and bundled assertions."""
    out = []
    ambiguous = set()
    for d in doc.decls:
        if d.kind not in ("theorem", "lemma"):
            continue
        stmt = statement_of(doc, d)
        binders = binder_region_of(doc, d)
        antecedent, conclusion = implication_split(stmt)
        hyp_text = (binders + " " + antecedent)
        for name, entries in props.items():
            hit_entries = [e for e in entries if e["bundled"]]
            if not hit_entries:
                continue
            in_hyp = word_present(hyp_text, name)
            in_conc = word_present(conclusion, name)
            if not (in_hyp or in_conc):
                continue
            if len(entries) > 1:
                ambiguous.add(name)
            e = hit_entries[0]
            body = e["body"]
            strong = e["tier"] == "conjunction"
            sev = "high" if strong else "medium"
            detail = ("definition %s := %s (tier=%s, conjuncts=%d, existentials=%d)"
                      % (name, body[:160], e["tier"], e["conjuncts"], e["existentials"]))
            if in_hyp:
                out.append(_f(
                    "bundled_hypothesis", "BUNDLED_HYPOTHESIS", DETECTED, sev,
                    path, d.start, d.name, (hyp_text.strip() or stmt)[:160],
                    "hypothesis %s is a bundled Prop definition; %s" % (name, detail),
                    "the hypothesis hides the content of a definition behind a "
                    "name; a reader who does not open the definition under-reads "
                    "the strength of the hypothesis"))
            if in_conc:
                out.append(_f(
                    "bundled_hypothesis", "BUNDLED_ASSERTION", DETECTED, sev,
                    path, d.start, d.name, stmt[:160],
                    "conclusion asserts the bundled Prop %s; %s" % (name, detail),
                    "asserting the bundle asserts everything packaged inside it"))
        blobs = []
        for bt in binder_types(binders):
            parts = conjuncts_of(bt)
            if len(parts) > 1:
                blobs.append(parts)
        parts = conjuncts_of(antecedent)
        if len(parts) > 1:
            blobs.append(parts)
        for parts in blobs:
            out.append(_f(
                "bundled_hypothesis", "CONJUNCTED_HYPOTHESIS", DETECTED, "medium",
                path, d.start, d.name, (binders.strip() + " " + antecedent.strip())[:160],
                "one hypothesis is an unnamed conjunction of: "
                + " | ".join(c[:60] for c in parts),
                "the hypothesis packages several obligations in one blob; "
                "each conjunct must be read separately"))
    for name in sorted(ambiguous):
        out.append(_f(
            "bundled_hypothesis", "BUNDLE_NAME_AMBIGUOUS", INCONCLUSIVE, "medium",
            path, 0, name, name,
            "the name %s is declared more than once in the project" % name,
            "which declaration a use refers to cannot be decided without name "
            "resolution"))
    for name, entries in props.items():
        for e in entries:
            if not e["bundled"]:
                continue
            out.append(_f(
                "bundled_hypothesis", "BUNDLE_STRENGTH_UNRESOLVED", INCONCLUSIVE,
                "low", e["file"], e["line"], name, e["body"][:160],
                "the bundle %s could not be checked for non-triviality" % name,
                "whether the packaged content is inhabited or self-consistent "
                "requires elaboration, which this tool does not perform"))
            break
    return out


# =====================================================================
# 3. vacuity
# =====================================================================

_EMPTY_QUANT_RE = re.compile(
    r"(?<![\w'])" + FORALL + r"\s+[^,()]*?\s*:\s*\(?\s*(Empty|PEmpty|Fin\s*0)\b")


def detect_vacuity(doc, path):
    """Detect empty quantifiers, empty carriers and tautological statements."""
    out = []
    empty_structures = []
    for d in doc.decls:
        if d.kind in ("structure", "class"):
            span = doc.sanitized[d.start_char:d.end_char]
            body = d.body_san
            if ":" not in body and "extends" not in span:
                empty_structures.append(d.name)
                out.append(_f(
                    "vacuity", "EMPTY_STRUCTURE", DETECTED, "medium", path, d.start,
                    d.name, body[:120] or span[:120],
                    "the structure/class %s has no fields" % d.name,
                    "a structure with no fields has exactly one inhabitant and "
                    "its fields cannot constrain anything"))
    for d in doc.decls:
        if d.kind not in ("theorem", "lemma"):
            continue
        stmt = statement_of(doc, d)
        if not stmt:
            continue
        antecedent, conclusion = implication_split(stmt)
        conj = conjuncts_of(stmt)
        seen = {}
        for c in conj:
            k = norm(c)
            seen[k] = seen.get(k, 0) + 1
        for k, n in sorted(seen.items()):
            if n > 1:
                out.append(_f(
                    "vacuity", "TAUTOLOGICAL_CONJUNCT", DETECTED, "medium", path,
                    d.start, d.name, stmt[:160],
                    "the conjunct %r occurs %d times in one statement" % (k[:60], n),
                    "a repeated conjunct adds nothing to the conjunction"))
            if k == "True":
                out.append(_f(
                    "vacuity", "TRUE_CONJUNCT", DETECTED, "low", path, d.start,
                    d.name, stmt[:160],
                    "the statement has a literal True conjunct",
                    "a True conjunct contributes no obligation"))
        if re.search(r"(?<![\w'])False(?![\w'])", antecedent or ""):
            out.append(_f(
                "vacuity", "FALSE_HYPOTHESIS", DETECTED, "high", path, d.start,
                d.name, stmt[:160],
                "the antecedent contains a literal False",
                "an implication with a False antecedent holds for every "
                "conclusion: the statement asserts nothing"))
        if norm(conclusion) == "True":
            out.append(_f(
                "vacuity", "TRUE_CONCLUSION", DETECTED, "medium", path, d.start,
                d.name, stmt[:160],
                "the conclusion is literally True",
                "the conclusion asserts nothing"))
        header = header_of(doc, d)
        for m in _EMPTY_QUANT_RE.finditer(header):
            out.append(_f(
                "vacuity", "EMPTY_QUANTIFIER", DETECTED, "high", path, d.start,
                d.name, header[:160],
                "quantifies over the empty type %s" % m.group(1),
                "a quantifier over an empty carrier is satisfied for every "
                "instance: the statement is vacuous"))
        for bt in binder_types(binder_region_of(doc, d)):
            for carrier in ("Empty", "PEmpty", "Fin 0"):
                if re.search(r"(?<![\w'.])" + re.escape(carrier) + r"(?![\w])", bt):
                    out.append(_f(
                        "vacuity", "EMPTY_BINDER_TYPE", DETECTED, "high", path,
                        d.start, d.name, header[:160],
                        "a binder has the empty type %s" % carrier,
                        "a hypothesis ranging over an empty type is satisfied "
                        "for every instance: the statement is vacuous"))
        for carrier in EMPTY_CARRIERS:
            if carrier == "False":
                continue
            if re.search(r"(?<![\w'.])" + re.escape(carrier) + r"(?![\w])",
                         antecedent or ""):
                out.append(_f(
                    "vacuity", "EMPTY_CARRIER_HYPOTHESIS", DETECTED, "medium", path,
                    d.start, d.name, stmt[:160],
                    "the hypothesis mentions the empty carrier %s" % carrier,
                    "the hypothesis ranges over an empty type"))
        for m in re.finditer(r"(?<![\w'])" + FORALL + r"\s+[\w']+\s*:\s*([\w.]+)", header):
            ty = m.group(1)
            if ty in empty_structures or ty in EMPTY_CARRIERS:
                continue
            out.append(_f(
                "vacuity", "CARRIER_EMPTYNESS_UNKNOWN", INCONCLUSIVE, "low", path,
                d.start, d.name, stmt[:160],
                "quantifies over %s, whose emptiness was not determined" % ty,
                "whether the carrier has an inhabitant depends on its fields; "
                "this tool does not elaborate, so no verdict is possible"))
    return out


# =====================================================================
# 4. escape hatches
# =====================================================================

ESCAPE_PATTERNS = [
    ("SORRY", r"\bsorry\b", "high",
     "an unproved placeholder; the declaration is a statement, not a proof"),
    ("NATIVE_DECIDE", r"\bnative_decide\b", "high",
     "decides a goal with the compiled kernel; the kernel does not check it"),
    ("UNSAFE", r"\bunsafe\b", "high",
     "unsafe code may be inconsistent with the kernel's model"),
    ("IMPLEMENTED_BY", r"\bimplemented_by\b", "medium",
     "an axiom-backed implementation override"),
    ("PARTIAL", r"\bpartial\b", "medium",
     "a partial definition with unspecified behaviour"),
    ("OPAQUE", r"\bopaque\b", "low",
     "an opaque definition is irreducible by unfolding"),
]


def epsilon_sites(doc):
    """Every Classical.epsilon site with its predicate text."""
    out = []
    for m in re.finditer(r"Classical\.epsilon", doc.sanitized):
        pos = m.end()
        while pos < len(doc.sanitized) and doc.sanitized[pos] in " \t":
            pos += 1
        line = doc.char_line(m.start())
        rest = doc.sanitized[pos:]
        if rest.startswith("("):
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
            mm = re.match(r"([\w.]+)", rest)
            if mm:
                pred = mm.group(1)
                kind = "ident"
            else:
                pred = rest[:160]
                kind = "other"
        out.append({"line": line, "kind": kind, "predicate": pred[:200]})
    return out


def epsilon_result_used(doc, witness):
    """Line where the epsilon-witness name is used inside a statement."""
    if not witness:
        return None
    for d in doc.decls:
        if d.kind not in ("theorem", "lemma"):
            continue
        stmt = statement_of(doc, d)
        if not stmt:
            continue
        if re.search(r"(?<![\w'.])" + re.escape(witness) + r"(?![\w'])", stmt):
            return d.start
    return None


def detect_escape_hatches(doc, path):
    """Detect escape hatches and audit-relevant options."""
    out = []
    for d in doc.decls:
        if d.kind == "axiom":
            out.append(_f(
                "escape_hatch", "AXIOM_DECL", DETECTED, "high", path, d.start,
                d.name, doc.sanitized[d.start_char:d.end_char].strip()[:160],
                "the project declares the axiom %s" % d.name,
                "an axiom is assumed, not proved"))
    for kind, pat, sev, why in ESCAPE_PATTERNS:
        rx = re.compile(pat)
        for i, line in enumerate(doc.san_lines, 1):
            if not rx.search(line):
                continue
            owner = enclosing_decl(doc, i)
            out.append(_f(
                "escape_hatch", kind, DETECTED, sev, path, i,
                owner.name if owner else None, line.strip()[:160],
                "%s at line %d%s" % (kind.lower().replace("_", " "), i,
                                    (" in %s" % owner.name) if owner else ""),
                why))
    for i, line in enumerate(doc.san_lines, 1):
        s = line.strip()
        if not s.startswith("set_option"):
            continue
        m = re.match(r"set_option\s+(\S+)\s+(\S+)", s)
        if not m:
            continue
        opt, val = m.group(1), m.group(2)
        if "skipKernelTC" in opt:
            if val.lower() == "true":
                out.append(_f(
                    "escape_hatch", "SKIP_KERNEL_TC", DETECTED, "high", path, i,
                    None, s[:160],
                    "the kernel type checker is disabled at line %d" % i,
                    "with skipKernelTC the kernel does not re-check the "
                    "elaboration, so the proof is not kernel-verified"))
            else:
                out.append(_f(
                    "escape_hatch", "SKIP_KERNEL_TC_DISABLED", DETECTED, "info",
                    path, i, None, s[:160],
                    "skipKernelTC is explicitly set to %s" % val,
                    "recorded for completeness; this setting does not weaken the "
                    "proof"))
        if opt in ("maxHeartbeats", "maxRecDepth"):
            out.append(_f(
                "escape_hatch", "RESOURCE_OPTION", DETECTED, "info", path, i,
                None, s[:160],
                "%s %s" % (opt, val),
                "a resource limit; recorded because it marks a heavy proof"))
    for site in epsilon_sites(doc):
        owner = enclosing_decl(doc, site["line"])
        witness = owner.name if owner else None
        out.append(_f(
            "escape_hatch", "EPSILON_WITNESS", DETECTED, "medium", path,
            site["line"], witness, site["predicate"][:160],
            "Classical.epsilon is used here (predicate: %s)" % site["predicate"][:80],
            "Classical.epsilon returns some element satisfying the predicate if "
            "one exists and an arbitrary element otherwise; it does not prove "
            "the predicate"))
        used = epsilon_result_used(doc, witness)
        if used:
            out.append(_f(
                "escape_hatch", "EPSILON_AS_ASSERTION", DETECTED, "high", path,
                site["line"], witness, site["predicate"][:160],
                "the epsilon-witness %s appears in a statement at line %d"
                % (witness, used),
                "the statement assumes the epsilon-witness satisfies its "
                "predicate; the epsilon call itself does not establish that"))
        out.append(_f(
            "escape_hatch", "EPSILON_PREDICATE_UNRESOLVED", INCONCLUSIVE, "low",
            path, site["line"], witness, site["predicate"][:160],
            "the predicate of the epsilon-witness could not be checked",
            "whether the chosen element satisfies the predicate needs "
            "elaboration; this tool does not perform it"))
    return out
