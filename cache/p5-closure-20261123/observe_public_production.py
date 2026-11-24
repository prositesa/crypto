"""Read-only production observation of the exact installed public payload and its owners."""
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import sys

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/public-market-20261124'
label = sys.argv[1]
assert label in {'first', 'second'}
target = AREA / ('production-public-654a-' + label + '.json')
assert not target.exists()
remote = r'''
from datetime import UTC, datetime
import hashlib, json, os
from pathlib import Path

def stat(path):
    p=Path(path)
    try: s=p.stat()
    except FileNotFoundError: return None
    return {'size':s.st_size,'mtime_ns':s.st_mtime_ns,'mode':oct(s.st_mode & 0o777),'uid':s.st_uid,'device':s.st_dev,'inode':s.st_ino}

files=['market-symbols.json','public_market_recorder.py','public_market_history.py','public_market_reconcile.py','public_deribit_recorder.py','aggTrades-seed-plan.json','start-public-market.sh','start-recorder.sh']
installed={}
for name in files:
    p=Path('/data/recorder')/name
    row=stat(p)
    if row is not None: row['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    installed[name]=row
processes={}
for p in Path('/proc').iterdir():
    if not p.name.isdecimal(): continue
    try: raw=(p/'stat').read_text(encoding='utf-8')
    except (FileNotFoundError, ProcessLookupError): continue
    prefix,_,tail=raw.rpartition(')')
    fields=tail.split()
    processes[int(p.name)]={'pid':int(p.name),'name':prefix.partition('(')[2],'state':fields[0],'ppid':int(fields[1]),'group':int(fields[2]),'session':int(fields[3])}
locks=Path('/proc/locks').read_text(encoding='utf-8').splitlines()
def same_file(left,right):
    return left is not None and right is not None and (left['device'],left['inode'])==(right['device'],right['inode'])
def holders(path):
    row=stat(path)
    if row is None: return {'file':None,'holders':[]}
    expected=(os.major(row['device']),os.minor(row['device']),row['inode'])
    owners=[]
    for line in locks:
        fields=line.split()
        if '->' in fields: continue
        if len(fields)<6: raise RuntimeError('unexpected kernel lock record')
        coordinate=fields[5].split(':')
        actual=(int(coordinate[0],16),int(coordinate[1],16),int(coordinate[2]))
        if actual==expected:
            pid=int(fields[4]); owners.append({'kind':fields[1],'pid':pid,'process':processes.get(pid),'children':[p for p in processes.values() if p['ppid']==pid]})
    return {'file':row,'holders':owners}
run=Path('/data/recorder/public-market-run')
modes={}
for name in ('live','ratios','history','archive','reconcile','deribit'):
    p=run/(name+'.log')
    metadata=stat(p)
    tail=None
    if metadata is not None:
        with p.open('rb') as stream:
            stream.seek(max(0,metadata['size']-1600))
            tail=stream.read(1600).decode('utf-8','replace')
    lock_path=run/(name+'.launcher.lock')
    lock_metadata=stat(lock_path)
    direct=[]
    refused=[]
    for process in processes.values():
        if process['name'] not in {'sh','dash','bash'}: continue
        prefix=Path('/proc')/str(process['pid'])
        try:
            if prefix.stat().st_uid!=os.getuid(): continue
            if not same_file(stat(prefix/'fd/1'),metadata): continue
            if not same_file(stat(prefix/'fd/9'),lock_metadata): continue
            fdinfo=(prefix/'fdinfo/9').read_text(encoding='utf-8')
        except (FileNotFoundError, ProcessLookupError): continue
        except PermissionError as error:
            refused.append({'pid':process['pid'],'error':str(error)})
            continue
        direct.append({'pid':process['pid'],'process':process,'children':[p for p in processes.values() if p['ppid']==process['pid']],
                       'stdout_matches_mode_log':True,'fd9_matches_mode_lock':True,
                       'kernel_lock_lines':[line for line in fdinfo.splitlines() if line.startswith('lock:')]})
    modes[name]={'ownership':holders(lock_path),'direct_fd_owners':direct,'visibility_refusals':refused,'log':metadata,'log_tail':tail}
roots={}
def walk_error(error): raise error
for base in ('/data/tape/public-market',):
    found=[]
    p=Path(base)
    if stat(p) is not None:
        for directory,dirs,names in os.walk(p,onerror=walk_error):
            depth=len(Path(directory).relative_to(p).parts)
            if depth>=3: dirs[:]=[]
            for name in sorted(names):
                item=Path(directory)/name; row=stat(item)
                if row is not None: found.append({'path':str(item),**row})
                if len(found)>=100: break
            if len(found)>=100: break
    roots[base]={'files_sample':found,'sample_limit':100,'depth_limit':3}
print(json.dumps({'utc':datetime.now(UTC).isoformat(),'uid':os.getuid(),'installed':installed,'global_proc_lock_rows':len(locks),'modes':modes,'existing_tape_lock':holders('/data/tape/.lock'),'existing_archive_loop_lock':holders('/data/archive/.loop.lock'),'data':roots},ensure_ascii=False))
'''
argv=['C:/Windows/System32/OpenSSH/ssh.exe','-o','BatchMode=yes','-o','ConnectTimeout=10','trader@172.31.0.2','python3 -I -']
result=subprocess.run(argv,input=remote.encode('utf-8'),capture_output=True,timeout=45)
(AREA / (target.stem+'.stdout.txt')).write_bytes(result.stdout)
(AREA / (target.stem+'.stderr.txt')).write_bytes(result.stderr)
(AREA / (target.stem+'-process.json')).write_text(json.dumps({'exit':result.returncode,'utc':datetime.now(UTC).isoformat()},indent=2)+'\n',encoding='utf-8',newline='')
assert result.returncode==0, result.stderr.decode('utf-8','replace')
observed=json.loads(result.stdout)
assert observed['uid']==1000
prep=json.loads((AREA/'official-deployment-preparation-654a.json').read_bytes())
deployed_names={'pinned-market-symbols.json':'market-symbols.json','aggTrades-plan.json':'aggTrades-seed-plan.json'}
expected={deployed_names.get(Path(row['path']).name,Path(row['path']).name):row['sha256'] for row in prep['files']}
assert set(expected)==set(observed['installed'])
for name,digest in expected.items():
    assert observed['installed'][name] is not None and observed['installed'][name]['sha256']==digest,name
observed['exact_payload_verified']=True
target.write_text(json.dumps(observed,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='')
summary={'path':str(target),'utc':observed['utc'],'exact_payload_verified':True}
summary['modes']={k:{'fd_owners':v['direct_fd_owners'],'visibility_refusals':v['visibility_refusals'],'log_tail':v['log_tail']} for k,v in observed['modes'].items()}
print(json.dumps(summary,ensure_ascii=False,indent=2))
