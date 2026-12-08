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
