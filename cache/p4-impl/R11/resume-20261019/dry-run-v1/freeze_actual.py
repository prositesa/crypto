"""Pin actual tracked source plus the two claimed new preview files."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent

def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root).decode().strip()

head, origin = git('rev-parse','HEAD'), git('rev-parse','origin/main')
status = git('status','--porcelain')
if '--published' in sys.argv:
    assert not status and head == origin, (status,head,origin)
paths = set(filter(None,git('ls-files','-z').split('\0'))) | {
    'src/trader/risk/engine.py','tests/unit/risk/test_engine_app.py',
}
pins = {p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in sorted(paths)}
assert pins['scripts/linux_ledger.json'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
out = here/sys.argv[1]
assert not out.exists()
out.write_text(json.dumps({'schema':'same-r11-preview-actual-source-freeze-v1',
                          'head':head,'origin':origin,'status':status,'pins':pins},indent=2)+'\n')
print(json.dumps({'path':str(out),'files':len(pins),'head':head,
                  'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
                  'published_clean':not status and head==origin}))
