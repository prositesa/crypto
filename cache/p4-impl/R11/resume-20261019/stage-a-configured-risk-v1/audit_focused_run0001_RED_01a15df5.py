"""Audit completed StageA focused evidence without importing product or tests.

Separate completed-RED audit. The prepared376 assumption script remains
unexecuted and unchanged. This audit cannot declare the focused gate GREEN.
"""

import ast
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FEE = BASE / "fee-model-v1"
RUN = ROOT / ".cache/linux-gate/R11-STAGE-A-CONFIG/run-0001"
FREEZE_SHA = "16497f8fd98ad6efdf7b99636df43eaf5e7d874ecb6569ccfe3524d93caf4bb0"
SELECTORS = (
    "tests/unit/ctl/test_stage_a_wiring.py",
    "tests/unit/ctl/test_native_risk_config_source.py",
    "tests/unit/ctl/test_paper_fee_wiring.py",
    "tests/architecture",
)
LITERAL_CASES = dict(zip(SELECTORS[:3], (47, 35, 28), strict=True))
ARCHITECTURE_CASES_DECLARED_BY_ROOT = 504
ARCHITECTURE_MODULES = {
    "tests/architecture/test_import_contracts.py",
    "tests/architecture/test_import_contracts_mv.py",
    "tests/architecture/test_import_contracts_sb.py",
    "tests/architecture/test_process_boundaries.py",
    "tests/architecture/test_risk_static.py",
    "tests/architecture/test_tripwires.py",
    "tests/architecture/test_venue_static.py",
}
STAGE_A_REVIEWED = {
    "src/trader/admin/ctl/market_source.py": "b18469e87e836306a1a36aec369a7127a0b411eed597338294fe9e2b7b84516c",
    "tests/unit/ctl/test_stage_a_wiring.py": "186923fa5e51844b60210b7d4f8ffbe9e3554013aab504101b0aa95d76c3139b",
}
RETAINED_REVIEWED = {
    "src/trader/risk/paper_config.py": "216e886dc2d2f8dcfa1c9324e9f296869b7f70a43a9ce3feb5c7a517d22720a9",
    "src/trader/admin/ctl/virtual_account.py": "0537228eebd88143ab0e1ead58fa3ee7c955b4245b2cb383dfbabd6a4ceaf3c3",
    "tests/unit/ctl/test_native_risk_config_source.py": "d116f0adbee50582c49560266491e4b4773d0a33fced05729e2840452b5ddb65",
    "tests/unit/risk/test_r10_replay_context.py": "0d1cff5aa08c8bdecc49cfcb52bf2a685a6c632953fdd7ab5d19746dedfc63e0",
}
SOURCE_REVIEW = HERE / "independent-source-review-01a15df5-v2.json"
SOURCE_REVIEW_SHA = "371abb4ffeaf7ddf5be30a31fdee2aa7683f6c2e6536cdb2ecb131c3cd6b27ce"
PREVIOUS_REVIEW = FEE / "independent-fullgate-review-01a15df5-run0006.json"
PREVIOUS_REVIEW_SHA = "8f9497d024c95e4a4bc9270415e8e27468b157e58d3bab0dbc6d32185ede64e6"
PREVIOUS_ROOT_REVIEW = BASE / "risk-config-source-v1/full-gate-root-audit-run0006.json"
PREVIOUS_ROOT_REVIEW_SHA = "097495cf70ff6b22c5a481f4a49ff080119abd7f6bc39b90d179afe66b6c1143"
PREVIOUS_FREEZE = BASE / "risk-config-source-v1/fullgate-before.json"
PREVIOUS_FREEZE_SHA = "bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859"


PREPARED_376_SHA = '7f7280480ff3a712c72bdc8b97eef12249e078092978f52af36d9e054d742f67'
KNOWN_ID = "tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries"
KNOWN_FP = "035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47"

def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*arguments):
    return subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", *arguments], cwd=ROOT
    ).decode().strip()


def count_cases(path):
    """Literal finite module expansion only; never evaluate decorators."""
    result = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        count = 1
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "parametrize"
            ):
                if len(decorator.args) < 2 or not isinstance(
                    decorator.args[1], (ast.List, ast.Tuple)
                ) or any(isinstance(row, ast.Starred) for row in decorator.args[1].elts):
                    raise ValueError("independent count requires literal finite parameter rows")
                count *= len(decorator.args[1].elts)
        result.append({"test": node.name, "cases": count})
    return {"cases": sum(row["cases"] for row in result), "definitions": result}


def raw_failure_lines(text, failure):
    heading = re.compile(r"^_+ (.*?) _+$")
    wanted = (
        "ERROR collecting " + failure["id"]
        if failure["kind"] == "collect"
        else failure["id"].split("::")[-1]
    )
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if (m := heading.fullmatch(line)) and m[1] == wanted]
    if len(starts) != 1:
        raise ValueError("unique full raw failure section required: " + wanted)
    start = starts[0] + 1
    end = next(
        (i for i in range(start, len(lines)) if heading.fullmatch(lines[i]) or lines[i].startswith("===")),
        len(lines),
    )
    errors = [line for line in lines[start:end] if line.startswith("E ")]
    if not errors:
        raise ValueError("full raw E lines absent: " + wanted)
    normalizers = (
        (re.compile(r"0x[0-9a-fA-F]+"), "0x?"),
        (re.compile(r"(?:/scratch|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{}]*"), "<tmp>"),
        (re.compile(r"\.py:\d+"), ".py:N"),
        (re.compile(r"\bline \d+"), "line N"),
        (re.compile(r"\bpid[=: ]+\d+"), "pid=N"),
    )
    result = []
    for line in errors:
        for pattern, replacement in normalizers:
            line = pattern.sub(replacement, line)
        result.append(line.rstrip())
    return result


def main():
    target = HERE / "independent-focused-review-01a15df5-run0001-RED.json"
    if target.exists():
        raise ValueError("receipt already exists; preserve evidence without overwriting")
    freeze_bytes = (HERE / "focused-before.json").read_bytes()
    if sha(freeze_bytes) != FREEZE_SHA:
        raise ValueError("root's exact966 launch freeze is required")
    freeze = json.loads(freeze_bytes)
    pins = freeze["pins"]
    errors = []

    def need(condition, label, detail=None):
        if not condition:
            errors.append({"check": label, "detail": detail})

    need(len(pins) == 966, "exact966 source pins", len(pins))
    tracked = set(filter(None, git("ls-files", "-z").split("\0")))
    need(tracked == set(pins), "exact tracked pathset", sorted(tracked ^ set(pins)))
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(before == pins, "all966 source bytes BEFORE audit", [n for n in pins if before[n] != pins[n]])
    need(git("rev-parse", "HEAD") == freeze["head"] == freeze["origin"] == git("rev-parse", "origin/main"), "published launch HEAD/origin exact")
    need(git("status", "--porcelain") == freeze["status"], "working-tree status exact launch freeze")
    need(all(pins[name] == value for name, value in STAGE_A_REVIEWED.items()), "actual StageA2 exact independently reviewed v2")
    need(all(pins[name] == value for name, value in RETAINED_REVIEWED.items()), "retained reviewed getter and replay source exact")
    need(sha(SOURCE_REVIEW.read_bytes()) == SOURCE_REVIEW_SHA, "independent StageA v2 source/test review retained")
    need(all(sha((HERE / "candidates-v2" / name).read_bytes()) == value for name, value in STAGE_A_REVIEWED.items()), "frozen StageA v2 cache candidates retained")
    counts = {name: count_cases(ROOT / name) for name in LITERAL_CASES}
    need({name: row["cases"] for name, row in counts.items()} == LITERAL_CASES, "independent literal module case totals", counts)
    architecture_modules = {p.relative_to(ROOT).as_posix() for p in (ROOT / "tests/architecture").glob("test_*.py")}
    need(architecture_modules == ARCHITECTURE_MODULES, "exact seven whole-directory architecture modules", sorted(architecture_modules))

    # Read completed raw evidence only. Root signals completion before this main runs.
    summary_bytes = (RUN / "summary.json").read_bytes()
    log_bytes = (RUN / "pytest-B.log").read_bytes()
    summary, text = json.loads(summary_bytes), log_bytes.decode("utf-8")
    markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    if len(markers) != 1:
        raise ValueError("run must be complete with exactly one raw result marker")
    raw = json.loads(markers[0])
    need(summary["label"] == "R11-STAGE-A-CONFIG" and summary["head"] == freeze["head"], "run label and launch head")
    need(raw["steps"] == summary["steps"], "raw exact summary step objects")
    need(raw["python"] == summary["python"] == "3.14.8", "actual Linux Python3.14.8")
    need(raw["machine"] == summary["machine"] == "x86_64", "actual Linux x86_64")
    need(set(raw["steps"]) == {"snapshot", "install", "pytest-B"}, "ordinary focused runner step set")
    for name in ("snapshot", "install"):
        need(raw["steps"][name]["exit"] == 0, name + " setup succeeded")
    snapshot = raw["steps"]["snapshot"]
    need(snapshot["files"] >= len(pins) and snapshot["skipped"] == 0, "complete snapshot minimum; ignored extras not claimed")
    step = raw["steps"]["pytest-B"]
    report = step["report"]
    need(step["exit"] == report["exit_status"], "pytest exit/report agreement")
    commands = [line.removeprefix("===== pytest-B: ") for line in text.splitlines() if line.startswith("===== pytest-B: ")]
    need(len(commands) == 1, "one actual pytest command")
    if len(commands) != 1:
        raise ValueError("one ordinary complete pytest command required")
    command = commands[0]
    tokens = shlex.split(command)
    expected_prefix = [
        "/opt/venv/bin/python", "-m", "pytest", "-p", "scripts.linux_gate",
        "--linux-gate-report", "/scratch/report-pytest-B.json",
        "--basetemp=/scratch/basetemp", "--continue-on-collection-errors",
        "-o", "verbosity_assertions=2", "-q",
    ]
    need(tokens[:len(expected_prefix)] == expected_prefix, "ordinary pytest prefix without flags or loader changes", tokens)
    selected = tokens[len(expected_prefix):]
    need(selected == list(SELECTORS), "exact three whole modules plus unfiltered architecture directory in declared order", selected)
    need("pip install --isolated --no-index --no-deps --no-build-isolation" in text and " -e /work" in text, "ordinary actual /work editable install")
    failures = []
    for failure in report["failures"]:
        full = raw_failure_lines(text, failure)
        fingerprint = sha("\n".join(full).encode("utf-8", errors="backslashreplace"))
        need(fingerprint == failure["fingerprint"], "independent raw failure fingerprint:" + failure["id"], fingerprint)
        need([line[:400] for line in full[:80]] == failure["lines"], "raw/report failure prefix:" + failure["id"])
        failures.append({**failure, "independent_full_E_lines": full, "independent_fingerprint": fingerprint})

    ledger_bytes = (ROOT / "scripts/linux_ledger.json").read_bytes()
    ledger = json.loads(ledger_bytes)
    known_ledger_rows = [row for row in ledger["pytest"] if row["id"] == KNOWN_ID and row["kind"] == "failed" and row["leg"] == "B"]
    need(len(known_ledger_rows) == 1 and known_ledger_rows[0]["fingerprint"] == KNOWN_FP, "exact existing ledger B node/kind/fingerprint")
    observed = {(row["id"], row["kind"], row["fingerprint"]) for row in failures}
    expected_known = {(KNOWN_ID, "failed", KNOWN_FP)}
    novel_failures = [row for row in failures if (row["id"], row["kind"], row["fingerprint"]) not in expected_known]
    need(observed == expected_known and len(failures) == 1, "sole failure exact existing ledger B; no novel failures", sorted(observed))
    need(summary["verdict"] == "RED" and summary["findings"] == ["step pytest-B failed with exit 1", "failed: " + KNOWN_ID], "actual focused RED findings preserved exactly")
    need(sha((HERE / "audit_focused_run0001_01a15df5.py").read_bytes()) == PREPARED_376_SHA, "unexecuted initial376 script preserved")

    prior_bytes = PREVIOUS_REVIEW.read_bytes()
    prior_root_bytes = PREVIOUS_ROOT_REVIEW.read_bytes()
    prior_freeze_bytes = PREVIOUS_FREEZE.read_bytes()
    need(sha(prior_bytes) == PREVIOUS_REVIEW_SHA, "retained independent fullrun6 receipt exact hash")
    need(sha(prior_root_bytes) == PREVIOUS_ROOT_REVIEW_SHA, "retained root fullrun6 receipt exact hash")
    need(sha(prior_freeze_bytes) == PREVIOUS_FREEZE_SHA, "retained prior fullrun6 source freeze exact")
    prior = json.loads(prior_bytes)
    prior_pins = json.loads(prior_freeze_bytes)["pins"]
    need(prior["gate_verdict"] == "GREEN" and not prior["gate_findings"], "prior accepted fullgate GREEN preserved")
    previous_run = ROOT / ".cache/linux-gate/R11-MODEL-FEES/run-0006"
    prior_raw_ok = all(sha((previous_run / name).read_bytes()) == value for name, value in prior["raw_sha256"].items())
    need(prior_raw_ok, "all prior fullrun6 raw evidence retained exactly")
    prior_ledger = json.loads((previous_run / "observed-ledger.json").read_bytes())
    prior_rows = [row for row in prior_ledger["pytest"] if row["id"] == KNOWN_ID and row["kind"] == "failed" and row["leg"] == "B"]
    need(prior_rows == known_ledger_rows, "unchanged exact pre-existing ledger row in accepted fullrun6")
    need(set(prior_pins) == set(pins), "same966 prior-to-current source pathset")
    changed_since_full = sorted(name for name in pins if prior_pins.get(name) != pins[name])
    need(set(changed_since_full) == {*STAGE_A_REVIEWED, "docs/HANDOFF.md"}, "prior-to-current only claimed StageA2 and expected HANDOFF epoch", changed_since_full)
    need(all(prior_pins[name] == pins[name] for name in architecture_modules), "all seven architecture source modules unchanged from accepted fullrun6")
    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(after == before == pins, "all966 source bytes AFTER audit", [n for n in pins if after[n] != pins[n]])
    need(git("rev-parse", "HEAD") == freeze["head"] == git("rev-parse", "origin/main"), "published HEAD/origin still launch claim after audit")
    need(git("status", "--porcelain") == freeze["status"], "working-tree status unchanged after audit")
    expected_total = sum(LITERAL_CASES.values()) + ARCHITECTURE_CASES_DECLARED_BY_ROOT
    complete = (
        report["outcomes"] == {"passed": expected_total - 1, "failed": 1}
        and report["exit_status"] == step["exit"] == 1 and report["deselected"] == 0
        and not report["skips"] and len(report["failures"]) == 1
        and observed == expected_known and not novel_failures
    )
    need(complete, "honest completed RED613pass/1known failure/zero skips or deselect", report["outcomes"])
    receipt = {
        "schema": "same-r11-independent-stage-a-configured-risk-focused-red-audit-v2",
        "reviewer": "/root/fee_source_review",
        "scope": "stdlib read/hash/JSON/AST and read-only git only; no product/test imports, fixture execution, rerun or tracked edits",
        "run": str(RUN), "head": freeze["head"],
        "source_freeze_sha256": FREEZE_SHA, "source_files": len(pins),
        "all966_source_paths_and_bytes_exact_before_after": before == after == pins and tracked == set(pins),
        "actual_stage_a_two_source_hashes": STAGE_A_REVIEWED,
        "retained_reviewed_source_hashes": RETAINED_REVIEWED,
        "stage_a_source_test_review_sha256": SOURCE_REVIEW_SHA,
        "raw_sha256": {"summary.json": sha(summary_bytes), "pytest-B.log": sha(log_bytes)},
        "runtime": {"python": raw["python"], "machine": raw["machine"]},
        "snapshot_files": snapshot["files"], "extra_ignored_snapshot_bytes_not_claimed": True,
        "command": command, "selectors": selected,
        "actual_three_test_module_literal_AST_counts": counts,
        "architecture": {
            "whole_directory": SELECTORS[3], "modules": sorted(architecture_modules),
            "source_all_unchanged_from_accepted_fullrun6": all(prior_pins[name] == pins[name] for name in architecture_modules),
            "root_declared_expected_expanded_cases": ARCHITECTURE_CASES_DECLARED_BY_ROOT,
            "independent_literal_AST_expansion_claimed": False,
            "boundary": "Architecture parametrization uses imported/generated tables.504 is the corrected root-declared expansion and the aggregate614 minus literal110 control cases. This audit checks all seven unchanged modules are selected by an unfiltered directory command; it does not independently evaluate imported architecture tables or claim a per-passed-node list.",
        },
        "expected_total_cases": expected_total,
        "successful_node_boundary": "Gate persists aggregate outcomes, not per-passed-node list; exact unfiltered selectors, source freezes and literal110 control counts are checked separately.",
        "outcomes": report["outcomes"], "exit_status": report["exit_status"],
        "deselected": report["deselected"], "skips": report["skips"], "failures": failures,
        "gate_verdict": summary["verdict"], "gate_findings": summary["findings"],
        "evidence_consistent": not errors, "audit_errors": errors,
        "focused_acceptance_eligible": False,
        "focused_RED_evidence_closed": not errors and complete,
        "known_ledger_B_matches": known_ledger_rows,
        "novel_raw_failures": novel_failures,
        "initial_unexecuted376_script_sha256": PREPARED_376_SHA,
        "count_correction": "Initial declared376=110+266 was wrong for the entire architecture directory. Actual614=110+504;613 passed and one exact existing Linux ledger B failure. Prepared376 auditor was never executed and is preserved.",
        "prior_fullrun6_root_receipt_sha256": sha(prior_root_bytes),
        "prior_fullrun6_independent_receipt_sha256": sha(prior_bytes),
        "prior_fullrun6_raw_retained_exact": prior_raw_ok,
        "prior_fullrun6_to_current_changed_paths": changed_since_full,
        "new_stage_a_whole_gate_acceptance": "INCOMPLETE: this receipt is focused only. Earlier fullrun6 GREEN remains historical acceptance of the pre-StageA source epoch; it cannot validate the two later StageA changes.",
        "admission_boundary": "Configured risk source consumer only; no complete policy, P01-P18/69 temporal admission, ENTRY or exchange-observed-fee authority claim.",
    }
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "focused_RED_evidence_closed": receipt["focused_RED_evidence_closed"], "focused_acceptance_eligible": False, "audit_errors": errors, "outcomes": report["outcomes"]}))


if __name__ == "__main__":
    main()
