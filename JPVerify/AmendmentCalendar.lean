import JPVerify.EnactedCommencement

namespace JPVerify.AmendmentCalendar
open JPVerify.CommencementSchedule (Interval)

structure Shift where
  first : Nat
  last : Nat
  step : Nat

/-- Replay an increasing renumbering in the specified supplementary-article range. -/
def renumber (change : Shift) (article : Nat) : Option Nat :=
  if change.first == 0 || change.last < change.first || change.step == 0 then none
  else if change.first ≤ article && article ≤ change.last then some (article + change.step)
  else some article

/-- For the dates needed here, dates are ordered by year, month and day in base 100. -/
def dateKey (year month day : Nat) : Nat := year * 10000 + month * 100 + day

def nextJanuary (day : Nat) : Nat := dateKey (day / 10000 + 1) 1 1

/-- Transfer a window through a next-calendar-year commencement clause. -/
def nextCalendarYear (window : Interval) : Option Interval :=
  if window.first ≤ window.last then some ⟨nextJanuary window.first, nextJanuary window.last⟩
  else none

/-- Locate a unique original paragraph behind an abridged paragraph number. -/
def originalNumber (offset : Nat) (present : List (Nat × Nat)) (abridged : Nat) : Option Nat :=
  if abridged ≤ 1 || !(present.all (fun (old, new) => old == new + offset)) then none
  else if !(present.any (fun (_, new) => new == abridged - 1) &&
            present.any (fun (_, new) => new == abridged + 1)) then none
  else some (abridged + offset)

/-- Count two clocks separately when a special application rule predates promulgation. -/
def precedingApplication (application targetCommencement promulgation generalCommencement : Nat) : Bool :=
  application < targetCommencement && targetCommencement < promulgation && promulgation < generalCommencement

end JPVerify.AmendmentCalendar
