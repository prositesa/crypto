"""Read-only production view of shared host load beside a native test receipt."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import re
import shlex
import subprocess
import time

CANON=Path('C:/Users/NSDAA/CRYPTO')
SSH='C:/Windows/System32/OpenSSH/ssh.exe'
REMOTE='''from pathlib import Path
import json,os,platform
paths=("/proc/loadavg","/proc/uptime","/proc/pressure/cpu","/proc/pressure/io","/sys/fs/cgroup/cpu.stat","/sys/fs/cgroup/memory.current")
rows={}
for name in paths:
 try:
  rows[name]={"status":"READ","text":Path(name).read_text()[:4096]}
 except OSError as error:
  rows[name]={"status":"UNAVAILABLE","error_type":type(error).__name__,"errno":error.errno}
try:
 rows["/proc/meminfo"]={"status":"READ","text":"\\n".join(line for line in Path("/proc/meminfo").read_text().splitlines() if line.split(":",1)[0] in {"MemTotal","MemAvailable","SwapTotal","SwapFree"})}
except OSError as error:
 rows["/proc/meminfo"]={"status":"UNAVAILABLE","error_type":type(error).__name__,"errno":error.errno}
print(json.dumps({"machine":platform.machine(),"cpu_count":os.cpu_count(),"samples":rows}))
'''

def sample(out, index, phase):
    args=[SSH,'-o','BatchMode=yes','-o','ConnectTimeout=10','trader@172.31.0.2','python3 -c '+shlex.quote(REMOTE)]
    started=datetime.now(timezone.utc).isoformat()
    stem=f'{index:03d}-{phase}'
    try:
        result=subprocess.run(args,capture_output=True,timeout=25)
    except subprocess.TimeoutExpired as error:
        (out/(stem+'.stdout.txt')).write_bytes(error.stdout or b'')
        (out/(stem+'.stderr.txt')).write_bytes(error.stderr or b'')
        (out/(stem+'.json')).write_text(json.dumps({'utc':started,'phase':phase,
            'exit':None,'status':'TIMEOUT_INCOMPLETE','error_type':type(error).__name__,
            'timeout_s':error.timeout,'ssh_host':'trader@172.31.0.2',
            'observation':'UNKNOWN_NO_COMPLETE_SSH_RESPONSE','retried':False,
            'original_timeout_re_raised':True},indent=2)+'\n',encoding='utf-8')
        raise
    (out/(stem+'.stdout.txt')).write_bytes(result.stdout)
    (out/(stem+'.stderr.txt')).write_bytes(result.stderr)
    value={'utc':started,'phase':phase,'exit':result.returncode,'ssh_host':'trader@172.31.0.2',
           'scope':'READ_ONLY_PRODUCTION_VIEW_OF_SHARED_ROUTER_LOAD_NO_TESTS_OR_WRITES',
           'loadavg_semantics':'shared host view; not attribution to the target test',
           'cgroup_semantics':'production container cgroup only; not a whole-router CPU measure'}
    if result.returncode==0:
        value['observation']=json.loads(result.stdout)
    (out/(stem+'.json')).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'sample':stem,'ssh_exit':result.returncode,'utc':started}),flush=True)
    return result.returncode

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('label')
    parser.add_argument('--window-s',type=int,default=600)
    args=parser.parse_args()
    assert re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{1,119}',args.label)
    assert 30<=args.window_s<=900
    out=CANON/'.cache/integration/p5-continuity-20261124/native-load-observations'/args.label
    out.mkdir(parents=True,exist_ok=False)
    (out/'plan.json').write_text(json.dumps({'label':args.label,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'remote_source_sha256':hashlib.sha256(REMOTE.encode()).hexdigest(),'host_window_s':args.window_s,
        'sample_interval_s':10,'product_files_changed':False,'tests_in_product':False,
        'window_limits_observer_only':'never cancels or changes the native test'},indent=2)+'\n',encoding='utf-8')
    receipt=CANON/'.cache/integration/receipts'/(args.label+'.json')
    start=time.monotonic()
    index=0
    terminal=False
    while time.monotonic()-start<args.window_s:
        phase='before_receipt'
        state=None
        if receipt.exists():
            state=json.loads(receipt.read_text(encoding='utf-8'))
            assert state['label']==args.label and state['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
            phase='terminal' if state['state']=='TERMINAL' else 'running_receipt'
        sample(out,index,phase)
        index+=1
        if phase=='terminal':
            terminal=True
            break
        time.sleep(10)
    (out/'terminal.json').write_text(json.dumps({'label':args.label,'samples':index,'observed_terminal_receipt':terminal,
        'native_outcome':'SEE_ORIGINAL_RECEIPT','not_causal_load_attribution':True},indent=2)+'\n',encoding='utf-8')
