"""Prepare exact ZIP-bound CLOCK native wrapper. Pure cache actions only."""

import argparse
import ast
import base64
import hashlib
import importlib.util
import json
import shutil
import stat
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

assert sys.flags.isolated == 1 and sys.dont_write_bytecode
HERE = Path(__file__).resolve().parent
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace(tree, name, value):
    found = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
    ]
    assert len(found) == 1
    found[0].value = ast.parse(repr(value), mode="eval").body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-binding-sha256", required=True)
    args = parser.parse_args()
    request_path = HERE / "binding-request.json"
    assert sha(request_path) == args.expected_binding_sha256
    request = json.loads(request_path.read_text(encoding="utf-8"))
    assert set(request) == {
        "format",
        "frozen",
        "head",
        "archive_sha256",
        "manifest_sha256",
        "file_count",
        "native_ast",
    }
    assert request["format"] == "p6.clock.root-observer-diagnostic.binding.v1"
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    pins = json.loads((HERE / "template-pins.json").read_text(encoding="utf-8"))
    for name, pin in pins.items():
        assert sha(HERE / name) == pin
    assert sha(Path(requirements["inspector_path"])) == requirements["inspector_sha256"]
    original = Path(request["frozen"])
    raw = (original / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == request["manifest_sha256"]
    manifest = json.loads(raw.decode("utf-8"))
    assert manifest["all_git_blobs_match"] is True and manifest["file_count"] == 2024
    assert sha(original / "frozen.zip") == request["archive_sha256"] == manifest["archive_sha256"]
    destination = HERE / "bound"
    destination.mkdir()
    # Short pure export avoids historical MAX_PATH failures; no mutable source/log copy.
    pure = CACHE / "clock-root-700533e4bd99"
    if pure.exists():
        # Existing exact pure ZIP export is retained, never cleaned or overwritten.
        assert sha(pure / "manifest.json") == request["manifest_sha256"]
        assert sha(pure / "frozen.zip") == request["archive_sha256"]
    else:
        pure.mkdir()
        source = pure / "source"
        source.mkdir()
        files = manifest["files"]
        with zipfile.ZipFile(original / "frozen.zip") as archive:
            members = [member for member in archive.infolist() if not member.is_dir()]
            assert (
                len(members) == len({member.filename for member in members}) == len(files) == 2024
            )
            assert {member.filename for member in members} == set(files)
            parents = {
                parent.as_posix() + "/"
                for name in files
                for parent in Path(name).parents
                if parent.as_posix() != "."
            }
            for member in archive.infolist():
                name = member.filename.rstrip("/")
                assert name and not name.startswith("/") and "\\" not in name
                assert all(part not in {"", ".", ".."} for part in name.split("/"))
                assert not stat.S_ISLNK(member.external_attr >> 16)
                if member.is_dir():
                    assert member.filename in parents
            for member in members:
                data = archive.read(member)
                assert hashlib.sha256(data).hexdigest() == files[member.filename]
                target = source / member.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(data)
        (pure / "manifest.json").write_bytes(raw)
        shutil.copyfile(original / "frozen.zip", pure / "frozen.zip")
    spec = importlib.util.spec_from_file_location("clock_pure_inputs", HERE / "frozen_inputs.py")
    assert spec and spec.loader
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)  # Pure cache validator, no project/test/Gate import.
    measured, critical, native_ast = common.validate(pure, request, requirements)
    bound = {
        **request,
        "format": "p6.clock.root-observer-diagnostic.bound.v1",
        "frozen": str(pure),
        "critical_pins": critical,
    }
    inner_tree = ast.parse((HERE / "container_driver.template.py").read_text(encoding="utf-8"))
    replace(inner_tree, "BINDING", bound)
    inner = ast.unparse(inner_tree) + "\n"
    compile(inner, "<owned-clock-driver>", "exec", dont_inherit=True)
    outer_tree = ast.parse((HERE / "runner.template.py").read_text(encoding="utf-8"))
    replace(outer_tree, "BINDING", bound)
    replace(outer_tree, "CONTAINER_DRIVER", inner)
    outer = ast.unparse(outer_tree) + "\n"
    compile(outer, "<owned-clock-runner>", "exec", dont_inherit=True)
    node = next(
        node
        for node in outer_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": inner}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<pure-compression>", "exec"), namespace)
    bootstrap = namespace["envelope"]()
    margin = len(subprocess.list2cmdline([bootstrap])) + 8000
    assert margin < 30000
    (destination / "runner.py").write_text(outer, encoding="utf-8", newline="\n")
    (destination / "container_driver.py").write_text(inner, encoding="utf-8", newline="\n")
    for name in ("frozen_inputs.py", "requirements.json"):
        shutil.copyfile(HERE / name, destination / name)
    module = {
        "format": "p6.clock.root-observer-diagnostic.module-proof.v1",
        "native_ast": native_ast,
        "critical_pins": critical,
        "all_2024_source_and_ZIP_exact": True,
        "literal_coordinator_probe_home_policy_kernel_chain_exact": True,
        "no_tests_imported": True,
        "native_executed": False,
        "no_bytecode_ignored": True,
        "original_source_logs_preserved": True,
    }
    (destination / "module-AST-proof.json").write_text(
        json.dumps(module, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    proof = {
        "format": "p6.clock.root-observer-diagnostic.frozen-proof.v1",
        "binding": bound,
        "binding_request_sha256": args.expected_binding_sha256,
        "runner_sha256": sha(destination / "runner.py"),
        "inner_sha256": sha(destination / "container_driver.py"),
        "inputs_sha256": sha(destination / "frozen_inputs.py"),
        "requirements_sha256": sha(destination / "requirements.json"),
        "module_AST_proof_sha256": sha(destination / "module-AST-proof.json"),
    }
    (destination / "frozen-proof.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    prepared = {
        "state": "PREPARED_DIAGNOSTIC_OBSERVER_ONLY_NATIVE_UNRUN",
        "qualified": False,
        "native_executed": False,
        "phase_ready": False,
        "source": bound,
        "original_frozen": str(original),
        "execute_argv": [
            "C:/Python314/python.exe",
            "-I",
            "-B",
            str(destination / "runner.py"),
            "--label",
            "P6-CLOCK-OBSERVER-DIAG-700533e4bd99",
        ],
        "runner_sha256": proof["runner_sha256"],
        "inner_sha256": proof["inner_sha256"],
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "expected_step": requirements["expected_step"],
        "controls": requirements["cases"],
        "controls_count": 1,
        "frozen_proof_sha256": sha(destination / "frozen-proof.json"),
        "module_AST_proof_sha256": proof["module_AST_proof_sha256"],
        "envelope_command_margin": margin,
        "scope": "FAILED direct Probe observer diagnostic only; group is UNRUN and is not requested. Dedicated session-leader Root0 workers, real native peer1120/FD/reap facts; synthetic exec programs DATA. Not full daemon/central sole-reaper/cross-container/P0/phase/deployment acceptance. No old Root12/Root2 replay. Diagnostic instrumentation is not acceptance; wrapper always returns nonzero and qualified=false.",
        "staging": "Exact fixed native root0:0 regular0644 nlink1 on private RW rootfs with held read-only FD/native full fences/hash before-after and exact owned-inode cleanup; /src Docker RO. No additional mount/cap or claim of immutable filesystem at fixed path.",
    }
    (destination / "PREPARED.json").write_text(
        json.dumps(prepared, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    common.validate(pure, bound, requirements)
    print(
        json.dumps(
            {
                "prepared": str(destination / "PREPARED.json"),
                "sha256": sha(destination / "PREPARED.json"),
                "native_executed": False,
                "command_margin": margin,
            }
        )
    )


if __name__ == "__main__":
    main()
