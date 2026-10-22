"""PREPARED UNEXECUTED: finite4 continuation terminal artifact auditor after explicit root notice.

Reviewer authored original B8 source/tests and original RED runner. This auditor
is independent of worker's continuation harness and root's execution, not independent
review of the reviewer's own original source. No test/product/container/Git calls.
"""

import argparse
import ast
import base64
import copy
import hashlib
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
B8 = HERE.parent
ROOT = HERE.parents[4]
HOST = "15e742852a21399c4a8978900a97c945bc67bfe93149786027c6cdb047df546e"
INNER = "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
PLAN = "036a2c6685b302b0ef2f7a084bfb463425e5820bd90526ba91da5160c30c8c5f"
PREPARATION = "71be71105c319454ebb18e3c66e258106d49deb5c307d3189c1da176fec3c10d"
WORKER = "fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1"
CONTINUATION = "c3cc99337bab41a4dc88d435c2eb2ffcc8c1f4e715ef82368799619fd71e62a2"
ROOT_REVIEW = "3a67faed65e3c13433b724df1a5f2fd95877ef867bafe74c8f233ffde056643b"
PEER = "93f02eae307037eb578ca8faf111eba14feea4d647bcc09d9810352ed03f9e97"
ANNOUNCED_RELEASE = "9ebdf47ce28b8bdde850677146269039799e1bcec7b34f2a193307caa3ac7977"
ANNOUNCED_GUARD = "7b06ad74879b0be7337a08574b71530489adc91079a4e0247efb0fd583589f1d"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
inventory = lambda path: {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob("*")) if p.is_file()}
dump = lambda node: ast.dump(node, include_attributes=False)


def contained(base, offered):
    path = Path(offered)
    path = (path if path.is_absolute() else base / path).resolve()
    assert path.is_relative_to(base.resolve())
    return path


def parent_at(tree, route):
    for field, index in route[:-1]:
        tree = getattr(tree, field)
        if index is not None:
            tree = tree[index]
    return tree, *route[-1]


def reconstruct(case, recipe, original_pins):
    raw = (B8 / "runtime-source-v1" / case["changed_path"]).read_bytes()
    tree = ast.parse(raw)
    parent, field, index = parent_at(tree, case["AST_path"])
    original_node = getattr(parent, field) if index is None else getattr(parent, field)[index]
    assert hashlib.sha256(dump(original_node).encode()).hexdigest() == case["original_node_AST_sha256"]
    lines = raw.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    start = offsets[original_node.lineno - 1] + original_node.col_offset
    end = offsets[original_node.end_lineno - 1] + original_node.end_col_offset
    replacement = recipe["replacement_text_recipe_only"]
    deletion = replacement == "DELETE_THIS_ONE_ASSIGNMENT"
    if deletion:
        assert isinstance(original_node, ast.Assign) and index is not None
        start, end = offsets[original_node.lineno - 1], offsets[original_node.end_lineno]
        offered = b""
    else:
        offered = replacement.encode("utf-8")
    reconstructed = raw[:start] + offered + raw[end:]
    mutant = HERE / case["source_relative"] / case["changed_path"]
    assert mutant.read_bytes() == reconstructed
    inverse = copy.deepcopy(ast.parse(reconstructed))
    owner, attribute, position = parent_at(inverse, case["AST_path"])
    if deletion:
        getattr(owner, attribute).insert(position, copy.deepcopy(original_node))
    elif position is None:
        setattr(owner, attribute, copy.deepcopy(original_node))
    else:
        getattr(owner, attribute)[position] = copy.deepcopy(original_node)
    assert dump(inverse) == dump(tree)
    assert reconstructed[:start] + raw[start:end] + reconstructed[start + len(offered):] == raw
    pins = read(HERE / case["pins_relative"])
    assert len(pins) == 30 and inventory(HERE / case["source_relative"]) == pins
    assert [relative for relative in original_pins if pins[relative] != original_pins[relative]] == [case["changed_path"]]
    assert pins[case["changed_path"]] == case["new_sha256"]
    return pins


def first_oracle(case, longrepr, xml_failure):
    rules = case["first_oracle_rules"]
    lines = longrepr.splitlines()
    frames = [(index, line) for index, line in enumerate(lines)
        if re.match(r"^(?:/tmp/source/)?tests/[^\r\n]+\.py:\d+:", line)]
    if not frames:
        return False, "No final source frame; zero credit pending manual review"
    index, final_frame = frames[-1]
    tail = "\n".join(lines[index + 1:])
    xml_message = xml_failure.attrib.get("message", "")
    if rules["class_fragment"] != "AssertionError":
        assert case["id"] in {"BC04", "BC05"}
        contract = case["raises_source_contract"]
        assert contract["path"] == case["nodeid"].split("::", 1)[0]
        raw = contained(HERE / case["source_relative"], contract["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
        test_tree = ast.parse(raw)
        selected_name = case["nodeid"].split("::", 1)[1].split("[", 1)[0]
        selected = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == selected_name)
        helper = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
        with_node = helper.body[0]
        imported = next(n for n in test_tree.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_grounding")
        pytest_import = next(n for n in test_tree.body if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names))
        for node, key in ((selected, "selected_test_AST_sha256"), (helper, "helper_AST_sha256"), (with_node, "with_AST_sha256"), (imported, "exception_import_AST_sha256"), (pytest_import, "pytest_import_AST_sha256")):
            assert hashlib.sha256(dump(node).encode()).hexdigest() == contract[key]
        assert contract["selected_test_AST_sha256"] == case["selected_test_AST_sha256"]
        assert isinstance(with_node, ast.With) and with_node.lineno == contract["line"] == 207
        assert dump(with_node) == dump(ast.parse("with pytest.raises(GroundingContractError) as caught:\n    action()\n").body[0])
        assert dump(imported) == dump(ast.parse("from trader_domain.brain_grounding import GroundingContractError").body[0])
        assert dump(pytest_import) == dump(ast.parse("import pytest").body[0])
        header = ast.get_source_segment(raw.decode(), with_node).splitlines()[0].strip()
        assert header == contract["statement"] == rules["statement_fragment"]
        assert rules["source_location_fragment"] == Path(contract["path"]).name + ":207: in refused"
        message = contract["native_exact_message"]
        assert message == "Failed: DID NOT RAISE GroundingContractError"
        exact = (final_frame == contract["path"] + ":207: in refused"
            and bool(lines[index + 1:]) and lines[index + 1].strip() == header
            and xml_failure.text == longrepr and xml_message == message
            and lines[-1] == "E   " + message and rules["class_fragment"] in longrepr)
        return exact, {"last_frame": final_frame, "frozen_raises_contract": contract,
            "XML_text_equals_hook": xml_failure.text == longrepr,
            "XML_exact_native_message": xml_message, "terminal_error_line": lines[-1]}
    assert case["id"] in {"BC03", "BC06"}
    contract = case["assertion_source_contract"]
    assert set(contract) == {"path", "sha256", "line", "assert_AST_sha256", "statement"}
    assert contract["path"] == case["nodeid"].split("::", 1)[0]
    assert type(contract["line"]) is int and contract["line"] > 0
    raw = contained(HERE / case["source_relative"], contract["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    nodes = [node for node in ast.walk(ast.parse(raw))
        if isinstance(node, ast.Assert) and node.lineno == contract["line"]]
    assert len(nodes) == 1
    assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == contract["assert_AST_sha256"]
    assert ast.get_source_segment(raw.decode("utf-8"), nodes[0]) == contract["statement"] == rules["statement_fragment"]
    assert rules["source_location_fragment"] == Path(contract["path"]).name + ":" + str(contract["line"]) + ":"
    actual = re.fullmatch(r"([^:\r\n]+\.py):([0-9]+):(?: in [^\r\n]+)?", final_frame)
    following = lines[index + 1:]
    exact = (actual is not None and actual.group(1) == contract["path"]
        and int(actual.group(2)) == contract["line"] and bool(following)
        and following[0].strip() == contract["statement"]
        and xml_failure.text == longrepr and type(xml_message) is str
        and xml_message.startswith("assert "))
    return exact, {"last_frame": final_frame, "frozen_assertion_contract": contract,
        "XML_text_equals_hook": xml_failure.text == longrepr,
        "XML_message_prefix": xml_message.splitlines()[0] if xml_message else "",
        "exception_class_inferred_from_pinned_native_Assert_not_serialized": True}


def current_guard_hashes_only(guard):
    assert guard["schema"] == "b8-owner.actual-guard.v1" and Path(guard["workspace"]).resolve() == ROOT
    pins = guard["actual_source_pins"]
    # Dynamic after root's checkpoint: no obsolete981 or forecast983 hardcode.
    assert type(guard["actual_filtered_file_count"]) is int
    assert len(pins) == guard["actual_filtered_file_count"]
    for relative, expected in pins.items():
        path = contained(ROOT, relative)
        assert ".claude" not in path.parts and not path.name.lower().startswith(".env")
        assert sha(path) == expected
    assert {Path(path).as_posix() for path in guard["shared_memory_pins"]} == {
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
    assert all(sha(Path(path)) == expected for path, expected in guard["shared_memory_pins"].items())
    return len(pins)


parser = argparse.ArgumentParser()
parser.add_argument("--root-announced-terminal", action="store_true", required=True)
parser.add_argument("--epoch", type=Path, required=True)
parser.add_argument("--announced-terminal-sha256", required=True)
parser.add_argument("--announced-host-sha256", required=True)
parser.add_argument("--output", type=Path, default=HERE / "continuation-v3/completed-execution-independent-peer-linux-01a16039-v3.json")
args = parser.parse_args()
assert args.announced_host_sha256 == HOST
epoch = contained(HERE / "continuation-runtime-v3", args.epoch)
out = contained(HERE, args.output)
assert not out.exists()
assert re.fullmatch(r"[0-9a-f]{64}", args.announced_terminal_sha256)
assert sha(epoch / "terminal.json") == args.announced_terminal_sha256
terminal = read(epoch / "terminal.json")
assert sha(HERE / "preparation-packet-v1.json") == PREPARATION
assert sha(HERE / "preparation-independent-source-harness-review-worker-v1.json") == WORKER
assert sha(HERE / "run_causal4_continuation_host_worker_v3.py") == sha(epoch / "host_runner.py") == HOST
assert sha(HERE / "run_causal4_continuation_inner_worker_v3.py") == INNER
assert sha(HERE / "runtime-continuation-plan-v3.json") == sha(epoch / "runtime-plan.json") == PLAN
prep = read(HERE / "preparation-packet-v1.json")
assert sha(HERE / prep["evidence_pins_file"]) == prep["evidence_pins_sha256"]
evidence = read(HERE / prep["evidence_pins_file"])
assert len(evidence) == prep["evidence_pins_count"] == 203
for relative, expected in evidence.items():
    assert sha(contained(HERE, relative)) == expected
assert sha(HERE / "continuation-v3/preparation-packet-v3.json") == CONTINUATION
assert sha(HERE / "continuation-v3/preparation-completed-root-source-harness-review-v3.json") == ROOT_REVIEW
assert sha(HERE / "continuation-v3/source-harness-metadata-independent-peer-linux-01a16039-v3.json") == PEER
continuation_packet = read(HERE / "continuation-v3/preparation-packet-v3.json")
continuation_evidence_path = HERE / continuation_packet["evidence_manifest"]["path"]
assert sha(continuation_evidence_path) == continuation_packet["evidence_manifest"]["sha256"]
continuation_evidence = read(continuation_evidence_path)
assert len(continuation_evidence) == continuation_packet["evidence_count"] == 10
for relative, pin in continuation_evidence.items():
    path = contained(HERE, relative)
    assert sha(path) == pin["sha256"] and path.stat().st_size == pin["bytes"]
old40_path = HERE / "continuation-v2/evidence-pins-v2.json"
assert sha(old40_path) == "65f69aa03fa8ee476f9f1fb61886fcaf49fb0145c51168fcff7dab6af181e6f4"
old40 = read(old40_path)
assert len(old40) == 40
for relative, pin in old40.items():
    assert sha(contained(HERE, relative)) == pin["sha256"]
plan = read(HERE / "runtime-continuation-plan-v3.json")
assert plan["architecture"] == "amd64" and plan["leg"] == "A" and plan["hard_timeout_seconds"] == 300
assert plan["owned_kill_timeout_seconds"] == plan["owned_exact_name_query_timeout_seconds"] == 30
assert [case["id"] for case in plan["cases"]] == ["BC03", "BC04", "BC05", "BC06"]
for relative, expected in plan["immutable_basis"].items():
    assert sha(contained(B8, relative)) == expected
source29 = read(B8 / "source-pins-final-v1.json")
original30 = read(B8 / "runtime-input-pins-v1.json")
assert len(source29) == 29 and len(original30) == 30
assert inventory(B8 / "source") == inventory(B8 / "frozen-source-v1") == source29
assert inventory(B8 / "runtime-source-v1") == original30
baseline_packet = read(B8 / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
for relative, expected in baseline_packet["artifacts"].items():
    assert sha(contained(B8, relative)) == expected
baseline = read(B8 / "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json")
baseline_passed = [phase["nodeid"] for phase in baseline["phase_reports"] if phase["when"] == "call" and phase["outcome"] == "passed"]
assert baseline["pytest_exit"] == 1 and len(baseline["collected_unique_nodeids"]) == 65
assert len(baseline_passed) == len(set(baseline_passed)) == 63 and len(baseline["phase_reports"]) == 195
assert all(phase["outcome"] == "passed" for phase in baseline["phase_reports"] if phase["when"] != "call")
positive = [node for node in baseline_passed if "::test_real_b1_and_b2_roundtrip_releases_only_after_truthful_terminal_sink[" in node]
assert len(positive) == 2 and all(case["nodeid"] in baseline_passed for case in plan["cases"])
design = read(B8 / "finite-causal-plan-independent-r11-v1.json")
recipes = {case["id"]: case for case in design["cases"]}
mutant_pins = {case["id"]: reconstruct(case, recipes[case["id"]], original30) for case in plan["cases"]}
release = read(epoch / "root-release.json")
assert sha(epoch / "root-release.json") == terminal["root_release_sha256"] == ANNOUNCED_RELEASE
assert release["status"] == "ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A"
assert release["host_sha256"] == HOST and release["inner_sha256"] == INNER and release["plan_sha256"] == PLAN
assert release["preparation_packet_sha256"] == CONTINUATION
assert sha(contained(HERE, release["root_review_path"])) == release["root_review_sha256"]
guard_path = contained(B8, release["actual_guard_path"])
assert sha(guard_path) == release["actual_guard_sha256"] == terminal["actual_guard_sha256"] == ANNOUNCED_GUARD
guard = read(guard_path)
actual_count = current_guard_hashes_only(guard)
rows, findings = [], []
terminal_rows = terminal["cases"]
assert 0 < len(terminal_rows) <= 4
assert [row["case_id"] for row in terminal_rows] == [case["id"] for case in plan["cases"][:len(terminal_rows)]]
for position, row in enumerate(terminal_rows):
    case = plan["cases"][position]
    directory = epoch / case["id"]
    if row["executed"] is False:
        stopped = read(directory / "prelaunch-guard-stop.json")
        assert stopped["container_started"] is False and stopped["kill_credit"] is False
        assert row["classification"] == "PRELAUNCH_GUARD_STOP" and not row["continue_next"] and not row["kill"]
        assert position == len(terminal_rows) - 1
        rows.append({"case_id": case["id"], "classification": "PRELAUNCH_GUARD_STOP", "kill": False, "executed": False})
        continue
    receipt = read(directory / "receipt.json")
    assert sha(directory / "receipt.json") == row["receipt_sha256"]
    assert receipt["case_id"] == case["id"] and receipt["later_assertions_credit"] is False
    assert receipt["baseline_original65_green_claim"] is False and receipt["actual_phase_acceptance"] is False
    command = receipt["command"]
    assert command == read(directory / "start.json")["command"]
    assert all(word in command for word in ("--pull=never", "--read-only", "no-new-privileges", plan["image"]))
    for flag, expected in (("--platform", "linux/amd64"), ("--network", "none"), ("--user", "1000:1000"), ("--memory", "512m"), ("--cap-drop", "ALL")):
        assert command[command.index(flag) + 1] == expected
    mounts = [command[index + 1] for index, word in enumerate(command) if word == "--mount"]
    assert len(mounts) == 2 and all(value.endswith(",readonly") for value in mounts)
    assert any(str((HERE / case["source_relative"]).resolve()) in value and "target=/prototype,readonly" in value for value in mounts)
    assert "LC_ALL=C" in command and "PYTHONUTF8=0" in command and "HYPOTHESIS_PROFILE=gate" in command
    assert sha(directory / "control/run_inner.py") == INNER
    assert sha(directory / "control/source-pins.json") == case["pins_sha256"]
    assert sha(directory / "control/case.json") == case["case_metadata_sha256"]
    for stream in ("stdout", "stderr"):
        assert sha(directory / (stream + ".txt")) == receipt[stream + "_sha256"]
    raw = (directory / "stdout.txt").read_bytes()
    cleanup = read(directory / "owned-container-cleanup.json")
    assert sha(directory / "owned-container-cleanup.json") == receipt["cleanup_sha256"]
    assert cleanup["owned_name"] == command[command.index("--name") + 1]
    assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + cleanup["owned_name"] + "$", "--format", "{{.ID}} {{.Names}}"]
    for stream in ("stdout", "stderr"):
        path = directory / ("owned-query-" + stream + ".txt")
        assert sha(path) == cleanup["query_" + stream + "_sha256"]
    absent = (cleanup["query_exit"] == 0 and cleanup["query_timeout"] is False
        and (directory / "owned-query-stdout.txt").read_bytes().strip() == b""
        and cleanup["owned_absence_confirmed"] is True)
    if cleanup["kill_attempted"]:
        assert cleanup["kill_command"] == ["docker", "kill", cleanup["owned_name"]]
        assert (directory / "timeout-kill-stderr.txt").is_file()
        if cleanup["kill_exit"] == 0:
            assert (directory / "timeout-kill-stdout.txt").read_bytes().strip().decode() == cleanup["owned_name"]
    classification, kill, oracle_detail = "INFRA_OR_METADATA_ZERO_KILL_STOP", False, None
    try:
        assert not receipt["timed_out"] and absent and receipt["metadata_errors"] == []
        assert receipt["source30_and_selected_four_before_after_exact"] and receipt["actual_guard_before_after_exact"]
        values = [json.loads(line.removeprefix(b"B8_CAUSAL6_RESULT ")) for line in raw.splitlines() if line.startswith(b"B8_CAUSAL6_RESULT ")]
        assert len(values) == 1
        encoded = values[0].pop("junit_raw_base64")
        xml_raw = base64.b64decode(encoded, validate=True)
        assert xml_raw == (directory / "junit.xml").read_bytes()
        proof = read(directory / "proof.json")
        assert values[0] == proof == receipt["proof"]
        assert sha(directory / "junit.xml") == proof["junit_raw_sha256"]
        assert proof["case_id"] == case["id"] and proof["selected_original_baseline_PASS_nodeid"] == case["nodeid"]
        assert proof["architecture"] == "amd64" and proof["leg"] == "A"
        assert proof["collected_unique_nodeids"] == [case["nodeid"]]
        assert proof["collection_errors"] == proof["deselected"] == []
        assert proof["mutant30_before_after_exact"] and proof["original_full_conftest_without_stub"]
        assert proof["original_conftest_sha256"] == original30["tests/conftest.py"]
        assert proof["python"].startswith("3.14.8 ") and proof["machine"] == "x86_64"
        assert type(proof["uid"]) is int and proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
        assert proof["LC_ALL"] == "C" and proof["PYTHONUTF8"] == "0" and proof["utf8_mode"] == 0
        assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
        assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
        assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"] is True
        assert proof["original65_or_other_baseline_suite_rerun"] is False and proof["first_oracle_credit_not_classified_by_inner"] is True
        configured = tomllib.loads((HERE / case["source_relative"] / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]["addopts"]
        requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "--confcutdir=/tmp/source", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", case["nodeid"]]
        assert proof["pytest_requested_before_config"] == requested
        assert proof["pytest_arguments_after_config"] == [*configured, *requested]
        assert proof["pytest_config"] == {"rootpath": "/tmp/source", "inipath": "/tmp/source/pyproject.toml", "configured_addopts": configured}
        phases = proof["phase_reports"]
        assert [(phase["nodeid"], phase["when"]) for phase in phases] == [(case["nodeid"], when) for when in ("setup", "call", "teardown")]
        assert phases[0]["outcome"] == phases[2]["outcome"] == "passed"
        assert phases[0]["longrepr"] is phases[2]["longrepr"] is None
        xml = ET.fromstring(xml_raw)
        xml_cases = list(xml.iter("testcase"))
        assert len(xml_cases) == 1 and xml_cases[0].attrib["classname"].replace(".", "/") + ".py::" + xml_cases[0].attrib["name"] == case["nodeid"]
        assert not list(xml.iter("error")) and not list(xml.iter("skipped"))
        vv = [(match.group(1).decode(), match.group(2).decode()) for match in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED)(?: \[\s*\d+%\])?\r?$", raw, re.MULTILINE)]
        assert type(receipt["exit"]) is int and proof["pytest_exit"] == receipt["exit"]
        if receipt["exit"] == 0:
            assert phases[1]["outcome"] == "passed" and phases[1]["longrepr"] is None
            assert vv == [(case["nodeid"], "PASSED")] and not list(xml.iter("failure"))
            classification = "SURVIVOR_EQUIVALENCE_OR_OTHER_GUARD_ZERO_KILL"
        else:
            assert receipt["exit"] == 1 and phases[1]["outcome"] == "failed"
            assert vv == [(case["nodeid"], "FAILED")] and len(list(xml.iter("failure"))) == 1
            longrepr = phases[1]["longrepr"]
            assert type(longrepr) is str and receipt["first_oracle_longrepr"] == longrepr
            matched, oracle_detail = first_oracle(case, longrepr, list(xml.iter("failure"))[0])
            classification = "INTENDED_FIRST_ORACLE_FUNCTIONAL_FAILURE" if matched else "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"
            kill = matched
    except Exception as error:
        oracle_detail = {"audit_metadata_or_infrastructure_error_type": type(error).__name__, "credit": 0}
    assert receipt["first_oracle_functional_kill"] == row["kill"]
    if kill != receipt["first_oracle_functional_kill"] or classification != receipt["classification"]:
        findings.append({"case_id": case["id"], "kind": "HOST_CLASSIFICATION_NOT_CONFIRMED_BY_STRICT_FINAL_FRAME_OR_RAW_AUDIT", "host": receipt["classification"], "independent": classification})
    if not absent:
        kill = False
        findings.append({"case_id": case["id"], "kind": "OWNED_ABSENCE_UNCONFIRMED_ZERO_CREDIT"})
    rows.append({"case_id": case["id"], "executed": True, "classification": classification,
        "first_oracle_kill": kill, "later_assertions_credit": 0, "oracle_detail": oracle_detail,
        "receipt_sha256": sha(directory / "receipt.json"), "owned_absence_confirmed": absent,
        "raw_artifacts": {path.relative_to(epoch).as_posix(): sha(path) for path in directory.rglob("*") if path.is_file()}})
    if not row["continue_next"]:
        assert position == len(terminal_rows) - 1
assert all(not (epoch / case["id"]).exists() for case in plan["cases"][len(terminal_rows):])
independent_kills = sum(row.get("first_oracle_kill", False) for row in rows)
all_absent = bool([row for row in rows if row["executed"]]) and all(row["owned_absence_confirmed"] for row in rows if row["executed"])
assert terminal["all_owned_names_absent_confirmed"] == terminal["cache_slot_free_claim"] == all_absent
assert terminal["no_later_assertion_credit"] is True and terminal["actual_or_full_B8_phase_acceptance"] is False
if terminal["status"] == "ALL_FOUR_CONTINUATION_CASES_CLASSIFIED_NO_BC01_BC02_OR_BASELINE_RERUN":
    assert len(rows) == 4 and all(row["continue_next"] for row in terminal_rows)
else:
    assert terminal["status"] == "STOPPED_NOT_ALL_FOUR_CONTINUATION_CASES_CLASSIFIED"
assert terminal["observed_first_oracle_kills"] == sum(row["kill"] for row in terminal_rows)
assert terminal["prior_BC01_original_credited_kills"] == 0
assert terminal["prior_BC01_classification_unchanged_no_transfer"] is True
assert terminal["BC01_or_baseline_rerun"] is False
assert terminal["prior_BC02_original_credited_kills"] == 0
assert terminal["prior_BC02_classification_unchanged_no_transfer"] is True
assert terminal["BC02_or_baseline_rerun"] is False
assert current_guard_hashes_only(guard) == actual_count
assert inventory(B8 / "source") == inventory(B8 / "frozen-source-v1") == source29
assert inventory(B8 / "runtime-source-v1") == original30
for case in plan["cases"]:
    assert inventory(HERE / case["source_relative"]) == mutant_pins[case["id"]]
report = {"status": "COMPLETED_INDEPENDENT_FINITE_CAUSAL4_CONTINUATION_EXECUTION_ARTIFACT_REVIEW" if not findings else "COMPLETED_EXECUTION_AUDIT_WITH_FINDINGS_NO_AUTOMATIC_CLEARANCE",
    "independence": "Original B8 author; independent of worker continuation harness and root execution. Original finite mutations were authored by r11. Prior root/worker source and harness reviews remain separate.",
    "root_announced_terminal_sha256": args.announced_terminal_sha256, "epoch": str(epoch),
    "host_sha256": HOST, "inner_sha256": INNER, "plan_sha256": PLAN, "preparation_sha256": CONTINUATION,
    "continuation_root_review_sha256": ROOT_REVIEW, "continuation_peer_review_sha256": PEER,
    "continuation10_and_previous40_raw_evidence_exact": True, "prior_BC01_BC02_official_credit_zero_no_transfer": True,
    "preparation_worker_review_sha256": WORKER, "preparation_evidence203_exact": True,
    "all_selected_four_mutants_reconstructed_one_AST_edit_inverse_and_other29_exact": True,
    "original_v1_source29_frozen29_runtime30_and_failed65_preserved": True,
    "baseline": "Original65 overallRED=63PASS2FAIL/195phases; selected4 and genuine roundtrip2 actualPASS reused, never65GREEN or rerun.",
    "actual_guard": {"sha256": sha(guard_path), "dynamic_filtered_count": actual_count,
        "source_and_SAME2_hashes_exact": True, "HEAD_origin_status": "Recorded pinned guard; live Git checks belong to released host, no Git invoked by this auditor."},
    "rows": rows, "independent_first_oracle_kills": independent_kills,
    "survivors_zero_credit": sum(row.get("classification") == "SURVIVOR_EQUIVALENCE_OR_OTHER_GUARD_ZERO_KILL" for row in rows),
    "not_run": [case["id"] for case in plan["cases"][len(rows):]], "all_started_owned_names_absent": all_absent,
    "findings": findings, "limits": ["Only first actual final-frame oracle counts, no later assertion credit", "No general hostile same-UID traceback authenticity/isolation claim", "No actual package/CFE-S01/phase/Clock/UTC/provider/financial authority", "No product import/collection/test/container/Git/sync/router/network/model/account execution by this audit"],
    "helper_sha256": sha(Path(__file__))}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "first_oracle_kills": independent_kills, "findings": findings}))
