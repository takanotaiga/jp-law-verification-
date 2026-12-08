import JPVerify.BondAdministration

namespace JPVerify.CivilMortgagePriority

open JPVerify.BondAdministration (Truth)

structure Facts where
  articleApplies : Truth
  allMortgageesAgreed : Truth
  hasInterestedParty : Truth
  allInterestedPartiesConsented : Truth
  priorityChangeRegistered : Truth

/-- Legal effect under the reviewed Civil Code Article 374, conditional on edition,
    transitional and case applicability. Each fact is specific to the change at issue. -/
def effective (facts : Facts) : Truth :=
  match facts.articleApplies with
  | .yes => facts.priorityChangeRegistered.both (facts.allMortgageesAgreed.both
      (facts.hasInterestedParty.negate.either facts.allInterestedPartiesConsented))
  | _ => .unknown

theorem registrationRequired (agreement interest consent : Truth) :
    effective ⟨.yes, agreement, interest, consent, .no⟩ = .no := rfl

theorem interestedPartyConsentRequired :
    effective ⟨.yes, .yes, .yes, .no, .yes⟩ = .no := rfl

theorem consentIrrelevantWithoutInterestedParty (consent : Truth) :
    effective ⟨.yes, .yes, .no, consent, .yes⟩ = .yes := rfl

end JPVerify.CivilMortgagePriority
