"""Archive every raw finding/source byte, record never-merge outcome, remove owned source WT."""
import argparse
import hashlib
import importlib.util
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/mutants-701-v1"
LOGS = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61"
EXPECTED = {"primary": {"failed": 1, "passed": 2}, "birth": {"failed": 4, "passed": 2}, "intent": {"failed": 1, "passed": 2}}
FAIL_NAMES = {
    "primary": {"test_native_directory_close_preserves_the_active_observation_primary"},
    "birth": {"test_refresh_consuming_the_job_budget_or_observing_stop_prevents_native_birth[False]", "test_refresh_consuming_the_job_budget_or_observing_stop_prevents_native_birth[True]", "test_fresh_job_budget_and_cancel_hold_before_actual_native_pipe_or_fork[False]", "test_fresh_job_budget_and_cancel_hold_before_actual_native_pipe_or_fork[True]"},
    "intent": {"test_interrupted_owned_generation_is_recovered_from_durable_pending_intent"},
}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=tuple(EXPECTED))
    args = parser.parse_args()
    entry = json.loads((O / "source-heads.json").read_bytes())[args.kind]
    work, area = Path(entry["worktree"]), Path(entry["area"])
    if not work.resolve().is_relative_to((C / ".claude/worktrees").resolve()) or work.name != "p6-portal-mu-" + args.kind + "-01a20b61":
        raise RuntimeError("exact verified owned worktree path required")
    if git(work, "rev-parse", "HEAD").decode().strip() != entry["head"] or git(work, "status", "--porcelain"):
        raise RuntimeError("preserve dirty/moved mutant source")
    if (C / ".cache/integration/frozen" / entry["label"]).exists():
        raise RuntimeError("runtime/frozen cleanup must finish before source cleanup")
    archive = LOGS / (entry["label"] + ".zip")
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or len(saved.namelist()) != 6:
            raise RuntimeError("exact six CRC-verified raw files required")
        summary = json.loads(saved.read("linux-gate/run-0001/summary.json"))
        report = summary["steps"]["pytest-B"]["report"]
        identifiers = {row["id"].split("::")[-1] for row in report["failures"]}
        if report["outcomes"] != EXPECTED[args.kind] or identifiers != FAIL_NAMES[args.kind] or report["exit_status"] != 1 or report["skips"] or report["deselected"]:
            raise RuntimeError("unexpected raw finding/outcome; preserve source and inspect")
    guard_path = area / "source-guard.json"
    guard = json.loads(guard_path.read_bytes())
    payload = {}
    for path, digest in guard["source"].items():
        raw = git(work, "show", entry["head"] + ":" + path)
        if hashlib.sha256(raw).hexdigest() != digest or (work / path).read_bytes() != raw:
            raise RuntimeError("actual mutated/held source bytes differ: " + path)
        payload["source/" + path] = raw
    result = {"status": "GENUINE_SEMANTIC_MUTANT_KILLED", "kind": args.kind,
        "head": entry["head"], "branch": entry["branch"], "label": entry["label"],
        "raw_report_all_findings": report, "runtime_archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "static1": guard["static1"], "baseline32_reused": guard["baseline32_archive_sha256"],
        "source_guard_sha256": hashlib.sha256(guard_path.read_bytes()).hexdigest(),
        "caller_API_UID_Root_guards_held": True, "original_candidate": "UNMODIFIED",
        "NEVER_MERGE": True, "native_jobs": 0, "default_acceptance": "OPEN"}
    result_path = area / "RESULT.json"
    source_archive = area / "SOURCE-AND-RESULT-RECEIPT.zip"
    if result_path.exists() or source_archive.exists():
        raise RuntimeError("preserve immutable prior result")
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for name in ("source-guard.json", "mutant.full-index.patch", "ruff.stdout.txt", "ruff.stderr.txt", "format.stdout.txt", "format.stderr.txt", "mypy.stdout.txt", "mypy.stderr.txt", "RESULT.json"):
        payload["proof/" + name] = (area / name).read_bytes()
    payload["runtime/" + archive.name] = archive.read_bytes()
    with zipfile.ZipFile(source_archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
        for name, raw in sorted(payload.items()):
            saved.writestr(name, raw)
    with zipfile.ZipFile(source_archive) as saved:
        if saved.testzip() is not None or set(saved.namelist()) != set(payload) or any(saved.read(name) != raw for name, raw in payload.items()):
            raise RuntimeError("saved source/result byte or CRC refusal")
    handoff = work / "docs/HANDOFF.md"
    text = handoff.read_text(encoding="utf-8")
    line = f"- **P6-PORTAL-NEVER-MERGE-{args.kind.upper()}-KILLED-20261124:** actual{entry['head']} semantic mutant genuinely KILLED {report['outcomes']}, all raw findings preserved in RESULT.json; runtimeZIP{result['runtime_archive_sha256']} byteCRC6/frozenremoved. Actual tests/all other Source17/ABI/UID guards held; meaningful healthy positives pass; baseline32/a992 reused without replay. Saved full17 source bytes/result/static/patch ZIP{hashlib.sha256(source_archive.read_bytes()).hexdigest()} byteCRC{len(payload)} before owned source cleanup. This defective branch is NEVER MERGE/deploy/native/default/phase credit; original candidate unchanged.\n\n"
    handoff.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + line, 1), encoding="utf-8", newline="")
    spec = importlib.util.spec_from_file_location("_owned_checked_commit", C / "_wf/codex-01a20b61/checked_commit.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("checked commit helper absent")
    checked = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checked)
    checked.pipeline(work, "docs: retain never-merge Portal " + args.kind + " mutant result", ["docs/HANDOFF.md"], "HEAD:refs/heads/" + entry["branch"], expected_head=entry["head"], preflight=C / "_wf/codex-01a20b61/prove_portal_mutant_result.py")
    docs_head = git(work, "rev-parse", "HEAD").decode().strip()
    if git(work, "status", "--porcelain") or git(work, "rev-parse", "refs/remotes/origin/" + entry["branch"]).decode().strip() != docs_head:
        raise RuntimeError("preserve unpushed/dirty source worktree")
    rows = git(C, "worktree", "list", "--porcelain").decode().splitlines()
    target = work.resolve()
    for row in rows:
        if row.startswith("worktree "):
            other = Path(row[9:]).resolve()
            if other != target and other.is_relative_to(target):
                raise RuntimeError("preserve nested worktree")
    git(C, "worktree", "remove", str(target))
    cleanup = {"docs_head": docs_head, "source_receipt_sha256": hashlib.sha256(source_archive.read_bytes()).hexdigest(), "members_byte_CRC_verified": len(payload), "owned_source_worktree_removed": not target.exists(), "branch_preserved_NEVER_MERGE": entry["branch"], "native_jobs": 0}
    (area / "CLEANUP.json").write_text(json.dumps(cleanup, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"kind": args.kind, **cleanup, "raw_report": report}))


if __name__ == "__main__":
    main()
