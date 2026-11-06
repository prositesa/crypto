import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO').resolve()
tree=Path(sys.argv[1]).resolve()
label=sys.argv[2]
assert tree == Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO').resolve() and label.replace('-','').isalnum()
out=root/'.cache/continuation-20261024/linux-archives'/label
assert not out.exists()
out.mkdir(parents=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
archive=out/'source.zip'
subprocess.run(['git','archive','--format=zip','--output='+str(archive),head],cwd=tree,check=True)
source=out/'source'
source.mkdir()
pins={}
with zipfile.ZipFile(archive) as z:
    for item in z.infolist():
        name=item.filename
        assert not name.startswith('/') and '..' not in Path(name).parts
        path=source/name
        if item.is_dir():
            path.mkdir(parents=True,exist_ok=True)
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            data=z.read(item)
            path.write_bytes(data)
            pins[name]=hashlib.sha256(data).hexdigest()
record={'head':head,'files':pins,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
(out/'manifest.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({'head':head,'files':len(pins),'out':str(out),'archive_sha256':record['archive_sha256']}),flush=True)
