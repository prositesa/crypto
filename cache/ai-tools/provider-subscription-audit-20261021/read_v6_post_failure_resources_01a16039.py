"""Bounded known public resource observations only; no vendor, PID scan or tuning."""
import hashlib
import importlib.util
from pathlib import Path
import shlex

here = Path(__file__).resolve().parent
reader = here / 'read_router_v6_startup_01a16039.py'
assert hashlib.sha256(reader.read_bytes()).hexdigest() == '93ccd843083a29184b644e8000ed3c747696a0d83a376d885515df3c70e89376'
spec = importlib.util.spec_from_file_location('bounded_v6_read_only', reader)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
REMOTE = r'''
import json,math,os,pathlib,re,time
def failure(error):
 name=type(error).__name__
 return {"unavailable":name if name in ("FileNotFoundError","PermissionError","OSError","ValueError","IndexError") else "OtherError"}
def text(path,cap=8192):
 with open(path,"r",encoding="ascii") as stream:
  value=stream.read(cap+1)
 if len(value)>cap:raise ValueError()
 return value
def numeric_file(path):
 try:
  value=text(path,64).strip()
  if value=="max":return value
  if not value.isascii() or not value.isdigit() or len(value)>20:raise ValueError()
  return int(value)
 except Exception as error:return failure(error)
def keyed(path,keys):
 try:
  result={}
  for line in text(path,32768).splitlines():
   words=line.split()
   if words and words[0] in keys:
    if len(words)!=2 or not words[1].isdigit():raise ValueError()
    result[words[0]]=int(words[1])
  return result
 except Exception as error:return failure(error)
def pressure(path):
 try:
  result={}
  for line in text(path).splitlines():
   words=line.split()
   if not words or words[0] not in ("some","full"):raise ValueError()
   row={}
   for word in words[1:]:
    key,sep,value=word.partition("=")
    if not sep or key not in ("avg10","avg60","avg300","total"):raise ValueError()
    number=float(value)
    if not math.isfinite(number) or number<0:raise ValueError()
    row[key]=number
   result[words[0]]=row
  return result
 except Exception as error:return failure(error)
def io_stat():
 try:
  rows=[]
  for line in text("/sys/fs/cgroup/io.stat").splitlines():
   fields=line.split()
   if not fields or not re.fullmatch(r"[0-9]{1,8}:[0-9]{1,8}",fields[0]):raise ValueError()
   row={"device_id":fields[0]}
   for field in fields[1:]:
    key,sep,value=field.partition("=")
    if not sep or key not in ("rbytes","wbytes","rios","wios","dbytes","dios") or not value.isdigit():raise ValueError()
    row[key]=int(value)
   rows.append(row)
   if len(rows)>32:raise ValueError()
  return rows
 except Exception as error:return failure(error)
def filesystems():
 result={}
 try:mounts=text("/proc/self/mountinfo",65536).splitlines()
 except Exception:mounts=[]
 for name in ("/home/trader/ai-setup","/home/trader","/data"):
  try:
   value=os.statvfs(name);info=os.stat(name)
   row={"block_bytes":value.f_frsize,"available_bytes":value.f_bavail*value.f_frsize,"total_bytes":value.f_blocks*value.f_frsize,"free_inodes":value.f_favail,"device_major":os.major(info.st_dev),"device_minor":os.minor(info.st_dev)}
   best,fstype=0,"UNAVAILABLE"
   for line in mounts:
    left,sep,right=line.partition(" - ")
    if not sep:continue
    parts=left.split();tail=right.split()
    if len(parts)<5 or not tail:continue
    point=parts[4]
    if (point=="/" or name==point or name.startswith(point+"/")) and len(point)>best:
     best=len(point);fstype=tail[0] if tail[0] in ("overlay","ext4","xfs","btrfs","tmpfs","f2fs","vfat","rootfs","squashfs") else "OTHER"
   row["filesystem_type"]=fstype;result[name]=row
  except Exception as error:result[name]=failure(error)
 return result
def snapshot():
 memory={key:numeric_file("/sys/fs/cgroup/"+key) for key in ("memory.current","memory.high","memory.max","memory.swap.current","memory.swap.max","pids.current","pids.max")}
 memory["events"]=keyed("/sys/fs/cgroup/memory.events",{"low","high","max","oom","oom_kill","oom_group_kill"})
 memory["stat"]=keyed("/sys/fs/cgroup/memory.stat",{"anon","file","file_dirty","file_writeback","kernel","slab","pgfault","pgmajfault","pgscan","pgsteal","pgscan_direct","pgsteal_direct","workingset_refault_file"})
 return {"monotonic_seconds":time.monotonic(),"memory":memory,"cpu":keyed("/sys/fs/cgroup/cpu.stat",{"usage_usec","user_usec","system_usec","nr_periods","nr_throttled","throttled_usec","nr_bursts","burst_usec"}),"io":io_stat(),"pressure":{path:pressure(path) for path in ("/sys/fs/cgroup/io.pressure","/proc/pressure/io","/sys/fs/cgroup/memory.pressure","/proc/pressure/memory")},"filesystems":filesystems()}
release=os.uname().release;machine=os.uname().machine
out={"status":"POST_FAILURE_RESOURCE_OBSERVATIONS_ONLY","file_writes":False,"vendor_launches":0,"account_files_read":False,"pid_inspection":False,"mount_source_options_ignored":True,"kernel_release":release if re.fullmatch(r"[A-Za-z0-9._+-]{1,100}",release) else "OTHER","machine":machine if machine in ("aarch64","x86_64") else "OTHER","snapshots":[snapshot()]}
time.sleep(1)
out["snapshots"].append(snapshot())
print(json.dumps(out,sort_keys=True,allow_nan=False))
'''
command = 'exec /usr/bin/timeout -s KILL 5 /usr/local/bin/python3 -I -S -c ' + shlex.quote(REMOTE)
raise SystemExit(module.save_observation('router-v6-post-failure-resources-', command))
