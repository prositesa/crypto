import importlib.util,json
from pathlib import Path
canonical=Path('C:/Users/NSDAA/CRYPTO');source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-fixture-production-20261124');base=canonical/'.cache/integration/p5-fixture-production-20261124'
spec=importlib.util.spec_from_file_location('p5_fixture_workflow',canonical/'_wf/claude-85437152/qualify.py');wf=importlib.util.module_from_spec(spec);spec.loader.exec_module(wf)
head=wf.receipt.git(source,'rev-parse','HEAD').stdout.strip();label=f'DIAG-P5-FIXTURE-{head[:4]}-B';frozen=base/'frozen'/label;output=base/label
paths=['tests/unit/service/test_native_paper_order_records.py::test_positive_collector_refreshes_each_real_collect_without_financial_publication']
args=wf.options([str(source),label,'--leg','B','--diagnostic','--',*paths]);output.mkdir(parents=True,exist_ok=False);frozen.parent.mkdir(parents=True,exist_ok=True)
wf.receipt.git(canonical,'worktree','add','--detach',str(frozen),head);before=wf.receipt.ident(frozen)
code,receipt=wf.receipt.run_receipted(frozen,label,['pytest','--leg','B','--label',label,'--',*paths],diagnostic=True)
proven=wf.terminal_summary(frozen,args,receipt) and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
record={'source':head,'label':label,'receipt':receipt,'terminal_proven':proven,'scope':'DIAGNOSTIC_NOT_QUALIFYING'};wf.receipt.write_json(output/'workflow.json',record)
archive,digest=wf.archive_logs(output,frozen,label);record.update(archive=str(archive),archive_sha256=digest)
if proven:wf.cleanup(frozen,frozen.parent,source,before);record['frozen_removed']=True
wf.receipt.write_json(output/'result.json',record);print(json.dumps({k:v for k,v in record.items() if k!='receipt'}));raise SystemExit(code)
