namespace JPVerify.ArchivalCitation

/-- Glyph substitutions used for the scoped archival transcription audit. -/
def modernGlyph : Char → Char
  | '收' => '収'
  | '證' => '証'
  | '拂' => '払'
  | c => c

inductive FormOccurrences (current archival : String) : List String → Prop where
  | nil : FormOccurrences current archival []
  | cons {form : String} {more : List String}
      (inCurrent : ∃ before after : List Char, current.toList = before ++ form.toList ++ after)
      (inArchive : ∃ before after : List Char,
        archival.toList.map modernGlyph = before ++ form.toList ++ after)
      (rest : FormOccurrences current archival more) :
      FormOccurrences current archival (form :: more)

/-- A nonempty list of terms found in both encoded excerpts, using the declared glyph substitutions. -/
structure FormMatch (current archival : String) (forms : List String) : Prop where
  nonempty : forms ≠ []
  occurrences : FormOccurrences current archival forms

end JPVerify.ArchivalCitation
