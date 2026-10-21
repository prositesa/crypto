"""Read completed full StageA raw/source evidence; never run product or tests.

Prepare before the gate completes. Execute only after root's completion signal.
Exit0 means the audit finished; acceptance_eligible separately reports acceptance.
"""

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FEE = BASE / "fee-model-v1"
LABEL = "R11-STAGE-A-CONFIG"
RUN_NAME = "run-0002"
PRIOR_RUN = ROOT / ".cache/linux-gate/R11-MODEL-FEES/run-0006"
PRIOR_REVIEW = FEE / "independent-fullgate-review-01a15df5-run0006.json"
PRIOR_REVIEW_SHA = "8f9497d024c95e4a4bc9270415e8e27468b157e58d3bab0dbc6d32185ede64e6"
PRIOR_ROOT = BASE / "risk-config-source-v1/full-gate-root-audit-run0006.json"
PRIOR_ROOT_SHA = "097495cf70ff6b22c5a481f4a49ff080119abd7f6bc39b90d179afe66b6c1143"
PRIOR_FREEZE = BASE / "risk-config-source-v1/fullgate-before.json"
PRIOR_FREEZE_SHA = "bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859"
FOCUS_FREEZE_SHA = "16497f8fd98ad6efdf7b99636df43eaf5e7d874ecb6569ccfe3524d93caf4bb0"
FOCUS_REVIEW_SHA = "603f9812e24a66ea8a38ad55b065b5b2f428fb6f24acb45b3c3b5a4b11bfa6bf"
SOURCE_REVIEW_SHA = "371abb4ffeaf7ddf5be30a31fdee2aa7683f6c2e6536cdb2ecb131c3cd6b27ce"
ORIGINAL_MANIFEST_SHA = "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
ORIGINAL_COMPARISON_SHA = "b20695e0733bd577d85d53a5bdd33fc19624ce9945786b7a958eb6dfe4df5c4b"
STAGE_A = {
    "src/trader/admin/ctl/market_source.py": "b18469e87e836306a1a36aec369a7127a0b411eed597338294fe9e2b7b84516c",
    "tests/unit/ctl/test_stage_a_wiring.py": "186923fa5e51844b60210b7d4f8ffbe9e3554013aab504101b0aa95d76c3139b",
}
CASES = {
    "tests/unit/ctl/test_stage_a_wiring.py": 47,
    "tests/unit/ctl/test_native_risk_config_source.py": 35,
    "tests/unit/ctl/test_paper_fee_wiring.py": 28,
    "tests/unit/risk/test_paper_fee_model.py": 25,
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*arguments):
    return subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", *arguments], cwd=ROOT
    )


def utc_ns(value):
    found = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(?:Z|\+00:00)", value)
    if found is None:
        raise ValueError("explicit UTC timestamp required")
    parsed = datetime.strptime(found[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    delta = parsed - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + int((found[2] or "").ljust(9, "0"))


def count_cases(path):
    count = 0
    tree = ast.parse(path.read_bytes())
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test_"):
            continue
        total = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
                if len(dec.args) < 2 or not isinstance(dec.args[1], (ast.List, ast.Tuple)) or any(isinstance(n, ast.Starred) for n in dec.args[1].elts):
                    raise ValueError("literal finite case expansion required")
                total *= len(dec.args[1].elts)
        count += total
    exemptions = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in {"skip", "skipif", "xfail"}]
    return count, exemptions


def raw_failure_lines(text, failure):
    heading = re.compile(r"^_+ (.*?) _+$")
    wanted = "ERROR collecting " + failure["id"] if failure["kind"] == "collect" else failure["id"].split("::")[-1]
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if (m := heading.fullmatch(line)) and m[1] == wanted]
    if len(starts) != 1:
        raise ValueError("unique complete raw failure section required:" + wanted)
    start = starts[0] + 1
    end = next((i for i in range(start, len(lines)) if heading.fullmatch(lines[i]) or lines[i].startswith("===")), len(lines))
    errors = [line for line in lines[start:end] if line.startswith("E ")]
    if not errors:
        raise ValueError("full raw E-lines required:" + wanted)
    normalizers = (
        (re.compile(r"0x[0-9a-fA-F]+"), "0x?"),
        (re.compile(r"(?:/scratch|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{}]*"), "<tmp>"),
        (re.compile(r"\.py:\d+"), ".py:N"), (re.compile(r"\bline \d+"), "line N"),
        (re.compile(r"\bpid[=: ]+\d+"), "pid=N"),
    )
    result = []
    for line in errors:
        for pattern, replacement in normalizers:
            line = pattern.sub(replacement, line)
        result.append(line.rstrip())
    return result


def exact_rows(rows, fields):
    result = {tuple(row[field] for field in fields): row for row in rows}
    if len(result) != len(rows):
        raise ValueError("duplicate evidence rows")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", required=True)
    parser.add_argument("--freeze-sha256", required=True)
    parser.add_argument("--observation", required=True)
    parser.add_argument("--observation-sha256", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--expected-verdict", choices=("GREEN", "RED"), default="GREEN")
    parser.add_argument("--expected-new-failure", action="append", default=[])
    args = parser.parse_args()
    if args.expected_verdict == "GREEN" and args.expected_new_failure:
        raise ValueError("novel failures cannot be accepted GREEN")
    freeze_path = Path(args.freeze).resolve()
    observation_path = Path(args.observation).resolve()
    output = (HERE / args.out).resolve()
    if not freeze_path.is_relative_to(ROOT / ".cache") or not observation_path.is_relative_to(HERE) or not output.is_relative_to(HERE) or output.exists():
        raise ValueError("exact cache inputs and a new cache-only output required")
    errors = []

    def need(condition, label, detail=None):
        if not condition:
            errors.append({"check": label, "detail": detail})

    freeze_bytes = freeze_path.read_bytes()
    need(sha(freeze_bytes) == args.freeze_sha256, "exact new published966 whole launch freeze hash")
    freeze = json.loads(freeze_bytes)
    pins = freeze["pins"]
    paths = set(filter(None, git("ls-files", "-z").decode().split("\0")))
    need(len(pins) == 966 and paths == set(pins), "exact966 tracked source pathset", sorted(paths ^ set(pins)))
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(before == pins, "all966 bytes BEFORE audit", [n for n in pins if before[n] != pins[n]])
    head, origin = (git("rev-parse", revision).decode().strip() for revision in ("HEAD", "origin/main"))
    status = git("status", "--porcelain").decode().strip()
    need(head == origin == freeze["head"] == freeze["origin"], "published whole launch HEAD/origin exact")
    need(status == freeze["status"] == "", "clean published source launch and current state")
    need(all(pins[name] == value for name, value in STAGE_A.items()), "actual StageA2 exact independently reviewed v2")
    need(sha((HERE / "independent-source-review-01a15df5-v2.json").read_bytes()) == SOURCE_REVIEW_SHA, "retained independent StageA v2 source/test review")
    cases, exemptions = {}, {}
    for name, expected in CASES.items():
        cases[name], exemptions[name] = count_cases(ROOT / name)
        need(cases[name] == expected and not exemptions[name], "literal case count and no skip/xfail exemptions:" + name, {"cases": cases[name], "exemptions": exemptions[name]})

    prior_bytes = PRIOR_REVIEW.read_bytes()
    prior_root_bytes = PRIOR_ROOT.read_bytes()
    prior_freeze_bytes = PRIOR_FREEZE.read_bytes()
    need(sha(prior_bytes) == PRIOR_REVIEW_SHA and sha(prior_root_bytes) == PRIOR_ROOT_SHA and sha(prior_freeze_bytes) == PRIOR_FREEZE_SHA, "accepted full0006 independent/root/freeze receipts retained exactly")
    prior = json.loads(prior_bytes)
    prior_pins = json.loads(prior_freeze_bytes)["pins"]
    need(prior["gate_verdict"] == "GREEN" and not prior["gate_findings"] and prior["acceptance_eligible"] is True, "prior full0006 accepted historical GREEN")
    need(all(sha((PRIOR_RUN / name).read_bytes()) == value for name, value in prior["raw_sha256"].items()), "all prior accepted full0006 raw artifacts retained")
    need(set(prior_pins) == set(pins), "exact966 prior full-to-current pathset")
    delta = sorted(n for n in pins if prior_pins.get(n) != pins[n])
    need(set(delta) == {*STAGE_A, "docs/HANDOFF.md"}, "only exact StageA2 plus expected HANDOFF epoch changed from full0006; other963 exact", delta)
    need(prior["independently_expected_passed_each_leg"] == 23992 and cases["tests/unit/ctl/test_stage_a_wiring.py"] - 26 == 21, "independent passing expectation23992+21=24013")
    focused_bytes = (HERE / "independent-focused-review-01a15df5-run0001-RED.json").read_bytes()
    focused_freeze_bytes = (HERE / "focused-before.json").read_bytes()
    focused, focused_freeze = json.loads(focused_bytes), json.loads(focused_freeze_bytes)
    need(sha(focused_bytes) == FOCUS_REVIEW_SHA and sha(focused_freeze_bytes) == FOCUS_FREEZE_SHA, "focused RED audit and freeze retained")
    need(focused["focused_RED_evidence_closed"] is True and focused["focused_acceptance_eligible"] is False and focused["gate_verdict"] == "RED" and focused["outcomes"] == {"passed": 613, "failed": 1}, "focused613/1 remains honest RED")
    need(all(sha((Path(focused["run"]) / name).read_bytes()) == value for name, value in focused["raw_sha256"].items()), "focused RED raw evidence retained")
    focused_delta = sorted(n for n in pins if focused_freeze["pins"].get(n) != pins[n])
    need(set(focused_freeze["pins"]) == set(pins) and set(focused_delta) <= {"docs/HANDOFF.md"}, "all965 non-HANDOFF bytes exact focused-to-full; no source change after focused audit", focused_delta)

    observation_bytes = observation_path.read_bytes()
    observation = json.loads(observation_bytes)
    need(sha(observation_bytes) == args.observation_sha256 and observation["schema"] == "same-r11-stage-a-fullgate-freeze-independent-observation-v1", "exact independent new whole-freeze observation")
    freeze_stat_ns = observation["freeze_last_write_ns"]
    need(Path(observation["freeze_path"]).resolve() == freeze_path and observation["freeze_sha256"] == args.freeze_sha256 and observation["freeze_files"] == 966 and observation["head"] == observation["origin"] == head, "observation belongs to exact launch source")
    need(observation["root_reported_freeze_exit0_awaited_before_host_launch"] is True and observation["host_process_barrier_independently_observed"] is False, "host await barrier attributed to root report only")
    need(freeze_path.stat().st_mtime_ns == freeze_stat_ns and observation["gate_source_sha256"] == pins["scripts/linux_gate.py"], "preserved freeze mtime and actual pre-snapshot timing implementation")
    run = ROOT / ".cache/linux-gate" / LABEL / RUN_NAME
    need(Path(observation["run"]).resolve() == run, "independent observation belongs to this run")
    summary_bytes = (run / "summary.json").read_bytes()
    summary = json.loads(summary_bytes)
    need(summary["head"] == head and summary["label"] == LABEL and summary["run"] == RUN_NAME, "full run identity exact")
    need(summary["verdict"] == args.expected_verdict, "explicit inspected full verdict")
    expected_findings = ["new pytest failed in leg " + leg + ": " + node for leg in ("A", "B") for node in args.expected_new_failure]
    need(sorted(summary["findings"]) == sorted(expected_findings), "complete exact full findings retained", summary["findings"])
    need(set(summary["containers"]) == {"tools", "pytest-A", "pytest-B"}, "three ordinary whole gate containers")
    need(summary["locks"] == {p: pins[p] for p in summary["locks"]}, "locked package files exact launch pins")
    ledger_bytes = (ROOT / "scripts/linux_ledger.json").read_bytes()
    ledger = json.loads(ledger_bytes)
    need(sha(ledger_bytes) == pins["scripts/linux_ledger.json"] == prior_pins["scripts/linux_ledger.json"] == summary["ledger_sha256"], "unchanged exact ledger bytes; no waiver")
    prior_summary = json.loads((PRIOR_RUN / "summary.json").read_bytes())
    need(summary["baseline_sha256"] == prior_summary["baseline_sha256"] and pins["scripts/linux_gate.py"] == prior_pins["scripts/linux_gate.py"], "same accepted baseline and gate source")
    git_ledger = git("show", head + ":scripts/linux_ledger.json")
    need(ledger_bytes.replace(b"\r\n", b"\n") == git_ledger and json.loads(git_ledger) == ledger, "Git LF/local CRLF only ledger boundary")

    raws = {"summary.json": sha(summary_bytes)}
    reports, raw_text, chronology = {}, {}, {}
    install_command = "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work"
    for name in ("tools", "pytest-A", "pytest-B"):
        data = (run / (name + ".log")).read_bytes()
        text = data.decode("utf-8")
        raws[name + ".log"] = sha(data)
        raw_text[name] = text
        markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
        if len(markers) != 1:
            raise ValueError("completed unambiguous raw full result required:" + name)
        report = reports[name] = json.loads(markers[0])
        need(report["python"] == "3.14.8" and report["machine"] == "x86_64", "actual Linux Python3.14.8/x86_64:" + name)
        need(report["started_utc"] == summary["containers"][name]["started_utc"], "raw/summary pre-snapshot timestamp:" + name)
        chronology[name] = {"reported_pre_snapshot_utc": report["started_utc"], "reported_UTC_minus_freeze_mtime_ns": utc_ns(report["started_utc"]) - freeze_stat_ns}
        need(chronology[name]["reported_UTC_minus_freeze_mtime_ns"] > 0, "freeze mtime before reported child pre-snapshot UTC:" + name, chronology[name])
        need({n: row["seconds"] for n, row in report["steps"].items()} == summary["containers"][name]["durations"], "raw/summary complete durations:" + name)
        for setup in ("snapshot", "install"):
            need(report["steps"][setup]["exit"] == 0, "setup pass:" + name + "/" + setup)
        need(report["steps"]["snapshot"]["skipped"] == 0 and report["steps"]["snapshot"]["files"] >= len(pins), "complete966 snapshot minimum:" + name)
        need([line for line in text.splitlines() if line.startswith("===== install:")] == [install_command], "ordinary actual editable /work offline install:" + name)

    tools = reports["tools"]["steps"]
    need(set(tools) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"}, "all ordinary whole static tools")
    need(all(row["exit"] == 0 for name, row in tools.items() if name != "mypy"), "all non-mypy tools pass")
    tool_commands = [line for line in raw_text["tools"].splitlines() if line.startswith("===== ") and line not in {"===== snapshot", install_command}]
    need(tool_commands == ["===== ruff-check: ruff check .", "===== ruff-format: ruff format --check .", "===== mypy: mypy --strict", "===== lint-imports: lint-imports --cache-dir .cache/import-linter-linux", "===== lock-verify: python -I scripts/lock.py verify"], "exact whole static commands without exemptions", tool_commands)
    expected_mypy = Counter({(row["file"], row["code"], row["message"]): row["count"] for row in ledger["mypy"]})
    actual_mypy = Counter()
    for error in tools["mypy"]["errors"]:
        matches = [key for key in expected_mypy if error["file"] == key[0] and error["code"] == key[1] and error["message"].startswith(key[2])]
        need(len(matches) == 1, "unique known mypy diagnostic", error)
        if len(matches) == 1:
            actual_mypy[matches[0]] += 1
    need(tools["mypy"]["exit"] == 1 and actual_mypy == expected_mypy and sum(actual_mypy.values()) == 6, "exact six original known mypy diagnostics")
    pattern = re.compile(r"^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$")
    text_mypy = Counter((m[1], int(m[2]), m[4], m[3]) for line in raw_text["tools"].splitlines() if (m := pattern.fullmatch(line)))
    need(text_mypy == Counter((row["file"], row["line"], row["code"], row["message"]) for row in tools["mypy"]["errors"]), "raw text and report mypy exact")
    expected_skips = {row["reason"]: row["ceiling"] for row in ledger["skips"]}
    need(sum(expected_skips.values()) == 115, "unchanged115 skip ceilings")
    failures_all, novel_all, per_leg = [], [], {}
    for leg in ("A", "B"):
        name = "pytest-" + leg
        need(set(reports[name]["steps"]) == {"snapshot", "install", name}, "ordinary complete pytest steps:" + name)
        step = reports[name]["steps"][name]
        report = step["report"]
        command = f"===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q"
        need([line for line in raw_text[name].splitlines() if line.startswith("===== " + name + ":")] == [command], "ordinary whole command with no selectors/ignore flags:" + name)
        expected_counts = {"collect": 3, "failed": 5 + len(args.expected_new_failure), "passed": 24013 - len(args.expected_new_failure), "skipped": 115}
        need(step["exit"] == report["exit_status"] == 1, "known-ledger process/report exit:" + name)
        need(report["outcomes"] == summary["counts"][name] == expected_counts, "exact independent expected24013 plus known ledger counts:" + name, report["outcomes"])
        need(report["deselected"] == 0 and report["skips"] == expected_skips, "zero deselections/exact115 skip reasons and counts:" + name)
        expected_failures = {(row["id"], row["kind"]): row["fingerprint"] for row in ledger["pytest"] if row["leg"] == leg}
        failures = report["failures"]
        actual = {(row["id"], row["kind"]): row["fingerprint"] for row in failures}
        new_keys = set(actual) - set(expected_failures)
        expected_new = {(node, "failed") for node in args.expected_new_failure}
        need(len(failures) == len(actual) == 8 + len(expected_new) and all(actual.get(key) == value for key, value in expected_failures.items()) and new_keys == expected_new, "exact original eight failures plus explicitly retained new nodes:" + name)
        reconstructed = []
        for failure in failures:
            full = raw_failure_lines(raw_text[name], failure)
            fingerprint = sha("\n".join(full).encode("utf-8", errors="backslashreplace"))
            need(fingerprint == failure["fingerprint"] and [line[:400] for line in full[:80]] == failure["lines"], "independent full raw E-lines/hash and report prefix:" + name + "/" + failure["id"])
            reconstructed.append({"id": failure["id"], "kind": failure["kind"], "sha256": fingerprint, "full_E_lines": full})
            failures_all.append({**failure, "leg": leg})
            if (failure["id"], failure["kind"]) in new_keys:
                novel_all.append({**failure, "leg": leg, "full_E_lines": full, "independent_sha256": fingerprint})
        need(not any(row["id"].split("::")[0] in CASES for row in failures), "new controls not concealed by failed collection or assertion:" + name)
        need(f"{expected_counts['passed']} passed" in raw_text[name] and "115 skipped" in raw_text[name] and "3 errors" in raw_text[name], "raw terminal totals:" + name)
        per_leg[leg] = {"outcomes": report["outcomes"], "deselected": report["deselected"], "skips": report["skips"], "command": command, "raw_reconstructed_failures": reconstructed}

    observed_bytes = (run / "observed-ledger.json").read_bytes()
    failures_bytes = (run / "failures.json").read_bytes()
    observed, failures_doc = json.loads(observed_bytes), json.loads(failures_bytes)
    raws.update({"observed-ledger.json": sha(observed_bytes), "failures.json": sha(failures_bytes)})
    for document in (observed, failures_doc):
        need(document["head"] == head and document["label"] == LABEL and document["run"] == RUN_NAME, "observed ledger/failures identity")
    for name, fields in (("mypy", ("file", "code", "message")), ("skips", ("reason",))):
        need(exact_rows(observed[name], fields) == exact_rows(ledger[name], fields), "exact original observed ledger collection:" + name)
    observed_rows = exact_rows(observed["pytest"], ("id", "kind", "leg"))
    ledger_rows = exact_rows(ledger["pytest"], ("id", "kind", "leg"))
    expected_new_keys = {(node, "failed", leg) for node in args.expected_new_failure for leg in ("A", "B")}
    need(len(observed_rows) == len(ledger_rows) + len(expected_new_keys) and all(observed_rows.get(key) == value for key, value in ledger_rows.items()) and set(observed_rows) - set(ledger_rows) == expected_new_keys, "observed ledger exact original16 plus explicitly retained novel rows")
    for failure in novel_all:
        entry = observed_rows.get((failure["id"], failure["kind"], failure["leg"]), {})
        need(entry.get("owner") == "UNOWNED" and entry.get("fingerprint") == failure["fingerprint"], "novel failure unowned and not waived")
    need(exact_rows(failures_doc["failures"], ("id", "kind", "leg")) == exact_rows(failures_all, ("id", "kind", "leg")) and len(failures_all) == 16 + len(expected_new_keys), "failures document exact all16 full raw reconstructions")

    manifest_bytes = (FEE / "original-compat-b9cfb943/manifest.json").read_bytes()
    comparison_bytes = (FEE / "original-compat-after-fee-comparison-01a15df5.json").read_bytes()
    manifest, comparison = json.loads(manifest_bytes), json.loads(comparison_bytes)
    need(sha(manifest_bytes) == ORIGINAL_MANIFEST_SHA and sha(comparison_bytes) == ORIGINAL_COMPARISON_SHA, "immutable original68 and retained completed comparison exact")
    need(len(manifest["files"]) == 68 and len(manifest["contexts"]) == 8 and not comparison["mismatches"] and comparison["all_68_original_bytefiles_exact"] is True, "all68/eight historical byte compatibility evidence retained")
    for name, row in manifest["files"].items():
        data = (FEE / "original-compat-b9cfb943" / name).read_bytes()
        compared = comparison["comparisons"][name]
        need(sha(data) == row["sha256"] == compared["expected_original_sha256"] == compared["observed_after_fee_sha256"] and len(data) == row["bytes"] == compared["expected_original_bytes"] == compared["observed_after_fee_bytes"] and compared["byte_equal"] is True, "original retained file and historical comparison:" + name)
    need(all(pins[n] == prior_pins[n] for n in pins if n.startswith(("src/trader_domain/", "tests/unit/risk/"))), "all pure domain/replay/R10 risk helper sources exact accepted0006; no new compatibility rerun")
    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    after_paths = set(filter(None, git("ls-files", "-z").decode().split("\0")))
    after_head, after_origin = (git("rev-parse", revision).decode().strip() for revision in ("HEAD", "origin/main"))
    need(before == after == pins and paths == after_paths == set(pins), "all966 exact paths and bytes AFTER audit", [n for n in pins if after[n] != pins[n]])
    need(after_head == after_origin == head == origin and git("status", "--porcelain").decode().strip() == status, "published clean HEAD/origin/status unchanged after audit")
    need(sha(freeze_path.read_bytes()) == args.freeze_sha256 and freeze_path.stat().st_mtime_ns == freeze_stat_ns, "freeze bytes and observed timestamp unchanged after audit")
    acceptance = summary["verdict"] == "GREEN" and not summary["findings"] and not errors
    receipt = {
        "schema": "same-r11-independent-stage-a-configured-risk-whole-audit-v1",
        "reviewer": "/root/fee_source_review",
        "scope": "Stdlib read/hash/JSON/AST and read-only git only; no product or test imports, fixture execution, test rerun, source edits, ledger waiver or regenerated expectations.",
        "run": str(run), "head": head, "origin": origin,
        "source_freeze": {"path": str(freeze_path), "sha256": sha(freeze_bytes), "files": len(pins)},
        "all966_source_paths_and_bytes_exact_before_after": before == after == pins and paths == after_paths == set(pins),
        "prior_full0006_to_current_changed_paths": delta, "other963_source_bytes_exact": len(delta) == 3,
        "actual_stage_a_two_reviewed_hashes": STAGE_A,
        "independent_stage_a_source_test_review_sha256": SOURCE_REVIEW_SHA,
        "fresh_focused_to_whole_changed_paths": focused_delta,
        "all965_nonHANDOFF_bytes_exact_focused_to_whole": set(focused_delta) <= {"docs/HANDOFF.md"},
        "new_case_actual_source_AST_counts": cases, "source_skip_or_xfail_exemptions": exemptions,
        "passing_count_expectation": {"accepted_full0006_each_leg": 23992, "old_StageA_cases": 26, "new_StageA_total_cases": 47, "increment": 21, "new_whole_expected_each_leg": 24013},
        "successful_node_boundary": "Unfiltered full commands, exact source AST counts, unchanged115 skip reasons/counts, zero deselection and expected24013 passing each leg. Gate stores aggregate outcomes rather than per-passed-node list. No incorrect266 architecture subtotal is reused.",
        "freeze_chronology": {"independent_observation_path": str(observation_path), "sha256": sha(observation_bytes), "freeze_last_write_ns": freeze_stat_ns, "children": chronology, "root_reported_host_barrier": observation["root_reported_freeze_exit0_awaited_before_host_launch"], "host_process_barrier_independently_observed": False, "boundary": "Independent freeze mtime versus raw software UTC recorded before snapshots under the ordinary shared-host UTC assumption; host wait barrier is root-reported. No Docker daemon timing telemetry is claimed. Prior full0006 overlap observation stays historical only."},
        "raw_sha256": raws, "runtime": {n: {"python": row["python"], "machine": row["machine"]} for n, row in reports.items()},
        "snapshots": {n: row["steps"]["snapshot"] for n, row in reports.items()}, "extra_ignored_snapshot_bytes_not_claimed": True,
        "gate_verdict": summary["verdict"], "gate_findings": summary["findings"],
        "explicit_inspected_novel_failed_nodes_each_leg": args.expected_new_failure, "novel_failures_preserved_not_waived": novel_all,
        "pytest": per_leg, "tools": tools, "ledger_raw_sha256": sha(ledger_bytes),
        "ledger_boundary": {"git_blob_sha256": sha(git_ledger), "local_CRLF_to_Git_LF_only": ledger_bytes.replace(b"\r\n", b"\n") == git_ledger, "ledger_edit_or_waiver": False},
        "prior_full0006_retained": {"root_receipt_sha256": sha(prior_root_bytes), "independent_receipt_sha256": sha(prior_bytes), "source_freeze_sha256": sha(prior_freeze_bytes), "historical_accepted_GREEN": True, "raw_all_retained_exact": True},
        "focused0001_retained": {"independent_receipt_sha256": sha(focused_bytes), "outcomes": focused["outcomes"], "verdict": "RED", "focused_GREEN_claimed": False, "initial376_assumption_not_reused": True},
        "original68": {"manifest_sha256": sha(manifest_bytes), "completed_comparison_sha256": sha(comparison_bytes), "file_count": 68, "contexts": 8, "limitation": "Original bytes rehashed and completed historical equality receipt retained. Actual pure domain/replay/R10 sources unchanged since independently accepted0006; no new pure test run or native final-admission compatibility claim."},
        "audit_errors": errors, "evidence_consistent": not errors, "acceptance_eligible": acceptance,
        "conclusion": "Finite configured-risk StageA consumer whole Linux evidence matches the exact original ledger" if acceptance else "RED/incomplete full evidence retained honestly; no StageA slice acceptance",
        "remaining": "Configured-risk StageA source integration only. Full69/P01-P18, full policy, ENTRY/final admission, exchange-observed fees, durability, vault and whole R11 remain outside this component.",
    }
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(output), "sha256": sha(output.read_bytes()), "gate_verdict": summary["verdict"], "acceptance_eligible": acceptance, "all966_exact": receipt["all966_source_paths_and_bytes_exact_before_after"], "audit_errors": errors}))


if __name__ == "__main__":
    main()
