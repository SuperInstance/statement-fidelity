"""statement-fidelity: a general formal-claim audit instrument for Lean 4 projects.

Reads one Lean 4 file or a whole project directory and emits four detector
families -- restatement, bundled hypotheses, vacuity, escape hatches -- as a
machine-readable JSON report and a Markdown report.

The instrument is deliberately resolution-free. Where an analysis would need
name resolution or elaboration to reach a conclusion it emits a typed refusal
(INCONCLUSIVE: looked, could not decide; COULD-NOT-LOOK: no input) and never
a pass. It is a heuristics instrument, not a proof checker: it never asserts
that a statement is faithful or vacuous.
"""

__version__ = "0.2.0"
