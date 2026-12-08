namespace JPVerify.HistoricalBody

structure Observation where
  revision : String
  day : Nat
  xmlUnits : Nat
  jsonUnits : Nat

/-- Two exact edition requests on one date can expose different body availability. -/
structure DifferentAvailability (empty populated : Observation) : Prop where
  equalDay : empty.day = populated.day
  distinctEdition : empty.revision ≠ populated.revision
  emptyXml : empty.xmlUnits = 0
  emptyJson : empty.jsonUnits = 0
  populatedXml : 0 < populated.xmlUnits
  agreeingCount : populated.xmlUnits = populated.jsonUnits

end JPVerify.HistoricalBody
