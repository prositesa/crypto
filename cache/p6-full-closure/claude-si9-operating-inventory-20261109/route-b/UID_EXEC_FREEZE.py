import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1');b=Path(__file__).parent
base='7a305df31324c0a364dd3d6f53c590f7ae853b2a';path='tests/unit/deploy/test_si9_route_b_controls.py'
old=ast.parse(subprocess.check_output(['git','show',base+':'+path],cwd=w).decode('utf-8'))
raw=(w/path).read_bytes();new=ast.parse(raw.decode('utf-8'))
functions=lambda t:{n.name:n for n in t.body if isinstance(n,ast.FunctionDef)}
o,n=functions(old),functions(new);dump=lambda x:ast.dump(x,include_attributes=False)
changed=[name for name in o if dump(o[name])!=dump(n[name])]
assert set(changed)=={'test_step4_original_bound_serve_reaches_its_first_status_with_the_pinned_word','test_step4_state_name_pins_equal_the_measured_original_sets'}
for name in changed:
    fixed=copy.deepcopy(n[name]);calls=0
    for node in ast.walk(fixed):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='_step4_exec_serve':node.func.id='_step4_serve';calls+=1
    assert calls==1 and dump(fixed)==dump(o[name])
added=set(n)-set(o)
assert added=={'_step4_exec_images','_step4_exec_capture','_step4_exec_orchestrator','_step4_exec_serve','test_step4_clean_exec_serves_same_state_under_owned_descriptor_pressure','test_step4_clean_exec_refuses_same_byte_held_inode_replacement_before_bootstrap'}
inverse=copy.deepcopy(new)
inverse.body=[o[x.name] if isinstance(x,ast.FunctionDef) and x.name in changed else x for x in inverse.body if not(isinstance(x,ast.FunctionDef) and x.name in added)]
assert dump(inverse)==dump(old)
inline=next(node.value.value for node in ast.walk(n['_step4_exec_serve']) if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='code' for t in node.targets))
compile(inline,'<exact-new-exec-inline>','exec')
for node in ast.walk(new):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):assert 'request' not in node.args[0].value.replace(' ','').split(',')
for held in ('src/trader_safebox/sbx.py','src/trader_safebox/selftest.py','src/trader_safebox/vault/init_owner.py','scripts/linux_si9_root_control.py','scripts/linux_gate.py','tests/unit/scaffold/test_hypothesis.py'):
    assert (w/held).read_bytes()==subprocess.check_output(['git','show',base+':'+held],cwd=w)
selectors=[path+'::'+name for name in (*changed,'test_step4_clean_exec_serves_same_state_under_owned_descriptor_pressure','test_step4_clean_exec_refuses_same_byte_held_inode_replacement_before_bootstrap')]
packet={'format':'uid.routeb.cleanexec-source-frozen.v1','base':base,'status':'STATIC1_GREEN_FOCUSED4_UNRUN_NOT_READY','source_sha256':hashlib.sha256(raw).hexdigest(),'whole_module_ast_inverse_exact':True,'old2callsite_only_inverse_exact':True,'all_old_asserts_rawhelper_pressure_native27_astda70_135_tables_probe_wire_unchanged':True,'new_functions':sorted(added),'selectors':selectors,'literal_cases':4,'reserved_request':False,'inline_child_code_compiled_only':True,'statics':{'ruff1':0,'format1':0,'mypy1':0},'tests_imported_or_run':False,'runner':'EXISTINGrun_bounded90, defaultclose_fdsTrue/passfdsempty/ownsession; no newPopen. Cleanexec reverify SAMEpublicKAT+held0400images+canonicalbinding+existingSQLite via originalverify_bound_state then UNCHANGEDrawforkserve60+30. No init/import/newGENESIS/BoundStateorKeyserialization/parentFDclose.','control':'NEWown256pressure keeps allparentfdsvalid untilfinally, genuineoldpositiveoracles; same-byteheldinodereplacement exactrefusalmarker/exit78 BEFORErawhelper directories/bootstrap and unchanged actualstate. Other errors cannot satisfy this negative.','retained':'actual7a3PASS FD14/14/270, e36 fourteenPASS, historicalwholebcfRED/exactambientcauseUNKNOWN; no replays.'}
(b/'UID_EXEC_SOURCE_PACKET.json').write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(b/'UID_EXEC_SOURCE.patch').write_bytes(subprocess.check_output(['git','diff','--',path],cwd=w))
p=w/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');a=s.index('ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: CLAIM BEFORE SOURCE on clean7a305');z=s.index('\n\n',a)
s=s[:a]+'ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: Finite cleanexec TEST successor complete/static1GREEN. Existingrun_bounded90 cleanexec reverify SAME0400publicKAT/state/inode/mode/canonicalbinding via originalverify_bound_state(existingSQLite), then UNCHANGEDrawforkserve60+30. No key/BoundState serialization/init/GENESIS/Popen/ambientclose. WholemoduleASTinverse EXACT7a; old2positivecallsites ONLY, allasserts/rawhelper/rawpressure/nativeASTda70/135/product exact. NEWown256execpositive+same-byteheldinoderefusal beforebootstrap; exact4selectors ALLUNRUN. Inlineexec compileonly/static1GREEN; sourcepacket UID_EXEC_SOURCE_PACKET.json. Root focuseddiagnostic next, old3PASS14/14/270 +14PASS/wholeRED/ambientcauseUNKNOWN retained, no authorimports/tests/PG/native. Freeze/push now; KIT rebind/RootACK/window/fullphase OPEN.'+s[z:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):lines[i]='| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | Cleanexec TEST successor/static1GREEN; wholemoduleinverse7a+old2callsite-only/allasserts held.4selectorsUNRUN incl own256positive/heldinode negative. No product/FDlimit/pin/nativeAST changes; Root checks. Prior3/14PASS retained, wholeRED/exactambientcauseUNKNOWN. |'
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
p=w/'docs/spec/dev-error-protection.md';p.write_text(p.read_text(encoding='utf-8').rstrip()+'\n\nClean exec is test isolation, not transferred authority: use the existing own-session bounded runner and original verification of the SAME held inode/mode/canonical binding and existing SQLite/vault before original bootstrap. Same-byte inode replacement must refuse before the bootstrap helper; unexpected import/runtime errors cannot count as that refusal. Preserve parent-owned descriptors and all original assertions/deadlines.\n',encoding='utf-8')
subprocess.run(['git','add',path,'docs/HANDOFF.md','docs/spec/dev-error-protection.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','test: isolate Step4 through authenticated same-state exec'],cwd=w,check=True)
subprocess.run(['git','push'],cwd=w,check=True)
packet.update(head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=w).decode().strip(),tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=w).decode().strip())
assert not subprocess.check_output(['git','status','--porcelain'],cwd=w)
out=b/'UID_EXEC_FROZEN.json';out.write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(packet['head'],packet['tree'],hashlib.sha256(out.read_bytes()).hexdigest())
