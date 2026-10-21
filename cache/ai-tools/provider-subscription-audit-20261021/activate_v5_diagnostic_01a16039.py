"""One reviewed additive manifest activation, after mandatory local precopy PASS."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

here = Path(__file__).resolve().parent
repo = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {
 'v5-diagnostic-candidate-packet-01a16039.json': 'bb574f58bd7a73341db425408fd7677e388af9be594f637d5d7aa5374a5e5413',
 'v5-diagnostic-root-review-01a16039.json': '2b7e9f2ab26760ef47140388b103ee62000374eaa259477d1ef0305fd5436972',
 'v5-diagnostic-peer-review-linux-mail-01a16039.json': 'a80ce88be99c0925b69cbaa2093ea5f777da0357c40ab32a28a44e31f7c09a96',
 'router-v5-diagnostic-root-proposal-review-01a16039.json': '4a78466cc5214db0ef80fe15fa89c49650858c193b4ca5a600665685175a95f9',
 'router-v5-diagnostic-proposed-manifest.json': '4aecec18300089d89596e4a5dd37c8a2de621fb187d3d46471dadd87fd24a6a3',
 'validate_v5_diagnostic_deploy_inputs_01a16039.py': '9c2fbcfc42aaedf949fade817128d2248793e36f84a1520468bceac82e75f162'}
assert all(sha(here / name) == digest for name, digest in pins.items())
manifest = repo / '.cache/sync-router/manifest.json'
assert sha(manifest) == '47627a64f80aba7bc5165673c9028e4bea255ebe630c889a165845ae2cbd6bc4'
before = manifest.read_bytes()
proposal = (here / 'router-v5-diagnostic-proposed-manifest.json').read_bytes()
pre = json.loads(before)
post = json.loads(proposal)
assert post['entries'][:14] == pre['entries'] and len(pre['entries']) == 14 and len(post['entries']) == 15
assert {k:v for k,v in pre.items() if k != 'entries'} == {k:v for k,v in post.items() if k != 'entries'}
target = here / 'v5-diagnostic-activation-01a16039.json'
assert not target.exists()
started = time.monotonic()
run = subprocess.run(['C:/Python314/python.exe', '-I', '-S', '-B', str(here / 'validate_v5_diagnostic_deploy_inputs_01a16039.py')],
                     cwd=repo, capture_output=True, timeout=130)
raw_pins = {}
for suffix, data in (('stdout', run.stdout), ('stderr', run.stderr)):
    path = here / ('v5-diagnostic-root-precopy-01a16039.' + suffix)
    with path.open('xb') as stream:
        stream.write(data)
    raw_pins[path.name] = sha(path)
assert run.returncode == 0, 'precopy failed, manifest unchanged'
assert manifest.read_bytes() == before and all(sha(here / name) == digest for name, digest in pins.items())
history = here / 'history-v4f-before-v5'
history.mkdir(exist_ok=True)
with (history / 'manifest.json').open('xb') as stream:
    stream.write(before)
temporary = manifest.with_name('manifest.v5-diagnostic-01a16039.tmp')
with temporary.open('xb') as stream:
    stream.write(proposal)
assert manifest.read_bytes() == before
os.replace(temporary, manifest)
assert sha(manifest) == pins['router-v5-diagnostic-proposed-manifest.json']
target.write_text(json.dumps({'time_utc': datetime.datetime.now(datetime.UTC).isoformat(),
 'status': 'REVIEWED_ADDITIVE15_MANIFEST_ACTIVE_NORMAL_DEPLOY_PENDING',
 'all14_entries_settings_exact': True, 'previous_manifest_sha256': hashlib.sha256(before).hexdigest(),
 'active_manifest_sha256': sha(manifest), 'source_sha256': sha(here / 'candidates-v5-diagnostic/install_verified_dsh.py'),
 'review_pins': pins, 'precopy_exit': run.returncode, 'precopy_seconds': round(time.monotonic()-started, 3),
 'precopy_raw_pins': raw_pins, 'router_commands': 0,
 'scope': 'Only manifest activated; old records/source preserved, no launch/result/installation success asserted. Normal sync deploy tests/copy/after/rollback required.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target), 'precopy_exit': run.returncode, 'manifest_sha256': sha(manifest)}))
