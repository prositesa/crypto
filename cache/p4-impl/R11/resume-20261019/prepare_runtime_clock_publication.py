"""Build64 explicit existing-source/memory/evidence readback paths after sync."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
items = []
def add(local, kind, remote):
    assert (Path(local) if Path(local).is_absolute() else ROOT / local).is_file(), local
    items.append(dict(localPath=local, referenceKind=kind, gitPath=remote))
for name in ("docs/HANDOFF.md", "src/trader_domain/clock_service.py", "src/trader/admin/ctl/clock_service.py", "tests/unit/ctl/test_clock_service.py"):
    add(name, "main", name)
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    add("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/" + name,
        "sync-state", "claude-memory/" + name)
e = json.loads((HERE / "runtime-clock-root-evidence.json").read_bytes())
names = list(e["proof_sha256"])
names += [
    "runtime-clock-root-evidence.json", "runtime-clock-canonical-freeze.json",
    "runtime-clock-linux-pins.json", "runtime-clock-root-test-review.json",
    "runtime-clock-root-source-review.json", "runtime-clock-bootstrap-api-v2.json",
    "runtime-clock-bootstrap-api-v2.md", "runtime-clock-bootstrap-root-adoption.json",
    "runtime-clock-bootstrap-source-freeze.json", "runtime-clock-bootstrap-independent-review.json",
    "runtime-clock-bootstrap-independent-review.md", "runtime-clock-bootstrap-runner-review.json",
    "runtime-clock-bootstrap-runner-review.md", "runtime-clock-bootstrap-statics-first.json",
    "runtime-clock-bootstrap-statics-repair.json", "clock-service-test-readiness.json",
    "clock-service-test-readiness.md", "clock-service-test-statics-first-20261020T002844020329Z.json",
    "clock-service-test-statics-closed2-20261020T003032752217Z.json",
    "clock-service-test-first-to-final.diff",
    "clock-service-test-statics-syntax-20261020T002809362744Z.candidate.py",
    "runtime-clock-bootstrap-source-history/first-syntax-valid/domain.py",
    "runtime-clock-bootstrap-source-history/first-syntax-valid/admin.py",
    "runtime-clock-bootstrap-review-history/design-5ce6dbe7/runtime-clock-bootstrap-independent-review.json",
    "runtime-clock-bootstrap-review-history/design-5ce6dbe7/runtime-clock-bootstrap-independent-review.md",
    "runtime-clock-bootstrap-review-history/source-fa3974f2/runtime-clock-bootstrap-independent-review.json",
    "runtime-clock-bootstrap-review-history/source-fa3974f2/runtime-clock-bootstrap-independent-review.md",
    "runtime-clock-bootstrap-review-history/preruntime-78a64e2b/runtime-clock-bootstrap-independent-review.json",
    "runtime-clock-bootstrap-review-history/preruntime-78a64e2b/runtime-clock-bootstrap-independent-review.md",
    "check_runtime_clock_windows.py", "check_runtime_clock_linux.py",
    "read_runtime_clock_proofs.py", "freeze_runtime_clock_checks.py",
    "prepare_runtime_clock_runners.py",
    "runtime-clock-bootstrap-history/prepare-runners-first-before-origin-scope.py",
    "runtime-clock-runner-preparation-history.json", "runtime-clock-decoded-child-review.json",
    "runtime-clock-bootstrap-current-read.json", "checkpoint_runtime_clock_bootstrap.py",
    "shared-memory-inplace-runtime-clock-bootstrap-result.json",
    "runtime-clock-bootstrap-test-plan-v2.json", "runtime-clock-bootstrap-test-plan-v2.md",
    "runtime-clock-bootstrap-api.json", "runtime-clock-bootstrap-api.md",
]
assert len(names) == len(set(names))
for name in names:
    add(".cache/p4-impl/R11/resume-20261019/" + name, "sync-state", "cache/p4-impl/R11/resume-20261019/" + name)
up = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
add(up, "sync-state", "cache/" + up.removeprefix(".cache/"))
assert len(items) == 64, len(items)
out = HERE / "runtime-clock-publication-input.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(items, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "explicit_paths": len(items)}))
