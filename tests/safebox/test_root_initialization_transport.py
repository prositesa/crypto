"""Native Root peer with missing custody is refused; no positive import or init approval.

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
from trader_safebox.vault import import_legacy as importer
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import InitOwner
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


@pytest.mark.parametrize("links", [1, 2])
def test_import_source_fd_single_link_guard_uses_actual_inode_without_consuming_fd(
    tmp_path: Path, links: int
) -> None:
    """Real FD guard on public local DATA; no Root/1010 runtime approval is supplied."""
    primary = tmp_path / "vault.tv1"
    primary.write_bytes(b"public ciphertext fixture")
    primary.chmod(0o600)
    if links == 2:
        os.link(primary, tmp_path / "retained-backup")
    before = primary.stat()
    descriptor = os.open(primary, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if links == 2:
            with pytest.raises(importer.ImportRefusedError, match=r"^import descriptor refused$"):
                importer._readonly(descriptor, os.getuid(), 0o600, single=True)
        else:
            observed = importer._readonly(descriptor, os.getuid(), 0o600, single=True)
            assert observed.st_ino == before.st_ino
            assert observed.st_nlink == 1
        assert os.pread(descriptor, 64, 0) == b"public ciphertext fixture"
        assert os.fstat(descriptor).st_nlink == links
        assert primary.stat().st_ino == before.st_ino
        assert primary.read_bytes() == b"public ciphertext fixture"
    finally:
        os.close(descriptor)


# --- SI9 explicit init on the same native root listener (supplement 1c5aa56b C2) ----------------


@pytest.mark.parametrize("verb", ["init", "vault.import_legacy", "restore"])
def test_real_root_peer_without_three_descriptors_never_reaches_the_init_owner(
    import_root_target: Path, verb: str
) -> None:
    assert os.getresuid() == (1000, 1000, 1000)
    key = VaultKey(b"N" * 32)
    intake = KeyIntake(key, None, ())
    importer = ImportOwner(intake, SystemClock())
    initializer = InitOwner(intake, SystemClock())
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
        "format": "trader.sbox-init-request.v1",
        "state_id": "a" * 32,
        "intent_sha256": "b" * 64,
    }
    body = json.dumps(
        {"v": 1, "verb": verb, "payload": payload}, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    try:
        listener.start_root_maintenance(
            SystemClock(), import_owner=importer, init_owner=initializer
        )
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
            assert events.rows == []  # a frame refusal, never a handler run or failure
            assert_live_key(key)
        finally:
            peer.close()
    finally:
        try:
            listener.stop()
        finally:
            initializer.close()
            importer.close()
            key.wipe()
    assert not import_root_target.exists()
    assert listener.connection_count == 0


@pytest.mark.parametrize("kind", ["callback", "subclass", "import-owner"])
def test_arbitrary_callback_or_owner_subclass_cannot_bind_init(tmp_path: Path, kind: str) -> None:
    class ForeignOwner(InitOwner):
        pass

    key = VaultKey(b"O" * 32)
    intake = KeyIntake(key, None, ())
    foreign = ForeignOwner(intake, SystemClock())
    importer = ImportOwner(intake, SystemClock())
    bad: object = {"callback": forbidden, "subclass": foreign, "import-owner": importer}[kind]
    target = tmp_path / "root.sock"
    listener = Listener(
        "root.sock",
        str(target),
        handler=forbidden,
        events=Events(),
        clock=SystemClock(),
        mode=0o700,
    )
    try:
        with pytest.raises(ServerError, match="maintenance init owner refused"):
            listener.start_root_maintenance(SystemClock(), init_owner=bad)  # type: ignore[arg-type]  # Deliberate invalid closed API DATA.
        assert not target.exists()
        assert listener.connection_count == 0
    finally:
        foreign.close()
        importer.close()
        key.wipe()
    assert key.is_wiped
