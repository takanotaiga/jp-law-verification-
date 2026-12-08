import JPVerify.LinkedCommencement
import JPVerify.AmendmentScope
open JPVerify.LinkedCommencement
namespace JPVerify.LinkedCommencementCertificates
set_option maxRecDepth 8192

theorem cert_bd2617245af076cbc83856439e066ca429880837c25de4ce1e822f416c1fc86d :
  inherit 19500502 ⟨19500601, 19500601⟩ = some ⟨19500601, 19500601⟩ := rfl
#print axioms cert_bd2617245af076cbc83856439e066ca429880837c25de4ce1e822f416c1fc86d

theorem cert_9adad2c74f61f8b06ff38c06f703ea61b674170ca237b72d3fd7af4e08c2e1e8 :
  select ⟨19500601, 19500601⟩ ⟨true, true, 8⟩ [] = some ⟨19500601, 19500601⟩ := rfl
#print axioms cert_9adad2c74f61f8b06ff38c06f703ea61b674170ca237b72d3fd7af4e08c2e1e8

theorem cert_df20a3ea3a414fa15850789516b09f4003831b892a29afd47867b9f7552eb148 :
  JPVerify.EnactedCommencement.endsBefore 20000401 (select ⟨19500601, 19500601⟩ ⟨true, true, 8⟩ []) = true := rfl
#print axioms cert_df20a3ea3a414fa15850789516b09f4003831b892a29afd47867b9f7552eb148

theorem cert_eeb38f5dcf010a0e46d3dc9d936fa2aa263691a4ab45ca6861a63e2547d19ff7 :
  JPVerify.AmendmentScope.reaches 2 [156] [] = false := rfl
#print axioms cert_eeb38f5dcf010a0e46d3dc9d936fa2aa263691a4ab45ca6861a63e2547d19ff7

theorem cert_7e16499265712b0aa94ca02dea6092be658bca1f5d4c91cb206f53f997e251c7 :
  inherit 19520731 ⟨19520801, 19520801⟩ = some ⟨19520801, 19520801⟩ := rfl
#print axioms cert_7e16499265712b0aa94ca02dea6092be658bca1f5d4c91cb206f53f997e251c7

theorem cert_3d4d40329692fb4ab720fed4f38a13e868cc212b01e7de8af287e6c62466c969 :
  select ⟨19520801, 19520801⟩ ⟨false, false, 25⟩ [⟨⟨false, false, 1⟩, false, ⟨19520731, 19520731⟩⟩] = some ⟨19520801, 19520801⟩ := rfl
#print axioms cert_3d4d40329692fb4ab720fed4f38a13e868cc212b01e7de8af287e6c62466c969

theorem cert_d9cc9d5a6c797264f1d73d7281c9bfde0f7784d6e20b66c5f519a9c05970b999 :
  JPVerify.EnactedCommencement.endsBefore 20000401 (select ⟨19520801, 19520801⟩ ⟨false, false, 25⟩ [⟨⟨false, false, 1⟩, false, ⟨19520731, 19520731⟩⟩]) = true := rfl
#print axioms cert_d9cc9d5a6c797264f1d73d7281c9bfde0f7784d6e20b66c5f519a9c05970b999

theorem cert_be1098668e90ab3a5a9a66b915dbceb361e27205d32b5170228794893896808f :
  JPVerify.AmendmentScope.reaches 2 [156] [] = false := rfl
#print axioms cert_be1098668e90ab3a5a9a66b915dbceb361e27205d32b5170228794893896808f

theorem cert_15b4fc9db85f345e121e27a17220c2d10ee38361c7e7bc60c97ba811e3951714 :
  corroboratedDate ⟨19611115, 19621115⟩ 19620709 19620710 = some ⟨19620710, 19620710⟩ := rfl
#print axioms cert_15b4fc9db85f345e121e27a17220c2d10ee38361c7e7bc60c97ba811e3951714

theorem cert_fb9deec37311a0632953cc713acf02053a7baa4a08ddb77c1b3c37ecb32a08a1 :
  inherit 19620508 ⟨19620710, 19620710⟩ = some ⟨19620710, 19620710⟩ := rfl
#print axioms cert_fb9deec37311a0632953cc713acf02053a7baa4a08ddb77c1b3c37ecb32a08a1

theorem cert_f80f1b2e4e0f55472de3bbfbb3d0effd2d24a38dba9a7dc0aaae1f9e902fe9a7 :
  select ⟨19620710, 19620710⟩ ⟨false, false, 2⟩ [⟨⟨false, false, 3⟩, true, ⟨19620508, 19620508⟩⟩] = some ⟨19620710, 19620710⟩ := rfl
#print axioms cert_f80f1b2e4e0f55472de3bbfbb3d0effd2d24a38dba9a7dc0aaae1f9e902fe9a7

theorem cert_aee7e9e1d50df3dcde1d0e8c1fe4eeebca8051aca9d5e1dc37a004aa09d7d22b :
  JPVerify.EnactedCommencement.endsBefore 20000401 (select ⟨19620710, 19620710⟩ ⟨false, false, 2⟩ [⟨⟨false, false, 3⟩, true, ⟨19620508, 19620508⟩⟩]) = true := rfl
#print axioms cert_aee7e9e1d50df3dcde1d0e8c1fe4eeebca8051aca9d5e1dc37a004aa09d7d22b

theorem cert_bbac6a013d87b40690b15ef7043bd09d8d7e6805c49d6104f556fedfdb8b9d12 :
  JPVerify.AmendmentScope.reaches 2 [160, 204] [] = false := rfl
#print axioms cert_bbac6a013d87b40690b15ef7043bd09d8d7e6805c49d6104f556fedfdb8b9d12

theorem cert_8ae6fbb7ecf4e277a139848f28030ef62bde2a18367469c524d897c87f5b2fed :
  select ⟨19620710, 19620710⟩ ⟨false, false, 1⟩ [⟨⟨false, false, 3⟩, true, ⟨19620508, 19620508⟩⟩] = some ⟨19620710, 19620710⟩ := rfl
#print axioms cert_8ae6fbb7ecf4e277a139848f28030ef62bde2a18367469c524d897c87f5b2fed

theorem cert_37438e8e36904ba30d3954c08dd8c42e01e94c3b612baf68b979cd6daa403da2 :
  corroboratedDate ⟨19680615, 19690615⟩ 19690613 19690614 = some ⟨19690614, 19690614⟩ := rfl
#print axioms cert_37438e8e36904ba30d3954c08dd8c42e01e94c3b612baf68b979cd6daa403da2

theorem cert_5140dfe80701da56d6aa7bed86af056b04007d80e2cbb5357fc693c1aa8930f9 :
  select ⟨19690614, 19690614⟩ ⟨false, false, 76⟩ [⟨⟨false, false, 76⟩, false, ⟨19680615, 19680615⟩⟩] = some ⟨19680615, 19680615⟩ := rfl
#print axioms cert_5140dfe80701da56d6aa7bed86af056b04007d80e2cbb5357fc693c1aa8930f9

theorem cert_9cfb2dd3dd5f4a9bacbb4adab030fb10e2c9bd63b905d95dbe76fcecf20b5c56 :
  inherit 19690603 ⟨19690614, 19690614⟩ = some ⟨19690614, 19690614⟩ := rfl
#print axioms cert_9cfb2dd3dd5f4a9bacbb4adab030fb10e2c9bd63b905d95dbe76fcecf20b5c56

theorem cert_14ce282ab0524a8941b620ff1faf7e7e2304a7c5234f66b0608ea370eb7b000e :
  select ⟨19690614, 19690614⟩ ⟨true, false, 6⟩ [⟨⟨true, false, 21⟩, false, ⟨19690603, 19690603⟩⟩] = some ⟨19690614, 19690614⟩ := rfl
#print axioms cert_14ce282ab0524a8941b620ff1faf7e7e2304a7c5234f66b0608ea370eb7b000e

theorem cert_072925f28f759608fa25b19b1cfd957dba7f7a96835bf2f9631acf0697b78482 :
  JPVerify.EnactedCommencement.endsBefore 20000401 (select ⟨19690614, 19690614⟩ ⟨true, false, 6⟩ [⟨⟨true, false, 21⟩, false, ⟨19690603, 19690603⟩⟩]) = true := rfl
#print axioms cert_072925f28f759608fa25b19b1cfd957dba7f7a96835bf2f9631acf0697b78482

theorem cert_d0c49f2b6c3d148fadcd47d764633241e65fcbd503493e9b0be1bdf20ddeb6a6 :
  JPVerify.AmendmentScope.reaches 2 [281] [] = false := rfl
#print axioms cert_d0c49f2b6c3d148fadcd47d764633241e65fcbd503493e9b0be1bdf20ddeb6a6

theorem cert_e051647e81bcbad289b43abbb491d77c79f82eb389ec31265b67b57857ba287c :
  select ⟨19690614, 19690614⟩ ⟨true, false, 20⟩ [⟨⟨true, false, 21⟩, false, ⟨19690603, 19690603⟩⟩] = some ⟨19690614, 19690614⟩ := rfl
#print axioms cert_e051647e81bcbad289b43abbb491d77c79f82eb389ec31265b67b57857ba287c

theorem cert_fa639ccbca6816ca1301ca3434b9f9c27239afcd977cfe1b85bca64fd8d6bc77 :
  select ⟨19690614, 19690614⟩ ⟨true, false, 21⟩ [⟨⟨true, false, 21⟩, false, ⟨19690603, 19690603⟩⟩] = some ⟨19690603, 19690603⟩ := rfl
#print axioms cert_fa639ccbca6816ca1301ca3434b9f9c27239afcd977cfe1b85bca64fd8d6bc77

theorem cert_21a2d0ae1d6a6d009471bcab6dd2bc433c749ad28ba02c067350305326a15886 :
  ∀ query, regime 19690614 query (some true) = Regime.prior := keeps_prior 19690614
#print axioms cert_21a2d0ae1d6a6d009471bcab6dd2bc433c749ad28ba02c067350305326a15886

theorem cert_fb9b2dea59008a3063bee04967d3904d5d299c2c49a3c4d8ed9cacfc0c18479c :
  regime 19690614 19690614 none = Regime.unresolved := rfl
#print axioms cert_fb9b2dea59008a3063bee04967d3904d5d299c2c49a3c4d8ed9cacfc0c18479c

end JPVerify.LinkedCommencementCertificates
