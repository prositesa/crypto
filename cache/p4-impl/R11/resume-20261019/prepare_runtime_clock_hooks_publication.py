"""Build exact explicit source/shared-memory/evidence paths after the hook checkpoint."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
items = []


def add(local, kind, remote):
    path = Path(local) if Path(local).is_absolute() else ROOT / local
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), local
    items.append(dict(localPath=local, referenceKind=kind, gitPath=remote))


claim = json.loads((HERE / "runtime-clock-hooks-claim-scope.json").read_bytes())
for name in ("docs/HANDOFF.md", *claim["source_paths"], *claim["test_paths"]):
    add(name, "main", name)
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    add("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/" + name,
        "sync-state", "claude-memory/" + name)
evidence = json.loads((HERE / "runtime-clock-hooks-root-evidence.json").read_bytes())
names = set(evidence["proof_sha256"])
names.update((
    "runtime-clock-hooks-root-evidence.json", "runtime-clock-hooks-canonical-freeze.json",
    "runtime-clock-hooks-root-test-review.json", "runtime-clock-hooks-root-source-review.json",
    "runtime-clock-hooks-source-freeze.json", "runtime-clock-hooks-test-freeze-v2.json",
    "runtime-clock-hooks-api.json", "runtime-clock-hooks-api.md",
    "runtime-clock-hooks-root-adoption.json", "runtime-clock-hooks-claim-scope.json",
    "runtime-clock-hooks-test-migration-plan.json", "runtime-clock-hooks-test-migration-plan.md",
    "runtime-clock-hooks-test-consumers.json", "runtime-clock-hooks-source-resolutions.json",
    "runtime-clock-hooks-statics-first.json", "runtime-clock-hooks-statics-repair.json",
    "runtime-clock-hook-tests-timing-final-20261020T010810613283Z.json",
    "runtime-clock-hooks-independent-review.json", "runtime-clock-hooks-independent-review.md",
    "runtime-clock-hooks-os-scope-diagnosis.md", "runtime-clock-hooks-windows-scope-diagnosis.json",
    "runtime-clock-hooks-os-scope-amendment.json", "runtime-clock-hooks-os-repair-review.json",
    "runtime-clock-hooks-os-repair-review.md", "runtime-clock-hooks-reader-os-split-amendment.json",
    "runtime-clock-hooks-reader-os-split.diff", "read_runtime_clock_hooks_proofs.py",
    "freeze_runtime_clock_hooks.py", "amend_runtime_clock_hooks_os_scope.py",
    "checkpoint_runtime_clock_hooks.py", "shared-memory-inplace-runtime-clock-hooks-result.json",
    "runtime-clock-hooks-windows-ca-diagnosis.json", "runtime-clock-hooks-windows-ca-diagnosis.md",
    "runtime-clock-hooks-linux-isolated-import-diagnosis.json", "runtime-clock-hooks-linux-isolated-import-diagnosis.md",
    "runtime-clock-hooks-import-recheck-preparation.json", "runtime-clock-hooks-import-recheck-metadata-repair.json",
    "runtime-clock-hooks-project-source.pth", "check_runtime_clock_hooks_import_linux.py",
    "runtime-clock-hooks-import-recheck-pins.json", "prepare_clock_hooks_import_recheck.py",
    "repair_clock_hooks_import_metadata.py",
    "runtime-clock-hooks-import-recheck-review.json", "runtime-clock-hooks-import-recheck-review.md",
    "runtime-clock-hooks-peer-current-926-final.json",
    "runtime-clock-hooks-checkpoint-publication-review.json", "runtime-clock-hooks-checkpoint-publication-review.md",
    "runtime-clock-hooks-reader-observed-results-amendment.json", "runtime-clock-hooks-reader-observed-results.diff",
    "runtime-clock-hooks-runner-history/pre-actual-os-split/check_runtime_clock_hooks_windows.py",
    "runtime-clock-hooks-runner-history/pre-actual-os-split/check_runtime_clock_hooks_linux.py",
    "runtime-clock-hooks-runner-history/pre-actual-os-split/read_runtime_clock_hooks_proofs.py",
    "runtime-clock-hooks-runner-history/pre-actual-os-split/runtime-clock-hooks-linux-pins.json",
    "runtime-clock-hooks-runner-history/pre-actual-os-split/runtime-clock-hooks-runner-scope.json",
))
for name in sorted(names):
    add(".cache/p4-impl/R11/resume-20261019/" + name,
        "sync-state", "cache/p4-impl/R11/resume-20261019/" + name)
up = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
add(up, "sync-state", "cache/" + up.removeprefix(".cache/"))
assert len(items) == len({row["localPath"] for row in items})
out = HERE / "runtime-clock-hooks-publication-input.json"
batch_paths = []
for index in range(0, len(items), 64):
    batch_path = HERE / f"runtime-clock-hooks-publication-input-{index // 64 + 1:02}.json"
    with batch_path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(items[index:index + 64], stream, indent=2)
        stream.write("\n")
    batch_paths.append(str(batch_path))
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump({"explicit_paths": len(items), "bounded_batches": batch_paths, "items": items}, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "explicit_paths": len(items), "bounded_batches": batch_paths}))
