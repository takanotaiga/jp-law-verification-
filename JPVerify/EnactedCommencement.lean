import JPVerify.CommencementSchedule

namespace JPVerify.EnactedCommencement
open JPVerify.CommencementSchedule

structure Rule where
  applies : Option Bool
  window : Option Interval

/-- An unknown selector, an unbounded selected rule, or overlapping selections blocks assignment. -/
def resolve (general : Option Interval) (exceptions : List Rule) : Option Interval :=
  if exceptions.any (fun rule => rule.applies.isNone) then none
  else
    match exceptions.filter (fun rule => rule.applies == some true) with
    | [] => general
    | [rule] => rule.window
    | _ => none

def wellFormed (window : Interval) : Bool := window.first ≤ window.last

def endsBefore (day : Nat) (window : Option Interval) : Bool :=
  match window with
  | some interval => wellFormed interval && interval.last < day
  | none => false

/-- When all enacted date windows end before a day, selection cannot create a later date. -/
def boundsEveryBranch (day : Nat) (general : Option Interval) (exceptions : List Rule) : Bool :=
  endsBefore day general && exceptions.all (fun rule => endsBefore day rule.window)

end JPVerify.EnactedCommencement
