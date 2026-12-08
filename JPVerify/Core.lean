namespace JPVerify

abbrev Address := List String

abbrev duplicateAddress (first second : Address) (firstPath secondPath : String) : Prop :=
  first = second ∧ firstPath ≠ secondPath

def absentAddress (target : Address) (index : List Address) : Prop :=
  target ∉ index

abbrev descending (first second : List Nat) : Prop :=
  compare first second = .gt

abbrev emptyInterval (lower upper : Int) : Prop := upper < lower

theorem emptyInterval_sound {lower upper : Int} (empty : emptyInterval lower upper) :
    ¬ ∃ value : Int, lower ≤ value ∧ value ≤ upper := by
  intro found
  obtain ⟨value, lowerBound, upperBound⟩ := found
  exact (Int.not_le_of_gt empty) (Int.le_trans lowerBound upperBound)

inductive Mode where
  | obligation | prohibition | permission | right | power
  deriving DecidableEq, Repr

structure World where
  atoms : List String
  values : List (String × Int)
  day : Int
  deriving Repr

inductive Condition where
  | truth
  | atom (name : String)
  | bound (name : String) (lower upper : Int)
  | negate (predicate : Condition)
  | both (left right : Condition)
  | either (left right : Condition)
  deriving Repr

def Condition.holds (world : World) : Condition → Bool
  | .truth => true
  | .atom name => world.atoms.contains name
  | .bound name lower upper =>
    match world.values.lookup name with
    | some value => lower ≤ value && value ≤ upper
    | none => false
  | .negate predicate => !(predicate.holds world)
  | .both left right => left.holds world && right.holds world
  | .either left right => left.holds world || right.holds world

structure Norm where
  id : String
  actor : String
  action : String
  mode : Mode
  starts : Int
  ends : Int
  scope : Condition
  exceptions : List Condition
  overrides : List String
  deriving Repr

def Norm.applies (norm : Norm) (world : World) : Bool :=
  norm.starts ≤ world.day && world.day < norm.ends && norm.scope.holds world &&
    !(norm.exceptions.any (Condition.holds world))

-- An explicit directed edge represents precedence. The model restricts edges to
-- the supplied priority order, highest first. A defeated rule cannot defeat another.
def effective (priority : List Norm) (world : World) : List Norm :=
  priority.foldl (fun accepted norm =>
    if norm.applies world && !(accepted.any fun higher => higher.overrides.contains norm.id)
    then accepted ++ [norm]
    else accepted) []

def Norm.opposes (left right : Norm) : Bool :=
  left.actor == right.actor && left.action == right.action &&
    ((left.mode == .obligation && right.mode == .prohibition) ||
     (right.mode == .obligation && left.mode == .prohibition))

def contradictoryAt (priority : List Norm) (world : World) : Bool :=
  let live := effective priority world
  live.any fun left => live.any (Norm.opposes left)

def unreachable (priority : List Norm) (worlds : List World) (id : String) : Bool :=
  !(worlds.any fun world => (effective priority world).any (fun norm => norm.id == id))

-- Compare the exact effective deontic effect at each supplied world. Permissions,
-- rights and powers remain distinct from affirmative and negative duties.
def effectsAt (priority : List Norm) (world : World) (actor action : String) (mode : Mode) : Bool :=
  (effective priority world).any fun norm =>
    norm.actor == actor && norm.action == action && norm.mode == mode

def redundant (priority : List Norm) (worlds : List World) (candidate : Norm) : Bool :=
  let remaining := priority.filter fun norm => norm.id != candidate.id
  worlds.all fun world =>
    let sameEffect := fun norm =>
      effectsAt priority world norm.actor norm.action norm.mode ==
      effectsAt remaining world norm.actor norm.action norm.mode
    priority.all sameEffect

def complies (worldActions : List (String × String)) (norm : Norm) : Prop :=
  match norm.mode with
  | .obligation => (norm.actor, norm.action) ∈ worldActions
  | .prohibition => (norm.actor, norm.action) ∉ worldActions
  | _ => True

theorem explicit_opposition_unsatisfiable (done : List (String × String)) (actor action : String) :
    ¬ ((actor, action) ∈ done ∧ (actor, action) ∉ done) :=
  fun h => h.2 h.1

theorem opposition_prevents_compliance {left right : Norm}
    (opposition : left.opposes right = true) (done : List (String × String)) :
    ¬ (complies done left ∧ complies done right) := by
  have matching : left.actor = right.actor ∧ left.action = right.action ∧
      ((left.mode = .obligation ∧ right.mode = .prohibition) ∨
       (right.mode = .obligation ∧ left.mode = .prohibition)) := by
    simpa [Norm.opposes, Bool.and_assoc] using opposition
  obtain ⟨actor, action, modes⟩ := matching
  intro both
  obtain ⟨leftComplies, rightComplies⟩ := both
  rcases modes with ⟨duty, ban⟩ | ⟨duty, ban⟩
  · simp only [complies, duty, actor, action] at leftComplies
    simp only [complies, ban] at rightComplies
    exact rightComplies leftComplies
  · simp only [complies, ban, actor, action] at leftComplies
    simp only [complies, duty] at rightComplies
    exact leftComplies rightComplies

theorem contradictoryAt_sound {priority : List Norm} {world : World}
    (conflict : contradictoryAt priority world = true) :
    ¬ ∃ done, ∀ norm ∈ effective priority world, complies done norm := by
  obtain ⟨left, leftEffective, opposingNorm⟩ := List.any_eq_true.mp conflict
  obtain ⟨right, rightEffective, opposition⟩ := List.any_eq_true.mp opposingNorm
  intro witness
  obtain ⟨done, obeys⟩ := witness
  exact opposition_prevents_compliance opposition done
    ⟨obeys left leftEffective, obeys right rightEffective⟩

end JPVerify
