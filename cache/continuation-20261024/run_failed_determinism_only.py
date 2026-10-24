from pathlib import Path
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
selection = json.loads((root / '.cache/continuation-20261024/integrated-arm-determinism/selection.json').read_text(encoding='utf-8'))
nodes = selection['nodeids']
assert len(nodes) == len(set(nodes)) == 75
assert all(node.startswith('tests/unit/risk/test_determinism.py::') for node in nodes)
command = [sys.executable, '-I', str(root / '.cache/continuation-20261024/run_pinned_linux.py'),
           str(root / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-COUNT'),
           'COUNT-PINS-FAILED-ONLY', *nodes]
raise SystemExit(subprocess.run(command, cwd=root).returncode)
