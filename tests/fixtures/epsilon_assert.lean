-- Classical.epsilon returns an arbitrary element when the predicate has no
-- witness, so using the result as a hypothesis is an assertion, not a proof.
def IsRecs (r : RecFun) : Prop := True

def rec' : RecFun := Classical.epsilon IsRecs

theorem assumes_witness : IsRecs rec' ∧ P := sorry
