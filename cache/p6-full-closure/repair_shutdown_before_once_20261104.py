from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO')
out = root / '.cache/p6-full-closure/p5-safety-admin-binding-20261104/before-callback-once-repair'
out.mkdir(exist_ok=False)
names = ['src/trader/sys/service/server.py', 'tests/unit/service/test_core_shutdown_owner.py']
python = str(root / '.venv/Scripts/python.exe')
for name in names:
    original = subprocess.check_output(['git','show','HEAD:'+name], cwd=work)
    (out / ('before-' + Path(name).name)).write_bytes(original)
    current = (work/name).read_bytes()
    result = subprocess.run([python,'-I','-m','ruff','format','--no-cache','--stdin-filename',name,'-'],cwd=work,input=current,capture_output=True,check=True)
    (work/name).write_bytes(result.stdout)
checks = []
for mode in [('ruff','check','--no-cache'), ('ruff','format','--no-cache','--check'), ('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result = subprocess.run([python,'-I','-m',*mode,*names],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof = {'finding':'before callback raised before cleanup task existed, so repeated close retried it', 'repair':'Capture/clear/invoke before callback in ONE retained task before native cleanup first await; task retains same failure/debt, callbacks never retried', 'checks':checks, 'native':'NEXT: changed before/cleanup/dispose/tail4 cases plus deadline cases affected by revocation scheduling', 'original24a_native5each_and_old81x86':'retained historical source; no blanket transfer', 'files':{name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in names}, 'phase_closed':False}
(out/'REPAIR-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks), checks
path=work/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
entry='\n- **P5 E17 Core before-callback once remedy (ROOT01a187fc / win-naji):** SAMEreview found trusted before callback could raise before task creation and repeat on close. Retained task now captures/clears/invokes it BEFORE native cleanup firstawait; same error/debt retained, admission alreadystopped. New before failure case extends original cleanup/dispose/tail oracles; old24a5each+old81x86 historical, changed scheduling/failure4cases+deadlinesNEXT. Scopedstatic3GREEN; no repeatedcallback/no quiescence/readiness/phaseclaim.\n'
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+entry,1)
text=text.replace('actualRAMend-eacd-dependency/new5nativeNEXT.', 'actualRAMend-eacd-dependency/old5PASSeach; beforecallbackonce remedy/static3GREEN/currentaffectednativeNEXT.')
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*names],cwd=work,check=True)
subprocess.run(['git','commit','-m','fix(service): retain early shutdown callback failures exactly once'],cwd=work,check=True)
print(json.dumps(proof))
