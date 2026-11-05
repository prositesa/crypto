# ruff: noqa: INP001
"""Runner code DAC; ordinary DATA controls and an explicit x86 ROOT supplement.

Receipt/fact/broker fixtures are declared DATA, never production release authority.
The ROOT supplement uses actual deploy/runner credentials, venv, pip and imports.
No account, credential, CLI, network or installed product path is used.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import secrets
import stat
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from deploy.router import release_manifest as rm
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release
from scripts.deploy import build_bundle as build
from tests.conftest import PROJECT_ROOT
from tests.unit.deploy.test_bundle import bundle, inputs, wheel
from tests.unit.deploy.test_release_tool import UnitBroker, UnitCommands, UnitFacts


@pytest.mark.parametrize("refuse", [False, True])
def test_only_verified_installed_version_is_traversable(tmp_path: Path, refuse: bool) -> None:
    root = release.Directory(tmp_path, os.getuid(), os.getgid())
    try:
        result = release.Receiver(
            root, UnitCommands(), UnitFacts(), UnitBroker(state="FAIL") if refuse else UnitBroker()
        ).install(bundle())
        directories = [path for path in tmp_path.iterdir() if path.is_dir()]
        assert len(directories) == 1
        candidate = directories[0]
        assert stat.S_IMODE(candidate.stat().st_mode) == (0o750 if refuse else 0o751)
        assert result["state"] == ("STAGED" if refuse else "INSTALLED")
        assert stat.S_IMODE((candidate / "packages").stat().st_mode) == 0o750
        assert stat.S_IMODE((candidate / image.RECEIPT).stat().st_mode) == 0o640
        assert stat.S_IMODE((candidate / rm.MANIFEST_NAME).stat().st_mode) == 0o640
    finally:
        root.close()


def test_build_child_code_modes_do_not_inherit_private_parent_umask(tmp_path: Path) -> None:
    parent_mask = os.umask(0o077)
    try:
        result = release.NativeCommands.run(
            (
                sys.executable,
                "-I",
                "-c",
                (
                    "from pathlib import Path; Path('code').mkdir(); "
                    "Path('code/module.py').write_text('VALUE = 1\\n', encoding='utf-8')"
                ),
            ),
            tmp_path,
        )
        assert result == release.CommandResult(0)
        observed_mask = os.umask(0o077)
        assert observed_mask == 0o077
    finally:
        os.umask(parent_mask)
    assert stat.S_IMODE((tmp_path / "code").stat().st_mode) == 0o755
    assert stat.S_IMODE((tmp_path / "code/module.py").stat().st_mode) == 0o644


def test_native_entry_requires_actual_root_before_creating_files() -> None:
    assert os.geteuid() == 1000
    with pytest.raises(release.ReleaseError, match="actual Root required"):
        _root_native_release_access()


def test_source_keeps_receiver_stage_and_record_privacy() -> None:
    source = ast.parse(
        (PROJECT_ROOT / "deploy/router/trader_release.py").read_text(encoding="utf-8")
    )
    directory = next(
        n for n in source.body if isinstance(n, ast.ClassDef) and n.name == "Directory"
    )
    create = next(
        n for n in directory.body if isinstance(n, ast.FunctionDef) and n.name == "create"
    )
    mkdir = next(
        n
        for n in ast.walk(create)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "mkdir"
    )
    assert ast.literal_eval(mkdir.args[1]) == 0o750
    write = next(n for n in directory.body if isinstance(n, ast.FunctionDef) and n.name == "write")
    default = write.args.kw_defaults[0]
    assert default is not None
    assert ast.literal_eval(default) == 0o640


class PrivateBuildCommands:
    """Exercise real NativeCommands under a restrictive caller mask; no command mock."""

    @staticmethod
    def run(argv: tuple[str, ...], directory: Path) -> object:
        mask = os.umask(0o077)
        try:
            return release.NativeCommands.run(argv, directory)
        finally:
            os.umask(mask)


def _deploy_install(root_path: str, bundle_path: str) -> dict[str, object]:
    assert os.getresuid() == (1003, 1003, 1003)
    assert os.getgroups() == [1004]
    executable = Path(sys.executable).resolve()
    root = release.Directory(Path(root_path), 1003, 1004)
    try:
        return release.Receiver(
            root,
            PrivateBuildCommands(),
            UnitFacts(
                python_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
                target=rm.Target("cp314", "manylinux_2_41_x86_64"),
            ),
            UnitBroker(executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest()),
        ).install(Path(bundle_path).read_bytes())
    finally:
        root.close()


def _native_bundle() -> bytes:
    """Actual project/import dependency bytes in a fixture wheel; no invented package API."""
    spec, snapshot, _project, lock, dependencies = inputs()
    payload = {
        path.relative_to(PROJECT_ROOT / "src").as_posix(): path.read_bytes()
        for name in ("trader_harness", "trader_domain")
        for path in (PROJECT_ROOT / "src" / name).rglob("*")
        if path.is_file() and path.suffix in {".py", ".typed"}
    }
    for name in (
        "pydantic",
        "pydantic_core",
        "annotated_types",
        "typing_inspection",
        "typing_extensions",
        "websockets",
    ):
        found = importlib.util.find_spec(name)
        assert found is not None
        assert found.origin is not None
        location = Path(found.origin)
        paths = location.parent.rglob("*") if found.submodule_search_locations else [location]
        for path in paths:
            if path.is_file() and "__pycache__" not in path.parts:
                relative = (
                    path.relative_to(location.parent.parent)
                    if found.submodule_search_locations
                    else Path(path.name)
                )
                payload[relative.as_posix()] = path.read_bytes()
    filename = "trader_desktop-0.0.0.dev0-cp314-cp314-manylinux_2_41_x86_64.whl"
    actual = wheel(filename, payload=payload, project=True)
    spec = replace(spec, target=rm.Target("cp314", "manylinux_2_41_x86_64"))
    return build.pack_bundle(spec, snapshot, (filename, actual), lock, dependencies)


def _runner_command(python: Path, code: str) -> tuple[str, ...]:
    return kernel.ServiceSpec(
        "runner@codex_cli", (str(python), "-I", "-B", "-c", code), python.parents[2], (1110,)
    ).command()


def _root_native_release_access() -> dict[str, object]:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise release.ReleaseError("actual Root required")
    if os.uname().machine != "x86_64":
        raise release.ReleaseError("explicit native x86 Root supplement required")
    base = Path("/run") / ("trader-runner-release-access-" + secrets.token_hex(16))
    base.mkdir(mode=0o755)
    base.chmod(0o755)
    root_path = base / "releases"
    root_path.mkdir(mode=0o755)
    os.chown(root_path, 1003, 1004)
    archive = base / "fixture.tar"
    archive.write_bytes(_native_bundle())
    archive.chmod(0o644)
    source = str(PROJECT_ROOT)
    install = (
        "import sys,json; sys.path[:0]=[sys.argv[1]+'/src',sys.argv[1]]; "
        "from tests.unit.deploy.test_brain_runner_release_access import _deploy_install; "
        "print(json.dumps(_deploy_install(sys.argv[2],sys.argv[3])))"
    )
    # Actual receiver runs under deploy; only its Fact/Broker records are fixture DATA.
    completed = subprocess.run(
        (sys.executable, "-I", "-B", "-c", install, source, str(root_path), str(archive)),
        user=1003,
        group=1003,
        extra_groups=[1004],
        umask=0o022,
        capture_output=True,
        timeout=120,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert result["state"] == "INSTALLED"
    version = root_path / result["version"]
    python = version / "venv/bin/python"
    code = (
        "import os,sys; import trader_harness.supervisor.startup; "
        "assert os.getresuid()==(1133,1133,1133); "
        "assert os.getgroups()==[1110]; assert '/src' not in sys.path; print('ACCESS_OK')"
    )
    observed = subprocess.run(
        _runner_command(python, code),
        cwd=version,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert observed.returncode == 0, (observed.returncode, observed.stderr)
    assert observed.stdout == b"ACCESS_OK\n"
    assert stat.S_IMODE(version.stat().st_mode) == 0o751
    for path in (version / image.RECEIPT, version / rm.MANIFEST_NAME):
        assert stat.S_IMODE(path.stat().st_mode) == 0o640
        denied = subprocess.run(
            (
                *_runner_command(
                    python, "import pathlib,sys; pathlib.Path(sys.argv[1]).read_bytes()"
                ),
                str(path),
            ),
            cwd=version,
            capture_output=True,
            timeout=30,
            check=False,
        )
        assert denied.returncode != 0
        assert b"PermissionError" in denied.stderr
    assert stat.S_IMODE((version / "packages").stat().st_mode) == 0o750
    # Restart path still checks genuine original receiver metadata; no fake Root selection.
    (root_path / "current").symlink_to(version.name)
    os.lchown(root_path / "current", 1003, 1004)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(image, "RELEASES", root_path)
        native_kernel = cast("image.Kernel", kernel)
        selected = image.active_release(native_kernel)
        assert selected is not None
        assert selected.path == version
        image._runner_program_ready(native_kernel, selected, "codex_cli")
        version.chmod(0o750)
        with pytest.raises(image.ImageError, match="runner program unavailable"):
            image._runner_program_ready(native_kernel, selected, "codex_cli")
    return {
        "status": "PASS",
        "controls": [
            "native-deploy-build",
            "native-runner-import",
            "metadata-denied",
            "restart-selection",
            "unavailable-code-held",
        ],
        "scope": (
            "X86_ROOT_SUPPLEMENT_ONLY; fixture facts/broker not release authority; ARM Root/P0 open"
        ),
        "retained_fixture": str(base),
    }


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-native-release-access"]:
        raise SystemExit("explicit --root-native-release-access required")
    print(json.dumps(_root_native_release_access(), sort_keys=True))  # noqa: T201 - native receipt.
