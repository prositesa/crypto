"""Prepare explicit market-source publication inputs after root's commit and normal sync.

This helper does not run Git, sync, the verifier, tests, imports of project code,
or a home scan. It writes NEW input lists only. The existing verifier retains
its exact three-key entry schema and its maximum of 64 entries per invocation.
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

# Explicit finite checkpoint evidence. Living reviews are read at execution,
# while their actual historical counterparts remain separate inputs.
FIXED = """
market-source-native-api.json
market-source-native-api.md
market-source-interface-handshake.json
market-source-owner-cutset.json
market-source-owner-cutset.md
market-source-claim-scope.json
market-source-root-adoption.json
market-source-first-runtime-repair-adoption.json
market-source-test-migration-plan.json
market-source-test-migration-plan.md
market-source-constructor-consumers.json
market-source-source-freeze.json
market-source-tests-readiness.json
market-source-tests-readiness.md
market-source-tests-runtime-repair-readiness.json
market-source-tests-runtime-repair-readiness.md
market-source-root-financial-preservation.json
market-source-root-legacy-count-correction.json
market-source-root-runtime-evidence.json
market-source-native-independent-review.json
market-source-native-independent-review.md
market-source-producers-independent-review.json
market-source-producers-independent-review.md
market-source-root-prefix-independent-review.json
market-source-root-prefix-independent-review.md
market-source-root-initial-independent-review.json
market-source-root-initial-independent-review.md
market-source-handover-independent-review.json
market-source-handover-independent-review.md
market-source-runners-independent-review.json
market-source-runners-independent-review.md
market-source-freezer-independent-review.json
market-source-freezer-independent-review.md
market-source-runtime-repair-independent-review.json
market-source-runtime-repair-independent-review.md
market-source-repair-freezer-independent-review.json
market-source-repair-freezer-independent-review.md
market-source-repaired-tests-independent-review.json
market-source-repaired-tests-independent-review.md
market-source-first-windows-root-read.json
market-source-first-windows-triage.json
market-source-first-windows-triage.md
market-source-repairs-root-preruntime-review.json
market-source-runtime-repair-candidates.json
market-source-runtime-repair-candidates.diff
market-source-two-test-repair-applied.json
market-source-two-test-repair-statics.json
market-source-two-test-repair-ruff.log
market-source-two-test-repair-format.log
market-source-two-test-repair-mypy.log
market-source-clock-test-repair-candidate/receipt.json
market-source-clock-test-repair-candidate/candidate.diff
market-source-clock-test-repair-candidate/before/tests/unit/risk/test_owned_clock_source.py
market-source-clock-test-repair-candidate/candidate/tests/unit/risk/test_owned_clock_source.py
market-source-test-history/first-runtime-red-two-tests/manifest.json
market-source-test-history/first-runtime-red-two-tests/tests/unit/risk/test_market_source.py
market-source-test-history/first-runtime-red-two-tests/tests/unit/marketdata/test_owned_source_values.py
market-source-test-history/first-syntax-valid/manifest.json
market-source-source-history/first-syntax-valid/proof.json
market-source-statics-first.json
market-source-tests-first-statics.json
market-source-tests-first-mypy.json
market-source-tests-first-ruff.log
market-source-tests-first-format.log
market-source-tests-first-mypy.log
market-source-tests-ruff-final2.log
market-source-tests-format-final2.log
market-source-tests-mypy-final.log
market-source-tests-final-comment-proof.json
market-source-tests-registry-first-statics.json
market-source-tests-registry-final-statics.json
market-source-tests-ruff-registry-first.log
market-source-tests-format-registry-first.log
market-source-tests-mypy-registry-first.log
market-source-tests-ruff-registry-final.log
market-source-tests-format-registry-final.log
market-source-tests-mypy-registry-final.log
market-source-runner-scope.json
market-source-root-baseline/tracked-before.json
shared-memory-inplace-market-source-claim.json
shared-memory-inplace-market-source-runtime-repair-claim.json
shared-memory-inplace-market-source-runtime-result.json
market-source-first-runtime-repair-claim/receipt.json
market-source-first-runtime-repair-claim/before/tests/unit/risk/test_owned_clock_source.py
adopt_market_source_values.py
adopt_market_source_runtime_repairs.py
claim_market_source_values.py
claim_market_source_runtime_repairs.py
freeze_market_source_runtime.py
freeze_market_source_repairs.py
check_market_source_windows.py
check_market_source_linux.py
check_market_source_repair_windows.py
check_market_source_repair_linux.py
prepare_market_source_runners.py
prepare_market_source_repair_runners.py
read_market_source_runtime_results.py
checkpoint_market_source_runtime.py
verify_checkpoint_publication.py
prepare_market_source_publication.py
""".split()


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def relative_cache(value: str) -> str:
    """Allow only literal files below this existing evidence directory."""
    path = Path(value)
    if path.is_absolute():
        return path.resolve(strict=True).relative_to(HERE).as_posix()
    text = value.replace("\\", "/")
    if text.startswith(PREFIX):
        text = text[len(PREFIX):]
    pure = PurePosixPath(text)
    if pure.is_absolute() or str(pure) != text or any(x in {".", ".."} for x in pure.parts):
        raise ValueError(f"nonliteral evidence path: {value}")
    if ":" in text or "\x00" in text:
        raise ValueError("invalid evidence path")
    return text


def read(relative: str) -> dict:
    path = HERE / relative_cache(relative)
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {relative}")
    return value


def main() -> int:
    adoption = read("market-source-first-runtime-repair-adoption.json")
    scope = adoption["scope"]
    sources, tests = scope["source_paths"], scope["test_paths"]
    if len(sources) != 15 or len(tests) != 17 or len(set(sources + tests)) != 32:
        raise ValueError("expected exact adopted 15-source/17-test scope")
    evidence = read("market-source-root-runtime-evidence.json")
    final_name = relative_cache(evidence["final_freeze"]["path"])
    if digest(HERE / final_name) != evidence["final_freeze"]["sha256"]:
        raise ValueError("final runtime freeze differs from root evidence")
    final = read(final_name)
    if set(final["source_pins"]) != set(sources) or set(final["test_pins"]) != set(tests):
        raise ValueError("adopted paths differ from final frozen runtime paths")
    for name, expected in (final["source_pins"] | final["test_pins"]).items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"current checkpoint source/test changed: {name}")

    names = set(FIXED)
    names.add(final_name)
    first_name = relative_cache(final["first_runtime_freeze"]["path"])
    first = read(first_name)
    names.add(first_name)
    for frozen in (first, final):
        directory = Path(relative_cache(frozen["test_freeze"]["path"])).parent
        del directory  # Receipt paths below are explicit, never a directory walk.
        for field in ("producer_freeze", "root_static", "test_freeze"):
            names.add(relative_cache(frozen[field]["path"]))
        for review in frozen["review_artifacts"]:
            names.add(relative_cache(review["path"]))
        freeze_dir = Path(first_name if frozen is first else final_name).parent.as_posix()
        names.update(f"{freeze_dir}/{name}" for name in ("windows-pins.json", "linux-pins.json"))
    readiness = read(final["test_freeze"]["path"])
    names.add(relative_cache(readiness["root_clock_statics"]["path"]))

    # Root's exact raw proof map covers BOTH original RED legs and BOTH repaired
    # 148-case legs. Preserve those errors and all byte-pinned originals.
    run_dirs = set()
    for name, expected in evidence["proof_sha256"].items():
        relative = relative_cache(name)
        if digest(HERE / relative) != expected:
            raise ValueError(f"original raw runtime proof changed: {relative}")
        names.add(relative)
        run_dirs.add(PurePosixPath(relative).parent.as_posix())
    if len(run_dirs) != 4:
        raise ValueError("expected exactly original Windows/Linux and repaired Windows/Linux")
    for directory in run_dirs:
        if "windows-" in directory:
            names.add(f"{directory}/child.py")
        else:
            names.update(f"{directory}/{name}" for name in
                         ("request.json", "create.json", "container.json", "image.json", "image-inspect.json"))
            request = read(f"{directory}/request.json")
            # Cleanup filenames are fixed in the two observed immutable legs.
            cleanup = ("cleanup-inspect-7471a13c281f.json" if "values-import-" in directory
                       else "cleanup-inspect-abe1026dbb3c.json")
            names.add(f"{directory}/{cleanup}")
            del request  # Included raw; not a source of arbitrary additional paths.

    for directory in ("design-e6e829d5", "preruntime-8a32d409", "preruntime-count-metadata-79547a3e"):
        names.update(f"market-source-review-history/{directory}/{name}" for name in
                     ("market-source-native-independent-review.json", "market-source-native-independent-review.md"))
    names.update(f"market-source-review-history/{directory}/preservation.json" for directory in
                 ("design-e6e829d5", "preruntime-8a32d409"))
    first_tests = read("market-source-test-history/first-syntax-valid/manifest.json")
    for name, meta in first_tests["files"].items():
        relative = relative_cache(meta["history"])
        if name not in tests or digest(HERE / relative) != meta["sha256"]:
            raise ValueError("first syntax-valid test preservation differs")
        names.add(relative)
    first_sources = read("market-source-source-history/first-syntax-valid/proof.json")
    for name, meta in first_sources["source_pins"].items():
        relative = "market-source-source-history/first-syntax-valid/" + name
        if name not in sources or digest(HERE / relative) != meta["sha256"]:
            raise ValueError("first syntax-valid producer preservation differs")
        names.add(relative)
    for tool in ("ruff", "format", "mypy"):
        names.update(f"market-source-statics-first/{tool}.{stream}" for stream in ("stdout", "stderr"))
    for directory in ("market-source-runner-identity-repair", "market-source-handover-repair",
                      "market-source-callback-repair"):
        names.add(f"{directory}/receipt.json")

    items: list[dict[str, str]] = []
    hashes: dict[str, dict[str, object]] = {}

    def add(local: str, kind: str, remote: str) -> None:
        path = Path(local) if Path(local).is_absolute() else ROOT / local
        if not path.is_file() or path.is_symlink() or path.is_junction():
            raise ValueError(f"missing/nonregular explicit input: {local}")
        cursor = path
        while cursor != ROOT and cursor.is_relative_to(ROOT):
            if cursor.is_symlink() or cursor.is_junction():
                raise ValueError("linked explicit input refused")
            cursor = cursor.parent
        items.append({"localPath": local, "referenceKind": kind, "gitPath": remote})
        hashes[local] = {"sha256": digest(path), "bytes": path.stat().st_size}

    for name in ("docs/HANDOFF.md", *sources, *tests):
        add(name, "main", name)
    for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
        add((MEMORY / name).as_posix(), "sync-state", "claude-memory/" + name)
    for name in sorted(names):
        relative = relative_cache(name)
        add(PREFIX + relative, "sync-state", "cache/" + PREFIX.removeprefix(".cache/") + relative)
    updater = ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
    add(updater, "sync-state", "cache/" + updater.removeprefix(".cache/"))
    if len(items) != len({row["localPath"] for row in items}):
        raise ValueError("duplicate explicit publication input")
    batches = [HERE / f"market-source-publication-input-{index // BATCH + 1:02}.json"
               for index in range(0, len(items), BATCH)]
    output = HERE / "market-source-publication-input.json"
    if output.exists() or any(path.exists() for path in batches):
        raise FileExistsError("exclusive market-source input/output already exists")
    for index, path in enumerate(batches):
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(items[index * BATCH:(index + 1) * BATCH], stream, indent=2)
            stream.write("\n")
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"utc": datetime.now(timezone.utc).isoformat(), "explicit_paths": len(items),
                   "bounded_batches": [str(path) for path in batches], "items": items,
                   "local_input_hashes": hashes, "generator_sha256": digest(Path(__file__)),
                   "scope": "Finite explicit publication inputs only; no Git/sync/verifier/test execution. "
                            "First full REDs retained; repaired coverage is joined evidence, not a new full run. "
                            "No whole-cache/home/credential scan or publication assertion."}, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"path": str(output), "explicit_paths": len(items),
                      "bounded_batches": [str(path) for path in batches]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
