import JPVerify.CivilEstateRole

open JPVerify.CivilEstateRole

example : classify 100 100 ⟨72, .formerCivilCode936Paragraph1, some 99⟩ =
    .deemedLiquidator 72 := by decide
example : classify 100 100 ⟨72, .formerCivilCode936Paragraph1, some 100⟩ =
    .outsideClause := by decide
example : classify 100 99 ⟨72, .formerCivilCode936Paragraph1, some 98⟩ =
    .outsideClause := by decide
example : classify 100 100 ⟨72, .unknown, some 99⟩ =
    .needsAppointmentBasis := by decide
example : classify 100 100 ⟨72, .formerCivilCode936Paragraph1, none⟩ =
    .needsAppointmentDate := by decide
example : classify 100 100 ⟨72, .other, some 99⟩ =
    .outsideClause := by decide

#print axioms JPVerify.CivilEstateRole.qualifyingAppointmentPreservesPerson
#print axioms JPVerify.CivilEstateRole.noDeemingWithoutFormerBasis

private def old952 : Appointment := ⟨72, .formerCivilCode952Paragraph1, some 99⟩

example : classifyForProvision 100 100 old952 (some ⟨940, some 1⟩) =
    .deemedLiquidator 72 := by decide
example : classifyForProvision 100 100 old952 (some ⟨940, some 2⟩) =
    .outsideClause := by decide
example : classifyForProvision 100 100 old952 (some ⟨953, none⟩) =
    .deemedLiquidator 72 := by decide
example : classifyForProvision 100 100 old952 (some ⟨956, none⟩) =
    .deemedLiquidator 72 := by decide
example : classifyForProvision 100 100 old952 (some ⟨957, none⟩) =
    .outsideClause := by decide
example : classifyForProvision 100 100 old952 none = .needsProvisionEvidence := by decide
example : classifyForProvision 100 100 { old952 with appointedOn := some 100 }
    (some ⟨953, none⟩) = .outsideClause := by decide
example : classifyForProvision 100 100 { old952 with basis := .formerCivilCode936Paragraph1 }
    (some ⟨953, none⟩) = .outsideClause := by decide

#print axioms JPVerify.CivilEstateRole.limitedDeemingPreservesPerson
#print axioms JPVerify.CivilEstateRole.unlistedProvisionIsOutside

example : classifyAppointmentApplication 100 100 .formerCivilCode952Paragraph1 (some 99)
    (.finalOn 99) = .checked .outsideClause := by decide
example : classifyAppointmentApplication 100 100 .formerCivilCode952Paragraph1 (some 99)
    (.finalOn 100) = .checked .deemedNewApplication := by decide
example : classifyAppointmentApplication 100 100 .formerCivilCode952Paragraph1 (some 99)
    .unknown = .checked .needsFinalityEvidence := by decide
example : classifyAppointmentApplication 100 100 .unknown (some 99)
    .unknown = .needsFilingBasis := by decide
example : classifySavings 100 100 old952 (some .appointmentNotice) = .formerTreatment := by decide
example : classifySavings 100 100 old952 (some .rightsWhereNoOneClaimsHeirship) =
    .formerTreatment := by decide
example : classifySavings 100 100 old952 (some .specialBeneficiaryDistribution) =
    .formerTreatmentDespiteNew958TwoParagraph2 := by decide
example : classifySavings 100 100 old952 (some .other) = .outsideClause := by decide
example : classifySavings 100 100 old952 none = .needsMatter := by decide
example : classifySavings 100 100 { old952 with appointedOn := some 100 }
    (some .appointmentNotice) = .outsideClause := by decide

#print axioms JPVerify.CivilEstateRole.appointmentApplicationFinality
#print axioms JPVerify.CivilEstateRole.formerTreatmentDespiteNewShareRule
#print axioms JPVerify.CivilEstateRole.unlistedMatterDoesNotRetainFormerTreatment

example : ¬ formerArticle957Incorporates 927 1 .mainText := by decide
example : formerArticle957Incorporates 927 2 .proviso := by decide
example : formerArticle957Incorporates 927 4 .mainText := by decide
example : ¬ formerArticle957Incorporates 927 5 .mainText := by decide
example : formerArticle957Incorporates 928 1 .mainText := by decide
example : formerArticle957Incorporates 935 1 .proviso := by decide
example : ¬ formerArticle957Incorporates 936 1 .mainText := by decide

#print axioms JPVerify.CivilEstateRole.former957Excludes932Proviso
#print axioms JPVerify.CivilEstateRole.former957Keeps932MainText
