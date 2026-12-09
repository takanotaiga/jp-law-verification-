namespace JPVerify.CountedSourceReviewCertificates

theorem cert_f99cd331de0ad87561c9606076809116363c5c960f862209595e49c66627f765 :
  "前二条に規定する命令並びに左に掲げる命令及び命令の規定は、日本国との平和条約の最初の効力発生の日以後も、法律としての効力を有するものとする。" = "前二条に規定する命令並びに左に掲げる命令及び命令の規定は、日本国との平和条約の最初の効力発生の日以後も、法律としての効力を有するものとする。" ∧ ([1, 2] : List Nat).all (fun article => !([3, 4] : List Nat).contains article) = true := ⟨rfl, rfl⟩
#print axioms cert_f99cd331de0ad87561c9606076809116363c5c960f862209595e49c66627f765

theorem cert_ff56acfeec41170fa9766d4074dc8668ce5c08dd0b8ee4ea02e5c10586a44cc1 :
  "前五号に掲げる事務のほか、工業所有権に関する出願及び登録に関すること（出願課の所掌に属するものを除く。）。" = "前五号に掲げる事務のほか、工業所有権に関する出願及び登録に関すること（出願課の所掌に属するものを除く。）。" ∧ ([1, 2, 3, 4, 5] : List Nat).length = 5 ∧ decide (([1, 2, 3, 4] : List Nat).length < 5) = true := ⟨rfl, rfl, rfl⟩
#print axioms cert_ff56acfeec41170fa9766d4074dc8668ce5c08dd0b8ee4ea02e5c10586a44cc1

theorem cert_0b6f3b1633d4c0d9f68582fb6e48fffe943343e40b629d0259c4140b7a8f1555 :
  "特許庁の所掌事務に係る訟務に関する事務の総括に関すること（審判部の所掌に属するものを除く。）。" = "特許庁の所掌事務に係る訟務に関する事務の総括に関すること（審判部の所掌に属するものを除く。）。" := rfl
#print axioms cert_0b6f3b1633d4c0d9f68582fb6e48fffe943343e40b629d0259c4140b7a8f1555

end JPVerify.CountedSourceReviewCertificates
