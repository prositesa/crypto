"""Read completed focused loopback evidence only; no product/test execution."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
RUN = ROOT / ".cache/linux-gate/R11-LOOPBACK-BATCH/run-0001"
TEST = "tests/unit/ctl/test_market_loopback_hub.py"
FREEZE_SHA = "62fcb0f838b011754e6b22f343e63ebcb7e6f69459b889141d22f4b2958c50e7"
TEST_SHA = "b129c43830b30f50927e0f4a72ef8326962b3f21d6764401bf86e5d42078f2ef"
SOURCE_REVIEW_SHA = "7c49377d2cba09a9f57300e330c902dc22a1e0fd89ef365c6fdc2a24eead8eba"
MODULE_PROOF_SHA = "9fed491986a91c3fa06e975d1f7a261658ca137bdfd2955514bc41919c63f972"
PRIOR_REVIEW_SHA = "e6e6124e46f6c8198f99185fe93fb65743dfa548a1262ec0aea847bb9cc5cbc0"
MAIN_TEST = "test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind"
ADDED = {"test_a_watch_update_after_the_first_batch_keeps_the_original_list_echo", "test_a_watch_update_before_the_first_batch_is_subscribed_together"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*arguments):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *arguments], cwd=ROOT)


def raw_failure_lines(text, failure):
    heading = re.compile(r"^_+ (.*?) _+$")
    wanted = "ERROR collecting " + failure["id"] if failure["kind"] == "collect" else failure["id"].split("::")[-1]
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if (m := heading.fullmatch(line)) and m[1] == wanted]
    if len(starts) != 1:
        raise ValueError("one complete raw failure section required:" + wanted)
    start = starts[0] + 1
    end = next((i for i in range(start, len(lines)) if heading.fullmatch(lines[i]) or lines[i].startswith("===")), len(lines))
    errors = [line for line in lines[start:end] if line.startswith("E ")]
    if not errors:
        raise ValueError("complete raw E-lines required")
    normalizers = ((re.compile(r"0x[0-9a-fA-F]+"), "0x?"), (re.compile(r"(?:/scratch|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{}]*"), "<tmp>"), (re.compile(r"\.py:\d+"), ".py:N"), (re.compile(r"\bline \d+"), "line N"), (re.compile(r"\bpid[=: ]+\d+"), "pid=N"))
    result = []
    for line in errors:
        for pattern, replacement in normalizers:
            line = pattern.sub(replacement, line)
        result.append(line.rstrip())
    return result


def main():
    output = HERE / "independent-focused-review-01a15df5-run0001.json"
    if output.exists():
        raise ValueError("new cache receipt required; never overwrite evidence")
    freeze_bytes = (HERE / "focused-before.json").read_bytes()
    if sha(freeze_bytes) != FREEZE_SHA:
        raise ValueError("exact root launch freeze required")
    freeze = json.loads(freeze_bytes)
    pins, memory_pins = freeze["pins"], freeze["shared_memory_pins"]
    errors = []
    def need(condition, label, detail=None):
        if not condition:
            errors.append({"check": label, "detail": detail})
    paths = set(filter(None, git("ls-files", "-z").decode().split("\0")))
    before = {name: sha((ROOT / name).read_bytes()) for name in pins}
    memory_before = {name: sha(Path(name).read_bytes()) for name in memory_pins}
    need(len(pins) == 966 and paths == set(pins) and before == pins, "all966 exact tracked paths and bytes BEFORE audit")
    need(len(memory_pins) == 2 and memory_before == memory_pins, "SAME2 original memory hashes BEFORE audit")
    need(git("rev-parse", "HEAD").decode().strip() == freeze["head"] == freeze["origin"] == git("rev-parse", "origin/main").decode().strip(), "published source HEAD/origin exact")
    need(git("status", "--porcelain").decode().strip() == freeze["status"], "exact launch source status")
    source_bytes = (ROOT / TEST).read_bytes()
    need(sha(source_bytes) == pins[TEST] == TEST_SHA and sha((HERE / "candidates-v1" / TEST).read_bytes()) == TEST_SHA, "actual and cache test exact reviewed b129")
    review_bytes = (HERE / "independent-source-review-01a15df5-v1.json").read_bytes()
    proof_bytes = (HERE / "full-module-proof-v1.json").read_bytes()
    need(sha(review_bytes) == SOURCE_REVIEW_SHA and sha(proof_bytes) == MODULE_PROOF_SHA, "independent source review and full original-module proof retained")
    tree = ast.parse(source_bytes)
    definitions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")}
    need(set(definitions) == {MAIN_TEST, *ADDED} and all(not node.decorator_list for node in definitions.values()), "exact three finite unparametrized whole-module tests")
    exemptions = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr in {"skip", "skipif", "xfail"}]
    need(not exemptions, "no source skip/xfail exemptions", exemptions)
    original_tree = ast.parse(git("show", freeze["head"] + ":" + TEST))
    original_main = next(n for n in original_tree.body if isinstance(n, ast.FunctionDef) and n.name == MAIN_TEST)
    dump = lambda node: ast.dump(node, include_attributes=False)
    changed = [i for i, pair in enumerate(zip(original_main.body, definitions[MAIN_TEST].body, strict=True)) if dump(pair[0]) != dump(pair[1])]
    need(len(changed) == 1, "sole original assertion delta")
    extra_imports = {dump(n) for n in ast.parse("from trader.adapters.binance.stream_names import BinanceStreamCatalog\nfrom trader.marketdata.subscriptions import ControlLedger, ReplyVerdict\nfrom trader_domain.market_ports import ControlReply, ControlReplyKind\nfrom trader_domain.stream_seam import ControlMethod\n").body}
    normalized = copy.deepcopy(tree)
    normalized.body = [n for n in normalized.body if not ((isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in ADDED) or (isinstance(n, (ast.Import, ast.ImportFrom)) and dump(n) in extra_imports))]
    normalized_main = next(n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == MAIN_TEST)
    if len(changed) == 1:
        normalized_main.body[changed[0]] = copy.deepcopy(original_main.body[changed[0]])
    need(dump(normalized) == dump(original_tree), "entire original module AST exact after finite normalization")
    asserts = {"original": sum(isinstance(n, ast.Assert) for n in ast.walk(original_main)), "actual": sum(isinstance(n, ast.Assert) for n in ast.walk(definitions[MAIN_TEST]))}
    need(asserts == {"original": 33, "actual": 33}, "all original33 assertions retained")

    summary_bytes = (RUN / "summary.json").read_bytes()
    log_bytes = (RUN / "pytest-B.log").read_bytes()
    summary, text = json.loads(summary_bytes), log_bytes.decode("utf-8")
    markers = [line.removeprefix("LINUX-GATE-RESULT ") for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    if len(markers) != 1:
        raise ValueError("complete unique result marker required")
    raw = json.loads(markers[0])
    need(summary["head"] == freeze["head"] and summary["label"] == "R11-LOOPBACK-BATCH", "exact focused run identity")
    need(raw["steps"] == summary["steps"] and raw["started_utc"] == summary["started_utc"], "raw/summary complete steps and timestamp exact")
    need(raw["python"] == summary["python"] == "3.14.8" and raw["machine"] == summary["machine"] == "x86_64", "actual Linux Python3.14.8/x86_64")
    need(set(raw["steps"]) == {"snapshot", "install", "pytest-B"}, "ordinary focused step set")
    need(all(raw["steps"][n]["exit"] == 0 for n in ("snapshot", "install")), "snapshot/install success")
    need(raw["steps"]["snapshot"]["skipped"] == 0 and raw["steps"]["snapshot"]["files"] >= 966, "complete966 snapshot minimum")
    install = "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work"
    command = "===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q " + TEST
    need([line for line in text.splitlines() if line.startswith("===== install:")] == [install] and [line for line in text.splitlines() if line.startswith("===== pytest-B:")] == [command], "exact ordinary install and whole-module command without filters")
    step = raw["steps"]["pytest-B"]
    report = step["report"]
    need(step["exit"] == report["exit_status"], "pytest process/report exit agreement")
    failures = []
    for failure in report["failures"]:
        lines = raw_failure_lines(text, failure)
        fingerprint = sha("\n".join(lines).encode("utf-8", errors="backslashreplace"))
        need(fingerprint == failure["fingerprint"] and [line[:400] for line in lines[:80]] == failure["lines"], "complete raw failure reconstruction")
        failures.append({**failure, "full_E_lines": lines, "independent_fingerprint": fingerprint})
    need(report["outcomes"] == {"passed": 3} and report["exit_status"] == 0 and report["deselected"] == 0 and not report["skips"] and not failures, "complete3PASS/zero failure collect skip or deselect", report["outcomes"])
    need("3 passed" in text, "raw terminal3PASS count")

    prior_path = HERE.parent / "stage-a-configured-risk-v1/independent-fullgate-review-01a15df5-run0002-RED.json"
    prior_bytes = prior_path.read_bytes()
    prior = json.loads(prior_bytes)
    need(sha(prior_bytes) == PRIOR_REVIEW_SHA and prior["gate_verdict"] == "RED" and prior["acceptance_eligible"] is False and prior["evidence_consistent"] is True, "prior whole StageA RED retained honestly")
    prior_run = Path(prior["run"])
    need(all(sha((prior_run / n).read_bytes()) == value for n, value in prior["raw_sha256"].items()), "all prior fullRED raw artifacts retained exact")
    prior_count = sum(len(prior["pytest"][leg]["raw_reconstructed_failures"]) for leg in ("A", "B"))
    need(prior_count == 18 and len(prior["novel_failures_preserved_not_waived"]) == 2, "all original16 plus2 novel fullRED fingerprints retained")
    after = {name: sha((ROOT / name).read_bytes()) for name in pins}
    memory_after = {name: sha(Path(name).read_bytes()) for name in memory_pins}
    after_paths = set(filter(None, git("ls-files", "-z").decode().split("\0")))
    need(before == after == pins and paths == after_paths == set(pins), "all966 exact paths/bytes AFTER audit")
    need(memory_before == memory_after == memory_pins, "SAME2 exact original memory hashes AFTER audit")
    need(git("rev-parse", "HEAD").decode().strip() == freeze["head"] == git("rev-parse", "origin/main").decode().strip() and git("status", "--porcelain").decode().strip() == freeze["status"], "published HEAD/origin/source status held after audit")
    acceptance = summary["verdict"] == "GREEN" and not summary["findings"] and not errors
    receipt = {
        "schema": "same-r11-independent-loopback-repair-focused-audit-v1", "reviewer": "/root/fee_source_review",
        "scope": "Stdlib read/hash/JSON/AST/read-only git only; no test/product imports, test rerun, fixture execution, source/docs/memory edit or expected-output regeneration.",
        "run": str(RUN), "head": freeze["head"], "origin": freeze["origin"], "source_freeze_sha256": FREEZE_SHA,
        "source_files": len(pins), "all966_source_bytes_and_paths_exact_before_after": before == after == pins and paths == after_paths == set(pins),
        "shared_memory_pins": memory_pins, "SAME2_exact_before_after": memory_before == memory_after == memory_pins,
        "reviewed_actual_test_sha256": TEST_SHA, "independent_source_review_sha256": SOURCE_REVIEW_SHA,
        "full_original_module_proof_sha256": MODULE_PROOF_SHA, "independent_entire_original_module_AST_normalization_exact": dump(normalized) == dump(original_tree),
        "original_assertion_counts": asserts, "actual_test_definition_names": sorted(definitions), "finite_actual_case_count": len(definitions), "skip_or_xfail_exemptions": exemptions,
        "raw_sha256": {"summary.json": sha(summary_bytes), "pytest-B.log": sha(log_bytes)},
        "runtime": {"python": raw["python"], "machine": raw["machine"]}, "snapshot": raw["steps"]["snapshot"], "extra_ignored_snapshot_bytes_not_claimed": True,
        "command": command, "outcomes": report["outcomes"], "exit_status": report["exit_status"], "deselected": report["deselected"], "skips": report["skips"], "failures": failures,
        "gate_verdict": summary["verdict"], "gate_findings": summary["findings"], "audit_errors": errors, "evidence_consistent": not errors, "focused_acceptance_eligible": acceptance,
        "prior_whole_RED_receipt_sha256": sha(prior_bytes), "prior_fullRED_all_raw_retained_exact": True, "prior_fullRED_complete_failure_fingerprints": prior_count,
        "full_StageA_or_R11_acceptance": "INCOMPLETE. Focused3 does not relabel prior fullRED or accept StageA/R11; later combined unfiltered full gate must independently pass the unchanged original ledger.",
    }
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(output), "sha256": sha(output.read_bytes()), "gate_verdict": summary["verdict"], "focused_acceptance_eligible": acceptance, "all966_exact": receipt["all966_source_bytes_and_paths_exact_before_after"], "SAME2_exact": receipt["SAME2_exact_before_after"], "audit_errors": errors, "outcomes": report["outcomes"]}))


if __name__ == "__main__":
    main()
