import JPVerify.ForeignMeasurementFee

namespace JPVerify.CurrencyPaymentBasis
open ForeignMeasurementFee

/-- A subdivision used in accounts and a candidate grid for cash are separate inputs. -/
structure Units where
  accounting : Option MinimumUnit
  cashScenario : Option MinimumUnit
  shipFeeRule : Option MinimumUnit

def accountingScenario (units : Units) (facts : Facts) : Result :=
  evaluate { facts with minimum := units.accounting }

def cashScenario (units : Units) (facts : Facts) : Result :=
  evaluate { facts with minimum := units.cashScenario }

def shipFee (units : Units) (facts : Facts) : Result :=
  evaluate { facts with minimum := units.shipFeeRule }

theorem shipFeeDependsOnItsOwnRule (left right : Units) (facts : Facts)
    (sameRule : left.shipFeeRule = right.shipFeeRule) :
    shipFee left facts = shipFee right facts := by
  unfold shipFee
  rw [sameRule]

-- The core associativity lemma brings in propext in the pinned Lean toolchain.
private theorem mulAssoc (a b c : Nat) : (a * b) * c = a * (b * c) := by
  induction c with
  | zero => rfl
  | succ c ih =>
    calc
      (a * b) * (c + 1) = (a * b) * c + a * b := rfl
      _ = a * (b * c) + a * b := congrArg (· + a * b) ih
      _ = a * (b * c + b) := (Nat.mul_add a (b * c) b).symm
      _ = a * (b * (c + 1)) := rfl

/-- A coarser grid cannot increase a truncated payment. Its additional loss is
less than one coarse unit, with both results expressed in fine units. -/
theorem nestedGridBounds {n d factor fine fineRest coarse coarseRest : Nat}
    (fineSplit : n = fine * d + fineRest) (fineProper : fineRest < d)
    (coarseSplit : n = coarse * (factor * d) + coarseRest)
    (coarseProper : coarseRest < factor * d) :
    coarse * factor ≤ fine ∧ fine < (coarse + 1) * factor := by
  have fineBounds := floorBounds fineSplit fineProper
  have coarseBounds := floorBounds coarseSplit coarseProper
  constructor
  · apply maximumUnits fineSplit fineProper
    calc
      (coarse * factor) * d = coarse * (factor * d) := mulAssoc coarse factor d
      _ ≤ n := coarseBounds.1
  · apply Nat.lt_of_not_ge
    intro tooLarge
    have scaled := Nat.mul_le_mul_right d tooLarge
    have scaled' : (coarse + 1) * (factor * d) ≤ fine * d := by
      calc
        (coarse + 1) * (factor * d) = ((coarse + 1) * factor) * d :=
          (mulAssoc (coarse + 1) factor d).symm
        _ ≤ fine * d := scaled
    exact Nat.not_le_of_gt coarseBounds.2 (Nat.le_trans scaled' fineBounds.1)

end JPVerify.CurrencyPaymentBasis
