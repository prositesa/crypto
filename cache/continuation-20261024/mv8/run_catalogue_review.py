import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-mv8-public'
out=root/'.cache/continuation-20261024/mv8'
name=sys.argv[1]
log=out/f'catalogue-{name}.log'
assert not log.exists()
env=os.environ.copy()
env['PYTHONPATH']=str(tree/'src')+os.pathsep+str(tree)
command=[str(root/'.venv/Scripts/python.exe'),'-B','-m','pytest','-q','tests/unit/adapters/okx/test_streams.py',f'--junitxml={out/f"catalogue-{name}.xml"}']
if name=='before':
    command+=['-k','test_bare_interval_is_never_a_vendor_channel']
with log.open('w',encoding='utf-8') as h:
    done=subprocess.run(command,cwd=tree,env=env,stdout=h,stderr=subprocess.STDOUT,timeout=120)
print(log.read_text(encoding='utf-8')[-6500:])
print(json.dumps({'exit':done.returncode,'command':command,'source_sha256':hashlib.sha256((tree/'src/trader/adapters/okx/stream_catalog.py').read_bytes()).hexdigest()}))
raise SystemExit(done.returncode)
