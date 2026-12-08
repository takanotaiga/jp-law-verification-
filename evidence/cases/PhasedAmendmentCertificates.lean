import JPVerify.PhasedAmendment
open JPVerify.PhasedAmendment
namespace JPVerify.PhasedAmendmentCertificates
set_option maxRecDepth 8192

theorem cert_4fedcbc65137db9e3e21dd8c16246f15f06fadf0abc17056ea19bd29fe7b88a9 :
  conflictingNumbers 76 67 76 = true := rfl
#print axioms cert_4fedcbc65137db9e3e21dd8c16246f15f06fadf0abc17056ea19bd29fe7b88a9

theorem cert_78c715a2bffb1d4479c07d7027e2958064c2afff349913bd0332223a4a8b3166 :
  (19630608 < 19640101 && 19640101 < 19640401) = true := rfl
#print axioms cert_78c715a2bffb1d4479c07d7027e2958064c2afff349913bd0332223a4a8b3166

theorem cert_afae8bf198121e0ddd37551088a4eeb49ffa7c229fe76b7cb285b6f0e58debe3 :
  itemSpan 2 3 4 6 = [⟨2, 3, 4⟩, ⟨2, 3, 5⟩, ⟨2, 3, 6⟩] := rfl
#print axioms cert_afae8bf198121e0ddd37551088a4eeb49ffa7c229fe76b7cb285b6f0e58debe3

theorem cert_62617ef06aad16e848f0bc3727eb76e3a47ccae3bf730d6613ea2be10f9f8da8 :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 4⟩ (some false) = some 19640401 := rfl
#print axioms cert_62617ef06aad16e848f0bc3727eb76e3a47ccae3bf730d6613ea2be10f9f8da8

theorem cert_63285e8b15c44182bc3b6f9b18681cd68646815890792c5ae56e5384a74610cf :
  operandAt 19640331 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 4⟩ (some false)) "営造物" "施設" = some "営造物" := rfl
#print axioms cert_63285e8b15c44182bc3b6f9b18681cd68646815890792c5ae56e5384a74610cf

theorem cert_7a7ef442af5a7498b2913c6e5958e13d651bf0d050c22cfe82e8dcce14e0faee :
  operandAt 19640401 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 4⟩ (some false)) "営造物" "施設" = some "施設" := rfl
#print axioms cert_7a7ef442af5a7498b2913c6e5958e13d651bf0d050c22cfe82e8dcce14e0faee

theorem cert_64d0e2bedf9c454b6f68a6aa516eb6f035cb7751eb29591840e82ec6bd4821ac :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 5⟩ (some false) = some 19640401 := rfl
#print axioms cert_64d0e2bedf9c454b6f68a6aa516eb6f035cb7751eb29591840e82ec6bd4821ac

theorem cert_89a7e6573c68bb28e9351c624814bfeb8ac9fcf0a635eeb3a4f9033826346f8c :
  operandAt 19640331 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 5⟩ (some false)) "営造物" "施設" = some "営造物" := rfl
#print axioms cert_89a7e6573c68bb28e9351c624814bfeb8ac9fcf0a635eeb3a4f9033826346f8c

theorem cert_152463973124147eb62351ef905faa103d6e5a9fd6fd907f3debb435ce27162b :
  operandAt 19640401 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 5⟩ (some false)) "営造物" "施設" = some "施設" := rfl
#print axioms cert_152463973124147eb62351ef905faa103d6e5a9fd6fd907f3debb435ce27162b

theorem cert_40684136d0150280766743453ddb45abf678fc9b7e6cd17e9ceebf718e12c3ff :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 6⟩ (some false) = some 19640401 := rfl
#print axioms cert_40684136d0150280766743453ddb45abf678fc9b7e6cd17e9ceebf718e12c3ff

theorem cert_6ce6b89b4fe708eb98ff65ba18a36f33143fc46b17a0762d079e6096ed81b989 :
  operandAt 19640331 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 6⟩ (some false)) "営造物" "施設" = some "営造物" := rfl
#print axioms cert_6ce6b89b4fe708eb98ff65ba18a36f33143fc46b17a0762d079e6096ed81b989

theorem cert_0bb6dd8c13bdc12a1680ef249d1e82289e5ecb8ef7619c1d173bf58804e5950d :
  operandAt 19640401 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 6⟩ (some false)) "営造物" "施設" = some "施設" := rfl
#print axioms cert_0bb6dd8c13bdc12a1680ef249d1e82289e5ecb8ef7619c1d173bf58804e5950d

theorem cert_6d87e662aad63ad6915f994b24bcd2da657673cbaf98c7fa3ed276e60c1e2c87 :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 8⟩ (some false) = some 19630608 := rfl
#print axioms cert_6d87e662aad63ad6915f994b24bcd2da657673cbaf98c7fa3ed276e60c1e2c87

theorem cert_936aa10dadf9fe67a0a1bfd026cbb8c70e6e721e3d77c655a89e81f489f4964d :
  operandAt 19630607 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 8⟩ (some false)) "罹災者の救護等" "罹災者の救護、交通安全の保持等" = some "罹災者の救護等" := rfl
#print axioms cert_936aa10dadf9fe67a0a1bfd026cbb8c70e6e721e3d77c655a89e81f489f4964d

theorem cert_28ecb9cbefeac1f09a01d0e961cb601ea922b9d5190e79f9ebf8363cb51738ad :
  operandAt 19630608 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 8⟩ (some false)) "罹災者の救護等" "罹災者の救護、交通安全の保持等" = some "罹災者の救護、交通安全の保持等" := rfl
#print axioms cert_28ecb9cbefeac1f09a01d0e961cb601ea922b9d5190e79f9ebf8363cb51738ad

theorem cert_8fe3eb310d1c0ecb789de067a4cef672a3795b88e60e13cb744fe12654c75b71 :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 21⟩ (some false) = some 19640401 := rfl
#print axioms cert_8fe3eb310d1c0ecb789de067a4cef672a3795b88e60e13cb744fe12654c75b71

theorem cert_29a10845928ef5a19418c495a3d2e394aae88f5545a6af03a0136f44cc8d3efc :
  operandAt 19640331 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 21⟩ (some false)) "地方税、使用料（普通地方公共団体の経営する企業の徴収する料金を含む。以下同じ。）、手数料、分担金、加入金又は夫役現品を賦課徴収する" "地方税を賦課徴収し、又は分担金、使用料、加入金若しくは手数料を徴収する" = some "地方税、使用料（普通地方公共団体の経営する企業の徴収する料金を含む。以下同じ。）、手数料、分担金、加入金又は夫役現品を賦課徴収する" := rfl
#print axioms cert_29a10845928ef5a19418c495a3d2e394aae88f5545a6af03a0136f44cc8d3efc

theorem cert_618142dfe1c8cfd45aa1be740fbc4a12d40eb4cc182d1bf64745c442c7dd2f59 :
  operandAt 19640401 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 21⟩ (some false)) "地方税、使用料（普通地方公共団体の経営する企業の徴収する料金を含む。以下同じ。）、手数料、分担金、加入金又は夫役現品を賦課徴収する" "地方税を賦課徴収し、又は分担金、使用料、加入金若しくは手数料を徴収する" = some "地方税を賦課徴収し、又は分担金、使用料、加入金若しくは手数料を徴収する" := rfl
#print axioms cert_618142dfe1c8cfd45aa1be740fbc4a12d40eb4cc182d1bf64745c442c7dd2f59

theorem cert_bb0ef9122fe52eb19e7fe09c6973304e768db4e264fc70a1ea6c031a78a3eb09 :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 22⟩ (some false) = some 19640401 := rfl
#print axioms cert_bb0ef9122fe52eb19e7fe09c6973304e768db4e264fc70a1ea6c031a78a3eb09

theorem cert_cb045f257c94262e0b841b0cead6f6ae07912d99dabc452351e582e8acf71913 :
  operandAt 19640331 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 22⟩ (some false)) "基本財産又は減債基金その他積立金穀等" "基金" = some "基本財産又は減債基金その他積立金穀等" := rfl
#print axioms cert_cb045f257c94262e0b841b0cead6f6ae07912d99dabc452351e582e8acf71913

theorem cert_42d11407f97a6bab49058859755a64ffba01b1f38ff74e7c12dc61a11e7d9be6 :
  operandAt 19640401 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 3, 22⟩ (some false)) "基本財産又は減債基金その他積立金穀等" "基金" = some "基金" := rfl
#print axioms cert_42d11407f97a6bab49058859755a64ffba01b1f38ff74e7c12dc61a11e7d9be6

theorem cert_65969f54d69d419c2fb137314de86b53e24abda9640a57128d22b123cf1cbbbb :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 5, 4⟩ (some false) = some 19640401 := rfl
#print axioms cert_65969f54d69d419c2fb137314de86b53e24abda9640a57128d22b123cf1cbbbb

theorem cert_d47c7f7a40c4c266d1822a24e66f68ffe4075e34a82b01bb138a02cf8a4d2044 :
  operandAt 19640331 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 5, 4⟩ (some false)) "営造物" "施設" = some "営造物" := rfl
#print axioms cert_d47c7f7a40c4c266d1822a24e66f68ffe4075e34a82b01bb138a02cf8a4d2044

theorem cert_ab2b0b0c3bff1c238bfc800a86cbc25f3b90904d6427cb9eac6a547a190c2410 :
  operandAt 19640401 (commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨2, 5, 4⟩ (some false)) "営造物" "施設" = some "施設" := rfl
#print axioms cert_ab2b0b0c3bff1c238bfc800a86cbc25f3b90904d6427cb9eac6a547a190c2410

theorem cert_6b024569e936d79f50d0df873c1db91d3e94ffc690f0a44e8711ec8a5f10a326 :
  commencement ⟨19630608, 19640101, 19640401⟩ [⟨2, 3, 8⟩] ⟨209, 0, 0⟩ (some true) = some 19640101 := rfl
#print axioms cert_6b024569e936d79f50d0df873c1db91d3e94ffc690f0a44e8711ec8a5f10a326

theorem cert_aa4f4c567927943c98f04a53ffd5e847e48189a706e76bbaa23a5707e40c8e0e :
  (fiscalYearStart 1964 == 19640401 && 19640101 < 19640401) = true := rfl
#print axioms cert_aa4f4c567927943c98f04a53ffd5e847e48189a706e76bbaa23a5707e40c8e0e

theorem cert_9c52ab0e17b3d2996b79db919efb69ff73cec92b3a8948cf849f77d9e934f00b :
  (! appliesToFiscalYear 1964 1963 && appliesToFiscalYear 1964 1964) = true := rfl
#print axioms cert_9c52ab0e17b3d2996b79db919efb69ff73cec92b3a8948cf849f77d9e934f00b

theorem cert_64dc9233ecf466baf186f60b9012d16306959abc8b67dd1873f0a29bbdb7edcb :
  (([⟨2, 3, 6⟩, ⟨2, 5, 4⟩] : List Coordinate).contains ⟨2, 3, 6⟩ && 19630811 < 19640401) = true := rfl
#print axioms cert_64dc9233ecf466baf186f60b9012d16306959abc8b67dd1873f0a29bbdb7edcb

theorem cert_5e795a9677685d624417c92f10d7a99feb65bdf4b869b4c13def5f0afe63bda9 :
  (([⟨2, 3, 6⟩, ⟨2, 5, 4⟩] : List Coordinate).contains ⟨2, 5, 4⟩ && 19630811 < 19640401) = true := rfl
#print axioms cert_5e795a9677685d624417c92f10d7a99feb65bdf4b869b4c13def5f0afe63bda9

end JPVerify.PhasedAmendmentCertificates
