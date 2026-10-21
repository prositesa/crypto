import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
if '--published' in sys.argv:
    assert subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain=v1'], cwd=root) == b''
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root) == subprocess.check_output(['git','rev-parse','origin/main'],cwd=root)
paths = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'ls-files', '-z'], cwd=root).decode().split('\0')
paths = sorted(set(filter(None, paths)) | {'tests/unit/risk/test_mapped_economics.py'})
pins = {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths}
assert pins['scripts/linux_ledger.json'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
out = root/'.cache/p4-impl/R11/resume-20261019/mapped-economics-v1'/sys.argv[1]
assert not out.exists()
out.write_text(json.dumps({'head': subprocess.check_output(['git','rev-parse','HEAD'], cwd=root).decode().strip(), 'pins': pins}, indent=2)+'\n')
print(json.dumps({'receipt':str(out),'count':len(pins),'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
