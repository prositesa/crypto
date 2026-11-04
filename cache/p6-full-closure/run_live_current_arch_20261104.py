from pathlib import Path
import re
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p6-full-closure'
receipt = cache / 'p5-safety-admin-binding-20261104/INTEGRATED-KERNEL-SAFETY-BINDING-REVIEW.json'
selectors = list(dict.fromkeys(re.findall(r'tests/architecture/test_tripwires\.py::[A-Za-z0-9_]+', receipt.read_text(encoding='utf-8'))))
assert len(selectors) == 8
selectors = [
    'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract',
    'tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree',
    'tests/architecture/test_import_contracts.py::test_session_options_cover_every_project_package_and_external_imports',
    *selectors,
]
target = root / '.cache/p5-live-authority-current-union1'
assert len(sys.argv) == 2
if sys.argv[1] == 'x86':
    command = ['C:/Python314/python.exe', '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(target), 'P5-LIVE-CURRENT-ARCH-X86', 'B', *selectors]
else:
    assert sys.argv[1] == 'arm'
    command = ['C:/Python314/python.exe', '-I', '-B', str(cache / 'frozen_router_capture.py'), 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f', str(target), 'P5-LIVE-CURRENT-ARCH-ARM', *selectors]
subprocess.run(command, cwd=root, check=True)
