"""Pinned committed source; scoped Linux only, with no logs written to its top level."""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path(sys.argv[1]).resolve()
label=sys.argv[2]
assert tree.is_relative_to(root)
assert label.replace('-','').isalnum()
out=root/'.cache/continuation-20261024/linux-archives'/label
assert not out.exists()
out.mkdir(parents=True)
archive=out/'source.zip'
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
subprocess.run(['git','archive','--format=zip','--output='+str(archive),head],cwd=tree,check=True)
source=out/'source'
source.mkdir()
pins={}
with zipfile.ZipFile(archive) as bundle:
    for entry in bundle.infolist():
        assert not entry.filename.startswith('/') and '..' not in Path(entry.filename).parts
        path=source/entry.filename
        if entry.is_dir():
            path.mkdir(parents=True,exist_ok=True)
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            data=bundle.read(entry)
            path.write_bytes(data)
            pins[entry.filename]=hashlib.sha256(data).hexdigest()
command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest',
         '--leg','B','--label',label,'--',*sys.argv[3:]]
(out/'manifest.json').write_text(json.dumps({'head':head,'files':pins,'command':command,
    'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()},indent=2),encoding='utf-8')
print('Pinned',len(pins),'committed files at',head,'; Linux',label,flush=True)
log=out/'run.log'
with log.open('w',encoding='utf-8') as handle:
    done=subprocess.run(command,cwd=source,stdout=handle,stderr=subprocess.STDOUT)
unchanged=all(hashlib.sha256((source/name).read_bytes()).hexdigest()==sha for name,sha in pins.items())
record={'exit':done.returncode,'unchanged':unchanged,'head':head,
        'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()}
(out/'result.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps(record),flush=True)
print(log.read_text(encoding='utf-8')[-9000:])
raise SystemExit(done.returncode)
