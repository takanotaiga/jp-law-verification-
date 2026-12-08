namespace JPVerify.CivilEstateRole

/-!
Act No. 24 of 2021, Supplementary Provisions Article 4(1).
The appointment basis and date are supplied facts. Commencement is a
parameter, and the person identifier does not encode any legal status.
-/

inductive AppointmentBasis where
  | formerCivilCode936Paragraph1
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
  deriving DecidableEq, Repr

def classify (commencement observation : Nat) (appointment : Appointment) : Outcome :=
  if observation < commencement then .outsideClause
  else
    match appointment.basis, appointment.appointedOn with
    | .other, _ => .outsideClause
    | .unknown, _ => .needsAppointmentBasis
    | .formerCivilCode936Paragraph1, none => .needsAppointmentDate
    | .formerCivilCode936Paragraph1, some day =>
      if day < commencement then .deemedLiquidator appointment.person else .outsideClause

theorem qualifyingAppointmentPreservesPerson
    (commencement observation day person : Nat)
    (prior : day < commencement) (effective : commencement ≤ observation) :
    classify commencement observation ⟨person, .formerCivilCode936Paragraph1, some day⟩ =
      .deemedLiquidator person := by
  simp [classify, Nat.not_lt.mpr effective, prior]

theorem noDeemingWithoutFormerBasis
    (commencement observation person : Nat) (day : Option Nat) (basis : AppointmentBasis)
    (unconfirmed : basis ≠ .formerCivilCode936Paragraph1) :
    classify commencement observation ⟨person, basis, day⟩ ≠ .deemedLiquidator person := by
  cases basis with
  | formerCivilCode936Paragraph1 => exact (unconfirmed rfl).elim
  | other => simp only [classify]; split <;> simp
  | unknown => simp only [classify]; split <;> simp

end JPVerify.CivilEstateRole
