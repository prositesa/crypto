"""Pure v6 terminal identity plus exact old v1/v5 pins; prepared, never executed here."""
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import threading
import time

OUTPUT_CAP=32768
REMOTE_SECONDS=5
TRANSPORT_SECONDS=35

def bounded_ssh(argv):
    """Capture <=32KiB combined plus overflow sentinel; never retain SSH error text."""
    started=time.monotonic()
    process=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    buffers=[bytearray(),bytearray()]
    lock=threading.Lock()
    stopped=threading.Event()
    ended=[threading.Event(),threading.Event()]
    errors=[]
    overflow=[]
    def reader(index,stream):
        try:
            while not stopped.is_set():
                block=stream.read(1024)
                if not block:
                    break
                with lock:
                    remaining=OUTPUT_CAP+1-sum(map(len,buffers))
                    buffers[index].extend(block[:max(0,remaining)])
                    if len(block)>remaining or sum(map(len,buffers))>OUTPUT_CAP:
                        overflow.append(True)
                        stopped.set()
        except OSError:
            errors.append(True)
        finally:
            ended[index].set()
    threads=[threading.Thread(target=reader,args=(i,s),daemon=True) for i,s in enumerate((process.stdout,process.stderr))]
    for thread in threads:
        thread.start()
    timed_out=False
    try:
        while not (process.poll() is not None and all(event.is_set() for event in ended)):
            if overflow or errors:
                break
            if time.monotonic()-started>=TRANSPORT_SECONDS:
                timed_out=True
                break
            time.sleep(0.01)
    finally:
        stopped.set()
        if process.poll() is None:
            process.kill()  # Local SSH child only; no router PID/process is signalled.
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            errors.append(True)
        for stream in (process.stdout,process.stderr):
            stream.close()
        for thread in threads:
            thread.join(timeout=0.25)
    stdout,stderr=map(bytes,buffers)
    info={"exit":process.returncode,"stdout_bytes_captured":len(stdout),"stderr_bytes_captured":len(stderr),"stdout_sha256":hashlib.sha256(stdout).hexdigest(),"stderr_sha256":hashlib.sha256(stderr).hexdigest(),"remote_timeout_seconds":REMOTE_SECONDS,"transport_timeout_seconds":TRANSPORT_SECONDS,"combined_capture_cap_bytes":OUTPUT_CAP,"overflow_sentinel_bytes":1,"raw_stderr_saved":False}
    if timed_out or overflow or errors:
        info["status"]="UNKNOWN_TRANSPORT_TIMEOUT" if timed_out else "UNKNOWN_OUTPUT_LIMIT" if overflow else "UNKNOWN_TRANSPORT_READ"
    else:
        try:
            info["result"]=json.loads(stdout)
        except (ValueError,UnicodeError):
            info["status"]="UNKNOWN_UNPARSED_OUTPUT"
    return info

def ssh_argv(command):
    # Exact existing v5 host/identity/options; the credential file is never read here.
    return ["ssh","-i",str(Path.home()/".ssh/trader_vps_ed25519"),"-p","22","-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=10","--","trader@172.31.0.2",command]

def save_observation(prefix,command):
    label,=sys.argv[1:]
    assert label.isascii() and label.isalnum() and len(label)<=30
    target=Path(__file__).resolve().parent/(prefix+label+".json")
    assert not target.exists()
    receipt={"started_utc":datetime.datetime.now(datetime.UTC).isoformat(),"job_launch_performed":False,"vendor_launches":0,"model_calls":0,"account_files_read":False,"router_file_writes":False,"purpose":"startup-diagnostic/version only; no installed success inferred"}
    started=time.monotonic()
    try:
        receipt.update(bounded_ssh(ssh_argv(command)))
    except OSError:
        receipt.update(exit=None,status="UNKNOWN_LOCAL_SSH_ERROR")
    receipt["seconds"]=round(time.monotonic()-started,3)
    with target.open("x",encoding="utf-8",newline="\n") as stream:
        stream.write(json.dumps(receipt,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(receipt,sort_keys=True,allow_nan=False))
    return 0 if receipt.get("exit")==0 and "result" in receipt else 2

REMOTE = 'import contextlib,fcntl,hashlib,json,math,os,pathlib,stat\nh=pathlib.Path.home();assert h==pathlib.Path("/home/trader")\nsetup=h/"ai-setup";uid=os.getuid()\nSOURCES={"v1":("install_verified_dsh_v4.py",41753,"fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"),"v5":("install_verified_dsh_v5_diagnostic.py",53244,"7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"),"v6":("install_verified_dsh_v6_startup_diagnostic.py",95943,"6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f")}\nDIRECTORIES={"v1":"dsh-install-job-v1","v5":"dsh-install-job-v5-diagnostic","v6":"dsh-startup-diagnostic-job-v6"}\nOLD={"v1":{"job.json":(389,"72eec43edc850e49704ab6175ae9597fa3455967d0f3ff732239bde918febc62"),"worker.json":(193,"ee1ed31c649840c293434826971b00092ad3dd49853633618fa94de706903eda"),"result.json":(698,"485d134ffa88ddb5d34ca69ce8263f5d881b1f547f770c5c7344441683746b00")},"v5":{"job.json":(414,"653137f7c891a799929aebbbf4580d2fbdd333ff982499c4fd6448c9d8e50841"),"worker.json":(193,"f486c8daf54386e9b4b7bab2bf1e3fe1f1082862caebb2afe35e25b4a32d96aa"),"result.json":(2144,"38511301939072e7667f1b3739623f776149c37ffc50d55298b7aa4110eaecae")}}\nWHEEL="71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"\nERRORS={"TimeoutExpired","DeadlineExpired","InstallError","OSError","ValueError","TypeError","FileNotFoundError","PermissionError","BlockingIOError","RuntimeError","OtherError","InvalidReceipt"}\nPHASES={"start","recovery-preconditions","platform","wheel-acquire","wheel-extract","vendor-version","verify-preserved-predecessors-and-absence","diagnostic","diagnostic-verification","terminal-validation","worker-launch-or-identity"}\ndef directory(path,mode=None):\n s=path.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==uid and (mode is None or stat.S_IMODE(s.st_mode)==mode)\ndef record(path,cap,mode):\n fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)\n with os.fdopen(fd,"rb") as stream:\n  s=os.fstat(stream.fileno());assert stat.S_ISREG(s.st_mode) and s.st_uid==uid and stat.S_IMODE(s.st_mode)==mode and s.st_size<=cap\n  raw=stream.read(cap+1);assert len(raw)<=cap and len(raw)==s.st_size\n return raw,{"sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw),"mode":oct(stat.S_IMODE(s.st_mode)),"uid":s.st_uid}\ndef absent(relative):\n path=h\n parts=pathlib.PurePosixPath(relative).parts\n for index,name in enumerate(parts):\n  path=path/name\n  try:s=path.lstat()\n  except FileNotFoundError:return True\n  if index==len(parts)-1:return False\n  assert stat.S_ISDIR(s.st_mode) and s.st_uid==uid\n return False\nout={"status":"TERMINAL_IDENTITY_OBSERVED","file_writes":False,"vendor_launches":0,"account_files_read":False,"sources":{},"historical":{},"records":{},"lock_free":{},"worker_identity_is_record_only_not_live_process_claim":True,"full_result_schema_validation":"separate pinned --staged-install-status reader","wheel_bytes_read":False}\ntry:\n directory(h);directory(setup)\n with contextlib.ExitStack() as stack:\n  for epoch in ("v1","v5","v6"):\n   d=setup/DIRECTORIES[epoch];directory(d,0o700)\n   names=set()\n   with os.scandir(d) as entries:\n    for entry in entries:\n     names.add(entry.name)\n     if len(names)>4:raise ValueError()\n   assert names=={"job.json","worker.json","result.json","lock"} or (epoch=="v6" and names=={"job.json","result.json","lock"})\n   fd=os.open(d/"lock",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK);stack.callback(os.close,fd)\n   s=os.fstat(fd);assert stat.S_ISREG(s.st_mode) and s.st_uid==uid and stat.S_IMODE(s.st_mode)==0o600 and s.st_size==0\n   try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)\n   except BlockingIOError:out["lock_free"][epoch]=False;raise\n   out["lock_free"][epoch]=True\n  for epoch in ("v1","v5","v6"):\n   source,size,digest=SOURCES[epoch]\n   raw,meta=record(setup/source,131072,0o644);assert len(raw)==size and meta["sha256"]==digest\n   out["sources"][epoch]=meta\n   d=setup/DIRECTORIES[epoch]\n   if epoch in OLD:\n    rows={}\n    for name,(size,digest) in OLD[epoch].items():\n     raw,meta=record(d/name,32768,0o600);assert len(raw)==size and meta["sha256"]==digest;rows[name]=meta\n    out["historical"][epoch]={"exact_pinned_source_and_records_unchanged":True,"records":rows}\n  d=setup/DIRECTORIES["v6"]\n  raw,meta=record(d/"job.json",32768,0o600);job=json.loads(raw)\n  assert set(job)=={"owner","version","source_sha256","source_name","wheel_sha256","wheel_size","job_id","started_monotonic"}\n  assert job["owner"]=="verified-dsh-startup-diagnostic-job-v6-v1" and job["source_sha256"]==SOURCES["v6"][2] and job["source_name"]==SOURCES["v6"][0] and job["wheel_sha256"]==WHEEL and job["wheel_size"]==96833408 and job["version"]=="0.2.1-rc.2"\n  assert type(job["job_id"]) is str and len(job["job_id"])==32 and all(c in "0123456789abcdef" for c in job["job_id"])\n  assert type(job["started_monotonic"]) in (int,float) and math.isfinite(job["started_monotonic"])\n  meta["value"]=job;out["records"]["job.json"]=meta\n  raw,meta=record(d/"result.json",32768,0o600);result=json.loads(raw)\n  assert result["status"] in ("JOB_FAILED","JOB_START_FAILED","JOB_SUCCEEDED") and result["job_id"]==job["job_id"] and result["owner"]==job["owner"] and result["source_sha256"]==SOURCES["v6"][2] and result["wheel_sha256"]==WHEEL and result["purpose"]=="startup-diagnostic" and result["installed"] is False and result["install"] is None\n  summary={k:result[k] for k in ("status","job_id","owner","source_sha256","wheel_sha256","purpose","installed","install")}\n  if "error" in result:assert result["error"] in ERRORS;summary["error"]=result["error"]\n  if "phase" in result:assert result["phase"] in PHASES;summary["phase"]=result["phase"]\n  if "operation" in result:assert result["operation"] in ("diagnostic","diagnostic-verification","terminal-validation");summary["operation"]=result["operation"]\n  meta["identity_summary"]=summary;out["records"]["result.json"]=meta\n  if (d/"worker.json").exists() or (d/"worker.json").is_symlink():\n   raw,meta=record(d/"worker.json",32768,0o600);worker=json.loads(raw)\n   assert set(worker)=={"job_id","identity"} and worker["job_id"]==job["job_id"]\n   ident=worker["identity"];assert set(ident)=={"pid","uid","pgid","sid","start_ticks","boot_id"}\n   assert all(type(ident[k]) is int and 0<=ident[k]<=2**64-1 for k in ("pid","uid","pgid","sid","start_ticks")) and ident["pid"]>0 and ident["uid"]==uid and ident["pgid"]==ident["pid"] and ident["sid"]==ident["pid"]\n   assert type(ident["boot_id"]) is str and len(ident["boot_id"])==36 and all(c in "0123456789abcdef-" for c in ident["boot_id"])\n   meta["value"]=worker;out["records"]["worker.json"]=meta\n  else:\n   assert result["status"]=="JOB_START_FAILED";out["records"]["worker.json"]={"absent":True}\n  out["prefix_absent"]=absent(".local/opt/dsh-0.2.1-rc.2")\n  out["launcher_absent"]=absent(".local/bin/dsh")\nexcept Exception as error:\n name=type(error).__name__;out={"status":"UNKNOWN_IDENTITY_OR_LOCK","error":name if name in {"AssertionError","ValueError","OSError","FileNotFoundError","PermissionError","BlockingIOError","KeyError","TypeError"} else "OtherError","file_writes":False,"vendor_launches":0,"account_files_read":False}\nprint(json.dumps(out,sort_keys=True,allow_nan=False))\n'

def main():
    command="exec /usr/bin/timeout -s KILL 5 /usr/local/bin/python3 -I -S -c "+shlex.quote(REMOTE)
    return save_observation("router-v6-terminal-identity-",command)

if __name__=="__main__":
    raise SystemExit(main())
