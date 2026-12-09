namespace JPVerify.CountedReference

/-- XML positions are one-based ordinals of siblings of one provision kind. -/
structure Witness where
  current : Nat
  count : Nat
  following : Bool
  targets : List Nat

def Witness.matches (witness : Witness) : Bool :=
  2 ≤ witness.count && 0 < witness.current &&
    if witness.following then
      witness.targets == List.range' (witness.current + 1) witness.count
    else
      witness.count < witness.current &&
        witness.targets == List.range' (witness.current - witness.count) witness.count

end JPVerify.CountedReference
