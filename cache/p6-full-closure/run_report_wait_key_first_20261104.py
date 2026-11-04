from pathlib import Path
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/p6-full-closure'
target=root/'.cache/p5-report-wait-key-first1'
assert (target/'manifest.json').is_file()
selectors=['tests/unit/config/test_report_wait_key.py','tests/unit/config/test_deferred_keys.py','tests/unit/config/test_properties.py']
if sys.argv[1]=='arm':
    command=['C:/Python314/python.exe','-I','-B',str(cache/'frozen_router_capture.py'),'C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO',str(target),'P5-REPORT-WAIT-KEY-ARM',*selectors]
else:
    assert sys.argv[1]=='x86'
    command=['C:/Python314/python.exe','-I','-B',str(cache/'frozen_native.py'),'pytest',str(target),'P5-REPORT-WAIT-KEY-X86','B',*selectors]
subprocess.run(command,cwd=root,check=True)
