import hashlib,json,os,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');O=pathlib.Path(__file__).parent
temp=O/'host-temp-exact';temp.mkdir(exist_ok=False);env=os.environ.copy()
for name in ('TEMP','TMP','TMPDIR'):env[name]=str(temp)
paths=['src/trader/sys/control/authority.py','tests/unit/control/test_authority_lifetime.py'];before={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
argv=['--capture=sys','-q','-o','addopts=','-o','cache_dir='+(O/'host-pytest-cache-exact').as_posix(),'tests/unit/control/test_authority_lifetime.py']
script='import pathlib,sys; w=pathlib.Path('+repr(W.as_posix())+'); sys.path[:0]=[(w/"src").as_posix(),w.as_posix()]; import trader.sys.control.authority as a; assert pathlib.Path(a.__file__).resolve()==(w/"src/trader/sys/control/authority.py").resolve(); print("EXACT_DATA_SOURCE",a.__file__); import pytest; raise SystemExit(pytest.main('+repr(argv)+'))'
command=[str(B/'.venv/Scripts/python.exe'),'-I','-B','-c',script]
r=subprocess.run(command,cwd=W,env=env,capture_output=True);raw=r.stdout+r.stderr;(O/'HOST-DATA-EXACT.log').write_bytes(raw)
after={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths};assert before==after
(O/'HOST-DATA-EXACT.json').write_text(json.dumps({'exit':r.returncode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'source_pins_before_after':before,'source_identity_held':True,'prior10wrongeditableimport_failures':'UNQUALIFIED host harness, canonical editable source loaded; prior result kept','platform':'Windows pure DATA/threads only, NOT native Linux or gate acceptance','normal_module_search_paths':[str(W/'src'),str(W)],'pytest_args':argv},indent=2),encoding='utf-8');print('HOST EXACT DATA',r.returncode,raw.decode('utf-8',errors='replace')[-6500:],flush=True)
raise SystemExit(r.returncode)
