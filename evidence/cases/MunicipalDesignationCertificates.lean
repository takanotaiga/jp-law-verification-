import JPVerify.MunicipalDesignation
import JPVerify.ArticleTextHistory
open JPVerify.MunicipalDesignation
open JPVerify.BondAdministration (Truth)
namespace JPVerify.MunicipalDesignationCertificates
set_option maxRecDepth 8192

private def designated : List String := ["大阪市", "名古屋市", "京都市", "横浜市", "神戸市", "北九州市", "札幌市", "川崎市", "福岡市", "広島市", "仙台市", "千葉市", "さいたま市", "静岡市", "堺市", "新潟市", "浜松市", "岡山市", "相模原市", "熊本市"]

private def worlds0 : List (Facts × Truth) := [
  (⟨.no, none, .no, .no, .no, .no⟩, .no),
  (⟨.no, some 499999, .no, .no, .no, .no⟩, .no),
  (⟨.no, some 500000, .no, .no, .no, .no⟩, .no),
  (⟨.no, some 500001, .no, .no, .no, .no⟩, .no),
  (⟨.no, none, .no, .no, .no, .yes⟩, .no),
  (⟨.no, some 499999, .no, .no, .no, .yes⟩, .no),
  (⟨.no, some 500000, .no, .no, .no, .yes⟩, .no),
  (⟨.no, some 500001, .no, .no, .no, .yes⟩, .no),
  (⟨.no, none, .no, .no, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .no, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .no, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .no, .no, .unknown⟩, .no),
  (⟨.no, none, .no, .no, .yes, .no⟩, .no),
  (⟨.no, some 499999, .no, .no, .yes, .no⟩, .no),
  (⟨.no, some 500000, .no, .no, .yes, .no⟩, .no),
  (⟨.no, some 500001, .no, .no, .yes, .no⟩, .no),
  (⟨.no, none, .no, .no, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .no, .no, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .no, .no, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .no, .no, .yes, .yes⟩, .no),
  (⟨.no, none, .no, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .no, .yes, .unknown⟩, .no),
  (⟨.no, none, .no, .no, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .no, .no, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .no, .no, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .no, .no, .unknown, .no⟩, .no),
  (⟨.no, none, .no, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .no, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .no, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .no, .no, .unknown, .yes⟩, .no),
  (⟨.no, none, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.no, none, .no, .yes, .no, .no⟩, .no),
  (⟨.no, some 499999, .no, .yes, .no, .no⟩, .no),
  (⟨.no, some 500000, .no, .yes, .no, .no⟩, .no),
  (⟨.no, some 500001, .no, .yes, .no, .no⟩, .no),
  (⟨.no, none, .no, .yes, .no, .yes⟩, .no),
  (⟨.no, some 499999, .no, .yes, .no, .yes⟩, .no),
  (⟨.no, some 500000, .no, .yes, .no, .yes⟩, .no),
  (⟨.no, some 500001, .no, .yes, .no, .yes⟩, .no),
  (⟨.no, none, .no, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .yes, .no, .unknown⟩, .no),
  (⟨.no, none, .no, .yes, .yes, .no⟩, .no),
  (⟨.no, some 499999, .no, .yes, .yes, .no⟩, .no),
  (⟨.no, some 500000, .no, .yes, .yes, .no⟩, .no),
  (⟨.no, some 500001, .no, .yes, .yes, .no⟩, .no),
  (⟨.no, none, .no, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .no, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .no, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .no, .yes, .yes, .yes⟩, .no),
  (⟨.no, none, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.no, none, .no, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .no, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .no, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .no, .yes, .unknown, .no⟩, .no),
  (⟨.no, none, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.no, none, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, none, .no, .unknown, .no, .no⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .no, .no⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .no, .no⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .no, .no⟩, .no),
  (⟨.no, none, .no, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .no, .yes⟩, .no),
  (⟨.no, none, .no, .unknown, .no, .unknown⟩, .no)
]

private def worlds1 : List (Facts × Truth) := [
  (⟨.no, some 499999, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.no, none, .no, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .yes, .no⟩, .no),
  (⟨.no, none, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.no, none, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, none, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.no, none, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, none, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, none, .yes, .no, .no, .no⟩, .no),
  (⟨.no, some 499999, .yes, .no, .no, .no⟩, .no),
  (⟨.no, some 500000, .yes, .no, .no, .no⟩, .no),
  (⟨.no, some 500001, .yes, .no, .no, .no⟩, .no),
  (⟨.no, none, .yes, .no, .no, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .no, .no, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .no, .no, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .no, .no, .yes⟩, .no),
  (⟨.no, none, .yes, .no, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .no, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .no, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .no, .no, .unknown⟩, .no),
  (⟨.no, none, .yes, .no, .yes, .no⟩, .no),
  (⟨.no, some 499999, .yes, .no, .yes, .no⟩, .no),
  (⟨.no, some 500000, .yes, .no, .yes, .no⟩, .no),
  (⟨.no, some 500001, .yes, .no, .yes, .no⟩, .no),
  (⟨.no, none, .yes, .no, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .no, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .no, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .no, .yes, .yes⟩, .no),
  (⟨.no, none, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.no, none, .yes, .no, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .yes, .no, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .yes, .no, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .yes, .no, .unknown, .no⟩, .no),
  (⟨.no, none, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.no, none, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.no, none, .yes, .yes, .no, .no⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .no, .no⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .no, .no⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .no, .no⟩, .no),
  (⟨.no, none, .yes, .yes, .no, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .no, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .no, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .no, .yes⟩, .no),
  (⟨.no, none, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.no, none, .yes, .yes, .yes, .no⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .yes, .no⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .yes, .no⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .yes, .no⟩, .no),
  (⟨.no, none, .yes, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .yes, .yes⟩, .no)
]

private def worlds2 : List (Facts × Truth) := [
  (⟨.no, some 500000, .yes, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .yes, .yes⟩, .no),
  (⟨.no, none, .yes, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .yes, .unknown⟩, .no),
  (⟨.no, none, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.no, none, .yes, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .unknown, .yes⟩, .no),
  (⟨.no, none, .yes, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, none, .yes, .unknown, .no, .no⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .no, .no⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .no, .no⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .no, .no⟩, .no),
  (⟨.no, none, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.no, none, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.no, none, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.no, none, .yes, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .yes, .yes⟩, .no),
  (⟨.no, none, .yes, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, none, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.no, none, .yes, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, none, .yes, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .yes, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .yes, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .yes, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, none, .unknown, .no, .no, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .no, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .no, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .no, .no⟩, .no),
  (⟨.no, none, .unknown, .no, .no, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .no, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .no, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .no, .yes⟩, .no),
  (⟨.no, none, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.no, none, .unknown, .no, .yes, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .yes, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .yes, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .yes, .no⟩, .no),
  (⟨.no, none, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.no, none, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.no, none, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .unknown, .no⟩, .no)
]

private def worlds3 : List (Facts × Truth) := [
  (⟨.no, some 500001, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.no, none, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.no, none, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.no, none, .unknown, .yes, .no, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .no, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .no, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .no, .no⟩, .no),
  (⟨.no, none, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.no, none, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.no, none, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.no, none, .unknown, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .yes, .yes⟩, .no),
  (⟨.no, none, .unknown, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .yes, .unknown⟩, .no),
  (⟨.no, none, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.no, none, .unknown, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .unknown, .yes⟩, .no),
  (⟨.no, none, .unknown, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, none, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.no, none, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.no, none, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.no, none, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.no, none, .unknown, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .yes, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .yes, .yes⟩, .no),
  (⟨.no, none, .unknown, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, none, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.no, none, .unknown, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, none, .unknown, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 499999, .unknown, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 500000, .unknown, .unknown, .unknown, .unknown⟩, .no),
  (⟨.no, some 500001, .unknown, .unknown, .unknown, .unknown⟩, .no)
]

private def worlds4 : List (Facts × Truth) := [
  (⟨.yes, none, .no, .no, .no, .no⟩, .no),
  (⟨.yes, some 499999, .no, .no, .no, .no⟩, .no),
  (⟨.yes, some 500000, .no, .no, .no, .no⟩, .no),
  (⟨.yes, some 500001, .no, .no, .no, .no⟩, .no),
  (⟨.yes, none, .no, .no, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .no, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .no, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .no, .no, .yes⟩, .no),
  (⟨.yes, none, .no, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .no, .no, .unknown⟩, .no),
  (⟨.yes, none, .no, .no, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .no, .no, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .no, .no, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .no, .no, .yes, .no⟩, .no),
  (⟨.yes, none, .no, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .no, .yes, .yes⟩, .no),
  (⟨.yes, none, .no, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .no, .yes, .unknown⟩, .no),
  (⟨.yes, none, .no, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .no, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .no, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .no, .no, .unknown, .no⟩, .no),
  (⟨.yes, none, .no, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .no, .unknown, .yes⟩, .no),
  (⟨.yes, none, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, none, .no, .yes, .no, .no⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .no, .no⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .no, .no⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .no, .no⟩, .no),
  (⟨.yes, none, .no, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .no, .yes⟩, .no),
  (⟨.yes, none, .no, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .no, .unknown⟩, .no),
  (⟨.yes, none, .no, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .yes, .no⟩, .no),
  (⟨.yes, none, .no, .yes, .yes, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .yes, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .yes, .yes⟩, .no),
  (⟨.yes, none, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.yes, none, .no, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .unknown, .no⟩, .no),
  (⟨.yes, none, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.yes, none, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.yes, none, .no, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .no, .no⟩, .no),
  (⟨.yes, none, .no, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .no, .yes⟩, .no),
  (⟨.yes, none, .no, .unknown, .no, .unknown⟩, .no)
]

private def worlds5 : List (Facts × Truth) := [
  (⟨.yes, some 499999, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, none, .no, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .yes, .no⟩, .no),
  (⟨.yes, none, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.yes, none, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.yes, none, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, none, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.yes, none, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, some 499999, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500001, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, none, .yes, .no, .no, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .no, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .no, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .no, .no⟩, .no),
  (⟨.yes, none, .yes, .no, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .no, .yes⟩, .no),
  (⟨.yes, none, .yes, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .no, .unknown⟩, .no),
  (⟨.yes, none, .yes, .no, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .yes, .no⟩, .no),
  (⟨.yes, none, .yes, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .yes, .yes⟩, .no),
  (⟨.yes, none, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.yes, none, .yes, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .unknown, .no⟩, .no),
  (⟨.yes, none, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.yes, none, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 499999, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500001, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, none, .yes, .yes, .no, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .yes, .no, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .no, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .yes, .no, .no⟩, .no),
  (⟨.yes, none, .yes, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .yes, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .yes, .yes, .no, .yes⟩, .no),
  (⟨.yes, none, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.yes, none, .yes, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .yes, .yes, .no⟩, .no),
  (⟨.yes, none, .yes, .yes, .yes, .yes⟩, .unknown),
  (⟨.yes, some 499999, .yes, .yes, .yes, .yes⟩, .no)
]

private def worlds6 : List (Facts × Truth) := [
  (⟨.yes, some 500000, .yes, .yes, .yes, .yes⟩, .yes),
  (⟨.yes, some 500001, .yes, .yes, .yes, .yes⟩, .yes),
  (⟨.yes, none, .yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .yes, .yes, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, none, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.yes, none, .yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 499999, .yes, .yes, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 500001, .yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, none, .yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .yes, .yes, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, none, .yes, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .unknown, .no, .no⟩, .no),
  (⟨.yes, none, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.yes, none, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, none, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.yes, none, .yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, some 499999, .yes, .unknown, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, some 500001, .yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, none, .yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .yes, .unknown, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, none, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, none, .yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 499999, .yes, .unknown, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 500001, .yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, none, .yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .yes, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.yes, none, .unknown, .no, .no, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .no, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .no, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .no, .no⟩, .no),
  (⟨.yes, none, .unknown, .no, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .no, .yes⟩, .no),
  (⟨.yes, none, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.yes, none, .unknown, .no, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .yes, .no⟩, .no),
  (⟨.yes, none, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.yes, none, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.yes, none, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .unknown, .no⟩, .no)
]

private def worlds7 : List (Facts × Truth) := [
  (⟨.yes, some 500001, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.yes, none, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.yes, none, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 499999, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500001, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, none, .unknown, .yes, .no, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .yes, .no, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .no, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .yes, .no, .no⟩, .no),
  (⟨.yes, none, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.yes, none, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.yes, none, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.yes, none, .unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .yes, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.yes, none, .unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .yes, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, none, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.yes, none, .unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .yes, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, none, .unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .yes, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, none, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.yes, none, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 499999, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.yes, some 500001, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.yes, none, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 499999, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, some 500001, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, none, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.yes, none, .unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .unknown, .yes, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, none, .unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .unknown, .yes, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, none, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 499999, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, some 500001, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, none, .unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .unknown, .unknown, .yes⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, none, .unknown, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 499999, .unknown, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, some 500000, .unknown, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.yes, some 500001, .unknown, .unknown, .unknown, .unknown⟩, .unknown)
]

private def worlds8 : List (Facts × Truth) := [
  (⟨.unknown, none, .no, .no, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .no, .no⟩, .no),
  (⟨.unknown, none, .no, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .no, .yes⟩, .no),
  (⟨.unknown, none, .no, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .no, .unknown⟩, .no),
  (⟨.unknown, none, .no, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .yes, .no⟩, .no),
  (⟨.unknown, none, .no, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .yes, .yes⟩, .no),
  (⟨.unknown, none, .no, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, none, .no, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .unknown, .no⟩, .no),
  (⟨.unknown, none, .no, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, none, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, none, .no, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .no, .no⟩, .no),
  (⟨.unknown, none, .no, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .no, .yes⟩, .no),
  (⟨.unknown, none, .no, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, none, .no, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .yes, .no⟩, .no),
  (⟨.unknown, none, .no, .yes, .yes, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .yes, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .yes, .yes⟩, .no),
  (⟨.unknown, none, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .yes, .unknown⟩, .no),
  (⟨.unknown, none, .no, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, none, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .unknown, .yes⟩, .no),
  (⟨.unknown, none, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .yes, .unknown, .unknown⟩, .no),
  (⟨.unknown, none, .no, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .no, .no⟩, .no),
  (⟨.unknown, none, .no, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, none, .no, .unknown, .no, .unknown⟩, .no)
]

private def worlds9 : List (Facts × Truth) := [
  (⟨.unknown, some 499999, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, none, .no, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, none, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .yes, .yes⟩, .no),
  (⟨.unknown, none, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .yes, .unknown⟩, .no),
  (⟨.unknown, none, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, none, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .unknown, .yes⟩, .no),
  (⟨.unknown, none, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 499999, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500001, .no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.unknown, none, .yes, .no, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .no, .no⟩, .no),
  (⟨.unknown, none, .yes, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .no, .yes⟩, .no),
  (⟨.unknown, none, .yes, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .no, .unknown⟩, .no),
  (⟨.unknown, none, .yes, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .yes, .no⟩, .no),
  (⟨.unknown, none, .yes, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .yes, .yes⟩, .no),
  (⟨.unknown, none, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, none, .yes, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .unknown, .no⟩, .no),
  (⟨.unknown, none, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, none, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 499999, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500001, .yes, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, none, .yes, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .yes, .no, .no⟩, .no),
  (⟨.unknown, none, .yes, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .yes, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .yes, .yes, .no, .yes⟩, .no),
  (⟨.unknown, none, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .yes, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, none, .yes, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .yes, .yes, .no⟩, .no),
  (⟨.unknown, none, .yes, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .yes, .yes, .yes⟩, .no)
]

private def worlds10 : List (Facts × Truth) := [
  (⟨.unknown, some 500000, .yes, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, none, .yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .yes, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, none, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, none, .yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .yes, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, none, .yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .yes, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, none, .yes, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .unknown, .no, .no⟩, .no),
  (⟨.unknown, none, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .yes, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, none, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .yes, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, none, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, none, .yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .unknown, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, none, .yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .unknown, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, none, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .yes, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, none, .yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .unknown, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, none, .yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .yes, .unknown, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, none, .unknown, .no, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .no, .no⟩, .no),
  (⟨.unknown, none, .unknown, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .no, .yes⟩, .no),
  (⟨.unknown, none, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .no, .unknown⟩, .no),
  (⟨.unknown, none, .unknown, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .yes, .no⟩, .no),
  (⟨.unknown, none, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .yes, .yes⟩, .no),
  (⟨.unknown, none, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, none, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .unknown, .no⟩, .no)
]

private def worlds11 : List (Facts × Truth) := [
  (⟨.unknown, some 500001, .unknown, .no, .unknown, .no⟩, .no),
  (⟨.unknown, none, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, none, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 499999, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500001, .unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, none, .unknown, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .yes, .no, .no⟩, .no),
  (⟨.unknown, none, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .unknown, .yes, .no, .yes⟩, .no),
  (⟨.unknown, none, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .unknown, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, none, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .yes, .yes, .no⟩, .no),
  (⟨.unknown, none, .unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .yes, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, none, .unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .yes, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, none, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, none, .unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .yes, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, none, .unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .yes, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, none, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .unknown, .no, .no⟩, .no),
  (⟨.unknown, none, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 499999, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, some 500001, .unknown, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, none, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 499999, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, some 500001, .unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, none, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, none, .unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .unknown, .yes, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, none, .unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .unknown, .yes, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, none, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 499999, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, some 500001, .unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, none, .unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .unknown, .unknown, .yes⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, none, .unknown, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 499999, .unknown, .unknown, .unknown, .unknown⟩, .no),
  (⟨.unknown, some 500000, .unknown, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, some 500001, .unknown, .unknown, .unknown, .unknown⟩, .unknown)
]

private def entrusted : List (EntrustedFunction × Truth) := [
  (⟨.no, .no, .no, .no⟩, .no),
  (⟨.no, .no, .no, .yes⟩, .no),
  (⟨.no, .no, .no, .unknown⟩, .no),
  (⟨.no, .no, .yes, .no⟩, .no),
  (⟨.no, .no, .yes, .yes⟩, .no),
  (⟨.no, .no, .yes, .unknown⟩, .no),
  (⟨.no, .no, .unknown, .no⟩, .no),
  (⟨.no, .no, .unknown, .yes⟩, .no),
  (⟨.no, .no, .unknown, .unknown⟩, .no),
  (⟨.no, .yes, .no, .no⟩, .no),
  (⟨.no, .yes, .no, .yes⟩, .no),
  (⟨.no, .yes, .no, .unknown⟩, .no),
  (⟨.no, .yes, .yes, .no⟩, .no),
  (⟨.no, .yes, .yes, .yes⟩, .no),
  (⟨.no, .yes, .yes, .unknown⟩, .no),
  (⟨.no, .yes, .unknown, .no⟩, .no),
  (⟨.no, .yes, .unknown, .yes⟩, .no),
  (⟨.no, .yes, .unknown, .unknown⟩, .no),
  (⟨.no, .unknown, .no, .no⟩, .no),
  (⟨.no, .unknown, .no, .yes⟩, .no),
  (⟨.no, .unknown, .no, .unknown⟩, .no),
  (⟨.no, .unknown, .yes, .no⟩, .no),
  (⟨.no, .unknown, .yes, .yes⟩, .no),
  (⟨.no, .unknown, .yes, .unknown⟩, .no),
  (⟨.no, .unknown, .unknown, .no⟩, .no),
  (⟨.no, .unknown, .unknown, .yes⟩, .no),
  (⟨.no, .unknown, .unknown, .unknown⟩, .no),
  (⟨.yes, .no, .no, .no⟩, .no),
  (⟨.yes, .no, .no, .yes⟩, .no),
  (⟨.yes, .no, .no, .unknown⟩, .no),
  (⟨.yes, .no, .yes, .no⟩, .no),
  (⟨.yes, .no, .yes, .yes⟩, .no),
  (⟨.yes, .no, .yes, .unknown⟩, .no),
  (⟨.yes, .no, .unknown, .no⟩, .no),
  (⟨.yes, .no, .unknown, .yes⟩, .no),
  (⟨.yes, .no, .unknown, .unknown⟩, .no),
  (⟨.yes, .yes, .no, .no⟩, .no),
  (⟨.yes, .yes, .no, .yes⟩, .no),
  (⟨.yes, .yes, .no, .unknown⟩, .no),
  (⟨.yes, .yes, .yes, .no⟩, .no),
  (⟨.yes, .yes, .yes, .yes⟩, .yes),
  (⟨.yes, .yes, .yes, .unknown⟩, .unknown),
  (⟨.yes, .yes, .unknown, .no⟩, .no),
  (⟨.yes, .yes, .unknown, .yes⟩, .unknown),
  (⟨.yes, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.yes, .unknown, .no, .no⟩, .no),
  (⟨.yes, .unknown, .no, .yes⟩, .no),
  (⟨.yes, .unknown, .no, .unknown⟩, .no),
  (⟨.yes, .unknown, .yes, .no⟩, .no),
  (⟨.yes, .unknown, .yes, .yes⟩, .unknown),
  (⟨.yes, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.yes, .unknown, .unknown, .no⟩, .no),
  (⟨.yes, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.yes, .unknown, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, .no, .no, .no⟩, .no),
  (⟨.unknown, .no, .no, .yes⟩, .no),
  (⟨.unknown, .no, .no, .unknown⟩, .no),
  (⟨.unknown, .no, .yes, .no⟩, .no),
  (⟨.unknown, .no, .yes, .yes⟩, .no),
  (⟨.unknown, .no, .yes, .unknown⟩, .no),
  (⟨.unknown, .no, .unknown, .no⟩, .no),
  (⟨.unknown, .no, .unknown, .yes⟩, .no),
  (⟨.unknown, .no, .unknown, .unknown⟩, .no),
  (⟨.unknown, .yes, .no, .no⟩, .no),
  (⟨.unknown, .yes, .no, .yes⟩, .no),
  (⟨.unknown, .yes, .no, .unknown⟩, .no),
  (⟨.unknown, .yes, .yes, .no⟩, .no),
  (⟨.unknown, .yes, .yes, .yes⟩, .unknown),
  (⟨.unknown, .yes, .yes, .unknown⟩, .unknown),
  (⟨.unknown, .yes, .unknown, .no⟩, .no),
  (⟨.unknown, .yes, .unknown, .yes⟩, .unknown),
  (⟨.unknown, .yes, .unknown, .unknown⟩, .unknown),
  (⟨.unknown, .unknown, .no, .no⟩, .no),
  (⟨.unknown, .unknown, .no, .yes⟩, .no),
  (⟨.unknown, .unknown, .no, .unknown⟩, .no),
  (⟨.unknown, .unknown, .yes, .no⟩, .no),
  (⟨.unknown, .unknown, .yes, .yes⟩, .unknown),
  (⟨.unknown, .unknown, .yes, .unknown⟩, .unknown),
  (⟨.unknown, .unknown, .unknown, .no⟩, .no),
  (⟨.unknown, .unknown, .unknown, .yes⟩, .unknown),
  (⟨.unknown, .unknown, .unknown, .unknown⟩, .unknown)
]

private def chunks32 : List String := ["政令で指定する人口五十万以上の市（以下「指定都市」という。）", "は、左に掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。"]

private def chunks33 : List String := ["政令で指定する人口五十万以上の市（以下「指定都市」という。）は、", "掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。"]

private def chunks34 : List String := ["政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる", "が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。"]

private def chunks35 : List String := ["政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに", "政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。"]

private def chunks36 : List String := ["政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより", "こととされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、", "ことができる。"]

theorem cert_0236df29843064b683bb221160d6417611e68ad2d71fd809cf5814c8bbbbf630 :
  ∀ city listed competent transferred population, authority 500000 ⟨city, population, .no, listed, competent, transferred⟩ = .no := designationRequired 500000
#print axioms cert_0236df29843064b683bb221160d6417611e68ad2d71fd809cf5814c8bbbbf630

theorem cert_78777fe3430517f0c94ec7232c350601d3460582e2133a564b695840b556ebb6 :
  ∀ city designated listed competent population, authority 500000 ⟨city, population, designated, listed, competent, .no⟩ = .no := transferRequired 500000
#print axioms cert_78777fe3430517f0c94ec7232c350601d3460582e2133a564b695840b556ebb6

theorem cert_533d62b64d1a131c5ae3c5be4e9ee35c3d6f8dbb20ece9ae93d6bb9a0c1afac1 :
  worlds0.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_533d62b64d1a131c5ae3c5be4e9ee35c3d6f8dbb20ece9ae93d6bb9a0c1afac1

theorem cert_13ca6165b0e15ef9cb926838274095d618d15e951e2d9b5b4251ab178310d419 :
  worlds1.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_13ca6165b0e15ef9cb926838274095d618d15e951e2d9b5b4251ab178310d419

theorem cert_982e8e1b9ac2b584f59353c326313631ef53ea32247813ff5965d57397909043 :
  worlds2.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_982e8e1b9ac2b584f59353c326313631ef53ea32247813ff5965d57397909043

theorem cert_155eaa8c5df883f33490d1c492afc1b717b802fb699bd7f49448c139f62cf071 :
  worlds3.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_155eaa8c5df883f33490d1c492afc1b717b802fb699bd7f49448c139f62cf071

theorem cert_f887bf361ce1a059ab2d0abc404da00c1823334743363525365c29143dd6cf42 :
  worlds4.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_f887bf361ce1a059ab2d0abc404da00c1823334743363525365c29143dd6cf42

theorem cert_f205cc96cb5645844ef8c0eef52b9ec7cb7817828978bbd82eae152764d7703d :
  worlds5.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_f205cc96cb5645844ef8c0eef52b9ec7cb7817828978bbd82eae152764d7703d

theorem cert_8ed282a9d9053db9b203694ca5b70fc5fa63cf04127f7dc8c0fc51e185c9a87e :
  worlds6.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_8ed282a9d9053db9b203694ca5b70fc5fa63cf04127f7dc8c0fc51e185c9a87e

theorem cert_8a38e26bbffbfd5473d9e8c7c9293e89ed086e155cc629dfd3712f7064f669ac :
  worlds7.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_8a38e26bbffbfd5473d9e8c7c9293e89ed086e155cc629dfd3712f7064f669ac

theorem cert_3b2fdf1ac82bf1da17ccf97c51c1bb5be5ce00cbdd8988015a5937b7bd5fcd88 :
  worlds8.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_3b2fdf1ac82bf1da17ccf97c51c1bb5be5ce00cbdd8988015a5937b7bd5fcd88

theorem cert_d6ffb06cd3a974c3f7b6a029a2e4dc5239f8e415566594afda053fbd840b4664 :
  worlds9.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_d6ffb06cd3a974c3f7b6a029a2e4dc5239f8e415566594afda053fbd840b4664

theorem cert_6ba05ead249d1f4db44d20abaad1e8b931f23a61b2fdc299477a8cf71945739e :
  worlds10.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_6ba05ead249d1f4db44d20abaad1e8b931f23a61b2fdc299477a8cf71945739e

theorem cert_dc9a92f446f3eb72d33d97d0bff065592726103843901204a808ca293e2b192f :
  worlds11.all (fun (facts, expected) => authority 500000 facts == expected) = true := rfl
#print axioms cert_dc9a92f446f3eb72d33d97d0bff065592726103843901204a808ca293e2b192f

theorem cert_fe3e28cda83e9219cc03bb59d35719fe301eae7728ff2fa372cf1b22073a0ca3 :
  entrusted.all (fun (facts, expected) => typeOne facts == expected) = true := rfl
#print axioms cert_fe3e28cda83e9219cc03bb59d35719fe301eae7728ff2fa372cf1b22073a0ca3

theorem cert_bdf9659258ff5a0a49885b26e6fe493ce64858313f638afabfee936559ff6fd9 :
  ∀ atLocalLevel national necessity, typeOne ⟨atLocalLevel, national, necessity, .no⟩ = .no := specificPrescriptionRequired
#print axioms cert_bdf9659258ff5a0a49885b26e6fe493ce64858313f638afabfee936559ff6fd9

theorem cert_43f7689dd3eef5b3811f2d9f4401114e538f6a3797145d85e520c239b2fe10d6 :
  observedAboveWithoutDesignation 500000 designated ("宇都宮市", 511739) = true := rfl
#print axioms cert_43f7689dd3eef5b3811f2d9f4401114e538f6a3797145d85e520c239b2fe10d6

theorem cert_97db88244f7b642bf2207b536c5929a25d7f38b985689ca3f8d6a50311f4b6a6 :
  observedAboveWithoutDesignation 500000 designated ("川口市", 500598) = true := rfl
#print axioms cert_97db88244f7b642bf2207b536c5929a25d7f38b985689ca3f8d6a50311f4b6a6

theorem cert_b1da2b40624b40cc31d706d4218c16d3c4c55eb9fc895c93e9d4df8fbd9c7f1b :
  observedAboveWithoutDesignation 500000 designated ("船橋市", 609040) = true := rfl
#print axioms cert_b1da2b40624b40cc31d706d4218c16d3c4c55eb9fc895c93e9d4df8fbd9c7f1b

theorem cert_680bfc605be2a8e727dd739690bc08a8a45ee88a974c614f92bcd85135d0e79d :
  observedAboveWithoutDesignation 500000 designated ("八王子市", 580053) = true := rfl
#print axioms cert_680bfc605be2a8e727dd739690bc08a8a45ee88a974c614f92bcd85135d0e79d

theorem cert_6819f399301c9d0b3c4a5912eed367d23a5b0074dc32acbfa9cae9faf28c2fc9 :
  observedAboveWithoutDesignation 500000 designated ("東大阪市", 509533) = true := rfl
#print axioms cert_6819f399301c9d0b3c4a5912eed367d23a5b0074dc32acbfa9cae9faf28c2fc9

theorem cert_f3d2cb77e49b84e332c724b78fdf688029c9a0090fd39e5ee9d1e509886b97d4 :
  observedAboveWithoutDesignation 500000 designated ("姫路市", 536270) = true := rfl
#print axioms cert_f3d2cb77e49b84e332c724b78fdf688029c9a0090fd39e5ee9d1e509886b97d4

theorem cert_cafcd21ce37f5bbd7aae5e54488beebc510823d1c5cf1c69bb3da44f501748f2 :
  observedAboveWithoutDesignation 500000 designated ("松山市", 517231) = true := rfl
#print axioms cert_cafcd21ce37f5bbd7aae5e54488beebc510823d1c5cf1c69bb3da44f501748f2

theorem cert_da70f7937aa22e3f073e0f80209d17de074fdf75c2c1c35bb631010002689da1 :
  observedAboveWithoutDesignation 500000 designated ("鹿児島市", 605846) = true := rfl
#print axioms cert_da70f7937aa22e3f073e0f80209d17de074fdf75c2c1c35bb631010002689da1

theorem cert_7f8c2d38e267b748b68c0aa8d5cf228a1189eb22969be3d86cb203914a7e426a :
  observedAboveWithoutDesignation 500000 designated ("宇都宮市", 518594) = true := rfl
#print axioms cert_7f8c2d38e267b748b68c0aa8d5cf228a1189eb22969be3d86cb203914a7e426a

theorem cert_46c448084843154335e95f08aa476ef6d7ea9f18ad40889577c442c6eb0b1bd4 :
  observedAboveWithoutDesignation 500000 designated ("川口市", 578112) = true := rfl
#print axioms cert_46c448084843154335e95f08aa476ef6d7ea9f18ad40889577c442c6eb0b1bd4

theorem cert_9c29e56140143915790b3bc5895edcee5d42b8ee6795de0145a55570799ab2f0 :
  observedAboveWithoutDesignation 500000 designated ("船橋市", 622890) = true := rfl
#print axioms cert_9c29e56140143915790b3bc5895edcee5d42b8ee6795de0145a55570799ab2f0

theorem cert_bd5857a003fa419b5a14cefd19f90235a9c39da535f06f0ba9fa8674dab945b1 :
  observedAboveWithoutDesignation 500000 designated ("八王子市", 577513) = true := rfl
#print axioms cert_bd5857a003fa419b5a14cefd19f90235a9c39da535f06f0ba9fa8674dab945b1

theorem cert_7d3f32b99457dedb8c0ea439be575c5b3013ea6eb1182e8f8d615a46de84cecd :
  observedAboveWithoutDesignation 500000 designated ("東大阪市", 502784) = true := rfl
#print axioms cert_7d3f32b99457dedb8c0ea439be575c5b3013ea6eb1182e8f8d615a46de84cecd

theorem cert_1338dd29c9259d35eb4d24359b1ccf79fb6ffd052d66fa90320069c1ffd9aa98 :
  observedAboveWithoutDesignation 500000 designated ("姫路市", 535664) = true := rfl
#print axioms cert_1338dd29c9259d35eb4d24359b1ccf79fb6ffd052d66fa90320069c1ffd9aa98

theorem cert_50300f5267da55d2f0f6aebf9afcb2b70206c69de0c7ebbcf80c926736075261 :
  observedAboveWithoutDesignation 500000 designated ("松山市", 514865) = true := rfl
#print axioms cert_50300f5267da55d2f0f6aebf9afcb2b70206c69de0c7ebbcf80c926736075261

theorem cert_59aecae61273b47aea4183c55f1d5df1218e62e366e377bdb72b2c9bb980e9ca :
  observedAboveWithoutDesignation 500000 designated ("鹿児島市", 599814) = true := rfl
#print axioms cert_59aecae61273b47aea4183c55f1d5df1218e62e366e377bdb72b2c9bb980e9ca

theorem cert_d9705d405da40ba940102794fa1063e3f753857ff8eade1a15fa07105668cf65 :
  (String.intercalate "又は指定都市の市長若しくは指定都市の委員会その他の機関" chunks32 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）又は指定都市の市長若しくは指定都市の委員会その他の機関は、左に掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") && (String.intercalate "" chunks32 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、左に掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") = true := rfl
#print axioms cert_d9705d405da40ba940102794fa1063e3f753857ff8eade1a15fa07105668cf65

theorem cert_152a36875d1a87ff67d41b0b227ea1296dd6309f5f89ff3722370af47e121573 :
  (String.intercalate "左に" chunks33 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、左に掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") && (String.intercalate "次に" chunks33 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") = true := rfl
#print axioms cert_152a36875d1a87ff67d41b0b227ea1296dd6309f5f89ff3722370af47e121573

theorem cert_529c2d7899dfb1e6e566bf6c723e460b2bc11ff85f94455372713f3ab7382653 :
  (String.intercalate "事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関" chunks34 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務の中都道府県又は都道府県知事若しくは都道府県の委員会その他の機関が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") && (String.intercalate "事務のうち都道府県" chunks34 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") = true := rfl
#print axioms cert_529c2d7899dfb1e6e566bf6c723e460b2bc11ff85f94455372713f3ab7382653

theorem cert_28731c5ac21820b641fbfa3b28a751c4eda7d7c840c944a5c2ebbfd14cde3ddf :
  (String.intercalate "基く" chunks35 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基く政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") && (String.intercalate "基づく" chunks35 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") = true := rfl
#print axioms cert_28731c5ac21820b641fbfa3b28a751c4eda7d7c840c944a5c2ebbfd14cde3ddf

theorem cert_bfa6b1eb1115f130e49aa4090e30325576efdc5b5b0a10e6cadfcbcc5f3c3221 :
  (String.intercalate "処理し又は管理し及び執行する" chunks36 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理し又は管理し及び執行することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理し又は管理し及び執行することができる。") && (String.intercalate "処理する" chunks36 == "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。") = true := rfl
#print axioms cert_bfa6b1eb1115f130e49aa4090e30325576efdc5b5b0a10e6cadfcbcc5f3c3221

theorem cert_e9c59ebf5c6ba5f2ed63f97b75fd45082113d677e5fc3561d07b6f409c4eed55 :
  "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" = "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" := rfl
#print axioms cert_e9c59ebf5c6ba5f2ed63f97b75fd45082113d677e5fc3561d07b6f409c4eed55

theorem cert_f8b65e3d57aa46bb0e9993a98e1bd960e8d9778bea9af2a50561e18fcc9a3949 :
  "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" = "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" := rfl
#print axioms cert_f8b65e3d57aa46bb0e9993a98e1bd960e8d9778bea9af2a50561e18fcc9a3949

theorem cert_8559d98a8da757d0f23f23b767cb924affdac157050cc350797548cf65ed16c8 :
  "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" = "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" := rfl
#print axioms cert_8559d98a8da757d0f23f23b767cb924affdac157050cc350797548cf65ed16c8

theorem cert_f6d0f4e17230bda161d18522fa1eedbe434a81ee4a6d1e519251c8c8d6e82989 :
  "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" = "政令で指定する人口五十万以上の市（以下「指定都市」という。）は、次に掲げる事務のうち都道府県が法律又はこれに基づく政令の定めるところにより処理することとされているものの全部又は一部で政令で定めるものを、政令で定めるところにより、処理することができる。" := rfl
#print axioms cert_f6d0f4e17230bda161d18522fa1eedbe434a81ee4a6d1e519251c8c8d6e82989

theorem cert_2588bbcb3f71ddfbf4b68efd5bd7bdf1b794becf7630f76e50d0fc7729879047 :
  (733133 : Nat) < 733162 := by decide
#print axioms cert_2588bbcb3f71ddfbf4b68efd5bd7bdf1b794becf7630f76e50d0fc7729879047

theorem cert_6b3b374ca09332bf3b04a71707a5747aeb4034760bd1ed1c8b540c96fab2f466 :
  let scope : JPVerify.ArticleTextHistory.Scope := ⟨[], []⟩; scope.clear [2] && scope.clear [252, 19] = true := rfl
#print axioms cert_6b3b374ca09332bf3b04a71707a5747aeb4034760bd1ed1c8b540c96fab2f466

theorem cert_51cb949b1c7c8c8cb2133ee091d4ac538b0bead4c3f43aafbf02017d3e924cd5 :
  (733133 : Nat) < 733162 := by decide
#print axioms cert_51cb949b1c7c8c8cb2133ee091d4ac538b0bead4c3f43aafbf02017d3e924cd5

theorem cert_f6e9dd82ee1778041b7451931a89ad7aadaea017f2fa6bbdee3f13cc5effd47a :
  let scope : JPVerify.ArticleTextHistory.Scope := ⟨[[260, 2]], []⟩; scope.clear [2] && scope.clear [252, 19] = true := rfl
#print axioms cert_f6e9dd82ee1778041b7451931a89ad7aadaea017f2fa6bbdee3f13cc5effd47a

theorem cert_f4ae2f49596ca53a0ec88eb6fd7240069ff356d42ece1714f6710b6848d6fc51 :
  (735689 : Nat) = 735689 ∧ (735689 : Nat) ≤ 735689 ∧ (735689 : Nat) ≤ 736055 := by decide
#print axioms cert_f4ae2f49596ca53a0ec88eb6fd7240069ff356d42ece1714f6710b6848d6fc51

theorem cert_403820ceeefa3fc38d0f8b4e32b48d2866c901ab7f8a5189cb7b4d33a32a528c :
  "生活困窮者の自立支援に関する事務" = "生活困窮者の自立支援に関する事務" := rfl
#print axioms cert_403820ceeefa3fc38d0f8b4e32b48d2866c901ab7f8a5189cb7b4d33a32a528c

theorem cert_1766af48e43171f41d74d92ed78a7d26d8a7b4bc7141fd0e8df4e60421d94de0 :
  "生活困窮者の自立支援に関する事務" = "生活困窮者の自立支援に関する事務" := rfl
#print axioms cert_1766af48e43171f41d74d92ed78a7d26d8a7b4bc7141fd0e8df4e60421d94de0

theorem cert_35f95333e4db80b845dbeffdf11eadc0f60291a6e8c972a61c5069d0e42cf9c7 :
  "生活困窮者の自立支援に関する事務" = "生活困窮者の自立支援に関する事務" := rfl
#print axioms cert_35f95333e4db80b845dbeffdf11eadc0f60291a6e8c972a61c5069d0e42cf9c7

theorem cert_fbf2c97c2227923dd0eb091e8d0d2c8c31b4e48f8904b15fa43d1206e47df42f :
  "生活困窮者の自立支援に関する事務" = "生活困窮者の自立支援に関する事務" := rfl
#print axioms cert_fbf2c97c2227923dd0eb091e8d0d2c8c31b4e48f8904b15fa43d1206e47df42f

theorem cert_bdb115e94027bc6489e80fe2f2af3ae12c171cd059efe6c34380a68bba02b2f6 :
  (735507 : Nat) < 735689 ∧ (735507 : Nat) ≤ 735689 ∧ (735507 : Nat) ≤ 736055 := by decide
#print axioms cert_bdb115e94027bc6489e80fe2f2af3ae12c171cd059efe6c34380a68bba02b2f6

theorem cert_066454143b7e7cc8bd0616dd19991255e3d4bcb82da2f27f5eef8bcb93336497 :
  (735689 : Nat) = 735689 ∧ (735689 : Nat) ≤ 735689 ∧ (735689 : Nat) ≤ 736055 := by decide
#print axioms cert_066454143b7e7cc8bd0616dd19991255e3d4bcb82da2f27f5eef8bcb93336497

theorem cert_398b84821d35876994b105910dfba6ee12a5dcedee73f857e8105d9192a0950d :
  "医療に関する事務" = "医療に関する事務" := rfl
#print axioms cert_398b84821d35876994b105910dfba6ee12a5dcedee73f857e8105d9192a0950d

theorem cert_7ddd557d3c28aa8941bca6bec7731fa7012bd7b1bce55a8060e91e89c68ef94b :
  "医療に関する事務" = "医療に関する事務" := rfl
#print axioms cert_7ddd557d3c28aa8941bca6bec7731fa7012bd7b1bce55a8060e91e89c68ef94b

theorem cert_d05e6b0781ff4eadae563983028d76c4fe2d68911399e2eafd2234b9e65c5184 :
  "医療に関する事務" = "医療に関する事務" := rfl
#print axioms cert_d05e6b0781ff4eadae563983028d76c4fe2d68911399e2eafd2234b9e65c5184

theorem cert_49d43fc727a6ab43c294ab835d1cba712c08de58e101ebf8e15a9a4c5948950a :
  "医療に関する事務" = "医療に関する事務" := rfl
#print axioms cert_49d43fc727a6ab43c294ab835d1cba712c08de58e101ebf8e15a9a4c5948950a

end JPVerify.MunicipalDesignationCertificates
