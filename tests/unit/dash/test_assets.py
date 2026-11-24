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
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tomllib
import zipfile
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import CodeType
from typing import TYPE_CHECKING, cast
from urllib.parse import urljoin

import pytest

from trader_dash import assets
from trader_domain.portal_security import ResponseKind

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import FrameType

    from _typeshed import TraceFunction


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
_RUNNER_REAP_TIMEOUT_S = 5.0
_RUNNER_CONTROL_TIMEOUT_S = 5.0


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
    completed = _asset_command(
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
        logs=tmp_path / "wheel-build-run",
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
    imported = _asset_command(
        [sys.executable, "-I", "-c", script, str(installed)],
        cwd=tmp_path,
        logs=tmp_path / "wheel-import-run",
    )
    assert imported.stdout == b"6\n"


# These controls interpose only in the current thread at the exact original
# defining/native operation. Synthetic exceptions are DATA, never real OOM or
# deployed/native ownership qualification. Earlier 39 cases remain unchanged.


def _repair_cleanup_extras(
    before: dict[int, tuple[int, int, int]],
    owned: dict[int, tuple[int, int, int]],
) -> None:
    for descriptor, identity in owned.items():
        if descriptor not in before:
            try:
                current = os.fstat(descriptor)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
            else:
                if (current.st_dev, current.st_ino, current.st_mode) == identity:
                    os.close(descriptor)


def _repair_foreign(*_args: object, **_kwargs: object) -> None:
    return None


@pytest.mark.parametrize("via_owner", [False, True])
@pytest.mark.parametrize("interpose", ["read", "close"])
@pytest.mark.parametrize(
    "mutation",
    [
        "_CLOSE",
        "_FSTAT",
        "_identity",
        "_finish",
        "_close_owned_descriptors",
        "finish-code",
        "close-code",
        "field",
    ],
)
def test_actual_read_source_hold_uses_only_retained_original_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, via_owner: bool, interpose: str, mutation: str
) -> None:
    assets.PortalAssets()
    row = _spec(("app.js",))
    foreign: list[str] = []
    owned: dict[int, tuple[int, int, int]] = {}
    with _asset_files(tmp_path) as files:
        before = _fd_state()
        with monkeypatch.context() as patch:
            with _repair_source_observer(patch, mutation, owned, foreign, interpose) as changed:
                try:
                    if via_owner:
                        assets.PortalAssets()
                    else:
                        assets._read(files.descriptor, row)
                except assets.PortalAssetsHeldError as error:
                    outcome: assets.PortalAssetsHeldError | None = error
                else:
                    outcome = None
            after_failure = _fd_state()
            _repair_cleanup_extras(before, owned)
        healthy_value = assets.PortalAssets().select("/")
        restored = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert changed == ["CHANGED"]
    assert type(outcome) is assets.PortalAssetsHeldError
    assert foreign == []
    assert owned
    assert before == after_failure == after_restore
    assert type(healthy_value) is assets.PortalAsset
    assert restored == _package_root().joinpath(*row.relative).read_bytes()


@pytest.mark.parametrize("kind", ["handle", "asset"])
@pytest.mark.parametrize("raises", [False, True])
def test_internal_constructor_new_is_refused_before_any_foreign_hook_or_native_open(
    tmp_path: Path, kind: str, raises: bool
) -> None:
    # The child owns the native __new__ slot mutation; the parent stays pristine.
    script = """import errno, hashlib, inspect, json, os, pathlib, sys
import pytest
from trader_dash import assets

expected_path, expected_sha, kind, raw_raises = sys.argv[1:]
raises = {"False": False, "True": True}[raw_raises]
source = pathlib.Path(assets.__file__).resolve()
assert str(source) == expected_path
assert hashlib.sha256(source.read_bytes()).hexdigest() == expected_sha

def fd_state():
    result = {}
    for path in pathlib.Path("/proc/self/fd").iterdir():
        descriptor = int(path.name)
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
    return result

healthy = assets.PortalAssets().select("/")
owner = assets._Handle if kind == "handle" else assets.PortalAsset
original_new = inspect.getattr_static(owner, "__new__")
foreign, opened = [], []
original_open = os.open
previous = sys.getprofile()
before = fd_state()

def donor(cls, *_args, **_kwargs):
    foreign.append("FOREIGN_NEW")
    if raises:
        raise LookupError("synthetic constructor DATA")
    return object.__new__(cls)

def observe(_frame, event, argument):
    if event == "c_call" and argument is original_open:
        opened.append("OPEN")

with pytest.MonkeyPatch.context() as patch:
    patch.setattr(owner, "__new__", staticmethod(donor))
    sys.setprofile(observe)
    try:
        try:
            assets.PortalAssets()
        except assets.PortalAssetsHeldError as error:
            outcome = error
        else:
            outcome = None
    finally:
        sys.setprofile(previous)
after_failure = fd_state()
print(json.dumps({
    "format": "assets-constructor-mutation/v1", "kind": kind, "raises": raises,
    "source_path": str(source),
    "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "healthy": type(healthy) is assets.PortalAsset,
    "held": type(outcome) is assets.PortalAssetsHeldError,
    "foreign": foreign, "opened": opened, "same_fds": before == after_failure,
    "namespace_restored": inspect.getattr_static(owner, "__new__") is original_new,
    "profile_restored": sys.getprofile() is previous,
}, sort_keys=True))
"""
    assets.PortalAssets()
    before = _fd_state()
    source = Path(assets.__file__).resolve()
    source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    command = [sys.executable, "-I", "-c", script, str(source), source_sha, kind, str(raises)]
    done = _asset_command(command, cwd=tmp_path, logs=tmp_path / "constructor-mutation")
    observed = json.loads(done.stdout)
    after_failure = _fd_state()
    restored = assets.PortalAssets().select("/")
    after_restore = _fd_state()
    assert type(observed) is dict
    assert set(observed) == {
        "format",
        "kind",
        "raises",
        "source_path",
        "source_sha256",
        "healthy",
        "held",
        "foreign",
        "opened",
        "same_fds",
        "namespace_restored",
        "profile_restored",
    }
    assert observed["format"] == "assets-constructor-mutation/v1"
    assert observed["kind"] == kind
    assert observed["raises"] is raises
    assert observed["source_path"] == str(source)
    assert observed["source_sha256"] == source_sha
    assert observed["healthy"] is True
    assert observed["held"] is True
    assert observed["foreign"] == []
    assert observed["opened"] == []
    assert observed["same_fds"] is True
    assert observed["namespace_restored"] is True
    assert observed["profile_restored"] is True
    assert type(restored) is assets.PortalAsset
    assert before == after_failure == after_restore


@pytest.mark.parametrize("at", ["constructor", "receipt"])
def test_post_open_allocation_failure_retires_the_actual_acquired_descriptor(
    tmp_path: Path, at: str
) -> None:
    row = _spec(("app.js",))
    assets.PortalAssets()
    original_init_code = assets._Handle.__init__.__code__
    open_code = assets._open.__code__
    native_stat = os.fstat
    primary = MemoryError("synthetic receipt allocation DATA")
    owned: dict[int, tuple[int, int, int]] = {}
    reached = False
    previous = sys.getprofile()
    with _asset_files(tmp_path) as files:
        before = _fd_state()

        def observe(frame: FrameType, event: str, argument: object) -> None:
            nonlocal reached
            constructor = event == "call" and frame.f_code is original_init_code
            receipt = (
                event == "c_call"
                and frame.f_code is open_code
                and getattr(argument, "__name__", None) == "append"
                and getattr(argument, "__self__", None) is frame.f_locals.get("handles")
            )
            if not reached and (
                (at == "constructor" and constructor) or (at == "receipt" and receipt)
            ):
                descriptor = frame.f_locals["descriptor"]
                info = native_stat(descriptor)
                owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
                reached = True
                raise primary

        sys.setprofile(observe)
        try:
            try:
                assets._read(files.descriptor, row)
            except MemoryError as error:
                outcome: MemoryError | None = error
            else:
                outcome = None
        finally:
            sys.setprofile(previous)
            after_failure = _fd_state()
            _repair_cleanup_extras(before, owned)
        healthy = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert reached
    assert outcome is primary
    assert owned
    assert before == after_failure == after_restore
    assert healthy == _package_root().joinpath(*row.relative).read_bytes()


def test_open_allocation_primary_keeps_native_close_secondary_and_owned_debt(
    tmp_path: Path,
) -> None:
    row = _spec(("app.js",))
    primary = MemoryError("synthetic allocation DATA")
    secondary = OSError("synthetic original-close DATA")
    owned: dict[int, tuple[int, int, int]] = {}
    with _asset_files(tmp_path) as files:
        before = _fd_state()
        with _repair_allocation_and_close_fault(primary, secondary, owned) as effects:
            try:
                assets._read(files.descriptor, row)
            except MemoryError as error:
                outcome: MemoryError | None = error
            else:
                outcome = None
        after_failure = _fd_state()
        _repair_cleanup_extras(before, owned)
        healthy = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert effects == ["ALLOCATED", "CLOSE_ATTEMPTED"]
    assert outcome is primary
    assert outcome.__cause__ is secondary
    assert set(after_failure) - set(before) == set(owned)
    assert before == after_restore
    assert healthy == _package_root().joinpath(*row.relative).read_bytes()


@contextmanager
def _repair_source_observer(
    patch: pytest.MonkeyPatch,
    mutation: str,
    owned: dict[int, tuple[int, int, int]],
    foreign: list[str],
    interpose: str,
) -> Iterator[list[str]]:
    read_code = assets._read_bytes.__code__
    init_code = assets._Handle.__init__.__code__
    native_read, native_stat, native_close = os.read, os.fstat, os.close
    retire_code = next(
        item
        for item in assets._close_owned_descriptors.__code__.co_consts
        if isinstance(item, CodeType) and item.co_name == "retire"
    )
    foreign_code = _repair_foreign.__code__
    changed: list[str] = []
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, argument: object) -> None:
        if event == "call" and frame.f_code is foreign_code:
            foreign.append("FOREIGN")
        if event == "call" and frame.f_code is init_code:
            descriptor = frame.f_locals["descriptor"]
            info = native_stat(descriptor)
            owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
        read = interpose == "read" and frame.f_code is read_code and argument is native_read
        close = interpose == "close" and frame.f_code is retire_code and argument is native_close
        if event == "c_call" and (read or close) and not changed:
            changed.append("CHANGED")
            if mutation == "field":
                patch.setattr(assets._Handle, "descriptor", property(_repair_foreign))
            elif mutation in {"finish-code", "close-code"}:
                target = (
                    assets._finish if mutation == "finish-code" else assets._close_owned_descriptors
                )
                patch.setattr(target, "__code__", foreign_code)
            else:
                patch.setattr(assets, mutation, _repair_foreign)

    sys.setprofile(observe)
    try:
        yield changed
    finally:
        sys.setprofile(previous)


@contextmanager
def _repair_allocation_and_close_fault(
    primary: MemoryError,
    secondary: OSError,
    owned: dict[int, tuple[int, int, int]],
    *,
    read_first: bool = False,
) -> Iterator[list[str]]:
    init_code, open_code = assets._Handle.__init__.__code__, assets._open.__code__
    read_code = assets._read_bytes.__code__
    retire_code = next(
        item
        for item in assets._close_owned_descriptors.__code__.co_consts
        if isinstance(item, CodeType) and item.co_name == "retire"
    )
    close_code, primary_code = (retire_code, read_code) if read_first else (open_code, open_code)
    native_close, native_stat, native_read = os.close, os.fstat, os.read
    effects: list[str] = []
    previous, previous_trace = sys.getprofile(), sys.gettrace()

    def close_observer(frame: FrameType, event: str, argument: object) -> None:
        if event == "c_call" and frame.f_code is close_code and argument is native_close:
            effects.append("CLOSE_ATTEMPTED")
            raise secondary

    def allocation_observer(frame: FrameType, event: str, argument: object) -> None:
        if event == "call" and frame.f_code is init_code:
            descriptor = frame.f_locals["descriptor"]
            info = native_stat(descriptor)
            owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
            if not read_first and not effects:
                effects.append("ALLOCATED")
                raise primary
        if (
            read_first
            and event == "c_call"
            and frame.f_code is read_code
            and argument is native_read
        ):
            effects.append("READ_REACHED")
            raise primary

    def trace(frame: FrameType, event: str, argument: object) -> TraceFunction | None:
        if (
            event == "exception"
            and frame.f_code is primary_code
            and "CLOSE_ATTEMPTED" not in effects
        ):
            error = argument[1] if isinstance(argument, tuple) else None
            if error is primary:
                sys.setprofile(close_observer)
        return trace

    sys.settrace(trace)
    sys.setprofile(allocation_observer)
    try:
        yield effects
    finally:
        sys.setprofile(previous)
        sys.settrace(previous_trace)


def test_actual_read_primary_and_close_secondary_retire_all_other_parent_descriptors() -> None:
    primary = MemoryError("synthetic actual-read DATA")
    secondary = OSError("synthetic original retirement DATA")
    owned: dict[int, tuple[int, int, int]] = {}
    before = _fd_state()
    with _repair_allocation_and_close_fault(primary, secondary, owned, read_first=True) as effects:
        try:
            assets.PortalAssets()
        except MemoryError as error:
            outcome: MemoryError | None = error
        else:
            outcome = None
    after_failure = _fd_state()
    outstanding = set(after_failure) - set(before)
    _repair_cleanup_extras(before, owned)
    healthy = assets.PortalAssets().select("/")
    after_restore = _fd_state()
    assert effects == ["READ_REACHED", "CLOSE_ATTEMPTED"]
    assert outcome is primary
    assert outcome.__cause__ is secondary
    assert len(owned) > 1
    assert len(outstanding) == 1
    assert outstanding <= set(owned)
    assert before == after_restore
    assert type(healthy) is assets.PortalAsset


@pytest.mark.parametrize("via_owner", [False, True])
@pytest.mark.parametrize("native_event", ["c_call", "c_return"])
def test_first_actual_root_stat_never_adopts_a_changed_cleanup_alias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, via_owner: bool, native_event: str
) -> None:
    assets.PortalAssets()
    row = _spec(("app.js",))
    owned: dict[int, tuple[int, int, int]] = {}
    foreign: list[str] = []
    with _asset_files(tmp_path) as files:
        before = _fd_state()
        with monkeypatch.context() as patch:
            with _boundary_observer(patch, "root-stat", native_event, owned, foreign) as reached:
                try:
                    if via_owner:
                        assets.PortalAssets()
                    else:
                        assets._read(files.descriptor, row)
                except assets.PortalAssetsHeldError as error:
                    outcome: assets.PortalAssetsHeldError | None = error
                else:
                    outcome = None
            after_failure = _fd_state()
            _repair_cleanup_extras(before, owned)
        healthy = assets.PortalAssets().select("/")
        restored = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert reached == ["SOURCE_CHANGED"]
    assert type(outcome) is assets.PortalAssetsHeldError
    assert foreign == []
    if via_owner:
        assert len(owned) > 1
    else:
        assert owned == {}
    assert before == after_failure == after_restore
    assert type(healthy) is assets.PortalAsset
    assert restored == _package_root().joinpath(*row.relative).read_bytes()


def test_open_entry_checks_originals_before_capture_and_any_native_acquire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _spec(("app.js",))
    owned: dict[int, tuple[int, int, int]] = {}
    foreign: list[str] = []
    native_open, native_stat = os.open, os.fstat
    opened: list[str] = []
    previous = sys.getprofile()

    def donor(descriptor: int) -> None:
        foreign.append("FOREIGN")
        info = native_stat(descriptor)
        owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)

    def observe(_frame: FrameType, event: str, argument: object) -> None:
        if event == "c_call" and argument is native_open:
            opened.append("OPEN")

    with _asset_files(tmp_path) as files:
        baseline = assets._read(files.descriptor, row)
        before = _fd_state()
        with monkeypatch.context() as patch:
            patch.setattr(assets, "_CLOSE", donor)
            sys.setprofile(observe)
            try:
                try:
                    assets._open(row.relative[-1], assets._FILE, [], files.descriptor)
                except assets.PortalAssetsHeldError as error:
                    outcome: assets.PortalAssetsHeldError | None = error
                else:
                    outcome = None
            finally:
                sys.setprofile(previous)
            after_failure = _fd_state()
            _repair_cleanup_extras(before, owned)
        restored = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert type(outcome) is assets.PortalAssetsHeldError
    assert foreign == []
    assert opened == []
    assert before == after_failure == after_restore
    assert baseline == restored
    assert restored == _package_root().joinpath(*row.relative).read_bytes()


def test_later_anchor_open_entry_refuses_drift_and_retires_all_original_anchors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assets.PortalAssets()
    owned: dict[int, tuple[int, int, int]] = {}
    foreign: list[str] = []
    before = _fd_state()
    with monkeypatch.context() as patch:
        with _boundary_observer(patch, "later-open", "call", owned, foreign) as reached:
            try:
                assets.PortalAssets()
            except assets.PortalAssetsHeldError as error:
                outcome: assets.PortalAssetsHeldError | None = error
            else:
                outcome = None
        after_failure = _fd_state()
        _repair_cleanup_extras(before, owned)
    healthy = assets.PortalAssets().select("/")
    after_restore = _fd_state()
    assert reached == ["SOURCE_CHANGED"]
    assert type(outcome) is assets.PortalAssetsHeldError
    assert foreign == []
    assert len(owned) == 2
    assert before == after_failure == after_restore
    assert type(healthy) is assets.PortalAsset


@contextmanager
def _boundary_observer(
    patch: pytest.MonkeyPatch,
    boundary: str,
    native_event: str,
    owned: dict[int, tuple[int, int, int]],
    foreign: list[str],
) -> Iterator[list[str]]:
    read_code, open_code = assets._read.__code__, assets._open.__code__
    init_code = assets._Handle.__init__.__code__
    native_stat = os.fstat
    reached: list[str] = []
    opening = 0
    previous = sys.getprofile()

    def donor(descriptor: int) -> None:
        foreign.append("FOREIGN")
        info = native_stat(descriptor)
        owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)

    def observe(frame: FrameType, event: str, argument: object) -> None:
        nonlocal opening
        if event == "call" and frame.f_code is init_code:
            descriptor = frame.f_locals["descriptor"]
            info = native_stat(descriptor)
            owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
        if event == "call" and frame.f_code is open_code:
            opening += 1
        root_stat = (
            boundary == "root-stat"
            and frame.f_code is read_code
            and argument is native_stat
            and event == native_event
        )
        later_open = (
            boundary == "later-open"
            and frame.f_code is open_code
            and event == "call"
            and opening == 3
        )
        if (root_stat or later_open) and not reached:
            reached.append("SOURCE_CHANGED")
            patch.setattr(assets, "_CLOSE", donor)

    sys.setprofile(observe)
    try:
        yield reached
    finally:
        sys.setprofile(previous)


def _asset_command(
    command: list[str],
    *,
    cwd: Path,
    logs: Path,
    timeout_s: float = _BUILD_TIMEOUT_S,
) -> subprocess.CompletedProcess[bytes]:
    """Own one Linux session; kill before reaping, never wait for captured pipes."""
    stdout_path, stderr_path = logs.with_suffix(".stdout.bin"), logs.with_suffix(".stderr.bin")
    stack = ExitStack()
    cleanup_errors: list[BaseException] = []
    primary: BaseException | None = None
    output, diagnostic = b"", b""
    code: int | None = None

    def clean(action: Callable[[], object]) -> None:
        try:
            action()
        except BaseException as error:  # noqa: BLE001 -- Attempt every independent native/file cleanup and retain the first failure.
            cleanup_errors.append(error)

    def terminal(child: subprocess.Popen[bytes], pidfd: int) -> int:
        if not select.select([pidfd], [], [], timeout_s)[0]:
            raise subprocess.TimeoutExpired(command, timeout_s)
        status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        assert status is not None
        observed = status.si_status if status.si_code == os.CLD_EXITED else -status.si_status
        if observed:
            raise subprocess.CalledProcessError(observed, command)
        return observed

    try:
        stdout = stdout_path.open("wb")
        stack.callback(clean, stdout.close)
        stderr = stderr_path.open("wb")
        stack.callback(clean, stderr.close)
        child = subprocess.Popen(
            command, cwd=cwd, stdout=stdout, stderr=stderr, start_new_session=True
        )
        stack.callback(clean, lambda: child.wait(timeout=_RUNNER_REAP_TIMEOUT_S))
        stack.callback(clean, lambda: os.killpg(child.pid, signal.SIGKILL))
        pidfd = os.pidfd_open(child.pid, 0)
        stack.callback(clean, lambda: os.close(pidfd))
        code = terminal(child, pidfd)
    except BaseException as error:  # noqa: BLE001 -- Preserve the exact subject error through all independent original cleanup.
        primary = error
    finally:
        stack.close()
    try:
        output, diagnostic = stdout_path.read_bytes(), stderr_path.read_bytes()
    except BaseException as error:  # noqa: BLE001 -- Output capture is secondary to an already observed process failure.
        cleanup_errors.append(error)
    if isinstance(primary, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
        primary.output, primary.stderr = output, diagnostic
    if primary is not None:
        if cleanup_errors:
            raise primary from cleanup_errors[0]
        raise primary
    if cleanup_errors:
        raise cleanup_errors[0]
    assert code is not None
    return subprocess.CompletedProcess(command, code, output, diagnostic)


@pytest.mark.parametrize("mode", ["exit", "failed", "timeout"])
def test_file_backed_runner_reaps_its_session_leader_and_stops_inherited_output_holder(
    tmp_path: Path, mode: str
) -> None:
    script = """import json, os, pathlib, signal, subprocess, sys
child = subprocess.Popen([sys.executable, "-I", "-c", "import signal; signal.pause()"])
stat = pathlib.Path("/proc", str(child.pid), "stat").read_text(encoding="ascii")
birth = int(stat.rsplit(")", 1)[1].split()[19])
print(json.dumps({"pid":os.getpid(), "pgid":os.getpgid(0), "sid":os.getsid(0),
                  "child":child.pid, "birth":birth}), flush=True)
if sys.argv[1] == "timeout":
    signal.pause()
sys.exit(7 if sys.argv[1] == "failed" else 0)
"""
    command = [sys.executable, "-I", "-c", script, mode]
    done: subprocess.CompletedProcess[bytes] | None = None
    try:
        done = _asset_command(
            command,
            cwd=tmp_path,
            logs=tmp_path / "runner-control",
            timeout_s=_RUNNER_CONTROL_TIMEOUT_S,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        outcome: subprocess.CalledProcessError | subprocess.TimeoutExpired | None = error
        raw = error.stdout
    else:
        outcome, raw = None, done.stdout
    assert type(raw) is bytes
    observed = json.loads(raw)
    terminal = True
    try:
        descriptor = os.pidfd_open(observed["child"], 0)
    except ProcessLookupError:
        pass
    else:
        try:
            try:
                stat = Path("/proc", str(observed["child"]), "stat").read_text(encoding="utf-8")
            except (FileNotFoundError, ProcessLookupError):
                # ENOENT: /proc/<child> was already removed at open. ESRCH: the open found the
                # entry but the original task was reaped before read(). Both mean it is gone.
                pass
            else:
                assert stat.isascii()
                current_birth = int(stat.rsplit(")", 1)[1].split()[19])
                if current_birth == observed["birth"]:
                    terminal = bool(select.select([descriptor], [], [], _RUNNER_REAP_TIMEOUT_S)[0])
                    if not terminal:
                        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                        assert select.select([descriptor], [], [], _RUNNER_REAP_TIMEOUT_S)[0]
        finally:
            os.close(descriptor)
    assert observed["pid"] == observed["pgid"] == observed["sid"]
    assert terminal
    with pytest.raises(ChildProcessError):
        os.waitpid(observed["pid"], os.WNOHANG)
    if mode == "exit":
        assert outcome is None
        assert done is not None
        assert done.returncode == 0
    elif mode == "failed":
        assert type(outcome) is subprocess.CalledProcessError
        assert outcome.returncode == 7
    else:
        assert type(outcome) is subprocess.TimeoutExpired
        assert outcome.timeout == _RUNNER_CONTROL_TIMEOUT_S


def test_file_backed_runner_keeps_actual_command_failure_through_independent_cleanup_error(
    tmp_path: Path,
) -> None:
    command = [
        sys.executable,
        "-I",
        "-c",
        (
            "import sys; print('stdout', flush=True); "
            "print('stderr', file=sys.stderr, flush=True); sys.exit(7)"
        ),
    ]
    native_close = os.close
    close_code = next(
        item
        for item in _asset_command.__code__.co_consts
        if isinstance(item, CodeType)
        and item.co_name == "<lambda>"
        and item.co_freevars == ("pidfd",)
    )
    secondary = OSError("synthetic owned pidfd-close DATA")
    owned: dict[int, tuple[int, int, int]] = {}
    before = _fd_state()
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, argument: object) -> None:
        if (
            event == "c_call"
            and argument is native_close
            and frame.f_code is close_code
            and "pidfd" in frame.f_locals
        ):
            descriptor = frame.f_locals["pidfd"]
            info = os.fstat(descriptor)
            owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
            raise secondary

    sys.setprofile(observe)
    try:
        try:
            _asset_command(command, cwd=tmp_path, logs=tmp_path / "failed-command")
        except subprocess.CalledProcessError as error:
            outcome: subprocess.CalledProcessError | None = error
        else:
            outcome = None
    finally:
        sys.setprofile(previous)
        after_failure = _fd_state()
        _repair_cleanup_extras(before, owned)
    after_restore = _fd_state()
    assert type(outcome) is subprocess.CalledProcessError
    assert outcome.returncode == 7
    assert outcome.cmd is command
    assert outcome.__cause__ is secondary
    assert outcome.stdout == b"stdout\n"
    assert outcome.stderr == b"stderr\n"
    assert len(owned) == 1
    assert set(after_failure) - set(before) == set(owned)
    assert before == after_restore


def test_assets_pins_its_subject_constants() -> None:
    assert ResponseKind.HASHED_STATIC.value == "HASHED_STATIC"
    assert ResponseKind.SHELL.value == "SHELL"
