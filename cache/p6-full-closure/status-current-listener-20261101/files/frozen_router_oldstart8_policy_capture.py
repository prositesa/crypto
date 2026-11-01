from pathlib import Path
import ast
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
import time

work=Path(sys.argv[1]);target=Path(sys.argv[2]);label=sys.argv[3];selectors=sys.argv[4:]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=work,encoding='utf-8').strip()
manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
assert selectors == ['tests/unit/service/test_brain_installation_factory.py::test_unavailable_projection_keeps_live_admin_model_edit_without_provider_readiness', 'tests/unit/service/test_brain_installation_refresh.py::test_cold_same_factory_owner_keeps_human_admin_then_accepts_later_projection', 'tests/unit/service/test_brain_installation_refresh.py::test_changed_pin_retires_exact_real_writer_and_task_before_fresh_hello', 'tests/unit/service/test_brain_installation_refresh.py::test_source_change_during_actual_session_retirement_never_commits_old_candidate', 'tests/unit/service/test_brain_installation_refresh.py::test_foreign_and_stale_session_cannot_close_the_current_owned_socket', 'tests/unit/service/test_brain_installation_refresh.py::test_real_periodic_watcher_uses_same_clock_and_ceiling_without_replacement', 'tests/unit/service/test_brain_installation_refresh.py::test_close_joins_owned_refresh_and_native_channels_before_journal_close']
EXCLUDED='deploy/router/bootstrap.toml'
assert EXCLUDED in manifest['files']
assert sha(work/'scripts/linux_gate.py') == '178b6c94c525a5b996c9fa0c0a6440eafa49ffa9ffb518865175609aed5e8107'
policy_tree=ast.parse((work/'scripts/linux_gate.py').read_text(encoding='utf-8'))
policy=next(n for n in policy_tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='SECRET_NAMES')
assert 'bootstrap.toml' in ast.literal_eval(policy.value)
expected_execution={n:v for n,v in manifest['files'].items() if n!=EXCLUDED}
assert len(expected_execution)==manifest['file_count']-1
def identity():
    result=[]
    for name,pin in expected_execution.items():
        for base in (work,target/'source'):
            if not (base/name).is_file() or sha(base/name)!=pin:result.append(str(base/name))
    if sha(target/'frozen.zip')!=manifest['archive_sha256']:result.append('ZIP')
    if git('rev-parse','HEAD')!=manifest['head']:result.append('HEAD')
    if git('status','--porcelain'):result.append('WORKTREE')
    return result
assert not identity()
gate_tree=ast.parse((work/'scripts/linux_gate.py').read_text(encoding='utf-8'))
pack_names=[ast.literal_eval(n.value) for n in gate_tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ROUTER_PACK']
assert len(pack_names)==1 and type(pack_names[0]) is str and Path(pack_names[0]).name==pack_names[0]
pack_name=pack_names[0]
for selector in selectors:
    name,*parts=selector.split('::');path=target/'source'/name;assert path.is_file();tree=ast.parse(path.read_text(encoding='utf-8'));scope=tree.body
    for part in parts:
        found=[n for n in scope if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part];assert len(found)==1;scope=found[0].body
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            try:names=ast.literal_eval(n.args[0])
            except (ValueError,TypeError):continue
            assert 'request' not in ([v.strip() for v in names.split(',')] if isinstance(names,str) else names)
out=target/(label+'-router-result.json');log=target/(label+'-router.log');captured=target/(label+'-source-pack.tar.gz');tmp=target/(label+'-tmp')
assert not out.exists() and not log.exists() and not captured.exists() and not tmp.exists()
tmp.mkdir();stop=threading.Event();packet={}
def capture():
    while not stop.is_set():
        for staging in tmp.glob('linux-gate-router-*'):
            p=staging/pack_name
            try:
                if not p.is_file() or not 0<p.stat().st_size<=64*1024*1024:continue
                raw=p.read_bytes()
                with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
                    rows={};count=0
                    for member in archive.getmembers():
                        if member.name.startswith('work/') and member.isfile():
                            count+=1;stream=archive.extractfile(member);assert stream is not None
                            rows[member.name.removeprefix('work/')]=hashlib.sha256(stream.read()).hexdigest()
                    if count!=len(rows) or rows!=expected_execution:continue
                    job=archive.extractfile('job.json');assert job is not None;document=json.loads(job.read())
                    assert document['files']==len(expected_execution) and document['args']==selectors
                captured.write_bytes(raw)
                packet.update(verified=True,sha256=sha(captured),files=count,job=document)
                return
            except (OSError,EOFError,tarfile.TarError,ValueError):continue
        stop.wait(0.05)
env=os.environ.copy()
for name in ('TMPDIR','TEMP','TMP'):env[name]=str(tmp)
command=[sys.executable,'-I','-B',str(work/'scripts/linux_gate.py'),'router-pytest','--leg','B','--label',label,'--',*selectors]
wrapper=sha(Path(__file__));record={k:v for k,v in manifest.items() if k!='files'};record.update(state='RUNNING',qualified=False,phase_closed=False,execution_projection_excludes={EXCLUDED:'pinned official secret-name policy; body never read or copied'},full_image_bootstrap_acceptance=False,expected_execution_file_count=len(expected_execution),label=label,argv=command,wrapper_sha256=wrapper,transport='Official CLI unchanged; capture its completed pack from task-only TEMP before automatic cleanup. No gate/test/result/source hooks.')
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'state':'RUNNING_ROUTER','label':label,'source':manifest['head'],'files':manifest['file_count']}),flush=True)
thread=threading.Thread(target=capture,daemon=True);thread.start();started=time.perf_counter()
try:
    with log.open('w',encoding='utf-8') as stream:completed=subprocess.run(command,cwd=work,env=env,stdout=stream,stderr=subprocess.STDOUT,check=False)
finally:stop.set();thread.join(timeout=5)
after=identity();runs=sorted((work/'.cache/linux-gate'/label).glob('run-*/summary.json'));summary=json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
held=bool(packet.get('verified') and captured.is_file() and sha(captured)==packet['sha256'])
qualified=completed.returncode==0 and not after and wrapper==sha(Path(__file__)) and held and summary.get('verdict')=='GREEN' and summary.get('machine')=='aarch64' and summary.get('python')=='3.14.8' and summary.get('router',{}).get('removed') is True
record.update(state='QUALIFIED_OLD_START_DATA_PROFILE_POLICY_PROJECTION_ONLY' if qualified else 'RED_OR_UNQUALIFIED',qualified=qualified,exit=completed.returncode,seconds=time.perf_counter()-started,after=after,summary=summary,pack_exact_policy_execution_projection=held,pack_exact_full_Git_tree=False,packet=packet,log_sha256=sha(log))
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:record[k] for k in ('state','qualified','exit','seconds','log_sha256')}),flush=True);print(log.read_text(encoding='utf-8')[-4000:],flush=True)
raise SystemExit(0 if qualified else 1)
