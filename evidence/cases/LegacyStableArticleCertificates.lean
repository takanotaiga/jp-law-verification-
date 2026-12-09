import JPVerify.ArticleTextHistory
import JPVerify.CommencementSchedule

namespace JPVerify.LegacyStableArticleCertificates

theorem cert_da150e5596517aef2d15ffe20710e3f20af7fe09d81787d9e795c454f70709bb :
  decide (20121207 < 20130101 ∧ 20130101 ≤ 20130106) = true ∧
  (List.contains [[2], [3], [5], [12], [54], [55], [57]] [20]) = false ∧
  CommencementSchedule.status 20130106 (some ⟨20130401, 20130401⟩) = .pending ∧
  ArticleTextHistory.Scope.clear ⟨[[22]], []⟩ [8] = true ∧
  "第三条の国の行政機関には、法律の定める所掌事務の範囲内で、法律又は政令の定めるところにより、重要事項に関する調査審議、不服審査その他学識経験を有する者等の合議により処理することが適当な事務をつかさどらせるための合議制の機関を置くことができる。" = "第三条の国の行政機関には、法律の定める所掌事務の範囲内で、法律又は政令の定めるところにより、重要事項に関する調査審議、不服審査その他学識経験を有する者等の合議により処理することが適当な事務をつかさどらせるための合議制の機関を置くことができる。" ∧
  "第三条の国の行政機関には、法律の定める所掌事務の範囲内で、法律又は政令の定めるところにより、重要事項に関する調査審議、不服審査その他学識経験を有する者等の合議により処理することが適当な事務をつかさどらせるための合議制の機関を置くことができる。" = "第三条の国の行政機関には、法律の定める所掌事務の範囲内で、法律又は政令の定めるところにより、重要事項に関する調査審議、不服審査その他学識経験を有する者等の合議により処理することが適当な事務をつかさどらせるための合議制の機関を置くことができる。" :=
  ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩

#print axioms cert_da150e5596517aef2d15ffe20710e3f20af7fe09d81787d9e795c454f70709bb

end JPVerify.LegacyStableArticleCertificates
