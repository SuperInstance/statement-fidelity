namespace Results
theorem base_a : P := sorry
theorem base_b : Q := sorry
theorem wrapper : (type_of% @base_a) ∧ type_of% @base_b := sorry
theorem uses_term : base_a ∧ (type_of% (someTerm x)) := sorry
end Results
