"""Create an exclusive, explicit list for the completed cash-memory checkpoint."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
rows = []
for name in (
    "docs/HANDOFF.md",
    "src/trader/risk/memory_store.py",
    "tests/unit/risk/test_memory_store.py",
    "tests/unit/risk/test_cash_memory.py",
):
    rows.append(dict(localPath=name, referenceKind="main", gitPath=name))
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(
        localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}",
        referenceKind="sync-state", gitPath=f"claude-memory/{name}",
    ))
names = [
    "cash-memory-root-evidence.json", "check_cash_memory_linux.py",
    "cash-memory-linux-pins.json", "cash-memory-independent-review.json",
    "cash-memory-independent-review.md", "cash-memory-source-review-router-tests.json",
    "cash-memory-source-review-router-tests.md", "cash-memory-final-freeze.json",
    "cash-memory-final-freeze.md", "cash-memory-attempt3-xml-recovery.json",
    "cash-memory-history/attempt3-original-xml-from-sync-state.xml",
    "cash-memory-history/run4-immutable-20261019T213406673511Z/manifest.json",
    "cash-memory-source-statics-20261019T211548751060Z.json",
    "cash-memory-statics-20261019T212008573534Z.json",
    "cash-memory-integration-api.json", "cash-memory-integration-api.md",
    "cash-memory-root-adoption.json", "cash-memory-fixture-plan.json",
    "cash-memory-fixture-plan.md", "cash-memory-windows-evidence-readback.json",
    "shared-memory-inplace-cash-memory.json", "update_context_v2_shared_memory.py",
    "count-utilization-contract.json", "count-utilization-contract.md",
    "count-utilization-root-sequencing.json", "clock-bracket-api.json",
    "clock-bracket-api.md", "clock-bracket-root-adoption.json",
]
folder = "cash-memory-linux-7b62f31f89b34a4c8606670e6c7cdead/"
names += [folder + name for name in (
    "receipt.json", "imports.json", "tests.xml", "run.log", "request.json",
    "create.json", "container.json", "image-inspect.json",
    "cleanup-inspect-d66c42186354.json",
)]
run4 = "cash-memory-windows4-20261019T213054332171Z"
names += [run4 + suffix for suffix in (
    ".json", ".child.py", ".stdout.log", ".stderr.log", ".completed.xml",
    ".measured-collection.json",
)]
names += ["cash-memory-windows-20261019T212303172481Z.json",
          "cash-memory-windows-20261019T212303172481Z.stderr.log",
          "cash-memory-windows2-20261019T212402569944Z.json",
          "cash-memory-windows2-20261019T212402569944Z.stderr.log",
          "cash-memory-windows3-20261019T212905434638Z.json",
          "cash-memory-windows3-20261019T212905434638Z.identity.json",
          "cash-memory-windows3-20261019T212905434638Z.stderr.log"]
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
output = HERE / "cash-memory-f7f03ab4-publication-input.json"
with output.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(output), "count": len(rows)}))
