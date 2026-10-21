"""Withdraw only this task's two v3 entries while replacing the short install job design."""
import hashlib
import json
from pathlib import Path
root=Path(__file__).resolve().parent
path=root.parents[2]/'.cache/sync-router/manifest.json'
before=path.read_bytes()
document=json.loads(before)
original=(root/'router-manifest-before-dsh.json').read_bytes()
base=json.loads(original)
own=json.loads((root/'router-staged-versioned-target-manifest.json').read_text())['entries']
assert document['entries']==base['entries']+own
assert {k:v for k,v in document.items() if k!='entries'}=={k:v for k,v in base.items() if k!='entries'}
target=root/'own-versioned-staged-withdrawal.json'
assert not target.exists()
path.write_bytes(original)
target.write_text(json.dumps({'reason':'Actualrouter900-job preparation after90s wheel-acquire/extract failures',
                              'all_original_manifest_bytes_restored':True,
                              'previous_manifest_sha256':hashlib.sha256(before).hexdigest(),
                              'restored_manifest_sha256':hashlib.sha256(original).hexdigest(),
                              'active_watch_not_interrupted':True,'existing_router_files_not_deleted':True},indent=2)+'\n')
print('Only own two entries withdrawn; original manifest restored exactly.')
