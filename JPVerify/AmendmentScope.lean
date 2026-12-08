namespace JPVerify.AmendmentScope

/-- The candidate footprint takes the union of reviewed explicit articles and numeric ranges. -/
def reaches (article : Nat) (mentions : List Nat) (ranges : List (Nat × Nat)) : Bool :=
  mentions.contains article || ranges.any (fun bounds => bounds.1 ≤ article && article ≤ bounds.2)

def separate (protectedArticles mentions : List Nat) (ranges : List (Nat × Nat)) : Bool :=
  protectedArticles.all (fun article => !(reaches article mentions ranges))

end JPVerify.AmendmentScope
