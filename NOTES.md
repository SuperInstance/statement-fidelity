# NOTES

## 2026-12-29 -- v0.2.0, the instrument goes general (commit `ef4a7f0`)

The tool was a probe built for one large Lean challenge file. It is now a general
formal-claim audit instrument that runs on any Lean 4 file or project directory.

* New detector families, each with typed refusals where the tool cannot decide:
  `restatement`, `bundled_hypothesis`, `vacuity`, `escape_hatch`
  (see README for the full kind list).
* New report schema `statement-fidelity/2`: JSON + Markdown, with `findings` and a
  separate `refusals` list, per-input sha256, and coverage accounting.
* Project mode: `python3 -m statement_fidelity <dir>` walks every `.lean` file.
* Parser fix: the declaration body marker is the **first** depth-0 `:=` (the old
  rule took the last one, so `have x : T := v` inside a proof was mistaken for the
  declaration's own `:=`).
* Splitter fix: the logical-and splitter is binder-aware, so a conjunction inside a
  binder type is not mistaken for a top-level conjunct.
* New: `--expectations` regression baseline (replaces the deleted, GLn-only scope
  simulator), `--fail-on`, `--shadow-data`, `pyproject.toml`, a synthetic example
  project, and 29 tests.

Removed, because it was specific to the one internal audit: the `Results` namespace
scoping, the hand-audit regression table, the scope simulator, and the curated
Mathlib shadow list (replaced by a general one).

The internal audit this tool grew out of is **not** distributed here; the only
example fixture is synthetic.
