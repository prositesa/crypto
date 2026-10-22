"""PREPARED UNEXECUTED: completed B8 v2 evidence only, after root terminal notice."""
import argparse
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

H = Path(__file__).resolve().parent
ROOT = H.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
inv = lambda p: {q.relative_to(p).as_posix(): sha(q) for q in sorted(p.rglob("*")) if q.is_file()}
HOST = "0b9a5a27de400b644f25e5614bf1391d236981032abed6bb7e834d334a052b2b"
INNER = "bbe198a8321c9b7209ccdb121438eec0570b9182bcfa4391e6f9ced86c43abf5"
PLAN = "96e824ca6f9add88711ad2ff5a31a2106375cc69f7212f38681ae9ec2dfe7420"
PREP = "b14aa80768908fa082b0842aa919ef228a904b4689c6fed98f8d031e4cdb5e5d"
OUT = H / "continuation-runtime-completed-independent-peer-r11-v2.json"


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
    assert {Path(p).as_posix() for p in guard["shared_memory_pins"]} == {
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
    assert all(sha(Path(p)) == digest for p, digest in guard["shared_memory_pins"].items())


parser = argparse.ArgumentParser()
parser.add_argument("--root-announced-terminal", action="store_true", required=True)
parser.add_argument("--epoch", type=Path, required=True)
parser.add_argument("--announced-terminal-sha256", required=True)
parser.add_argument("--announced-host-sha256", required=True)
args = parser.parse_args()
assert not OUT.exists()
epoch = args.epoch.resolve()
assert epoch.is_relative_to(H / "continuation-runtime-v2")
assert args.announced_host_sha256 == HOST
assert sha(epoch / "terminal.json") == args.announced_terminal_sha256
terminal = read(epoch / "terminal.json")
assert sha(H / "runtime-continuation-harness-preparation-v2.json") == PREP
assert sha(H / "run_b8_owner_continuation_host_linux_01a16039_v2.py") == sha(epoch / "host_runner.py") == HOST
assert sha(H / "run_b8_owner_continuation_inner_linux_01a16039_v2.py") == sha(epoch / "control/run_inner.py") == INNER
assert sha(H / "runtime-plan-v2.json") == sha(epoch / "control/runtime-plan.json") == PLAN
assert sha(H / "runtime-input-pins-v2.json") == sha(epoch / "control/runtime-input-pins.json") == "abeebcf67b4520e6030cdb57fa530f5f0b847938a346130a855b8e9bccadb377"
assert sha(H / "test-repair-source-static-completed-root-review-v1.json") == "3fa4c853bf95d8dab0ad25c49ad5df7d7dc50c7a35bd2aa47dddf0a5f0dae1e9"
assert sha(H / "test-repair-source-static-independent-peer-r11-v1.json") == "b840ef2cef488855eddcca8c6087ed81d0a1607c733909f96911610f444356d5"
plan = read(H / "runtime-plan-v2.json")
release = read(epoch / "root-release.json")
assert sha(epoch / "root-release.json") == terminal["root_release_sha256"]
assert release["status"] == "ROOT_RELEASE_B8_OWNER_V2_CONTINUATION_THREE_PLUS_THREE_FULL"
assert release["host_sha256"] == HOST and release["inner_sha256"] == INNER and release["plan_sha256"] == PLAN
for key in ("root_source_static_review", "independent_source_static_review"):
    path = Path(release[key + "_path"]).resolve()
    assert path.is_relative_to(H) and sha(path) == release[key + "_sha256"]
guard_path = Path(release["actual_guard_path"]).resolve()
assert guard_path.is_relative_to(H) and sha(guard_path) == release["actual_guard_sha256"] == terminal["actual_guard_sha256"]
guard = read(guard_path)
check_actual(guard)
pins = read(H / "runtime-input-pins-v2.json")
source29 = read(H / "source-pins-final-v2.json")
assert len(pins) == 30 and len(source29) == 29
assert pins["tests/unit/brain/test_prompt_binding.py"] == "99ec6332de1dd81822aaea380ba8eae20d2df1b04fc965a16b9598479c4686ed"
assert inv(H / "source-v2") == inv(H / "frozen-source-v2") == source29
assert inv(H / "runtime-source-v2") == pins
assert {p: d for p, d in pins.items() if p != "tests/conftest.py"} == source29
assert sha(ROOT / "tests/conftest.py") == pins["tests/conftest.py"]
old_red = read(H / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
assert sha(H / "runtime-first-RED-completed-packet-linux-01a16039-v1.json") == "29283db950a9cbe05ef5d8f55ebf42285919b7e63da4332b4ab1a24e1decec43"
assert len(old_red["artifacts"]) == 16 and all(sha(H / path) == digest for path, digest in old_red["artifacts"].items())
reuse = plan["reused_AMD_A63"]
for relative, digest in reuse["artifact_pins"].items():
    assert sha(H / relative) == digest
for label in ("old_source29_pins", "source_projection_proof", "closed_RED_packet", "closed_RED_root", "closed_RED_execution_peer"):
    assert sha(H / reuse[label + "_path"]) == reuse[label + "_sha256"]
assert inv(H / "source") == inv(H / "frozen-source-v1") == read(H / reuse["old_source29_pins_path"])
assert inv(H / "runtime-source-v1") == read(H / "runtime-input-pins-v1.json")
old = read(H / reuse["proof_path"])
assert old["pytest_exit"] == 1 and len(old["collected_unique_nodeids"]) == 65
old63 = [p["nodeid"] for p in old["phase_reports"] if p["when"] == "call" and p["outcome"] == "passed"]
assert old63 == reuse["ids"] and len(old63) == len(set(old63)) == 63
old63_phases = [p for p in old["phase_reports"] if p["nodeid"] in old63]
assert old63_phases == [{"nodeid": node, "when": phase, "outcome": "passed", "longrepr": None} for node in old63 for phase in ("setup", "call", "teardown")]
projection = read(H / reuse["source_projection_proof_path"])
assert projection["original63_passed_IDs_source_projection"] == old63 and projection["old_passed_purpose_case_effective_INPUT_exact"]
groups = plan["legs"]
assert [g["architecture"] + "-" + g["leg"] for g in groups] == ["amd64-A", "amd64-B", "arm64-A", "arm64-B"]
assert [g["expected_cases"] for g in groups] == [3, 66, 66, 66]
assert set(groups[0]["expected_nodeids"]).isdisjoint(old63)
assert set(groups[0]["expected_nodeids"]) | set(old63) == set(plan["full66_expected_nodeids_prospective"])
assert len(set(plan["full66_expected_nodeids_prospective"])) == 66
assert len(terminal["legs"]) <= 4
rows, pin_output, total_phases = [], {}, 0
fresh_full_pass = 0
for index, row in enumerate(terminal["legs"]):
    group = groups[index]
    name = group["architecture"] + "-" + group["leg"]
    assert row["directory"] == name
    folder = epoch / name
    assert sha(folder / "receipt.json") == row["receipt_sha256"]
    receipt = read(folder / "receipt.json")
    start = read(folder / "start.json")
    assert receipt["command"] == start["command"] and receipt["image"] == plan["images"][group["architecture"]]
    command = receipt["command"]
    for option, value in (("--network", "none"), ("--user", "1000:1000"), ("--memory", "512m"),
        ("--platform", "linux/" + group["architecture"]), ("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")):
        assert command[command.index(option) + 1] == value
    assert "--read-only" in command and "--pull=never" in command
    assert command[-8:] == [receipt["image"], "-I", "-B", "-X", "utf8=" + ("0" if group["leg"] == "A" else "1"), "/control/run_inner.py", group["leg"], group["architecture"]]
    assert receipt["stdout_sha256"] == sha(folder / "stdout.txt") and receipt["stderr_sha256"] == sha(folder / "stderr.txt")
    assert receipt["actual_guard_sha256"] == release["actual_guard_sha256"] and receipt["runtime_input_pins_sha256"] == terminal["runtime_input_pins_sha256"]
    assert receipt["private_source30_before_after_exact"] and receipt["actual_guard_before_after_exact"]
    cleanup = read(folder / "owned-container-cleanup.json")
    assert sha(folder / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
    owned = command[command.index("--name") + 1]
    assert cleanup["owned_name"] == owned
    assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + owned + "$", "--format", "{{.ID}} {{.Names}}"]
    assert cleanup["query_exit"] == 0 and not cleanup["query_timeout"] and cleanup["owned_absence_confirmed"]
    assert (folder / "owned-container-query-stdout.txt").read_bytes() == b""
    for stream in ("stdout", "stderr"):
        assert sha(folder / ("owned-container-query-" + stream + ".txt")) == cleanup["query_" + stream + "_sha256"]
    stdout = (folder / "stdout.txt").read_bytes()
    payloads = [line.split(b" ", 1)[1] for line in stdout.splitlines() if line.startswith(b"B8_OWNER_NEW_MODULE_RESULT ")]
    vv = [(m.group(1).decode(), m.group(2).decode()) for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED|SKIPPED|ERROR)(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
    assert [node for node, outcome in vv if outcome == "PASSED"] == receipt["successful_unique_vv_nodeids"]
    observed = {"directory": name, "exit": receipt["exit"], "timed_out": receipt["timed_out"], "vv_outcomes": dict(Counter(o for _, o in vv)),
        "vv_only_partial_no_completed_credit": True, "complete_proof": False, "owned_name": owned, "owned_absence": True, "metadata_errors": receipt["metadata_errors"]}
    if payloads:
        assert len(payloads) == 1
        proof = json.loads(payloads[0])
        xml_raw = base64.b64decode(proof.pop("junit_raw_base64"), validate=True)
        assert proof == read(folder / "proof.json") == receipt["proof"]
        assert xml_raw == (folder / "report.xml").read_bytes() and hashlib.sha256(xml_raw).hexdigest() == proof["junit_raw_sha256"]
        ids = proof["collected_unique_nodeids"]
        assert len(ids) == len(set(ids)) and ids == group["expected_nodeids"]
        assert dict(Counter(n.split("[", 1)[0] for n in ids)) == proof["observed_family_case_counts"] == group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]
        assert dict(Counter(n.split("::", 1)[0] for n in ids)) == proof["observed_module_case_counts"] == group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]
        assert proof["architecture"] == group["architecture"] and proof["leg"] == group["leg"] and proof["cohort"] == group["cohort"]
        assert proof["pytest_exit"] == receipt["exit"] and proof["collection_errors"] == proof["deselected"] == []
        assert proof["python"].startswith("3.14.8") and proof["machine"] == {"amd64": "x86_64", "arm64": "aarch64"}[group["architecture"]]
        assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
        assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
        expected_utf8 = 0 if group["leg"] == "A" else 1
        assert proof["LC_ALL"] == ("C" if expected_utf8 == 0 else "C.UTF-8") and proof["PYTHONUTF8"] == str(expected_utf8) and proof["utf8_mode"] == expected_utf8
        if group["leg"] == "B":
            assert proof["LANG"] == "C.UTF-8" and proof["TZ"] == "UTC"
        assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500 and proof["hypothesis_database"] is None and proof["hypothesis_derandomized"]
        assert proof["source30_before_after_exact"] and proof["candidate29_raw_exact"] and proof["original_full_conftest_without_stub"]
        assert proof["original_conftest_sha256"] == pins["tests/conftest.py"] and not proof["original_52_139_87_suites_rerun"]
        assert not proof["property_examples_claimed"]
        mounts = {line.split()[4]: line.split()[5].split(",") for line in proof["mountinfo_relevant"]}
        assert set(mounts) == {"/", "/tmp", "/prototype", "/control"}
        assert all("ro" in mounts[p] for p in ("/", "/prototype", "/control")) and "rw" in mounts["/tmp"]
        requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "--confcutdir=/tmp/source", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", *group["selectors"]]
        addopts = tomllib.loads((H / "source-v2/pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]["addopts"]
        assert proof["pytest_requested_before_config"] == requested and proof["pytest_arguments_after_config"] == [*addopts, *requested]
        assert proof["pytest_config"] == {"rootpath": "/tmp/source", "inipath": "/tmp/source/pyproject.toml", "configured_addopts": addopts}
        phases = proof["phase_reports"]
        assert all(p["nodeid"] in ids and p["when"] in {"setup", "call", "teardown"} for p in phases)
        xml = ET.fromstring(xml_raw)
        cases = list(xml.iter("testcase"))
        xml_ids = [n.attrib["classname"].replace(".", "/") + ".py::" + n.attrib["name"] for n in cases]
        assert xml_ids == receipt["xml_nodeids"] and set(xml_ids).issubset(ids)
        calls = [p for p in phases if p["when"] == "call"]
        full_green = (receipt["exit"] == 0 and not receipt["timed_out"] and not receipt["metadata_errors"]
            and phases == [{"nodeid": node, "when": when, "outcome": "passed", "longrepr": None} for node in ids for when in ("setup", "call", "teardown")]
            and vv == [(node, "PASSED") for node in ids] and xml_ids == ids
            and not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped")))
        assert full_green == (receipt["status"] == "GREEN_NEW_MODULES_ONLY")
        if full_green:
            fresh_full_pass += len(ids)
            total_phases += len(phases)
        observed.update({"complete_proof": True, "collected_cases": len(ids), "call_outcomes": dict(Counter(p["outcome"] for p in calls)),
            "phase_reports": len(phases), "phase_outcomes": {str(k): v for k, v in Counter((p["when"], p["outcome"]) for p in phases).items()},
            "full_green_cohort_credit": full_green, "failure_first_oracles": [{"nodeid": p["nodeid"], "when": p["when"], "longrepr": p["longrepr"],
                "no_later_assertion_credit": True} for p in phases if p["outcome"] != "passed"],
            "vv_only_partial_no_completed_credit": False})
    else:
        assert receipt["status"] != "GREEN_NEW_MODULES_ONLY" and receipt["proof"] is None
    rows.append(observed)
    pin_output.update({p.relative_to(epoch).as_posix(): sha(p) for p in folder.rglob("*") if p.is_file()})
started = [row["directory"] for row in rows]
not_started = [g["architecture"] + "-" + g["leg"] for g in groups[len(rows):]]
assert all(not (epoch / name).exists() for name in not_started)
all_green = len(rows) == 4 and all(row.get("full_green_cohort_credit", False) for row in rows)
assert all_green == (terminal["status"] == "ALL_FOUR_CONTINUATION_COHORTS_GREEN_AMD_A_CROSS_EPOCH_UNION66")
assert terminal["all_owned_names_absent_confirmed"] and terminal["cache_slot_free_claim"]
assert not terminal["actual_adoption_or_phase_acceptance"] and terminal["no_single66_AMD_A_claim"]
union = None
if rows and rows[0].get("full_green_cohort_credit"):
    fresh3 = read(epoch / "amd64-A/proof.json")["collected_unique_nodeids"]
    assert len(fresh3) == 3 and set(fresh3).isdisjoint(old63)
    assert set(fresh3) | set(old63) == set(plan["full66_expected_nodeids_prospective"])
    union = {"retained_actual_original63_PASS": 63, "fresh3_PASS": 3, "disjoint_cases": 66,
        "retained_phase_reports": 189, "fresh_phase_reports": 9, "single66_AMD_A_run": False}
if all_green:
    assert fresh_full_pass == 201 and total_phases == 603 and union is not None
    assert terminal["AMD_A_cross_epoch_union"]["disjoint_total"] == 66 and not terminal["AMD_A_cross_epoch_union"]["single66_run"]
check_actual(guard)
assert inv(H / "source-v2") == inv(H / "frozen-source-v2") == source29 and inv(H / "runtime-source-v2") == pins
assert all(sha(H / path) == digest for path, digest in old_red["artifacts"].items())
result = {"status": "COMPLETED_CONTINUATION_EXECUTION_PEER_GREEN_BOUNDED_CACHE" if all_green else "COMPLETED_CONTINUATION_EXECUTION_PEER_CLOSED_RED_ONLY",
    "announced_terminal_sha256": args.announced_terminal_sha256, "host_sha256": HOST, "inner_sha256": INNER, "plan_sha256": PLAN,
    "actual_guard_sha256": sha(guard_path), "actual_filtered_file_count_from_fresh_guard": guard["actual_filtered_file_count"],
    "guard_HEAD_from_fresh_release": guard["head"], "actual_guard_SAME2_HEAD_origin_status_before_after_exact": True,
    "source30_frozen29_old_v1_RED16_exact": True, "executed_cohorts": rows, "not_started": not_started,
    "fresh_full_green_case_executions": fresh_full_pass, "fresh_full_green_phase_reports": total_phases,
    "AMD_A_cross_epoch_union": union, "all_four_continuation_cohorts_green": all_green,
    "no_single66_AMD_A_or_original65_GREEN_claim": True, "old63_projection_paired_source_review_bound": True,
    "raw_output_pins": pin_output, "all_owned_absence_confirmed": True,
    "actual_package_CFE_S01_B8_phase_or_financial_activation": False,
    "reviewer_execution_scope_only_no_import_collection_tests_rerun": True,
    "actual_HF_SAME2_git_sync_edits": False, "helper_sha256": sha(Path(__file__))}
OUT.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": result["status"]}))
