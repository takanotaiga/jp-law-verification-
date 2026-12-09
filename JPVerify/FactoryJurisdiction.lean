import JPVerify.BondAdministration

namespace JPVerify.FactoryJurisdiction
open BondAdministration

/-- The source separates the ordinary designation conditions from the
    factory-estate situations where paragraphs 2 and 3 are applied by analogy. -/
def ordinaryDesignation (jurisdictionUndeterminedFromArea application nearestCommonSuperior : Truth) : Truth :=
  jurisdictionUndeterminedFromArea.both (application.both nearestCommonSuperior)

def factoryIncorporation (editionApplies estatePreservation spanningFactory multipleDistrictFactories : Truth) : Truth :=
  match editionApplies with
  | .yes => estatePreservation.both (spanningFactory.either multipleDistrictFactories)
  | _ => .unknown

def civilNonAppeal (unavailableJurisdictionDecision uncertainAreaDecision : Truth) : Truth :=
  unavailableJurisdictionDecision.either uncertainAreaDecision

/-- The verified Factory Mortgage Act reference imports paragraph 2 and
    the non-appeal rule. The decided basis is an established case input. -/
def factoryNonAppeal (incorporation designatedUnderImportedParagraphTwo : Truth) : Truth :=
  incorporation.both designatedUnderImportedParagraphTwo

theorem noNonAppealInferenceWithoutImportedBasis (incorporation : Truth) :
    factoryNonAppeal incorporation .no = .no := by
  cases incorporation <;> rfl

theorem factoryGatewayAcceptsEitherGeometry (condition : Truth) :
    factoryIncorporation .yes .yes .yes condition = .yes ∧
    factoryIncorporation .yes .yes condition .yes = .yes := by
  cases condition <;> exact ⟨rfl, rfl⟩

end JPVerify.FactoryJurisdiction
