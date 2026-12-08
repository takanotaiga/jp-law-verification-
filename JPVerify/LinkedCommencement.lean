import JPVerify.EnactedCommencement

namespace JPVerify.LinkedCommencement
open JPVerify.CommencementSchedule (Interval)
open JPVerify.EnactedCommencement (Rule)

structure Address where
  supplementary : Bool
  paragraph : Bool
  number : Nat
  deriving BEq

structure Exception where
  address : Address
  onlyPart : Bool
  date : Interval

/-- A partial selector is insufficient to date an entire amending clause. -/
def applies (subject : Address) (exception : Exception) : Option Bool :=
  if subject != exception.address then some false
  else if exception.onlyPart then none
  else some true

def select (general : Interval) (subject : Address) (exceptions : List Exception) : Option Interval :=
  JPVerify.EnactedCommencement.resolve (some general)
    (exceptions.map fun exception => (⟨applies subject exception, some exception.date⟩ : Rule))

/-- Refine a statutory window using the identified order's publication and a dated witness. -/
def corroboratedDate (statutory : Interval) (orderIssued witness : Nat) : Option Interval :=
  if statutory.first ≤ orderIssued && orderIssued ≤ witness && witness ≤ statutory.last then
    some ⟨witness, witness⟩
  else none

/-- Carry a referenced calendar into a law before selecting that law's exceptions. -/
def inherit (issued : Nat) (reference : Interval) : Option Interval :=
  if issued ≤ reference.first && reference.first ≤ reference.last then some reference else none

inductive Regime where
  | prior
  | amended
  | unresolved

/-- Apply a specific savings clause using independently established case facts. -/
def regime (effective query : Nat) (savingsApplies : Option Bool) : Regime :=
  if query < effective then .prior
  else match savingsApplies with
       | some true => .prior
       | some false => .amended
       | none => .unresolved

theorem keeps_prior (effective query : Nat) : regime effective query (some true) = .prior := by
  unfold regime
  split <;> rfl

end JPVerify.LinkedCommencement
