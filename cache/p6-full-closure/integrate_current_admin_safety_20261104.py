from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO')
cache = root / '.cache/p6-full-closure/p5-safety-admin-binding-20261104'
out = cache / 'current-native-admin-union'
out.mkdir(exist_ok=False)

def git(*args):
    return subprocess.check_output(['git',*args],cwd=work)

assert git('status','--porcelain') == b''
assert git('rev-parse','--short=9','HEAD').decode().strip() == '21eeb93f1'
subprocess.run(['git','switch','-c','codex/p5-safety-admin-current'],cwd=work,check=True)
before = git('rev-parse','HEAD').decode().strip()
incoming = '1b408bcfef6d9fe92d3b4f4725b31f8a9512499b'
merged = subprocess.run(['git','merge','--no-edit',incoming],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
(out/'merge.log').write_text(merged.stdout+merged.stderr,encoding='utf-8')
if merged.returncode:
    conflicts = git('diff','--name-only','--diff-filter=U').decode().splitlines()
    assert conflicts == ['docs/HANDOFF.md'], conflicts
    (out/'conflicted-HANDOFF.txt').write_bytes((work/'docs/HANDOFF.md').read_bytes())
    for stage in (1,2,3):
        (out/f'HANDOFF-stage-{stage}.txt').write_bytes(git('show',f':{stage}:docs/HANDOFF.md'))
    latest = subprocess.check_output(['git','show','main:docs/HANDOFF.md'],cwd=root)
    (work/'docs/HANDOFF.md').write_bytes(latest)
    subprocess.run(['git','add','docs/HANDOFF.md'],cwd=work,check=True)
    subprocess.run(['git','commit','--no-edit'],cwd=work,check=True)
union = git('rev-parse','HEAD').decode().strip()
assert git('rev-list','--parents','-n','1','HEAD').decode().split()[1:] == [before,incoming]
packet = cache/'shutdown-owner-revision-v2/admin-binding-goal'
ready = json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
adopted = {}
for name, info in ready['files'].items():
    if info['dependency_snapshot_only']:
        assert name == 'src/trader/sys/service/server.py'
        assert hashlib.sha256((work/name).read_bytes()).hexdigest() == '023e6b0af37a54be7b7cb3e18a03fb148d6a4412374b8109beb7c21f818029b4'
        continue
    path = work/name
    if info['before_sha256'] is None:
        assert not path.exists(), name
    else:
        old = path.read_bytes()
        assert hashlib.sha256(old).hexdigest() == info['before_sha256'], name
        (out/('before-'+Path(name).name)).write_bytes(old)
    data = (packet/'files'/name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == info['sha256'], name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
    adopted[name] = info['sha256']
assert hashlib.sha256((work/'src/trader/sys/service/safety_runtime.py').read_bytes()).hexdigest() == '5d9001cdd6e824d1d5429f431b1ef9c1e86b603fe34f9afc541202ace96737d1'
checks=[]
python=str(root/'.venv/Scripts/python.exe')
names=list(adopted)+['src/trader/sys/service/server.py','src/trader/sys/service/safety_runtime.py','tests/unit/service/test_core_shutdown_owner.py']
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result=subprocess.run([python,'-I','-m',*mode,*names],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof={'before_core':before,'incoming_safety':incoming,'ordinary_union':union,'adopted_goalB':adopted,'server21_before_callback_remedy_preserved':True,'Safety1b_immutable_pins':True,'checks':checks,'native':'NEXT: actual combined current inputs, no prior whole source transfer','phase_closed':False}
(out/'CURRENT-UNION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks), checks
path=work/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
entry='\n- **P5 E17 current actual Admin/Safety binding (ROOT01a187fc / win-naji):** Ordinaryunion exactCore21e +Safety1b/Kernel29b/EJ0fa; adopt cachedGoalB25010 actualproductionFactory sameStore+settings/fixedexistingSafety/SAMEAuthorityread/serverownedshutdown. Server21before-callbackerroronce remedy retained, GoalB server snapshot NOT overwritten. Scopedstatic3GREEN; original5Core/11Safety/81old passes not blankettransferred to newcurrentunion. NEXT actualnewbinding8+oldfixture1+Core6+Safety11/affectedservice+architecture on x86/router; finaldependencyorder/SIZE/SAMEreview/fullgates/phaseOPEN.\n'
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+entry,1)
old='| P5 E17 actual safety Admin service binding |'
rows=text.splitlines()
for index,row in enumerate(rows):
    if row.startswith(old):
        rows[index]='| P5 E17 actual safety Admin service binding | ROOT01a187fc / win-naji; codex/p5-safety-admin-current | AdoptedGoalB25010 on exactCore21+Safety1b/Kernel29/EJ0fa; static3GREEN; newnative binding+changedbeforecase+affectedservice/architectureNEXT; finalSIZE/SAMEreview/fullgates/main/phaseOPEN. |'
text='\n'.join(rows)+'\n'
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*adopted],cwd=work,check=True)
subprocess.run(['git','commit','-m','feat(service): bind actual safety lifetime to production admin server'],cwd=work,check=True)
print(json.dumps(proof))
