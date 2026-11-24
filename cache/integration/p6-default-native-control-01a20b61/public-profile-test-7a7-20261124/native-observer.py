import json,os,stat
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
