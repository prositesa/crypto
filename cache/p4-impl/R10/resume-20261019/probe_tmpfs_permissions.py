"""Bounded isolated mount-mode observation; no project mount, tests or mutations."""
from datetime import datetime, UTC
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
CHILD = """import json,os,stat
from pathlib import Path
rows=[]
for name in ('/work','/scratch','/tmp'):
 p=Path(name); s=p.stat(); row={'path':name,'uid':s.st_uid,'gid':s.st_gid,'mode':oct(stat.S_IMODE(s.st_mode))}
 try:
  q=p/'r10-owned-permission-probe'; q.mkdir(); (q/'byte').write_bytes(b'x'); row['write_ok']=(q/'byte').read_bytes()==b'x'; (q/'byte').unlink(); q.rmdir()
 except OSError as error: row.update(write_ok=False,error=type(error).__name__+': '+str(error))
 rows.append(row)
print(json.dumps({'euid':os.geteuid(),'egid':os.getegid(),'paths':rows}))
"""

def main():
    rows=[]
    for label, suffix in [('original',''),('explicit1777',',tmpfs-mode=1777')]:
        name='crypto-r10-tmpfs-probe-'+label
        argv=['docker','run','--rm','--name',name,'--pull=never','--network','none',
              '--read-only','--user','1000:1000','--memory','1g','--workdir','/work']
        for target in ('/work','/scratch','/tmp'):
            argv+=['--mount','type=tmpfs,target='+target+suffix]
        argv += [IMAGE,'/opt/venv/bin/python','-I','-c',CHILD]
        row={'label':label,'argv':argv,'started':datetime.now(UTC).isoformat()}
        try:
            proc=subprocess.run(argv,capture_output=True,text=True,encoding='utf-8',timeout=45)
            row.update(exit=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)
            if proc.returncode==0: row['observed']=json.loads(proc.stdout)
        except subprocess.TimeoutExpired as error:
            row.update(error='timeout',stdout=str(error.stdout),stderr=str(error.stderr))
        finally:
            cleanup=subprocess.run(['docker','rm','-f',name],capture_output=True,text=True,timeout=15)
            row.update(finished=datetime.now(UTC).isoformat(),cleanup_exit=cleanup.returncode,
                       cleanup_stderr=cleanup.stderr)
        rows.append(row)
    receipt={'scope':'isolated permission observation only, no project mounts, baselines or mutants',
             'image':IMAGE,'observations':rows}
    output=HERE/'tmpfs-permission-probe.json'
    with output.open('x',encoding='utf-8') as stream: stream.write(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'receipt':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
                      'observations':[{k:v for k,v in row.items() if k not in ('argv','stdout','stderr')} for row in rows]}))
    return int(not all(row.get('exit')==0 for row in rows) or
               not all(row.get('write_ok') for row in rows[1].get('observed',{}).get('paths',[])))

if __name__=='__main__': raise SystemExit(main())
