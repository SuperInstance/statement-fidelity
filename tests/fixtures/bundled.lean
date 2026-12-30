-- The "bundled hypothesis" pattern: a Prop definition whose body packages
-- several obligations, then used as a hypothesis (or asserted as a conclusion).
structure Datum where
  laws : Prop

def Reciprocity : Prop := ∀ d : Datum, d.laws
def ArtinConjecture : Prop := ∃ a : Datum, a.laws
def RiemannHypothesis : Prop := ∀ n : Nat, n = n

-- One name, three obligations packed inside it.
def BigPackage : Prop := Reciprocity ∧ ArtinConjecture ∧ RiemannHypothesis

-- The hypothesis hides all three obligations behind one name.
theorem conditional (h : BigPackage) : Conclusion := sorry

-- The conclusion asserts the whole package.
theorem asserts_package : BigPackage := sorry

-- The same obligations, unpacked: no bundling to report.
theorem unpacked (h : Reciprocity) (k : ArtinConjecture) : Conclusion := sorry

-- An unnamed conjunction in the hypothesis position.
theorem blob_hypothesis (h : Reciprocity ∧ ArtinConjecture) : Conclusion := sorry
