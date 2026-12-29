"""statement-fidelity: a resolution-free, repeatable anatomy instrument for Lean 4 files.

Reads a Lean 4 source file (typically a challenge file) and emits structural
probes -- declaration manifest, conjunct inventory, restatement detection,
degeneracy heuristics, escape/option inventory, and coverage accounting -- as
JSON and Markdown. It deliberately does NOT resolve names; where an analysis
would need name resolution it emits a typed refusal (INCONCLUSIVE or
COULD-NOT-LOOK) and never a pass.

This is a heuristics instrument, not a proof checker. It never asserts that a
statement is faithful or vacuous.
"""

__version__ = "0.1.0"
