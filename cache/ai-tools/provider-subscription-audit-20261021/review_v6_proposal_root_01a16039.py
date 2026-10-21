"""Review the inactive exact additive deployment proposal; no test/router calls."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
expected = {
    'router-v6-startup-proposed-manifest-01a16039.json': '34a623507a1b0ce13de0604f2c80d1f40b83d6093a19b95d1b66347c95b6b4d2',
    'validate_v6_startup_deploy_inputs_01a16039.py': 'd9f9094fd78329d9635fcf0b5721f91c4e4790e0ccd0a7c1154da0931e8da4d8',
    'v6-v2-deploy-evidence-pins-01a16039.json': '67f8316f7f06c9cd1236be9e3d68e31b7abdfea1d9b3d1a9b6a292be272ee38c',
    'v6-v2-root-review-01a16039.json': '92163b460727e90e8e91b31d00949c1cd7ff69e75e4a6fae89adb24f82bfa5bc',
    'v6-v2-peer-review-linux-mail-01a16039.json': '9d3f4e5d895902dad41b2e9f538eb78defcefe64022c9f0043097cc32fb9c9a5',
    'v6-v2-precopy-1792622979258075700.json': 'c04f800a398d59bdf6a0f66533eadb025061d3cd9932c447929ff7d47756e773',
}
assert all(sha(here / name) == digest for name, digest in expected.items())
pins = read(here / 'v6-v2-deploy-evidence-pins-01a16039.json')['pins']
assert len(pins) == 73
for name, record in pins.items():
    path = (here / name).resolve()
    assert path.is_relative_to(here) and path.is_file() and not path.is_symlink()
    assert sha(path) == record['sha256'] and path.stat().st_size == record['bytes']
active_path = repo / '.cache/sync-router/manifest.json'
baseline_sha = '4aecec18300089d89596e4a5dd37c8a2de621fb187d3d46471dadd87fd24a6a3'
assert sha(active_path) == baseline_sha
baseline = read(active_path)
proposal = read(here / 'router-v6-startup-proposed-manifest-01a16039.json')
assert len(baseline['entries']) == 15 and len(proposal['entries']) == 16
assert proposal['entries'][:15] == baseline['entries']
assert {k:v for k,v in proposal.items() if k != 'entries'} == {k:v for k,v in baseline.items() if k != 'entries'}
entry = proposal['entries'][15]
assert entry == {
    'name': 'dsh_runtime_verified_rc2_startup_diagnostic_v6',
    'src': 'cache/ai-tools/provider-subscription-audit-20261021/candidates-v6-startup-v2/install_verified_dsh.py',
    'dst': '/home/trader/ai-setup/install_verified_dsh_v6_startup_diagnostic.py',
    'mode': '0644', 'restart': None,
    'test': {'cwd': 'cache/ai-tools/provider-subscription-audit-20261021', 'argv': ['{python}', '-I', '-S', '-B', 'validate_v6_startup_deploy_inputs_01a16039.py']},
    'after': ['/usr/local/bin/python3', '-I', '-S', '-B', '/home/trader/ai-setup/install_verified_dsh_v6_startup_diagnostic.py', '--start-staged-install'],
}
precopy = read(here / 'v6-v2-precopy-1792622979258075700.json')
assert precopy['status'] == 'LOCAL_PRECOPY_PASS' and precopy['exit'] == 0 and precopy['router_commands'] == 0
for name, digest in precopy['raw_sha256'].items():
    assert sha(here / name) == digest
stderr_name, = [name for name in precopy['raw_sha256'] if name.endswith('.stderr')]
raw = (here / stderr_name).read_text()
assert 'Ran 46 tests' in raw and 'OK (skipped=43)' in raw
assert sha(active_path) == baseline_sha
target = here / 'router-v6-startup-root-proposal-review-01a16039.json'
assert not target.exists()
target.write_text(json.dumps({'status': 'CLEAR_ADDITIVE16_NORMAL_TESTED_DEPLOY_PROPOSAL',
    'checked_review_pins': expected, 'all73_evidence_pins_exact': True,
    'baseline15_sha256': baseline_sha, 'all15_entries_and_settings_exact': True,
    'precopy_reused_without_rerun': True,
    'review': 'Read complete validator and exact entry. It verifies reviewed raw/source/harness epochs, wheel, both old source/suite hashes and final6c source, then Windows unit suite before ordinary copy. Startup after-hook accepts one guarded diagnostic job; fixed old records/locks/absence guards remain. No old source overwrite or account/model/help/publisher path.',
    'limits': 'Not active yet; final independent proposal peer still needed. Normal sync_state deploy must rerun mandatory tests, copy, after-check and rollback. Activation/acknowledgement never proves vendor/router success or installation.'}, indent=2) + '\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target), 'manifest_still15': True}))
