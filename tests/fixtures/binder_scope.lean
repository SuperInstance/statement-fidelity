-- The conjunction lives inside a binder type, so it must not be treated as a
-- top-level conjunct of the statement.
theorem scoped (x : P ∧ Q) : R x := sorry

theorem scoped_forall : ∀ x : P ∧ Q, R x := sorry
