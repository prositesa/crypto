"""Adopt the published exact5 claim and execute the real full module tests once."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import time

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
claim_path = here / 'actual5-claim.json'
assert sha(claim_path) == '627fb5bc2fa1ea2c2098dab2b060f4f2188a768d05ba90c96f5536f70c469e0f'
claim = load(claim_path)
head = git('rev-parse', 'HEAD')
assert head == git('rev-parse', 'origin/main') and head.startswith('982023ed')
assert not git('status', '--porcelain')
assert sha(root / 'docs/HANDOFF.md') == claim['handoff_sha256']
assert all(sha(Path(n)) == d for n, d in claim['postclaim_shared_memory_pins'].items())
tracked = {n: sha(root / n) for n in git('ls-files').splitlines()}
assert len(tracked) == 971
assert all(tracked[n] == d for n, d in claim['preclaim_tracked971_pins'].items() if n != 'docs/HANDOFF.md')
paths = claim['candidate5']
assert len(paths) == 5 and all(not (root / n).exists() for n in paths)
for name, digest in paths.items():
    assert sha(here / 'source' / name) == digest
for name in paths:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as f:
        f.write((here / 'source' / name).read_bytes())
pins = {**tracked, **paths}
assert len(pins) == 976
observe = root / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py'
inventory = runpy.run_path(str(observe), run_name='metadata_only')['inventory']
extras = inventory() - set(pins)
assert extras == {'.claude/settings.local.json'}
extra_pins = {n: sha(root / n) for n in extras}
state = git('status', '--porcelain')
before = {'published_claim_head': head, 'claim_sha256': sha(claim_path),
    'actual_expected976_pins': pins, 'adopted_paths': list(paths),
    'shared_memory_pins': claim['postclaim_shared_memory_pins'],
    'ignored_extra_file_pins_hash_only_no_config_content': extra_pins,
    'status_porcelain': state, 'snapshot_expected_files': 977,
    'expected_cases_forecast_only': 139, 'expected_full_grounding_context_cases': 138,
    'native_quality_whole0001_RED_retained': True}
def stable():
    assert all(sha(root / n) == d for n, d in pins.items())
    assert all(sha(Path(n)) == d for n, d in before['shared_memory_pins'].items())
    assert all(sha(root / n) == d for n, d in extra_pins.items())
    assert inventory() == set(pins) | extras
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head
    assert git('status', '--porcelain') == state
stable()
adoption = here / 'actual5-adoption.json'
assert not adoption.exists()
adoption.write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label',
    'R11-CANONICAL-GROUNDING-CONTEXT139', '--leg', 'B', '--', '--tb=line',
    'tests/unit/brain/test_brain_grounding.py', 'tests/unit/brain/test_brain_context.py',
    'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src']
started = time.monotonic()
with (here / 'actual139-host.stdout.txt').open('xb') as stdout, (here / 'actual139-host.stderr.txt').open('xb') as stderr:
    done = subprocess.run(command, cwd=root, stdout=stdout, stderr=stderr)
stable()
out = here / 'actual139-host-result.json'
assert not out.exists()
out.write_text(json.dumps({'exit': done.returncode, 'seconds': round(time.monotonic() - started, 3),
    'adoption_sha256': sha(adoption), 'command': command, 'all976_SAME2_inventory977_head_status_exact': True,
    'raw_audits_required': True, 'whole_component_or_full_R11_acceptance': False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'exit': done.returncode}), flush=True)
print((here / 'actual139-host.stdout.txt').read_text(encoding='utf-8')[-5000:])
print((here / 'actual139-host.stderr.txt').read_text(encoding='utf-8')[-1200:])
raise SystemExit(done.returncode)
