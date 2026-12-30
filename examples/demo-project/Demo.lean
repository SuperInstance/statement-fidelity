-- A synthetic Lean 4 file that exercises every detector family of
-- statement-fidelity. Nothing here is copied from a real project: the names
-- are invented, and the file is only meant to be read, not compiled.

namespace Demo

structure Datum where
  laws : Prop

def Reciprocity : Prop := ∀ d : Datum, d.laws
def ArtinConjecture : Prop := ∃ d : Datum, d.laws

-- One name, two obligations packaged inside it.
def Package : Prop := Reciprocity ∧ ArtinConjecture

-- (1) restatement: the theorem only states another theorem's type.
theorem base : P := sorry

theorem wrapper : (type_of% @base) ∧ (type_of% @base) := sorry

-- (1b) restatement: the proof term replays the theorem's own hypothesis.
theorem echo (h : P) : Q := by
  exact h

-- (2) bundled hypothesis: the hypothesis hides both obligations behind a name.
theorem conditional (h : Package) : Conclusion := sorry

-- (2b) bundled assertion: the conclusion asserts the whole package.
theorem asserts_package : Package := sorry

-- (3) vacuity: an empty quantifier, a False hypothesis, a True conclusion.
theorem vacuous (x : Empty) : R x := sorry
theorem ex_falso : False → Q := sorry
theorem trivially_true : P → True := sorry

-- (4) escape hatches: an axiom, a disabled kernel checker, an epsilon witness.
axiom cheat : False

set_option skipKernelTC true

def witness : Nat := Classical.epsilon fun n : Nat => n = 0

theorem assumes_witness : witness = 0 := sorry

end Demo
