"""Root-approved M10-50 CRP3 m_v selected-value bounds/grid mutant; compile/read is not execution.

Requires the actual completed13-pass selected crp3-volume repair control. This is one named new m_v caller subject
of M10-50, not a campaign, whole RuleCatalogue or phase acceptance.
Model/runtime/caller activation, full catalogue, leases/profile/native and phase remain OPEN. No retries,
model/dependency acquisition, product execution on Windows, or whole-phase qualification.

PREPARE ONLY: CONTROL_SHA and CONTROL_ARCHIVE_SHA are zero64 placeholders. Root binds
the actual completed selected13-pass repair control and archive hashes before any execution.
"""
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
PARENT = CANON / ".cache/integration/p10-resume-20261201/crp3-volume-repair"
HEAD = '395ca528201dca4969c6cc47cd339d834ab956cb'
TREE = 'f07496eb6a0765c0b796e0a824c970baad0b31b2'
LABEL = "MUT-P10-M10-50-CRP3-MV-BOUNDS-XB"
BRANCH = "codex/p10-crp3-mv-bounds-mutant-e4de"
MODULE = 'src/trader_domain/rule_specs.py'
TEST = 'tests/unit/rules/test_crp3_rule_spec.py'
NODE = TEST + "::test_crp3_volume_selected_bounds_and_grid_use_the_shared_spec"
CASES = ('0.75', '3.25', '1.6')
EXPECTED_NODES = tuple(NODE + f"[{value}]" for value in CASES)
TEST_SHA = 'f4f8b5e2fa81227a030c879dbf36182870664ab1f2b1f87b2ccb60de1db00c0a'
CONTROL_SHA = '21829a2a0232f076eccfe9fdb5a573cb85ea40c5e604ea09dbfbe4d57f4fbeea'
CONTROL_ARCHIVE_SHA = 'd8e06b05c7865f806cad11c5c3a8477cb356859414ac0b8d5fbfe4d352bfbf91'
OLD = '        if not registration.contains(values[M_V]):'
NEW = '        if False:'


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    canon, parent = CANON.resolve(strict=True), PARENT.resolve(strict=True)
    source = parent / "mv-bounds-mutant-source"
    require(source.resolve() == parent / "mv-bounds-mutant-source" and source.resolve().is_relative_to(canon), "exact owned mutation path escaped parent")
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
    require(control["label"] == "DIAG-P10-CRP3-VOLUME-R2-XB" and control["selected_scope"] == ['tests/unit/rules/test_crp3_rule_spec.py::test_crp3_volume_uses_the_declared_bar_and_prior_median_in_the_real_evaluator', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_volume_a_permitted_learning_step_changes_the_actual_v1_condition', 'tests/unit/rules/test_crp3_rule_spec.py::test_crp3_volume_selected_bounds_and_grid_use_the_shared_spec'] and control["outcomes"] == {"passed": 13} and not control["failures"] and not control["skips"] and control["deselected"] == 0 and control["archive_crc_and_source_bytes_verified"] is True, "actual 13-pass selected-node repair control/archive is not proven")
    archive = Path(control["archive"])
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == control["archive_sha256"] == CONTROL_ARCHIVE_SHA, "actual control archive digest differs")
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None, "actual control archive CRC differs")
        summaries = [name for name in saved.namelist() if name.startswith("linux-gate/") and name.endswith("/summary.json")]
        require(len(summaries) == 1, "one actual control summary required")
        prior = json.loads(saved.read(summaries[0]))
        require(prior["head"] == HEAD and prior["verdict"] == "GREEN" and prior["steps"]["pytest-B"]["report"]["outcomes"] == control["outcomes"], "control summary disagrees")
    result_path = parent / "m10-50-mv-bounds-mutation.json"
    output = canon / ".cache/integration/diagnostics" / LABEL
    for candidate in (source, result_path, output, canon / ".cache/integration/run-logs" / (LABEL + ".zip")):
        require(not q.receipt.present(candidate), "existing mutation source/evidence retained: " + str(candidate))
    require(q.receipt.git(canon, "show-ref", "--verify", "--quiet", "refs/heads/" + BRANCH, check=False).returncode == 1, "mutation control branch already exists; do not replace")
    record = {"schema": "p10-m10-50-crp3-mv-bounds-mutation/1", "controller_input": {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p10-resume-20261201\\run_crp3_kf_bounds_mutation.py', 'sha256': '02ae00fdaf58e53b93e8e8bee75a98de620ad0471b130cf3fc4b925b3ecf31a1', 'authority': 'Root-approved canonical02ae CRP3 k_f mutation lifecycle; prepared only for the new selected m_v caller with explicit selected-control scope'}, "status": "PREPARING", "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "label": LABEL, "selector": NODE, "source": str(source), "branch": BRANCH, "control": {"path": str(control_path), "sha256": hashlib.sha256(control_raw).hexdigest(), "head": HEAD, "tree": TREE, "archive_sha256": control["archive_sha256"], "outcomes": control["outcomes"], "case_basis": "Existing three-value m_v bounds/grid case in identical13-pass selected-three-function repair control; only this new volume caller contains refusal disabled; pinned table/n/k_f/rv/lineage/side and generic Predicate constructors remain; no whole RuleCatalogue acceptance", "review_association": control["review_association"]}, "test_sha256_unchanged": TEST_SHA, "worktree_removed": False, "mutation_id": "M10-50", "subject_scope": "New crp3 m_v selected-value bounds/grid caller only; model/runtime/native/full RuleCatalogue/phase scope OPEN", "whole_rule_catalogue_accepted": False}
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
        require(len(parametrization.args) == 2 and ast.literal_eval(parametrization.args[0]) == "m_v" and isinstance(parametrization.args[1], ast.List) and not parametrization.keywords, "existing three-string m_v parametrization differs")
        require(tuple(ast.literal_eval(parametrization.args[1])) == CASES, "existing m_v bounds and grid vectors differ")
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
        q.receipt.git(source, "commit", "-m", "test(p10): exercise M10-50 crp3 m_v value bounds-grid mutant")
        mutant = q.receipt.git(source, "rev-parse", "HEAD").stdout.strip()
        require(q.receipt.git(source, "rev-parse", "HEAD^").stdout.strip() == HEAD, "mutant parent differs from actual control")
        q.receipt.git(source, "checkout", "--detach", mutant)
        before = q.receipt.ident(source)
        require(before["detached"] and not before["status_porcelain"] and hashlib.sha256((source / TEST).read_bytes()).hexdigest() == TEST_SHA, "mutant must be detached clean with unchanged killing test")
        record.update(status="DIAGNOSTIC_RUNNING", head=mutant, tree=before["tree"], before=before, source_before_sha256=hashlib.sha256(original).hexdigest(), source_after_sha256=hashlib.sha256(changed).hexdigest(), exact_edit={"before": OLD, "after": NEW}, expected_assertion_line=assertion_line, expected_failure_nodes=list(EXPECTED_NODES), expected_remaining_rows="Only existing positive out-of-range/off-grid m_v rows selected; the generic Predicate accepts all three when this new consumer contains check alone is disabled")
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
        require(source.resolve() == parent / "mv-bounds-mutant-source" and source.resolve().is_relative_to(canon), "exact absolute cleanup target differs")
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
