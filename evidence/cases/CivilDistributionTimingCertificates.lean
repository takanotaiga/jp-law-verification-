namespace JPVerify.CivilDistributionTimingCertificates

def postCommencement (commencement petition : Nat) : Prop := commencement ≤ petition

def managementEffective (commencement petition endOfWait orderedAt : Nat)
    (restrictedDebt localSupport final : Bool) : Prop :=
  final = true ∧ (postCommencement commencement petition → restrictedDebt = true → localSupport = false → endOfWait ≤ orderedAt)

def distributionBarred (commencement petition endOfWait attemptedAt : Nat)
    (restrictedDebt : Bool) (supportClaims : List Bool) : Prop :=
  postCommencement commencement petition ∧ restrictedDebt = true ∧ supportClaims.any id = false ∧ attemptedAt < endOfWait

theorem cert_2f13c791a339d85cecd99e855493f4f83c6543b4cf81e55f78e2efb387de6c04 :
  ∀ commencement petition endOfWait orderedAt noticeTime restrictedDebt localSupport final supportClaims,
  managementEffective commencement petition endOfWait orderedAt restrictedDebt localSupport final →
  (localSupport = true → supportClaims.any id = true) → orderedAt ≤ noticeTime →
  ¬ distributionBarred commencement petition endOfWait noticeTime restrictedDebt supportClaims := by
  intro commencement petition endOfWait orderedAt noticeTime restrictedDebt localSupport final supportClaims order admits within bar
  obtain ⟨modern, protectedClaim, noneQualify, tooEarly⟩ := bar
  have localExcluded : localSupport = false := by
    cases localSupport
    · rfl
    · have included := admits rfl
      rw [noneQualify] at included
      exact Bool.noConfusion included
  exact Nat.not_lt_of_ge (Nat.le_trans (order.2 modern protectedClaim localExcluded) within) tooEarly
#print axioms cert_2f13c791a339d85cecd99e855493f4f83c6543b4cf81e55f78e2efb387de6c04

theorem cert_92e814bef5fcfc764bed61338d82f97b54346ee9ff9bac8953ef7105ca362060 :
  ∀ commencement petition endOfWait orderedAt, petition < commencement →
  managementEffective commencement petition endOfWait orderedAt true false true ∧
  ¬ distributionBarred commencement petition endOfWait orderedAt true [false] := by
  intro commencement petition endOfWait orderedAt earlier
  exact ⟨⟨rfl, fun h _ _ => False.elim (Nat.not_le_of_gt earlier h)⟩, fun h => Nat.not_le_of_gt earlier h.1⟩
#print axioms cert_92e814bef5fcfc764bed61338d82f97b54346ee9ff9bac8953ef7105ca362060

theorem cert_914963876a545e45b3a3ca2c2d543e2ca4b28dd49eb533834ed3b345fa9a9bc2 :
  distributionBarred 737516 737516 28 7 true [false] ∧
  ¬ managementEffective 737516 737516 28 7 true false true := by
  exact ⟨⟨Nat.le_refl _, rfl, rfl, by decide⟩, fun h => Nat.not_le_of_gt (by decide : 7 < 28) (h.2 (Nat.le_refl _) rfl rfl)⟩
#print axioms cert_914963876a545e45b3a3ca2c2d543e2ca4b28dd49eb533834ed3b345fa9a9bc2

theorem cert_af1d9acc12ae6d5729ba70c156f990b6e4ab5affa5447f9bb893508990eb365e :
  ∀ endOfWait, managementEffective 737516 737516 endOfWait endOfWait true false true ∧
  ¬ distributionBarred 737516 737516 endOfWait endOfWait true [false] := by
  intro wait
  exact ⟨⟨rfl, fun _ _ _ => Nat.le_refl _⟩, fun h => Nat.lt_irrefl _ h.2.2.2⟩
#print axioms cert_af1d9acc12ae6d5729ba70c156f990b6e4ab5affa5447f9bb893508990eb365e

theorem cert_616609a1fa97bcc54413ec51cee68d214bc09e8994144886a647d40234556eb7 :
  ¬ distributionBarred 737516 737516 28 7 true [false, true] ∧
  ¬ managementEffective 737516 737516 28 7 true false true := by
  exact ⟨fun h => Bool.noConfusion h.2.2.1, fun h => Nat.not_le_of_gt (by decide : 7 < 28) (h.2 (Nat.le_refl _) rfl rfl)⟩
#print axioms cert_616609a1fa97bcc54413ec51cee68d214bc09e8994144886a647d40234556eb7

end JPVerify.CivilDistributionTimingCertificates
