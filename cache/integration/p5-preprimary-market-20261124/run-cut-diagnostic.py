import importlib.util,json,subprocess
from pathlib import Path
canonical=Path('C:/Users/NSDAA/CRYPTO');source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124');base=canonical/'.cache/integration/p5-preprimary-market-20261124'
spec=importlib.util.spec_from_file_location('p5_original_cut_workflow',canonical/'_wf/claude-85437152/qualify.py');wf=importlib.util.module_from_spec(spec);spec.loader.exec_module(wf)
head=wf.receipt.git(source,'rev-parse','HEAD').stdout.strip();pre=json.loads((base/'cheap-pg-follow.json').read_text(encoding='utf-8'))
if pre['exit']!=0 or pre['source']!=head:raise RuntimeError('actual changed-input shared pre-gate not GREEN for source')
label=f'DIAG-P5-CUT-{head[:4]}-B';frozen=base/'frozen'/label;output=base/label
paths=['tests/unit/service/test_native_paper_market_refresh.py::test_actual_never_primary_flat_market_full_keeps_legacy_refusal_and_pairs_guard_account','tests/unit/service/test_native_paper_market_refresh.py::test_actual_market_refresh_refuses_another_real_runtime_and_keeps_saved','tests/unit/service/test_native_paper_market_refresh.py::test_actual_preprimary_market_original_failure_cut_diagnostic']
args=wf.options([str(source),label,'--leg','B','--diagnostic','--',*paths]);output.mkdir(parents=True,exist_ok=False);frozen.parent.mkdir(parents=True,exist_ok=True)
running=subprocess.run(['docker','ps','--format','{{.ID}} {{.Labels}}'],cwd=source,capture_output=True,text=True,encoding='utf-8',check=True).stdout
(output/'docker-labels-before.txt').write_text(running,encoding='utf-8');rows=[line for line in running.splitlines() if line.strip()]
if len(rows)>=6:raise RuntimeError('all six actual Docker slots occupied; no launch')
wf.receipt.git(canonical,'worktree','add','--detach',str(frozen),head);before=wf.receipt.ident(frozen)
code,receipt=wf.receipt.run_receipted(frozen,label,['pytest','--leg','B','--label',label,'--','-rP',*paths],diagnostic=True)
proven=wf.terminal_summary(frozen,args,receipt) and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED';record={'source':head,'label':label,'receipt':receipt,'terminal_proven':proven,'scope':'DIAGNOSTIC_NOT_QUALIFYING'};wf.receipt.write_json(output/'workflow.json',record)
archive,digest=wf.archive_logs(output,frozen,label);record.update(archive=str(archive),archive_sha256=digest)
if proven:wf.cleanup(frozen,frozen.parent,source,before);record['frozen_removed']=True
wf.receipt.write_json(output/'result.json',record);print(json.dumps({k:v for k,v in record.items() if k!='receipt'}));raise SystemExit(code)
