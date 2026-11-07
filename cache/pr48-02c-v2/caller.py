from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=Path('C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p6-attestd-runkinds')
FROZEN=Q/'frozen-source'
RUNNER=Q/'runner.py'
RUNNER_SHA='1c9cb7f2b981ac9258ef3c8a168d358f5c335ac498ac14935b8991e10bcb7d9b'
HEAD='02c902325daef3f90fe752dd4547706ad9b369e5'
LABEL='P6-PARENT150-FAILED12-PLUS-GATE2-02C-X86'
SELECTORS=('tests/unit/deploy/test_brain_root_policy.py::test_final_timeout_can_only_narrow_trusted_role_limit', 'tests/unit/deploy/test_brain_root_policy.py::test_login_does_not_require_an_auth_file_and_cannot_override_home', 'tests/unit/deploy/test_brain_root_policy.py::test_uncaptured_device_login_and_menu_logout_remain_held', 'tests/unit/deploy/test_brain_root_policy.py::test_render_uses_frozen_rows_and_literal_json_braces', 'tests/unit/deploy/test_brain_root_policy.py::test_login_render_uses_pty_term_and_frozen_command', 'tests/unit/deploy/test_brain_root_policy.py::test_forged_launch_binary_never_passes_table_binding', 'tests/unit/deploy/test_brain_spawn_helper.py::test_account_is_checked_twice_before_spawn', 'tests/unit/deploy/test_brain_spawn_helper.py::test_account_mutation_during_sweep_refuses_before_render_or_stage', 'tests/unit/deploy/test_brain_version_startup.py::test_legacy_model_bound_version_and_public_callrun_stay_closed', 'tests/unit/deploy/test_image_context.py::test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels', 'tests/unit/deploy/test_wrappers_static.py::test_documentation_keeps_c3_and_unimplemented_runtime_explicit', 'tests/architecture/test_status_current_scope.py::test_current_status_has_only_its_exact_named_local_network_rows', 'tests/unit/scaffold/test_linux_gate.py::test_a_leg_gets_an_ext4_basetemp_volume_and_its_own_hypothesis_volume')
EXPECTED_SELECTORS=('tests/unit/deploy/test_brain_root_policy.py::test_final_timeout_can_only_narrow_trusted_role_limit', 'tests/unit/deploy/test_brain_root_policy.py::test_login_does_not_require_an_auth_file_and_cannot_override_home', 'tests/unit/deploy/test_brain_root_policy.py::test_uncaptured_device_login_and_menu_logout_remain_held', 'tests/unit/deploy/test_brain_root_policy.py::test_render_uses_frozen_rows_and_literal_json_braces', 'tests/unit/deploy/test_brain_root_policy.py::test_login_render_uses_pty_term_and_frozen_command', 'tests/unit/deploy/test_brain_root_policy.py::test_forged_launch_binary_never_passes_table_binding', 'tests/unit/deploy/test_brain_spawn_helper.py::test_account_is_checked_twice_before_spawn', 'tests/unit/deploy/test_brain_spawn_helper.py::test_account_mutation_during_sweep_refuses_before_render_or_stage', 'tests/unit/deploy/test_brain_version_startup.py::test_legacy_model_bound_version_and_public_callrun_stay_closed', 'tests/unit/deploy/test_image_context.py::test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels', 'tests/unit/deploy/test_wrappers_static.py::test_documentation_keeps_c3_and_unimplemented_runtime_explicit', 'tests/architecture/test_status_current_scope.py::test_current_status_has_only_its_exact_named_local_network_rows', 'tests/unit/scaffold/test_linux_gate.py::test_a_leg_gets_an_ext4_basetemp_volume_and_its_own_hypothesis_volume')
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
(Q/'RUN_STARTED.json').write_text(json.dumps({'head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,'label':LABEL,'literal_test_cases':14,'before':[]},indent=2)+'\n',encoding='utf-8')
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
           and set(report.get('outcomes',{}))=={'passed'} and report['outcomes']['passed']==14 and report.get('deselected')==0
           and report.get('failures')==[] and report.get('skips')=={})
result={'status':'QUALIFIED_FOCUSED_COMPONENT_ONLY' if qualified else 'RED_OR_UNQUALIFIED',
 'original_exit':exit_code,'source_head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,
 'literal_test_cases':14,'actual_report':report,'after':after,'own_observed_container_images_and_users':observed,
 'monitor_errors':monitor_errors,'own_remaining_containers':remaining,'raw_result_sha256':sha(FROZEN/(LABEL+'-result.json')),
 'raw_log_sha256':raw.get('log_sha256'),'qualified':qualified,'native_Root_import_accepted':False,'phase_accepted':False}
(Q/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result[k] for k in ('status','original_exit','actual_report','after','own_remaining_containers','raw_log_sha256','qualified')}),flush=True)
raise SystemExit(0 if qualified else 1)
