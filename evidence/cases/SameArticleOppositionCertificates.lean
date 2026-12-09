import JPVerify.Core

namespace JPVerify.SameArticleOppositionCertificates

theorem cert_6ae3c18bfc5bdf725988f4d433ffce035e9e59c764ef145f4f94a6206958eb16 :
  ([⟨[], [], 739958⟩, ⟨["returning-to-garage-or-depot"], [], 739958⟩, ⟨["cannot-accept-hire-for-meal-or-break"], [], 739958⟩, ⟨["cannot-accept-hire-for-meal-or-break", "returning-to-garage-or-depot"], [], 739958⟩] : List World).map (fun w => (effective [⟨"ban", "一般乗用旅客自動車運送事業者の事業用自動車の運転者", "回送板の掲出", .prohibition, 739958, 739959, (.negate (.either (.atom "cannot-accept-hire-for-meal-or-break") (.atom "returning-to-garage-or-depot"))), [], []⟩, ⟨"duty", "一般乗用旅客自動車運送事業者の事業用自動車の運転者", "回送板の掲出", .obligation, 739958, 739959, (.either (.atom "cannot-accept-hire-for-meal-or-break") (.atom "returning-to-garage-or-depot")), [], []⟩] w).map Norm.mode) = [[.prohibition], [.obligation], [.obligation], [.obligation]] := rfl
#print axioms cert_6ae3c18bfc5bdf725988f4d433ffce035e9e59c764ef145f4f94a6206958eb16

theorem cert_38a6e0f52a8527807a66a26c3c98da2832af2fca96ecb432e764d39c47ebe11f :
  ([⟨[], [], 739958⟩, ⟨["returning-to-garage-or-depot"], [], 739958⟩, ⟨["cannot-accept-hire-for-meal-or-break"], [], 739958⟩, ⟨["cannot-accept-hire-for-meal-or-break", "returning-to-garage-or-depot"], [], 739958⟩] : List World).any (contradictoryAt [⟨"ban", "一般乗用旅客自動車運送事業者の事業用自動車の運転者", "回送板の掲出", .prohibition, 739958, 739959, (.negate (.either (.atom "cannot-accept-hire-for-meal-or-break") (.atom "returning-to-garage-or-depot"))), [], []⟩, ⟨"duty", "一般乗用旅客自動車運送事業者の事業用自動車の運転者", "回送板の掲出", .obligation, 739958, 739959, (.either (.atom "cannot-accept-hire-for-meal-or-break") (.atom "returning-to-garage-or-depot")), [], []⟩]) = false := rfl
#print axioms cert_38a6e0f52a8527807a66a26c3c98da2832af2fca96ecb432e764d39c47ebe11f

theorem cert_8bce47bd95229d95838a9b5be569aebdc776f6dc58ebe67632b3b153a0894615 :
  ([⟨[], [], 739958⟩, ⟨["returning-to-garage-or-depot"], [], 739958⟩, ⟨["cannot-accept-hire-for-meal-or-break"], [], 739958⟩, ⟨["cannot-accept-hire-for-meal-or-break", "returning-to-garage-or-depot"], [], 739958⟩] : List World).map (contradictoryAt [⟨"ban", "一般乗用旅客自動車運送事業者の事業用自動車の運転者", "回送板の掲出", .prohibition, 739958, 739959, .truth, [], []⟩, ⟨"duty", "一般乗用旅客自動車運送事業者の事業用自動車の運転者", "回送板の掲出", .obligation, 739958, 739959, (.either (.atom "cannot-accept-hire-for-meal-or-break") (.atom "returning-to-garage-or-depot")), [], []⟩]) = [false, true, true, true] := rfl
#print axioms cert_8bce47bd95229d95838a9b5be569aebdc776f6dc58ebe67632b3b153a0894615

theorem cert_9ea61bcccafb0b75fbdced573e58e5f6f7b4efa0d6d53931c772cb2da46ad3f2 :
  ([⟨[], [], 739958⟩, ⟨["has-any-disqualifying-condition"], [], 739958⟩, ⟨["meets-all-registration-requirements"], [], 739958⟩, ⟨["meets-all-registration-requirements", "has-any-disqualifying-condition"], [], 739958⟩] : List World).map (fun w => (effective [⟨"ban", "厚生労働大臣", "第二十三条の二の二十三第一項の登録", .prohibition, 739958, 739959, (.atom "has-any-disqualifying-condition"), [], ["duty"]⟩, ⟨"duty", "厚生労働大臣", "第二十三条の二の二十三第一項の登録", .obligation, 739958, 739959, (.atom "meets-all-registration-requirements"), [], []⟩] w).map Norm.mode) = [[], [.prohibition], [.obligation], [.prohibition]] := rfl
#print axioms cert_9ea61bcccafb0b75fbdced573e58e5f6f7b4efa0d6d53931c772cb2da46ad3f2

theorem cert_51ed0fa4f02f30e37e2aa30644b680718497eaaa22c4744ae363cc6a17a01813 :
  ([⟨[], [], 739958⟩, ⟨["has-any-disqualifying-condition"], [], 739958⟩, ⟨["meets-all-registration-requirements"], [], 739958⟩, ⟨["meets-all-registration-requirements", "has-any-disqualifying-condition"], [], 739958⟩] : List World).any (contradictoryAt [⟨"ban", "厚生労働大臣", "第二十三条の二の二十三第一項の登録", .prohibition, 739958, 739959, (.atom "has-any-disqualifying-condition"), [], ["duty"]⟩, ⟨"duty", "厚生労働大臣", "第二十三条の二の二十三第一項の登録", .obligation, 739958, 739959, (.atom "meets-all-registration-requirements"), [], []⟩]) = false := rfl
#print axioms cert_51ed0fa4f02f30e37e2aa30644b680718497eaaa22c4744ae363cc6a17a01813

theorem cert_69f978ef8be1e3becb392ba82da6ee9852d1ca69f24f9e79e75794c3a4d5600e :
  ([⟨[], [], 739958⟩, ⟨["has-any-disqualifying-condition"], [], 739958⟩, ⟨["meets-all-registration-requirements"], [], 739958⟩, ⟨["meets-all-registration-requirements", "has-any-disqualifying-condition"], [], 739958⟩] : List World).map (contradictoryAt [⟨"ban", "厚生労働大臣", "第二十三条の二の二十三第一項の登録", .prohibition, 739958, 739959, (.atom "has-any-disqualifying-condition"), [], []⟩, ⟨"duty", "厚生労働大臣", "第二十三条の二の二十三第一項の登録", .obligation, 739958, 739959, (.atom "meets-all-registration-requirements"), [], []⟩]) = [false, false, false, true] := rfl
#print axioms cert_69f978ef8be1e3becb392ba82da6ee9852d1ca69f24f9e79e75794c3a4d5600e

end JPVerify.SameArticleOppositionCertificates
