namespace JPVerify.PrivacyExistenceNoticeCertificates

inductive Decision where
  | nonDisclosure | none
  deriving DecidableEq

structure Reason where
  legalBasis : Nat
  protectedCategory : Nat
  publicExplanation : Nat
  statesPresence : Option Bool
  deriving DecidableEq

structure Reply where
  decision : Decision
  written : Bool
  reasoning : Option Reason
  deriving DecidableEq

def writtenDecision (reply : Reply) : Prop :=
  reply.decision = .nonDisclosure ∧ reply.written = true

def statesReason (reply : Reply) : Prop := ∃ reason, reply.reasoning = some reason

def sameAcrossRecordStates (policy : Bool → Reply) : Prop := policy false = policy true

def safeNotice (category explanation : Nat) (_present : Bool) : Reply :=
  ⟨.nonDisclosure, true, some ⟨81, category, explanation, none⟩⟩

def treatedAsAbsent (present : Bool) : Reply :=
  if present then safeNotice 4 0 true
  else ⟨.nonDisclosure, true, some ⟨82, 0, 0, some false⟩⟩

def recordsAffectReason (present : Bool) : Reply :=
  safeNotice 4 (if present then 1 else 0) present

def silent (_present : Bool) : Reply := ⟨.none, false, none⟩

theorem cert_382d8166e07579c1a69078da73d8769932b8f84946f23b3e79356e25a987751f :
  ∀ category explanation, sameAcrossRecordStates (safeNotice category explanation) ∧
  (∀ present, writtenDecision (safeNotice category explanation present) ∧
    statesReason (safeNotice category explanation present)) := by
  intro category explanation
  exact ⟨rfl, fun _ => ⟨⟨rfl, rfl⟩, ⟨⟨81, category, explanation, none⟩, rfl⟩⟩⟩
#print axioms cert_382d8166e07579c1a69078da73d8769932b8f84946f23b3e79356e25a987751f

theorem cert_bff247073d6bacb27dad679ae9ed9fd03dfd03ce59b362dcde9205713cc265b4 :
  (∀ present, writtenDecision (treatedAsAbsent present) ∧ statesReason (treatedAsAbsent present)) ∧
  ¬ sameAcrossRecordStates treatedAsAbsent := by
  refine ⟨?_, by unfold sameAcrossRecordStates; decide⟩
  intro present
  cases present
  · exact ⟨⟨rfl, rfl⟩, ⟨⟨82, 0, 0, some false⟩, rfl⟩⟩
  · exact ⟨⟨rfl, rfl⟩, ⟨⟨81, 4, 0, none⟩, rfl⟩⟩
#print axioms cert_bff247073d6bacb27dad679ae9ed9fd03dfd03ce59b362dcde9205713cc265b4

theorem cert_e54506824febc4af9585171056ec7235bc597f8a72a0cb33981dc8983ca03762 :
  (∀ present, writtenDecision (recordsAffectReason present) ∧
  (recordsAffectReason present).reasoning.map Reason.statesPresence = some none) ∧
  ¬ sameAcrossRecordStates recordsAffectReason := by
  exact ⟨fun _ => ⟨⟨rfl, rfl⟩, rfl⟩, by unfold sameAcrossRecordStates; decide⟩
#print axioms cert_e54506824febc4af9585171056ec7235bc597f8a72a0cb33981dc8983ca03762

theorem cert_7697ce8b4a6b733690d6ad484096906b6356da3a446dd2d3bfec8c7161126ada :
  sameAcrossRecordStates silent ∧ (∀ present, ¬ writtenDecision (silent present)) := by
  exact ⟨rfl, fun _ h => Bool.noConfusion h.2⟩
#print axioms cert_7697ce8b4a6b733690d6ad484096906b6356da3a446dd2d3bfec8c7161126ada

theorem cert_3a9a5322497b9e415daf529b4b732fcd7c01e9257b1b19d6711909fc62d5e001 :
  ∀ policy, sameAcrossRecordStates policy →
  (policy false).reasoning = (policy true).reasoning ∧ (policy false).written = (policy true).written := by
  intro policy same
  exact ⟨congrArg Reply.reasoning same, congrArg Reply.written same⟩
#print axioms cert_3a9a5322497b9e415daf529b4b732fcd7c01e9257b1b19d6711909fc62d5e001

end JPVerify.PrivacyExistenceNoticeCertificates
