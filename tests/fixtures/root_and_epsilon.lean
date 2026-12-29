theorem _root_.Foo.bar : True := sorry
open _root_.Baz
def uses_eps : Nat := Classical.epsilon fun n : Nat => n = 0
theorem ref : _root_.Baz.qux := sorry
