"""Root-approved named LR-10 crp3 mutants; compile/read is not execution.

One fixed case per invocation. Root supplies actual completed-positive pins; no source head,
test count, control result or archive digest is inferred. Only the intended TRUE-vs-FALSE
assertion permits cleanup; unexpected results/errors retain source. Model/runtime/caller/native/
full-catalogue/whole-phase scope remains OPEN. No retries or downloads.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import traceback
import zipfile
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
STAGING = CANON / ".claude/worktrees/p10-l0-current-e4de"
MODULE = 'src/trader_domain/rule_specs.py'
TEST = 'tests/unit/rules/test_crp3_rule_spec.py'
CONTROL_LABEL = "DIAG-P10-CRP3-RULE-XB"
CONTROLLER_INPUT = {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p10-resume-20261201\\run_surge_params_bounds_mutation.py', 'sha256': '5431ccc37016d779f3b3be89236dba1bdae541a38f3a9969060afdcaf857b1a8'}
POSITIVE_CONTROLLER_INPUT = {'path': 'C:\\Users\\NSDAA\\.codex\\worktrees\\e4de\\CRYPTO\\.cache\\p10-crp3-run\\run_crp3_rule_diagnostic.py', 'sha256': '461e9412cb2b71eb0bd5a6ad2252944a659bc7263270af0f786e3faabdd0a191'}
CASES = {'margin-dropped': {'label': 'MUT-P10-CRP3-MARGIN-DROPPED-XB', 'branch': 'codex/p10-crp3-margin-dropped-mutant-e4de', 'source_dir': 'crp3-margin-dropped-mutant-source', 'result_file': 'margin-dropped-mutation.json', 'test_name': 'test_s5_up_does_not_replace_the_own_margin_condition', 'assertion': 'rule(version()).evaluate_closed_bar(data, moment) is Tri.FALSE', 'edits': [('        threshold = prior_high + self.k_f * primitives.classes.atr_ref', '        threshold = prior_high')], 'numstat': 1, 'mutation_id': 'LR-10/2(a): crp3 margin dropped', 'basis': 'close101.4 is above plainhigh101 but below101+.25*2 margin; expected TRUE-vs-FALSE at the existing named assertion.'}, 's5-only': {'label': 'MUT-P10-CRP3-S5-ONLY-XB', 'branch': 'codex/p10-crp3-s5-only-mutant-e4de', 'source_dir': 'crp3-s5-only-mutant-source', 'result_file': 's5-only-mutation.json', 'test_name': 'test_n55_reads_the_older_channel_high_even_when_s5_is_up', 'assertion': "rule(version(n='55', k_f='0')).evaluate_closed_bar(data, moment) is Tri.FALSE", 'edits': [('from trader_domain.scan_features import bar_primitives', 'from trader_domain.scan_features import bar_primitives, donchian_break'), ('from trader_domain.scan_vocab import BarState', 'from trader_domain.scan_vocab import BarState, DonchianToken'), ('        return Tri.TRUE if Fraction(evaluated.close) > threshold else Tri.FALSE', '        return Tri.TRUE if donchian_break(bars, self.timeframe, evaluated_open_ms) is DonchianToken.UP else Tri.FALSE')], 'numstat': 3, 'mutation_id': 'LR-10/2(a): crp3 reads S5 only', 'basis': 'n55 contains olderhigh110 outside S5last20; close102/k_f0 must remainFALSE, not S5UP-derivedTRUE.'}}
ASSERTION_STARTS = ("E   AssertionError: assert <Tri.TRUE: 'TRUE'> is <Tri.FALSE: 'FALSE'>", "E   assert <Tri.TRUE: 'TRUE'> is <Tri.FALSE: 'FALSE'>")
OPEN = "Only the named crp3 clause is under mutation. Model/runtime/caller activation, native PAPER/recovery, other filters/full catalogue and whole-phase acceptance remain OPEN."


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def hex_arg(length: int):
    def parse(value: str) -> str:
        if re.fullmatch(r"[0-9a-f]{" + str(length) + r"}", value) is None:
            raise argparse.ArgumentTypeError(f"expected {length} lowercase hex characters")
        return value
    return parse


def positive_count(value: str) -> int:
    if re.fullmatch(r"[1-9][0-9]*", value) is None:
        raise argparse.ArgumentTypeError("expected actual positive passed-test count")
    return int(value)


def options() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=tuple(CASES))
    parser.add_argument("--parent", required=True, type=Path)
    parser.add_argument("--head", required=True, type=hex_arg(40))
    parser.add_argument("--tree", required=True, type=hex_arg(40))
    parser.add_argument("--control-result-sha256", required=True, type=hex_arg(64))
    parser.add_argument("--control-archive-sha256", required=True, type=hex_arg(64))
    parser.add_argument("--test-sha256", required=True, type=hex_arg(64))
    parser.add_argument("--control-passed", required=True, type=positive_count)
    return parser.parse_args()


def main() -> int:
    args = options()
    canon, parent = CANON.resolve(strict=True), args.parent.resolve(strict=True)
    require(parent.is_relative_to(canon / ".cache/integration/p10-resume-20261201"), "positive parent escaped owned P10 integration namespace")
    mutation_case = CASES[args.case]
    HEAD, TREE = args.head, args.tree
    CONTROL_SHA, CONTROL_ARCHIVE_SHA = args.control_result_sha256, args.control_archive_sha256
    TEST_SHA = args.test_sha256
    LABEL, BRANCH = mutation_case["label"], mutation_case["branch"]
    NODE = TEST + "::" + mutation_case["test_name"]
    EXPECTED_NODES = (NODE,)
    source = parent / mutation_case["source_dir"]
    require(source.resolve() == parent / mutation_case["source_dir"] and source.resolve().is_relative_to(canon), "exact owned mutation path escaped parent")
    spec = importlib.util.spec_from_file_location("p10_runtime_mutation_official_qualify", canon / "_wf/claude-85437152/qualify.py")
    require(spec is not None and spec.loader is not None, "official qualify unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    control_path = parent / "results.json"
    control_raw = control_path.read_bytes()
    require(hashlib.sha256(control_raw).hexdigest() == CONTROL_SHA, "actual root-pinned crp3 control result bytes differ")
    control = json.loads(control_raw)
    require(control["status"] == "TERMINAL" and control["exit"] == 0 and control["verdict"] == "GREEN" and control["worktree_removed"] is True, "actual control must finish successfully including cleanup first")
    require(control["head"] == HEAD and control["tree"] == TREE and control["source_identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and q.receipt.unchanged(control["before"], control["after"]), "control crp3 identity differs")
    require(control["label"] == CONTROL_LABEL and control["selected_scope"] == [TEST] and control["outcomes"] == {"passed": args.control_passed} and not control["failures"] and not control["skips"] and control["deselected"] == 0 and control["archive_crc_and_source_bytes_verified"] is True, "actual root-pinned passed whole-file control/archive is not proven")
    archive = Path(control["archive"])
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == control["archive_sha256"] == CONTROL_ARCHIVE_SHA, "actual control archive digest differs")
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None, "actual control archive CRC differs")
        summaries = [name for name in saved.namelist() if name.startswith("linux-gate/") and name.endswith("/summary.json")]
        require(len(summaries) == 1, "one actual control summary required")
        prior = json.loads(saved.read(summaries[0]))
        require(prior["head"] == HEAD and prior["verdict"] == "GREEN" and prior["steps"]["pytest-B"]["report"]["outcomes"] == control["outcomes"], "control summary disagrees")
    result_path = parent / mutation_case["result_file"]
    output = canon / ".cache/integration/diagnostics" / LABEL
    for candidate in (source, result_path, output, canon / ".cache/integration/run-logs" / (LABEL + ".zip")):
        require(not q.receipt.present(candidate), "existing mutation source/evidence retained: " + str(candidate))
    require(q.receipt.git(canon, "show-ref", "--verify", "--quiet", "refs/heads/" + BRANCH, check=False).returncode == 1, "mutation control branch already exists; do not replace")
    record = {
        "schema": "p10-crp3-named-mutation/1", "controller_input": CONTROLLER_INPUT,
        "positive_controller_input": POSITIVE_CONTROLLER_INPUT, "status": "PREPARING",
        "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "label": LABEL, "selector": NODE,
        "source": str(source), "branch": BRANCH,
        "control": {"path": str(control_path), "sha256": hashlib.sha256(control_raw).hexdigest(),
                    "head": HEAD, "tree": TREE, "archive_sha256": control["archive_sha256"],
                    "outcomes": control["outcomes"], "pinned_passed": args.control_passed,
                    "case_basis": mutation_case["basis"], "review_association": control["review_association"]},
        "test_sha256_unchanged": TEST_SHA, "worktree_removed": False,
        "mutation_id": mutation_case["mutation_id"], "subject_scope": "crp3 own channel/margin clause only",
        "whole_rule_catalogue_accepted": False, "known_open": OPEN,
    }
    removed = False
    try:
        q.receipt.write_json(result_path, record)
        q.receipt.git(canon, "worktree", "add", "-b", BRANCH, str(source), HEAD)
        clean = q.receipt.ident(source)
        require(clean["head"] == HEAD and clean["tree"] == TREE and not clean["status_porcelain"] and q.common_dir(source) == q.common_dir(canon), "new mutation source/control identity differs")
        test_raw = (source / TEST).read_bytes()
        require(hashlib.sha256(test_raw).hexdigest() == TEST_SHA, "killing test differs from control")
        test_tree = ast.parse(test_raw, filename=TEST)
        case = next(node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name == NODE.split("::")[1])
        assertions = [node for node in ast.walk(case) if isinstance(node, ast.Assert) and ast.unparse(node.test) == mutation_case["assertion"]]
        require(len(assertions) == 1, "named case must contain its exact intended Tri.FALSE assertion")
        assertion_line = assertions[0].lineno
        module = source / MODULE
        original = module.read_bytes()
        changed = original
        for old, new in mutation_case["edits"]:
            require(changed.count(old.encode()) == 1, "one exact declared mutation site required")
            changed = changed.replace(old.encode(), new.encode(), 1)
        compile(changed, MODULE, "exec")  # Syntax only; never execute the product on Windows.
        ast.parse(test_raw, filename=TEST)
        module.write_bytes(changed)
        require(q.receipt.git(source, "diff", "--name-only").stdout.splitlines() == [MODULE] and q.receipt.git(source, "diff", "--numstat").stdout.strip() == str(mutation_case["numstat"]) + "\t" + str(mutation_case["numstat"]) + "\t" + MODULE, "mutation must contain only its declared module edits/numstat")
        q.receipt.git(source, "diff", "--check")
        q.receipt.git(source, "add", "--", MODULE)
        q.receipt.git(source, "commit", "-m", "test(p10): exercise " + args.case + " named crp3 mutant")
        mutant = q.receipt.git(source, "rev-parse", "HEAD").stdout.strip()
        require(q.receipt.git(source, "rev-parse", "HEAD^").stdout.strip() == HEAD, "mutant parent differs from actual control")
        q.receipt.git(source, "checkout", "--detach", mutant)
        before = q.receipt.ident(source)
        require(before["detached"] and not before["status_porcelain"] and hashlib.sha256((source / TEST).read_bytes()).hexdigest() == TEST_SHA, "mutant must be detached clean with unchanged killing test")
        record.update(status="DIAGNOSTIC_RUNNING", head=mutant, tree=before["tree"], before=before, source_before_sha256=hashlib.sha256(original).hexdigest(), source_after_sha256=hashlib.sha256(changed).hexdigest(), exact_edits=[{"before": old, "after": new} for old, new in mutation_case["edits"]], expected_assertion_line=assertion_line, expected_failure_nodes=list(EXPECTED_NODES), expected_assertion_source=mutation_case["assertion"], expected_assertion_spellings=list(ASSERTION_STARTS), expected_remaining_rows="One unchanged existing named test selected; no fixture/test/golden edits")
        q.receipt.write_json(result_path, record)
        code = q.main([str(source), LABEL, "--leg", "B", "--target", "x86", "--diagnostic", "--", NODE])  # Exactly once.
        diagnostic = json.loads((output / "diagnostic.json").read_bytes())
        process = json.loads((output / "diagnostic.process.json").read_bytes())
        require(process.get("terminal") is True and process.get("exit") == diagnostic.get("exit") == code and diagnostic.get("head") == diagnostic.get("head_after") == mutant, "actual mutant terminal process/source differs")
        summaries = list((source / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
        require(len(summaries) == 1, "one actual mutant summary required")
        summary_raw = summaries[0].read_bytes()
        summary = json.loads(summary_raw)
        report = summary["steps"]["pytest-B"]["report"]
        after = q.receipt.ident(source)
        require(q.receipt.unchanged(before, after) and not after["status_porcelain"] and summary["head"] == mutant and summary["label"] == LABEL, "actual mutant source identity changed; preserve")
        failures = report["failures"]
        log_path = summaries[0].with_name("pytest-B.log")
        log_raw = log_path.read_bytes()
        location_variants = (
            f"{TEST}:{assertion_line}: in {NODE.split('::')[1]}",
            f"{TEST}:{assertion_line}: AssertionError",
        )
        actual_location = next((line for line in location_variants if line in log_raw.decode("utf-8")), None)
        causal_assertion = (
            len(failures) == 1 and failures[0]["id"] == NODE and failures[0]["kind"] == "failed"
            and bool(failures[0]["lines"]) and failures[0]["lines"][0] in ASSERTION_STARTS
            and actual_location is not None
        )
        expected = (
            code == report["exit_status"] == 1 and summary["verdict"] == "RED"
            and report["outcomes"] == {"failed": 1} and not report["skips"]
            and report["deselected"] == 0 and causal_assertion
        )
        record.update(status="EXPECTED_KILL_OBSERVED" if expected else "UNEXPECTED_RESULT_SOURCE_RETAINED", after=after, source_identity="PROVEN_CLEAN_AND_UNCHANGED", actual_exit=code, outcomes=report["outcomes"], failures=failures, skips=report["skips"], deselected=report["deselected"], actual_failure_fingerprints=[row["fingerprint"] for row in failures], raw_log_sha256=hashlib.sha256(log_raw).hexdigest(), actual_assertion_location=actual_location, machine=summary["machine"], python=summary["python"], max_rss_kib=summary["max_rss_kib"])
        q.receipt.write_json(output / "mutation-association.json", record)
        archive, digest = q.archive_logs(output, source, LABEL)
        with zipfile.ZipFile(archive) as saved:
            require(saved.testzip() is None, "independent mutant archive CRC failed")
            prefix = "linux-gate/" + summaries[0].parent.relative_to(source / ".cache/linux-gate" / LABEL).as_posix() + "/"
            require(saved.read(prefix + "summary.json") == summary_raw and saved.read(prefix + "pytest-B.log") == log_raw, "independent mutant actual-log readback differs")
            member_hashes = {name: hashlib.sha256(saved.read(name)).hexdigest() for name in saved.namelist()}
        require(hashlib.sha256(archive.read_bytes()).hexdigest() == digest, "mutant archive digest changed")
        record.update(archive=str(archive), archive_sha256=digest, archive_crc_and_source_bytes_verified=True, archive_member_sha256=member_hashes, expected_failure_fingerprints=[row["fingerprint"] for row in failures] if expected else [])
        q.receipt.write_json(result_path, record)
        if not expected:
            print(json.dumps(record), flush=True)
            return 3
        require(source.resolve() == parent / mutation_case["source_dir"] and source.resolve().is_relative_to(canon), "exact absolute cleanup target differs")
        q.cleanup(source, parent, STAGING.resolve(strict=True), before)
        removed = True
        require(not q.receipt.present(source) and q.receipt.git(canon, "rev-parse", "refs/heads/" + BRANCH).stdout.strip() == mutant, "owned cleanup or retained mutant commit not proven")
        record.update(status="KILLED_EXPECTED_ASSERTION_ARCHIVED_CLEANED", worktree_removed=True, cleanup_method="official qualify.cleanup", retained_commit_ref="refs/heads/" + BRANCH)
        q.receipt.write_json(result_path, record)
        print(json.dumps({"status": record["status"], "actual_mutant_exit": code, "head": mutant, "tree": before["tree"], "fingerprints": record["expected_failure_fingerprints"], "archive_sha256": digest, "results": str(result_path), "results_sha256": hashlib.sha256(result_path.read_bytes()).hexdigest()}), flush=True)
        return 0
    except BaseException as error:
        record.update(status="ERROR_SOURCE_PRESERVED", error=f"{type(error).__name__}: {error}", worktree_removed=removed)
        try:
            q.receipt.write_json(result_path, record)
        except BaseException as persistence_error:
            error.add_note(f"mutation result persistence also failed: {persistence_error}")
        raise


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(3)
