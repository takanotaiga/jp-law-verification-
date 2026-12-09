namespace JPVerify.CountedSourceReviewCertificates

theorem cert_d30a0186c21b0fe5c14762aa38eeeac35a17910a4a7059a74cf9651c4f71fb56 :
  "前二条に規定する命令並びに左に掲げる命令及び命令の規定は、日本国との平和条約の最初の効力発生の日以後も、法律としての効力を有するものとする。" = "前二条に規定する命令並びに左に掲げる命令及び命令の規定は、日本国との平和条約の最初の効力発生の日以後も、法律としての効力を有するものとする。" ∧ ([1, 2] : List Nat).all (fun article => !([3, 4] : List Nat).contains article) = true := ⟨rfl, rfl⟩
#print axioms cert_d30a0186c21b0fe5c14762aa38eeeac35a17910a4a7059a74cf9651c4f71fb56

theorem cert_6959156473b9f2eb1f729ccbebe85969a6566ec8785a811180baa0e2f24eba24 :
  "前五号に掲げる事務のほか、工業所有権に関する出願及び登録に関すること（出願課の所掌に属するものを除く。）。" = "前五号に掲げる事務のほか、工業所有権に関する出願及び登録に関すること（出願課の所掌に属するものを除く。）。" ∧ ([1, 2, 3, 4, 5] : List Nat).length = 5 ∧ decide (([1, 2, 3, 4] : List Nat).length < 5) = true := ⟨rfl, rfl, rfl⟩
#print axioms cert_6959156473b9f2eb1f729ccbebe85969a6566ec8785a811180baa0e2f24eba24

theorem cert_7ec8e6b3c0445362f6a88f39f11080db87ec050aea3bb4439bc536c5ffa59a81 :
  "特許庁の所掌事務に係る訟務に関する事務の総括に関すること（審判部の所掌に属するものを除く。）。" = "特許庁の所掌事務に係る訟務に関する事務の総括に関すること（審判部の所掌に属するものを除く。）。" := rfl
#print axioms cert_7ec8e6b3c0445362f6a88f39f11080db87ec050aea3bb4439bc536c5ffa59a81

end JPVerify.CountedSourceReviewCertificates
