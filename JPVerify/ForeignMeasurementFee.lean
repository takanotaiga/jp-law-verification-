import JPVerify.BondAdministration

namespace JPVerify.ForeignMeasurementFee
open BondAdministration

/-- The notice quotes this many yen for this many whole currency units. -/
structure Quote where
  currencyUnits : Nat
  yen : Nat
  deriving Repr

/-- The smallest payable unit, expressed as a fraction of a whole currency unit. -/
structure MinimumUnit where
  numerator : Nat
  denominator : Nat
  deriving Repr

structure Facts where
  reviewedEdition : Truth
  abroad : Truth
  measuredOrRemeasured : Truth
  feeYen : Option Nat
  quote : Option Quote
  minimum : Option MinimumUnit
  deriving Repr

structure Floor where
  units : Nat
  remainder : Nat
  deriving BEq, Repr

def Floor.certifies (amount : Floor) (numerator denominator : Nat) : Bool :=
  numerator.beq (amount.units * denominator + amount.remainder) &&
    decide (amount.remainder < denominator)

inductive Result where
  | outOfScope
  | unknown
  | payment (amount : Floor)
  deriving BEq, Repr

def scaledAmount (feeYen : Nat) (quote : Quote) (unit : MinimumUnit) : Nat × Nat :=
  (feeYen * quote.currencyUnits * unit.denominator, quote.yen * unit.numerator)

def evaluate (facts : Facts) : Result :=
  match facts.reviewedEdition with
  | .yes =>
    match facts.abroad.both facts.measuredOrRemeasured with
    | .no => .outOfScope
    | .unknown => .unknown
    | .yes =>
      match facts.feeYen, facts.quote, facts.minimum with
      | some fee, some quote, some unit =>
        if quote.currencyUnits == 0 || quote.yen == 0 || unit.numerator == 0 || unit.denominator == 0 then
          .unknown
        else
          let (numerator, denominator) := scaledAmount fee quote unit
          let amount := Floor.mk (numerator / denominator) (numerator % denominator)
          if amount.certifies numerator denominator then .payment amount else .unknown
      | _, _, _ => .unknown
  | _ => .unknown

/-- Report gross tonnage without rounding values near the statutory cutoff. -/
structure Tonnage where
  numerator : Nat
  denominator : Nat
  deriving Repr

def meetsTonnage (minimum : Nat) : Option Tonnage → Truth
  | none => .unknown
  | some tons =>
    if tons.denominator == 0 then .unknown
    else if minimum * tons.denominator ≤ tons.numerator then .yes else .no

/-- `excludedBoat` is the independently established boat description in Ship Law Article 20. -/
def evaluateUnderShipLaw (minimumTons : Nat) (tonnage : Option Tonnage)
    (excludedBoat : Truth) (facts : Facts) : Result :=
  let vesselCovered := (meetsTonnage minimumTons tonnage).both excludedBoat.negate
  evaluate { facts with measuredOrRemeasured := facts.measuredOrRemeasured.both vesselCovered }

/-- A checked Euclidean remainder bounds the exact converted amount. -/
theorem floorBounds {exactNumerator denominator units remainder : Nat}
    (sum : exactNumerator = units * denominator + remainder)
    (proper : remainder < denominator) :
    units * denominator ≤ exactNumerator ∧ exactNumerator < (units + 1) * denominator := by
  constructor
  · rw [sum]
    exact Nat.le_add_right _ _
  · calc
      exactNumerator = units * denominator + remainder := sum
      _ < units * denominator + denominator := Nat.add_lt_add_left proper _
      _ = (units + 1) * denominator := (Nat.succ_mul _ _).symm

/-- No larger whole number of minimum units stays within the exact amount. -/
theorem maximumUnits {exactNumerator denominator units remainder candidate : Nat}
    (sum : exactNumerator = units * denominator + remainder)
    (proper : remainder < denominator) (fits : candidate * denominator ≤ exactNumerator) :
    candidate ≤ units := by
  apply Nat.le_of_not_gt
  intro larger
  have nextFits : (units + 1) * denominator ≤ candidate * denominator :=
    Nat.mul_le_mul_right denominator larger
  exact Nat.not_lt_of_ge (Nat.le_trans nextFits fits) (floorBounds sum proper).2

private theorem trueOperands {a b : Bool} (checked : (a && b) = true) :
    a = true ∧ b = true := by
  cases a <;> cases b <;> cases checked <;> exact ⟨rfl, rfl⟩

theorem certifiedBounds {amount : Floor} {numerator denominator : Nat}
    (accepted : amount.certifies numerator denominator = true) :
    amount.units * denominator ≤ numerator ∧ numerator < (amount.units + 1) * denominator := by
  have terms := trueOperands accepted
  exact floorBounds (Nat.eq_of_beq_eq_true terms.1) (of_decide_eq_true terms.2)

end JPVerify.ForeignMeasurementFee
