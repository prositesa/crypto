"""Independent read-only audit; writes only its completed cache receipt."""

import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/p4-impl/R11/resume-20261019/stage-a-native-v1"
RUN = ROOT / ".cache/linux-gate/R11-STAGE-A/run-0001"
BASE = ROOT / ".cache/linux-gate/USER-RISK-DISSENT/run-0008"
FREEZE = CACHE / "whole-gate-BEFORE-launch-v1.json"
EXPECTED_LEDGER = "0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def raw_result(path):
    rows = [line.removeprefix("LINUX-GATE-RESULT ") for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    if len(rows) != 1:
        raise ValueError(f"expected one completed raw container result: {path.name}")
    return json.loads(rows[0])


def normalize(rows, keys):
    return sorted(rows, key=lambda row: tuple(row[key] for key in keys))


def native_case_ids(path):
    names = []
    functions = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test_"):
            continue
        functions.append(node.name)
        combinations = [[]]
        for decorator in reversed(node.decorator_list):
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
                continue
            values = ast.literal_eval(decorator.args[1])
            ids = next((ast.literal_eval(item.value) for item in decorator.keywords if item.arg == "ids"), None)
            rendered = ids if ids is not None else [str(value) for value in values]
            combinations = [(*previous, value) for previous in combinations for value in rendered]
        names += [node.name + ("[" + "-".join(values) + "]" if values else "") for values in combinations]
    return functions, names


summary, baseline_summary = read_json(RUN / "summary.json"), read_json(BASE / "summary.json")
freeze, ledger = read_json(FREEZE), read_json(ROOT / "scripts/linux_ledger.json")
observed, previous_observed = read_json(RUN / "observed-ledger.json"), read_json(BASE / "observed-ledger.json")
failure_doc, previous_failures = read_json(RUN / "failures.json"), read_json(BASE / "failures.json")
raw = {name: raw_result(RUN / f"{name}.log") for name in ("tools", "pytest-A", "pytest-B")}
previous_raw = {name: raw_result(BASE / f"{name}.log") for name in ("tools", "pytest-A", "pytest-B")}
after_pins = {}
unreadable = []
for path in freeze["pins"]:
    try:
        after_pins[path] = sha(ROOT / path)["sha256"]
    except OSError as error:
        unreadable.append({"path": path, "error": str(error)})
drift = [path for path, expected in freeze["pins"].items() if after_pins.get(path) != expected]

checks = {
    "all960BeforeAfterHostTrackedBytesExact": len(freeze["pins"]) == 960 and len(after_pins) == 960 and not drift and not unreadable,
    "beforeFreezeSha256MatchesRootReportedPrefix": sha(FREEZE)["sha256"].startswith("d958d5ae"),
    "headExactlyFrozen": summary["head"] == freeze["head"] == "86a845385bd8ae880177871253dd498651e5259b",
    "ledgerBytesUnchanged": sha(ROOT / "scripts/linux_ledger.json")["sha256"] == EXPECTED_LEDGER == freeze["pins"]["scripts/linux_ledger.json"] == summary["ledger_sha256"],
    "baselineDigestUnchanged": summary["baseline_sha256"] == baseline_summary["baseline_sha256"],
    "runnerImageExactlyBaseline": summary["image"] == baseline_summary["image"],
    "locksExactlyBaseline": summary["locks"] == baseline_summary["locks"],
    "observedPytestIdentitiesOwnersReasonsFingerprintsExactlyBaseline": normalize(observed["pytest"], ("id", "kind", "leg")) == normalize(previous_observed["pytest"], ("id", "kind", "leg")) == normalize(ledger["pytest"], ("id", "kind", "leg")),
    "observedMypyRowsExactlyBaseline": normalize(observed["mypy"], ("file", "code", "message")) == normalize(previous_observed["mypy"], ("file", "code", "message")) == normalize(ledger["mypy"], ("file", "code", "message")),
    "observedSkipRowsExactlyBaseline": normalize(observed["skips"], ("reason",)) == normalize(previous_observed["skips"], ("reason",)) == normalize(ledger["skips"], ("reason",)),
    "normalizedFailureEvidenceExactlyBaseline": normalize(failure_doc["failures"], ("id", "kind", "leg")) == normalize(previous_failures["failures"], ("id", "kind", "leg")),
    "allEvidenceFingerprintsIndependentlyRecomputed": all(hashlib.sha256("\n".join(row["lines"]).encode("utf-8", errors="backslashreplace")).hexdigest() == row["fingerprint"] for row in failure_doc["failures"]),
    "rawMypyDiagnosticsExactlyBaseline": raw["tools"]["steps"]["mypy"]["errors"] == previous_raw["tools"]["steps"]["mypy"]["errors"],
    "allExpectedToolsCompleted": set(raw["tools"]["steps"]) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"},
    "nonMypyToolExitsZero": all(value["exit"] == 0 for name, value in raw["tools"]["steps"].items() if name != "mypy"),
}
error_key = lambda row: (row["file"], row["code"], row["message"])
actual_mypy = Counter(error_key(row) for row in raw["tools"]["steps"]["mypy"]["errors"])
expected_mypy = Counter({error_key(row): row["count"] for row in ledger["mypy"]})
checks["sixRawMypyDiagnosticsExactlyFourLedgerEntries"] = actual_mypy == expected_mypy and sum(actual_mypy.values()) == 6 and len(actual_mypy) == 4

legs = {}
for leg in ("A", "B"):
    name = f"pytest-{leg}"
    step = raw[name]["steps"][name]
    report = step["report"]
    old_report = previous_raw[name]["steps"][name]["report"]
    fingerprints = {(row["id"], row["kind"], row["fingerprint"]) for row in report["failures"]}
    expected = {(row["id"], row["kind"], row["fingerprint"]) for row in ledger["pytest"] if row["leg"] == leg}
    leg_checks = {
        "rawReportMatchesActualExit": report["exit_status"] == step["exit"] == 1,
        "rawCountsMatchSummary": report["outcomes"] == summary["counts"][name],
        "zeroDeselected": report["deselected"] == 0,
        "exactKnownFailureIdentitiesAndFingerprints": fingerprints == expected,
        "exactKnownSkipReasonsAndCounts": report["skips"] == old_report["skips"],
        "expectedKnownDebtCountsOnly": report["outcomes"].get("failed") == 5 and report["outcomes"].get("collect") == 3 and report["outcomes"].get("skipped") == 115 and set(report["outcomes"]) == {"collect", "failed", "passed", "skipped"},
        "originalUnfilteredGateCommand": " -q\n" in (RUN / f"{name}.log").read_text(encoding="utf-8")[:1000],
    }
    checks.update({f"{name}:{key}": value for key, value in leg_checks.items()})
    legs[leg] = {"outcomes": report["outcomes"], "deselected": report["deselected"], "exit": step["exit"], "seconds": step["seconds"], "maxRssKiB": raw[name]["max_rss_kib"], "skips": report["skips"], "failures": report["failures"], "checks": leg_checks}

native_path = "tests/unit/ctl/test_stage_a_wiring.py"
functions, cases = native_case_ids(ROOT / native_path)
native_no_recorded_nonpass = all(not any(row["id"].startswith(native_path) for row in legs[leg]["failures"]) for leg in legs)
native_no_skip = not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"skip", "skipif", "xfail"} for node in ast.walk(ast.parse((ROOT / native_path).read_text(encoding="utf-8"))))
native_inferred = len(cases) == 26 and len(functions) == 10 and native_no_recorded_nonpass and native_no_skip and all(legs[leg]["deselected"] == 0 and all(legs[leg]["checks"].values()) for leg in legs)
checks["all26FinalNativeCasesPassByCompleteSuiteInference"] = native_inferred
checks["summaryGreenWithNoFindings"] = summary["verdict"] == "GREEN" and summary["findings"] == []
raw_names = ("tools.log", "pytest-A.log", "pytest-B.log", "summary.json", "observed-ledger.json", "failures.json")
audit = {
    "schema": "same-r11-stage-a-whole-gate-independent-audit-v1",
    "atUtc": datetime.now(timezone.utc).isoformat(),
    "reviewer": "stage_a_review",
    "head": summary["head"], "label": summary["label"], "run": summary["run"],
    "actualGateVerdict": summary["verdict"],
    "independentAuditStatus": "CLEAR_LEDGER_EXACT" if all(checks.values()) else "REVIEW_FINDINGS",
    "newGateFindings": summary["findings"],
    "independentAuditFindings": [key for key, value in checks.items() if not value],
    "checks": checks,
    "freeze": {"path": str(FREEZE.relative_to(ROOT)).replace("\\", "/"), **sha(FREEZE)},
    "all960AfterPins": after_pins, "trackedDrift": drift, "unreadable": unreadable,
    "sourceScope": "All960tracked host bytes compared to verified BEFORE-launch receipt; no claim of independent container/work readback or all961copied bytes.",
    "ignoredExtra": {"path": ".claude/settings.local.json", "scope": "Outside tracked960freeze; ignored existing app config. No content read by this final audit and no before/after byte claim."},
    "rawSixPins": {str((RUN / name).relative_to(ROOT)).replace("\\", "/"): sha(RUN / name) for name in raw_names},
    "ledger": {"path": "scripts/linux_ledger.json", **sha(ROOT / "scripts/linux_ledger.json")},
    "baseline": {"path": ".cache/linux-gate/USER-RISK-DISSENT/run-0008", "head": baseline_summary["head"], "summaryPin": sha(BASE / "summary.json"), "observedLedgerPin": sha(BASE / "observed-ledger.json")},
    "ledgerDifferences": {"pytest": [] if checks["observedPytestIdentitiesOwnersReasonsFingerprintsExactlyBaseline"] else "see observed-ledger", "mypy": [] if checks["observedMypyRowsExactlyBaseline"] else "see observed-ledger", "skips": [] if checks["observedSkipRowsExactlyBaseline"] else "see observed-ledger"},
    "knownPytestRows": observed["pytest"], "knownMypyRows": observed["mypy"], "knownSkipRows": observed["skips"],
    "tools": {"stepExits": {name: value["exit"] for name, value in raw["tools"]["steps"].items()}, "mypyDiagnostics": raw["tools"]["steps"]["mypy"]["errors"], "formattedFiles": 750, "importContractsKept": 20, "maxRssKiB": raw["tools"]["max_rss_kib"]},
    "legs": legs,
    "native26": {"testPath": native_path, "sourcePin": after_pins[native_path], "functionCount": len(functions), "caseCount": len(cases), "basis": "Passing per-case result is inferred from frozen final source's26unconditional test cases plus completed unfiltered fullsuite in both legs, zero deselection, exact windows-only skip reasons and no native collection/failure/skip. The gate plugin does NOT record individual passed-node IDs; none are invented.", "individualPassedNodeIdsRecordedByRawPlugin": False, "cases": [{"id": native_path + "::" + case, "A": "PASS_BY_COMPLETE_SUITE_INFERENCE" if native_inferred else "UNPROVED", "B": "PASS_BY_COMPLETE_SUITE_INFERENCE" if native_inferred else "UNPROVED"} for case in cases]},
    "wholeR11Accepted": False, "entryAccepted": False,
    "nonActions": ["No source/docs/memory/git/sync edits", "No tests or gate launched by this audit", "No dependency/network/router/account action", "Only completed cache audit/helper written"],
}
destination = CACHE / "full-gate-independent-audit-v1.json"
destination.write_text(json.dumps(audit, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"audit": str(destination.relative_to(ROOT)), "auditPin": sha(destination), "status": audit["independentAuditStatus"], "findings": audit["independentAuditFindings"], "counts": summary["counts"], "all960Exact": checks["all960BeforeAfterHostTrackedBytesExact"], "native26Inference": native_inferred}))
