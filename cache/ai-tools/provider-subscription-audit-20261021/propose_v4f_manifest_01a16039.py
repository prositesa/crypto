"""Build only an inactive additive two-entry proposal; never arm the watch here."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
path = root.parents[2] / '.cache/sync-router/manifest.json'
original = (root / 'router-manifest-before-dsh.json').read_bytes()
assert path.read_bytes() == original
document = json.loads(original)
wheel_name = 'deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl'
wheel_dst = '/home/trader/ai-setup/' + wheel_name
sha = '71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78'
test = {'cwd': 'cache/ai-tools/provider-subscription-audit-20261021',
        'argv': ['{python}', '-I', '-S', '-B', 'validate_v4f_deploy_inputs_01a16039.py']}
entries = [
    {'name': 'dsh_runtime_verified_rc2_wheel',
     'src': 'cache/ai-tools/dsh-account-router-20261021/' + wheel_name,
     'dst': wheel_dst, 'mode': '0644', 'test': test,
     'after': ['/usr/bin/timeout', '90', '/bin/sh', '-c',
               'printf \'%s  %s\\n\' "$1" "$2" | /usr/bin/sha256sum -c -',
               'dsh-public-wheel-check', sha, wheel_dst], 'restart': None},
    {'name': 'dsh_runtime_verified_rc2_installer_v4',
     'src': 'cache/ai-tools/provider-subscription-audit-20261021/install_verified_dsh.py',
     'dst': '/home/trader/ai-setup/install_verified_dsh_v4.py', 'mode': '0644', 'test': test,
     'after': ['/usr/local/bin/python3', '-I', '-S', '-B',
               '/home/trader/ai-setup/install_verified_dsh_v4.py', '--start-staged-install'],
     'restart': None},
]
document['entries'] += entries
target = root / 'router-v4f-proposed-manifest.json'
assert not target.exists()
target.write_text(json.dumps(document, indent=1) + '\n')
receipt = {'base_sha256': hashlib.sha256(original).hexdigest(),
           'proposal_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
           'active_manifest_unchanged': path.read_bytes() == original,
           'all_12_original_entries_and_other_settings_preserved': len(document['entries']) == 14,
           'own_entries': entries,
           'reason': 'Wheel complete hash check first; versioned installer second actual async start, status readback required',
           'launch_acknowledgment_is_install_success': False}
(root / 'router-v4f-proposal-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({'proposal_sha256': receipt['proposal_sha256'], 'armed': False}))
