def AlwaysTrue (x : Nat) : Prop := fun _ => True
structure EmptyProp : Prop where
theorem bad : ∀ x : Empty, P x := sorry
theorem exFalse : False → Q := sorry
theorem trivTrue : P → True := sorry
