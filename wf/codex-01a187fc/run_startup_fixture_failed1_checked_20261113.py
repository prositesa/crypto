"""Same frozen source: original pre-gate, original failed selector only, actual archive."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-fixture1-failed1-orchestration-v1"
H = "6022deb708bd66cd6e354048e1de45047edcab47"
TREE = "b2098f9a7b0535c08485cfd54bbcf538952bbb34"
LABEL = "DIAG-P6-STARTUP-FIXTURE-FAILED1-A"
PG_WORK, RUN_WORK = "p6-startup-fixture1-pg", "p6-startup-fixture1-failed1"
P = E / "pregate"
N = E / LABEL
PG = R / "_wf/codex-01a187fc/run_p6_actual_source_counts_2511_2513_20261113.py"
RUN = R / "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
ARC = R / "_wf/codex-01a187fc/archive_current_bounded_x86.py"
TOOL_PINS = {PG: "04a8bb25014b4488f758c2d4a576842db2b449f26f5ba561ff3d08a19d72ae3e",
             RUN: "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2",
             ARC: "da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c"}
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
assert not E.exists()
E.mkdir()
result = {"head": H, "tree": TREE, "label": LABEL, "git_metadata_count": 2513,
          "scope": "DIAGNOSTIC_NOT_QUALIFYING_FAILED1_ONLY", "workflow_pid": os.getpid(), "stages": []}


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def run(name: str, tool: Path, args: list[str], *, allow_failure: bool = False) -> int:
    assert all(sha(path.read_bytes()) == pin for path, pin in TOOL_PINS.items())
    command = [sys.executable, "-I", "-B", "-X", "utf8", str(tool), *args]
    with (E / (name + ".stdout.log")).open("xb") as out, (E / (name + ".stderr.log")).open("xb") as err:
        child = subprocess.Popen(command, cwd=R, env=env, stdout=out, stderr=err)
        put(E / (name + ".PROCESS.json"), {"command": command, "workflow_pid": os.getpid(), "child_pid": child.pid})
        print("FIXTURE_FAILED1_STAGE_RUNNING", name, child.pid, flush=True)
        code = child.wait()
    row = {"name": name, "exit": code, "stdout_sha256": sha((E / (name + ".stdout.log")).read_bytes()),
           "stderr_sha256": sha((E / (name + ".stderr.log")).read_bytes())}
    put(E / (name + ".RESULT.json"), row)
    result["stages"].append(row)
    print("FIXTURE_FAILED1_STAGE_TERMINAL", name, code, flush=True)
    assert all(sha(path.read_bytes()) == pin for path, pin in TOOL_PINS.items())
    if code and not allow_failure:
        raise RuntimeError(name + " exit" + str(code))
    return code


put(E / "START.json", result)
try:
    source_receipt = B / "root-homes-pin-repair-v1/fixture1-source-commit-v1/RESULT.json"
    assert sha(source_receipt.read_bytes()) == "132ef70691acd98969e9847e88c0b71acf3144887a7a61795be514576e706655"
    source = json.loads(source_receipt.read_bytes())
    assert source["head"] == H and source["tree"] == TREE and source["remote_verified"] is True
    assert len(source["source_pins"]) == 33
    assert not (R / ".claude/worktrees" / PG_WORK).exists() and not (R / ".claude/worktrees" / RUN_WORK).exists()
    assert not (R / ".cache/integration/receipts" / (LABEL + ".json")).exists()
    old = json.loads((B / "root-pin-repair-healthy6-orchestration-v1/healthy6/DIAG-P6-STARTUP-HEALTHY6-PIN-A/ROOT_ACTUAL_RESULT.json").read_bytes())
    assert old["outcomes"] == {"failed": 1, "passed": 5} and len(old["failures"]) == 1
    selector = old["failures"][0]["id"]
    assert selector == "tests/unit/service/test_brain_current_status.py::test_original_constructor_and_completed_startup_have_no_signin_or_paid_side_effect"
    # Original pre-gate validates the complete committed tree and full affected set.
    run("pregate", PG, [H, TREE, "2513", P.relative_to(R).as_posix(), PG_WORK])
    pg = json.loads((P / "RESULT.json").read_bytes())
    assert pg["exit"] == 0 and pg["head"] == H and pg["tree"] == TREE
    assert pg["included_RAW_and_all_metadata_before_after_exact"] is True and pg["git_metadata_count"] == 2513
    assert pg["physical_included_count"] == 2513 and pg["protected_physical"] is None
    before = json.loads((P / "AFTER.json").read_bytes())
    assert sha((P / "AFTER.json").read_bytes()) == pg["after_sha256"]
    assert all(before["files"][name]["sha256"] == pin for name, pin in source["source_pins"].items())
    name, function = selector.split("::")
    frozen_raw = (Path(pg["worktree"]) / name).read_bytes()
    assert sha(frozen_raw) == "9afe2d9a2d9ba37ec95f2573a72f45b0299504ac0cc12a850c969d21726b01fb"
    tree = ast.parse(frozen_raw.decode("utf-8"), filename=name)
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function]
    assert len(nodes) == 1 and not nodes[0].decorator_list
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "parametrize":
            names = ast.literal_eval(call.args[0])
            names = names.split(",") if isinstance(names, str) else names
            assert "request" not in {value.strip() for value in names}
    put(E / "SELECTORS.json", [selector])
    put(E / "PREFLIGHT.json", {"head": H, "tree": TREE, "selector": selector, "literal_cases": 1,
                               "frozen_source_sha256": sha(frozen_raw), "no_reserved_request": True,
                               "kept_passed5_not_selected": True})
    code = run("failed1", RUN, [P.relative_to(R).as_posix(), RUN_WORK, LABEL, "pytest", "A",
                                 (E / "SELECTORS.json").relative_to(R).as_posix()], allow_failure=True)
    outer = json.loads((N / "OUTER_RESULT.json").read_bytes())
    assert outer["exit"] == code and outer["included_RAW_and_all_metadata_before_after_exact"] is True
    run("archive-failed1", ARC, [N.relative_to(R).as_posix()])
    actual_raw = (N / "ROOT_ACTUAL_RESULT.json").read_bytes()
    actual = json.loads(actual_raw)
    result["actual_result_sha256"] = sha(actual_raw)
    result["actual_result_relative"] = (N / "ROOT_ACTUAL_RESULT.json").relative_to(R).as_posix()
    result["outcomes"] = actual["outcomes"]
    assert actual["head"] == H and actual["tree"] == TREE and actual["exit"] == code
    assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and actual["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
    result["exit"] = code
    result["status"] = "TERMINAL_FAILED1_ONLY_ACTUAL_ARCHIVED_NO_PASSED5_REPLAY"
    if code == 0:
        assert actual["outcomes"] == {"passed": 1} and actual["skips"] == {} and actual["failures"] == []
except BaseException as error:
    result["exit"] = 2
    result["status"] = "HOLD_DEPENDENT_SEQUENCE_STOPPED"
    result["failure"] = {"type": type(error).__name__, "detail": str(error)}
put(E / "RESULT.json", result)
print("FIXTURE_FAILED1_TERMINAL", json.dumps({key: result.get(key) for key in ("head", "exit", "outcomes", "status")}), flush=True)
print("RESULT_SHA256", sha((E / "RESULT.json").read_bytes()), flush=True)
raise SystemExit(result["exit"])
