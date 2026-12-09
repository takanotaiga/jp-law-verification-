namespace JPVerify.RegistrationCommission

inductive Channel where
  | paper | electronic
  deriving DecidableEq

structure Filing where
  channel : Channel
  conveysCommissionInformation : Bool
  paperRequirementsMet : Bool
  electronicRequirementsMet : Bool
  receivedPaperCommission : Bool
  submittedPaperCommission : Bool
  designationDocumentSubmitted : Bool
  promptWrittenNotice : Bool

/-- A projection of the Art. 18 channels where they apply by Art. 16(2).
    Channel-specific authorizations and other procedural facts are external inputs. -/
def suppliesInformation (filing : Filing) : Bool :=
  filing.conveysCommissionInformation && match filing.channel with
  | .paper => filing.paperRequirementsMet
  | .electronic => filing.electronicRequirementsMet

/-- Rule 58-2(3) and (4) attach duties to separate paper events. This checker
    evaluates those duties when triggered and does not decide other procedures. -/
def paperDutiesMet (filing : Filing) : Bool :=
  (!filing.receivedPaperCommission || filing.designationDocumentSubmitted) &&
  (!filing.submittedPaperCommission || filing.promptWrittenNotice)

def compatible (filing : Filing) : Bool :=
  suppliesInformation filing && paperDutiesMet filing

def paperWitness : Filing := ⟨.paper, true, true, false, true, true, true, true⟩

end JPVerify.RegistrationCommission
