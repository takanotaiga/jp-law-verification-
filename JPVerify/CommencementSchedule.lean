namespace JPVerify.CommencementSchedule

structure Interval where
  first : Nat
  last : Nat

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
