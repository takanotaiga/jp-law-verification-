import JPVerify.BondAdministration

namespace JPVerify.BondDelegation
open BondAdministration

def delegatedException (verifiedEdition identifiedKind : Truth)
    (cutoff : Nat) (total minimum : Option Nat) : Truth :=
  match verifiedEdition, identifiedKind, total, minimum with
  | .yes, .yes, some amount, some least =>
    if least = 0 || amount < least then .unknown
    else if amount < cutoff * least then .yes else .no
  | _, _, _, _ => .unknown

theorem noRoundingAtIntegerThreshold {total minimum cutoff quotient remainder : Nat}
    (decomposition : total = quotient * minimum + remainder)
    (properRemainder : remainder < minimum) :
    quotient < cutoff ↔ total < cutoff * minimum := by
  constructor
  · intro below
    calc
      total = quotient * minimum + remainder := decomposition
      _ < quotient * minimum + minimum := Nat.add_lt_add_left properRemainder _
      _ = quotient.succ * minimum := (Nat.succ_mul _ _).symm
      _ ≤ cutoff * minimum := Nat.mul_le_mul_right _ below
  · intro below
    rcases Nat.lt_or_ge quotient cutoff with h | h
    · exact h
    · have lower : cutoff * minimum ≤ total := calc
        cutoff * minimum ≤ quotient * minimum := Nat.mul_le_mul_right _ h
        _ ≤ quotient * minimum + remainder := Nat.le_add_right _ _
        _ = total := decomposition.symm
      exact False.elim (Nat.not_lt_of_ge lower below)

end JPVerify.BondDelegation
