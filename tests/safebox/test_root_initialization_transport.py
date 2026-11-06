"""Native Root peer with missing custody is refused; no positive import approval.

The unchanged broker sends only bytes. It never constructs general caller FDs.
Actual three-descriptor/UID1010 positive custody requires the separate Root IMAGE route.
"""

import json
import os
import stat
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from scripts.linux_uid_peer_fixture import FILESYSTEM_ROOT, start_sender

from tests.safebox.test_unrestored_root_runtime import Events, wait_for
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.server import Listener, ServerError
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey


@pytest.fixture
def import_root_target() -> Iterator[Path]:
    parent = FILESYSTEM_ROOT / ("si5-peer-fs-" + uuid.uuid4().hex)
    parent.mkdir(mode=0o700)
    try:
        yield parent / "root.sock"
    finally:
        lock = parent / ".root-maintenance.lock"
        if lock.exists():
            info = lock.lstat()
            assert stat.S_ISREG(info.st_mode)
            assert (info.st_uid, info.st_gid, info.st_nlink) == (1000, 1000, 1)
            assert stat.S_IMODE(info.st_mode) == 0o600
            assert lock.read_bytes() == b""
            lock.unlink()
        parent.rmdir()


def assert_live_key(key: VaultKey) -> None:
    """Observe a mutable public key before cleanup without static state narrowing."""
    assert not key.is_wiped


def forbidden(_lease: AcceptedConnection) -> None:
    raise AssertionError("untrusted constructor handler must not be installed")


@pytest.mark.parametrize("verb", ["vault.import_legacy", "init", "restore"])
def test_real_root_peer_without_three_descriptors_cannot_import_or_initialize(
    import_root_target: Path, verb: str
) -> None:
    assert os.getresuid() == (1000, 1000, 1000)
    key = VaultKey(b"K" * 32)
    owner = ImportOwner(KeyIntake(key, None, ()), SystemClock())
    events = Events()
    listener = Listener(
        "root.sock",
        str(import_root_target),
        handler=forbidden,
        events=events,
        clock=SystemClock(),
        mode=0o700,
    )
    completed = threading.Event()
    observed: list[tuple[int, int]] = []
    payload = {
        "format": "sbox.vault.import-legacy.v1",
        "source": "/mnt/oldvault",
        "import_id": "a" * 32,
    }
    body = json.dumps(
        {"v": 1, "verb": verb, "payload": payload}, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    try:
        listener.start_root_maintenance(SystemClock(), import_owner=owner)
        actual = listener._handler

        def observed_handler(lease: AcceptedConnection) -> None:
            observed.append((lease.uid, lease.pid))
            try:
                actual(lease)
            finally:
                completed.set()

        listener._handler = observed_handler
        peer = start_sender(
            0,
            str(import_root_target),
            len(body).to_bytes(4, "big") + body,
            (),
            0,
            finish_write=True,
        )
        try:
            pid = peer.ready()
            wait_for(completed.is_set)
            wait_for(lambda: listener.connection_count == 0)
            assert observed == [(0, pid)]
            assert pid > 0
            assert events.rows == []
            assert_live_key(key)
        finally:
            peer.close()
    finally:
        try:
            listener.stop()
        finally:
            owner.close()
            key.wipe()
    assert key.is_wiped
    assert not import_root_target.exists()
    assert listener.connection_count == 0


@pytest.mark.parametrize("kind", ["callback", "subclass"])
def test_arbitrary_callback_or_owner_subclass_cannot_bind_import(tmp_path: Path, kind: str) -> None:
    class ForeignOwner(ImportOwner):
        pass

    key = VaultKey(b"L" * 32)
    foreign = ForeignOwner(KeyIntake(key, None, ()), SystemClock())
    bad: object = forbidden if kind == "callback" else foreign
    events = Events()
    target = tmp_path / "root.sock"
    listener = Listener(
        "root.sock",
        str(target),
        handler=forbidden,
        events=events,
        clock=SystemClock(),
        mode=0o700,
    )
    try:
        with pytest.raises(ServerError, match="maintenance import owner refused"):
            listener.start_root_maintenance(SystemClock(), import_owner=bad)  # type: ignore[arg-type]  # Deliberate invalid closed API DATA.
        assert not target.exists()
        assert listener.connection_count == 0
    finally:
        foreign.close()
        key.wipe()
    assert key.is_wiped
