from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/wf_9d669769-6a3-9'
cache = root / '.cache/p6-full-closure'
folder = cache / 'p6-worker-parent-death-20261104'
original = cache / 'p6-current-safety-owner-integration-20261104/frozen_current_safety_router.py'
observer = folder / 'frozen_router.py'
old = original.read_text(encoding='utf-8')
needle = "assert selectors == ['tests/unit/service/test_current_safety_owner_integration.py', 'tests/unit/service/test_brain_status_listener.py::test_real_production_factory_same_owner_order_and_all_owners_released_even_on_swap']"
selectors = ['tests/unit/deploy/test_brain_worker_parent_death.py::test_native_worker_parent_death_guard_in_isolated_coordinator']
replacement = 'assert selectors == ' + repr(selectors)
assert old.count(needle) == 1
new = old.replace(needle, replacement)
if observer.exists():
    assert observer.read_text(encoding='utf-8') == new
else:
    observer.write_text(new, encoding='utf-8')
left, right = ast.parse(old), ast.parse(new)
for tree in (left, right):
    node = next(n for n in tree.body if isinstance(n, ast.Assert) and ast.unparse(n.test).startswith('selectors =='))
    tree.body.remove(node)
assert ast.dump(left) == ast.dump(right)
(folder / 'OBSERVER-PROOF.json').write_text(json.dumps({'only_literal_selector_changed': True, 'original_sha256': hashlib.sha256(original.read_bytes()).hexdigest(), 'observer_sha256': hashlib.sha256(observer.read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
target = root / '.cache/p6-worker-parent-death-first1'
assert (target / 'manifest.json').is_file()
if sys.argv[1] == 'arm':
    data = subprocess.check_output(['git', 'show', 'HEAD:docs/HANDOFF.md'], cwd=work)
    path = work / 'docs/HANDOFF.md'
    assert path.read_bytes().replace(b'\r\n', b'\n') == data
    path.write_bytes(data)
    subprocess.run(['git', 'add', '--renormalize', '--', 'docs/HANDOFF.md'], cwd=work, check=True)
    command = [sys.executable, '-I', '-B', str(observer), str(work), str(target), 'P6-PARENT-DEATH-FIRST-ARM', *selectors]
else:
    assert sys.argv[1] == 'x86'
    command = [sys.executable, '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(target), 'P6-PARENT-DEATH-FIRST-X86', 'B', *selectors]
subprocess.run(command, cwd=root, check=True)
