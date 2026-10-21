"""Pure known-v6 status reader. Prepared only; root controls every SSH invocation."""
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

def main():
    source="/home/trader/ai-setup/install_verified_dsh_v6_startup_diagnostic.py"
    # timeout wraps the entire status interpreter; no start/install/help/vendor option.
    command=("if [ -f "+shlex.quote(source)+" ]; then exec /usr/bin/timeout -s KILL 5 /usr/local/bin/python3 -I -S -B "+shlex.quote(source)+" --staged-install-status; else printf '%s\\n' '{\"status\":\"SCRIPT_ABSENT\"}'; fi")
    return save_observation("router-v6-startup-status-",command)

if __name__=="__main__":
    raise SystemExit(main())
