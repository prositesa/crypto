from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=root/'.claude/worktrees/wf_9d669769-6a3-9'
packet=root/'.cache/p6-full-closure/p6-current-safety-owner-integration-20261104'
out=packet/'root-actual-upstream-union'
out.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git',*args],cwd=work)
assert git('status','--porcelain')==b''
before=git('rev-parse','HEAD').decode().strip()
assert before=='2cf058279748e0244362ff025ff6858853e6fea6'
assert git('branch','--show-current').decode().strip()=='claude/p6-attestd-runkinds'
incoming='733450c2e6f7bd325ae1fa90551aac3aa71caa5f'
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
result=subprocess.run(['git','merge','--no-commit','--no-edit',incoming],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
(out/'ordinary-merge.log').write_text(result.stdout+result.stderr,encoding='utf-8')
unmerged=git('diff','--name-only','--diff-filter=U').decode().splitlines()
allowed={'docs/HANDOFF.md','src/trader/sys/service/app.py','src/trader/sys/service/server.py'}
for name in unmerged:
    folder=out/'conflicts'/name
    folder.parent.mkdir(parents=True,exist_ok=True)
    folder.write_bytes((work/name).read_bytes())
    for stage in (1,2,3):
        raw=git('show',f':{stage}:{name}')
        (folder.parent/(folder.name+f'.stage{stage}')).write_bytes(raw)
assert set(unmerged).issubset(allowed),unmerged
assert git('rev-parse','MERGE_HEAD').decode().strip()==incoming
for name,info in ready['files'].items():
    path=work/name
    if info.get('before_absent'):
        assert not path.exists(),name
    else:
        assert hashlib.sha256(git('show',before+':'+name)).hexdigest()==info['before_P6_sha256'],name
        assert hashlib.sha256(git('show',incoming+':'+name)).hexdigest()==info['P5_reference_sha256'],name
    data=(packet/'files'/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==info['sha256'],name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
coord=work/'docs/HANDOFF.md'
latest=(root/'docs/HANDOFF.md').read_bytes()
text=latest.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **P6 current actual Brain/Core Safety union (ROOT01a187fc / win-naji):** OrdinarysamePR48union2cf+P5source733 preservedbothparents/alloriginalconflicts3stages; adopt15792actualapp/server+new2normal/canceltest. EntireBrainServer/_start_brainASTunchanged; CoreexactBrainlegacyclose branch preservesuninitialized-inheritedfields contract. before_disposal retainedinsideONECoretask closesBrainbeforeSafety/EJ thenborrowedStore/Hub/vaulttail. Actualsource/code-tests280/staticNEXT; readonlyoverlayevidence notblankettransferred. OldP6paired15fixtures+currentowner2passes retainedowninputsONLY; changedapp/server/upstreampackage/currentnew2+affectedlifecycles/architecture/native/SAMEreview/SIZE/gates/P0OPEN.\n',1)
coord.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*ready['files']],cwd=work,check=True)
assert not git('diff','--name-only','--diff-filter=U').strip()
python=str(root/'.venv/Scripts/python.exe')
checks=[]
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    checked=subprocess.run([python,'-I','-m',*mode,*ready['files']],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(checked.stdout+checked.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':checked.returncode})
    if checked.returncode:
        break
proof={'before':before,'incoming':incoming,'conflicts_preserved':unmerged,'adopted_packet':'15792eed','checks':checks,'native':'NEXT; alloldinput-dependentpasses retainedonlyownsource','phase_closed':False}
(out/'UNION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks),checks
subprocess.run(['git','commit','-m','Merge current safety owners into actual Phase6 service lifecycle'],cwd=work,check=True)
head=git('rev-parse','HEAD').decode().strip()
assert git('rev-list','--parents','-n','1','HEAD').decode().split()[1:]==[before,incoming]
proof['head']=head
(out/'UNION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
