import JPVerify.ArchivalCitation
open JPVerify.ArchivalCitation
namespace JPVerify.ArchivalCitationCertificates

theorem cert_0632350b929948d6079d7b0b35a12577a32cb82d51e6fa5fb92867e9768d638a : FormMatch "ノ領収証書（差押債権者之ヲ調製スルモノトス）及預金通帳" "第七號書式ノ領收證書ニ預金通帳ヲ添ヘ" ["領収証書", "預金通帳"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"ノ".toList, "（差押債権者之ヲ調製スルモノトス）及預金通帳".toList, rfl⟩ ⟨"第七號書式ノ".toList, "ニ預金通帳ヲ添ヘ".toList, rfl⟩ <|
    .cons ⟨"ノ領収証書（差押債権者之ヲ調製スルモノトス）及".toList, "".toList, rfl⟩ ⟨"第七號書式ノ領収証書ニ".toList, "ヲ添ヘ".toList, rfl⟩ <|
    .nil
#print axioms cert_0632350b929948d6079d7b0b35a12577a32cb82d51e6fa5fb92867e9768d638a

theorem cert_9c8da5ca797157bf21db58ecd082d4adb27492a9128eb293bf05279542b2d2db : FormMatch "ノ保管証書" "取扱官廳ノ裏書ヲ爲シタル保管證書ヲ得テ金庫ヘ差出シ" ["保管証書"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"ノ".toList, "".toList, rfl⟩ ⟨"取扱官廳ノ裏書ヲ爲シタル".toList, "ヲ得テ金庫ヘ差出シ".toList, rfl⟩ <|
    .nil
#print axioms cert_9c8da5ca797157bf21db58ecd082d4adb27492a9128eb293bf05279542b2d2db

theorem cert_5a90c63758dc4fe19e3a7c6676f313e39959529c63a38160bf739818cc7011b4 : FormMatch "ノ払渡証書" "第六號書式ノ拂渡證書ヲ製シ之ヲ權利者ヘ交付スヘシ" ["払渡証書"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"ノ".toList, "".toList, rfl⟩ ⟨"第六號書式ノ".toList, "ヲ製シ之ヲ權利者ヘ交付スヘシ".toList, rfl⟩ <|
    .nil
#print axioms cert_5a90c63758dc4fe19e3a7c6676f313e39959529c63a38160bf739818cc7011b4

theorem cert_9bf5eeccdf76a989beccad05bb9955d26938141f2a9df0adb108fc8c4db99689 : FormMatch "ノ請求書及受領証" "第四號書式ノ請求書ヲ作リ第四條及第八條第一項ノ受領證ヲ添ヘ" ["請求書", "受領証"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"ノ".toList, "及受領証".toList, rfl⟩ ⟨"第四號書式ノ".toList, "ヲ作リ第四條及第八條第一項ノ受領証ヲ添ヘ".toList, rfl⟩ <|
    .cons ⟨"ノ請求書及".toList, "".toList, rfl⟩ ⟨"第四號書式ノ請求書ヲ作リ第四條及第八條第一項ノ".toList, "ヲ添ヘ".toList, rfl⟩ <|
    .nil
#print axioms cert_9bf5eeccdf76a989beccad05bb9955d26938141f2a9df0adb108fc8c4db99689

theorem cert_2104bd4dfd2b65048d0bdb68aae494222d4c3c47c50fc1ac1270dc99850db3aa : FormMatch "ノ払渡証書" "第七號書式ノ拂渡證書ヲ受取人ニ交付スヘシ" ["払渡証書"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"ノ".toList, "".toList, rfl⟩ ⟨"第七號書式ノ".toList, "ヲ受取人ニ交付スヘシ".toList, rfl⟩ <|
    .nil
#print axioms cert_2104bd4dfd2b65048d0bdb68aae494222d4c3c47c50fc1ac1270dc99850db3aa

theorem cert_d5058e9a96e6261cdbd802209518f159d0f60a420b7458865ee2a0fe8a41ab4f : FormMatch "第十五条ノ順序ニ準拠シ差押債権者ヲシテ払渡証書" "第六號書式ノ拂渡證書ヲ製シ之ヲ權利者ヘ交付スヘシ" ["払渡証書"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"第十五条ノ順序ニ準拠シ差押債権者ヲシテ".toList, "".toList, rfl⟩ ⟨"第六號書式ノ".toList, "ヲ製シ之ヲ權利者ヘ交付スヘシ".toList, rfl⟩ <|
    .nil
#print axioms cert_d5058e9a96e6261cdbd802209518f159d0f60a420b7458865ee2a0fe8a41ab4f

theorem cert_3ab0894812944a7f2dd7105aa6c0ffed9bacf695cd2f201c45fa93b1ed0bad21 : FormMatch "ノ順序ニ準拠シ差押債権者ヲシテ払渡証書又ハ保管証書分割" "保管證書ノ分割ヲ金庫ニ請求スヘシ" ["保管証書", "分割"] where
  nonempty := fun h => nomatch h
  occurrences :=
    .cons ⟨"ノ順序ニ準拠シ差押債権者ヲシテ払渡証書又ハ".toList, "分割".toList, rfl⟩ ⟨"".toList, "ノ分割ヲ金庫ニ請求スヘシ".toList, rfl⟩ <|
    .cons ⟨"ノ順序ニ準拠シ差押債権者ヲシテ払渡証書又ハ保管証書".toList, "".toList, rfl⟩ ⟨"保管証書ノ".toList, "ヲ金庫ニ請求スヘシ".toList, rfl⟩ <|
    .nil
#print axioms cert_3ab0894812944a7f2dd7105aa6c0ffed9bacf695cd2f201c45fa93b1ed0bad21

end JPVerify.ArchivalCitationCertificates
