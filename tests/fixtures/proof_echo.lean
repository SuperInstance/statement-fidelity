-- A proof that merely replays one of the statement's own hypotheses.
theorem echo (h : P) : Q := by
  exact h

-- A proof term that is another declaration in the same file.
theorem by_definition : P := someDef

-- A multi-step proof is not a restatement.
theorem real_proof (h : P) : Q := by
  have step : P := h
  exact step
