"""Dispatch only the frozen remaining243 through original bounded/receipt/archive tools."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-remaining243-v1"
P = B / "root-fixture1-failed1-orchestration-v1/pregate"
LABEL = "DIAG-P6-STARTUP-REMAINING243-A"
RUN = R / "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
ARC = R / "_wf/codex-01a187fc/archive_current_bounded_x86.py"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
TOOL_PINS = {RUN: "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2",
             ARC: "da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c"}
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
assert not (E / "RESULT.json").exists()
pre = json.loads((E / "PREFLIGHT.json").read_bytes())
result = {"head": pre["head"], "tree": pre["tree"], "label": LABEL, "scope": "DIAGNOSTIC_NOT_QUALIFYING_REMAINING243",
          "workflow_pid": os.getpid(), "stages": []}


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def invoke(name: str, tool: Path, args: list[str], allow_failure: bool = False) -> int:
    assert all(sha(path.read_bytes()) == expected for path, expected in TOOL_PINS.items())
    command = [sys.executable, "-I", "-B", "-X", "utf8", str(tool), *args]
    with (E / (name + ".stdout.log")).open("xb") as out, (E / (name + ".stderr.log")).open("xb") as err:
        child = subprocess.Popen(command, cwd=R, env=env, stdout=out, stderr=err)
        put(E / (name + ".PROCESS.json"), {"command": command, "workflow_pid": os.getpid(), "child_pid": child.pid})
        print("REMAINING243_STAGE_RUNNING", name, child.pid, flush=True)
        code = child.wait()
    row = {"name": name, "exit": code, "stdout_sha256": sha((E / (name + ".stdout.log")).read_bytes()),
           "stderr_sha256": sha((E / (name + ".stderr.log")).read_bytes())}
    put(E / (name + ".RESULT.json"), row)
    result["stages"].append(row)
    print("REMAINING243_STAGE_TERMINAL", name, code, flush=True)
    if code and not allow_failure:
        raise RuntimeError(name + " exit" + str(code))
    return code


put(E / "START.json", result)
try:
    assert pre["head"] == "6022deb708bd66cd6e354048e1de45047edcab47" and pre["remaining_functions"] == 70 and pre["remaining_literal_cases"] == 243
    assert sha((P / "RESULT.json").read_bytes()) == pre["pregate_sha256"] == "2bda6a7b4556d21da7616de167c5b9f8aac36804a503acfade598f51e5e7c408"
    assert sha((E / "SELECTORS.json").read_bytes()) == pre["selectors_sha256"] == "262cd608ecae3dc3be870faefcf75a4a230334b2dbacad2031cfec18a7680c47"
    code = invoke("bounded-remaining243", RUN, [P.relative_to(R).as_posix(), "p6-startup-remaining243", LABEL,
                  "pytest", "A", (E / "SELECTORS.json").relative_to(R).as_posix()], allow_failure=True)
    N = E / LABEL
    outer = json.loads((N / "OUTER_RESULT.json").read_bytes())
    assert outer["head"] == pre["head"] and outer["exit"] == code and outer["included_RAW_and_all_metadata_before_after_exact"] is True
    invoke("archive-remaining243", ARC, [N.relative_to(R).as_posix()])
    actual_raw = (N / "ROOT_ACTUAL_RESULT.json").read_bytes()
    actual = json.loads(actual_raw)
    result["actual_result_sha256"] = sha(actual_raw)
    result["actual_result_relative"] = (N / "ROOT_ACTUAL_RESULT.json").relative_to(R).as_posix()
    result["outcomes"] = actual["outcomes"]
    assert actual["head"] == pre["head"] and actual["tree"] == pre["tree"] and actual["exit"] == code
    assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and actual["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
    result["exit"] = code
    result["status"] = "TERMINAL_REMAINING243_ARCHIVED_FORMAL_NOT_DISPATCHED"
    if code == 0:
        assert actual["outcomes"] == {"passed": 243} and actual["skips"] == {} and actual["failures"] == [] and actual["deselected"] == 0
except BaseException as error:
    result["exit"] = 2
    result["status"] = "HOLD_DEPENDENT_SEQUENCE_STOPPED_NO_FORMAL_FALLTHROUGH"
    result["failure"] = {"type": type(error).__name__, "detail": str(error)}
put(E / "RESULT.json", result)
print("REMAINING243_TERMINAL", json.dumps({key: result.get(key) for key in ("head", "exit", "outcomes", "status")}), flush=True)
print("RESULT_SHA256", sha((E / "RESULT.json").read_bytes()), flush=True)
raise SystemExit(result["exit"])
