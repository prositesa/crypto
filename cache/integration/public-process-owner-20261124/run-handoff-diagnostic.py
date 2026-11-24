import importlib.util,json
from pathlib import Path
canonical=Path('C:/Users/NSDAA/CRYPTO')
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/public-process-owner-20261124')
base=canonical/'.cache/integration/public-process-owner-20261124'
spec=importlib.util.spec_from_file_location('process_owner_workflow',canonical/'_wf/claude-85437152/qualify.py')
wf=importlib.util.module_from_spec(spec);spec.loader.exec_module(wf)
head=wf.receipt.git(source,'rev-parse','HEAD').stdout.strip()
label=f'DIAG-PUBLIC-PROCESS-{head[:4]}-B'
frozen=base/'frozen'/label
output=base/label
paths=['tests/unit/scaffold/test_owned_subprocess.py::test_async_handoff_waits_for_actual_setsid_and_preserves_the_transferred_child', 'tests/unit/scaffold/test_owned_subprocess.py::test_requested_handoff_that_never_occurs_times_out_and_cleans_the_own_session', 'tests/unit/scaffold/test_public_market_startup.py::test_default_start_is_idempotent_for_all_actual_cli_modes_with_private_logs', 'tests/unit/scaffold/test_public_market_startup.py::test_one_worker_failure_retries_without_stopping_other_actual_workers', 'tests/unit/scaffold/test_public_market_startup.py::test_missing_collector_exec_does_not_block_archive_and_recovers_when_file_arrives']
args=wf.options([str(source),label,'--leg','B','--diagnostic','--',*paths])
output.mkdir(parents=True,exist_ok=False);frozen.parent.mkdir(parents=True,exist_ok=True)
wf.receipt.git(canonical,'worktree','add','--detach',str(frozen),head)
before=wf.receipt.ident(frozen)
code,receipt=wf.receipt.run_receipted(frozen,label,['pytest','--leg','B','--label',label,'--',*paths],diagnostic=True)
proven=wf.terminal_summary(frozen,args,receipt) and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
record={'source':head,'label':label,'receipt':receipt,'terminal_proven':proven,'scope':'DIAGNOSTIC_NOT_QUALIFYING'}
wf.receipt.write_json(output/'workflow.json',record)
archive,digest=wf.archive_logs(output,frozen,label);record.update(archive=str(archive),archive_sha256=digest)
if proven:wf.cleanup(frozen,frozen.parent,source,before);record['frozen_removed']=True
wf.receipt.write_json(output/'result.json',record)
print(json.dumps({k:v for k,v in record.items() if k!='receipt'}))
raise SystemExit(code)