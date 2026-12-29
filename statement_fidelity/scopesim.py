"""Optional scope simulator, scored against names-Results.txt.

This module exists to demonstrate -- with a score, never an assertion -- that
textual scope tracking cannot recover the challenge file's fully-qualified
names. It is an experiment, not a feature the tool relies on.
"""

import re
from collections import defaultdict

from .parser import KW_RE, strip_attr_prefix

IDENT = re.compile(r"[^\W\d][\w']*")
_PROOF = re.compile(r"\._proof_\d+$")


def load_ground_truth(path):
    names = [ln.strip() for ln in open(path, encoding="utf-8") if ln.strip()]
    proof = [n for n in names if _PROOF.search(n)]
    base = sorted(set(_PROOF.sub("", n) for n in proof))
    nonproof = [n for n in names if not _PROOF.search(n)]
    results = [n for n in names if n.startswith("Results.")]
    return {"names": names, "proof": proof, "base": base,
            "nonproof": nonproof, "results": results}


def short_of(fqn):
    return fqn.rsplit(".", 1)[-1]


def match_split(doc, base_fqns):
    by_name = defaultdict(list)
    for d in doc.decls:
        by_name[d.name].append(d.start)
    unambiguous = {}
    ambiguous = []
    no_match = []
    for fqn in base_fqns:
        short = short_of(fqn)
        hits = by_name.get(short, [])
        if len(hits) == 1:
            unambiguous[fqn] = hits[0]
        elif len(hits) > 1:
            ambiguous.append(fqn)
        else:
            no_match.append(fqn)
    return {
        "unambiguous": len(unambiguous),
        "ambiguous": len(ambiguous),
        "no_match": len(no_match),
        "_map": unambiguous,
        "ambiguous_list": ambiguous,
        "no_match_list": no_match,
    }


def _simulate(doc, rule):
    preds = {}
    ns_stack = []
    for ln in doc.command_lines:
        st = doc._stripped(ln)
        s = strip_attr_prefix(st)
        if s.startswith("namespace "):
            name = s[len("namespace "):].strip().split()[0]
            ns_stack.append(name)
        elif s == "end":
            if rule == "B" and ns_stack:
                ns_stack.pop()
            elif rule == "C" and ns_stack:
                ns_stack.pop()
        elif s.startswith("end "):
            name = s.split()[1]
            if ns_stack and ns_stack[-1] == name:
                ns_stack.pop()
        else:
            m = KW_RE.match(s)
            if not m:
                continue
            kw = m.group(1)
            rest = s[m.end():].lstrip()
            if rest.startswith("_root_."):
                fqn = rest.split()[0][len("_root_."):]
            else:
                nm = IDENT.match(rest)
                name = nm.group(0) if nm else None
                if kw == "instance" and (name is None or rest[:1] in ":(["):
                    name = None
                if name is None:
                    continue
                fqn = ".".join(ns_stack + [name]) if ns_stack else name
            preds[ln] = fqn
    return preds


def score(doc, gt):
    base = gt["base"]
    split = match_split(doc, base)
    out = {"split": {k: split[k] for k in ("unambiguous", "ambiguous", "no_match")}}
    u_map = split["_map"]
    for rule in ("A", "B", "C"):
        preds = _simulate(doc, rule)
        correct = 0
        total = 0
        mismatch_examples = []
        for fqn, ln in u_map.items():
            total += 1
            p = preds.get(ln)
            if p == fqn:
                correct += 1
            elif len(mismatch_examples) < 5:
                mismatch_examples.append((fqn, p))
        out[rule] = {
            "unambiguous_tested": total,
            "correct": correct,
            "percent": round(100.0 * correct / total, 2) if total else None,
            "mismatch_examples": mismatch_examples,
        }
    return out
