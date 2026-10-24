"""Read-only final five-test UTF-8 correction check; frozen source is never edited."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).with_name('format-key-candidate')
LOG=OUT/'proof/static-final-delta'
LOG.mkdir(exist_ok=True)
names=['test_subkeys.py','test_index_codec.py','test_file_composition.py','test_entry_payload.py','test_authenticated_payload.py']
rows=[]
for name in names:
    rel='tests/unit/vault/'+name
    p=OUT/'source'/rel
    raw=p.read_bytes()
    pin=hashlib.sha256(raw).hexdigest()
    for tool,args in [('ruff',['check','--output-format','json']),('format',['format','--check'])]:
        command=[str(ROOT/'.venv/Scripts/python.exe'),'-I','-m','ruff',*args,'--stdin-filename',rel,'-']
        r=subprocess.run(command,input=raw,cwd=ROOT,capture_output=True)
        (LOG/(name+'.'+tool+'.stdout')).write_bytes(r.stdout)
        (LOG/(name+'.'+tool+'.stderr')).write_bytes(r.stderr)
        rows.append({'path':rel,'tool':tool,'returncode':r.returncode,'source_sha256':pin})
        assert r.returncode==0,(name,tool,r.stdout,r.stderr)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==pin
receipt={'status':'FINAL_UTF8_LITERAL_RESTORATION_DELTA_RUFF_AND_FORMAT_GREEN','rows':rows,'original_test_literals_restored_by_inverse_AST_not_weakened':True,'production_edits':0,'functional_native':0,'note':'Prior logical-path Ruff11 retained for other6files; final5changed UTF8 literals rechecked only. ActualWT mypy pending. First cache-context11typeRED retained, never greenclaimed.'}
(LOG/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(LOG/'receipt.json'),'sha256':hashlib.sha256((LOG/'receipt.json').read_bytes()).hexdigest(),'checks':len(rows)}))
