"""Prepare explicit VirtualAccount publication inputs; root executes after review.

Standard library only. No Git, sync, tests, project imports, network, verifier,
directory walks, or publication assertion. Each verifier batch retains its exact
three-key entry schema and at most 64 items. First INFRA and static REDs remain
separate from the corrected actual 342/379 component results.
"""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PREFIX = ".cache/p4-impl/R11/resume-20261019/"
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
BATCH = 64
HANDOFF_SHA256 = "119bb360b1821efd3bfc47521a968d395474547cba1b09ca36f704252f7b83c0"
FINAL_FREEZE = "virtual-account-runtime-freeze-84536828a69641d18780550602742758"
FIRST_FREEZE = "virtual-account-runtime-freeze-7c77c91bc12c4319a361ec024001788f"
RAW_DIRECTORIES = frozenset((
    "virtual-account-windows-e272751fe99c405f8889f48faa52a0d1",
    "virtual-account-import-recheck-linux-cfcc2e966ecc4a03a22c8a77dee875cf",
    "virtual-account-windows-41e655848ef34dc0bbb6f684d7148d40",
    "virtual-account-import-recheck-linux-50a80502f5594291abff6aa4d3cb0898",
))

# Explicit finite component evidence; no future instrument-source proposal.
FIXED = """
virtual-account-claim-scope.json
virtual-account-root-adoption.json
virtual-account-genesis-api.json
virtual-account-genesis-api.md
virtual-account-genesis-test-plan.json
virtual-account-genesis-test-plan.md
virtual-account-genesis-test-seams.json
virtual-account-genesis-test-seams.md
virtual-account-seed-owner-review.json
virtual-account-seed-owner-review.md
virtual-account-genesis-independent-review.json
virtual-account-genesis-independent-review.md
virtual-account-native-independent-review.json
virtual-account-native-independent-review.md
virtual-account-runners-independent-review.json
virtual-account-runners-independent-review.md
virtual-account-runtime-independent-review.json
virtual-account-runtime-independent-review.md
virtual-account-root-runtime-evidence.json
virtual-account-first-infra-evidence.json
virtual-account-memory-preservation.json
virtual-account-test-readiness.json
virtual-account-constructor-baseline-probe.json
virtual-account-constructor-probe-startup-infra.json
virtual-account-focused-runner-proposal.json
virtual-account-focused-runner-proposal.md
shared-memory-inplace-virtual-account-genesis-claim.json
shared-memory-inplace-virtual-account-implementation-wip.json
shared-memory-inplace-virtual-account-runtime-result.json
virtual-account-root-baseline/tracked-before.json
virtual-account-root-baseline/HANDOFF.before.md
virtual-account-root-baseline/update_memory.before.py
virtual-account-root-baseline/before/src/trader/risk/memory_store.py
virtual-account-root-baseline/before/src/trader/admin/ctl/clock_service.py
virtual-account-runtime-checkpoint-before/HANDOFF.md
virtual-account-runtime-checkpoint-before/update_memory.py
virtual-account-root-first-syntax-valid/receipt.json
virtual-account-source-history/first-syntax-valid/receipt.json
virtual-account-source-history/pre-retained-projection-repair/capture-classification.json
virtual-account-source-history/pre-retained-projection-repair/virtual_account.py
virtual-account-test-history/first-syntax-valid/first-two-manifest.json
virtual-account-test-history/first-syntax-valid/last-two-manifest.json
virtual-account-test-statics-final-889ad205c3114877a1bc3ecc589483a0/first-to-final.diff
virtual-account-test-statics-first-f3bff94845634e669964fcb31f1032f9/safe-fix.stdout
virtual-account-test-statics-first-f3bff94845634e669964fcb31f1032f9/safe-fix.stderr
virtual-account-test-statics-first-f3bff94845634e669964fcb31f1032f9/format-repair.stdout
virtual-account-test-statics-first-f3bff94845634e669964fcb31f1032f9/format-repair.stderr
virtual-account-test-statics-first-f3bff94845634e669964fcb31f1032f9/remaining-ruff.stdout
virtual-account-test-statics-repair-62451bc8936f47e09f43205c22c3a4e8/ruff-fix.stdout
virtual-account-test-statics-repair-62451bc8936f47e09f43205c22c3a4e8/ruff-fix.stderr
virtual-account-test-statics-repair-62451bc8936f47e09f43205c22c3a4e8/format-repair.stdout
virtual-account-test-statics-repair-62451bc8936f47e09f43205c22c3a4e8/format-repair.stderr
virtual-account-owned-freeze-967ce8be11f84e69a62f32dd5454375b/receipt.json
virtual-account-owned-freeze-967ce8be11f84e69a62f32dd5454375b/clock-forward-preservation.json
virtual-account-runner-preparation/receipt.json
virtual-account-runner-preparation/refinement.json
virtual-account-runner-preparation/final-receipt.json
virtual-account-runner-preparation/final-receipt-before-refinement-reference-15bc0940.json
virtual-account-runner-preparation/linux-child.py
virtual-account-runner-preparation/windows-child.py
virtual-account-runner-preparation/first-candidates/check_virtual_account_linux.py
virtual-account-runner-preparation/first-candidates/check_virtual_account_windows.py
virtual-account-runner-preparation/intermediate-linux-7692249b.py
virtual-account-runner-preparation/intermediate-windows-d382e85e.py
virtual-account-runner-preparation/final-check_virtual_account_linux.py
virtual-account-runner-preparation/final-check_virtual_account_windows.py
virtual-account-runner-preparation/pre-unused-aux-repair/check_virtual_account_linux.py
virtual-account-runner-preparation/pre-unused-aux-repair/check_virtual_account_windows.py
virtual-account-runner-preparation/pre-unused-aux-repair/final-receipt.json
virtual-account-runner-preparation/pre-unused-aux-repair/repair-receipt.json
virtual-account-runner-preparation/pre-unused-aux-repair/repaired-check_virtual_account_linux.py
virtual-account-runner-preparation/pre-unused-aux-repair/repaired-check_virtual_account_windows.py
virtual-account-runtime-reader-history/first-label-assumption/failure.json
virtual-account-runtime-reader-history/first-label-assumption/read_virtual_account_runtime_results.py
claim_virtual_account_genesis.py
write_virtual_account_genesis_api.py
checkpoint_virtual_account_wip.py
check_virtual_account_root_statics.py
prove_virtual_account_memory_preservation.py
freeze_virtual_account_runtime.py
prepare_virtual_account_runners.py
refine_virtual_account_runners.py
repair_virtual_account_unused_auxiliary.py
check_virtual_account_windows.py
check_virtual_account_linux.py
read_virtual_account_first_infra.py
read_virtual_account_runtime_results.py
checkpoint_virtual_account_runtime.py
verify_checkpoint_publication.py
prepare_virtual_account_publication.py
""".split()

ROOT_STATIC_DIRS = (
    "virtual-account-root-statics-2c79b12c6e7f4dc9bab431c2c8e3d419",
    "virtual-account-root-statics-57519bf7bcb243d0bf2fc93571244f0e",
    "virtual-account-root-statics-db222c4d9d1e4fa3be6b1caf27e77f6d",
)
OWNED_STATIC_DIRS = (
    ("virtual-account-owned-statics-first-681d71cbe122469fa993c8ef44eec9bb", 3),
    ("virtual-account-owned-statics-repaired-350fd991cacd4fafac8709f0422934c3", 4),
    ("virtual-account-owned-statics-private-3fddbaeaa21f42ac81c068ec1cd01bb5", 3),
    ("virtual-account-owned-statics-final-1ed6a9549c594415999117ed43099710", 3),
)
TEST_STATIC_DIRS = (
    "virtual-account-test-statics-first-f3bff94845634e669964fcb31f1032f9",
    "virtual-account-test-statics-repair-62451bc8936f47e09f43205c22c3a4e8",
    "virtual-account-test-statics-final-889ad205c3114877a1bc3ecc589483a0",
    "virtual-account-test-statics-isolated-f044fd442f7845a1841a3008eb1ae9fe",
)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def relative_cache(value: str) -> str:
    """Only literal existing files inside this evidence directory are admissible."""
    path = Path(value)
    if path.is_absolute():
        return path.resolve(strict=True).relative_to(HERE).as_posix()
    text = value.replace("\\", "/")
    if text.startswith(PREFIX):
        text = text[len(PREFIX):]
    pure = PurePosixPath(text)
    if (not text or pure.is_absolute() or str(pure) != text
            or any(x in {".", ".."} for x in pure.parts) or ":" in text or "\x00" in text):
        raise ValueError(f"nonliteral evidence path: {value}")
    return text


def read(relative: str) -> dict:
    value = json.loads((HERE / relative_cache(relative)).read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {relative}")
    return value


def main() -> int:
    scope = read("virtual-account-root-adoption.json")["scope"]
    sources, tests = scope["source_paths"], scope["test_paths"]
    if len(sources) != 5 or len(tests) != 4 or len(set(sources + tests)) != 9:
        raise ValueError("expected exact adopted five-source/four-test component")
    names = set(FIXED)

    def checked_reference(reference: dict) -> str:
        relative = relative_cache(reference["path"])
        if digest(HERE / relative) != reference["sha256"]:
            raise ValueError(f"referenced evidence changed: {relative}")
        names.add(relative)
        return relative

    evidence = read("virtual-account-root-runtime-evidence.json")
    infra = read(checked_reference(evidence["first_infra"]))
    final_name = checked_reference(evidence["freeze"])
    first_name = checked_reference(infra["first_freeze"])
    if final_name != FINAL_FREEZE + "/receipt.json" or first_name != FIRST_FREEZE + "/receipt.json":
        raise ValueError("unexpected actual runtime freeze directories")
    final, first = read(final_name), read(first_name)
    pins = final["source_pins"] | final["test_pins"]
    if set(final["source_pins"]) != set(sources) or set(final["test_pins"]) != set(tests):
        raise ValueError("final frozen paths differ from adoption")
    if first["source_pins"] | first["test_pins"] != pins:
        raise ValueError("original INFRA and corrected runs did not use identical nine files")
    for name, expected in pins.items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"current source/test differs: {name}")
    if digest(ROOT / "docs/HANDOFF.md") != HANDOFF_SHA256:
        raise ValueError("checkpoint HANDOFF changed after reviewed 4a21c60c")
    for frozen in (first, final):
        for reference in frozen["source_artifacts"].values():
            checked_reference(reference)
        checked_reference(frozen["test_readiness"])
        checked_reference(frozen["test_static"])
    # First runner review has a genuine older version; validate that historical
    # file rather than incorrectly comparing its old hash to the living review.
    for reference in final["review_artifacts"]:
        checked_reference(reference)
    old_review = "virtual-account-review-history/helpers-preruntime-0eeca179/virtual-account-runners-independent-review.json"
    if digest(HERE / old_review) != first["review_artifacts"][1]["sha256"]:
        raise ValueError("original helper review preservation differs")
    for directory in (FIRST_FREEZE, FINAL_FREEZE):
        names.update(f"{directory}/{leaf}" for leaf in
                     ("receipt.json", "canonical-inputs.json", "windows-pins.json", "linux-pins.json"))
    for name, expected in pins.items():
        relative = f"{FINAL_FREEZE}/reviewed/{name}"
        if digest(HERE / relative) != expected:
            raise ValueError("final reviewed source/test copy differs")
        names.add(relative)
    for family in ("windows", "linux"):
        if digest(HERE / f"check_virtual_account_{family}.py") != final["wrapper_pins"][family]:
            raise ValueError("current actual runtime helper differs from final freeze")

    raw_parents = set()
    for actual in (infra, evidence):
        for name, expected in actual["raw_proof_sha256"].items():
            relative = relative_cache(name)
            parent = PurePosixPath(relative).parent.as_posix()
            if parent not in RAW_DIRECTORIES or digest(HERE / relative) != expected:
                raise ValueError(f"original raw proof changed or escaped explicit four packets: {relative}")
            raw_parents.add(parent)
            names.add(relative)
    if raw_parents != RAW_DIRECTORIES:
        raise ValueError("missing original INFRA or corrected Windows/Linux packet")

    for suffix in ("json", "md"):
        names.add(f"virtual-account-genesis-api-history/pre-root-finite-corrections-5f6ec8d3/virtual-account-genesis-api.{suffix}")
        for directory in ("pre-cash-fixture-precision-bd71811b", "pre-final-api-e70f9017",
                          "pre-reentry-clone-precision-acb05cdd"):
            names.add(f"virtual-account-genesis-test-plan-history/{directory}/virtual-account-genesis-test-plan.{suffix}")
    names.add("virtual-account-genesis-api-history/first-readable/virtual-account-genesis-api.md")
    for directory in ("helpers-initial-d78cb8a6", "helpers-preruntime-0eeca179"):
        names.update(f"virtual-account-review-history/{directory}/{leaf}" for leaf in
                     ("virtual-account-runners-independent-review.json",
                      "virtual-account-runners-independent-review.md", "preservation.json"))
    for directory, field in (("virtual-account-root-first-syntax-valid", "paths"),
                             ("virtual-account-source-history/first-syntax-valid", "source_pins")):
        for name, meta in read(f"{directory}/receipt.json")[field].items():
            expected = meta["sha256"] if isinstance(meta, dict) else meta
            if name not in sources or digest(HERE / f"{directory}/{name}") != expected:
                raise ValueError("first syntax-valid source copy differs")
            names.add(f"{directory}/{name}")
    readiness = read(final["test_readiness"]["path"])
    if set(readiness["files"]) != set(tests):
        raise ValueError("test readiness scope differs")
    for name, meta in readiness["files"].items():
        for field, expected in (("first_bytes", meta["first_sha256"]), ("frozen_bytes", meta["sha256"])):
            relative = relative_cache(meta[field])
            if digest(HERE / relative) != expected:
                raise ValueError(f"preserved test copy differs: {relative}")
            names.add(relative)
        names.add(f"{TEST_STATIC_DIRS[0]}/candidate/{name}")
    for directory in ROOT_STATIC_DIRS:
        names.update(f"{directory}/{leaf}" for leaf in ("result.json", "0.log", "1.log", "2.log"))
    for name in read("virtual-account-root-first-syntax-valid/receipt.json")["paths"]:
        names.add(f"{ROOT_STATIC_DIRS[0]}/source/{name}")
    for directory, count in OWNED_STATIC_DIRS:
        names.add(f"{directory}/receipt.json")
        names.update(f"{directory}/{index}.{stream}.txt" for index in range(count)
                     for stream in ("stdout", "stderr"))
    for name in read("virtual-account-source-history/first-syntax-valid/receipt.json")["source_pins"]:
        names.add(f"{OWNED_STATIC_DIRS[0][0]}/candidate/{name}")
    for directory in TEST_STATIC_DIRS:
        names.add(f"{directory}/result.json")
        names.update(f"{directory}/{tool}.{stream}" for tool in ("ruff", "format", "mypy")
                     for stream in ("stdout", "stderr"))

    items: list[dict[str, str]] = []
    hashes: dict[str, dict[str, object]] = {}

    def add(local: str, kind: str, remote: str) -> None:
        path = Path(local) if Path(local).is_absolute() else ROOT / local
        if not path.is_file() or path.is_symlink() or path.is_junction():
            raise ValueError(f"missing/nonregular explicit input: {local}")
        # Inspect only ancestors of the literal selected file, never walk a tree.
        cursor = path
        boundary = ROOT if path.is_relative_to(ROOT) else MEMORY
        if boundary != ROOT and path.parent != MEMORY:
            raise ValueError("input outside repository and exact SAME memory files")
        while cursor != boundary:
            if cursor.is_symlink() or cursor.is_junction():
                raise ValueError("linked explicit input refused")
            cursor = cursor.parent
        if boundary.is_symlink() or boundary.is_junction():
            raise ValueError("linked input boundary refused")
        items.append({"localPath": local, "referenceKind": kind, "gitPath": remote})
        hashes[local] = {"sha256": digest(path), "bytes": path.stat().st_size}

    for name in ("docs/HANDOFF.md", *sources, *tests):
        add(name, "main", name)
    memory_receipt = read("shared-memory-inplace-virtual-account-runtime-result.json")
    memory_rows = {row["path"].replace("\\", "/"): row for row in memory_receipt["results"]}
    if set(memory_rows) != {(MEMORY / name).as_posix() for name in ("MEMORY.md", "project_ai-trader-desktop.md")}:
        raise ValueError("runtime memory receipt does not name exactly SAME two files")
    for local, row in memory_rows.items():
        if row["outside_updated_region_exact"] is not True or digest(Path(local)) != row["sha256_after"]:
            raise ValueError("SAME memory checkpoint differs from actual in-place update")
        add(local, "sync-state", "claude-memory/" + Path(local).name)
    for name in sorted(names):
        relative = relative_cache(name)
        add(PREFIX + relative, "sync-state", "cache/" + PREFIX.removeprefix(".cache/") + relative)
    updater = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
    add(updater, "sync-state", "cache/" + updater.removeprefix(".cache/"))
    if len(items) != len({row["localPath"] for row in items}):
        raise ValueError("duplicate explicit publication input")
    batches = [HERE / f"virtual-account-publication-input-{index // BATCH + 1:02}.json"
               for index in range(0, len(items), BATCH)]
    output = HERE / "virtual-account-publication-input.json"
    if output.exists() or any(path.exists() for path in batches):
        raise FileExistsError("exclusive VirtualAccount publication inputs already exist")
    for index, path in enumerate(batches):
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(items[index * BATCH:(index + 1) * BATCH], stream, indent=2)
            stream.write("\n")
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"utc": datetime.now(timezone.utc).isoformat(), "explicit_paths": len(items),
                   "bounded_batches": [str(path) for path in batches], "items": items,
                   "local_input_hashes": hashes, "generator_sha256": digest(Path(__file__)),
                   "scope": "Explicit ten-main/SAME-two and finite flat-genesis evidence only. "
                            "Original zero-case INFRA and static REDs retained; corrected actual342/379. "
                            "No Git/sync/verifier/tests/network/project imports or whole-cache/home scan. "
                            "No completeR11/ENTRY/durability/remote-publication assertion."}, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"path": str(output), "explicit_paths": len(items),
                      "bounded_batches": [str(path) for path in batches]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
