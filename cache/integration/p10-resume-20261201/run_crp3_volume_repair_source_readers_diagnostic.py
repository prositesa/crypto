"""Prepared CRP3 m_v test-only repair dynamic-source-reader A/B diagnostic.

B selects the three all-code text/clock/encoding readers; the seven unchanged original
e61d B passes retain their actual evidence. A selects all ten literal nodes. The P1 fixture
repair changes no product source. One official diagnostic per leg, inherited lifecycle;
no source qualification transfer, native runtime or phase acceptance.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import traceback
import zipfile
from pathlib import Path
from typing import Any

CANON = Path("C:/Users/NSDAA/CRYPTO")
STAGING = CANON / ".claude/worktrees/p10-l0-current-e4de"
PARENT = CANON / ".cache/integration/p10-resume-20261201/crp3-volume-repair-source-readers"
EXPECTED_HEAD = '395ca528201dca4969c6cc47cd339d834ab956cb'
EXPECTED_TREE = 'f07496eb6a0765c0b796e0a824c970baad0b31b2'
SCOPE_B = ('tests/architecture/test_source_text.py::test_no_code_file_holds_text_damaged_by_a_windows_code_page', 'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module', 'tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8')
SCOPE_A = ('tests/architecture/test_plans_static.py::test_actual_tree_obeys_plan_guardrails_after_the_breaking_fixtures', 'tests/architecture/test_source_text.py::test_no_code_file_holds_text_damaged_by_a_windows_code_page', 'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module', 'tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8', 'tests/architecture/test_tripwires.py::test_no_float_in_a_money_field', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it', 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src', 'tests/architecture/test_tripwires.py::test_no_code_rule_is_silenced_with_noqa_in_src', 'tests/architecture/test_tripwires.py::test_e7_software_live_lock_construction_is_confined_to_its_factory')
OPEN = 'Test-only P1 fixture repair: B reruns only the three all-code readers while seven actual original e61d B passes remain associated; A runs all ten literal reader nodes. The positive repair preserves the other eight e61d passing volume cases. Original RED and GREEN sources/results remain unchanged. Full source/profile/IPC, native runtime/PAPER/recovery, catalogue/RuleBook, final qualification and whole-phase acceptance remain OPEN.'
CONTROLLER_INPUT = {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p10-resume-20261201\\run_crp3_volume_source_readers_diagnostic.py', 'sha256': '44667bb4a05706be4e375265b024deccc746e40b0291b5a5d5a937ac3b94e2a9', 'authority': 'Root-approved44667 volume reader lifecycle; test-only repair pins and explicit B3/A10 scope selection'}


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise RuntimeError(detail)


def hex_arg(length: int):
    def parse(value: str) -> str:
        if re.fullmatch(r"[0-9a-f]{" + str(length) + r"}", value) is None:
            raise argparse.ArgumentTypeError(f"expected {length} lowercase hex characters")
        return value
    return parse


def options() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leg", required=True, choices=("B", "A"))
    parser.add_argument("--head", required=True, type=hex_arg(40))
    parser.add_argument("--tree", required=True, type=hex_arg(40))
    parser.add_argument("--review", required=True, type=Path, help="Root-selected final exact merged-source review packet")
    parser.add_argument("--review-sha256", required=True, type=hex_arg(64))
    return parser.parse_args()


def main() -> int:
    args = options()
    scope = SCOPE_B if args.leg == "B" else SCOPE_A
    require(args.head == EXPECTED_HEAD and args.tree == EXPECTED_TREE, "explicit source must match the reviewed merged head/tree")
    label = "DIAG-P10-CRP3-VOLUME-R2-READERS-X" + args.leg
    step_name = "pytest-" + args.leg
    canon, staging = CANON.resolve(strict=True), STAGING.resolve(strict=True)
    parent = (PARENT / args.leg).resolve()
    source = (parent / "source").resolve()
    require(source == parent / "source" and source.is_relative_to(canon), "owned source path escaped canonical parent")
    spec = importlib.util.spec_from_file_location("p10_runtime_official_qualify", canon / "_wf/claude-85437152/qualify.py")
    require(spec is not None and spec.loader is not None, "official qualify module unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    require(q.CANON.resolve() == canon, "official canonical workspace differs")
    require(q.common_dir(staging) == q.common_dir(canon), "staging is not canonical repository worktree")
    staged = q.receipt.ident(staging)
    require(not staged["status_porcelain"] and staged["head"] == args.head and staged["tree"] == args.tree, "staging must be clean at the explicit head/tree")
    require(q.receipt.git(canon, "rev-parse", "--verify", args.head + "^{tree}").stdout.strip() == args.tree, "pinned commit/tree differ")
    review = args.review.resolve(strict=True)
    review_raw = review.read_bytes()
    require(hashlib.sha256(review_raw).hexdigest() == args.review_sha256, "review bytes differ from root-supplied pin")
    output = canon / ".cache/integration/diagnostics" / label
    archive_path = canon / ".cache/integration/run-logs" / (label + ".zip")
    for candidate in (parent, source, output, archive_path, canon / ".cache/integration/qualifications" / label, canon / ".cache/integration/frozen" / label, canon / ".cache/linux-gate" / label):
        require(not q.receipt.present(candidate), "existing run/source evidence preserved: " + str(candidate))
    receipts = canon / ".cache/integration/receipts"
    require(not any(p.name.startswith(label + ".") for p in (receipts.iterdir() if receipts.exists() else ())), "existing labelled receipt preserved")
    require(source not in [Path(line[9:]).resolve() for line in q.receipt.git(canon, "worktree", "list", "--porcelain").stdout.splitlines() if line.startswith("worktree ")], "owned source already registered")
    association = {"path": str(review), "sha256": args.review_sha256, "carrier_head": args.head, "carrier_tree": args.tree, "authority": "Root-supplied source/review association; no inferred runtime or phase approval"}
    record: dict[str, Any] = {"schema": "p10-crp3-volume-repair-source-readers-diagnostic/1", "controller_input": CONTROLLER_INPUT, "status": "PREPARING", "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "label": label, "leg": args.leg, "target": "x86", "head": args.head, "tree": args.tree, "source": str(source), "staging_observation": staged, "selected_scope": list(scope), "review_association": association, "known_open": OPEN, "worktree_removed": False, "new_model_or_dependency_acquisition": False, "product_execution_on_windows": False}
    result_path = parent / "results.json"
    removed = False
    parent.mkdir(parents=True, exist_ok=False)
    try:
        q.receipt.write_json(result_path, record)
        print("Creating one exact owned detached source", flush=True)
        q.receipt.git(canon, "worktree", "add", "--detach", str(source), args.head)
        before = q.receipt.ident(source)
        require(before["detached"] and not before["status_porcelain"] and before["head"] == args.head and before["tree"] == args.tree, "owned source identity is not exact clean detached")
        require(q.common_dir(source) == q.common_dir(canon), "owned source common repository differs")
        record.update(before=before, status="DIAGNOSTIC_RUNNING")
        q.receipt.write_json(result_path, record)
        command = [str(source), label, "--leg", args.leg, "--target", "x86", "--diagnostic", "--", *scope]
        print("Launching exactly one official non-qualifying Linux x86 diagnostic", flush=True)
        code = q.main(command)  # The only execution path; no retry or alternative runner.
        diagnostic = json.loads((output / "diagnostic.json").read_bytes())
        process = json.loads((output / "diagnostic.process.json").read_bytes())
        require(process.get("terminal") is True and process.get("exit") == diagnostic.get("exit") == code, "terminal diagnostic process/exit not proven")
        require(diagnostic.get("status") == "DIAGNOSTIC_NOT_QUALIFYING" and diagnostic.get("label") == label and diagnostic.get("leg") == args.leg and diagnostic.get("target") == "x86", "official diagnostic identity differs")
        require(diagnostic.get("head") == diagnostic.get("head_after") == args.head and diagnostic.get("status_before") == diagnostic.get("status_after") == [], "diagnostic source changed or dirty")
        summaries = list((source / ".cache/linux-gate" / label).glob("run-*/summary.json"))
        require(len(summaries) == 1, "one actual terminal Linux summary required")
        summary_raw = summaries[0].read_bytes()
        summary = json.loads(summary_raw)
        require(summary.get("label") == label and summary.get("head") == args.head and summary.get("machine") == "x86_64", "Linux summary source/target differs")
        verdict = "GREEN" if code == 0 else "RED"
        expected_line = verdict + " " + label + ": " + step_name
        if code != 0:
            findings = summary.get("findings")
            require(isinstance(findings, list) and bool(findings), "terminal RED has no actual findings")
            expected_line += ": " + str(len(findings)) + " finding(s)"
        require(summary.get("verdict") == verdict and diagnostic.get("result_lines") == [expected_line], "terminal verdict/result line differs")
        report = summary["steps"][step_name]["report"]
        require(report["exit_status"] == code, "actual pytest report exit differs")
        after = q.receipt.ident(source)
        require(after["detached"] and not after["status_porcelain"] and q.receipt.unchanged(before, after), "full owned source identity changed; preserve")
        q.receipt.write_json(output / "terminal-source-observation.json", {"before": before, "after": after, "identity": "PROVEN_CLEAN_AND_UNCHANGED"})
        q.receipt.write_json(output / "selected-scope-association.json", {"head": args.head, "tree": args.tree, "selected_scope": list(scope), "review": association, "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "known_open": OPEN})
        archive, archive_sha = q.archive_logs(output, source, label)
        with zipfile.ZipFile(archive) as saved:
            require(saved.testzip() is None, "independent archive CRC failed")
            member = "linux-gate/" + summaries[0].relative_to(source / ".cache/linux-gate" / label).as_posix()
            require(saved.read(member) == summary_raw, "independent summary readback differs")
            require(saved.read("workflow/diagnostic.json") == (output / "diagnostic.json").read_bytes(), "independent diagnostic readback differs")
            hashes = {name: hashlib.sha256(saved.read(name)).hexdigest() for name in saved.namelist()}
        require(hashlib.sha256(archive.read_bytes()).hexdigest() == archive_sha, "archive digest changed after readback")
        refs = q.receipt.git(canon, "for-each-ref", "--contains", args.head, "--format=%(refname)", "refs/heads", "refs/remotes").stdout.splitlines()
        require(bool(refs), "control commit has no retained branch/remote reference")
        failures = report["failures"]
        record.update(status="TERMINAL", exit=code, result_lines=diagnostic["result_lines"], verdict=verdict, after=after, source_identity="PROVEN_CLEAN_AND_UNCHANGED", outcomes=report["outcomes"], failures=failures, fingerprints=[row["fingerprint"] for row in failures if isinstance(row, dict) and "fingerprint" in row], skips=report["skips"], skip_ids=report.get("skip_ids", {}), deselected=report["deselected"], machine=summary["machine"], python=summary["python"], max_rss_kib=summary["max_rss_kib"], steps={name: {key: value for key, value in step.items() if key in ("exit", "seconds")} for name, step in summary["steps"].items()}, archive=str(archive), archive_sha256=archive_sha, archive_crc_and_source_bytes_verified=True, archive_member_sha256=hashes, archive_members=len(hashes), summary_sha256=hashlib.sha256(summary_raw).hexdigest(), retained_commit_refs=refs, official_install="Existing gate project editable install --no-index --no-deps; no dependency/profile changes or downloads")
        q.receipt.write_json(result_path, record)
        if code != 0:
            record["cleanup_deferred"] = "Nonzero terminal diagnostic: archived evidence and exact source preserved for root review; no automatic retry."
            q.receipt.write_json(result_path, record)
            print(json.dumps({"status": "TERMINAL_RED_PRESERVED", "results": str(result_path), "archive_sha256": archive_sha, "outcomes": report["outcomes"]}), flush=True)
            return code
        require(source.resolve() == parent.resolve() / "source" and source.resolve().is_relative_to(canon), "exact absolute removal target differs")
        q.cleanup(source, parent, staging, before)
        removed = True
        registered = [Path(line[9:]).resolve() for line in q.receipt.git(canon, "worktree", "list", "--porcelain").stdout.splitlines() if line.startswith("worktree ")]
        require(not q.receipt.present(source) and source.resolve() not in registered, "owned source cleanup/registration absence not proven")
        record.update(worktree_removed=True, cleanup_method="official qualify.cleanup", worktree_registered_after=False)
        q.receipt.write_json(result_path, record)
        print(json.dumps({"status": record["status"], "qualification": record["qualification"], "head": args.head, "tree": args.tree, "outcomes": report["outcomes"], "archive": str(archive), "archive_sha256": archive_sha, "worktree_removed": True, "results": str(result_path), "results_sha256": hashlib.sha256(result_path.read_bytes()).hexdigest()}), flush=True)
        return code
    except BaseException as error:
        record.update(status="ERROR_PRESERVED", error=f"{type(error).__name__}: {error}", worktree_removed=removed)
        try:
            q.receipt.write_json(result_path, record)
        except BaseException as persistence_error:
            error.add_note(f"result persistence also failed: {persistence_error}")
        raise


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(3)
