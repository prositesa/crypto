"""SI9 default start: the binding verifier and the normal-serve selector (Linux).

Real FileVault and sbox.db objects in tmp directories with test-owned held records (the
production records are root 0400 at fixed /data/sb paths). Normal serve is selected only with a
matching authenticated binding; anything else keeps the existing UNRESTORED maintenance. A
selected start is never READY by itself, and the no-binding IMAGE start is unchanged.
"""

import ast
import fcntl
import hashlib
import inspect
import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, suppress
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.safebox.vault.writer_support import ManualClock
from tests.support.sbox_init_intent import encode_intent
from trader_safebox import bootstrap
from trader_safebox import sbx as sbox
from trader_safebox.gate.attest import AttestError, AttestStore
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind
from trader_safebox.vault import init_owner as owner_module
from trader_safebox.vault.filekeys import FileKeys
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import (
    BoundState,
    InitOwner,
    InitRefusedError,
    held_metadata,
    initialize,
    verify_bound_held,
    verify_bound_state,
)
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.state_binding import (
    InitIntent,
    StateBindingError,
    binding_for,
    genesis_fields,
)
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.tls_owner import TlsInitOwner
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey

ROOT = Path(__file__).resolve().parents[2]
OWNER = (os.getuid(), os.getgid())


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


PINS = canonical({"format": 1, "pins": {}, "seq": 1})
CHARTER = (ROOT / "src/trader_safebox/data/BRAIN_CHARTER_V1.txt").read_bytes()
BASIS = canonical(
    {
        "files": {
            "trader_safebox/data/BRAIN_CHARTER_V1.txt": {
                "sha256": hashlib.sha256(CHARTER).hexdigest(),
                "size": len(CHARTER),
            }
        },
        "format": "trader.sbox-bootstrap-source.v1",
        "source_bytes": len(CHARTER),
        "source_files": 1,
    }
)


def keys() -> FileKeys:
    master = VaultKey(b"B" * 32)
    try:
        return FileKeys(derive(master), None, ())
    finally:
        master.wipe()


def intent_for(state_id: str) -> InitIntent:
    return InitIntent(
        state_id=state_id,
        basis_sha256=hashlib.sha256(BASIS).hexdigest(),
        pins_sha256=hashlib.sha256(PINS).hexdigest(),
    )


INTENT = intent_for("0123456789abcdef0123456789abcdef")
OTHER = intent_for("fedcba9876543210fedcba9876543210")


@dataclass
class World:
    state: Path
    material: FileKeys
    paths: tuple[str, str, str]
    fds: tuple[int, int, int]


def record(path: Path, data: bytes) -> str:
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o400)
    return str(path.resolve())


def held_records(root: Path, intent: InitIntent) -> tuple[tuple[str, str, str], tuple[int, ...]]:
    paths = (
        record(root / "releases" / "INIT_INTENT", encode_intent(intent)),
        record(root / "trust" / "pins.json", PINS),
        record(root / "releases" / "INIT_BASIS", BASIS),
    )
    return paths, tuple(os.open(path, os.O_RDONLY | os.O_CLOEXEC) for path in paths)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    material = keys()
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    state.chmod(0o700)
    vault = FileVault.create(
        str(state), material, expected_uid=os.getuid(), namespace="trader", clock=ManualClock(100)
    )
    with Secret(b"synthetic public fixture") as value:
        vault.store("example", value)
    paths, fds = held_records(tmp_path, INTENT)
    try:
        yield World(state, material, paths, fds)  # type: ignore[arg-type]  # Exactly three.
    finally:
        for fd in fds:
            os.close(fd)


def initialized(world: World) -> None:
    held = held_metadata(world.fds, owner=OWNER, paths=world.paths)
    initialize(held, world.material, state=world.state, uid=os.getuid(), clock=ManualClock(7))


def verify(world: World, fds: tuple[int, ...] | None = None, paths: object = None) -> BoundState:
    return verify_bound_state(
        world.fds if fds is None else fds,
        world.material,
        state=world.state,
        uid=os.getuid(),
        clock=ManualClock(9),
        owner=OWNER,
        paths=world.paths if paths is None else paths,  # type: ignore[arg-type]
    )


# --- the verifier ---------------------------------------------------------------------------------


def test_a_matching_authenticated_binding_is_verified(world: World) -> None:
    initialized(world)
    bound = verify(world)
    ledger = Ledger(world.state / "sbox.db", clock=ManualClock(10))
    try:
        row = ledger.first_row()
        assert row is not None
    finally:
        ledger.close()
    assert type(bound) is BoundState
    assert bound.binding == binding_for(INTENT, row.sha256)


def test_held_records_read_once_verify_like_their_descriptors(world: World) -> None:
    """The TLS init reads its three descriptors once and verifies those held records."""
    initialized(world)
    held = held_metadata(world.fds, owner=OWNER, paths=world.paths)
    bound = verify_bound_held(
        held, world.material, state=world.state, uid=os.getuid(), clock=ManualClock(9)
    )
    again = verify(world)
    assert type(bound) is BoundState
    assert bound.binding == again.binding
    for wrong in ((world.fds, world.material), (held, object())):
        with pytest.raises(InitRefusedError, match=r"^bound inputs refused$"):
            verify_bound_held(
                *wrong,  # Deliberate invalid DATA.
                state=world.state,
                uid=os.getuid(),
                clock=ManualClock(9),
            )


def test_an_existing_state_without_a_binding_is_stuck(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader_safebox.vault import init_owner as module  # noqa: PLC0415

    def crash(*_args: object) -> object:
        raise RuntimeError("power cut after the genesis")

    monkeypatch.setattr(module, "write_binding", crash)
    with pytest.raises(RuntimeError):
        initialized(world)
    monkeypatch.undo()
    with pytest.raises(StateBindingError, match=r"^state binding missing$"):
        verify(world)


def test_a_missing_sbox_db_is_refused_and_never_created(world: World) -> None:
    initialized(world)
    (world.state / "sbox.db").unlink()
    for sidecar in ("sbox.db-wal", "sbox.db-shm"):
        (world.state / sidecar).unlink(missing_ok=True)
    with pytest.raises(FileNotFoundError):
        verify(world)
    assert not (world.state / "sbox.db").exists()


def test_reopened_foreign_genesis_refuses_before_journal_or_start_effects(
    world: World, tmp_path: Path
) -> None:
    initialized(world)
    bound = verify(world)
    for name in ("sbox.db", "sbox.db-wal", "sbox.db-shm"):
        (world.state / name).unlink(missing_ok=True)
    clock = ManualClock(999)
    ledger = Ledger(world.state / "sbox.db", clock=clock)
    try:
        ledger.record(LedgerKind.SBOX_INIT, genesis_fields(OTHER))
        original = ledger.first_row()
        assert original is not None
        assert original.sha256 != bound.binding.sbox_db_genesis_sha256
    finally:
        ledger.close()
    run = tmp_path / "run"
    run.mkdir()
    layout = sbox.Layout(world.state, run, "\0ledger-gate", "\0ledger-root")
    seams = replace(sbox.default_seams(), bound_state=bound)
    with pytest.raises(LedgerError, match="SBOX_START_GENESIS_REFUSED"):
        sbox.serve(layout, clock=clock, boot_id="fixture-boot", stop=threading.Event(), seams=seams)
    assert not (world.state / "journal").exists()
    reopened = Ledger(world.state / "sbox.db", clock=clock, create=False)
    try:
        assert reopened.first_row() == original
        assert reopened.rows(LedgerKind.SBOX_START) == []
        assert reopened.rows(LedgerKind.SBOX_STOP) == []
    finally:
        reopened.close()


def test_a_binding_of_another_genesis_is_refused(world: World) -> None:
    initialized(world)
    path = world.state / "sbox.db"
    for name in ("sbox.db", "sbox.db-wal", "sbox.db-shm"):
        (world.state / name).unlink(missing_ok=True)
    replacement = Ledger(path, clock=ManualClock(999))  # same intent, another genesis row
    replacement.record(LedgerKind.SBOX_INIT, genesis_fields(INTENT))
    replacement.close()
    with pytest.raises(StateBindingError, match=r"^state binding differs$"):
        verify(world)


def test_held_records_of_another_intent_are_refused(world: World, tmp_path: Path) -> None:
    initialized(world)
    other_root = tmp_path / "other"
    other_root.mkdir(mode=0o700)  # record() makes only the leaf directories
    paths, fds = held_records(other_root, OTHER)
    try:
        with pytest.raises(StateBindingError, match=r"^state binding genesis refused$"):
            verify(world, fds, paths)
    finally:
        for fd in fds:
            os.close(fd)


def test_changed_pins_are_refused_before_the_vault(world: World) -> None:
    initialized(world)
    pins = Path(world.paths[1])
    pins.chmod(0o600)
    pins.write_bytes(PINS.replace(b'"seq":1', b'"seq":2'))
    pins.chmod(0o400)
    fds = (
        world.fds[0],
        os.open(world.paths[1], os.O_RDONLY | os.O_CLOEXEC),
        world.fds[2],
    )
    try:
        with pytest.raises(InitRefusedError, match=r"^init metadata differs$"):
            verify(world, fds)
    finally:
        os.close(fds[1])


def test_a_vault_under_another_key_is_refused(world: World) -> None:
    initialized(world)
    master = VaultKey(b"W" * 32)
    try:
        foreign = FileKeys(derive(master), None, ())
    finally:
        master.wipe()
    from trader_safebox.vault.errors import VaultUnavailableError  # noqa: PLC0415

    with pytest.raises(VaultUnavailableError):
        verify_bound_state(
            world.fds,
            foreign,
            state=world.state,
            uid=os.getuid(),
            clock=ManualClock(9),
            owner=OWNER,
            paths=world.paths,
        )


@pytest.mark.parametrize("kind", ["symlink", "second-link"])
def test_a_symlinked_or_hard_linked_sbox_db_is_refused(
    world: World, tmp_path: Path, kind: str
) -> None:
    """Review F2: the verifier opens only the single-link regular sbox.db it names."""
    initialized(world)
    path = world.state / "sbox.db"
    if kind == "symlink":
        moved = tmp_path / "moved.db"
        path.rename(moved)
        path.symlink_to(moved)
    else:
        os.link(path, tmp_path / "second-link.db")
    with pytest.raises(InitRefusedError, match=r"^bound ledger refused$"):
        verify(world)


def test_the_verifier_takes_only_actual_file_keys(world: World) -> None:
    initialized(world)
    with pytest.raises(InitRefusedError, match=r"^bound inputs refused$"):
        verify_bound_state(
            world.fds,
            object(),  # type: ignore[arg-type]  # Deliberate DATA.
            state=world.state,
            uid=os.getuid(),
            clock=ManualClock(9),
            owner=OWNER,
            paths=world.paths,
        )


# --- review round 3 finding 3: the verifier opens only the existing sbox.db (create=False) -------


def _without_ledger(state: Path) -> None:
    for name in ("sbox.db", "sbox.db-wal", "sbox.db-shm"):
        (state / name).unlink(missing_ok=True)


def _all_names(state: Path) -> list[str]:
    return sorted(item.name for item in state.iterdir())


def _ledger_names(state: Path) -> list[str]:
    # SQLite's operational WAL/SHM sidecars are not ledger state.
    return sorted(i.name for i in state.iterdir() if not i.name.endswith(("-wal", "-shm")))


def _no_ledger_open(*_args: object, **_kwargs: object) -> Ledger:
    raise AssertionError("no SQLite open of an empty sbox.db")


def test_an_empty_sbox_db_is_refused_before_any_sqlite_open(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialized(world)
    _without_ledger(world.state)
    path = world.state / "sbox.db"
    path.write_bytes(b"")
    names = _all_names(world.state)
    monkeypatch.setattr(owner_module, "Ledger", _no_ledger_open)
    with pytest.raises(InitRefusedError, match=r"^bound ledger refused$"):
        verify(world)
    assert path.read_bytes() == b""  # no WAL switch, no CREATE TABLE written into it
    assert _all_names(world.state) == names  # nothing created, not even a sidecar


def _foreign_sqlite(path: Path, journal: str) -> None:
    import sqlite3  # noqa: PLC0415 -- Test-only outside SQLite file, never the Ledger owner.
    from contextlib import closing  # noqa: PLC0415

    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        assert db.execute(f"PRAGMA journal_mode={journal}").fetchone() == (journal,)
        db.execute("CREATE TABLE notes (body TEXT)")
        db.execute("INSERT INTO notes VALUES ('foreign')")


def _sqlite_tables(path: Path) -> list[str]:
    import sqlite3  # noqa: PLC0415
    from contextlib import closing  # noqa: PLC0415

    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return sorted(name for (name,) in db.execute("SELECT name FROM sqlite_master"))


@pytest.mark.parametrize("journal", ["delete", "wal"])
def test_the_verifier_never_writes_the_ledger_schema_into_a_foreign_sqlite_file(
    world: World, journal: str
) -> None:
    initialized(world)
    _without_ledger(world.state)
    path = world.state / "sbox.db"
    _foreign_sqlite(path, journal)
    image, names = path.read_bytes(), _ledger_names(world.state)
    assert _sqlite_tables(path) == ["notes"]
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        verify(world)
    assert path.read_bytes() == image
    assert _sqlite_tables(path) == ["notes"]
    assert _ledger_names(world.state) == names


def test_the_verifier_never_recreates_an_sbox_db_unlinked_after_its_lstat(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialized(world)
    real = Ledger

    def vanishing(target: Path, *, clock: ManualClock, create: bool = True) -> Ledger:
        _without_ledger(world.state)  # unlinked after the verifier's lstat, before the connect
        return real(target, clock=clock, create=create)

    monkeypatch.setattr(owner_module, "Ledger", vanishing)
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        verify(world)
    assert not any(item.name.startswith("sbox.db") for item in world.state.iterdir())


@pytest.mark.parametrize("damage", ["replaced", "second-link", "unlinked"])
def test_the_verifier_refuses_an_sbox_db_name_changed_after_the_open(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """_same_ledger after the open: a new inode, a second link or a vanished name is refused."""
    initialized(world)
    path = world.state / "sbox.db"
    image = path.read_bytes()

    def changing(target: Path, *, clock: ManualClock, create: bool = True) -> Ledger:
        assert (target, create) == (path, False)
        ledger = Ledger(target, clock=clock, create=create)
        if damage == "replaced":
            target.rename(tmp_path / "opened.db")  # an exact byte copy takes the name
            target.write_bytes(image)
        elif damage == "second-link":
            os.link(target, tmp_path / "alias.db")
        else:
            target.unlink()  # never a raw FileNotFoundError
        return ledger

    monkeypatch.setattr(owner_module, "Ledger", changing)
    with pytest.raises(InitRefusedError, match=r"^init ledger refused$"):
        verify(world)
    assert path.exists() == (damage != "unlinked")  # a vanished sbox.db is never recreated


# --- the selector ---------------------------------------------------------------------------------


@pytest.fixture
def owners() -> Iterator[tuple[KeyIntake, ImportOwner, InitOwner]]:
    key = VaultKey(b"Q" * 32)
    intake = KeyIntake(key, None, ())
    importer = ImportOwner(intake, ManualClock(1))
    initializer = InitOwner(intake, ManualClock(1))
    try:
        yield intake, importer, initializer
    finally:
        initializer.close()
        importer.close()
        key.wipe()


def test_no_metadata_keeps_the_unchanged_maintenance_start(
    monkeypatch: pytest.MonkeyPatch, owners: tuple[KeyIntake, ImportOwner, InitOwner]
) -> None:
    intake, importer, initializer = owners
    seen: list[object] = []

    def maintenance(
        *, import_owner: ImportOwner, init_owner: InitOwner, tls_owner: TlsInitOwner | None
    ) -> int:
        assert tls_owner is None
        seen.append((import_owner, init_owner))
        return 78

    def forbidden(*_args: object) -> object:
        raise AssertionError("no binding check or normal serve without the held slots")

    monkeypatch.setattr(sbox, "bootstrap_maintenance", maintenance)
    monkeypatch.setattr(sbox, "bootstrap_bound", forbidden)
    monkeypatch.setattr(bootstrap, "_bound", forbidden)
    assert bootstrap._start(intake, None, importer, initializer) == 78
    assert seen == [(importer, initializer)]


def test_an_unverified_binding_keeps_the_maintenance_start(
    monkeypatch: pytest.MonkeyPatch, owners: tuple[KeyIntake, ImportOwner, InitOwner]
) -> None:
    intake, importer, initializer = owners
    seen: list[str] = []
    monkeypatch.setattr(bootstrap, "_bound", lambda _intake, _metadata: None)

    def maintenance(**_owners: object) -> int:
        seen.append("maintenance")
        return 78

    monkeypatch.setattr(sbox, "bootstrap_maintenance", maintenance)

    def forbidden(_bound: object) -> int:
        raise AssertionError("an unverified binding never selects normal serve")

    monkeypatch.setattr(sbox, "bootstrap_bound", forbidden)
    assert bootstrap._start(intake, (4, 5, 6), importer, initializer) == 78
    assert seen == ["maintenance"]


def test_only_a_verified_binding_selects_normal_serve(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    owners: tuple[KeyIntake, ImportOwner, InitOwner],
) -> None:
    intake, importer, initializer = owners
    initialized(world)
    bound = verify(world)
    seen: list[object] = []
    monkeypatch.setattr(bootstrap, "_bound", lambda _intake, _metadata: bound)

    def normal(value: object, *, tls_owner: TlsInitOwner | None) -> int:
        assert tls_owner is None
        seen.append(value)
        return 0

    monkeypatch.setattr(sbox, "bootstrap_bound", normal)

    def forbidden(**_owners: object) -> int:
        raise AssertionError("a verified binding does not fall back to maintenance")

    monkeypatch.setattr(sbox, "bootstrap_maintenance", forbidden)
    assert bootstrap._start(intake, (4, 5, 6), importer, initializer) == 0
    assert seen == [bound]


def test_the_bound_check_refuses_and_closes_test_owned_slots(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key = VaultKey(b"Q" * 32)
    paths, fds = held_records(tmp_path, INTENT)
    try:
        assert bootstrap._bound(KeyIntake(key, None, ()), fds) is None  # type: ignore[arg-type]
    finally:
        key.wipe()
    assert capsys.readouterr().err == "SBOX_BINDING_UNVERIFIED\n"
    for fd in fds:
        with pytest.raises(OSError):  # noqa: PT011 -- EBADF: the slots were closed.
            os.fstat(fd)
    assert all(Path(path).exists() for path in paths)


@pytest.mark.parametrize("layout", ["none", "partial", "test-owned"])
def test_metadata_slots_are_all_root_records_or_none(tmp_path: Path, layout: str) -> None:
    paths, fds = held_records(tmp_path, INTENT)
    pid = os.fork()
    if pid == 0:  # pragma: no cover -- Child reports through its exit status only.
        code = 1
        try:
            for slot in (4, 5, 6):
                with suppress(OSError):
                    os.close(slot)
            chosen = {"none": (), "partial": fds[:1], "test-owned": fds}[layout]
            for slot, fd in zip((4, 5, 6), chosen, strict=False):
                os.dup2(fd, slot)
            result = bootstrap._metadata_slots()
            closed = True
            for slot in (4, 5, 6):
                try:
                    os.fstat(slot)
                except OSError:
                    continue
                closed = False
            code = 0 if result is None and closed else 2
        finally:
            os._exit(code)
    try:
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0
    finally:
        for fd in fds:
            os.close(fd)
    assert all(Path(path).exists() for path in paths)


def _slots_in_child(fds: tuple[int, ...], expected: tuple[str, ...] | None) -> int:
    """Fork: put ``fds`` on slots 4/5/6 and report the selector's verdict by exit status."""
    pid = os.fork()
    if pid == 0:  # pragma: no cover -- Child reports through its exit status only.
        code = 1
        try:
            high = [fcntl.fcntl(fd, fcntl.F_DUPFD, 100) for fd in fds]
            for slot in (4, 5, 6):
                with suppress(OSError):
                    os.close(slot)
            for slot, fd in zip((4, 5, 6), high, strict=True):
                os.dup2(fd, slot)
            result = bootstrap._metadata_slots()
            if expected is None:
                closed = True
                for slot in (4, 5, 6):
                    try:
                        os.fstat(slot)
                    except OSError:
                        continue
                    closed = False
                code = 0 if result is None and closed else 2
            else:
                links = tuple(str(Path(f"/proc/self/fd/{slot}").readlink()) for slot in (4, 5, 6))
                code = 0 if result == (4, 5, 6) and links == expected else 3
        finally:
            os._exit(code)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)


def test_metadata_slots_accept_exactly_three_owner_0400_readonly_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review F5: the positive selector path (the test uid stands in for root:root as DATA)."""
    assert bootstrap._METADATA_OWNER == (0, 0)
    paths, fds = held_records(tmp_path, INTENT)
    monkeypatch.setattr(bootstrap, "_METADATA_OWNER", OWNER)
    try:
        assert _slots_in_child(fds, paths) == 0
        Path(paths[2]).chmod(0o440)  # one record outside 0400: all three refused and closed
        assert _slots_in_child(fds, None) == 0
    finally:
        for fd in fds:
            os.close(fd)


def test_bound_passes_the_production_state_owner_and_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review F5: _bound never overrides the verifier's production owner or record paths."""
    calls: list[tuple[tuple[int, ...], type, dict[str, object]]] = []
    sentinel = object()

    def recorder(descriptors: tuple[int, ...], material: object, **kwargs: object) -> object:
        calls.append((descriptors, type(material), kwargs))
        return sentinel

    monkeypatch.setattr(bootstrap, "verify_bound_state", recorder)
    key = VaultKey(b"B" * 32)
    paths, fds = held_records(tmp_path, INTENT)
    try:
        assert bootstrap._bound(KeyIntake(key, None, ()), fds) is sentinel  # type: ignore[arg-type]
    finally:
        key.wipe()
    [(descriptors, material, kwargs)] = calls
    assert descriptors == fds
    assert material is FileKeys
    assert set(kwargs) == {"state", "uid", "clock"}
    assert (kwargs["state"], kwargs["uid"]) == (Path("/data/sb/state"), 1010)
    parameters = inspect.signature(verify_bound_state).parameters
    assert parameters["owner"].default == (0, 0)
    assert parameters["paths"].default == (
        "/data/sb/releases/INIT_INTENT",
        "/data/sb/trust/pins.json",
        "/data/sb/releases/INIT_BASIS",
    )
    assert capsys.readouterr().err == ""
    for fd in fds:
        with pytest.raises(OSError):  # noqa: PT011 -- EBADF: closed after a success too.
            os.fstat(fd)
    assert all(Path(path).exists() for path in paths)


def test_bound_returns_the_actual_verified_state_and_closes_its_slots(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review F5: the real verifier behind _bound succeeds on a matching existing state."""
    initialized(world)
    real = verify_bound_state

    def test_owned(descriptors: tuple[int, ...], material: FileKeys, **kwargs: object) -> object:
        return real(descriptors, material, owner=OWNER, paths=world.paths, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(bootstrap, "TARGET", world.state)
    monkeypatch.setattr(bootstrap, "SBOX_UID", os.getuid())
    monkeypatch.setattr(bootstrap, "verify_bound_state", test_owned)
    held = tuple(os.dup(fd) for fd in world.fds)
    key = VaultKey(b"B" * 32)
    try:
        bound = bootstrap._bound(KeyIntake(key, None, ()), held)  # type: ignore[arg-type]
    finally:
        key.wipe()
    assert type(bound) is BoundState
    assert bound.binding.state_id == INTENT.state_id
    assert capsys.readouterr().err == ""
    for fd in held:
        with pytest.raises(OSError):  # noqa: PT011 -- EBADF: _bound closed its slots.
            os.fstat(fd)


def test_bootstrap_bound_takes_only_a_verified_state() -> None:
    assert sbox.bootstrap_bound({"binding": "claimed"}) == 78  # type: ignore[arg-type]


def test_normal_serve_is_reachable_only_through_the_verified_selector() -> None:
    source = (ROOT / "src/trader_safebox/bootstrap.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls: dict[str, list[str]] = {}
    for function in (node for node in tree.body if isinstance(node, ast.FunctionDef)):
        calls[function.name] = [
            ast.unparse(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)
        ]
    holders = [name for name, found in calls.items() if "sbx.bootstrap_bound" in found]
    assert holders == ["_start"]
    start = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_start")
    guarded = [
        node
        for node in ast.walk(start)
        if isinstance(node, ast.If) and ast.unparse(node.test) == "bound is not None"
    ]
    assert len(guarded) == 1
    assert "sbx.bootstrap_bound" in [
        ast.unparse(node.func) for node in ast.walk(guarded[0]) if isinstance(node, ast.Call)
    ]
    assert "_bound" in calls["_start"]
    assert "verify_bound_state" in calls["_bound"]
    assert all("sbx.serve" not in found and "sbx.main" not in found for found in calls.values())


def test_attest_bound_store_refuses_lost_history_without_reseeding(world: World) -> None:
    initialized(world)
    bound = verify(world)
    path = world.state / "sbox.db"
    store = AttestStore.from_bound(bound, path, clock=ManualClock(10))
    store.close()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE attest_v1")
    with pytest.raises(AttestError, match="STORE_FAILED"):
        AttestStore.from_bound(bound, path, clock=ManualClock(11))
    with closing(sqlite3.connect(path)) as db:
        assert (
            db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='attest_v1'"
            ).fetchone()
            is None
        )
