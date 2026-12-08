import JPVerify.AmendmentScope

namespace JPVerify.ReplacementBaseline

/-- Zero in the watched address and an absent edit paragraph denote the whole article. -/
def touches (watch : Nat × Nat) (coordinate : Nat × Option Nat) : Bool :=
  coordinate.1 == watch.1 && (watch.2 == 0 || coordinate.2.all (· == watch.2))

def clear (watch : Nat × Nat) (articles : List Nat) (ranges : List (Nat × Nat))
    (paragraphEdits : List (Nat × Option Nat)) : Bool :=
  !(AmendmentScope.reaches watch.1 articles ranges) &&
    !(paragraphEdits.any (touches watch))

/-- Relative to the reviewed source projection and its commencement bound. -/
def recovered (commenced citation comparison : Nat) (published later : String) : Prop :=
  commenced ≤ citation ∧ citation ≤ comparison ∧ published = later

end JPVerify.ReplacementBaseline
