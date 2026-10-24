from pathlib import Path
import hashlib
import json
import subprocess
import sys
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
label,expected = sys.argv[1:3]
assert label.replace('-','').isalnum() and len(expected)==40
out = root/'.cache/continuation-20261024/linux-archives'/label
assert not out.exists()
out.mkdir(parents=True)
def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert git('rev-parse','HEAD') == expected
assert not git('status','--porcelain')
archive = out/'source.zip'
subprocess.run(['git','-c','core.fsmonitor=false','archive','--format=zip','--output='+str(archive),expected],cwd=tree,check=True)
source = out/'source'
source.mkdir()
pins = {}
normalizations = []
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
            original = (tree/name).read_bytes()
            if original != data:
                assert name == 'tests/fixtures/vault/linux_vault_v1.json'
                assert hashlib.sha256(original).hexdigest() == 'dd445f21883c95a05dfbaccf79b2dd11e0b73e6174cdac24a9e95571747c675b'
                assert original.replace(b'\r\n',b'\n') == data
                assert json.loads(original) == json.loads(data)
                (out/'public-kat.before-git-lf.json').write_bytes(original)
                (tree/name).write_bytes(data)
                normalizations.append({'path':name,'before':hashlib.sha256(original).hexdigest(),'git_lf':hashlib.sha256(data).hexdigest(),'only_CRLF_to_LF':True,'JSON_data_exact':True})
            p.write_bytes(data)
            pins[name] = hashlib.sha256(data).hexdigest()
assert not git('status','--porcelain')
assert git('rev-parse','HEAD') == expected
record = {'head':expected,'files':pins,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'line_ending_qualifications':normalizations}
(out/'manifest.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'head':expected,'files':len(pins),'out':str(out),'archive_sha256':record['archive_sha256'],'line_ending_qualifications':normalizations}),flush=True)
