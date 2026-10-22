"""PREPARED ONLY: original normal cohort focused/whole terminal evidence audit."""
import argparse
import hashlib
import json
import os
import re
import runpy
import subprocess
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parent
ROOT = H.parents[4]
F = ROOT / ".cache/p4-impl/R11/resume-20261019/coin-m-funding-knowledge-foundation-v1"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
canon = lambda x: json.dumps(x, sort_keys=True, separators=(",", ":"))
SOURCE = "src/trader_domain/brain_calibration_cohort.py"
TEST = "tests/unit/brain/test_calibration_cohort.py"
CANDIDATES = {SOURCE: "69c9237f7f0c6721b86a4ed19845555f4b03e05ee56241c36df3216e6457f399",
    TEST: "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177"}
GLOBALS = ["tests/architecture/test_tripwires.py::" + name for name in (
    "test_no_host_clock_read_outside_the_clock_module", "test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "test_step_1b_scope_law_holds_in_src", "test_no_code_rule_is_silenced_with_noqa_in_src")]
RUNNER = "314d7a54d0ac41793e4ded2a8e54b7527b389dfec9262c6a77f9f51da75fc4b8"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"


def field(document, *names):
    present = [name for name in names if name in document]
    assert len(present) == 1, (names, present)
    return document[present[0]]


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, timeout=30).decode().strip()


def payload(path):
    raw = path.read_text(encoding="utf-8")
    values = [json.loads(line.split(" ", 1)[1]) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    assert len(values) == 1
    return raw, values[0]


parser = argparse.ArgumentParser()
parser.add_argument("--root-announced-terminal", action="store_true", required=True)
parser.add_argument("--kind", choices=("focus", "whole"), required=True)
for name in ("host", "freeze", "run", "stdout", "stderr"):
    parser.add_argument("--" + name, type=Path, required=True)
parser.add_argument("--host-sha256", required=True)
parser.add_argument("--freeze-sha256", required=True)
parser.add_argument("--claim", type=Path, required=True)
parser.add_argument("--claim-sha256", required=True)
parser.add_argument("--focused-peer", type=Path)
parser.add_argument("--focused-peer-sha256")
args = parser.parse_args()
OUT = H / ("actual-focused-independent-completed-peer-r11-v1.json" if args.kind == "focus" else "whole-independent-completed-peer-r11-v1.json")
assert not OUT.exists()
for path in (args.host, args.freeze, args.stdout, args.stderr, args.claim):
    assert path.resolve().is_relative_to(H)
assert sha(args.host) == args.host_sha256 and sha(args.freeze) == args.freeze_sha256
assert sha(args.claim) == args.claim_sha256
claim = read(args.claim)
assert claim["new_paths_and_desired_raw_sha256"] == CANDIDATES
host, freeze = read(args.host), read(args.freeze)
assert host["freeze_sha256"] == args.freeze_sha256 and host["exit"] in (0, 1)
pins = field(freeze, "pins", "expected984_pins", "expected_pins")
memory = field(freeze, "shared_memory_pins", "same2_pins")
extras = field(freeze, "ignored_extra_file_pins_hash_only_no_config_content", "hash_only_extras")
assert len(pins) == 984 and len(memory) == 2 and set(extras) == {".claude/settings.local.json"}
assert {Path(p).as_posix() for p in memory} == {
    "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
    "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
observer = ROOT / ".cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py"
assert sha(observer) == "e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
inventory = runpy.run_path(str(observer), run_name="metadata_only")["inventory"]


def stable():
    assert all(sha(ROOT / path) == digest for path, digest in pins.items())
    assert all(sha(Path(path)) == digest for path, digest in memory.items())
    assert all(sha(ROOT / path) == digest for path, digest in extras.items())
    assert inventory() == set(pins) | set(extras) and len(inventory()) == 985
    assert set(git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()) == set(pins)
    assert git("branch", "--show-current") == "main"
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == freeze["head"]
    assert git("status", "--porcelain") == str(freeze.get("status", freeze.get("git_status_porcelain", ""))).strip()
    assert all(sha(ROOT / path) == sha(H / "source" / path) == pins[path] == digest for path, digest in CANDIDATES.items())


stable()
if "claim_sha256" in freeze:
    assert freeze["claim_sha256"] == args.claim_sha256
if "candidate_pins" in freeze:
    assert freeze["candidate_pins"] == CANDIDATES
if "source_static_basis_pins" in freeze:
    assert all(sha(ROOT / path) == digest for path, digest in freeze["source_static_basis_pins"].items())
assert freeze["image"] == IMAGE
assert freeze["ledger_sha256"] == "0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"
assert freeze["baseline_sha256"] == "41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb"
assert all(sha(ROOT / path) == digest for path, digest in freeze["locks"].items())
assert sha(ROOT / "scripts/linux_gate.py") == RUNNER
assert sha(ROOT / "scripts/linux_ledger.json") == "0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"
assert sha(H / "source-static-independent-peer-r11-v1.json") == "ad424581a045c7911c9f7d63761e8c43d1748318a61715054af18bb05cf866c8"
assert sha(H / "source-static-packet.json") == "e124b842adf77eb80f70d66917a91fad6822c1aa2abf175066f7c80444a3fc3e"
run = args.run.resolve()
assert run.is_relative_to(ROOT / ".cache/linux-gate")
summary = read(run / "summary.json")
assert summary["head"] == freeze["head"] and summary["label"] == freeze["label"]
assert summary["verdict"] in ("GREEN", "RED") and (summary["verdict"] == "GREEN") == (host["exit"] == 0)
assert args.stderr.read_bytes() == b""
host_text = args.stdout.read_text(encoding="utf-8")
ledger = read(ROOT / "scripts/linux_ledger.json")
utility = ROOT / ".cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/audit_combined_full_01a16039.py"
assert sha(utility) == "58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
raw_failure = runpy.run_path(str(utility), run_name="raw_metadata_utilities_only")["raw_failure"]
install = "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work"
evidence = {}
findings = []
if args.kind == "focus":
    command = host["command"]
    if "command" in freeze:
        assert command == freeze["command"]
    assert command[:9] == ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--leg", "B", "--label", freeze["label"], "--"]
    extra = command[9:]
    assert "-vv" in extra and "--maxfail" not in " ".join(extra)
    assert set(extra) - {"-vv", "--tb=line", "--tb=short"} == {TEST, *GLOBALS}
    raw, report = payload(run / "pytest-B.log")
    assert all(summary[key] == value for key, value in report.items())
    assert report["python"] == "3.14.8" and report["machine"] == "x86_64"
    steps = report["steps"]
    assert set(steps) == {"snapshot", "install", "pytest-B"}
    assert steps["snapshot"]["exit"] == steps["install"]["exit"] == 0
    assert steps["snapshot"]["files"] == 985 and steps["snapshot"]["skipped"] == 0
    test_step = steps["pytest-B"]
    result = test_step["report"]
    assert test_step["exit"] == result["exit_status"]
    assert result["deselected"] == 0 and result["skips"] == {}
    vv = [(m.group(1), m.group(2)) for m in re.finditer(r"^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED|ERROR|SKIPPED)(?: \[\s*\d+%\])?\r?$", raw, re.MULTILINE)]
    ids = [node for node, status in vv]
    assert len(ids) == len(set(ids)) and ids
    assert all(node.startswith(TEST + "::") or node in GLOBALS for node in ids)
    assert all(ids.count(node) == 1 for node in GLOBALS)
    assert result["outcomes"].get("passed", 0) == sum(status == "PASSED" for node, status in vv)
    assert result["outcomes"].get("failed", 0) == sum(status == "FAILED" for node, status in vv)
    assert result["outcomes"].get("error", 0) == 0 and not any(s in {"ERROR", "SKIPPED"} for _, s in vv)
    assert [json.loads(line.split(" ", 1)[1]) for line in host_text.splitlines() if line.startswith("LINUX-GATE-RESULT ")] == [report]
    expected_command = "===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q " + " ".join(extra)
    assert [line for line in raw.splitlines() if line.startswith("===== ")] == ["===== snapshot", install, expected_command]
    assert "rootdir: /work" in raw and "configfile: pyproject.toml" in raw
    for failure in result["failures"]:
        lines = raw_failure(raw, failure)
        assert hashlib.sha256("\n".join(lines).encode("utf-8", errors="backslashreplace")).hexdigest() == failure["fingerprint"]
    passed = [node for node, status in vv if status == "PASSED"]
    focus_green = host["exit"] == 0 and not summary["findings"] and result["outcomes"] == {"passed": len(ids)} and not result["failures"]
    evidence = {"observed_outcomes": result["outcomes"], "observed_unique_cases": len(ids),
        "observed_module_counts": dict(Counter(node.split("::", 1)[0] for node in ids)),
        "successful_vv_nodeids": passed, "failed_vv_nodeids": [node for node, status in vv if status == "FAILED"],
        "global4_observed": {node: next(status for name, status in vv if name == node) for node in GLOBALS},
        "normal_report": result, "raw_log_sha256": sha(run / "pytest-B.log"),
        "normal_schema_limits": "Passed counts are call reports. Normal recorder reports setup/teardown failures as errors, but does not retain successful per-ID setup/call/teardown map or JUnit. No phase/XML proof invented. _single summary has no image or run field; image relies only on explicit driver freeze/command evidence, not independent daemon/UID/env attestation.",
        "focused_pass": focus_green}
    if not focus_green:
        findings.append("Focused normalCLI remains RED; no bounded actual acceptance.")
else:
    assert freeze["label"] == "R11-RECORDED-COHORT-CANONICAL"
    assert host["command"] == ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "gate", "--label", freeze["label"]]
    assert args.focused_peer is not None and args.focused_peer_sha256 is not None
    assert sha(args.focused_peer) == args.focused_peer_sha256 and read(args.focused_peer)["focused_pass"]
    assert summary["run"] == run.name and summary["image"]["id"] == IMAGE
    assert all(sha(ROOT / path) == digest for path, digest in summary["locks"].items())
    assert summary["ledger_sha256"] == sha(ROOT / "scripts/linux_ledger.json")
    assert summary["baseline_sha256"] == "41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb"
    prior = ROOT / ".cache/linux-gate/R11-FUNDING-KNOWLEDGE-CANONICAL/run-0001"
    prior_peer_path = F / "facts-whole-independent-completed-peer-r11-v1.json"
    assert sha(prior_peer_path) == "b69b7d9b1f5f47b1ab52f379c56d9e1042ac3bd1a4fa3c5023497068a53d5ba3"
    prior_peer = read(prior_peer_path)
    assert prior_peer["acceptance_eligible"] and prior_peer["audit_findings"] == []
    assert all(sha(prior / path) == digest for path, digest in prior_peer["raw_pins"].items())
    prior_summary = read(prior / "summary.json")
    assert summary["image"] == prior_summary["image"] and summary["locks"] == prior_summary["locks"]
    assert not any(line.startswith("LINUX-GATE-RESULT ") for line in host_text.splitlines())
    reports, raw_pins = {}, {}
    for name in ("tools", "pytest-A", "pytest-B"):
        raw, report = payload(run / (name + ".log"))
        reports[name] = report
        raw_pins[name + ".log"] = sha(run / (name + ".log"))
        assert report["python"] == "3.14.8" and report["machine"] == "x86_64"
        steps = report["steps"]
        assert steps["snapshot"]["exit"] == steps["install"]["exit"] == 0
        assert steps["snapshot"]["files"] == 985 and steps["snapshot"]["skipped"] == 0
        assert [line for line in raw.splitlines() if line.startswith("===== install:")] == [install]
        container = summary["containers"][name]
        for key in ("python", "machine", "started_utc", "max_rss_kib"):
            assert report[key] == container[key]
        assert container["durations"] == {step: value["seconds"] for step, value in steps.items()}
        if name != "tools":
            result = steps[name]["report"]
            assert result["outcomes"] == summary["counts"][name] and steps[name]["exit"] == result["exit_status"]
            actual = {(row["id"], row["kind"]): row["fingerprint"] for row in result["failures"]}
            known = {(row["id"], row["kind"]): row["fingerprint"] for row in ledger["pytest"] if row["leg"] == name[-1]}
            if actual != known or len(actual) != 8:
                findings.append("Changed known failure ID/kind/fingerprint set in " + name)
            if result["outcomes"].get("failed") != 5 or result["outcomes"].get("collect") != 3 or result["outcomes"].get("skipped") != 115:
                findings.append("Changed original 5fail/3collect/115skip in " + name)
            assert result["outcomes"].get("passed", 0) > 0
            assert result["deselected"] == 0 and result["skips"] == {r["reason"]: r["ceiling"] for r in ledger["skips"]}
            for failure in result["failures"]:
                lines = raw_failure(raw, failure)
                assert hashlib.sha256("\n".join(lines).encode("utf-8", errors="backslashreplace")).hexdigest() == failure["fingerprint"]
                assert failure["lines"] == [line[:400] for line in lines[:80]]
            expected = "===== " + name + ": /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-" + name + ".json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q"
            assert [line for line in raw.splitlines() if line.startswith("===== " + name + ":")] == [expected]
    tools = reports["tools"]["steps"]
    assert set(tools) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"}
    old_tools = payload(prior / "tools.log")[1]["steps"]
    key = lambda row: (row["file"], row["code"], row["message"])
    mypy_exact = Counter(map(key, tools["mypy"].get("errors", []))) == Counter(map(key, old_tools["mypy"]["errors"]))
    if not mypy_exact or len(tools["mypy"].get("errors", [])) != 6:
        findings.append("Original6 mypy changed")
    if any(value["exit"] != 0 for name, value in tools.items() if name != "mypy"):
        findings.append("Ordinary non-mypy tool failed")
    assert summary["counts"]["pytest-A"] == summary["counts"]["pytest-B"]
    for name in ("observed-ledger.json", "failures.json", "summary.json"):
        document = read(run / name)
        assert document["head"] == freeze["head"] and document["label"] == freeze["label"] and document["run"] == run.name
        raw_pins[name] = sha(run / name)
    observed, prior_observed = read(run / "observed-ledger.json"), read(prior / "observed-ledger.json")
    for key in ("mypy", "skips", "pytest"):
        if Counter(map(canon, observed[key])) != Counter(map(canon, prior_observed[key])):
            findings.append("Prior accepted ledger debt changed: " + key)
    if summary["verdict"] != "GREEN" or summary["findings"] or host["exit"] != 0:
        findings.append("Original normal whole verdict is RED")
    evidence = {"observed_counts": summary["counts"], "known8_debt_perleg_and6mypy_compared_to_prior": True,
        "raw_pins": raw_pins, "prior24625_perleg_is_historical_only": True,
        "normal_schema_limits": "Nonverbose whole retains failure IDs/fingerprints and aggregate outcomes, not successful individual nodeIDs, successful phase maps or JUnit. Counts are current raw observations, no forecast or old74 transfer.",
        "focused_pass": True}
stable()
result = {"status": "COMPLETED_COHORT_NORMAL_" + args.kind.upper() + "_INDEPENDENT_REVIEW",
    "gate_verdict": summary["verdict"], "gate_findings": summary["findings"], "audit_findings": findings,
    "acceptance_eligible": not findings and args.kind == "whole", "focused_pass": evidence["focused_pass"],
    "freeze_sha256": args.freeze_sha256, "host_sha256": args.host_sha256, "published_claim_sha256": args.claim_sha256,
    "actual984_SAME2_whole985_hashonly_HEAD_origin_status_before_after_exact": True,
    "new_actual_source_and_test_exact": CANDIDATES, "evidence": evidence,
    "summary_sha256": sha(run / "summary.json"), "host_stdout_sha256": sha(args.stdout), "host_stderr_sha256": sha(args.stderr),
    "image_evidence_limit": "_single has no image field; whole has normal summary image/locks/ledger. No extra daemon/process attestation is invented.",
    "old74_transfer_or_runtime_credit_before_this_completed_actual_epoch": False,
    "scope": "Pure L0 original-record recorded-facts audit only; every observation timing/CLI-major unqualified, no source truth/UTC/knowledge availability, fit, effective-n, learning/LE opening, B8 package/provider/risk/financial authority.",
    "whole_or_full_R11_acceptance": False, "reviewer_import_collection_test_runtime_actual_HF_SAME2_git_sync_edits": False,
    "helper_sha256": sha(Path(__file__))}
OUT.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": result["status"], "audit_findings": findings}))
