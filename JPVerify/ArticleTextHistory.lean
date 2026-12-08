namespace JPVerify.ArticleTextHistory

abbrev ArticleNumber := List Nat

/-- Legislative article order compares the main number and then each suffix. -/
def atMost : ArticleNumber → ArticleNumber → Bool
  | [], _ => true
  | _ :: _, [] => false
  | a :: as, b :: bs => a < b || (a == b && atMost as bs)

structure Scope where
  explicit : List ArticleNumber
  ranges : List (ArticleNumber × ArticleNumber)

def Scope.clear (scope : Scope) (article : ArticleNumber) : Bool :=
  !(scope.explicit.contains article || scope.ranges.any (fun (lo, hi) => atMost lo article && atMost article hi))

inductive ArticleArea where
  | main
  | supplement

structure ActScope where
  main : Scope
  supplement : Scope

/-- Identically numbered main and supplementary articles are different targets. -/
def ActScope.clear (scope : ActScope) (target : ArticleArea × ArticleNumber) : Bool :=
  match target.1 with
  | .main => scope.main.clear target.2
  | .supplement => scope.supplement.clear target.2

inductive Edit where
  | substitute (left oldText newText right : String)
  | insert (text : String)

def Edit.execute (edit : Edit) (text : Option String) : Option (Option String) :=
  match edit with
  | .insert newText => if text.isNone then some (some newText) else none
  | .substitute left oldText newText right =>
    if text == some (left ++ oldText ++ right) then some (some (left ++ newText ++ right)) else none

structure Change where
  earliest : Nat
  latest : Nat
  edit : Edit

structure Review where
  publication : String
  residue : Scope
  change : Option Change

/-- The outer option rejects inconsistent history or an unresolved transition date.
    The inner option records a provision that has never been inserted. -/
def asOf (day : Nat) (initial : Option String) (reviews : List Review) : Option (Option String) :=
  reviews.foldlM (fun text review =>
    match review.change with
    | none => some text
    | some change =>
      if change.latest < change.earliest then none
      else if change.latest ≤ day then change.edit.execute text
      else if day < change.earliest then some text
      else none) initial

structure Recovered (expectedInventory : List String) (article : ArticleNumber)
    (reviews : List Review) (original : Option String) (commenced day comparison : Nat)
    (text : String) : Prop where
  completeInventory : reviews.map Review.publication = expectedInventory
  completeProjection : reviews.all (fun r => r.residue.clear article) = true
  afterCommencement : commenced ≤ day
  withinComparison : day ≤ comparison
  recovered : asOf day original reviews = some (some text)
  agreesWithComparison : asOf comparison original reviews = some (some text)

end JPVerify.ArticleTextHistory
