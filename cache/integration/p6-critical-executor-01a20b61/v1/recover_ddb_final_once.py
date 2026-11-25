"""Reuse proven predicates, omit their already-passed diagnostic replay, one cleanup."""
import ast
import hashlib
import importlib.util
import json
import sys
import io
import tokenize
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO');A=Path(__file__).resolve().parent
OLD=A/'ddb-disposition';OUT=A/'ddb-final-remaining-recovery'
HEAD='f99d808823af9dee0fb42087750a4c61468a75c6'
SOURCE=C/'.cache/integration/frozen/DIAG-P6-CORE-PORTAL-F99D-TEST-20261125'
LABEL='RECOVER-P6-CORE-PORTAL-F99D-DDB-R2-20261125'
def load(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
def dump(t):return ast.dump(t,include_attributes=False)
old_program=(OLD/'native-program.py.txt').read_bytes()
assert hashlib.sha256(old_program).hexdigest()=='07b26b6f2baca4772d9345ba463c780edff6981347c203552fb653e255ea3a38'
tree=ast.parse(old_program)
def assignment(name):return next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets))
sources_node=assignment('SOURCES');sources=ast.literal_eval(sources_node.value)
coordinator=ast.parse(sources['coordinator']);before_ast=dump(coordinator)
owner=next(n for n in coordinator.body if isinstance(n,ast.ClassDef) and n.name=='FixedDisposition')
kernel=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='kernel_guard')
removed=[]
for parent in ast.walk(kernel):
 if hasattr(parent,'body') and isinstance(parent.body,list):
  for i,node in reversed(list(enumerate(parent.body))):
   if isinstance(node,ast.If) and any(isinstance(x,ast.Constant) and x.value=='readonly_predicate_observed' for x in ast.walk(node.test)):
    removed.append((parent,i,node));parent.body.pop(i)
assert len(removed)==1
after_source=ast.unparse(ast.fix_missing_locations(coordinator))
parent,index,node=removed[0];parent.body.insert(index,node);assert dump(coordinator)==before_ast
assert 'fact_sha256' not in after_source
sources['coordinator']=after_source
# Reuse the corrected original remaining-only API; no initial19-file guard or resource effects.
base=C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery'
remaining=ast.parse((base/'native_disposition.py').read_bytes())
current=ast.parse(after_source)
remaining_class=next(n for n in remaining.body if isinstance(n,ast.ClassDef) and n.name=='FixedDisposition')
current_class=next(n for n in current.body if isinstance(n,ast.ClassDef) and n.name=='FixedDisposition')
for i,n in enumerate(remaining.body):
 if isinstance(n,ast.FunctionDef) and n.name=='process_projection':remaining.body[i]=next(x for x in current.body if isinstance(x,ast.FunctionDef) and x.name=='process_projection')
for i,n in enumerate(remaining_class.body):
 if isinstance(n,ast.FunctionDef) and n.name=='kernel_guard':remaining_class.body[i]=next(x for x in current_class.body if isinstance(x,ast.FunctionDef) and x.name=='kernel_guard')
facts=json.loads((A/'ddb-public-read/public-facts.json').read_bytes())
context={'RUN':facts['run'],'HEAD':HEAD,'DEV':facts['dev'],'INO':facts['ino'],'OWNER_PID':6010,'OWNER_BIRTH':36148334}
for n in remaining.body:
 if isinstance(n,ast.Assign):
  names=[x.id for t in n.targets for x in ast.walk(t) if isinstance(x,ast.Name)]
  if names and all(x in context for x in names):n.value=ast.Constant(context[names[0]]) if len(names)==1 else ast.Tuple(elts=[ast.Constant(context[x]) for x in names],ctx=ast.Load())
sources['coordinator']=ast.unparse(ast.fix_missing_locations(remaining))
sources['resources']=(base/'native_current_resources.py').read_text(encoding='utf-8')
sources['runner']=(base/'native_run_current.py').read_text(encoding='utf-8')
assert 'CurrentResources' not in sources['runner'] and 'restore_data_fd(' not in sources['resources']
sources_node.value=ast.parse(repr(sources),mode='eval').body
expected=ast.literal_eval(assignment('expected').value.args[0]);expected=json.loads(expected)
prior=expected['verified_owned_readonly_invocation'];prior.pop('fact_sha256')
birth=expected['public_records']['bootstrap']['public']['start_ticks']
cap=json.loads((OLD/'CAPACITY-REFUSAL.json').read_bytes());r=json.loads((OLD/'RESULT.json').read_bytes())
assert cap['native_admin_invocation']=='NOT_STARTED' and r['source_held'] is True and r['tool_source_held'] is True
previous_w=json.loads((OLD/'same-call-target-witness.json').read_bytes())
assert previous_w['boot_id']==prior['boot_id'] and previous_w['namespaces']==prior['namespaces']['mandatory']
last=json.loads((A/'ddb-compact-cleanup/RESULT.json').read_bytes());assert last['exit']==1 and last['source_held'] is True and last['tool_source_held'] is True
latest_path=A/'ddb-remaining-recovery/ACTUAL-PARTIAL.json'
latest=json.loads(latest_path.read_bytes());assert latest['result']['source_held'] is True and latest['partial']['namespace_progress']['pending_durability'] is True
rows=prior['ancestry']+previous_w['ancestry']+json.loads((A/'ddb-compact-cleanup/same-call-target-witness.json').read_bytes())['ancestry']+json.loads((A/'ddb-remaining-recovery/same-call-target-witness.json').read_bytes())['ancestry']
prior['ancestry']=list({json.dumps(row,sort_keys=True):row for row in rows if row['start_ticks']>=birth}.values())
assignment('expected').value=ast.parse('json.loads('+repr(json.dumps(expected,sort_keys=True,separators=(',',':')))+')',mode='eval').body
transport=load(C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery/dispose_once.py','ddb_compact_original_transport')
binding,tool,contract=transport.bound_tool()
def assemble(witness):
 assignment('witness').value=ast.parse('json.loads('+repr(json.dumps(witness,sort_keys=True,separators=(',',':')))+')',mode='eval').body
 raw=ast.unparse(ast.fix_missing_locations(tree))
 offsets=[0]
 for line in raw.splitlines(keepends=True):offsets.append(offsets[-1]+len(line))
 edits=[]
 for token in tokenize.generate_tokens(io.StringIO(raw).readline):
  if token.type==tokenize.STRING:
   value=ast.literal_eval(token.string)
   if isinstance(value,str) and len(value)>512:
    literal="'''"+value.replace('\\','\\\\').replace("'''","\\'\\'\\'")+"'''"
    assert ast.literal_eval(literal)==value
    edits.append((offsets[token.start[0]-1]+token.start[1],offsets[token.end[0]-1]+token.end[1],literal))
 encoded=raw
 for left,right,literal in reversed(edits):encoded=encoded[:left]+literal+encoded[right:]
 assert dump(ast.parse(encoded))==dump(ast.parse(raw))
 p=encoded.encode('utf-8');compile(p,'<same-ddb-production-without-diagnostic-replay>','exec');return p
template=assemble(None);historical=assemble(previous_w)
historical_command,_=transport.transport(historical,'/usr/local/bin/python3.14')
template_command,_=transport.transport(template,'/usr/local/bin/python3.14')
write(A/'DDB-FINAL-REMAINING-CAPACITY.json',{'template_chars':len(template_command),'historical_bound_W_chars':len(historical_command),'limit':32000,'decoder_unchanged':True,'diagnostic_block_removed':1,'inverse_AST_exact_on_reinsertion':True,'all_real_predicates_and_original_guards_held':True,'prior_host_evidence_sha256':hashlib.sha256((A/'ddb-public-read/public-facts.json').read_bytes()).hexdigest(),'unread_projection_fact_hash_omitted_only_after_host_verification':True,'precase_rows_unchanged_original_handling':True,'native_sources':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in sources.items()},'reuse_actual_predicate_control':'7b68 actual genuine Root pidfd control, no replay'})
if '--execute' not in sys.argv:
 print(json.dumps({'template_chars':len(template_command),'historical_W_chars':len(historical_command),'read_or_effect':False}));raise SystemExit(0)
assert not OUT.exists();OUT.mkdir()
q=transport.load(C/'_wf/claude-85437152/qualify.py','ddb_compact_original_q')
before=q.receipt.ident(SOURCE);tb=q.receipt.ident(tool)
assert before['head']==HEAD and not before['status_porcelain'];assert tb['head']==binding['TOOL_HEAD'] and not tb['status_porcelain']
write(OUT/'ROOT-ONE.json',{'action':'ONE_DISTINCT_CURRENT_DDB_REMAINING_ONLY_RECOVERY','authority':'Root explicit current cleanup; same real guards and verified own readonly admission; no pending-review gate','head':HEAD,'prior_capacity_and_full_resource_partial_consumed':True,'no_prefix_or_DATAeffects':True,'original_remaining_contract_no19_files':True,'latest_actual_partial_sha256':hashlib.sha256(latest_path.read_bytes()).hexdigest(),'latest_archive':latest['archive'],'no_retry':True,'no_test_replay':True,'capacity_preflight':json.loads((A/'DDB-FINAL-REMAINING-CAPACITY.json').read_bytes())})
write(OUT/'source-before.json',before);write(OUT/'tool-before.json',tb)
gate=transport.load(tool/'scripts/linux_gate.py','ddb_compact_actual_gate');link=gate.RouterLink.default('test')
assert link.target.name=='test' and link.target.host=='root@172.31.0.3'
code=3;native_invocation='NOT_STARTED'
try:
 witness=gate.check_target(link,OUT,process_witness=True);write(OUT/'same-call-target-witness.json',witness)
 program=assemble(witness);command,codec=transport.transport(program,gate.ROUTER_PYTHON)
 (OUT/'native-program.py.txt').write_bytes(program)
 write(OUT/'command-metadata.json',{'chars':len(command),'program_sha256':hashlib.sha256(program).hexdigest(),'codec':codec})
 native_invocation='REQUESTED_UNCONFIRMED'
 code,raw=link.remote(command,cwd=OUT,timeout_s=gate.QUICK_TIMEOUT_S,log=OUT/'native-disposition.log');native_invocation='RETURNED'
 (OUT/'stdout.txt').write_text(raw,encoding='utf-8',newline='\n');print(json.dumps({'exit':code,'raw':str(OUT/'stdout.txt')}))
finally:
 after=q.receipt.ident(SOURCE);ta=q.receipt.ident(tool)
 write(OUT/'source-after.json',after);write(OUT/'tool-after.json',ta)
 write(OUT/'RESULT.json',{'decision_consumed':True,'exit':code,'native_invocation':native_invocation,'source_held':q.receipt.unchanged(before,after),'tool_source_held':q.receipt.unchanged(tb,ta),'head':HEAD,'run':expected['run']})
 arc,digest=q.archive_logs(OUT,SOURCE,LABEL);write(OUT/'ARCHIVE.json',{'archive':str(arc),'sha256':digest})
raise SystemExit(code)
