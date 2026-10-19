"""Explicit SAME-claim design/memory proof inputs; no growing source files."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
rows = [dict(localPath="docs/HANDOFF.md", referenceKind="main", gitPath="docs/HANDOFF.md")]
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}",
                     referenceKind="sync-state", gitPath=f"claude-memory/{name}"))
for name in (
    "stage-a-originals-api.json", "stage-a-originals-root-adoption.json",
    "stage-a-originals-independent-review.json", "stage-a-originals-independent-review.md",
    "stage-a-originals-history/proposal-6ce4f2cf/stage-a-originals-api.json",
    "source-read-contract.json", "source-read-contract.md", "source-owner-clock-amendment.json",
    "source-owner-clock-independent-review.json", "source-owner-clock-root-adoption.json",
    "source-owner-clock-history/source-read-contract-v3-9625d48d.json",
    "source-owner-clock-history/source-read-contract-v3-b3786af4.md",
    "shared-memory-inplace-stage-a-claim.json", "update_context_v2_shared_memory.py",
    "clock-bracket-036dffac-publication.json", "clock-bracket-independent-review.json",
    "clock-bracket-independent-review.md",
):
    path = (HERE / name).relative_to(ROOT).as_posix()
    assert (ROOT / path).is_file()
    rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
path = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
rows.append(dict(localPath=path, referenceKind="sync-state", gitPath=path[1:]))
output = HERE / "stage-a-claim-9223d1ac-publication-input.json"
with output.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2); stream.write("\n")
print(json.dumps({"input": str(output), "count": len(rows)}))
