import JPVerify.BondDelegation

namespace JPVerify.SocialMedicalBond
open BondAdministration BondDelegation

/-- Evaluate the reviewed statutory duty for one issuance kind, within the
    verified statutory text's date scope. The ordinance edition is separate. -/
def socialMedicalAppointment (statuteInScope issuing edition kind : Truth)
    (amountThreshold cutoff : Nat) (total minimum : Option Nat) : Truth :=
  match statuteInScope with
  | .yes =>
    let validAmount := match total, minimum with
      | some amount, some least => 0 < least && least ≤ amount
      | _, _ => true
    if validAmount then
      let exception := (exceedsOrMeets amountThreshold minimum).either
        (delegatedException edition kind cutoff total minimum)
      issuing.both exception.negate
    else .unknown
  | _ => .unknown

theorem socialMedicalScopeUnknown (issuing edition kind : Truth) (amountThreshold cutoff : Nat)
    (total minimum : Option Nat) :
    socialMedicalAppointment .unknown issuing edition kind amountThreshold cutoff total minimum = .unknown := rfl

end JPVerify.SocialMedicalBond
