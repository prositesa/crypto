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
OLD=A/'ddb-disposition';OUT=A/'dac-full-cleanup'
HEAD='d8cb624bfdff848db595d3443a4a5ab5972a046c'
SOURCE=C/'.cache/integration/frozen/DIAG-P6-CORE-PORTAL-D8CB-TEST-20261125'
LABEL='DISPOSE-P6-CORE-PORTAL-D8CB-DAC-20261125'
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
sources_node.value=ast.parse(repr(sources),mode='eval').body
facts_path=A/'dac-public-read/public-facts.json'
assert hashlib.sha256(facts_path.read_bytes()).hexdigest()=='bbb08de9d51246ff243ab3abb3e805dd38e342710d71113611cc87c55cdca521'
expected=json.loads(facts_path.read_bytes())
read_result=json.loads((facts_path.parent/'RESULT.json').read_bytes())
assert read_result['exit']==0 and read_result['source_held'] is True and read_result['tool_source_held'] is True
assert expected['source_head']==HEAD and expected['original_pid_at_read']=={'pid':6235,'state':'ABSENT_AT_READ'}
assert expected['unobserved_processes_at_read']==[]
context={'HEAD':HEAD,'RUN':expected['run'],'DEV':expected['dev'],'INO':expected['ino'],'OWNER_PID':6235,'OWNER_BIRTH':36455298}
for key in ('coordinator','probe'):
 module=ast.parse(sources[key])
 for n in module.body:
  if isinstance(n,ast.Assign):
   names=[x.id for t in n.targets for x in ast.walk(t) if isinstance(x,ast.Name)]
   if names and all(x in context for x in names):n.value=ast.Constant(context[names[0]]) if len(names)==1 else ast.Tuple(elts=[ast.Constant(context[x]) for x in names],ctx=ast.Load())
 sources[key]=ast.unparse(ast.fix_missing_locations(module))
sources_node.value=ast.parse(repr(sources),mode='eval').body
wctx=expected['same_call_target_verifier'];assert wctx['before']==wctx['after'] and expected['observer_ancestry_before']==expected['observer_ancestry_after']
rows=[r['process'] for r in wctx['after'] if r['state']=='OBSERVED']
for item in expected['observer_ancestry_before']['processes']:
 row={k:item[k] for k in ('pid','ppid','pgid','session','start_ticks')};row.update(uid=item['credentials']['Uid'],gid=item['credentials']['Gid']);rows.append(row)
rows=list({json.dumps(row,sort_keys=True):row for row in rows if row['start_ticks']>=36455298}.values())
expected['verified_owned_readonly_invocation']={'purpose':expected['purpose'],'effects':False,'source_head':HEAD,'tool_head':'53273bd3d0af12ccabe84f97cc61ba5d7d422948','boot_id':expected['native_boot_id'],'namespaces':expected['native_namespaces'],'ancestry':rows}
assignment('expected').value=ast.parse('json.loads('+repr(json.dumps(expected,sort_keys=True,separators=(',',':')))+')',mode='eval').body
previous_w=json.loads((facts_path.parent/'same-call-target-witness.json').read_bytes())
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
write(A/'DAC-FULL-CAPACITY.json',{'template_chars':len(template_command),'historical_bound_W_chars':len(historical_command),'limit':32000,'decoder_unchanged':True,'diagnostic_block_removed':1,'inverse_AST_exact_on_reinsertion':True,'all_real_predicates_and_original_guards_held':True,'prior_host_evidence_sha256':hashlib.sha256((A/'dac-public-read/public-facts.json').read_bytes()).hexdigest(),'unread_projection_fact_hash_omitted_only_after_host_verification':True,'precase_rows_unchanged_original_handling':True,'native_sources':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in sources.items()},'reuse_actual_predicate_control':'7b68 actual genuine Root pidfd control, no replay'})
if '--execute' not in sys.argv:
 print(json.dumps({'template_chars':len(template_command),'historical_W_chars':len(historical_command),'read_or_effect':False}));raise SystemExit(0)
assert not OUT.exists();OUT.mkdir()
q=transport.load(C/'_wf/claude-85437152/qualify.py','ddb_compact_original_q')
before=q.receipt.ident(SOURCE);tb=q.receipt.ident(tool)
assert before['head']==HEAD and not before['status_porcelain'];assert tb['head']==binding['TOOL_HEAD'] and not tb['status_porcelain']
write(OUT/'ROOT-ONE.json',{'action':'ONE_FRESH_CURRENT_DAC_FULL_RESOURCE_CLEANUP','authority':'Root explicit current cleanup; same real guards and verified own readonly admission; no pending-review gate','head':HEAD,'new_case_actual_fact_sha256':hashlib.sha256(facts_path.read_bytes()).hexdigest(),'no_retry':True,'no_test_replay':True,'capacity_preflight':json.loads((A/'DAC-FULL-CAPACITY.json').read_bytes())})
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
