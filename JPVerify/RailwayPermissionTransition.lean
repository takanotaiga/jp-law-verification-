namespace JPVerify.RailwayPermissionTransition

structure Effects where
  deemedPermission : Option Bool
  deemedApplication : Option Bool
  deriving DecidableEq

private def atCommencement (atTransition fact : Option Bool) : Option Bool :=
  match atTransition, fact with
  | some false, _ | _, some false => some false
  | some true, some true => some true
  | _, _ => none

/-- Review inputs describe a licence held or an application pending under former
    Article 3(1) at the statutory boundary. Each verdict concerns one deeming rule. -/
def evaluate (transition licence application : Option Bool) : Effects :=
  ⟨atCommencement transition licence, atCommencement transition application⟩

theorem applicationAlone (transition : Option Bool) :
    (evaluate transition (some false) (some true)).deemedPermission = some false := by
  cases transition with
  | none => rfl
  | some value => cases value <;> rfl

end JPVerify.RailwayPermissionTransition
