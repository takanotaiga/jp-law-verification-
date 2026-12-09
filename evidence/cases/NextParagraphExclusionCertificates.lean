namespace JPVerify.NextParagraphExclusionCertificates

inductive ScopeReading where
  | nextParagraphSubject | nextParagraphProhibition

def approvalBan (application special criteria : Bool) : Bool :=
  application && special && !criteria

def nextScope (reading : ScopeReading) (special criteria : Bool) : Bool :=
  match reading with
  | .nextParagraphSubject => special
  | .nextParagraphProhibition => special && !criteria

def approvalDuty (reading : ScopeReading) (application disqualified special criteria : Bool) : Bool :=
  application && !disqualified && !(nextScope reading special criteria)

def coactive (reading : ScopeReading) (application disqualified special criteria : Bool) : Bool :=
  approvalDuty reading application disqualified special criteria && approvalBan application special criteria

theorem cert_eac4356e151264708ad8351c8eb25620b3d9382f28c79e11fea1d600794f8717 :
  ∀ reading application disqualified special criteria, coactive reading application disqualified special criteria = false := by
  intro reading application disqualified special criteria
  cases reading <;> cases application <;> cases disqualified <;> cases special <;> cases criteria <;> rfl
#print axioms cert_eac4356e151264708ad8351c8eb25620b3d9382f28c79e11fea1d600794f8717

theorem cert_47a38a41ae35cbd2e556deede137be7cae8af3b7a97d8eeb86bd180a3585cb85 :
  approvalDuty .nextParagraphSubject true false true true = false ∧ approvalDuty .nextParagraphProhibition true false true true = true ∧ approvalBan true true true = false := ⟨rfl, rfl, rfl⟩
#print axioms cert_47a38a41ae35cbd2e556deede137be7cae8af3b7a97d8eeb86bd180a3585cb85

theorem cert_f60d7e3c160f772b84cc6d9ddd78458905ec8102acaf8ccc81e170bd4238b81b :
  ((true && !false) && approvalBan true true false) = true := rfl
#print axioms cert_f60d7e3c160f772b84cc6d9ddd78458905ec8102acaf8ccc81e170bd4238b81b

end JPVerify.NextParagraphExclusionCertificates
