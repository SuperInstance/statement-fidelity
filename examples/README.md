# Example project

A small **synthetic** Lean 4 file that exercises every detector family of
statement-fidelity. The names are invented; nothing here is copied from a real
project, and no third-party material is distributed in this repository.

    demo-project/Demo.lean    the fixture
    expectations.json         regression baseline: expected declaration name/line pairs

Run it:

    python3 -m statement_fidelity examples/demo-project \
        --expectations examples/expectations.json \
        --json /tmp/audit.json --markdown /tmp/audit.md

What the fixture demonstrates, line by line:

| line | pattern | finding |
|---|---|---|
| 19 | a statement that is only `type_of%` of another theorem | TYPE_OF_WRAPPER, TAUTOLOGICAL_CONJUNCT |
| 22 | a proof term that replays the theorem's own hypothesis | PROOF_ECHO |
| 26 | one name, two obligations, used as a hypothesis | BUNDLED_HYPOTHESIS |
| 29 | the same package asserted as a conclusion | BUNDLED_ASSERTION |
| 32 | a hypothesis ranging over an empty type | EMPTY_BINDER_TYPE |
| 33 | an implication with a `False` antecedent | FALSE_HYPOTHESIS |
| 34 | a conclusion that is literally `True` | TRUE_CONCLUSION |
| 37 | an assumed axiom | AXIOM_DECL |
| 39 | the kernel type checker switched off | SKIP_KERNEL_TC |
| 41 | an epsilon witness asserted in a statement | EPSILON_WITNESS, EPSILON_AS_ASSERTION |

The refusals it produces are part of the point: the bundle strength
(`BUNDLE_STRENGTH_UNRESOLVED`) and the epsilon predicate
(`EPSILON_PREDICATE_UNRESOLVED`) are questions the instrument cannot answer
without elaboration, so it says so instead of guessing.
