import JPVerify.CommencementSchedule
import JPVerify.ArticleTextHistory
open JPVerify.CommencementSchedule
namespace JPVerify.LocalGovernmentCommencementCertificates
set_option maxRecDepth 8192
private def case0General : Interval := ⟨733910, 733910⟩
private def case0Exceptions : List Exception := []
private def case1General : Interval := ⟨733863, 733863⟩
private def case1Exceptions : List Exception := []
private def case2General : Interval := ⟨734693, 734693⟩
private def case2Exceptions : List Exception := [⟨[42], ⟨734515, 734515⟩⟩]
private def case3General : Interval := ⟨735689, 735689⟩
private def case3Exceptions : List Exception := []
private def case4General : Interval := ⟨735964, 735964⟩
private def case4Exceptions : List Exception := []
private def case5General : Interval := ⟨736055, 736055⟩
private def case5Exceptions : List Exception := []
private def case6General : Interval := ⟨735599, 735599⟩
private def case6Exceptions : List Exception := [⟨[4], ⟨736785, 736785⟩⟩]
private def case7General : Interval := ⟨736055, 736055⟩
private def case7Exceptions : List Exception := []
private def case8General : Interval := ⟨736785, 736785⟩
private def case8Exceptions : List Exception := []
private def case9General : Interval := ⟨736420, 736420⟩
private def case9Exceptions : List Exception := [⟨[36], ⟨736055, 736055⟩⟩]
private def annexReviews : List JPVerify.ArticleTextHistory.Review := [
  ⟨"DA00560", ⟨[], []⟩, some ⟨734515, 734515, .insert "附則第二十七条第一項の規定により市町村が処理することとされている事務"⟩⟩,
  ⟨"DA00566", ⟨[], []⟩, some ⟨734693, 734693, .substitute "" "附則第二十七条第一項" "附則第十七条第一項、同条第二項及び附則第十八条第二項において準用する出入国管理及び難民認定法第十九条の七第二項、附則第十八条第一項、第二十七条第一項及び第五項、第二十八条第三項及び第四項、第二十九条第一項及び第三項並びに第三十条第一項、同条第二項及び附則第三十一条第二項において準用する日本国との平和条約に基づき日本の国籍を離脱した者等の出入国管理に関する特例法第十条第三項並びに附則第三十一条第一項及び第三十三条" "の規定により市町村が処理することとされている事務"⟩⟩
]

theorem cert_36ddbabedc8acc09e09bf4177291820e8dfed722280570b8501bd007e636b041 :
  select case0General case0Exceptions 5 = some ⟨733910, 733910⟩ := rfl
#print axioms cert_36ddbabedc8acc09e09bf4177291820e8dfed722280570b8501bd007e636b041

theorem cert_66101da6e237c5bd1dca54b1925f35d6b1edade15d7afdbcf0d9f37794ed6385 :
  status 733863 (select case0General case0Exceptions 5) = .pending := rfl
#print axioms cert_66101da6e237c5bd1dca54b1925f35d6b1edade15d7afdbcf0d9f37794ed6385

theorem cert_d1df8b3dfe9bafffe9040c996c9102cccff213bc72f7f0d61e93de41225ae3e2 :
  status 733909 (select case0General case0Exceptions 5) = .pending := rfl
#print axioms cert_d1df8b3dfe9bafffe9040c996c9102cccff213bc72f7f0d61e93de41225ae3e2

theorem cert_136eeb581bd3f59fa445ad3bd3c1cfe104b762d0bc4489ec3f3c4766a44aabb7 :
  status 733910 (select case0General case0Exceptions 5) = .commenced := rfl
#print axioms cert_136eeb581bd3f59fa445ad3bd3c1cfe104b762d0bc4489ec3f3c4766a44aabb7

theorem cert_c8d7e95baa808cacb09438012a8ff06d01eaa4e86b349b8529f7e4644fc916f3 :
  status 733911 (select case0General case0Exceptions 5) = .commenced := rfl
#print axioms cert_c8d7e95baa808cacb09438012a8ff06d01eaa4e86b349b8529f7e4644fc916f3

theorem cert_0e0192e41ab6dbd124352b43eb6ab157495d2d8b6f05752778948f06804e514c :
  status 735689 (select case0General case0Exceptions 5) = .commenced := rfl
#print axioms cert_0e0192e41ab6dbd124352b43eb6ab157495d2d8b6f05752778948f06804e514c

theorem cert_8bff00a79e3151eceafa304aa0ea8a910a2942e0334cf1518625ca8bb9edef14 :
  status 736055 (select case0General case0Exceptions 5) = .commenced := rfl
#print axioms cert_8bff00a79e3151eceafa304aa0ea8a910a2942e0334cf1518625ca8bb9edef14

theorem cert_226de62219b50900402f5925e69aebea3bf3cdaf3f91a573fc4ab080b94a39c4 :
  select case1General case1Exceptions 10 = some ⟨733863, 733863⟩ := rfl
#print axioms cert_226de62219b50900402f5925e69aebea3bf3cdaf3f91a573fc4ab080b94a39c4

theorem cert_9cbaed0809c4391da600aa789d161150b47cadde5023f785ed1ca5479c5317b1 :
  status 733862 (select case1General case1Exceptions 10) = .pending := rfl
#print axioms cert_9cbaed0809c4391da600aa789d161150b47cadde5023f785ed1ca5479c5317b1

theorem cert_f4ff4ecf101f17a551b0b73f2f8883ca7ee349a9a4897fa5f4eb4574c0f2b4a3 :
  status 733863 (select case1General case1Exceptions 10) = .commenced := rfl
#print axioms cert_f4ff4ecf101f17a551b0b73f2f8883ca7ee349a9a4897fa5f4eb4574c0f2b4a3

theorem cert_2e1b923c981fa8853ae5887f95681e5f51bf304e3c901f3499640f471b7ba7df :
  status 733864 (select case1General case1Exceptions 10) = .commenced := rfl
#print axioms cert_2e1b923c981fa8853ae5887f95681e5f51bf304e3c901f3499640f471b7ba7df

theorem cert_b2d78bb55d16a58669104b9a4d75cfc50495e0384c29993a9abe14438d741022 :
  status 735689 (select case1General case1Exceptions 10) = .commenced := rfl
#print axioms cert_b2d78bb55d16a58669104b9a4d75cfc50495e0384c29993a9abe14438d741022

theorem cert_121954957f6795d2d02bb4abd4a12b5737fed49c2616ad304db9a9131df601e1 :
  status 736055 (select case1General case1Exceptions 10) = .commenced := rfl
#print axioms cert_121954957f6795d2d02bb4abd4a12b5737fed49c2616ad304db9a9131df601e1

theorem cert_ad3aa79d4b4cc35ce7e8bf3b3414a5fa8ff8b37cafdd399681ea5d8d2e961b37 :
  select case2General case2Exceptions 42 = some ⟨734515, 734515⟩ := rfl
#print axioms cert_ad3aa79d4b4cc35ce7e8bf3b3414a5fa8ff8b37cafdd399681ea5d8d2e961b37

theorem cert_57ba0acea17e02a28fad720bad79207b41eb4f000bdf5b28fa7602a2353c3f50 :
  status 733863 (select case2General case2Exceptions 42) = .pending := rfl
#print axioms cert_57ba0acea17e02a28fad720bad79207b41eb4f000bdf5b28fa7602a2353c3f50

theorem cert_598ee0b368f80dc97d16f43679d626058268de8628aabf098486640eca76dd5d :
  status 734514 (select case2General case2Exceptions 42) = .pending := rfl
#print axioms cert_598ee0b368f80dc97d16f43679d626058268de8628aabf098486640eca76dd5d

theorem cert_057c356c182a647bba5508609cc5e99ba57fcf5bc401c187af279ce4f84dfc2c :
  status 734515 (select case2General case2Exceptions 42) = .commenced := rfl
#print axioms cert_057c356c182a647bba5508609cc5e99ba57fcf5bc401c187af279ce4f84dfc2c

theorem cert_cae8446f5faccf732477cc712a6e1e1d42a45e02b1d0588604dffec8815c3f7a :
  status 734516 (select case2General case2Exceptions 42) = .commenced := rfl
#print axioms cert_cae8446f5faccf732477cc712a6e1e1d42a45e02b1d0588604dffec8815c3f7a

theorem cert_610db9e6b201f379f77d6c336225c96306cda81e56638b9ca5d92ed7026240f4 :
  status 735689 (select case2General case2Exceptions 42) = .commenced := rfl
#print axioms cert_610db9e6b201f379f77d6c336225c96306cda81e56638b9ca5d92ed7026240f4

theorem cert_0548adb185d28ec8006ce5285a014a1569301454ff83a52389490a778baa01be :
  status 736055 (select case2General case2Exceptions 42) = .commenced := rfl
#print axioms cert_0548adb185d28ec8006ce5285a014a1569301454ff83a52389490a778baa01be

theorem cert_ccfcf8a353663d7aaef8c4c96aa1144c24c269b0cb38dfde9070ce6eabc41467 :
  status 734515 (select case2General case2Exceptions 42) ≠ status 734515 (some case2General) := by decide
#print axioms cert_ccfcf8a353663d7aaef8c4c96aa1144c24c269b0cb38dfde9070ce6eabc41467

theorem cert_61e5dd9160a25bdd7e0190d2ebcd955e2f2c60e5d6a1d02b6676da5ea4d2c914 :
  select case2General case2Exceptions 43 = some ⟨734693, 734693⟩ := rfl
#print axioms cert_61e5dd9160a25bdd7e0190d2ebcd955e2f2c60e5d6a1d02b6676da5ea4d2c914

theorem cert_1cd7fe42c8f2b2c43a7b2d6fd6a1ad2e56d94af9c3f31d8bbbe072608adda880 :
  status 733863 (select case2General case2Exceptions 43) = .pending := rfl
#print axioms cert_1cd7fe42c8f2b2c43a7b2d6fd6a1ad2e56d94af9c3f31d8bbbe072608adda880

theorem cert_9517083e03544e42e10b5a1b214a2c6c6f50b85aa7f90a37969f2bee768b2758 :
  status 734692 (select case2General case2Exceptions 43) = .pending := rfl
#print axioms cert_9517083e03544e42e10b5a1b214a2c6c6f50b85aa7f90a37969f2bee768b2758

theorem cert_fc35487e3764e9115ffc9d052202739d45871ae44ccacbbf42f2702e1ca1f3dd :
  status 734693 (select case2General case2Exceptions 43) = .commenced := rfl
#print axioms cert_fc35487e3764e9115ffc9d052202739d45871ae44ccacbbf42f2702e1ca1f3dd

theorem cert_77c5b14f6f053551f965a532ae5b103f4cde74caf67f884f0d7bb9c7e041afa1 :
  status 734694 (select case2General case2Exceptions 43) = .commenced := rfl
#print axioms cert_77c5b14f6f053551f965a532ae5b103f4cde74caf67f884f0d7bb9c7e041afa1

theorem cert_f6158abc13df2933bd44cb4b506a240db0c3a1052fd4a95a82015c6d9f432973 :
  status 735689 (select case2General case2Exceptions 43) = .commenced := rfl
#print axioms cert_f6158abc13df2933bd44cb4b506a240db0c3a1052fd4a95a82015c6d9f432973

theorem cert_4a3a5fd2fc1be30e2393b381cdd1b46013a3f040d23544b6e763211360c2a8e1 :
  status 736055 (select case2General case2Exceptions 43) = .commenced := rfl
#print axioms cert_4a3a5fd2fc1be30e2393b381cdd1b46013a3f040d23544b6e763211360c2a8e1

theorem cert_c249e882d35f447b8a785919f0aa47416ee9c644de9bec57add0045a0fff0fff :
  select case3General case3Exceptions 3 = some ⟨735689, 735689⟩ := rfl
#print axioms cert_c249e882d35f447b8a785919f0aa47416ee9c644de9bec57add0045a0fff0fff

theorem cert_662a2cacd38a42283c83e1d501ccb54204eee9f34968298c16df080dcb9b34f4 :
  status 733863 (select case3General case3Exceptions 3) = .pending := rfl
#print axioms cert_662a2cacd38a42283c83e1d501ccb54204eee9f34968298c16df080dcb9b34f4

theorem cert_9401482dae5f4c2f8966713a6cb5b4afd50a1d51bfd28354f250af0f659dcc18 :
  status 735688 (select case3General case3Exceptions 3) = .pending := rfl
#print axioms cert_9401482dae5f4c2f8966713a6cb5b4afd50a1d51bfd28354f250af0f659dcc18

theorem cert_f5eeb576fe988aaaa502cd54f90cc09900acede9af4c7cd6223b192d5b4673dd :
  status 735689 (select case3General case3Exceptions 3) = .commenced := rfl
#print axioms cert_f5eeb576fe988aaaa502cd54f90cc09900acede9af4c7cd6223b192d5b4673dd

theorem cert_d3aeb4a44328d66a6c45e04c9ce9dfc18b6c69229ee53803c1f5dffbba8f5ae6 :
  status 735690 (select case3General case3Exceptions 3) = .commenced := rfl
#print axioms cert_d3aeb4a44328d66a6c45e04c9ce9dfc18b6c69229ee53803c1f5dffbba8f5ae6

theorem cert_4527f4d4569c0cf7f6e83b56da648e40c125d83dceb8f73a1c3a7a91df5935cb :
  status 736055 (select case3General case3Exceptions 3) = .commenced := rfl
#print axioms cert_4527f4d4569c0cf7f6e83b56da648e40c125d83dceb8f73a1c3a7a91df5935cb

theorem cert_5e8fc4a653cc93d4a6a6e01abc10f3301c13ceb18adb1703a6e1c651433cfda3 :
  select case4General case4Exceptions 6 = some ⟨735964, 735964⟩ := rfl
#print axioms cert_5e8fc4a653cc93d4a6a6e01abc10f3301c13ceb18adb1703a6e1c651433cfda3

theorem cert_efa24585c0a247574d377f6ac0708a719867c722a2f10ffa712ae59eab5a0eba :
  status 733863 (select case4General case4Exceptions 6) = .pending := rfl
#print axioms cert_efa24585c0a247574d377f6ac0708a719867c722a2f10ffa712ae59eab5a0eba

theorem cert_85b148b1c9db46bc6b34f6fb28e77f280e64e771f070be8ac5ff5d456ca8a04b :
  status 735689 (select case4General case4Exceptions 6) = .pending := rfl
#print axioms cert_85b148b1c9db46bc6b34f6fb28e77f280e64e771f070be8ac5ff5d456ca8a04b

theorem cert_70551abe378d08be6eda5a6c4a9563f74c1713bfa01c1c9fde67473a3ee5ffbb :
  status 735963 (select case4General case4Exceptions 6) = .pending := rfl
#print axioms cert_70551abe378d08be6eda5a6c4a9563f74c1713bfa01c1c9fde67473a3ee5ffbb

theorem cert_775570c24dafb48b46cf61de27eb0e8c15f2aeb23fd941f80a18aba73255cb08 :
  status 735964 (select case4General case4Exceptions 6) = .commenced := rfl
#print axioms cert_775570c24dafb48b46cf61de27eb0e8c15f2aeb23fd941f80a18aba73255cb08

theorem cert_4e94b4d8e68313bb098afdc4828c663507ad3ccef876dafd0d86126a2b3f29ad :
  status 735965 (select case4General case4Exceptions 6) = .commenced := rfl
#print axioms cert_4e94b4d8e68313bb098afdc4828c663507ad3ccef876dafd0d86126a2b3f29ad

theorem cert_1ad5dbfc07f417b0deb1074ccd81ce31b8aadbd1eb7263a026ace16332b2b379 :
  status 736055 (select case4General case4Exceptions 6) = .commenced := rfl
#print axioms cert_1ad5dbfc07f417b0deb1074ccd81ce31b8aadbd1eb7263a026ace16332b2b379

theorem cert_85329486e926cd5b5615f980a1ab9f5a45a2b671ce72c6fa1d6ff89131984440 :
  select case5General case5Exceptions 7 = some ⟨736055, 736055⟩ := rfl
#print axioms cert_85329486e926cd5b5615f980a1ab9f5a45a2b671ce72c6fa1d6ff89131984440

theorem cert_7aeae9820ef551f9bff6cbe63dad8498e1d7fa0baca2f44a0c44736a11e69556 :
  status 733863 (select case5General case5Exceptions 7) = .pending := rfl
#print axioms cert_7aeae9820ef551f9bff6cbe63dad8498e1d7fa0baca2f44a0c44736a11e69556

theorem cert_7add967031cc99a20b14169acf9bad7bfb6e8f2e22275689d0d4901b7c19b885 :
  status 735689 (select case5General case5Exceptions 7) = .pending := rfl
#print axioms cert_7add967031cc99a20b14169acf9bad7bfb6e8f2e22275689d0d4901b7c19b885

theorem cert_cbe4bd6acd7adcf75401dc824d871099fc1432a9168d9f405045b621f54b7d23 :
  status 736054 (select case5General case5Exceptions 7) = .pending := rfl
#print axioms cert_cbe4bd6acd7adcf75401dc824d871099fc1432a9168d9f405045b621f54b7d23

theorem cert_257502f04ca5a7caf5582318438beea282e7071163f90c51e1d1e6a7f58a7552 :
  status 736055 (select case5General case5Exceptions 7) = .commenced := rfl
#print axioms cert_257502f04ca5a7caf5582318438beea282e7071163f90c51e1d1e6a7f58a7552

theorem cert_754b573374976e43139217b4d944fd6bcbafc9c16cf7326848b50dd3482ac1ab :
  status 736056 (select case5General case5Exceptions 7) = .commenced := rfl
#print axioms cert_754b573374976e43139217b4d944fd6bcbafc9c16cf7326848b50dd3482ac1ab

theorem cert_afb40f562701fdaec5a66f48f12ae6f188420f6d22f5fb927c4127b2f7e84f32 :
  select case6General case6Exceptions 4 = some ⟨736785, 736785⟩ := rfl
#print axioms cert_afb40f562701fdaec5a66f48f12ae6f188420f6d22f5fb927c4127b2f7e84f32

theorem cert_5ec7c18aebaed77650b2459dd7d1d72c95a0d4f38596201c9fdef43d3d967382 :
  status 733863 (select case6General case6Exceptions 4) = .pending := rfl
#print axioms cert_5ec7c18aebaed77650b2459dd7d1d72c95a0d4f38596201c9fdef43d3d967382

theorem cert_dfdde30503d24aa32bc2b4ac086331e8f1a56a32401b53e1efdd9b62cff4a285 :
  status 735689 (select case6General case6Exceptions 4) = .pending := rfl
#print axioms cert_dfdde30503d24aa32bc2b4ac086331e8f1a56a32401b53e1efdd9b62cff4a285

theorem cert_a18d13da28c2ec04131da0323bed2af982223a841c3720d6748887357e48f21d :
  status 736055 (select case6General case6Exceptions 4) = .pending := rfl
#print axioms cert_a18d13da28c2ec04131da0323bed2af982223a841c3720d6748887357e48f21d

theorem cert_ec232f646c5786142ed653d4626dd77499d4eb768cb02032a4c9d910a8afbeff :
  status 736784 (select case6General case6Exceptions 4) = .pending := rfl
#print axioms cert_ec232f646c5786142ed653d4626dd77499d4eb768cb02032a4c9d910a8afbeff

theorem cert_9cf9c1bc88650c409232b77789404245ec07bc4edfc957ea5e4283e82353a96a :
  status 736785 (select case6General case6Exceptions 4) = .commenced := rfl
#print axioms cert_9cf9c1bc88650c409232b77789404245ec07bc4edfc957ea5e4283e82353a96a

theorem cert_f1fc62337328ed6602977c42040299e2f9cc7de195c4ade0a8d90eb6b8e3c01c :
  status 736786 (select case6General case6Exceptions 4) = .commenced := rfl
#print axioms cert_f1fc62337328ed6602977c42040299e2f9cc7de195c4ade0a8d90eb6b8e3c01c

theorem cert_e78d08c1ae7eff7e73c3f06bc325e08fa516b8f0a269697f6bdff9d5b1f7f10c :
  status 735599 (select case6General case6Exceptions 4) ≠ status 735599 (some case6General) := by decide
#print axioms cert_e78d08c1ae7eff7e73c3f06bc325e08fa516b8f0a269697f6bdff9d5b1f7f10c

theorem cert_54c7874d6bb4af2320e7b05a6a9eda08ae26b6b3da016543f64f4daedf4033ed :
  select case7General case7Exceptions 6 = some ⟨736055, 736055⟩ := rfl
#print axioms cert_54c7874d6bb4af2320e7b05a6a9eda08ae26b6b3da016543f64f4daedf4033ed

theorem cert_2890661e7f6734815ddd78328ec7b434a182f35008043fd634c11db507da4c72 :
  status 733863 (select case7General case7Exceptions 6) = .pending := rfl
#print axioms cert_2890661e7f6734815ddd78328ec7b434a182f35008043fd634c11db507da4c72

theorem cert_8824df736cf0cbd02a0ee49b39103b16de4aa80df25c8a005c7440c985c8cfdf :
  status 735689 (select case7General case7Exceptions 6) = .pending := rfl
#print axioms cert_8824df736cf0cbd02a0ee49b39103b16de4aa80df25c8a005c7440c985c8cfdf

theorem cert_4bd5983d0c145e9edd30d9ac364fbf1aa061f0db7c6e3bd0ddc170a59e994cce :
  status 736054 (select case7General case7Exceptions 6) = .pending := rfl
#print axioms cert_4bd5983d0c145e9edd30d9ac364fbf1aa061f0db7c6e3bd0ddc170a59e994cce

theorem cert_bab91495913f8111ab4ddbf8476054ecf5ce7aa3d97a5d14b92bdc49ea7bc2ea :
  status 736055 (select case7General case7Exceptions 6) = .commenced := rfl
#print axioms cert_bab91495913f8111ab4ddbf8476054ecf5ce7aa3d97a5d14b92bdc49ea7bc2ea

theorem cert_47c60ffb1566593844502081ce916380a28d6ca6d0e59bea781d72b74bea4e02 :
  status 736056 (select case7General case7Exceptions 6) = .commenced := rfl
#print axioms cert_47c60ffb1566593844502081ce916380a28d6ca6d0e59bea781d72b74bea4e02

theorem cert_5eb807097cef9f622bbf130fae43d6606b3ecd6b82031df6d75620acfbb2ca91 :
  select case8General case8Exceptions 45 = some ⟨736785, 736785⟩ := rfl
#print axioms cert_5eb807097cef9f622bbf130fae43d6606b3ecd6b82031df6d75620acfbb2ca91

theorem cert_ce97675c7a498169ef0168e40dd1f92d0d15403e9cb6d277f113d4e5cf28a4fd :
  status 733863 (select case8General case8Exceptions 45) = .pending := rfl
#print axioms cert_ce97675c7a498169ef0168e40dd1f92d0d15403e9cb6d277f113d4e5cf28a4fd

theorem cert_da66c72ea834fa148bbeb24a3f9c16f2bf75bd3d32c608257a838267b4755f90 :
  status 735689 (select case8General case8Exceptions 45) = .pending := rfl
#print axioms cert_da66c72ea834fa148bbeb24a3f9c16f2bf75bd3d32c608257a838267b4755f90

theorem cert_25ef4b6d6ef2ab75c4bfd9edb43d4267b162c392c0754f601172f1b2dd782e50 :
  status 736055 (select case8General case8Exceptions 45) = .pending := rfl
#print axioms cert_25ef4b6d6ef2ab75c4bfd9edb43d4267b162c392c0754f601172f1b2dd782e50

theorem cert_45e0c1a4f33d2aa3952b862ec9497e0764805c7015c5a3fdf38bf37ffeea41fc :
  status 736784 (select case8General case8Exceptions 45) = .pending := rfl
#print axioms cert_45e0c1a4f33d2aa3952b862ec9497e0764805c7015c5a3fdf38bf37ffeea41fc

theorem cert_776bddc251ae7076a7b763550e887a16e457f7e7ce22ef3be75278d3ac7bafc1 :
  status 736785 (select case8General case8Exceptions 45) = .commenced := rfl
#print axioms cert_776bddc251ae7076a7b763550e887a16e457f7e7ce22ef3be75278d3ac7bafc1

theorem cert_b7f63847a1818cb648ee5bfe33fe985b9c5174a606ea7bc78256eecf6fcd2484 :
  status 736786 (select case8General case8Exceptions 45) = .commenced := rfl
#print axioms cert_b7f63847a1818cb648ee5bfe33fe985b9c5174a606ea7bc78256eecf6fcd2484

theorem cert_44789496808877b8443589feeada91e245b0f7f60348c6f36ffec6ceb96d5365 :
  select case9General case9Exceptions 36 = some ⟨736055, 736055⟩ := rfl
#print axioms cert_44789496808877b8443589feeada91e245b0f7f60348c6f36ffec6ceb96d5365

theorem cert_4f0142e698f363a300972a31eaf21a3407df15cb244e0b9be80743a349b86312 :
  status 733863 (select case9General case9Exceptions 36) = .pending := rfl
#print axioms cert_4f0142e698f363a300972a31eaf21a3407df15cb244e0b9be80743a349b86312

theorem cert_e3b59639dffa7cfe4d25852d48f1034361cf6de42edab5e407da5268dbe43df3 :
  status 735689 (select case9General case9Exceptions 36) = .pending := rfl
#print axioms cert_e3b59639dffa7cfe4d25852d48f1034361cf6de42edab5e407da5268dbe43df3

theorem cert_1b09b5464f904049d40348dba708010b7bd6261b42c16caf75337820e7af60e3 :
  status 736054 (select case9General case9Exceptions 36) = .pending := rfl
#print axioms cert_1b09b5464f904049d40348dba708010b7bd6261b42c16caf75337820e7af60e3

theorem cert_88bfec641ea0cf5c74365e0ee0832f16b9dd0981d4966d58327c05c6eebfb5ee :
  status 736055 (select case9General case9Exceptions 36) = .commenced := rfl
#print axioms cert_88bfec641ea0cf5c74365e0ee0832f16b9dd0981d4966d58327c05c6eebfb5ee

theorem cert_6d095c0276be30aa793bc70a2e155fa339039d538b3b82e84d595cb0fc2a136c :
  status 736056 (select case9General case9Exceptions 36) = .commenced := rfl
#print axioms cert_6d095c0276be30aa793bc70a2e155fa339039d538b3b82e84d595cb0fc2a136c

theorem cert_1bf6ca324085ce4b7f2d56a02b7a861e7288a9c15d0abc1c3191a07e9e50caac :
  status 736055 (select case9General case9Exceptions 36) ≠ status 736055 (some case9General) := by decide
#print axioms cert_1bf6ca324085ce4b7f2d56a02b7a861e7288a9c15d0abc1c3191a07e9e50caac

theorem cert_d6db720532fff276341ad32777d9cc5ca2fd216269256a038fb4301d5c462db9 :
  select case9General case9Exceptions 37 = some ⟨736420, 736420⟩ := rfl
#print axioms cert_d6db720532fff276341ad32777d9cc5ca2fd216269256a038fb4301d5c462db9

theorem cert_d98b84925dfa4ac1b3b04312277aba331e5a4a6b11e7971800996ac16067a354 :
  status 733863 (select case9General case9Exceptions 37) = .pending := rfl
#print axioms cert_d98b84925dfa4ac1b3b04312277aba331e5a4a6b11e7971800996ac16067a354

theorem cert_4cd6cef5ad72712c58dc5625725c741451d42875b6dfdade1670ff23056fa898 :
  status 735689 (select case9General case9Exceptions 37) = .pending := rfl
#print axioms cert_4cd6cef5ad72712c58dc5625725c741451d42875b6dfdade1670ff23056fa898

theorem cert_fa0253327ab5a13a0520ae52b29ced4df9174821f749ef3438d8d552129a8206 :
  status 736055 (select case9General case9Exceptions 37) = .pending := rfl
#print axioms cert_fa0253327ab5a13a0520ae52b29ced4df9174821f749ef3438d8d552129a8206

theorem cert_45fa7a4fb88e0e82db402b71d9e408079414a05fc4fdd2339b5b3576513e2bd8 :
  status 736419 (select case9General case9Exceptions 37) = .pending := rfl
#print axioms cert_45fa7a4fb88e0e82db402b71d9e408079414a05fc4fdd2339b5b3576513e2bd8

theorem cert_cdf3af59f626cff8088f12c3f4e80272b56d3e9929201e788db282fa459b8b04 :
  status 736420 (select case9General case9Exceptions 37) = .commenced := rfl
#print axioms cert_cdf3af59f626cff8088f12c3f4e80272b56d3e9929201e788db282fa459b8b04

theorem cert_e49c9147dce03bbec72524dfd39d51ec195585d26e276451dbf6d42eee355c11 :
  status 736421 (select case9General case9Exceptions 37) = .commenced := rfl
#print axioms cert_e49c9147dce03bbec72524dfd39d51ec195585d26e276451dbf6d42eee355c11

theorem cert_cde749d574836579dda713e033202a0d43df25944dacabdb43ab33d556885962 :
  JPVerify.ArticleTextHistory.asOf 734514 none annexReviews = some none := rfl
#print axioms cert_cde749d574836579dda713e033202a0d43df25944dacabdb43ab33d556885962

theorem cert_4be1d612162c77b57a7a67a42d5a9b167b461ae8be05e6fdcbbfcaa46b401a41 :
  JPVerify.ArticleTextHistory.asOf 734515 none annexReviews = some (some "附則第二十七条第一項の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_4be1d612162c77b57a7a67a42d5a9b167b461ae8be05e6fdcbbfcaa46b401a41

theorem cert_17800f7c5a8d476775619665849a2fad936307b33f323e65cf5a5783542ffd45 :
  JPVerify.ArticleTextHistory.asOf 734692 none annexReviews = some (some "附則第二十七条第一項の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_17800f7c5a8d476775619665849a2fad936307b33f323e65cf5a5783542ffd45

theorem cert_4690232e1c59fdceafb48fff7b3e9fbc0f94e80161c563a117a5cdd08684ba94 :
  JPVerify.ArticleTextHistory.asOf 734693 none annexReviews = some (some "附則第十七条第一項、同条第二項及び附則第十八条第二項において準用する出入国管理及び難民認定法第十九条の七第二項、附則第十八条第一項、第二十七条第一項及び第五項、第二十八条第三項及び第四項、第二十九条第一項及び第三項並びに第三十条第一項、同条第二項及び附則第三十一条第二項において準用する日本国との平和条約に基づき日本の国籍を離脱した者等の出入国管理に関する特例法第十条第三項並びに附則第三十一条第一項及び第三十三条の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_4690232e1c59fdceafb48fff7b3e9fbc0f94e80161c563a117a5cdd08684ba94

theorem cert_998e432e95dd2e2a312b25e8c088f5c7de74ee0acc9847b5254260296a0af704 :
  JPVerify.ArticleTextHistory.asOf 736420 none annexReviews = some (some "附則第十七条第一項、同条第二項及び附則第十八条第二項において準用する出入国管理及び難民認定法第十九条の七第二項、附則第十八条第一項、第二十七条第一項及び第五項、第二十八条第三項及び第四項、第二十九条第一項及び第三項並びに第三十条第一項、同条第二項及び附則第三十一条第二項において準用する日本国との平和条約に基づき日本の国籍を離脱した者等の出入国管理に関する特例法第十条第三項並びに附則第三十一条第一項及び第三十三条の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_998e432e95dd2e2a312b25e8c088f5c7de74ee0acc9847b5254260296a0af704

theorem cert_a16eb681b252cb8574c7088093cb4460a717cc1975e8ac6f93b4a3f271e46048 :
  JPVerify.ArticleTextHistory.asOf 736420 none annexReviews = some (some "附則第十七条第一項、同条第二項及び附則第十八条第二項において準用する出入国管理及び難民認定法第十九条の七第二項、附則第十八条第一項、第二十七条第一項及び第五項、第二十八条第三項及び第四項、第二十九条第一項及び第三項並びに第三十条第一項、同条第二項及び附則第三十一条第二項において準用する日本国との平和条約に基づき日本の国籍を離脱した者等の出入国管理に関する特例法第十条第三項並びに附則第三十一条第一項及び第三十三条の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_a16eb681b252cb8574c7088093cb4460a717cc1975e8ac6f93b4a3f271e46048

theorem cert_b55283bab299e6f1e2849420eb144ab23b25c12560eabc12957b0b6cb7c8379e :
  JPVerify.ArticleTextHistory.asOf 736420 none annexReviews = some (some "附則第十七条第一項、同条第二項及び附則第十八条第二項において準用する出入国管理及び難民認定法第十九条の七第二項、附則第十八条第一項、第二十七条第一項及び第五項、第二十八条第三項及び第四項、第二十九条第一項及び第三項並びに第三十条第一項、同条第二項及び附則第三十一条第二項において準用する日本国との平和条約に基づき日本の国籍を離脱した者等の出入国管理に関する特例法第十条第三項並びに附則第三十一条第一項及び第三十三条の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_b55283bab299e6f1e2849420eb144ab23b25c12560eabc12957b0b6cb7c8379e

theorem cert_dff37f074a194d80ff52d34a8d9e49bae106d4b11268e91200d628b27c061c1e :
  JPVerify.ArticleTextHistory.asOf 736420 none annexReviews = some (some "附則第十七条第一項、同条第二項及び附則第十八条第二項において準用する出入国管理及び難民認定法第十九条の七第二項、附則第十八条第一項、第二十七条第一項及び第五項、第二十八条第三項及び第四項、第二十九条第一項及び第三項並びに第三十条第一項、同条第二項及び附則第三十一条第二項において準用する日本国との平和条約に基づき日本の国籍を離脱した者等の出入国管理に関する特例法第十条第三項並びに附則第三十一条第一項及び第三十三条の規定により市町村が処理することとされている事務") := rfl
#print axioms cert_dff37f074a194d80ff52d34a8d9e49bae106d4b11268e91200d628b27c061c1e

theorem cert_0e5e56227d97a4a88960c213a683e3cf9bc408521df59c27471a3a528486cf51 :
  "この法律の規定により地方公共団体が処理することとされている事務" = "この法律の規定により地方公共団体が処理することとされている事務" := rfl
#print axioms cert_0e5e56227d97a4a88960c213a683e3cf9bc408521df59c27471a3a528486cf51

theorem cert_fad47beada626e6bd67a7959031cf66e8a0ad4caef31fec6574db3f91f84d056 :
  "この法律の規定により地方公共団体が処理することとされている事務" = "この法律の規定により地方公共団体が処理することとされている事務" := rfl
#print axioms cert_fad47beada626e6bd67a7959031cf66e8a0ad4caef31fec6574db3f91f84d056

theorem cert_7adcd974472b07f05ac851f7ae2dccd885cd7aeb4ebfadbe12f8ca0b06e6696d :
  "この法律の規定により地方公共団体が処理することとされている事務" = "この法律の規定により地方公共団体が処理することとされている事務" := rfl
#print axioms cert_7adcd974472b07f05ac851f7ae2dccd885cd7aeb4ebfadbe12f8ca0b06e6696d

theorem cert_444fbeda62d4c321b7d9c7b3516559ceb43b22ecad380cc4ae7a428641e5bc90 :
  "この法律の規定により地方公共団体が処理することとされている事務" = "この法律の規定により地方公共団体が処理することとされている事務" := rfl
#print axioms cert_444fbeda62d4c321b7d9c7b3516559ceb43b22ecad380cc4ae7a428641e5bc90

end JPVerify.LocalGovernmentCommencementCertificates
