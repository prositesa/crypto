from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024';h4=cache/'h4-execution';archive=cache/'linux-archives/P4-INDEP-MAPPING-V2';pack=h4/'packs/indep02-native-mapping-v2';bundle=h4/'bundles/INDEP02-NATIVE-MAPPING-V2'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(pack/'source-review.json')=='d558cb6e203ff388461840f501058a05947f75fc478b4ab38944073aa48e5b8f'
peer=cache/'phase4-guard-dependency/fake-guard-proposal/mapping-refinement-v2/mv14-source-review.json'
assert sha(peer)=='5292c3b57761675eff0186fb86a0994005bdab2384fdea4886aae1cf9a416a12'
assert not bundle.exists()
command=[sys.executable,'-I',str(h4/'harness-composite-proposal/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(pack/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id','sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba','--purpose','h4']
subprocess.run(command,cwd=root,check=True)
pin=sha(bundle/'bundle.json')
record={'release':'BOUNDED_H4_PACK','bundle_sha256':pin,'source_head':'350995e3060415e017a86645f4e0f2365b8ff7e2','root_review':'Exactoneassertmove rootread+peer5292 no other executable/world/kernel/frozenhelper/manifest changes. Old59ac trial UNRELATED atL1preassert retained0 withfreshbaseline/restoredPASS. NewactualnativeoutputmapsL5 unchanged andmustreachindependentG6 before baselineL1expectation; allother2targetfault/budget/capabilities unchanged. No rawstatuswhitelist.','required_native':'ONEaffectednode baselineGREEN+actualtwofilecoreomission withrealnativeapproval andunchangedFakeGuardcategoricalG6 callAssertionError+freshrestoredGREEN, bothE/V actualimports/complete15oracles andwholeprivate/source/backuprestores. Native10priorpositiveworldevidence reusedboundedonly, notcalledcurrent-sourcefullrun.','own20_extra':0,'phase_acceptance':False,'original_INDEP02_obligation':True}
(bundle/'root-frozen-review.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
wrapper=cache/'run_phase4_recovery_pack.py';text=wrapper.read_text(encoding='utf-8');needle="'INDEP02-NATIVE-59AC'}";assert text.count(needle)==1
wrapper.write_text(text.replace(needle,"'INDEP02-NATIVE-59AC','INDEP02-NATIVE-MAPPING-V2'}",1),encoding='utf-8',newline='\n')
print(json.dumps({'release':pin,'phase_acceptance':False,'mutants':1}),flush=True)
