import JPVerify.AmendmentScope

namespace JPVerify.ReplacementTimeline

structure ScopeCheck where
  watched : Nat
  articles : List Nat
  ranges : List (Nat × Nat)

def ScopeCheck.clear (w : ScopeCheck) : Bool :=
  AmendmentScope.separate [w.watched] w.articles w.ranges

inductive Clearance where
  | before (latest : Nat)
  | disjoint (scope : List ScopeCheck)

def Clearance.holds (start : Nat) : Clearance → Bool
  | .before latest => latest < start
  | .disjoint scopes => !scopes.isEmpty && scopes.all ScopeCheck.clear

def covers (inventory : List String) (start : Nat) (reviewed : List (String × Clearance)) : Bool :=
  inventory == reviewed.map Prod.fst && reviewed.all (fun pair => pair.2.holds start)

/-- A statement about the recorded inventory and text projections. Source completeness and the scope
    of each legal operation are established outside this predicate. -/
def Recovered (inventory : List String) (reviewed : List (String × Clearance))
    (followups : List ScopeCheck) (start citation comparison : Nat)
    (published compared : List (List String)) : Prop :=
  covers inventory start reviewed = true ∧
  followups.all ScopeCheck.clear = true ∧
  start ≤ citation ∧ citation ≤ comparison ∧ published = compared

end JPVerify.ReplacementTimeline
