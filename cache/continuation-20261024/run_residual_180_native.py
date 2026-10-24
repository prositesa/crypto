"""Only old failures and affected/new controls, deduplicated; no full gate."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
archive = cache / 'linux-archives/P4-RESIDUAL-CLOSURE'
source = archive / 'source'
manifest = json.loads((archive / 'manifest.json').read_text(encoding='utf-8'))
all_failed = json.loads((cache / 'gate-closure-180/selection-nodes.json').read_text(encoding='utf-8'))
glossary_failed = json.loads((cache / 'gate-closure-180/glossary-selection-nodes.json').read_text(encoding='utf-8'))
modules = ['tests/architecture/test_venue_static.py', 'tests/unit/ctl/test_market_scope.py',
           'tests/unit/risk/test_r10_record_golden.py']
architecture = json.loads((cache / 'gate-closure-180/architecture/linux-required-selectors.json').read_text(encoding='utf-8'))
golden = json.loads((cache / 'gate-closure-180/record-golden/selection.json').read_text(encoding='utf-8'))['nodes']
assert len(set(all_failed)) == len(all_failed) == 126
assert len(set(glossary_failed)) == len(glossary_failed) == 122
assert set(glossary_failed) <= set(all_failed)
assert {node.split('::', 1)[0] for node in set(all_failed) - set(glossary_failed)} == set(modules)
assert not any(node.split('::', 1)[0] in modules for node in glossary_failed)
selection = glossary_failed + architecture + golden
assert len(selection) == len(set(selection))
assert all(any(node == chosen or node.startswith(chosen + '[') for chosen in selection) for node in all_failed)
assert all((source / node.split('::', 1)[0]).is_file() for node in selection)
def unchanged():
    return all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
assert unchanged()
label = 'P4-RESIDUAL-CLOSURE-FOCUSED'
out = archive / label
out.mkdir()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label, '--', *selection]
(out / 'selection.json').write_text(json.dumps({'head': manifest['head'], 'old_unique_failures_covered': all_failed,
      'selected': selection, 'expected_distinct_cases': 234,
      'scope': '122 glossary cases + venue84 + ctl23 + golden5; old4 covered without duplicate selection'}, indent=2), encoding='utf-8')
print(json.dumps({'head': manifest['head'], 'source_files': len(manifest['files']), 'targets': len(selection), 'old_failures': 126}), flush=True)
log = out / 'run.log'
with log.open('w', encoding='utf-8') as handle:
    process = subprocess.Popen(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
    (out / 'process.json').write_text(json.dumps({'head': manifest['head'], 'pid': process.pid, 'command': command}, indent=2), encoding='utf-8')
    code = process.wait()
raw = log.read_text(encoding='utf-8')
reported = re.findall(r'(?m)^LINUX-GATE-RESULT (.+)$', raw)
report = json.loads(reported[-1])['steps']['pytest-B']['report'] if len(reported) == 1 else {}
exact_counts = report.get('outcomes') == {'passed': 234} and report.get('deselected') == 0
record = {'head': manifest['head'], 'exit': code, 'source_unchanged': unchanged(),
          'files': len(manifest['files']), 'old_unique_failures_covered': 126,
          'expected_distinct_cases': 234, 'native_report': report, 'exact_counts': exact_counts,
          'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(), 'scope': 'Focused residual closure; old RED and full phase acceptance remain separate'}
(out / 'result.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
print(log.read_text(encoding='utf-8')[-12000:])
raise SystemExit(code if code else (0 if record['source_unchanged'] and exact_counts else 1))
