"""Cache-only Linux acceptance adapter for the fixed R9 mutation catalogue.

prepare reads only fixed catalogue/manifest and canonical files, never native snapshot.
run starts one offline gate-image container. No canonical source/test mutation occurs.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / ".cache/p4-impl/R9"
FIXED_FIELDS = (
    "id",
    "path",
    "old",
    "new",
    "base_source_sha256",
    "mutant_source_sha256",
    "mutant_bundle_sha256",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def new_dir(base: Path, prefix: str) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        path = base / f"{prefix}-{index:04}"
        try:
            path.mkdir()
            return path
        except FileExistsError:
            index += 1


def canonical_hashes(base_runner) -> dict[str, str]:
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in base_runner.inputs()}


def prepare(args: argparse.Namespace) -> Path:
    baseline = args.baseline_run.resolve()
    if not baseline.is_relative_to(REVIEW / "mutations"):
        raise ValueError("Baseline must be an existing project mutation run")
    # Deliberately no access to baseline/snapshot or its changing results/evidence.
    original_manifest_bytes = (baseline / "manifest.json").read_bytes()
    original_catalogue_bytes = (baseline / "catalogue.json").read_bytes()
    manifest = json.loads(original_manifest_bytes)
    original = json.loads(original_catalogue_bytes)
    selected_bytes = args.catalogue.resolve().read_bytes()
    selected = json.loads(selected_bytes)
    if sha(original_catalogue_bytes) != manifest["catalogue_sha256"]:
        raise ValueError("Original baseline catalogue/manifest mismatch")
    if original["source_sha256"] != selected["source_sha256"]:
        raise ValueError("Final catalogue uses a different source snapshot")
    expected = {r["id"]: r for r in original["mutants"]}
    actual = {r["id"]: r for r in selected["mutants"]}
    if len(expected) != 142 or len(selected["mutants"]) != 142 or set(expected) != set(actual):
        raise ValueError("Need the exact original 142 unique mutation IDs")
    for ident in expected:
        if any(expected[ident][key] != actual[ident][key] for key in FIXED_FIELDS):
            raise ValueError(f"Changed mutation/source hash: {ident}")
        if not actual[ident]["tests"] or not all(
            isinstance(t, str) for t in actual[ident]["tests"]
        ):
            raise ValueError(f"Missing final test selector: {ident}")
    runner = load_module("r9_original_runner_host", REVIEW / "run_mutations.py")
    before = canonical_hashes(runner)
    if before != manifest["copied_inputs_sha256"]:
        raise ValueError("Canonical inventory/bytes differ from fixed baseline manifest")
    bundle = new_dir(REVIEW / "linux-mutation-bundles", "bundle")
    (bundle / "original-manifest.json").write_bytes(original_manifest_bytes)
    (bundle / "original-catalogue.json").write_bytes(original_catalogue_bytes)
    (bundle / "catalogue.json").write_bytes(selected_bytes)
    copied_manifest = {**manifest, "catalogue_sha256": sha(selected_bytes)}
    write_json(bundle / "manifest.json", copied_manifest)
    for name in ("run_mutations.py", "linux_mutations_inner.py"):
        shutil.copyfile(REVIEW / name, bundle / name)
    gate = load_module("linux_gate_host_prepare", ROOT / "scripts/linux_gate.py")
    locks = {name: sha((ROOT / name).read_bytes()) for name in gate.IMAGE_LOCKS}
    metadata = {
        "schema": 1,
        "kind": "fixed Linux mutation input bundle, not an execution receipt",
        "baseline_run": baseline.relative_to(ROOT).as_posix(),
        "canonical_checkpoint": gate.git_head(ROOT),
        "original_manifest_sha256": sha(original_manifest_bytes),
        "original_catalogue_sha256": sha(original_catalogue_bytes),
        "final_catalogue_sha256": sha(selected_bytes),
        "selector_only_changes": [
            i for i in expected if expected[i]["tests"] != actual[i]["tests"]
        ],
        "mutation_count": 142,
        "same_ids_deltas_and_mutant_hashes": True,
        "canonical_input_count": len(before),
        "canonical_write_operations": 0,
        "gate_script_sha256": sha((ROOT / "scripts/linux_gate.py").read_bytes()),
        "runner_dockerfile_sha256": sha(gate.DOCKERFILE.read_bytes()),
        "locks_sha256": locks,
        "image_tag_and_key": gate.runner_tag("amd64"),
        "bundle_files_sha256": {
            p.name: sha(p.read_bytes()) for p in bundle.iterdir() if p.is_file()
        },
    }
    if canonical_hashes(runner) != before:
        raise ValueError("Canonical input changed during preparation")
    write_json(bundle / "bundle.json", metadata)
    print(json.dumps({"bundle": str(bundle), "metadata": metadata}, indent=2))
    return bundle


def run(args: argparse.Namespace) -> int:
    bundle = args.bundle.resolve()
    if not bundle.is_relative_to(REVIEW / "linux-mutation-bundles"):
        raise ValueError("Bundle outside dedicated project cache")
    metadata = json.loads((bundle / "bundle.json").read_text(encoding="utf-8"))
    for name, digest in metadata["bundle_files_sha256"].items():
        if sha((bundle / name).read_bytes()) != digest:
            raise ValueError(f"Bundle changed after preparation: {name}")
    gate = load_module("linux_gate_host_run", ROOT / "scripts/linux_gate.py")
    if sha((ROOT / "scripts/linux_gate.py").read_bytes()) != metadata["gate_script_sha256"]:
        raise ValueError("Gate implementation changed after preparation")
    runner = load_module("r9_original_runner_host_run", bundle / "run_mutations.py")
    runner.ROOT = ROOT
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    before = canonical_hashes(runner)
    if before != manifest["copied_inputs_sha256"]:
        raise ValueError("Canonical source/test snapshot changed before Linux launch")
    tag, key = gate.runner_tag("amd64")
    if [tag, key] != metadata["image_tag_and_key"]:
        raise ValueError("Gate image key changed after bundle preparation")
    if not gate._image_exists(tag):
        raise ValueError(f"Existing gate image required; no build/network fallback: {tag}")
    image_id = gate._image_id(tag)
    output = new_dir(REVIEW / "linux-mutations", "run")
    env = {
        **gate.LEG_ENVIRONMENTS["B"],
        "LC_ALL": "C",
        "PYTHONHASHSEED": "1",
        "HYPOTHESIS_PROFILE": "gate",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    spec = gate.ContainerSpec(
        image=image_id,
        command=(
            gate.VENV_PYTHON,
            "-I",
            "/harness/linux_mutations_inner.py",
            "--per-mutant-timeout",
            str(args.per_mutant_timeout),
        ),
        network=False,
        mounts=(
            gate.source_mount(ROOT),
            gate.Mount(target="/harness", source=str(bundle), kind="bind", readonly=True),
            gate.Mount(target="/evidence", source=str(output), kind="bind"),
            gate.Mount(target=gate.SCRATCH),
        ),
        env=tuple(sorted(env.items())),
        labels=(
            (gate.LABEL_KEY, "1"),
            (f"{gate.LABEL_KEY}.label", "P4-R9-mutations"),
            (f"{gate.LABEL_KEY}.step", "all142-legB"),
        ),
    )
    request = {
        "schema": 1,
        "image_tag": tag,
        "image_id": image_id,
        "bundle": str(bundle),
        "bundle_sha256": sha((bundle / "bundle.json").read_bytes()),
        "network": "none",
        "user": spec.user,
        "environment": env,
        "mounts": [m.option() for m in spec.mounts],
        "command": spec.command,
        "same_142_edits": True,
        "canonical_write_operations": 0,
        "timeout_s": args.timeout,
        "per_mutant_timeout_s": args.per_mutant_timeout,
    }
    write_json(output / "request.json", request)
    print(json.dumps({"run_dir": str(output), **request}, indent=2), flush=True)
    outcome = gate.run_container(spec, output / "container.log", args.timeout, echo=True)
    after = canonical_hashes(runner)
    receipt = {
        "schema": 1,
        "name": outcome.name,
        "exit": outcome.exit_code,
        "timed_out": outcome.timed_out,
        "gate_container_result": outcome.result,
        "canonical_inputs_unchanged": before == after,
        "canonical_input_sha256_before": before,
        "canonical_input_sha256_after": after,
        "canonical_write_operations": 0,
    }
    write_json(output / "host-receipt.json", receipt)
    if before != after or outcome.timed_out or outcome.exit_code != 0 or outcome.result is None:
        return 3
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("prepare")
    make.add_argument("--baseline-run", type=Path, required=True)
    make.add_argument("--catalogue", type=Path, required=True)
    execute = sub.add_parser("run")
    execute.add_argument("--bundle", type=Path, required=True)
    execute.add_argument("--timeout", type=int, default=14400)
    execute.add_argument("--per-mutant-timeout", type=int, default=300)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args)
        return 0
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
