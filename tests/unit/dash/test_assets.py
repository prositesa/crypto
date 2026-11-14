"""Original package asset producer on real Linux files and the original wheel.

Temporary root descriptors contain exact public package bytes as DATA. They do
not qualify deployed ownership, HTTP serving, TLS or browser/native acceptance.
No protected device/Core path, credentials or remote request enters these tests.
"""

from __future__ import annotations

import base64
import csv
import errno
import hashlib
import importlib.metadata
import io
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast
from urllib.parse import urljoin

import pytest

from trader_dash import assets
from trader_domain.portal_security import ResponseKind

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import FrameType


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux asset mechanics")

_RELATIVE = frozenset(
    {
        ("index.html",),
        ("app.css",),
        ("app.js",),
        ("fonts", "ArabicSans.woff2"),
        ("fonts", "OFL.txt"),
        ("PROVENANCE.json",),
    }
)
_MEDIA = {
    ("index.html",): "text/html; charset=utf-8",
    ("app.css",): "text/css; charset=utf-8",
    ("app.js",): "text/javascript; charset=utf-8",
    ("fonts", "ArabicSans.woff2"): "font/woff2",
    ("fonts", "OFL.txt"): "text/plain; charset=utf-8",
    ("PROVENANCE.json",): "application/json",
}
_FONT_SHA = "ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669"
_BUILD_TIMEOUT_S = 120


def _package_root() -> Path:
    return Path(assets.__file__).resolve().parent / "static"


def _spec(relative: tuple[str, ...]) -> assets._Spec:
    return next(row for row in assets._SPECS if row.relative == relative)


def _fd_state() -> dict[int, tuple[int, int, int]]:
    result: dict[int, tuple[int, int, int]] = {}
    for path in Path("/proc/self/fd").iterdir():
        descriptor = int(path.name)
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
    return result


@dataclass
class AssetFiles:
    root: Path
    descriptor: int

    def path(self, row: assets._Spec) -> Path:
        return self.root.joinpath(*row.relative)


@contextmanager
def _asset_files(path: Path) -> Iterator[AssetFiles]:
    root = path / "original-public-assets-DATA"
    root.mkdir()
    for row in assets._SPECS:
        target = root.joinpath(*row.relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_package_root().joinpath(*row.relative).read_bytes())
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        yield AssetFiles(root, descriptor)
    finally:
        os.close(descriptor)


def _attempt_read(
    descriptor: int, row: assets._Spec
) -> tuple[bytes | None, assets.PortalAssetsHeldError | OSError | None]:
    try:
        body = assets._read(descriptor, row)
    except assets.PortalAssetsHeldError as error:
        return None, error
    except OSError as error:
        return None, error
    return body, None


def _attempt_check(
    owner: assets.PortalAssets, value: assets.PortalAsset
) -> assets.PortalAssetsHeldError | None:
    try:
        owner.check(value)
    except assets.PortalAssetsHeldError as error:
        return error
    return None


def _attempt_select(
    owner: assets.PortalAssets, path: str
) -> tuple[assets.PortalAsset | None, assets.PortalAssetsHeldError | None]:
    try:
        value = owner.select(path)
    except assets.PortalAssetsHeldError as error:
        return None, error
    return value, None


def _expected_route(relative: tuple[str, ...], digest: str) -> str:
    if relative == ("index.html",):
        return "/"
    item = Path(*relative)
    filename = item.stem + "." + digest + item.suffix
    return "/static/" + "/".join((*relative[:-1], filename))


def test_original_package_owner_selects_the_exact_six_current_public_assets() -> None:
    before = _fd_state()
    owner = assets.PortalAssets()
    observed = []
    for row in assets._SPECS:
        expected = _package_root().joinpath(*row.relative).read_bytes()
        digest = hashlib.sha256(expected).hexdigest()
        route = _expected_route(row.relative, digest)
        value = owner.select(route)
        assert type(value) is assets.PortalAsset
        owner.check(value)
        observed.append((row, value, expected, digest, route, owner.select(route) is value))
    after = _fd_state()
    assert len(observed) == 6
    assert frozenset(row.relative for row, *_rest in observed) == _RELATIVE
    assert before == after
    for row, value, expected, digest, route, same in observed:
        assert same
        assert row.route == route == value.path
        assert value.body == expected
        assert value.sha256 == row.sha256 == digest
        assert value.size == row.size == len(expected)
        assert value.media_type == row.media_type == _MEDIA[row.relative]
        assert value.kind is (
            ResponseKind.SHELL if row.relative == ("index.html",) else ResponseKind.HASHED_STATIC
        )
    font = owner.select(_spec(("fonts", "ArabicSans.woff2")).route)
    assert type(font) is assets.PortalAsset
    assert font.body[:4] == b"wOF2"
    assert font.sha256 == _FONT_SHA
    shell = owner.select("/")
    assert type(shell) is assets.PortalAsset
    assert _spec(("app.css",)).route.encode("ascii") in shell.body
    assert _spec(("app.js",)).route.encode("ascii") in shell.body
    css = owner.select(_spec(("app.css",)).route)
    assert type(css) is assets.PortalAsset
    relative_font = "./fonts/" + font.path.rsplit("/", 1)[1]
    assert relative_font.encode("ascii") in css.body
    assert urljoin(css.path, relative_font) == font.path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/index.html",
        "/static/app.css",
        "/static/app.js",
        "/static/fonts/ArabicSans.woff2",
        "/static/../app.css",
        "/../pyproject.toml",
        "/static/%2e%2e/pyproject.toml",
        "/?query=1",
        "/#fragment",
        "/api/v1/brains/codex_cli",
    ],
)
def test_original_owner_refuses_every_undeclared_route_without_aliases(path: str) -> None:
    owner = assets.PortalAssets()
    assert owner.select(path) is None
    for row in assets._SPECS:
        assert owner.select(row.route + "?query=1") is None


@pytest.mark.parametrize("path_data", [None, False, 1, b"/", ["/"], {"path": "/"}])
def test_original_select_rejects_nonnative_text_before_route_comparison(path_data: object) -> None:
    owner = assets.PortalAssets()
    before = _fd_state()
    value, error = _attempt_select(owner, cast("str", path_data))
    healthy = owner.select("/")
    after = _fd_state()
    assert value is None
    assert type(error) is assets.PortalAssetsHeldError
    assert type(healthy) is assets.PortalAsset
    owner.check(healthy)
    assert before == after


class _TextData(str):
    __slots__ = ()


class _BytesData(bytes):
    __slots__ = ()


class _IntData(int):
    __slots__ = ()


def _changed_field(original: object, field: str) -> object:
    if field == "body":
        assert type(original) is bytes
        return _BytesData(original)
    if field == "size":
        assert type(original) is int
        return _IntData(original)
    if field == "kind":
        assert type(original) is ResponseKind
        return original.value
    assert type(original) is str
    return _TextData(original)


@pytest.mark.parametrize("field", ["path", "body", "media_type", "sha256", "size", "kind"])
def test_original_owned_entry_checks_native_fields_again_at_check_and_select(field: str) -> None:
    owner = assets.PortalAssets()
    value = owner.select("/")
    assert type(value) is assets.PortalAsset
    original: object = getattr(value, field)
    before = _fd_state()
    object.__setattr__(value, field, _changed_field(original, field))
    try:
        check_error = _attempt_check(owner, value)
        selected, select_error = _attempt_select(owner, "/")
        after_failure = _fd_state()
    finally:
        object.__setattr__(value, field, original)
    owner.check(value)
    healthy = owner.select("/")
    after_restored = _fd_state()
    assert type(check_error) is assets.PortalAssetsHeldError
    assert selected is None
    assert type(select_error) is assets.PortalAssetsHeldError
    assert healthy is value
    assert before == after_failure == after_restored


def test_actual_temporary_rootfd_reads_original_rows_without_consuming_caller_fd(
    tmp_path: Path,
) -> None:
    with _asset_files(tmp_path) as files:
        before = _fd_state()
        observed = [
            (assets._read(files.descriptor, row), files.path(row).read_bytes())
            for row in assets._SPECS
        ]
        alive = os.fstat(files.descriptor)
        after = _fd_state()
    assert all(actual == expected for actual, expected in observed)
    assert alive.st_ino == before[files.descriptor][1]
    assert before == after


def _mutate_file(target: Path, outside: Path, original: bytes, fault: str) -> None:
    if fault == "wrong-hash":
        target.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    elif fault == "truncated":
        target.write_bytes(original[:-1])
    elif fault == "oversized":
        target.write_bytes(original + b"X")
    else:
        target.unlink()
        if fault == "symlink":
            outside.write_bytes(original)
            target.symlink_to(outside)
        elif fault == "hardlink":
            outside.write_bytes(original)
            os.link(outside, target)
        elif fault == "directory":
            target.mkdir()
        else:
            assert fault == "fifo"
            os.mkfifo(target)


def _restore_file(target: Path, original: bytes) -> None:
    if target.is_dir() and not target.is_symlink():
        target.rmdir()
    else:
        target.unlink()
    target.write_bytes(original)


@pytest.mark.parametrize(
    "fault", ["wrong-hash", "truncated", "oversized", "symlink", "hardlink", "directory", "fifo"]
)
def test_real_file_mutants_hold_and_close_every_owned_fd_then_restore_healthy(
    tmp_path: Path, fault: str
) -> None:
    row = _spec(("app.js",))
    with _asset_files(tmp_path) as files:
        target = files.path(row)
        original = target.read_bytes()
        before = _fd_state()
        _mutate_file(target, tmp_path / "outside-public-DATA", original, fault)
        try:
            body, error = _attempt_read(files.descriptor, row)
            after_failure = _fd_state()
            alive = os.fstat(files.descriptor)
        finally:
            _restore_file(target, original)
        healthy = assets._read(files.descriptor, row)
        after_restored = _fd_state()
    assert body is None
    if fault == "symlink":
        assert isinstance(error, OSError)
        assert error.errno == errno.ELOOP
    else:
        assert type(error) is assets.PortalAssetsHeldError
    assert healthy == original
    assert alive.st_ino == before[files.descriptor][1]
    assert before == after_failure == after_restored


def test_original_directory_nofollow_refuses_a_real_symlinked_intermediate(
    tmp_path: Path,
) -> None:
    row = _spec(("fonts", "ArabicSans.woff2"))
    with _asset_files(tmp_path) as files:
        directory = files.root / "fonts"
        retained = tmp_path / "retained-original-fonts-DATA"
        original = files.path(row).read_bytes()
        before = _fd_state()
        directory.rename(retained)
        directory.symlink_to(retained, target_is_directory=True)
        try:
            body, error = _attempt_read(files.descriptor, row)
            after_failure = _fd_state()
        finally:
            directory.unlink()
            retained.rename(directory)
        healthy = assets._read(files.descriptor, row)
        after_restored = _fd_state()
    assert body is None
    assert isinstance(error, OSError)
    assert error.errno == errno.ENOTDIR
    assert healthy == original
    assert before == after_failure == after_restored


def test_original_reader_checks_fd_against_same_path_after_actual_read(tmp_path: Path) -> None:
    row = _spec(("app.js",))
    with _asset_files(tmp_path) as files:
        target = files.path(row)
        retained = files.root / "retained-original-DATA"
        original = target.read_bytes()
        original_read = os.read
        replaced = False
        previous = sys.getprofile()
        before = _fd_state()

        def observe(_frame: FrameType, event: str, argument: object) -> None:
            nonlocal replaced
            if event == "c_call" and argument is original_read and not replaced:
                target.rename(retained)
                target.write_bytes(original)
                replaced = True

        sys.setprofile(observe)
        try:
            body, error = _attempt_read(files.descriptor, row)
        finally:
            sys.setprofile(previous)
            if replaced:
                target.unlink()
                retained.rename(target)
        after_failure = _fd_state()
        healthy = assets._read(files.descriptor, row)
        after_restored = _fd_state()
    assert replaced
    assert body is None
    assert type(error) is assets.PortalAssetsHeldError
    assert healthy == original
    assert before == after_failure == after_restored


def test_original_entry_ownership_refuses_equal_copies_and_another_actual_owner() -> None:
    owner, other = assets.PortalAssets(), assets.PortalAssets()
    value, foreign = owner.select("/"), other.select("/")
    assert type(value) is assets.PortalAsset
    assert type(foreign) is assets.PortalAsset
    copied = assets.PortalAsset(
        path=value.path,
        body=value.body,
        media_type=value.media_type,
        sha256=value.sha256,
        size=value.size,
        kind=value.kind,
    )
    copied_error = _attempt_check(owner, copied)
    foreign_error = _attempt_check(owner, foreign)
    owner.check(value)
    assert copied == value
    assert copied is not value
    assert type(copied_error) is assets.PortalAssetsHeldError
    assert type(foreign_error) is assets.PortalAssetsHeldError


def test_reader_refuses_a_copied_spec_before_any_actual_open(tmp_path: Path) -> None:
    row = _spec(("app.js",))
    with _asset_files(tmp_path) as files:
        original_open = os.open
        called: list[str] = []
        previous = sys.getprofile()
        before = _fd_state()

        def observe(_frame: FrameType, event: str, argument: object) -> None:
            if event == "c_call" and argument is original_open:
                called.append("ACTUAL_OPEN")

        sys.setprofile(observe)
        try:
            body, error = _attempt_read(files.descriptor, row._replace())
        finally:
            sys.setprofile(previous)
        after_failure = _fd_state()
        healthy = assets._read(files.descriptor, row)
        after_restored = _fd_state()
    assert body is None
    assert type(error) is assets.PortalAssetsHeldError
    assert called == []
    assert healthy == _package_root().joinpath(*row.relative).read_bytes()
    assert before == after_failure == after_restored


def _foreign_read(_descriptor: int, _row: assets._Spec) -> bytes:
    return b"foreign source DATA must never be called"


@pytest.mark.parametrize("mutation", ["namespace", "same-function-code"])
def test_original_constructor_rejects_changed_helper_before_foreign_code_or_io(
    monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    owner = assets.PortalAssets()
    value = owner.select("/")
    assert type(value) is assets.PortalAsset
    original = assets._read
    original_open = os.open
    foreign_code = _foreign_read.__code__
    foreign: list[str] = []
    opened: list[str] = []
    errors: list[assets.PortalAssetsHeldError | None] = []
    previous = sys.getprofile()
    before = _fd_state()

    def observe(frame: FrameType, event: str, argument: object) -> None:
        if event == "call" and frame.f_code is foreign_code:
            foreign.append("FOREIGN_HELPER_CALLED")
        if event == "c_call" and argument is original_open:
            opened.append("ACTUAL_OPEN")

    sys.setprofile(observe)
    try:
        with monkeypatch.context() as changed:
            if mutation == "namespace":
                changed.setattr(assets, "_read", _foreign_read)
            else:
                changed.setattr(original, "__code__", foreign_code)
            try:
                assets.PortalAssets()
            except assets.PortalAssetsHeldError as error:
                errors.append(error)
            else:
                errors.append(None)
            errors.append(_attempt_check(owner, value))
    finally:
        sys.setprofile(previous)
    after_failure = _fd_state()
    healthy = assets.PortalAssets().select("/")
    owner.check(value)
    after_restored = _fd_state()
    assert all(type(error) is assets.PortalAssetsHeldError for error in errors)
    assert foreign == []
    assert opened == []
    assert type(healthy) is assets.PortalAsset
    assert healthy.body == value.body
    assert before == after_failure == after_restored


def _original_build_copy(path: Path) -> tuple[Path, Path]:
    original = Path(__file__).resolve().parents[3]
    scratch, wheels = path / "original-project", path / "wheels"
    scratch.mkdir()
    wheels.mkdir()
    shutil.copytree(original / "src", scratch / "src", symlinks=True)
    shutil.copy2(original / "pyproject.toml", scratch / "pyproject.toml")
    for filename in ("README.md", "LICENSE", "LICENSE.txt", "COPYING"):
        if (original / filename).is_file():
            shutil.copy2(original / filename, scratch / filename)
    assert (scratch / "pyproject.toml").read_bytes() == (original / "pyproject.toml").read_bytes()
    return scratch, wheels


def test_actual_original_project_wheel_contains_all_six_exact_public_asset_bytes(
    tmp_path: Path,
) -> None:
    assert importlib.metadata.version("setuptools") == "84.0.0"
    scratch, wheels = _original_build_copy(tmp_path)
    project = tomllib.loads((scratch / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["build-system"] == {
        "requires": ["setuptools==84.0.0"],
        "build-backend": "setuptools.build_meta",
    }
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "wheel",
            "--no-index",
            "--no-deps",
            "--no-build-isolation",
            "--wheel-dir",
            str(wheels),
            str(scratch),
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=_BUILD_TIMEOUT_S,
    )
    assert completed.returncode == 0
    built = tuple(wheels.glob("*.whl"))
    assert len(built) == 1
    with zipfile.ZipFile(built[0]) as wheel:
        expected = {"trader_dash/static/" + "/".join(relative) for relative in _RELATIVE}
        actual = {name for name in wheel.namelist() if name.startswith("trader_dash/static/")}
        assert actual == expected
        record_name = next(name for name in wheel.namelist() if name.endswith(".dist-info/RECORD"))
        records = {
            row[0]: row[1:]
            for row in csv.reader(io.StringIO(wheel.read(record_name).decode("utf-8")))
        }
        for relative in _RELATIVE:
            name = "trader_dash/static/" + "/".join(relative)
            original = _package_root().joinpath(*relative).read_bytes()
            assert wheel.read(name) == original
            digest = base64.urlsafe_b64encode(hashlib.sha256(original).digest()).rstrip(b"=")
            assert records[name] == ["sha256=" + digest.decode("ascii"), str(len(original))]
        installed = tmp_path / "wheel-extracted"
        for name in wheel.namelist():
            member = PurePosixPath(name)
            assert not member.is_absolute()
            assert ".." not in member.parts
            target = installed.joinpath(*member.parts)
            if name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(wheel.read(name))
    script = """import pathlib, sys
sys.path.insert(0, sys.argv[1])
from trader_dash.assets import PortalAssets, _SPECS
import trader_dash.assets as source
assert pathlib.Path(source.__file__).resolve().is_relative_to(pathlib.Path(sys.argv[1]).resolve())
owner = PortalAssets()
static = pathlib.Path(source.__file__).with_name('static')
for spec in _SPECS:
    entry = owner.select(spec.route)
    assert entry is not None
    owner.check(entry)
    expected = static.joinpath(*spec.relative).read_bytes()
    assert entry.body == expected
print(len(_SPECS))
"""
    imported = subprocess.run(
        [sys.executable, "-I", "-c", script, str(installed)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=_BUILD_TIMEOUT_S,
    )
    assert imported.stdout == b"6\n"
