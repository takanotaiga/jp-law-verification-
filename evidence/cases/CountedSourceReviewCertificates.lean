namespace JPVerify.CountedSourceReviewCertificates

theorem cert_9672ef85d0a7c165b31af7b08db90f7b878c46d47eb4ad61de4acc068d1093e4 :
  "前二条に規定する命令並びに左に掲げる命令及び命令の規定は、日本国との平和条約の最初の効力発生の日以後も、法律としての効力を有するものとする。" = "前二条に規定する命令並びに左に掲げる命令及び命令の規定は、日本国との平和条約の最初の効力発生の日以後も、法律としての効力を有するものとする。" ∧ ([1, 2] : List Nat).all (fun article => !([3, 4] : List Nat).contains article) = true := ⟨rfl, rfl⟩
#print axioms cert_9672ef85d0a7c165b31af7b08db90f7b878c46d47eb4ad61de4acc068d1093e4

theorem cert_3e6bbf6f3f633cc403831b501a5c65b5c7955e91ed7182511e0ef62ab273bdd6 :
  "前五号に掲げる事務のほか、工業所有権に関する出願及び登録に関すること（出願課の所掌に属するものを除く。）。" = "前五号に掲げる事務のほか、工業所有権に関する出願及び登録に関すること（出願課の所掌に属するものを除く。）。" ∧ ([1, 2, 3, 4, 5] : List Nat).length = 5 ∧ decide (([1, 2, 3, 4] : List Nat).length < 5) = true := ⟨rfl, rfl, rfl⟩
#print axioms cert_3e6bbf6f3f633cc403831b501a5c65b5c7955e91ed7182511e0ef62ab273bdd6

end JPVerify.CountedSourceReviewCertificates
