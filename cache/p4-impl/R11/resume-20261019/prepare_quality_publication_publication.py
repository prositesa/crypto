"""Explicit bounded publication readback inputs; no cache sweep or whole-mirror claim."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
main_paths = ["docs/HANDOFF.md", "src/trader_domain/quality_publication.py",
              "src/trader/marketdata/publisher.py", "src/trader/marketdata/state.py",
              "tests/unit/marketdata/test_quality_publication.py"]
main_paths += ["tests/unit/marketdata/" + name + ".py" for name in (
    "test_publisher", "test_view", "test_state_listing", "test_state_unproven",
    "test_state_tops", "test_state_marks", "test_state_books")]
rows = [dict(localPath=name, referenceKind="main", gitPath=name) for name in main_paths]
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    rows.append(dict(localPath=f"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/{name}",
                     referenceKind="sync-state", gitPath=f"claude-memory/{name}"))
names = [
    "quality-publication-api.json", "quality-publication-api.md",
    "quality-publication-compatibility-amendment.json", "quality-publication-root-adoption.json",
    "quality-publication-root-source-review.json", "quality-publication-root-test-review.json",
    "quality-publication-root-evidence.json", "quality-publication-source-freeze.json",
    "quality-publication-statics-first.json", "quality-publication-statics-final.json",
    "quality-publication-test-statics-first-20261019T230859564649Z.json",
    "quality-publication-test-statics-final-20261019T231007931860Z.json",
    "quality-publication-test-statics-ready-20261019T231144871088Z.json",
    "quality-publication-test-readiness.json",
    "quality-publication-independent-review.json", "quality-publication-independent-review.md",
    "quality-publication-review-history/preruntime-27f82438/quality-publication-independent-review.json",
    "quality-publication-review-history/preruntime-27f82438/quality-publication-independent-review.md",
    "check_quality_publication_windows.py", "check_quality_publication_linux.py",
    "read_quality_publication_proofs.py", "quality-publication-linux-pins.json",
    "shared-memory-inplace-quality-publication-result.json",
    "shared-memory-inplace-quality-publication-claim.json",
    "claim_quality_publication.py", "checkpoint_quality_publication.py",
    "actual-source-owner-independent-review.json", "state-producer-seams-review.json",
    "state-producer-review-history/8820501d/state-producer-seams-review.json",
    "clock-plan-eab63569-publication.json",
]
evidence = json.loads((HERE / "quality-publication-root-evidence.json").read_bytes())
names += list(evidence["proof_sha256"])
names += [
    "quality-publication-source-history/first-quality_publication.py-4f1e92f7",
    "quality-publication-source-history/first-publisher.py-f6d68512",
    "quality-publication-source-history/first-state.py-a01a673d",
    "quality-publication-history/test-quality-publication-first-9d43ca66.py",
    "quality-publication-history/reviewed-5b96897b/quality-publication-api.json",
    "quality-publication-history/reviewed-5b96897b/quality-publication-api.md",
]
for name in names:
    target = HERE / name
    assert target.is_file(), name
    local = target.relative_to(ROOT).as_posix()
    rows.append(dict(localPath=local, referenceKind="sync-state", gitPath=local[1:]))
updater = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
rows.append(dict(localPath=updater, referenceKind="sync-state", gitPath=updater[1:]))
assert len(rows) == 64 and len({row["localPath"] for row in rows}) == 64
out = HERE / "quality-publication-0338364c-publication-input.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(rows, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "count": len(rows)}))
