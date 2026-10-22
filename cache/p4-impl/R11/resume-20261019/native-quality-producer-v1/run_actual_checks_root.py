"""Check exactly adopted7 and actual77 focused cases through the normal Linux CLI."""
import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root).decode().strip()
adoption = here / 'actual7-adoption.json'
assert sha(adoption) == '63968226ff1681f5cd7c8f340eb8cbd05f1ffba2c22c9e564adba9dfa10f23ec'
p = load(adoption)
pins = p['actual_expected971_pins']
extras = p['ignored_extra_file_pins_hash_only_no_config_content']
inventory = runpy.run_path(str(here.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def stable():
    assert len(pins) == 971 and all(sha(root / name) == digest for name, digest in pins.items())
    assert all(sha(Path(name)) == digest for name, digest in p['shared_memory_pins'].items())
    assert all(sha(root / name) == digest for name, digest in extras.items())
    assert inventory() == set(pins) | set(extras)
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == p['published_claim_head']
    assert git('status', '--porcelain') == p['status_porcelain']
stable()
directory = here / 'actual-statics-run0001'
directory.mkdir(exist_ok=False)
python = str(root / '.venv/Scripts/python.exe')
paths = p['adopted_paths']
commands = {
    'ruff-check': [python, '-I', '-B', '-m', 'ruff', 'check', '--no-cache', '--output-format', 'json', *paths],
    'ruff-format': [python, '-I', '-B', '-m', 'ruff', 'format', '--check', '--no-cache', *paths],
    'mypy-strict7': [python, '-I', '-B', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(directory / 'cache'), *paths],
}
rows = []
for label, command in commands.items():
    done = subprocess.run(command, cwd=root, capture_output=True, timeout=300)
    for stream in ['stdout', 'stderr']:
        (directory / (label + '.' + stream)).write_bytes(getattr(done, stream))
    rows.append({'label': label, 'command': command, 'exit': done.returncode, **{stream + '_sha256': sha(directory / (label + '.' + stream)) for stream in ['stdout', 'stderr']}})
stable()
statics = directory / 'receipt.json'
statics.write_text(json.dumps({'rows': rows, 'adoption_sha256': sha(adoption), 'all971_same2_inventory972_head_status_exact': True}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'statics': str(statics), 'sha256': sha(statics), 'exits': [row['exit'] for row in rows]}), flush=True)
if any(row['exit'] for row in rows):
    raise SystemExit(1)
label = 'R11-NATIVE-QUALITY-ACTUAL77'
tests = ['tests/unit/ctl/test_native_quality_producer.py', 'tests/unit/marketdata/test_native_quality_inputs.py', 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src']
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label', label, '--leg', 'B', '--', '--tb=line', *tests]
freeze = {**p, 'expected_cases': 77, 'label': label, 'command': command, 'statics_sha256': sha(statics)}
before = here / 'actual77-before.json'
assert not before.exists()
before.write_text(json.dumps(freeze, indent=2) + '\n', encoding='utf-8')
started = time.monotonic()
with (here / 'actual77-host.stdout.txt').open('xb') as stdout, (here / 'actual77-host.stderr.txt').open('xb') as stderr:
    done = subprocess.run(command, cwd=root, stdout=stdout, stderr=stderr)
stable()
result = here / 'actual77-host-result.json'
assert not result.exists()
result.write_text(json.dumps({'exit': done.returncode, 'seconds': round(time.monotonic() - started, 3), 'freeze_sha256': sha(before), 'command': command, 'all971_same2_inventory972_hashonly_head_status_exact': True, 'raw_audits_required': True, 'whole_or_full_R11_acceptance': False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(result), 'sha256': sha(result), 'exit': done.returncode}), flush=True)
print((here / 'actual77-host.stdout.txt').read_text(encoding='utf-8')[-5000:])
print((here / 'actual77-host.stderr.txt').read_text(encoding='utf-8')[-1500:])
raise SystemExit(done.returncode)
