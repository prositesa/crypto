from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p6-native-import-proc-view'
FROZEN=Q/'frozen-25d3'
RUNNER=ROOT/'.cache/p6-full-closure/frozen_native.py'
RUNNER_SHA='367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b'
HEAD='25d3c0027dd8cb5a1088960f42a336d6315e3a43'
LABEL='P6-IMPORT-PROC-DATA26-25D3-A'
SELECTORS=(Q/'DATA26_SELECTORS.txt').read_text(encoding='utf-8').splitlines()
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
    return errors
def own_ids():
    done=subprocess.run(['docker','ps','-a','--no-trunc','--filter','label=trader.linux-gate.label='+LABEL,'--format','{{.ID}}'],capture_output=True,text=True,encoding='utf-8',check=True)
    return done.stdout.split()
assert MANIFEST['head']==HEAD and not guard()
assert not own_ids()
assert not (Q/'DATA26_RUN_STARTED.json').exists()
(Q/'DATA26_RUN_STARTED.json').write_text(json.dumps({'head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,'label':LABEL,'expected_cases':26,'before':[]},indent=2)+'\n',encoding='utf-8')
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
qualified=(exit_code==0 and raw.get('qualified') is True and not after and not remaining
           and report.get('outcomes')=={'passed':26} and report.get('deselected')==0
           and report.get('failures')==[] and report.get('skips')=={})
result={'status':'QUALIFIED_FOCUSED_PUBLIC_METADATA_ONLY' if qualified else 'RED_OR_UNQUALIFIED',
 'original_exit':exit_code,'source_head':HEAD,'caller_sha256':CALLER_SHA,'runner_sha256':RUNNER_SHA,
 'expected_cases':26,'actual_report':report,'after':after,'own_observed_container_images_and_users':observed,
 'monitor_errors':monitor_errors,'own_remaining_containers':remaining,'raw_result_sha256':sha(FROZEN/(LABEL+'-result.json')),
 'raw_log_sha256':raw.get('log_sha256'),'qualified':qualified,'native_Root_import_accepted':False,'phase_accepted':False}
(Q/'DATA26_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result[k] for k in ('status','original_exit','actual_report','after','own_remaining_containers','raw_log_sha256','qualified')}),flush=True)
raise SystemExit(0 if qualified else 1)
