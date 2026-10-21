"""Rearm only this task's entry with stdlib-only -S after exact target readiness proof."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
path=root.parents[2]/'.cache/sync-router/manifest.json'
original=(root/'router-manifest-before-dsh.json').read_bytes()
assert path.read_bytes()==original, 'Preserve concurrent manifest edits'
assert json.loads((root/'router-no-site-ready-check.json').read_text())['exit']==0
assert hashlib.sha256((root/'install_verified_dsh.py').read_bytes()).hexdigest()=='d8add3cab479bcab78a43162c4b506b1b6eb00199aeffe8ea52b7a16e8c0984d'
entry=json.loads((root/'router-manifest-addition-receipt.json').read_text())['entry']
assert entry['after']==['/usr/local/bin/python3','-I','/home/trader/ai-setup/install_verified_dsh.py','--install']
entry['after'].insert(2,'-S')
document=json.loads(original)
document['entries'].append(entry)
encoded=(json.dumps(document,indent=1,ensure_ascii=False)+'\n').encode()
assert {k:v for k,v in document.items() if k!='entries'}=={k:v for k,v in json.loads(original).items() if k!='entries'}
assert document['entries'][:-1]==json.loads(original)['entries']
receipt={'status':'Rearmed exact reviewed source; after adds only -S to suppress global site',
         'all_prior_entries_and_settings_preserved':True,'entry':entry,
         'manifest_sha256':hashlib.sha256(encoded).hexdigest(),
         'readiness_evidence':'router-no-site-ready-check.json',
         'root_cause':'UNPROVED; no assertion that site caused previous network/exec timeouts'}
target=root/'router-manifest-no-site-rearm.json'
assert not target.exists()
path.write_bytes(encoded)
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
