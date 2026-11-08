from pathlib import Path
import ast
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1/causal-controls-v1'
head='67ec4ad1645128244da23f80d97462c838bcddd0';label='ROOTSYS-CANCEL1-67ec'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
pg=json.loads((Q/'ROOTSYS-PG-67ec_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==head
path='tests/unit/service/test_runtime_inputs.py';name='test_actual_system_startup_cancelled_observer_revoke_retains_physical_read';tree=ast.parse((W/path).read_text(encoding='utf-8'));assert any(isinstance(x,ast.FunctionDef) and x.name==name for x in tree.body)
selector=path+'::'+name
command=[sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--','-x',selector]
(Q/'CANCEL1_DISPATCH.json').write_text(json.dumps({'head':head,'command':command,'cases':1,'scope':'ONLY changed exactguard oracle; reuse unchanged4+2; no product/factory acceptance'},indent=2)+'\n',encoding='utf-8')
print('OFFICIAL NATIVE CANCEL ONE START '+head,flush=True)
run=subprocess.run(command,cwd=R,capture_output=True,encoding='utf-8',errors='replace');(Q/'CANCEL1.log').write_text(run.stdout+run.stderr,encoding='utf-8')
cid=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+label],cwd=R).decode().splitlines()
record={'head':head,'label':label,'exit':run.returncode,'source_held':git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain'),'own_cids':cid,'receipt':str(R/'.cache/integration/receipts'/f'{label}.json')}
(Q/'CANCEL1_TERMINAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print((run.stdout+run.stderr)[-4500:]);print(json.dumps(record),flush=True)
raise SystemExit(run.returncode if record['source_held'] and not cid else 2)
