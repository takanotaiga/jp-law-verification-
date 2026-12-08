namespace JPVerify.CivilTransition

/-!
Model of Act No. 24 of 2021, Supplementary Provisions Article 2.
The inputs are assumed to describe dispositions or applications already
identified under former Civil Code Article 918(2), including the cross-
application cases listed in paragraph 1. Commencement remains a parameter.
-/

inductive Finality where
  | notFinalBeforeCommencement
  | finalOn (day : Nat)
  | unknown
  deriving DecidableEq, Repr

inductive Result where
  | deemedNewApplication
  | outsideClause
  | needsFinalityEvidence
  deriving DecidableEq, Repr

/-- Dates are ordered day ordinals. "Before" strictly excludes the boundary day. -/
def classify (commencement filed observation : Nat) (finality : Finality) : Result :=
  if filed < commencement ∧ commencement ≤ observation then
    match finality with
    | .notFinalBeforeCommencement => .deemedNewApplication
    | .finalOn day =>
      if day < commencement then .outsideClause else .deemedNewApplication
    | .unknown => .needsFinalityEvidence
  else .outsideClause

theorem finalityBoundary (commencement filed observation finalDay : Nat) :
    classify commencement filed observation (.finalOn finalDay) = .deemedNewApplication ↔
      filed < commencement ∧ commencement ≤ observation ∧ commencement ≤ finalDay := by
  by_cases window : filed < commencement ∧ commencement ≤ observation
  · by_cases prior : finalDay < commencement
    · simp [classify, window, prior, Nat.not_le_of_gt prior]
    · have boundary : commencement ≤ finalDay := Nat.le_of_not_gt prior
      simp [classify, window.1, window.2, prior, boundary]
  · constructor
    · intro h
      simp [classify, window] at h
    · intro h
      exact (window ⟨h.1, h.2.1⟩).elim

theorem missingEvidenceDoesNotAuthorize (commencement filed observation : Nat) :
    classify commencement filed observation .unknown ≠ .deemedNewApplication := by
  simp [classify]
  split <;> simp

inductive DispositionResult where
  | deemedNewDisposition
  | outsideClause
  deriving DecidableEq, Repr

/-- Paragraph 1 considers the date of the disposition itself. -/
def classifyDisposition (commencement issued observation : Nat) : DispositionResult :=
  if issued < commencement ∧ commencement ≤ observation then
    .deemedNewDisposition
  else
    .outsideClause

theorem dispositionBoundary (commencement issued observation : Nat) :
    classifyDisposition commencement issued observation = .deemedNewDisposition ↔
      issued < commencement ∧ commencement ≤ observation := by
  by_cases window : issued < commencement ∧ commencement ≤ observation
  · simp [classifyDisposition, window.1, window.2]
  · simp [classifyDisposition, window]

theorem priorDispositionAndFinalApplication (commencement event observation judgment : Nat)
    (before : event < commencement) (after : commencement ≤ observation)
    (priorFinality : judgment < commencement) :
    classifyDisposition commencement event observation = .deemedNewDisposition ∧
      classify commencement event observation (.finalOn judgment) = .outsideClause := by
  exact ⟨(dispositionBoundary commencement event observation).mpr ⟨before, after⟩,
    by simp [classify, before, after, priorFinality]⟩

end JPVerify.CivilTransition
