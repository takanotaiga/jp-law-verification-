import JPVerify.ArticleTextHistory
import JPVerify.FactoryJurisdiction

namespace JPVerify.FactoryJurisdictionHistoryCertificates
open ArticleTextHistory BondAdministration FactoryJurisdiction
set_option maxRecDepth 8192
set_option maxHeartbeats 3000000

private def promulgated : List (List String × String) := [(["1"], "管轄裁判所が法律上又は事実上裁判権を行うことができないときは、その裁判所の直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["2"], "裁判所の管轄区域が明確でないため管轄裁判所が定まらないときは、関係のある裁判所に共通する直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["3"], "前二項の決定に対しては、不服を申し立てることができない。")]

private def left : List (List String × String) := [(["1"], "管轄裁判所が法律上又は事実上裁判権を行うことができないときは、その裁判所の直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["2"], "裁判所の管轄区域が明確でないため管轄裁判所が定まらないときは、関係のある裁判所に共通する直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["3"], "前二項の決定に対しては、不服を申し立てることができない。")]

private def right : List (List String × String) := [(["1"], "管轄裁判所が法律上又は事実上裁判権を行うことができないときは、その裁判所の直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["2"], "裁判所の管轄区域が明確でないため管轄裁判所が定まらないときは、関係のある裁判所に共通する直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["3"], "前二項の決定に対しては、不服を申し立てることができない。")]

private def comparison : List (List String × String) := [(["1"], "管轄裁判所が法律上又は事実上裁判権を行うことができないときは、その裁判所の直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["2"], "裁判所の管轄区域が明確でないため管轄裁判所が定まらないときは、関係のある裁判所に共通する直近上級の裁判所は、申立てにより、決定で、管轄裁判所を定める。"), (["3"], "前二項の決定に対しては、不服を申し立てることができない。")]

theorem cert_595bb1010518276263950c85ed4004b033c5f02a6df925a0e2a923411a86bb05 :
  decide (20090302 < 20110630 ∧ 20110630 ≤ 20110806) = true ∧
  promulgated = left ∧
  left = right ∧
  right = comparison ∧
  List.all [⟨[[3, 2], [3, 3], [3, 4], [3, 5], [3, 6], [3, 7], [3, 8], [3, 9], [3, 10], [3, 11], [3, 12], [5], [10, 2], [11], [38], [145], [146], [147], [312]], []⟩, ⟨[[92]], []⟩, ⟨[[76]], []⟩] (fun (s : Scope) => s.clear [10]) = true := ⟨rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_595bb1010518276263950c85ed4004b033c5f02a6df925a0e2a923411a86bb05

theorem cert_f937e4602ffd613e98cf8ddba3a992ece8124ed36e3d914c134cdc8028e23208 :
  decide (([10] : List Nat) ≠ [10, 2]) = true ∧
  "前節の規定により日本の裁判所が管轄権を有する訴えについて、この法律の他の規定又は他の法令の規定により管轄裁判所が定まらないときは、その訴えは、最高裁判所規則で定める地を管轄する裁判所の管轄に属する。" = "前節の規定により日本の裁判所が管轄権を有する訴えについて、この法律の他の規定又は他の法令の規定により管轄裁判所が定まらないときは、その訴えは、最高裁判所規則で定める地を管轄する裁判所の管轄に属する。" := ⟨rfl, rfl⟩
#print axioms cert_f937e4602ffd613e98cf8ddba3a992ece8124ed36e3d914c134cdc8028e23208

theorem cert_8e86faaa4e59e241cf8e42593e6c09213f57e58246f4cf4ef2cae6500025ebc4 :
  decide (20110630 < 20110714 ∧ 20110714 ≤ 20110806) = true ∧
  (⟨[[1], [3], [4], [5], [6], [13], [14]], []⟩ : Scope).clear [12] = true ∧
  List.all [144, 145] (fun n => n != 242) = true ∧
  Edit.execute (Edit.substitute "第七十六条中「社債等の振替に関する法律」を「社債、株式等の振替に関する法律」に、「第百二十九条第一項」を「" "第三百条第一項" "第二百七十八条第一項" "」に、「振替社債等」を「振替債」に改める。") (some "第七十六条中「社債等の振替に関する法律」を「社債、株式等の振替に関する法律」に、「第百二十九条第一項」を「第三百条第一項」に、「振替社債等」を「振替債」に改める。") = some (some "第七十六条中「社債等の振替に関する法律」を「社債、株式等の振替に関する法律」に、「第百二十九条第一項」を「第二百七十八条第一項」に、「振替社債等」を「振替債」に改める。") := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_8e86faaa4e59e241cf8e42593e6c09213f57e58246f4cf4ef2cae6500025ebc4

theorem cert_947567c3f1b840116a71eb25e1aebfa2c3971ecf99915ead0b0f7d9a85c696fb :
  [2, 3] = [2, 3] ∧
  [1, 2] = [1, 2] ∧
  (left.drop 1).map Prod.fst = [["2"], ["3"]] := ⟨rfl, rfl, rfl⟩
#print axioms cert_947567c3f1b840116a71eb25e1aebfa2c3971ecf99915ead0b0f7d9a85c696fb

private def worlds_ordinary : List (Truth × Truth × Truth × Truth) := [(.yes, .yes, .yes, .yes), (.yes, .yes, .no, .no), (.yes, .yes, .unknown, .unknown), (.yes, .no, .yes, .no), (.yes, .no, .no, .no), (.yes, .no, .unknown, .no), (.yes, .unknown, .yes, .unknown), (.yes, .unknown, .no, .no), (.yes, .unknown, .unknown, .unknown), (.no, .yes, .yes, .no), (.no, .yes, .no, .no), (.no, .yes, .unknown, .no), (.no, .no, .yes, .no), (.no, .no, .no, .no), (.no, .no, .unknown, .no), (.no, .unknown, .yes, .no), (.no, .unknown, .no, .no), (.no, .unknown, .unknown, .no), (.unknown, .yes, .yes, .unknown), (.unknown, .yes, .no, .no), (.unknown, .yes, .unknown, .unknown), (.unknown, .no, .yes, .no), (.unknown, .no, .no, .no), (.unknown, .no, .unknown, .no), (.unknown, .unknown, .yes, .unknown), (.unknown, .unknown, .no, .no), (.unknown, .unknown, .unknown, .unknown)]

theorem cert_71e8597ee738298e2f6b2aba855fba0b5bcf434bf1adcbc39d0aac6774bf8b87 :
  worlds_ordinary.all (fun (a, b, c, out) => ordinaryDesignation a b c == out) = true := rfl
#print axioms cert_71e8597ee738298e2f6b2aba855fba0b5bcf434bf1adcbc39d0aac6774bf8b87

private def worlds_factory : List (Truth × Truth × Truth × Truth × Truth) := [(.yes, .yes, .yes, .yes, .yes), (.yes, .yes, .yes, .no, .yes), (.yes, .yes, .yes, .unknown, .yes), (.yes, .yes, .no, .yes, .yes), (.yes, .yes, .no, .no, .no), (.yes, .yes, .no, .unknown, .unknown), (.yes, .yes, .unknown, .yes, .yes), (.yes, .yes, .unknown, .no, .unknown), (.yes, .yes, .unknown, .unknown, .unknown), (.yes, .no, .yes, .yes, .no), (.yes, .no, .yes, .no, .no), (.yes, .no, .yes, .unknown, .no), (.yes, .no, .no, .yes, .no), (.yes, .no, .no, .no, .no), (.yes, .no, .no, .unknown, .no), (.yes, .no, .unknown, .yes, .no), (.yes, .no, .unknown, .no, .no), (.yes, .no, .unknown, .unknown, .no), (.yes, .unknown, .yes, .yes, .unknown), (.yes, .unknown, .yes, .no, .unknown), (.yes, .unknown, .yes, .unknown, .unknown), (.yes, .unknown, .no, .yes, .unknown), (.yes, .unknown, .no, .no, .no), (.yes, .unknown, .no, .unknown, .unknown), (.yes, .unknown, .unknown, .yes, .unknown), (.yes, .unknown, .unknown, .no, .unknown), (.yes, .unknown, .unknown, .unknown, .unknown), (.no, .yes, .yes, .yes, .unknown), (.no, .yes, .yes, .no, .unknown), (.no, .yes, .yes, .unknown, .unknown), (.no, .yes, .no, .yes, .unknown), (.no, .yes, .no, .no, .unknown), (.no, .yes, .no, .unknown, .unknown), (.no, .yes, .unknown, .yes, .unknown), (.no, .yes, .unknown, .no, .unknown), (.no, .yes, .unknown, .unknown, .unknown), (.no, .no, .yes, .yes, .unknown), (.no, .no, .yes, .no, .unknown), (.no, .no, .yes, .unknown, .unknown), (.no, .no, .no, .yes, .unknown), (.no, .no, .no, .no, .unknown), (.no, .no, .no, .unknown, .unknown), (.no, .no, .unknown, .yes, .unknown), (.no, .no, .unknown, .no, .unknown), (.no, .no, .unknown, .unknown, .unknown), (.no, .unknown, .yes, .yes, .unknown), (.no, .unknown, .yes, .no, .unknown), (.no, .unknown, .yes, .unknown, .unknown), (.no, .unknown, .no, .yes, .unknown), (.no, .unknown, .no, .no, .unknown), (.no, .unknown, .no, .unknown, .unknown), (.no, .unknown, .unknown, .yes, .unknown), (.no, .unknown, .unknown, .no, .unknown), (.no, .unknown, .unknown, .unknown, .unknown), (.unknown, .yes, .yes, .yes, .unknown), (.unknown, .yes, .yes, .no, .unknown), (.unknown, .yes, .yes, .unknown, .unknown), (.unknown, .yes, .no, .yes, .unknown), (.unknown, .yes, .no, .no, .unknown), (.unknown, .yes, .no, .unknown, .unknown), (.unknown, .yes, .unknown, .yes, .unknown), (.unknown, .yes, .unknown, .no, .unknown), (.unknown, .yes, .unknown, .unknown, .unknown), (.unknown, .no, .yes, .yes, .unknown), (.unknown, .no, .yes, .no, .unknown), (.unknown, .no, .yes, .unknown, .unknown), (.unknown, .no, .no, .yes, .unknown), (.unknown, .no, .no, .no, .unknown), (.unknown, .no, .no, .unknown, .unknown), (.unknown, .no, .unknown, .yes, .unknown), (.unknown, .no, .unknown, .no, .unknown), (.unknown, .no, .unknown, .unknown, .unknown), (.unknown, .unknown, .yes, .yes, .unknown), (.unknown, .unknown, .yes, .no, .unknown), (.unknown, .unknown, .yes, .unknown, .unknown), (.unknown, .unknown, .no, .yes, .unknown), (.unknown, .unknown, .no, .no, .unknown), (.unknown, .unknown, .no, .unknown, .unknown), (.unknown, .unknown, .unknown, .yes, .unknown), (.unknown, .unknown, .unknown, .no, .unknown), (.unknown, .unknown, .unknown, .unknown, .unknown)]

theorem cert_ec6b4dc7875a1a6b9d2d6f4fac85ab0c06faee2d5268013be9e559c928519dd8 :
  worlds_factory.all (fun (s, p, a, b, out) => factoryIncorporation s p a b == out) = true := rfl
#print axioms cert_ec6b4dc7875a1a6b9d2d6f4fac85ab0c06faee2d5268013be9e559c928519dd8

private def worlds_civil_appeal : List (Truth × Truth × Truth) := [(.yes, .yes, .yes), (.yes, .no, .yes), (.yes, .unknown, .yes), (.no, .yes, .yes), (.no, .no, .no), (.no, .unknown, .unknown), (.unknown, .yes, .yes), (.unknown, .no, .unknown), (.unknown, .unknown, .unknown)]

theorem cert_745019ac654235d1234959d8e575f2868b91dfb30a5c88cbe044090b54788624 :
  worlds_civil_appeal.all (fun (a, b, out) => civilNonAppeal a b == out) = true := rfl
#print axioms cert_745019ac654235d1234959d8e575f2868b91dfb30a5c88cbe044090b54788624

private def worlds_factory_appeal : List (Truth × Truth × Truth) := [(.yes, .yes, .yes), (.yes, .no, .no), (.yes, .unknown, .unknown), (.no, .yes, .no), (.no, .no, .no), (.no, .unknown, .no), (.unknown, .yes, .unknown), (.unknown, .no, .no), (.unknown, .unknown, .unknown)]

theorem cert_a7f3cd36355beaea3cb2dfc6e4e4a1381cddb9c577e748dd698ec0c185f9ce50 :
  worlds_factory_appeal.all (fun (a, b, out) => factoryNonAppeal a b == out) = true := rfl
#print axioms cert_a7f3cd36355beaea3cb2dfc6e4e4a1381cddb9c577e748dd698ec0c185f9ce50

theorem cert_0727efece25fa1f7716e8c680c734d5c85a9689d7c3cafaf6427775bcf99246f :
  ∀ (scope : Truth), factoryNonAppeal scope .no = .no := noNonAppealInferenceWithoutImportedBasis
#print axioms cert_0727efece25fa1f7716e8c680c734d5c85a9689d7c3cafaf6427775bcf99246f

end JPVerify.FactoryJurisdictionHistoryCertificates
