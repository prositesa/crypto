"""One bounded observation of the already approved same-task handoff plan."""

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = REPO / ".cache/integration/sync-retired-worktree-20261201/scripts/sync_state.py"
CANON_SOURCE = REPO / "scripts/sync_state.py"
EXPECTED_SHA = "ebe28fd74005fe04bc40e2f6398eced19b772d258ff97d6e119d94700a1d7a40"
OLD_CREATED = "2026-11-26T07:02:08.3563220Z"
OLD_PID = 126688
RECEIPT = REPO / ".cache/integration/p8-sync-attempts-01a2302b.json"


def utc():
    return datetime.now(UTC).isoformat()


def quote(value):
    return "'" + value.replace("'", "''") + "'"


def source_matches():
    return hashlib.sha256(CANON_SOURCE.read_bytes()).hexdigest() == EXPECTED_SHA


def main():
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED_SHA
    spec = importlib.util.spec_from_file_location("qualified_handoff_protocol", SOURCE)
    assert spec and spec.loader
    tool = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)
    assert tool.LOCK_WAIT_S == 60 and tool.LOCK_POLL_S == 1
    ctx = tool.make_context(REPO, runner=tool.run_process, environ=os.environ, home=Path("C:/Users/NSDAA"), system="Windows", create=False)
    executable, arguments = tool.task_parts(ctx, Path(sys.executable))
    ps = r"""
$service=New-Object -ComObject 'Schedule.Service'
$service.Connect()
$task=$service.GetFolder('\').GetTask('CRYPTO sync')
$actions=$task.Definition.Actions
$pathOK=$false;$argsOK=$false
if($actions.Count -eq 1){
  $action=$actions.Item(1)
  $pathOK=([IO.Path]::GetFullPath($action.Path).ToLowerInvariant() -eq EXPECTED_EXE)
  $argsOK=($action.Arguments -ceq EXPECTED_ARGS)
}
$instances=@($task.GetInstances(0)|ForEach-Object{
  $instance=$_
  $process=Get-CimInstance Win32_Process -Filter ('ProcessId='+$instance.EnginePID)
  [pscustomobject]@{pid=[int]$instance.EnginePID;instance=$instance.InstanceGuid;image=$process.Name;created=if($process){$process.CreationDate.ToUniversalTime().ToString('o')}else{$null}}
})
$old=Get-CimInstance Win32_Process -Filter 'ProcessId=126688'
[pscustomobject]@{enabled=[bool]$task.Enabled;state=[int]$task.State;action_count=[int]$actions.Count;path_matches=$pathOK;arguments_match=$argsOK;instances=$instances;old_process=if($old){[pscustomobject]@{pid=[int]$old.ProcessId;image=$old.Name;created=$old.CreationDate.ToUniversalTime().ToString('o')}}else{$null}}|ConvertTo-Json -Depth 7 -Compress
""".replace("EXPECTED_EXE", quote(os.path.normcase(os.path.abspath(executable)))).replace("EXPECTED_ARGS", quote(arguments))

    def task_snapshot(timeout=tool.NETWORK_TIMEOUT_S):
        done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True, check=True, timeout=timeout)
        return json.loads(done.stdout)

    def valid_definition(value):
        return value["enabled"] and value["action_count"] == 1 and value["path_matches"] and value["arguments_match"]

    def old_identity(value):
        old = value["old_process"]
        return old and old["pid"] == OLD_PID and old["image"] == "pythonw.exe" and old["created"] == OLD_CREATED

    def valid_old_task(value):
        return valid_definition(value) and old_identity(value) and len(value["instances"]) == 1 and value["instances"][0]["pid"] == OLD_PID and value["instances"][0]["created"] == OLD_CREATED

    result = {"kind":"same-task-handoff", "started_utc":utc(), "status":"HELD", "end_executed":False, "run_executed":False}
    try:
        initial = task_snapshot()
        result["initial_task"] = initial
        result["canonical_source_matches"] = source_matches()
        result["startup_entry_absent"] = not tool.startup_file(ctx).exists()
        if not (valid_old_task(initial) and result["canonical_source_matches"] and result["startup_entry_absent"]):
            result["reason"] = "Initial exact task/source/Startup facts unavailable"
            return result
        log = ctx.state_dir / tool.WATCH_LOG
        outer_deadline = time.monotonic() + tool.LOCK_WAIT_S
        waiter = threading.Event()
        while time.monotonic() < outer_deadline:
            t0 = time.monotonic()
            t0_utc = utc()
            before = log.stat()
            eof = before.st_size
            waiter.wait(min(tool.LOCK_POLL_S, max(0, outer_deadline-time.monotonic())))
            after = log.stat()
            if (before.st_dev,before.st_ino) != (after.st_dev,after.st_ino) or after.st_size < eof:
                result["reason"] = "Log rotated or identity changed; observation refused"
                return result
            if after.st_size == eof:
                continue
            with log.open("rb") as stream:
                stream.seek(eof)
                tail = stream.read(after.st_size-eof)
            result["fresh_observation"] = {"t0_utc":t0_utc,"old_eof":eof,"new_eof":after.st_size,"log_device":before.st_dev,"log_inode":before.st_ino,"observed_utc":utc(),"new_bytes":len(tail)}
            if not tail.endswith(b"\n") or tail.count(b"\n") != 1:
                result["reason"] = "New output is partial or multiline; not an eligible caught error"
                return result
            line = tail.decode("utf-8").rstrip("\r\n")
            if not re.fullmatch(r"\[round \d+\] error: (?:LockBusyError: the sync lock is held \(.+\)|SyncError: git ls-tree failed: git: timed out after 120 s)", line):
                result["reason"] = "New complete line is not the approved single-error path"
                return result
            result["fresh_observation"]["selected_line"] = line
            deadline = t0 + tool.LOCK_WAIT_S
            def remaining():
                value = deadline - time.monotonic()
                if value <= 0:
                    raise RuntimeError("Absolute T0+60 deadline expired")
                return value
            if time.monotonic() >= deadline:
                result["reason"] = "Fresh observation absolute window expired"
                return result
            # Only the existing official helper may admit this maintenance operation.
            lock_path = ctx.state_dir / tool.LOCK_FILE
            if lock_path.exists():
                holder = tool._lock_holder(lock_path)
                if holder is None or not tool.holder_alive(ctx, holder):
                    result["reason"] = "Unreadable or stale owner requires review; no takeover attempted"
                    return result
            with tool.held_lock(ctx, wait_s=0, break_lock=False):
                result["standard_lock_acquired_utc"] = utc()
                current = task_snapshot(timeout=remaining())
                if not (valid_old_task(current) and source_matches() and not tool.startup_file(ctx).exists() and time.monotonic() < deadline):
                    result["reason"] = "Fresh task/source/absolute-time recheck refused"
                    return result
                ended = subprocess.run(["schtasks.exe","/End","/TN","CRYPTO sync"],capture_output=True,text=True,timeout=remaining())
                result.update(end_executed=True,end_exit=ended.returncode,end_stdout=ended.stdout,end_stderr=ended.stderr)
                retired = task_snapshot(timeout=remaining())
                result["after_end_task"] = retired
                timely_exit = time.monotonic() < deadline and not old_identity(retired) and not retired["instances"]
                result["old_exit_verified_before_t0_plus_60"] = timely_exit
                if ended.returncode != 0 or not timely_exit or not valid_definition(retired) or not source_matches():
                    result["reason"] = "End/actual old exit/source not proven; Run refused"
                    return result
                started = subprocess.run(["schtasks.exe","/Run","/TN","CRYPTO sync"],capture_output=True,text=True,timeout=tool.NETWORK_TIMEOUT_S)
                result.update(run_executed=True,run_exit=started.returncode,run_stdout=started.stdout,run_stderr=started.stderr)
                new_task = task_snapshot()
                result["after_run_task"] = new_task
                if started.returncode == 0 and valid_definition(new_task) and len(new_task["instances"]) == 1 and not old_identity(new_task) and new_task["instances"][0]["image"] == "pythonw.exe":
                    result.update(status="HANDOFF_STARTED",reason="Same-task new instance observed; first terminal watch report remains pending")
                else:
                    result["reason"] = "New exact sole task instance not proven"
                return result
        result["reason"] = "No fresh eligible line appeared in the bounded observation"
        return result
    except Exception as error:
        result.update(reason="Refusal or incomplete observation preserved",error_type=type(error).__name__,error=str(error))
        return result
    finally:
        result["completed_utc"] = utc()
        history=json.loads(RECEIPT.read_text(encoding="utf-8"))
        assert history["owner"] == "Root01a2302b/sync_retirement_execution"
        history.setdefault("handoff_observations",[]).append(result)
        RECEIPT.write_text(json.dumps(history,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(result))


if __name__ == "__main__":
    main()
