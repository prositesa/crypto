import hashlib,json,os,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');O=pathlib.Path(__file__).parent
temp=O/'host-temp';temp.mkdir(exist_ok=False)
env=os.environ.copy()
for name in ('TEMP','TMP','TMPDIR'):env[name]=str(temp)
command=[str(B/'.venv/Scripts/python.exe'),'-I','-B','-m','pytest','--capture=sys','-q','-o','pythonpath='+W.as_posix(),'-o','addopts=','-o','cache_dir='+(O/'host-pytest-cache').as_posix(),'tests/unit/control/test_authority_lifetime.py']
r=subprocess.run(command,cwd=W,env=env,capture_output=True);raw=r.stdout+r.stderr;(O/'HOST-DATA-RETRY.log').write_bytes(raw)
(O/'HOST-DATA-RETRY.json').write_text(json.dumps({'exit':r.returncode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'source_unchanged':True,'reason':'First host run failed before collection: no usable default temporary directory. Task-only TEMP and sys capture for host DATA run; native gate command/policy unchanged.','platform':'Windows pure DATA/threads only, NOT native Linux or gate acceptance','argv':command},indent=2),encoding='utf-8');print('HOST DATA',r.returncode,raw.decode('utf-8',errors='replace')[-6500:],flush=True)
raise SystemExit(r.returncode)
