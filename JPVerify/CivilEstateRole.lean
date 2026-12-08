namespace JPVerify.CivilEstateRole

/-!
Act No. 24 of 2021, Supplementary Provisions Article 4(1) and (2).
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

end JPVerify.CivilEstateRole
