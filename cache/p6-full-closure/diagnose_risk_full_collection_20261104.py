from pathlib import Path
import hashlib
import json
import subprocess
import time

target = Path('C:/Users/NSDAA/CRYPTO/.cache/p5-admin-risk-status-current1')
manifest = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
source = target / 'source'
label = 'P5-RISK-FULL-COLLECTION-DIAGNOSTIC'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identity():
    return [name for name, expected in manifest['files'].items() if sha(source / name) != expected]
before = identity()
assert not before
image = subprocess.check_output(['docker', 'image', 'inspect', 'trader-linux-test:c4c2f8cdce5c', '--format', '{{.Id}}'], encoding='utf-8').strip()
log = target / (label + '.log')
receipt = target / (label + '-diagnostic.json')
assert not log.exists() and not receipt.exists()
command = ['C:/Python314/python.exe', '-I', '-B', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label, '--', '--collect-only', '-q']
started = time.time()
receipt.write_text(json.dumps({'state': 'RUNNING_DIAGNOSTIC_ONLY', 'command': command, 'source_head': manifest['head'], 'before': before, 'image': image}, indent=2) + '\n', encoding='utf-8')
with log.open('w', encoding='utf-8') as stream:
    result = subprocess.run(command, cwd=source, stdout=stream, stderr=subprocess.STDOUT, check=False)
after = identity()
image_after = subprocess.check_output(['docker', 'image', 'inspect', 'trader-linux-test:c4c2f8cdce5c', '--format', '{{.Id}}'], encoding='utf-8').strip()
data = {'state': 'DIAGNOSTIC_ONLY_NO_TEST_OR_GATE_ACCEPTANCE', 'command': command, 'exit': result.returncode, 'seconds': time.time() - started, 'source_head': manifest['head'], 'before': before, 'after': after, 'image': image, 'image_after': image_after, 'log_sha256': sha(log), 'phase_or_gate_acceptance': False}
receipt.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
assert not after and image_after == image
