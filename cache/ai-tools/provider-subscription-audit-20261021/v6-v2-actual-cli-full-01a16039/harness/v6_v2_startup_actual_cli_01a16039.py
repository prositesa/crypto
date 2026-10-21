"""Actual isolated CLI harness: unchanged worker, real metadata, no injected imports."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time

MODE = sys.argv[1]
assert MODE in ("missing", "full")
ROOT = Path("/work")
HOME = Path.home()
assert HOME == Path("/home/tester") and os.environ.get("HOME") == str(HOME)
assert os.getuid() == 1000
SETUP = HOME / "ai-setup"
assert not SETUP.exists() and not (HOME / ".local").exists()
SETUP.mkdir(mode=0o700)
WORKER = SETUP / "install_verified_dsh_v6_startup_diagnostic.py"
copies = {
    "install_verified_dsh_v4.py": ROOT / "candidates-v4f/install_verified_dsh.py",
    "install_verified_dsh_v5_diagnostic.py": ROOT / "candidates-v5-diagnostic/install_verified_dsh.py",
    WORKER.name: ROOT / "candidates-v6-startup-v2/install_verified_dsh.py",
}
for name, source in copies.items():
    shutil.copyfile(source, SETUP/name)
    (SETUP/name).chmod(0o644)
fixture = json.loads((ROOT / "candidates-v6-startup-v2/previous-records.json").read_bytes())
for epoch, name in (("v1", "dsh-install-job-v1"), ("v5", "dsh-install-job-v5-diagnostic")):
    directory = SETUP/name
    directory.mkdir(mode=0o700)
    for filename, record in fixture[epoch].items():
        raw = (json.dumps(record["value"], sort_keys=True, allow_nan=False)+"\n").encode()
        assert len(raw) == record["size"] and hashlib.sha256(raw).hexdigest() == record["sha256"]
        path=directory/filename
        path.write_bytes(raw)
        path.chmod(0o600)
    (directory/"lock").touch(mode=0o600)

def historical_pins():
    paths = [SETUP/name for name in copies]
    for name in ("dsh-install-job-v1", "dsh-install-job-v5-diagnostic"):
        paths.extend((SETUP/name).iterdir())
    return {str(p.relative_to(SETUP)): {"sha256":hashlib.sha256(p.read_bytes()).hexdigest(), "mode":stat.S_IMODE(p.stat().st_mode),"uid":p.stat().st_uid} for p in paths}

before=historical_pins()
WHEEL_NAME="deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl"
WHEEL_SHA="71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"
if MODE == "full":
    source=Path("/wheel.whl")
    assert source.stat().st_size == 96833408 and hashlib.sha256(source.read_bytes()).hexdigest() == WHEEL_SHA
    shutil.copyfile(source,SETUP/WHEEL_NAME)
    (SETUP/WHEEL_NAME).chmod(0o600)

def cli(option):
    call=subprocess.run([sys.executable,"-I","-S","-B",str(WORKER),option],capture_output=True,timeout=10)
    assert not call.stderr, (option,call.returncode)
    return {"exit":call.returncode,"value":json.loads(call.stdout)}

started=time.monotonic()
ack=cli("--start-staged-install")
print(json.dumps({"event":"ack","result":ack},sort_keys=True),flush=True)
assert ack["exit"] == 0 and ack["value"]["status"] == "JOB_STARTED",ack
job=SETUP/"dsh-startup-diagnostic-job-v6"
polls=0
limit=time.monotonic()+(1005 if MODE == "full" else 50)
while True:
    assert not (HOME/".local").exists()
    status=cli("--staged-install-status")
    polls+=1
    if status["value"]["status"] in ("JOB_SUCCEEDED","JOB_FAILED","JOB_START_FAILED"):
        break
    assert status["value"]["status"] == "JOB_RUNNING",status
    assert time.monotonic()<limit,"bounded diagnostic poll expired"
    time.sleep(0.5)
terminal=status["value"]
print(json.dumps({"event":"terminal","result":status},sort_keys=True),flush=True)
raw=(job/"result.json").read_bytes()
assert len(raw)<=32768 and json.loads(raw)==terminal
assert terminal["purpose"] == "startup-diagnostic" and terminal["installed"] is False and terminal["install"] is None
assert terminal["source_sha256"]==before[WORKER.name]["sha256"] and terminal["wheel_sha256"]==WHEEL_SHA
job_pins={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in job.iterdir()}
duplicate=cli("--start-staged-install")
print(json.dumps({"event":"duplicate","result":duplicate},sort_keys=True),flush=True)
assert duplicate["exit"]==(0 if terminal["status"]=="JOB_SUCCEEDED" else 1) and duplicate["value"]==terminal
assert job_pins=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in job.iterdir()}
assert before==historical_pins()
assert stat.S_IMODE(job.stat().st_mode)==0o700 and job.stat().st_uid==1000
for name in ("job.json","worker.json","result.json","lock"):
    info=(job/name).lstat()
    assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o600 and info.st_uid==1000
assert not (HOME/".local").exists()
assert not list(SETUP.glob(".dsh-startup-*"))
if MODE=="missing":
    assert terminal["status"]=="JOB_FAILED" and terminal["error"]=="FileNotFoundError" and terminal["phase"]=="wheel-acquire"
    assert terminal["diagnostic"] is None and terminal["verification"] is None
else:
    assert (SETUP/WHEEL_NAME).stat().st_size==96833408 and hashlib.sha256((SETUP/WHEEL_NAME).read_bytes()).hexdigest()==WHEEL_SHA
    assert terminal["status"]=="JOB_SUCCEEDED",terminal
    diagnostic=terminal["diagnostic"]
    assert diagnostic["status"]=="version-passed" and diagnostic["installed"] is False
    assert len(diagnostic["probe_diagnostics"])==1
    probe=diagnostic["probe_diagnostics"][0]
    assert probe["check"]=="version" and probe["cap_seconds"]==15 and probe["status"]=="passed"
    assert len(probe["samples"])<=5
    for sample in probe["samples"]:
        if sample["available"]:
            assert len(sample["threads"])<=4 and sample["directory_entries_examined"]<=5
    assert terminal["verification"]["status"]=="diagnostic-verified"
negative_vectors=[]
extra=json.loads(json.dumps(terminal))
extra["raw_text"]="PUBLIC-REJECTED-TEST-TEXT"
vectors=[("extra-top-text",json.dumps(extra).encode()),("whole-file-overflow",b"X"*32769)]
if MODE=="missing":
    # These are explicit metadata corruption controls after the real terminal failure.
    # They are never vendor/sample evidence and never modify source or identity.
    bad=json.loads(json.dumps(terminal))
    bad["probe_diagnostics"]=[{"check":"version","cap_seconds":15,"effective_timeout_seconds":15,"samples":[],"resources_before":{"available":False,"error":"CountersUnavailable"},"status":"returned","exit":17,"stdout_bytes":16385,"stderr_bytes":0,"stdout_sha256":hashlib.sha256(b"").hexdigest(),"stderr_sha256":hashlib.sha256(b"").hexdigest()}]
    vectors.append(("failed-returned-probe-output-overflow",json.dumps(bad).encode()))
    bad=json.loads(json.dumps(bad))
    bad["probe_diagnostics"][0]["stdout_bytes"]=0
    bad["probe_diagnostics"][0]["samples"]=[{"available":False,"reason":"unavailable","slot":0,"elapsed_seconds":0,"raw_comm":"PUBLIC-REJECTED-TEST-TEXT"}]
    vectors.append(("failed-sample-extra-text",json.dumps(bad).encode()))
    bad=json.loads(json.dumps(bad))
    bad["probe_diagnostics"][0]["samples"]=[{"available":False,"reason":"unavailable","slot":0,"elapsed_seconds":0}]*6
    vectors.append(("failed-sample-count-overflow",json.dumps(bad).encode()))
try:
    for name,value in vectors:
        (job/"result.json").write_bytes(value)
        rejected=cli("--staged-install-status")
        assert rejected["exit"]==0 and rejected["value"]["status"]=="JOB_UNKNOWN",name
        repeated=cli("--start-staged-install")
        assert repeated["exit"]==1 and repeated["value"]["status"]=="JOB_UNKNOWN",name
        negative_vectors.append({"name":name,"status":"JOB_UNKNOWN","relaunch":False})
finally:
    (job/"result.json").write_bytes(raw)
assert cli("--staged-install-status")["value"]==terminal
assert job_pins=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in job.iterdir()}
assert before==historical_pins() and not (HOME/".local").exists()
print(json.dumps({"mode":MODE,"status":"PASS_DIAGNOSTIC_ONLY","HOME":"/home/tester","HOME_unchanged":Path.home()==HOME,"source_import_injection":False,"worker_identity_injection":False,"network":"none","account_mounts":False,"seconds":round(time.monotonic()-started,3),"ack":ack,"polls":polls,"terminal_bytes":len(raw),"terminal_raw_sha256":hashlib.sha256(raw).hexdigest(),"terminal":terminal,"duplicate_start_same_terminal":True,"job_pins":job_pins,"historical_pins_before":before,"historical_pins_after":historical_pins(),"local_prefix_and_launcher_absent":True,"temporary_extraction_removed":True,"actual_cli_owned_result_corruption_controls":negative_vectors,"real_terminal_restored_exactly":True},sort_keys=True))
