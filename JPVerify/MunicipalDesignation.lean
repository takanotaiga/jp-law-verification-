import JPVerify.BondAdministration

namespace JPVerify.MunicipalDesignation
open JPVerify.BondAdministration (Truth exceedsOrMeets)

structure Facts where
  municipalityIsCity : Truth
  population : Option Nat
  designatedByOrder : Truth
  functionListedInStatute : Truth
  prefecturalCompetence : Truth
  functionTransferredByOrder : Truth

/-- Conditions for the authority in the reviewed lead of Article 252-19(1).
    Its caller supplies the legal population and rules applicable to the case. -/
def authority (minimum : Nat) (facts : Facts) : Truth :=
  facts.municipalityIsCity.both (
    (exceedsOrMeets minimum facts.population).both (
      facts.designatedByOrder.both (
        facts.functionListedInStatute.both (
          facts.prefecturalCompetence.both facts.functionTransferredByOrder))))

theorem designationRequired (minimum : Nat) (city listed competent transferred : Truth)
    (population : Option Nat) :
    authority minimum ⟨city, population, .no, listed, competent, transferred⟩ = .no := by
  unfold authority
  cases city <;> cases exceedsOrMeets minimum population <;> rfl

theorem transferRequired (minimum : Nat) (city designated listed competent : Truth)
    (population : Option Nat) :
    authority minimum ⟨city, population, designated, listed, competent, .no⟩ = .no := by
  unfold authority
  cases city <;> cases exceedsOrMeets minimum population <;>
    cases designated <;> cases listed <;> cases competent <;> rfl

def observedAboveWithoutDesignation (minimum : Nat) (names : List String)
    (observation : String × Nat) : Bool :=
  minimum ≤ observation.2 && !names.contains observation.1

structure EntrustedFunction where
  localBodyHandlesUnderLawOrOrder : Truth
  relatesToOriginalNationalRole : Truth
  nationalAssuranceEspeciallyNecessary : Truth
  specificallyPrescribedByLawOrOrder : Truth

/-- Conditions jointly stated in Article 2(9)(1). The four classifications are case facts. -/
def typeOne (facts : EntrustedFunction) : Truth :=
  facts.localBodyHandlesUnderLawOrOrder.both (
    facts.relatesToOriginalNationalRole.both (
      facts.nationalAssuranceEspeciallyNecessary.both facts.specificallyPrescribedByLawOrOrder))

theorem specificPrescriptionRequired (atLocalLevel national necessity : Truth) :
    typeOne ⟨atLocalLevel, national, necessity, .no⟩ = .no := by
  cases atLocalLevel <;> cases national <;> cases necessity <;> rfl

end JPVerify.MunicipalDesignation
