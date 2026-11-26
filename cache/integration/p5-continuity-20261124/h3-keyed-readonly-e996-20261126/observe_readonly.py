"""ONE proposed Root readonly observation of e996's own failed keyed fixture.

Author never invokes main. No signal, unlink, chmod, marker/census publication,
vault content read, source change, test, build or acceptance operation exists.
"""

import hashlib
import importlib.util
import json
import shlex
import sys
from pathlib import Path

FROZEN = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P5-H3-KEYED-E99601-NATIVE")
HOST_GATE_SHA = "6053afd571cf79b1fd403e9b0a8913fd2f04955f1eed8f1bd648486efc344916"
OUT = Path(__file__).resolve().parent

NATIVE = r'''
import fcntl, hashlib, importlib.util, json, os, select, stat, sys
from pathlib import Path

RUN = "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3"
DEV, INO = 21, 27792857
GATE_SHA = "6053afd571cf79b1fd403e9b0a8913fd2f04955f1eed8f1bd648486efc344916"
BINDING_SHA = "c7126ef3d5d40962def56ecfcf305e58198ec70aac475458c335d8e16bd970e0"
source = Path("/scratch/linux-gate-installed-role") / RUN / "source/work"
path = source / "scripts/linux_gate.py"
raw = path.read_bytes()
if hashlib.sha256(raw).hexdigest() != GATE_SHA:
    raise RuntimeError("E996_READ_REFUSED:ORIGINAL_GATE_BYTES")
spec = importlib.util.spec_from_file_location("_e996_original_readonly", path)
if spec is None:
    raise RuntimeError("E996_READ_REFUSED:ORIGINAL_GATE_LOADER")
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
exec(compile(raw, str(path), "exec"), gate.__dict__)
if os.getresuid() != (0,0,0) or os.getresgid() != (0,0,0):
    raise RuntimeError("E996_READ_REFUSED:ROOT")
if gate.this_target_problems(gate.target_hostname("test3")):
    raise RuntimeError("E996_READ_REFUSED:TARGET")
control = gate._root_role_module()
timer = control._timer(2)
scope = None
fds = []
report = {"kind":"E996_CURRENT_READONLY_METADATA_NOT_NATIVE_ACCEPTANCE",
          "run":RUN,"cleanup_performed":False,"native_case_accepted":False,
          "phase_accepted":False}

def active():
    control._role_active(timer)

def require(value, reason):
    if not value:
        raise RuntimeError("E996_READ_REFUSED:" + reason)

def meta(info):
    return {"dev":info.st_dev,"ino":info.st_ino,"mode":info.st_mode,
            "mode_octal":oct(stat.S_IMODE(info.st_mode)),"uid":info.st_uid,
            "gid":info.st_gid,"nlink":info.st_nlink,"size":info.st_size,
            "mtime_ns":info.st_mtime_ns,"ctime_ns":info.st_ctime_ns}

def directory(name, parent=None):
    active()
    fd = os.open(name, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC, dir_fd=parent)
    fds.append(fd)
    return fd

def record(name, cap=4096):
    active()
    data = control._role_file_bytes(scope.directory, name, cap)
    body = json.loads(data)
    require(type(body) is dict, "RECORD_SHAPE")
    return body, hashlib.sha256(data).hexdigest()

def binding_bytes():
    # ORIGINAL _ROOT_ROLE_START read(..., immutable=False) metadata contract.
    active()
    fd=os.open("binding.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=scope.directory)
    try:
        before=meta(os.fstat(fd))
        require(stat.S_ISREG(before["mode"]) and (before["uid"],before["gid"],before["nlink"])==(0,0,1)
                and not before["mode"]&0o022 and 0<before["size"]<=4194304,"BINDING_METADATA")
        chunks=[]
        count=0
        while chunk:=os.read(fd,65536):
            active()
            count+=len(chunk)
            require(count<=before["size"],"BINDING_SIZE")
            chunks.append(chunk)
        require(count==before["size"] and meta(os.fstat(fd))==before and
                meta(os.stat("binding.json",dir_fd=scope.directory,follow_symlinks=False))==before,"BINDING_CHANGED")
        return b"".join(chunks)
    finally:
        os.close(fd)

def held_entries(fd, prefix):
    active()
    names = sorted(os.listdir(fd))
    require(len(names) <= 32, "FIXTURE_ENTRY_BOUND")
    rows = []
    for name in names:
        active()
        require(name not in {"", ".", ".."} and "/" not in name, "ENTRY_NAME")
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        rows.append({"path":prefix+"/"+name,"metadata":meta(info)})
    return rows

try:
    scope = gate._RootRoleScope(RUN)
    require(scope.directory is not None, "NAMESPACE_ABSENT")
    require((os.fstat(scope.directory).st_dev,os.fstat(scope.directory).st_ino)==(DEV,INO),"CREATION")
    report["namespace"] = meta(os.fstat(scope.directory))
    scope.verify()
    names = sorted(os.listdir(scope.directory))
    require(len(names) <= 64,"OWN_TOPLEVEL_BOUND")
    report["top_level"] = names
    binding = binding_bytes()
    require(hashlib.sha256(binding).hexdigest()==BINDING_SHA,"BINDING_CHANGED")
    bootstrap, bootstrap_sha = record("bootstrap-owner.json")
    owner, owner_sha = record("owner.json")
    require(bootstrap["run"]==owner["run"]==RUN,"OWNER_RUN")
    require((bootstrap["dev"],bootstrap["ino"])==(DEV,INO),"OWNER_CREATION")
    require(bootstrap["pid"]==bootstrap["pgid"]==bootstrap["session"]==owner["pid"]==owner["pgid"],"OWNER_GROUP")
    require(bootstrap["start_ticks"]==owner["leader_start"],"OWNER_BIRTH")
    require(gate._root_role_native_namespaces()==bootstrap["namespaces"],"NAMESPACE_VIEW")
    boot = gate._root_role_boot_id(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii"))
    require(boot==bootstrap["boot_id"],"BOOT")
    pid = bootstrap["pid"]
    require(type(pid) is int and pid>1,"OWNER_PID")
    try:
        pidfd = os.pidfd_open(pid)
    except ProcessLookupError:
        pidfd_state = "ABSENT"
    else:
        try:
            pidfd_state = "EXITED" if select.select([pidfd],[],[],0)[0] else "LIVE_OR_REUSED_HOLD"
        finally:
            os.close(pidfd)
    start = gate.process_start(pid)
    members = gate.group_members(owner["pgid"])
    report["owner"]={"bootstrap":bootstrap,"bootstrap_sha256":bootstrap_sha,
                     "record":owner,"record_sha256":owner_sha,"pidfd_now":pidfd_state,
                     "process_start_now":start,"group_members_now":members}
    require(pidfd_state in {"ABSENT","EXITED"} and start is None and not members,"OWNER_NOT_PROVEN_DEAD")
    control._role_uid_preabsence(frozenset({1000,1001,1010,1012}))
    report["fixture_uids_now"]="ORIGINAL_PREABSENCE_PASSED"

    root = directory("/")
    data = directory("data",root)
    runs = directory("test-runs",data)
    for fd in (data,runs):
        native = os.fstat(fd)
        require((native.st_uid,native.st_gid) in {(0,0),(1000,1000)} and not native.st_mode&0o022,"LEASE_PARENT")
    lock = os.open(".runner.lock",os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=runs)
    fds.append(lock)
    lock_info = meta(os.fstat(lock))
    require(stat.S_ISREG(lock_info["mode"]) and lock_info["nlink"]==1 and
            (lock_info["uid"],lock_info["gid"]) in {(0,0),(1000,1000)} and not lock_info["mode"]&0o022,"LEASE_FILE")
    lock_bytes = os.pread(lock,4097,0)
    require(len(lock_bytes)<=4096,"LEASE_SIZE")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    report["kernel_flock"]="EXCLUSIVE_ACTUALLY_ACQUIRED_WITHOUT_FILE_WRITE"

    retirement, retirement_sha = record("retirement.json",16384)
    require(retirement["format"]=="linux-gate.role-retirement.v1","RETIREMENT_SCHEMA")
    expected = retirement["prefixes"]
    fixed = (*control.ROLE_PREFIXES,control.METADATA_PREFIX,control.GATE_READ_PREFIX)
    require(set(expected)==set(fixed),"FIXED_PREFIX_SET")
    prefix_rows = []
    for path_text in fixed:
        active()
        try:
            info = Path(path_text).lstat()
        except FileNotFoundError:
            prefix_rows.append({"path":path_text,"state":"ABSENT"})
        else:
            require([info.st_dev,info.st_ino]==expected[path_text]["identity"],"PRESENT_PREFIX_REPLACED")
            prefix_rows.append({"path":path_text,"state":"PRESENT_OWN_IDENTITY","metadata":meta(info)})
    report["prefixes"] = prefix_rows
    report["retirement_sha256"] = retirement_sha
    runtime = directory("/run/trader-sbox")
    runtime_info = meta(os.fstat(runtime))
    require([runtime_info["dev"],runtime_info["ino"]]==expected["/run/trader-sbox"]["identity"],"RUNTIME_REPLACED")
    state = directory("keyed-state",runtime)
    vault = directory("vault",state)
    backup = directory("backup",vault)
    for fd in (state,vault,backup):
        info = os.fstat(fd)
        require((info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(1010,1010,0o700),"FIXTURE_DIRECTORY")
    rows = held_entries(vault,"/run/trader-sbox/keyed-state/vault")
    rows += held_entries(backup,"/run/trader-sbox/keyed-state/vault/backup")
    report["fixture_metadata"] = rows
    report["violating_regular_files"] = [r for r in rows if stat.S_ISREG(r["metadata"]["mode"]) and
        (r["metadata"]["nlink"]!=1 or r["metadata"]["size"]>control.ROLE_ARTIFACT_LIMIT)]
    groups = {}
    for row in rows:
        info=row["metadata"]
        if stat.S_ISREG(info["mode"]):
            groups.setdefault((info["dev"],info["ino"]),[]).append(row)
    report["literal_vault_inode_groups"]=[{"dev":key[0],"ino":key[1],"paths":[r["path"] for r in group],
         "observed_nlink":group[0]["metadata"]["nlink"],"all_observed_links_inside_literal_vault":len(group)==group[0]["metadata"]["nlink"]}
         for key,group in sorted(groups.items())]
    try:
        control._role_gate_data().prove_restored(scope.directory)
    except Exception as error:
        report["data_restoration_read"]={"state":"ORIGINAL_REFUSAL","type":type(error).__name__}
    else:
        report["data_restoration_read"]={"state":"ORIGINAL_METADATA_PROOF_PASSED"}
    report["data_metadata"] = meta(Path("/data").lstat())
    again = held_entries(vault,"/run/trader-sbox/keyed-state/vault") + held_entries(backup,"/run/trader-sbox/keyed-state/vault/backup")
    require(again==rows,"FIXTURE_METADATA_CHANGED")
    require(meta(os.fstat(lock))==lock_info and os.pread(lock,4097,0)==lock_bytes and
            meta(os.stat(".runner.lock",dir_fd=runs,follow_symlinks=False))==lock_info,"LEASE_CHANGED")
    scope.verify()
    active()
finally:
    for fd in reversed(fds):
        os.close(fd)
    if scope is not None:
        scope.close()
    control._role_close((timer,))
print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
'''


def main() -> None:
    path = FROZEN / "scripts/linux_gate.py"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != HOST_GATE_SHA:
        raise RuntimeError("ORIGINAL_FROZEN_GATE_CHANGED")
    spec = importlib.util.spec_from_file_location("_e996_host_original_readonly", path)
    if spec is None:
        raise RuntimeError("ORIGINAL_HOST_GATE_UNAVAILABLE")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    exec(compile(raw, str(path), "exec"), gate.__dict__)
    link = gate.RouterLink.default("test3")
    gate.check_target(link, OUT)
    command = shlex.join(("exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c", NATIVE))
    code, stdout = link.remote(command, cwd=OUT, log=OUT / "actual-readonly.log")
    result = {"exit":code,"stdout":stdout,"native_source_sha256":hashlib.sha256(NATIVE.encode()).hexdigest(),
              "read_only":True,"cleanup_performed":False,"target":"test3"}
    (OUT / "actual-readonly.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
