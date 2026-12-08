import JPVerify.CivilTransition

open JPVerify.CivilTransition

-- Abstract day ordinals around the commencement boundary.
example : classify 100 99 100 (.finalOn 99) = .outsideClause := by decide
example : classify 100 99 100 (.finalOn 100) = .deemedNewApplication := by decide
example : classify 100 99 101 (.finalOn 101) = .deemedNewApplication := by decide
example : classify 100 100 100 .notFinalBeforeCommencement = .outsideClause := by decide
example : classify 100 99 99 .notFinalBeforeCommencement = .outsideClause := by decide
example : classify 100 99 100 .notFinalBeforeCommencement = .deemedNewApplication := by decide
example : classify 100 99 100 .unknown = .needsFinalityEvidence := by decide

#print axioms JPVerify.CivilTransition.finalityBoundary
#print axioms JPVerify.CivilTransition.missingEvidenceDoesNotAuthorize

example : classifyDisposition 100 99 100 = .deemedNewDisposition := by decide
example : classifyDisposition 100 100 100 = .outsideClause := by decide
example : classifyDisposition 100 99 99 = .outsideClause := by decide
example : classify 100 99 100 (.finalOn 99) = .outsideClause ∧
    classifyDisposition 100 99 100 = .deemedNewDisposition := by decide

#print axioms JPVerify.CivilTransition.dispositionBoundary
#print axioms JPVerify.CivilTransition.priorDispositionAndFinalApplication

example : withBasis (.identified [(918, 2)]) (classifyDisposition 100 99 100) =
    .checked .deemedNewDisposition := by decide
example : withBasis (.identified [(926, 2), (918, 2)]) (classifyDisposition 100 99 100) =
    .checked .deemedNewDisposition := by decide
example : withBasis (.identified [(936, 3), (926, 2), (918, 2)])
    (classify 100 99 100 .notFinalBeforeCommencement) =
    .checked .deemedNewApplication := by decide
example : withBasis (.identified [(940, 2), (918, 2)]) (classify 100 99 100 (.finalOn 99)) =
    .checked .outsideClause := by decide
example : withBasis (.identified [(936, 3), (918, 2)]) (classifyDisposition 100 99 100) =
    .outsideListedBasis := by decide
example : withBasis .unknown (classifyDisposition 100 99 100) =
    .needsBasisEvidence := by decide

#print axioms JPVerify.CivilTransition.checkedBasis
#print axioms JPVerify.CivilTransition.absentBasis
