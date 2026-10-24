from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024';h4=cache/'h4-execution';pack=h4/'packs/indep02-native-59ac';bundle=h4/'bundles/INDEP02-NATIVE-59AC'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
pin=sha(bundle/'bundle.json');assert pin=='af1f735437f22c5d05dcb45f6f268e537c187e40b8b5a72f0b16dd6e11be1145'
assert sha(pack/'finalization.json')=='731274d8a7909ccf1a0edfe08e90ca52d66a06bd828a09e07cef20edd8a18570'
assert sha(pack/'source-review.json')=='03aa6d748a5f6d3fd03d1c67ca1f307be5035212a25f94e47815f0fdb084318e'
baseline=cache/'linux-archives/P4-INDEP-BASELINE/P4-INDEP-NATIVE'
result=json.loads((baseline/'result.json').read_bytes());assert result['exit']==0 and result['source_unchanged'] and result['log_sha256']=='dc28dd3a5668edf20777727765e5412e51e2075b785b5d9c5d2c27dfa604a5a5'
p=bundle/'root-frozen-review.json';assert not p.exists()
record={'release':'BOUNDED_H4_PACK','bundle_sha256':pin,'source_head':'59ac6ae2515365fbd17cb19191cd3c356742e8d4','root_read':'Nativebaseline10alreadyGREEN validatesownSI1/publication/rawoutputworlds. Source-readexactcf26 two real E/V entry HUMAN->existingstep operands; evaluator operand servesboth sizing/final, independententryverifier mustalsobefaulty. Management verifier andallothercaps unchanged. This is one conceptualwhole-coretwo-filefault, notsinglefunction/no fakeapproval ormonkeypatch. Originalnamedlargeonly; guardunchanged mustactualcategoricalG6 then namedCALLAssertionError before later expectedsizeassert.','native_requirements':'1freshH4module-originbaseline only (generic10didnotcaptureH4origins),1actualtwotargettrial,1freshrestoredGREEN. ActualcoreAPPROVED_CLIPPED andrealquantityabove7.590 thenGuardRISK_PER_TRADE/CATEGORICAL required; coreCALC_FAILURE/setup/import/collection/identityrefusal wrongcause=noacceptance. All15oracle/test origins+whole source/private+helper/manifest/frozen pins reviewed fromactual records; honestconfigureabsence canonlybequalifiedbyfinalactualimports.','own20_extra':0,'original_obligation':'INDEP02','phase_acceptance':False,'driver_resource_profile_unchanged':True}
p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
wrapper=cache/'run_phase4_recovery_pack.py';text=wrapper.read_text(encoding='utf-8');needle="'KR0-18-CEF'}";assert text.count(needle)==1
wrapper.write_text(text.replace(needle,"'KR0-18-CEF','INDEP02-NATIVE-59AC'}",1),encoding='utf-8',newline='\n')
print(json.dumps({'release':pin,'baseline10_reused_only_as_positive_world_proof':True,'actualmutantcount':1,'credit':0}),flush=True)
