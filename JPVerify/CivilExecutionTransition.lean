namespace JPVerify.CivilExecutionTransition

inductive Evidence where
  | established | excluded | unknown
  deriving DecidableEq

/-- Article 3's general transitional route for pre-commencement matters. A special
    rule or a penalty lies outside this route. Unknown predicates leave it open. -/
def earlierMatter (earlier penalty special : Evidence) : Evidence :=
  match earlier, penalty, special with
  | .excluded, _, _ | _, .established, _ | _, _, .established => .excluded
  | .established, .excluded, .excluded => .established
  | _, _, _ => .unknown

/-- The proviso preserves an already established former-law effect even when
    the amended provisions reach the matter. The existence of that effect is input. -/
def assessment (earlier penalty special formerEffect : Evidence) : Evidence × Evidence :=
  (earlierMatter earlier penalty special, formerEffect)

end JPVerify.CivilExecutionTransition
