"""Original source/test AST freeze and static checks only. No product/test imports."""
from pathlib import Path
from datetime import datetime,timezone
import ast,copy,hashlib,json,os,subprocess

R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
C=Path('C:/Users/NSDAA/CRYPTO')
Q=C/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1'
P='tests/unit/service/test_native_recon_algo_receiver.py'
BASE='cabe08dff1d6afbf7ad7d31a9d62ce1a8cda8138'
WRAPPER='test_actual_native_child_replay_refuses_a_source_read_from_an_earlier_full_interval'
HELPER='test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion'
def git(*args): return subprocess.check_output(['git',*args],cwd=R).decode().strip()
def sha(data): return hashlib.sha256(data).hexdigest()
def dump(node): return ast.dump(node,include_attributes=False)
assert git('rev-parse','HEAD')==BASE
assert git('diff','--name-only')==P
assert not git('diff','--cached','--name-only')
raw=(R/P).read_bytes();before=(Q/'BEFORE_test_native_recon_algo_receiver.py').read_bytes()
assert before==subprocess.check_output(['git','show',BASE+':'+P],cwd=R)
old,new=ast.parse(before.decode('utf-8')),ast.parse(raw.decode('utf-8'))
class CrossInverse(ast.NodeTransformer):
 def visit_Nonlocal(self,node):
  node.names=[name for name in node.names if not name.startswith('cross_')]
  return node if node.names else None
 def visit_Assign(self,node):
  if any(isinstance(t,ast.Name) and t.id.startswith('cross_') for t in node.targets):return None
  if (len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='marker'
      and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute)
      and node.value.func.attr=='_publication_marker_pending'):
   return ast.copy_location(ast.Expr(value=node.value),node)
  return self.generic_visit(node)
 def visit_AnnAssign(self,node):
  return None if isinstance(node.target,ast.Name) and node.target.id.startswith('cross_') else self.generic_visit(node)
 def visit_If(self,node):
  t=node.test
  cross=(isinstance(t,ast.Compare) and isinstance(t.left,ast.Name) and t.left.id=='fault'
         and len(t.ops)==1 and isinstance(t.ops[0],ast.Eq) and len(t.comparators)==1
         and isinstance(t.comparators[0],ast.Constant) and t.comparators[0].value=='chain-cross-full')
  if cross:
   # Existing missing-source branch was deliberately preserved as the elif.
   if node.orelse:
    assert len(node.orelse)==1 and isinstance(node.orelse[0],ast.If)
    return self.visit(node.orelse[0])
   return None
  return self.generic_visit(node)
inverse=copy.deepcopy(new)
inverse.body=[n for n in inverse.body if not (isinstance(n,ast.FunctionDef) and n.name==WRAPPER)]
inverse=CrossInverse().visit(inverse)
if dump(inverse)!=dump(old):
 import difflib
 diff='\n'.join(difflib.unified_diff(dump(old).split(', '),dump(inverse).split(', ')))
 (Q/'INVERSE_PREPARATION_DIFFERENCE.txt').write_text(diff,encoding='utf-8',newline='\n')
 raise AssertionError('Whole old module inverse must be exact; inspect saved diff')
functions={n.name:n for n in new.body if isinstance(n,ast.FunctionDef)}
assert WRAPPER in functions and HELPER in functions
oldfunctions={n.name:n for n in old.body if isinstance(n,ast.FunctionDef)}
assert set(functions)-set(oldfunctions)=={WRAPPER}
changed=[name for name,n in oldfunctions.items() if dump(n)!=dump(functions[name])]
assert changed==[HELPER]
casecount=0
for name,n in functions.items():
 if not name.startswith('test_'):continue
 count=1
 for d in n.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   names=ast.literal_eval(d.args[0]);assert 'request' not in [v.strip() for v in names.split(',')]
   count*=len(ast.literal_eval(d.args[1]))
 casecount+=count
assert casecount==87
decorators=[d for d in functions[HELPER].decorator_list if isinstance(d,ast.Call)]
assert [ast.literal_eval(d.args[0]) for d in decorators]==['fault','slot']
assert 'none' in ast.literal_eval(decorators[0].args[1]) and 'chain' in ast.literal_eval(decorators[1].args[1])
selectors=[P+'::'+HELPER+'[chain-none]',P+'::'+WRAPPER]
src=git('rev-parse','HEAD:src');assert src==git('rev-parse','01634547d:src')
assert not git('diff','--name-only','--','src')
proof={
 'recorded_utc':datetime.now(timezone.utc).isoformat(),'owner':'/root/recon_takeover','claim_head':BASE,
 'grade':'AUTHORED_ORIGINAL_NATIVE_CAUSAL_CONTROL_UNRUN / STATIC_ONLY',
 'independent_source_review':'5e3c0933cef4a4d2c5bb1bd152dd0d978cdfd608a26cf8a9379e9f0b72887ef6',
 'approved_case_proposal':'73c570072fb4392a5bff539b55b08d24ccb48f7ac7647937743bcba3bda44f14',
 'entire_src_tree_exact016':src,'product_source_edits':0,'native_dispatches':0,
 'test_before_sha256':sha(before),'test_after_sha256':sha(raw),'old_whole_module_AST_exact_after_inverse_added_cross_only_code_and_wrapper':True,
 'existing_functions_changed_only':[HELPER],'new_functions_only':[WRAPPER],
 'existing_sameFULL_param_payload_assertions_held_by_inverse':True,'authored_receiver_cases':87,'all_cases_native':'UNRUN',
 'required_pair_exact_selectors':selectors,
 'causal_boundary':[
  'First original actual owner.call/Writer FULL appends original source-read S and original marker M1, exits actual transaction before later second call.',
  'Second original controlled FULL/Source collector reuses actual S, same pass/hash/financial roots, actual Cover/debt/M2. Dedicated early branch prevents generic negative-fault shortcut.',
  'A second admission RepositoryConflictError is acceptable only with full original Cover and complete audit/outbox rows unchanged. Actual financial frame and RAM Cover unchanged; no invented installation/effect clear.',
  'If second FULL commits, original real audit rows prove S<M1<C<P<M2. Original replay must refuse; actual returned chain/marker refs yield readable pytest failure with actual IDs/H/F.',
  'No error-string guessing, current-boot donation, clock renewal, mock authority, manually rehashed record or outer transaction across both intervals.',
  'The original SAMEFULL chain/none positive is itself UNRUN and MUST pass alongside this diagnostic before any refusal can qualify the boundary.',
 ],
 'budgets':'All added owner.call uses existing FUNCTIONAL_JOURNAL_WAIT_MS; real Source._budget inherits actual native_machine_risk same unified journal wait. No timeout-subject literals or old assertions changed.',
 'source_authoring_static_findings':'Initial new-test long/composite assertions formatted/split before execution; not native/product failures.',
 'checks':[], 'next':'Commit WIP + exactclean default pregate, send frozen pair/head/input proof to Root official native dispatch. No production remedy until actual original native cause; independent review still source-only OPEN1.',
}
env=os.environ.copy();env['PYTHONPATH']=str(R/'src')
commands=[
 [str(C/'.venv/Scripts/ruff.exe'),'check',P],
 [str(C/'.venv/Scripts/ruff.exe'),'format','--check',P],
 [str(C/'.venv/Scripts/mypy.exe'),'--strict',P],
 ['C:/Python314/python.exe','-I','-B','-X','utf8',str(C/'_wf/codex-01a187fc/check_async_fixture_loops.py'),str(R),P],
]
for i,command in enumerate(commands):
 result=subprocess.run(command,cwd=R,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 log=Q/f'STATIC_{i}.log';log.write_bytes(result.stdout)
 proof['checks'].append({'command':command,'exit_code':result.returncode,'log':str(log),'sha256':sha(result.stdout)})
 if result.returncode:
  (Q/'SOURCE_TEST_PREPARATION_FAILED.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
  print(result.stdout.decode('utf-8'));raise SystemExit(result.returncode)
 assert sha((R/P).read_bytes())==proof['test_after_sha256']
out=Q/'SOURCE_TEST_PREPARATION.json';out.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'cases':casecount,'native':0,'old_whole_module_inverse':'EXACT','checks':'4GREEN','selectors':selectors},indent=2))
