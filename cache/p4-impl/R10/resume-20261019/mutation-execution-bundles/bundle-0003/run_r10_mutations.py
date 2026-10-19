"""Ignored R10 mutation harness. prepare is read-only except its cache bundle.

No image default, pull, build or implicit execution. Root must separately authorize
run after the authoritative final checkpoint and pass the immutable image ID.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r10_mutation_exec_common import HASH, inside, inventory, save, sha, validate_catalogue

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "scripts/sync_state.py").is_file() and (parent / ".git").is_dir())
HERE = ROOT / ".cache/p4-impl/R10/resume-20261019"
BUNDLES = HERE / "mutation-execution-bundles"
RUNS = HERE / "mutation-executions"
FILES = ("run_r10_mutations.py", "r10_mutation_exec_common.py", "r10_mutations_inner.py", "r10_mutation_pytest.py")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")


def new_directory(root: Path, prefix: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for index in range(1, 1_000_000):
        path = root / f"{prefix}-{index:04}"
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue
    raise ValueError("Run directory space exhausted")


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load pinned local dependency")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def classifier_bytes() -> tuple[bytes, dict]:
    path = ROOT / ".cache/p4-impl/R9/run_mutations.py"
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines(keepends=True)
    functions = {}
    for name in ("parse_junit", "classify"):
        nodes = [node for node in ast.parse(raw).body if isinstance(node, ast.FunctionDef) and node.name == name]
        if len(nodes) != 1:
            raise ValueError("Expected one established R9 classifier function")
        node = nodes[0]
        functions[name] = "".join(lines[node.lineno - 1:node.end_lineno])
    header = ("from __future__ import annotations\nimport hashlib,json\nfrom pathlib import Path\n"
              "import xml.etree.ElementTree as ET\ndef sha(data:bytes)->str:\n"
              "    return hashlib.sha256(data).hexdigest()\n\n")
    result = (header + "\n\n".join(functions.values()) + "\n").encode("utf-8")
    compile(result, "<pinned-r9-classifier>", "exec", dont_inherit=True)
    return result, {"r9_runner_sha256": sha(raw),
                    "exact_function_sha256": {name: sha(text.encode("utf-8")) for name, text in functions.items()}}


def prepare(args) -> int:
    if not IMAGE.fullmatch(args.image_id):
        raise ValueError("An explicit actual immutable local image ID is required")
    catalogue_path = args.catalogue.resolve()
    if not catalogue_path.is_relative_to((ROOT / ".cache/p4-impl/R10").resolve()):
        raise ValueError("Catalogue must be a reviewed artifact in the existing R10 cache")
    before = inventory(ROOT)
    raw = catalogue_path.read_bytes()
    catalogue = validate_catalogue(raw, args.catalogue_sha256, ROOT)
    known = {row["id"] for row in catalogue["mutants"]}
    selected = args.ids or [row["id"] for row in catalogue["mutants"]]
    if len(selected) != len(set(selected)) or set(selected) - known:
        raise ValueError("Explicit selection contains duplicate or unknown IDs")
    scripts = {name: (HERE / name).read_bytes() for name in FILES}
    classifier, provenance = classifier_bytes()
    scripts.update({"catalogue.json": raw, "r9_classifier.py": classifier})
    for name, script in scripts.items():
        if name.endswith(".py"):
            compile(script, name, "exec", dont_inherit=True)
    if inventory(ROOT) != before:
        raise ValueError("Canonical inventory changed while preparing; nothing is ready to execute")
    bundle = new_directory(BUNDLES, "bundle")
    for name, content in scripts.items():
        with (bundle / name).open("xb") as stream:
            stream.write(content)
    manifest = {
        "schema": "r10-mutation-execution-bundle-v1", "status": "PREPARED_NOT_EXECUTED",
        "catalogue_source_path": str(catalogue_path), "catalogue_sha256": args.catalogue_sha256,
        "canonical_root": str(ROOT), "canonical_sha256": before,
        "canonical_inventory_definition": "Git tracked plus nonignored pending project files UNION complete src/tests fixtures, including ignored fixture bytes; exact gate-generated cache/.git/bytecode exclusions; linked/nonregular/credential inputs refused",
        "image_id": args.image_id, "selected_ids": selected,
        "full_catalogue_selected": set(selected) == known,
        "harness_sha256": {name: sha(content) for name, content in scripts.items()},
        "classifier_provenance": provenance, "canonical_write_operations": 0,
        "mutants_executed": 0,
    }
    save(bundle / "bundle.json", manifest, exclusive=True)
    print(json.dumps({"bundle": str(bundle), "bundle_sha256": sha((bundle / "bundle.json").read_bytes()),
                      "catalogue_sha256": args.catalogue_sha256, "canonical_files": len(before),
                      "selected_count": len(selected), "status": manifest["status"]}, indent=2))
    return 0


def run(args) -> int:
    bundle_path = args.bundle.resolve()
    if bundle_path.parent != BUNDLES.resolve() or not bundle_path.name.startswith("bundle-"):
        raise ValueError("Expected one prepared project-cache bundle")
    raw = (bundle_path / "bundle.json").read_bytes()
    if not HASH.fullmatch(args.bundle_sha256) or sha(raw) != args.bundle_sha256:
        raise ValueError("Bundle is not the exact separately reviewed hash")
    bundle = json.loads(raw)
    if not IMAGE.fullmatch(args.image_id) or args.image_id != bundle["image_id"]:
        raise ValueError("Run image differs from prepared immutable image ID")
    for name, expected in bundle["harness_sha256"].items():
        if sha(inside(bundle_path, name).read_bytes()) != expected:
            raise ValueError("Prepared harness changed: " + name)
    # Execute the exact reviewed host/common launcher, never a newer loose copy.
    if sha(Path(__file__).read_bytes()) != bundle["harness_sha256"]["run_r10_mutations.py"]:
        raise ValueError("Use the frozen bundle's run_r10_mutations.py to execute")
    if sha(Path(sys.modules["r10_mutation_exec_common"].__file__).read_bytes()) != bundle["harness_sha256"]["r10_mutation_exec_common.py"]:
        raise ValueError("Host common validation differs from prepared bundle")
    before = inventory(ROOT)
    if before != bundle["canonical_sha256"]:
        raise ValueError("Canonical whole-project inventory changed since preparation")
    validate_catalogue((bundle_path / "catalogue.json").read_bytes(), bundle["catalogue_sha256"], ROOT)
    done = subprocess.run(["docker", "image", "inspect", args.image_id], capture_output=True,
                          text=True, check=False, timeout=30)
    if done.returncode:
        raise ValueError("Existing image unavailable; no pull/build fallback")
    images = json.loads(done.stdout)
    if (len(images) != 1 or images[0]["Id"] != args.image_id
            or images[0]["Os"] != "linux" or images[0]["Architecture"] != "amd64"):
        raise ValueError("Actual local image identity/platform differs from reviewed request")
    gate = load("r10_gate_host_pinned", ROOT / "scripts/linux_gate.py")

    class WritableTmpfs(gate.Mount):
        """Anonymous scratch accessible to the unchanged unprivileged UID1000."""

        def option(self) -> str:
            return super().option() + ",tmpfs-mode=1777"

    output = new_directory(RUNS, "run")
    env = {**gate.LEG_ENVIRONMENTS["B"], "LC_ALL": "C", "PYTHONHASHSEED": "1",
           "HYPOTHESIS_PROFILE": "gate", "PYTHONDONTWRITEBYTECODE": "1"}
    spec = gate.ContainerSpec(
        image=args.image_id,
        command=(gate.VENV_PYTHON, "-I", "/harness/r10_mutations_inner.py",
                 "--catalogue-sha256", bundle["catalogue_sha256"], "--bundle-sha256", args.bundle_sha256,
                 "--per-test-timeout", str(args.per_test_timeout)),
        network=False, mounts=(
            gate.source_mount(ROOT),
            gate.Mount(target="/harness", source=str(bundle_path), kind="bind", readonly=True),
            gate.Mount(target="/evidence", source=str(output), kind="bind"),
            WritableTmpfs(target="/work", kind="tmpfs"), WritableTmpfs(target="/scratch", kind="tmpfs"),
            WritableTmpfs(target="/tmp", kind="tmpfs"),
        ), env=tuple(sorted(env.items())), labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", "P4-R10-mutations")),
    )
    request = {"schema": "r10-mutation-host-request-v1", "bundle": str(bundle_path),
               "bundle_sha256": args.bundle_sha256, "catalogue_sha256": bundle["catalogue_sha256"],
               "image_id": args.image_id, "actual_image_inspect": images[0],
               "command": spec.command, "mounts": [mount.option() for mount in spec.mounts],
               "environment": env, "network": "none", "pull": "never", "user": spec.user,
               "whole_canonical_sha256_before": before, "timeout_s": args.timeout}
    save(output / "request.json", request, exclusive=True)
    result = None
    error = None
    try:
        result = gate.run_container(spec, output / "container.log", args.timeout, echo=True)
    except BaseException as failure:
        error = str(failure)
    finally:
        try:
            after = inventory(ROOT)
            unchanged = after == before
        except BaseException as failure:
            after, unchanged = {}, False
            error = (error or "") + " canonical inventory: " + str(failure)
        inner = None
        inner_error = None
        try:
            candidate = json.loads((output / "results.json").read_bytes())
            if (not isinstance(candidate, dict) or candidate.get("schema") != "r10-mutation-execution-v1"
                    or not isinstance(candidate.get("status"), str)
                    or not isinstance(candidate.get("results"), list)
                    or not isinstance(candidate.get("baselines"), dict)):
                raise ValueError("Inner output lacks the required execution-report schema")
            inner = candidate
        except (OSError, ValueError) as failure:
            inner_error = str(failure)
        receipt = {"schema": "r10-mutation-host-receipt-v1", "error": error,
                   "container_exit": None if result is None else result.exit_code,
                   "timed_out": None if result is None else result.timed_out,
                   "whole_canonical_sha256_before": before, "whole_canonical_sha256_after": after,
                   "canonical_unchanged": unchanged, "canonical_write_operations": 0,
                   "inner_report_present": inner is not None, "inner_report_error": inner_error,
                   "mutation_acceptance_complete": False}
        save(output / "host-receipt.json", receipt, exclusive=True)
    print(json.dumps({"run": str(output), "container_exit": receipt["container_exit"],
                      "canonical_unchanged": unchanged, "inner_status": None if inner is None else inner.get("status"),
                      "error": error, "mutation_acceptance_complete": False}, indent=2))
    if (error or not unchanged or result is None or result.timed_out or result.exit_code not in {0, 1} or inner is None
            or not inner.get("canonical_unchanged") or not inner.get("private_original_sha256_restored")):
        return 3
    if inner.get("status") == "baseline_failed_no_mutants_run":
        return 1
    if result.exit_code != 0:
        return 3
    if inner.get("status") != "executed_needs_primary_oracle_review":
        return 3
    # Successful execution still needs independent primary-oracle disposition;
    # survivors/runtime/infra are never silently accepted as phase completion.
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("prepare")
    make.add_argument("--catalogue", type=Path, required=True)
    make.add_argument("--catalogue-sha256", required=True)
    make.add_argument("--image-id", required=True)
    make.add_argument("--ids", nargs="*")
    execute = commands.add_parser("run")
    execute.add_argument("--bundle", type=Path, required=True)
    execute.add_argument("--bundle-sha256", required=True)
    execute.add_argument("--image-id", required=True)
    execute.add_argument("--per-test-timeout", type=int, default=300)
    execute.add_argument("--timeout", type=int, default=21600)
    args = parser.parse_args()
    if args.command == "prepare":
        return prepare(args)
    if not 1 <= args.per_test_timeout <= 3600 or not 1 <= args.timeout <= 43200:
        raise ValueError("Bounded explicit execution timeouts required")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
