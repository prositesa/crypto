import importlib.util,json,sys
from pathlib import Path
canonical=Path('C:/Users/NSDAA/CRYPTO')
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/public-deribit-live-20261124')
base=canonical/'.cache/integration/public-deribit-live-20261124'
label='DIAG-PUBLIC-DERIBIT-USDC-0596'
frozen=base/'frozen'/label
output=base/label
spec=importlib.util.spec_from_file_location('deribit_probe_wf',canonical/'_wf/claude-85437152/qualify.py')
wf=importlib.util.module_from_spec(spec);spec.loader.exec_module(wf)
output.mkdir(parents=True,exist_ok=False);frozen.parent.mkdir(parents=True,exist_ok=True)
wf.receipt.git(canonical,'worktree','add','--detach',str(frozen),'059668d0fef98cc20e419f4e5d3ef47a0f5bed9f')
before=wf.receipt.ident(frozen)
code,receipt=wf.receipt.run_receipted(frozen,label,['run','--label',label,'--','/opt/venv/bin/python','-I','-X','utf8','-c',(base/'probe-usdc.py').read_text(encoding='utf-8')],diagnostic=True)
args=wf.options([str(source),label,'--leg','B','--diagnostic','--','tests/unit/scaffold/test_public_deribit_recorder.py'])
proven=wf.terminal_summary(frozen,args,receipt) and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
record={'receipt':receipt,'terminal_proven':proven,'scope':'DIAGNOSTIC_NOT_QUALIFYING'}
wf.receipt.write_json(output/'workflow.json',record)
archive,digest=wf.archive_logs(output,frozen,label)
record.update(archive=str(archive),archive_sha256=digest)
if proven: wf.cleanup(frozen,frozen.parent,source,before);record['frozen_removed']=True
wf.receipt.write_json(output/'result.json',record)
print(json.dumps({k:v for k,v in record.items() if k!='receipt'}))
raise SystemExit(code)