namespace JPVerify.HistoricalCitation

structure Target where
  revision : String
  address : List String
  deleted : Bool
  hidden : Bool
  quoted : Bool
  deriving DecidableEq

/-- A claim about an encoded XML witness and the recorded edition candidates. -/
abbrev VerifiedTarget (candidates : List String) (citedAddress : List String) (target : Target) :
    Prop :=
  target.revision ∈ candidates ∧ target.address = citedAddress ∧
    target.deleted = false ∧ target.hidden = false ∧ target.quoted = false

end JPVerify.HistoricalCitation
