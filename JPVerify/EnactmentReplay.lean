namespace JPVerify.EnactmentReplay

/-- A scoped substitution, as encoded from a reviewed amending publication. -/
structure Edit where
  address : List Nat
  before : String
  oldText : String
  newText : String
  after : String

def replay (address : List Nat) (original : String) (edits : List Edit) : Option (List Char) :=
  edits.foldlM (fun text edit =>
    if edit.address != address then some text
    else if text == edit.before.toList ++ edit.oldText.toList ++ edit.after.toList then
      some (edit.before.toList ++ edit.newText.toList ++ edit.after.toList)
    else none) original.toList

/-- The query is after commencement and before the independent comparison edition.
    The supplied edit lists encode the reviewed timeline and comparison timeline. -/
structure VerifiedSlice (commencement query comparison : Nat)
    (address : List Nat) (original recovered independentlyRead : String)
    (throughQuery throughComparison : List Edit) : Prop where
  commenced : commencement ≤ query
  laterEdition : query < comparison
  queryReplay : replay address original throughQuery = some recovered.toList
  comparisonReplay : replay address original throughComparison = some independentlyRead.toList

end JPVerify.EnactmentReplay
