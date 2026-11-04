from pathlib import Path
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/p6-full-closure'
target=root/'.cache/p6-safety-owner-current-union1'
assert (target/'manifest.json').is_file()
selectors=['tests/unit/service/test_current_safety_owner_integration.py','tests/unit/service/test_brain_status_listener.py::test_real_production_factory_same_owner_order_and_all_owners_released_even_on_swap']
if sys.argv[1]=='arm':
    command=['C:/Python314/python.exe','-I','-B',str(cache/'frozen_router_capture.py'),'C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9',str(target),'P6-CURRENT-SAFETY-FIRST-ARM',*selectors]
else:
    assert sys.argv[1]=='x86'
    command=['C:/Python314/python.exe','-I','-B',str(cache/'frozen_native.py'),'pytest',str(target),'P6-CURRENT-SAFETY-FIRST-X86','B',*selectors]
subprocess.run(command,cwd=root,check=True)
