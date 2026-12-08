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

/-- Each chain lists its expressly cited route to former Civil Code Article 918(2). -/
def formerBasisRoutes : List (List (Nat × Nat)) :=
  [[(918, 2)], [(926, 2), (918, 2)], [(936, 3), (926, 2), (918, 2)],
   [(940, 2), (918, 2)]]

inductive BasisEvidence where
  | identified (chain : List (Nat × Nat))
  | unknown
  deriving DecidableEq, Repr

inductive BasisResult (α : Type) where
  | checked (result : α)
  | outsideListedBasis
  | needsBasisEvidence
  deriving DecidableEq, Repr

/-- The caller supplies a complete identified chain or records that it is unknown. -/
def withBasis (evidence : BasisEvidence) (result : α) : BasisResult α :=
  match evidence with
  | .unknown => .needsBasisEvidence
  | .identified chain =>
    if formerBasisRoutes.contains chain then .checked result else .outsideListedBasis

theorem checkedBasis (chain : List (Nat × Nat)) (result : α) :
    withBasis (.identified chain) result = .checked result ↔ formerBasisRoutes.contains chain = true := by
  change (if formerBasisRoutes.contains chain then
    BasisResult.checked result else BasisResult.outsideListedBasis) = .checked result ↔ _
  split
  · rename_i listed
    exact ⟨fun _ => listed, fun _ => rfl⟩
  · rename_i unlisted
    exact ⟨fun impossible => BasisResult.noConfusion impossible, fun listed => (unlisted listed).elim⟩

theorem absentBasis (result : α) :
    withBasis .unknown result = .needsBasisEvidence := rfl

end JPVerify.CivilTransition
