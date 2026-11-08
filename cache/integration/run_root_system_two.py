from pathlib import Path
import ast
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
head='d58fb5e26e4354897e99c60aeb771bc3b87f5742';label='ROOTSYS-TWO-d58fb'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
pg=json.loads((Q/'ROOTSYS-PG-d58fb_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==head
path='tests/unit/service/test_runtime_inputs.py';tree=ast.parse((W/path).read_text(encoding='utf-8'));name='test_actual_all_actor_system_scan_precedes_deny_only_venue_start'
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
deco=next(d for d in node.decorator_list if isinstance(d,ast.Call));values=ast.literal_eval(deco.args[1]);assert values==['staged','finalized_failed']
selectors=[path+'::'+name+'['+v+']' for v in values]
command=[sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--','-x',*selectors]
(Q/'NATIVE2_DISPATCH.json').write_text(json.dumps({'head':head,'label':label,'command':command,'selectors':selectors,'cases':2,'scope':'ONLY new genuine actor/journal ordering; failed venue startup remains denied; whole159/phase UNRUN'},indent=2)+'\n',encoding='utf-8')
print('OFFICIAL NATIVE TWO START '+head,flush=True)
run=subprocess.run(command,cwd=R,capture_output=True,encoding='utf-8',errors='replace')
(Q/'NATIVE2.log').write_text(run.stdout+run.stderr,encoding='utf-8')
own=subprocess.run(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+label],cwd=R,capture_output=True,encoding='utf-8',check=True)
record={'head':head,'label':label,'exit':run.returncode,'source_held':git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain'),'own_cids':own.stdout.splitlines(),'receipt':str(R/'.cache/integration/receipts'/f'{label}.json'),'native_stdout':'NATIVE2.log'}
(Q/'NATIVE2_TERMINAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print((run.stdout+run.stderr)[-5000:],flush=True);print(json.dumps(record),flush=True)
raise SystemExit(run.returncode if record['source_held'] and not record['own_cids'] else 2)
