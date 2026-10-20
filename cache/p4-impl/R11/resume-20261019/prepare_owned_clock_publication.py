"""Build a bounded explicit readback list; never claims the entire cache mirrored."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
cache = ".cache/p4-impl/R11/resume-20261019/"
items = []
def add(local, kind, remote):
    assert (Path(local) if Path(local).is_absolute() else ROOT / local).is_file(), local
    items.append(dict(localPath=local, referenceKind=kind, gitPath=remote))
for name in (
    "docs/HANDOFF.md", "src/trader/risk/memory_store.py", "src/trader/risk/clock_source.py",
    "tests/unit/risk/test_owned_clock_source.py", "tests/unit/risk/test_memory_store.py",
    "tests/unit/risk/test_cash_memory.py", "tests/unit/risk/test_memory_publication_capture.py",
):
    add(name, "main", name)
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    add("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/" + name,
        "sync-state", "claude-memory/" + name)
e = json.loads((HERE / "owned-clock-root-evidence.json").read_bytes())
names = list(e["proof_sha256"])
names += [
    "owned-clock-root-evidence.json", "owned-clock-controller-independent-review.json",
    "owned-clock-controller-independent-review.md", "owned-clock-controller-api.json",
    "owned-clock-controller-api.md", "owned-clock-controller-root-adoption.json",
    "owned-clock-controller-source-freeze.json", "owned-clock-root-source-review.json",
    "owned-clock-root-fixture-review.json", "owned-clock-root-test-review.json",
    "owned-clock-canonical-freeze.json", "owned-clock-linux-pins.json",
    "owned-clock-test-readiness.json", "owned-clock-controller-statics-first.json",
    "owned-clock-controller-statics-repair.json",
    "owned-clock-test-statics-first-20261019T235255577286Z.json",
    "owned-clock-test-statics-closed-20261019T235515640184Z.json",
    "owned-clock-test-history/test_owned_clock_source-first-6121ee46c136.py",
    "owned-clock-controller-source-history/first-syntax-valid/clock_source.py",
    "owned-clock-controller-source-history/first-syntax-valid/memory_store.py",
    "owned-clock-controller-review-history/design-ea748820/owned-clock-controller-independent-review.json",
    "owned-clock-controller-review-history/design-ea748820/owned-clock-controller-independent-review.md",
    "owned-clock-controller-review-history/preruntime-5ea45587/owned-clock-controller-independent-review.json",
    "owned-clock-controller-review-history/preruntime-5ea45587/owned-clock-controller-independent-review.md",
    "owned-clock-controller-runner-review.json", "owned-clock-controller-runner-review.md",
    "check_owned_clock_windows.py", "check_owned_clock_linux.py", "read_owned_clock_proofs.py",
    "freeze_owned_clock_checks.py", "checkpoint_owned_clock.py",
    "shared-memory-inplace-owned-clock-result.json",
    "owned-clock-runner-scope-amendment.json", "owned-clock-root-source-review-helper-repair.json",
    "owned-clock-controller-test-plan.json", "owned-clock-controller-test-plan.md",
    "owned-clock-controller-history/update-memory-before-owned-clock-result.py",
    "owned-clock-controller-history/first-child-cas-draft-3f85d9c7cfd9.json",
    "owned-clock-helper-history/root-source-review-first-before-selector-repair.py",
    "owned-clock-test-first-to-frozen-display.diff",
]
assert len(names) == len(set(names))
for name in names:
    add(cache + name, "sync-state", "cache/p4-impl/R11/resume-20261019/" + name)
up = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
add(up, "sync-state", "cache/" + up.removeprefix(".cache/"))
assert len(items) <= 64, len(items)
out = HERE / "owned-clock-publication-input.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(items, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "explicit_paths": len(items)}))
