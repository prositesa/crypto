"""Withdraw own unsuccessful installer retry only; leave unrelated deploys untouched."""
import json
from pathlib import Path
root=Path(__file__).resolve().parent
path=root.parents[2]/'.cache/sync-router/manifest.json'
before=path.read_bytes()
document=json.loads(before)
rearm=json.loads((root/'router-manifest-no-site-rearm.json').read_text())
own=[item for item in document['entries'] if item['name']==rearm['entry']['name']]
assert own==[rearm['entry']], 'Preserve concurrent own-entry change'
document['entries']=[item for item in document['entries'] if item['name']!=rearm['entry']['name']]
original=(root/'router-manifest-before-dsh.json').read_bytes()
assert document==json.loads(original), 'Preserve unrelated changes'
receipt=root/'own-no-site-autodeploy-withdrawal.json'
assert not receipt.exists()
path.write_bytes(original)
receipt.write_text(json.dumps({'status':'withdrawn own entry only',
                              'reason':'Actual -S install returned DeadlineExpired; no accepted install',
                              'all_prior_manifest_bytes_exact':True,
                              'source_and_failed_receipts_preserved':True},indent=2)+'\n')
print('Own unsuccessful installer entry withdrawn; original manifest bytes restored.')
