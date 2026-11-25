"""ONE current ddb full-resource cleanup, using existing exact generic modules."""
import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO');A=Path(__file__).resolve().parent
CASE=C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61'
V3=CASE/'v3-current-case-disposition';V5=CASE/'v5-distinct-current-recovery'
HEAD='f99d808823af9dee0fb42087750a4c61468a75c6'
SOURCE=C/'.cache/integration/frozen/DIAG-P6-CORE-PORTAL-F99D-TEST-20261125'
LABEL='DISPOSE-P6-CORE-PORTAL-F99D-DDB-20261125'
OUT=A/'ddb-disposition'
def load(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
def dump(n):return ast.dump(n,include_attributes=False)
facts_path=A/'ddb-public-read/public-facts.json'
assert hashlib.sha256(facts_path.read_bytes()).hexdigest()=='1f3147df0658333d96849d93e2bd10a670d048445b273242621a7ce708b6fb93'
facts=json.loads(facts_path.read_bytes());read_result=json.loads((facts_path.parent/'RESULT.json').read_bytes())
assert read_result['exit']==0 and read_result['source_held'] is True and read_result['tool_source_held'] is True
assert facts['source_head']==HEAD and facts['original_pid_at_read']=={'pid':6010,'state':'ABSENT_AT_READ'}
assert facts['unobserved_processes_at_read']==[] and facts['observer_ancestry_before']==facts['observer_ancestry_after']
assert not facts['mutation_or_cleanup'] and not facts['private_content_read']
old=load(V3/'dispose_once.py','ddb_original_full_host')
old.FACTS=facts_path;old.FACTS_SHA=hashlib.sha256(facts_path.read_bytes()).hexdigest()
transport=load(V5/'dispose_once.py','ddb_existing_transport_host')
binding,tool,contract=transport.bound_tool()
q=transport.load(C/'_wf/claude-85437152/qualify.py','ddb_full_cleanup_original_q')
before=q.receipt.ident(SOURCE);tb=q.receipt.ident(tool)
assert before['head']==HEAD and not before['status_porcelain']
assert tb['head']==binding['TOOL_HEAD'] and not tb['status_porcelain']
bootstrap=facts['public_records']['bootstrap']['public'];run=bootstrap['run'];owner=bootstrap['pid'];birth=bootstrap['start_ticks']
assert (owner,birth)==(6010,36148334) and run.endswith('ddb6617e36a6b92077e15b69b4721373')
assert not OUT.exists();OUT.mkdir()
write(OUT/'ROOT-ONE.json',{'action':'ONE_CURRENT_DDB_FULL_RESOURCE_TERMINAL_CLEANUP','authority':'Root explicit current ddb cleanup under existing user authority 2026-11-25','source_head':HEAD,'run':run,'owner_pid':owner,'owner_birth':birth,'actual_new_facts_sha256':old.FACTS_SHA,'no_old_case_facts':True,'no_retry':True,'all_real_guards_and_30_2':'preserved','review_debt':'one final integrated review, pending alone not blocking'})
write(OUT/'source-before.json',before);write(OUT/'tool-before.json',tb)
gate=transport.load(tool/'scripts/linux_gate.py','ddb_full_cleanup_actual_gate');link=gate.RouterLink.default('test')
assert link.target.name=='test' and link.target.host=='root@172.31.0.3'
old_owner=ast.parse((V3/'native_disposition.py').read_bytes())
old_remaining=ast.parse((V5/'native_disposition.py').read_bytes())
corrected=ast.parse((V5/'native_disposition_owned_readonly.py').read_bytes())
def cls(tree):return next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='FixedDisposition')
def method(tree,name):return next(x for x in cls(tree).body if isinstance(x,ast.FunctionDef) and x.name==name)
assert dump(method(old_owner,'kernel_guard'))==dump(method(old_remaining,'kernel_guard'))
replacement_projection=next(x for x in corrected.body if isinstance(x,ast.FunctionDef) and x.name=='process_projection')
for i,n in enumerate(old_owner.body):
 if isinstance(n,ast.FunctionDef) and n.name=='process_projection':old_owner.body[i]=replacement_projection
for i,n in enumerate(cls(old_owner).body):
 if isinstance(n,ast.FunctionDef) and n.name=='kernel_guard':cls(old_owner).body[i]=method(corrected,'kernel_guard')
# Context values only; old initial-resource guard remains valid for this intact new namespace.
context={'RUN':run,'HEAD':HEAD,'DEV':facts['dev'],'INO':facts['ino'],'OWNER_PID':owner,'OWNER_BIRTH':birth}
for node in old_owner.body:
 if isinstance(node,ast.Assign):
  names=[n.id for t in node.targets for n in ast.walk(t) if isinstance(n,ast.Name)]
  if names and all(n in context for n in names):node.value=ast.Constant(context[names[0]]) if len(names)==1 else ast.Tuple(elts=[ast.Constant(context[n]) for n in names],ctx=ast.Load())
owner_source=ast.unparse(ast.fix_missing_locations(old_owner)).replace('FIXED5921_READ_ONLY',facts['purpose'])
prior_rows=[]
for item in facts['observer_ancestry_before']['processes']:
 row={k:item[k] for k in ('pid','ppid','pgid','session','start_ticks')};row.update(uid=item['credentials']['Uid'],gid=item['credentials']['Gid']);prior_rows.append(row)
wctx=facts['same_call_target_verifier']
# The bridge's actual complete source schema is checked, not guessed or normalized.
write(OUT/'actual-verifier-context.json',wctx)
snapshot_keys=[k for k,v in wctx.items() if isinstance(v,list) and v and isinstance(v[0],dict) and 'state' in v[0]]
for key in snapshot_keys:
 for row in wctx[key]:
  if row.get('state')=='OBSERVED':prior_rows.append(row['process'])
assert any(r['pid']==6142 and r['start_ticks']==36218634 for r in prior_rows),'Actual prior read W ancestry unbound'
unique={json.dumps(r,sort_keys=True):r for r in prior_rows}
expected=dict(facts);expected['verified_owned_readonly_invocation']={'purpose':facts['purpose'],'effects':False,'source_head':HEAD,'tool_head':binding['TOOL_HEAD'],'boot_id':facts['native_boot_id'],'namespaces':facts['native_namespaces'],'ancestry':list(unique.values()),'fact_sha256':old.FACTS_SHA}
write(OUT/'expected-context.json',expected)
code=3
try:
 witness=gate.check_target(link,OUT,process_witness=True);write(OUT/'same-call-target-witness.json',witness)
 tree=ast.parse(old.assemble(witness,contract))
 source_node=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCES' for t in n.targets))
 sources=ast.literal_eval(source_node.value);sources['coordinator']=owner_source
 probe=ast.parse(sources['probe'])
 for node in probe.body:
  if isinstance(node,ast.Assign):
   names=[n.id for t in node.targets for n in ast.walk(t) if isinstance(n,ast.Name)]
   if names and all(n in context for n in names):node.value=ast.Constant(context[names[0]]) if len(names)==1 else ast.Tuple(elts=[ast.Constant(context[n]) for n in names],ctx=ast.Load())
 sources['probe']=ast.unparse(ast.fix_missing_locations(probe));source_node.value=ast.parse(repr(sources),mode='eval').body
 for node in tree.body:
  if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='expected' for t in node.targets):node.value=ast.parse('json.loads('+repr(transport.compact(expected))+')',mode='eval').body
 program=ast.unparse(ast.fix_missing_locations(tree)).encode('utf-8');compile(program,'<existing-full-ddb-disposition>','exec')
 (OUT/'native-program.py.txt').write_bytes(program)
 write(OUT/'module-source-pins.json',{k:hashlib.sha256(v.encode()).hexdigest() for k,v in sources.items()})
 command,codec=transport.transport(program,gate.ROUTER_PYTHON)
 write(OUT/'command-metadata.json',{'chars':len(command),'program_sha256':hashlib.sha256(program).hexdigest(),'codec':codec})
 code,raw=link.remote(command,cwd=OUT,timeout_s=gate.QUICK_TIMEOUT_S,log=OUT/'native-disposition.log')
 (OUT/'stdout.txt').write_text(raw,encoding='utf-8',newline='\n')
 print(json.dumps({'exit':code,'raw':str(OUT/'stdout.txt')}))
finally:
 after=q.receipt.ident(SOURCE);ta=q.receipt.ident(tool)
 write(OUT/'source-after.json',after);write(OUT/'tool-after.json',ta)
 write(OUT/'RESULT.json',{'decision_consumed':True,'exit':code,'source_held':q.receipt.unchanged(before,after),'tool_source_held':q.receipt.unchanged(tb,ta),'head':HEAD,'run':run})
 arc,digest=q.archive_logs(OUT,SOURCE,LABEL);write(OUT/'ARCHIVE.json',{'archive':str(arc),'sha256':digest})
raise SystemExit(code)
