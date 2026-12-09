import JPVerify.ForeignMeasurementFee

namespace JPVerify.ForeignMeasurementTariff
open BondAdministration
open ForeignMeasurementFee (Tonnage meetsTonnage)

structure Band where
  lower : Nat
  upper : Option Nat
  fullYen : Nat
  partialYen : Nat

structure Schedules where
  statutoryMinimum : Nat
  paper : List Band
  electronic : List Band

inductive Operation
  | newMeasurement
  | fullRemeasurement
  | partialRemeasurement (deemedFull : Truth)
  deriving Repr

inductive Status
  | completed
  | withdrawnForApplicantReasons (started : Truth)
  | noLongerRequired (started : Truth)
  | unknown
  deriving Repr

inductive ActualTonnage
  | known (value : Tonnage)
  | indeterminable
  | unknown
  deriving Repr

structure Facts where
  reviewedEdition : Truth
  abroad : Truth
  statutoryTonnage : Option Tonnage
  excludedBoat : Truth
  usingElectronicProcedure : Truth
  operation : Option Operation
  status : Status
  actualTonnage : ActualTonnage
  plannedTonnage : Option Tonnage
  registeredTonnage : Option Tonnage

inductive Basis
  | actual
  | planned
  | registered
  deriving BEq, Repr

inductive Result
  | outOfScope
  | unknown
  | fee (yen : Nat) (basis : Basis)
  deriving BEq, Repr

def Status.covered : Status → Truth
  | .completed => .yes
  | .withdrawnForApplicantReasons started | .noLongerRequired started => started
  | .unknown => .unknown

def Status.mayUseFallback : Status → Bool
  | .withdrawnForApplicantReasons .yes | .noLongerRequired .yes => true
  | _ => false

def Band.contains (band : Band) (tonnage : Tonnage) : Bool :=
  tonnage.denominator != 0 &&
    band.lower * tonnage.denominator ≤ tonnage.numerator &&
    (band.upper.all fun upper => tonnage.numerator < upper * tonnage.denominator)

def Band.amount (band : Band) : Operation → Option Nat
  | .newMeasurement | .fullRemeasurement | .partialRemeasurement .yes => some band.fullYen
  | .partialRemeasurement .no => some band.partialYen
  | .partialRemeasurement .unknown =>
    if band.fullYen == band.partialYen then some band.fullYen else none

def tonnageForFee (facts : Facts) (operation : Operation) : Option (Tonnage × Basis) :=
  match facts.actualTonnage with
  | .known tons => some (tons, .actual)
  | .indeterminable =>
    if facts.status.mayUseFallback then
      match operation with
      | .newMeasurement => facts.plannedTonnage.map (·, .planned)
      | _ => facts.registeredTonnage.map (·, .registered)
    else none
  | .unknown => none

/-- Verifies the yen tariff basis. Payment currency has a separate applicability test. -/
def evaluate (schedules : Schedules) (facts : Facts) : Result :=
  if facts.reviewedEdition != .yes then .unknown
  else
    let vesselCovered := (meetsTonnage schedules.statutoryMinimum facts.statutoryTonnage).both facts.excludedBoat.negate
    match facts.abroad.both (vesselCovered.both facts.status.covered) with
    | .no => .outOfScope
    | .unknown => .unknown
    | .yes =>
      match facts.usingElectronicProcedure, facts.operation with
      | .unknown, _ | _, none => .unknown
      | electronic, some operation =>
        let bands := if electronic == .yes then schedules.electronic else schedules.paper
        match tonnageForFee facts operation with
        | none => .unknown
        | some (tons, basis) =>
          match bands.filter (·.contains tons) with
          | [band] =>
            match band.amount operation with
            | some yen => .fee yen basis
            | none => .unknown
          | _ => .unknown

end JPVerify.ForeignMeasurementTariff
