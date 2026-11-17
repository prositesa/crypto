from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,shlex,subprocess,time
O=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-three-small-probe-plan-v1')
B=O/'baselines-v1';B.mkdir()
remote=(O/'REMOTE_METRICS.py').read_bytes();digest=hashlib.sha256(remote).hexdigest()
start={'at':datetime.now(timezone.utc).isoformat(),'status':'START_READONLY_BASELINES_ONLY','authority':'Root message explicit read-only SSH3 release after quickreview80fe/e5b5','remote_script_sha256':digest,'targets':['root@172.31.0.3','root@172.31.0.4','root@172.31.0.5'],'no_test_dispatch':True}
(B/'START.json').write_text(json.dumps(start,indent=2)+'\n',encoding='utf-8')
def one(target):
    name,host,hostname,limit=target
    argv=['C:/Windows/System32/OpenSSH/ssh.exe','-p','22','-o','BatchMode=yes','-o','ConnectTimeout=8','-o','StrictHostKeyChecking=accept-new','--',host,'/usr/local/bin/python3.14 -I -B -c '+shlex.quote(remote.decode('utf-8'))]
    before=time.monotonic_ns();run=subprocess.run(argv,capture_output=True,timeout=35);after=time.monotonic_ns()
    (B/(name+'.stdout')).write_bytes(run.stdout);(B/(name+'.stderr')).write_bytes(run.stderr)
    result={'target':name,'host':host,'exit':run.returncode,'host_monotonic_start_ns':before,'host_monotonic_end_ns':after,'wall_seconds':(after-before)/1e9,'stdout_sha256':hashlib.sha256(run.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(run.stderr).hexdigest()}
    if run.returncode==0:
        data=json.loads(run.stdout.decode('utf-8'));result['metrics']=data
        problems=[]
        for key,expected in [('hostname',hostname),('machine','aarch64'),('uid',0),('python','3.14.8'),('cpus',16)]:
            if data[key]!=expected:problems.append(key)
        maximum=data['cgroup_metrics']['memory.max']
        if maximum.get('value')!=str(limit):problems.append('memory.max UNKNOWN/MISMATCH')
        if data['protected_present']:problems.append('protected_data')
        result['identity_problems']=problems
        marker=data['venv_marker'];result['venv_state']='WARM_VALID' if marker.get('matches_expected') is True else ('COLD' if data['venv']['status']=='UNKNOWN' and data['venv'].get('error_type')=='FileNotFoundError' else 'HOLD_INVALID_OR_UNKNOWN')
    else:result['identity_problems']=['SSH_OR_SCRIPT_FAILED'];result['venv_state']='UNKNOWN'
    return result
targets=[('test','root@172.31.0.3','trader-test',6*1024**3),('test2','root@172.31.0.4','trader-test2',4*1024**3),('test3','root@172.31.0.5','trader-test3',4*1024**3)]
with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(one,targets))
out={'at':datetime.now(timezone.utc).isoformat(),'status':'READONLY_BASELINES_FINISHED_NO_TESTS','remote_sha256':digest,'results':results,'test_dispatch':False}
(B/'RESULT.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(B/'RESULT.json'),'sha256':hashlib.sha256((B/'RESULT.json').read_bytes()).hexdigest(),'targets':[{k:r.get(k) for k in ('target','exit','identity_problems','venv_state')} for r in results]},indent=2))
