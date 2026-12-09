namespace JPVerify.CountedSupplementParagraphPublications

structure Witness where
  current : Nat
  count : Nat
  visible : List Nat
  original : List Nat
  omitted : List Nat
  grade : Nat

def verifies (w : Witness) : Bool :=
  let displayed := w.visible.drop (w.visible.length - w.count)
  let earlier := (List.range (w.current - 1)).map Nat.succ
  let expected := earlier.drop (earlier.length - w.count)
  let omitted := expected.filter (fun n => !w.visible.contains n)
  let grade := if w.visible.length < w.count then 0 else if displayed == expected then 1 else 2
  (expected == w.original) && (omitted == w.omitted) && (grade == w.grade)

theorem cert_2dd5bb5e72a2836c45aa10aa55c3a45c840a351c086e116a4e54e5d5f25ea75f :
  ([⟨5, 3, [1, 2, 3], [2, 3, 4], [4], 2⟩, ⟨5, 3, [1, 4], [2, 3, 4], [2, 3], 0⟩, ⟨5, 3, [1], [2, 3, 4], [2, 3, 4], 0⟩, ⟨5, 3, [1, 2], [2, 3, 4], [3, 4], 0⟩, ⟨5, 3, [1, 4], [2, 3, 4], [2, 3], 0⟩, ⟨7, 3, [1, 2, 3, 4, 5], [4, 5, 6], [6], 2⟩, ⟨7, 3, [1, 6], [4, 5, 6], [4, 5], 0⟩] : List Witness).all verifies = true := rfl
#print axioms cert_2dd5bb5e72a2836c45aa10aa55c3a45c840a351c086e116a4e54e5d5f25ea75f

end JPVerify.CountedSupplementParagraphPublications
