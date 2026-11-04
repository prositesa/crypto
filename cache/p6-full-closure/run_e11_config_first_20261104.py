from pathlib import Path
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p6-full-closure'
target = root / '.cache/p5-e11-execution-config-first1'
manifest = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == '2dbf1ede3d77279514f07c3dcc490c3c158f6922'
selectors = sorted(name for name in manifest['files'] if name.startswith(('tests/unit/config/', 'tests/architecture/')) and Path(name).name.startswith('test_') and name.endswith('.py'))
assert 'tests/unit/config/test_e11_control_keys.py' in selectors
assert 'tests/unit/config/test_protection_keys.py' in selectors
assert 'tests/unit/config/test_properties.py' in selectors
assert 10 <= len(selectors) <= 100
scope = cache / 'p5-e11-config-controls-20261104/root-adoption/NATIVE-SCOPE.json'
scope.write_text(json.dumps({'source': manifest['head'], 'selectors': selectors, 'reason': 'Registry keys/default domains, HUMAN-only namespace, consistency relation and generated docs affect configuration consumers/property domains and architecture. Prior report-only passes do not qualify changed inputs.', 'new_control_cases': 45}, indent=2) + '\n', encoding='utf-8', newline='\n')
if sys.argv[1] == 'arm':
    command = [sys.executable, '-I', '-B', str(cache / 'frozen_router_capture.py'), 'C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO', str(target), 'P5-E11-CONFIG-FIRST-ARM', *selectors]
else:
    assert sys.argv[1] == 'x86'
    command = [sys.executable, '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(target), 'P5-E11-CONFIG-FIRST-X86', 'B', *selectors]
subprocess.run(command, cwd=root, check=True)
