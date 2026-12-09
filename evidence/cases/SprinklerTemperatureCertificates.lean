namespace JPVerify.SprinklerTemperatureCertificates
set_option maxRecDepth 8192

structure ScheduleRow where
  lower : Option Nat
  upper : Option Nat
  inclusive : Bool
  value : String

def ScheduleRow.matches (x : Nat) (r : ScheduleRow) : Bool :=
  (r.lower.all (fun lo => lo ≤ x)) &&
  (r.upper.all (fun hi => x < hi || (r.inclusive && x == hi)))

def pick (rows : List ScheduleRow) (x : Nat) : List String :=
  (rows.filter (ScheduleRow.matches x)).map ScheduleRow.value

def wax : List ScheduleRow := [⟨some 114, some 156, true, "三十八度"⟩, ⟨some 158, some 240, true, "六十六度"⟩, ⟨some 242, some 324, true, "百七度"⟩, ⟨some 326, some 406, true, "百四十九度"⟩, ⟨some 408, some 518, true, "百九十一度"⟩, ⟨some 520, some 604, true, "二百四十六度"⟩]
def water : List ScheduleRow := [⟨none, some 150, false, "五十二度"⟩, ⟨some 150, some 242, false, "八十度"⟩, ⟨some 242, some 324, false, "百二十一度"⟩, ⟨some 324, some 400, false, "百五十度"⟩, ⟨some 400, none, false, "百九十度"⟩]
def marking : List ScheduleRow := [⟨none, some 120, false, "黒"⟩, ⟨some 120, some 150, false, "無"⟩, ⟨some 150, some 242, false, "白"⟩, ⟨some 242, some 324, false, "青"⟩, ⟨some 324, some 400, false, "赤"⟩, ⟨some 400, some 520, false, "緑"⟩, ⟨some 520, none, false, "黄"⟩]

theorem cert_a15fe88b31558697906e0a9f5c110679227313a19a6e105dddaf0a4c54a86cae :
  pick wax 157 = [] ∧ pick water 157 = ["八十度"] ∧ pick marking 157 = ["白"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_a15fe88b31558697906e0a9f5c110679227313a19a6e105dddaf0a4c54a86cae

theorem cert_8612002d917370638f33654f936836fde15219f7cd343038005da9eb623b00eb :
  pick wax 241 = [] ∧ pick water 241 = ["八十度"] ∧ pick marking 241 = ["白"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_8612002d917370638f33654f936836fde15219f7cd343038005da9eb623b00eb

theorem cert_297aa75ee5a37f90a6b78f7ce3e89bd8c2f32536352291cde8bf744f6104704d :
  pick wax 325 = [] ∧ pick water 325 = ["百五十度"] ∧ pick marking 325 = ["赤"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_297aa75ee5a37f90a6b78f7ce3e89bd8c2f32536352291cde8bf744f6104704d

theorem cert_a1f6408d08a30d5ec90ba0c47d12e945ce383878aaf72ef59b3ef548d31ebd78 :
  pick wax 407 = [] ∧ pick water 407 = ["百九十度"] ∧ pick marking 407 = ["緑"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_a1f6408d08a30d5ec90ba0c47d12e945ce383878aaf72ef59b3ef548d31ebd78

theorem cert_735b289deb0e2108a5b175fcd4ebf6471c275bd5a3752d624fd9d3efa9bffa03 :
  pick wax 519 = [] ∧ pick water 519 = ["百九十度"] ∧ pick marking 519 = ["緑"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_735b289deb0e2108a5b175fcd4ebf6471c275bd5a3752d624fd9d3efa9bffa03

theorem cert_e7f3e7000b82eb367ea1d302863916ee85e4431a0634a8a8f1483455f3ad2ae5 :
  (List.range 246).all (fun i => (pick wax (2 * (57 + i))).length == 1) = true := rfl
#print axioms cert_e7f3e7000b82eb367ea1d302863916ee85e4431a0634a8a8f1483455f3ad2ae5

end JPVerify.SprinklerTemperatureCertificates
