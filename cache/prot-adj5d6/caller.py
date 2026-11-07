from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-native-protection-adjustment-lineage'
FROZEN=Q/'frozen-source'
RUNNER=Q/'runner.py'
RUNNER_SHA='a1888a88afc5555a1fcc8bd6919078156339d18ce9f67e3fd98b6245aafdf180'
HEAD='5d6f58ad9ed25f53d2f791b83a4480e9384acbc8'
LABEL='P5-PROTECTION-ADJUST15-5D6-X86'
SELECTORS=('tests/unit/execution/test_protection.py::test_adjustment_data_port_retains_the_actual_command_before_cover_or_venue_change', 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_unknown_never_changes_cover_or_sends_and_keeps_debt', 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_wait_does_not_renew_the_original_replacement_window', 'tests/unit/execution/test_protection.py::test_looser_stop_is_refused_under_refuse_and_nothing_is_sent', 'tests/unit/execution/test_protection.py::test_looser_stop_without_approval_is_refused_even_when_risk_decides', 'tests/unit/execution/test_protection.py::test_crossed_stop_move_is_refused', 'tests/unit/execution/test_protection.py::test_replace_campaign_tighter_stops_are_placed_verified_then_the_old_canceled', 'tests/unit/execution/test_protection.py::test_tighter_stop_with_coexistence_has_no_gap_and_cancels_the_old_after_verify', 'tests/unit/execution/test_protection.py::test_checkpoint_data_port_observes_actual_cover_before_any_system_write', 'tests/unit/execution/test_protection.py::test_failed_checkpoint_keeps_original_error_and_refuses_before_system_write', 'tests/unit/execution/test_protection_closes.py::test_a_matching_sealed_approval_loosens_the_stop_when_the_risk_chain_decides', 'tests/unit/execution/test_protection_closes.py::test_refuse_policy_refuses_a_looser_stop_even_with_a_matching_sealed_approval')
EXPECTED_SELECTORS=('tests/unit/execution/test_protection.py::test_adjustment_data_port_retains_the_actual_command_before_cover_or_venue_change', 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_unknown_never_changes_cover_or_sends_and_keeps_debt', 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_wait_does_not_renew_the_original_replacement_window', 'tests/unit/execution/test_protection.py::test_looser_stop_is_refused_under_refuse_and_nothing_is_sent', 'tests/unit/execution/test_protection.py::test_looser_stop_without_approval_is_refused_even_when_risk_decides', 'tests/unit/execution/test_protection.py::test_crossed_stop_move_is_refused', 'tests/unit/execution/test_protection.py::test_replace_campaign_tighter_stops_are_placed_verified_then_the_old_canceled', 'tests/unit/execution/test_protection.py::test_tighter_stop_with_coexistence_has_no_gap_and_cancels_the_old_after_verify', 'tests/unit/execution/test_protection.py::test_checkpoint_data_port_observes_actual_cover_before_any_system_write', 'tests/unit/execution/test_protection.py::test_failed_checkpoint_keeps_original_error_and_refuses_before_system_write', 'tests/unit/execution/test_protection_closes.py::test_a_matching_sealed_approval_loosens_the_stop_when_the_risk_chain_decides', 'tests/unit/execution/test_protection_closes.py::test_refuse_policy_refuses_a_looser_stop_even_with_a_matching_sealed_approval')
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
(Q/'RUN_STARTED.json').write_text(json.dumps({'head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,'label':LABEL,'literal_test_cases':15,'before':[]},indent=2)+'\n',encoding='utf-8')
process=subprocess.Popen([sys.executable,'-I','-B',str(RUNNER),'pytest',str(FROZEN),LABEL,'B',*SELECTORS])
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
report=raw.get('summary',{}).get('steps',{}).get('pytest-B',{}).get('report',{})
qualified=(exit_code==0 and raw.get('qualified') is True and not after and not remaining and not monitor_errors and bool(observed)
           and set(report.get('outcomes',{}))=={'passed'} and report['outcomes']['passed']==15 and report.get('deselected')==0
           and report.get('failures')==[] and report.get('skips')=={})
result={'status':'QUALIFIED_FOCUSED_COMPONENT_ONLY' if qualified else 'RED_OR_UNQUALIFIED',
 'original_exit':exit_code,'source_head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,
 'literal_test_cases':15,'actual_report':report,'after':after,'own_observed_container_images_and_users':observed,
 'monitor_errors':monitor_errors,'own_remaining_containers':remaining,'raw_result_sha256':sha(FROZEN/(LABEL+'-result.json')),
 'raw_log_sha256':raw.get('log_sha256'),'qualified':qualified,'native_Root_import_accepted':False,'phase_accepted':False}
(Q/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result[k] for k in ('status','original_exit','actual_report','after','own_remaining_containers','raw_log_sha256','qualified')}),flush=True)
raise SystemExit(0 if qualified else 1)
