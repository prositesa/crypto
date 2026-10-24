"""Launch the one authorized B6 component selection from its immutable archive."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
ARCHIVE = CACHE / 'linux-archives/P6-B6-COMPONENT'
HEAD = 'a81ed4de72f6f87c98753155eb28b2fe683b29af'
LABEL = 'P6-B6-COMPONENT-70'
OUT = CACHE / 'p6-b6-component/native-a81ed4de70'
SELECTION = CACHE / 'p6-b6-component/native-selection.json'
SELECTION_SHA = 'f3cfd18e38574a3803533f5946a7d4335052af2ea1d2b6fadb588a59ab5bb415'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def inventory(source, names):
    return {name: sha(source / name) for name in names}


assert sha(SELECTION) == SELECTION_SHA
plan = json.loads(SELECTION.read_text(encoding='utf-8'))
manifest_path = ARCHIVE / 'manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
assert manifest['head'] == HEAD
pins = manifest['files']
assert len(pins) == 1254
source = ARCHIVE / 'source'
before = inventory(source, pins)
assert before == pins
assert plan['expected_cases_static_only'] == 70
assert len(plan['selectors']) == 9
OUT.mkdir()
save(OUT / 'source-before.json', before)
command = [sys.executable, '-I', str(CACHE / 'run_pinned_linux.py'), str(ARCHIVE), LABEL, *plan['selectors']]
save(OUT / 'selection.json', {
    'head': HEAD, 'source_manifest_sha256': sha(manifest_path),
    'source_files': len(pins), 'selection_sha256': SELECTION_SHA,
    'selectors': plan['selectors'], 'expected_cases': 70,
    'no_auto_retry': True, 'command': command,
    'scope': 'B6 component only; no full B6, S09, backend, or attestation acceptance',
})
log = OUT / 'launcher.log'
with log.open('w', encoding='utf-8') as handle:
    child = subprocess.Popen(command, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
    process = {'pid': child.pid, 'command': command, 'started_utc': datetime.now(timezone.utc).isoformat()}
    save(OUT / 'process.json', process)
    print(json.dumps({'event': 'B6_NATIVE70_STARTED', **process}), flush=True)
    code = child.wait()
after = inventory(source, pins)
save(OUT / 'source-after.json', after)
runner_result_path = ARCHIVE / LABEL / 'result.json'
result = {
    'head': HEAD, 'exit': code, 'source_file_count': len(pins),
    'source_unchanged': before == after == pins,
    'source_before_sha256': sha(OUT / 'source-before.json'),
    'source_after_sha256': sha(OUT / 'source-after.json'),
    'launcher_log_sha256': sha(log), 'selection_sha256': sha(OUT / 'selection.json'),
    'runner_result': json.loads(runner_result_path.read_text(encoding='utf-8')) if runner_result_path.is_file() else None,
    'finished_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'TERMINAL_REQUIRES_RAW_REVIEW',
}
save(OUT / 'result.json', result)
print(json.dumps(result), flush=True)
raise SystemExit(code)
