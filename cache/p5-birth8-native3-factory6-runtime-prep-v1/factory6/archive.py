"""Archive one terminal governed candle diagnostic; never import product code."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import dis
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tokenize

R=Path('C:/Users/NSDAA/CRYPTO')
F=R/'.claude/worktrees/p5-birth8-factory-failed6-a'
N=R/'.cache/p5-birth8-factory-failed6/DIAG-P5-BIRTH8-FACTORY-FAILED6-A'
LABEL='DIAG-P5-BIRTH8-FACTORY-FAILED6-A'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert len(sys.argv)==2 and sys.argv[1]=='--root-archive-terminal'
start=json.loads((N/'START.json').read_bytes())
outer=json.loads((N/'OUTER_RESULT.json').read_bytes())
before=json.loads((N/'BEFORE.json').read_bytes())
after=json.loads((N/'AFTER.json').read_bytes())
assert before==after and outer['all2596metadata2595public_RAW_before_after_exact'] is True
assert before['metadata_count']==2596 and before['public_RAW_count']==2595
assert before['files']['deploy/router/bootstrap.toml']['physical']=='UNREAD_UNQUALIFIED_NO_HASH_CREDIT'
assert start['label']==outer['label']==LABEL
assert start['expected_cases']==outer['expected_cases']==6
assert start['head']==outer['head']==before['head']
assert start['tree']==outer['tree']==before['tree']
base=F/'.cache/linux-gate'/LABEL
run=base/'run-0001'
receipt_raw=(base/'receipt.json').read_bytes()
assert receipt_raw==(R/'.cache/integration/receipts'/(LABEL+'.json')).read_bytes()
receipt=json.loads(receipt_raw)
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
assert receipt['before']['head']==receipt['after']['head']==start['head']
assert receipt['before']['tree']==receipt['after']['tree']==start['tree']
assert receipt['before']['tracked_files']==receipt['after']['tracked_files']==2596
assert receipt['before']['status_porcelain']==receipt['after']['status_porcelain']==[]
assert receipt['before']['tracked_index_sha256']==receipt['after']['tracked_index_sha256']
assert receipt['exit']==outer['process_exit']
summary_raw=(run/'summary.json').read_bytes()
summary=json.loads(summary_raw)
assert summary['label']==LABEL
assert summary['steps']['snapshot']['files']==2596
assert summary['steps']['snapshot']['skipped']==0
step=summary['steps']['pytest-A'];report=step['report']
log_raw=(run/'pytest-A.log').read_bytes();log=log_raw.decode('utf-8')
# Save original complete artifacts before interpreting diagnostic values.
pins={}
for name,raw in (('receipt.json',receipt_raw),('summary.json',summary_raw),('pytest-A.log',log_raw)):
 p=N/('ARCHIVED_'+name)
 with p.open('xb') as f:f.write(raw)
 pins[name]={'sha256':sha(raw),'bytes':len(raw)}
# Confirm cleanup through the original producer's exact .label field, not a guessed label.
source=(F/'scripts/linux_gate.py').read_bytes()
assert sha(source)=='f1084718a26a97e6b8dd25d10110e58a47904b47a158337b33c40cb8e904dcee'
gate_ast=ast.parse(source)
key=next(n.value.value for n in gate_ast.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='LABEL_KEY')
assert key=='trader.linux-gate'
labels=next(n for n in gate_ast.body if isinstance(n,ast.FunctionDef) and n.name=='_labels')
assert ast.unparse(labels.body[-1].value)=="((LABEL_KEY, '1'), (f'{LABEL_KEY}.label', label), (f'{LABEL_KEY}.step', step))"
command=['docker','ps','-a','--filter','label='+key+'.label='+LABEL,'--format','{{.ID}}']
clean=subprocess.run(command,cwd=R,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True,capture_output=True,text=True,encoding='utf-8')
assert not clean.stdout.strip()
# Only explicit post-cleanup diagnostic lines are decoded; no assertion repr fallback.
def valid(row):
 return (type(row) is tuple and len(row)==4 and type(row[0]) is str and len(row[0])<=256
  and type(row[1]) is int and row[1]>=0 and type(row[2]) is tuple and len(row[2])<=8
  and all(type(x) is str and len(x)<=512 for x in row[2])
  and (row[3] is None or (type(row[3]) is tuple and len(row[3])==2
   and all(type(x) is int and x>=0 for x in row[3]))))

def parse_rows(line):
 marker='CANDLE_HISTORY_RAISE_ROWS '
 assert line.startswith(marker) and len(line)<=262144
 parsed=ast.literal_eval(line[len(marker):])
 assert type(parsed) is list and len(parsed)<=32
 assert all(valid(row) for row in parsed)
 return parsed

rows=[];errors=[];markers=0;overflow=False
for line_number,line in enumerate(log.splitlines(),1):
 if not line.startswith('CANDLE_HISTORY_RAISE_ROWS '):continue
 markers+=1
 try:
  parsed=parse_rows(line)
  for row in parsed:
   if len(rows)>=32:
    overflow=True;break
   rows.append({'log_line':line_number,'qualname':row[0],'raise_offset':row[1],'args':list(row[2]),'last_branch':None if row[3] is None else list(row[3])})
 except (SyntaxError,ValueError,TypeError,AssertionError) as error:
  if len(errors)<32:errors.append({'log_line':line_number,'error_type':type(error).__name__})
# Compile-only frozen source maps offsets; the code objects are never executed.
locations={}
for name in ('src/trader/admin/ctl/market_source.py','src/trader/marketdata/candle_store.py'):
 raw=(F/name).read_bytes();assert sha(raw)==before['files'][name]['sha256']
 pending=[compile(raw,name,'exec',dont_inherit=True)]
 while pending:
  code=pending.pop()
  pending.extend(x for x in code.co_consts if type(x) is type(code))
  if code.co_qualname in {row['qualname'] for row in rows}:
   locations.setdefault(code.co_qualname,[]).append((name,code))
for row in rows:
 choices=locations.get(row['qualname'],[])
 if len(choices)!=1:
  row['frozen_location']='UNKNOWN_OR_AMBIGUOUS';continue
 name,code=choices[0];instructions={x.offset:x for x in dis.get_instructions(code)}
 row['source']=name;row['source_sha256']=before['files'][name]['sha256']
 row['offsets']={}
 for label,offset in [('raise',row['raise_offset']),*([] if row['last_branch'] is None else [('branch',row['last_branch'][0]),('destination',row['last_branch'][1])])]:
  ins=instructions.get(offset)
  row['offsets'][label]=None if ins is None else {'offset':offset,'opname':ins.opname,'line':None if ins.positions is None else ins.positions.lineno,'end_line':None if ins.positions is None else ins.positions.end_lineno}
result={'at':datetime.now(timezone.utc).isoformat(),'label':LABEL,'head':start['head'],'tree':start['tree'],'status':'TERMINAL_ORIGINAL_ARTIFACTS_AND_SOURCE_IDENTITY_HELD','scope':'DIAGNOSTIC_NOT_QUALIFYING','outcomes':report['outcomes'],'expected_cases':start['expected_cases'],'maxfail':start['maxfail'],'unreported_selected_case_count':max(0,start['expected_cases']-sum(report['outcomes'].values())),'wrapper_exit':receipt['exit'],'pytest_step_exit':step['exit'],'pytest_report_exit_status':report.get('exit_status'),'exit_values_preserved_separately':True,'seconds':step['seconds'],'pins':pins,'source2596meta2595RAWexact':True,'cleanup_probe':{'command':command,'stdout':clean.stdout,'exit':clean.returncode,'label_function_AST_sha256':sha(ast.dump(labels,include_attributes=False).encode('utf-8'))},'bounded_original_raise_rows':rows,'bounded_parse_errors':errors,'explicit_marker_lines':markers,'rows_overflow':overflow,'original_failures':report['failures'],'interpretation_limit':'Explicit post-cleanup rows only. First occurrence has no earlier branch. Only subsequent same Code occurrence may supply last branch; absent/invalid/overflowed rows stay unknown. Literal diagnostic DATA and compile-only source positions do not prove predicate values or Source authenticity. No frames/locals/Root/Clock/product calls.','phase5':'OPEN'}
p=N/'ROOT_ACTUAL_RESULT.json'
with p.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(p),'sha256':sha(p.read_bytes()),'outcomes':report['outcomes'],'expected_cases':start['expected_cases'],'maxfail':start['maxfail'],'unreported_selected_case_count':max(0,start['expected_cases']-sum(report['outcomes'].values())),'rows':len(rows),'cleanup_absent':True}))
