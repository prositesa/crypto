"""Read completed focused raw/source evidence; never import or execute product/tests.

Prepared while run-0005 is running. Execute only after root signals completion.
Audit completion is distinct from focused success and from full-gate acceptance.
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
FEE = HERE.parent / "fee-model-v1"
RUN = ROOT / ".cache/linux-gate/R11-MODEL-FEES/run-0005"
FREEZE_SHA = "5d7d2ebb909bf04fb2def7043b8ee10a9253979712210bc95bc549d2716940c1"
SELECTORS = (
    "tests/unit/risk/test_r10_replay_context.py",
    "tests/unit/ctl/test_native_risk_config_source.py",
    "tests/unit/ctl/test_paper_fee_wiring.py",
    "tests/unit/ctl/test_stage_a_wiring.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
)
EXPECTED_CASES = dict(zip(SELECTORS, (42, 35, 28, 26, 119), strict=True))
REVIEWED = {
    "src/trader/risk/paper_config.py": "216e886dc2d2f8dcfa1c9324e9f296869b7f70a43a9ce3feb5c7a517d22720a9",
    "src/trader/admin/ctl/virtual_account.py": "0537228eebd88143ab0e1ead58fa3ee7c955b4245b2cb383dfbabd6a4ceaf3c3",
    "tests/unit/ctl/test_native_risk_config_source.py": "d116f0adbee50582c49560266491e4b4773d0a33fced05729e2840452b5ddb65",
    "tests/unit/risk/test_r10_replay_context.py": "0d1cff5aa08c8bdecc49cfcb52bf2a685a6c632953fdd7ab5d19746dedfc63e0",
}
PREVIOUS_REVIEW = "independent-fullgate-review-01a15df5-run0004-RED.json"
PREVIOUS_REVIEW_SHA = "2de3fd87b44c9149c56b9b2eb90e37fccf0cf502a33512692e473b58b5039aed"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*arguments):
    return subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", *arguments], cwd=ROOT
    ).decode().strip()


def count_cases(path):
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
    target = HERE / "independent-focused-review-01a15df5-run0005.json"
    if target.exists():
        raise ValueError("receipt already exists; preserve it, never overwrite evidence")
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
    tracked.add(SELECTORS[1])
    need(tracked == set(pins), "exact tracked plus declared new native module pathset", sorted(tracked ^ set(pins)))
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(before == pins, "all966 source bytes BEFORE audit", [n for n in pins if before[n] != pins[n]])
    need(git("rev-parse", "HEAD") == freeze["head"] == freeze["origin"], "published launch HEAD exact")
    need(git("status", "--porcelain") == freeze["status"], "working-tree status exact launch freeze")
    need(all(pins[name] == value for name, value in REVIEWED.items()), "actual four exact independently reviewed candidates")
    counts = {name: count_cases(ROOT / name) for name in SELECTORS}
    need({name: row["cases"] for name, row in counts.items()} == EXPECTED_CASES, "independent literal module case totals", counts)

    summary_bytes = (RUN / "summary.json").read_bytes()
    log_bytes = (RUN / "pytest-B.log").read_bytes()
    summary, text = json.loads(summary_bytes), log_bytes.decode("utf-8")
    markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    if len(markers) != 1:
        raise ValueError("run must be complete with exactly one raw result marker")
    raw = json.loads(markers[0])
    need(summary["label"] == "R11-MODEL-FEES" and summary["head"] == freeze["head"], "run label and launch head")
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
    need(selected == list(SELECTORS), "exact five whole-module selectors in declared order", selected)
    need("pip install --isolated --no-index --no-deps --no-build-isolation" in text and " -e /work" in text, "ordinary actual /work editable install")
    failures = []
    for failure in report["failures"]:
        full = raw_failure_lines(text, failure)
        fingerprint = sha("\n".join(full).encode("utf-8", errors="backslashreplace"))
        need(fingerprint == failure["fingerprint"], "independent raw failure fingerprint:" + failure["id"], fingerprint)
        need([line[:400] for line in full[:80]] == failure["lines"], "raw/report failure prefix:" + failure["id"])
        failures.append({**failure, "independent_full_E_lines": full, "independent_fingerprint": fingerprint})

    # Prior full-gate RED stays RED; no focused result can relabel it as accepted.
    prior_bytes = (FEE / PREVIOUS_REVIEW).read_bytes()
    need(sha(prior_bytes) == PREVIOUS_REVIEW_SHA, "retained independent fullrun4 receipt exact hash")
    prior = json.loads(prior_bytes)
    need(prior["gate_verdict"] == "RED", "prior fullgate stays RED")
    previous_run = ROOT / ".cache/linux-gate/R11-MODEL-FEES/run-0004"
    need(all(sha((previous_run / name).read_bytes()) == value for name, value in prior["raw_sha256"].items()), "all prior fullrun4 raw evidence retained exactly")
    prior_freeze = json.loads((FEE / "fullgate-before.json").read_bytes())
    need(pins["src/trader_domain/risk_replay.py"] == prior_freeze["pins"]["src/trader_domain/risk_replay.py"], "domain replay bytes unchanged; no frozen V1 definition migration")
    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(after == before == pins, "all966 source bytes AFTER audit", [n for n in pins if after[n] != pins[n]])
    need(git("rev-parse", "HEAD") == freeze["head"], "HEAD still launch claim after audit")
    expected_total = sum(EXPECTED_CASES.values())
    complete = (
        report["outcomes"] == {"passed": expected_total}
        and report["exit_status"] == 0 and report["deselected"] == 0
        and not report["skips"] and not report["failures"]
    )
    receipt = {
        "schema": "same-r11-independent-risk-reader-focused-audit-v1",
        "reviewer": "/root/fee_source_review",
        "scope": "stdlib read/hash/JSON/AST and read-only git only; no product/test imports, fixture execution, rerun or tracked edits",
        "run": str(RUN), "head": freeze["head"],
        "source_freeze_sha256": FREEZE_SHA, "source_files": len(pins),
        "all_source_paths_and_bytes_exact_before_after": before == after == pins and tracked == set(pins),
        "reviewed_actual_four_source_hashes": REVIEWED,
        "raw_sha256": {"summary.json": sha(summary_bytes), "pytest-B.log": sha(log_bytes)},
        "runtime": {"python": raw["python"], "machine": raw["machine"]},
        "snapshot_files": snapshot["files"], "extra_ignored_snapshot_bytes_not_claimed": True,
        "command": command, "selectors": selected,
        "actual_test_source_AST_counts": counts, "expected_total_cases": expected_total,
        "outcomes": report["outcomes"], "exit_status": report["exit_status"],
        "deselected": report["deselected"], "skips": report["skips"], "failures": failures,
        "gate_verdict": summary["verdict"], "gate_findings": summary["findings"],
        "evidence_consistent": not errors, "audit_errors": errors,
        "focused_acceptance_eligible": not errors and complete and summary["verdict"] == "GREEN",
        "prior_fullrun4_red_receipt_sha256": sha(prior_bytes),
        "prior_fullrun4_raw_retained": True,
        "full_gate_acceptance": "INCOMPLETE: prior fullrun4 RED retained; a later combined full gate must independently pass",
    }
    target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "focused_acceptance_eligible": receipt["focused_acceptance_eligible"], "audit_errors": errors, "outcomes": report["outcomes"]}))


if __name__ == "__main__":
    main()
