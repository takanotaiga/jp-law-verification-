import JPVerify.AmendmentCalendar
import JPVerify.EnactmentReplay
import JPVerify.AmendmentScope
open JPVerify.AmendmentCalendar JPVerify.EnactedCommencement
namespace JPVerify.AmendmentCalendarCertificates
set_option maxRecDepth 8192

theorem cert_58298f9f0314ddc3579c148ee3ac69c76df1dc120bf46beabf9e51987a369462 :
  renumber ⟨9, 17, 1⟩ 9 = some 10 := rfl
#print axioms cert_58298f9f0314ddc3579c148ee3ac69c76df1dc120bf46beabf9e51987a369462

theorem cert_c44bff76f6173e303e8eaf7860b4fcda057caf088f6cb6304bb7675b713ff664 :
  resolve (some ⟨19941225, 19941225⟩) [⟨(some false), none⟩] = some ⟨19941225, 19941225⟩ := rfl
#print axioms cert_c44bff76f6173e303e8eaf7860b4fcda057caf088f6cb6304bb7675b713ff664

theorem cert_d17ef280b6ab441c8cfdba367aaf26facc9e336068c18fc58b13a29b5b1a04c8 :
  (endsBefore 20000401 (some ⟨19941225, 19941225⟩) && (19941125 ≤ 19941225)) = true := rfl
#print axioms cert_d17ef280b6ab441c8cfdba367aaf26facc9e336068c18fc58b13a29b5b1a04c8

theorem cert_3d4ac0796d38cf24efb66079615badb5a8cea39d8ee9cda64ac644a4933f4237 :
  JPVerify.AmendmentScope.reaches 2 [84, 118, 128, 144] [] = false := rfl
#print axioms cert_3d4ac0796d38cf24efb66079615badb5a8cea39d8ee9cda64ac644a4933f4237

theorem cert_8e242a57e5d2aeef2237da2cdf44ad62ba453095ea71435915bf9fdcbd5421fd :
  renumber ⟨9, 17, 1⟩ 10 = some 11 := rfl
#print axioms cert_8e242a57e5d2aeef2237da2cdf44ad62ba453095ea71435915bf9fdcbd5421fd

theorem cert_9ebd25d8a6c850fb5945fcf7dc3da615f58b4850a6be9d43fcbb689e4caac09e :
  nextCalendarYear ⟨19941225, 19941225⟩ = some ⟨19950101, 19950101⟩ := rfl
#print axioms cert_9ebd25d8a6c850fb5945fcf7dc3da615f58b4850a6be9d43fcbb689e4caac09e

theorem cert_546e3fa79db7e2096f1a1504df92be369282d2c30ef006cbcd80efc48459a058 :
  resolve (some ⟨19950101, 19950101⟩) [⟨(some false), none⟩] = some ⟨19950101, 19950101⟩ := rfl
#print axioms cert_546e3fa79db7e2096f1a1504df92be369282d2c30ef006cbcd80efc48459a058

theorem cert_e1db79d6de141292b20ec367b08d466610ed572d5bc94feff4a9d2b6bd481355 :
  (endsBefore 20000401 (some ⟨19950101, 19950101⟩) && (19940311 ≤ 19950101)) = true := rfl
#print axioms cert_e1db79d6de141292b20ec367b08d466610ed572d5bc94feff4a9d2b6bd481355

theorem cert_81c231b73ce77b3217c7d10d48c07f9c4c568ef06360a5f3b302183da46b6afe :
  JPVerify.AmendmentScope.reaches 2 [127, 143, 184] [] = false := rfl
#print axioms cert_81c231b73ce77b3217c7d10d48c07f9c4c568ef06360a5f3b302183da46b6afe

theorem cert_6a9fa8dbaf6aea703d8d497b35dded3f4edc863f7da7dd6fc59ef881daacf8f2 :
  originalNumber 2 [(6, 4), (7, 5), (9, 7), (10, 8)] 6 = some 8 := rfl
#print axioms cert_6a9fa8dbaf6aea703d8d497b35dded3f4edc863f7da7dd6fc59ef881daacf8f2

theorem cert_1f9d0a5aa2734fee4491aef0cd7652da9422f3634a89c0b753399999c86779d1 :
  precedingApplication 19500430 19500501 19500504 19500515 = true := rfl
#print axioms cert_1f9d0a5aa2734fee4491aef0cd7652da9422f3634a89c0b753399999c86779d1

theorem cert_7482f4193879add8a6f2e063fc62fc6de2d6a1c00585c147452913f6b8dbcb31 :
  JPVerify.EnactmentReplay.replay [128] "第百二十八条　普通地方公共団体の議会の議員は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、裁決若しくは判決又は前条の規定による決定若しくは判決が確定するまでは、その職を失わない。" [⟨[128], "第百二十八条　普通地方公共団体の議会の議員は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、", "裁決若しくは", "裁決又は", "判決又は前条の規定による決定若しくは判決が確定するまでは、その職を失わない。"⟩, ⟨[128], "第百二十八条　普通地方公共団体の議会の議員は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、裁決又は判決", "又は前条の規定による決定若しくは判決", "", "が確定するまでは、その職を失わない。"⟩] = some "第百二十八条　普通地方公共団体の議会の議員は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、裁決又は判決が確定するまでは、その職を失わない。".toList := rfl
#print axioms cert_7482f4193879add8a6f2e063fc62fc6de2d6a1c00585c147452913f6b8dbcb31

theorem cert_41367b5d802859b19470b9fa6279cd4c4c2cf78aa7a40294cb727822034c6ea0 :
  JPVerify.EnactmentReplay.replay [144] "第百四十四条　普通地方公共団体の長は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、裁決若しくは判決又は前条の規定による決定若しくは判決が確定するまでは、その職を失わない。" [⟨[144], "第百四十四条　普通地方公共団体の長は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、", "裁決若しくは", "裁決又は", "判決又は前条の規定による決定若しくは判決が確定するまでは、その職を失わない。"⟩, ⟨[144], "第百四十四条　普通地方公共団体の長は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、裁決又は判決", "又は前条の規定による決定若しくは判決", "", "が確定するまでは、その職を失わない。"⟩] = some "第百四十四条　普通地方公共団体の長は、公職選挙法第二百二条第一項若しくは第二百六条第一項の異議の申立、第二百二条第三項若しくは第二百六条第三項の訴願の提起、第二百三条第一項、第二百七条第一項若しくは第二百十条から第二百十二条までの訴訟の提起に対する決定、裁決又は判決が確定するまでは、その職を失わない。".toList := rfl
#print axioms cert_41367b5d802859b19470b9fa6279cd4c4c2cf78aa7a40294cb727822034c6ea0

end JPVerify.AmendmentCalendarCertificates
