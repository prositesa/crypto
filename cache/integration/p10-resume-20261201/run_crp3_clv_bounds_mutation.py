"""Prepared M10-50 CRP3 clv_min selected-value bounds/grid mutant; compile/read is not execution.

Requires an actual completed51-pass eleven-function CLV control. This is one named new
selected-value caller subject, not a campaign, complete RuleCatalogue or phase acceptance.
The control result/archive pins remain zero64 until Root binds actual passing evidence.
No retries, model/dependency acquisition, product execution on Windows, native acceptance
or whole-phase qualification is authorized by this preparation."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import traceback
import zipfile
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
STAGING = CANON / ".claude/worktrees/p10-l0-current-e4de"
PARENT = CANON / ".cache/integration/p10-resume-20261201/crp3-clv"
HEAD = '830ea074cee382c76241d82b940543e2b5e8b261'
TREE = '55d120d12cadb36118f2916574448b735bcd5bb3'
LABEL = 'MUT-P10-M10-50-CRP3-CLV-BOUNDS-XB'
BRANCH = 'codex/p10-crp3-clv-bounds-mutant-e4de'
MODULE = 'src/trader_domain/rule_specs.py'
TEST = 'tests/unit/rules/test_crp3_rule_spec.py'
NODE = TEST + "::test_crp3_clv_selected_bounds_and_grid_use_the_shared_spec"
CASES = ('0.3', '0.9', '0.65')
EXPECTED_NODES = tuple(NODE + f"[{value}]" for value in CASES)
TEST_SHA = '278e76dc5eba57d8120ae05764de40116b36c9e331271dfa85afc04b5197f642'
CONTROL_SHA = 'c393178e516f7b8d8997cb44691e1e3e5485c35965d76c7dc61fea24e7dd901c'
CONTROL_ARCHIVE_SHA = 'c2ca77d95fc87d5f465fc7a371207294a8bb0a1d0c469f871e251265dc19540f'
OLD = '        if not registration.contains(values[CLV_MIN]):'
NEW = '        if False:'


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    canon, parent = CANON.resolve(strict=True), PARENT.resolve(strict=True)
    source = parent / "clv-bounds-mutant-source"
    require(source.resolve() == parent / "clv-bounds-mutant-source" and source.resolve().is_relative_to(canon), "exact owned mutation path escaped parent")
    spec = importlib.util.spec_from_file_location("p10_runtime_mutation_official_qualify", canon / "_wf/claude-85437152/qualify.py")
    require(spec is not None and spec.loader is not None, "official qualify unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    control_path = parent / "results.json"
    control_raw = control_path.read_bytes()
    require(hashlib.sha256(control_raw).hexdigest() == CONTROL_SHA, "actual crp3 control result bytes differ")
    control = json.loads(control_raw)
    require(control["status"] == "TERMINAL" and control["exit"] == 0 and control["verdict"] == "GREEN" and control["worktree_removed"] is True, "actual control must finish successfully including cleanup first")
    require(control["head"] == HEAD and control["tree"] == TREE and control["source_identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and q.receipt.unchanged(control["before"], control["after"]), "control crp3 identity differs")
    require(control["label"] == 'DIAG-P10-CRP3-CLV-XB' and control["selected_scope"] == ['tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_registration_is_the_approved_numeric_table', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_selected_threshold_is_inclusive_on_each_setup_frame', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_uses_raw_two_thirds_not_gap_adjusted_three_quarters', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_zero_range_is_unknown_even_when_clv_tr_exists', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_a_permitted_learning_step_changes_the_same_raw_condition', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_future_bars_do_not_change_the_selected_bar', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_unavailable_or_foreign_setup_data_is_unknown', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_supplier_availability_is_not_a_new_fifty_bar_entry_gate', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_selected_bounds_and_grid_use_the_shared_spec', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_requires_its_selected_value_only_when_requested', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_clv_a_different_registration_is_not_the_approved_table'] and control["outcomes"] == {'passed': 51} and not control["failures"] and not control["skips"] and control["deselected"] == 0 and control["archive_crc_and_source_bytes_verified"] is True, 'actual51-pass eleven-function CLV control/archive is not proven')
    archive = Path(control["archive"])
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == control["archive_sha256"] == CONTROL_ARCHIVE_SHA, "actual control archive digest differs")
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None, "actual control archive CRC differs")
        summaries = [name for name in saved.namelist() if name.startswith("linux-gate/") and name.endswith("/summary.json")]
        require(len(summaries) == 1, "one actual control summary required")
        prior = json.loads(saved.read(summaries[0]))
        require(prior["head"] == HEAD and prior["verdict"] == "GREEN" and prior["steps"]["pytest-B"]["report"]["outcomes"] == control["outcomes"], "control summary disagrees")
    result_path = parent / 'm10-50-clv-bounds-mutation.json'
    output = canon / ".cache/integration/diagnostics" / LABEL
    for candidate in (source, result_path, output, canon / ".cache/integration/run-logs" / (LABEL + ".zip")):
        require(not q.receipt.present(candidate), "existing mutation source/evidence retained: " + str(candidate))
    require(q.receipt.git(canon, "show-ref", "--verify", "--quiet", "refs/heads/" + BRANCH, check=False).returncode == 1, "mutation control branch already exists; do not replace")
    record = {"schema": 'p10-m10-50-crp3-clv-bounds-mutation/1', "controller_input": {'path': 'C:/Users/NSDAA/CRYPTO/.cache/integration/p10-resume-20261201/run_crp3_volume_bounds_mutation.py', 'sha256': 'dce6fcf70c32b9f7e66ccc6cb699f89d37551ffe41f269462a470851762c9ea8', 'authority': 'Root-approved exactdce6 volume mutation lifecycle, derived only for the new selected clv_min caller and eleven-function51-case control; no execution evidence.'}, "status": "PREPARING", "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "label": LABEL, "selector": NODE, "source": str(source), "branch": BRANCH, "control": {"path": str(control_path), "sha256": hashlib.sha256(control_raw).hexdigest(), "head": HEAD, "tree": TREE, "archive_sha256": control["archive_sha256"], "outcomes": control["outcomes"], "case_basis": 'Three existing clv_min bounds/grid controls in the identical51-pass eleven-function CLV control; only this new selected-value contains refusal is disabled. Approved registration, n/k_f, rv/lineage/side, Candle constructors and the public bar supplier remain; no whole RuleCatalogue acceptance.', "review_association": control["review_association"]}, "test_sha256_unchanged": TEST_SHA, "worktree_removed": False, "mutation_id": "M10-50", "subject_scope": 'New crp3 clv_min selected-value bounds/grid caller only; raw CLV clause, model/runtime/native/full RuleCatalogue and phase scope remain OPEN', "whole_rule_catalogue_accepted": False}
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
        assertions = [node for node in ast.walk(case) if isinstance(node, ast.With) and len(node.items) == 1 and ast.unparse(node.items[0].context_expr) == "pytest.raises(ValueError, match='bounds or grid')"]
        require(len(assertions) == 1, "named killing case must contain its expected registered-value bounds/grid refusal")
        assertion_line = assertions[0].lineno
        parametrization = next(node for node in case.decorator_list if isinstance(node, ast.Call) and ast.unparse(node.func) == "pytest.mark.parametrize")
        require(len(parametrization.args) == 2 and ast.literal_eval(parametrization.args[0]) == 'clv_min' and isinstance(parametrization.args[1], ast.List) and not parametrization.keywords, 'existing three-string clv_min parametrization differs')
        require(tuple(ast.literal_eval(parametrization.args[1])) == CASES, 'existing clv_min bounds and grid vectors differ')
        module = source / MODULE
        original = module.read_bytes()
        require(original.count(OLD.encode()) == 1, "one planned mutation site required")
        changed = original.replace(OLD.encode(), NEW.encode())
        compile(changed, MODULE, "exec")  # Syntax only; never execute the product on Windows.
        ast.parse(test_raw, filename=TEST)
        module.write_bytes(changed)
        require(q.receipt.git(source, "diff", "--name-only").stdout.splitlines() == [MODULE] and q.receipt.git(source, "diff", "--numstat").stdout.strip() == "1\t1\t" + MODULE, "mutation must have only its single intended tracked hunk")
        q.receipt.git(source, "diff", "--check")
        q.receipt.git(source, "add", "--", MODULE)
        q.receipt.git(source, "commit", "-m", 'test(p10): exercise M10-50 crp3 clv_min value bounds-grid mutant')
        mutant = q.receipt.git(source, "rev-parse", "HEAD").stdout.strip()
        require(q.receipt.git(source, "rev-parse", "HEAD^").stdout.strip() == HEAD, "mutant parent differs from actual control")
        q.receipt.git(source, "checkout", "--detach", mutant)
        before = q.receipt.ident(source)
        require(before["detached"] and not before["status_porcelain"] and hashlib.sha256((source / TEST).read_bytes()).hexdigest() == TEST_SHA, "mutant must be detached clean with unchanged killing test")
        record.update(status="DIAGNOSTIC_RUNNING", head=mutant, tree=before["tree"], before=before, source_before_sha256=hashlib.sha256(original).hexdigest(), source_after_sha256=hashlib.sha256(changed).hexdigest(), exact_edit={"before": OLD, "after": NEW}, expected_assertion_line=assertion_line, expected_failure_nodes=list(EXPECTED_NODES), expected_remaining_rows='Only the three existing positive out-of-range/off-grid clv_min rows are selected; the raw CLV comparison returns a Tri without that refusal when the new contains call alone is disabled.')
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
        expected = (code == report["exit_status"] == 1 and summary["verdict"] == "RED" and report["outcomes"] == {"failed": 3} and not report["skips"] and report["deselected"] == 0 and len(failures) == 3 and {row["id"] for row in failures} == set(EXPECTED_NODES) and all(row["kind"] == "failed" and row["lines"] in (["E   Failed: DID NOT RAISE ValueError"], ["E   Failed: DID NOT RAISE <class 'ValueError'>"]) for row in failures) and f"{TEST}:{assertion_line}: in {NODE.split('::')[1]}" in log_raw.decode("utf-8"))
        record.update(status="EXPECTED_KILL_OBSERVED" if expected else "UNEXPECTED_RESULT_SOURCE_RETAINED", after=after, source_identity="PROVEN_CLEAN_AND_UNCHANGED", actual_exit=code, outcomes=report["outcomes"], failures=failures, skips=report["skips"], deselected=report["deselected"], actual_failure_fingerprints=[row["fingerprint"] for row in failures], raw_log_sha256=hashlib.sha256(log_raw).hexdigest(), machine=summary["machine"], python=summary["python"], max_rss_kib=summary["max_rss_kib"])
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
        require(source.resolve() == parent / "clv-bounds-mutant-source" and source.resolve().is_relative_to(canon), "exact absolute cleanup target differs")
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
