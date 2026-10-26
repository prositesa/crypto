"""Prepare source-bound E2 eight-fault bundles; never execute a native trial."""

from __future__ import annotations
import argparse
import ast
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PIN_INPUTS = "9e733b9321f37e266dc8a9f4b3f4fe1008a1c0cca816c3c6d6d644288bac60dc"
HEX = re.compile(r"[0-9a-f]{64}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
ALLOWED_PRODUCERS = frozenset(
    {"src/trader_domain/exec_machine.py", "src/trader_domain/exec_plan.py"}
)


def workspace() -> Path:
    for parent in HERE.parents:
        if (parent / ".git").exists() and (parent / "scripts/sync_state.py").is_file():
            return parent
    raise ValueError("Existing canonical CRYPTO workspace is required")


def project_path(value: str | Path) -> Path:
    result = Path(value).resolve()
    if not result.is_relative_to(workspace()):
        raise ValueError("Evidence/archive paths must remain inside existing CRYPTO")
    return result


def pinned(path: Path, expected: str) -> bytes:
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError("Pinned input changed: " + str(path))
    return raw


def read(path: Path):
    return json.loads(path.read_bytes())


def save(path: Path, value) -> None:
    with path.open("xb") as handle:
        handle.write(
            (
                json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
            ).encode("ascii")
        )


def ast_sha(node: ast.AST) -> str:
    return sha(ast.dump(node, include_attributes=False).encode("utf8"))


def qualified(tree: ast.AST, name: str) -> ast.AST:
    body = tree.body
    for part in name.split("."):
        found = []
        for node in body:
            key = getattr(node, "name", None)
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                key = node.target.id
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
            ):
                key = node.targets[0].id
            if key == part:
                found.append(node)
        if len(found) != 1:
            raise ValueError("Nonunique declared source/oracle scope: " + name)
        result = found[0]
        body = getattr(result, "body", ())
    return result


def load_inputs():
    pins = json.loads(pinned(HERE / "input-pins.json", PIN_INPUTS))
    for name, digest in pins["inputs"].items():
        pinned(HERE / "inputs" / name, digest)
    for name, digest in pins["driver_pins"].items():
        pinned(HERE / "driver" / name, digest)
    adoption = read(HERE / "inputs/ROOT-adoption.json")
    requirements = read(HERE / "inputs/requirements-adopted-v2.json")
    if adoption["proposal_sha256"] != pins["inputs"]["requirements-adopted-v2.json"]:
        raise ValueError("Adopted requirements differ")
    ids = adoption["current_minimum"]
    if (
        len(ids) != 8
        or len(set(ids)) != 8
        or requirements["minimum_distinct_faults"] != 8
    ):
        raise ValueError("Exactly eight adopted E2 IDs required")
    spec = importlib.util.spec_from_file_location(
        "e2_frozen_cache_common", HERE / "driver/common.py"
    )
    if spec is None or spec.loader is None:
        raise ValueError("Frozen cache common unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return (
        pins,
        {
            "ids": ids,
            "historical_missing_ids_UNKNOWN": list(
                requirements["original_ID_disposition"]
            ),
        },
        [],
        module,
    )


def check_rows(rows, common, source: Path) -> list[dict]:
    _, authority, _, _ = load_inputs()
    if [row.get("id") for row in rows] != authority["ids"]:
        raise ValueError("Exact eight adopted E2 IDs/order required; no aliases")
    result = []
    for row in rows:
        rel = row["path"]
        if (
            rel not in ALLOWED_PRODUCERS
            or row.get("target_kind") != "python_module"
            or row.get("status") != "READY"
        ):
            raise ValueError("Only exact READY E2 producer targets are executable")
        if row.get("recheck_restored") is not True:
            raise ValueError("Fresh restored baseline required")
        raw = pinned(source / rel, row["base_sha256"])
        before = ast.parse(raw.decode("utf8"))
        scope_name = row["source_scope"]
        if not isinstance(scope_name, str) or not scope_name:
            raise ValueError("Explicit source declaration required")
        scope = qualified(before, scope_name)
        if ast_sha(scope) != row["source_scope_AST_sha256"]:
            raise ValueError("Final source declaration changed: " + row["id"])
        if isinstance(scope, (ast.AnnAssign, ast.Assign)):
            if row["application"]["scope"] is not None:
                raise ValueError(
                    "Assignment uses exact wholefile anchor plus independent AST pin"
                )
        elif row["application"]["scope"] != scope_name:
            raise ValueError("Function mutation must use its exact declared AST scope")
        changed = common.changed_bytes(raw, row)
        candidate = ast.parse(changed.decode("utf8"))
        compile(changed, rel, "exec", dont_inherit=True)
        if sha(changed) != row["candidate_mutant_sha256"]:
            raise ValueError("Complete final candidate SHA differs")
        # Data-only AST inverse: no old whole-function transplant into production.
        changed_scope = qualified(candidate, scope_name)
        if type(changed_scope) is not type(scope):
            raise ValueError("Declared source kind changed")
        changed_scope.__dict__.clear()
        changed_scope.__dict__.update(scope.__dict__)
        if ast.dump(candidate, include_attributes=False) != ast.dump(
            before, include_attributes=False
        ):
            raise ValueError("Candidate alters undeclared source scopes")
        bindings = row["oracle_bindings"]
        if not isinstance(bindings, list) or sorted(
            b["selector"] for b in bindings
        ) != sorted(row["tests"]):
            raise ValueError("Every selector needs its final file/function AST binding")
        if not set(row["primary_nodes"]).issubset(row["tests"]):
            raise ValueError("Named primary must be a selected frozen oracle")
        oracles = []
        for binding in bindings:
            selector = binding["selector"]
            parts = selector.split("::")
            if len(parts) < 2 or not parts[0].startswith("tests/unit/execution/"):
                raise ValueError("Exact existing E2 test function selector required")
            name = ".".join(parts[1:]).split("[", 1)[0]
            test_raw = pinned(source / parts[0], binding["file_sha256"])
            fn = qualified(ast.parse(test_raw.decode("utf8")), name)
            if (
                not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                or ast_sha(fn) != binding["function_AST_sha256"]
            ):
                raise ValueError("Final named oracle AST differs")
            oracles.append(
                {
                    "selector": selector,
                    "file_sha256": binding["file_sha256"],
                    "function_AST_sha256": ast_sha(fn),
                }
            )
        result.append(
            {
                "id": row["id"],
                "source": row["base_sha256"],
                "candidate": sha(changed),
                "scope": scope_name,
                "oracles": oracles,
            }
        )
    if len({(row["path"], row["candidate_mutant_sha256"]) for row in rows}) != 8:
        raise ValueError("Duplicate complete fault payloads")
    return result


def static_audit() -> int:
    pins, authority, _, _ = load_inputs()
    for name in pins["driver_pins"]:
        ast.parse((HERE / "driver" / name).read_bytes())
    save(
        HERE / "static-audit.json",
        {
            "status": "ENGINE_READY_FINAL8_BINDINGS_PENDING",
            "ids": authority["ids"],
            "driver4_byteexact": True,
            "source_or_candidate_oracle_binding_invented": False,
            "final_catalogue": None,
            "actual_archive_bound": False,
            "native": 0,
            "product_imports": 0,
            "kill_credit": 0,
        },
    )
    print(
        "ENGINE_READY; final coherent catalogue/archive/ROOT release pending; native0"
    )
    return 0


def prepare(args) -> int:
    pins, templates, _, common = load_inputs()
    catalogue_path = project_path(args.catalogue)
    final_raw = pinned(catalogue_path, args.catalogue_sha256)
    final = json.loads(final_raw)
    if final.get("schema") != "e2-final-eight-source-bound-catalogue-v1":
        raise ValueError("ROOT final coherent eight-row catalogue required")
    rows = final["mutations"]
    archive = project_path(args.archive)
    manifest_path, source, zip_path = (
        archive / "manifest.json",
        archive / "source",
        archive / "source.zip",
    )
    release_path = project_path(args.root_release)
    release = json.loads(pinned(release_path, args.root_release_sha256))
    manifest_raw = manifest_path.read_bytes()
    manifest = json.loads(manifest_raw)
    if (
        release.get("schema") != "e2-eight-prepare-release-v1"
        or release.get("owner") != "ROOT"
        or release.get("e0_accepted") is not True
        or release.get("independent_catalogue_review_closed") is not True
    ):
        raise ValueError(
            "Actual accepted E0 and explicit ROOT archive preparation release are required"
        )
    bindings = {
        "archive": str(archive),
        "source_head": manifest["head"],
        "source_manifest_sha256": sha(manifest_raw),
        "source_archive_sha256": manifest["archive_sha256"],
        "image_id": args.image_id,
        "adoption_sha256": pins["inputs"]["ROOT-adoption.json"],
        "catalogue_sha256": args.catalogue_sha256,
    }
    if any(release.get(key) != expected for key, expected in bindings.items()):
        raise ValueError("ROOT release does not bind exact archive/image/adoption")
    evidence = release.get("e0_acceptance_evidence", {})
    if not isinstance(evidence, dict) or not HEX.fullmatch(evidence.get("sha256", "")):
        raise ValueError("Pinned actual E0 acceptance evidence required")
    e0_path = project_path(evidence.get("path", ""))
    e0_raw = pinned(e0_path, evidence["sha256"])
    if not isinstance(json.loads(e0_raw), dict):
        raise ValueError("E0 acceptance evidence must be a genuine structured receipt")
    if not IMAGE.fullmatch(args.image_id) or not common.IDENT.fullmatch(args.label):
        raise ValueError("Explicit immutable image ID and bounded fresh label required")
    if sha(zip_path.read_bytes()) != manifest["archive_sha256"]:
        raise ValueError("Archive ZIP differs from manifest")
    common.check_manifest(source, manifest)
    if manifest["files"].get("scripts/linux_gate.py") != pins["gate_sha256"]:
        raise ValueError("Reviewed official gate changed; no automatic policy refresh")
    review = release.get("catalogue_review_evidence", {})
    if not isinstance(review, dict) or not HEX.fullmatch(review.get("sha256", "")):
        raise ValueError("Pinned final independent catalogue review required")
    if not isinstance(
        json.loads(pinned(project_path(review["path"]), review["sha256"])), dict
    ):
        raise ValueError("Final review receipt must be structured")
    for key in ("source_head", "source_manifest_sha256", "source_archive_sha256"):
        if final.get(key) != bindings[key]:
            raise ValueError("Final catalogue not bound to exact archive")
    mapping = check_rows(rows, common, source)
    pack = {
        "schema": "h4-pack-v1",
        "pack_id": args.label,
        "source_head": manifest["head"],
        "source_manifest_sha256": sha(manifest_raw),
        "source_archive_sha256": manifest["archive_sha256"],
        "mutations": rows,
        "product_task": "P5 E2 adopted eight-fault verification; legacy h4 schema is transport only",
        "adoption_sha256": bindings["adoption_sha256"],
        "root_release_sha256": args.root_release_sha256,
        "final_catalogue_sha256": args.catalogue_sha256,
        "historical_missing_ids_UNKNOWN": templates["historical_missing_ids_UNKNOWN"],
        "no_historical_aliases_or_equivalence": True,
        "E2_acceptance": False,
        "new_H4_credit": 0,
    }
    common.validate_pack(pack, manifest, sha(manifest_raw))
    assembly = HERE / "assemblies" / args.label
    if assembly.exists():
        raise ValueError("Fresh assembly label required; no overwrite or retry")
    assembly.mkdir(parents=True)
    catalogue_path = assembly / "catalogue.json"
    save(catalogue_path, pack)
    with (assembly / "final-catalogue.json").open("xb") as handle:
        handle.write(final_raw)
    host = HERE / "driver/host.py"
    bundle_dir = assembly / "bundle"
    command = [
        sys.executable,
        "-I",
        "-X",
        "utf8",
        str(host),
        "prepare",
        "--source",
        str(source),
        "--manifest",
        str(manifest_path),
        "--archive",
        str(zip_path),
        "--catalogue",
        str(catalogue_path),
        "--bundle-dir",
        str(bundle_dir),
        "--image-id",
        args.image_id,
        "--purpose",
        "h4",
    ]
    # prepare has no Docker/native path. Only the unchanged driver's static prepare is called.
    done = subprocess.run(
        command, capture_output=True, text=True, encoding="utf8", check=False
    )
    (assembly / "host-prepare.log").write_bytes(
        (done.stdout + done.stderr).encode("utf8")
    )
    save(
        assembly / "prepare-process.json",
        {"command": command, "exit": done.returncode, "native_executions": 0},
    )
    if done.returncode != 0:
        raise ValueError(
            "Frozen host preparation refused; preserve raw failure, do not retry"
        )
    bundle_raw = (bundle_dir / "bundle.json").read_bytes()
    bundle = json.loads(bundle_raw)
    if set(bundle["prepared_ready_rows"]) != {row["id"] for row in rows}:
        raise ValueError("Prepared bundle row set differs")
    for row in rows:
        expected = {
            "original_sha256": row["base_sha256"],
            "mutant_sha256": row["candidate_mutant_sha256"],
        }
        if bundle["prepared_ready_rows"][row["id"]] != expected:
            raise ValueError("Prepared candidate identity differs")
    for name, digest in pins["driver_pins"].items():
        pinned(bundle_dir / name, digest)
    common.check_manifest(source, manifest)
    if (
        manifest_path.read_bytes() != manifest_raw
        or sha(zip_path.read_bytes()) != manifest["archive_sha256"]
    ):
        raise ValueError("Archive changed during static preparation")
    launch = [
        sys.executable,
        "-I",
        "-X",
        "utf8",
        str(bundle_dir / "host.py"),
        "run",
        "--bundle",
        str(bundle_dir),
        "--bundle-sha256",
        sha(bundle_raw),
        "--run-dir",
        str(assembly / "run"),
        "--ids",
        *(row["id"] for row in rows),
        "--per-test-timeout",
        "300",
        "--pack-timeout",
        "7200",
    ]
    save(
        assembly / "ROOT-launch-plan.json",
        {
            "status": "PREPARED_NOT_EXECUTED_ROOT_NATIVE_RELEASE_REQUIRED",
            "command_array": launch,
            "bundle_sha256": sha(bundle_raw),
            "source_head": manifest["head"],
            "source_manifest_sha256": sha(manifest_raw),
            "source_archive_sha256": manifest["archive_sha256"],
            "source_files": len(manifest["files"]),
            "root_release": str(release_path),
            "root_release_sha256": args.root_release_sha256,
            "e0_acceptance_evidence": evidence,
            "image_id": args.image_id,
            "native_executions": 0,
            "kill_credit": 0,
            "phase_acceptance": False,
            "controls": "KnownGTX+NEW7 only; no E1 replay/credit or old cohorts, no per-fault full gate; unchanged gate500/300s/7200s/6slots/4GiB/uid1000/networknone/locks",
            "mapping": mapping,
        },
    )
    print(
        json.dumps(
            {
                "status": "PREPARED_NOT_EXECUTED",
                "assembly": str(assembly),
                "bundle_sha256": sha(bundle_raw),
                "rows": 8,
            }
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("static-audit")
    build = commands.add_parser("prepare")
    build.add_argument("archive", type=Path)
    build.add_argument("label")
    build.add_argument("--catalogue", type=Path, required=True)
    build.add_argument("--catalogue-sha256", required=True)
    build.add_argument("--image-id", required=True)
    build.add_argument("--root-release", type=Path, required=True)
    build.add_argument("--root-release-sha256", required=True)
    args = parser.parse_args()
    return static_audit() if args.mode == "static-audit" else prepare(args)


if __name__ == "__main__":
    raise SystemExit(main())
