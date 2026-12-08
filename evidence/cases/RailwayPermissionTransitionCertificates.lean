import JPVerify.RailwayPermissionTransition
open JPVerify.RailwayPermissionTransition
namespace JPVerify.RailwayPermissionTransitionCertificates
private def worlds : List (Option Bool × Option Bool × Option Bool × Option Bool × Option Bool) := [
  (none, none, none, none, none),
  (none, none, some false, none, some false),
  (none, none, some true, none, none),
  (none, some false, none, some false, none),
  (none, some false, some false, some false, some false),
  (none, some false, some true, some false, none),
  (none, some true, none, none, none),
  (none, some true, some false, none, some false),
  (none, some true, some true, none, none),
  (some false, none, none, some false, some false),
  (some false, none, some false, some false, some false),
  (some false, none, some true, some false, some false),
  (some false, some false, none, some false, some false),
  (some false, some false, some false, some false, some false),
  (some false, some false, some true, some false, some false),
  (some false, some true, none, some false, some false),
  (some false, some true, some false, some false, some false),
  (some false, some true, some true, some false, some false),
  (some true, none, none, none, none),
  (some true, none, some false, none, some false),
  (some true, none, some true, none, some true),
  (some true, some false, none, some false, none),
  (some true, some false, some false, some false, some false),
  (some true, some false, some true, some false, some true),
  (some true, some true, none, some true, none),
  (some true, some true, some false, some true, some false),
  (some true, some true, some true, some true, some true)
]

theorem cert_77dd446f4348d49933eef89e7ea7b4fa6bb32c80b603b100d90e05050447f268 :
  worlds.all (fun (boundary, licence, application, permitted, pending) =>
    evaluate boundary licence application == ⟨permitted, pending⟩) = true := rfl
#print axioms cert_77dd446f4348d49933eef89e7ea7b4fa6bb32c80b603b100d90e05050447f268

theorem cert_d10429ddcaf860ccc96266c0443d4f962d22d503baf0e9679c16e470c4bcf834 :
  ∀ boundary, (evaluate boundary (some false) (some true)).deemedPermission = some false := applicationAlone
#print axioms cert_d10429ddcaf860ccc96266c0443d4f962d22d503baf0e9679c16e470c4bcf834

theorem cert_471d469ec12ae611b479d583fd3394ec125203442445b00811dcff01a35c6ef4 :
  "この法律の施行の際現にこの法律による改正前の鉄道事業法（以下「旧法」という。）第三条第一項の免許を受けている者は、この法律による改正後の鉄道事業法（以下「新法」という。）第三条第一項の許可を受けたものとみなす。" = "この法律の施行の際現にこの法律による改正前の鉄道事業法（以下「旧法」という。）第三条第一項の免許を受けている者は、この法律による改正後の鉄道事業法（以下「新法」という。）第三条第一項の許可を受けたものとみなす。" ∧ "この法律の施行の際現にこの法律による改正前の鉄道事業法（以下「旧法」という。）第三条第一項の免許を受けている者は、この法律による改正後の鉄道事業法（以下「新法」という。）第三条第一項の許可を受けたものとみなす。" = "この法律の施行の際現にこの法律による改正前の鉄道事業法（以下「旧法」という。）第三条第一項の免許を受けている者は、この法律による改正後の鉄道事業法（以下「新法」という。）第三条第一項の許可を受けたものとみなす。" := ⟨rfl, rfl⟩
#print axioms cert_471d469ec12ae611b479d583fd3394ec125203442445b00811dcff01a35c6ef4

theorem cert_689810fd909307c2ad7dca665ce01e9b00125e2bf3abbff2c489469277db3549 :
  "この法律の施行の際現にされている旧法第三条第一項の免許の申請は、新法第三条第一項の許可の申請とみなす。" = "この法律の施行の際現にされている旧法第三条第一項の免許の申請は、新法第三条第一項の許可の申請とみなす。" ∧ "この法律の施行の際現にされている旧法第三条第一項の免許の申請は、新法第三条第一項の許可の申請とみなす。" = "この法律の施行の際現にされている旧法第三条第一項の免許の申請は、新法第三条第一項の許可の申請とみなす。" := ⟨rfl, rfl⟩
#print axioms cert_689810fd909307c2ad7dca665ce01e9b00125e2bf3abbff2c489469277db3549

end JPVerify.RailwayPermissionTransitionCertificates
