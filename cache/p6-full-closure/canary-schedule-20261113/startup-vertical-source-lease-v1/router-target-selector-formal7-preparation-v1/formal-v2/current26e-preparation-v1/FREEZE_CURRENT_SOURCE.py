from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

C = Path(__file__).parent
P = C.parent
R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p6-target206-default-41a7dcedf'
claim = json.loads((C / 'CLAIM.json').read_text(encoding='utf-8'))
cut = {name: claim[name] for name in ('head', 'tree', 'count')}
assert hashlib.sha256((P / 'DISPATCHER.py').read_bytes()).hexdigest() == 'f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209'
spec = importlib.util.spec_from_file_location('current_source_freeze', P / 'DISPATCHER.py')
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
assert not F.exists()
assert d.git(R, 'rev-parse', 'refs/remotes/origin/main').decode().strip() == claim['default_origin_main']
rows = d.metadata(d.git(R, 'ls-tree', '-r', '-z', cut['head']))
assert len(rows) == cut['count']
subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(R), 'worktree', 'add', '--detach', str(F), cut['head']], check=True)
assert all(not (F / name).exists() for name in ('.cache', '.mypy_cache', '.ruff_cache'))
hashes = d.capture(F, cut, C / 'BEFORE.zip')
assert d.lock_key(hashes) == d.VENV_KEY
d.check_selectors(F, ['tests/architecture', 'tests/safebox/gate/test_si5c_system.py', 'tests/unit/scaffold/test_linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py', 'tests/unit/scaffold/test_linux_gate_serial.py', 'tests/unit/scaffold/test_linux_si9_root_control.py', 'tests/unit/scaffold/test_root_namespace_view.py'], hashes)
frozen = {'worktree': str(F), 'source': cut, 'initial_ignored_tool_caches_absent': True,
          'all_RAW_before_bound': True, 'venv_key': d.lock_key(hashes),
          'source_claim': {'path': str(C / 'CLAIM.json'), 'sha256': hashlib.sha256((C / 'CLAIM.json').read_bytes()).hexdigest()}}
d.save(C / 'FROZEN.json', frozen)
print(json.dumps(frozen))
