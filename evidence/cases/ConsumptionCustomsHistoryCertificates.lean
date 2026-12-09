import JPVerify.ArticleTextHistory

namespace JPVerify.ConsumptionCustomsHistoryCertificates
open ArticleTextHistory
private inductive AddressArea where
  | main
  | annex
  | earlierSupplement
  deriving DecidableEq

theorem cert_b9c85b96413681dcc356889ad89970ec59784f14b5b8ebb667544d40a92eb91b :
  decide (20090211 < 20090401 ∧ 20090401 ≤ 20100219) = true ∧
  "関税法第六条の二第一項第二号に規定する賦課課税方式が適用される課税貨物を保税地域から引き取ろうとする者は、他の法律又は条約の規定により当該引取りに係る消費税を免除されるべき場合を除き、その引き取る課税貨物に係る前項第一号に掲げる事項その他財務省令で定める事項を記載した申告書を税関長に提出しなければならない。" = "関税法第六条の二第一項第二号に規定する賦課課税方式が適用される課税貨物を保税地域から引き取ろうとする者は、他の法律又は条約の規定により当該引取りに係る消費税を免除されるべき場合を除き、その引き取る課税貨物に係る前項第一号に掲げる事項その他財務省令で定める事項を記載した申告書を税関長に提出しなければならない。" ∧
  "関税法第六条の二第一項第二号に規定する賦課課税方式が適用される課税貨物を保税地域から引き取ろうとする者は、他の法律又は条約の規定により当該引取りに係る消費税を免除されるべき場合を除き、その引き取る課税貨物に係る前項第一号に掲げる事項その他財務省令で定める事項を記載した申告書を税関長に提出しなければならない。" = "関税法第六条の二第一項第二号に規定する賦課課税方式が適用される課税貨物を保税地域から引き取ろうとする者は、他の法律又は条約の規定により当該引取りに係る消費税を免除されるべき場合を除き、その引き取る課税貨物に係る前項第一号に掲げる事項その他財務省令で定める事項を記載した申告書を税関長に提出しなければならない。" ∧
  List.all [⟨[[2], [7]], []⟩, ⟨[[17]], []⟩] (fun (s : Scope) => s.clear [47]) = true ∧
  [2] = [2] := ⟨rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_b9c85b96413681dcc356889ad89970ec59784f14b5b8ebb667544d40a92eb91b

theorem cert_c6332d8b7d777c59ae28a1911f8698f3babbdf2ac704a16cd12c89fc18e0de80 :
  List.all [(.annex, 1), (.annex, 1), (.annex, 1), (.annex, 1), (.annex, 3), (.earlierSupplement, 1), (.earlierSupplement, 32), (.earlierSupplement, 33), (.earlierSupplement, 43), (.earlierSupplement, 45), (.earlierSupplement, 46), (.earlierSupplement, 94), (.annex, 3), (.annex, 3)] (fun (target : AddressArea × Nat) => target.1 != .main) = true ∧
  decide (20090401 < 20090710) = true := ⟨rfl, rfl⟩
#print axioms cert_c6332d8b7d777c59ae28a1911f8698f3babbdf2ac704a16cd12c89fc18e0de80

end JPVerify.ConsumptionCustomsHistoryCertificates
