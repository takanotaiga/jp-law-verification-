namespace JPVerify.CountedSupplement1962Certificates

theorem cert_b789fb3e36f2c23fc5ac9f8aeff01ad07e17b543fc8270eb48b3e7946831c4ad :
  ([1, 2, 3, 4, 5, 6, 7, 8] : List Nat).filter (fun n => !([1, 2, 3, 4, 5, 6] : List Nat).contains n) = [7, 8] := rfl
#print axioms cert_b789fb3e36f2c23fc5ac9f8aeff01ad07e17b543fc8270eb48b3e7946831c4ad

theorem cert_aa848a04a0f7b93023674a651a50fd96f5339da89e9a7ffb00eed9141e997f3b :
  ([1, 2, 3, 4, 5, 6, 7, 8] : List Nat).filter (fun n => !([1, 2, 3, 4, 5, 6, 7, 8] : List Nat).contains n) = [] := rfl
#print axioms cert_aa848a04a0f7b93023674a651a50fd96f5339da89e9a7ffb00eed9141e997f3b

theorem cert_0c807ea23f0abcd5e200f2a7381726e5bfd6217d78696224832337f1a86cd0e9 :
  ([1, 2, 3, 4, 5, 6, 7, 8] : List Nat).filter (fun n => !([1, 2, 3, 4, 5, 6, 8] : List Nat).contains n) = [7] := rfl
#print axioms cert_0c807ea23f0abcd5e200f2a7381726e5bfd6217d78696224832337f1a86cd0e9

theorem cert_114bd7cf917462333e43a13371d5b02f1cf911811bfd86b195eb9a05dd88a55b :
  ([1, 2, 3, 4, 5, 6, 7, 8] : List Nat).filter (fun n => !([1, 2, 3, 4, 5, 8] : List Nat).contains n) = [6, 7] := rfl
#print axioms cert_114bd7cf917462333e43a13371d5b02f1cf911811bfd86b195eb9a05dd88a55b

theorem cert_a1f8a15666897654f64c201b019f6a950d8a0aad69f64286305fb718cae2ca94 :
  ([1, 2, 3, 4, 5, 6, 7, 8] : List Nat).filter (fun n => !([1, 2, 3, 5, 6] : List Nat).contains n) = [4, 7, 8] := rfl
#print axioms cert_a1f8a15666897654f64c201b019f6a950d8a0aad69f64286305fb718cae2ca94

end JPVerify.CountedSupplement1962Certificates
