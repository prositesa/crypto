from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-control-native-tail';Q=R/'.cache/p6-full-closure/control-fallback-tail-count-v1'
head='2363d3cdc34a4724311baa555ceaf9832b866207';label='ROOT158-CONTROL4-2363'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
pg=json.loads((Q/'PG_TAIL_2363_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==head
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
for p,digest in pg['before']['plans'].items():assert hashlib.sha256((R/p).read_bytes()).hexdigest()==digest
tool=R/'_wf/claude-85437152/pregate.py';assert hashlib.sha256(tool.read_bytes()).hexdigest()==pg['before']['tool_sha256']
paths=['tests/unit/service/test_control_runtime.py','tests/unit/service/test_control_fallback_codec.py','tests/unit/service/test_control_fallback_files.py','tests/unit/service/test_control_fallback.py']
for path in paths:
 tree=ast.parse((W/path).read_text(encoding='utf-8'))
 for node in ast.walk(tree):
  if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
   arg=node.args[0]
   if isinstance(arg,ast.Constant) and isinstance(arg.value,str):assert 'request' not in [x.strip() for x in arg.value.split(',')]
   elif isinstance(arg,(ast.Tuple,ast.List)):assert not any(isinstance(x,ast.Constant) and x.value=='request' for x in arg.elts)
busy=subprocess.check_output(['docker','ps','-q'],cwd=R).decode().splitlines();assert len(busy)<4,('Docker capacity unavailable',len(busy))
coord=subprocess.check_output(['git','show','origin/main:docs/HANDOFF.md'],cwd=R).decode('utf-8');assert 'full gate HELD as you asked' in coord and 'codex/p6-control-native-tail' in coord
wrapper=R/'_wf/claude-85437152/run_with_receipt.py';wrapper_sha=hashlib.sha256(wrapper.read_bytes()).hexdigest()
dispatch={'source':head,'label':label,'scope':paths,'docker_busy_before':busy,'pregate':'GREEN188_STATIC_NOT_NATIVE','source_review':'E11CLOSED0 f6ba866d','coord_origin_main':subprocess.check_output(['git','rev-parse','origin/main'],cwd=R).decode().strip(),'wrapper_sha256':wrapper_sha,'scope_qualification':'Four changedcallee modules: originaldefault16MiB/2048/default500STOP first +old/newcodec/physicalfiles/lifecycle controls. Not all188/fullphase.'}
(Q/'NATIVE4_DISPATCH.json').write_text(json.dumps(dispatch,indent=2)+'\n',encoding='utf-8')
command=[sys.executable,'-I','-B','-X','utf8',str(wrapper),str(W),label,'pytest','--leg','A','--label',label,'--',*paths,'-x']
run=subprocess.run(command,cwd=R,capture_output=True,text=True,encoding='utf-8',errors='replace');out=run.stdout+run.stderr;(Q/'NATIVE4_WRAPPER.log').write_text(out,encoding='utf-8')
same=git('rev-parse','HEAD')==head and not git('status','--porcelain') and hashlib.sha256(wrapper.read_bytes()).hexdigest()==wrapper_sha and hashlib.sha256(tool.read_bytes()).hexdigest()==pg['before']['tool_sha256']
for p,digest in pg['before']['plans'].items():same=same and hashlib.sha256((R/p).read_bytes()).hexdigest()==digest
(Q/'NATIVE4_EXIT.json').write_text(json.dumps({'exit':run.returncode,'outer_source_tool_inputs_held':same},indent=2)+'\n',encoding='utf-8')
print(out[-5000:]);raise SystemExit(run.returncode if same else 2)
