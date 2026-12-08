namespace JPVerify.LegacyEgov

abbrev Items := List (String × String)

structure Insertion where
  day : Nat
  predecessor : String
  item : String
  text : String

/-- The numbered predecessor must be unique, and the new number must be unused. -/
def insertAfter (items : Items) (change : Insertion) : Option Items :=
  if (items.filter (fun row => row.1 == change.predecessor)).length != 1 ||
      items.any (fun row => row.1 == change.item) then none
  else some (items.flatMap (fun row =>
    if row.1 == change.predecessor then [row, (change.item, change.text)] else [row]))

/-- Replay the supplied insertions. Completeness of the supplied amendment list is external. -/
def replay (day : Nat) (items : Items) (changes : List Insertion) : Option Items :=
  changes.foldlM (fun state change => if change.day ≤ day then insertAfter state change else some state) items

def omitsDueInsertion (day : Nat) (items : Items) (change : Insertion) : Bool :=
  decide (change.day ≤ day) && !items.any (fun row => row.1 == change.item)

end JPVerify.LegacyEgov
