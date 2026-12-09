namespace JPVerify.PublicWorkGuaranteeNumber
set_option maxRecDepth 8192
def sourceText : String := "公共工事の前払金保証事業に関する法律（昭和二十七年法律第八十四号）第二条第四項に規定する保証事業会社により同条第二項に規定する前払金の保証された工事の代価"
def laterTexts : List String := ["公共工事の前払金保証事業に関する法律（昭和二十七年法律第百八十四号）第二条第四項に規定する保証事業会社により同条第二項に規定する前払金の保証された工事の代価", "公共工事の前払金保証事業に関する法律（昭和二十七年法律第百八十四号）第二条第四項に規定する保証事業会社により同条第二項に規定する前払金の保証された工事の代価", "公共工事の前払金保証事業に関する法律（昭和二十七年法律第百八十四号）第二条第四項に規定する保証事業会社により同条第二項に規定する前払金の保証された工事の代価"]
def correctedText : String := "公共工事の前払金保証事業に関する法律（昭和二十七年法律第百八十四号）第二条第四項に規定する保証事業会社により同条第二項に規定する前払金の保証された工事の代価"
theorem cert_4277d8fb4cdf3d67dc42ff2a7509af146b453f9596bc51706403f70fb1c38804 :
    (sourceText.toList.drop 19).take 20 = ("昭和二十七年法律第八十四号）第二条第四項" : String).toList ∧
    ("昭和二十七年法律第八十四号" == "昭和二十七年法律第百八十四号") = false ∧
    sourceText.toList.take 28 ++ ['百'] ++ sourceText.toList.drop 28 = correctedText.toList ∧
    laterTexts = [correctedText, correctedText, correctedText] :=
  ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_4277d8fb4cdf3d67dc42ff2a7509af146b453f9596bc51706403f70fb1c38804
end JPVerify.PublicWorkGuaranteeNumber
