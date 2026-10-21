"""Retain only this observed deploy round, without treating it as install success."""
import hashlib
import json
from pathlib import Path
root = Path(__file__).resolve().parent
repo = root.parents[2]
lines = (repo / '.git/sync-state/watch.log').read_text().splitlines()
selected = [line for line in lines if line.startswith('[round 225]')]
assert any('dsh_runtime_verified_rc2_installer_v4: deployed' in line for line in selected)
target = root / 'router-watch225-v4f-observation.json'
assert not target.exists()
target.write_text(json.dumps({
    'observed_watch_round': 225, 'lines': selected,
    'meaning': 'Ordinary background sync deploy copied wheel and installer; installer after accepted a job launch',
    'router_installation_success_claimed': False,
    'selected_deploy': 'Nothing to deploy after watch changed the two files',
    'followup_status': 'SSH banner timeout, no terminal result yet; do not relaunch',
    'active_manifest_sha256': hashlib.sha256((repo / '.cache/sync-router/manifest.json').read_bytes()).hexdigest(),
}, indent=2) + '\n')
print('Retained watch225; terminal status still unconfirmed.')
