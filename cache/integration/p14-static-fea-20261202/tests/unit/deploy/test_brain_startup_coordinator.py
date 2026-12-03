# Standalone IMAGE tests follow the existing deploy namespace convention.
# ruff: noqa: INP001
"""Coordinator causality and actual-root file controls, never provider/approval acceptance."""

from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
import select
import shutil
import signal
import stat
import sys
import tempfile
from contextlib import contextmanager, suppress
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_runtime_policy as timing
from deploy.router import brain_startup_coordinator as coordinator

from trader.sys.service import brain_installation as consumer
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_specs import SPECS
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_BOOT = "01234567-89ab-cdef-0123-456789abcdef"
_ROOT_CASES = ("publish-refresh", "custody", "mutation", "partial-write")


def _release() -> SimpleNamespace:
    return SimpleNamespace(
        path=Path("/opt/brain-sb/1.2.3"),
        sv="1.2.3",
        sequence=7,
        bundle_sha256="a" * 64,
        table_sha256="b" * 64,
    )


def _receipt() -> bytes:
    release = _release()
    return (
        coordinator._canonical(
            {
                "format": 1,
                "sv": release.sv,
                "seq": release.sequence,
                "bundle_sha256": release.bundle_sha256,
                "table_sha256": release.table_sha256,
            }
        )
        + b"\n"
    )


def _row(provider: str, measured: int) -> dict[str, object]:
    spec = SPECS[ProviderId(provider)]
    return {
        "format": "brain.startup.v1",
        "provider_id": provider,
        "runner_uid": UID_OF[spec.provider] + 30,
        "cli_uid": UID_OF[spec.provider],
        "sv": "1.2.3",
        "seq": 7,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
        "receipt_sha256": hashlib.sha256(_receipt()).hexdigest(),
        "tree_pin_sha256": "d" * 64,
        "tree_sha256": "d" * 64,
        "cli_version": spec.version_pin,
        "stdout_sha256": "e" * 64,
        "stderr_sha256": "f" * 64,
        "measured_mono_ns": measured,
    }


def _projection() -> dict[str, object]:
    now = SystemClock().monotonic_ns()
    row = _row("codex_cli", now)
    return {
        "format": coordinator.FORMAT,
        "boot_id": consumer._boot_id(),
        "time_namespace": consumer._time_namespace(),
        "published_mono_ns": now,
        "observation_max_age_ms": 300_000,
        "release": {name: row[name] for name in coordinator._RELEASE_FIELDS},
        "observations": [row],
    }


def _composition(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    failure: str,
) -> tuple[list[str], list[dict[str, object]]]:
    # Unit composition spies only: no real signed release, CLI, UID or mount claim.
    events: list[str] = []
    outputs: list[dict[str, object]] = []
    observed: dict[str, bytes] = {}
    release = _release()
    checks = 0

    def verified() -> SimpleNamespace:
        nonlocal checks
        checks += 1
        events.append("verified")
        return (
            SimpleNamespace(**{**vars(release), "sequence": 8})
            if failure == "release-change" and checks > 1
            else release
        )

    def observe(_release: object, provider: str, model: str) -> Path:
        events.append("observe:" + provider + ":" + model)
        if failure == "second-fails" and provider == "codex_cli":
            raise coordinator.InstallationHeldError("synthetic second observation refusal")
        row = _row(provider, 100)
        if failure == "old-observation":
            row["measured_mono_ns"] = 0
        if failure == "tree-mismatch":
            row["tree_sha256"] = "0" * 64
        observed[provider] = coordinator._canonical(row)
        return coordinator.OBSERVATIONS / (provider + ".json")

    def read(path: Path, _limit: int = 4096, _mode: int = 0o444) -> bytes:
        return _receipt() if path.name == "root.trust.json" else observed[path.stem]

    def publish(value: dict[str, object]) -> Path:
        outputs.append(value)
        events.append("publish")
        return coordinator.PUBLIC_PATH

    profiles = tuple(
        SimpleNamespace(
            provider=provider,
            uid=UID_OF[ProviderId(provider)],
            pin="d" * 64,
            version=SPECS[ProviderId(provider)].version_pin,
            model_pattern="model-[ab]",
        )
        for provider in ("claude_cli", "codex_cli")
    )
    policy = SimpleNamespace(
        profiles=profiles, installed_providers=lambda: ("claude_cli", "codex_cli")
    )
    image = SimpleNamespace(
        verified_brain_release=verified,
        observe_brain_startup=observe,
        BRAIN_POLICY=Path("/fixed/brain_root_policy.py"),
        _image_module=lambda *_: SimpleNamespace(
            RootPolicy=SimpleNamespace(from_paths=lambda _: policy)
        ),
        _RUNTIME_POLICY=SimpleNamespace(
            load=lambda: SimpleNamespace(observation_max_age_ms=300_000)
        ),
    )
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(
        "1 2 0:3 / /run/trader-brain-installed rw - tmpfs none rw\n", encoding="utf-8"
    )
    monkeypatch.setattr(coordinator, "MOUNTINFO", mountinfo)
    monkeypatch.setattr(coordinator, "_root", lambda: None)
    monkeypatch.setattr(coordinator, "_image", lambda: image)
    monkeypatch.setattr(coordinator, "_read", read)
    monkeypatch.setattr(coordinator, "_boot_id", lambda: _BOOT)
    monkeypatch.setattr(coordinator, "_time_namespace", lambda: "time:[12345]")
    monkeypatch.setattr(coordinator, "_mono", lambda: 100)
    monkeypatch.setattr(coordinator, "_publish", publish)
    return events, outputs


def test_all_requested_actual_observation_calls_precede_one_projection_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events, outputs = _composition(monkeypatch, tmp_path, "none")
    assert (
        coordinator.coordinate(_release(), {"codex_cli": "model-b", "claude_cli": "model-a"})
        == coordinator.PUBLIC_PATH
    )
    assert events == [
        "verified",
        "observe:claude_cli:model-a",
        "observe:codex_cli:model-b",
        "verified",
        "publish",
    ]
    assert len(outputs) == 1
    rows = cast("list[dict[str, object]]", outputs[0]["observations"])
    assert [row["provider_id"] for row in rows] == ["claude_cli", "codex_cli"]
    assert all(row["tree_sha256"] == "d" * 64 for row in rows)
    assert SPECS[ProviderId.CODEX_CLI].tree_sha256 is None


@pytest.mark.parametrize(
    "failure", ["second-fails", "old-observation", "tree-mismatch", "release-change"]
)
def test_partial_old_mismatched_or_changed_release_never_publishes_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    events, outputs = _composition(monkeypatch, tmp_path, failure)
    with pytest.raises(coordinator.InstallationHeldError):
        coordinator.coordinate(_release(), {"claude_cli": "model-a", "codex_cli": "model-b"})
    assert not outputs
    assert "publish" not in events


@pytest.mark.parametrize(
    "selections", [{}, {"unknown": "model-a"}, {"codex_cli": ""}, {"codex_cli": "guessed"}]
)
def test_human_model_selection_is_required_without_default_or_unknown_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    selections: dict[str, str],
) -> None:
    events, outputs = _composition(monkeypatch, tmp_path, "none")
    with pytest.raises(
        coordinator.InstallationHeldError, match="EXPLICIT_MODEL_SELECTION_REQUIRED"
    ):
        coordinator.coordinate(_release(), selections)
    assert not outputs
    assert not any(event.startswith("observe:") for event in events)


def test_exact_shared_mount_parser_distinguishes_brain_writer_from_core_reader() -> None:
    row = "1 2 0:3 / /run/trader-brain-installed rw,relatime - tmpfs none rw\n"
    assert coordinator.shared_mount(row, readonly=False)
    assert not coordinator.shared_mount(row, readonly=True)
    assert not coordinator.shared_mount(row + row, readonly=False)
    assert not coordinator.shared_mount(
        row.replace("/run/trader-brain-installed", "/run"), readonly=False
    )


_LEASED = ("claude_cli", "codex_cli")
_LEASE_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
_AGE = timing.defaults().observation_max_age_ms * 1_000_000  # Actual policy: 300 s.
_DUE = _AGE - 135 * 1_000_000_000  # Actual VERSION lead min(150 s, 10+5+120 s) = 135 s.
# Actual Kernel accept/retry bound (version_frame_timeout_ms, 5 s) below that lead.
_MARGIN = timing.defaults().version_frame_timeout_ms * 1_000_000


class _VersionOperationalError(RuntimeError):
    """Unit stand-in for the IMAGE class; no lease test raises it."""


def _lease(calls: Path, provider: str) -> int:
    """Open a provider lease exactly as brain_spawn_helper._LeasedPolicy.resolve does."""
    return os.open(calls / (provider + ".lock"), _LEASE_FLAGS, 0o600)


@contextmanager
def _attestd_call(calls: Path, provider: str) -> Iterator[None]:
    """A separate open file description holds the real helper lease: a CALL in flight."""
    descriptor = _lease(calls, provider)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(descriptor)


@pytest.fixture
def leased(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Real flock helper-lease files under tester custody; unit IMAGE/publication DATA."""
    calls = tmp_path / "calls"
    calls.mkdir(mode=0o711)
    observed = tmp_path / "observations"
    observed.mkdir()
    public = tmp_path / "providers.json"
    state = SimpleNamespace(
        now=100,
        advance=0,
        broken=None,
        raced=None,
        events=[],
        parents=[],
        public=public,
        calls=calls,
    )
    release = _release()
    profiles = tuple(
        SimpleNamespace(
            provider=provider,
            uid=UID_OF[ProviderId(provider)],
            pin="d" * 64,
            version=SPECS[ProviderId(provider)].version_pin,
            model_pattern="no-default-model",
        )
        for provider in _LEASED
    )
    policy = SimpleNamespace(profiles=profiles, installed_providers=lambda: _LEASED)

    def probe(provider: str) -> Path:
        # Same per-connection LOCK_EX|LOCK_NB lease as brain_spawn_helper._LeasedPolicy.
        descriptor = _lease(calls, provider)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                # Actual chain: "provider already active" -> mediator exit 1 -> held error.
                raise RuntimeError("VERSION_MEDIATOR_FAILED") from None
            (observed / (provider + ".json")).write_bytes(
                coordinator._canonical(_row(provider, state.now))
            )
            state.now += state.advance
            return coordinator.OBSERVATIONS / (provider + ".json")
        finally:
            os.close(descriptor)

    def observe(_trusted: object, provider: str) -> Path:
        state.events.append("observe:" + provider)
        if state.broken == provider:
            raise RuntimeError("VERSION_MEDIATOR_FAILED")  # Refused before any lease.
        if state.raced == provider:
            with _attestd_call(calls, provider):  # attestd wins after the busy check.
                return probe(provider)
        return probe(provider)

    image = SimpleNamespace(
        VersionOperationalError=_VersionOperationalError,
        observe_brain_version=observe,
        verified_brain_release=lambda: release,
        BRAIN_POLICY=Path("/unit/fixed-policy.py"),
        _image_module=lambda *_args: SimpleNamespace(
            RootPolicy=SimpleNamespace(from_paths=lambda _path: policy)
        ),
        _RUNTIME_POLICY=SimpleNamespace(load=timing.defaults),
    )
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(
        "1 2 0:3 / /run/trader-brain-installed rw - tmpfs none rw\n", encoding="utf-8"
    )
    monkeypatch.setattr(coordinator, "MOUNTINFO", mountinfo)
    monkeypatch.setattr(coordinator, "_image", lambda: image)
    _tester_lease_custody(state, calls, monkeypatch)
    _unit_ports(state, observed, monkeypatch)
    return state


def _tester_lease_custody(state: SimpleNamespace, calls: Path, patch: pytest.MonkeyPatch) -> None:
    """The real anchored _parent chain; only its Root-owned directory rule admits tmp parents.

    Tester tmp parents (root or tester owned, possibly a shared sticky /tmp) cannot
    meet the Root 0:0 no-group/other-write rule; every other step of the chain and
    the lease file rule stay real. Each anchored lookup is recorded for assertion.
    """
    real = coordinator._parent
    tester = os.getuid()

    def directory(info: os.stat_result) -> None:
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in {0, tester}:
            raise coordinator.InstallationHeldError("INSTALLATION_CUSTODY_REFUSED")

    @contextmanager
    def parent(path: Path) -> Iterator[int]:
        state.parents.append(path)
        with real(path) as descriptor:
            yield descriptor

    patch.setattr(coordinator, "CALL_LEASES", calls, raising=False)
    patch.setattr(coordinator, "_LEASE_UID", tester, raising=False)
    patch.setattr(coordinator, "_directory", directory)
    patch.setattr(coordinator, "_parent", parent)


def _unit_ports(state: SimpleNamespace, observed: Path, patch: pytest.MonkeyPatch) -> None:
    """Unit receipt/publication/withdrawal DATA spies; no native Root publication claim."""

    def read(path: Path, _limit: int = 4096, _mode: int = 0o444) -> bytes:
        if path.name == "root.trust.json":
            return _receipt()
        target = state.public if path == coordinator.PUBLIC_PATH else observed / path.name
        return cast("Path", target).read_bytes()

    def publish(value: dict[str, object]) -> Path:
        state.events.append("publish")
        state.public.write_bytes(coordinator._canonical(value) + b"\n")
        return coordinator.PUBLIC_PATH

    def withdraw(_retained: bytes | None) -> None:
        state.events.append("withdraw")

    patch.setattr(coordinator, "_root", lambda: None)
    patch.setattr(coordinator, "_read", read)
    patch.setattr(coordinator, "_publish", publish)
    patch.setattr(coordinator, "_withdraw_installed_projection", withdraw)
    patch.setattr(coordinator, "_mono", lambda: state.now)
    patch.setattr(coordinator, "_boot_id", lambda: _BOOT)
    patch.setattr(coordinator, "_time_namespace", lambda: "time:[12345]")


def _rows(public: Path) -> dict[str, dict[str, object]]:
    rows = cast("list[dict[str, object]]", json.loads(public.read_bytes())["observations"])
    return {cast("str", row["provider_id"]): row for row in rows}


def _measured(public: Path) -> dict[str, object]:
    return {provider: row["measured_mono_ns"] for provider, row in _rows(public).items()}


def test_busy_provider_lease_defers_only_its_renewal_and_keeps_exact_retained_row(
    leased: SimpleNamespace,
) -> None:
    """Finding 29: one in-flight attestd CALL must not abort renewal for every provider."""
    coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    retained = leased.public.read_bytes()
    prior = _rows(leased.public)
    leased.now = 100 + _DUE  # Actual policy: both rows are due and still fresh.
    leased.events.clear()
    with _attestd_call(leased.calls, "codex_cli"):
        assert (
            coordinator.coordinate_installed(_release(), generation_mono_ns=0, retained=retained)
            == coordinator.PUBLIC_PATH
        )
    assert leased.events == ["observe:claude_cli", "publish"]
    # Each existing lease is checked only through the anchored Root parent chain.
    assert leased.parents == [leased.calls / "claude_cli.lock", leased.calls / "codex_cli.lock"]
    rows = _rows(leased.public)
    assert rows["codex_cli"] == prior["codex_cli"]  # Exact retained row; nothing invented.
    assert rows["claude_cli"]["measured_mono_ns"] == leased.now
    # Root's parent publication reader accepts the busy row only as exact retained bytes.
    _data, measured = coordinator.read_installed_projection(
        _release(),
        generation_mono_ns=0,
        started_mono_ns=leased.now,
        retained=retained,
        expected_sha256=hashlib.sha256(leased.public.read_bytes()).hexdigest(),
    )
    assert measured == (("claude_cli", leased.now), ("codex_cli", 100))
    # Once the CALL ends, the next operation observes that provider for real again.
    retained = leased.public.read_bytes()
    leased.events.clear()
    coordinator.coordinate_installed(_release(), generation_mono_ns=0, retained=retained)
    assert leased.events == ["observe:codex_cli", "publish"]
    assert _measured(leased.public) == {"claude_cli": leased.now, "codex_cli": leased.now}


@pytest.mark.parametrize("moment", ["expired-at-start", "expires-during-operation"])
def test_busy_provider_never_extends_its_retained_row_past_the_actual_age(
    leased: SimpleNamespace, moment: str
) -> None:
    coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    retained = leased.public.read_bytes()
    if moment == "expired-at-start":
        leased.now = 100 + _AGE + 1  # Both retained rows are already past the actual age.
    else:
        leased.now = 100 + _DUE  # Fresh at start; the other probe outlives the busy row.
        leased.advance = _AGE - _DUE + 1
    leased.events.clear()
    with _attestd_call(leased.calls, "codex_cli"):
        coordinator.coordinate_installed(_release(), generation_mono_ns=0, retained=retained)
    assert leased.events == ["observe:claude_cli", "publish"]
    assert list(_rows(leased.public)) == ["claude_cli"]


@pytest.mark.parametrize("left", [_MARGIN, _MARGIN - 1])
def test_busy_row_is_published_only_while_root_parent_accept_margin_remains(
    leased: SimpleNamespace, left: int
) -> None:
    """A busy row near its actual expiry becomes UNKNOWN, never a whole-projection refusal.

    Root's parent reader re-filters by its own later clock and refuses the WHOLE
    projection when a row is gone (supervisor_image.accept, then two companion
    rechecks), which would also drop the Kernel lease for every provider.
    """
    coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    retained = leased.public.read_bytes()
    published = 100 + _AGE - left  # Busy codex row: `left` ns before its actual expiry.
    leased.now = published
    leased.events.clear()
    with _attestd_call(leased.calls, "codex_cli"):
        coordinator.coordinate_installed(_release(), generation_mono_ns=0, retained=retained)
    assert leased.events == ["observe:claude_cli", "publish"]
    data = leased.public.read_bytes()
    kept = left >= _MARGIN
    assert list(_rows(leased.public)) == (["claude_cli", "codex_cli"] if kept else ["claude_cli"])
    expected = (
        (("claude_cli", published), ("codex_cli", 100)) if kept else (("claude_cli", published),)
    )

    def accept() -> tuple[bytes, tuple[tuple[str, int], ...]]:
        return coordinator.read_installed_projection(
            _release(),
            generation_mono_ns=0,
            started_mono_ns=published,
            retained=retained,
            expected_sha256=hashlib.sha256(data).hexdigest(),
        )

    leased.now = published + _MARGIN  # Root's accept at the end of the margin still accepts.
    assert accept() == (data, expected)
    if kept:
        leased.now += 1  # Bounded residual: a later accept meets the exact actual expiry.
        with pytest.raises(coordinator.InstallationHeldError, match="OBSERVATION_STALE"):
            accept()


def test_busy_providers_without_fresh_rows_get_no_invented_observation(
    leased: SimpleNamespace,
) -> None:
    with (
        _attestd_call(leased.calls, "claude_cli"),
        _attestd_call(leased.calls, "codex_cli"),
        pytest.raises(coordinator.NoQualifiedProviderError, match="NO_QUALIFIED_PROVIDER"),
    ):
        coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    assert leased.events == ["withdraw"]
    assert not leased.public.exists()


@pytest.mark.parametrize("defect", ["symlink", "hardlink", "mode"])
def test_unprotected_provider_lease_is_refused_globally_never_treated_as_idle(
    leased: SimpleNamespace, defect: str
) -> None:
    lease = leased.calls / "codex_cli.lock"
    foreign = leased.calls.parent / "foreign.lock"
    foreign.write_bytes(b"")
    foreign.chmod(0o600)
    if defect == "symlink":
        lease.symlink_to(foreign)
    elif defect == "hardlink":
        lease.hardlink_to(foreign)
    else:
        lease.write_bytes(b"")
        lease.chmod(0o644)
    with pytest.raises(coordinator.InstallationHeldError, match="CUSTODY_REFUSED"):
        coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    assert "observe:codex_cli" not in leased.events
    assert "publish" not in leased.events


def test_provider_lease_replaced_between_check_and_open_is_refused_globally(
    leased: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The opened lease must be the very inode just checked; a swap is never read as idle."""
    lease = leased.calls / "codex_cli.lock"
    os.close(_lease(leased.calls, "codex_cli"))
    real = coordinator._lease_file
    checked: list[int] = []

    def swap_after_check(info: os.stat_result) -> None:
        real(info)
        if not checked:  # A real, valid, unlocked lease takes its place before the open.
            replacement = leased.calls / "replacement.lock"
            os.close(os.open(replacement, _LEASE_FLAGS, 0o600))
            replacement.replace(lease)
        checked.append(info.st_ino)

    monkeypatch.setattr(coordinator, "_lease_file", swap_after_check)
    with pytest.raises(coordinator.InstallationHeldError, match="INSTALLATION_FILE_CHANGED"):
        coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    assert leased.events == ["observe:claude_cli"]  # No probe and no publication for codex.
    assert leased.parents == [lease]
    assert len(checked) == 2  # Prior stat, then the opened descriptor.
    assert checked[0] != checked[1] == lease.stat().st_ino


@pytest.mark.parametrize("cause", ["broken", "raced"])
def test_mediator_failure_without_a_held_lease_still_aborts_every_provider(
    leased: SimpleNamespace, cause: str
) -> None:
    """Only a lease actually held before the probe isolates; other failures stay global."""
    setattr(leased, cause, "claude_cli")
    with pytest.raises(RuntimeError, match="VERSION_MEDIATOR_FAILED"):
        coordinator.coordinate_installed(_release(), generation_mono_ns=0)
    assert leased.events == ["observe:claude_cli"]
    # The busy check never creates a helper lease file of its own.
    assert (leased.calls / "claude_cli.lock").exists() is (cause == "raced")


@pytest.mark.parametrize(
    ("mode", "uid", "nlink"),
    [
        (stat.S_IFREG | 0o644, 0, 1),
        (stat.S_IFREG | 0o400, 0, 1),
        (stat.S_IFLNK | 0o777, 0, 1),
        (stat.S_IFIFO | 0o600, 0, 1),
        (stat.S_IFREG | 0o600, 1000, 1),
        (stat.S_IFREG | 0o600, 0, 2),
        (stat.S_IFREG | 0o600, 0, 0),
    ],
)
def test_provider_lease_custody_is_the_root_helper_lock_rule(
    mode: int, uid: int, nlink: int
) -> None:
    coordinator._lease_file(os.stat_result((stat.S_IFREG | 0o600, 1, 1, 1, 0, 0, 0, 0, 0, 0)))
    with pytest.raises(coordinator.InstallationHeldError, match="CUSTODY_REFUSED"):
        coordinator._lease_file(os.stat_result((mode, 1, 1, nlink, uid, 0, 0, 0, 0, 0)))


def _native_publish(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    value = _projection()
    assert coordinator._publish(value) == target
    info = target.lstat()
    assert info.st_uid == info.st_gid == 0
    assert stat.S_IMODE(info.st_mode) == 0o444
    assert info.st_nlink == 1
    os.utime(target, ns=(0, info.st_mtime_ns))
    before = target.lstat()
    original_write = coordinator._write_all

    def write_and_real_reader(descriptor: int, data: bytes) -> None:
        original_write(descriptor, data)
        pid = os.fork()
        if pid == 0:
            try:
                os.setgroups([])
                os.setgid(1001)
                os.setuid(1001)
                actual = consumer._protected_projection()
                os._exit(0 if actual == coordinator._canonical(value) + b"\n" else 1)
            except (OSError, RuntimeError):
                os._exit(2)
        assert os.waitpid(pid, 0) == (pid, 0)
        after = target.lstat()
        assert after.st_atime_ns > before.st_atime_ns
        assert coordinator._file_identity(before) == coordinator._file_identity(after)

    successor = copy.deepcopy(value)
    successor["published_mono_ns"] = SystemClock().monotonic_ns()
    with patch.context() as scheduled:
        scheduled.setattr(coordinator, "_write_all", write_and_real_reader)
        assert coordinator._publish(successor) == target
    raw = consumer._protected_projection()
    result = consumer.decode_specs(
        raw,
        now_mono_ns=SystemClock().monotonic_ns(),
        boot_id=consumer._boot_id(),
        time_namespace=consumer._time_namespace(),
        max_age_ms=300_000,
    )
    assert result[ProviderId.CODEX_CLI].tree_sha256 == "d" * 64
    assert ProviderId.CLAUDE_CLI not in result
    assert list(root.iterdir()) == [target]
    return ["actual_root_publish_core_reader", "actual_uid1001_atime_only_read_allows_refresh"]


def _native_custody(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    sentinel = root / "sentinel"
    sentinel.write_bytes(coordinator._canonical(_projection()) + b"\n")
    sentinel.chmod(0o444)
    target.symlink_to(sentinel)
    with pytest.raises(consumer.InstallationUnavailableError, match="CUSTODY_REFUSED"):
        consumer._protected_projection()
    target.unlink()
    os.link(sentinel, target)
    with pytest.raises(consumer.InstallationUnavailableError, match="CUSTODY_REFUSED"):
        consumer._protected_projection()
    target.unlink()
    target.write_bytes(sentinel.read_bytes())
    target.chmod(0o400)
    with pytest.raises(coordinator.InstallationHeldError, match="CUSTODY_REFUSED"):
        coordinator._publish(_projection())
    target.chmod(0o444)
    os.chown(target, 1001, 1001, follow_symlinks=False)
    with pytest.raises(consumer.InstallationUnavailableError, match="CUSTODY_REFUSED"):
        consumer._protected_projection()
    with pytest.raises(coordinator.InstallationHeldError, match="CUSTODY_REFUSED"):
        coordinator._publish(_projection())
    assert target.lstat().st_uid == 1001
    return ["actual_symlink_hardlink_mode_foreign_uid_refused"]


def _native_mutation(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    controls = []
    original_read = os.read
    for case in ("content", "mode", "inode"):
        if target.exists():
            target.unlink()
        coordinator._publish(_projection())
        fired = False

        def read_then_change(descriptor: int, count: int, selected: str = case) -> bytes:
            nonlocal fired
            data = original_read(descriptor, count)
            if not fired:
                fired = True
                if selected == "mode":
                    target.chmod(0o400)
                elif selected == "content":
                    target.chmod(0o644)
                    with target.open("ab") as output:
                        output.write(b" ")
                    target.chmod(0o444)
                else:
                    new = root / "replacement"
                    new.write_bytes(target.read_bytes())
                    new.chmod(0o444)
                    new.replace(target)
            return data

        with patch.context() as scheduled:
            scheduled.setattr(os, "read", read_then_change)
            with pytest.raises(consumer.InstallationUnavailableError, match="FILE_CHANGED"):
                consumer._protected_projection()
        assert fired
        controls.append("actual_core_read_" + case + "_mutation_refused")
    original_write = coordinator._write_all

    def write_then_change_target(descriptor: int, data: bytes) -> None:
        original_write(descriptor, data)
        target.chmod(0o400)

    with patch.context() as scheduled:
        scheduled.setattr(coordinator, "_write_all", write_then_change_target)
        with pytest.raises(coordinator.InstallationHeldError, match="TARGET_CHANGED"):
            coordinator._publish(_projection())
    assert stat.S_IMODE(target.lstat().st_mode) == 0o400
    assert list(root.iterdir()) == [target]
    controls.append("actual_publish_target_mode_mutation_refused")
    return controls


def _native_partial(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    value = _projection()
    coordinator._publish(value)
    original = target.read_bytes()
    before = target.lstat()

    def partial(descriptor: int, data: bytes) -> None:
        os.write(descriptor, data[:1])
        raise OSError("synthetic write failure")

    with patch.context() as scheduled:
        scheduled.setattr(coordinator, "_write_all", partial)
        with pytest.raises(OSError, match="synthetic write failure"):
            coordinator._publish(value)
    assert target.read_bytes() == original
    assert coordinator._file_identity(target.lstat()) == coordinator._file_identity(before)
    assert list(root.iterdir()) == [target]
    return ["actual_partial_write_preserves_old_complete_projection"]


def _native_main(case: str) -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimeError("actual Linux root required")
    operations: dict[str, Callable[[Path, pytest.MonkeyPatch], list[str]]] = {
        "publish-refresh": _native_publish,
        "custody": _native_custody,
        "mutation": _native_mutation,
        "partial-write": _native_partial,
    }
    if case not in _ROOT_CASES:
        raise RuntimeError("explicit root projection fixture case required")
    root = Path(tempfile.mkdtemp(prefix="brain-installation-fixture-", dir="/run"))
    root.chmod(0o755)
    passed = removed = False
    controls: list[str] = []
    try:
        with pytest.MonkeyPatch.context() as patch:
            controls = operations[case](root, patch)
        passed = True
    finally:
        try:
            shutil.rmtree(root)
            removed = True
        finally:
            print(  # noqa: T201 -- Explicit synthetic root-native result.
                json.dumps(
                    {
                        "status": "ROOT_INSTALLATION_PASS"
                        if passed and removed
                        else "ROOT_INSTALLATION_FAILED",
                        "case": case,
                        "controls": controls,
                        "fixture_removed": removed,
                        "readonly_shared_mount_proven": False,
                        "P0_proven": False,
                        "provider_executed": False,
                        "production_release_accepted": False,
                    }
                ),
                flush=True,
            )


_CRASH_TEMP_PREFIX = ".providers-"
_CRASH_FIXTURE_PREFIX = "brain-installation-crash-fixture-"
_CRASH_PARENT_MODE = 0o755
_CRASH_PASS = "ROOT_INSTALLATION_CRASH_PASS"
_CRASH_FAIL = "ROOT_INSTALLATION_CRASH_FAILED"
_CRASH_REFUSALS = (coordinator.InstallationHeldError, consumer.InstallationUnavailableError)


def _crash_fixture(root: Path, patch: pytest.MonkeyPatch) -> tuple[Path, object]:
    target = root / "providers.json"
    patch.setattr(coordinator, "PUBLIC_PATH", target)
    patch.setattr(consumer, "PUBLIC_PATH", target)
    return target, _projection()


def _crash_publish(payload: object) -> None:
    coordinator._publish(cast("dict[str, object]", payload))


def _crash_load(target: Path, payload: object) -> None:
    raw = consumer._protected_projection()
    assert raw == coordinator._canonical(payload) + b"\n"
    actual = consumer.decode_specs(
        raw,
        now_mono_ns=SystemClock().monotonic_ns(),
        boot_id=consumer._boot_id(),
        time_namespace=consumer._time_namespace(),
        max_age_ms=300_000,
    )
    assert set(actual) == {ProviderId.CODEX_CLI}
    assert actual[ProviderId.CODEX_CLI].tree_sha256 == "d" * 64
    info = target.lstat()
    assert info.st_uid == info.st_gid == 0
    assert stat.S_IMODE(info.st_mode) == 0o444
    assert info.st_nlink == 1


_CRASH_CASES = ("recover", "unknown-alias", "corrupt")
_CRASH_TIMEOUT_NS = 5_000_000_000
_CRASH_PIPE_CAP = 4096


def _crash_wait(pid: int) -> int:
    clock = SystemClock()
    deadline = clock.monotonic_ns() + _CRASH_TIMEOUT_NS
    while True:
        waited, status = os.waitpid(pid, os.WNOHANG)
        if waited:
            assert waited == pid
            return status
        remaining = deadline - clock.monotonic_ns()
        if remaining <= 0:
            raise RuntimeError("owned crash fixture child reap deadline")
        select.select([], [], [], min(0.01, remaining / 1_000_000_000))


def _crash_snapshot(target: Path) -> dict[str, object]:
    info = target.lstat()
    data = target.read_bytes()
    return {
        "name": target.name,
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": info.st_mode,
        "nlink": info.st_nlink,
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "bytes_hex": data.hex(),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _crash_aliases(target: Path) -> list[Path]:
    return sorted(path for path in target.parent.iterdir() if path != target)


def _crash_child_publish(notice_write: int, gate_read: int, payload: object) -> None:
    real_link = os.link

    def link_and_pause(src: object, dst: object, **kwargs: object) -> None:
        real_link(src, dst, **kwargs)  # type: ignore[arg-type]  # Actual kernel hard link.
        directory = kwargs["dst_dir_fd"]
        assert type(directory) is int
        os.fsync(directory)
        assert os.write(notice_write, b"L") == 1
        os.read(gate_read, 1)  # Parent kills this live process before any unlink/finally.
        os._exit(91)

    try:
        patch = pytest.MonkeyPatch()
        patch.setattr(os, "link", link_and_pause)
        _crash_publish(payload)
        # A future atomic no-replace implementation may expose no link window.
        assert os.write(notice_write, b"S") == 1
        os.read(gate_read, 1)
        os._exit(92)
    except BaseException:  # noqa: BLE001 -- Child must never unwind parent fixture cleanup.
        os._exit(93)


def _crash_kill_publisher(target: Path, payload: object, evidence: dict[str, object]) -> None:
    notice_read, notice_write = os.pipe()
    gate_read, gate_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(notice_read)
        os.close(gate_write)
        _crash_child_publish(notice_write, gate_read, payload)
        os._exit(94)
    os.close(notice_write)
    os.close(gate_read)
    reaped = False
    try:
        ready, _, _ = select.select([notice_read], [], [], _CRASH_TIMEOUT_NS / 1_000_000_000)
        assert ready == [notice_read]
        event = os.read(notice_read, 1)
        assert event in {b"L", b"S"}
        os.kill(pid, signal.SIGKILL)
        status = _crash_wait(pid)
        reaped = True
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == int(signal.SIGKILL)
        evidence.update(
            {"fault_event": event.decode("ascii"), "killed_pid": pid, "kill_wait_status": status}
        )
    finally:
        try:
            if not reaped:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                _crash_wait(pid)
        finally:
            os.close(notice_read)
            os.close(gate_write)
    aliases = _crash_aliases(target)
    target_info = target.lstat()
    assert target_info.st_uid == target_info.st_gid == 0
    assert stat.S_IMODE(target_info.st_mode) == 0o444
    if evidence["fault_event"] == "L":
        assert len(aliases) == 1
        temporary_info = aliases[0].lstat()
        assert (target_info.st_dev, target_info.st_ino) == (
            temporary_info.st_dev,
            temporary_info.st_ino,
        )
        assert target_info.st_nlink == temporary_info.st_nlink == 2
        assert aliases[0].name.startswith(_CRASH_TEMP_PREFIX)
        evidence["linked_temporary"] = _crash_snapshot(aliases[0])
    else:
        assert not aliases
        assert target_info.st_nlink == 1
    evidence["after_kill_target"] = _crash_snapshot(target)


def _crash_restart(
    target: Path, payload: object, evidence: dict[str, object]
) -> tuple[int, dict[str, object]]:
    reader, writer = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(reader)
        result: dict[str, object]
        try:
            _crash_publish(payload)
            _crash_load(target, payload)
            result = {"outcome": "COMPLETE"}
            code = 0
        except _CRASH_REFUSALS as exc:
            result = {"outcome": "HELD", "code": str(exc)}
            code = 78
        except BaseException:  # noqa: BLE001 -- Fixed child failure, no native/foreign error leak.
            result = {"outcome": "FAILED", "code": "UNEXPECTED_CHILD_FAILURE"}
            code = 79
        raw = json.dumps(result, sort_keys=True).encode("ascii")
        if os.write(writer, raw) != len(raw):
            os._exit(80)
        os._exit(code)
    os.close(writer)
    reaped = False
    try:
        status = _crash_wait(pid)
        reaped = True
        raw = os.read(reader, _CRASH_PIPE_CAP + 1)
        assert 0 < len(raw) <= _CRASH_PIPE_CAP
        result = json.loads(raw)
        assert type(result) is dict
        evidence.update(
            {"restart_pid": pid, "restart_wait_status": status, "restart_result": result}
        )
        return status, result
    finally:
        try:
            if not reaped:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                _crash_wait(pid)
        finally:
            os.close(reader)


def _crash_control(target: Path, payload: object, case: str, evidence: dict[str, object]) -> None:
    _crash_kill_publisher(target, payload, evidence)
    if case == "unknown-alias":
        os.link(target, target.parent / "unknown-owner-alias")
    elif case == "corrupt":
        target.chmod(0o644)
        target.write_bytes(b"synthetic corrupt publication\n")
        target.chmod(0o444)
    before = [_crash_snapshot(path) for path in sorted(target.parent.iterdir())]
    evidence["before_restart"] = before
    status, result = _crash_restart(target, payload, evidence)
    after = [_crash_snapshot(path) for path in sorted(target.parent.iterdir())]
    evidence["after_restart"] = after
    assert os.WIFEXITED(status)
    if case == "recover":
        # Positive restart oracle; the old publisher's refusal is an actual RED.
        assert os.WEXITSTATUS(status) == 0
        assert result == {"outcome": "COMPLETE"}
        assert target.lstat().st_nlink == 1
        assert not _crash_aliases(target)
        _crash_load(target, payload)
    else:
        assert os.WEXITSTATUS(status) == 78
        assert result["outcome"] == "HELD"
        assert after == before  # Unknown aliases/corrupt bytes must never be silently deleted.


def _crash_main(case: str) -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimeError("actual Linux root required for publication crash fixture")
    if case not in _CRASH_CASES:
        raise RuntimeError("explicit publication crash fixture case required")
    root = Path(tempfile.mkdtemp(prefix=_CRASH_FIXTURE_PREFIX, dir="/run"))
    root.chmod(_CRASH_PARENT_MODE)
    evidence: dict[str, object] = {}
    passed = removed = False
    try:
        with pytest.MonkeyPatch.context() as patch:
            target, payload = _crash_fixture(root, patch)
            _crash_control(target, payload, case, evidence)
        passed = True
    finally:
        try:
            shutil.rmtree(root)
            removed = True
        finally:
            print(  # noqa: T201 -- Actual killed publisher/restart fixture result.
                json.dumps(
                    {
                        "status": _CRASH_PASS if passed and removed else _CRASH_FAIL,
                        "case": case,
                        "controls": ["actual_kill_after_publish_" + case],
                        "evidence": evidence,
                        "fixture_removed": removed,
                        "provider_executed": False,
                        "production_release_accepted": False,
                        "readonly_shared_mount_proven": False,
                        "P0_proven": False,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--root-native-installation-crash":
        _crash_main(sys.argv[2])
    else:
        if len(sys.argv) != 3 or sys.argv[1] != "--root-native-installation":
            raise RuntimeError("explicit --root-native-installation <case> required")
        _native_main(sys.argv[2])
