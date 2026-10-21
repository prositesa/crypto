"""DIAGNOSTIC ONLY: real unchanged worker, no wheel/vendor/accounts/network."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def openat_identity(pid):
    directory_fd = os.open("/proc/" + str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        descriptor = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory_fd)
        try:
            raw = os.read(descriptor, 8193)
        finally:
            os.close(descriptor)
    finally:
        os.close(directory_fd)
    assert len(raw) <= 8192
    fields = raw.rsplit(b")", 1)[1].split()
    return {"start_ticks": int(fields[19]), "pgid": int(fields[2]), "sid": int(fields[3])}

mode = sys.argv[1]
assert mode in ("actual-cli", "traced-launcher")
root = Path("/work")
source = root / "candidates-v4d/install_verified_dsh.py"
pins = json.loads((root / "frozen-v4d-pins.json").read_text())
assert hashlib.sha256(source.read_bytes()).hexdigest() == pins[source.name]
home = Path.home()
assert home == Path("/home/tester")
original_home = os.environ.get("HOME")
setup = home / "ai-setup"
setup.mkdir()
deployed = setup / "install_verified_dsh_v4.py"
shutil.copyfile(source, deployed)
assert not list(setup.glob("*.whl"))
assert not (home / ".dsh").exists()
job = setup / "dsh-install-job-v1"
started = time.monotonic()

def emit(value):
    print(json.dumps(value, sort_keys=True), flush=True)

def call(option):
    value = subprocess.run([sys.executable, "-I", "-S", "-B", str(deployed), option],
                           capture_output=True, text=True, timeout=15)
    emit({"event": "cli", "option": option, "exit": value.returncode,
          "stdout": value.stdout[:32768], "stderr": value.stderr[:32768]})
    try:
        return json.loads(value.stdout)
    except ValueError:
        return {}

def metadata():
    value = {"event": "fixed-metadata", "files": {}, "seconds": round(time.monotonic()-started, 3)}
    if job.is_dir():
        value["job_names"] = sorted(path.name for path in job.iterdir())
        for name in ("job.json", "worker.json", "result.json"):
            path = job / name
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= 32768:
                value["files"][name] = json.loads(path.read_text())
        pid = value["files"].get("worker.json", {}).get("identity", {}).get("pid")
        if type(pid) is int and pid > 0:
            try:
                value["worker_stat"] = (Path("/proc") / str(pid) / "stat").read_text()[:8192]
            except OSError as error:
                value["worker_proc_error"] = type(error).__name__
    emit(value)

processes = []
if mode == "actual-cli":
    launch = call("--start-staged-install")
else:
    spec = importlib.util.spec_from_file_location("exact_candidate_diagnostic", source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    output_path = Path("/tmp/owned-worker-diagnostic-output-01a16039.txt")
    with output_path.open("xb") as output:
        os.chmod(output_path, 0o600)
        def launcher(argv, *, cwd, env):
            assert argv == [sys.executable, "-I", "-S", "-B", str(deployed), "--run-staged-install-job"]
            modified = argv[:4] + [str(root / "worker-trace-openat-diagnostic-01a16039.py"), str(deployed)]
            process = subprocess.Popen(modified, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=output, start_new_session=True,
                                       close_fds=True)
            task_stat = Path("/proc/{0}/task/{0}/stat".format(process.pid)).read_text()
            fields = task_stat.rsplit(")", 1)[1].split()
            emit({"event": "parent-task-stat-identity", "pid": process.pid, "start_ticks": int(fields[19]), "pgid": int(fields[2]), "sid": int(fields[3])})
            emit({"event": "parent-openat-stat-identity", "pid": process.pid, **openat_identity(process.pid)})
            processes.append(process)
            return process.pid
        launch = module.start_staged_job(home, launcher=launcher)
        emit({"event": "diagnostic-launch", "result": launch,
              "injections": ["parent import", "launcher callback", "exception-only tracing child wrapper", "child streams captured to fixed /tmp file"],
              "acceptance_evidence": False})
        while time.monotonic() - started < 28 and processes[0].poll() is None:
            time.sleep(0.2)
    emit({"event": "worker-diagnostic-output", "exit": processes[0].poll(),
          "text": output_path.read_text()[:32768], "bytes": output_path.stat().st_size})

if mode == "actual-cli":
    for _ in range(3):
        time.sleep(0.5)
        status = call("--staged-install-status")
        metadata()
        if status.get("status") in ("JOB_SUCCEEDED", "JOB_FAILED", "JOB_START_FAILED"):
            break
else:
    metadata()

assert os.environ.get("HOME") == original_home
assert not (home / ".dsh").exists()
assert hashlib.sha256(deployed.read_bytes()).hexdigest() == pins[source.name]
emit({"event": "diagnostic-complete", "mode": mode,
      "source_sha256": pins[source.name], "HOME_unchanged": True,
      "wheel_present": False, "vendor_executed": False,
      "acceptance_evidence": False, "seconds": round(time.monotonic()-started, 3)})
