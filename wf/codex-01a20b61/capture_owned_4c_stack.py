"""One bounded CPython debugger stack capture for the already-RED owned test run."""
from pathlib import Path
import json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');O=C/'.cache/integration/p6-phase-join-01a20b61/4c-runtime-observations-v1';cid='bb3ae99b4f92';label='P6-DEFAULT-H3-4C23-B-20261124'
check=subprocess.run(['docker','inspect','--format','{{index .Config.Labels "trader.linux-gate.label"}} {{index .Config.Labels "trader.linux-gate.step"}}',cid],capture_output=True,check=True)
assert check.stdout.decode().strip()==label+' pytest-B'
script="import faulthandler\nwith open('/scratch/P6-4C23-owned-stack.txt', 'xb') as diagnostic:\n    faulthandler.dump_traceback(file=diagnostic, all_threads=True)\n"
program=r'''import json,os,sys
from pathlib import Path
pid=15
status={k:v.strip() for line in Path('/proc/15/status').read_text(encoding='ascii').splitlines() if ':' in line for k,v in [line.split(':',1)] if k in {'Name','Pid','PPid'}}
assert status=={'Name':'python','Pid':'15','PPid':'7'}
target=Path('/scratch/P6-4C23-owned-stack-capture.py')
assert not target.exists()
target.write_bytes(SCRIPT.encode())
sys.remote_exec(pid,str(target))
print(json.dumps({'status':'STACK_CAPTURE_REQUESTED_NOT_ACKNOWLEDGED','target_pid':pid,'no_environment_cmdline_or_locals_read':True,'no_deadline_or_control_change':True,'note':'Debugger attachment makes this already-RED run diagnostic; no timing or qualification is claimed.'}))'''
program=program.replace('SCRIPT.encode()',repr(script)+'.encode()')
result=subprocess.run(['docker','exec',cid,'/usr/local/bin/python3.14','-I','-B','-c',program],capture_output=True,timeout=20)
(O/'REMOTE-STACK-REQUEST.stdout').write_bytes(result.stdout);(O/'REMOTE-STACK-REQUEST.stderr').write_bytes(result.stderr)
record={'owned_label':label,'container':cid,'exit':result.returncode,'scope':'One own already-RED x86 test diagnostic; CPython official sys.remote_exec/PEP768','no_privilege_or_credentials_or_router_change':True,'no_retry_on_permission_refusal':True}
(O/'REMOTE-STACK-REQUEST.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(record));print(result.stdout.decode(errors='replace'));print(result.stderr.decode(errors='replace'))
