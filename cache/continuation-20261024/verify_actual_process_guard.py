from pathlib import Path
import hashlib
import json
import subprocess
import sys
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
expected = '0ea3876faffcd58b4739265ba730df72c8503571'
out = root/'.cache/continuation-20261024/linux-archives/L6-PROCESS-GUARD-SOURCE'
assert not out.exists()
out.mkdir(parents=True)
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert git('rev-parse','HEAD') == expected
assert not git('status','--porcelain')
archive = out/'source.zip'
subprocess.run(['git','-c','core.fsmonitor=false','archive','--format=zip','--output='+str(archive),expected],cwd=tree,check=True)
source = out/'source'
source.mkdir()
pins = {}
with zipfile.ZipFile(archive) as z:
    for item in z.infolist():
        name = item.filename
        assert not name.startswith('/') and '..' not in Path(name).parts
        p = source/name
        if item.is_dir():
            p.mkdir(parents=True,exist_ok=True)
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            data = z.read(item)
            p.write_bytes(data)
            pins[name] = hashlib.sha256(data).hexdigest()
manifest = {'head':expected,'files':pins,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8',newline='\n')
command = [str(root/'.venv/Scripts/python.exe'),'-I','-m','mypy','--platform','linux','--cache-dir',str(out/'mypy-cache'),'src/trader/admin/vault/process_guard.py','tests/unit/vault/test_process_guard.py']
done = subprocess.run(command,cwd=tree,capture_output=True,text=True,encoding='utf-8')
log = done.stdout+done.stderr
(out/'actual-worktree-mypy.log').write_text(log,encoding='utf-8',newline='\n')
assert git('rev-parse','HEAD') == expected
assert all(hashlib.sha256((tree/p).read_bytes()).hexdigest()==v for p,v in pins.items())
result = {'head':expected,'files':len(pins),'out':str(out),'archive_sha256':manifest['archive_sha256'],'actual_worktree_mypy_exit':done.returncode,'mypy_log_sha256':hashlib.sha256((out/'actual-worktree-mypy.log').read_bytes()).hexdigest()}
(out/'static-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
print(log,flush=True)
raise SystemExit(done.returncode)
