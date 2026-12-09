import JPVerify.ArticleTextHistory
import JPVerify.CommencementSchedule
namespace JPVerify.SharedLegacyCommencementCertificates

theorem cert_a58fe60786aa68afe0095c7d1483d81656a1324e4aa9d5a19d3b9e616dda76c3 :
  ArticleTextHistory.Scope.clear ⟨[[18], [18, 2], [19]], []⟩ [515] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150319 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_a58fe60786aa68afe0095c7d1483d81656a1324e4aa9d5a19d3b9e616dda76c3

theorem cert_c4d1195008c3fc62af5217ce264d66b1e0ff123165462a4ab93e463a3c6b8dec :
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150319 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl⟩
#print axioms cert_c4d1195008c3fc62af5217ce264d66b1e0ff123165462a4ab93e463a3c6b8dec

theorem cert_e2a9e25b2e92bdb753501f087a1838565f6f044161571ef0e8fd207f0e713e1e :
  ArticleTextHistory.Scope.clear ⟨[[11, 2, 4], [11, 10, 3], [92, 5]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150430 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150611 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_e2a9e25b2e92bdb753501f087a1838565f6f044161571ef0e8fd207f0e713e1e

theorem cert_05331179c3fba5abee7ff1abeb347365f0858e682ab7045a5a169fc8b8f2eff5 :
  ArticleTextHistory.Scope.clear ⟨[[11, 2, 4], [11, 10, 3], [92, 5]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150430 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150611 (some ⟨20150901, 20150901⟩) = .pending := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_05331179c3fba5abee7ff1abeb347365f0858e682ab7045a5a169fc8b8f2eff5

theorem cert_367c4f850af19bff328545b1918c5f480afcd16dc36d9f430198dfefed7a342b :
  ArticleTextHistory.Scope.clear ⟨[[4], [11, 2, 4], [11, 10, 3], [92, 3], [92, 5], [99, 6], [99, 6, 2], [103], [104], [105], [209, 5], [209, 6]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150430 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150611 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[11, 2, 4], [11, 10, 3], [92, 5]] [10] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150430 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150611 (some ⟨20150529, 20150529⟩) = .commenced := ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_367c4f850af19bff328545b1918c5f480afcd16dc36d9f430198dfefed7a342b

theorem cert_cd52227a2bb488a8cc50171e24e96ffe8d327c1b4dc6fd0e39d653db275c2a7b :
  ArticleTextHistory.Scope.clear ⟨[[30], [35, 4], [35, 5], [37, 2], [40, 2], [47], [58], [63, 2], [65, 3], [65, 4], [69], [72, 2, 2], [73], [73, 3], [73, 13], [74], [91], [100, 5], [102, 2], [103], [120], [213, 2], [286, 2], [384], [385], [386], [387], [388], [847], [847, 2], [847, 3], [849], [851], [853]], [([384], [388])]⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150430 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20150611 (some ⟨20150501, 20150501⟩) = .commenced := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_cd52227a2bb488a8cc50171e24e96ffe8d327c1b4dc6fd0e39d653db275c2a7b

theorem cert_cf4ff1cc393eb6b73a0a371de371c728d6c9649451ff8e66638de9d3c28e3b1c :
  ArticleTextHistory.Scope.clear ⟨[[54, 7]], []⟩ [54, 5] = true ∧
  CommencementSchedule.status 20141201 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20150208 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_cf4ff1cc393eb6b73a0a371de371c728d6c9649451ff8e66638de9d3c28e3b1c

theorem cert_c9208c57eed2859a98e2879e715fc2fe1122fac4da2dc4d5c352c8fd7f16b974 :
  ArticleTextHistory.Scope.clear ⟨[[9, 7, 5]], []⟩ [9, 8] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150324 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150901 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_c9208c57eed2859a98e2879e715fc2fe1122fac4da2dc4d5c352c8fd7f16b974

theorem cert_ef07846f35c1e401b5e286f2220fc3d3faaf538fc89313044ade8342863a8470 :
  ArticleTextHistory.Scope.clear ⟨[[9, 7, 5]], []⟩ [9, 8] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150324 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150901 (some ⟨20150901, 20150901⟩) = .commenced := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_ef07846f35c1e401b5e286f2220fc3d3faaf538fc89313044ade8342863a8470

theorem cert_8fcb707898d243ad80fe320ce4eb01879946ba4f7896173bf44abcca4380e5b0 :
  ArticleTextHistory.Scope.clear ⟨[[4], [9, 7, 5], [112, 3], [112, 4], [119], [120], [121], [209, 5], [209, 6]], []⟩ [9, 8] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150324 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[9, 7, 5]] [9, 8] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150324 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_8fcb707898d243ad80fe320ce4eb01879946ba4f7896173bf44abcca4380e5b0

theorem cert_21890846fa6ea63d0f0f3e81ca9cb4981347204fd9d0000039a66708d9cc8870 :
  ArticleTextHistory.Scope.clear ⟨[[35], [36, 3], [38, 2], [39], [51], [63, 4], [63, 5], [63, 6], [67], [69], [90], [102], [102, 2], [114, 6], [115], [361], [385], [386], [479], [847, 2], [847, 3], [849], [851], [853]], []⟩ [9, 8] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150324 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_21890846fa6ea63d0f0f3e81ca9cb4981347204fd9d0000039a66708d9cc8870

theorem cert_bef9c3d60fa676dbad85ee16b48b5e0818219b5ccdb17e7e3ddaa38ddc096731 :
  ArticleTextHistory.Scope.clear ⟨[[4], [29, 4], [197], [209, 5], [209, 6], [223, 3], [243], [244], [253], [254], [255]], []⟩ [139, 8] = true ∧
  CommencementSchedule.status 20141201 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20140930 (some ⟨20140530, 20141130⟩) = .unresolved ∧
  CommencementSchedule.status 20150107 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[197], [223, 3]] [139, 8] = false ∧
  CommencementSchedule.status 20141201 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20140930 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150107 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_bef9c3d60fa676dbad85ee16b48b5e0818219b5ccdb17e7e3ddaa38ddc096731

theorem cert_296768d6753b3a2465ddb57c4dae4963f1bf3299c8574321969867c69e4da049 :
  ArticleTextHistory.Scope.clear ⟨[[18], [75], [76], [77, 2], [77, 3], [79], [81, 2], [83], [84], [87], [88, 5], [88, 8], [88, 15], [88, 17], [88, 18], [88, 21], [88, 22], [96], [111], [114], [116], [119], [127], [139, 9], [139, 10], [141], [147], [148], [149, 3], [149, 3, 2], [149, 8], [149, 13], [149, 13, 2], [150], [154, 2], [154, 7], [164], [166], [177], [204], [249], [749], [753]], []⟩ [139, 8] = true ∧
  CommencementSchedule.status 20141201 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20140930 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20150107 (some ⟨20150501, 20150501⟩) = .pending ∧
  List.contains [[76], [88, 5], [88, 8], [88, 15], [88, 17], [88, 18], [88, 21], [88, 22], [149, 3, 2], [149, 13, 2]] [139, 8] = false ∧
  (CommencementSchedule.Interval.laterOf 20150501 ⟨20141201, 20141201⟩).first = 20150501 ∧
  CommencementSchedule.status 20141201 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20140930 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20150107 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_296768d6753b3a2465ddb57c4dae4963f1bf3299c8574321969867c69e4da049

theorem cert_71baea680032e48bd076180013de192bfa5c31ebec3787a930e9c4bbd92dd359 :
  ArticleTextHistory.Scope.clear ⟨[[89, 2]], []⟩ [53] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150413 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150906 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_71baea680032e48bd076180013de192bfa5c31ebec3787a930e9c4bbd92dd359

theorem cert_e3c12bbf5c914746b564217cc4bf454110b3eabd2a0efc645a942ba9020fe670 :
  ArticleTextHistory.Scope.clear ⟨[[89, 2]], []⟩ [53] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150413 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150906 (some ⟨20150901, 20150901⟩) = .commenced := ⟨rfl, rfl, rfl, rfl⟩
#print axioms cert_e3c12bbf5c914746b564217cc4bf454110b3eabd2a0efc645a942ba9020fe670

theorem cert_95d396f4a1bda408bfbd6e81f2e1f972f2d8bccceac2337ceb4724147db9d9d1 :
  ArticleTextHistory.Scope.clear ⟨[[4], [34, 3], [89], [89, 2], [90, 4, 2], [90, 4, 3], [95], [96], [97], [209, 5], [209, 6]], []⟩ [53] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150413 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[89, 2]] [53] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150413 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_95d396f4a1bda408bfbd6e81f2e1f972f2d8bccceac2337ceb4724147db9d9d1

theorem cert_995d2e59edbbb3be41c072cf10185611810add3a84575c2691e71d754e8c4b98 :
  ArticleTextHistory.Scope.clear ⟨[[2], [24], [28], [32], [35, 6], [35, 7], [36], [37, 2], [38, 3], [39], [39, 4], [48, 6], [48, 8], [55], [61, 2], [61, 3], [61, 4], [61, 7], [64], [65], [83], [84], [91], [102, 2], [103], [120], [213, 2], [286, 2], [361], [385], [386], [462], [464], [465], [847, 2], [847, 3], [847, 4], [848], [849], [850], [851], [852], [853]], []⟩ [53] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150413 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_995d2e59edbbb3be41c072cf10185611810add3a84575c2691e71d754e8c4b98

theorem cert_dd33207a57a81cf82ceb0333a5226fe611e52b5c28cbc3179aa5326e49610307 :
  ArticleTextHistory.Scope.clear ⟨[[13, 4], [52, 2, 5], [52, 45, 2]], []⟩ [2] = true ∧
  CommencementSchedule.status 20121001 (some ⟨20140311, 20140311⟩) = .pending ∧
  CommencementSchedule.status 20130120 (some ⟨20140311, 20140311⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_dd33207a57a81cf82ceb0333a5226fe611e52b5c28cbc3179aa5326e49610307

theorem cert_9740c290d73d6150df0f6ebab112ce7ccf400384160adbe34141e66c236912d9 :
  ArticleTextHistory.Scope.clear ⟨[[13, 4], [52, 2, 5], [52, 45, 2]], []⟩ [2] = true ∧
  CommencementSchedule.status 20121001 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20130120 (some ⟨20150901, 20150901⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_9740c290d73d6150df0f6ebab112ce7ccf400384160adbe34141e66c236912d9

theorem cert_e5192e49e4b4689a30abb4bc054a42ffd4d630aca395c0456e8420d3c2e5e35e :
  ArticleTextHistory.Scope.clear ⟨[[13, 4], [52, 2, 5], [52, 45, 2]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150419 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl⟩
#print axioms cert_e5192e49e4b4689a30abb4bc054a42ffd4d630aca395c0456e8420d3c2e5e35e

theorem cert_1094f47742569e85c3b47df0dfaa46354ea5c580220f2f88ebb0c83f412722ba :
  ArticleTextHistory.Scope.clear ⟨[[13, 4], [52, 2, 5], [52, 45, 2]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150419 (some ⟨20150901, 20150901⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_1094f47742569e85c3b47df0dfaa46354ea5c580220f2f88ebb0c83f412722ba

theorem cert_cf82e90bc32b7eb3a5be4906ea245f9b9c845716ccf28b4b8d349a007ddbc91c :
  ArticleTextHistory.Scope.clear ⟨[[4], [13, 4], [34, 3], [47], [52, 2, 5], [52, 45, 2], [52, 61], [63, 2, 2], [63, 2, 3], [68], [69], [70], [209, 5], [209, 6]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150419 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[13, 4], [52, 2, 5], [52, 45, 2]] [10] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150419 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_cf82e90bc32b7eb3a5be4906ea245f9b9c845716ccf28b4b8d349a007ddbc91c

theorem cert_9bb760d7148d781b4421b8b164810c04f6b18ce01371f26ae876e8ba032f6f89 :
  ArticleTextHistory.Scope.clear ⟨[[4, 2], [7], [7, 2], [44], [52, 18], [52, 19]], []⟩ [10] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150419 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_9bb760d7148d781b4421b8b164810c04f6b18ce01371f26ae876e8ba032f6f89

theorem cert_76761a0a3799563ea459a3db0bab8e573c954c054fb0cbc6938f791dde934da8 :
  ArticleTextHistory.Scope.clear ⟨[[300, 2]], []⟩ [97] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150329 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl⟩
#print axioms cert_76761a0a3799563ea459a3db0bab8e573c954c054fb0cbc6938f791dde934da8

theorem cert_cab7bcd7cd6fffc6e5381d0a424231cf2be0ce0c6d1b23d1b1a927a4375f62ae :
  ArticleTextHistory.Scope.clear ⟨[[300, 2]], []⟩ [97] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150329 (some ⟨20150901, 20150901⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_cab7bcd7cd6fffc6e5381d0a424231cf2be0ce0c6d1b23d1b1a927a4375f62ae

theorem cert_6d08be851f90bdcdecf455b3f006a313785019c3c5baeb25d98110ffba868167 :
  ArticleTextHistory.Scope.clear ⟨[[4], [209, 5], [209, 6], [240], [300, 2], [317, 2], [317, 3], [340], [341], [342]], []⟩ [97] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150329 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[300, 2]] [97] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150329 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_6d08be851f90bdcdecf455b3f006a313785019c3c5baeb25d98110ffba868167

theorem cert_1c3502368d17f4aca2c6617f154f010071e1068870ea09e02a5732dd05e9bce7 :
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150329 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl⟩
#print axioms cert_1c3502368d17f4aca2c6617f154f010071e1068870ea09e02a5732dd05e9bce7

theorem cert_54dfe20a687c77547db56a244226cc77d8f5e49a190aec60f590ee508ff1b341 :
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150329 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl⟩
#print axioms cert_54dfe20a687c77547db56a244226cc77d8f5e49a190aec60f590ee508ff1b341

theorem cert_cc3be6bd022ba06c93b5d9f54fcad88116ddff4ee73cc37886dd0b81e920704c :
  ArticleTextHistory.Scope.clear ⟨[[209]], []⟩ [126] = true ∧
  CommencementSchedule.status 20141201 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150311 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_cc3be6bd022ba06c93b5d9f54fcad88116ddff4ee73cc37886dd0b81e920704c

theorem cert_d8b37bc329e331974462a8236b4200a5c14bfcb2ff6bb955c98fc5c209b0febc :
  ArticleTextHistory.Scope.clear ⟨[[18], [21], [22], [25], [32], [34], [36], [38], [41], [42], [45], [46], [47], [50], [55], [56], [63], [65], [68], [77], [84], [90], [97], [114], [115], [116], [117], [119], [120], [127], [129], [138], [147], [151], [153], [154], [179, 2], [180], [181], [182], [182, 2], [182, 3], [182, 4], [182, 5], [182, 6], [183], [185], [202], [204], [205], [206, 2], [213], [213, 2], [213, 3], [219], [220], [235], [242], [249], [259], [260], [268], [316], [319], [385], [386], [463], [847], [847, 2], [847, 3], [847, 4], [849], [850], [851], [852], [853], [868], [870], [870, 2], [871], [872], [872, 2], [873], [875], [876]], [([182, 2], [182, 6])]⟩ [126] = true ∧
  CommencementSchedule.status 20141201 (some ⟨20150501, 20150501⟩) = .pending ∧
  CommencementSchedule.status 20150311 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_d8b37bc329e331974462a8236b4200a5c14bfcb2ff6bb955c98fc5c209b0febc

theorem cert_3ef7db9b503d63bacd6958bfb82cf82657d6fa0582daa471478d3506e2b2c745 :
  ArticleTextHistory.Scope.clear ⟨[[24, 2]], []⟩ [3] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150114 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl⟩
#print axioms cert_3ef7db9b503d63bacd6958bfb82cf82657d6fa0582daa471478d3506e2b2c745

theorem cert_5298845d0105980198946b684e8147e0ae45fb9a4590fbff0fbdc89e839e68c7 :
  ArticleTextHistory.Scope.clear ⟨[[24, 2]], []⟩ [3] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150114 (some ⟨20150901, 20150901⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_5298845d0105980198946b684e8147e0ae45fb9a4590fbff0fbdc89e839e68c7

theorem cert_82a3811f42af77ec723dd926fe582e56d43e29fe44c97533e00bf27c9d4a9b66 :
  ArticleTextHistory.Scope.clear ⟨[[4], [24, 2], [63], [94], [95], [102], [103], [104], [209, 5], [209, 6]], []⟩ [3] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150114 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[24, 2]] [3] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150114 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_82a3811f42af77ec723dd926fe582e56d43e29fe44c97533e00bf27c9d4a9b66

theorem cert_212f35914eb48ebd4a4a7134e88e15e5f71a7450d740b06d581341213d089371 :
  ArticleTextHistory.Scope.clear ⟨[[4], [5], [16], [50, 2]], []⟩ [3] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150114 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_212f35914eb48ebd4a4a7134e88e15e5f71a7450d740b06d581341213d089371

theorem cert_44cafaa0366ab0341fd94784a5f65336fdf086c374965690f258f30652a5fa09 :
  ArticleTextHistory.Scope.clear ⟨[[29]], []⟩ [21] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140311, 20140311⟩) = .commenced ∧
  CommencementSchedule.status 20150328 (some ⟨20140311, 20140311⟩) = .commenced := ⟨rfl, rfl, rfl⟩
#print axioms cert_44cafaa0366ab0341fd94784a5f65336fdf086c374965690f258f30652a5fa09

theorem cert_46cb8ea55bcf71faced146b889b22a91b81775c4fa49ab7409d8dc939ee17038 :
  ArticleTextHistory.Scope.clear ⟨[[29]], []⟩ [21] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150901, 20150901⟩) = .pending ∧
  CommencementSchedule.status 20150328 (some ⟨20150901, 20150901⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_46cb8ea55bcf71faced146b889b22a91b81775c4fa49ab7409d8dc939ee17038

theorem cert_50bc392028a332d1d24590fb0d257fd6c3e0c31e550cc7d1702a2ce1dedddc67 :
  ArticleTextHistory.Scope.clear ⟨[[4], [6], [29], [73], [78], [79], [80], [209, 5], [209, 6]], []⟩ [21] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20140530, 20141130⟩) = .commenced ∧
  CommencementSchedule.status 20150328 (some ⟨20140530, 20141130⟩) = .commenced ∧
  List.contains [[6], [29]] [21] = false ∧
  CommencementSchedule.status 20150501 (some ⟨20150529, 20150529⟩) = .pending ∧
  CommencementSchedule.status 20150328 (some ⟨20150529, 20150529⟩) = .pending := ⟨rfl, rfl, rfl, rfl, rfl, rfl⟩
#print axioms cert_50bc392028a332d1d24590fb0d257fd6c3e0c31e550cc7d1702a2ce1dedddc67

theorem cert_ceae18cb0d788e619e9b7300bbda827c0d0e722df4ae31ab69a90a24ba7267d0 :
  ArticleTextHistory.Scope.clear ⟨[[17], [18], [19], [20]], []⟩ [21] = true ∧
  CommencementSchedule.status 20150501 (some ⟨20150501, 20150501⟩) = .commenced ∧
  CommencementSchedule.status 20150328 (some ⟨20150501, 20150501⟩) = .pending := ⟨rfl, rfl, rfl⟩
#print axioms cert_ceae18cb0d788e619e9b7300bbda827c0d0e722df4ae31ab69a90a24ba7267d0

end JPVerify.SharedLegacyCommencementCertificates
