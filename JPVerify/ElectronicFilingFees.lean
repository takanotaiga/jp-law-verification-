namespace JPVerify.ElectronicFilingFees

inductive Activity where
  | initialVesselRegistration
  | fullCalendarYearHydrology
  | shorterHydrologyPeriod

structure Rate where
  ordinaryYen : Nat
  electronicYen : Nat

structure Schedule where
  vessel : Rate
  fullYear : Rate
  shorterPeriod : Rate

/-- The edition and activity require independent confirmation. An electronic filing must
    meet former Article 3(1) and all applicable exclusions and implementing rules.
    For hydrology the last fact records whether daily-flow charts are omitted. -/
def assess (schedule : Schedule) (activity : Activity) (editionVerified activityVerified
    electronicUnderArticle3 noDailyFlowCharts : Option Bool) : Option Nat := do
  if editionVerified != some true || activityVerified != some true then none else do
    let electronic ← electronicUnderArticle3
    let rate := match activity with
      | .initialVesselRegistration => schedule.vessel
      | .fullCalendarYearHydrology => schedule.fullYear
      | .shorterHydrologyPeriod => schedule.shorterPeriod
    let yen := if electronic then rate.electronicYen else rate.ordinaryYen
    match activity with
    | .initialVesselRegistration => some yen
    | _ => do
      let omitDaily ← noDailyFlowCharts
      if omitDaily then
        if yen % 2 == 0 then some (yen / 2) else none
      else some yen

end JPVerify.ElectronicFilingFees
