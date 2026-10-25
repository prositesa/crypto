"""Build a deferred E1 eight-row bundle. No native execution entry point."""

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
PIN_INPUTS = "14533f87b607b56e334fa9eac760da1fcc76f007d7cb2dd7ade0deb5c795d2d1"
PIN_ROWS = "cfde7ffb12d6067008245845a9c0fe5bf5571a0a363b06b7a1af835678efb374"
HEX = re.compile(r"[0-9a-f]{64}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
sha = lambda raw: hashlib.sha256(raw).hexdigest()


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
            (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")
        )


def qualified(tree: ast.AST, name: str) -> ast.AST:
    body = tree.body
    for part in name.split("."):
        found = [
            node
            for node in body
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == part
        ]
        if len(found) != 1:
            raise ValueError("Nonunique source/oracle scope: " + name)
        result = found[0]
        body = result.body
    return result


def ast_sha(node: ast.AST) -> str:
    return sha(ast.dump(node, include_attributes=False).encode("utf8"))


def load_inputs():
    pins = json.loads(pinned(HERE / "input-pins.json", PIN_INPUTS))
    templates = json.loads(pinned(HERE / "row-templates.json", PIN_ROWS))
    for name, digest in pins["inputs"].items():
        pinned(HERE / "inputs" / name, digest)
    pinned(HERE / "inputs/adopted-plan.bytes", pins["adopted-plan.bytes"])
    for name, digest in pins["snapshot_pins"].items():
        pinned(HERE / name, digest)
    for name, digest in pins["driver_pins"].items():
        pinned(HERE / "driver" / name, digest)
    spec = importlib.util.spec_from_file_location(
        "e1_frozen_cache_common", HERE / "driver/common.py"
    )
    if spec is None or spec.loader is None:
        raise ValueError("Frozen cache helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    rows = templates["mutations"]
    if len(rows) != 8 or len({row["id"] for row in rows}) != 8:
        raise ValueError("Exactly eight adopted distinct rows are required")
    return pins, templates, rows, module


def check_rows(rows, common, source: Path, *, snapshots: bool = False) -> list[dict]:
    result = []
    for row in rows:
        rel = row["path"]
        path = source / rel
        raw = pinned(path, row["base_sha256"])
        scope = qualified(ast.parse(raw.decode("utf8")), row["application"]["scope"])
        if ast_sha(scope) != row["source_scope_AST_sha256"]:
            raise ValueError("Adopted source scope changed: " + row["id"])
        changed = common.changed_bytes(raw, row)
        compile(changed, rel, "exec", dont_inherit=True)
        if sha(changed) != row["candidate_mutant_sha256"]:
            raise ValueError("Full candidate identity differs: " + row["id"])
        selector = row["tests"][0]
        test_rel, name = selector.split("::", 1)
        test_path = HERE / "inputs/oracle-preimages" / test_rel if snapshots else source / test_rel
        test_raw = pinned(test_path, row["test_file_sha256"])
        fn = qualified(ast.parse(test_raw.decode("utf8")), name)
        if ast_sha(fn) != row["oracle_function_AST_sha256"]:
            raise ValueError("Existing named oracle changed: " + row["id"])
        if row["recheck_restored"] is not True or row["tests"] != row["primary_nodes"]:
            raise ValueError("Every row needs its exact named primary and restored recheck")
        result.append(
            {
                "id": row["id"],
                "source": row["base_sha256"],
                "candidate": sha(changed),
                "selector": selector,
                "oracle_AST": ast_sha(fn),
            }
        )
    if len({(row["path"], row["candidate_mutant_sha256"]) for row in rows}) != 8:
        raise ValueError("Duplicate complete fault payloads")
    return result


def static_audit() -> int:
    _, _, rows, common = load_inputs()
    mapping = check_rows(rows, common, HERE / "inputs/producer-preimages", snapshots=True)
    save(
        HERE / "static-audit.json",
        {
            "status": "STATIC_MAPPING_COMPLETE_DEFERRED_ARCHIVE_NOT_BOUND",
            "rows": mapping,
            "driver_byteexact": True,
            "common_changed_bytes_used_on_data_snapshots_only": True,
            "common_validate_pack": "Deferred until ROOT supplies actual accepted archive; no fabricated manifest/archive pins",
            "product_imports": 0,
            "native_executions": 0,
            "kill_credit": 0,
            "profile": "Unchanged driver gate/max_examples500; retained old property100 proof stays100, not relabeled",
        },
    )
    print("STATIC_MAPPING_COMPLETE; no archive bound and no native execution")
    return 0


def prepare(args) -> int:
    pins, templates, rows, common = load_inputs()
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
        release.get("schema") != "e1-adopted-eight-prepare-release-v1"
        or release.get("owner") != "ROOT"
        or release.get("e0_accepted") is not True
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
        "catalogue_sha256": pins["inputs"]["catalogue-adopted.json"],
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
    mapping = check_rows(rows, common, source)
    pack = {
        "schema": "h4-pack-v1",
        "pack_id": args.label,
        "source_head": manifest["head"],
        "source_manifest_sha256": sha(manifest_raw),
        "source_archive_sha256": manifest["archive_sha256"],
        "mutations": rows,
        "product_task": "P5 E1 adopted eight-fault verification; legacy h4 schema is transport only",
        "adoption_sha256": bindings["adoption_sha256"],
        "root_release_sha256": args.root_release_sha256,
        "historical_missing_ids_UNKNOWN": templates["historical_missing_ids_UNKNOWN"],
        "no_historical_aliases_or_equivalence": True,
        "E1_acceptance": False,
        "new_H4_credit": 0,
    }
    common.validate_pack(pack, manifest, sha(manifest_raw))
    assembly = HERE / "assemblies" / args.label
    if assembly.exists():
        raise ValueError("Fresh assembly label required; no overwrite or retry")
    assembly.mkdir(parents=True)
    catalogue_path = assembly / "catalogue.json"
    save(catalogue_path, pack)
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
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf8", check=False)
    (assembly / "host-prepare.log").write_bytes((done.stdout + done.stderr).encode("utf8"))
    save(
        assembly / "prepare-process.json",
        {"command": command, "exit": done.returncode, "native_executions": 0},
    )
    if done.returncode != 0:
        raise ValueError("Frozen host preparation refused; preserve raw failure, do not retry")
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
            "controls": "Known4+NEW4 only; no old cohorts, no per-fault full gate; unchanged gate500/300s/7200s/6slots/4GiB/uid1000/networknone/locks",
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
    build.add_argument("--image-id", required=True)
    build.add_argument("--root-release", type=Path, required=True)
    build.add_argument("--root-release-sha256", required=True)
    args = parser.parse_args()
    return static_audit() if args.mode == "static-audit" else prepare(args)


if __name__ == "__main__":
    raise SystemExit(main())
