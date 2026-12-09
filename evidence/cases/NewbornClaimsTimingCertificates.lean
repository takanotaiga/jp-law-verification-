namespace JPVerify.NewbornClaimsTimingCertificates

def registryTimely (birth notification : Nat) : Prop :=
  birth ≤ notification ∧ notification ≤ birth + 13

def allowanceException (birth application : Nat) : Prop :=
  birth < application ∧ application ≤ birth + 15

def firstAccrualMonth (birth application birthMonth applicationMonth : Nat) : Nat :=
  if birth < application ∧ application ≤ birth + 15
  then birthMonth + 1
  else applicationMonth + 1

theorem cert_334908c5f8858f5907317c2152c8222d78c6a608f8c105636d8698219509cb6e :
  ∀ birth day, birth < day → registryTimely birth day → allowanceException birth day := by
  intro birth day afterBirth registry
  exact ⟨afterBirth, Nat.le_trans registry.2 (Nat.add_le_add_left (by decide : 13 ≤ 15) birth)⟩
#print axioms cert_334908c5f8858f5907317c2152c8222d78c6a608f8c105636d8698219509cb6e

theorem cert_8b1b2d13714c2ee0b6ce15a4c7f3f3e3d00bfc807f77725673eed1f25a58023c :
  ∀ birth birthMonth, ¬ allowanceException birth birth ∧
  firstAccrualMonth birth birth birthMonth birthMonth = birthMonth + 1 := by
  intro birth birthMonth
  refine ⟨fun h => Nat.lt_irrefl birth h.1, ?_⟩
  unfold firstAccrualMonth
  exact if_neg (fun h => Nat.lt_irrefl birth h.1)
#print axioms cert_8b1b2d13714c2ee0b6ce15a4c7f3f3e3d00bfc807f77725673eed1f25a58023c

theorem cert_3dc321f797a7c42fc9c45dc95a803c192c8335924feffbffba579f41da04ae9a :
  ¬ registryTimely 739673 739688 ∧ allowanceException 739673 739688 ∧
  firstAccrualMonth 739673 739688 24313 24314 = 24314 := by unfold registryTimely allowanceException firstAccrualMonth; decide
#print axioms cert_3dc321f797a7c42fc9c45dc95a803c192c8335924feffbffba579f41da04ae9a

theorem cert_f18fa905a551789880b3b835b40277f2c6b8c3621e9b9e2650dd06043635b03b :
  registryTimely 739673 739686 ∧ ¬ allowanceException 739673 739691 ∧
  firstAccrualMonth 739673 739691 24313 24314 = 24315 := by unfold registryTimely allowanceException firstAccrualMonth; decide
#print axioms cert_f18fa905a551789880b3b835b40277f2c6b8c3621e9b9e2650dd06043635b03b

theorem cert_a2517a4fac766e83a44b9b5f7641af77f9f4d0165264e17283d5124e6df362b3 :
  ¬ registryTimely 739673 739687 ∧ allowanceException 739673 739687 ∧
  ¬ registryTimely 739673 739688 ∧ allowanceException 739673 739688 := by unfold registryTimely allowanceException; decide
#print axioms cert_a2517a4fac766e83a44b9b5f7641af77f9f4d0165264e17283d5124e6df362b3

end JPVerify.NewbornClaimsTimingCertificates
