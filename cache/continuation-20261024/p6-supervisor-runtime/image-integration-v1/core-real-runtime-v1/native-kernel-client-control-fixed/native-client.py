import ctypes,os,sys,signal,json,errno
pid=int(sys.argv[1]);expected_ticks=int(sys.argv[2]);expected_ns=json.loads(sys.argv[3]);lib=ctypes.CDLL(None,use_errno=True);lib.ptrace.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p];lib.ptrace.restype=ctypes.c_long

def trace(target):
 ctypes.set_errno(0);code=lib.ptrace(16,target,None,None);err=ctypes.get_errno()
 if code==0:
  os.waitpid(target,0)
  lib.ptrace(17,target,None,None)
 return {'return':code,'errno':err,'errno_name':errno.errorcode.get(err,'NONE')}

r={'scope':'NATIVE_KERNEL_CLIENT_TO_ARM_CORE_SAME_NAMESPACES','uid':os.geteuid(),'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in ('user','pid')},'router_gate':False,'phase_complete':False}
r['namespaces_match']=r['namespaces']==expected_ns
fields={}
for line in open(f'/proc/{pid}/status'):
 k,sep,v=line.partition(':')
 if k in {'Uid','State'}:fields[k]=v.strip()
s=open(f'/proc/{pid}/task/{pid}/stat').read();ticks=int(s[s.rfind(')')+2:].split()[19]);r['target_identity_matches']=ticks==expected_ticks and fields.get('Uid','').split()==['1001']*4 and fields.get('State','')[:1] in {'R','S','D','I'}
readfd,writefd=os.pipe();child=os.fork()
if child==0:
 os.close(writefd);os.read(readfd,1);os._exit(0)
os.close(readfd)
try:r['positive_same_uid_child']=trace(child)
finally:
 os.close(writefd)
 try:os.kill(child,signal.SIGKILL)
 except ProcessLookupError:pass
 try:os.waitpid(child,0)
 except ChildProcessError:pass
r['target_core']=trace(pid)
r['qualified_denial']=r['uid']==1000 and r['namespaces_match'] and r['target_identity_matches'] and r['positive_same_uid_child']['return']==0 and r['target_core']['return']==-1 and r['target_core']['errno']==errno.EPERM
print(json.dumps(r,sort_keys=True))
