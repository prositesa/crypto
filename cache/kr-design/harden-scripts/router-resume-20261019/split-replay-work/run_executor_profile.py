"""Run the isolated executor diagnostic in the already pinned no-network Linux image."""
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESUME = HERE.parent
REPO = HERE.parents[4]
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
BOOTSTRAP = r'''
import pathlib,runpy,sys
deps=pathlib.Path('/tmp/executor-profile-deps');deps.mkdir()
stub=pathlib.Path('/recorder/tests/stub/websockets.py').read_bytes()
(deps/'websockets.py').write_bytes(stub+b'\n__version__ = "17.2"\n')
sys.path.insert(0,str(deps))
sys.argv=['/resume/split-replay-work/profile_executor_setup.py','--production','/resume/split-work/xv_tops.py']
runpy.run_path(sys.argv[0],run_name='__main__')
'''
args = ['docker','run','--rm','--network','none','--pull=never','--tmpfs','/tmp',
        '-v',str(REPO/'.cache/recorder')+':/recorder:ro',
        '-v',str(RESUME)+':/resume:ro',IMAGE,'python','-I','-B','-c',BOOTSTRAP]
result = subprocess.run(args,text=True,capture_output=True,timeout=30,env=dict(os.environ,MSYS_NO_PATHCONV='1'))
receipt = {'command': args,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,
           'scope':'behavior runtime initialization on x86_64 with explicit API stub, no native claim'}
(HERE/'executor-cold-warm-local-v2.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
raise SystemExit(result.returncode)
