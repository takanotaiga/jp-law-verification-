import JPVerify.Core
open JPVerify

private def dayFive : World := ⟨[], [], 5⟩
private def specialDay : World := ⟨["exempt"], [], 5⟩
private def boundary : World := ⟨[], [], 8⟩
private def duty : Norm :=
  ⟨"duty", "actor", "file", .obligation, 1, 8, .truth, [.atom "exempt"], []⟩
private def ban : Norm :=
  ⟨"ban", "actor", "file", .prohibition, 3, 10, .truth, [], []⟩

example : contradictoryAt [duty, ban] dayFive = true := by decide
example : contradictoryAt [duty, ban] specialDay = false := by decide
example : contradictoryAt [duty, ban] boundary = false := by decide
example : contradictoryAt [duty, { ban with actor := "other actor" }] dayFive = false := by decide
example : contradictoryAt [duty, { ban with action := "pay" }] dayFive = false := by decide
example : contradictoryAt [{ ban with overrides := ["duty"] }, duty] dayFive = false := by decide

private def permission : Norm := { ban with id := "leave", mode := .permission, overrides := ["ban"] }
example : contradictoryAt [permission, ban, duty] dayFive = false := by decide
example : contradictoryAt [{ duty with id := "superior", overrides := ["leave"] }, permission, ban]
    dayFive = true := by decide
example : unreachable [duty] [specialDay, boundary] "duty" = true := by decide
example : redundant [duty, { duty with id := "duplicate" }] [dayFive, specialDay, boundary] duty = true := by decide
example : redundant [duty] [dayFive] duty = false := by decide
example : redundant [permission, ban, duty] [dayFive] permission = false := by decide
