from pathlib import Path
import re
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p6-full-closure'
receipt = cache / 'p5-safety-admin-binding-20261104/INTEGRATED-KERNEL-SAFETY-BINDING-REVIEW.json'
tripwires = list(dict.fromkeys(re.findall(r'tests/architecture/test_tripwires\.py::[A-Za-z0-9_]+', receipt.read_text(encoding='utf-8'))))
assert len(tripwires) == 8
selectors = ['tests/unit/execution/test_ejournal_existing.py', 'tests/unit/execution/test_ejournal.py', 'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract', 'tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree', 'tests/architecture/test_import_contracts.py::test_session_options_cover_every_project_package_and_external_imports', *tripwires]
target = root / '.cache/p5-native-ej-existing-first1'
if sys.argv[1] == 'x86':
    command = ['C:/Python314/python.exe', '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(target), 'P5-EJ-EXISTING-FIRST-X86', 'B', *selectors]
else:
    assert sys.argv[1] == 'arm'
    command = ['C:/Python314/python.exe', '-I', '-B', str(cache / 'frozen_router_capture.py'), 'C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO', str(target), 'P5-EJ-EXISTING-FIRST-ARM', *selectors]
subprocess.run(command, cwd=root, check=True)
