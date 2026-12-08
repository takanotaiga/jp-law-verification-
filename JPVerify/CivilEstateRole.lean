import JPVerify.CivilTransition

namespace JPVerify.CivilEstateRole

/-!
Act No. 24 of 2021, Supplementary Provisions Article 4.
The appointment basis and date are supplied facts. Commencement is a
parameter, and the person identifier does not encode any legal status.
-/

inductive AppointmentBasis where
  | formerCivilCode936Paragraph1
  | formerCivilCode952Paragraph1
  | other
  | unknown
  deriving DecidableEq, Repr

structure Appointment where
  person : Nat
  basis : AppointmentBasis
  appointedOn : Option Nat
  deriving DecidableEq, Repr

inductive Outcome where
  | deemedLiquidator (person : Nat)
  | outsideClause
  | needsAppointmentBasis
  | needsAppointmentDate
  | needsProvisionEvidence
  deriving DecidableEq, Repr

private def classifyForBasis (required : AppointmentBasis) (commencement observation : Nat)
    (appointment : Appointment) : Outcome :=
  if observation < commencement then .outsideClause
  else if appointment.basis = .unknown then .needsAppointmentBasis
  else if appointment.basis ≠ required then .outsideClause
  else
    match appointment.appointedOn with
    | none => .needsAppointmentDate
    | some day =>
      if day < commencement then .deemedLiquidator appointment.person else .outsideClause

def classify (commencement observation : Nat) (appointment : Appointment) : Outcome :=
  classifyForBasis .formerCivilCode936Paragraph1 commencement observation appointment

structure Provision where
  article : Nat
  paragraph : Option Nat
  deriving DecidableEq, Repr

/-- The article range in paragraph 2 is inclusive. Article 940 is limited to paragraph 1. -/
abbrev coveredProvision (provision : Provision) : Prop :=
  (provision.article = 940 ∧ provision.paragraph = some 1) ∨
    (953 ≤ provision.article ∧ provision.article ≤ 956)

/-- The supplied target must be a provision identified in the new Civil Code. -/
def classifyForProvision (commencement observation : Nat) (appointment : Appointment)
    (target : Option Provision) : Outcome :=
  if observation < commencement then .outsideClause
  else
    match target with
    | none => .needsProvisionEvidence
    | some provision =>
      if coveredProvision provision then
        classifyForBasis .formerCivilCode952Paragraph1 commencement observation appointment
      else .outsideClause

theorem qualifyingAppointmentPreservesPerson
    (commencement observation day person : Nat)
    (prior : day < commencement) (effective : commencement ≤ observation) :
    classify commencement observation ⟨person, .formerCivilCode936Paragraph1, some day⟩ =
      .deemedLiquidator person := by
  simp [classify, classifyForBasis, Nat.not_lt.mpr effective, prior]

theorem noDeemingWithoutFormerBasis
    (commencement observation person : Nat) (day : Option Nat) (basis : AppointmentBasis)
    (unconfirmed : basis ≠ .formerCivilCode936Paragraph1) :
    classify commencement observation ⟨person, basis, day⟩ ≠ .deemedLiquidator person := by
  unfold classify classifyForBasis
  split
  · intro impossible
    exact Outcome.noConfusion impossible
  · split
    · intro impossible
      exact Outcome.noConfusion impossible
    · intro impossible
      exact Outcome.noConfusion impossible

theorem limitedDeemingPreservesPerson (commencement observation day person : Nat)
    (target : Provision) (prior : day < commencement) (effective : commencement ≤ observation)
    (covered : coveredProvision target) :
    classifyForProvision commencement observation ⟨person, .formerCivilCode952Paragraph1, some day⟩
      (some target) = .deemedLiquidator person := by
  simp [classifyForProvision, classifyForBasis, Nat.not_lt.mpr effective, covered, prior]

theorem unlistedProvisionIsOutside (commencement observation : Nat) (appointment : Appointment)
    (target : Provision) (excluded : ¬ coveredProvision target) :
    classifyForProvision commencement observation appointment (some target) = .outsideClause := by
  by_cases before : observation < commencement <;> simp [classifyForProvision, before, excluded]

inductive ApplicationOutcome where
  | checked (result : CivilTransition.Result)
  | outsideBasis
  | needsFilingBasis
  | needsFilingDate
  deriving DecidableEq, Repr

/-- Paragraph 3 concerns the filing, and uses the same finality boundary as Article 2(2). -/
def classifyAppointmentApplication (commencement observation : Nat)
    (basis : AppointmentBasis) (filed : Option Nat)
    (finality : CivilTransition.Finality) : ApplicationOutcome :=
  match basis, filed with
  | .unknown, _ => .needsFilingBasis
  | .formerCivilCode952Paragraph1, none => .needsFilingDate
  | .formerCivilCode952Paragraph1, some day =>
    .checked (CivilTransition.classify commencement day observation finality)
  | _, _ => .outsideBasis

theorem appointmentApplicationFinality (commencement filed observation finalDay : Nat) :
    classifyAppointmentApplication commencement observation .formerCivilCode952Paragraph1
      (some filed) (.finalOn finalDay) = .checked .deemedNewApplication ↔
      filed < commencement ∧ commencement ≤ observation ∧ commencement ≤ finalDay := by
  simpa [classifyAppointmentApplication] using
    (CivilTransition.finalityBoundary commencement filed observation finalDay)

inductive SavingsMatter where
  | appointmentNotice
  | creditorOrLegateeNoticeOrDemand
  | paymentToCreditorOrLegatee
  | conversionForPayment
  | creditorOrLegateeParticipationInConversion
  | liabilityForImproperPayment
  | heirSearchNotice
  | rightsOfNonClaimingCreditorOrLegatee
  | rightsWhereNoOneClaimsHeirship
  | specialBeneficiaryDistribution
  | other
  deriving DecidableEq, Repr

inductive SavingsOutcome where
  | formerTreatment
  | formerTreatmentDespiteNew958TwoParagraph2
  | outsideClause
  | needsMatter
  | needsAppointmentBasis
  | needsAppointmentDate
  deriving DecidableEq, Repr

/-- Paragraphs 4 and 5 preserve prior treatment for their identified matters. -/
def classifySavings (commencement observation : Nat) (appointment : Appointment)
    (matter : Option SavingsMatter) : SavingsOutcome :=
  match classifyForBasis .formerCivilCode952Paragraph1 commencement observation appointment with
  | .deemedLiquidator _ =>
    match matter with
    | none => .needsMatter
    | some .other => .outsideClause
    | some .specialBeneficiaryDistribution => .formerTreatmentDespiteNew958TwoParagraph2
    | some .appointmentNotice
    | some .creditorOrLegateeNoticeOrDemand
    | some .paymentToCreditorOrLegatee
    | some .conversionForPayment
    | some .creditorOrLegateeParticipationInConversion
    | some .liabilityForImproperPayment
    | some .heirSearchNotice
    | some .rightsOfNonClaimingCreditorOrLegatee
    | some .rightsWhereNoOneClaimsHeirship => .formerTreatment
  | .needsAppointmentBasis => .needsAppointmentBasis
  | .needsAppointmentDate => .needsAppointmentDate
  | _ => .outsideClause

theorem formerTreatmentDespiteNewShareRule (commencement observation day person : Nat)
    (prior : day < commencement) (effective : commencement ≤ observation) :
    classifySavings commencement observation ⟨person, .formerCivilCode952Paragraph1, some day⟩
      (some .specialBeneficiaryDistribution) = .formerTreatmentDespiteNew958TwoParagraph2 := by
  simp [classifySavings, classifyForBasis, Nat.not_lt.mpr effective, prior]

theorem unlistedMatterDoesNotRetainFormerTreatment (commencement observation : Nat)
    (appointment : Appointment) :
    classifySavings commencement observation appointment (some .other) ≠ .formerTreatment := by
  unfold classifySavings
  split <;> intro impossible <;> exact SavingsOutcome.noConfusion impossible

inductive Passage where
  | mainText
  | proviso
  deriving DecidableEq, Repr

/-- Encodes the express citation range of former Article 957(2).
Existence and applicability of a particular paragraph are separate predicates. -/
abbrev formerArticle957Incorporates (article paragraph : Nat) (passage : Passage) : Prop :=
  (article = 927 ∧ 2 ≤ paragraph ∧ paragraph ≤ 4) ∨
    (928 ≤ article ∧ article ≤ 935 ∧ ¬ (article = 932 ∧ passage = .proviso))

theorem former957Excludes932Proviso (paragraph : Nat) :
    ¬ formerArticle957Incorporates 932 paragraph .proviso := by
  simp [formerArticle957Incorporates]

theorem former957Keeps932MainText (paragraph : Nat) :
    formerArticle957Incorporates 932 paragraph .mainText :=
  Or.inr ⟨by decide, by decide, fun impossible => Passage.noConfusion impossible.2⟩

end JPVerify.CivilEstateRole
