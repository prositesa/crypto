"""STDLib synthetic metadata only. No native FD, filesystem, SSH or project import."""
import ast
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import shlex
import stat
import sys
from types import SimpleNamespace

BASE = Path(__file__).parent
RAW = (BASE / "post_transfer_original_ids_DRAFT.py").read_bytes()
TREE = ast.parse(RAW.decode("utf-8"))
IDS = {"data":[66304,22549396,1000,1000,488], "xfer":[66304,27399923,1000,1000,493], "kit":[66304,27399924,1000,1000,493]}
TAR = "/data/si9b-xfer/trader-vps-si9b-arm64.tar"
RSC = "/data/si9b-xfer/kit/01-setup.rsc"
BODY = b"STDLIB_SYNTHETIC_DATA" * 762 + b"x" * 17
BODY = (BODY + b"x" * 15257)[:15257]
CHECKS = []
def check(name, value):
    if not value: raise AssertionError(name)
    CHECKS.append(name)

def metadata(kind, inode, mode, size=0):
    return SimpleNamespace(st_dev=66304, st_ino=inode, st_uid=1000, st_gid=1000,
        st_mode=kind|mode, st_size=size, st_nlink=1, st_mtime_ns=100, st_ctime_ns=200)

class FakeOS:
    O_RDONLY=0; O_DIRECTORY=1; O_NOFOLLOW=2; O_CLOEXEC=4
    def __init__(self, mode):
        self.mode=mode
        self.nodes={"/data":metadata(stat.S_IFDIR,22549396,0o750),
          "/data/si9b-xfer":metadata(stat.S_IFDIR,27399923,0o755),
          "/data/si9b-xfer/kit":metadata(stat.S_IFDIR,27399924,0o755),
          TAR:metadata(stat.S_IFREG,601,0o644,168741376), RSC:metadata(stat.S_IFREG,602,0o644,15257)}
        self.fds={}; self.closed=[]; self.attempted=[]; self.reads=[]; self.count=10
        if mode=="wrong_data_id": self.nodes["/data"].st_ino+=1
        if mode=="wrong_xfer_id": self.nodes["/data/si9b-xfer"].st_ino+=1
        if mode=="wrong_kit_id": self.nodes["/data/si9b-xfer/kit"].st_ino+=1
        if mode=="tar_mode": self.nodes[TAR].st_mode=stat.S_IFREG|0o600
        if mode=="tar_symlink": self.nodes[TAR].st_mode=stat.S_IFLNK|0o644
        if mode=="tar_nlink": self.nodes[TAR].st_nlink=2
        if mode=="tar_size": self.nodes[TAR].st_size+=1
        if mode=="tar_owner": self.nodes[TAR].st_uid=0
        if mode=="rsc_size": self.nodes[RSC].st_size-=1
        if mode=="rsc_mode": self.nodes[RSC].st_mode=stat.S_IFREG|0o600
        if mode=="extra_xfer": self.nodes["/data/si9b-xfer/extra"]=metadata(stat.S_IFREG,603,0o644,1)
        if mode=="extra_kit": self.nodes["/data/si9b-xfer/kit/extra"]=metadata(stat.S_IFREG,603,0o644,1)
        if mode=="si9b_exists": self.nodes["/data/si9b"]=metadata(stat.S_IFDIR,603,0o755)
        sidecars={"tar_new":TAR+".sync-new", "tar_prev":TAR+".sync-prev", "rsc_new":RSC+".sync-new", "rsc_prev":RSC+".sync-prev"}
        if mode in sidecars:self.nodes[sidecars[mode]]=metadata(stat.S_IFREG,604,0o644,1)
    def uname(self):return SimpleNamespace(machine="aarch64")
    def getresuid(self):return (1000,1000,1000)
    def getresgid(self):return (1000,1000,1000)
    def path(self,name,parent):
        return name if parent is None else self.fds[parent][0]+"/"+name
    def stat(self,name,*,dir_fd=None,follow_symlinks=False):
        check(self.mode+":nofollow_stat",follow_symlinks is False)
        path=self.path(name,dir_fd)
        if path not in self.nodes:raise FileNotFoundError(path)
        return copy.copy(self.nodes[path])
    def fstat(self,fd):return copy.copy(self.fds[fd][1])
    def open(self,name,flags,*,dir_fd=None):
        check(self.mode+":nofollow_cloexec_open",(flags&self.O_NOFOLLOW) and (flags&self.O_CLOEXEC))
        path=self.path(name,dir_fd)
        if path not in self.nodes:raise FileNotFoundError(path)
        self.count+=1; self.fds[self.count]=(path,self.nodes[path]);return self.count
    def dup(self,fd):self.count+=1;self.fds[self.count]=self.fds[fd];return self.count
    def close(self,fd):
        self.attempted.append(fd)
        if self.mode=="close_failure" and self.fds[fd][0]=="/data/si9b-xfer":raise OSError("SYNTHETIC_CLOSE_FAILURE")
        self.closed.append(fd)
    @contextlib.contextmanager
    def scandir(self,fd):
        prefix=self.fds[fd][0]+"/"
        names=[name[len(prefix):] for name in self.nodes if name.startswith(prefix) and "/" not in name[len(prefix):]]
        yield iter(SimpleNamespace(name=name) for name in names)
    @contextlib.contextmanager
    def fdopen(self,fd,mode):
        path=self.fds[fd][0]
        check(self.mode+":only_rsc_content_open",path==RSC and mode=="rb")
        owner=self
        class Stream:
            def read(self,limit):
                owner.reads.append((path,limit))
                check(owner.mode+":bounded_rsc_read",limit==15258)
                if owner.mode=="replace_xfer":
                    owner.nodes["/data/si9b-xfer"]=metadata(stat.S_IFDIR,777,0o755)
                if owner.mode=="replace_tar":owner.nodes[TAR]=metadata(stat.S_IFREG,888,0o644,168741376)
                if owner.mode=="mutate_tar":owner.nodes[TAR].st_mtime_ns+=1
                if owner.mode=="rsc_short":return BODY[:-1]
                if owner.mode=="rsc_long":return BODY+b"x"
                return BODY
        try:yield Stream()
        finally:self.close(fd)


def run_case(mode, synthetic_expected_hash=True):
    fake=FakeOS(mode)
    argv=["STDLIB_DATA_REMOTE",json.dumps(IDS)]
    if mode=="invalid_ids":argv=["STDLIB_DATA_REMOTE",json.dumps({"data":True})]
    ns={"__name__":"stdlib_synthetic_only","hashlib":hashlib,"json":json,"os":fake,"stat":stat,
        "socket":SimpleNamespace(gethostname=lambda:"trader-test"),
        "sys":SimpleNamespace(platform="linux",version_info=(3,14,8),argv=argv)}
    body=[node for node in TREE.body if isinstance(node,(ast.Assign,ast.FunctionDef))]
    exec(compile(ast.Module(body=body,type_ignores=[]),"<remote-AST-stdlib-DATA-only>","exec"),ns)
    # Only this DATA namespace uses a known synthetic expected digest so the
    # full healthy metadata/retirement path can be exercised. Deployed source
    # c76 is untouched; an unmodified-c76 case below MUST reject these bytes.
    if synthetic_expected_hash:ns["RSC_SHA"]=hashlib.sha256(BODY).hexdigest()
    output=io.StringIO()
    with contextlib.redirect_stdout(output):code=ns["main"]()
    report=json.loads(output.getvalue())
    if mode=="healthy":
        check("synthetic_healthy_code",code==0)
        check("synthetic_healthy_original_directories_before_after",report["directories_before"]==IDS==report["directories_after"])
        check("synthetic_healthy_tar_metadata_only",report["tar"]["content_read"] is False and report["tar"]["sha256_status"]=="NOT_READ_OR_HASHED_METADATA_ONLY")
        check("synthetic_healthy_small_rsc_digest",report["rsc"]["sha256"]==hashlib.sha256(BODY).hexdigest())
        check("synthetic_healthy_sidecars",report["sidecars"]=="ALL_FOUR_SYNC_NEW_PREV_ABSENT")
    else:
        check(mode+":HOLD_exit",code==1 and report["status"]=="HOLD")
    check(mode+":no_tar_read",all(path==RSC for path,limit in fake.reads))
    check(mode+":all_owned_close_attempted_once",len(fake.attempted)==len(fake.fds) and len(set(fake.attempted))==len(fake.attempted))
    if mode!="close_failure":check(mode+":all_owned_synthetic_closed",set(fake.closed)==set(fake.fds))
    if mode=="invalid_ids":check("invalid_ids_before_open",not fake.fds)
    return {"mode":mode,"exit":code,"status":report["status"],"reads":len(fake.reads),"owned_fd_count":len(fake.fds)}

cases=[run_case(mode) for mode in ["healthy","wrong_data_id","wrong_xfer_id","wrong_kit_id","tar_mode","tar_symlink","tar_nlink","tar_size","tar_owner","rsc_size","rsc_mode","extra_xfer","extra_kit","si9b_exists","tar_new","tar_prev","rsc_new","rsc_prev","replace_xfer","replace_tar","mutate_tar","rsc_short","rsc_long","close_failure","invalid_ids"]]
cases.append(run_case("actual_c76_rejects_synthetic_body",False))
envelope=json.loads((BASE/"POST_JOIN_ENVELOPE_DRAFT.json").read_text(encoding="utf-8"))
check("envelope_source_pin",envelope["stdin_sha256"]==hashlib.sha256(RAW).hexdigest())
argv=envelope["argv"]
check("envelope_fixed_windows_ssh",argv[0]=="C:/Windows/System32/OpenSSH/ssh.exe")
check("envelope_fixed_target",argv[-2]=="trader@172.31.0.3" and argv[argv.index("-p")+1]=="22")
command=shlex.split(argv[-1]);check("envelope_python_stdin",command[:3]==["python3","-I","-"])
check("envelope_original_ids",json.loads(command[3])==IDS)
check("envelope_existing_120s",envelope["outer_timeout_seconds"]==120.0)
reads=[node for node in ast.walk(TREE) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="read"]
check("source_only_one_content_read",len(reads)==1 and ast.unparse(reads[0].args[0])=="RSC_SIZE + 1")
main=next(node for node in TREE.body if isinstance(node,ast.FunctionDef) and node.name=="main")
small_calls=[node for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="small_rsc_digest"]
check("source_content_reader_only_receives_rsc",len(small_calls)==1 and isinstance(small_calls[0].args[0],ast.Name) and small_calls[0].args[0].id=="rsc")
forbidden={"write","unlink","remove","mkdir","rmdir","rename","replace","chmod","chown","system","kill","popen"}
calls={node.func.attr for node in ast.walk(TREE) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)}
check("source_no_destructive_process_or_file_call",not(calls&forbidden))
check("source_c76_constant_exact",next(node.value.value for node in TREE.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=="RSC_SHA" for target in node.targets))=="c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb")
check("source_held",(BASE/"post_transfer_original_ids_DRAFT.py").read_bytes()==RAW)
report={"status":"STDLIB_SYNTHETIC_METADATA_AND_ENVELOPE_ONLY","source_sha256":hashlib.sha256(RAW).hexdigest(),"check_count":len(CHECKS),"checks":CHECKS,"cases":cases,
"actual_remote_or_native_filesystem":False,"actual_tar_or_RSC_read":False,"actual_SSH_or_lock_or_transfer":False,
"synthetic_positive_namespace_only":"RSC_SHA in DATA namespace set to real synthetic-body digest; deployed c76 unchanged. Unmodified c76 correctly rejected synthetic bytes. No native success/actual file hash claim.",
"limits":["Metadata snapshots are sequential, not an atomic filesystem transaction or perpetual currentness guarantee","No actual transfer, original directory continuity or native FD/close success measured"]}
(BASE/"STDLIB_SYNTHETIC_METADATA_PROOF.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"status":report["status"],"cases":len(cases),"checks":len(CHECKS),"source_sha256":report["source_sha256"],"actual_operation":False}))
