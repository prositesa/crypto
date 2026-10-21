"""Read retained full-gate evidence only; no product imports, tests or reruns.

An audit receipt preserves RED honestly. Exit zero means only that the evidence
audit completed; acceptance_eligible is the separate acceptance outcome.
"""

import argparse
import ast
import copy
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
LABEL = "R11-MODEL-FEES"
BASELINE_SHA = "43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a"
COMPAT_SHA = "b20695e0733bd577d85d53a5bdd33fc19624ce9945786b7a958eb6dfe4df5c4b"
INITIAL_SHA = "11f6c03ce70d73cd1e98134d5f755632463367a298673ca884227b70ac736f55"
FOCUSED_SHA = "1a850256cbfb9a965e8e4f4ddc3e35f2a4a8ab312c7284a2ac2bd3d1b55eeb3d"
FOCUSED_FREEZE_SHA = "ff8eb35f12212aaa74b1fee4afa1b68818daf00fa7da57f2d0c0ce6694f3533b"
PRIOR_AUDITS = {
    "independent-focused-review-01a15df5-run0001-corrected.json": "cecd593dcbc8902c9a87fffa4d06091d8e43f0d196f732c259a085ed29ac70da",
    "independent-focused-review-01a15df5-run0002.json": "347291c9a0a8499f27c964468fe56b1f1a00cbb70c9ebec10391d00378eb2c7d",
}
NEW_TESTS = {"tests/unit/risk/test_paper_fee_model.py": 25,
             "tests/unit/ctl/test_paper_fee_wiring.py": 28,
             "tests/unit/ctl/test_native_risk_config_source.py": 35}
R10_TEST = "tests/unit/risk/test_r10_replay_context.py"
GETTER_TEST = "tests/unit/ctl/test_native_risk_config_source.py"
GETTER_REVIEW_SHA = "7732d16f792aad358eb8ebe65b88a7e4df510b6f8502350bf90aaa21729ec63b"
GETTER_SOURCE_PINS = {
    "src/trader/risk/paper_config.py": "216e886dc2d2f8dcfa1c9324e9f296869b7f70a43a9ce3feb5c7a517d22720a9",
    "src/trader/admin/ctl/virtual_account.py": "0537228eebd88143ab0e1ead58fa3ee7c955b4245b2cb383dfbabd6a4ceaf3c3",
}
PROTECTED = (
    "src/trader_domain/paper_config.py", "src/trader_domain/risk_evaluate.py",
    "src/trader_domain/risk_verify.py", "src/trader_domain/risk_replay.py",
    "src/trader/risk/paper_config.py", "src/trader/risk/memory_store.py",
    "src/trader/admin/ctl/virtual_account.py", "tests/unit/ctl/test_stage_a_wiring.py",
    "tests/unit/risk/test_owned_account_source.py", "tests/unit/ctl/test_paper_fee_wiring.py",
    "tests/unit/risk/test_paper_fee_model.py",
    R10_TEST, GETTER_TEST,
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utc_ns(value):
    match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(?:Z|\+00:00)", value)
    if match is None:
        raise ValueError("exact explicit UTC timestamp required")
    base = datetime.strptime(match[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    delta = base - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + int((match[2] or "").ljust(9, "0"))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def exact_rows(rows, fields):
    return {tuple(row[field] for field in fields): row for row in rows}


def raw_failure_lines(text, failure):
    heading = re.compile(r"^_+ (.*?) _+$")
    lines = text.splitlines()
    wanted = ("ERROR collecting " + failure["id"] if failure["kind"] == "collect"
              else failure["id"].split("::")[-1])
    starts = [i for i, line in enumerate(lines) if (m := heading.fullmatch(line)) and m[1] == wanted]
    if len(starts) != 1:
        raise ValueError(f"unique complete raw failure section required: {wanted}")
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


def count_cases(path):
    result = 0
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test_"):
            continue
        count = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
                if len(dec.args) < 2 or not isinstance(dec.args[1], (ast.List, ast.Tuple)):
                    raise ValueError("explicit literal new-case parameter lists required")
                count *= len(dec.args[1].elts)
        result += count
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--label", default=LABEL)
    parser.add_argument("--freeze", required=True)
    parser.add_argument("--freeze-sha256", required=True)
    parser.add_argument("--expected-passed", required=True, type=int)
    parser.add_argument("--expected-native-cases", required=True, type=int)
    parser.add_argument("--expected-verdict", choices=("GREEN", "RED"), default="GREEN")
    parser.add_argument("--expected-failed", type=int, default=5)
    parser.add_argument("--expected-new-failure", action="append", default=[])
    parser.add_argument("--out", required=True)
    parser.add_argument("--focused-freeze", required=True)
    parser.add_argument("--focused-freeze-sha256", required=True)
    parser.add_argument("--chronology-observation", required=True)
    parser.add_argument("--chronology-observation-sha256", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"run-\d{4}", args.run) or not re.fullmatch(r"R11-[A-Z0-9-]+", args.label) or args.expected_native_cases != 28:
        raise ValueError("explicit completed run and independent positive expected count required")
    if args.expected_failed != 5 + len(args.expected_new_failure) or args.expected_passed != 23992 - len(args.expected_new_failure):
        raise ValueError("preserve the independent23992 collected passing-case expectation; explicitly retained new failures reduce only that passing count")
    if args.expected_verdict == "GREEN" and args.expected_new_failure:
        raise ValueError("novel failures cannot be accepted as GREEN")
    output = (HERE / args.out).resolve()
    freeze_argument = Path(args.freeze)
    freeze_path = (freeze_argument if freeze_argument.is_absolute() else HERE / freeze_argument).resolve()
    focused_argument = Path(args.focused_freeze)
    fresh_focused_path = (focused_argument if focused_argument.is_absolute() else HERE / focused_argument).resolve()
    chronology_argument = Path(args.chronology_observation)
    chronology_path = (chronology_argument if chronology_argument.is_absolute() else HERE / chronology_argument).resolve()
    cache_root = ROOT / ".cache"
    if not output.is_relative_to(HERE) or output.exists() or not freeze_path.is_relative_to(cache_root) or not fresh_focused_path.is_relative_to(cache_root) or not chronology_path.is_relative_to(cache_root):
        raise ValueError("use cache-only exact freeze and a new receipt; never overwrite evidence")
    errors = []

    def need(condition, label, detail=None):
        if not condition:
            errors.append({"check": label, "detail": detail})

    freeze_bytes = freeze_path.read_bytes()
    freeze = json.loads(freeze_bytes)
    need(sha(freeze_bytes) == args.freeze_sha256, "full launch freeze hash")
    chronology_bytes = chronology_path.read_bytes()
    chronology = json.loads(chronology_bytes)
    chronology_freeze = chronology["full_freeze"]
    freeze_mtime_ns = chronology_freeze["independently_observed_windows_st_mtime_ns"]
    need(sha(chronology_bytes) == args.chronology_observation_sha256
         and chronology["schema"] == "same-r11-fullgate-freeze-chronology-independent-observation-v1",
         "retained independent freeze chronology observation")
    need(Path(chronology_freeze["path"]).resolve() == freeze_path
         and chronology_freeze["sha256"] == args.freeze_sha256
         and chronology_freeze["head"] == chronology_freeze["origin"] == freeze["head"]
         and chronology_freeze["files"] == 966
         and utc_ns(chronology_freeze["independently_observed_windows_last_write_utc"]) == freeze_mtime_ns
         and freeze_path.stat().st_mtime_ns == freeze_mtime_ns,
         "exact preserved freeze bytes/identity/independently observed Windows LastWriteTime")
    need(chronology["root_reported_orchestration_exception"]["freeze_terminal_receipt_awaited_before_host_gate_launch"] is False,
         "host launch overlap recorded honestly; no before-host-launch claim")
    pins = freeze["pins"]
    paths = set(filter(None, git("-c", "core.fsmonitor=false", "ls-files", "-z").decode().split("\0")))
    paths.update(NEW_TESTS)
    need(len(pins) == 966 and paths == set(pins), "all966 exact source path set", sorted(paths ^ set(pins)))
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(before == pins, "all966 bytes BEFORE independent audit", [n for n in pins if before[n] != pins[n]])
    observed_head = git("rev-parse", "HEAD").decode().strip()
    observed_origin = git("rev-parse", "origin/main").decode().strip()
    need(observed_head == observed_origin == freeze["head"] == freeze["origin"], "published full launch HEAD/origin")
    source_case_exemptions = {}
    cases = {name: count_cases(ROOT / name) for name in NEW_TESTS}
    expected_cases = {**NEW_TESTS, "tests/unit/ctl/test_paper_fee_wiring.py": args.expected_native_cases}
    need(cases == expected_cases, "actual new-case AST matches independent explicit expectation", cases)
    for name in NEW_TESTS:
        tree = ast.parse((ROOT / name).read_bytes())
        exemptions = [ast.unparse(node) for node in ast.walk(tree)
                      if isinstance(node, ast.Attribute) and node.attr in {"skip", "skipif", "xfail"}]
        source_case_exemptions[name] = exemptions
        need(not exemptions, "no skip/xfail exemptions in new-case source:" + name, exemptions)

    run = ROOT / ".cache/linux-gate" / args.label / args.run
    need(Path(chronology["run"]).resolve() == run.resolve()
         and chronology["gate_source"]["sha256"] == pins["scripts/linux_gate.py"],
         "chronology belongs to this actual run and exact unchanged pre-snapshot timing implementation")
    summary_bytes = (run / "summary.json").read_bytes()
    summary = json.loads(summary_bytes)
    need(summary["head"] == freeze["head"] and summary["label"] == args.label and summary["run"] == args.run, "full run identity")
    need(summary["verdict"] == args.expected_verdict, "explicit inspected full verdict")
    expected_findings = [f"new pytest failed in leg {leg}: {node}" for leg in ("A", "B") for node in args.expected_new_failure]
    need(sorted(summary["findings"]) == sorted(expected_findings), "complete explicit full findings retained", summary["findings"])
    need(set(summary["containers"]) == {"tools", "pytest-A", "pytest-B"}, "three ordinary full containers")
    need(summary["locks"] == {p: pins[p] for p in summary["locks"]}, "locked package files exact launch pins")
    ledger_bytes = (ROOT / "scripts/linux_ledger.json").read_bytes()
    ledger = json.loads(ledger_bytes)
    need(sha(ledger_bytes) == pins["scripts/linux_ledger.json"] == summary["ledger_sha256"], "exact unchanged launch ledger raw bytes")
    initial = json.loads((HERE / "focused-before.json").read_bytes())
    need(sha((HERE / "focused-before.json").read_bytes()) == INITIAL_SHA, "original fee source freeze retained")
    need(pins["scripts/linux_ledger.json"] == initial["pins"]["scripts/linux_ledger.json"], "no fee ledger edit or waiver")
    need(pins["scripts/linux_gate.py"] == initial["pins"]["scripts/linux_gate.py"], "original gate evaluator/source unchanged")
    preview_summary = json.loads((ROOT / ".cache/linux-gate/R11-DRY-RUN/run-0002/summary.json").read_bytes())
    need(summary["baseline_sha256"] == preview_summary["baseline_sha256"], "same previously accepted ledger baseline")
    need(preview_summary["verdict"] == "GREEN" and not preview_summary["findings"]
         and all(preview_summary["counts"]["pytest-" + leg] == {"collect": 3, "failed": 5, "passed": 23904, "skipped": 115}
                 for leg in ("A", "B")) and 23904 + sum(NEW_TESTS.values()) == 23992,
         "independent23992 expectation equals accepted preview23904 plus exact88 new cases")
    git_ledger = git("show", f"{freeze['head']}:scripts/linux_ledger.json")
    need(json.loads(git_ledger) == ledger and ledger_bytes.replace(b"\r\n", b"\n") == git_ledger, "existing Git LF/local CRLF ledger boundary only")

    raws = {"summary.json": sha(summary_bytes)}
    reports, raw_text, child_chronology = {}, {}, {}
    for name in ("tools", "pytest-A", "pytest-B"):
        raw = (run / f"{name}.log").read_bytes()
        text = raw.decode("utf-8")
        raws[f"{name}.log"] = sha(raw)
        raw_text[name] = text
        markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
        need(len(markers) == 1, "one full raw result marker:" + name, len(markers))
        if len(markers) != 1:
            raise ValueError("cannot audit unfinished or ambiguous raw full result")
        report = reports[name] = json.loads(markers[0])
        need(report["python"] == "3.14.8" and report["machine"] == "x86_64", "actual Linux3.14.8/x86_64:" + name)
        need(report["started_utc"] == summary["containers"][name]["started_utc"], "raw/summary launch time:" + name)
        started_ns = utc_ns(report["started_utc"])
        child_chronology[name] = {"reported_pre_snapshot_started_utc": report["started_utc"],
            "reported_UTC_minus_freeze_LastWriteTime_ns": started_ns - freeze_mtime_ns}
        need(started_ns > freeze_mtime_ns, "independent freeze LastWriteTime precedes child pre-snapshot UTC:" + name,
             child_chronology[name])
        need({k: v["seconds"] for k, v in report["steps"].items()} == summary["containers"][name]["durations"], "raw/summary complete durations:" + name)
        for setup in ("snapshot", "install"):
            need(report["steps"][setup]["exit"] == 0, "setup success:" + name + "/" + setup)
        snapshot = report["steps"]["snapshot"]
        need(snapshot["skipped"] == 0 and snapshot["files"] >= len(pins), "complete snapshot source minimum:" + name)
        need("pip install --isolated --no-index --no-deps --no-build-isolation" in text and " -e /work" in text, "actual editable package install:" + name)

    tools = reports["tools"]["steps"]
    need(set(tools) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"}, "all ordinary full static tools")
    need(all(v["exit"] == 0 for n, v in tools.items() if n != "mypy"), "all non-mypy tools pass")
    expected_mypy = Counter({(e["file"], e["code"], e["message"]): e["count"] for e in ledger["mypy"]})
    actual_mypy = Counter()
    for error in tools["mypy"]["errors"]:
        matches = [key for key in expected_mypy if error["file"] == key[0] and error["code"] == key[1] and error["message"].startswith(key[2])]
        need(len(matches) == 1, "unique original mypy diagnostic", error)
        if len(matches) == 1:
            actual_mypy[matches[0]] += 1
    need(tools["mypy"]["exit"] == 1 and actual_mypy == expected_mypy and sum(actual_mypy.values()) == 6, "exact six unchanged known mypy diagnostics")
    pattern = re.compile(r"^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$")
    actual_text_mypy = Counter((m[1], int(m[2]), m[4], m[3]) for line in raw_text["tools"].splitlines() if (m := pattern.fullmatch(line)))
    need(actual_text_mypy == Counter((e["file"], e["line"], e["code"], e["message"]) for e in tools["mypy"]["errors"]), "raw text mypy diagnostics exact report")

    all_failures, per_leg, new_failures = [], {}, []
    expected_skips = {e["reason"]: e["ceiling"] for e in ledger["skips"]}
    need(sum(expected_skips.values()) == 115, "unchanged known115 skip ceiling total")
    for leg in ("A", "B"):
        name = "pytest-" + leg
        need(set(reports[name]["steps"]) == {"snapshot", "install", name}, "ordinary full pytest steps:" + name)
        step = reports[name]["steps"][name]
        report = step["report"]
        expected_counts = {"collect": 3, "failed": args.expected_failed, "passed": args.expected_passed, "skipped": 115}
        need(step["exit"] == report["exit_status"] == 1, "known-ledger full process/report exit:" + name)
        need(report["outcomes"] == summary["counts"][name] == expected_counts, "exact independently expected full counts:" + name, report["outcomes"])
        need(report["deselected"] == 0 and report["skips"] == expected_skips, "zero deselections/exact skip reasons+counts:" + name)
        command = f"===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q"
        commands = [line for line in raw_text[name].splitlines() if line.startswith(f"===== {name}:")]
        need(commands == [command], "exact ordinary full command/no selectors or ignore flags:" + name, commands)
        expected_failures = {(e["id"], e["kind"]): e["fingerprint"] for e in ledger["pytest"] if e["leg"] == leg}
        failures = report["failures"]
        actual_failures = {(f["id"], f["kind"]): f["fingerprint"] for f in failures}
        novel_keys = set(actual_failures) - set(expected_failures)
        expected_novel = {(node, "failed") for node in args.expected_new_failure}
        need(len(failures) == len(actual_failures) == 8 + len(expected_novel)
             and all(actual_failures.get(key) == fingerprint for key, fingerprint in expected_failures.items())
             and novel_keys == expected_novel, "exact unchanged known eight failures plus explicitly retained novel nodes:" + name)
        reconstructed = []
        for failure in failures:
            full = raw_failure_lines(raw_text[name], failure)
            fingerprint = sha("\n".join(full).encode("utf-8", errors="backslashreplace"))
            need(fingerprint == failure["fingerprint"], "independent FULL raw E fingerprint:" + name + "/" + failure["id"])
            need([line[:400] for line in full[:80]] == failure["lines"], "raw/report abbreviated prefix:" + name + "/" + failure["id"])
            reconstructed.append({"id": failure["id"], "kind": failure["kind"], "sha256": fingerprint, "full_E_lines": full})
            all_failures.append({**failure, "leg": leg})
            if (failure["id"], failure["kind"]) in novel_keys:
                new_failures.append({**failure, "leg": leg, "independent_full_E_lines": full, "independent_sha256": fingerprint})
        need(f"{args.expected_passed} passed" in raw_text[name] and "115 skipped" in raw_text[name] and "3 errors" in raw_text[name], "raw terminal count totals:" + name)
        need(not any(f["id"].split("::")[0] in NEW_TESTS for f in failures), "new fee cases not hidden by failed collection:" + name)
        per_leg[leg] = {"outcomes": report["outcomes"], "deselected": report["deselected"], "skips": report["skips"], "command": command, "raw_reconstructed_failures": reconstructed}

    observed_bytes = (run / "observed-ledger.json").read_bytes()
    failures_bytes = (run / "failures.json").read_bytes()
    observed, failures_doc = json.loads(observed_bytes), json.loads(failures_bytes)
    raws.update({"observed-ledger.json": sha(observed_bytes), "failures.json": sha(failures_bytes)})
    for doc in (observed, failures_doc):
        need(doc["head"] == freeze["head"] and doc["label"] == args.label and doc["run"] == args.run, "ledger/failures document identity")
    for collection, fields in (("mypy", ("file", "code", "message")), ("skips", ("reason",))):
        need(len(observed[collection]) == len(ledger[collection]) and exact_rows(observed[collection], fields) == exact_rows(ledger[collection], fields), "observed exact original ledger collection:" + collection)
    observed_pytest = exact_rows(observed["pytest"], ("id", "kind", "leg"))
    known_pytest = exact_rows(ledger["pytest"], ("id", "kind", "leg"))
    expected_new_keys = {(node, "failed", leg) for node in args.expected_new_failure for leg in ("A", "B")}
    need(len(observed_pytest) == len(observed["pytest"]) == len(known_pytest) + len(expected_new_keys)
         and all(observed_pytest.get(key) == value for key, value in known_pytest.items())
         and set(observed_pytest) - set(known_pytest) == expected_new_keys,
         "observed ledger retains all original rows and only exact novel failed nodes")
    for failure in new_failures:
        entry = observed_pytest.get((failure["id"], failure["kind"], failure["leg"]), {})
        need(entry.get("owner") == "UNOWNED" and entry.get("fingerprint") == failure["fingerprint"], "new failure unowned/not waived:" + failure["leg"])
    need(len(failures_doc["failures"]) == len(all_failures) == 16 + len(expected_new_keys)
         and exact_rows(failures_doc["failures"], ("id", "kind", "leg")) == exact_rows(all_failures, ("id", "kind", "leg")), "failures.json exact raw reports all16")

    prior_receipts = {}
    for name, expected_sha in PRIOR_AUDITS.items():
        data = (HERE / name).read_bytes()
        prior = json.loads(data)
        need(sha(data) == expected_sha and prior["gate_verdict"] == "RED" and prior["evidence_consistent"] is True, "prior honest RED independent receipt:" + name)
        prior_run = Path(prior["run"])
        need(all(sha((prior_run / raw_name).read_bytes()) == raw_sha for raw_name, raw_sha in prior["raw_sha256"].items()), "prior RED raw evidence unchanged:" + name)
        prior_receipts[name] = {"sha256": sha(data), "outcomes": prior["outcomes"], "source_freeze_sha256": prior["source_freeze_sha256"]}

    focused_bytes = (HERE / "independent-focused-review-01a15df5-run0003.json").read_bytes()
    focused = json.loads(focused_bytes)
    need(sha(focused_bytes) == FOCUSED_SHA and focused["outcomes"] == {"passed": 173}
         and focused["gate_verdict"] == "GREEN" and focused["evidence_consistent"] is True
         and focused["acceptance_eligible"] is True, "independent actual focused173 GREEN retained")
    focused_run = Path(focused["run"])
    need(all(sha((focused_run / raw_name).read_bytes()) == raw_sha for raw_name, raw_sha in focused["raw_sha256"].items()), "focused GREEN raw evidence unchanged")
    focused_freeze_bytes = (HERE / "focused-retained-repair-before.json").read_bytes()
    focused_freeze = json.loads(focused_freeze_bytes)
    need(sha(focused_freeze_bytes) == FOCUSED_FREEZE_SHA, "focused same-source final repair freeze retained")
    need(all(pins[name] == focused_freeze["pins"][name] for name in PROTECTED
             if name in focused_freeze["pins"] and name not in GETTER_SOURCE_PINS and name != R10_TEST),
         "all unchanged original fee scope paths retain prior focused173 bytes")
    fresh_focused_bytes = fresh_focused_path.read_bytes()
    fresh_focused = json.loads(fresh_focused_bytes)
    need(sha(fresh_focused_bytes) == args.focused_freeze_sha256 and len(fresh_focused["pins"]) == 966,
         "fresh combined focused966 launch freeze hash")
    need(len(PROTECTED) == 13 and all(pins[name] == fresh_focused["pins"][name] for name in PROTECTED),
         "all13 exact fresh-focused to whole-gate protected source+tests")
    getter_review_bytes = (HERE.parent / "risk-config-source-v1/independent-source-review-01a15df5-v3.json").read_bytes()
    need(sha(getter_review_bytes) == GETTER_REVIEW_SHA, "independent held getter v3 source review retained")
    need(all(pins[name] == value for name, value in GETTER_SOURCE_PINS.items()), "actual getter2 production files exact reviewed v3")
    prior_full_bytes = (HERE / "independent-fullgate-review-01a15df5-run0004-RED.json").read_bytes()
    prior_full = json.loads(prior_full_bytes)
    need(sha(prior_full_bytes) == "2de3fd87b44c9149c56b9b2eb90e37fccf0cf502a33512692e473b58b5039aed"
         and prior_full["gate_verdict"] == "RED" and prior_full["evidence_consistent"] is True
         and prior_full["acceptance_eligible"] is False, "prior whole RED run4 preserved honestly")
    need(all(sha((Path(prior_full["run"]) / name).read_bytes()) == value for name, value in prior_full["raw_sha256"].items()),
         "all prior RED4 whole raw artifacts still exact")

    compat_bytes = (HERE / "original-compat-after-fee-comparison-01a15df5.json").read_bytes()
    compat = json.loads(compat_bytes)
    manifest_bytes = (HERE / "original-compat-b9cfb943/manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    need(sha(compat_bytes) == COMPAT_SHA and sha(manifest_bytes) == BASELINE_SHA, "original68 execution+immutable manifest hashes")
    need(len(manifest["files"]) == 68 and len(manifest["contexts"]) == 8 and set(manifest["files"]) == set(compat["comparisons"]), "complete68/eight original comparison set")
    for name, original in manifest["files"].items():
        data = (HERE / "original-compat-b9cfb943" / name).read_bytes()
        compared = compat["comparisons"][name]
        need(sha(data) == original["sha256"] == compared["expected_original_sha256"] == compared["observed_after_fee_sha256"]
             and len(data) == original["bytes"] == compared["expected_original_bytes"] == compared["observed_after_fee_bytes"] and compared["byte_equal"] is True, "retained original file+reported observed hash/size:" + name)
    need(not compat["mismatches"] and compat["all_68_original_bytefiles_exact"] is True, "retained completed comparison all68 exact")
    old_pins = compat["all_actual_source_pin_bytes_before_after_exact"]
    need(set(old_pins).issubset(pins) and set(pins) - set(old_pins) == {GETTER_TEST}
         and compat["actual_source_freeze_sha256"] == INITIAL_SHA, "original comparison launch shape plus sole new getter test")
    compat_deltas = {n: {"original_execution": old_pins[n], "full_launch": pins[n]} for n in old_pins if pins.get(n) != old_pins[n]}
    need(not any(n.startswith(("src/trader_domain/", "tests/unit/risk/")) and n != R10_TEST for n in compat_deltas),
         "pure domain+other original risk helper sources unchanged since68 execution", list(compat_deltas))
    old_r10_tree = ast.parse(git("show", f"{compat['observed_head']}:{R10_TEST}"))
    new_r10_tree = ast.parse((ROOT / R10_TEST).read_bytes())
    test_name = "test_all_policy_and_quantized_derived_fields_survive_typed_reconstruction"
    old_test = next(n for n in old_r10_tree.body if isinstance(n, ast.FunctionDef) and n.name == test_name)
    new_test = next(n for n in new_r10_tree.body if isinstance(n, ast.FunctionDef) and n.name == test_name)
    need([ast.dump(n) for n in old_test.body[:7]] == [ast.dump(n) for n in new_test.body[:7]]
         and [ast.dump(n) for n in old_test.body[8:]] == [ast.dump(n) for n in new_test.body[13:]],
         "R10 every original assertion except stale field coverage retained exactly")
    expected_middle = ast.parse('''stored_policy_fields = {aliases.get(name, name) for name in type(stored.payload.policy).model_fields}
v2_only_fields = {"paper_fee_selection", "paper_fee_effective_at_utc_ns"}
assert stored_policy_fields.isdisjoint(v2_only_fields)
assert stored_policy_fields | v2_only_fields == {field.name for field in fields(EvaluationPolicy)}
assert all(getattr(policy, name) is None for name in v2_only_fields)
assert all(getattr(case[5], name) is None for name in v2_only_fields)
''').body
    need([ast.dump(n) for n in new_test.body[7:13]] == [ast.dump(n) for n in expected_middle], "R10 exact explicit V1/V2 coverage partition and None oracles")
    normalized_r10 = copy.deepcopy(new_r10_tree)
    normalized_r10.body = [copy.deepcopy(old_test) if isinstance(n, ast.FunctionDef) and n.name == test_name else n for n in normalized_r10.body]
    need(ast.dump(normalized_r10) == ast.dump(old_r10_tree), "R10 entire original module/fixture/helper AST unchanged outside coverage function")
    need(pins[R10_TEST] == "0d1cff5aa08c8bdecc49cfcb52bf2a685a6c632953fdd7ab5d19746dedfc63e0", "exact reviewed R10 test-only candidate bytes")

    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    need(after == before == pins, "all966 bytes AFTER independent audit", [n for n in pins if after[n] != pins[n]])
    need(freeze_path.stat().st_mtime_ns == freeze_mtime_ns and sha(freeze_path.read_bytes()) == args.freeze_sha256,
         "full freeze bytes and independently preserved LastWriteTime held throughout raw audit")
    after_paths = set(filter(None, git("-c", "core.fsmonitor=false", "ls-files", "-z").decode().split("\0"))) | set(NEW_TESTS)
    after_head = git("rev-parse", "HEAD").decode().strip()
    after_origin = git("rev-parse", "origin/main").decode().strip()
    need(after_paths == paths == set(pins) and after_head == after_origin == observed_head == observed_origin,
         "all966 path set and published HEAD/origin held throughout independent audit")
    acceptance = summary["verdict"] == "GREEN" and not summary["findings"] and not errors
    receipt = {
        "schema": "same-r11-independent-combined-fee-risk-source-fullgate-audit-v1", "reviewer": "/root/r11_next_review",
        "scope": "Read/hash/JSON/AST/git metadata only; no product imports, test or fixture execution, rerun, baseline regeneration, ledger/source/test edit.",
        "run": str(run), "head": freeze["head"], "observed_head": observed_head, "observed_origin": observed_origin,
        "source_freeze": {"path": str(freeze_path), "sha256": sha(freeze_bytes), "files": len(pins)},
        "freeze_orchestration_chronology": {"observation_path": str(chronology_path), "observation_sha256": sha(chronology_bytes),
            "recorded_root_host_launch_exception": chronology["root_reported_orchestration_exception"],
            "independently_observed_windows_LastWriteTimeUtc": chronology_freeze["independently_observed_windows_last_write_utc"],
            "independently_observed_windows_LastWriteTime_ns": freeze_mtime_ns,
            "children": child_chronology, "freeze_precedes_every_reported_child_pre_snapshot_UTC": all(
                row["reported_UTC_minus_freeze_LastWriteTime_ns"] > 0 for row in child_chronology.values()) and len(child_chronology) == 3,
            "freeze_before_host_gate_launch_claimed": False,
            "boundary": "Preserved Windows filesystem LastWriteTime compared with raw container software UTC timestamps recorded before snapshots, under the ordinary shared-host UTC clock assumption. No host-process wait barrier or Docker daemon start telemetry is claimed. Source epoch is also checked by all966 exact byte/path pins before/after and all13 focused-to-full protected pins."},
        "all966_source_paths_and_bytes_exact_before_after": before == after == pins and paths == after_paths == set(pins),
        "published_HEAD_origin_exact_before_after": after_head == after_origin == observed_head == observed_origin == freeze["head"],
        "snapshot_extra_ignored_bytes_not_claimed": True, "gate_verdict": summary["verdict"], "gate_findings": summary["findings"],
        "explicit_inspection_expectations": {"verdict": args.expected_verdict, "passed_per_leg": args.expected_passed,
            "failed_per_leg": args.expected_failed, "new_failed_nodes_each_leg": args.expected_new_failure},
        "novel_failures_preserved_not_waived": new_failures,
        "raw_sha256": raws, "new_case_actual_source_AST": cases, "independently_expected_new_cases": expected_cases,
        "new_case_source_skip_or_xfail_exemptions": source_case_exemptions,
        "new_case_coverage_boundary": "Unfiltered full commands, unchanged115 raw skip reasons/counts, exact88 new-source AST cases with no skip/xfail markers, and independently expected23992 passing cases per leg; the gate stores aggregated outcomes, not an individual successful-node list.",
        "independently_expected_passed_each_leg": args.expected_passed,
        "expected_passing_count_derivation": {"accepted_preview_each_leg": 23904, "new_model_cases": 25,
            "new_native_fee_cases": 28, "new_active_risk_reader_cases": 35, "combined_without_novel_failures": 23992},
        "pytest": per_leg, "tools": tools, "ledger_raw_sha256": sha(ledger_bytes),
        "ledger_boundary": {"git_blob_sha256": sha(git_ledger), "local_CRLF_pairs": ledger_bytes.count(b"\r\n"), "local_LF_to_Git_conversion_only": ledger_bytes.replace(b"\r\n", b"\n") == git_ledger, "raw_Git_local_equality_claimed": False, "ledger_edit_or_waiver": False},
        "prior_honest_RED_runs_retained": prior_receipts,
        "focused_actual_GREEN173": {"receipt_sha256": sha(focused_bytes), "freeze_sha256": sha(focused_freeze_bytes),
            "historical_fee_scope_retained_not_relabelled_same_new_source": True,
            "scope_limit": "Original257 risk cases were retained from earlier RED scope; focused173 is the repaired three-ctl run. Only this full gate supplies a single whole-suite run per leg."},
        "fresh_combined_focused_source": {"freeze_path": str(fresh_focused_path), "freeze_sha256": sha(fresh_focused_bytes), "all13_protected_paths_exact_whole_launch": True},
        "getter_independent_source_review_sha256": sha(getter_review_bytes),
        "prior_whole_RED_run4_receipt_sha256": sha(prior_full_bytes),
        "R10_original68_dependency_proof": "Only explicit V1/V2 field coverage partition changed. All original hash/typed/quantized assertions and entire module outside that test remain AST-exact; case/capture/helpers unchanged. No pure68 rerun or regenerated expected outputs.",
        "original68": {"manifest_sha256": sha(manifest_bytes), "completed_execution_receipt_sha256": sha(compat_bytes), "file_count": 68, "contexts": 8,
            "execution_source_deltas_to_full_launch": compat_deltas,
            "limitation": "Reviewer rehashed immutable original68 and retained completed root comparison receipt. Post-feature bytes were computed in RAM; only their hashes/equality were retained. No independent pure-math rerun or final-native-state compatibility claim. Later deltas are disclosed; domain/other risk helpers remain exact and R10 only test-local coverage assertion change is AST-proved."},
        "audit_errors": errors, "evidence_consistent": not errors, "acceptance_eligible": acceptance,
        "conclusion": "Finite configured-fee plus active configured-risk reader full Linux evidence consistent with exact known ledger" if acceptance else "RED/incomplete full evidence retained honestly; no combined slice acceptance",
        "remaining": "This finite configured-model fee component does not complete full69/18P, final admission, complete RiskGate/Portfolio/lifecycle/durability/current exchange tiers, Linux vault, mandatory mail or whole R11."
    }
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(output), "sha256": sha(output.read_bytes()), "verdict": summary["verdict"], "source_files": len(pins), "all966_unchanged": receipt["all966_source_paths_and_bytes_exact_before_after"], "audit_errors": errors, "acceptance_eligible": acceptance}))


if __name__ == "__main__":
    main()
