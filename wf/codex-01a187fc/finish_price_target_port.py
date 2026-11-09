from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-price-target-integration'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/target-integration-v1'
f='tests/unit/scaffold/test_linux_gate_router.py'; p=W/f
raw=p.read_bytes(); saved=Q/'test_linux_gate_router.py.literal-correction.conflicted'
assert not saved.exists(); saved.write_bytes(raw)
for stage in (1,2,3):
    (Q/f'test_linux_gate_router.py.literal-correction.stage{stage}').write_bytes(subprocess.check_output(['git','show',f':{stage}:{f}'],cwd=W))
s=raw.decode('utf-8'); assert s.count('<<<<<<< HEAD\n')==1
start=s.index('<<<<<<< HEAD\n'); middle=s.index('=======\n',start); end=s.index('>>>>>>> ',middle); lineend=s.index('\n',end)
ours=s[start+len('<<<<<<< HEAD\n'):middle]; theirs=s[middle+len('=======\n'):end]
assert not ours.strip() and '_metadata_source_fixture' in theirs and 'ADV12_NATIVE_ASSERTIONS' in theirs
s=s[:start]+ours+s[lineend+1:]; ast.parse(s)
p.write_text(s,encoding='utf-8',newline='\n')
subprocess.run(['git','add','--',f],cwd=W,check=True)
subprocess.run(['git','-c','core.editor=true','cherry-pick','--continue'],cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
base='fcb8ab0b12a0b46f9966d09a3de8231162202b6a'
changed=subprocess.check_output(['git','diff','--name-only',base,head],cwd=W).decode().splitlines()
assert set(changed)=={'scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'}
old=ast.parse(subprocess.check_output(['git','show',base+':scripts/linux_gate.py'],cwd=W).decode('utf-8'))
new=ast.parse((W/'scripts/linux_gate.py').read_text(encoding='utf-8'))
upstream=ast.parse(subprocess.check_output(['git','show','796b83292:scripts/linux_gate.py'],cwd=W).decode('utf-8'))
def nodes(t): return {n.name:n for n in t.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
a,b,c=nodes(old),nodes(new),nodes(upstream)
critical=['validate_target','target_hostname','target_problems','this_target_problems','RouterTarget','router_target','router_lock','target_record','target_note','target_answer_problems','check_target','RouterJob','job_document','load_job','_router_job_of']
# RouterJob retains the OLD installed-purpose allowlist; only target additions differ upstream.
exact=[n for n in critical if n!='RouterJob']
for name in exact: assert ast.dump(b[name],include_attributes=False)==ast.dump(c[name],include_attributes=False),name
allowlists=[n.value for n in ast.walk(b['RouterJob']) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('sbox-installed')]
assert set(allowlists)=={'sbox-installed-role','sbox-installed-role'}
unchanged=[n for n in a if ast.dump(a[n],include_attributes=False)==ast.dump(b[n],include_attributes=False)]
proof={'grade':'SOURCE_ONLY_CLOSED_TARGET_PORT_OLD_PURPOSES_HELD','head':head,'price_base':base,'changed_files':changed,'all_product_and_price_test_bytes_exact_fcb':True,'critical_target_nodes_AST_exact_reviewed796b':exact,'RouterJob_old_installed_allowlist_held':True,'unchanged_original_tool_nodes':len(unchanged),'conflict_stages_preserved':True,'native':'UNRUN','qualification':'OPEN'}
(Q/'SOURCE_PORT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
