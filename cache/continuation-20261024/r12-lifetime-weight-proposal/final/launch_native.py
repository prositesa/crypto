"""Invoke the unchanged authorized runner on the exact committed source and selection."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-LIFETIME'
RUNNER = ROOT / '.cache/continuation-20261024/run_pinned_linux.py'
SELECTION = HERE / 'native-selection.json'
manifest_path = ARCHIVE / 'manifest.json'
manifest = json.loads(manifest_path.read_text())
assert manifest['head'] == '7afc7a91c50e1ea627daf45d49299a7524544617'
assert manifest['archive_sha256'] == '37671c6283bd4e0992f8e7182e37b809c3b84df37d2724e2aa9870b699938f98'
assert hashlib.sha256(SELECTION.read_bytes()).hexdigest() == '219883b903a0a62e794aada5a248f086380e2321c7e04e43d9affe2b63e1b883'
receipt = json.loads((HERE / 'receipt.json').read_text())
for path, expected in receipt['owned_paths_sha256'].items():
    assert manifest['files'][path] == expected
selection = json.loads(SELECTION.read_text())
command = [sys.executable, '-I', str(RUNNER), str(ARCHIVE), 'P4-R12-LIFETIME-16',
           *selection['selectors']]
launch = {
    'head': manifest['head'], 'source_file_count': len(manifest['files']),
    'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
    'archive_sha256': manifest['archive_sha256'],
    'runner_sha256': hashlib.sha256(RUNNER.read_bytes()).hexdigest(),
    'selection_sha256': hashlib.sha256(SELECTION.read_bytes()).hexdigest(),
    'expected_cases': 16, 'command': command,
}
(HERE / 'native-launch.json').write_text(json.dumps(launch, indent=2) + '\n')
print(json.dumps({'status': 'LAUNCHING_EXACT16', **launch}), flush=True)
done = subprocess.run(command, cwd=ROOT)
raise SystemExit(done.returncode)
