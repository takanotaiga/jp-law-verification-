namespace JPVerify.NumberedTextReplay

structure Paragraph where
  article : Nat
  paragraph : Nat
  text : List Char
  deriving BEq

structure Substitution where
  oldText : List Char
  newText : List Char
  occurrences : Nat

def Substitution.scan (change : Substitution) (fuel : Nat) (input : List Char) :
    List Char × Nat :=
  match fuel, input with
  | 0, _ | _, [] => (input, 0)
  | fuel + 1, head :: tail =>
    if change.oldText.isPrefixOf input then
      let (rest, count) := change.scan fuel (input.drop change.oldText.length)
      (change.newText ++ rest, count + 1)
    else
      let (rest, count) := change.scan fuel tail
      (head :: rest, count)

def Substitution.apply (change : Substitution) (text : List Char) : Option (List Char) :=
  if change.oldText.isEmpty || change.occurrences == 0 then none
  else
    let (rewritten, count) := change.scan text.length text
    if count == change.occurrences then some rewritten else none

structure Amendment where
  effective : Nat
  fromArticle : Nat
  fromParagraph : Nat
  toArticle : Nat
  edits : List Substitution

def Amendment.apply (amendment : Amendment) (state : Paragraph) : Option Paragraph := do
  if (state.article, state.paragraph) != (amendment.fromArticle, amendment.fromParagraph) then
    none
  else
    let text ← amendment.edits.foldlM (fun text edit => edit.apply text) state.text
    pure { state with article := amendment.toArticle, text := text }

def replayThrough (day : Nat) (initial : Paragraph) (history : List Amendment) : Option Paragraph :=
  let result := history.foldlM (fun (state : Nat × Paragraph) amendment => do
    if amendment.effective < state.1 then none
    else
      let updated ← if amendment.effective ≤ day then amendment.apply state.2 else some state.2
      pure (amendment.effective, updated)) (0, initial)
  result.map Prod.snd

end JPVerify.NumberedTextReplay
