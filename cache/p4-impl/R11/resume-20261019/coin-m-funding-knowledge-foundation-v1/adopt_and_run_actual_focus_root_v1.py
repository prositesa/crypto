"""Adopt the published exact9, freeze all actual bytes and run ordinary Linux B."""
import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *args], cwd=ROOT).decode().strip()
head = git('rev-parse', 'HEAD')
assert head.startswith('a3cf3b65') and head == git('rev-parse', 'origin/main') and not git('status', '--porcelain')
fixed = {
    'actual9-pre-adoption-root-claim-v1.json': '1c6e3623bbdc1e8ac40860b49ab5b2ee10b5230a36850b633471dd4e98fd408c',
    'source-static-packet-v4.json': '9a8b3acee6141dbc11e20866baa6a4c7df82b20aa3d9ea531b8ff372365d4de9',
    'source-static-completed-root-review-v1.json': 'f7c8f09b1f6ccac5f54573789c9873398f86aea0fb786eb4306e1deb4e74c39f',
    'source-static-independent-peer-r11-v1.json': 'ed5b3deca3df20a0d771f742e07876bdfc38f99d1c29024d12d93e6707fee2bd',
    'actual-focused-plan-v1.json': '1eb5d60cfc5ec6ada0fd873326721af38c8dc0bfc45f7318eff8142e3f4bc12b',
    'actual-focused-driver-metadata-v1.json': 'f99d9eeb4ce1360361da9373181eb0035c7c154bc8c6ab95701b6fd7ecb49559'}
assert all(sha(HERE / p) == h for p, h in fixed.items())
p = read(HERE / 'source-static-packet-v4.json')
before = {name: sha(ROOT / name) for name in git('ls-files').splitlines()}
assert len(before) == 980
assert all(before[name] == digest for name, digest in p['preimage_pins'].items())
assert all(sha(HERE / p['source'] / name) == digest for name, digest in p['candidate_pins'].items())
newnames = set(p['candidate_pins']) - set(p['preimage_pins'])
assert len(newnames) == 2 and all(not (ROOT / name).exists() for name in newnames)
expected = before | p['candidate_pins']
assert len(expected) == 982
for name in p['candidate_pins']:
    (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / name).write_bytes((HERE / p['source'] / name).read_bytes())
assert set(git('diff', '--name-only').splitlines()) == set(p['preimage_pins'])
status = git('status', '--porcelain')
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
extras = {'.claude/settings.local.json': sha(ROOT / '.claude/settings.local.json')}
inventory = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
metadata = read(HERE / 'actual-focused-driver-metadata-v1.json')
command = metadata['execution_order'][0]['argv']
assert command[:6] == ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--leg', 'B']
assert sha(ROOT / 'scripts/linux_gate.py') == metadata['normal_runner_contract']['script_pin']
tag = 'trader-linux-test:c4c2f8cdce5c'
image = subprocess.check_output(['docker', 'image', 'inspect', tag, '--format', '{{.Id}}'], cwd=ROOT).decode().strip()
assert image == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
freeze = {
    'head': head, 'label': 'R11-FUNDING-KNOWLEDGE-FOCUS-B', 'run': 'run-0001',
    'expected982_pins': expected, 'same2_pins': same, 'hash_only_extras': extras,
    'status': status, 'source_review_and_plan_pins': fixed, 'image': image,
    'command': command, 'ledger_sha256': sha(ROOT / 'scripts/linux_ledger.json'),
    'test_scope': 'One B run of all52 disjoint affected modules, including NEW40 forecast. Counts observed only at terminal. No preceding NEW40 rerun; full ordinary whole later covers both A/B. Metadata optional focused-A is not executed.',
    'bounded_facts_only_native_provenance_UTC_current_authority_unresolved': True}

def stable():
    assert all(sha(ROOT / n) == h for n, h in expected.items())
    assert all(sha(Path(n)) == h for n, h in same.items())
    assert all(sha(ROOT / n) == h for n, h in extras.items())
    assert inventory() == set(expected) | set(extras) and len(inventory()) == 983
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head and git('status', '--porcelain') == status

stable()
fp = HERE / 'actual-focus-before-root-v1.json'; assert not fp.exists()
fp.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())
print(json.dumps({'status': 'ACTUAL_FACTS9_ADOPTED_ORIGINAL_LINUX_B_RUNNING', 'freeze_sha256': sha(fp), 'source_files': len(expected), 'inventory': 983}), flush=True)
started = time.monotonic()
with (HERE / 'actual-focus-host.stdout.txt').open('xb') as out, (HERE / 'actual-focus-host.stderr.txt').open('xb') as err:
    done = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err)
stable()
receipt = HERE / 'actual-focus-host-result-root-v1.json'; assert not receipt.exists()
receipt.write_bytes((json.dumps({'exit': done.returncode, 'seconds': round(time.monotonic() - started, 3), 'command': command, 'freeze_sha256': sha(fp), 'actual982_SAME2_inventory983_hashonly_HEAD_origin_status_exact': True, 'root_and_peer_completed_audits_before_any_edits': True}, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'exit': done.returncode}), flush=True)
print((HERE / 'actual-focus-host.stdout.txt').read_text(encoding='utf-8')[-1600:])
raise SystemExit(done.returncode)
