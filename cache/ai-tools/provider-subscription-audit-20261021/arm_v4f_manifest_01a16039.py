"""Arm only the reviewed additive proposal after proven local lifecycle; no SSH here."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
target = root.parents[2] / '.cache/sync-router/manifest.json'
base = (root / 'router-manifest-before-dsh.json').read_bytes()
proposal = (root / 'router-v4f-proposed-manifest.json').read_bytes()
assert target.read_bytes() == base
assert hashlib.sha256(proposal).hexdigest() == '47627a64f80aba7bc5165673c9028e4bea255ebe630c889a165845ae2cbd6bc4'
peer = json.loads((root / 'v4f-proposal-precopy-peer-01a16039.json').read_text())
assert 'CLEAR' in peer['status'], peer.get('status')
assert json.loads((root / 'v4f-runtime-peer-01a16039-final.json').read_text())['status'] == 'PASS_LOCAL_STERILE_REAL_ASYNC_LIFECYCLE'
preflight = json.loads((root / 'router-v4f-before-preflight1.json').read_text())
assert preflight['exit'] == 0 and all(not value['exists'] for value in preflight['result'].values())
old, new = json.loads(base), json.loads(proposal)
assert new['entries'][:len(old['entries'])] == old['entries']
assert {k: v for k, v in old.items() if k != 'entries'} == {k: v for k, v in new.items() if k != 'entries'}
assert len(new['entries']) == len(old['entries']) + 2
receipt = root / 'v4f-manifest-armed-01a16039.json'
assert not receipt.exists()
target.write_bytes(proposal)
receipt.write_text(json.dumps({'base_sha256': hashlib.sha256(base).hexdigest(),
    'active_sha256': hashlib.sha256(proposal).hexdigest(), 'original_entries_settings_exact': True,
    'only_own_two_entries_added': True, 'normal_sync_deploy_required': True,
    'installation_success_claimed': False}, indent=2) + '\n')
print('Only reviewed additive two entries armed; installation still unconfirmed.')
