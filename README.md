# statement-fidelity

A general **formal-claim audit instrument** for Lean 4 projects. It reads one Lean 4
file or a whole project directory and reports four families of defects in the
*statements* of a formal development, plus the escape hatches that make a proof
look stronger than it is:

| detector | what it looks for |
|---|---|
| `restatement` | a theorem whose statement is not the claim it is named for |
| `bundled_hypothesis` | a `Prop` definition that packages several obligations and is then used as a hypothesis, or asserted as a conclusion |
| `vacuity` | empty quantifiers and carriers, tautological conjuncts, `False` hypotheses, `True` conclusions |
| `escape_hatch` | `sorry`, `axiom`, `native_decide`, `unsafe`, `skipKernelTC`, `Classical.epsilon` used as an assertion, and the softer option surface |

**First paragraph, honestly.** This is a *heuristics probe, not a proof checker*. It
never asserts that a statement is faithful, vacuous, or proved; it never resolves a
name; it never verdicts a shadow. Every entry it reports is either a *local,
mechanical fact* (file, line, evidence text) or a *candidate for a human reader*,
labelled as such. Where an analysis would need name resolution or elaboration to
reach a conclusion it emits a **typed refusal** -- `INCONCLUSIVE` (looked, could not
decide) or `COULD-NOT-LOOK` (no input) -- and never a pass. There is no null
distribution behind "a model said this looks faithful", so no e-value or p-value is
attached to any finding: the output is structure, not numbers-with-confidence.

## Install / run

Standard library only -- Python 3.8+. No third-party imports, no Lean toolchain
required.

    python3 -m statement_fidelity <file.lean | project_dir> [--json out.json] [--markdown out.md]
    python3 -m statement_fidelity --self-test          # runs tests/ with unittest

Useful flags:

    --expectations FILE.json   regression baseline: expected declaration name/line pairs
    --shadow-data FILE.json     override the curated upstream-name list
    --fail-on {none,findings,refusals}   exit non-zero when findings or refusals are present
    --quiet                    do not print the Markdown report

The tool works on any Lean 4 project: point it at a directory and every `.lean`
file under it is analysed (skipping `.lake`, `.git`, `build`, `__pycache__`,
`node_modules`, `.venv`).

## What each detector establishes -- and does not

### 1. Restatement detectors

* `TYPE_OF_WRAPPER` -- the statement is a conjunction of `type_of% @X` clauses.
  The theorem states other declarations' types and carries no mathematics of its own.
* `TYPE_OF_RESTATEMENT_CONJUNCT` -- a `type_of%` clause inside a larger statement.
* `STATEMENT_MIRRORS_DECL` -- the whole statement is the name of another
  declaration in the same project, so the theorem restates it.
* `PROOF_ECHO` -- the proof term is a single hypothesis of the statement
  (`by exact h` where `h` is one of the theorem's own binders). The theorem adds
  nothing to its hypothesis.
* `SINGLE_TERM_PROOF` -- the proof is a single term. This may still be a real
  proof (by definition, for instance), so it is reported as a reading prompt
  (severity `low`), and as a typed refusal when the term cannot be resolved.

The splitter is **binder-aware**: a logical-and inside a binder *type*
(`forall x : P and Q, R x`) is never mistaken for a top-level conjunct, and
implication splitting is right-associative (`A -> B -> C` has antecedent `A`).

### 2. Bundled-hypothesis detectors

The pattern this family exists for: a `Prop` definition whose body packages
several obligations under one name, which is then used as a hypothesis -- so that
a reader who does not open the definition under-reads the strength of the claim.

* `BUNDLED_HYPOTHESIS` -- a bundled `Prop` definition appears in a hypothesis
  position (a binder type, or the antecedent of an implication).
* `BUNDLED_ASSERTION` -- the same definition is asserted as a conclusion.
* `CONJUNCTED_HYPOTHESIS` -- one hypothesis is an unnamed conjunction, so several
  obligations sit in a single blob.
* `BUNDLE_NAME_AMBIGUOUS` -- the name is declared more than once in the project.
* `BUNDLE_STRENGTH_UNRESOLVED` (refusal) -- the tool found a bundle but cannot
  check how many obligations it actually packages; that needs elaboration.

Bundles are graded: a body with a top-level conjunction is reported at severity
`high` (several obligations are visible), a body with an existential at `medium`
(the content is hidden behind a name and an existential), and the strength of each
bundle is separately refused rather than guessed.

### 3. Vacuity detectors

* `EMPTY_QUANTIFIER` -- a quantifier over `Empty`, `PEmpty` or `Fin 0`.
* `EMPTY_BINDER_TYPE` -- a hypothesis ranging over an empty type.
* `EMPTY_STRUCTURE` -- a `structure`/`class` with no fields.
* `TAUTOLOGICAL_CONJUNCT` -- the same conjunct twice in one statement.
* `TRUE_CONJUNCT`, `TRUE_CONCLUSION` -- a literal `True` that contributes nothing.
* `FALSE_HYPOTHESIS` -- an implication whose antecedent contains `False`.
* `CARRIER_EMPTYNESS_UNKNOWN` (refusal) -- the tool quantifies over a type it
  cannot show to be inhabited, so it refuses instead of guessing.

### 4. Escape-hatch detectors

* `SORRY`, `AXIOM_DECL`, `NATIVE_DECIDE`, `UNSAFE`, `SKIP_KERNEL_TC` --
  reported with the enclosing declaration.
* `EPSILON_WITNESS` -- a `Classical.epsilon` site. `Classical.epsilon` returns
  *some* element satisfying the predicate if one exists and an arbitrary element
  otherwise; it does not prove the predicate.
* `EPSILON_AS_ASSERTION` -- the epsilon-chosen term is then used inside a
  statement, i.e. the statement asserts what the epsilon call never established.
* `EPSILON_PREDICATE_UNRESOLVED` (refusal) -- whether the chosen element
  satisfies the predicate needs elaboration.
* `PARTIAL`, `IMPLEMENTED_BY`, `OPAQUE`, `RESOURCE_OPTION` -- the softer
  option surface, recorded for the reader.

Everything is matched on comment- and string-stripped text, so a construct
mentioned in a comment is not an escape.

### Name-shadow probe (typed refusals only)

For a short curated list of upstream names (`statement_fidelity/data/shadow_names.json`,
overridable with `--shadow-data`) the tool reports lexical facts: how often the
short name occurs, and the lines where it is declared. Every verdict is
`INCONCLUSIVE`: shadowing is a name-resolution question and this tool does not
resolve names.

## Output

`--json` writes a machine-readable report (schema `statement-fidelity/2`):

    {
      "schema": "statement-fidelity/2",
      "meta": {...},
      "inputs": [{"path", "sha256", "lines", "declarations"}],
      "summary": {"findings", "detected", "refusals", "by_detector", "by_verdict", ...},
      "findings": [{"detector", "kind", "verdict", "severity", "file", "line",
                    "decl", "evidence", "detail", "reason"}],
      "refusals": [ ... the findings whose verdict is not DETECTED ... ],
      "declarations": [...],
      "shadow": [...],
      "coverage": {...},
      "expectations": [...]
    }

Each finding carries a `reason`: why it was reported *and* what it does not
establish. `--markdown` renders the same content for a human reader.

## Coverage accounting

The report states how many lines of the project the tool referenced at all
(declaration headers and finding sites) and how many it never looked at. "Touched"
means the tool referenced the line, not that it was semantically read. The
complement is what the tool did not look at, which matters more than any single
finding.

## Example project

`examples/demo-project/Demo.lean` is a small synthetic Lean file that exercises
every detector family, with `examples/expectations.json` as a regression
baseline:

    python3 -m statement_fidelity examples/demo-project \
        --expectations examples/expectations.json --markdown /tmp/audit.md

The example is synthetic on purpose: this repository ships no third-party
material. The instrument was developed against an internal audit of a large Lean
challenge file, and that audit is not distributed here.

## Known limits

* No name resolution, no elaboration, no Lean toolchain: every verdict is a
  lexical fact or a refusal.
* The conjunction splitter is lexical. It is binder-aware for `forall` regions
  and for parenthesised binder types, but it does not model Lean's binder
  precedences in full.
* Bundle strength, carrier emptiness, and epsilon predicates are exactly the
  questions that need elaboration -- so they are refused, not answered.
* The shadow probe needs an explicit list of names; it is a prompt for a human
  reader, not a check.

## Development

    python3 -m statement_fidelity --self-test     # unittest, 29 tests
    python3 -m pytest tests -q                    # same suite under pytest

Python 3.8+, standard library only.
