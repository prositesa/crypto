"""Cache-only raw static epochs; stdin canonical labels never import the candidate."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE, FINAL, OUT = HERE/'candidates-v1', HERE/'candidates-v2', HERE/'statics-v1-v2'
assert not FINAL.exists() and not OUT.exists()
OUT.mkdir()
ruff = str(ROOT/'.venv/Scripts/ruff.exe')
sha = lambda b: hashlib.sha256(b).hexdigest()
records = []
for index, path in enumerate(sorted(SOURCE.rglob('*.py'))):
    name = path.relative_to(SOURCE).as_posix()
    raw = path.read_bytes()
    record = {'path':name, 'v1_sha256':sha(raw), 'runs':[]}
    def command(label, args, offered):
        done = subprocess.run([ruff,*args],input=offered,capture_output=True,cwd=ROOT,timeout=45)
        for stream in ['stdout','stderr']:
            (OUT/f'{index}-{label}.{stream}').write_bytes(getattr(done,stream))
        record['runs'].append({'label':label,'args':args,'exit':done.returncode,
                             'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr)})
        return done
    command('v1-check',['check','--stdin-filename',name,'--output-format','json','-'],raw)
    command('v1-format',['format','--check','--stdin-filename',name,'-'],raw)
    imports = command('imports',['check','--select','I','--fix','--stdin-filename',name,'-'],raw)
    assert imports.returncode == 0
    fmt = command('format',['format','--stdin-filename',name,'-'],imports.stdout)
    assert fmt.returncode == 0
    dest = FINAL/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(fmt.stdout)
    record['v2_sha256'] = sha(fmt.stdout)
    checked = command('v2-check',['check','--stdin-filename',name,'--output-format','json','-'],fmt.stdout)
    command('v2-format',['format','--check','--stdin-filename',name,'-'],fmt.stdout)
    record['v2_findings'] = json.loads(checked.stdout)
    records.append(record)
(OUT/'receipt.json').write_bytes((json.dumps(records,indent=2)+'\n').encode())
print(json.dumps([{'path':r['path'],'findings':[(p['code'],p['location'],p['message']) for p in r['v2_findings']]} for r in records if r['v2_findings']],ensure_ascii=True))
