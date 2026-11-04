from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet=root/'.cache/p6-full-closure/sync-incremental-performance-20261104'
out=packet/'root-baseline'
out.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git',*args],cwd=work)
assert git('status','--porcelain')==b''
assert git('rev-parse','HEAD').decode().strip()=='1b408bcfef6d9fe92d3b4f4725b31f8a9512499b'
subprocess.run(['git','switch','-c','codex/sync-incremental-state-baseline','main'],cwd=work,check=True)
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
for name,info in ready['files'].items():
    assert hashlib.sha256((work/name).read_bytes()).hexdigest()==info['before_sha256'],name
    (out/('before-'+Path(name).name)).write_bytes((work/name).read_bytes())
name='tests/unit/scaffold/test_sync_state.py'
data=(packet/'files'/name).read_bytes()
assert hashlib.sha256(data).hexdigest()==ready['files'][name]['after_sha256']
(work/name).write_bytes(data)
path=work/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
entry='\n- **SYNC incremental causal baseline (ROOT01a187fc / win-naji):** Originalproduction58d7b0e5 retained; ONLY four new regressioncases adopted(test2d73dceb) beforecandidate. ActualhermeticGit asserts ONEcheckpointread, scanallacceptedbodies/no reimportexisting/dedupnewbody, andlookupfailurestopsbeforecheckpoint/import. Native/WindowscausalrunNEXT; no existingpass replay/no fixedsyncclaim. OriginalalltestsAST unchanged.\n'
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+entry,1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',name],cwd=work,check=True)
subprocess.run(['git','commit','-m','test(sync): capture repeated checkpoint decoding and blob imports'],cwd=work,check=True)
print(git('rev-parse','HEAD').decode().strip())
