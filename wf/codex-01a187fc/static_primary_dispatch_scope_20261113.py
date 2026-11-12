from pathlib import Path
import ast
import difflib
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';E=R/'.cache/claude-85437152/p5-primary-receiver/dispatch-owner-repair-faec-v1'
proof=json.loads((E/'PREPARATION.json').read_text(encoding='utf-8'));names=list(proof['paths']);results=[];env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
prior_path=E/'STATIC_STYLE.json'
prior={row['path']:row for row in json.loads(prior_path.read_text(encoding='utf-8'))} if prior_path.exists() else {}
for name in names:
    if name in prior and prior[name]['check_exit']==0:
        results.append(prior[name]);continue
    p=E/'candidate'/name;before=p.read_bytes()
    fmt=subprocess.run([str(R/'.venv/Scripts/ruff.exe'),'format','--stdin-filename',name,'-'],input=before,cwd=W,capture_output=True)
    assert fmt.returncode==0,fmt.stderr.decode('utf-8');p.write_bytes(fmt.stdout)
    original=E/'candidate-before-format'/name;original.parent.mkdir(parents=True,exist_ok=True)
    if not original.exists():original.write_bytes(before)
    check=subprocess.run([str(R/'.venv/Scripts/ruff.exe'),'check','--stdin-filename',name,'-'],input=fmt.stdout,cwd=W,capture_output=True)
    results.append({'path':name,'format_exit':fmt.returncode,'check_exit':check.returncode,'stdout':check.stdout.decode('utf-8'),'stderr':check.stderr.decode('utf-8')})
(E/('STATIC_STYLE2.json' if prior else 'STATIC_STYLE.json')).write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8');assert all(x['check_exit']==0 for x in results),results
diff=[];pins={}
for name in names:
    before=(E/'original'/name).read_bytes();after=(E/'candidate'/name).read_bytes();assert (W/name).read_bytes()==before
    ast.parse(after);pins[name]={'before':hashlib.sha256(before).hexdigest(),'after':hashlib.sha256(after).hexdigest()}
    diff.extend(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
(E/'candidate-formatted.patch').write_bytes(''.join(diff).encode('utf-8'))
check=subprocess.run(['git','-c','core.fsmonitor=false','apply','--check',str(E/'candidate-formatted.patch')],cwd=W,env=env,capture_output=True);assert check.returncode==0,check.stderr
args=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy']
for name in names:args+=['--shadow-file',name,str(E/'candidate'/name)]
args+=names
result=subprocess.run(args,cwd=W,env=env,capture_output=True)
(E/'MYPY.json').write_text(json.dumps({'argv':args,'cwd':str(W),'exit':result.returncode,'stdout':result.stdout.decode('utf-8'),'stderr':result.stderr.decode('utf-8')},indent=2)+'\n',encoding='utf-8')
assert result.returncode==0,result.stdout.decode('utf-8')+result.stderr.decode('utf-8')
out={'status':'CACHE_SOURCE_STATIC_READY_RUNTIME_UNRUN','paths':pins,'patch_sha256':hashlib.sha256((E/'candidate-formatted.patch').read_bytes()).hexdigest(),'style_exit':0,'mypy_exit':0,'apply_check':0,'physical_changed':False}
(E/'FORMATTED_PREPARATION.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out))
