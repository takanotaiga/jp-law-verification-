namespace JPVerify.HistoricalAvailability

/-- The recorded query precedes both the API floor and every dated catalog entry.
The two archived endpoint observations establish the recorded error and empty list. -/
abbrev VerifiedCatalogGap (query floor : Nat) (catalogDates : List Nat)
    (asOfError : String) (filteredRevisions : List String) : Prop :=
  query < floor ∧ catalogDates ≠ [] ∧
  catalogDates.all (fun day => decide (query < day)) = true ∧
  asOfError = "400044" ∧ filteredRevisions = []

end JPVerify.HistoricalAvailability
