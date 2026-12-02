# IMAGE standalone deploy namespace.
# ruff: noqa: INP001
"""SI9 Root init custody refusals, crash/retry and the re-run report (Linux DATA controls).

Review F2/F3 of the SI9 steps 2-4 implementation. The fixed Root paths and owners are module
literals that these tests project onto a tmp tree owned by the test uid (the approach of
test_safebox_initialization.py: SOURCE/LEGACY_UID). The projection, the stubbed native peer
and session stamps and the stubbed root.sock answer are fixture DATA: none of this is native
Root, UID1010, mount or daemon custody, production init or READY. The positive native Root
transaction stays owed to the router's governed Root control.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import safebox_state as state
from deploy.router import supervisor as sup

from trader_safebox.vault.state_binding import InitResult, encode_init_result

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


GENUINE: dict[str, dict[str, str]] = {}
PINS = canonical({"format": 1, "pins": GENUINE, "seq": 1})
BASIS = canonical(
    {"files": {}, "format": "trader.sbox-bootstrap-source.v1", "source_bytes": 0, "source_files": 0}
)
LATER_BASIS = canonical(
    {"files": {}, "format": "trader.sbox-bootstrap-source.v1", "source_bytes": 0, "source_files": 1}
)
MOUNT_ROW = ["36", "259:3", "/sb", "rw,noatime"]
STAMP = {"pid": 7, "start_ticks": 11, "boot_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12}


def Clock() -> sup.NativeClock:  # noqa: N802 -- The native monotonic clock of the kernel.
    return sup.NativeClock()


@dataclass
class World:
    mount: Path
    vault: Path
    trust: Path

    @property
    def releases(self) -> Path:
        return self.mount / "releases"

    def record(self, name: str) -> Path:
        return self.trust / name if name == "pins.json" else self.releases / name


def write_0400(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    path.chmod(0o400)


def replace_0400(path: Path, data: bytes) -> None:
    path.unlink()
    write_0400(path, data)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    uid = os.getuid()
    assert uid != 0  # Root custody owners are projected onto this non-root uid...
    assert uid == os.getgid()  # ...whose group id is the same number.
    mount = tmp_path.resolve() / "sb"
    mount.mkdir()
    mount.chmod(0o755)
    target = mount / "state"
    target.mkdir()
    target.chmod(0o700)
    vault = target / "vault.tv1"
    vault.write_bytes(b"public ciphertext fixture")
    vault.chmod(0o600)
    trust = mount / "trust"
    trust.mkdir()
    trust.chmod(0o700)
    write_0400(trust / "pins.json", PINS)
    monkeypatch.setattr(state, "MOUNT", mount)
    monkeypatch.setattr(state, "ROOT_UID", uid)
    monkeypatch.setattr(state, "SBOX_UID", uid)
    return World(mount, vault, trust)


@pytest.fixture
def pa1_data(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    """PA1 DATA projects Root uid/path/mount observations onto World; no native custody."""
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    monkeypatch.setattr(os, "getresgid", lambda: (0, 0, 0))
    monkeypatch.setattr(state, "_state_mount", lambda: list(MOUNT_ROW))
    world.record("pins.json").unlink()
    return world


def _no_init_records(world: World) -> None:
    for name in ("INIT_BASIS", "INIT_INTENT", "INIT_RESULT"):
        assert not world.record(name).exists()


def test_pa1_publication_is_0400_single_link_and_idempotent(pa1_data: World) -> None:
    state.publish_init_pins()
    table = pa1_data.record("pins.json")
    raw = table.read_bytes()
    assert raw == PINS == b'{"format":1,"pins":{},"seq":1}'
    assert state.parse_init_pins(raw) == {}
    assert not raw.endswith(b"\n")
    info = table.stat()
    assert (info.st_mode & 0o7777, info.st_nlink) == (0o400, 1)
    state.publish_init_pins()
    assert table.read_bytes() == raw
    assert table.stat().st_ino == info.st_ino
    assert names(pa1_data.trust) == ["pins.json"]
    _no_init_records(pa1_data)


def test_published_pa1_bytes_bind_init_intent_without_lf(pa1_data: World) -> None:
    state.publish_init_pins()
    raw = pa1_data.record("pins.json").read_bytes()
    assert raw == PINS
    assert not raw.endswith(b"\n")
    intent, intent_hash, finished = prepare()
    assert finished is None
    assert intent["pins_sha256"] == hashlib.sha256(raw).hexdigest()
    assert intent_hash == hashlib.sha256(pa1_data.record("INIT_INTENT").read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("peer", "container"),
    [("bench", "trader-workshop"), ("sbgk", "trader-sbox")],
    ids=["retired-bench", "retired-sbgk"],
)
def test_pa1_publisher_preserves_foreign_existing_table(
    pa1_data: World, peer: str, container: str
) -> None:
    other = canonical(
        {"format": 1, "pins": {peer: {"container": container, "key": "ab" * 32}}, "seq": 1}
    )
    table = pa1_data.record("pins.json")
    write_0400(table, other)
    inode = table.stat().st_ino
    with pytest.raises(state.ImportControlError, match=r"^import immutable metadata differs$"):
        state.publish_init_pins()
    assert table.read_bytes() == other
    assert table.stat().st_ino == inode
    _no_init_records(pa1_data)


def test_pa1_publisher_never_resequences_existing_table(pa1_data: World) -> None:
    other = PINS.replace(b'"seq":1', b'"seq":2')
    table = pa1_data.record("pins.json")
    write_0400(table, other)
    inode = table.stat().st_ino
    with pytest.raises(state.ImportControlError, match=r"^import immutable metadata differs$"):
        state.publish_init_pins()
    assert table.read_bytes() == other
    assert table.stat().st_ino == inode
    _no_init_records(pa1_data)


def test_pa1_publisher_never_replaces_racing_table(
    pa1_data: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = pa1_data.record("pins.json")
    other = PINS.replace(b'"seq":1', b'"seq":2')
    real_immutable = state._immutable
    real_rename = state._rename_owned_entry
    raced = False
    first_temporary: list[str] = []
    foreign_inodes: list[int] = []
    rename_attempts: list[tuple[str, str]] = []

    def racing(parent: int, source: str, target: str) -> None:
        nonlocal raced
        if target == state.PINS and not raced:
            raced = True
            first_temporary.append(source)
            assert os.stat(source, dir_fd=parent, follow_symlinks=False).st_size == len(PINS)
            assert not table.exists()
            real_immutable(parent, target, other)
            foreign_inodes.append(table.stat().st_ino)
            assert table.read_bytes() == other
        rename_attempts.append((source, target))
        real_rename(parent, source, target)

    monkeypatch.setattr(state, "_rename_owned_entry", racing)
    descriptors = open_descriptors()
    with pytest.raises(OSError, match=rf"\[Errno {errno.EEXIST}\]") as excinfo:
        state.publish_init_pins()
    assert excinfo.value.errno == errno.EEXIST
    assert raced
    pins_attempts = [row for row in rename_attempts if row[1] == state.PINS]
    assert [target for _source, target in rename_attempts if target != state.PINS] == ["releases"]
    assert len(pins_attempts) == 2
    assert all(target == state.PINS for _source, target in pins_attempts)
    assert len({source for source, _target in pins_attempts}) == 2
    assert table.read_bytes() == other
    assert table.stat().st_ino == foreign_inodes[0]
    assert len(first_temporary) == 1
    assert not (pa1_data.trust / first_temporary[0]).exists()
    assert names(pa1_data.trust) == ["pins.json"]
    assert open_descriptors() == descriptors
    _no_init_records(pa1_data)


def prepare(basis: bytes = BASIS) -> tuple[dict[str, str], str, bytes | None]:
    descriptors: list[int] = []
    try:
        _releases, _held, intent, intent_hash, finished = state._prepare_init(
            basis, Clock(), descriptors
        )
    finally:
        state._close_owned(descriptors)
    return intent, intent_hash, finished


def names(directory: Path) -> list[str]:
    return sorted(item.name for item in directory.iterdir()) if directory.exists() else []


# --- _prepare_init: the held records, crash/retry and freezes ------------------------------------


def test_prepare_writes_basis_and_intent_once_and_a_retry_reuses_them(world: World) -> None:
    intent, intent_hash, finished = prepare()
    assert finished is None
    basis = world.record("INIT_BASIS")
    raw_intent = world.record("INIT_INTENT").read_bytes()
    assert basis.read_bytes() == BASIS
    assert intent == state.parse_init_intent(raw_intent)
    assert intent["basis_sha256"] == hashlib.sha256(BASIS).hexdigest()
    assert intent["pins_sha256"] == hashlib.sha256(PINS).hexdigest()
    assert intent_hash == hashlib.sha256(raw_intent).hexdigest()
    identity = (basis.stat().st_ino, world.record("INIT_INTENT").stat().st_ino)
    # Crash after the records, retry with a LATER authenticated image basis: the original
    # INIT_BASIS stays the immutable initial provenance and the same state_id is reused.
    again, again_hash, _ = prepare(LATER_BASIS)
    assert (again, again_hash) == (intent, intent_hash)
    assert basis.read_bytes() == BASIS
    assert world.record("INIT_INTENT").read_bytes() == raw_intent
    assert (basis.stat().st_ino, world.record("INIT_INTENT").stat().st_ino) == identity
    for name in ("INIT_BASIS", "INIT_INTENT"):
        info = world.record(name).stat()
        assert (info.st_mode & 0o7777, info.st_nlink) == (0o400, 1)
    assert names(world.releases) == [".init.lock", "INIT_BASIS", "INIT_INTENT"]


@pytest.mark.parametrize("changed", ["pins.json", "INIT_BASIS"])
def test_changed_pins_or_basis_after_the_intent_freeze_the_init(world: World, changed: str) -> None:
    prepare()
    kept = {name: world.record(name).read_bytes() for name in ("INIT_INTENT", "INIT_BASIS")}
    replacement = PINS.replace(b'"seq":1', b'"seq":2') if changed == "pins.json" else LATER_BASIS
    replace_0400(world.record(changed), replacement)
    with pytest.raises(state.InitControlError, match=r"^init intent differs$"):
        prepare()
    assert world.record("INIT_INTENT").read_bytes() == kept["INIT_INTENT"]
    if changed == "pins.json":
        assert world.record("INIT_BASIS").read_bytes() == kept["INIT_BASIS"]


def test_an_empty_existing_vault_is_refused_before_any_root_record(world: World) -> None:
    world.vault.write_bytes(b"")
    with pytest.raises(state.InitControlError, match=r"^init vault refused$"):
        prepare()
    assert not world.releases.exists()


@pytest.mark.parametrize("damage", ["mode", "content", "second-link"])
def test_a_foreign_init_lock_is_refused_before_any_record(world: World, damage: str) -> None:
    world.releases.mkdir()
    world.releases.chmod(0o700)
    lock = world.releases / ".init.lock"
    lock.write_bytes(b"x" if damage == "content" else b"")
    lock.chmod(0o644 if damage == "mode" else 0o600)
    if damage == "second-link":
        os.link(lock, world.releases / "alias")
    with pytest.raises(state.InitControlError, match=r"^init lock refused$"):
        prepare()
    assert not world.record("INIT_BASIS").exists()
    assert not world.record("INIT_INTENT").exists()


def test_an_empty_pins_record_is_refused_before_basis_or_intent(world: World) -> None:
    replace_0400(world.record("pins.json"), b"")
    with pytest.raises(state.InitControlError, match=r"^init record empty$"):
        prepare()
    assert names(world.releases) == [".init.lock"]


def test_missing_pins_hold_the_init_before_basis_or_intent(world: World) -> None:
    world.record("pins.json").unlink()
    with pytest.raises(FileNotFoundError):
        prepare()
    assert names(world.releases) == [".init.lock"]


def test_a_trust_directory_outside_root_0700_is_refused(world: World) -> None:
    world.trust.chmod(0o755)
    with pytest.raises(state.InitControlError, match=r"^init directory refused$"):
        prepare()
    assert not world.record("INIT_BASIS").exists()


def test_the_all_zero_state_id_draw_is_refused_and_no_intent_is_written(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "urandom", bytes)  # DATA: a zero draw stands in for the CSPRNG
    with pytest.raises(state.InitControlError, match=r"^init identity refused$"):
        prepare()
    assert not world.record("INIT_INTENT").exists()


# --- _state_mount: exactly one read-write /data/sb ----------------------------------------------


def _mountinfo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, data: bytes) -> None:
    fake = tmp_path / "mountinfo"
    fake.write_bytes(data)
    real_open = os.open

    def opened(path: object, flags: int, *args: object, **kwargs: object) -> int:
        if path == "/proc/self/mountinfo":
            return real_open(fake, flags)
        return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "open", opened)
    monkeypatch.setattr(state, "_native_proc", lambda _fd: None)  # DATA: not a procfs proof


ROW = b"36 35 259:3 /sb /data/sb rw,noatime master:1 - ext4 /dev/nvme1n1 rw\n"


def test_exactly_one_read_write_data_sb_mount_is_observed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mountinfo(monkeypatch, tmp_path, b"1 0 0:1 / / rw - overlay overlay rw\n" + ROW)
    assert state._state_mount() == MOUNT_ROW


@pytest.mark.parametrize(
    "data",
    [
        b"1 0 0:1 / / rw - overlay overlay rw\n",
        ROW + ROW,
        ROW.replace(b" rw,noatime ", b" ro,noatime "),
        ROW.replace(b"/data/sb ", b"/data/sbx "),
    ],
)
def test_no_single_read_write_data_sb_mount_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, data: bytes
) -> None:
    _mountinfo(monkeypatch, tmp_path, data)
    with pytest.raises(state.InitControlError, match=r"^init private mount unavailable$"):
        state._state_mount()


def test_an_oversized_mount_table_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mountinfo(monkeypatch, tmp_path, ROW + b"#" * state.LIMIT)
    with pytest.raises(state.InitControlError, match=r"^init mounts unavailable$"):
        state._state_mount()


# --- run_init: the exchange, Root's rechecks, finalization and the re-run report --------------


@dataclass
class Native:
    """Stubbed native observations (DATA): mount rows, peer and session stamps, the answer."""

    world: World
    mounts: list[list[str]] = field(default_factory=list)
    peers: list[dict[str, object]] = field(default_factory=list)
    roots: list[dict[str, object]] = field(default_factory=list)
    exchanged: list[tuple[str, dict[str, object], tuple[str, ...]]] = field(default_factory=list)
    on_exchange: Callable[[], None] | None = None
    answer: Callable[[Mapping[str, object]], dict[str, object]] | None = None

    def next_mount(self) -> list[str]:
        return self.mounts.pop(0) if len(self.mounts) > 1 else list(self.mounts[0])

    def next_peer(self, _channel: object, _role: object) -> dict[str, object]:
        return self.peers.pop(0) if len(self.peers) > 1 else dict(self.peers[0])

    def next_root(self, _pid: int, _uid: int) -> dict[str, object]:
        return self.roots.pop(0) if len(self.roots) > 1 else dict(self.roots[0])

    def exchange(
        self,
        _channel: object,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
        _clock: object,
        verb: str = "vault.import_legacy",
    ) -> dict[str, object]:
        links = tuple(str(Path(f"/proc/self/fd/{fd}").readlink()) for fd in descriptors)
        self.exchanged.append((verb, dict(payload), links))
        if self.on_exchange is not None:
            self.on_exchange()
        if self.answer is not None:
            return self.answer(payload)
        return bound_answer(payload)


def bound_answer(payload: Mapping[str, object]) -> dict[str, object]:
    """The daemon codec's BOUND receipt for the request it was sent (stand-in DATA)."""
    raw = Path(state.MOUNT / "releases" / "INIT_INTENT").read_bytes()
    intent = state.parse_init_intent(raw)
    return encode_init_result(
        InitResult(
            state_id=str(payload["state_id"]),
            intent_sha256=str(payload["intent_sha256"]),
            sbox_db_genesis_sha256="e" * 64,
            pins_sha256=intent["pins_sha256"],
            vault_generation=3,
        )
    )


@pytest.fixture
def native(world: World, monkeypatch: pytest.MonkeyPatch) -> Iterator[Native]:
    observed = Native(
        world,
        mounts=[list(MOUNT_ROW)],
        peers=[{**STAMP, "namespace": "pid:[4026531836]"}],
        roots=[{**STAMP, "pid": 1, "namespace": "pid:[4026531836]"}],
    )
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))  # DATA: not a native Root process
    monkeypatch.setattr(os, "getresgid", lambda: (0, 0, 0))
    monkeypatch.setattr(state, "_state_mount", observed.next_mount)
    monkeypatch.setattr(state, "_peer", observed.next_peer)
    monkeypatch.setattr(state, "_stamp", observed.next_root)
    monkeypatch.setattr(state, "_exchange", observed.exchange)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    address = "\0trader-si9-init-test-" + os.urandom(8).hex()  # abstract: no file, no path
    listener.bind(address)
    listener.listen(1)
    monkeypatch.setattr(state, "ADDRESS", address)
    try:
        yield observed
    finally:
        listener.close()


def live_role() -> Mapping[str, object]:
    return {"pid": 1, "role": "sbox", "stage": "LIVE"}


def run_init() -> int:
    return state.run_init(("init",), clock=Clock(), live_role=live_role, basis=BASIS)


def refused_cause(excinfo: pytest.ExceptionInfo[BaseException]) -> str:
    """The fixed outer refusal and its preserved inner fixed cause."""
    assert str(excinfo.value) == "sbox init unconfirmed"
    return str(excinfo.value.__context__)


def open_descriptors() -> set[str]:
    return {entry.name for entry in Path("/proc/self/fd").iterdir()}


def test_a_bound_receipt_is_finalized_and_a_rerun_never_claims_bound(
    native: Native, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review F3: with INIT_RESULT present the daemon is not contacted and BOUND is not said."""
    before = open_descriptors()
    assert run_init() == 0
    assert capsys.readouterr().out == "BOUND\n"
    [(verb, payload, links)] = native.exchanged
    raw_intent = native.world.record("INIT_INTENT").read_bytes()
    assert verb == "init"
    assert payload == {
        "format": "trader.sbox-init-request.v1",
        "intent_sha256": hashlib.sha256(raw_intent).hexdigest(),
        "state_id": state.parse_init_intent(raw_intent)["state_id"],
    }
    assert links == tuple(
        str(native.world.record(name)) for name in ("INIT_INTENT", "pins.json", "INIT_BASIS")
    )
    result = native.world.record("INIT_RESULT")
    assert result.read_bytes() == state.canonical(bound_answer(payload))
    assert (result.stat().st_mode & 0o7777, result.stat().st_nlink) == (0o400, 1)
    assert open_descriptors() == before

    def forbidden(*_args: object, **_kwargs: object) -> dict[str, object]:
        raise AssertionError("a finalized init never re-runs the daemon transaction")

    native.answer = forbidden
    assert run_init() == state.INIT_FINALIZED_EXIT == 78
    out = capsys.readouterr().out
    assert out == "FINALIZED\n"
    assert "BOUND" not in out
    assert len(native.exchanged) == 1
    assert open_descriptors() == before


def test_a_rerun_with_a_finalization_record_of_other_records_is_refused(native: Native) -> None:
    assert run_init() == 0
    replace_0400(
        native.world.record("INIT_RESULT"),
        state.canonical({**bound_answer(native.exchanged[0][1]), "state_id": "f" * 32}),
    )
    with pytest.raises(state.InitControlError) as excinfo:
        run_init()
    assert refused_cause(excinfo) == "init answer refused"
    assert len(native.exchanged) == 1


def test_a_daemon_outside_roots_pid_namespace_is_refused(native: Native) -> None:
    native.roots = [{**STAMP, "pid": 1, "namespace": "pid:[4026532000]"}]
    with pytest.raises(state.InitControlError) as excinfo:
        run_init()
    assert refused_cause(excinfo) == "init namespace differs"
    assert native.exchanged == []
    assert not native.world.record("INIT_RESULT").exists()


def test_a_daemon_generation_change_during_the_exchange_is_refused(native: Native) -> None:
    first = {**STAMP, "namespace": "pid:[4026531836]"}
    native.peers = [first, {**first, "start_ticks": 12}]
    with pytest.raises(state.InitControlError) as excinfo:
        run_init()
    assert refused_cause(excinfo) == "init daemon generation changed"
    assert not native.world.record("INIT_RESULT").exists()


def test_a_held_record_changing_during_the_exchange_is_refused(native: Native) -> None:
    pins = native.world.record("pins.json")
    native.on_exchange = lambda: os.utime(pins, ns=(1_000_000_000, 1_000_000_000))
    with pytest.raises(state.InitControlError) as excinfo:
        run_init()
    assert refused_cause(excinfo) == "init held record changed"
    assert not native.world.record("INIT_RESULT").exists()


@pytest.mark.parametrize("moved", ["mount", "session"])
def test_changed_mount_or_root_session_before_completion_is_refused(
    native: Native, moved: str
) -> None:
    if moved == "mount":
        native.mounts = [list(MOUNT_ROW), [*MOUNT_ROW[:3], "rw,relatime"]]
    else:
        first = {**STAMP, "pid": 1, "namespace": "pid:[4026531836]"}
        native.roots = [first, {**first, "start_ticks": 99}]
    with pytest.raises(state.InitControlError) as excinfo:
        run_init()
    assert refused_cause(excinfo) == "init custody changed"
    assert not native.world.record("INIT_RESULT").exists()


def test_the_root_exchange_refuses_any_other_verb_before_sending() -> None:
    left, right = socket.socketpair()
    with left, right:
        with pytest.raises(state.ImportControlError, match=r"^root exchange verb refused$"):
            state._exchange(left, {}, (0, 1, 2), Clock(), verb="trust.repin")
        right.settimeout(0.0)
        with pytest.raises(BlockingIOError):
            right.recv(1)  # nothing, not even a frame prefix, was sent


# --- open_init_metadata: Root-finalized records for the ordinary start -----------------------


def test_ordinary_start_metadata_is_none_until_root_finalized(
    native: Native, monkeypatch: pytest.MonkeyPatch
) -> None:
    del native
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    assert state.open_init_metadata() is None


def test_ordinary_start_metadata_hands_out_exactly_the_three_held_records(
    native: Native,
) -> None:
    assert run_init() == 0
    before = open_descriptors()
    returned = state.open_init_metadata()
    assert returned is not None
    try:
        links = tuple(str(Path(f"/proc/self/fd/{fd}").readlink()) for fd in returned)
        assert links == tuple(
            str(native.world.record(name)) for name in ("INIT_INTENT", "pins.json", "INIT_BASIS")
        )
    finally:
        for fd in returned:
            os.close(fd)
    assert open_descriptors() == before


def test_ordinary_start_metadata_refuses_pins_that_differ_from_the_finalized_intent(
    native: Native,
) -> None:
    assert run_init() == 0
    replace_0400(native.world.record("pins.json"), PINS.replace(b'"seq":1', b'"seq":2'))
    before = open_descriptors()
    with pytest.raises(state.InitControlError) as excinfo:
        state.open_init_metadata()
    assert str(excinfo.value) == "init metadata refused"
    assert str(excinfo.value.__context__) == "init metadata differs"
    assert open_descriptors() == before
