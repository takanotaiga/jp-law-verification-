import JPVerify.DatedAmendment
import JPVerify.AmendmentScope
open JPVerify.DatedAmendment
namespace JPVerify.DatedAmendmentCertificates
set_option maxRecDepth 8192
set_option maxHeartbeats 4000000

private def base_416AC0000000123_59 := article [["権利に関する登記の登記事項は、次のとおりとする。", "登記の目的", "申請の受付の年月日及び受付番号", "登記原因及びその日付", "登記に係る権利の権利者の氏名又は名称及び住所並びに登記名義人が二人以上であるときは当該権利の登記名義人ごとの持分", "登記の目的である権利の消滅に関する定めがあるときは、その定め", "共有物分割禁止の定め（共有物若しくは所有権以外の財産権について民法（明治二十九年法律第八十九号）第二百五十六条第一項ただし書（同法第二百六十四条において準用する場合を含む。）の規定により分割をしない旨の契約をした場合若しくは同法第九百八条の規定により被相続人が遺言で共有物若しくは所有権以外の財産権について分割を禁止した場合における共有物若しくは所有権以外の財産権の分割を禁止する定め又は同法第九百七条第三項の規定により家庭裁判所が遺産である共有物若しくは所有権以外の財産権についてした分割を禁止する審判をいう。第六十五条において同じ。）があるときは、その定め", "民法第四百二十三条その他の法令の規定により他人に代わって登記を申請した者（以下「代位者」という。）があるときは、当該代位者の氏名又は名称及び住所並びに代位原因", "第二号に掲げるもののほか、権利の順位を明らかにするために必要な事項として法務省令で定めるもの"]]

private def ops_416AC0000000123_59 : List DatedOperation := []

theorem cert_280a82acff8bac2d8a7cb5f4bdea8b84d507698c96fba44c4f6a62f59f9c1308 : asOf 20160401 base_416AC0000000123_59 ops_416AC0000000123_59 = some (article [["権利に関する登記の登記事項は、次のとおりとする。", "登記の目的", "申請の受付の年月日及び受付番号", "登記原因及びその日付", "登記に係る権利の権利者の氏名又は名称及び住所並びに登記名義人が二人以上であるときは当該権利の登記名義人ごとの持分", "登記の目的である権利の消滅に関する定めがあるときは、その定め", "共有物分割禁止の定め（共有物若しくは所有権以外の財産権について民法（明治二十九年法律第八十九号）第二百五十六条第一項ただし書（同法第二百六十四条において準用する場合を含む。）の規定により分割をしない旨の契約をした場合若しくは同法第九百八条の規定により被相続人が遺言で共有物若しくは所有権以外の財産権について分割を禁止した場合における共有物若しくは所有権以外の財産権の分割を禁止する定め又は同法第九百七条第三項の規定により家庭裁判所が遺産である共有物若しくは所有権以外の財産権についてした分割を禁止する審判をいう。第六十五条において同じ。）があるときは、その定め", "民法第四百二十三条その他の法令の規定により他人に代わって登記を申請した者（以下「代位者」という。）があるときは、当該代位者の氏名又は名称及び住所並びに代位原因", "第二号に掲げるもののほか、権利の順位を明らかにするために必要な事項として法務省令で定めるもの"]]) := rfl
#print axioms cert_280a82acff8bac2d8a7cb5f4bdea8b84d507698c96fba44c4f6a62f59f9c1308

private def base_416AC0000000123_83 := article [["先取特権、質権若しくは転質又は抵当権の登記の登記事項は、第五十九条各号に掲げるもののほか、次のとおりとする。", "債権額（一定の金額を目的としない債権については、その価額）", "債務者の氏名又は名称及び住所", "所有権以外の権利を目的とするときは、その目的となる権利", "二以上の不動産に関する権利を目的とするときは、当該二以上の不動産及び当該権利", "外国通貨で第一号の債権額を指定した債権を担保する質権若しくは転質又は抵当権の登記にあっては、本邦通貨で表示した担保限度額"], ["登記官は、前項第四号に掲げる事項を明らかにするため、法務省令で定めるところにより、共同担保目録を作成することができる。"]]

private def ops_416AC0000000123_83 : List DatedOperation := []

theorem cert_5df17463aabb5f0b51489a241bfdd3287c0d4d68703402a97f56eba5a74fff04 : asOf 20160401 base_416AC0000000123_83 ops_416AC0000000123_83 = some (article [["先取特権、質権若しくは転質又は抵当権の登記の登記事項は、第五十九条各号に掲げるもののほか、次のとおりとする。", "債権額（一定の金額を目的としない債権については、その価額）", "債務者の氏名又は名称及び住所", "所有権以外の権利を目的とするときは、その目的となる権利", "二以上の不動産に関する権利を目的とするときは、当該二以上の不動産及び当該権利", "外国通貨で第一号の債権額を指定した債権を担保する質権若しくは転質又は抵当権の登記にあっては、本邦通貨で表示した担保限度額"], ["登記官は、前項第四号に掲げる事項を明らかにするため、法務省令で定めるところにより、共同担保目録を作成することができる。"]]) := rfl
#print axioms cert_5df17463aabb5f0b51489a241bfdd3287c0d4d68703402a97f56eba5a74fff04

theorem cert_eb56d4bc5c9a43514cd4d163fbc7c2ace1888610a605d18e894d4355ebc6830a : RecoveredUnit 20050618 20150501 base_416AC0000000123_83 ops_416AC0000000123_83 1 1 "債権額（一定の金額を目的としない債権については、その価額）" := ⟨by decide, rfl⟩
#print axioms cert_eb56d4bc5c9a43514cd4d163fbc7c2ace1888610a605d18e894d4355ebc6830a

theorem cert_042e81c352d4cf017b09a2404535dc6d211ab8caef50615842403dde78413284 : RecoveredUnit 20050618 20110630 base_416AC0000000123_59 ops_416AC0000000123_59 1 0 "権利に関する登記の登記事項は、次のとおりとする。" := ⟨by decide, rfl⟩
#print axioms cert_042e81c352d4cf017b09a2404535dc6d211ab8caef50615842403dde78413284

theorem cert_5b029374e00d2dd1f0de286e84ef93a047b25dbe66de5cd655363722bcf17d33 :
  JPVerify.AmendmentScope.separate [59, 83] [78, 80, 81, 88, 89, 90, 92, 93, 269, 281, 285, 374, 375, 376, 398] [] = true := rfl
#print axioms cert_5b029374e00d2dd1f0de286e84ef93a047b25dbe66de5cd655363722bcf17d33

theorem cert_0b39d4976556ab9baafa99a824b49b562cb273788269e66440f5808af05c1d06 :
  JPVerify.AmendmentScope.separate [59, 83] [70, 108, 141, 148, 765, 769] [] = true := rfl
#print axioms cert_0b39d4976556ab9baafa99a824b49b562cb273788269e66440f5808af05c1d06

theorem cert_10a7d8c348458f83a25e19fe3bcd1ae08af0bd6df3fc72092dc8a04f4be6cfcf :
  JPVerify.AmendmentScope.separate [59, 83] [6, 11, 16, 18, 25, 27, 29, 34, 58, 63, 93, 95, 119, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152, 153, 155, 158, 159, 160, 161, 162, 163, 164] [(126, 129)] = true := rfl
#print axioms cert_10a7d8c348458f83a25e19fe3bcd1ae08af0bd6df3fc72092dc8a04f4be6cfcf

theorem cert_2ff1a06b5bbc479b99d18f032bc1476ee110725d18295cedabc9baa49251f280 :
  JPVerify.AmendmentScope.separate [59, 83] [1, 3, 8, 17, 22, 50, 75, 86, 97, 98, 99, 100, 101, 102, 103, 104, 120, 121, 185, 258] [] = true := rfl
#print axioms cert_2ff1a06b5bbc479b99d18f032bc1476ee110725d18295cedabc9baa49251f280

theorem cert_aeb22f222739c2a4050640fa9cd83a1b4682be8d43c6405bea75b2e6e3874df0 :
  JPVerify.AmendmentScope.separate [59, 83] [119] [] = true := rfl
#print axioms cert_aeb22f222739c2a4050640fa9cd83a1b4682be8d43c6405bea75b2e6e3874df0

theorem cert_eda1381f6aee7c4eca756f333674b8a12cd05c9788ed040d924536464d1754ed :
  JPVerify.AmendmentScope.separate [64] [1, 2, 4, 68, 69, 70, 71, 73, 74, 75] [] = true := rfl
#print axioms cert_eda1381f6aee7c4eca756f333674b8a12cd05c9788ed040d924536464d1754ed

theorem cert_d554f305ab99a81c581fbd76edd34de55d1e074a0c474fb3a98cf3687c7f5fd0 :
  JPVerify.AmendmentScope.separate [372] [1, 23, 29, 67, 111, 113, 114, 191, 268, 269] [] = true := rfl
#print axioms cert_d554f305ab99a81c581fbd76edd34de55d1e074a0c474fb3a98cf3687c7f5fd0

theorem cert_9260579200872ad108f9bf935e4118195b7fa7e566292422f60b4c7c7becd707 :
  JPVerify.AmendmentScope.separate [59, 83] [22, 23, 24, 78, 81] [] = true := rfl
#print axioms cert_9260579200872ad108f9bf935e4118195b7fa7e566292422f60b4c7c7becd707

theorem cert_b5c7340c61fddfcf0d3e4b08e0b01371c80f7bdb89867c7b8dfc1db055067b52 :
  JPVerify.AmendmentScope.separate [64] [20, 22, 23, 26, 27, 48, 74, 75, 76] [] = true := rfl
#print axioms cert_b5c7340c61fddfcf0d3e4b08e0b01371c80f7bdb89867c7b8dfc1db055067b52

theorem cert_d066d2d572e88701a765efb7fae96de8bb9cb1ef492a613a94b6561cfaa99f66 :
  JPVerify.AmendmentScope.separate [59, 83] [52, 56, 81] [] = true := rfl
#print axioms cert_d066d2d572e88701a765efb7fae96de8bb9cb1ef492a613a94b6561cfaa99f66

theorem cert_01f7cc75c51499a32510c69f2e666c67ced97882dcec571dadadf519c14ad4ce :
  JPVerify.AmendmentScope.separate [59, 83] [2, 5, 6, 7, 14, 16, 18, 19, 22, 23, 25, 32, 40, 66, 70, 72, 99, 106, 108, 141, 148] [(5, 14), (16, 18), (25, 32)] = true := rfl
#print axioms cert_01f7cc75c51499a32510c69f2e666c67ced97882dcec571dadadf519c14ad4ce

theorem cert_80e9ae4804dc8b7e505e6ac0cb53a78535912474ada4d45464dedfb9e718bfb3 :
  JPVerify.AmendmentScope.separate [64] [20, 22, 23, 26, 27, 48, 75, 76, 77] [] = true := rfl
#print axioms cert_80e9ae4804dc8b7e505e6ac0cb53a78535912474ada4d45464dedfb9e718bfb3

theorem cert_5a03007708696ed756935a6efa69ba5d666c9394c4ec093019915ab4914c4595 :
  JPVerify.AmendmentScope.separate [64] [1, 11, 12, 18, 20, 22, 27, 75, 76, 77] [] = true := rfl
#print axioms cert_5a03007708696ed756935a6efa69ba5d666c9394c4ec093019915ab4914c4595

theorem cert_f0be1609f25da83ddcd2a3f059e513553e804b73c31686c2755f8362b6cbb45f :
  JPVerify.AmendmentScope.separate [59, 83] [7, 23, 52, 78, 81] [] = true := rfl
#print axioms cert_f0be1609f25da83ddcd2a3f059e513553e804b73c31686c2755f8362b6cbb45f

theorem cert_0053ffc67cdb4f24b52e03d7a1c0b35b152f4f38b02de0e336a41a74ed2e9926 :
  JPVerify.AmendmentScope.separate [59, 83] [11, 13, 15, 18, 21, 25, 29, 30, 31, 37, 45, 46, 47, 49, 52, 156, 157, 158] [] = true := rfl
#print axioms cert_0053ffc67cdb4f24b52e03d7a1c0b35b152f4f38b02de0e336a41a74ed2e9926

end JPVerify.DatedAmendmentCertificates
