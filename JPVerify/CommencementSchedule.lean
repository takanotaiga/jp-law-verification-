namespace JPVerify.CommencementSchedule

structure Interval where
  first : Nat
  last : Nat

/-- The rule beginning on the later of a fixed day and an independently bounded day. -/
def Interval.laterOf (fixed : Nat) (window : Interval) : Interval :=
  ⟨max fixed window.first, max fixed window.last⟩

theorem Interval.laterOf_first_at_least (fixed : Nat) (window : Interval) :
    fixed ≤ (window.laterOf fixed).first := by
  change fixed ≤ max fixed window.first
  rw [Nat.max_def]
  by_cases h : fixed ≤ window.first
  · exact (if_pos h).symm ▸ h
  · exact (if_neg h).symm ▸ Nat.le_refl _

structure Exception where
  supplementaryClauses : List Nat
  dates : Interval

/-- An ambiguous assignment remains outside the verified calendar. -/
def select (general : Interval) (exceptions : List Exception) (clause : Nat) : Option Interval :=
  match exceptions.filter (fun rule => rule.supplementaryClauses.contains clause) with
  | [] => some general
  | [rule] => some rule.dates
  | _ => none

inductive Status where
  | pending
  | commenced
  | unresolved
  deriving DecidableEq

def status (day : Nat) (dates : Option Interval) : Status :=
  match dates with
  | none => .unresolved
  | some span =>
    if span.last < span.first then .unresolved
    else if day < span.first then .pending
    else if span.last ≤ day then .commenced
    else .unresolved

end JPVerify.CommencementSchedule
