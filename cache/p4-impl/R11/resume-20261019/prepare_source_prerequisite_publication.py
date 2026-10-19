"""Explicit64 selected-path readback inputs, no whole-cache publication claim."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
main = ["docs/HANDOFF.md", "src/trader_domain/clock.py", "src/trader/risk/memory_store.py",
        "tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py",
        "tests/unit/risk/test_memory_store.py", "tests/architecture/test_tripwires.py"]
rows = [dict(localPath=name, referenceKind="main", gitPath=name) for name in main]
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}", referenceKind="sync-state", gitPath=f"claude-memory/{name}"))
names = [
    "source-prerequisite-api.json", "source-prerequisite-api.md",
    "source-prerequisite-root-adoption.json", "source-prerequisite-root-source-review.json",
    "source-prerequisite-root-test-review.json", "source-prerequisite-root-evidence.json",
    "source-prerequisite-source-freeze.json", "source-prerequisite-statics-final.json",
    "source-prerequisite-test-statics-first-20261019T233006218887Z.json",
    "source-prerequisite-test-statics-final-20261019T233123991130Z.json",
    "source-prerequisite-test-readiness.json", "source-prerequisite-test-readiness.md",
    "source-prerequisite-test-plan.json", "source-prerequisite-test-plan.md",
    "source-prerequisite-independent-review.json", "source-prerequisite-independent-review.md",
    "source-prerequisite-runner-review.json", "source-prerequisite-runner-review.md",
    "check_source_prerequisite_windows.py", "check_source_prerequisite_linux.py", "read_source_prerequisite_proofs.py",
    "source-prerequisite-canonical-freeze.json", "source-prerequisite-linux-pins.json",
    "freeze_source_prerequisite_checks.py", "shared-memory-inplace-source-prerequisite-result.json",
    "shared-memory-inplace-source-prerequisite-claim.json", "claim_source_prerequisites.py", "checkpoint_source_prerequisite.py",
    "temporal-compiler-concrete-api.json", "temporal-compiler-concrete-api.md", "temporal-compiler-concrete-root-disposition.json",
    "quality-publication-0338364c-publication.json",
    "source-prerequisite-source-history/first-clock.py-4991e63c",
    "source-prerequisite-source-history/first-memory_store.py-e08e883a",
    "source-prerequisite-test-history/test_probe_candidates-first-5a117147.py",
    "source-prerequisite-test-history/test_memory_publication_capture-first-be4abfd7.py",
    "source-prerequisite-review-history/design-9d36368a/source-prerequisite-independent-review.json",
    "source-prerequisite-review-history/design-9d36368a/source-prerequisite-independent-review.md",
    "source-prerequisite-review-history/preruntime-54fc0468/source-prerequisite-independent-review.json",
    "source-prerequisite-review-history/preruntime-54fc0468/source-prerequisite-independent-review.md",
    "source-prerequisite-runner-preparation.json",
]
evidence = json.loads((HERE / "source-prerequisite-root-evidence.json").read_bytes())
names += list(evidence["proof_sha256"])
for name in names:
    path = HERE / name
    assert path.is_file(), name
    relative = path.relative_to(ROOT).as_posix()
    rows.append(dict(localPath=relative, referenceKind="sync-state", gitPath=relative[1:]))
updater = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
rows.append(dict(localPath=updater, referenceKind="sync-state", gitPath=updater[1:]))
assert len(rows) == 64 and len({row["localPath"] for row in rows}) == 64
target = HERE / "source-prerequisite-publication-input.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(target), "count": len(rows)}))
