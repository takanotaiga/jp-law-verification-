namespace JPVerify.QuantumItemRanges

def matchesRange (first count : Nat) (enumerations : List (Nat × List Nat)) : List Nat :=
  (enumerations.filter fun paragraph =>
    (List.range' first count).all fun number => paragraph.2.count number == 1).map Prod.fst

theorem cert_91e39923ec2c47f31cbb59709dfa99e682a98994349f4c665f7f7d67e8e6f405 :
    matchesRange 2 6 [(1, [1, 2, 3, 4, 5, 6, 7, 8])]
    = [1] := by decide
#print axioms cert_91e39923ec2c47f31cbb59709dfa99e682a98994349f4c665f7f7d67e8e6f405

theorem cert_3118882d5e4e530e368ef53b400074dff5570c646475b460ab42340e51bf97a1 :
    matchesRange 2 6 [(1, [1, 2, 3, 4, 5, 6, 7, 8, 9])]
    = [1] := by decide
#print axioms cert_3118882d5e4e530e368ef53b400074dff5570c646475b460ab42340e51bf97a1

theorem cert_8a49f884d55996415e295bd9faec4bcb7ae00772e565d10c1576a8353d3d17e8 :
    matchesRange 2 6 [(1, [1, 2, 3, 4, 5, 6, 7, 8, 9])]
    = [1] := by decide
#print axioms cert_8a49f884d55996415e295bd9faec4bcb7ae00772e565d10c1576a8353d3d17e8

theorem cert_432a22ebe3a9dfb8b28a3b1dbc80bd2a782d67a14834cf46274fa965eb54a0a5 :
    matchesRange 2 6 [(1, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (2, [])]
    = [1] := by decide
#print axioms cert_432a22ebe3a9dfb8b28a3b1dbc80bd2a782d67a14834cf46274fa965eb54a0a5

theorem cert_f560e5719d9ae7fc62f82c9a67db60ce2223d566bb17ffbbbf233ea61ce0dcde :
    matchesRange 2 6 [(1, [1, 2, 3, 4]), (2, []), (3, []), (4, []), (5, []), (6, []), (7, []), (8, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31]), (9, [1, 2, 3]), (10, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21]), (11, [])]
    = [8, 10] := by decide
#print axioms cert_f560e5719d9ae7fc62f82c9a67db60ce2223d566bb17ffbbbf233ea61ce0dcde

end JPVerify.QuantumItemRanges
