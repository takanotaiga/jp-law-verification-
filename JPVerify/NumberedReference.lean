namespace JPVerify.NumberedReference

private def decimalDigit (c : Char) : Option Nat :=
  match "0123456789".toList.findIdx? (· == c) with
  | some n => some n
  | none => "０１２３４５６７８９".toList.findIdx? (· == c)

/-- Decode a positive decimal ordinal inside either width of matching parentheses.
    Legal observations keep their original typography. -/
def parenthesizedDecimal (text : String) : Option Nat := do
  let left :: rest := text.toList | none
  let right :: reflected := rest.reverse | none
  if !((left == '(' && right == ')') || (left == '（' && right == '）')) then none
  else
    let first :: following := reflected.reverse | none
    let initial ← decimalDigit first
    if initial == 0 then none
    else following.foldlM (fun acc c => (decimalDigit c).map (fun digit => acc * 10 + digit)) initial

end JPVerify.NumberedReference
