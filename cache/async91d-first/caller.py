from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=Path('C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-async-publication')
FROZEN=Q/'frozen-source'
RUNNER=Q/'runner.py'
RUNNER_SHA='6fff3a3ee6639bc29a711d2a9fbe23080cf0ef3098a7ad45a0869d992c779ed3'
HEAD='91d17a5768ad3033c771d94dfdac354fb5924677'
LABEL='P5-ASYNC-91D-NEW14-AFFECTED22-X86'
SELECTORS=('tests/unit/execution/test_async_native_publication.py', 'tests/unit/execution/test_async_slice_lifecycle.py', 'tests/unit/execution/test_engine.py::test_whole_chain_stores_the_face_frame_and_the_real_face_sends_it_once', 'tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store', 'tests/unit/execution/test_engine.py::test_actual_engine_async_settlement_keeps_timer_live_and_commits_before_reporting', 'tests/unit/execution/test_engine.py::test_native_machine_submit_retains_actual_read_and_financial_work_until_physical_reap', 'tests/unit/execution/test_engine.py::test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off', 'tests/unit/execution/test_engine.py::test_scoped_recovery_filter_precedes_original_primary_outcome_and_release', 'tests/unit/execution/test_execution_tools.py::test_slice_reservation_binds_every_slice_under_one_reservation_never_above_it', 'tests/unit/execution/test_execution_tools.py::test_twap_sends_each_slice_once_and_protection_covers_after_each', 'tests/unit/execution/test_execution_tools.py::test_twap_not_sent_slice_releases_its_share_and_the_rest_continue', 'tests/unit/execution/test_execution_tools.py::test_twap_never_sends_slice_zero_without_its_schedule_on_the_ledger', 'tests/unit/execution/test_execution_tools.py::test_twap_crash_at_cp_t_never_resends_or_reslices', 'tests/unit/execution/test_execution_tools.py::test_restart_replays_the_same_slice_ledger_and_ends_every_open_schedule', 'tests/unit/execution/test_crash_points.py::test_resume_is_refused_while_a_row_of_this_instance_is_in_flight', 'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[M5-04]', 'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[M5-04]', 'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[E14R-R12]', 'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[E14R-R12]')
EXPECTED_SELECTORS=('tests/unit/execution/test_async_native_publication.py', 'tests/unit/execution/test_async_slice_lifecycle.py', 'tests/unit/execution/test_engine.py::test_whole_chain_stores_the_face_frame_and_the_real_face_sends_it_once', 'tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store', 'tests/unit/execution/test_engine.py::test_actual_engine_async_settlement_keeps_timer_live_and_commits_before_reporting', 'tests/unit/execution/test_engine.py::test_native_machine_submit_retains_actual_read_and_financial_work_until_physical_reap', 'tests/unit/execution/test_engine.py::test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off', 'tests/unit/execution/test_engine.py::test_scoped_recovery_filter_precedes_original_primary_outcome_and_release', 'tests/unit/execution/test_execution_tools.py::test_slice_reservation_binds_every_slice_under_one_reservation_never_above_it', 'tests/unit/execution/test_execution_tools.py::test_twap_sends_each_slice_once_and_protection_covers_after_each', 'tests/unit/execution/test_execution_tools.py::test_twap_not_sent_slice_releases_its_share_and_the_rest_continue', 'tests/unit/execution/test_execution_tools.py::test_twap_never_sends_slice_zero_without_its_schedule_on_the_ledger', 'tests/unit/execution/test_execution_tools.py::test_twap_crash_at_cp_t_never_resends_or_reslices', 'tests/unit/execution/test_execution_tools.py::test_restart_replays_the_same_slice_ledger_and_ends_every_open_schedule', 'tests/unit/execution/test_crash_points.py::test_resume_is_refused_while_a_row_of_this_instance_is_in_flight', 'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[M5-04]', 'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[M5-04]', 'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[E14R-R12]', 'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[E14R-R12]')
assert tuple(SELECTORS)==EXPECTED_SELECTORS
SELECTOR_SHA=hashlib.sha256((Q/'SELECTORS.txt').read_bytes()).hexdigest()
MANIFEST=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK)
INDEX=git('ls-files','--stage','-z')
CALLER_SHA=sha(Path(__file__))
def guard():
    errors=[]
    if tuple(SELECTORS)!=EXPECTED_SELECTORS or sha(Q/'SELECTORS.txt')!=SELECTOR_SHA:errors.append('exact selector tuple/file')
    if sha(RUNNER)!=RUNNER_SHA:errors.append('closed literal runner')
    if sha(ROOT/'.cache/p6-full-closure/frozen_native.py')!='367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b':errors.append('unchanged original common runner')
    if sha(Path(__file__))!=CALLER_SHA:errors.append('caller')
    if git('rev-parse','HEAD').decode().strip()!=HEAD:errors.append('HEAD')
    if git('status','--porcelain'):errors.append('status')
    if git('ls-files','--stage','-z')!=INDEX:errors.append('index')
    if sha(FROZEN/'frozen.zip')!=MANIFEST['archive_sha256']:errors.append('ZIP')
    for base in (WORK,FROZEN/'source'):
        for name,pin in MANIFEST['files'].items():
            p=base/name
            if not p.is_file() or p.is_symlink() or p.stat().st_nlink!=1 or sha(p)!=pin:
                errors.append(str(base)+':'+name)
    actual=set()
    pruned={'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'}
    for parent,dirs,files in os.walk(WORK,followlinks=False):
        keep=[]
        for name in dirs:
            if name in pruned: continue
            path=Path(parent)/name
            if path.is_symlink() or path.is_junction(): errors.append('redirected source directory')
            keep.append(name)
        dirs[:]=keep
        for name in files:
            path=Path(parent)/name; relative=path.relative_to(WORK).as_posix()
            if relative=='.git': continue
            info=path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.is_symlink(): errors.append('nonregular source: '+relative)
            actual.add(relative)
    if actual!=set(MANIFEST['files']):errors.append('all physical source set')
    return errors
def own_ids():
    done=subprocess.run(['docker','ps','-a','--no-trunc','--filter','label=trader.linux-gate.label='+LABEL,'--format','{{.ID}}'],capture_output=True,text=True,encoding='utf-8',check=True)
    return done.stdout.split()
assert MANIFEST['head']==HEAD and not guard()
assert not own_ids()
assert not (Q/'RUN_STARTED.json').exists()
(Q/'RUN_STARTED.json').write_text(json.dumps({'head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,'label':LABEL,'literal_test_cases':36,'before':[]},indent=2)+'\n',encoding='utf-8')
process=subprocess.Popen([sys.executable,'-I','-B',str(RUNNER),'pytest',str(FROZEN),LABEL,'A',*SELECTORS])
observed={}; monitor_errors=[]
while process.poll() is None:
    try:
        for cid in own_ids():
            if cid not in observed:
                actual=subprocess.run(['docker','inspect','--format','{{.Image}} {{.Config.User}}',cid],capture_output=True,text=True,encoding='utf-8')
                if actual.returncode==0:
                    observed[cid]=actual.stdout.strip()
    except (OSError,subprocess.SubprocessError) as error:
        monitor_errors.append(type(error).__name__)
    time.sleep(1)
exit_code=process.returncode
after=guard()
remaining=own_ids()
raw=json.loads((FROZEN/(LABEL+'-result.json')).read_text(encoding='utf-8'))
report=raw.get('summary',{}).get('steps',{}).get('pytest-A',{}).get('report',{})
qualified=(exit_code==0 and raw.get('qualified') is True and not after and not remaining and not monitor_errors and bool(observed)
           and set(report.get('outcomes',{}))=={'passed'} and report['outcomes']['passed']==36 and report.get('deselected')==0
           and report.get('failures')==[] and report.get('skips')=={})
result={'status':'QUALIFIED_FOCUSED_COMPONENT_ONLY' if qualified else 'RED_OR_UNQUALIFIED',
 'original_exit':exit_code,'source_head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,
 'literal_test_cases':36,'actual_report':report,'after':after,'own_observed_container_images_and_users':observed,
 'monitor_errors':monitor_errors,'own_remaining_containers':remaining,'raw_result_sha256':sha(FROZEN/(LABEL+'-result.json')),
 'raw_log_sha256':raw.get('log_sha256'),'qualified':qualified,'native_Root_import_accepted':False,'phase_accepted':False}
(Q/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result[k] for k in ('status','original_exit','actual_report','after','own_remaining_containers','raw_log_sha256','qualified')}),flush=True)
raise SystemExit(0 if qualified else 1)
