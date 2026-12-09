namespace JPVerify.AdultGuardianshipPhasedCertificates

inductive Basis where
  | ordinaryOld | preservedOld | amended

inductive Trigger where
  | guardianship | curatorship | assistance | specialAssistant
  deriving BEq

def consumerBasis (general decision conclusion : Nat) : Basis :=
  if decision < general then .ordinaryOld
  else if conclusion < general then .preservedOld else .amended

def inTriggerScope (basis : Basis) (trigger : Trigger) : Bool :=
  let triggers : List Trigger := match basis with
    | .amended => [.assistance, .specialAssistant]
    | .ordinaryOld => [.guardianship, .curatorship, .assistance]
    | .preservedOld => [.guardianship, .curatorship, .assistance]
  triggers.contains trigger

def invalidUnderArticle (basis : Basis) (trigger : Trigger) (consumerSupplies onlyReason : Bool) : Bool :=
  !consumerSupplies && onlyReason && inTriggerScope basis trigger

inductive Phase where
  | publication | early | general

def Phase.date (published early general : Nat) : Phase → Nat
  | .publication => published
  | .early => early
  | .general => general

def active (published early general day : Nat) (phase : Phase) : Bool :=
  decide (phase.date published early general ≤ day)

theorem cert_aa8943643abeefb7f8cd71ec5b5229f9ea44543dee7d9ce6f549ee52fb5689c3 :
  ([.general, .general, .general] : List Phase) = [.general, .general, .general] := rfl
#print axioms cert_aa8943643abeefb7f8cd71ec5b5229f9ea44543dee7d9ce6f549ee52fb5689c3

theorem cert_3b904a148a4086886807d0073c64a0108eab5395b66929476e95675cf5ac7800 :
  ∀ early general, active 739791 early general 739791 .publication = true := fun _ _ => rfl
#print axioms cert_3b904a148a4086886807d0073c64a0108eab5395b66929476e95675cf5ac7800

theorem cert_71f5901241fc3ae12d1d8eb4442b0d100886eec5dc5925a3a7920aa802bb75eb :
  ∀ early general, 739791 < general → active 739791 early general 739791 .general = false := by
  intro early general h
  exact decide_eq_false (Nat.not_le_of_gt h)
#print axioms cert_71f5901241fc3ae12d1d8eb4442b0d100886eec5dc5925a3a7920aa802bb75eb

theorem cert_136ae792bcd827ab9b957e7552c6100351ff74471cae01a320fd897460b33d1c :
  ∀ early general day, early ≤ day → day < general →
  active 739791 early general day .early = true ∧
  active 739791 early general day .early = true ∧ active 739791 early general day .general = false := by
  intro early general day earlyBound generalBound
  exact ⟨decide_eq_true earlyBound, decide_eq_true earlyBound, decide_eq_false (Nat.not_le_of_gt generalBound)⟩
#print axioms cert_136ae792bcd827ab9b957e7552c6100351ff74471cae01a320fd897460b33d1c

theorem cert_3238efe43d4162ff19a159cc253cc802ae5339cd9e746c8e9eb9992a52a1acf6 :
  ∀ general conclusion, conclusion < general → consumerBasis general general conclusion = .preservedOld := by
  intro general conclusion before
  unfold consumerBasis
  rw [if_neg (Nat.lt_irrefl general), if_pos before]
#print axioms cert_3238efe43d4162ff19a159cc253cc802ae5339cd9e746c8e9eb9992a52a1acf6

theorem cert_19af88d8f9fc325d73e3ee34858e05f0c464a56982f9829845b94d0dd8d73b96 :
  ∀ general, consumerBasis general general general = .amended := by
  intro general
  unfold consumerBasis
  rw [if_neg (Nat.lt_irrefl general), if_neg (Nat.lt_irrefl general)]
#print axioms cert_19af88d8f9fc325d73e3ee34858e05f0c464a56982f9829845b94d0dd8d73b96

theorem cert_49b50a48cae1b60015318270f70f574af449312eda6fcf10fb6b6be33dccdc18 :
  invalidUnderArticle .preservedOld .guardianship false true = true ∧ invalidUnderArticle .amended .guardianship false true = false ∧
  invalidUnderArticle .amended .specialAssistant false true = true ∧ invalidUnderArticle .amended .specialAssistant true true = false ∧
  invalidUnderArticle .amended .specialAssistant false false = false := ⟨rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_49b50a48cae1b60015318270f70f574af449312eda6fcf10fb6b6be33dccdc18

theorem cert_ca2270af2142073d300716dab074c2c96d6b2dee06b8a7f3290f0c9347f6c9da :
  ∀ general earlierContract, earlierContract < general →
  invalidUnderArticle (consumerBasis general general earlierContract) .guardianship false true = true ∧
  invalidUnderArticle (consumerBasis general general general) .guardianship false true = false := by
  intro general earlierContract before
  unfold consumerBasis
  rw [if_neg (Nat.lt_irrefl general), if_pos before, if_neg (Nat.lt_irrefl general), if_neg (Nat.lt_irrefl general)]
  exact ⟨rfl, rfl⟩
#print axioms cert_ca2270af2142073d300716dab074c2c96d6b2dee06b8a7f3290f0c9347f6c9da

end JPVerify.AdultGuardianshipPhasedCertificates
