"""Prepared only; fresh root guard/review/release required for four unstarted continuation cases."""
import argparse
import ast
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import tomllib
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
B8 = HERE.parent
ROOT = HERE.parents[4]
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
inventory = lambda path: {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob("*")) if p.is_file()}


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, timeout=30).decode()


def check_actual(guard):
    assert guard["schema"] == "b8-owner.actual-guard.v1" and Path(guard["workspace"]).resolve() == ROOT
    assert git("branch", "--show-current").strip() == guard["branch"] == "main"
    assert git("rev-parse", "HEAD").strip() == guard["head"]
    assert git("rev-parse", "origin/main").strip() == guard["origin_main"] == guard["head"]
    assert git("status", "--porcelain") == guard["git_status_porcelain"] == ""
    discovered = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    assert ".claude/settings.json" in discovered
    discovered.remove(".claude/settings.json")
    assert discovered == set(guard["actual_source_pins"]) and len(discovered) == guard["actual_filtered_file_count"]
    for relative, digest in guard["actual_source_pins"].items():
        path = (ROOT / relative).resolve()
        assert path.is_relative_to(ROOT) and ".claude" not in path.parts and not path.name.lower().startswith(".env")
        assert sha(path) == digest
    assert git("ls-files", "-s", "--", ".claude/settings.json") == guard["excluded_tracked_Claude_config_git_metadata"]
    assert {Path(path).as_posix() for path in guard["shared_memory_pins"]} == {
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
    assert all(sha(Path(path)) == digest for path, digest in guard["shared_memory_pins"].items())


def _matches_declared_assertion(case, longrepr, failure):
    """Match only a frozen selected assert at the final actual traceback frame."""
    expected = case["first_oracle_rules"]
    assert set(expected) == {"source_location_fragment", "statement_fragment", "class_fragment"}
    assert expected["class_fragment"] == "AssertionError"
    contract = case["assertion_source_contract"]
    assert set(contract) == {"path", "sha256", "line", "assert_AST_sha256", "statement"}
    test_path = contract["path"]
    assert test_path == case["nodeid"].split("::", 1)[0]
    assert type(contract["line"]) is int and contract["line"] > 0
    raw = (HERE / case["source_relative"] / test_path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    tree = ast.parse(raw)
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assert) and n.lineno == contract["line"]]
    assert len(nodes) == 1
    assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == contract["assert_AST_sha256"]
    assert ast.get_source_segment(raw.decode("utf-8"), nodes[0]) == contract["statement"] == expected["statement_fragment"]
    assert expected["source_location_fragment"] == Path(test_path).name + ":" + str(contract["line"]) + ":"
    assert type(longrepr) is str
    if failure.text != longrepr or type(failure.attrib.get("message")) is not str:
        return False
    if not failure.attrib["message"].startswith("assert "):
        return False
    frames = list(re.finditer(r"^([^:\r\n]+\.py):([0-9]+):(?: in [^\r\n]+)?$", longrepr, re.MULTILINE))
    if not frames:
        return False
    last = frames[-1]
    if (last.group(1), int(last.group(2))) != (test_path, contract["line"]):
        return False
    following = longrepr[last.end():].lstrip("\r\n").splitlines()
    return bool(following) and following[0].strip() == contract["statement"]


def _matches_declared_raises(case, longrepr, failure):
    """Match the frozen original pytest.raises helper and exact native message."""
    assert case["id"] in ("BC04", "BC05")
    expected = case["first_oracle_rules"]
    assert set(expected) == {"class_fragment", "source_location_fragment", "statement_fragment", "required_message_fragment"}
    assert expected["class_fragment"] == "Failed: DID NOT RAISE"
    assert expected["required_message_fragment"] == "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
    contract = case["raises_source_contract"]
    assert set(contract) == {"path", "sha256", "line", "helper", "selected_test_AST_sha256", "helper_AST_sha256", "with_AST_sha256", "exception_import_AST_sha256", "pytest_import_AST_sha256", "statement", "native_exact_message"}
    assert contract["path"] == case["nodeid"].split("::", 1)[0]
    assert contract["line"] == 207 and contract["helper"] == "refused"
    raw = (HERE / case["source_relative"] / contract["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    tree = ast.parse(raw)
    selected_name = case["nodeid"].split("::", 1)[1].split("[", 1)[0]
    selected = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == selected_name)
    helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
    with_node = helper.body[0]
    imported = next(n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_grounding")
    pytest_import = next(n for n in tree.body if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names))
    for node, key in ((selected, "selected_test_AST_sha256"), (helper, "helper_AST_sha256"), (with_node, "with_AST_sha256"), (imported, "exception_import_AST_sha256"), (pytest_import, "pytest_import_AST_sha256")):
        assert hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest() == contract[key]
    assert contract["selected_test_AST_sha256"] == case["selected_test_AST_sha256"]
    assert isinstance(with_node, ast.With) and with_node.lineno == contract["line"]
    assert ast.dump(with_node, include_attributes=False) == ast.dump(ast.parse("with pytest.raises(GroundingContractError) as caught:\n    action()\n").body[0], include_attributes=False)
    assert ast.dump(imported, include_attributes=False) == ast.dump(ast.parse("from trader_domain.brain_grounding import GroundingContractError").body[0], include_attributes=False)
    assert ast.dump(pytest_import, include_attributes=False) == ast.dump(ast.parse("import pytest").body[0], include_attributes=False)
    header = ast.get_source_segment(raw.decode("utf-8"), with_node).splitlines()[0].strip()
    assert header == contract["statement"] == expected["statement_fragment"]
    assert expected["source_location_fragment"] == Path(contract["path"]).name + ":207: in refused"
    assert contract["native_exact_message"] == "Failed: DID NOT RAISE GroundingContractError"
    assert type(longrepr) is str
    if failure.text != longrepr or failure.attrib.get("message") != contract["native_exact_message"]:
        return False
    frames = list(re.finditer(r"^([^:\r\n]+\.py):([0-9]+):(?: in ([^\r\n]+))?$", longrepr, re.MULTILINE))
    if not frames or frames[-1].groups() != (contract["path"], "207", "refused"):
        return False
    following = longrepr[frames[-1].end():].lstrip("\r\n").splitlines()
    return (bool(following) and following[0].strip() == header
        and longrepr.splitlines()[-1] == "E   " + contract["native_exact_message"]
        and expected["class_fragment"] in longrepr)


parser = argparse.ArgumentParser()
parser.add_argument("--execute", action="store_true", required=True)
parser.add_argument("--root-release", type=Path, required=True)
args = parser.parse_args()
release_path = args.root_release.resolve()
assert release_path.is_relative_to(HERE)
release = read(release_path)
assert release["status"] == "ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A"
for field, relative in {"host_sha256": Path(__file__).name, "inner_sha256": "run_causal4_continuation_inner_worker_v3.py",
    "plan_sha256": "runtime-continuation-plan-v3.json", "preparation_packet_sha256": "continuation-v3/preparation-packet-v3.json"}.items():
    assert sha(HERE / relative) == release[field]
review_path = Path(release["root_review_path"]).resolve()
assert review_path.is_relative_to(HERE) and sha(review_path) == release["root_review_sha256"]
guard_path = Path(release["actual_guard_path"]).resolve()
assert guard_path.is_relative_to(B8) and sha(guard_path) == release["actual_guard_sha256"]
guard = read(guard_path)
plan = read(HERE / "runtime-continuation-plan-v3.json")
assert [case["id"] for case in plan["cases"]] == ["BC03", "BC04", "BC05", "BC06"]
assert plan["hard_timeout_seconds"] == 300 and plan["architecture"] == "amd64" and plan["leg"] == "A"
pins = {case["id"]: read(HERE / case["pins_relative"]) for case in plan["cases"]}


def check_private():
    for case in plan["cases"]:
        assert sha(HERE / case["pins_relative"]) == case["pins_sha256"]
        assert inventory(HERE / case["source_relative"]) == pins[case["id"]]
        assert sha(HERE / "mutants" / case["id"] / "case.json") == case["case_metadata_sha256"]
    for relative, digest in plan["immutable_basis"].items():
        assert sha(B8 / relative) == digest


check_actual(guard)
check_private()
epoch = HERE / "continuation-runtime-v3" / ("epoch-" + str(time.time_ns()))
epoch.mkdir(parents=True)
shutil.copyfile(Path(__file__), epoch / "host_runner.py")
shutil.copyfile(release_path, epoch / "root-release.json")
shutil.copyfile(HERE / "runtime-continuation-plan-v3.json", epoch / "runtime-plan.json")
write(epoch / "start.json", {"status": "ROOT_RELEASED_FOUR_UNSTARTED_SEQUENTIAL_MAXONE_NO_BC01_BC02_OR_BASELINE_RERUN",
    "root_release_sha256": sha(release_path), "actual_guard_sha256": sha(guard_path)})
print(json.dumps({"event": "START", "directory": str(epoch)}), flush=True)
rows = []
for case in plan["cases"]:
    out = epoch / case["id"]
    try:
        check_actual(guard)
        check_private()
    except Exception as error:
        out.mkdir()
        write(out / "prelaunch-guard-stop.json", {"status": "GUARD_REFUSAL_BEFORE_CONTAINER_NO_RETRY",
            "error_type": type(error).__name__, "container_started": False, "kill_credit": False})
        rows.append({"case_id": case["id"], "classification": "PRELAUNCH_GUARD_STOP",
            "executed": False, "kill": False, "continue_next": False})
        break
    control = out / "control"
    control.mkdir(parents=True)
    for source, destination in ((HERE / "run_causal4_continuation_inner_worker_v3.py", "run_inner.py"),
        (HERE / "mutants" / case["id"] / "case.json", "case.json"),
        (HERE / case["pins_relative"], "source-pins.json")):
        shutil.copyfile(source, control / destination)
    owned = "b8-causal4-continuation-" + case["id"].lower() + "-" + uuid.uuid4().hex[:12]
    command = ["docker", "run", "--rm", "--pull=never", "--name", owned, "--label", "codex.task=b8-finite-causal4-continuation",
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "512m", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--mount", "type=bind,source=" + str(HERE / case["source_relative"]) + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(control) + ",target=/control,readonly", "--workdir", "/prototype",
        "--env", "HYPOTHESIS_PROFILE=gate", "--env", "LC_ALL=C", "--env", "PYTHONUTF8=0",
        "--entrypoint", "/opt/venv/bin/python", plan["image"], "-I", "-B", "-X", "utf8=0", "/control/run_inner.py", case["id"]]
    write(out / "start.json", {"command": command, "case_id": case["id"], "source_pins_sha256": case["pins_sha256"],
        "root_release_sha256": sha(release_path), "actual_guard_sha256": sha(guard_path)})
    started = time.monotonic()
    cleanup = {"owned_name": owned, "kill_attempted": False, "kill_exit": None, "kill_timeout": False,
        "query_exit": None, "query_timeout": False, "owned_absence_confirmed": False}
    timed_out = False
    try:
        done = subprocess.run(command, capture_output=True, timeout=300, check=False)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, code = error.stdout or b"", error.stderr or b"", 124
        timed_out = cleanup["kill_attempted"] = True
        cleanup["kill_command"] = ["docker", "kill", owned]
        try:
            killed = subprocess.run(cleanup["kill_command"], capture_output=True, timeout=30, check=False)
            killed_out, killed_err, cleanup["kill_exit"] = killed.stdout, killed.stderr, killed.returncode
        except subprocess.TimeoutExpired as error:
            killed_out, killed_err = error.stdout or b"", error.stderr or b""
            cleanup["kill_timeout"] = True
        except Exception as error:
            killed_out, killed_err = b"", b""
            cleanup["kill_error_type"] = type(error).__name__
        (out / "timeout-kill-stdout.txt").write_bytes(killed_out)
        (out / "timeout-kill-stderr.txt").write_bytes(killed_err)
    except Exception as error:
        stdout, stderr, code = b"", ("HOST_INFRASTRUCTURE:" + type(error).__name__).encode(), 125
    (out / "stdout.txt").write_bytes(stdout)
    (out / "stderr.txt").write_bytes(stderr)
    cleanup["query_command"] = ["docker", "ps", "-a", "--filter", "name=^/" + owned + "$", "--format", "{{.ID}} {{.Names}}"]
    try:
        query = subprocess.run(cleanup["query_command"], capture_output=True, timeout=30, check=False)
        query_out, query_err = query.stdout, query.stderr
        cleanup["query_exit"] = query.returncode
        cleanup["owned_absence_confirmed"] = query.returncode == 0 and not query_out.strip()
    except subprocess.TimeoutExpired as error:
        query_out, query_err = error.stdout or b"", error.stderr or b""
        cleanup["query_timeout"] = True
    except Exception as error:
        query_out, query_err = b"", b""
        cleanup["query_error_type"] = type(error).__name__
    for stream, data in (("stdout", query_out), ("stderr", query_err)):
        path = out / ("owned-query-" + stream + ".txt")
        path.write_bytes(data)
        cleanup["query_" + stream + "_sha256"] = sha(path)
    write(out / "owned-container-cleanup.json", cleanup)
    proof, xml_ids, metadata_errors = None, [], []
    classification, first_oracle, kill = "INFRA_OR_METADATA_STOP", None, False
    source_exact = actual_exact = False
    try:
        values = [line.split(b" ", 1)[1] for line in stdout.splitlines() if line.startswith(b"B8_CAUSAL6_RESULT ")]
        assert len(values) == 1
        proof = json.loads(values[0])
        xml_raw = base64.b64decode(proof.pop("junit_raw_base64"), validate=True)
        (out / "junit.xml").write_bytes(xml_raw)
        assert sha(out / "junit.xml") == proof["junit_raw_sha256"]
        write(out / "proof.json", proof)
        assert proof["case_id"] == case["id"] and proof["selected_original_baseline_PASS_nodeid"] == case["nodeid"]
        assert proof["architecture"] == "amd64" and proof["leg"] == "A" and proof["pytest_exit"] == code
        assert proof["collected_unique_nodeids"] == [case["nodeid"]]
        assert proof["collection_errors"] == proof["deselected"] == []
        assert proof["mutant30_before_after_exact"] and proof["original_full_conftest_without_stub"]
        assert proof["original_conftest_sha256"] == pins[case["id"]]["tests/conftest.py"]
        assert proof["python"].startswith("3.14.8") and proof["machine"] == "x86_64"
        assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
        assert proof["LC_ALL"] == "C" and proof["PYTHONUTF8"] == "0" and proof["utf8_mode"] == 0
        assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
        assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
        assert proof["hypothesis_derandomized"] and proof["hypothesis_database"] is None
        addopts = tomllib.loads((HERE / case["source_relative"] / "pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]["addopts"]
        requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "--confcutdir=/tmp/source", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", case["nodeid"]]
        assert proof["pytest_requested_before_config"] == requested
        assert proof["pytest_arguments_after_config"] == [*addopts, *requested]
        assert proof["pytest_config"] == {"rootpath": "/tmp/source", "inipath": "/tmp/source/pyproject.toml", "configured_addopts": addopts}
        phases = proof["phase_reports"]
        assert [(p["nodeid"], p["when"]) for p in phases] == [(case["nodeid"], when) for when in ("setup", "call", "teardown")]
        assert phases[0]["outcome"] == phases[2]["outcome"] == "passed"
        assert phases[0]["longrepr"] is phases[2]["longrepr"] is None
        xml = ET.fromstring(xml_raw)
        cases = list(xml.iter("testcase"))
        xml_ids = [n.attrib["classname"].replace(".", "/") + ".py::" + n.attrib["name"] for n in cases]
        assert xml_ids == [case["nodeid"]] and not list(xml.iter("error")) and not list(xml.iter("skipped"))
        vv = [(m.group(1).decode(), m.group(2).decode()) for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED)(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
        if code == 0:
            assert phases[1]["outcome"] == "passed" and phases[1]["longrepr"] is None
            assert vv == [(case["nodeid"], "PASSED")] and not list(xml.iter("failure"))
            classification = "SURVIVOR_EQUIVALENCE_OR_OTHER_GUARD_ZERO_KILL"
        else:
            assert code == 1 and phases[1]["outcome"] == "failed"
            assert vv == [(case["nodeid"], "FAILED")] and len(list(xml.iter("failure"))) == 1
            first_oracle = phases[1]["longrepr"]
            assert type(first_oracle) is str
            expected = case["first_oracle_rules"]
            if (_matches_declared_assertion(case, first_oracle, next(xml.iter("failure")))
                    if expected["class_fragment"] == "AssertionError"
                    else _matches_declared_raises(case, first_oracle, next(xml.iter("failure")))):
                classification, kill = "INTENDED_FIRST_ORACLE_FUNCTIONAL_FAILURE", True
            else:
                classification = "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"
    except Exception as error:
        metadata_errors.append(type(error).__name__)
    try:
        check_private()
        source_exact = True
        check_actual(guard)
        actual_exact = True
    except Exception as error:
        metadata_errors.append("source-guard-" + type(error).__name__)
    may_continue = (classification in {"INTENDED_FIRST_ORACLE_FUNCTIONAL_FAILURE", "SURVIVOR_EQUIVALENCE_OR_OTHER_GUARD_ZERO_KILL"}
        and not metadata_errors and not timed_out and cleanup["owned_absence_confirmed"] and source_exact and actual_exact)
    if not may_continue:
        kill = False
    receipt = {"case_id": case["id"], "classification": classification, "exit": code, "timed_out": timed_out,
        "seconds": round(time.monotonic() - started, 3), "command": command, "proof": proof,
        "first_oracle_longrepr": first_oracle, "first_oracle_functional_kill": kill,
        "later_assertions_credit": False, "metadata_errors": metadata_errors, "continue_next_independent_case": may_continue,
        "owned_absence_confirmed": cleanup["owned_absence_confirmed"], "source30_and_selected_four_before_after_exact": source_exact,
        "actual_guard_before_after_exact": actual_exact, "stdout_sha256": sha(out / "stdout.txt"),
        "stderr_sha256": sha(out / "stderr.txt"), "cleanup_sha256": sha(out / "owned-container-cleanup.json"),
        "baseline_original65_green_claim": False, "actual_phase_acceptance": False}
    write(out / "receipt.json", receipt)
    rows.append({"case_id": case["id"], "executed": True, "receipt_sha256": sha(out / "receipt.json"),
        "classification": classification, "kill": kill, "continue_next": may_continue})
    print(json.dumps({"event": "CASE_TERMINAL", **rows[-1]}), flush=True)
    if not may_continue:
        break
completed = len(rows) == 4 and all(r["continue_next"] for r in rows)
executed = [row for row in rows if row["executed"]]
absent = bool(executed) and all(read(epoch / r["case_id"] / "owned-container-cleanup.json")["owned_absence_confirmed"] for r in executed)
write(epoch / "terminal.json", {"status": "ALL_FOUR_CONTINUATION_CASES_CLASSIFIED_NO_BC01_BC02_OR_BASELINE_RERUN" if completed else "STOPPED_NOT_ALL_FOUR_CONTINUATION_CASES_CLASSIFIED",
    "cases": rows, "root_release_sha256": sha(release_path), "actual_guard_sha256": sha(guard_path),
    "all_owned_names_absent_confirmed": absent, "cache_slot_free_claim": absent,
    "observed_first_oracle_kills": sum(r["kill"] for r in rows), "no_later_assertion_credit": True,
    "actual_or_full_B8_phase_acceptance": False, "prior_BC01_original_credited_kills": 0,
    "prior_BC01_classification_unchanged_no_transfer": True, "BC01_or_baseline_rerun": False,
    "prior_BC02_original_credited_kills": 0, "prior_BC02_classification_unchanged_no_transfer": True, "BC02_or_baseline_rerun": False})
print(json.dumps({"event": "TERMINAL", "directory": str(epoch), "all_four_continuation_classified": completed,
    "terminal_sha256": sha(epoch / "terminal.json")}), flush=True)
raise SystemExit(0 if completed else 1)
