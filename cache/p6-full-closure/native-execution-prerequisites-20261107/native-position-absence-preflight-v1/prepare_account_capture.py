import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent
P='tests/unit/service/test_native_recon_adoption.py'
before=ast.parse(subprocess.check_output(['git','show','HEAD:'+P],cwd=W).decode('utf-8'));after=ast.parse((W/P).read_text(encoding='utf-8'))
nodes={n.name:ast.dump(n,include_attributes=False) for n in after.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};old=[]
for n in before.body:
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
  assert nodes[n.name]==ast.dump(n,include_attributes=False),n.name
  old.append(n.name)
selectors=[P+'::'+n for n in ['test_native_pass_retains_account_predecessor_before_remote_read_awaits','test_native_async_observation_leaves_service_loop_live_while_writer_is_held','test_native_pass_capture_refuses_local_and_read_data_without_actual_owned_observation']]
for selector in selectors:
 assert selector.split('::')[1] in nodes
for n in ast.walk(after):
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
  names=ast.literal_eval(n.args[0]);names=names.split(',') if isinstance(names,str) else names
  assert 'request' not in names
q={'status':'SOURCE_WIP_NATIVE_UNRUN','old_test_nodes_exact':old,'selectors':selectors,'cases':4,'new':2,'affected_old':2,'statics':'Ruff/format/strict mypy2 PASS','files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in ['src/trader/sys/service/recon_runtime.py',P]},'limits':'Actual native local observation + unavailable account withdrawal, not positive native remote pass or financial adoption'}
(C/'ACCOUNT_CAPTURE_PREFLIGHT.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8')
h=W/'docs/HANDOFF.md';s=h.read_text(encoding='utf-8');a=s.index('P6 Source provenance FIRST2');b=s.index('\n\n',a);prior=s[a:b]
s=s[:a]+'P6 is RUNNING, NOT READY. The captured native local observation now retains actual MV21 held-account and last-reconciled object predecessors BEFORE remote read awaits. Capturing the pass refuses an actual replaced or withdrawn predecessor instead of borrowing the later account. No new remote epoch, healthy account, readiness flag or authorization is added. Two new real native local-observation/unavailable-account withdrawal controls plus two affected old observer/refusal controls are UNRUN; old whole-test nodes remain exact and static2 passes. Complete owned FULL query/fill/position/Guard/protection/financial publisher remains unfinished. Evidence: native-position-absence-preflight-v1/ACCOUNT_CAPTURE_PREFLIGHT.json. '+prior+s[b:]
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Absence23/Source2 qualified. Account predecessor now captured before remote awaits; new2+affected2 UNRUN/static2 PASS. Complete native publisher/integrated acceptance remain open. |'
 elif line.startswith('- P6 absence mechanics23 and Source refusal/provenance2'):
  lines[i]='- P6 absence23/Source2 remain qualified. Actual account predecessor capture authored before remote awaits; new2+affected2 UNRUN/static2 PASS. No full financial adoption or phase acceptance.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8');print(json.dumps({'old_nodes':len(old),'cases':4,'new':2}))
