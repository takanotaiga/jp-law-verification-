namespace JPVerify.OkinawaHotelAppendixCertificates

theorem cert_6d211fc199bf2e18fe4e01a7893dc8d3fdcc0282c3b443b0908f5a249467de40 :
  ([1, 3] : List Nat).all (fun schedule => decide (1 ≤ schedule ∧ schedule ≤ 3)) = true ∧
  ([] : List String).isEmpty = true ∧
  decide (19930401 < 20030707 ∧ 19930401 < 20090401) = true := ⟨rfl, rfl, rfl⟩
#print axioms cert_6d211fc199bf2e18fe4e01a7893dc8d3fdcc0282c3b443b0908f5a249467de40

end JPVerify.OkinawaHotelAppendixCertificates
