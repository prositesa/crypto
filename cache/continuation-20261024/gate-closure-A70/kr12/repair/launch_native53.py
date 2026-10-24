"""Launch only the frozen 53-case proposal through the unchanged official wrapper."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-REPAIR13-6D8'
HEAD = '6d8ed76a85e13ef929e2555a122c38b305b0094e'
LABEL = 'P4-REPLAY13-NATIVE'
SELECTION = OUT / 'native-selection.json'
HELPER = ROOT / '.cache/continuation-20261024/run_pinned_linux.py'
assert hashlib.sha256(SELECTION.read_bytes()).hexdigest() == '4ffe33765a67c4e24953d24279e89ea44c52b3bf708eec6e4a038d48d6a8939d'
selection = json.loads(SELECTION.read_text(encoding='utf-8'))
manifest_path = ARCHIVE / 'manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
assert manifest['head'] == HEAD and len(manifest['files']) == 1279
assert selection['expected_native_cases'] == 53
assert all(manifest['files'][p] == sha for p, sha in selection['source_pins'].items())
command = [sys.executable, '-I', str(HELPER), str(ARCHIVE), LABEL, *selection['selectors']]
run = OUT / 'native53-launch'
run.mkdir()
spec = {'head': HEAD, 'archive': str(ARCHIVE), 'label': LABEL,
        'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'source_files': len(manifest['files']), 'expected_cases': 53,
        'selection_sha256': hashlib.sha256(SELECTION.read_bytes()).hexdigest(),
        'wrapper_sha256': hashlib.sha256(HELPER.read_bytes()).hexdigest(),
        'source_pins': selection['source_pins'], 'command': command}
(run / 'launch-spec.json').write_text(json.dumps(spec, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print('Launching immutable', HEAD, LABEL, 'only frozen 53-case proposal', flush=True)
log = run / 'launcher.log'
with log.open('w', encoding='utf-8') as handle:
    completed = subprocess.run(command, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
result = {'head': HEAD, 'exit_code': completed.returncode,
          'launch_spec_sha256': hashlib.sha256((run / 'launch-spec.json').read_bytes()).hexdigest(),
          'launcher_log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(),
          'official_result': str(ARCHIVE / LABEL / 'result.json')}
(run / 'launcher-result.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2), flush=True)
print(log.read_text(encoding='utf-8')[-10000:])
raise SystemExit(completed.returncode)
