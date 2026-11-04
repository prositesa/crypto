from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=root/'.claude/worktrees/wf_9d669769-6a3-9'
packet=root/'.cache/p6-full-closure/p6-worker-parent-death-20261104'
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='e3de93d0d4d7e7c97c9d1146ce5f5ff06deab4d8'
helper=work/'deploy/router/brain_spawn_helper.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()==ready['base_cas']['helper_sha256']
subprocess.run(['git','switch','-c','codex/p6-worker-parent-death'],cwd=work,check=True)
name='tests/unit/deploy/test_brain_worker_parent_death.py'
assert not (work/name).exists()
data=(packet/'files'/name).read_bytes()
assert hashlib.sha256(data).hexdigest()==ready['files'][name]
(work/name).write_bytes(data)
out=packet/'root-adoption'
out.mkdir(exist_ok=False)
python=str(root/'.venv/Scripts/python.exe')
checks=[]
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result=subprocess.run([python,'-I','-m',*mode,name],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof={'adopted':'60f44aa0/test308+metadatafinalunmeasured','helper_byte_exact':True,'helper_sha256':ready['base_cas']['helper_sha256'],'checks':checks,'native':'NEXT4realUID1000fork/prctl/pidfd/reapcontrols','scope':'Directworker-guardonly, nofullRootspawn/PTY/UIDdrop/SF1/IMAGE/P0proof','phase_closed':False}
(out/'ADOPTION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks),checks
coord=work/'docs/HANDOFF.md'
text=(root/'docs/HANDOFF.md').read_text(encoding='utf-8')
lines=text.splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith('- **P6 actual connection-worker parent-death guard kernel checks CLAIM ')]
assert len(matches)==1
lines[matches[0]]='- **P6 actual worker parent-death kernel controls CURRENT (ROOT01a187fc / win-naji):** Adopted60f44test589fe/308lines oncurrentP6e3/upstreamdependency; actualhelpercd242fbyteexact/productionunchanged. FourrealUID1000isolatedfork/prctl/parentdeath/pidfd/rawstatus/reapingcases; beforeguarddeath/afterguard-beforepidfd/wrong-parent/alive. Scopedstatic3GREEN/currentnative4NEXT; no fakeprctl/getppid/Rootmetadata. Parenttestcoordinatorstateisolated/ONLYownPIDs/pidfds/FDs cleanedfinally. FullRootbirth/spawnPTY/UIDdrop/caps/SF1/installedIMAGE/P0/phase stillOPEN; finalactualCORE400/SAMEreview/gates/main required.'
coord.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',name],cwd=work,check=True)
subprocess.run(['git','commit','-m','test(deploy): exercise actual worker parent-death kernel guards'],cwd=work,check=True)
proof['head']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
(out/'ADOPTION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
