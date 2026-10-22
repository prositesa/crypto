"""Independent completed-evidence audit. Stdlib only; never imports product/tests."""

import ast
import base64
import hashlib
import json
import os
import re
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EPOCH = HERE / "fresh-runtime/epoch-1792657970823371700"
EXPECTED_PACKET = "29283db950a9cbe05ef5d8f55ebf42285919b7e63da4332b4ab1a24e1decec43"
EXPECTED_TERMINAL = "e3afe25445236a5954769c01c6f89f80a3ffa522cc466452afab4eaa9819b1d5"
OUTPUT = HERE / "runtime-first-RED-independent-execution-peer-r11-v1.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def inventory(path):
    return {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob("*")) if p.is_file()}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, timeout=30,
    ).decode()


def actual_guard(guard):
    assert guard["schema"] == "b8-owner.actual-guard.v1"
    assert Path(guard["workspace"]).resolve() == ROOT
    assert git("branch", "--show-current").strip() == guard["branch"] == "main"
    assert git("rev-parse", "HEAD").strip() == guard["head"]
    assert git("rev-parse", "origin/main").strip() == guard["origin_main"] == guard["head"]
    assert git("status", "--porcelain") == guard["git_status_porcelain"] == ""
    paths = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    assert ".claude/settings.json" in paths
    paths.remove(".claude/settings.json")
    assert paths == set(guard["actual_source_pins"])
    assert len(paths) == guard["actual_filtered_file_count"] == 981
    assert all(sha(ROOT / p) == digest for p, digest in guard["actual_source_pins"].items())
    assert git("ls-files", "-s", "--", ".claude/settings.json") == guard["excluded_tracked_Claude_config_git_metadata"]
    assert {Path(p).as_posix() for p in guard["shared_memory_pins"]} == {
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md",
    }
    assert all(sha(Path(p)) == digest for p, digest in guard["shared_memory_pins"].items())


assert not OUTPUT.exists()
packet_path = HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json"
assert sha(packet_path) == EXPECTED_PACKET
packet = read(packet_path)
assert len(packet["artifacts"]) == 16 and len(packet["external_basis"]) == 12
for label in ("artifacts", "external_basis"):
    for relative, digest in packet[label].items():
        path = (HERE / relative).resolve()
        assert path.is_relative_to(HERE) and sha(path) == digest, relative
guard = read(HERE / "actual-guard-root-v1.json")
actual_guard(guard)
source29 = packet["source29_pins"]
runtime30 = packet["runtime30_pins"]
assert len(source29) == 29 and len(runtime30) == 30
assert source29 == read(HERE / "source-pins-final-v1.json")
assert inventory(HERE / "source") == inventory(HERE / "frozen-source-v1") == source29
assert inventory(HERE / "runtime-source-v1") == runtime30 == read(HERE / "runtime-input-pins-v1.json")
assert {p: h for p, h in runtime30.items() if p != "tests/conftest.py"} == source29
assert runtime30["tests/conftest.py"] == sha(ROOT / "tests/conftest.py")
assert sha(EPOCH / "terminal.json") == EXPECTED_TERMINAL
terminal = read(EPOCH / "terminal.json")
assert terminal["status"] == "RED_STOPPED" and len(terminal["legs"]) == 1
assert terminal["legs"][0]["directory"] == "amd64-A"
assert terminal["legs"][0]["exit"] == 1 and terminal["legs"][0]["observed_unique_vv"] == 63
assert terminal["all_owned_names_absent_confirmed"] and terminal["cache_slot_free_claim"]
assert not terminal["actual_adoption_or_phase_acceptance"]
assert all(not (EPOCH / name).exists() for name in ("amd64-B", "arm64-A", "arm64-B"))
assert sha(EPOCH / "host_runner.py") == sha(HERE / "run_b8_owner_host_linux_01a16039_v1.py")
assert sha(EPOCH / "control/run_inner.py") == sha(HERE / "run_b8_owner_inner_linux_01a16039_v1.py")
assert sha(EPOCH / "root-release.json") == sha(HERE / "runtime-root-release-v1.json")
release = read(EPOCH / "root-release.json")
assert release["status"] == "ROOT_RELEASE_B8_OWNER_NEW_MODULES_FOUR_FRESH"
plan = read(HERE / "runtime-plan-v1.json")
assert plan["selectors"] == ["tests/unit/brain/test_prompt_binding.py", "tests/unit/brain/test_output_check_owner.py"]
leg = EPOCH / "amd64-A"
receipt = read(leg / "receipt.json")
proof = read(leg / "proof.json")
assert receipt["exit"] == 1 and not receipt["timed_out"]
assert receipt["status"] == "RED_STOP_REMAINING_LEGS"
assert receipt["metadata_errors"] == ["AssertionError"]
assert receipt["command"] == read(leg / "start.json")["command"]
command = receipt["command"]
for option, value in (("--network", "none"), ("--user", "1000:1000"), ("--memory", "512m"),
    ("--platform", "linux/amd64"), ("--pull=never", None), ("--read-only", None),
    ("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")):
    assert option in command
    assert value is None or command[command.index(option) + 1] == value
assert receipt["image"] == plan["images"]["amd64"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
assert command[-8:] == [receipt["image"], "-I", "-B", "-X", "utf8=0", "/control/run_inner.py", "A", "amd64"]
assert receipt["private_source30_before_after_exact"] and receipt["actual_guard_before_after_exact"]
assert receipt["owned_absence_confirmed"]
cleanup = read(leg / "owned-container-cleanup.json")
owned = command[command.index("--name") + 1]
assert cleanup["owned_name"] == owned == packet["owned_name"]
assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + owned + "$", "--format", "{{.ID}} {{.Names}}"]
assert cleanup["query_exit"] == 0 and not cleanup["query_timeout"] and cleanup["owned_absence_confirmed"]
assert not cleanup["kill_attempted"]
assert (leg / "owned-container-query-stdout.txt").read_bytes() == (leg / "owned-container-query-stderr.txt").read_bytes() == b""
stdout = (leg / "stdout.txt").read_bytes()
assert (leg / "stderr.txt").read_bytes() == b""
payloads = [line.split(b" ", 1)[1] for line in stdout.splitlines() if line.startswith(b"B8_OWNER_NEW_MODULE_RESULT ")]
assert len(payloads) == 1
payload = json.loads(payloads[0])
xml_bytes = base64.b64decode(payload.pop("junit_raw_base64"), validate=True)
assert payload == proof == receipt["proof"] and xml_bytes == (leg / "report.xml").read_bytes()
assert hashlib.sha256(xml_bytes).hexdigest() == proof["junit_raw_sha256"]
ids = proof["collected_unique_nodeids"]
assert len(ids) == len(set(ids)) == 65
assert dict(Counter(x.split("::", 1)[0] for x in ids)) == proof["observed_module_case_counts"] == plan["expected_module_case_counts_from_AST"]
assert dict(Counter(x.split("[", 1)[0] for x in ids)) == proof["observed_family_case_counts"] == plan["expected_family_case_counts_from_AST"]
assert proof["collection_errors"] == proof["deselected"] == [] and proof["pytest_exit"] == 1
assert not proof["all_selected_passed_no_skips_errors"]
vv = [(m.group(1).decode(), m.group(2).decode()) for m in re.finditer(
    rb"^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED)(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
assert [node for node, outcome in vv] == ids
assert Counter(outcome for node, outcome in vv) == {"PASSED": 63, "FAILED": 2}
assert [node for node, outcome in vv if outcome == "PASSED"] == receipt["successful_unique_vv_nodeids"]
failed_ids = [node for node, outcome in vv if outcome == "FAILED"]
assert failed_ids == packet["observed"]["failure_ids"]
phases = proof["phase_reports"]
assert len(phases) == 195
assert [(p["nodeid"], p["when"]) for p in phases] == [(node, when) for node in ids for when in ("setup", "call", "teardown")]
assert Counter((p["when"], p["outcome"]) for p in phases) == {("setup", "passed"): 65, ("call", "passed"): 63, ("call", "failed"): 2, ("teardown", "passed"): 65}
failures = []
for p in phases:
    if p["outcome"] == "failed":
        assert p["nodeid"] in failed_ids and p["when"] == "call"
        assert "assert 'INPUT' == 'CONTEXT'" in p["longrepr"] and "test_prompt_binding.py:58: in refused" in p["longrepr"] and "assert error.code == code" in p["longrepr"]
        failures.append({"nodeid": p["nodeid"], "first_oracle": "refused helper error.code: expected CONTEXT, observed INPUT", "longrepr_sha256": hashlib.sha256(p["longrepr"].encode()).hexdigest(), "later_assertions_not_credited": True})
    else:
        assert p["longrepr"] is None
xml = ET.fromstring(xml_bytes)
cases = list(xml.iter("testcase"))
xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
assert xml_ids == ids == receipt["xml_nodeids"]
assert len(list(xml.iter("failure"))) == 2 and not list(xml.iter("error")) and not list(xml.iter("skipped"))
assert [node for node, case in zip(ids, cases, strict=True) if case.find("failure") is not None] == failed_ids
assert all("assert 'INPUT' == 'CONTEXT'" in case.find("failure").attrib["message"] for case in cases if case.find("failure") is not None)
assert proof["python"].startswith("3.14.8") and proof["machine"] == "x86_64"
assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
assert proof["network_interfaces"] == ["lo"]
assert proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
assert proof["LC_ALL"] == "C" and proof["PYTHONUTF8"] == "0" and proof["utf8_mode"] == 0
assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
assert proof["hypothesis_derandomized"] and proof["hypothesis_database"] is None
assert proof["original_full_conftest_without_stub"] and proof["original_conftest_sha256"] == runtime30["tests/conftest.py"]
assert proof["pytest_config"]["rootpath"] == "/tmp/source" and proof["pytest_config"]["inipath"] == "/tmp/source/pyproject.toml"
assert proof["pytest_requested_before_config"] == ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "--confcutdir=/tmp/source", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", *plan["selectors"]]
addopts = tomllib.loads((HERE / "source/pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]["addopts"]
assert proof["pytest_config"]["configured_addopts"] == addopts
assert proof["pytest_arguments_after_config"] == [*addopts, *proof["pytest_requested_before_config"]]
assert proof["source30_before_after_exact"] and proof["candidate29_raw_exact"] and not proof["original_52_139_87_suites_rerun"]
assert not proof["property_examples_claimed"]
mounts = {line.split()[4]: line.split()[5].split(",") for line in proof["mountinfo_relevant"]}
assert set(mounts) == {"/", "/tmp", "/prototype", "/control"}
assert all("ro" in mounts[p] for p in ("/", "/prototype", "/control")) and "rw" in mounts["/tmp"]
source_anchors = {}
for relative, function in (("src/trader_domain/brain_wire.py", "BrainCallRequest._consistent"),
    ("src/trader_domain/brain_ids.py", "pack_ref_of"), ("src/trader/agent/brain/prompts.py", "_make_plan"),
    ("tests/unit/brain/test_prompt_binding.py", "test_bad_template_context_is_not_silently_repaired_by_rendering")):
    tree = ast.parse((HERE / "source" / relative).read_bytes())
    nodes = tree.body
    for part in function.split("."):
        node = next(n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part)
        nodes = node.body
    text = ast.get_source_segment((HERE / "source" / relative).read_text(), node)
    source_anchors[function] = {"path": relative, "file_sha256": source29[relative], "line": node.lineno,
        "AST_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
    if function == "BrainCallRequest._consistent":
        assert "self.pack_ref != pack_ref_of(self.pack_sha256)" in text
    elif function == "_make_plan":
        assert text.index("held_request = BrainCallRequest.model_validate") < text.index('stage = "CONTEXT"')
    elif function.startswith("test_bad_template"):
        assert 'request.model_copy(update={field: changes[field]})' in text
        assert '"INPUT" if field == "purpose" else "CONTEXT"' in text
actual_guard(guard)
assert inventory(HERE / "source") == inventory(HERE / "frozen-source-v1") == source29
assert inventory(HERE / "runtime-source-v1") == runtime30
result = {
    "status": "INDEPENDENT_EXECUTION_ARTIFACT_REVIEW_CLOSED_AS_FIRST_LEG_RED_ONLY",
    "packet_sha256": EXPECTED_PACKET, "terminal_sha256": EXPECTED_TERMINAL,
    "artifact_pins_recomputed": 16, "basis_pins_recomputed": 12,
    "source29_frozen29_runtime30_exact_now": True, "actual981_SAME2_HEAD_origin_status_before_after_exact": True,
    "pytest_exit": 1, "harness_status": "RED_STOPPED", "host_metadata_error": "AssertionError rejecting actual XML failure elements; full proof is present, not an infrastructure omission",
    "observed_unique_cases": 65, "module_counts": proof["observed_module_case_counts"],
    "call_pass": 63, "call_fail": 2, "setup_pass": 65, "teardown_pass": 65, "phase_reports": 195,
    "vv_hook_XML_full_ordered_identity_exact": True, "failure_first_oracles": failures,
    "diagnosis": "Each old fixture changes one hash/ref field by unchecked model_copy; original strict B1 consistent-pair validation rejects as INPUT before the CONTEXT stage. These failures do not establish a production defect.",
    "diagnosis_source_AST_anchors": source_anchors, "production_failure_proven": False,
    "remaining_legs_not_run": ["amd64-B", "arm64-A", "arm64-B"],
    "owned_name": owned, "owned_absence_confirmed": True,
    "all65_green": False, "four_leg_acceptance": False, "actual_or_full_B8_phase_acceptance": False,
    "scope": "Independent execution evidence review versus linux runtime author; prior source peer reused only for pinned basis, completed raw read directly; no import, pytest, collection, source edit or rerun.",
    "future_repair_review_only": "Changing the two invalid-pair oracles to INPUT and adding one B1-strict-valid wrong hash+matching pack_ref CONTEXT case is semantically appropriate if source/test conservation is separately proved. Fresh repaired2+new1 and unchanged prior63 can form 66 disjoint AMD-A union; never a single final66 run. Other three full66 legs need a new explicit release.",
    "causal6_plan_execution_eligible": False,
    "helper_sha256": sha(Path(__file__)),
}
OUTPUT.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUTPUT), "sha256": sha(OUTPUT), "status": result["status"]}))
