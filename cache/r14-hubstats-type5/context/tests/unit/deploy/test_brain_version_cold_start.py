# Existing deploy tests exercise standalone IMAGE modules.
# ruff: noqa: INP001
"""Actual FD/process controls and explicit unit DATA ports, never Root/P0 approval.

The ordinary-UID file/profile adapters below use actual stat/read/fork/pidfd;
they do not claim native Root0 custody, signed export, real provider execution,
paid work, credential state or the cross-container production mount.
"""

from __future__ import annotations

import ctypes
import fcntl
import hashlib
import json
import os
import select
import selectors
import signal
import socket
import stat
import sys
from contextlib import contextmanager, suppress
from inspect import unwrap
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_runtime_policy as timing
from deploy.router import brain_startup_coordinator as coor
from deploy.router import supervisor as sup
from tests.unit.deploy.test_brain_helper_barrier import (
    _acknowledge,
    _fixture_child,
    _fixture_line,
    barrier_owner,
)
from tests.unit.deploy.test_brain_startup_coordinator import _projection as _public_projection
from tests.unit.deploy.test_brain_startup_coordinator import _receipt, _release, _row

from trader.sys.service import brain_installation as installation
from trader_domain.brain_catalog import ProviderId
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.unit.deploy.test_supervisor import Clock

_BOOT = "01234567-89ab-cdef-0123-456789abcdef"
_NS = "time:[12345]"
_MARKER = b"brain-installed-v1 "
_P = "codex_cli"
_WAIT_SECONDS = 5
_CONTROL_LINE_CAP = 64
_PR_SET_CHILD_SUBREAPER = 36
_PR_GET_CHILD_SUBREAPER = 37
_PUBLICATION_WRITER = coor._publish


class RowFailureError(RuntimeError):
    def __init__(self, code: str, wait_status: object, cleanup: str = "COMPLETE") -> None:
        super().__init__("synthetic closed operational receipt DATA")
        self.code, self.wait_status, self.cleanup = code, wait_status, cleanup


@pytest.fixture
def coordinated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[list[str], Path, SimpleNamespace]:
    """Synthetic authority ports with real owned files; no native Root proof."""
    events: list[str] = []
    release = _release()
    observed = tmp_path / "observations"
    observed.mkdir()
    public = tmp_path / "providers.json"
    profiles = tuple(
        SimpleNamespace(
            provider=provider,
            uid=coor._UIDS[provider],
            pin="d" * 64,
            version=_row(provider, 100)["cli_version"],
            model_pattern="no-default-model",
        )
        for provider in ("claude_cli", _P)
    )
    policy = SimpleNamespace(
        profiles=profiles,
        installed_providers=lambda: tuple(profile.provider for profile in profiles),
    )
    state = SimpleNamespace(now=100, failed=None, changed=False, policy=policy)

    def verified() -> SimpleNamespace:
        events.append("verified")
        return SimpleNamespace(**{**vars(release), "sequence": 8}) if state.changed else release

    def observe(_trusted: object, provider: str) -> Path:
        events.append("observe:" + provider)
        if state.failed in {provider, "all"}:
            raise RowFailureError("CLI_EXIT_NONZERO", 7 << 8)
        path = observed / (provider + ".json")
        path.write_bytes(coor._canonical(_row(provider, state.now)))
        return coor.OBSERVATIONS / path.name

    def read(path: Path, _limit: int = 4096, _mode: int = 0o444) -> bytes:
        if path.name == "root.trust.json":
            return _receipt()
        return (public if path == coor.PUBLIC_PATH else observed / path.name).read_bytes()

    def publish(value: dict[str, object]) -> Path:
        events.append("publish")
        temporary = public.with_suffix(".next")
        temporary.write_bytes(coor._canonical(value) + b"\n")
        temporary.chmod(0o444)
        temporary.replace(public)
        return coor.PUBLIC_PATH

    image = SimpleNamespace(
        VersionOperationalError=RowFailureError,
        observe_brain_version=observe,
        verified_brain_release=verified,
        BRAIN_POLICY=Path("/unit/fixed-policy.py"),
        _image_module=lambda *_args: SimpleNamespace(
            RootPolicy=SimpleNamespace(from_paths=lambda _path: policy)
        ),
        _RUNTIME_POLICY=SimpleNamespace(load=timing.defaults),
    )
    mount = tmp_path / "mountinfo"
    mount.write_text("1 2 0:3 / /run/trader-brain-installed rw - tmpfs none rw\n", encoding="utf-8")
    monkeypatch.setattr(coor, "MOUNTINFO", mount)
    monkeypatch.setattr(coor, "_root", lambda: None)
    monkeypatch.setattr(coor, "_image", lambda: image)
    monkeypatch.setattr(coor, "_read", read)
    monkeypatch.setattr(coor, "_publish", publish)
    monkeypatch.setattr(coor, "_mono", lambda: state.now)
    monkeypatch.setattr(coor, "_boot_id", lambda: _BOOT)
    monkeypatch.setattr(coor, "_time_namespace", lambda: _NS)
    _publication_data_profile(public, monkeypatch)
    return events, public, state


def test_actual_installed_profiles_need_no_model_settings(
    coordinated: tuple[list[str], Path, SimpleNamespace],
) -> None:
    events, public, _state = coordinated
    assert coor.coordinate_installed(_release(), generation_mono_ns=0) == coor.PUBLIC_PATH
    value = json.loads(public.read_bytes())
    assert [row["provider_id"] for row in value["observations"]] == ["claude_cli", _P]
    assert events == ["verified", "observe:claude_cli", "observe:" + _P, "verified", "publish"]
    assert not {"model", "role", "account_id", "signed_in", "ready"} & set(value)


def test_one_cli_operational_failure_leaves_other_observed_provider_usable(
    coordinated: tuple[list[str], Path, SimpleNamespace],
) -> None:
    _events, public, state = coordinated
    state.failed = _P
    coor.coordinate_installed(_release(), generation_mono_ns=0)
    assert [row["provider_id"] for row in json.loads(public.read_bytes())["observations"]] == [
        "claude_cli"
    ]
    data, rows = coor.read_installed_projection(
        _release(),
        generation_mono_ns=0,
        started_mono_ns=100,
        expected_sha256=hashlib.sha256(public.read_bytes()).hexdigest(),
    )
    assert data == public.read_bytes()
    assert rows == (("claude_cli", 100),)


@pytest.mark.parametrize(
    ("code", "status", "cleanup"),
    [
        ("PROFILE_HELD", None, "COMPLETE"),
        ("CLI_EXIT_NONZERO", True, "COMPLETE"),
        ("CLI_EXIT_NONZERO", 7 << 8, "FAILED"),
        ("CLI_EXIT_NONZERO", -256, "COMPLETE"),
    ],
)
def test_unknown_mediator_failure_never_becomes_provider_local_success(
    code: str,
    status: object,
    cleanup: str,
) -> None:
    with pytest.raises(coor.InstallationHeldError, match="COMPLETION_UNKNOWN"):
        coor._operational_row_failure(RowFailureError(code, status, cleanup))


def test_same_generation_renewal_retains_only_genuine_rows_without_rewriting_time(
    coordinated: tuple[list[str], Path, SimpleNamespace],
) -> None:
    events, public, state = coordinated
    coor.coordinate_installed(_release(), generation_mono_ns=0)
    retained = public.read_bytes()
    state.now = 1000
    events.clear()
    coor.coordinate_installed(_release(), generation_mono_ns=0, retained=retained)
    assert events == ["verified", "verified", "publish"]
    assert [row["measured_mono_ns"] for row in json.loads(public.read_bytes())["observations"]] == [
        100,
        100,
    ]
    assert json.loads(public.read_bytes())["published_mono_ns"] == 1000
    with pytest.raises(coor.InstallationHeldError, match="OBSERVATION_REFUSED"):
        coor.coordinate_installed(_release(), generation_mono_ns=101, retained=retained)


@pytest.mark.parametrize(
    "code",
    ["CLI_VERSION_MISMATCH", "CLI_VERSION_UNOBSERVED", "CLI_EXIT_NONZERO"],
)
def test_completed_failed_due_renewal_removes_only_its_retained_provider(
    coordinated: tuple[list[str], Path, SimpleNamespace],
    monkeypatch: pytest.MonkeyPatch,
    code: str,
) -> None:
    """Real retained bytes and raw exit facts; typed operational carrier is unit DATA."""
    events, public, state = coordinated
    coor.coordinate_installed(_release(), generation_mono_ns=0)
    retained = public.read_bytes()
    retained_digest = hashlib.sha256(retained).hexdigest()
    prior = json.loads(retained)
    other = next(row for row in prior["observations"] if row["provider_id"] == "claude_cli")
    assert [row["provider_id"] for row in prior["observations"]] == ["claude_cli", _P]
    assert other["measured_mono_ns"] == 100
    # Actual trusted 300000ms age / 135000ms lead: both prior rows are still fresh.
    state.now = 165 * sup.NS + 100
    assert (
        state.now - other["measured_mono_ns"] < timing.defaults().observation_max_age_ms * 1_000_000
    )
    status = _completed_status(7 if code == "CLI_EXIT_NONZERO" else 0)
    events.clear()

    def failed_observation(_trusted: object, provider: str) -> Path:
        assert provider == _P
        events.append("observe:" + provider)
        raise RowFailureError(code, status)

    monkeypatch.setattr(coor._image(), "observe_brain_version", failed_observation)
    assert (
        coor.coordinate_installed(_release(), generation_mono_ns=0, retained=retained, due=(_P,))
        == coor.PUBLIC_PATH
    )
    assert events == ["verified", "observe:" + _P, "verified", "publish"]
    data, rows = coor.read_installed_projection(
        _release(),
        generation_mono_ns=0,
        started_mono_ns=state.now,
        retained=retained,
        expected_sha256=hashlib.sha256(public.read_bytes()).hexdigest(),
    )
    observations = json.loads(data)["observations"]
    assert next(row for row in observations if row["provider_id"] == "claude_cli") == other
    assert hashlib.sha256(retained).hexdigest() == retained_digest
    assert rows == (("claude_cli", 100),)
    assert [row["provider_id"] for row in observations] == ["claude_cli"]


def _completed_status(exit_code: int) -> int:
    """Obtain real native wait facts without any active Supervisor/reaper fixture."""
    pid = os.fork()
    if pid == 0:
        os._exit(exit_code)
    descriptor: int | None = None
    reaped = False
    try:
        descriptor = os.pidfd_open(pid)
        assert select.select([descriptor], [], [], _WAIT_SECONDS)[0]
        observed, status = os.waitpid(pid, 0)
        reaped = True
        assert observed == pid
        assert type(status) is int
        assert os.WIFEXITED(status)
        assert os.WEXITSTATUS(status) == exit_code
        return status
    finally:
        if not reaped:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        if descriptor is not None:
            os.close(descriptor)


def _publication_data_profile(public: Path, patch: pytest.MonkeyPatch) -> None:
    """Actual tester-owned file/dir guards; NOT native Root or a real shared mount."""
    public.parent.chmod(0o755)
    custody = public.parent.lstat()
    expected = coor._dir_identity(custody)

    @contextmanager
    def parent(path: Path = public) -> Iterator[int]:
        assert path == public
        descriptor = os.open(
            public.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            assert coor._dir_identity(os.fstat(descriptor)) == expected
            assert coor._dir_identity(public.parent.lstat()) == expected
            yield descriptor
            assert coor._dir_identity(os.fstat(descriptor)) == expected
            assert coor._dir_identity(public.parent.lstat()) == expected
        finally:
            os.close(descriptor)

    def file(info: os.stat_result, limit: int = coor.MAX_BYTES, mode: int = 0o444) -> None:
        assert stat.S_ISREG(info.st_mode)
        assert (info.st_uid, info.st_gid) == (custody.st_uid, custody.st_gid)
        assert stat.S_IMODE(info.st_mode) == mode
        assert info.st_nlink == 1
        assert 0 < info.st_size <= limit

    def directory(info: os.stat_result) -> None:
        assert stat.S_ISDIR(info.st_mode)
        assert (info.st_uid, info.st_gid) == (custody.st_uid, custody.st_gid)
        assert not info.st_mode & 0o022

    class PublicationOS:
        """Scoped privileged-write DATA port; all other native calls stay live."""

        @staticmethod
        def fchown(descriptor: int, uid: int, gid: int) -> None:
            assert (uid, gid) == (0, 0)  # Exact production Root-write intent.
            before = os.fstat(descriptor)
            actual_owner = custody.st_uid, custody.st_gid
            assert (before.st_uid, before.st_gid) == actual_owner
            os.fchown(descriptor, *actual_owner)
            after = os.fstat(descriptor)
            assert (after.st_uid, after.st_gid) == actual_owner
            assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)

        def __getattr__(self, name: str) -> object:
            return cast("object", getattr(os, name))

    for module in (coor, installation):
        patch.setattr(module, "PUBLIC_PATH", public)
        patch.setattr(module, "_parent", parent)
        patch.setattr(module, "_file", file)
    patch.setattr(coor, "_directory", directory)
    patch.setattr(coor, "os", PublicationOS())
    for module, mode in ((coor, "rw"), (installation, "ro")):
        mount = public.parent / (mode + "-mountinfo-DATA")
        mount.write_text(f"1 2 0:3 / {public.parent} {mode} - tmpfs none rw\n", encoding="utf-8")
        patch.setattr(module, "MOUNTINFO", mount)
    patch.setattr(installation, "_boot_id", lambda: _BOOT)
    patch.setattr(installation, "_time_namespace", lambda: _NS)


def test_confirmed_failed_sole_provider_renewal_withdraws_public_core_admission(
    coordinated: tuple[list[str], Path, SimpleNamespace],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real public reader/copy over explicit tester custody, mount and clock DATA."""
    events, public, state = coordinated
    _publication_data_profile(public, monkeypatch)
    state.policy.profiles = tuple(row for row in state.policy.profiles if row.provider == _P)
    monkeypatch.setattr(state.policy, "installed_providers", lambda: (_P,))
    coor.coordinate_installed(_release(), generation_mono_ns=0)
    retained = public.read_bytes()
    clock = ManualClock(0, 100)
    initial = installation.installed_snapshot(clock, max_age_ms=300000)
    assert initial.data == retained
    assert list(initial.specs) == [ProviderId.CODEX_CLI]
    assert initial.specs[ProviderId.CODEX_CLI].tree_sha256 == "d" * 64
    clock.advance_ns(165 * sup.NS)
    state.now = clock.monotonic_ns()
    assert state.now - 100 < 300000 * 1_000_000
    status = _completed_status(7)
    events.clear()

    def failed_observation(_trusted: object, provider: str) -> Path:
        assert provider == _P
        events.append("observe:" + provider)
        raise RowFailureError("CLI_EXIT_NONZERO", status)

    monkeypatch.setattr(coor._image(), "observe_brain_version", failed_observation)
    # Always inspect Core afterward, including the future pop-only/EMPTY path.
    with suppress(coor.NoQualifiedProviderError):
        coor.coordinate_installed(_release(), generation_mono_ns=0, retained=retained, due=(_P,))
    assert events.count("observe:" + _P) == 1
    with pytest.raises(
        installation.InstallationUnavailableError, match=r"^BRAIN_INSTALLATION_UNAVAILABLE$"
    ):
        installation.installed_snapshot(clock, max_age_ms=300000)
    assert not public.exists()


@pytest.fixture
def publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Actual publisher/withdrawal IO with tester custody, NOT Root guard proof."""
    public = tmp_path / "providers.json"
    _publication_data_profile(public, monkeypatch)
    monkeypatch.setattr(coor, "_root", lambda: None)
    custody = public.parent.lstat()

    def file(info: os.stat_result, limit: int = coor.MAX_BYTES, mode: int = 0o444) -> None:
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (custody.st_uid, custody.st_gid)
            or stat.S_IMODE(info.st_mode) != mode
            or info.st_nlink != 1
            or not 0 < info.st_size <= limit
        ):
            raise coor.InstallationHeldError("UNIT_DATA_CUSTODY_REFUSED")

    monkeypatch.setattr(coor, "_file", file)
    return public


def test_withdrawal_preserves_newer_target_replaced_after_expected_read(
    publication: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    coor._publish(_public_projection())
    retained = publication.read_bytes()
    native_expected = coor._withdraw_expected
    successor = json.loads(retained)
    successor["published_mono_ns"] += 1
    newer = coor._canonical(successor) + b"\n"
    observed: list[tuple[int, ...]] = []

    def replace_after_read(
        directory: int, descriptor: int, prior: os.stat_result, expected: bytes
    ) -> os.stat_result:
        before = native_expected(directory, descriptor, prior, expected)
        replacement = publication.with_suffix(".newer")
        replacement.write_bytes(newer)
        replacement.chmod(0o444)
        replacement.replace(publication)
        observed.append(coor._file_identity(publication.lstat()))
        return before

    monkeypatch.setattr(coor, "_withdraw_expected", replace_after_read)
    with pytest.raises(coor.InstallationHeldError, match="INSTALLATION_TARGET_CHANGED"):
        coor._withdraw_installed_projection(retained)
    assert len(observed) == 1
    assert coor._file_identity(publication.lstat()) == observed[0]
    assert publication.read_bytes() == newer


@pytest.mark.parametrize(
    "kind", ["mode", "symlink", "hardlink", "different", "unretained", "corrupt"]
)
def test_withdrawal_and_absence_verifier_preserve_unexpected_public_entry(
    publication: Path, kind: str
) -> None:
    coor._publish(_public_projection())
    retained = publication.read_bytes()
    sentinel = publication.with_suffix(".sentinel")
    sentinel.write_bytes(b"unrelated unit DATA bytes\n")
    if kind == "mode":
        publication.chmod(0o600)
    elif kind == "symlink":
        publication.unlink()
        publication.symlink_to(sentinel)
    elif kind == "hardlink":
        os.link(publication, publication.with_suffix(".alias"))
    elif kind in {"different", "corrupt"}:
        replacement = publication.with_suffix(".replacement")
        value = json.loads(retained)
        value["published_mono_ns"] += 1
        replacement.write_bytes(
            coor._canonical(value) + b"\n" if kind == "different" else b"corrupt unit DATA\n"
        )
        replacement.chmod(0o444)
        replacement.replace(publication)
    before, data = coor._file_identity(publication.lstat()), publication.read_bytes()
    with pytest.raises(coor.InstallationHeldError, match="INSTALLATION_TARGET_PRESENT"):
        coor.verify_installed_projection_absence()
    code = (
        "UNIT_DATA_CUSTODY_REFUSED"
        if kind in {"mode", "symlink", "hardlink"}
        else "INSTALLATION_RETAINED_REQUIRED"
        if kind == "unretained"
        else "INSTALLATION_TARGET_CHANGED"
    )
    with pytest.raises(coor.InstallationHeldError, match=code):
        coor._withdraw_installed_projection(None if kind == "unretained" else retained)
    assert coor._file_identity(publication.lstat()) == before
    assert publication.read_bytes() == data
    assert sentinel.read_bytes() == b"unrelated unit DATA bytes\n"
    if kind == "hardlink":
        alias = publication.with_suffix(".alias")
        assert coor._file_identity(alias.lstat()) == before
        assert alias.read_bytes() == retained


@pytest.mark.parametrize("operation", ["publish", "withdraw", "absence"])
def test_all_publication_operations_use_same_nonblocking_directory_lock(
    publication: Path, operation: str
) -> None:
    value = _public_projection()
    coor._publish(value)
    retained = publication.read_bytes()
    before = coor._file_identity(publication.lstat())

    def invoke() -> None:
        if operation == "publish":
            coor._publish(value)
        elif operation == "withdraw":
            coor._withdraw_installed_projection(retained)
        else:
            coor.verify_installed_projection_absence()

    descriptor = os.open(publication.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(coor.InstallationHeldError, match="INSTALLATION_PUBLICATION_BUSY"):
            invoke()
    finally:
        os.close(descriptor)
    assert coor._file_identity(publication.lstat()) == before
    assert publication.read_bytes() == retained


def test_withdrawal_fsyncs_absence_is_idempotent_and_next_actual_publish_recovers(
    publication: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = _public_projection()
    coor._publish(value)
    retained = publication.read_bytes()
    native_fsync = os.fsync
    synchronized: list[int] = []

    def synchronize(descriptor: int) -> None:
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            assert not publication.exists()
            synchronized.append(descriptor)
        native_fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", synchronize)
        coor._withdraw_installed_projection(retained)
        coor._withdraw_installed_projection(retained)
        coor._withdraw_installed_projection(None)
    assert len(synchronized) == 3
    coor.verify_installed_projection_absence()
    assert not publication.exists()
    assert coor._publish(value) == publication
    assert publication.read_bytes() == retained
    assert not list(publication.parent.glob(".providers-*"))
    with pytest.raises(coor.InstallationHeldError, match="INSTALLATION_TARGET_PRESENT"):
        coor.verify_installed_projection_absence()


@pytest.mark.parametrize("mutation", ["mode", "post-read-ctime"])
def test_withdrawal_post_unlink_requires_custody_and_full_new_snapshot_stability(
    publication: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    coor._publish(_public_projection())
    retained = publication.read_bytes()
    native_removed, native_read = coor._withdraw_removed, coor._projection_bytes
    mutated: list[int] = []

    def removed(descriptor: int, before: os.stat_result, expected: bytes) -> None:
        assert os.fstat(descriptor).st_nlink == 0
        if mutation == "mode":
            os.fchmod(descriptor, 0o600)
            mutated.append(descriptor)
        native_removed(descriptor, before, expected)

    def read(descriptor: int) -> bytes:
        data = native_read(descriptor)
        before = os.fstat(descriptor)
        if mutation == "post-read-ctime" and before.st_nlink == 0:
            clock = sup.NativeClock()
            deadline = clock.mono_ns() + _WAIT_SECONDS * sup.NS
            while clock.mono_ns() < deadline:
                os.utime(descriptor, ns=(0, before.st_mtime_ns))
                if os.fstat(descriptor).st_ctime_ns != before.st_ctime_ns:
                    break
                select.select([], [], [], 0.001)  # Yield a real native clock tick, not a fake stat.
            assert os.fstat(descriptor).st_ctime_ns != before.st_ctime_ns
            mutated.append(descriptor)
        return data

    monkeypatch.setattr(coor, "_withdraw_removed", removed)
    monkeypatch.setattr(coor, "_projection_bytes", read)
    with pytest.raises(coor.InstallationHeldError, match="INSTALLATION_TARGET_CHANGED"):
        coor._withdraw_installed_projection(retained)
    assert len(mutated) == 1
    assert not publication.exists()


def test_zero_child_exit_without_fresh_protected_projection_never_admits(
    coordinated: tuple[list[str], Path, SimpleNamespace],
) -> None:
    _events, public, state = coordinated
    coor.coordinate_installed(_release(), generation_mono_ns=0)
    state.now = 200
    with pytest.raises(coor.InstallationHeldError, match="GENERATION_REFUSED"):
        coor.read_installed_projection(
            _release(),
            generation_mono_ns=0,
            started_mono_ns=150,
            expected_sha256=hashlib.sha256(public.read_bytes()).hexdigest(),
        )


def test_changed_common_release_never_publishes_or_adopts_old_rows(
    coordinated: tuple[list[str], Path, SimpleNamespace],
) -> None:
    events, public, state = coordinated
    state.changed = True
    with pytest.raises(coor.InstallationHeldError, match="RELEASE_CHANGED"):
        coor.coordinate_installed(_release(), generation_mono_ns=0)
    assert events == ["verified"]
    assert not public.exists()


def test_all_clean_row_failures_leave_no_qualified_projection(
    coordinated: tuple[list[str], Path, SimpleNamespace],
) -> None:
    events, public, state = coordinated
    state.failed = "all"
    with pytest.raises(coor.NoQualifiedProviderError):
        coor.coordinate_installed(_release(), generation_mono_ns=0)
    assert "publish" not in events
    assert not public.exists()


@contextmanager
def _native_subreaper() -> Iterator[None]:
    # Linux permits this actual per-process ownership setting without Root.
    # Restore it after this fixture's real owned children have all been reaped.
    libc = ctypes.CDLL(None, use_errno=True)
    previous = ctypes.c_int()
    assert libc.prctl(_PR_GET_CHILD_SUBREAPER, ctypes.byref(previous), 0, 0, 0) == 0
    assert libc.prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0
    try:
        yield
    finally:
        assert libc.prctl(_PR_SET_CHILD_SUBREAPER, previous.value, 0, 0, 0) == 0


def _observer_program(data: bytes, path: Path, mode: str) -> str:
    lines = ["import os,signal,hashlib", "def done(number,frame):"]
    if mode == "exit-only":
        lines.append(" raise SystemExit(0)")
    elif mode == "empty":
        lines.append(" print('brain-installed-empty-v1',flush=True); raise SystemExit(0)")
    else:
        lines.extend(
            [
                f" data=bytes.fromhex('{data.hex()}')",
                f" path={str(path)!r}",
                " with open(path+'.next','wb') as stream: stream.write(data)",
                " os.chmod(path+'.next',0o444); os.replace(path+'.next',path)",
                " print("
                + repr("wrong-marker " if mode == "bad-marker" else "brain-installed-v1 ")
                + "+hashlib.sha256(data).hexdigest(),flush=True)",
                " raise SystemExit(0)",
            ]
        )
    lines.append("signal.signal(signal.SIGUSR1,done)")
    if mode == "stubborn":
        lines.append("signal.signal(signal.SIGTERM,signal.SIG_IGN)")
    if mode == "descendant":
        lines.extend(
            [
                "reader,writer=os.pipe()",
                "child=os.fork()",
                "if child==0:",
                " os.close(reader); os.setsid(); signal.signal(signal.SIGTERM,signal.SIG_IGN)",
                " os.write(writer,b'A'); os.close(writer)",
                " while True: signal.pause()",
                "os.close(writer); assert os.read(reader,1)==b'A'; os.close(reader)",
                "print('DESC '+str(child),flush=True)",
            ]
        )
    lines.extend(["print('ARMED',flush=True)", "while True: signal.pause()"])
    return "\n".join(lines) + "\n"


def _control_line(descriptor: int) -> bytes:
    """Consume one bounded control line, preserving coalesced/partial later bytes."""
    clock = sup.NativeClock()
    deadline = clock.mono_ns() + _WAIT_SECONDS * sup.NS
    data = bytearray()
    while len(data) < _CONTROL_LINE_CAP:
        remaining = deadline - clock.mono_ns()
        assert remaining > 0, "owned control-line deadline"
        assert select.select([descriptor], [], [], remaining / sup.NS)[0]
        part = os.read(descriptor, 1)
        assert part, "owned control-line EOF"
        data.extend(part)
        if part == b"\n":
            return bytes(data)
    raise AssertionError("owned control-line cap")


@pytest.mark.parametrize("partial_tail", [False, True])
def test_fixture_control_lines_preserve_coalesced_and_partial_following_frames(
    partial_tail: bool,
) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    first = f"DESC {os.getpid()}\n".encode("ascii")
    payload = first + b"ARMED\n"
    try:
        # Both writes and both consumed lines are actual native pipe bytes.
        assert os.write(writer, payload[:-4] if partial_tail else payload) > 0
        assert _control_line(reader) == first
        if partial_tail:
            assert os.write(writer, payload[-4:]) > 0
        assert _control_line(reader) == b"ARMED\n"
    finally:
        os.close(reader)
        os.close(writer)


class DataOwner:
    """Native file/process mechanics under explicit tester custody, NOT Root authority."""

    observation_max_age_ms = 300000
    version_timeout_ms = 10000
    version_frame_timeout_ms = 5000
    version_cleanup_timeout_ms = 120000
    helper_cleanup_timeout_ms = 120000

    def __init__(self, owner: sup.Supervisor, path: Path) -> None:
        self.owner, self.path = owner, path
        self.mode = "success"
        self.started: list[sup.Child] = []
        self.accepts = 0
        self.descendant: int | None = None
        self.native_uid, self.native_gid = os.geteuid(), os.getegid()

    def start(
        self,
        generation: sup.HelperGeneration,
        retained: sup.InstallationLease | None,
        now: int,
    ) -> sup.Child:
        del retained
        sup._helper_live(generation.child)
        data = json.dumps({"provider": _P, "measured": now}, sort_keys=True).encode()
        program = _observer_program(data, self.path, self.mode)
        child = sup._fork_exec(
            (sys.executable, "-I", "-c", program),
            self.owner.run_dir.path,
            sup.ServiceSpec("sshd", (sys.executable,), Path("/")).environment(),
            None,
            track_pidfd=True,
        )
        if self.mode == "descendant":
            line = _control_line(child.log_fd)
            assert line.startswith(b"DESC ")
            self.descendant = int(line[5:])
            assert _control_line(child.log_fd) == b"ARMED\n"
        else:
            assert _fixture_line(child.log_fd) == b"ARMED\n"  # Scheduling fence, not READY.
        self.started.append(child)
        return child

    def accept(
        self,
        generation: sup.HelperGeneration,
        retained: sup.InstallationLease | None,
        started: int,
        receipt: bytes,
        now: int,
    ) -> sup.InstallationLease:
        del retained
        self.accepts += 1
        if receipt == b"brain-installed-empty-v1\n":
            return sup.InstallationLease(b"", ())
        info = self.path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or (info.st_uid, info.st_gid) != (self.native_uid, self.native_gid)
            or stat.S_IMODE(info.st_mode) != 0o444
        ):
            raise sup.SupervisorError("unit actual projection custody changed")
        data = self.path.read_bytes()
        if receipt != _MARKER + hashlib.sha256(data).hexdigest().encode() + b"\n":
            raise sup.SupervisorError("unit receipt changed")
        value = json.loads(data)
        if not generation.ready_mono_ns <= started <= value["measured"] <= now:
            raise sup.SupervisorError("unit measurement predates operation")
        lease = sup.InstallationLease(data, ((_P, value["measured"]),))
        self.check(generation, lease, now)
        return lease

    def check(
        self, generation: sup.HelperGeneration, lease: sup.InstallationLease, now: int
    ) -> None:
        # Match the production COMMON-only port: own renewal may have published
        # new bytes before EOF/reap/accept. Projection custody/digest belongs to
        # accept(), not equality against an earlier retained publication here.
        del lease, now
        sup._helper_live(generation.child)
        assert (
            sup._helper_file_identity(os.fstat(generation.endpoint_fd))
            == generation.endpoint_identity
        )


@pytest.fixture
def native_owner(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[sup.Supervisor, DataOwner]]:
    with (
        TemporaryDirectory(prefix="cold-op-") as name,
        _native_subreaper(),
        contextmanager(unwrap(barrier_owner))(Path(name), monkeypatch) as resource,
    ):
        owner = cast("sup.Supervisor", resource)
        source = DataOwner(owner, Path(name) / "projection.data")
        owner._installation_owner = source
        try:
            yield owner, source
        finally:
            # The Kernel remains the only reaper, including fixture failure.
            if owner._installation_run is not None:
                owner._installation_invalidate(owner.clock.mono_ns())
                run = owner._installation_run
                assert run is not None
                if run.wait_status is None:
                    assert run.child.pid_fd is not None
                    with suppress(ProcessLookupError):
                        os.killpg(run.child.pid, signal.SIGKILL)
                    assert select.select([run.child.pid_fd], [], [], _WAIT_SECONDS)[0]
                for descriptor in run.descendants.values():
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                    assert select.select([descriptor], [], [], _WAIT_SECONDS)[0]
                owner._reap(owner.clock.mono_ns())
                owner._installation_tick(owner.clock.mono_ns())
                assert owner._installation_run is None


def _ready(owner: sup.Supervisor) -> sup.Child:
    child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, child)
    assert owner._helper_allows("attestd", owner.clock.mono_ns())
    return child


def _complete(owner: sup.Supervisor, source: DataOwner) -> None:
    operation = source.started[-1]
    assert operation.pid_fd is not None
    os.kill(operation.pid, signal.SIGUSR1)
    assert select.select([operation.pid_fd], [], [], _WAIT_SECONDS)[0]
    owner._reap(owner.clock.mono_ns())
    for _ in range(2):
        owner._installation_tick(owner.clock.mono_ns())


def _projection_child(action: Callable[[], tuple[int, bytes]]) -> sup.Child:
    """Real child/pipe/pidfd transfer; the Kernel alone reaps after return."""
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(reader)
            os.setsid()
            for entry in tuple(Path("/proc/self/fd").iterdir()):
                descriptor = int(entry.name)
                if descriptor not in {0, 1, 2, writer}:
                    with suppress(OSError):
                        os.close(descriptor)

            def complete(_number: int, _frame: object) -> None:
                status, receipt = action()
                assert 0 <= status <= 255
                assert len(receipt) <= sup.CONTROL_LIMIT
                if receipt:
                    assert os.write(writer, receipt) == len(receipt)
                os.close(writer)
                os._exit(status)

            signal.signal(signal.SIGUSR1, complete)
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            assert os.write(writer, b"ARMED\n") == 6
            while True:
                signal.pause()
        finally:
            os._exit(79)  # Fixture failure is a real nonzero outcome, never success.
    os.close(writer)
    pid_fd: int | None = None
    try:
        pid_fd = sup._owned_pidfd(pid)
        assert _control_line(reader) == b"ARMED\n"
        return sup.Child(pid, reader, pid_fd=pid_fd)
    except BaseException:
        # Native ownership has not yet transferred to the Kernel.
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        os.close(reader)
        if pid_fd is not None:
            os.close(pid_fd)
        raise


class ProjectionOwner(DataOwner):
    """Actual Kernel/coordinator/reader mechanics over explicit unit DATA ports."""

    def __init__(
        self, owner: sup.Supervisor, public: Path, state: SimpleNamespace, failure_status: int
    ) -> None:
        super().__init__(owner, public)
        self.state = state
        self.failure_status = failure_status
        self.inputs: list[sup.InstallationLease | None] = []
        self.anchor = public.with_name("common-anchor-" + os.urandom(8).hex() + "-DATA")
        self.anchor.write_bytes(b"native tester-owned immutable source DATA\n")
        self.anchor.chmod(0o444)
        self.anchor_identity = coor._file_identity(self.anchor.lstat())

    def start(
        self,
        generation: sup.HelperGeneration,
        retained: sup.InstallationLease | None,
        now: int,
    ) -> sup.Child:
        self.check(generation, retained or sup.InstallationLease(b"", ()), now)
        self.inputs.append(retained)
        self.state.now = now
        mode = self.mode

        def action() -> tuple[int, bytes]:
            if mode == "unknown-prepublication":
                return 1, b""  # Real raw nonzero/EOF, with NO publication side effect.
            if mode == "confirmed-failure":

                def failed(_trusted: coor.BrainRelease, provider: str) -> Path:
                    assert provider == _P
                    raise RowFailureError("CLI_EXIT_NONZERO", self.failure_status)

                coor._image().observe_brain_version = failed
            try:
                coor.coordinate_installed(
                    _release(),
                    generation_mono_ns=generation.ready_mono_ns,
                    retained=None if retained is None or not retained.data else retained.data,
                    due=(_P,),
                    deadline_mono_ns=now + self.observation_max_age_ms * 1_000_000,
                )
            except coor.NoQualifiedProviderError:
                return 0, b"brain-installed-empty-v1\n"
            except coor.InstallationHeldError:
                return 78, b""
            return 0, _MARKER + hashlib.sha256(self.path.read_bytes()).hexdigest().encode() + b"\n"

        child = _projection_child(action)
        self.started.append(child)
        return child

    def accept(
        self,
        generation: sup.HelperGeneration,
        retained: sup.InstallationLease | None,
        started: int,
        receipt: bytes,
        now: int,
    ) -> sup.InstallationLease:
        self.accepts += 1
        try:
            if receipt == b"brain-installed-empty-v1\n":
                coor.verify_installed_projection_absence()
                lease = sup.InstallationLease(b"", ())
            else:
                data, providers = coor.read_installed_projection(
                    _release(),
                    generation_mono_ns=generation.ready_mono_ns,
                    started_mono_ns=started,
                    retained=None if retained is None or not retained.data else retained.data,
                )
                if receipt != _MARKER + hashlib.sha256(data).hexdigest().encode() + b"\n":
                    raise sup.SupervisorError("unit protected receipt refused")
                lease = sup.InstallationLease(data, providers)
        except (OSError, coor.InstallationHeldError):
            raise sup.SupervisorError("unit projection refused") from None
        self.check(generation, lease, now)
        return lease

    def check(
        self, generation: sup.HelperGeneration, lease: sup.InstallationLease, now: int
    ) -> None:
        super().check(generation, lease, now)
        if coor._file_identity(self.anchor.lstat()) != self.anchor_identity:
            raise sup.SupervisorError("unit actual common-source metadata changed")


@pytest.fixture
def projection_owner(
    coordinated: tuple[list[str], Path, SimpleNamespace],
    native_owner: tuple[sup.Supervisor, DataOwner],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[sup.Supervisor, ProjectionOwner]:
    _events, public, state = coordinated
    state.policy.profiles = tuple(row for row in state.policy.profiles if row.provider == _P)
    monkeypatch.setattr(state.policy, "installed_providers", lambda: (_P,))
    monkeypatch.setattr(coor, "_publish", _PUBLICATION_WRITER)
    owner, _old_source = native_owner
    source = ProjectionOwner(owner, public, state, _completed_status(7))
    owner._installation_owner = source
    return owner, source


def _prime_projection(owner: sup.Supervisor, source: ProjectionOwner) -> bytes:
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    owner._require_installation("attestd", owner.clock.mono_ns())
    snapshot = installation.installed_snapshot(
        ManualClock(0, owner.clock.mono_ns()), max_age_ms=source.observation_max_age_ms
    )
    assert list(snapshot.specs) == [ProviderId.CODEX_CLI]
    assert snapshot.data == source.path.read_bytes()
    return snapshot.data


@pytest.mark.parametrize("newer", [False, True])
def test_unknown_prepublication_then_confirmed_failure_keeps_only_deletion_provenance(
    projection_owner: tuple[sup.Supervisor, ProjectionOwner], newer: bool
) -> None:
    owner, source = projection_owner
    retained = _prime_projection(owner, source)
    before = coor._file_identity(source.path.lstat())
    source.mode = "unknown-prepublication"
    cast("Clock", owner.clock).advance(165)
    owner._installation_tick(owner.clock.mono_ns())
    run = owner._installation_run
    assert run is not None
    _complete(owner, source)
    assert run.wait_status == 1 << 8
    assert run.eof
    assert source.path.read_bytes() == retained
    assert coor._file_identity(source.path.lstat()) == before
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    if newer:
        replacement = source.path.with_suffix(".newer")
        value = json.loads(retained)
        value["published_mono_ns"] += 1
        replacement.write_bytes(coor._canonical(value) + b"\n")
        replacement.chmod(0o444)
        replacement.replace(source.path)
    preserved = source.path.read_bytes()
    preserved_identity = coor._file_identity(source.path.lstat())
    source.mode = "confirmed-failure"
    cast("Clock", owner.clock).advance(5)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    if newer:
        assert source.path.read_bytes() == preserved
        assert coor._file_identity(source.path.lstat()) == preserved_identity
    else:
        with pytest.raises(
            installation.InstallationUnavailableError, match=r"^BRAIN_INSTALLATION_UNAVAILABLE$"
        ):
            installation.installed_snapshot(
                ManualClock(0, owner.clock.mono_ns()), max_age_ms=source.observation_max_age_ms
            )
        assert not source.path.exists()


def _fresh_projection_generation(owner: sup.Supervisor, source: ProjectionOwner) -> ProjectionOwner:
    """Reap actual invalidated helper, then construct a fresh DATA source owner."""
    native_clock = sup.NativeClock()
    deadline = native_clock.mono_ns() + _WAIT_SECONDS * sup.NS
    while True:
        owner._reap(owner.clock.mono_ns())
        helper = owner.services["brain-helper"].child
        if helper is None:
            break
        remaining = deadline - native_clock.mono_ns()
        assert remaining > 0, "actual helper-reap fixture deadline"
        # Prove this current Runtime child is still ours without reaping it.
        # The original pidfd may already be correctly closed by invalidation.
        descriptor = sup._owned_pidfd(helper.pid)
        try:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            assert select.select([descriptor], [], [], remaining / sup.NS)[0]
        finally:
            os.close(descriptor)
    cast("Clock", owner.clock).advance(source.helper_cleanup_timeout_ms // 1000)
    owner._helper_tick(owner.clock.mono_ns())
    replacement = ProjectionOwner(owner, source.path, source.state, source.failure_status)
    replacement.mode = "unknown-prepublication"
    owner._installation_owner = replacement
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    assert replacement.inputs == [None]
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    _complete(owner, replacement)
    return replacement


@pytest.mark.parametrize("loss", ["helper", "common"])
def test_native_trust_invalidation_before_late_success_cannot_restore_publication_ownership(
    projection_owner: tuple[sup.Supervisor, ProjectionOwner], loss: str
) -> None:
    owner, source = projection_owner
    _prime_projection(owner, source)
    cast("Clock", owner.clock).advance(165)
    owner._installation_tick(owner.clock.mono_ns())
    run = owner._installation_run
    assert run is not None
    assert run.child.pid_fd is not None
    os.kill(run.child.pid, signal.SIGUSR1)
    assert select.select([run.child.pid_fd], [], [], _WAIT_SECONDS)[0]
    if loss == "helper":
        helper = owner.services["brain-helper"].child
        assert helper is not None
        assert helper.pid_fd is not None
        os.kill(helper.pid, signal.SIGKILL)
        assert select.select([helper.pid_fd], [], [], _WAIT_SECONDS)[0]
        owner._reap(owner.clock.mono_ns())
    else:
        source.anchor.chmod(0o600)  # Real common-source metadata, not a refusal boolean.
        generation, lease = owner._generation(owner.clock.mono_ns()), owner._installation_lease
        assert generation is not None
        assert lease is not None
        with pytest.raises(sup.SupervisorError, match="common-source metadata changed"):
            owner._installation_check(generation, lease, owner.clock.mono_ns())
        owner._reap(owner.clock.mono_ns())
    assert run.cancelled_at is not None
    for _ in range(2):
        owner._installation_tick(owner.clock.mono_ns())
    assert run.wait_status == 0  # Actual late successful child, already cancelled.
    assert run.eof
    assert source.accepts == 1  # No late owner.accept/lease promotion.
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    _fresh_projection_generation(owner, source)


def test_verified_empty_clears_deletion_ownership_without_admitting_new_consumers(
    projection_owner: tuple[sup.Supervisor, ProjectionOwner],
) -> None:
    owner, source = projection_owner
    _prime_projection(owner, source)
    source.mode = "confirmed-failure"
    cast("Clock", owner.clock).advance(165)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    assert not source.path.exists()
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    source.mode = "unknown-prepublication"
    cast("Clock", owner.clock).advance(5)
    owner._installation_tick(owner.clock.mono_ns())
    remaining = source.inputs[-1]
    assert remaining is None or remaining.data == b""
    _complete(owner, source)
    assert not source.path.exists()


def test_unknown_then_withdrawn_publication_recovers_only_after_new_accepted_measurement(
    projection_owner: tuple[sup.Supervisor, ProjectionOwner],
) -> None:
    owner, source = projection_owner
    initial = _prime_projection(owner, source)
    for mode, advance in (("unknown-prepublication", 165), ("confirmed-failure", 5)):
        source.mode = mode
        cast("Clock", owner.clock).advance(advance)
        owner._installation_tick(owner.clock.mono_ns())
        _complete(owner, source)
        with pytest.raises(sup.InstallationPendingError):
            owner._require_installation("attestd", owner.clock.mono_ns())
    assert not source.path.exists()
    source.mode = "success"
    cast("Clock", owner.clock).advance(5)
    owner._installation_tick(owner.clock.mono_ns())
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    _complete(owner, source)
    owner._require_installation("attestd", owner.clock.mono_ns())
    owner._require_installation("runner@" + _P, owner.clock.mono_ns())
    snapshot = installation.installed_snapshot(
        ManualClock(0, owner.clock.mono_ns()), max_age_ms=source.observation_max_age_ms
    )
    assert list(snapshot.specs) == [ProviderId.CODEX_CLI]
    assert snapshot.data == source.path.read_bytes()
    assert snapshot.data != initial
    observations = json.loads(snapshot.data)["observations"]
    assert [row["measured_mono_ns"] for row in observations] == [owner.clock.mono_ns()]


@pytest.mark.parametrize("refusal", ["accept", "final-common-check"])
def test_failed_accept_or_native_final_check_cannot_supply_next_ownership_facts(
    projection_owner: tuple[sup.Supervisor, ProjectionOwner],
    monkeypatch: pytest.MonkeyPatch,
    refusal: str,
) -> None:
    owner, source = projection_owner
    original = source.accept

    def refuse(
        generation: sup.HelperGeneration,
        retained: sup.InstallationLease | None,
        started: int,
        receipt: bytes,
        now: int,
    ) -> sup.InstallationLease:
        candidate = original(generation, retained, started, receipt, now)
        if refusal == "accept":
            raise sup.SupervisorError("explicit DATA accept refusal after actual reader")
        source.anchor.chmod(0o600)
        return candidate

    monkeypatch.setattr(source, "accept", refuse)
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    assert source.path.exists()  # Publication alone did not grant/promote the candidate.
    if refusal == "final-common-check":
        _fresh_projection_generation(owner, source)
    else:
        source.mode = "unknown-prepublication"
        cast("Clock", owner.clock).advance(5)
        owner._installation_tick(owner.clock.mono_ns())
        assert source.inputs[-1] is None
        _complete(owner, source)


def test_no_observation_or_consumer_before_owned_helper_ready(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    child = _fixture_child(owner, "brain-helper")
    owner._installation_tick(owner.clock.mono_ns())
    assert source.started == []
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    _acknowledge(owner, child)
    clock = cast("Clock", owner.clock)
    delay = owner._installation_retry_at - clock.mono_ns()
    assert delay >= 0
    assert delay % sup.NS == 0
    clock.advance(delay // sup.NS)  # Existing bounded retry, not a new timer/ready value.
    owner._installation_tick(owner.clock.mono_ns())
    assert len(source.started) == 1
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    _complete(owner, source)
    owner._require_installation("attestd", owner.clock.mono_ns())
    owner._require_installation("runner@" + _P, owner.clock.mono_ns())


def test_kernel_sole_reaper_retains_exact_observer_raw_waitstatus(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    operation = owner._installation_run
    assert operation is not None
    assert operation.child.pid_fd is not None
    os.kill(operation.child.pid, signal.SIGKILL)
    assert select.select([operation.child.pid_fd], [], [], _WAIT_SECONDS)[0]
    owner._reap(owner.clock.mono_ns())
    assert operation.wait_status == int(signal.SIGKILL)
    assert os.WIFSIGNALED(operation.wait_status)
    owner._installation_tick(owner.clock.mono_ns())
    assert source.accepts == 0
    assert owner._installation_lease is None


def test_fixture_projection_custody_is_still_required_at_accept_boundary(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    operation = source.started[-1]
    assert operation.pid_fd is not None
    os.kill(operation.pid, signal.SIGUSR1)
    assert select.select([operation.pid_fd], [], [], _WAIT_SECONDS)[0]
    source.path.chmod(0o600)  # Actual metadata mutation after publication, before acceptance.
    owner._reap(owner.clock.mono_ns())
    for _ in range(2):
        owner._installation_tick(owner.clock.mono_ns())
    assert owner._installation_lease is None
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    assert stat.S_IMODE(source.path.lstat().st_mode) == 0o600


@pytest.mark.parametrize("mode", ["exit-only", "bad-marker", "empty"])
def test_actual_zero_exit_with_missing_wrong_or_empty_proof_has_no_admission(
    native_owner: tuple[sup.Supervisor, DataOwner],
    mode: str,
) -> None:
    owner, source = native_owner
    source.mode = mode
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    assert owner._installation_run is None
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())


def test_partial_lease_admits_only_its_real_observed_provider(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    owner.services["runner@claude_cli"] = sup.Runtime(
        sup.ServiceSpec(
            "runner@claude_cli",
            ("/unit/unexecuted-runner",),
            Path("/"),
            (1110,),
        )
    )
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    owner._require_installation("attestd", owner.clock.mono_ns())
    owner._require_installation("runner@" + _P, owner.clock.mono_ns())
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("runner@claude_cli", owner.clock.mono_ns())


def test_expiry_gates_new_admission_without_killing_existing_consumer(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    consumer = _fixture_child(owner, "attestd")
    later = owner.clock.mono_ns() + (source.observation_max_age_ms + 1) * 1_000_000
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", later)
    assert os.waitid(os.P_PID, consumer.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    assert owner.services["attestd"].kill_at is None


def test_renewal_uses_protected_lead_and_preserves_existing_consumer(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    consumer = _fixture_child(owner, "attestd")
    clock = cast("Clock", owner.clock)
    clock.advance(164)
    owner._installation_tick(clock.mono_ns())
    assert len(source.started) == 1
    clock.advance(1)
    owner._installation_tick(clock.mono_ns())
    assert len(source.started) == 2
    assert os.waitid(os.P_PID, consumer.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", clock.mono_ns())
    _complete(owner, source)
    owner._require_installation("attestd", clock.mono_ns())
    assert owner._installation_lease is not None
    assert owner._installation_lease.providers == ((_P, 165 * sup.NS),)
    assert owner.services["attestd"].child is consumer
    assert owner.services["attestd"].kill_at is None


def test_unknown_attempt_holds_new_admission_without_killing_existing_consumer(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    consumer = _fixture_child(owner, "attestd")
    cast("Clock", owner.clock).advance(165)
    source.mode = "bad-marker"
    owner._installation_tick(owner.clock.mono_ns())
    _complete(owner, source)
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())
    assert os.waitid(os.P_PID, consumer.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    assert owner.services["attestd"].kill_at is None


def test_actual_helper_loss_cancels_observer_before_replacement_generation(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    helper = _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    operation = owner._installation_run
    assert operation is not None
    assert helper.pid_fd is not None
    os.kill(helper.pid, signal.SIGKILL)
    assert select.select([helper.pid_fd], [], [], _WAIT_SECONDS)[0]
    owner._reap(owner.clock.mono_ns())
    assert operation.cancelled_at is not None
    assert not owner._helper_allows("brain-helper", owner.clock.mono_ns())
    assert owner._installation_lease is None
    assert source.accepts == 0


def test_unknown_cleanup_retains_owned_debt_and_ssh_admission(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    source.mode = "stubborn"
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    operation = owner._installation_run
    assert operation is not None
    owner._installation_invalidate(owner.clock.mono_ns())
    owner._installation_tick(owner.clock.mono_ns() + source.helper_cleanup_timeout_ms * 1_000_000)
    assert owner._installation_held is True
    assert owner._installation_run is operation
    assert operation.child.pid_fd is not None
    assert owner._helper_allows("sshd", owner.clock.mono_ns())
    with pytest.raises(sup.InstallationPendingError):
        owner._require_installation("attestd", owner.clock.mono_ns())


def test_whole_operation_deadline_cancels_real_owned_child_without_early_acceptance(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    run = owner._installation_run
    assert run is not None
    owner._installation_tick(run.deadline)
    assert run.cancelled_at == run.deadline
    assert owner._installation_lease is None
    assert source.accepts == 0
    assert owner._helper_allows("sshd", run.deadline)


def test_stop_reaps_real_captured_escaped_descendant_through_sole_kernel_owner(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    source.mode = "descendant"
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    run = owner._installation_run
    assert run is not None
    assert source.descendant is not None
    owner._installation_tick(owner.clock.mono_ns())  # Capture actual ancestry/pidfd before death.
    assert source.descendant in run.descendants
    descriptor = run.descendants[source.descendant]
    owner._installation_invalidate(owner.clock.mono_ns())
    later = owner.clock.mono_ns() + sup.APPLICATION_GRACE * sup.NS
    owner._installation_tick(later)
    assert select.select([descriptor], [], [], _WAIT_SECONDS)[0]
    assert run.child.pid_fd is not None
    assert select.select([run.child.pid_fd], [], [], _WAIT_SECONDS)[0]
    owner._reap(later)
    owner._installation_tick(later)
    assert owner._installation_run is None
    assert source.accepts == 0
    with pytest.raises(ChildProcessError):
        os.waitid(os.P_PID, source.descendant, os.WEXITED | os.WNOHANG | os.WNOWAIT)


def test_native_control_peer_is_responsive_while_actual_observer_is_pending(
    native_owner: tuple[sup.Supervisor, DataOwner],
) -> None:
    owner, source = native_owner
    _ready(owner)
    owner._installation_tick(owner.clock.mono_ns())
    path = owner.run_dir.path / "control.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)
    server.setblocking(False)  # noqa: FBT003 -- Native socket API.
    info = path.lstat()
    owner.control_identity = info.st_dev, info.st_ino
    owner.control = server
    owner.selector.register(server, selectors.EVENT_READ, None)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(_WAIT_SECONDS)
        client.connect(str(path))
        allowed = os.geteuid() in {0, sup.DEPLOY_UID}
        if allowed:
            client.sendall(b'{"verb":"status"}\n')
        owner._control_request(owner.clock.mono_ns())
        reply = client.recv(sup.LINE_LIMIT)
        if allowed:
            assert json.loads(reply)["services"]["attestd"]["pid"] is None
        else:
            assert reply == b""  # Actual non-admin SO_PEERCRED, no fake UID acceptance.
    assert source.accepts == 0
    assert owner._installation_run is not None


def test_actual_observer_pidfd_failure_reaps_before_child_transfer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    native_fork = os.fork
    observed: list[int] = []

    def fork() -> int:
        pid = native_fork()
        if pid:
            observed.append(pid)
        return pid

    def denied(pid: int) -> int:
        assert pid in observed
        raise PermissionError("injected native handle failure DATA")

    before = set(Path("/proc/self/fd").iterdir())
    monkeypatch.setattr(os, "fork", fork)
    monkeypatch.setattr(sup, "_owned_pidfd", denied)
    with pytest.raises(PermissionError, match="injected native handle failure"):
        sup._fork_exec(
            (sys.executable, "-I", "-c", "import signal; signal.pause()"),
            tmp_path,
            sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment(),
            None,
            track_pidfd=True,
        )
    assert len(observed) == 1
    with pytest.raises(ChildProcessError):
        os.waitid(os.P_PID, observed[0], os.WEXITED | os.WNOHANG | os.WNOWAIT)
    assert set(Path("/proc/self/fd").iterdir()) == before


def test_sealed_context_layout_uses_actual_immutable_native_memfd() -> None:
    descriptor = os.memfd_create("cold-context-unit-data", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        payload = coor._CONTEXT.pack(1, 2, 300000002, 0)
        os.write(descriptor, payload)
        os.fchmod(descriptor, 0o600)
        seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        fcntl.fcntl(descriptor, fcntl.F_ADD_SEALS, seals)
        info = os.fstat(descriptor)
        assert info.st_nlink == 0
        assert stat.S_ISREG(info.st_mode)
        assert (info.st_uid, info.st_gid) == (os.geteuid(), os.getegid())
        with pytest.raises(PermissionError):
            os.pwrite(descriptor, b"X", 0)
        assert os.pread(descriptor, len(payload), 0) == payload
    finally:
        os.close(descriptor)
