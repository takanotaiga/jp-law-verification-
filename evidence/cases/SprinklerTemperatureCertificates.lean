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

theorem cert_72df38dd66736835ff0d60d7d0079fd999485fccb11d48f5013ab0817af1b8cd :
  pick wax 157 = [] ∧ pick water 157 = ["八十度"] ∧ pick marking 157 = ["白"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_72df38dd66736835ff0d60d7d0079fd999485fccb11d48f5013ab0817af1b8cd

theorem cert_9d617908f7f4526cc285f447d8e3dc496da951a01d52b6aa1fc41dc773a5226f :
  pick wax 241 = [] ∧ pick water 241 = ["八十度"] ∧ pick marking 241 = ["白"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_9d617908f7f4526cc285f447d8e3dc496da951a01d52b6aa1fc41dc773a5226f

theorem cert_5eb065280c6ca1acbca066b0bdfafa14ad754ce4d448813065067996e4731f4d :
  pick wax 325 = [] ∧ pick water 325 = ["百五十度"] ∧ pick marking 325 = ["赤"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_5eb065280c6ca1acbca066b0bdfafa14ad754ce4d448813065067996e4731f4d

theorem cert_c2af697504b6ed920610a65dc70fc335d132a52b7c5ae6cc8eafde7d6d49a93f :
  pick wax 407 = [] ∧ pick water 407 = ["百九十度"] ∧ pick marking 407 = ["緑"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_c2af697504b6ed920610a65dc70fc335d132a52b7c5ae6cc8eafde7d6d49a93f

theorem cert_0c7631a198f3c1235d5a1fb27f25058107be74a802d9c81eba32186b138c0ead :
  pick wax 519 = [] ∧ pick water 519 = ["百九十度"] ∧ pick marking 519 = ["緑"] := ⟨rfl, rfl, rfl⟩
#print axioms cert_0c7631a198f3c1235d5a1fb27f25058107be74a802d9c81eba32186b138c0ead

theorem cert_36ff06679509d7d53c971d459d51b9fb5fbc79967c40c0757023d4ea943c37d8 :
  (List.range 246).all (fun i => (pick wax (2 * (57 + i))).length == 1) = true := rfl
#print axioms cert_36ff06679509d7d53c971d459d51b9fb5fbc79967c40c0757023d4ea943c37d8

end JPVerify.SprinklerTemperatureCertificates
