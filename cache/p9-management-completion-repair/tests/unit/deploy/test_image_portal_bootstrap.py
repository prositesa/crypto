# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Real owned files/process sessions with an explicit ordinary-uid privilege profile.

The metadata profile does not prove Root, uid1002, mounted state, IMAGE admission,
TLS/listener readiness or external pairing. Existing malformed state is never reset.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from tests.unit.deploy.test_image_release_coupling import (
    K,
    _activate,
)
from tests.unit.deploy.test_image_release_coupling import (
    installed as installed,  # noqa: PLC0414 -- Actual receiver artifacts with declared native ownership DATA.
)

from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


class OrdinaryDirectoryProfile:
    @staticmethod
    def SafeDirectory(path: Path, _owner: int) -> kernel.SafeDirectory:  # noqa: N802 -- Original Kernel port name.
        return kernel.SafeDirectory(path, os.geteuid())


@pytest.fixture
def portal_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "portal-state"
    path.mkdir(mode=0o700)
    monkeypatch.setattr(image, "PORTAL", path)
    monkeypatch.setattr(image, "PORTAL_UID", os.geteuid())
    monkeypatch.setattr(image, "CORESOCK_GID", os.getegid())
    return path


def test_fixed_runtime_directory_is_created_with_exact_pair_custody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = tmp_path / "run"
    parent.mkdir(mode=0o700)
    target = parent / "trader-portal"
    monkeypatch.setattr(image, "PORTAL_RUN", target)
    monkeypatch.setattr(image, "PORTAL_UID", os.geteuid())
    monkeypatch.setattr(image, "CORESOCK_GID", os.getegid())
    profile = cast("image.Kernel", OrdinaryDirectoryProfile)
    image._portal_runtime_directory(profile)
    before = target.stat()
    assert stat.S_IMODE(before.st_mode) == 0o750
    assert (before.st_uid, before.st_gid) == (os.geteuid(), os.getegid())
    image._portal_runtime_directory(profile)
    assert (target.stat().st_dev, target.stat().st_ino) == (before.st_dev, before.st_ino)
    assert list(target.iterdir()) == []


@pytest.mark.parametrize("kind", ["mode", "file", "symlink"])
def test_existing_runtime_custody_is_refused_without_repair_or_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    parent = tmp_path / "run"
    parent.mkdir(mode=0o700)
    target = parent / "trader-portal"
    if kind == "mode":
        target.mkdir(mode=0o700)
    elif kind == "file":
        target.write_bytes(b"foreign owned DATA")
    else:
        other = parent / "other"
        other.mkdir(mode=0o750)
        target.symlink_to(other, target_is_directory=True)
    before = target.lstat()
    monkeypatch.setattr(image, "PORTAL_RUN", target)
    monkeypatch.setattr(image, "PORTAL_UID", os.geteuid())
    monkeypatch.setattr(image, "CORESOCK_GID", os.getegid())
    with pytest.raises((OSError, image.ImageError)):
        image._portal_runtime_directory(cast("image.Kernel", OrdinaryDirectoryProfile))
    assert target.lstat() == before


def _portal_spec(installed: Path) -> kernel.ServiceSpec:
    return kernel.ServiceSpec(
        "portal",
        (str(installed / "venv/bin/python"), "-I", "-B", "-m", "trader_dash"),
        installed,
        (os.getegid(),),
    )


def test_absent_device_pair_uses_original_initializer_once_then_only_opens_existing(
    installed: Path, portal_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _activate(installed)
    calls: list[tuple[str, ...]] = []

    def initialize(_k: object, argv: tuple[str, ...], directory: Path) -> bytes:
        assert directory == installed
        calls.append(argv)
        with DeviceCustody.create_owned(portal_directory, SystemClock()):
            pass
        return b""

    monkeypatch.setattr(image, "_portal_command", initialize)
    image._portal_device_inputs(K, _portal_spec(installed))
    assert calls == [
        (
            str(installed / "venv/bin/python"),
            "-I",
            "-B",
            "-c",
            (
                "from trader_dash.devices import create_portal_devices\n"
                "from trader_domain.clock import SystemClock\n"
                "with create_portal_devices(SystemClock()):\n"
                "    pass\n"
            ),
        )
    ]
    before = {name: (portal_directory / name).stat() for name in ("devices.json", "devices.lock")}
    image._portal_device_inputs(K, _portal_spec(installed))
    assert len(calls) == 1
    assert {name: (portal_directory / name).stat() for name in before} == before
    with DeviceCustody.open_owned(portal_directory, SystemClock()) as custody:
        assert custody.revision() == 0


@pytest.mark.parametrize("existing", ["devices.json", "devices.lock"])
def test_partial_device_state_never_initializes_or_resets(
    installed: Path, portal_directory: Path, monkeypatch: pytest.MonkeyPatch, existing: str
) -> None:
    _activate(installed)
    path = portal_directory / existing
    path.write_bytes(b"existing private DATA")
    path.chmod(0o600)
    before = path.stat()

    def forbidden(*_arguments: object) -> bytes:
        raise AssertionError("existing mixed state reached initializer")

    monkeypatch.setattr(image, "_portal_command", forbidden)
    with pytest.raises(image.ImageError, match="partial state"):
        image._portal_device_inputs(K, _portal_spec(installed))
    assert path.read_bytes() == b"existing private DATA"
    assert path.stat() == before
    assert tuple(portal_directory.iterdir()) == (path,)


def test_existing_malformed_pair_is_preserved_for_original_portal_refusal(
    installed: Path, portal_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _activate(installed)
    for name in ("devices.json", "devices.lock"):
        path = portal_directory / name
        path.write_bytes(b"invalid existing DATA")
        path.chmod(0o600)
    before = {path.name: path.read_bytes() for path in portal_directory.iterdir()}

    def forbidden(*_arguments: object) -> bytes:
        raise AssertionError("malformed existing state reached initializer")

    monkeypatch.setattr(image, "_portal_command", forbidden)
    image._portal_device_inputs(K, _portal_spec(installed))
    with pytest.raises(CustodyHeldError):
        DeviceCustody.open_owned(portal_directory, SystemClock())
    assert {path.name: path.read_bytes() for path in portal_directory.iterdir()} == before


def test_portal_subcommand_owns_its_actual_native_session(tmp_path: Path) -> None:
    class Command:
        def command(self) -> tuple[str, ...]:
            return (
                sys.executable,
                "-I",
                "-B",
                "-c",
                "import json,os;print(json.dumps([os.getpid(),os.getpgrp(),os.getsid(0)]))",
            )

        def environment(self) -> dict[str, str]:
            return {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}

    class NativeSessionProfile:
        @staticmethod
        def ServiceSpec(name: str, _argv: tuple[str, ...], directory: Path) -> Command:  # noqa: N802 -- Original Kernel port name.
            assert name == "portal"
            assert directory == tmp_path
            return Command()

    raw = image._portal_command(cast("image.Kernel", NativeSessionProfile), ("/unused",), tmp_path)
    pid, group, session = json.loads(raw)
    assert type(pid) is int
    assert pid > 0
    assert (group, session) == (pid, pid)
