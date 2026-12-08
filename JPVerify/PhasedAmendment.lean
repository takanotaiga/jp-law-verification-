import JPVerify.CommencementSchedule

namespace JPVerify.PhasedAmendment

structure Coordinate where
  article : Nat
  paragraph : Nat
  item : Nat
  deriving BEq

structure Dates where
  publication : Nat
  budget : Nat
  residual : Nat

def itemSpan (article paragraph first last : Nat) : List Coordinate :=
  (List.range (last + 1 - first)).map fun offset => ⟨article, paragraph, first + offset⟩

/-- Select the original commencement of an edit using its item and reviewed subject matter. -/
def commencement (dates : Dates) (express : List Coordinate) (target : Coordinate)
    (budgetSubject : Option Bool) : Option Nat :=
  match budgetSubject with
  | none => none
  | some true => if express.contains target then none else some dates.budget
  | some false => some (if express.contains target then dates.publication else dates.residual)

/-- Read only the operands quoted by the amendment. Surrounding historical text is separate. -/
def operandAt (day : Nat) (commenced : Option Nat) (oldText newText : String) : Option String :=
  commenced.map fun since => if since ≤ day then newText else oldText

def appliesToFiscalYear (firstFiscalYear accountingYear : Nat) : Bool :=
  firstFiscalYear ≤ accountingYear

def fiscalYearStart (year : Nat) : Nat := year * 10000 + 401

def conflictingNumbers (printed catalogue otherCatalogue : Nat) : Bool :=
  printed != catalogue && printed == otherCatalogue

end JPVerify.PhasedAmendment
