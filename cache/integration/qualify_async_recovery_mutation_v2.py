from pathlib import Path
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
checks=[]
for path in (W/'tests/hardening/h5/rows').glob('*.json'):
    for row in json.loads(path.read_text(encoding='utf-8')):
        if row['kind'] not in ('RUN','EQUIVALENT'):
            continue
        relative=Path(*row['module'].split('.')).with_suffix('.py')
        candidates=[p for p in (W/'src'/relative,W/relative) if p.is_file()]
        assert len(candidates)==1,(row['id'],candidates)
        source=candidates[0]
        checks.append({'id':row['id'],'count':source.read_text(encoding='utf-8').count(row['anchor'])})
old=json.loads(subprocess.check_output(['git','show','516f62fc7:tests/hardening/h5/rows/exec.json'],cwd=W))
new=json.loads((W/'tests/hardening/h5/rows/exec.json').read_text(encoding='utf-8'))
assert len(old)==len(new)
assert all(a==b for a,b in zip(old,new) if a['id'] not in ('M5-04','E14R-R12'))
prior_e14=next(x for x in old if x['id']=='E14R-R12')
next_e14=next(x for x in new if x['id']=='E14R-R12')
assert {k:v for k,v in prior_e14.items() if k!='anchor'}=={k:v for k,v in next_e14.items() if k!='anchor'}
assert next_e14['anchor']==prior_e14['anchor'].replace('return self._released(', 'return await self._released(')
row=next(x for x in new if x['id']=='M5-04')
guard='        if self._submitted:\n            raise ExecEngineError("EXEC_RESUME_AFTER_SUBMIT")\n'
assert row['anchor'].count(guard)==2
assert row['replacement']==row['anchor'].replace(guard,'')
data={'checks':checks,'other_rows_exact':True,'payload_exact_two_guards_only':True,'prior_preparation':'v1 typed catalogue KeyError before native; actual row independently requalified; two inline qualification syntax errors ran no source or native'}
prior=Q/'RECOVERY_ANCHOR_PREFLIGHT_V2.json'
if prior.exists():
    import hashlib
    retained=Q/('RECOVERY_ANCHOR_PREFLIGHT_RETAINED_'+hashlib.sha256(prior.read_bytes()).hexdigest()+'.json')
    if not retained.exists():retained.write_bytes(prior.read_bytes())
prior.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(len(checks),[x for x in checks if x['count']!=1])
assert len(checks)==222 and all(x['count']==1 for x in checks)
