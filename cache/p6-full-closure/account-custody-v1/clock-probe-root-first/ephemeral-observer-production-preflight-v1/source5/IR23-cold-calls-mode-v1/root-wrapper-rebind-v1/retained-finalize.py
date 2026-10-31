"""Bind one strict V5 cache package to ROOT's actual frozen inputs; never run it."""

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
    parser.add_argument("--kind", required=True, choices=("positive", "negative"))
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
    }
    assert request["format"] == "p6.clock.root-daemon-relay.binding-request.v1"
    assert request["head"] == "18c626f10464b4ae83a642239598b9bf2eff711a"
    assert request["file_count"] == 2031 and type(request["file_count"]) is int
    assert (
        request["archive_sha256"]
        == "6def5a03bf1284d7cce60e45ca2926bc882e16dc48067663a17bac8ccbca80b5"
    )
    requirements = json.loads((HERE / "requirements-unbound.json").read_text(encoding="utf-8"))
    assert (
        sha(HERE / "OUTPUT-LEASE-short-paths.json")
        == "6b6fc3334657c73de94e041dd20f9f9cee97f2ab981b03c65b9ef8b589967560"
    )
    pins = json.loads((HERE / "template-pins.json").read_text(encoding="utf-8"))
    for name, pin in pins.items():
        assert sha(HERE / name) == pin, name
    assert sha(Path(requirements["inspector_path"])) == requirements["inspector_sha256"]
    named_original = Path(request["frozen"])
    assert named_original == Path("C:/Users/NSDAA/CRYPTO/.cache/p6-clock-relay1")
    assert not named_original.is_symlink() and not named_original.is_junction()
    original = named_original.resolve(strict=True)
    raw = (original / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == request["manifest_sha256"]
    manifest = json.loads(raw.decode("utf-8"))
    assert manifest["all_git_blobs_match"] is True
    assert manifest["head"] == request["head"] and manifest["file_count"] == 2031
    assert sha(original / "frozen.zip") == request["archive_sha256"] == manifest["archive_sha256"]
    pure = Path("C:/Users/NSDAA/CRYPTO/.cache") / (
        "clock-relay18c-p" if args.kind == "positive" else "clock-relay18c-n"
    )
    pure.mkdir()  # Fresh only; no overwrite/reuse/deletion on a partial proof failure.
    source = pure / "source"
    source.mkdir()
    files = manifest["files"]
    with zipfile.ZipFile(original / "frozen.zip") as archive:
        members = [member for member in archive.infolist() if not member.is_dir()]
        assert len(members) == len({member.filename for member in members}) == len(files) == 2031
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
            assert target.resolve().is_relative_to(source.resolve())
            with target.open("xb") as output:
                output.write(data)
    (pure / "manifest.json").write_bytes(raw)
    shutil.copyfile(original / "frozen.zip", pure / "frozen.zip")
    path = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
    function = (
        "_native_clock_daemon_relay_control"
        if args.kind == "positive"
        else "_native_worker_birth_gap_control"
    )
    tree = ast.parse((source / path).read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
    assert not node.args.args and not node.args.posonlyargs and not node.args.kwonlyargs
    requirements.update(
        expected_head=request["head"],
        expected_file_count=2031,
        expected_archive_sha256=request["archive_sha256"],
        control_kind=args.kind,
        native_functions={path: function},
        cases=[function],
    )
    request = {
        **request,
        "format": "p6.clock.root-daemon-relay.binding.v1",
        "native_ast": {
            path + "::" + function: hashlib.sha256(
                ast.dump(node, include_attributes=False).encode()
            ).hexdigest()
        },
    }
    specification = importlib.util.spec_from_file_location(
        "clock_relay_cache_inputs", HERE / "frozen_inputs.py"
    )
    assert specification is not None and specification.loader is not None
    common = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(common)
    measured, critical, native_ast = common.validate(pure, request, requirements)
    bound = {
        **request,
        "format": "p6.clock.root-daemon-relay.bound.v1",
        "frozen": str(pure),
        "critical_pins": critical,
        "stage_hashes": requirements["stage_hashes"],
        "control_kind": args.kind,
    }
    inner_tree = ast.parse((HERE / "container_driver.template.py").read_text(encoding="utf-8"))
    replace(inner_tree, "BINDING", bound)
    replace(inner_tree, "CONTROLS", [(path, function)])
    inner = ast.unparse(inner_tree) + "\n"
    compile(inner, "<owned-clock-driver>", "exec", dont_inherit=True)
    outer_tree = ast.parse((HERE / "runner.template.py").read_text(encoding="utf-8"))
    replace(outer_tree, "BINDING", bound)
    replace(outer_tree, "CONTAINER_DRIVER", inner)
    outer = ast.unparse(outer_tree) + "\n"
    compile(outer, "<owned-clock-runner>", "exec", dont_inherit=True)
    envelope = next(
        n for n in outer_tree.body if isinstance(n, ast.FunctionDef) and n.name == "envelope"
    )
    namespace = {"base64": base64, "zlib": zlib, "hashlib": hashlib, "CONTAINER_DRIVER": inner}
    exec(
        compile(ast.Module(body=[envelope], type_ignores=[]), "<pure-envelope-DATA>", "exec"),
        namespace,
    )
    margin = len(subprocess.list2cmdline([namespace["envelope"]()])) + 8000
    assert margin < 30000
    destination = pure / "bound"
    destination.mkdir()
    (destination / "runner.py").write_text(outer, encoding="utf-8", newline="\n")
    (destination / "container_driver.py").write_text(inner, encoding="utf-8", newline="\n")
    shutil.copyfile(HERE / "frozen_inputs.py", destination / "frozen_inputs.py")
    (destination / "requirements.json").write_text(
        json.dumps(requirements, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    module = {
        "format": "p6.clock.root-daemon-relay.module-proof.v1",
        "native_ast": native_ast,
        "critical_pins": critical,
        "all_2031_source_and_ZIP_exact": True,
        "no_tests_imported": True,
        "native_executed": False,
        "no_bytecode_ignored": True,
        "original_source_logs_preserved": True,
    }
    (destination / "module-AST-proof.json").write_text(
        json.dumps(module, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    proof = {
        "format": "p6.clock.root-daemon-relay.frozen-proof.v1",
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
        "state": "PREPARED_BOUND_NATIVE_UNRUN",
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
            "P6-CLOCK-ROOT-RELAY-18c-" + args.kind,
        ],
        "runner_sha256": proof["runner_sha256"],
        "inner_sha256": proof["inner_sha256"],
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "expected_step": requirements["expected_step"],
        "controls": [function],
        "controls_count": 1,
        "frozen_proof_sha256": sha(destination / "frozen-proof.json"),
        "module_AST_proof_sha256": proof["module_AST_proof_sha256"],
        "envelope_command_margin": margin,
        "scope": "Bounded real CLOCK engine DATA/transport or separately traced worker-birth safety control. No installed factory, target, P0, phase/release acceptance.",
        "staging": "No prestaging. Frozen fixture supplies actual six-file/seven-directory custody/postunlink/FD-close/absence receipts; missing facts fail.",
    }
    (destination / "PREPARED.json").write_text(
        json.dumps(prepared, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    common.validate(pure, bound, requirements)
    assert (
        sha(original / "manifest.json") == bound["manifest_sha256"]
        and sha(original / "frozen.zip") == bound["archive_sha256"]
    )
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
