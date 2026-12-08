namespace JPVerify.BondAdministration

/-- A reviewed value may be unset when the underlying case facts have not been established. -/
inductive Truth where
  | no
  | yes
  | unknown
  deriving DecidableEq, Repr

def Truth.negate : Truth → Truth
  | .no => .yes
  | .yes => .no
  | .unknown => .unknown

def Truth.both : Truth → Truth → Truth
  | .no => fun _ => .no
  | .yes => id
  | .unknown => fun
    | .no => .no
    | _ => .unknown

def Truth.either : Truth → Truth → Truth
  | .yes => fun _ => .yes
  | .no => id
  | .unknown => fun
    | .yes => .yes
    | _ => .unknown

structure Parameters where
  firstDay : Nat
  lastDay : Nat
  minimumExemptAmount : Nat

structure Facts where
  day : Nat
  legacyTreatment : Truth
  issuesBonds : Truth
  securedTrustCase : Truth
  delegatedException : Truth
  minimumIndividualBondYen : Option Nat

/-- A no verdict means the cited duty does not attach under this encoding. -/
structure Duties where
  issuerAppointAndEntrust : Truth
  trustCompanyAdminister : Truth
  deriving DecidableEq, Repr

def exceedsOrMeets (threshold : Nat) : Option Nat → Truth
  | none => .unknown
  | some amount => if threshold ≤ amount then .yes else .no

def inReviewedScope (parameters : Parameters) (facts : Facts) : Bool :=
  parameters.firstDay ≤ facts.day && facts.day ≤ parameters.lastDay && facts.legacyTreatment == .no

def evaluate (parameters : Parameters) (facts : Facts) : Duties :=
  if inReviewedScope parameters facts then
    let thresholdException := exceedsOrMeets parameters.minimumExemptAmount facts.minimumIndividualBondYen
    let issuerException := facts.securedTrustCase.either (thresholdException.either facts.delegatedException)
    ⟨facts.issuesBonds.both issuerException.negate, facts.securedTrustCase⟩
  else
    ⟨.unknown, .unknown⟩

theorem explicitExclusion (parameters : Parameters) (facts : Facts)
    (within : inReviewedScope parameters facts = true)
    (secured : facts.securedTrustCase = .yes) :
    evaluate parameters facts = ⟨.no, .yes⟩ := by
  unfold evaluate
  rw [if_pos within, secured]
  cases facts.issuesBonds <;> rfl

def checked (parameters : Parameters) (worlds : List (Facts × Duties)) : Bool :=
  worlds.all fun (facts, expected) => evaluate parameters facts == expected

end JPVerify.BondAdministration
