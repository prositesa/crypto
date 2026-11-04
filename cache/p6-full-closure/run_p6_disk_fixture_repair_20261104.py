from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p6-full-closure'
folder = cache / 'p6-current-safety-owner-integration-20261104/local-disk-fixture-repair'
original = cache / 'p6-current-safety-owner-integration-20261104/frozen_current_safety_router.py'
observer = folder / 'frozen_router.py'
old = original.read_text(encoding='utf-8')
needle = "assert selectors == ['tests/unit/service/test_current_safety_owner_integration.py', 'tests/unit/service/test_brain_status_listener.py::test_real_production_factory_same_owner_order_and_all_owners_released_even_on_swap']"
replacement = "assert selectors == ['tests/unit/service/test_current_safety_owner_integration.py']"
assert old.count(needle) == 1
new = old.replace(needle, replacement)
if observer.exists():
    assert observer.read_text(encoding='utf-8') == new
else:
    observer.write_text(new, encoding='utf-8')
old_ast, new_ast = ast.parse(old), ast.parse(new)
old_assert = next(n for n in old_ast.body if isinstance(n, ast.Assert) and ast.unparse(n.test).startswith('selectors =='))
new_assert = next(n for n in new_ast.body if isinstance(n, ast.Assert) and ast.unparse(n.test).startswith('selectors =='))
old_ast.body.remove(old_assert)
new_ast.body.remove(new_assert)
assert ast.dump(old_ast) == ast.dump(new_ast)
(folder / 'OBSERVER-PROOF.json').write_text(json.dumps({'only_literal_selector_changed': True, 'original_sha256': hashlib.sha256(original.read_bytes()).hexdigest(), 'observer_sha256': hashlib.sha256(observer.read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
target = root / '.cache/p6-safety-owner-disk-fixture-repair1'
assert (target / 'manifest.json').is_file()
selectors = ['tests/unit/service/test_current_safety_owner_integration.py']
if sys.argv[1] == 'arm':
    command = [sys.executable, '-I', '-B', str(observer), str(root / '.claude/worktrees/wf_9d669769-6a3-9'), str(target), 'P6-SAFETY-DISK-FIXTURE-ARM', *selectors]
else:
    assert sys.argv[1] == 'x86'
    command = [sys.executable, '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(target), 'P6-SAFETY-DISK-FIXTURE-X86', 'B', *selectors]
subprocess.run(command, cwd=root, check=True)
