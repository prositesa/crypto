import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1');b=Path(__file__).parent
base='858d998056b09fab8f422e16a497b392515da9ab';path='tests/unit/deploy/test_si9_route_b_controls.py'
old=ast.parse(subprocess.check_output(['git','show',base+':'+path],cwd=w).decode('utf-8'));raw=(w/path).read_bytes();new=ast.parse(raw.decode('utf-8'))
functions=lambda t:{x.name:x for x in t.body if isinstance(x,ast.FunctionDef)}
o,n=functions(old),functions(new);dump=lambda x:ast.dump(x,include_attributes=False)
assert [name for name in o if dump(o[name])!=dump(n[name])]==['_step4_exec_images']
inverse=copy.deepcopy(new);inverse.body=[o['_step4_exec_images'] if isinstance(x,ast.FunctionDef) and x.name=='_step4_exec_images' else x for x in inverse.body];assert dump(inverse)==dump(old)
before=ast.get_source_segment(subprocess.check_output(['git','show',base+':'+path],cwd=w).decode('utf-8'),o['_step4_exec_images'])
after=ast.get_source_segment(raw.decode('utf-8'),n['_step4_exec_images'])
assert after.replace('            if name not in {"state/vault.tv1", "state/vault.tv1.prev"}:\n                assert info.st_nlink == 1','            assert info.st_nlink == 1')==before
packet=json.loads((b/'UID_EXEC_FROZEN.json').read_text(encoding='utf-8'))
packet.update(format='uid.routeb.exact-vault-link-remedy.v1',base=base,status='STATIC1_GREEN_FAILED4_RETRY_UNRUN_ARM_HELD',source_sha256=hashlib.sha256(raw).hexdigest(),only_changed_old_function='_step4_exec_images',whole_module_ast_inverse_exact=True,whole_helper_bytes_inverse_exact=True,actual_failure_preserved='ROOT_EXEC4_X86_ACTUAL_RESULT.json76c5334a RED4/CLEAN beforeexec; ARM neverstarted',remedy='Exact vault.tv1/prev retain actualfullstat includingnlink; originalheld3/lock/SQLite nlink1 unchanged, original FileVaultverify/backups and sameimages beforeafter unchanged; no guessedcount/productedit.')
packet.pop('head',None);packet.pop('tree',None)
(b/'UID_VAULT_LINK_SOURCE_PACKET.json').write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(b/'UID_VAULT_LINK_SOURCE.patch').write_bytes(subprocess.check_output(['git','diff','--',path],cwd=w))
p=w/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');a=s.index('ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: CLAIM BEFORE one-node repair');z=s.index('\n\n',a)
s=s[:a]+'ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: Exact originalVault-link TEST snapshot repair complete/static1GREEN. ONLYNEW_step4_exec_images conditional: exactprimary/prev captureactualfullstat+nlink, held3/lock/SQLite nlink1 unchanged; before/afteroriginalverify/canonicalbinding/helpercontrols/asserts/raw/nativeASTda70/pins/budgets held858. WholemoduleAST+wholehelperbytesinverse exact. Actual858X86RED4/76c5334a beforeexec preserved; ARMneverstarted, all4correctedretryUNRUN until Rootnewlabelrelease. Packet UID_VAULT_LINK_SOURCE_PACKET.json/patch; freeze/push now. No guessedlink2/productpolicy/foreignunlink/test/native/PG. Prior14/FD3passes andwholeambientcauseUNKNOWN retained; no readiness/window/ACK claim.'+s[z:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):lines[i]='| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | Exactvaultlink snapshot successor/static1GREEN/wholeinverse858; originalVault hardlinks retained with fullstat, held3/lock/SQLite singlelink.858actualRED4 beforeexec retained, corrected4retryUNRUN/ARMheld pendingRootlabel. No product/native/pin/budget change; wholecauseUNKNOWN. |'
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
p=w/'docs/spec/mistakes-ledger.md';s=p.read_text(encoding='utf-8');s=s.replace('Root5444c9833 |','Root5444c9833; exact one-node staticGREEN successor, corrected4 retry UNRUN |',1);p.write_text(s,encoding='utf-8')
subprocess.run(['git','add',path,'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','test: preserve actual authenticated vault backup link images'],cwd=w,check=True)
subprocess.run(['git','push'],cwd=w,check=True)
packet.update(head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=w).decode().strip(),tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=w).decode().strip())
assert not subprocess.check_output(['git','status','--porcelain'],cwd=w)
target=b/'UID_VAULT_LINK_FIXED_FROZEN.json';target.write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(packet['head'],packet['tree'],hashlib.sha256(target.read_bytes()).hexdigest())
