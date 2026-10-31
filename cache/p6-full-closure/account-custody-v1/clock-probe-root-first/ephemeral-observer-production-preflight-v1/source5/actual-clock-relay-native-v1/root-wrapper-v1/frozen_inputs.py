"""Strict pure ZIP/source/AST checks. No test imports or native execution."""

import ast
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path

CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def literal(path, name):
    found = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign)
            else []
        )
        if any((isinstance(target, ast.Name) and target.id == name for target in targets)):
            found.append(ast.literal_eval(node.value))
    assert len(found) == 1, name
    return found[0]


def validate(frozen, request, requirements):
    frozen = frozen.resolve(strict=True)
    assert (
        frozen
        in {
            Path("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-p").resolve(),
            Path("C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-n").resolve(),
        }
        and (not frozen.is_symlink())
        and (not frozen.is_junction())
    )
    source = frozen / "source"
    assert source.resolve(strict=True) == source and source.is_dir()
    for name in ("manifest.json", "frozen.zip"):
        path = frozen / name
        assert (
            stat.S_ISREG(path.lstat().st_mode)
            and (not path.is_symlink())
            and (not path.is_junction())
        )
    raw = (frozen / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == request["manifest_sha256"]
    manifest = json.loads(raw.decode("utf-8"))
    assert manifest["head"] == request["head"] == "18c626f10464b4ae83a642239598b9bf2eff711a"
    assert manifest["head"] not in requirements["old_heads_rejected"]
    assert manifest["all_git_blobs_match"] is True
    assert manifest["archive_sha256"] == request["archive_sha256"] == sha(frozen / "frozen.zip")
    files = manifest["files"]
    assert (
        type(files) is dict
        and len(files) == manifest["file_count"] == request["file_count"] == 2031
    )
    actual = set()
    for entry in source.rglob("*"):
        assert not entry.is_symlink() and (not entry.is_junction())
        mode = entry.lstat().st_mode
        assert stat.S_ISDIR(mode) or stat.S_ISREG(mode)
        if stat.S_ISREG(mode):
            actual.add(entry.relative_to(source).as_posix())
    assert actual == set(files)
    for relative, pin in files.items():
        assert type(relative) is str and (not relative.startswith("/")) and ("\\" not in relative)
        assert all((part not in {"", ".", ".."} for part in relative.split("/")))
        assert re.fullmatch("[0-9a-f]{64}", pin)
        path = source / relative
        assert path.resolve(strict=True).is_relative_to(source) and sha(path) == pin
    with zipfile.ZipFile(frozen / "frozen.zip") as archive:
        members = [member for member in archive.infolist() if not member.is_dir()]
        assert len(members) == len({member.filename for member in members}) == len(files)
        assert {member.filename for member in members} == set(files)
        for member in members:
            assert not stat.S_ISLNK(member.external_attr >> 16)
            assert hashlib.sha256(archive.read(member)).hexdigest() == files[member.filename]
        parents = {
            parent.as_posix() + "/"
            for name in files
            for parent in Path(name).parents
            if parent.as_posix() != "."
        }
        assert all((member.filename in parents for member in archive.infolist() if member.is_dir()))
    assert {path: files[path] for path in requirements["critical_paths"]} == requirements[
        "expected_critical_pins"
    ]
    assert files["scripts/linux_gate.py"] == requirements["gate_sha256"]
    assert files["deploy/router/brain_startup_coordinator.py"] == requirements["coordinator_sha256"]
    pairs = [
        (
            "deploy/router/brain_clock_probe.py",
            "_COORDINATOR_SHA",
            "deploy/router/brain_startup_coordinator.py",
        ),
        (
            "deploy/router/brain_root_policy.py",
            "_PRODUCTION_PROBE_SHA",
            "deploy/router/brain_clock_probe.py",
        ),
        (
            "deploy/router/brain_root_policy.py",
            "_PRODUCTION_HOME_SHA",
            "deploy/router/brain_account_homes.py",
        ),
        ("deploy/router/supervisor_image.py", "KERNEL_SHA", "deploy/router/supervisor.py"),
    ]
    for path, name, target in pairs:
        assert literal(source / path, name) == files[target]
    gate_tree = ast.parse((source / "scripts/linux_gate.py").read_text(encoding="utf-8"))
    gate_nodes = {}
    for node in gate_tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            gate_nodes[node.name] = node
            if isinstance(node, ast.ClassDef):
                for method in node.body:
                    if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        gate_nodes[node.name + "." + method.name] = method
    assert {
        name: hashlib.sha256(
            ast.dump(gate_nodes[name], include_attributes=False).encode("utf-8")
        ).hexdigest()
        for name in requirements["expected_gate_api_ast"]
    } == requirements["expected_gate_api_ast"]
    for name, value in requirements["expected_gate_constants"].items():
        assert literal(source / "scripts/linux_gate.py", name) == value
    measured = {}
    assert set(request["native_ast"]) == {
        path + "::" + name for path, name in requirements["native_functions"].items()
    }
    for path, function in requirements["native_functions"].items():
        tree = ast.parse((source / path).read_text(encoding="utf-8"))
        functions = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == function
        ]
        assert len(functions) == 1 and function.startswith("_native_")
        measured[path + "::" + function] = hashlib.sha256(
            ast.dump(functions[0], include_attributes=False).encode("utf-8")
        ).hexdigest()
        assert measured[path + "::" + function] == request["native_ast"][path + "::" + function]
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and (node.func.attr == "parametrize")
                and node.args
            ):
                try:
                    names = ast.literal_eval(node.args[0])
                except (ValueError, TypeError):
                    continue
                assert "request" not in (
                    [x.strip() for x in names.split(",")] if isinstance(names, str) else names
                )
    text = ast.unparse(
        ast.parse(
            (source / "tests/unit/deploy/test_brain_clock_observer.py").read_text(encoding="utf-8")
        )
    )
    assert "os.getpid() == os.getpgrp() == os.getsid(0)" in text
    assert "owner = probe.ClockProbe()" in text
    assert "operation.wait_status == 0" in text
    return (manifest, {path: files[path] for path in requirements["critical_paths"]}, measured)
