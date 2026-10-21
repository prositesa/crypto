"""Activate one reviewed additive diagnostic entry; no direct router mutation."""
import datetime
import hashlib
import json
import os
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {
    'router-v6-startup-proposed-manifest-01a16039.json': '34a623507a1b0ce13de0604f2c80d1f40b83d6093a19b95d1b66347c95b6b4d2',
    'validate_v6_startup_deploy_inputs_01a16039.py': 'd9f9094fd78329d9635fcf0b5721f91c4e4790e0ccd0a7c1154da0931e8da4d8',
    'router-v6-startup-root-proposal-review-01a16039.json': '5896ad14e076929aa7352b9d491b40ee582d27bcad90d0707a87f51037e6797c',
    'v6-v2-manifest-proposal-peer-linux-mail-01a16039.json': '7d8f272a1ebbc9f830ec6bcdf9060d602ef2b2ecf72a2aa0531b5edf31c465e7',
    'v6-v2-root-review-01a16039.json': '92163b460727e90e8e91b31d00949c1cd7ff69e75e4a6fae89adb24f82bfa5bc',
    'v6-v2-peer-review-linux-mail-01a16039.json': '9d3f4e5d895902dad41b2e9f538eb78defcefe64022c9f0043097cc32fb9c9a5',
    'v6-v2-precopy-1792622979258075700.json': 'c04f800a398d59bdf6a0f66533eadb025061d3cd9932c447929ff7d47756e773',
    'candidates-v6-startup-v2/install_verified_dsh.py': '6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f',
    'v6-v2-deploy-evidence-pins-01a16039.json': '67f8316f7f06c9cd1236be9e3d68e31b7abdfea1d9b3d1a9b6a292be272ee38c',
}
assert all(sha(here / name) == digest for name, digest in pins.items())
for name, record in json.loads((here / 'v6-v2-deploy-evidence-pins-01a16039.json').read_bytes())['pins'].items():
    assert sha(here / name) == record['sha256'] and (here / name).stat().st_size == record['bytes']
manifest = repo / '.cache/sync-router/manifest.json'
before = manifest.read_bytes()
assert hashlib.sha256(before).hexdigest() == '4aecec18300089d89596e4a5dd37c8a2de621fb187d3d46471dadd87fd24a6a3'
proposal = (here / 'router-v6-startup-proposed-manifest-01a16039.json').read_bytes()
previous, following = json.loads(before), json.loads(proposal)
assert len(previous['entries']) == 15 and len(following['entries']) == 16
assert following['entries'][:15] == previous['entries']
assert {k:v for k,v in previous.items() if k != 'entries'} == {k:v for k,v in following.items() if k != 'entries'}
target = here / 'v6-startup-activation-01a16039.json'
assert not target.exists()
history = here / 'history-v5-before-v6'
history.mkdir()
with (history / 'manifest.json').open('xb') as stream:
    stream.write(before)
temporary = manifest.with_name('manifest.v6-startup-01a16039.tmp')
with temporary.open('xb') as stream:
    stream.write(proposal)
assert manifest.read_bytes() == before
os.replace(temporary, manifest)
assert sha(manifest) == pins['router-v6-startup-proposed-manifest-01a16039.json']
target.write_text(json.dumps({
    'time_utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'status': 'REVIEWED_ADDITIVE16_MANIFEST_ACTIVE_NORMAL_TESTED_DEPLOY_PENDING',
    'all15_entries_settings_exact': True, 'previous_manifest_sha256': hashlib.sha256(before).hexdigest(),
    'active_manifest_sha256': sha(manifest), 'source_sha256': pins['candidates-v6-startup-v2/install_verified_dsh.py'],
    'review_pins': pins, 'precopy_reused_exact': 'v6-v2-precopy-1792622979258075700.json',
    'router_commands': 0,
    'scope': 'Manifest activation only. Normal synchronizer must run fresh mandatory tests/copy/after/rollback. Startup/version diagnostic only, installed=false/install=null; no router success or installed readiness claimed.'
}, indent=2) + '\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target), 'manifest_sha256': sha(manifest)}))
