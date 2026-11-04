from pathlib import Path
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p6-full-closure'
receipt = cache / 'p5-safety-admin-binding-20261104/INTEGRATED-KERNEL-SAFETY-BINDING-REVIEW.json'
tripwires = list(dict.fromkeys(re.findall(r'tests/architecture/test_tripwires\.py::[A-Za-z0-9_]+', receipt.read_text(encoding='utf-8'))))
assert len(tripwires) == 8
selectors = ['tests/unit/service/test_app.py', 'tests/unit/service/test_server.py', 'tests/unit/service/test_admin_composition.py', 'tests/unit/service/test_execution_store.py', 'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract', 'tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree', 'tests/architecture/test_import_contracts.py::test_session_options_cover_every_project_package_and_external_imports', *tripwires]
subprocess.run(['C:/Python314/python.exe', '-I', '-B', str(cache / 'frozen_native.py'), 'pytest', str(root / '.cache/p5-core-shutdown-first1'), 'P5-CORE-SHUTDOWN-AFFECTED-X86', 'B', *selectors], cwd=root, check=True)
