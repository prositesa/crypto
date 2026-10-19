"""Explicit bounded current checkpoint list; no scans, sync or verification run."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
rows = []
for name in ("docs/HANDOFF.md", "src/trader_domain/clock.py", "tests/unit/clock/test_offset_bracket.py"):
    rows.append(dict(localPath=name, referenceKind="main", gitPath=name))
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}",
                     referenceKind="sync-state", gitPath=f"claude-memory/{name}"))
names = [
    "clock-bracket-api.json", "clock-bracket-api.md", "clock-bracket-root-adoption.json",
    "clock-bracket-source-freeze.json", "clock-bracket-statics-first.json",
    "clock-bracket-statics-final.json", "clock-bracket-first-source.json",
    "clock-bracket-tests-statics-20261019T214921566224Z.json",
    "clock-bracket-tests-statics-20261019T215157162806Z.json",
    "clock-bracket-root-source-review.json", "clock-bracket-root-test-review.json",
    "clock-bracket-root-evidence.json", "clock-bracket-independent-review.json",
    "clock-bracket-independent-review.md", "clock-bracket-linux-pins.json",
    "check_clock_bracket_windows.py", "check_clock_bracket_linux.py",
    "read_clock_bracket_proofs.py", "freeze_clock_bracket_review.py",
    "shared-memory-inplace-clock-bracket.json", "update_context_v2_shared_memory.py",
    "cash-memory-f7f03ab4-publication.json", "source-owner-clock-amendment.json",
    "source-read-contract.json", "source-read-contract.md",
    "source-owner-clock-history/source-read-contract-v3-9625d48d.json",
    "source-owner-clock-history/source-read-contract-v3-b3786af4.md",
    "clock-bracket-history/clock-46565821.py", "clock-bracket-history/clock-first-177d7807.py",
    "clock-bracket-history/clock-final-d08f4f54.py",
    "clock-bracket-history/test_offset_bracket-prestatic-20261019T214921566224Z.py",
    "clock-bracket-history/update-memory-before-036dffac.py",
]
names += ["clock-bracket-linux-c207b8726fbf47f6a30fbac4a19baadd/" + name for name in (
    "receipt.json", "imports.json", "tests.xml", "run.log", "request.json", "create.json",
    "container.json", "image-inspect.json", "cleanup-inspect-1795d78a448b.json")]
names += ["clock-bracket-windows-071a6d252bd24ee48b63d7d89da990d3/" + name for name in (
    "receipt.json", "collection.json", "identity.json", "tests.xml", "child.py", "stdout.txt", "stderr.txt")]
for name in names:
    path = (HERE / name).relative_to(ROOT).as_posix()
    rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
updater = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
rows.append(dict(localPath=updater, referenceKind="sync-state", gitPath=updater[1:]))
assert len(rows) <= 64
for row in rows:
    path = Path(row["localPath"])
    if not path.is_absolute():
        path = ROOT / path
    assert path.is_file(), str(path)
output = HERE / "clock-bracket-036dffac-publication-input.json"
with output.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(output), "count": len(rows)}))
