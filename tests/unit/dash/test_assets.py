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
    assert before == after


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


# These controls inject failures in actual descriptor acquisition/read/retirement.
# Synthetic exceptions are DATA, never real OOM or deployed/native qualification.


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
