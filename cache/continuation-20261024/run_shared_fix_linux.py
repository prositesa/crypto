from pathlib import Path
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
native = json.loads((cache / 'kr1-new-gate-diagnosis/native-fix/result.json').read_text(encoding='utf-8'))
host = json.loads((cache / 'kr1-new-gate-diagnosis/hostscopefix/affected-result.json').read_text(encoding='utf-8'))
nodes = []
for case in native['functional_after']['cases']:
    module, test = case['identity'].split('::', 1)
    nodes.append(module.replace('.', '/') + '.py::' + test)
nodes += ['tests/unit/ctl/test_market_scope.py::' + name for name in host['targets']]
assert len(nodes) == 17 and len(set(nodes)) == 17
assert all((root / node.split('::', 1)[0]).is_file() for node in nodes)
(cache / 'shared-fix-linux-selection.json').write_text(json.dumps({'targets': nodes, 'expected_expanded_cases': 49,
    'reason': 'First native Linux on new shared repair;49failed/affected cold/static/host tests only.'}, indent=2) + '\n', encoding='utf-8')
command = [sys.executable, '-I', str(cache / 'run_archive_linux.py'), str(root), 'SHARED-GATE-REPAIRS', *nodes]
raise SystemExit(subprocess.run(command, cwd=root).returncode)
