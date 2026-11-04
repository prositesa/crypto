from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

root = Path('C:/Users/NSDAA/CRYPTO')
target = root / '.cache/p5-financial-load-diagnostic1'
source = target / 'source'
manifest = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
selector = 'tests/unit/service/test_financial_read_load_diagnostic.py::test_original_positive_case_with_unqualified_delegated_native_stage_timing'
label = 'P5-FINANCIAL-LOAD-DIAGNOSTIC-X86'
report, log = target / 'DIAGNOSTIC-RESULT.json', target / 'DIAGNOSTIC.log'
assert not report.exists() and not log.exists()
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()

def identity():
    return [name for name, pin in manifest['files'].items() if not (source / name).is_file() or sha(source / name) != pin] + ([] if sha(target / 'frozen.zip') == manifest['archive_sha256'] else ['ZIP'])

assert not identity()
command = [sys.executable, '-I', '-B', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label, '--', '-s', selector]
record = {'state': 'RUNNING_UNQUALIFIED_DIAGNOSTIC', 'qualified': False, 'production_gate': False, 'phase_closed': False, 'source': manifest['head'], 'archive_sha256': manifest['archive_sha256'], 'argv': command, 'note': 'Test-only delegation wrappers may change scheduling/method seals. No result upgrades original12 RED or counts as production acceptance.'}
report.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'state': record['state'], 'source': manifest['head']}), flush=True)
started = time.perf_counter()
with log.open('w', encoding='utf-8', newline='\n') as stream:
    completed = subprocess.run(command, cwd=source, stdout=stream, stderr=subprocess.STDOUT, check=False)
record.update(state='DIAGNOSTIC_FINISHED_UNQUALIFIED', pytest_gate_exit=completed.returncode, seconds=time.perf_counter() - started, source_identity_failures=identity(), log_sha256=sha(log))
timing = [line for line in log.read_text(encoding='utf-8').splitlines() if 'UNQUALIFIED-FINANCIAL-LOAD-TIMING' in line]
record['timing_lines'] = timing
report.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({key: record[key] for key in ('state', 'pytest_gate_exit', 'seconds', 'log_sha256')}), flush=True)
for line in timing:
    print(line, flush=True)
