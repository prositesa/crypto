import json,os,stat
fds=[]
def row(st):
 return [st.st_dev,st.st_ino,st.st_mode,st.st_uid,st.st_gid,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns]
try:
 assert os.uname().nodename=="trader-test2" and os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)
 flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
 root=os.open("/",flags);fds.append(root)
 data=os.open("data",flags,dir_fd=root);fds.append(data)
 runs=os.open("test-runs",flags,dir_fd=data);fds.append(runs)
 a=row(os.fstat(runs));named=row(os.stat("test-runs",dir_fd=data,follow_symlinks=False))
 assert a==named
 lock=row(os.stat(".runner.lock",dir_fd=runs,follow_symlinks=False))
 assert a==row(os.fstat(runs))==row(os.stat("test-runs",dir_fd=data,follow_symlinks=False))
 assert lock==row(os.stat(".runner.lock",dir_fd=runs,follow_symlinks=False))
 result={"hostname":os.uname().nodename,"machine":os.uname().machine,"uid":list(os.getresuid()),"gid":list(os.getresgid()),"stat_fields":["dev","ino","mode","uid","gid","nlink","size","mtime_ns","ctime_ns"],"runs":a,"lock":lock,"content_read":False,"flock_attempted":False,"mutations":False}
finally:
 errors=[]
 for fd in reversed(fds):
  try:os.close(fd)
  except BaseException as e:errors.append(e)
 if errors:raise BaseExceptionGroup("metadata descriptor closure",errors)
print("P7-LOCK-METADATA "+json.dumps(result,sort_keys=True,separators=(",",":")))
