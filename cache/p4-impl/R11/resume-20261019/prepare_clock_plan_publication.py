"""Explicit bounded clock plan checkpoint proof inputs; no generic cache scan."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
rows = [dict(localPath=p, referenceKind="main", gitPath=p) for p in (
    "docs/HANDOFF.md", "src/trader_domain/clock.py", "src/trader_domain/clock_plan.py",
    "tests/unit/clock/test_clock_plan.py")]
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}",
                     referenceKind="sync-state", gitPath=f"claude-memory/{name}"))
names = [
    "clock-plan-api.json", "clock-plan-api.md", "clock-plan-root-adoption.json",
    "clock-plan-independent-review.json", "clock-plan-independent-review.md",
    "clock-plan-review-history/preruntime-f55d6ba2/clock-plan-independent-review.json",
    "clock-plan-review-history/preruntime-f55d6ba2/clock-plan-independent-review.md",
    "clock-plan-history/first-written/clock-plan-api.json",
    "clock-plan-history/first-written/clock-plan-api.md",
    "clock-plan-first-source.json", "clock-plan-source-freeze.json",
    "clock-plan-statics-first.json", "clock-plan-statics-final.json",
    "clock-plan-history/clock-before-d08f4f54.py",
    "clock-plan-source-history/first-clock-40f7e345.py",
    "clock-plan-source-history/first-clock_plan-126f6087.py",
    "clock-plan-root-source-review.json", "clock-plan-root-test-review.json",
    "clock-plan-root-evidence.json", "clock-plan-linux-pins.json",
    "clock-plan-test-statics-first-20261019T224254441307Z-candidate.py",
    "clock-plan-test-statics-first-20261019T224254441307Z.json",
    "clock-plan-test-statics-final-20261019T224353870348Z.json",
    "check_clock_plan_linux.py", "check_clock_plan_windows.py", "read_clock_plan_proofs.py",
    "prepare_clock_plan_runners.py", "prepare_clock_plan_reader.py",
    "checkpoint_clock_plan.py", "update_memory_clock_plan_result.py",
    "shared-memory-inplace-clock-plan-result.json",
    "temporal-compiler-prerequisites-review.json", "temporal-compiler-prerequisites-review.md",
    "temporal-compiler-review-history/b03f4867/temporal-compiler-prerequisites-review.json",
    "temporal-compiler-review-history/b03f4867/temporal-compiler-prerequisites-review.md",
    "source-read-contract.json", "source-read-contract.md", "source-owner-clock-root-adoption.json",
    "stage-a-e2bde7df-publication.json",
]
names += ["clock-plan-linux-19f6a3de721940c2a62767fb9b928aeb/" + n for n in (
    "receipt.json", "imports.json", "tests.xml", "container.json", "run.log",
    "cleanup-inspect-15841a778f72.json", "request.json", "create.json", "image-inspect.json")]
names += ["clock-plan-windows-b24c63a865cc429888718a25ea393417/" + n for n in (
    "receipt.json", "identity.json", "collection.json", "tests.xml", "stdout.txt", "stderr.txt", "child.py")]
for name in names:
    path = (HERE / name).relative_to(ROOT).as_posix()
    assert (ROOT / path).is_file(), path
    rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
path = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
assert len(rows) <= 64 and len({r["localPath"] for r in rows}) == len(rows)
out = HERE / "clock-plan-eab63569-publication-input.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(out), "count": len(rows)}))
