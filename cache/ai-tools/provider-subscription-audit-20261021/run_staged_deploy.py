"""Normal selected two-entry deploy, retaining the exact outcome without retries."""
import json
import subprocess
import sys
import time
from pathlib import Path

root=Path(__file__).resolve().parent
repo=root.parents[2]
assert sys.argv[1:] in ([],['attempt2'])
stem='staged-selected-deploy'+('-attempt2' if sys.argv[1:] else '')
target=root/(stem+'-receipt.json')
assert not target.exists(), 'Preserve result; inspect actual state before explicit retry'
argv=['C:/Python314/python.exe','-I','scripts/sync_state.py','deploy','--yes',
      '--only','dsh_runtime_verified_rc2_installer_v3' if sys.argv[1:] else 'dsh_runtime_verified_rc2',
      '--only','dsh_runtime_verified_rc2_wheel']
started=time.monotonic()
try:
    result=subprocess.run(argv,cwd=repo,capture_output=True,text=True,timeout=520)
    code=result.returncode;stdout=result.stdout;stderr=result.stderr
except subprocess.TimeoutExpired as error:
    code=None
    stdout=(error.stdout or b'').decode(errors='replace') if isinstance(error.stdout,bytes) else error.stdout or ''
    stderr=(error.stderr or b'').decode(errors='replace') if isinstance(error.stderr,bytes) else error.stderr or ''
(root/(stem+'.stdout.txt')).write_text(stdout)
(root/(stem+'.stderr.txt')).write_text(stderr)
receipt={'argv':argv,'exit':code,'seconds':round(time.monotonic()-started,3),
         'readback_required':True,'status':'UNKNOWN_IF_TIMEOUT' if code is None else 'COMMAND_COMPLETED'}
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2));print(stdout[-14000:]);print(stderr[-2400:])
raise SystemExit(code if code is not None else 2)
