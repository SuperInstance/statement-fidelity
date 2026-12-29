# statement-fidelity

A resolution-free, repeatable **anatomy instrument** for Lean 4 source files. It reads a
file (typically a challenge file) and emits structural probes — a declaration manifest,
conjunct inventory, restatement detection, degeneracy heuristics, escape/option inventory,
and coverage accounting — as JSON and Markdown.

**First paragraph, honestly:** this tool is a *heuristics probe, not a proof checker*. It
never asserts that a statement is faithful or vacuous, it never resolves a name, and it
never verdicts a shadow. Everything it reports is either a *local, mechanical fact*
(counts, line ranges, hashes, lexical patterns) or a *candidate for a human reader*,
labelled as such. Where an analysis would need name resolution to reach a conclusion it
emits a **typed refusal** — INCONCLUSIVE (looked, could not decide) or COULD-NOT-LOOK
(input absent) — and never a pass. There is no null distribution behind "a model said
this definition looks faithful", so no e-value or p-value is attached to any finding;
the output is structure, not numbers-with-confidence.

## Install / run

Standard library only — Python 3.8+. No third-party imports.

    python3 -m statement_fidelity <file.lean> --namespace Results --json out.json --markdown out.md
    python3 -m statement_fidelity --self-test          # runs tests/ with unittest

Optional, experimental (see "Name resolution" below):

    python3 -m statement_fidelity <file.lean> --names names-Results.txt --scope-sim

## What each analysis establishes — and does not

### 1. Conjunct inventory
Splits each named theorem's statement (in the target namespace) into top-level conjuncts
on the Unicode logical-and (U+2227) at bracket depth 0, records the source line of each,
and classifies each conjunct as NAMED-DEF, NAMED-DEF-APPLIED, type_of%-RESTATEMENT,
EXTERNAL (underscore-root-prefixed), or UNPARSED.

- **Establishes:** how many logical-and-separated clauses a statement has, and where they
  sit in the file — the raw material for coverage accounting.
- **Does not establish:** Lean's binding structure. The split is *lexical*: a logical-and
  inside a forall-binder type would be mis-split (none occur in the gln challenge's 29
  results), and a forall-wrapped A and B stays as one segment until its body's logical-and.
  It is not a Lean AST.

### 2. Restatement detection (type_of%)
Counts type_of% *sites* and distinguishes a **wrapper theorem** (a theorem whose whole
statement is a conjunction of type_of% at-name clauses) from **type_of% on a term**
(type_of% of an expression). On the gln file: 12 sites on 7 lines — 10 in the 5 wrapper
theorems (grandRiemann, ramanujan, riemannForMotives, automorphyOfMotives,
eigenvalueOneQuarter), 2 on terms (shtukas_definition, arthurForm).

- **Establishes:** that a theorem is *syntactically* exactly the type of other named
  theorems, and names what it restates.
- **Does not establish:** that the restated theorems themselves are faithful. A wrapper is
  only as faithful as the theorems it wraps.

### 3. Mathlib shadow check — refusals only
For a small curated list (shipped in data/mathlib_shadow.json), reports lexical facts:
how often the short name occurs (word-boundary), the dotted name's occurrences, and the
lines where the short name is *declared*. Every verdict is INCONCLUSIVE.

- **Provenance:** the list is curated by hand from the two fleet reports
  (gln-statement-audit.md, gln-challenge-file-scan.md) — the names they reasoned about.
- **Limits:** shadowing is a name-resolution question and this tool does not resolve names,
  so it cannot say "shadowed" or "not shadowed". A zero occurrence count rules out a
  same-spelling declaration but not shadowing of the concept under another name. Namespace
  reopening (namespace Complex) is not treated as a declaration site.

### 4. Degeneracy heuristics — candidates, never proof
Flags, for human reading: a predicate whose body is literally True or "fun ... => True";
a structure/class with no fields; a type whose carrier mentions Empty/PEmpty/Fin 0;
a forall over Empty/PEmpty/Fin 0; a literal False hypothesis; a literal True conclusion.
Each is labelled a *candidate*; the tool never claims vacuity.

### 5. Escape / option inventory
Counts #eval, run_cmd, elab, elab_rules, macro, syntax, initialize, native_decide,
unsafe, implemented_by, extern, axiom, opaque, partial (keyword, not substring), sorry,
and every distinct set_option with its value — all on comment- and string-stripped text,
so a construct inside a comment is not an escape. Also reports sorry by enclosing
declaration kind (attribute/modifier aware) and the 55 Classical.epsilon sites with
predicate text, and the underscore-root inventory split into declaring / open /
referencing.

### 6. Coverage accounting — a number
Reports (a) how many conjuncts were classified vs refused (UNPARSED), and (b) how many of
the file's lines were touched by *any* analysis vs never touched. "Touched" is defined
precisely: declaration header lines, Results-statement/conjunct lines, and every probe-hit
line (escape keywords, set_option, Classical.epsilon, underscore-root, degeneracy). It does
**not** mean those lines were semantically read — it means the tool referenced them. The
complement is what the tool did not look at, which matters more than any single finding.

### Declaration manifest (also emitted)
Every declaration with its logical-file (new_file) index, line range, kind, short name,
and the sha256 of both its span and its body text — a re-checkable manifest a third party
can diff against a future revision. Declaration boundaries use a column-0 rule (top-level
commands are at column 0; bodies are indented), validated against six hand-audit line
numbers in the regression table.

## Name resolution — refused, and why

The challenge file cannot be name-recovered by text analysis: it has 851 namespace lines,
929 "end <name>" lines, 1489 bare end lines, and 1005 section lines, and two plausible
scope rules both mis-name def Ramanujan. The ground truth is names-Results.txt (3,891
elaborated names; 1,288 distinct proof-obligation base declarations). The optional
--scope-sim flag scores three naive scope rules against those 1,288 names and *reports the
score* — it never asserts the simulator works. (On the gln file, rules A/B/C score about
55%/84%/84% against the unambiguous subset — confirmation that textual recovery is not
reliable, not a claim that it is.)

## Next steps (documented, not implemented here)

A durable Rust form composing honest-core (domain-separated SHA-256 chain over the report)
and tick-tape (two-run identity check, first-differing-tick compare) is the intended
long-term shape; a hash chain over this report's records is the natural next step for this
Python prototype. This repo implements the *structure* only.
