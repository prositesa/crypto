"""Only the 122 glossary failures and the three edited test modules; no full gate."""
from pathlib import Path
import hashlib
import json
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
assert len(set(all_failed)) == len(all_failed) == 126
assert len(set(glossary_failed)) == len(glossary_failed) == 122
assert set(glossary_failed) <= set(all_failed)
assert {node.split('::', 1)[0] for node in set(all_failed) - set(glossary_failed)} == set(modules)
assert not any(node.split('::', 1)[0] in modules for node in glossary_failed)
selection = glossary_failed + modules
assert all((source / node.split('::', 1)[0]).is_file() for node in selection)
def unchanged():
    return all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
assert unchanged()
label = 'P4-RESIDUAL-CLOSURE-FOCUSED'
out = archive / label
out.mkdir()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label, '--', *selection]
(out / 'selection.json').write_text(json.dumps({'head': manifest['head'], 'old_unique_failures_covered': all_failed,
      'selected': selection, 'scope': '122 old glossary nodes + three edited modules, no duplicate old4 node selections'}, indent=2), encoding='utf-8')
print(json.dumps({'head': manifest['head'], 'source_files': len(manifest['files']), 'targets': len(selection), 'old_failures': 126}), flush=True)
log = out / 'run.log'
with log.open('w', encoding='utf-8') as handle:
    process = subprocess.Popen(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
    (out / 'process.json').write_text(json.dumps({'head': manifest['head'], 'pid': process.pid, 'command': command}, indent=2), encoding='utf-8')
    code = process.wait()
record = {'head': manifest['head'], 'exit': code, 'source_unchanged': unchanged(),
          'files': len(manifest['files']), 'old_unique_failures_covered': 126,
          'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(), 'scope': 'Focused residual closure; old RED and full phase acceptance remain separate'}
(out / 'result.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
print(log.read_text(encoding='utf-8')[-12000:])
raise SystemExit(code if code else (0 if record['source_unchanged'] else 1))
