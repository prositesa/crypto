"""One official-target public profile observation; no product test or remote mutation."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import shlex
import sys

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
O=C/'.cache/integration/p6-default-native-control-01a20b61/public-profile-test-7a7-20261124'
H='7a7cf63af09fe13a52a1790fda259612ccc02dd8'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    assert spec and spec.loader
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
    return mod

def write(name,obj):
    with (O/name).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(obj,f,indent=2,sort_keys=True);f.write('\n')

program=r'''import json,os,stat
from pathlib import Path
assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)
assert os.uname().nodename=='trader-test'
fields={}
with open('/proc/self/status','rb') as f:
 raw=f.read(65537)
assert len(raw)<=65536
for line in raw.splitlines():
 name,sep,value=line.partition(b':')
 if sep and name in {b'Uid',b'Gid',b'CapEff',b'CapPrm',b'CapBnd',b'NoNewPrivs',b'Seccomp'}:
  fields[name.decode('ascii')]=value.strip().decode('ascii')
facts={}
for path in ('/usr/sbin/sshd','/run/sshd','/run','/data'):
 try:
  s=os.lstat(path)
  facts[path]={'type':'dir' if stat.S_ISDIR(s.st_mode) else 'regular' if stat.S_ISREG(s.st_mode) else 'other','uid':s.st_uid,'gid':s.st_gid,'mode':oct(stat.S_IMODE(s.st_mode)),'dev':s.st_dev,'ino':s.st_ino}
 except FileNotFoundError:facts[path]={'absent':True}
with open('/proc/loadavg','r',encoding='ascii') as f:load=f.read(256).strip()
with open('/proc/meminfo','r',encoding='ascii') as f:mem=f.read(65536)
memory={k:v.strip() for line in mem.splitlines() if ':' in line for k,v in [line.split(':',1)] if k in {'MemTotal','MemAvailable','SwapFree'}}
result={'hostname':os.uname().nodename,'machine':os.uname().machine,'uid':list(os.getresuid()),'gid':list(os.getresgid()),'process_status':fields,'fixed_public_metadata':facts,'cap_dac_override_effective':bool(int(fields['CapEff'],16)&2),'pidfd_python_api_present':hasattr(os,'pidfd_open'),'loadavg_at_read':load,'memory_at_read':memory,'mutations':False,'lock_opened':False,'private_content_read':False}
print('P6-PUBLIC-PROFILE '+json.dumps(result,sort_keys=True,separators=(',',':')))
'''
ast.parse(program)
assert not O.exists();O.mkdir(parents=True)
q=load('p6_public_profile_workflow',C/'_wf/claude-85437152/qualify.py')
before=q.receipt.ident(R)
assert before['head']==H and not before['status_porcelain']
g=load('p6_public_profile_gate',R/'scripts/linux_gate.py')
link=g.RouterLink.default('test');assert link.target.name=='test' and link.target.host=='root@172.31.0.3'
clock=g.source_clock(R)
(O/'native-observer.py').write_bytes(program.encode())
record={'scope':'ONE_READONLY_PUBLIC_PROFILE_OBSERVATION_NOT_CENSUS_NOT_TEST_NOT_QUALIFYING','source_head':H,'source':str(R),'gate_sha256':hashlib.sha256((R/'scripts/linux_gate.py').read_bytes()).hexdigest(),'target':'test','before':before,'qualification':'Current whole source remains STATIC_RED pending repairs; this is a public metadata observation using original reviewed official RouterLink and central Clock only','remote_mutations':False}
primary=None
try:
    g.check_target(link,O)
    record['read_started_utc']=clock.now_utc().isoformat()
    try:
        code,output=link.remote('/usr/local/bin/python3.14 -I -B -c '+shlex.quote(program),cwd=O,timeout_s=15,log=O/'public-profile.log')
    finally:
        record['read_ended_utc']=clock.now_utc().isoformat()
    record['child_exit']=code
    lines=[line.removeprefix('P6-PUBLIC-PROFILE ') for line in output.splitlines() if line.startswith('P6-PUBLIC-PROFILE ')]
    if code!=0 or len(lines)!=1:raise RuntimeError('Public profile observation refused; preserve original output, no retry')
    record['facts']=json.loads(lines[0]);record['status']='OBSERVED_NOT_QUALIFIED'
except BaseException as error:
    primary=error;record['status']='OBSERVATION_REFUSED';record['error_type']=type(error).__name__;record['error']=str(error)
finally:
    after=q.receipt.ident(R);record['after']=after
    if before['head']!=after['head'] or before['tree']!=after['tree'] or before['tracked_index_sha256']!=after['tracked_index_sha256'] or after['status_porcelain']:
        record['status']='SOURCE_IDENTITY_UNPROVEN';primary=primary or RuntimeError('Source changed across public metadata read')
    write('OPERATION.json',record)
archive,digest=q.archive_logs(O,R,'META-P6-PUBLIC-PROFILE-7A7-TEST-20261124')
write('ARCHIVE.json',{'path':str(archive),'sha256':digest,'no_freeze_created':True,'no_cleanup_or_source_writes':True})
print(json.dumps({'status':record['status'],'facts':record.get('facts'),'archive_sha256':digest}))
if primary is not None:raise primary
