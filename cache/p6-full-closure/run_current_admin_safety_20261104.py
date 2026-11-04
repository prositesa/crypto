from pathlib import Path
import re
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/p6-full-closure'
receipt=cache/'p5-safety-admin-binding-20261104/INTEGRATED-KERNEL-SAFETY-BINDING-REVIEW.json'
tripwires=list(dict.fromkeys(re.findall(r'tests/architecture/test_tripwires\.py::[A-Za-z0-9_]+',receipt.read_text(encoding='utf-8'))))
assert len(tripwires)==8
selectors=[
    'tests/unit/service/test_safety_admin_binding.py',
    'tests/unit/service/test_core_shutdown_owner.py',
    'tests/unit/service/test_safety_shutdown_deadline.py',
    'tests/unit/service/test_safety_runtime.py',
    'tests/unit/service/test_app.py',
    'tests/unit/service/test_server.py',
    'tests/unit/service/test_admin_composition.py',
    'tests/unit/service/test_execution_store.py',
    'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract',
    'tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree',
    'tests/architecture/test_import_contracts.py::test_session_options_cover_every_project_package_and_external_imports',
    *tripwires,
]
assert len(sys.argv) in (2,3)
suffix='' if len(sys.argv)==2 else '-RETRY1'
assert len(sys.argv)==2 or sys.argv[2]=='retry1'
target=root/'.cache/p5-admin-safety-current-union1'
assert (target/'manifest.json').is_file(), 'Freeze must complete before launching either dependent native leg'
if sys.argv[1]=='x86':
    command=['C:/Python314/python.exe','-I','-B',str(cache/'frozen_native.py'),'pytest',str(target),'P5-ADMIN-SAFETY-CURRENT-X86','B',*selectors]
else:
    assert sys.argv[1]=='arm'
    command=['C:/Python314/python.exe','-I','-B',str(cache/'frozen_router_capture.py'),'C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO',str(target),'P5-ADMIN-SAFETY-CURRENT-ARM'+suffix,*selectors]
subprocess.run(command,cwd=root,check=True)
