"""Withdraw only this task's new entry after unknown SSH results; preserve old entries."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
path = root.parents[2] / '.cache/sync-router/manifest.json'
before = path.read_bytes()
current = json.loads(before)
addition = json.loads((root / 'router-manifest-addition-receipt.json').read_text())
own = [item for item in current['entries'] if item['name'] == addition['name']]
assert own == [addition['entry']], 'Preserve concurrent entry changes'
current['entries'] = [item for item in current['entries'] if item['name'] != addition['name']]
original = json.loads((root / 'router-manifest-before-dsh.json').read_bytes())
assert current == original, 'Preserve unrelated concurrent changes; do not overwrite'
snapshot = root / 'router-manifest-after-auto-failed.json'
assert not snapshot.exists()
snapshot.write_bytes(before)
restored = (root / 'router-manifest-before-dsh.json').read_bytes()
path.write_bytes(restored)
receipt = {'action': 'Withdraw only newly added installer entry from automatic retries',
           'reason': 'Watch log records SSH connection/120s check timeouts; actual payload status unknown until readback',
           'all_prior_entries_settings_bytes_exact': True,
           'restored_manifest_sha256': hashlib.sha256(restored).hexdigest(),
           'current_inflight_watch_round_not_interrupted': True,
           'installer_source_tests_receipts_preserved': True}
(root / 'own-autodeploy-withdrawal.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
