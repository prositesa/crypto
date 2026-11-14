"""Freeze nine actual changed type targets; leave unchanged Service test as context."""
from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
P=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-native-paper-default-factory-r17-v1/factory-f17-core-caller-r9-v1/source-freeze-r9-14-v1'
xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));sha=lambda b:hashlib.sha256(b).hexdigest()
b=xp(P/'SOURCE_FREEZE.json').read_bytes();freeze_sha='a544423c8241be9c640280e01463619833d5cc9bc1b8ee82606900d7046300b7';assert sha(b)==freeze_sha;freeze=json.loads(b)
D=R/'.cache/p5-factory-r9-type9-retry-r14';assert not D.exists();D.mkdir();(D/'shadows').mkdir()
shadows={};proof={};source_trees={}
for i,(name,row) in enumerate(sorted(freeze['rows'].items())):
 old=(W/name).read_bytes();raw=xp(P/'source'/name).read_bytes();assert sha(old)==row['before'] and sha(raw)==row['after']
 tree=ast.parse(raw.decode('utf-8'));source_trees[name]=tree
 if name.startswith('tests/'):
  prior=ast.parse(old.decode('utf-8'));a={n.name:ast.dump(n,include_attributes=False) for n in prior.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};z={n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};assert all(z.get(n)==d for n,d in a.items()),name
  proof[name]={'all_original_function_AST_held':True,'old_function_count':len(a)}
  for n in ast.walk(tree):
   if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
    arg=n.args[0]
    if isinstance(arg,ast.Constant) and isinstance(arg.value,str):assert 'request' not in {x.strip() for x in arg.value.split(',')}
    elif isinstance(arg,(ast.Tuple,ast.List)):assert all(not(isinstance(e,ast.Constant) and e.value=='request') for e in arg.elts)
 if row['changed']:
  short=D/'shadows'/('target'+str(i)+'.py');short.write_bytes(raw)
  shadows[name]={'before_sha256':row['before'],'after_sha256':row['after'],'original_delivery_path':str(P/'source'/name),'short_shadow_path':str(short)}
 else:assert old==raw and name=='tests/unit/service/test_native_paper_service.py'
for row in freeze['new_literal_selectors_request0']:
 selector=row['selector']
 name,function=selector.split('::');assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function for n in source_trees[name].body)==1,selector
assert len(shadows)==9 and len(freeze['rows'])==10
job={'label':'F17_R9_UNQUALIFIED9_TYPE_RETRY_R14','output_directory':str(D),'targets':list(shadows),'shadows':shadows,'source_freeze_sha256':freeze_sha,'status':'READY_ACTUAL_UNQUALIFIED9_RETRY_STATIC_GREEN_REVIEW_RUNTIME_OPEN','old_test_AST_proof':proof,'physical_base_result_sha256':'fc2b3ff23ebefac3073f2a214fa37a0202a431970256ae0719ae4803ff085c35','runtime':False,'phase5':'OPEN'}
(D/'JOB.json').write_bytes(json.dumps(job,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print('JOB_READY',sha((D/'JOB.json').read_bytes()),'TARGETS',len(shadows),flush=True)
