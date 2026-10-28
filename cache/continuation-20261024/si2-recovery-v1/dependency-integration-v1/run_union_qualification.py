"""Affected-input qualification only; never whole-SI2 acceptance or a mutation release."""
import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
EVIDENCE = ROOT / ".cache/continuation-20261024/si2-recovery-v1/dependency-integration-v1"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P6-SI2-SI3-UNION-SOURCE-20261028"
SOURCE = ARCHIVE / "source"
EXPECTED_HEAD = "963285a5e2bd86be6ff7e4a7757f041686d5b7f2"
MODE = sys.argv[1]
assert MODE in {"architecture", "tools"}
LABEL = "P6-SI2-SI3-UNION-" + MODE.upper() + "-20261028"
manifest = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == EXPECTED_HEAD and len(manifest["files"]) == 1530
plan = json.loads((EVIDENCE / "affected-checks-plan.json").read_text(encoding="utf-8"))
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
helper_sha = sha(Path(__file__))
manifest_sha = sha(ARCHIVE / "manifest.json")
plan_sha = sha(EVIDENCE / "affected-checks-plan.json")

def identity():
    assert sha(ARCHIVE / "manifest.json") == manifest_sha
    assert sha(ARCHIVE / "source.zip") == manifest["archive_sha256"]
    assert sha(Path(__file__)) == helper_sha
    assert sha(EVIDENCE / "affected-checks-plan.json") == plan_sha
    assert all((SOURCE / name).is_file() and sha(SOURCE / name) == digest for name, digest in manifest["files"].items())

identity()
for selector in plan["selectors"]:
    name, separator, node = selector.partition("::")
    parsed = ast.parse((SOURCE / name).read_text(encoding="utf-8"))
    if separator:
        assert sum(isinstance(n, ast.FunctionDef) and n.name == node for n in parsed.body) == 1
    for function in ast.walk(parsed):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in function.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            names = dec.args[0] if dec.args else next((x.value for x in dec.keywords if x.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [x.strip() for x in names.value.split(",")]
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue
            assert "request" not in values
spec = importlib.util.spec_from_file_location("si2_union_frozen_gate", SOURCE / "scripts/linux_gate.py")
assert spec is not None and spec.loader is not None
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
tag, image_key = gate.runner_tag("amd64", SOURCE)
assert gate._image_exists(tag), "No image build/download authorized by this helper"
image_id = gate._image_id(tag)
assert image_id
out = ARCHIVE / LABEL
out.mkdir(exist_ok=False)
container = gate.leg_spec(image_id, LABEL, "B", plan["selectors"]) if MODE == "architecture" else gate.tools_spec(image_id, LABEL, plan["tools"])
result = {"status": "RUNNING", "source_head": EXPECTED_HEAD, "source_pins": 1530,
          "archive_sha256": manifest["archive_sha256"], "manifest_sha256": manifest_sha,
          "helper_sha256": helper_sha, "plan_sha256": plan_sha, "mode": MODE,
          "image_tag": tag, "image_id": image_id, "image_key": image_key,
          "literal_node_ast_validated": True, "reserved_request_absent": True,
          "acceptance_exit": 1, "no_old523_or_wheel11_replay": True}
try:
    outcome = gate.run_container(container, out / "run.log", timeout_s=gate.PYTEST_TIMEOUT_S if MODE == "architecture" else gate.TOOLS_TIMEOUT_S)
    result["container_exit"] = outcome.exit_code
    result["timed_out"] = outcome.timed_out
    assert outcome.result is not None, "Missing official container result"
    (out / "official-result.json").write_text(json.dumps(outcome.result, indent=2) + "\n", encoding="utf-8")
    expected_steps = {"snapshot", "install", "pytest-B"} if MODE == "architecture" else {"snapshot", "install", *plan["tools"]}
    assert set(outcome.result["steps"]) == expected_steps
    assert not outcome.timed_out and outcome.exit_code == 0
    assert all(step["exit"] == 0 for step in outcome.result["steps"].values())
    assert outcome.result["machine"] == "x86_64" and outcome.result["python"] == "3.14.8"
    if MODE == "architecture":
        report = outcome.result["steps"]["pytest-B"]["report"]
        assert report["exit_status"] == 0 and report["outcomes"] == {"passed": 23}
        assert report["deselected"] == 0 and not report["failures"] and not report["skips"]
        result["passed"] = 23
    else:
        result["tools_green"] = plan["tools"]
    result["status"] = "AFFECTED_INPUT_QUALIFICATION_GREEN_ONLY"
    result["acceptance_exit"] = 0
except BaseException as exc:
    result["status"] = "RED_OR_UNQUALIFIED"
    result["failure"] = str(exc)
    (out / "failure.log").write_text(traceback.format_exc(), encoding="utf-8")
finally:
    try:
        identity()
        assert gate._image_id(tag) == image_id
        result["source_manifest_zip_control_image_before_after_exact"] = True
    except BaseException as exc:
        result["status"] = "RED_OR_UNQUALIFIED"
        result["identity_failure"] = str(exc)
        result["acceptance_exit"] = 1
    result["raw_log_sha256"] = sha(out / "run.log") if (out / "run.log").is_file() else None
    (out / "qualified.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result), flush=True)
raise SystemExit(result["acceptance_exit"])
