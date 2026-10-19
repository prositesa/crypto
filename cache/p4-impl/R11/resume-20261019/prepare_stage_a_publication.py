"""Explicit Stage A result publication inputs, including actual SAME memory and raw proofs."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
rows = [dict(localPath=path, referenceKind="main", gitPath=path) for path in (
    "docs/HANDOFF.md", "src/trader/risk/stage_a.py", "tests/unit/risk/test_stage_a.py")]
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}",
                     referenceKind="sync-state", gitPath=f"claude-memory/{name}"))
names = [
    "stage-a-originals-api.json", "stage-a-originals-root-adoption.json",
    "stage-a-originals-independent-review.json", "stage-a-originals-independent-review.md",
    "stage-a-independent-review.json", "stage-a-independent-review.md",
    "stage-a-source-freeze.json", "stage-a-statics-first.json",
    "stage-a-statics-repair-first.json", "stage-a-statics-final.json",
    "stage-a-root-source-review.json", "stage-a-root-test-review.json",
    "stage-a-root-evidence.json", "stage-a-linux-pins.json",
    "stage-a-test-statics-first-20261019T221505731672Z.json",
    "stage-a-test-statics-first-20261019T221505731672Z-candidate.py",
    "stage-a-test-statics-final-20261019T221720549524Z.json",
    "stage-a-source-history/stage-a-first-4569cc48.py",
    "check_stage_a_linux.py", "check_stage_a_windows.py", "read_stage_a_proofs.py",
    "shared-memory-inplace-stage-a-result.json", "update_context_v2_shared_memory.py",
    "source-read-contract.json", "source-read-contract.md",
    "source-owner-clock-root-adoption.json", "stage-a-claim-9223d1ac-publication.json",
]
names += ["stage-a-linux-886d521a8e8246138db7dd17445bd4ba/" + name for name in (
    "receipt.json", "imports.json", "tests.xml", "container.json", "run.log",
    "cleanup-inspect-a75d9db5a502.json", "request.json", "create.json", "image-inspect.json")]
names += ["stage-a-windows-328ab43d91954b04a949f9ebb301144b/" + name for name in (
    "receipt.json", "identity.json", "collection.json", "tests.xml", "stdout.txt", "stderr.txt", "child.py")]
for name in names:
    path = (HERE / name).relative_to(ROOT).as_posix()
    assert (ROOT / path).is_file(), path
    rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
path = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
assert len(rows) <= 64 and len({row["localPath"] for row in rows}) == len(rows)
out = HERE / "stage-a-e2bde7df-publication-input.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2); stream.write("\n")
print(json.dumps({"input": str(out), "count": len(rows)}))
