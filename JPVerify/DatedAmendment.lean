namespace JPVerify.DatedAmendment

abbrev Paragraph := List (List Char)
abbrev Article := List Paragraph

inductive Operation where
  | substitute (paragraph item : Nat) (left oldText newText right : String)
  | insertAfter (paragraph oldLast : Nat) (text : String)

structure DatedOperation where
  since : Nat
  operation : Operation

def updateAt {α : Type} (xs : List α) (position : Nat)
    (f : α → Option α) : Option (List α) :=
  match xs, position with
  | [], _ => none
  | x :: rest, 0 => (f x).map (· :: rest)
  | x :: rest, n + 1 => (updateAt rest n f).map (x :: ·)

def execute (state : Article) : Operation → Option Article
  | .substitute p item left oldText newText right =>
    if p == 0 then none
    else updateAt state (p - 1) (fun units => updateAt units item (fun content =>
      if content == left.toList ++ oldText.toList ++ right.toList then
        some (left.toList ++ newText.toList ++ right.toList)
      else none))
  | .insertAfter p oldLast text =>
    if state.length == oldLast && p ≤ oldLast then
      some (state.take p ++ [[text.toList]] ++ state.drop p)
    else none

def asOf (day : Nat) (original : Article) (operations : List DatedOperation) : Option Article :=
  operations.foldlM (fun state entry =>
    if entry.since ≤ day then execute state entry.operation else some state) original

def readUnit (result : Option Article) (paragraph item : Nat) : Option (List Char) := do
  if paragraph == 0 then none else
    let article ← result
    let provision ← article[paragraph - 1]?
    provision[item]?

def article (text : List (List String)) : Article := text.map (·.map String.toList)

/-- A specific numbered text recovered by applying reviewed amendments at the stated date. -/
structure RecoveredUnit (commencedBy day : Nat) (original : Article)
    (operations : List DatedOperation) (paragraph item : Nat) (expected : String) : Prop where
  afterCommencement : commencedBy ≤ day
  recovered : readUnit (asOf day original operations) paragraph item = some expected.toList

end JPVerify.DatedAmendment
