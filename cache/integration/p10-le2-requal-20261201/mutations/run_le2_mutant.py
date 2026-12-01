"""One root-approved LE2 impact mutant. Read/compile is not an execution.

Root installs the reviewed le2-mutations-manifest.json ONCE as canonical mutations/manifest.json
before launching up to three one-ID invocations. Each invocation writes only its own ID/result;
root alone consolidates the current manifest after jobs. No pool, retry, timeout, or shared lock.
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

CANON = Path("C:/Users/NSDAA/CRYPTO")
STAGING = CANON / ".claude/worktrees/p10-le2-current-e4de"
ROOT = CANON / ".cache/integration/p10-le2-requal-20261201/mutations"
HEAD = "cde71e9c3e1e31660f92d658356cd321bb45e04d"
TREE = "b16788119a8541cc35d9fa7d643c03292b65c070"
IDS = ("LM20", "LE1-kish", "LE1-kish-w", "LM26", "LM27", "LE2-gate", "LM28", "LM30", "LE2-layer", "LE2-class", "LE2-step", "LE2-absent", "LE2-expired", "LE2-delay", "N10", "BASE-extra")
FILES = {"src/trader_domain/learn_stats.py", "src/trader_domain/learn_adapt.py", "src/trader_domain/learn_records.py", "src/trader_domain/lab_vocab.py"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def read(path: Path):
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, choices=IDS)
    ident = parser.parse_args().id
    canon, root = CANON.resolve(strict=True), ROOT.resolve(strict=True)
    plan, plan_sha = read(root / "manifest.json")
    require(plan["head"] == HEAD and plan["tree"] == TREE, "reviewed plan is not the qualified CDE control")
    item = plan["mutants"][ident]
    require(item["file"] in FILES and item["test_file"].startswith("tests/unit/learn/") and item["selector"].startswith(item["test_file"] + "::"), "mutation must stay in approved source/selected test scope")
    spec = importlib.util.spec_from_file_location("p10_le2_mutant_official_qualify", canon / "_wf/claude-85437152/qualify.py")
    require(spec is not None and spec.loader is not None, "official qualify unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    controls = []
    for leg in plan["control_legs"]:
        result, result_sha = read(Path(leg["result"]))
        receipt, receipt_sha = read(Path(leg["receipt"]))
        require(result["status"] == "GREEN" and result["exit"] == result["pregate_exit"] == result["gate_exit"] == 0 and result["worktree_removed"] is True and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED", "actual control must close before mutation")
        require(result["head"] == result["before"]["head"] == result["after"]["head"] == HEAD and result["before"]["tree"] == result["after"]["tree"] == TREE and q.receipt.unchanged(result["before"], result["after"]), "control source identity differs")
        require(receipt["state"] == "TERMINAL" and receipt["exit"] == 0 and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and receipt["before"]["head"] == HEAD and receipt["after"]["tree"] == TREE, "actual terminal control receipt differs")
        archive = Path(leg["archive"])
        require(hashlib.sha256(archive.read_bytes()).hexdigest() == result["archive_sha256"] == leg["archive_sha256"], "control archive digest differs")
        with zipfile.ZipFile(archive) as saved:
            require(saved.testzip() is None, "control archive CRC failed")
            names = [n for n in saved.namelist() if n.startswith("linux-gate/") and n.endswith("/summary.json")]
            require(len(names) == 1, "one actual control summary required")
            summary = json.loads(saved.read(names[0]))
            report = summary["steps"]["pytest-" + leg["leg"]]["report"]
            require(summary["head"] == HEAD and summary["verdict"] == "GREEN" and report["outcomes"] == {"passed": leg["passed"]} and not report["failures"] and not report["skips"] and report["deselected"] == 0, "actual control count/scope differs")
        if leg["leg"] == "B":
            require(item["test_file"] in result["required"], "killing file not covered by qualified positive control")
        controls.append({"label": leg["label"], "result_sha256": result_sha, "receipt_sha256": receipt_sha, "archive_sha256": leg["archive_sha256"], "passed": leg["passed"]})
    require({leg["leg"] for leg in plan["control_legs"]} == {"A", "B"}, "both closed actual control legs required")
    staged = q.receipt.ident(STAGING)
    require(staged["head"] == HEAD and staged["tree"] == TREE and not staged["status_porcelain"] and q.common_dir(STAGING) == q.common_dir(canon), "qualified CDE carrier must remain clean")
    parent, source = root / ident, root / ident / "source"
    label = "MUT-P10-LE2-" + ident + "-XB"
    branch = "codex/p10-le2-mut-" + ident.lower() + "-e4de"
    output = canon / ".cache/integration/diagnostics" / label
    require(source.resolve() == parent.resolve() / "source" and source.resolve().is_relative_to(canon), "exact owned source path differs")
    for path in (parent, output, canon / ".cache/integration/run-logs" / (label + ".zip")):
        require(not q.receipt.present(path), "previous source/evidence preserved: " + str(path))
    require(q.receipt.git(canon, "show-ref", "--verify", "--quiet", "refs/heads/" + branch, check=False).returncode == 1, "retained mutation branch already exists")
    parent.mkdir(parents=True, exist_ok=False)
    result_path = parent / "result.json"
    data = {"schema": "p10-le2-impact-mutation/1", "id": ident, "status": "PREPARING", "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "label": label, "source": str(source), "branch": branch, "control_head": HEAD, "control_tree": TREE, "controls": controls, "plan_sha256": plan_sha, "mutation": item, "worktree_removed": False, "original30_disposition": "16 impact replays/13 unchanged historical kills/1 legitimate equivalent; old31 counted LM28 twice; no173 campaign", "product_execution_on_windows": False}
    removed = False
    try:
        q.receipt.write_json(result_path, data)
        q.receipt.git(canon, "worktree", "add", "-b", branch, str(source), HEAD)
        initial = q.receipt.ident(source)
        require(initial["head"] == HEAD and initial["tree"] == TREE and not initial["status_porcelain"], "new owned source must match actual qualified control")
        module, test = source / item["file"], source / item["test_file"]
        original = module.read_bytes()
        require(hashlib.sha256(original).hexdigest() == item["source_sha256"] and hashlib.sha256(test.read_bytes()).hexdigest() == item["test_sha256"], "actual source/killer input differs from control")
        changed = original
        for edit in item["edits"]:
            old, new = edit["old"].encode("utf-8"), edit["new"].encode("utf-8")
            require(changed.count(old) == 1, "literal planned operator site must occur once")
            changed = changed.replace(old, new)
        compile(changed, item["file"], "exec")  # Syntax only; no product execution on Windows.
        module.write_bytes(changed)
        require(q.receipt.git(source, "diff", "--name-only").stdout.splitlines() == [item["file"]], "only the selected source operator may change")
        q.receipt.git(source, "diff", "--check")
        q.receipt.git(source, "add", "--", item["file"])
        q.receipt.git(source, "commit", "-m", "test(le2): replay planned impact mutant " + ident)
        mutant = q.receipt.git(source, "rev-parse", "HEAD").stdout.strip()
        require(q.receipt.git(source, "rev-parse", "HEAD^").stdout.strip() == HEAD, "mutant parent differs from actual positive control")
        q.receipt.git(source, "checkout", "--detach", mutant)
        before = q.receipt.ident(source)
        require(before["detached"] and not before["status_porcelain"] and hashlib.sha256(test.read_bytes()).hexdigest() == item["test_sha256"], "mutant must be clean detached with identical killing test")
        data.update(status="DIAGNOSTIC_RUNNING", head=mutant, tree=before["tree"], before=before, source_after_sha256=hashlib.sha256(changed).hexdigest())
        q.receipt.write_json(result_path, data)
        code = q.main([str(source), label, "--leg", "B", "--target", "x86", "--diagnostic", "--", item["selector"]])  # Once; no retries.
        diagnostic, _ = read(output / "diagnostic.json")
        process, _ = read(output / "diagnostic.process.json")
        require(process.get("terminal") is True and process.get("exit") == diagnostic.get("exit") == code and diagnostic.get("head") == diagnostic.get("head_after") == mutant, "actual terminal process/identity unproven")
        summaries = list((source / ".cache/linux-gate" / label).glob("run-*/summary.json"))
        require(len(summaries) == 1, "one actual mutant summary required")
        summary_raw = summaries[0].read_bytes()
        summary = json.loads(summary_raw)
        report = summary["steps"]["pytest-B"]["report"]
        after = q.receipt.ident(source)
        require(q.receipt.unchanged(before, after) and not after["status_porcelain"] and summary["head"] == mutant and summary["label"] == label, "mutant changed during execution; preserve")
        failures = report["failures"]
        def selected(node):
            return node == item["selector"] or ("[" not in item["selector"] and node.startswith(item["selector"] + "["))
        def semantic(row):
            lines = "\n".join(row.get("lines", []))
            # pytest's rewritten call assertions may publish "E   assert ..." without the
            # word AssertionError; this is the same assertion ABI, not another failure kind.
            rewritten_assert = "AssertionError" in item["expected_failure_markers"] and any(re.match(r"^E\s+assert\s", line) for line in row.get("lines", []))
            marker = rewritten_assert or any(mark in lines for mark in item["expected_failure_markers"])
            return row.get("kind") == "failed" and selected(row.get("id", "")) and marker and re.fullmatch(r"[0-9a-f]{64}", row.get("fingerprint", "")) is not None and not any(bad in lines for bad in ("ImportError", "ModuleNotFoundError", "NameError", "SyntaxError", "INTERNALERROR", "Regex pattern did not match"))
        expected = code == report["exit_status"] == 1 and summary["verdict"] == "RED" and bool(failures) and all(semantic(row) for row in failures) and report["outcomes"].get("failed") == len(failures) and set(report["outcomes"]) <= {"failed", "passed"} and not report["skips"] and report["deselected"] == 0
        data.update(status="EXPECTED_SELECTED_SEMANTIC_KILL" if expected else "UNEXPECTED_RESULT_SOURCE_RETAINED", actual_exit=code, after=after, identity="PROVEN_CLEAN_AND_UNCHANGED", outcomes=report["outcomes"], failures=failures, actual_failure_fingerprints=[row.get("fingerprint") for row in failures], skips=report["skips"], deselected=report["deselected"], machine=summary["machine"], python=summary["python"], max_rss_kib=summary["max_rss_kib"])
        q.receipt.write_json(output / "mutation-association.json", data)
        archive, digest = q.archive_logs(output, source, label)
        with zipfile.ZipFile(archive) as saved:
            require(saved.testzip() is None, "independent mutation archive CRC failed")
            prefix = "linux-gate/" + summaries[0].parent.relative_to(source / ".cache/linux-gate" / label).as_posix() + "/"
            require(saved.read(prefix + "summary.json") == summary_raw and saved.read(prefix + "pytest-B.log") == summaries[0].with_name("pytest-B.log").read_bytes(), "independent actual-log readback differs")
            hashes = {name: hashlib.sha256(saved.read(name)).hexdigest() for name in saved.namelist()}
        require(hashlib.sha256(archive.read_bytes()).hexdigest() == digest, "mutation archive changed after readback")
        data.update(archive=str(archive), archive_sha256=digest, archive_crc_and_source_bytes_verified=True, archive_member_sha256=hashes)
        q.receipt.write_json(result_path, data)
        if not expected:
            print(json.dumps(data), flush=True)
            return 3
        require(source.resolve().parent == parent.resolve() and source.resolve().is_relative_to(canon), "exact absolute removal target differs")
        q.cleanup(source, parent, STAGING.resolve(strict=True), before)
        removed = True
        require(not q.receipt.present(source) and q.receipt.git(canon, "rev-parse", "refs/heads/" + branch).stdout.strip() == mutant, "owned cleanup/retained commit not proven")
        data.update(status="KILLED_EXPECTED_ARCHIVED_CLEANED", worktree_removed=True, cleanup_method="official qualify.cleanup", retained_commit_ref="refs/heads/" + branch)
        q.receipt.write_json(result_path, data)
        print(json.dumps({"id": ident, "status": data["status"], "actual_mutant_exit": code, "head": mutant, "tree": before["tree"], "outcomes": report["outcomes"], "fingerprints": data["actual_failure_fingerprints"], "archive_sha256": digest, "result": str(result_path), "result_sha256": hashlib.sha256(result_path.read_bytes()).hexdigest()}), flush=True)
        return 0
    except BaseException as error:
        data.update(status="ERROR_SOURCE_PRESERVED", error=f"{type(error).__name__}: {error}", worktree_removed=removed)
        try:
            q.receipt.write_json(result_path, data)
        except BaseException as persistence_error:
            error.add_note(f"mutation result persistence also failed: {persistence_error}")
        raise


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(3)
