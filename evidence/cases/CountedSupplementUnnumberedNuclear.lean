namespace JPVerify.CountedSupplementUnnumberedNuclear

theorem cert_19c6a04a3e6cb2d4085da3c6ab3099264e43aa2b5763d7bc869ab4a62e0fd974 :
  ([2, 3, 4, 5, 6] : List Nat).filter (fun n => !([1, 3, 6] : List Nat).contains n) = [2, 4, 5] := rfl
#print axioms cert_19c6a04a3e6cb2d4085da3c6ab3099264e43aa2b5763d7bc869ab4a62e0fd974

theorem cert_19f4c6656a263899896e799a29b5bc8fa746e63c2641854fef84c67111ab5b9d :
  ([2, 3, 4, 5, 6] : List Nat).filter (fun n => !([1, 3, 6] : List Nat).contains n) = [2, 4, 5] := rfl
#print axioms cert_19f4c6656a263899896e799a29b5bc8fa746e63c2641854fef84c67111ab5b9d

end JPVerify.CountedSupplementUnnumberedNuclear
