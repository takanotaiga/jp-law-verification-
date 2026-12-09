namespace JPVerify.TollRoadOpeningTimingCertificates

inductive RoadClass where
  | nationalMotorway | designatedNationalSegment | other
  deriving DecidableEq

structure Inspection where
  work : Nat
  rank : Nat
  completion : Bool
  passed : Bool

structure Receipt where
  work : Nat
  issued : Nat
  received : Nat
  companyOrPublicCorporation : Bool

def completedBefore (work opening : Nat) (inspection : Inspection) : Prop :=
  inspection.work = work ∧ inspection.completion = true ∧ inspection.passed = true ∧
    inspection.rank < opening

def qualifyingNotice (road : RoadClass) (work : Nat) (inspection : Inspection)
    (notice : Receipt) : Prop :=
  road = .other ∧ notice.work = work ∧ notice.companyOrPublicCorporation = true ∧
    completedBefore work notice.issued inspection ∧ notice.issued ≤ notice.received

def article29DutyCandidate (road : RoadClass) (work opening : Nat) (isRoadAdmin : Bool)
    (inspection : Inspection) (notice : Receipt) : Prop :=
  isRoadAdmin = true ∧ qualifyingNotice road work inspection notice ∧ notice.received ≤ opening

def article29Bar (work opening : Nat) (isTollAdmin : Bool) (inspection : Inspection) : Prop :=
  isTollAdmin = true ∧ ¬ completedBefore work opening inspection

def article28Route (road : RoadClass) : Prop :=
  road = .nationalMotorway ∨ road = .designatedNationalSegment

theorem cert_84229436e7eb842a073d85ab4593e1e401d016c4a26848d915f6bd0d19809a2d :
  ∀ road work opening isRoadAdmin isTollAdmin inspection notice,
  article29DutyCandidate road work opening isRoadAdmin inspection notice →
  ¬ article29Bar work opening isTollAdmin inspection := by
  intro road work opening isRoadAdmin isTollAdmin inspection notice duty barred
  obtain ⟨_, ⟨_, _, _, ⟨matched, finished, passed, prior⟩, posted⟩, beforeOpening⟩ := duty
  exact barred.2 ⟨matched, finished, passed,
    Nat.lt_of_lt_of_le prior (Nat.le_trans posted beforeOpening)⟩
#print axioms cert_84229436e7eb842a073d85ab4593e1e401d016c4a26848d915f6bd0d19809a2d

theorem cert_ba3ee4ff6b1054665cde9a66ab36d93cb2da5c7a2657aa9476cae262ff016af0 :
  ∀ road work inspection notice, article28Route road → ¬ qualifyingNotice road work inspection notice := by
  intro road work inspection notice national noticeValid
  rcases national with motorway | designated
  · exact RoadClass.noConfusion (motorway.symm.trans noticeValid.1)
  · exact RoadClass.noConfusion (designated.symm.trans noticeValid.1)
#print axioms cert_ba3ee4ff6b1054665cde9a66ab36d93cb2da5c7a2657aa9476cae262ff016af0

theorem cert_e4043bfe75bef4c8be176428bddd8d1be64b9ad16b82fae993b89b9bd2827b35 :
  ∀ road work inspection notice, inspection.completion = false →
  ¬ qualifyingNotice road work inspection notice := by
  intro road work inspection notice interim noticeValid
  exact Bool.noConfusion (interim.symm.trans noticeValid.2.2.2.1.2.1)
#print axioms cert_e4043bfe75bef4c8be176428bddd8d1be64b9ad16b82fae993b89b9bd2827b35

theorem cert_38686abffa65241535b84a3fc24d036315861a5a1950d1489e85d218489e01e6 :
  article29DutyCandidate .other 7 3 true ⟨7, 1, true, true⟩ ⟨7, 2, 3, true⟩ ∧
  ¬ article29Bar 7 3 true ⟨7, 1, true, true⟩ := by
  refine ⟨⟨rfl, ⟨rfl, rfl, rfl, ⟨rfl, rfl, rfl, by decide⟩, by decide⟩, Nat.le_refl _⟩, ?_⟩
  exact fun barred => barred.2 ⟨rfl, rfl, rfl, by decide⟩
#print axioms cert_38686abffa65241535b84a3fc24d036315861a5a1950d1489e85d218489e01e6

theorem cert_d9d6b6d29bbeae97c5e4bc8fed11975891541660c24712e75b9415ccfceddd35 :
  3 ≤ (3 : Nat) ∧ article29Bar 7 3 true ⟨7, 4, true, true⟩ ∧
  ¬ article29DutyCandidate .other 7 3 true ⟨7, 4, true, true⟩ ⟨7, 2, 3, true⟩ := by
  refine ⟨Nat.le_refl _, ⟨rfl, ?_⟩, ?_⟩
  · exact fun completed => Nat.not_lt_of_ge (by decide : 3 ≤ 4) completed.2.2.2
  · exact fun duty => Nat.not_lt_of_ge (by decide : 2 ≤ 4) duty.2.1.2.2.2.1.2.2.2
#print axioms cert_d9d6b6d29bbeae97c5e4bc8fed11975891541660c24712e75b9415ccfceddd35

theorem cert_45591b192881aeac77d46e361c9d783ee68039f7043a583515173b2f4fb5a783 :
  article29Bar 7 3 true ⟨8, 1, true, true⟩ ∧
  ¬ qualifyingNotice .other 7 ⟨8, 1, true, true⟩ ⟨7, 2, 3, true⟩ := by
  exact ⟨⟨rfl, fun passed => (by decide : (8 : Nat) ≠ 7) passed.1⟩,
    fun notice => (by decide : (8 : Nat) ≠ 7) notice.2.2.2.1.1⟩
#print axioms cert_45591b192881aeac77d46e361c9d783ee68039f7043a583515173b2f4fb5a783

end JPVerify.TollRoadOpeningTimingCertificates
