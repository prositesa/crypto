"""Keep reviewed bytes; give the staged installer its own v3 publication target."""
import hashlib
import json
from pathlib import Path
root=Path(__file__).resolve().parent
path=root.parents[2]/'.cache/sync-router/manifest.json'
before=path.read_bytes()
document=json.loads(before)
original=json.loads((root/'router-manifest-before-dsh.json').read_bytes())
old=json.loads((root/'router-staged-two-entry-manifest.json').read_text())['entries']
assert document['entries']==original['entries']+old
assert {k:v for k,v in document.items() if k!='entries'}=={k:v for k,v in original.items() if k!='entries'}
source=old[0]['dst'];target='/home/trader/ai-setup/install_verified_dsh_v3.py'
new=json.loads(json.dumps(old))
new[0]['name']='dsh_runtime_verified_rc2_installer_v3'
new[0]['dst']=target
new[0]['after']=[target if item==source else item for item in new[0]['after']]
new[1]['after']=[target if item==source else item for item in new[1]['after']]
document['entries']=original['entries']+new
encoded=(json.dumps(document,indent=1,ensure_ascii=False)+'\n').encode()
receipt=root/'router-staged-versioned-target-manifest.json'
assert not receipt.exists()
path.write_bytes(encoded)
receipt.write_text(json.dumps({'action':'Use a distinct v3 script destination/name; no source/limits/old-entry changes',
                              'reason':'Previous staged after saw missing generic installer while later readback found exact source; cause unproved',
                              'prior_staged_manifest_sha256':hashlib.sha256(before).hexdigest(),
                              'manifest_sha256':hashlib.sha256(encoded).hexdigest(),'entries':new,
                              'all_original_entries_settings_preserved':True},indent=2)+'\n')
print(json.dumps({'new_installer_entry':new[0]['name'],'dst':target,'sha256':hashlib.sha256(encoded).hexdigest()},indent=2))
