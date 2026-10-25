from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024/linux-runtime-reconciliation/opaque-layer-test-correction'
ready=base/'source-ready.json'
assert hashlib.sha256(ready.read_bytes()).hexdigest()=='64bd89b7ca2ed9f64f430c61b47f2cc41bf666aa4b0bdebe7588311b2d759138'
record=json.loads(ready.read_text())
name='tests/unit/vault/test_authenticated_payload.py'
data=(base/'source'/name).read_bytes()
assert hashlib.sha256(data).hexdigest()=='29dee3ca4478575bcc328f1dd25a1034ea31eadeec851aadd857482d540ff4f0'
old=b'("make_index", "decode_index", "open_entry")'
new=b'("make_index", "decode_index", "open_entry_record")'
assert data.count(old)==1
data=data.replace(old,new,1)
out=base/'v2'
assert not out.exists()
p=out/'source'/name
p.parent.mkdir(parents=True)
p.write_bytes(data)
checks={}
for args,key in [(['check'],'Ruff'),(['format','--check'],'format')]:
    done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-I','-m','ruff',*args,'--stdin-filename',name,'-'],input=data,cwd=tree,capture_output=True)
    (out/(key+'.log')).write_bytes(done.stdout+done.stderr)
    checks[key]=done.returncode
assert set(checks.values())=={0},checks
record['cache_source']=str(out/'source')
record['files'][name]=hashlib.sha256(data).hexdigest()
record['checks']=checks
record['v1_source_ready_sha256']=hashlib.sha256(ready.read_bytes()).hexdigest()
record['peer_v1_finding']='Poison target must use actual consolidated native symbol open_entry_record; v1 open_entry did not exist. Fixed exactly one literal before native; v1 retained.'
(out/'source-ready.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'source_ready':str(out/'source-ready.json'),'sha256':hashlib.sha256((out/'source-ready.json').read_bytes()).hexdigest(),'file_sha256':record['files'][name],'checks':checks}),flush=True)