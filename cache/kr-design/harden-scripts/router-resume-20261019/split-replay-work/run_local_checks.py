"""Pinned no-network Docker behavior tests. Temporary websocket stub is not runtime acceptance."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESUME = HERE.parent
REPO = HERE.parents[4]
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
BOOTSTRAP = r'''
import faulthandler,json,pathlib,runpy,sys
deps=pathlib.Path('/tmp/split-replay-deps');deps.mkdir()
data=pathlib.Path('/recorder/tests/stub/websockets.py').read_bytes()
(deps/'websockets.py').write_bytes(data+b'\n__version__ = "17.2"\n')
sys.path.insert(0,str(deps))
faulthandler.dump_traceback_later(25,exit=True)
if sys.argv[1]=='tests':
    sys.argv=['/resume/split-replay-work/test_xv_split_replay.py']
    runpy.run_path(sys.argv[0],run_name='__main__')
else:
    sys.argv=['/resume/split-replay-work/xv_split_replay.py','--selftest','--production','/resume/split-work/xv_tops.py','--frames','/resume/harness-work/xv_replay_frames.json']
    runpy.run_path(sys.argv[0],run_name='__main__')
'''
records = []
for mode in ('tests', 'smoke'):
    args = ['docker','run','--rm','--network','none','--pull=never','--tmpfs','/tmp',
            '-v',str(REPO/'.cache/recorder')+':/recorder:ro',
            '-v',str(RESUME)+':/resume:ro',IMAGE,'python','-I','-B','-c',BOOTSTRAP,mode]
    try:
        r=subprocess.run(args,text=True,capture_output=True,timeout=55,env=dict(os.environ,MSYS_NO_PATHCONV='1'))
        code,output=r.returncode,r.stdout+r.stderr
    except subprocess.TimeoutExpired as exc:
        code,output=124,str(exc)
    (HERE/f'docker-{mode}-10s.txt').write_text(output,encoding='utf-8')
    records.append({'mode':mode,'exit_code':code,'command':args,'output_file':str(HERE/f'docker-{mode}-10s.txt')})
    print(mode,code,output[-1800:])
    if code:
        break
receipt={'image':IMAGE,'network':'none','mounts':'recorder/resume read-only; scratch /tmp tmpfs',
         'scope':'behavior evidence with existing websocket API stub explicitly versioned17.2; installed runtime/native arm64 performance not established',
         'hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (HERE/'xv_split_replay.py',HERE/'test_xv_split_replay.py',RESUME/'split-work/xv_tops.py')},
         'checks':records}
(HERE/'docker-local-checks-10s.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
raise SystemExit(0 if len(records)==2 and all(r['exit_code']==0 for r in records) else 1)
