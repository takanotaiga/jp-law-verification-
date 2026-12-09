namespace JPVerify.CountedSupplementArticlePublications

structure Witness where
  current : Nat
  count : Nat
  visible : List Nat
  original : List Nat
  grade : Nat

def verifies (w : Witness) : Bool :=
  let displayed := w.visible.drop (w.visible.length - w.count)
  let earlier := (List.range (w.current - 1)).map Nat.succ
  let expected := earlier.drop (earlier.length - w.count)
  let grade := if w.visible.length < w.count then 0 else if displayed == w.original then 1 else 2
  (expected == w.original) && (grade == w.grade)

theorem cert_d69d73b93db0c0a898d5d8293538365392a028f71cf8b15085c3b32ef203dc83 :
  ([⟨5, 3, [1], [2, 3, 4], 0⟩, ⟨5, 3, [1, 2, 3, 4], [2, 3, 4], 1⟩, ⟨5, 3, [1, 4], [2, 3, 4], 0⟩, ⟨5, 3, [1], [2, 3, 4], 0⟩, ⟨5, 3, [1, 2], [2, 3, 4], 0⟩, ⟨5, 3, [1, 2, 3, 4], [2, 3, 4], 1⟩, ⟨5, 3, [1, 2, 4], [2, 3, 4], 2⟩, ⟨4, 2, [1], [2, 3], 0⟩, ⟨4, 2, [1, 2], [2, 3], 2⟩, ⟨5, 3, [1], [2, 3, 4], 0⟩, ⟨5, 3, [1, 2, 4], [2, 3, 4], 2⟩, ⟨5, 3, [1, 3], [2, 3, 4], 0⟩, ⟨5, 3, [1, 4], [2, 3, 4], 0⟩] : List Witness).all verifies = true := rfl
#print axioms cert_d69d73b93db0c0a898d5d8293538365392a028f71cf8b15085c3b32ef203dc83

end JPVerify.CountedSupplementArticlePublications
