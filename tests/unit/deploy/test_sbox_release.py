"""Linux controls for real peer custody and no-effects activation refusal.

No control here substitutes DATA for actual Root/1010/1012 health or confirms a slot.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import ast
import errno
import fcntl
import hashlib
import json
import os
import signal
import socket
import ssl
import struct
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import safebox_web as web_owner
from deploy.router import sbox_release as owner
from deploy.router import supervisor as native_supervisor
from deploy.router import supervisor_image as image_owner
from deploy.router.supervisor import NativeClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Callable

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def cleanup_handlers(fault: str, restored: list[int]) -> Callable[[int, object], signal.Handlers]:
    def handler(number: int, previous: object) -> signal.Handlers:
        if not callable(previous):
            restored.append(number)
            if fault in {"signals", "combined"} and number == signal.SIGTERM:
                raise OSError("public signal retirement failure")
        elif fault == "combined":
            previous(signal.SIGTERM, None)
        return signal.SIG_DFL

    return handler


@pytest.mark.parametrize("fault", ["activation", "keys", "signals", "combined"])
def test_data_activation_primary_survives_each_cleanup_failure_and_all_handlers_restore(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Declared lifecycle/UID DATA only; no child or actual Root role is created."""
    primary = ValueError("public first activation failure")
    activation_error = OSError("public activation retirement failure")
    expected = activation_error if fault == "combined" else primary
    restored: list[int] = []
    retired: list[str] = []
    keys = native_supervisor.KeyPayload(bytearray(b"public lifecycle DATA"))
    original_close = native_supervisor.KeyPayload.close
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    def close_keys(value: native_supervisor.KeyPayload) -> None:
        original_close(value)
        retired.append("keys")
        if fault in {"keys", "combined"}:
            raise OSError("public key retirement failure")

    class FailedActivation:
        command: tuple[str, ...] = ()
        fds: tuple[int, ...] = ()
        metadata: tuple[int, int, int] | None = None
        restart_requested = False

        def prepare(self) -> None:
            if fault != "combined":
                raise primary

        def request_stop(self) -> None:
            pass

        def retirement_deadline(self, now: int) -> int:
            return now + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS

        def tick(self, now: int, pid: int, start: int, pidfd: int | None) -> None:
            del now, pid, start, pidfd
            pytest.fail("failed preparation must never reach a child tick")

        def close(self, deadline: int) -> None:
            del deadline
            retired.append("activation")
            if fault in {"activation", "combined"}:
                raise activation_error

    monkeypatch.setattr(native_supervisor.KeyPayload, "close", close_keys)
    monkeypatch.setattr(signal, "signal", cleanup_handlers(fault, restored))
    with pytest.raises(
        type(expected), match=r"public (first activation|activation retirement) failure"
    ) as caught:
        native_supervisor.run_sbox_bootstrap(keys, activation=FailedActivation())
    assert caught.value is expected
    assert retired == ["activation", "keys"]
    assert restored == [signal.SIGTERM, signal.SIGINT, signal.SIGHUP]
    assert keys._closed
    assert not keys._payload
    expected_note = {
        "activation": "SBOX_ACTIVATION_RETIREMENT_FAILED",
        "keys": "SBOX_KEY_RETIREMENT_FAILED",
        "signals": "SBOX_SIGNAL_RETIREMENT_FAILED",
        "combined": "SBOX_KEY_RETIREMENT_FAILED",
    }[fault]
    assert expected_note in caught.value.__notes__
    if fault == "combined":
        assert "SBOX_SIGNAL_RETIREMENT_FAILED" in caught.value.__notes__


def kernel() -> SimpleNamespace:
    return SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns))


def prior_proc_data(census: str, process: int) -> bytes:
    if census == "unreadable":
        raise OSError(errno.EIO, "public proc-view IO refusal")
    if census == "malformed":
        return b"malformed external proc DATA\n"
    group = process if census == "group" else 22222
    session = process if census == "session" else 33333
    fields = ["S", "1", str(group), str(session), *(["0"] * 16)]
    fields[19] = "7"
    return ("12345 (public DATA) " + " ".join(fields) + "\n").encode("ascii")


def prior_leader_data(pid: int, process: int, observation: str) -> tuple[int, int, int, int]:
    assert pid == process
    if observation == "io":
        raise OSError(errno.EIO, "public prior-owner IO refusal")
    if observation == "denied":
        raise PermissionError(errno.EACCES, "public prior-owner access refusal")
    if observation == "malformed":
        return native_supervisor._proc_decode_record(pid, b"malformed external proc DATA\n")
    if observation == "reused":
        return 1, 22222, 33333, 4
    if observation == "live":
        return 1, process, process, 3
    raise ProcessLookupError(errno.ESRCH, "public absent prior leader DATA")


def prior_owner_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    observation: str = "absent",
    census: str = "empty",
    owner_name: str = "JOB_OWNER",
) -> tuple[owner.Activation, dict[str, object], list[str]]:
    """Explicit persisted-record/proc-view DATA; it never admits a native Root role."""
    seen: list[str] = []
    process = 11111
    proc = tmp_path / "proc"
    proc.mkdir()
    if census != "empty":
        (proc / "12345").mkdir()

    class View:
        def __init__(self) -> None:
            self.fd = os.open(proc, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            seen.append("census-open")

        def _read(self, path: str, limit: int) -> tuple[bytes, tuple[int, ...]]:
            assert path == "12345/stat"
            assert limit == 1024
            return prior_proc_data(census, process), ()

        def check(self) -> None:
            seen.append("census-check")

        def close(self) -> None:
            os.close(self.fd)
            seen.append("census-close")

    def observe(pid: int) -> tuple[int, int, int, int]:
        seen.append("leader")
        return prior_leader_data(pid, process, observation)

    observed_kernel = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns),
        SupervisorError=native_supervisor.SupervisorError,
        _proc_group_record=observe,
        _ProcCensus=View,
        _proc_decode_record=native_supervisor._proc_decode_record,
        CONTROL_LIMIT=native_supervisor.CONTROL_LIMIT,
    )
    transaction = owner.Activation(
        observed_kernel,
        owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4)),
    )
    prior: dict[str, object] = {
        "format": "trader.sbox.job-owner.v1"
        if owner_name == "JOB_OWNER"
        else "trader.sbox.start-owner.v1",
        "root_pid": os.getpid(),
        "child_pid": process,
        "child_start_ticks": 3,
        "boot_id": transaction.boot,
    }
    if owner_name == "STARTUP_OWNER":
        prior["sv"] = "b" * 40

    def read(path: Path, maximum: int, mode: int = 0o444) -> bytes:
        assert maximum == 65536
        assert mode == 0o400
        if path.name == owner_name:
            return owner._canonical(prior)
        raise FileNotFoundError(errno.ENOENT, "public absent owner record DATA")

    monkeypatch.setattr(owner, "_read", read)
    return transaction, prior, seen


@pytest.mark.parametrize("observation", ["io", "denied", "malformed", "live"])
def test_data_unknown_or_live_prior_owner_never_becomes_proven_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, observation: str
) -> None:
    transaction, _, _ = prior_owner_data(tmp_path, monkeypatch, observation=observation)
    with pytest.raises(
        owner.SboxReleaseError, match="SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED"
    ):
        transaction._check_prior_owners()
    assert transaction.lock == -1
    assert transaction.state == {}
    assert transaction.jobs == []


@pytest.mark.parametrize("observation", ["absent", "reused"])
def test_data_prior_leader_absence_needs_an_empty_complete_group_and_session_view(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, observation: str
) -> None:
    transaction, _, seen = prior_owner_data(tmp_path, monkeypatch, observation=observation)
    transaction._check_prior_owners()
    assert seen[0] == "leader"
    assert seen.count("census-open") == seen.count("census-close")


@pytest.mark.parametrize("census", ["group", "session", "unreadable", "malformed"])
def test_data_remaining_group_session_or_unknown_proc_view_cannot_be_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, census: str
) -> None:
    transaction, _, _ = prior_owner_data(tmp_path, monkeypatch, census=census)
    with pytest.raises(
        owner.SboxReleaseError, match="SBOX_ACTIVATION_PRIOR_CHILD_RETIREMENT_UNCONFIRMED"
    ):
        transaction._check_prior_owners()


@pytest.mark.parametrize(
    ("owner_name", "fault"),
    [
        ("JOB_OWNER", "missing-boot"),
        ("JOB_OWNER", "malformed-boot"),
        ("JOB_OWNER", "wrong-boot-type"),
        ("JOB_OWNER", "wrong-format"),
        ("JOB_OWNER", "missing-root"),
        ("JOB_OWNER", "extra"),
        ("JOB_OWNER", "boolean-pid"),
        ("JOB_OWNER", "negative-birth"),
        ("STARTUP_OWNER", "wrong-sv"),
    ],
)
def test_data_prior_owner_grammar_is_checked_before_any_obsolescence_or_proc_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_name: str, fault: str
) -> None:
    transaction, prior, seen = prior_owner_data(tmp_path, monkeypatch, owner_name=owner_name)
    if fault == "missing-boot":
        prior.pop("boot_id")
    elif fault == "malformed-boot":
        prior["boot_id"] = "not-a-native-boot-id"
    elif fault == "wrong-boot-type":
        prior["boot_id"] = 7
    elif fault == "wrong-format":
        prior["format"] = "unknown-format"
    elif fault == "missing-root":
        prior.pop("root_pid")
    elif fault == "extra":
        prior["extra"] = "unrecognized"
    elif fault == "boolean-pid":
        prior["child_pid"] = True
    elif fault == "negative-birth":
        prior["child_start_ticks"] = -1
    else:
        prior["sv"] = "not-an-installed-slot"
    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_OWNER_RECORD_REFUSED"):
        transaction._check_prior_owners()
    assert seen == []


def test_data_valid_different_boot_owner_is_obsolete_without_adopting_its_pid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transaction, prior, seen = prior_owner_data(tmp_path, monkeypatch)
    prior["boot_id"] = "00000000-0000-0000-0000-000000000001"
    assert prior["boot_id"] != transaction.boot
    transaction._check_prior_owners()
    assert seen == []


@pytest.mark.parametrize("retired", [False, True])
def test_data_partial_fork_group_stays_owned_until_its_retirement_is_proven(
    retired: bool,
) -> None:
    """An actual helper-group object with declared fork/reap IO DATA, not a live child."""
    group = native_supervisor._HelperGroup()
    primary = ValueError("public partial-fork failure")
    reaps: list[object] = []

    def failed_fork(*_args: object, **kwargs: object) -> None:
        assert kwargs["helper_group"] is group
        group.pid, group.start = 12345, 7
        raise primary

    def reap(*_args: object) -> None:
        reaps.append(group)
        if not retired:
            raise OSError(errno.EIO, "public uncertain native retirement DATA")
        group.pid = None

    observed_kernel = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns),
        _HelperGroup=lambda: group,
        _fork_exec=failed_fork,
        _sbox_group_reap=reap,
    )
    transaction = owner.Activation(
        observed_kernel, owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4))
    )
    with pytest.raises(ValueError, match="public partial-fork failure") as caught:
        owner._owned_job(
            observed_kernel,
            ("/public-unused-DATA",),
            NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS,
            FUNCTIONAL_JOURNAL_WAIT_MS,
            owner=transaction,
        )
    assert caught.value is primary
    assert reaps == [group]
    assert bool(transaction.jobs) is not retired
    if not retired:
        with pytest.raises(
            owner.SboxReleaseError, match="SBOX_ACTIVATION_JOB_RETIREMENT_UNCONFIRMED"
        ):
            transaction.close(NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS)


@pytest.mark.parametrize("fault", ["expired", "cancelled"])
def test_data_owned_job_refuses_before_fork_when_its_own_budget_or_stop_has_ended(
    fault: str,
) -> None:
    """Declared fork boundary DATA; no actual helper or native Root role is created."""
    group = native_supervisor._HelperGroup()
    effects: list[str] = []

    def forbidden_fork(*_args: object, **_kwargs: object) -> None:
        effects.append("fork")
        raise RuntimeError("public forbidden fork effect")

    observed_kernel = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns),
        _HelperGroup=lambda: group,
        _fork_exec=forbidden_fork,
    )
    transaction = owner.Activation(
        observed_kernel, owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4))
    )
    deadline = NativeClock.mono_ns() + (
        -1 if fault == "expired" else FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS
    )
    expected = (
        "SBOX_ACTIVATION_CHILD_DEADLINE" if fault == "expired" else "SBOX_ACTIVATION_CANCELLED"
    )
    with pytest.raises(owner.SboxReleaseError, match=expected):
        owner._owned_job(
            observed_kernel,
            ("/public-unused-DATA",),
            deadline,
            FUNCTIONAL_JOURNAL_WAIT_MS,
            owner=transaction,
            cancelled=lambda: fault == "cancelled",
        )
    assert effects == []
    assert transaction.jobs == []


def test_data_partial_web_fork_remains_reachable_from_activation_after_uncertain_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real owned loopback descriptors; explicit UID/child/TLS metadata DATA only."""
    group = native_supervisor._HelperGroup()
    primary = ValueError("public partial-web-fork failure")
    reader, writer = os.pipe2(os.O_CLOEXEC)
    public = os.memfd_create("public-TLS-metadata-DATA", os.MFD_CLOEXEC)

    def failed_fork(*_args: object, **kwargs: object) -> None:
        assert kwargs["helper_group"] is group
        group.pid, group.start = 12345, 7
        raise primary

    def uncertain_reap(*_args: object) -> None:
        raise OSError(errno.EIO, "public uncertain web retirement DATA")

    observed_kernel = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns),
        _HelperGroup=lambda: group,
        _fork_exec=failed_fork,
        _sbox_group_reap=uncertain_reap,
        _proc_group_record=lambda _pid: (1, 23456, 23456, 8),
    )
    transaction = owner.Activation(
        observed_kernel, owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4))
    )
    transaction.sv = "b" * 40
    transaction.setup_only = False
    transaction.owner_written = transaction.web_prepared = True
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(web_owner, "ADDRESS", ("127.0.0.1", 0))
    monkeypatch.setattr(web_owner, "_interpreter", lambda _path: None)
    monkeypatch.setattr(web_owner, "_client", lambda _tls: (ssl.create_default_context(), "1" * 64))

    def held_key(_path: Path, *, private: bool) -> int:
        assert private
        return os.dup(public)

    monkeypatch.setattr(web_owner, "_held", held_key)
    monkeypatch.setattr(owner, "_module", lambda _name: web_owner)
    try:
        with pytest.raises(ValueError, match="public partial-web-fork failure") as caught:
            transaction.tick(NativeClock.mono_ns(), 23456, 8, reader)
        assert caught.value is primary
        assert transaction.web is not None
        assert group.pid == 12345
        with pytest.raises(BaseExceptionGroup, match="SBOX_WEB_RETIREMENT_UNCONFIRMED"):
            transaction.close(NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS)
        assert transaction.web is not None
    finally:
        for descriptor in (reader, writer, public):
            os.close(descriptor)


def test_actual_same_uid_socket_path_replacement_cannot_report_local_listener_health(
    tmp_path: Path,
) -> None:
    from tests.safebox.gate.fakes import BOOT_A, Events, FakeClock  # noqa: PLC0415 -- Reuse the existing ordinary-UID listener component rig.

    from trader_safebox.gate.journal import Journal  # noqa: PLC0415 -- The real journal, no Root role or financial admission.
    from trader_safebox.gate.server import (  # noqa: PLC0415 -- Actual AF_UNIX owner, not mocked listener metadata.
        Listener,
        ServerError,
        UnreachableVenues,
        protect,
    )

    where = tmp_path / "web.sock"
    renamed = tmp_path / "original.sock"
    clock = FakeClock()
    listener = Listener(
        "web.sock",
        str(where),
        handler=lambda _lease: pytest.fail("this path-identity control sends no request"),
        events=Events(),
        clock=clock,
    )
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    journal = Journal(journal_path, boot_id=BOOT_A, clock=clock)
    listener.start(protect(journal, UnreachableVenues()))
    replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        first = listener.local_health()
        assert first["path_inode"] == where.lstat().st_ino
        where.rename(renamed)
        replacement.bind(str(where))
        replacement.listen(1)
        assert where.lstat().st_uid == renamed.lstat().st_uid == os.geteuid()
        assert where.lstat().st_ino != first["path_inode"]
        with pytest.raises(ServerError, match="local listener identity differs"):
            listener.local_health()
    finally:
        replacement.close()
        if where.is_socket():
            where.unlink()  # This test owns the replacement socket; the production owner does not.
        listener.stop()
        if renamed.is_socket():
            renamed.unlink()


def test_image_pin_matches_the_actual_current_shipped_kernel_bytes() -> None:
    """Real IMAGE artifact integrity; no native Root or in-process code authenticity claim."""
    root = Path(__file__).resolve().parents[3]
    assert (
        hashlib.sha256((root / "deploy/router/supervisor.py").read_bytes()).hexdigest()
        == image_owner.KERNEL_SHA
    )


def test_actual_stop_preserves_a_live_same_uid_replacement_socket(tmp_path: Path) -> None:
    from tests.safebox.gate.fakes import BOOT_A, Events, FakeClock  # noqa: PLC0415 -- Same original ordinary-UID listener rig.

    from trader_safebox.gate.journal import Journal  # noqa: PLC0415 -- Actual local journal before protected bind.
    from trader_safebox.gate.server import (  # noqa: PLC0415 -- Actual owner/AF_UNIX effects, no native Root claim.
        Listener,
        ListenerRetirementError,
        ServerError,
        UnreachableVenues,
        protect,
    )

    where, renamed = tmp_path / "web.sock", tmp_path / "original.sock"
    clock = FakeClock()
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    journal = Journal(journal_path, boot_id=BOOT_A, clock=clock)
    listener = Listener(
        "web.sock",
        str(where),
        handler=lambda _lease: pytest.fail("this cleanup control sends no original request"),
        events=Events(),
        clock=clock,
    )
    listener.start(protect(journal, UnreachableVenues()))
    replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        where.rename(renamed)
        replacement.bind(str(where))
        replacement.listen(1)
        replacement.settimeout(WAIT)
        identity = where.lstat()
        with pytest.raises(ListenerRetirementError) as retirement:
            listener.stop()
        assert len(retirement.value.exceptions) == 1
        cause = retirement.value.exceptions[0]
        assert isinstance(cause, ServerError)
        assert str(cause) == "local listener path replacement retained"
        assert where.exists()
        assert (where.lstat().st_dev, where.lstat().st_ino) == (identity.st_dev, identity.st_ino)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(WAIT)
            client.connect(str(where))
            connection, _ = replacement.accept()
            with connection:
                connection.sendall(b"public replacement still serves")
                assert client.recv(64) == b"public replacement still serves"
    finally:
        replacement.close()
        if where.is_socket():
            where.unlink()  # The test owns this replacement; original Listener never does.
        listener.stop()
        if renamed.is_socket():
            renamed.unlink()


@pytest.mark.parametrize("fault", ["expired", "cancelled"])
def test_data_web_birth_rechecks_stop_and_deadline_after_its_real_bind(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Real owned loopback bind; declared UID/peer/clock/fork DATA, no Root admission."""
    group = native_supervisor._HelperGroup()
    current = [NativeClock.mono_ns()]
    effects: list[str] = []
    reader, writer = os.pipe2(os.O_CLOEXEC)
    public = os.memfd_create("public-web-birth-DATA", os.MFD_CLOEXEC)
    transaction: owner.Activation

    def after_bind() -> native_supervisor._HelperGroup:
        if fault == "expired":
            current[0] += FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS
        else:
            transaction.request_stop()
        return group

    def forbidden_fork(*_args: object, **_kwargs: object) -> None:
        effects.append("fork")
        raise RuntimeError("public forbidden web fork effect")

    observed_kernel = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=lambda: current[0]),
        _HelperGroup=after_bind,
        _fork_exec=forbidden_fork,
        _proc_group_record=lambda _pid: (1, 23456, 23456, 8),
    )
    transaction = owner.Activation(
        observed_kernel, owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4))
    )
    transaction.sv = "b" * 40
    transaction.setup_only = False
    transaction.owner_written = transaction.web_prepared = True

    def held_key(_path: Path, *, private: bool) -> int:
        assert private
        return os.dup(public)

    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(web_owner, "ADDRESS", ("127.0.0.1", 0))
    monkeypatch.setattr(web_owner, "_interpreter", lambda _path: None)
    monkeypatch.setattr(web_owner, "_client", lambda _tls: (ssl.create_default_context(), "1" * 64))
    monkeypatch.setattr(web_owner, "_held", held_key)
    monkeypatch.setattr(owner, "_module", lambda _name: web_owner)
    expected = "SBOX_WEB_START_DEADLINE" if fault == "expired" else "SBOX_WEB_CANCELLED"
    try:
        with pytest.raises(web_owner.WebHeld, match=expected):
            transaction.tick(current[0], 23456, 8, reader)
        assert effects == []
        assert transaction.web is not None
        transaction.close(current[0] + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS)
    finally:
        for descriptor in (reader, writer, public):
            os.close(descriptor)


def close_first_data_fd(descriptor: int, attempted: list[int], closed: set[int]) -> None:
    attempted.append(descriptor)
    os.close(descriptor)
    closed.add(descriptor)
    if len(attempted) == 1:
        raise OSError(errno.EIO, "public close uncertainty after actual close")


def test_data_eligibility_metadata_cleanup_preserves_primary_and_all_real_fds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual owned descriptors; explicit module/eligibility-error DATA, no Root proof."""
    transaction = owner.Activation(kernel(), None)
    descriptors = tuple(
        os.memfd_create("public-eligibility-DATA", os.MFD_CLOEXEC) for _ in range(3)
    )
    attempted: list[int] = []
    closed: set[int] = set()
    primary = TypeError("public original eligibility failure")

    def close(descriptor: int) -> None:
        close_first_data_fd(descriptor, attempted, closed)

    def interrupted_timing(_cls: type[owner.Timing]) -> owner.Timing:
        raise primary

    setup = SimpleNamespace(TlsFiles=lambda: None, validate_setup=lambda _tls: None)
    state = SimpleNamespace(open_init_metadata=lambda: descriptors)
    monkeypatch.setattr(owner, "_module", lambda name: setup if name == "safebox_web" else state)
    monkeypatch.setattr(owner.Timing, "production", classmethod(interrupted_timing))
    monkeypatch.setattr(owner, "os", SimpleNamespace(close=close))
    try:
        with pytest.raises(TypeError, match="public original eligibility failure") as caught:
            transaction._eligible()
        assert caught.value is primary
        assert attempted == list(descriptors)
        assert "SBOX_ACTIVATION_METADATA_RETIREMENT_FAILED" in primary.__notes__
    finally:
        for descriptor in descriptors:
            if descriptor not in closed:
                os.close(descriptor)


@pytest.mark.parametrize("phase", ["request", "publication"])
def test_data_export_cleanup_preserves_primary_and_attempts_all_real_fds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    """Actual local read-only/public memfds; explicit prior-stage/publisher DATA only."""
    transaction = owner.Activation(kernel(), owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4)))
    transaction.sv = "b" * 40
    folder = tmp_path / transaction.sv
    folder.mkdir()
    for path in (tmp_path / "STATE", folder / "release.tar", folder / "MANIFEST.toml"):
        path.write_bytes(b"public export boundary DATA")
    vault = tmp_path / "vault.tv1"
    vault.write_bytes(b"public stat DATA")
    vault_stat = vault.stat()
    original_stat = Path.stat
    owned: list[int] = []
    attempted: list[int] = []
    closed: set[int] = set()
    primary = TypeError("public original export failure")

    def source_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if str(path) == "/data/sb/state/vault.tv1":
            return vault_stat
        return original_stat(path, follow_symlinks=follow_symlinks)

    def opened(path: Path, flags: int) -> int:
        descriptor = os.open(path, flags)
        owned.append(descriptor)
        return descriptor

    def public_fd(name: str, flags: int) -> int:
        descriptor = os.memfd_create(name, flags)
        owned.append(descriptor)
        return descriptor

    def close(descriptor: int) -> None:
        close_first_data_fd(descriptor, attempted, closed)

    def request(*_args: object, **_kwargs: object) -> dict[str, object]:
        if phase == "request":
            raise primary
        return {"approval_sha256": "public", "statement": "public export DATA"}

    def publication(*_args: object, **_kwargs: object) -> None:
        raise primary

    monkeypatch.setattr(owner, "ROOT", tmp_path)
    monkeypatch.setattr(Path, "stat", source_stat)
    monkeypatch.setattr(owner, "_request", request)
    monkeypatch.setattr(owner, "_owned_job", publication)
    monkeypatch.setattr(
        owner,
        "os",
        SimpleNamespace(
            open=opened,
            close=close,
            memfd_create=public_fd,
            write=os.write,
            O_RDONLY=os.O_RDONLY,
            O_NOFOLLOW=os.O_NOFOLLOW,
            O_CLOEXEC=os.O_CLOEXEC,
            MFD_CLOEXEC=os.MFD_CLOEXEC,
            MFD_ALLOW_SEALING=os.MFD_ALLOW_SEALING,
        ),
    )
    try:
        with pytest.raises(TypeError, match="public original export failure") as caught:
            transaction._export_current(23456, {"approval_sha256": "public"})
        assert caught.value is primary
        expected = owned if phase == "request" else [owned[-1], *owned[:-1]]
        assert attempted == expected
        assert "SBOX_ACTIVATION_EXPORT_RETIREMENT_FAILED" in primary.__notes__
    finally:
        for descriptor in owned:
            if descriptor not in closed:
                os.close(descriptor)


def test_unqualified_production_timing_cannot_start_or_modify_state(tmp_path: Path) -> None:
    before = list(tmp_path.iterdir())
    transaction = owner.prepare(kernel())
    assert transaction.setup_only
    assert transaction.metadata is None
    assert transaction.state == {}
    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_TIMING_UNQUALIFIED"):
        owner.Timing.production()
    assert list(tmp_path.iterdir()) == before


def test_actual_non_root_process_cannot_prepare_or_create_state(tmp_path: Path) -> None:
    if os.getresuid() == (0, 0, 0):
        pytest.skip("This negative control requires an actual non-Root Linux process")
    transaction = owner.prepare(kernel(), timing=owner.Timing(1, 1, 1, 1))
    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_ROOT_REQUIRED"):
        transaction.prepare()
    assert transaction.lock == -1
    assert transaction.jobs == []
    assert not transaction.confirmed
    assert not transaction.exported
    assert list(tmp_path.iterdir()) == []


def test_actual_wrong_unix_peer_gets_no_request_or_public_descriptors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.getresuid() == (1010, 1010, 1010):
        pytest.skip("This negative control needs an actual peer with a UID other than 1010")
    address = tmp_path / "root.sock"
    monkeypatch.setattr(owner, "CONTROL", address)
    descriptor = os.memfd_create("unexported-public-data", os.MFD_CLOEXEC)
    os.write(descriptor, b"public-only DATA")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(address))
            listener.listen(1)
            listener.settimeout(WAIT)
            with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_PEER_REFUSED"):
                owner._request(
                    "release.export",
                    {},
                    os.getpid(),
                    NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS,
                    kernel(),
                    (descriptor,),
                )
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(WAIT)
                data, ancillary, _, _ = connection.recvmsg(64, socket.CMSG_SPACE(12))
                assert data == b""
                assert ancillary == []
            assert fcntl.fcntl(descriptor, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
            assert os.pread(descriptor, 64, 0) == b"public-only DATA"
    finally:
        os.close(descriptor)


def test_expired_exchange_has_no_connection_or_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = tmp_path / "root.sock"
    monkeypatch.setattr(owner, "CONTROL", address)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        listener.listen(1)
        listener.setblocking(False)  # noqa: FBT003 -- Native socket API.
        with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_EXCHANGE_DEADLINE"):
            owner._request("release.health", {}, os.getpid(), NativeClock.mono_ns(), kernel())
        with pytest.raises(BlockingIOError):
            listener.accept()


def test_cancelled_exchange_has_no_connection_or_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = tmp_path / "root.sock"
    monkeypatch.setattr(owner, "CONTROL", address)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        listener.listen(1)
        listener.setblocking(False)  # noqa: FBT003 -- Native socket API.
        with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_CANCELLED"):
            owner._request(
                "release.health",
                {},
                os.getpid(),
                NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS,
                kernel(),
                cancelled=lambda: True,
            )
        with pytest.raises(BlockingIOError):
            listener.accept()


def test_held_source_open_never_follows_a_real_symlink(tmp_path: Path) -> None:
    actual = tmp_path / "actual"
    actual.write_bytes(b"public-only DATA")
    linked = tmp_path / "linked"
    linked.symlink_to(actual)
    with pytest.raises(OSError, match=r"\[Errno 40\]"):
        owner._read(linked, 64)
    assert actual.read_bytes() == b"public-only DATA"


@pytest.mark.parametrize(
    "raw",
    [
        b'{"confirmed":null,"pending":null,"previous":null,"tries":true}\n',
        b'{"confirmed":null,"pending":null,"previous":null,"tries":-1}\n',
        b'{"confirmed":null,"pending":null,"previous":null,"tries":0,"tries":0}\n',
        b'{"confirmed":null,"pending":null,"previous":null,"tries":0.0}\n',
    ],
)
def test_persisted_state_does_not_accept_boolean_float_duplicate_or_negative_tries(
    raw: bytes,
) -> None:
    with pytest.raises(owner.SboxReleaseError):
        owner._state(raw)


class DeadlinePeerData:
    """A real local socket with explicitly declared peer DATA, never UID1010 proof."""

    def __init__(
        self,
        original_socket: type[socket.socket],
        window: str,
        trigger: Callable[[], None],
        timeouts: list[float],
    ) -> None:
        self.raw = original_socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.window, self.trigger, self.timeouts = window, trigger, timeouts

    def settimeout(self, value: float) -> None:
        self.timeouts.append(value)
        self.raw.settimeout(value)

    def connect(self, path: str) -> None:
        self.raw.connect(path)

    def getsockopt(self, level: int, option: int, size: int) -> bytes:
        assert (level, option, size) == (
            socket.SOL_SOCKET,
            socket.SO_PEERCRED,
            struct.calcsize("3i"),
        )
        if self.window.startswith("connect-"):
            self.trigger()
        return struct.pack("3i", os.getpid(), owner.SBOX_UID, owner.SBOX_UID)

    def sendmsg(self, buffers: list[bytes], ancillary: list[tuple[int, int, bytes]]) -> int:
        count = self.raw.sendmsg(buffers, ancillary)
        if self.window == "first-rights":
            self.trigger()
        return count

    def sendall(self, value: bytes) -> None:
        self.raw.sendall(value)

    def recv(self, maximum: int) -> bytes:
        return self.raw.recv(maximum)

    def close(self) -> None:
        self.raw.close()


def receive_request_data(
    listener: socket.socket,
    received: bytearray,
    rights: list[int],
    errors: list[BaseException],
) -> None:
    try:
        connection, _ = listener.accept()
        with connection:
            connection.settimeout(WAIT)
            while len(received) <= 1024:
                chunk, ancillary, _, _ = connection.recvmsg(
                    256, socket.CMSG_SPACE(12), socket.MSG_CMSG_CLOEXEC
                )
                for level, kind, payload in ancillary:
                    assert (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
                    for (held,) in struct.iter_unpack("i", payload):
                        rights.append(held)
                        os.close(held)
                if not chunk:
                    break
                received.extend(chunk)
                if len(received) >= 4 and len(received) == 4 + int.from_bytes(received[:4], "big"):
                    body = json.dumps(
                        {"v": 1, "verb": "release.health", "payload": {"seen": 1}},
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("ascii")
                    connection.sendall(len(body).to_bytes(4, "big") + body)
                    break
    except BaseException as error:  # noqa: BLE001 -- Join and expose every test-thread failure.
        errors.append(error)


def assert_wire_data(window: str, fault: str, received: bytearray, rights: list[int]) -> None:
    if fault == "normal":
        assert len(received) > 4
        assert len(rights) == (0 if window == "connect-plain" else 1)
    elif window == "first-rights":
        assert len(received) == 1
        assert len(rights) == 1
    else:
        assert not received
        assert not rights


@pytest.mark.parametrize(
    ("window", "fault"),
    [
        ("connect-plain", "expired"),
        ("connect-rights", "expired"),
        ("first-rights", "expired"),
        ("connect-plain", "cancelled"),
        ("connect-rights", "cancelled"),
        ("first-rights", "cancelled"),
        ("connect-plain", "normal"),
        ("connect-rights", "normal"),
    ],
)
def test_data_connected_peer_never_sends_after_absolute_deadline_or_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, window: str, fault: str
) -> None:
    """Real AF_UNIX bytes/rights; declared peer/clock DATA admits no native authority."""
    current = [NativeClock.mono_ns()]
    deadline = current[0] + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS
    cancelled = [False]
    received = bytearray()
    rights: list[int] = []
    errors: list[BaseException] = []
    timeouts: list[float] = []
    address = tmp_path / "deadline.sock"
    raw_socket = socket.socket
    descriptor = os.memfd_create("public-request-descriptor-DATA", os.MFD_CLOEXEC)
    os.write(descriptor, b"public request DATA")

    def fault_now() -> None:
        if fault == "expired":
            current[0] = deadline
        elif fault == "cancelled":
            cancelled[0] = True

    def factory(family: int, kind: int) -> DeadlinePeerData:
        assert (family, kind) == (socket.AF_UNIX, socket.SOCK_STREAM)
        return DeadlinePeerData(raw_socket, window, fault_now, timeouts)

    socket_data = SimpleNamespace(
        socket=factory,
        AF_UNIX=socket.AF_UNIX,
        SOCK_STREAM=socket.SOCK_STREAM,
        SOL_SOCKET=socket.SOL_SOCKET,
        SO_PEERCRED=socket.SO_PEERCRED,
        SCM_RIGHTS=socket.SCM_RIGHTS,
    )
    observed_kernel = SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: current[0]))
    monkeypatch.setattr(owner, "socket", socket_data)
    monkeypatch.setattr(owner, "CONTROL", address)
    worker: threading.Thread | None = None
    try:
        with raw_socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(address))
            listener.listen(1)
            listener.settimeout(WAIT)
            worker = threading.Thread(
                target=receive_request_data, args=(listener, received, rights, errors), daemon=True
            )
            worker.start()
            passed = () if window == "connect-plain" else (descriptor,)
            if fault == "normal":
                assert owner._request(
                    "release.health", {}, os.getpid(), deadline, observed_kernel, passed
                ) == {"seen": 1}
            else:
                code = (
                    "SBOX_ACTIVATION_EXCHANGE_DEADLINE"
                    if fault == "expired"
                    else "SBOX_ACTIVATION_CANCELLED"
                )
                with pytest.raises(owner.SboxReleaseError, match=code):
                    owner._request(
                        "release.health",
                        {},
                        os.getpid(),
                        deadline,
                        observed_kernel,
                        passed,
                        cancelled=lambda: cancelled[0],
                    )
            worker.join(WAIT)
            assert not worker.is_alive()
            assert_wire_data(window, fault, received, rights)
            assert not errors
            assert timeouts
            assert all(0 < value <= WAIT for value in timeouts)
            assert os.pread(descriptor, 64, 0) == b"public request DATA"
    finally:
        os.close(descriptor)
        if worker is not None:
            worker.join(WAIT)


@pytest.mark.parametrize("cancel", [False, True])
def test_confirmed_charter_failure_retains_live_child_and_blocks_export(  # noqa: PLR0915 -- Own and retire the real child and pidfd.
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], cancel: bool
) -> None:
    """Real child/pidfd and activation tick; prior durable slot is declared test DATA."""
    code = "import sys; sys.stdin.buffer.read(1)"
    compile(code, "<owned-child>", "exec")
    child = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE)
    assert child.stdin is not None
    pidfd = os.pidfd_open(child.pid)
    kernel_data = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns),
        _proc_group_record=native_supervisor._proc_group_record,
    )
    activation = owner.Activation(kernel_data, owner.Timing(*([FUNCTIONAL_JOURNAL_WAIT_MS] * 4)))
    activation.setup_only = False
    activation.owner_written = activation.web_prepared = True
    activation.web = SimpleNamespace(tick=lambda _now: object(), close=lambda _deadline: None)
    activation.sv = "b" * 40
    attempts: list[int] = []
    exports: list[int] = []
    error: BaseException = KeyboardInterrupt() if cancel else OSError("public charter failure")

    def confirm(_pid: int, _deadline: int) -> dict[str, object]:
        attempts.append(1)
        raise error

    def previously_confirmed(
        _observation: object, pid: int, _start: int, _fd: int, deadline: int
    ) -> dict[str, object]:
        activation._after_confirmed_full(pid, deadline)
        return {}

    monkeypatch.setattr(activation, "_confirm_charter", confirm)
    monkeypatch.setattr(activation, "_confirm_local", previously_confirmed)
    monkeypatch.setattr(activation, "_export_current", lambda *_args: exports.append(1))
    try:
        start = native_supervisor._proc_group_record(child.pid)[3]
        if cancel:
            with pytest.raises(KeyboardInterrupt):
                activation.tick(NativeClock.mono_ns(), child.pid, start, pidfd)
        else:
            activation.tick(NativeClock.mono_ns(), child.pid, start, pidfd)
            activation.tick(NativeClock.mono_ns(), child.pid, start, pidfd)
            assert activation.confirmed
            assert activation.charter_state == "HELD"
            assert activation.charter_error is error
            assert attempts == [1]
            assert exports == []
            assert "SBOX_CHARTER_HELD OSError" in capsys.readouterr().err
            assert child.poll() is None
            with pytest.raises(OSError, match="public charter failure") as caught:
                activation.close(NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS)
            assert caught.value is error
    finally:
        os.close(pidfd)
        child.stdin.write(b"x")
        child.stdin.flush()
        child.stdin.close()
        try:
            child.wait(timeout=WAIT)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=WAIT)
            raise


def test_charter_debt_and_activation_cleanup_failure_both_survive() -> None:
    activation = owner.Activation(kernel(), None)
    primary = OSError("charter debt")
    cleanup = OSError("web retirement debt")
    activation.charter_error = primary

    def close_web(_deadline: int) -> None:
        raise cleanup

    activation.web = SimpleNamespace(close=close_web)
    with pytest.raises(ExceptionGroup) as caught:
        activation.close(1)
    assert caught.value.exceptions == (primary, cleanup)


def test_charter_web_cleanup_retires_metadata_and_retains_unproved_web_lock(tmp_path: Path) -> None:
    activation = owner.Activation(kernel(), None)
    primary = OSError("charter debt")
    cleanup = OSError("web retirement debt")
    activation.charter_error = primary
    read_fd, write_fd = os.pipe()
    metadata_fd = os.dup(read_fd)
    lock_fd = os.open(tmp_path / "lock", os.O_CREAT | os.O_RDONLY, 0o600)
    activation.metadata = (read_fd, write_fd, metadata_fd)
    activation.lock = lock_fd

    def close_web(_deadline: int) -> None:
        raise cleanup

    activation.web = SimpleNamespace(close=close_web)
    try:
        with pytest.raises(ExceptionGroup) as caught:
            activation.close(1)
        assert caught.value.exceptions == (primary, cleanup)
        for descriptor in (read_fd, write_fd, metadata_fd):
            with pytest.raises(OSError, match="Bad file descriptor") as retired:
                os.fstat(descriptor)
            assert retired.value.errno == errno.EBADF
        assert activation.lock == lock_fd
        os.fstat(lock_fd)
    finally:
        for descriptor in (read_fd, write_fd, metadata_fd, lock_fd):
            try:
                os.close(descriptor)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise


def test_passive_capture_none_adds_no_clock_reads_and_keeps_original_result() -> None:
    def forbidden_clock() -> int:
        pytest.fail("disabled observer must not consult clock")

    k = owner.Activation(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=forbidden_clock)), None
    ).kernel
    assert owner._timing_call(k, "operation", None, "DATA", lambda: 7) == 7


def test_passive_capture_retains_all_job_stages_before_independent_retirement() -> None:
    """Unit lifecycle/clock DATA; no actual child, load or production calibration."""
    now = 0
    primary = ValueError("private-looking public test sentinel")

    def clock() -> int:
        nonlocal now
        now += 1
        return now

    def fork(*_args: object, **_kwargs: object) -> None:
        raise primary

    observer = owner.TimingObserver(
        "source-reference", "run-reference", "load-reference", "boot-reference", 16
    )
    k = SimpleNamespace(
        NativeClock=SimpleNamespace(mono_ns=clock),
        _HelperGroup=lambda: SimpleNamespace(pid=None),
        _fork_exec=fork,
    )
    transaction = owner.Activation(k, None, timing_observer=observer)
    for stage in ("BUILD_INITIAL", "BUILD_CHECK_SLOT", "EXPORT_PUBLISH"):
        with pytest.raises(ValueError, match="private-looking public test sentinel") as caught:
            owner._owned_job(k, ("/unit-unused",), 1000, 1, owner=transaction, timing_stage=stage)
        assert caught.value is primary
    assert len(observer.records) == 6
    assert {row.ordinal for row in observer.records} == set(range(6))
    assert {row.operation for row in observer.records} == {transaction.operation}
    for index, stage in enumerate(("BUILD_INITIAL", "BUILD_CHECK_SLOT", "EXPORT_PUBLISH")):
        service, retired = observer.records[index * 2 : index * 2 + 2]
        assert service.stage == stage
        assert not service.completed
        assert service.error_category == "ValueError"
        assert retired.stage == "RETIRE_" + stage
        assert retired.completed
        assert retired.error_category is None
        assert service.end_ns is not None
        assert retired.start_ns is not None
        assert service.end_ns < retired.start_ns
    assert not observer.faults
    assert not transaction.jobs
    assert "sentinel" not in repr(observer)


def test_passive_capture_overflow_is_explicit_and_does_not_replace_earlier_samples() -> None:
    observer = owner.TimingObserver(
        "source-reference", "run-reference", "load-reference", "boot-reference", 2
    )
    k = owner.Activation(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: 11)), None
    ).kernel
    for _ in range(4):
        assert owner._timing_call(k, "same-operation", observer, "SAME_STAGE", lambda: 7) == 7
    assert [row.ordinal for row in observer.records] == [0, 1]
    assert observer.next_ordinal == 4
    assert observer.dropped == 2
    assert observer.faults == {"OVERFLOW"}


def test_passive_capture_success_under_ambient_error_is_not_mislabelled() -> None:
    observer = owner.TimingObserver(
        "source-reference", "run-reference", "load-reference", "boot-reference", 2
    )
    k = owner.Activation(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: 11)), None
    ).kernel
    primary = ValueError("private-looking public test sentinel")
    try:
        raise primary
    except ValueError:
        assert owner._timing_call(k, "operation", observer, "RETIRE_DATA", lambda: 7) == 7
    assert observer.records[0].completed
    assert observer.records[0].error_category is None
    assert "sentinel" not in repr(observer)


@pytest.mark.parametrize("bad_clock", [object(), -1, True])
def test_passive_capture_invalid_clock_cannot_replace_original_error(bad_clock: object) -> None:
    observer = owner.TimingObserver(
        "source-reference", "run-reference", "load-reference", "boot-reference", 2
    )
    k = owner.Activation(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: bad_clock)), None
    ).kernel
    primary = ValueError("private-looking public test sentinel")

    def fail() -> None:
        raise primary

    with pytest.raises(ValueError, match="private-looking public test sentinel") as caught:
        owner._timing_call(k, "operation", observer, "DATA", fail)
    assert caught.value is primary
    assert not observer.records[0].completed
    assert observer.records[0].elapsed_ns is None
    assert "CLOCK_INVALID" in observer.faults
    assert "sentinel" not in repr(observer)


def test_passive_public_report_copies_bounded_records_without_exception_payload() -> None:
    observer = owner.TimingObserver(
        "source-reference", "run-reference", "load-reference", "boot-reference", 2
    )
    k = owner.Activation(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=lambda: 11)), None
    ).kernel
    assert owner._timing_call(k, "operation", observer, "RETIRE_DATA", lambda: 7) == 7
    report = observer.public_report()
    expected = {
        "format": "trader.sbox.timing-observations.v1",
        "source_reference": "source-reference",
        "run_reference": "run-reference",
        "load_reference": "load-reference",
        "boot_reference": "boot-reference",
        "records": [
            {
                "operation": "operation",
                "ordinal": 0,
                "stage": "RETIRE_DATA",
                "start_ns": 11,
                "end_ns": 11,
                "elapsed_ns": 0,
                "completed": True,
                "error_category": None,
            }
        ],
        "faults": [],
        "dropped": 0,
        "next_ordinal": 1,
    }
    assert report == expected
    assert owner._timing_call(k, "operation", observer, "RETIRE_DATA", lambda: 8) == 8
    assert report == expected
    assert len(observer.records) == 2


# --- P6S-22: the lead-only IMAGE update route before the first Part B release ----------------

CONFIRMED_SV = "a" * 40
IMAGE_SV = "b" * 40


def _source_data(sv: str, record_format: str = "trader.sbox-bootstrap-release.v1") -> owner.Source:
    """Closed record DATA only; the real hash checks run in --build-initial/--check-slot."""
    record: dict[str, object] = {"format": record_format, "sv": sv, "source_head": sv}
    return owner.Source(record, b"{}", b"archive", b"manifest")


class _UpdateRoute:
    """Synthetic STATE/IMAGE/slot DATA around the real _initial_state transitions."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        root: Path,
        state: dict[str, object],
        **origin: object,
    ) -> None:
        self.builds: list[tuple[str, ...]] = []
        self.published: list[dict[str, object]] = []
        self.image = origin.get("image", IMAGE_SV)
        self.parent = origin.get("parent", "image")

        def source(folder: Path) -> owner.Source:
            if folder == owner.IMAGE:
                return _source_data(str(self.image))
            assert folder == root / CONFIRMED_SV
            if self.parent == "missing":
                raise FileNotFoundError("DATA slot record absent")
            if self.parent == "part-b":
                raise owner.SboxReleaseError("SBOX_ACTIVATION_SOURCE_REFUSED")
            if self.parent == "damaged":
                raise owner.SboxReleaseError("SBOX_ACTIVATION_SOURCE_DIFFERS")
            return _source_data(CONFIRMED_SV)

        def build(_kernel: object, argv: tuple[str, ...], *_args: object, **_kw: object) -> None:
            self.builds.append(argv)
            assert (root / argv[-1]).is_dir()

        def publish(name: str, raw: bytes, mode: int = 0o400) -> None:
            assert (name, mode) == ("STATE", 0o400)
            self.published.append(json.loads(raw))

        monkeypatch.setattr(owner, "ROOT", root)
        monkeypatch.setattr(owner, "_read", lambda *_args: owner._canonical(state))
        monkeypatch.setattr(owner, "_source", source)
        monkeypatch.setattr(owner, "_owned_job", build)
        monkeypatch.setattr(owner, "_atomic", publish)
        self.transaction = owner.prepare(kernel(), timing=owner.Timing(1, 1, 1, 1))

    def run(self) -> dict[str, object]:
        self.transaction._initial_state()
        return self.transaction.state


def _confirmed_state(**changes: object) -> dict[str, object]:
    return {"confirmed": CONFIRMED_SV, "previous": None, "pending": None, "tries": 0, **changes}


def test_p6s22_newer_image_seeds_pending_through_the_existing_flip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    route = _UpdateRoute(monkeypatch, tmp_path, _confirmed_state())
    expected = _confirmed_state(pending=IMAGE_SV)
    assert route.run() == expected
    assert route.published == [expected]
    assert len(route.builds) == 1
    assert route.builds[0][-2] == "--build-initial"
    assert route.builds[0][-1].startswith(".staging-" + IMAGE_SV + "-")
    assert (tmp_path / IMAGE_SV).is_dir()
    assert not any(path.name.startswith(".staging-") for path in tmp_path.iterdir())


def test_p6s22_an_existing_image_slot_is_reused_and_still_checked_by_select(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / IMAGE_SV).mkdir()
    route = _UpdateRoute(monkeypatch, tmp_path, _confirmed_state(previous="c" * 40))
    assert route.run() == _confirmed_state(previous="c" * 40, pending=IMAGE_SV)
    assert route.builds == []


@pytest.mark.parametrize(
    ("state", "origin"),
    [
        (_confirmed_state(), {"image": CONFIRMED_SV}),
        (_confirmed_state(pending="c" * 40, tries=1), {}),
        (_confirmed_state(confirmed=None, pending="c" * 40), {}),
        (_confirmed_state(), {"parent": "missing"}),
        (_confirmed_state(), {"parent": "part-b"}),
    ],
)
def test_p6s22_route_leaves_state_alone_when_it_does_not_apply(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    state: dict[str, object],
    origin: dict[str, object],
) -> None:
    route = _UpdateRoute(monkeypatch, tmp_path, state, **origin)
    assert route.run() == state
    assert route.published == []
    assert route.builds == []


def test_p6s22_a_damaged_confirmed_record_is_refused_not_bypassed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    route = _UpdateRoute(monkeypatch, tmp_path, _confirmed_state(), parent="damaged")
    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_SOURCE_DIFFERS"):
        route.run()
    assert route.published == []
    assert route.builds == []


# --- P6S-22 fallback (review findings 2-4, 6): _select_slot and the build/check failures -------


class _Selection:
    """Synthetic STATE/IMAGE DATA around the real _retire_stages/_initial_state/_select_slot."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        root: Path,
        state: dict[str, object],
        *,
        build: str | None = None,
        check: dict[str, str] | None = None,
        image: BaseException | None = None,
    ) -> None:
        self.events: list[tuple[str, str]] = []
        self.published: list[dict[str, object]] = []
        self.current: list[str] = []
        failures = {} if check is None else check

        def source(folder: Path) -> owner.Source:
            if folder == owner.IMAGE:
                if image is not None:
                    raise image
                return _source_data(IMAGE_SV)
            assert folder == root / CONFIRMED_SV
            return _source_data(CONFIRMED_SV)

        def fail(failure: str) -> None:
            if failure == "SBOX_ACTIVATION_CANCELLED":
                self.transaction.cancelled = True
            if failure == "UNRETIRED":
                self.transaction.jobs.append(cast("owner._OwnedJob", object()))
            raise owner.SboxReleaseError(failure)

        def job(_kernel: object, argv: tuple[str, ...], *_args: object, **_kw: object) -> None:
            verb, subject = argv[-2], argv[-1]
            self.events.append((verb, subject))
            if verb == "--build-initial":
                (root / subject / "venv").mkdir(parents=True)  # Partial build output.
                if build is not None:
                    fail(build)
            elif subject in failures:
                fail(failures[subject])

        def publish(name: str, raw: bytes, mode: int = 0o400) -> None:
            assert (name, mode) == ("STATE", 0o400)
            self.published.append(json.loads(raw))

        monkeypatch.setattr(owner, "ROOT", root)
        monkeypatch.setattr(owner, "_read", lambda *_args: owner._canonical(state))
        monkeypatch.setattr(owner, "_source", source)
        monkeypatch.setattr(owner, "_owned_job", job)
        monkeypatch.setattr(owner, "_atomic", publish)
        monkeypatch.setattr(owner, "_current", self.current.append)
        self.transaction = owner.prepare(kernel(), timing=owner.Timing(1, 1, 1, 1))

    def start(self) -> None:
        """The order of _prepare_active after its lock and prior-owner checks (pinned below)."""
        owner._retire_stages()
        self.transaction._initial_state()
        self.transaction._select_slot()


def _stages(root: Path) -> list[str]:
    return [path.name for path in root.iterdir() if path.name.startswith(".staging-")]


def test_p6s22_failed_build_starts_the_confirmed_slot_and_retires_its_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    route = _Selection(
        monkeypatch, tmp_path, _confirmed_state(), build="SBOX_ACTIVATION_CHILD_REFUSED"
    )
    route.start()
    assert [verb for verb, _ in route.events] == ["--build-initial", "--check-slot"]
    assert route.events[1] == ("--check-slot", CONFIRMED_SV)
    assert route.current == [CONFIRMED_SV]
    assert route.published == []  # Pending is never seeded from a failed build.
    assert _stages(tmp_path) == []
    assert not (tmp_path / IMAGE_SV).exists()
    assert "SBOX_IMAGE_UPDATE_DEFERRED SBOX_ACTIVATION_CHILD_REFUSED" in capsys.readouterr().err


def test_p6s22_failed_check_counts_the_attempt_first_then_starts_the_confirmed_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    route = _Selection(
        monkeypatch,
        tmp_path,
        _confirmed_state(),
        check={IMAGE_SV: "SBOX_ACTIVATION_CHILD_REFUSED"},
    )
    route.start()
    assert route.published == [
        _confirmed_state(pending=IMAGE_SV),
        _confirmed_state(pending=IMAGE_SV, tries=1),
        _confirmed_state(),
    ]
    assert route.events[1:] == [("--check-slot", IMAGE_SV), ("--check-slot", CONFIRMED_SV)]
    assert route.current == [CONFIRMED_SV]


def test_p6s22_passing_check_starts_pending_once_with_the_attempt_already_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    route = _Selection(monkeypatch, tmp_path, _confirmed_state())
    route.start()
    assert route.published == [
        _confirmed_state(pending=IMAGE_SV),
        _confirmed_state(pending=IMAGE_SV, tries=1),
    ]
    assert route.events[1:] == [("--check-slot", IMAGE_SV)]
    assert route.current == [IMAGE_SV]


def test_p6s22_next_start_after_an_interrupted_attempt_falls_back_without_retrying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    route = _Selection(monkeypatch, tmp_path, _confirmed_state(pending=IMAGE_SV, tries=1))
    route.start()
    assert route.published == [_confirmed_state()]
    assert route.events == [("--check-slot", CONFIRMED_SV)]
    assert route.current == [CONFIRMED_SV]


@pytest.mark.parametrize("failure", ["SBOX_ACTIVATION_CANCELLED", "UNRETIRED"])
def test_p6s22_a_stop_or_an_unretired_check_job_is_never_a_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    route = _Selection(monkeypatch, tmp_path, _confirmed_state(), check={IMAGE_SV: failure})
    with pytest.raises(owner.SboxReleaseError, match=failure):
        route.start()
    assert route.published[-1] == _confirmed_state(pending=IMAGE_SV, tries=1)
    assert ("--check-slot", CONFIRMED_SV) not in route.events
    assert route.current == []


@pytest.mark.parametrize("failure", ["SBOX_ACTIVATION_CANCELLED", "UNRETIRED"])
def test_p6s22_a_stop_or_an_unretired_build_job_keeps_its_stage_and_is_never_a_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure: str,
) -> None:
    # The build child may still own its stage: it is neither removed nor replaced by a fallback.
    route = _Selection(monkeypatch, tmp_path, _confirmed_state(), build=failure)
    with pytest.raises(owner.SboxReleaseError, match=failure):
        route.start()
    assert [verb for verb, _ in route.events] == ["--build-initial"]
    assert len(_stages(tmp_path)) == 1
    assert route.published == []
    assert route.current == []
    assert "SBOX_IMAGE_UPDATE_DEFERRED" not in capsys.readouterr().err


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (
            owner.SboxReleaseError("SBOX_ACTIVATION_SOURCE_REFUSED"),
            "SBOX_ACTIVATION_SOURCE_REFUSED",
        ),
        (PermissionError(errno.EACCES, "IMAGE record"), "PermissionError"),
    ],
)
def test_p6s22_a_refused_image_record_starts_the_confirmed_slot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: BaseException,
    code: str,
) -> None:
    route = _Selection(monkeypatch, tmp_path, _confirmed_state(), image=error)
    route.start()
    assert route.events == [("--check-slot", CONFIRMED_SV)]
    assert route.current == [CONFIRMED_SV]
    assert route.published == []
    assert "SBOX_IMAGE_UPDATE_DEFERRED " + code + "\n" in capsys.readouterr().err


def test_p6s22_every_start_retires_owned_stages_before_its_state_and_slot() -> None:
    # _prepare_active needs the native /data/sb mount and a root lock, so _Selection.start()
    # repeats its last three steps; this pins that the real start keeps them, in that order.
    tree = ast.parse(Path(owner.__file__).read_text(encoding="utf-8"))
    activation = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Activation"
    )
    prepare = next(
        node
        for node in activation.body
        if isinstance(node, ast.FunctionDef) and node.name == "_prepare_active"
    )
    calls = [
        ast.unparse(statement.value)
        for statement in prepare.body
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)
    ]
    assert calls[-3:] == ["_retire_stages()", "self._initial_state()", "self._select_slot()"]
    assert calls.count("_retire_stages()") == 1


@pytest.mark.parametrize("passes", [True, False])
def test_the_first_slot_keeps_its_original_count_after_a_passing_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, passes: bool
) -> None:
    state = _confirmed_state(confirmed=None, pending=IMAGE_SV)
    check = None if passes else {IMAGE_SV: "SBOX_ACTIVATION_CHILD_REFUSED"}
    route = _Selection(monkeypatch, tmp_path, state, check=check)
    if passes:
        route.start()
        assert route.published == [_confirmed_state(confirmed=None, pending=IMAGE_SV, tries=1)]
        assert route.current == [IMAGE_SV]
    else:
        with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_CHILD_REFUSED"):
            route.start()
        assert route.published == []  # No parent: a failed first check is retried next start.
        assert route.current == []


def test_owned_leftover_stages_are_retired_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside"
    outside.write_bytes(b"kept")
    root = tmp_path / "releases"
    root.mkdir()
    stage = root / (".staging-" + IMAGE_SV + "-" + "c" * 32)
    (stage / "venv/bin").mkdir(parents=True)
    (stage / "venv/bin/python").write_bytes(b"partial")
    (stage / "venv/bin/python").chmod(0o444)
    (stage / "link").symlink_to(outside)
    (stage / "venv/bin").chmod(0o555)
    (stage / "venv").chmod(0o555)
    kept = [root / CONFIRMED_SV, root / ".staging-short", root / "STATE"]
    kept[0].mkdir()
    kept[1].mkdir()
    kept[2].write_bytes(b"{}")
    monkeypatch.setattr(owner, "ROOT", root)
    owner._retire_stages()
    assert not stage.exists()
    assert all(path.exists() for path in kept)
    assert outside.read_bytes() == b"kept"
