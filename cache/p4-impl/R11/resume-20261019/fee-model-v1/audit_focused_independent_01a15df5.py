"""Audit completed raw/source evidence only; never run/import tests or product code.

Exit zero means the evidence audit completed, even when its retained gate verdict
is RED. The JSON acceptance_eligible field is the explicit acceptance outcome.
"""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
EXPECTED_COMPAT = "b20695e0733bd577d85d53a5bdd33fc19624ce9945786b7a958eb6dfe4df5c4b"
EXPECTED_BASELINE = "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
INITIAL_FREEZE = "11f6c03ce70d73cd1e98134d5f755632463367a298673ca884227b70ac736f55"
INITIAL_REVIEW = "cecd593dcbc8902c9a87fffa4d06091d8e43f0d196f732c259a085ed29ac70da"
SECOND_REVIEW = "347291c9a0a8499f27c964468fe56b1f1a00cbb70c9ebec10391d00378eb2c7d"
ADMIN = "src/trader/admin/ctl/virtual_account.py"
REVIEWED_ADMIN = "df25a0d0d6625d0fd29a98534a75c37242e52adb1571ca11c8a4c7742111bd35"
CONFIG = "src/trader/risk/paper_config.py"
NATIVE_TEST = "tests/unit/ctl/test_paper_fee_wiring.py"
NEW_TESTS = {"tests/unit/risk/test_paper_fee_model.py": 25,
             "tests/unit/ctl/test_paper_fee_wiring.py": 20}
SELECTORS = ["tests/unit/" + name for name in (
    "risk/test_paper_fee_model.py", "ctl/test_paper_fee_wiring.py",
    "risk/test_owned_account_source.py", "ctl/test_stage_a_wiring.py",
    "risk/test_memory_store.py", "risk/test_r11_context_v2.py",
    "risk/test_paper_config_source.py", "ctl/test_paper_config_wiring.py",
    "risk/test_engine_app.py")]
REPAIR_SELECTORS = ["tests/unit/" + name for name in (
    "ctl/test_paper_fee_wiring.py", "ctl/test_stage_a_wiring.py",
    "ctl/test_paper_config_wiring.py")]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip()


def count_cases(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cases, definitions = 0, []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test_"):
            continue
        count = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
                if len(dec.args) < 2 or not isinstance(dec.args[1], (ast.List, ast.Tuple)):
                    raise ValueError("new-case coverage requires explicit literal parameter lists")
                count *= len(dec.args[1].elts)
        definitions.append({"test": node.name, "cases": count})
        cases += count
    imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    if any((isinstance(node, ast.ImportFrom) and (node.module or "").startswith("importlib")) or
           (isinstance(node, ast.Import) and any(row.name.startswith("importlib") for row in node.names))
           for node in imports):
        raise ValueError("new tests must use actual packages, not module loaders")
    return {"cases": cases, "definitions": definitions}


def raw_failure_lines(text, failure):
    # Pytest uses only one underscore for names longer than its terminal width.
    heading = re.compile(r"^_+ (.*?) _+$")
    lines = text.splitlines()
    wanted = ("ERROR collecting " + failure["id"] if failure["kind"] == "collect"
              else failure["id"].split("::")[-1])
    starts = [i for i, line in enumerate(lines) if (m := heading.fullmatch(line)) and m[1] == wanted]
    if len(starts) != 1:
        raise ValueError(f"unique raw failure section required: {wanted}")
    start = starts[0] + 1
    end = next((i for i in range(start, len(lines)) if heading.fullmatch(lines[i]) or lines[i].startswith("===")), len(lines))
    errors = [line for line in lines[start:end] if line.startswith("E ")]
    if not errors:
        raise ValueError(f"full raw E lines absent: {wanted}")
    normalisers = ((re.compile(r"0x[0-9a-fA-F]+"), "0x?"),
        (re.compile(r"(?:/scratch|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{}]*"), "<tmp>"),
        (re.compile(r"\.py:\d+"), ".py:N"), (re.compile(r"\bline \d+"), "line N"),
        (re.compile(r"\bpid[=: ]+\d+"), "pid=N"))
    result = []
    for line in errors:
        for pattern, replacement in normalisers:
            line = pattern.sub(replacement, line)
        result.append(line.rstrip())
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--scope", choices=("initial", "ctl-repair", "retained-repair"), default="initial")
    parser.add_argument("--expected-native-cases", type=int, default=20)
    parser.add_argument("--expected-collected-cases", type=int)
    parser.add_argument("--reviewed-config-sha256")
    parser.add_argument("--reviewed-admin-sha256")
    parser.add_argument("--freeze", default="focused-before.json")
    parser.add_argument("--freeze-sha256", default="11f6c03ce70d73cd1e98134d5f755632463367a298673ca884227b70ac736f55")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    selectors = REPAIR_SELECTORS if args.scope != "initial" else SELECTORS
    if args.scope == "retained-repair" and not (
        args.expected_native_cases == 28 and args.expected_collected_cases == 173
        and args.reviewed_config_sha256 and args.reviewed_admin_sha256
    ):
        raise ValueError("retained repair requires independently reviewed source hashes and exact28 native/173 ctl case expectations")
    if not re.fullmatch(r"run-\d{4}", args.run):
        raise ValueError("explicit completed run-NNNN required; no polling/latest selection")
    output = (HERE / args.out).resolve()
    if not output.is_relative_to(HERE) or output.exists():
        raise ValueError("write a new cache receipt; never replace retained evidence")
    errors = []

    def need(condition, label, detail=None):
        if not condition:
            errors.append({"check": label, "detail": detail})

    freeze_bytes = (HERE / args.freeze).read_bytes()
    freeze = json.loads(freeze_bytes)
    need(sha(freeze_bytes) == args.freeze_sha256, "source-freeze hash")
    pins = freeze["pins"]
    need(len(pins) == 965, "965 source paths", len(pins))
    tracked = set(filter(None, git("-c", "core.fsmonitor=false", "ls-files", "-z").split("\0")))
    tracked.update(NEW_TESTS)
    need(tracked == set(pins), "exact tracked+two-new-test path set", sorted(tracked ^ set(pins)))
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(before == pins, "all965 source bytes exact BEFORE audit", [n for n in pins if before[n] != pins[n]])
    need(git("rev-parse", "HEAD") == freeze["head"], "current HEAD equals launch freeze")
    need(freeze["head"] == freeze["origin"], "published claim head/origin")
    case_counts = {name: count_cases(ROOT / name) for name in NEW_TESTS}
    expected_cases = {**NEW_TESTS, NATIVE_TEST: args.expected_native_cases}
    need({n: row["cases"] for n, row in case_counts.items()} == expected_cases, "actual new AST cases match explicit expectation")

    run = ROOT / ".cache/linux-gate/R11-MODEL-FEES" / args.run
    summary_bytes = (run / "summary.json").read_bytes()
    raw = (run / "pytest-B.log").read_bytes()
    summary = json.loads(summary_bytes)
    text = raw.decode("utf-8")
    markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    need(len(markers) == 1, "one complete raw result marker", len(markers))
    if len(markers) != 1:
        raise ValueError("cannot audit unfinished or ambiguous raw result")
    result = json.loads(markers[0])
    need(summary["label"] == "R11-MODEL-FEES" and summary["head"] == freeze["head"], "run label/head")
    need(result["steps"] == summary["steps"], "raw exact summary steps")
    need(result["python"] == summary["python"] == "3.14.8", "Linux Python3.14.8")
    need(result["machine"] == summary["machine"] == "x86_64", "Linux x86_64")
    need(set(result["steps"]) == {"snapshot", "install", "pytest-B"}, "ordinary focused runner steps")
    for name in ("snapshot", "install"):
        need(result["steps"][name]["exit"] == 0, "setup success:" + name)
    snapshot = result["steps"]["snapshot"]
    need(snapshot["skipped"] == 0 and snapshot["files"] >= len(pins), "snapshot complete source minimum")
    step = result["steps"]["pytest-B"]
    report = step["report"]
    need(step["exit"] == report["exit_status"], "pytest process/report exit agreement")
    need(report["deselected"] == 0, "zero deselections", report["deselected"])
    need(not report["skips"] and report["outcomes"].get("skipped", 0) == 0, "zero focused skips", report["skips"])
    if args.expected_collected_cases is not None:
        need(sum(report["outcomes"].values()) == args.expected_collected_cases and report["outcomes"].get("collect", 0) == 0,
             "all independently expected selected ctl cases collected", report["outcomes"])
    commands = [line for line in text.splitlines() if line.startswith("===== pytest-B:")]
    need(len(commands) == 1, "one exact pytest command")
    command = commands[0] if len(commands) == 1 else ""
    need(command.endswith(" ".join(selectors)), "exact scoped full-module selectors", command)
    need("/opt/venv/bin/python -m pytest -p scripts.linux_gate " in command, "actual-package pytest command")
    pytest_arguments = command.partition(" -m pytest ")[2]
    need(bool(pytest_arguments) and not re.search(
        r"(?:^| )(-k|-m|--deselect|--ignore|--ignore-glob)(?:[ =]|$)", pytest_arguments
    ), "no pytest selection/ignore shortcuts")
    need(" -c " not in command, "no module preload command")
    need("pip install --isolated --no-index --no-deps --no-build-isolation" in text and " -e /work" in text, "ordinary editable actual /work install")
    failures = []
    for failure in report["failures"]:
        full = raw_failure_lines(text, failure)
        fp = sha("\n".join(full).encode("utf-8", errors="backslashreplace"))
        need(fp == failure["fingerprint"], "full raw failure fingerprint:" + failure["id"], fp)
        need([line[:400] for line in full[:80]] == failure["lines"], "raw/report failure-prefix agreement:" + failure["id"])
        failures.append({**failure, "independent_full_E_lines": full, "independent_sha256": fp})
    native_collection_failed = any(f["kind"] == "collect" and f["id"] in NEW_TESTS for f in failures)
    complete = not failures and report["exit_status"] == 0 and not report["skips"] and report["deselected"] == 0

    # Independently hash retained pre-change files and root's completed comparison
    # receipt. Do not replay fixtures or regenerate either side of the baseline.
    compatibility_path = HERE / "original-compat-after-fee-comparison-01a15df5.json"
    compatibility_bytes = compatibility_path.read_bytes()
    compatibility = json.loads(compatibility_bytes)
    need(sha(compatibility_bytes) == EXPECTED_COMPAT, "original68 root execution receipt hash")
    baseline_dir = HERE / "original-compat-b9cfb943"
    manifest_bytes = (baseline_dir / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    need(sha(manifest_bytes) == EXPECTED_BASELINE, "immutable original manifest hash")
    need(len(manifest["files"]) == 68 and len(manifest["contexts"]) == 8, "original68/eightcontext shape")
    need(set(manifest["files"]) == set(compatibility["comparisons"]), "complete original68 comparison set")
    compatibility_rows = {}
    for name, original in manifest["files"].items():
        data = (baseline_dir / name).read_bytes()
        observed = compatibility["comparisons"][name]
        good = (sha(data) == original["sha256"] == observed["expected_original_sha256"] == observed["observed_after_fee_sha256"]
                and len(data) == original["bytes"] == observed["expected_original_bytes"] == observed["observed_after_fee_bytes"]
                and observed["byte_equal"] is True)
        need(good, "original file/observed receipt hash-and-size:" + name)
        compatibility_rows[name] = {"sha256": sha(data), "bytes": len(data), "retained_and_reported_hashes_exact": good}
    need(not compatibility["mismatches"] and compatibility["all_68_original_bytefiles_exact"] is True, "root comparison reports no mismatch")
    need(compatibility["actual_source_freeze_sha256"] == INITIAL_FREEZE, "original actual comparison execution source freeze")
    comparison_pins = compatibility["all_actual_source_pin_bytes_before_after_exact"]
    compatibility_source_changes = [n for n in comparison_pins if pins.get(n) != comparison_pins[n]]
    need(set(comparison_pins) == set(pins), "original comparison exact source path set")
    prior_review = None
    prior_second = None
    if args.scope != "initial":
        if args.scope == "ctl-repair":
            need(compatibility_source_changes == [ADMIN], "sole repair source delta is admin literal relocation", compatibility_source_changes)
            need(pins[ADMIN] == REVIEWED_ADMIN, "repaired admin exact reviewed app-v7 bytes")
            need(sha((HERE / "app-candidates-v7/trader/admin/ctl/virtual_account.py").read_bytes()) == REVIEWED_ADMIN,
                 "retained reviewed admin candidate hash")
        else:
            need(set(compatibility_source_changes) == {ADMIN, CONFIG, NATIVE_TEST},
                 "retained repair source deltas only reviewed app/admin and native regression test", compatibility_source_changes)
            need(pins[CONFIG] == args.reviewed_config_sha256 and pins[ADMIN] == args.reviewed_admin_sha256,
                 "actual retained repair sources exact explicitly reviewed candidates")
        initial_freeze_bytes = (HERE / "focused-before.json").read_bytes()
        initial_freeze = json.loads(initial_freeze_bytes)
        need(sha(initial_freeze_bytes) == INITIAL_FREEZE and initial_freeze["pins"] == comparison_pins,
             "prior comparison exact initial source freeze")
        prior_bytes = (HERE / "independent-focused-review-01a15df5-run0001-corrected.json").read_bytes()
        prior_review = json.loads(prior_bytes)
        need(sha(prior_bytes) == INITIAL_REVIEW, "retained RED initial independent receipt hash")
        need(prior_review["gate_verdict"] == "RED" and prior_review["outcomes"] == {"collect": 3, "passed": 257}
             and prior_review["evidence_consistent"] is True and not prior_review["audit_errors"]
             and prior_review["all_source_paths_and_bytes_exact_before_after"] is True
             and prior_review["deselected"] == 0 and not prior_review["skips"], "retained257 risk cases honest prior RED shape")
        need(prior_review["selectors"] == SELECTORS and prior_review["source_freeze_sha256"] == INITIAL_FREEZE,
             "prior exact nine-module scope and source freeze")
        need({(f["kind"], f["id"]) for f in prior_review["failures"]} == {("collect", n) for n in REPAIR_SELECTORS},
             "repair scope exactly prior uncollected ctl modules")
        prior_run = ROOT / ".cache/linux-gate/R11-MODEL-FEES/run-0001"
        need(all(sha((prior_run / name).read_bytes()) == value for name, value in prior_review["raw_sha256"].items()),
             "retained original RED raw evidence unchanged")
        if args.scope == "retained-repair":
            second_bytes = (HERE / "independent-focused-review-01a15df5-run0002.json").read_bytes()
            prior_second = json.loads(second_bytes)
            need(sha(second_bytes) == SECOND_REVIEW and prior_second["gate_verdict"] == "RED"
                 and prior_second["outcomes"] == {"failed": 19, "passed": 146}
                 and prior_second["evidence_consistent"] is True and prior_second["acceptance_eligible"] is False,
                 "retained original19 genuine source-setup failures remain honest RED")
            second_run = ROOT / ".cache/linux-gate/R11-MODEL-FEES/run-0002"
            need(all(sha((second_run / name).read_bytes()) == value for name, value in prior_second["raw_sha256"].items()),
                 "retained second RED raw evidence unchanged")
    else:
        need(not compatibility_source_changes, "comparison execution source equals this launch freeze", compatibility_source_changes)

    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(after == before == pins, "all965 source bytes exact AFTER audit", [n for n in pins if after[n] != pins[n]])
    receipt = {
        "schema": "same-r11-independent-model-fee-focused-audit-v1", "reviewer": "/root/r11_next_review",
        "scope": "Read/hash/JSON/AST and git metadata only; no product import, test/fixture execution, rerun, baseline generation or tracked edit.",
        "run": str(run), "source_freeze_sha256": sha(freeze_bytes), "source_files": len(pins), "head": freeze["head"],
        "all_source_paths_and_bytes_exact_before_after": before == after == pins and tracked == set(pins),
        "raw_sha256": {"summary.json": sha(summary_bytes), "pytest-B.log": sha(raw)},
        "gate_verdict": summary["verdict"], "gate_findings": summary["findings"],
        "runtime": {"python": result["python"], "machine": result["machine"]},
        "snapshot_files": snapshot["files"], "extra_ignored_snapshot_raw_bytes_not_claimed": True,
        "audit_scope": args.scope, "command": command, "selectors": selectors, "outcomes": report["outcomes"], "exit_status": report["exit_status"],
        "deselected": report["deselected"], "skips": report["skips"], "failures": failures,
        "new_cases_actual_source_AST": case_counts, "independently_expected_new_cases": expected_cases,
        "all_selected_modules_completed": complete, "new_native_module_collection_failed": native_collection_failed,
        "prior257_reuse": None if prior_review is None else {
            "independent_receipt_sha256": INITIAL_REVIEW, "retained_outcomes": prior_review["outcomes"],
            "unchanged_risk_module_selectors": [n for n in SELECTORS if n not in REPAIR_SELECTORS],
            "source_deltas": {n: {"prior": comparison_pins[n], "repair": pins[n]} for n in compatibility_source_changes},
            "limitation": "257 successful risk cases are retained from the honest prior RED run, not rerun against subsequent app-private lifecycle/admin repair. Pure domain and risk helper bytes are unchanged. This restricted repair is not a single nine-module run or full gate. No failed financial setup implies a passed financial oracle."},
        "prior_second_RED": None if prior_second is None else {
            "independent_receipt_sha256": SECOND_REVIEW, "outcomes": prior_second["outcomes"],
            "acceptance_eligible": False, "raw_evidence_hashes_still_exact": True},
        "original68": {"root_execution_receipt_sha256": sha(compatibility_bytes), "manifest_sha256": sha(manifest_bytes),
            "context_count": 8, "file_count": 68, "retained_files_and_reported_observed_hashes": compatibility_rows,
            "execution_source_deltas_since_comparison": compatibility_source_changes,
            "limitation": "Root computed post-feature outputs in memory and retained their hashes/equality receipt. Reviewer rehashed the immutable original68 plus that execution receipt without independently rerunning pure math or claiming retained post-output bytes."},
        "audit_errors": errors, "evidence_consistent": not errors,
        "acceptance_eligible": summary["verdict"] == "GREEN" and complete and not errors,
        "conclusion": "GREEN focused evidence consistent" if summary["verdict"] == "GREEN" and complete and not errors else
            "RED/incomplete focused evidence retained honestly; native source acceptance and full gate remain unproved",
        "remaining": "Full 69/18P/final admission, complete RiskGate/Portfolio/lifecycle/durability/current fee tiers and whole R11 remain incomplete."
    }
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(output), "sha256": sha(output.read_bytes()), "verdict": summary["verdict"],
        "outcomes": report["outcomes"], "all965_unchanged": receipt["all_source_paths_and_bytes_exact_before_after"],
        "audit_errors": errors, "acceptance_eligible": receipt["acceptance_eligible"]}))


if __name__ == "__main__":
    main()
