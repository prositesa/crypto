"""Prepare/run one frozen cache-only H4 pack. No execution is implicit in prepare."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FILES, check_manifest, changed_bytes, inventory, read, save, sha, validate_pack

IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")


def load_gate(source: Path):
    path = source / "scripts/linux_gate.py"
    spec = importlib.util.spec_from_file_location("h4_pinned_gate_host", path)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load the frozen gate implementation")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def workspace() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "scripts/sync_state.py").is_file() and (parent / ".git").exists():
            return parent
    raise ValueError("Harness must remain inside the existing project workspace")


def project_path(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(workspace()):
        raise ValueError("All source, bundle and evidence paths must stay inside CRYPTO")
    return resolved


def reuse_inputs(path: Path | None, manifest: dict, manifest_sha256: str) -> dict[str, bytes]:
    """Explicit readonly data inputs only; no prior code is imported or executed."""
    if path is None:
        return {}
    path = project_path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Reuse index must be an ordinary project file")
    raw = path.read_bytes()
    index = json.loads(raw)
    if index.get("schema") != "h4-baseline-reuse-v1":
        raise ValueError("Wrong opt-in baseline reuse schema")
    if (index.get("source_head"), index.get("source_manifest_sha256"), index.get("source_archive_sha256")) != (manifest["head"], manifest_sha256, manifest["archive_sha256"]):
        raise ValueError("Reuse index binds a different frozen source")
    files = index.get("files")
    if not isinstance(files, dict) or not files or len(files) > 2048:
        raise ValueError("Reuse index needs a bounded explicit file inventory")
    result = {"baseline-reuse-index.json": raw}
    for name, expected in files.items():
        if not isinstance(name, str) or not re.fullmatch(r"reuse-[A-Za-z0-9_.-]{1,180}", name) or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("Reuse artifacts must have exact flat names and SHA256 pins")
        file = project_path(path.parent / name)
        if file.is_symlink() or not file.is_file():
            raise ValueError("Reuse artifact is missing or linked: " + name)
        data = file.read_bytes()
        if sha(data) != expected:
            raise ValueError("Reuse artifact pin differs: " + name)
        result[name] = data
    return result


def prepare(args) -> int:
    source, manifest_path, archive, catalogue_path, output = [project_path(getattr(args, field)) for field in ("source", "manifest", "archive", "catalogue", "bundle_dir")]
    if output.exists() or output.is_relative_to(source):
        raise ValueError("A new bundle directory outside immutable source is required")
    if not IMAGE.fullmatch(args.image_id):
        raise ValueError("Explicit immutable local image ID required; no tag/pull fallback")
    manifest_raw, catalogue_raw = manifest_path.read_bytes(), catalogue_path.read_bytes()
    manifest, pack = json.loads(manifest_raw), json.loads(catalogue_raw)
    if sha(archive.read_bytes()) != manifest["archive_sha256"]:
        raise ValueError("Source archive differs from its external manifest")
    files = check_manifest(source, manifest)
    rows = validate_pack(pack, manifest, sha(manifest_raw))
    gate = load_gate(source)
    original = inventory(source, gate.PRUNED_DIRECTORIES)
    if original != files or gate.SLOT_COUNT != 6 or gate.PYTEST_TIMEOUT_S != 7200:
        raise ValueError("Source inventory or reviewed gate resource bounds differ")
    prepared = {}
    for row in rows:
        if row["status"] != "READY":
            continue
        path = source / row["path"]
        original_bytes = path.read_bytes()
        changed = changed_bytes(original_bytes, row)
        if path.suffix == ".py":
            # A syntax error is not an executable semantic mutant or a kill.
            compile(changed, row["path"], "exec", dont_inherit=True)
        prepared[row["id"]] = {"original_sha256": sha(original_bytes), "mutant_sha256": sha(changed)}
    if not prepared:
        raise ValueError("No READY semantic mutation rows")
    if inventory(source, gate.PRUNED_DIRECTORIES) != original:
        raise ValueError("Source changed during static bundle preparation")
    scripts = {name: (Path(__file__).resolve().parent / name).read_bytes() for name in FILES}
    for name, raw in scripts.items():
        compile(raw, name, "exec", dont_inherit=True)
    scripts.update({"catalogue.json": catalogue_raw, "source-manifest.json": manifest_raw})
    reuse = reuse_inputs(args.baseline_reuse_index, manifest, sha(manifest_raw))
    scripts.update(reuse)
    output.mkdir(parents=True)
    for name, raw in scripts.items():
        with (output / name).open("xb") as handle:
            handle.write(raw)
    bundle = {
        "schema": "h4-bundle-v1", "purpose": args.purpose, "pack_id": pack["pack_id"],
        "source": str(source), "source_head": manifest["head"], "source_archive": str(archive),
        "source_archive_sha256": manifest["archive_sha256"], "source_manifest_sha256": sha(manifest_raw),
        "catalogue_sha256": sha(catalogue_raw), "image_id": args.image_id,
        "harness_sha256": {name: sha(raw) for name, raw in scripts.items()},
        "source_files": files, "prepared_ready_rows": prepared,
        "all_row_statuses": {row["id"]: row["status"] for row in rows},
        "native_runs": 0, "mutation_acceptance_complete": False,
        "baseline_reuse_index": None if not reuse else {"file": "baseline-reuse-index.json", "sha256": sha(reuse["baseline-reuse-index.json"])},
    }
    save(output / "bundle.json", bundle, exclusive=True)
    print(json.dumps({"status": "PREPARED_NOT_EXECUTED", "bundle": str(output), "bundle_sha256": sha((output / "bundle.json").read_bytes()), "ready_rows": len(prepared), "purpose": args.purpose}))
    return 0


def execute(args) -> int:
    bundle_dir = project_path(args.bundle)
    if Path(__file__).resolve() != bundle_dir / "host.py":
        raise ValueError("Run the reviewed frozen bundle's own host.py")
    raw = (bundle_dir / "bundle.json").read_bytes()
    if sha(raw) != args.bundle_sha256:
        raise ValueError("Explicit bundle hash differs")
    bundle = json.loads(raw)
    if bundle.get("schema") != "h4-bundle-v1":
        raise ValueError("Wrong bundle schema")
    for name, expected in bundle["harness_sha256"].items():
        if Path(name).name != name or sha((bundle_dir / name).read_bytes()) != expected:
            raise ValueError("Frozen harness/catalogue/manifest changed: " + name)
    source = project_path(Path(bundle["source"]))
    manifest = read(bundle_dir / "source-manifest.json")
    check_manifest(source, manifest)
    if sha(Path(bundle["source_archive"]).read_bytes()) != bundle["source_archive_sha256"]:
        raise ValueError("Archive bytes changed after preparation")
    pack = read(bundle_dir / "catalogue.json")
    rows = validate_pack(pack, manifest, bundle["source_manifest_sha256"])
    ready = {row["id"] for row in rows if row["status"] == "READY"}
    selected = args.ids or sorted(ready)
    if len(selected) != len(set(selected)) or not set(selected) <= ready:
        raise ValueError("Selection has duplicate, unknown, or non-READY mutation IDs")
    gate = load_gate(source)
    if gate.SLOT_COUNT != 6 or gate.PYTEST_TIMEOUT_S != 7200:
        raise ValueError("Unreviewed gate slot/timeout policy")
    if not 1 <= args.pack_timeout <= gate.PYTEST_TIMEOUT_S or not 1 <= args.per_test_timeout <= 300:
        raise ValueError("Keep reviewed pack<=7200/per-test<=300 bounds; split packs instead")
    image = bundle["image_id"]
    if not IMAGE.fullmatch(image):
        raise ValueError("No mutable image tags")
    inspected = subprocess.run(["docker", "image", "inspect", image], capture_output=True, text=True, encoding="utf-8", check=False, timeout=30)
    images = json.loads(inspected.stdout) if inspected.returncode == 0 else []
    if len(images) != 1 or images[0]["Id"] != image or images[0]["Os"] != "linux" or images[0]["Architecture"] != "amd64":
        raise ValueError("Actual existing local image identity/platform differs; no build/pull")
    output = project_path(args.run_dir)
    if output.exists() or output.is_relative_to(source) or output.is_relative_to(bundle_dir):
        raise ValueError("A new evidence directory outside source/frozen harness is required")
    output.mkdir(parents=True)
    original = inventory(source, gate.PRUNED_DIRECTORIES)
    if original != bundle["source_files"]:
        raise ValueError("Source differs before native launch")
    request = {
        "schema": "h4-host-request-v1", "bundle_sha256": args.bundle_sha256,
        "catalogue_sha256": bundle["catalogue_sha256"], "pack_id": bundle["pack_id"],
        "purpose": bundle["purpose"], "source_head": bundle["source_head"],
        "selected_ids": selected, "ready_unselected": sorted(ready - set(selected)),
        "per_test_timeout": args.per_test_timeout, "pack_timeout": args.pack_timeout,
        "source_files_before": original, "image_id": image, "actual_image": images[0],
        "network": "none", "pull": "never", "mutation_acceptance_complete": False,
    }
    save(output / "host-request.json", request, exclusive=True)
    env = {**gate.LEG_ENVIRONMENTS["B"], "LC_ALL": "C", "PYTHONHASHSEED": "1", "PYTHONDONTWRITEBYTECODE": "1", "HYPOTHESIS_PROFILE": "gate"}
    spec = gate.ContainerSpec(
        image=image, network=False,
        command=(gate.VENV_PYTHON, "-I", "/harness/inner.py", "--bundle-sha256", args.bundle_sha256),
        mounts=(gate.source_mount(source), gate.Mount(target="/harness", source=str(bundle_dir), kind="bind", readonly=True), gate.Mount(target="/evidence", source=str(output), kind="bind"), gate.Mount(target=gate.SCRATCH)),
        env=tuple(sorted(env.items())),
        labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", "P4-H4-" + bundle["pack_id"]), (gate.LABEL_KEY + ".step", "native-pack")),
    )
    request.update(command=spec.command, mounts=[mount.option() for mount in spec.mounts], environment=env, user=spec.user, memory_limit=gate.MEMORY_LIMIT)
    save(output / "launch-spec.json", request, exclusive=True)
    outcome = None
    error = None
    try:
        outcome = gate.run_container(spec, output / "container.log", args.pack_timeout, echo=True)
    except BaseException as failure:
        error = repr(failure)
    finally:
        after = inventory(source, gate.PRUNED_DIRECTORIES)
        result = {"schema": "h4-host-result-v1", "source_head": bundle["source_head"], "source_unchanged": original == after, "source_files_after": after, "error": error, "acceptance_complete": False}
        if outcome is not None:
            result.update(container=outcome.name, exit=outcome.exit_code, timed_out=outcome.timed_out, inner=outcome.result)
        save(output / "host-result.json", result, exclusive=True)
    if outcome is None or error or original != after or outcome.timed_out or outcome.exit_code != 0:
        return 3
    inner = outcome.result
    if not isinstance(inner, dict) or inner.get("schema") != "h4-result-v1" or inner.get("status") != "COMPLETED_NEEDS_PRIMARY_REVIEW" or not inner.get("private_fully_restored") or not inner.get("source_unchanged") or not inner.get("completed_selected_rows"):
        return 3
    if inner.get("source_head") != bundle["source_head"] or inner.get("bundle_sha256") != args.bundle_sha256 or inner.get("catalogue_sha256") != bundle["catalogue_sha256"] or inner.get("selected_ids") != selected:
        return 3
    observed_ids = [row["id"] for row in inner.get("results", [])]
    if len(observed_ids) != len(selected) or set(observed_ids) != set(selected) or any(not row.get("byte_exact_restored") or not row.get("whole_private_inventory_restored") for row in inner["results"]):
        return 3
    statuses = {row["status"] for row in inner["results"]}
    if not statuses <= {"KILLED_CANDIDATE", "SURVIVED", "INFRA", "UNRELATED_ASSERTION"}:
        return 3
    terminal = {"status": "NATIVE_PACK_EXECUTED_NOT_ACCEPTED", "run_dir": str(output), "purpose": bundle["purpose"], "summary": inner.get("summary"), "H4_credit": 0 if bundle["purpose"] == "harness-validation" else "candidate-only-needs-primary-review", "acceptance_complete": False, "all_selected_restore_proofs_valid": True}
    save(output / "host-validation.json", terminal, exclusive=True)
    print(json.dumps(terminal))
    # Expected validation import errors still remain nonzero/zero-credit infrastructure.
    return 3 if statuses & {"INFRA", "UNRELATED_ASSERTION"} else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    make = commands.add_parser("prepare")
    for name in ("source", "manifest", "archive", "catalogue", "bundle-dir"):
        make.add_argument("--" + name, type=Path, required=True)
    make.add_argument("--image-id", required=True)
    make.add_argument("--purpose", choices=("h4", "harness-validation"), required=True)
    make.add_argument("--baseline-reuse-index", type=Path, default=None)
    run = commands.add_parser("run")
    run.add_argument("--bundle", type=Path, required=True)
    run.add_argument("--bundle-sha256", required=True)
    run.add_argument("--run-dir", type=Path, required=True)
    run.add_argument("--ids", nargs="+")
    run.add_argument("--per-test-timeout", type=int, default=300)
    run.add_argument("--pack-timeout", type=int, default=7200)
    args = parser.parse_args()
    return prepare(args) if args.mode == "prepare" else execute(args)


if __name__ == "__main__":
    raise SystemExit(main())
