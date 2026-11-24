from pathlib import Path
import hashlib,importlib.util,json,shlex,sys
C=Path("C:/Users/NSDAA/CRYPTO")
A=Path(__file__).parent
F=C/".cache/integration/frozen/META-P7-CLI-CENSUS-CC65-20261124"
H="cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path)
 assert spec and spec.loader
 mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);return mod
def write(name,value):
 with (A/name).open("x",encoding="utf-8",newline="\n") as f:json.dump(value,f,indent=2);f.write("\n")
q=load("p7_public_metadata_workflow",C/"_wf/claude-85437152/qualify.py")
before=q.receipt.ident(F)
assert before["head"]==H and before["detached"] and not before["status_porcelain"]
qual=json.loads((C/".cache/integration/qualifications/P7-CLI-DISPOSITION-CC65-B-20261124/result.json").read_bytes())
assert qual["head"]==H and qual["status"]=="GREEN" and qual["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
assert hashlib.sha256((F/"scripts/linux_gate.py").read_bytes()).hexdigest()=="2bf9b53635dbb0963e90693bf1766290fd3c020c7fb2aef5f2da304c7c4e4b45"
g=load("p7_public_metadata_gate",F/"scripts/linux_gate.py")
link=g.RouterLink.default("test2")
assert link.target.name=="test2"
g.check_target(link,A)
program=r"""import json,os,stat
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
"""
(A/"native-observer.py").write_text(program,encoding="utf-8",newline="\n")
clock=g.source_clock(F)
start=clock.now_utc().isoformat()
code,output=link.remote("/usr/local/bin/python3.14 -I -B -c "+shlex.quote(program),cwd=A,timeout_s=15,log=A/"public-stat.log")
end=clock.now_utc().isoformat()
after=q.receipt.ident(F)
lines=[x.removeprefix("P7-LOCK-METADATA ") for x in output.splitlines() if x.startswith("P7-LOCK-METADATA ")]
record={"scope":"ONE_READONLY_PUBLIC_METADATA_OBSERVATION_NOT_CENSUS_NOT_TEST_NOT_QUALIFYING","head":H,"target":"test2","source":str(F),"child_exit":code,"read_started_utc":start,"read_ended_utc":end,"before":before,"after":after,"old_namespace_released":False,"native_case_accepted":False,"phase_accepted":False,"effects":"No lock open/content/flock/chmod/chown/unlink; original failure and source retained"}
assert code==0 and len(lines)==1
record["facts"]=json.loads(lines[0])
assert before["head"]==after["head"] and before["tracked_index_sha256"]==after["tracked_index_sha256"] and not after["status_porcelain"]
record["status"]="OBSERVED_SOURCE_UNCHANGED"
write("OPERATION.json",record)
archive,digest=q.archive_logs(A,F,"DIAG-P7-LOCK-PUBLIC-METADATA-CC65-20261124")
write("ARCHIVE.json",{"archive":str(archive),"archive_sha256":digest,"original_metadata_frozen_removed":False})
print(json.dumps({"status":record["status"],"facts":record["facts"],"archive_sha256":digest}))
