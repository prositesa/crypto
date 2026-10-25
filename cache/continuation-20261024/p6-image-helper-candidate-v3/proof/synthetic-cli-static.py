#!/usr/local/bin/python3.14
import ctypes,json,os,resource,select,signal,sys
from pathlib import Path
mode,inputs,marker=sys.argv[1:]
initial_umask=os.umask(0o077)
Path(marker).write_text('entered',encoding='utf-8')
if mode in ('timeout','cancel','parent-death','rss','grace-clock-fault','post-fork-fault'):
 signal.signal(signal.SIGTERM,signal.SIG_IGN)
 if mode=='grace-clock-fault':
  def survive_term(*unused): Path(marker).write_text('term-seen '+str(os.getpid()),encoding='utf-8')
  signal.signal(signal.SIGTERM,survive_term)
 print(json.dumps({'pid':os.getpid()}),flush=True)
 if mode=='rss': memory=bytearray(1537*1024*1024)
 while True: select.select([],[],[],1)
owned=[]
for name in os.listdir('/proc/self/fd'):
 try: os.fstat(int(name)); owned.append(int(name))
 except OSError: pass
blocked=False
try: Path(inputs,'system.txt').write_bytes(b'forbidden overwrite')
except PermissionError: blocked=True
status=dict(x.split(':',1) for x in Path('/proc/self/status').read_text().splitlines() if ':' in x)
result={'umask':initial_umask,'uid':os.getuid(),'gid':os.getgid(),'groups':os.getgroups(),'pgid':os.getpgrp(),
 'pid':os.getpid(),'nnp':status['NoNewPrivs'].strip(),'caps':[status[k].strip() for k in
 ('CapInh','CapPrm','CapEff','CapBnd','CapAmb')],'fds':sorted(owned),'env':dict(os.environ),
 'cwd':os.getcwd(),'limits':[resource.getrlimit(k) for k in
 (resource.RLIMIT_CORE,resource.RLIMIT_NOFILE,resource.RLIMIT_NPROC,resource.RLIMIT_FSIZE)],
 'files':{p.name:[p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&511] for p in Path(inputs).iterdir()},
 'dirs':{p.name:[p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&511] for p in Path(inputs).parent.iterdir()},
 'blocked':blocked,'stdin':sys.stdin.buffer.read().decode('utf-8')}
print(json.dumps(result,sort_keys=True),flush=True)
