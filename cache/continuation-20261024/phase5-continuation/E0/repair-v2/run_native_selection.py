"""Released E0 delta: unchanged official pinned Linux runner, exact sealed selection."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
out = Path(__file__).resolve().parent / 'native-repair2'
out.mkdir(exist_ok=False)
selection_path = Path(__file__).with_name('native-selection-r2.json')
assert hashlib.sha256(selection_path.read_bytes()).hexdigest() == 'a27b565175d11d301f2f60a8174f0ad8f1ee73df0bde24883b1b2e688298f80a'
selection = json.loads(selection_path.read_bytes())
archive = cache / 'linux-archives/P5-E0-REPAIR2'
manifest = json.loads((archive / 'manifest.json').read_bytes())
assert manifest['head'] == '5a596759ef238439c50bffd50ae21989d157c020'
assert len(manifest['files']) == 1261
assert manifest['archive_sha256'] == '6dfe834174bb2859b9ed88e64f834831fd21e7eabee188faa9dec15f611016ee'
assert all(manifest['files'][name] == sha for name, sha in selection['source_pins'].items())
command = [sys.executable, '-I', str(cache / 'run_pinned_linux.py'), str(archive), 'P5-E0-REPAIR-FOCUSED', *selection['selectors']]
log = out / 'launcher.log'
with log.open('w', encoding='utf-8') as stream:
    started = datetime.now(timezone.utc).isoformat()
    process = subprocess.Popen(command, cwd=root, stdout=stream, stderr=subprocess.STDOUT)
    receipt = {'pid': process.pid, 'started_utc': started, 'command': command,
               'source_head': manifest['head'], 'source_files': len(manifest['files']),
               'manifest_sha256': hashlib.sha256((archive / 'manifest.json').read_bytes()).hexdigest(),
               'selection_sha256': hashlib.sha256(selection_path.read_bytes()).hexdigest()}
    (out / 'process.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt), flush=True)
    code = process.wait()
receipt = {'exit': code, 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(),
           'wrapper_result': str(archive / 'P5-E0-REPAIR-FOCUSED/result.json')}
(out / 'launcher-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt), flush=True)
print(log.read_text(encoding='utf-8')[-9000:])
raise SystemExit(code)
