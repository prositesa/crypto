from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
A=Path(__file__).parent/'active-current155-v1'
f='tests/unit/service/test_native_paper_initial_state.py'
old=subprocess.check_output(['git','show','71a7d4bb520fab785911f0c0fe5015401e863725:'+f],cwd=W)
new=(W/f).read_bytes()
before,after=ast.parse(old.decode('utf-8')),ast.parse(new.decode('utf-8'))
class Inverse(ast.NodeTransformer):
    reads=checks=0
    def visit_Assign(self,node):
        if len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='current_read':
            assert ast.unparse(node.value)=='await case.owner.capture_source_async(current.stamp)'
            self.reads+=1
            return None
        return self.generic_visit(node)
    def visit_Assert(self,node):
        if ast.unparse(node.test)=='current_read.reservation_ledger == current.ledger':
            self.checks+=1
            return None
        return self.generic_visit(node)
inverse=Inverse();norm=inverse.visit(copy.deepcopy(after))
assert inverse.reads==inverse.checks==1
assert ast.dump(norm)==ast.dump(before),'WHOLEmoduleinverse71a'
assert subprocess.check_output(['git','diff','--name-only','71a7d4bb520fab785911f0c0fe5015401e863725','--','src'],cwd=W).strip()==b''
for name in ('GENUINE_ACTIVE_SOURCE_PROOF.json','GENUINE_ACTIVE_FROZEN.json'):
    p=A/name
    q=A/(p.stem+'_71A'+p.suffix)
    if not q.exists():q.write_bytes(p.read_bytes())
proof={'grade':'SAME_BATCH_SOURCE_REVIEW_OPEN1_REMEDY_ONLY_NATIVE_UNRUN','base':'71a7d4bb520fab785911f0c0fe5015401e863725','new_test_sha256':hashlib.sha256(new).hexdigest(),'whole_module_inverse':'EXACT removeonly2newlines originalsameTaskread+unchangedledgerassert','products':'ALL_BYTE_EXACT71a','old7subjects/defaultfixture':'unchanged71a/wholecc9proof reused','finding':'UID1759251fb0c7846140d6efae17af2205e6f1e249b9e09ecb8b0df49a2ed5d3f1/sourcefinding8674f7b1; no nativefailureclaim','original_guard':'NativeCfg.capture2452 currentRootISobservedRoot retained; regularnative marketpublish509/528 genuinely replacesRoot','remedy':'Afteractualhub/REST/WS/funding+quiet/drain/current snapshot, sameTask awaitoriginalcapture_source_async(current.stamp) issuesactualbackend physicalread/currentconfigurationproof; ledgeroracle retained andfreshACTIVE afterread, no observations/epoch/root/value mutation','oldPG':'71aGREEN171/CLEAN5ca5d700 STATIConly preserved, supersededtestbytesnotnative','checks':'Ruff/format/strictmypy1GREEN; priorcombined7green reusedexactother6files; currentdefaultPGafterfreeze','native':'UNRUN/Rootonly/frozenreviewfirst'}
p=A/'CURRENT_READ_FIXED_DELTA_PROOF.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'test_sha256':proof['new_test_sha256'],'whole_inverse':'EXACT71a','product_changes':0}))
