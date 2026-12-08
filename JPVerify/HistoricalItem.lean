import JPVerify.HistoricalCitation

namespace JPVerify.HistoricalItem

open JPVerify.HistoricalCitation

structure ArticleWitness where
  path : String
  number : String
  deleted : Bool
  hidden : Bool
  quoted : Bool

structure ParagraphWitness where
  path : String
  articlePath : String
  number : String
  deleted : Bool
  hidden : Bool
  quoted : Bool

structure Context where
  articles : List ArticleWitness
  paragraphs : List ParagraphWitness

/-- The extracted article has exactly one direct paragraph, with active XML number 1. -/
abbrev VerifiedSingleFirstParagraph (context : Context) (article articlePath paragraphPath : String) : Prop :=
  context.articles = [⟨articlePath, article, false, false, false⟩] ∧
  context.paragraphs = [⟨paragraphPath, articlePath, "1", false, false, false⟩]

/-- A structural claim about an actual XML `Item`. -/
abbrev VerifiedDirectItem (candidates : List String) (article item : String) (target : Target)
    (context : Context) (articlePath paragraphPath itemPath : String)
    (items : List (String × String)) : Prop :=
  VerifiedTarget candidates [article, "1", item] target ∧
  VerifiedSingleFirstParagraph context article articlePath paragraphPath ∧
  items = [(itemPath, paragraphPath)]

structure NumberedRow where
  number : Nat
  path : String
  paragraphPath : String

/-- A separately typed claim about an extracted numbered table row. -/
abbrev VerifiedTableItem (candidates : List String) (revision article : String) (item : Nat)
    (context : Context) (articlePath paragraphPath rowPath : String)
    (rows : List NumberedRow) : Prop :=
  revision ∈ candidates ∧
  VerifiedSingleFirstParagraph context article articlePath paragraphPath ∧
  rows.map NumberedRow.number = List.range' 1 rows.length ∧
  ⟨item, rowPath, paragraphPath⟩ ∈ rows

end JPVerify.HistoricalItem
