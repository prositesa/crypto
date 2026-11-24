import importlib.util,json
from pathlib import Path
canonical=Path('C:/Users/NSDAA/CRYPTO')
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/public-process-owner-20261124')
base=canonical/'.cache/integration/public-process-owner-20261124'
spec=importlib.util.spec_from_file_location('process_owner_workflow',canonical/'_wf/claude-85437152/qualify.py')
wf=importlib.util.module_from_spec(spec);spec.loader.exec_module(wf)
head=wf.receipt.git(source,'rev-parse','HEAD').stdout.strip()
label=f'DIAG-PUBLIC-PROCESS-{head[:4]}-A'
frozen=base/'frozen'/label
output=base/label
paths=['tests/unit/scaffold/test_owned_subprocess.py::test_private_owner_allocation_refusal_closes_every_previously_acquired_fd', 'tests/unit/scaffold/test_public_market_startup.py::test_failed_fixture_initialization_closes_bound_socket_with_live_traceback', 'tests/unit/scaffold/test_owned_subprocess.py::test_close_waits_for_admitted_spawn_before_drain_and_preserves_foreign_session', 'tests/unit/scaffold/test_public_market_startup.py::test_partial_handoff_exception_retires_delegated_services_and_preserves_foreign_session[early-cancel]', 'tests/unit/scaffold/test_owned_subprocess.py::test_private_owner_reaps_multiple_detached_roots_and_preserves_foreign_session[eof]', 'tests/unit/scaffold/test_owned_subprocess.py::test_private_owner_reaps_multiple_detached_roots_and_preserves_foreign_session[kill]', 'tests/unit/scaffold/test_public_market_startup.py::test_event_reader_start_failure_retires_the_prelaunch_private_owner', 'tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8']
args=wf.options([str(source),label,'--leg','A','--diagnostic','--',*paths])
output.mkdir(parents=True,exist_ok=False);frozen.parent.mkdir(parents=True,exist_ok=True)
wf.receipt.git(canonical,'worktree','add','--detach',str(frozen),head)
before=wf.receipt.ident(frozen)
code,receipt=wf.receipt.run_receipted(frozen,label,['pytest','--leg','A','--label',label,'--','-rP',*paths],diagnostic=True)
proven=wf.terminal_summary(frozen,args,receipt) and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
record={'source':head,'label':label,'receipt':receipt,'terminal_proven':proven,'scope':'DIAGNOSTIC_NOT_QUALIFYING'}
wf.receipt.write_json(output/'workflow.json',record)
archive,digest=wf.archive_logs(output,frozen,label);record.update(archive=str(archive),archive_sha256=digest)
if proven:wf.cleanup(frozen,frozen.parent,source,before);record['frozen_removed']=True
wf.receipt.write_json(output/'result.json',record)
print(json.dumps({k:v for k,v in record.items() if k!='receipt'}))
raise SystemExit(code)




