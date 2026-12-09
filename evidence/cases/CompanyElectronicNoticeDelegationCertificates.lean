namespace JPVerify.CompanyElectronicNoticeDelegation
set_option maxRecDepth 8192

def statutoryAddress : List Nat := [2, 1, 34]
def methodAddresses : List (List Nat) := [[222, 1, 1, 1], [222, 1, 1, 2], [222, 1, 2]]
def measureAddress : List Nat := [223, 1]
def relativeReference : List Nat := [222, 1, 1, 2]
def qualificationAddress : List Nat := [222, 2]
def regulation : List String := ["法第二条第三十四号に規定する電子情報処理組織を使用する方法その他の情報通信の技術を利用する方法であって法務省令で定めるものは、次に掲げる方法とする。", "電子情報処理組織を使用する方法のうちイ又はロに掲げるもの", "送信者の使用に係る電子計算機と受信者の使用に係る電子計算機とを接続する電気通信回線を通じて送信し、受信者の使用に係る電子計算機に備えられたファイルに記録する方法", "送信者の使用に係る電子計算機に備えられたファイルに記録された情報の内容を電気通信回線を通じて情報の提供を受ける者の閲覧に供し、当該情報の提供を受ける者の使用に係る電子計算機に備えられたファイルに当該情報を記録する方法", "磁気ディスクその他これに準ずる方法により一定の情報を確実に記録しておくことができる物をもって調製するファイルに情報を記録したものを交付する方法", "前項各号に掲げる方法は、受信者がファイルへの記録を出力することにより書面を作成することができるものでなければならない。", "法第二条第三十四号に規定する措置であって法務省令で定めるものは、前条第一項第一号ロに掲げる方法のうち、インターネットに接続された自動公衆送信装置を使用するものによる措置とする。"]
def ministryComparison : List String := ["法第二条第三十四号に規定する電子情報処理組織を使用する方法その他の情報通信の技術を利用する方法であって法務省令で定めるものは、次に掲げる方法とする。", "電子情報処理組織を使用する方法のうちイ又はロに掲げるもの", "送信者の使用に係る電子計算機と受信者の使用に係る電子計算機とを接続する電気通信回線を通じて送信し、受信者の使用に係る電子計算機に備えられたファイルに記録する方法", "送信者の使用に係る電子計算機に備えられたファイルに記録された情報の内容を電気通信回線を通じて情報の提供を受ける者の閲覧に供し、当該情報の提供を受ける者の使用に係る電子計算機に備えられたファイルに当該情報を記録する方法", "磁気ディスクその他これに準ずる方法により一定の情報を確実に記録しておくことができる物をもって調製するファイルに情報を記録したものを交付する方法", "前項各号に掲げる方法は、受信者がファイルへの記録を出力することにより書面を作成することができるものでなければならない。", "法第二条第三十四号に規定する措置であって法務省令で定めるものは、前条第一項第一号ロに掲げる方法のうち、インターネットに接続された自動公衆送信装置を使用するものによる措置とする。"]

theorem cert_df680f089fb30776e91ee65f773d57e95df0f5214464f23c9026a7b2d414702f :
    statutoryAddress = [2, 1, 34] ∧
    methodAddresses = [[222, 1, 1, 1], [222, 1, 1, 2], [222, 1, 2]] ∧
    measureAddress = [223, 1] ∧ qualificationAddress = [222, 2] ∧
    relativeReference = [222, 1, 1, 2] ∧
    methodAddresses.contains relativeReference = true ∧ regulation = ministryComparison :=
  ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_df680f089fb30776e91ee65f773d57e95df0f5214464f23c9026a7b2d414702f

structure Method where
  directAndRecorded : Bool
  viewAndRecorded : Bool
  deliveredRecord : Bool
  outputCapable : Bool
  onlinePublicDevice : Bool

def methodQualification (facts : Method) : Bool :=
  (facts.directAndRecorded || facts.viewAndRecorded || facts.deliveredRecord) && facts.outputCapable

def measureBranch (facts : Method) : Bool :=
  facts.viewAndRecorded && facts.onlinePublicDevice

def scopedPublication (facts : Method) : Bool :=
  methodQualification facts && measureBranch facts

def interruptionWithinLimit (period interruption : Nat) : Bool :=
  decide (0 < period ∧ 10 * interruption ≤ 1 * period)

def safeInterruption (period interruption : Nat) (goodFaith noGrossNegligence justCause promptDisclosure : Bool) : Bool :=
  ((goodFaith && noGrossNegligence) || justCause) && interruptionWithinLimit period interruption && promptDisclosure

def permittedFallback (electedElectronic unableForUnavoidableCause fallbackInBylaws : Bool) : Bool :=
  electedElectronic && unableForUnavoidableCause && fallbackInBylaws

theorem cert_281879b372c2f27321e8b74ddc7cd3d4f4815d39f74fc8bcba37e93921bb6b1b :
    (∀ facts : Method, scopedPublication facts = true →
      methodQualification facts = true ∧ measureBranch facts = true) ∧
    methodQualification ⟨false, false, true, true, false⟩ = true ∧
    measureBranch ⟨false, false, true, true, false⟩ = false ∧
    measureBranch ⟨false, true, false, false, true⟩ = true ∧
    scopedPublication ⟨false, true, false, false, true⟩ = false ∧
    scopedPublication ⟨false, true, false, true, true⟩ = true ∧
    safeInterruption 100 10 true true false true = true ∧
    safeInterruption 100 10 false false true true = true ∧
    safeInterruption 100 11 true true true true = false ∧
    safeInterruption 100 10 true false false true = false ∧
    safeInterruption 100 10 true true true false = false ∧
    permittedFallback true true false = false ∧ permittedFallback true true true = true := by
  refine ⟨?_, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
  intro facts qualifies
  change (methodQualification facts && measureBranch facts) = true at qualifies
  generalize methodQualification facts = method at qualifies ⊢
  generalize measureBranch facts = measure at qualifies ⊢
  cases method <;> cases measure
  · cases qualifies
  · cases qualifies
  · cases qualifies
  · exact ⟨rfl, rfl⟩
#print axioms cert_281879b372c2f27321e8b74ddc7cd3d4f4815d39f74fc8bcba37e93921bb6b1b
end JPVerify.CompanyElectronicNoticeDelegation
