import JPVerify.ArticleTextHistory
import JPVerify.CommencementSchedule

namespace JPVerify.FacilityText
open JPVerify.ArticleTextHistory
open JPVerify.CommencementSchedule (Interval)

/-- A published insertion establishes the beginning of the reconstructed lineage. -/
def scopedText (day : Nat) (baseline : Interval) (text : String) (reviews : List Review) :
    Option (Option String) :=
  if baseline.first ≤ baseline.last && baseline.last ≤ day
  then asOf day (some text) reviews
  else none

end JPVerify.FacilityText
