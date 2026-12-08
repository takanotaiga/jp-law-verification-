import JPVerify.Core
open JPVerify
set_option maxRecDepth 8000
set_option maxHeartbeats 3000000

def absentArticle (target : String) (index : List String) : Bool :=
  !index.contains target

theorem cert_1854cd7fdcde108fa8eacd87562e4c8415c106441876d12a106468496796695a : duplicateAddress ["/Law[1]/LawBody[1]/SupplProvision[358]", "4", "1", "2"] ["/Law[1]/LawBody[1]/SupplProvision[358]", "4", "1", "2"] "/Law[1]/LawBody[1]/SupplProvision[358]/Article[4]/Paragraph[1]/Item[10]" "/Law[1]/LawBody[1]/SupplProvision[358]/Article[4]/Paragraph[1]/Item[11]" := by decide
#print axioms cert_1854cd7fdcde108fa8eacd87562e4c8415c106441876d12a106468496796695a
theorem cert_2b4348fb24abac1bd911eb64deedfe65b0a8dfa752923a050095ae5f1ab32d99 : duplicateAddress ["/Law[1]/LawBody[1]/MainProvision[1]", "24", "36", ""] ["/Law[1]/LawBody[1]/MainProvision[1]", "24", "36", ""] "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[3]/Article[1]/Paragraph[36]" "/Law[1]/LawBody[1]/MainProvision[1]/Chapter[3]/Article[1]/Paragraph[37]" := by decide
#print axioms cert_2b4348fb24abac1bd911eb64deedfe65b0a8dfa752923a050095ae5f1ab32d99
theorem cert_e04f9741310991b8c99f6ac1457caae84587058c0d4a61fbfc2b6dbc21631108 : descending [3] [2] := by decide
#print axioms cert_e04f9741310991b8c99f6ac1457caae84587058c0d4a61fbfc2b6dbc21631108
