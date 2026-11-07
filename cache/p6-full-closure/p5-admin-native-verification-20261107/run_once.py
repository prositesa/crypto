from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-admin-native-verification'
FROZEN=Q/'frozen-source'
RUNNER=ROOT/'.cache/p6-full-closure/frozen_native.py'
RUNNER_SHA='367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b'
HEAD='e06b73f9201a78c2efa4bb1bf5bf356e2c70f40c'
LABEL='P5-ADMIN-SAFETY-FIRST15-E06-B'
SELECTORS=('tests/unit/service/test_admin_composition.py::test_actual_native_metadata_snapshot_and_integrity_retirement', 'tests/unit/service/test_admin_composition.py::test_native_safety_absence_is_distinct_from_existing_integrity_failure', 'tests/unit/service/test_admin_composition.py::test_pending_native_safety_keeps_public_reads_and_retains_one_open_on_cancel', 'tests/unit/service/test_admin_composition.py::test_post_open_held_parent_close_fault_retains_actual_safety_owner_for_retirement', 'tests/unit/service/test_app.py::test_native_default_public_reads_survive_missing_execution_without_effect_authority', 'tests/unit/service/test_admin_composition.py::test_native_metadata_pending_close_retains_same_job_and_store_until_reaped', 'tests/unit/service/test_admin_composition.py::test_production_ports_bind_same_unopened_runtime_to_deferred_factory')
MANIFEST=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK)
INDEX=git('ls-files','--stage','-z')
CALLER_SHA=sha(Path(__file__))
def guard():
    errors=[]
    if sha(RUNNER)!=RUNNER_SHA:errors.append('original runner')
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
(Q/'RUN_STARTED.json').write_text(json.dumps({'head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,'label':LABEL,'minimum_test_functions':15,'before':[]},indent=2)+'\n',encoding='utf-8')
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
qualified=(exit_code==0 and raw.get('qualified') is True and not after and not remaining
           and set(report.get('outcomes',{}))=={'passed'} and report['outcomes']['passed']==15 and report.get('deselected')==0
           and report.get('failures')==[] and report.get('skips')=={})
result={'status':'QUALIFIED_FOCUSED_COMPONENT_ONLY' if qualified else 'RED_OR_UNQUALIFIED',
 'original_exit':exit_code,'source_head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,
 'minimum_test_functions':15,'actual_report':report,'after':after,'own_observed_container_images_and_users':observed,
 'monitor_errors':monitor_errors,'own_remaining_containers':remaining,'raw_result_sha256':sha(FROZEN/(LABEL+'-result.json')),
 'raw_log_sha256':raw.get('log_sha256'),'qualified':qualified,'native_Root_import_accepted':False,'phase_accepted':False}
(Q/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result[k] for k in ('status','original_exit','actual_report','after','own_remaining_containers','raw_log_sha256','qualified')}),flush=True)
raise SystemExit(0 if qualified else 1)
