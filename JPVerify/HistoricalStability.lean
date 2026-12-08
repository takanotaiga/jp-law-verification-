import JPVerify.AmendmentScope

namespace JPVerify.HistoricalStability

abbrev DivisionPath := List (Nat × Nat)

def divisionPrefix : DivisionPath → DivisionPath → Bool
  | [], _ => true
  | _ :: _, [] => false
  | d :: ds, a :: as => d == a && divisionPrefix ds as

def divisionsSeparate (watched changes : List DivisionPath) : Bool :=
  changes.all fun change => watched.all fun path => !(divisionPrefix change path)

structure Scope where
  watchedArticles : List Nat
  mentionedArticles : List Nat
  ranges : List (Nat × Nat)
  watchedDivisions : List DivisionPath
  changedDivisions : List DivisionPath
  watchedSupplement : Option Bool
  editedSupplement : Option Bool

def Scope.clear (scope : Scope) : Bool :=
  AmendmentScope.separate scope.watchedArticles scope.mentionedArticles scope.ranges &&
  divisionsSeparate scope.watchedDivisions scope.changedDivisions &&
  match scope.watchedSupplement, scope.editedSupplement with
  | some watched, some edited => watched != edited
  | none, none => true
  | _, _ => false

/-- Text stability relative to the supplied amendment inventory and scope projections. -/
def Stable (expected : List String) (checked : List (String × Scope))
    (commenced citation comparison : Nat) (original later : List (List String)) : Prop :=
  expected = checked.map Prod.fst ∧ checked.all (fun row => row.2.clear) = true ∧
  commenced ≤ citation ∧ citation ≤ comparison ∧ original = later

end JPVerify.HistoricalStability
