"""Pure frozen-input validation. Never imports tests or invokes Git/Docker."""

import ast
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path

CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
TEST = "tests/unit/deploy/test_brain_installation_owner.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def literal(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    matches = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            matches.append(ast.literal_eval(node.value))
    assert len(matches) == 1, name
    return matches[0]


def validate(frozen, request, requirements):
    frozen = frozen.resolve(strict=True)
    assert frozen.is_relative_to(CACHE.resolve()) and not frozen.is_symlink()
    source = frozen / "source"
    assert source.resolve(strict=True) == source and source.is_dir()
    for name in ("manifest.json", "frozen.zip"):
        path = frozen / name
        assert stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink()
        assert not path.is_junction()
    raw = (frozen / "manifest.json").read_bytes()
    manifest = json.loads(raw.decode("utf-8"))
    assert hashlib.sha256(raw).hexdigest() == request["manifest_sha256"]
    assert type(manifest["head"]) is str and re.fullmatch("[0-9a-f]{40}", manifest["head"])
    assert manifest["head"] == request["head"]
    assert manifest["head"] not in requirements["old_heads_rejected"]
    assert manifest["archive_sha256"] == request["archive_sha256"]
    assert sha(frozen / "frozen.zip") == manifest["archive_sha256"]
    assert manifest["all_git_blobs_match"] is True
    files = manifest["files"]
    assert type(files) is dict and 2022 <= len(files) == manifest["file_count"] <= 10000
    actual = set()
    for entry in source.rglob("*"):
        assert not entry.is_symlink() and not entry.is_junction()
        mode = entry.lstat().st_mode
        assert stat.S_ISDIR(mode) or stat.S_ISREG(mode)
        if stat.S_ISREG(mode):
            actual.add(entry.relative_to(source).as_posix())
    assert actual == set(files)
    for relative, pin in files.items():
        assert type(relative) is str and not relative.startswith("/") and "\\" not in relative
        assert all(part not in {"", ".", ".."} for part in relative.split("/"))
        assert re.fullmatch("[0-9a-f]{64}", pin)
        path = source / relative
        assert path.resolve(strict=True).is_relative_to(source)
        assert sha(path) == pin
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
        for member in archive.infolist():
            if member.is_dir():
                assert member.filename in parents
    assert files["scripts/linux_gate.py"] == requirements["gate_sha256"]
    assert files["deploy/router/brain_startup_coordinator.py"] == requirements["coordinator_sha256"]
    assert files[TEST] == request["owner_test_sha256"]
    assert (
        literal(source / "deploy/router/brain_clock_probe.py", "_COORDINATOR_SHA")
        == files["deploy/router/brain_startup_coordinator.py"]
    )
    assert (
        literal(source / "deploy/router/brain_root_policy.py", "_PRODUCTION_PROBE_SHA")
        == files["deploy/router/brain_clock_probe.py"]
    )
    assert (
        literal(source / "deploy/router/brain_root_policy.py", "_PRODUCTION_HOME_SHA")
        == files["deploy/router/brain_account_homes.py"]
    )
    assert (
        literal(source / "deploy/router/supervisor_image.py", "KERNEL_SHA")
        == files["deploy/router/supervisor.py"]
    )
    tree = ast.parse((source / TEST).read_text(encoding="utf-8"))
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    assert set(request["native_ast"]) == set(requirements["native_functions"])
    measured = {}
    for name in requirements["native_functions"]:
        measured[name] = hashlib.sha256(
            ast.dump(functions[name], include_attributes=False).encode("utf-8")
        ).hexdigest()
        assert measured[name] == request["native_ast"][name]
    native = ast.unparse(functions["_native_withdraw_controls"])
    assert "os.getresuid() == (0, 0, 0)" in native
    assert "os.getresgid() == (0, 0, 0)" in native
    assert "assert len(passed) == 12" in native
    assert "prefix='p6-withdraw-native-'" in native and "dir='/run'" in native
    source_text = (source / TEST).read_text(encoding="utf-8")
    assert '"--root-native-withdrawal"' in source_text
    assert '"BRAIN_ROOT_WITHDRAWAL_PROOF "' in source_text
    image = ast.parse((source / "deploy/router/supervisor_image.py").read_text(encoding="utf-8"))
    owner = next(
        node
        for node in image.body
        if isinstance(node, ast.ClassDef) and node.name == "BrainInstallationOwner"
    )
    accept = next(
        node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "accept"
    )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "verify_installed_projection_absence"
        and not node.args
        and not node.keywords
        for node in ast.walk(accept)
    )
    return manifest, {name: files[name] for name in requirements["critical_paths"]}, measured
