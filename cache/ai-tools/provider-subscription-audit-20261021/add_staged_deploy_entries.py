"""Add only the reviewed script and exact official wheel in dependency order."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
path=root.parents[2]/'.cache/sync-router/manifest.json'
original=(root/'router-manifest-before-dsh.json').read_bytes()
assert path.read_bytes()==original, 'Preserve concurrent manifest edits'
assert hashlib.sha256((root/'independent-v3-runtime-result-review.json').read_bytes()).hexdigest()=='fb6154ba98d3d38ed59ace2ba40b741360ce6e1a29a77c944a24477b064fcd97'
assert json.loads((root/'adoption-v3-receipt.json').read_text())['status']=='adopted v3'
expected=json.loads((root/'adoption-v3-receipt.json').read_text())['files']
for name,sha in expected.items():assert hashlib.sha256((root/name).read_bytes()).hexdigest()==sha
precopy=[json.loads(p.read_text()) for p in root.glob('precopy-*.json')]
assert any(p['exit']==0 and p['source_test_pins']==expected for p in precopy)
name='deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl'
test={'cwd':'cache/ai-tools/provider-subscription-audit-20261021',
      'argv':['{python}','-I','-S','-B','validate_staged_deploy_inputs.py']}
script='/home/trader/ai-setup/install_verified_dsh.py'
entries=[{'name':'dsh_runtime_verified_rc2',
          'src':'cache/ai-tools/provider-subscription-audit-20261021/install_verified_dsh.py',
          'dst':script,'mode':'0644','test':test,
          'after':['/usr/local/bin/python3','-I','-S',script,'--self-check'],'restart':None},
         {'name':'dsh_runtime_verified_rc2_wheel',
          'src':'cache/ai-tools/dsh-account-router-20261021/'+name,
          'dst':'/home/trader/ai-setup/'+name,'mode':'0644','test':test,
          'after':['/usr/local/bin/python3','-I','-S',script,'--install-staged'],'restart':None}]
document=json.loads(original)
document['entries'].extend(entries)
assert document['entries'][:-2]==json.loads(original)['entries']
encoded=(json.dumps(document,indent=1,ensure_ascii=False)+'\n').encode()
receipt={'status':'Two reviewed entries ready in dependency order','entries':entries,
         'all_prior_entries_and_settings_preserved':True,'manifest_sha256':hashlib.sha256(encoded).hexdigest(),
         'wheel_is_public_pinned_downloadable_artifact_not_sync_state_mirrored':True,
         'copy_timeout_seconds':120,'installer_timeout_seconds':90,'account_actions':0}
target=root/'router-staged-two-entry-manifest.json'
assert not target.exists()
path.write_bytes(encoded)
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
