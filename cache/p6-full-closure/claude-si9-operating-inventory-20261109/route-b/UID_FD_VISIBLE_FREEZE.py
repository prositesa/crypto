import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1');b=Path(__file__).parent
base='e36a176424c7d93de7d03233cc5e23bbe3cc81db'
path='tests/unit/deploy/test_si9_route_b_controls.py'
old=ast.parse(subprocess.check_output(['git','show',base+':'+path],cwd=w).decode('utf-8'))
new=ast.parse((w/path).read_text(encoding='utf-8'))
nodes=lambda t:{n.name:n for n in t.body if isinstance(n,ast.FunctionDef)}
o,n=nodes(old),nodes(new); dump=lambda x:ast.dump(x,include_attributes=False)
assert [k for k in o if dump(o[k])!=dump(n[k])]==['_step4_serve']
added=set(n)-set(o)
assert added=={'test_step4_owned_descriptor_pressure_reaches_original_fd_headroom_refusal'}
inverse=copy.deepcopy(new)
inverse.body=[o['_step4_serve'] if isinstance(x,ast.FunctionDef) and x.name=='_step4_serve' else x for x in inverse.body if not(isinstance(x,ast.FunctionDef) and x.name in added)]
assert dump(inverse)==dump(old)
for x in ast.walk(new):
    if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize' and x.args and isinstance(x.args[0],ast.Constant) and isinstance(x.args[0].value,str):
        assert 'request' not in x.args[0].value.replace(' ','').split(',')
for p in ('src/trader_safebox/selftest.py','src/trader_safebox/sbx.py','scripts/linux_si9_root_control.py','tests/unit/scaffold/test_linux_gate_router.py'):
    assert (w/p).read_bytes()==subprocess.check_output(['git','show',base+':'+p],cwd=w)
selectors=[path+'::'+name for name in ('test_step4_original_bound_serve_reaches_its_first_status_with_the_pinned_word','test_step4_state_name_pins_equal_the_measured_original_sets',*sorted(added))]
packet={'format':'uid.routeb.step4-visible-fd-source.v1','base':base,'source_status':'STATIC1_GREEN_FOCUSED3_UNRUN_NOT_READY','source_sha256':hashlib.sha256((w/path).read_bytes()).hexdigest(),'whole_module_ast_inverse_exact':True,'only_old_function_changed':'_step4_serve','new_function':sorted(added),'native_helpers_tables_pins_astda70_135asserts_unchanged':True,'all_other_tracked_product_scope_held':True,'selectors':selectors,'cases':3,'reserved_request':False,'static':{'ruff1':0,'format1':0,'mypy1':0},'subject':'exact3scalar from originalownedpipe parsed exactints/nobools/bounded then onlyscalar emitted; original stderr tail held. Pressure128ownpipes immediatelybefore originalfork, close ONLYowned in finally; no limits/selftest/pins/budget change','required_diagnostic_option':'-rP to show captured PASS output','actual_prior':'e36focused14PASS/CLEAN retained; oldwholebcfA/BRED and exacthistoricalFDcauseUNKNOWN','tests_imported_or_run':False,'exec_rewrite':False}
(b/'UID_FD_VISIBLE_SOURCE_PACKET.json').write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(b/'UID_FD_VISIBLE_SOURCE.patch').write_bytes(subprocess.check_output(['git','diff','--',path],cwd=w))
p=w/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');a=s.index('ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: CLAIM BEFORE SOURCE on clean e36');z=s.index('\n\n',a)
s=s[:a]+'ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: FiniteTEST-only FD successor complete/static1GREEN. Exact3scalar parse/emit/return from ownedpipe in _step4_serve; NEW128ownpipe/256FD pressure control closes ONLYowned in finally. WholemoduleASTinverse EXACTe36; alloldtests/product/selftest/1024/900/60+30/pins/nativeASTda70/135 held. New3 focusedselectors UNRUN; Rootdiagnostic -rP next exposesPASSscalars. Actuale36 fourteenPASS/CLEAN/ebe53/raw2508proof retained, wholebcfA/BRED/FDcauseUNKNOWN notupgraded. Packet UID_FD_VISIBLE_SOURCE_PACKET.json/patch; freeze/push now. No authorimports/tests/PG/native/exec rewrite. KIT/hashbinding/window/RootACK/fullphase OPEN.'+s[z:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i]='| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | VisibleFD TEST-only successor/static1GREEN/wholemoduleinverse e36;3focusedUNRUN incl owned128pipepressure. Original14PASS retained, wholebcfRED/FDcauseUNKNOWN; limits/pins/nativeAST held. Root -rP diagnostic; no exec/window/ACK/phase grant. |'
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
p=w/'docs/spec/dev-error-protection.md';p.write_text(p.read_text(encoding='utf-8').rstrip()+'\n\nFD diagnostic closure: successful captured child values must be surfaced as exact typed bounded scalars (-rP in the focused diagnostic), not inferred from a fresh pass. An owned-pressure reproduction closes only its own descriptors; preserve original 1024/900, first-status/state-pin and physical cleanup assertions. No historical cause or full-gate claim from this bounded test.\n',encoding='utf-8')
subprocess.run(['git','add',path,'docs/HANDOFF.md','docs/spec/dev-error-protection.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','test: expose bounded Step4 FD scalars and owned pressure'],cwd=w,check=True)
subprocess.run(['git','push'],cwd=w,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=w).decode().strip()
tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=w).decode().strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=w)
packet.update(head=head,tree=tree,clean_pushed=True)
(b/'UID_FD_VISIBLE_FROZEN.json').write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(head,tree,hashlib.sha256((b/'UID_FD_VISIBLE_FROZEN.json').read_bytes()).hexdigest())
