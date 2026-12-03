"""SI9 explicit init on real Linux FileVault and sbox.db objects in tmp directories.

Synthetic public fixtures only: the held records are owned by the test uid (the production
owner is root 0400 at fixed /data/sb paths), no Root admission or production path is touched,
and no result is READY, a confirmed slot or Root finalization.
"""

import hashlib
import json
import os
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.vault.writer_support import ManualClock
from tests.support.sbox_init_intent import encode_intent
from trader_safebox.gate import rootsock
from trader_safebox.gate.server import ServerError
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind
from trader_safebox.vault import init_owner as owner_module
from trader_safebox.vault.errors import VaultUnavailableError
from trader_safebox.vault.filekeys import FileKeys
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.init_owner import (
    HeldInit,
    InitOwner,
    InitRefusedError,
    held_metadata,
    initialize,
)
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.state_binding import (
    InitIntent,
    InitResult,
    StateBindingError,
    binding_for,
    encode_init_result,
    genesis_fields,
    read_binding,
    write_binding,
)
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


PINS = canonical({"format": 1, "pins": {}, "seq": 1})
CHARTER = (
    Path(__file__).resolve().parents[3] / "src/trader_safebox/data/BRAIN_CHARTER_V1.txt"
).read_bytes()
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
OWNER = (os.getuid(), os.getgid())


def keys(seed: bytes = b"S") -> FileKeys:
    master = VaultKey(seed * 32)
    try:
        return FileKeys(derive(master), None, ())
    finally:
        master.wipe()


def imported(path: Path, material: FileKeys) -> FileVault:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    vault = FileVault.create(
        str(path), material, expected_uid=os.getuid(), namespace="trader", clock=ManualClock(100)
    )
    with Secret(b"synthetic public fixture") as value:
        vault.store("example", value)
    return vault


def intent_for(pins: bytes = PINS, basis: bytes = BASIS) -> InitIntent:
    return InitIntent(
        state_id=secrets.token_hex(16),
        basis_sha256=hashlib.sha256(basis).hexdigest(),
        pins_sha256=hashlib.sha256(pins).hexdigest(),
    )


@dataclass
class Records:
    paths: tuple[str, str, str]
    fds: tuple[int, int, int]
    intent: InitIntent


def write_record(path: Path, data: bytes) -> str:
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o400)
    return str(path.resolve())


@pytest.fixture
def records(tmp_path: Path) -> Iterator[Records]:
    intent = intent_for()
    paths = (
        write_record(tmp_path / "releases" / "INIT_INTENT", encode_intent(intent)),
        write_record(tmp_path / "trust" / "pins.json", PINS),
        write_record(tmp_path / "releases" / "INIT_BASIS", BASIS),
    )
    fds = tuple(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC) for path in paths)
    try:
        yield Records(paths, fds, intent)  # type: ignore[arg-type]  # Exactly three opened.
    finally:
        for fd in fds:
            os.close(fd)


def held_of(records: Records) -> HeldInit:
    return held_metadata(records.fds, owner=OWNER, paths=records.paths)


# --- the three held records ---------------------------------------------------------------------


def test_held_records_are_read_and_cross_checked(records: Records) -> None:
    held = held_of(records)
    assert held.intent == records.intent
    assert held.intent_sha256 == hashlib.sha256(encode_intent(records.intent)).hexdigest()
    assert (held.pins, held.basis) == (PINS, BASIS)
    assert dict(held.table.pins) == {}


@pytest.mark.parametrize("count", [0, 1, 2, 4])
def test_exactly_three_descriptors(records: Records, count: int) -> None:
    fds = (records.fds * 2)[:count]
    with pytest.raises(InitRefusedError, match=r"^init needs three descriptors$"):
        held_metadata(fds, owner=OWNER, paths=records.paths)


def test_the_descriptors_are_in_their_fixed_order(records: Records) -> None:
    intent, pins, basis = records.fds
    with pytest.raises(InitRefusedError, match=r"^init descriptor refused$"):
        held_metadata((pins, intent, basis), owner=OWNER, paths=records.paths)


def test_a_writable_descriptor_is_refused(records: Records) -> None:
    path = Path(records.paths[1])
    path.chmod(0o600)
    writable = os.open(path, os.O_RDWR | os.O_CLOEXEC)
    path.chmod(0o400)
    try:
        with pytest.raises(InitRefusedError, match=r"^init descriptor refused$"):
            held_metadata(
                (records.fds[0], writable, records.fds[2]), owner=OWNER, paths=records.paths
            )
    finally:
        os.close(writable)


@pytest.mark.parametrize("damage", ["mode", "link", "owner"])
def test_a_record_outside_root_0400_single_link_custody_is_refused(
    records: Records, tmp_path: Path, damage: str
) -> None:
    owner = OWNER
    if damage == "mode":
        Path(records.paths[2]).chmod(0o440)
    elif damage == "link":
        os.link(records.paths[2], tmp_path / "second-link")
    else:
        owner = (0, 0)  # the production owner: these test-owned records are refused
    with pytest.raises(InitRefusedError, match=r"^init descriptor refused$"):
        held_metadata(records.fds, owner=owner, paths=records.paths)


def test_a_key_like_pipe_descriptor_is_never_accepted(records: Records) -> None:
    reader, writer = os.pipe()
    try:
        os.write(writer, b"current=not-a-real-key\nnext=\n")
        with pytest.raises(InitRefusedError, match=r"^init descriptor refused$"):
            held_metadata(
                (records.fds[0], reader, records.fds[2]), owner=OWNER, paths=records.paths
            )
    finally:
        os.close(reader)
        os.close(writer)


@pytest.mark.parametrize("which", ["pins", "basis"])
def test_records_not_hashed_by_the_intent_are_refused(tmp_path: Path, which: str) -> None:
    intent = intent_for()
    pins = PINS if which != "pins" else PINS.replace(b'"seq":1', b'"seq":2')
    basis = BASIS if which != "basis" else BASIS.replace(b'"source_files":1', b'"source_files":2')
    paths = (
        write_record(tmp_path / "releases" / "INIT_INTENT", encode_intent(intent)),
        write_record(tmp_path / "trust" / "pins.json", pins),
        write_record(tmp_path / "releases" / "INIT_BASIS", basis),
    )
    fds = tuple(os.open(path, os.O_RDONLY | os.O_CLOEXEC) for path in paths)
    try:
        with pytest.raises(InitRefusedError, match=r"^init metadata differs$"):
            held_metadata(fds, owner=OWNER, paths=paths)
    finally:
        for fd in fds:
            os.close(fd)


@pytest.mark.parametrize(
    "pins",
    [
        b"",
        canonical(
            {
                "format": 1,
                "pins": {"sbgk": {"container": "trader-sbox", "key": "1a" * 32}},
                "seq": 0,
            }
        ),
    ],
)
def test_missing_or_retired_peer_pins_refuse_the_init(tmp_path: Path, pins: bytes) -> None:
    intent = intent_for(pins=pins)
    paths = (
        write_record(tmp_path / "releases" / "INIT_INTENT", encode_intent(intent)),
        write_record(tmp_path / "trust" / "pins.json", pins),
        write_record(tmp_path / "releases" / "INIT_BASIS", BASIS),
    )
    fds = tuple(os.open(path, os.O_RDONLY | os.O_CLOEXEC) for path in paths)
    try:
        reason = "init descriptor refused" if not pins else "init metadata refused"
        with pytest.raises(InitRefusedError, match=rf"^{reason}$"):
            held_metadata(fds, owner=OWNER, paths=paths)
    finally:
        for fd in fds:
            os.close(fd)


def test_a_basis_outside_the_source_census_format_is_refused(tmp_path: Path) -> None:
    basis = canonical({"format": "trader.sbox-bootstrap-source.v2", "files": {}})
    intent = intent_for(basis=basis)
    paths = (
        write_record(tmp_path / "releases" / "INIT_INTENT", encode_intent(intent)),
        write_record(tmp_path / "trust" / "pins.json", PINS),
        write_record(tmp_path / "releases" / "INIT_BASIS", basis),
    )
    fds = tuple(os.open(path, os.O_RDONLY | os.O_CLOEXEC) for path in paths)
    try:
        with pytest.raises(InitRefusedError, match=r"^init basis refused$"):
            held_metadata(fds, owner=OWNER, paths=paths)
    finally:
        for fd in fds:
            os.close(fd)


# --- the transaction on the existing vault and sbox.db -----------------------------------------


def test_init_writes_the_genesis_then_the_binding_and_answers_bound(
    tmp_path: Path, records: Records
) -> None:
    material = keys()
    vault = imported(tmp_path / "state", material)
    before = vault.generation()
    held = held_of(records)
    result = initialize(
        held, material, state=tmp_path / "state", uid=os.getuid(), clock=ManualClock(7)
    )
    ledger = Ledger(tmp_path / "state" / "sbox.db", clock=ManualClock(8))
    try:
        row = ledger.first_row()
        assert row is not None
        assert row.kind == "SBOX_INIT"
        assert ledger.head()[0] == 2
        rows = ledger.read("SELECT revision, core, sha256, origin, bundle_sha256 FROM charter_core")
        assert rows == [
            (
                1,
                CHARTER,
                hashlib.sha256(CHARTER).hexdigest(),
                "INITIAL_IMAGE",
                records.intent.basis_sha256,
            )
        ]
    finally:
        ledger.close()
    assert result == InitResult(
        state_id=records.intent.state_id,
        intent_sha256=held.intent_sha256,
        sbox_db_genesis_sha256=row.sha256,
        pins_sha256=records.intent.pins_sha256,
        vault_generation=before + 1,
    )
    assert read_binding(vault) == binding_for(records.intent, row.sha256)
    payload = encode_init_result(result)
    assert payload["result"] == "BOUND"
    assert payload["format"] == "trader.sbox-init-result.v1"


def test_first_empty_state_uses_real_vault_create_genesis_binding_and_restart(
    tmp_path: Path, records: Records
) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    state.chmod(0o700)
    material = keys()
    held = held_of(records)
    first = initialize(held, material, state=state, uid=os.getuid(), clock=ManualClock(7))
    vault = FileVault.open(
        str(state), material, expected_uid=os.getuid(), namespace="trader", clock=ManualClock(8)
    )
    assert first.vault_generation == vault.generation() == 2
    assert read_binding(vault) == binding_for(records.intent, first.sbox_db_genesis_sha256)
    ledger = Ledger(state / "sbox.db", clock=ManualClock(9), create=False)
    try:
        row = ledger.first_row()
        assert row is not None
        assert row.kind == "SBOX_INIT"
        assert row.sha256 == first.sbox_db_genesis_sha256
        assert ledger.head()[0] == 2
    finally:
        ledger.close()
    resumed = initialize(held, material, state=state, uid=os.getuid(), clock=ManualClock(11))
    assert resumed == first
    assert vault.generation() == 2


@pytest.mark.parametrize("history", ["sbox.db", "sbox.db-wal", "vault.tv1.prev", "partial.tmp"])
def test_missing_vault_with_state_history_is_never_recreated(
    tmp_path: Path, records: Records, history: str
) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    state.chmod(0o700)
    retained = state / history
    retained.write_bytes(b"public partial initialization")
    with pytest.raises(InitRefusedError, match="init absent vault has state history"):
        initialize(held_of(records), keys(), state=state, uid=os.getuid(), clock=ManualClock(7))
    assert retained.read_bytes() == b"public partial initialization"
    assert not (state / "vault.tv1").exists()


@pytest.mark.parametrize("damage", ["wrong-key", "corrupt"])
def test_first_init_never_recreates_existing_unreadable_vault(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    state = tmp_path / "state"
    material = keys()
    imported(state, material)
    if damage == "corrupt":
        (state / "vault.tv1").write_bytes(b"public malformed ciphertext")
    else:
        material = keys(b"W")
    before = (state / "vault.tv1").read_bytes()

    def forbidden_create(*_args: object, **_kwargs: object) -> None:
        pytest.fail("existing ciphertext must never be recreated")

    monkeypatch.setattr(FileVault, "create", forbidden_create)
    with pytest.raises(VaultUnavailableError):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(7))
    assert (state / "vault.tv1").read_bytes() == before
    assert not (state / "sbox.db").exists()


def test_an_existing_ledger_of_another_genesis_is_never_overwritten(
    tmp_path: Path, records: Records
) -> None:
    material = keys()
    vault = imported(tmp_path / "state", material)
    path = tmp_path / "state" / "sbox.db"
    existing = Ledger(path, clock=ManualClock(5))
    existing.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 0})
    existing.close()
    generation = vault.generation()
    with pytest.raises(StateBindingError, match=r"^state binding genesis refused$"):
        initialize(
            held_of(records),
            material,
            state=tmp_path / "state",
            uid=os.getuid(),
            clock=ManualClock(7),
        )
    reopened = Ledger(path, clock=ManualClock(8))
    try:
        first = reopened.first_row()
        assert first is not None
        assert (first.kind, reopened.head()[0]) == ("SBOX_START", 1)
    finally:
        reopened.close()
    assert vault.generation() == generation
    assert read_binding(vault) is None


def test_a_symlinked_ledger_is_refused(tmp_path: Path, records: Records) -> None:
    material = keys()
    imported(tmp_path / "state", material)
    (tmp_path / "elsewhere.db").write_bytes(b"")
    (tmp_path / "state" / "sbox.db").symlink_to(tmp_path / "elsewhere.db")
    with pytest.raises(InitRefusedError, match=r"^init ledger refused$"):
        initialize(
            held_of(records),
            material,
            state=tmp_path / "state",
            uid=os.getuid(),
            clock=ManualClock(7),
        )
    assert (tmp_path / "elsewhere.db").read_bytes() == b""


def test_crash_after_genesis_before_binding_resumes_only_with_the_identical_intent(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    material = keys()
    vault = imported(tmp_path / "state", material)
    state = tmp_path / "state"
    original = write_binding

    def crash(*_args: object) -> object:
        raise RuntimeError("power cut after the genesis commit")

    monkeypatch.setattr(owner_module, "write_binding", crash)
    with pytest.raises(RuntimeError, match="power cut"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(7))
    monkeypatch.setattr(owner_module, "write_binding", original)
    assert read_binding(vault) is None  # STUCK: genesis without binding is never a state

    other = intent_for()
    other_paths = (
        write_record(tmp_path / "other" / "INIT_INTENT", encode_intent(other)),
        records.paths[1],
        records.paths[2],
    )
    fds = (os.open(other_paths[0], os.O_RDONLY | os.O_CLOEXEC), records.fds[1], records.fds[2])
    try:
        with pytest.raises(StateBindingError, match=r"^state binding genesis refused$"):
            initialize(
                held_metadata(fds, owner=OWNER, paths=other_paths),
                material,
                state=state,
                uid=os.getuid(),
                clock=ManualClock(9),
            )
    finally:
        os.close(fds[0])
    assert read_binding(vault) is None

    resumed = initialize(
        held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(11)
    )
    ledger = Ledger(state / "sbox.db", clock=ManualClock(12))
    try:
        assert ledger.head()[0] == 2  # the same genesis and baseline, never a second one
        row = ledger.first_row()
        assert row is not None
    finally:
        ledger.close()
    assert resumed.sbox_db_genesis_sha256 == row.sha256
    assert read_binding(vault) == binding_for(records.intent, row.sha256)


def test_crash_after_binding_before_receipt_answers_the_identical_receipt(
    tmp_path: Path, records: Records
) -> None:
    material = keys()
    imported(tmp_path / "state", material)
    state = tmp_path / "state"
    first = initialize(
        held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(7)
    )
    image = (state / "vault.tv1").read_bytes()
    again = initialize(
        held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9)
    )
    assert again == first
    assert (state / "vault.tv1").read_bytes() == image  # no second publication


def _bound(tmp_path: Path, records: Records) -> tuple[Path, FileKeys, FileVault]:
    material = keys()
    vault = imported(tmp_path / "state", material)
    state = tmp_path / "state"
    initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(7))
    return state, material, vault


def _without_ledger(state: Path) -> None:
    for name in ("sbox.db", "sbox.db-wal", "sbox.db-shm"):
        (state / name).unlink(missing_ok=True)


def _names(state: Path) -> list[str]:
    # SQLite's operational WAL/SHM sidecars are not ledger state.
    return sorted(i.name for i in state.iterdir() if not i.name.endswith(("-wal", "-shm")))


@pytest.mark.parametrize("ledger", ["missing", "empty-file", "no-rows"])
def test_a_bound_vault_never_gets_a_new_sbox_db_or_genesis(
    tmp_path: Path, records: Records, ledger: str
) -> None:
    """Review F1: the binding is read before sbox.db; a bound vault is never re-initialised."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    generation = vault.generation()
    image = (state / "vault.tv1").read_bytes()
    _without_ledger(state)
    if ledger == "empty-file":
        (state / "sbox.db").write_bytes(b"")
    elif ledger == "no-rows":
        Ledger(state / "sbox.db", clock=ManualClock(5)).close()
    before = sorted(item.name for item in state.iterdir()) if ledger == "missing" else None
    names = _names(state)
    with pytest.raises(InitRefusedError, match=r"^init bound ledger missing$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))
    if before is not None:  # nothing at all was created, not even a sidecar
        assert sorted(item.name for item in state.iterdir()) == before
        assert not (state / "sbox.db").exists()
    assert _names(state) == names
    if ledger == "empty-file":
        assert (state / "sbox.db").read_bytes() == b""
    elif ledger == "no-rows":
        reopened = Ledger(state / "sbox.db", clock=ManualClock(10))
        try:
            assert reopened.first_row() is None  # no genesis row was written
            assert reopened.head()[0] == 0
        finally:
            reopened.close()
    assert read_binding(vault) == binding
    assert vault.generation() == generation
    assert (state / "vault.tv1").read_bytes() == image


def test_a_bound_vault_refuses_a_new_intent_before_touching_sbox_db(
    tmp_path: Path, records: Records
) -> None:
    """INIT_INTENT lost after the binding: a new intent never creates sbox.db or a genesis."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    _without_ledger(state)
    other = intent_for()
    paths = (
        write_record(tmp_path / "other" / "INIT_INTENT", encode_intent(other)),
        records.paths[1],
        records.paths[2],
    )
    fds = (os.open(paths[0], os.O_RDONLY | os.O_CLOEXEC), records.fds[1], records.fds[2])
    try:
        with pytest.raises(InitRefusedError, match=r"^init binding differs$"):
            initialize(
                held_metadata(fds, owner=OWNER, paths=paths),
                material,
                state=state,
                uid=os.getuid(),
                clock=ManualClock(9),
            )
    finally:
        os.close(fds[0])
    assert not (state / "sbox.db").exists()
    assert read_binding(vault) == binding


def test_a_bound_vault_refuses_a_replacement_genesis_of_the_same_intent(
    tmp_path: Path, records: Records
) -> None:
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    _without_ledger(state)
    replacement = Ledger(state / "sbox.db", clock=ManualClock(999))  # another genesis row hash
    replacement.record(LedgerKind.SBOX_INIT, genesis_fields(records.intent))
    replacement.close()
    with pytest.raises(InitRefusedError, match=r"^init binding differs$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))
    reopened = Ledger(state / "sbox.db", clock=ManualClock(10))
    try:
        assert reopened.head()[0] == 1
    finally:
        reopened.close()
    assert read_binding(vault) == binding


def test_a_broken_ledger_chain_is_refused(tmp_path: Path, records: Records) -> None:
    material = keys()
    imported(tmp_path / "state", material)
    state = tmp_path / "state"
    initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(7))
    import sqlite3  # noqa: PLC0415 -- Test-only outside write behind the sole appender.
    from contextlib import closing  # noqa: PLC0415

    with closing(sqlite3.connect(state / "sbox.db")) as db, db:
        db.execute("UPDATE ledger SET at_ns = at_ns + 1 WHERE seq = 1")
    with pytest.raises(LedgerError, match=r"^ledger chain broken$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))


# --- review R3: the BOUND path opens only the existing single-link sbox.db of the owner ---------


def _no_ledger_open(*_args: object, **_kwargs: object) -> Ledger:
    raise AssertionError("no SQLite open of an sbox.db outside its lstat custody")


@pytest.mark.parametrize("damage", ["symlink", "hard-link", "foreign-uid"])
def test_a_bound_vault_refuses_a_ledger_outside_its_custody_before_any_open(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """Symlinked, hard-linked or foreign-uid sbox.db while bound: refused before SQLite runs."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    assert binding is not None
    generation = vault.generation()
    path = state / "sbox.db"
    uid = os.getuid()
    if damage == "symlink":
        path.rename(tmp_path / "elsewhere.db")
        path.symlink_to(tmp_path / "elsewhere.db")
        observed = tmp_path / "elsewhere.db"
    elif damage == "hard-link":
        os.link(path, tmp_path / "alias.db")
        observed = path
    else:
        uid += 1  # DATA: the lstat'ed owner differs from the bound owner uid
        observed = path
    image = observed.read_bytes()
    held = held_of(records)

    def bound_step() -> object:
        if damage == "foreign-uid":  # FileVault.open would refuse that uid first: call the step
            return owner_module._bound_ledger(
                path, held.intent, binding, uid=uid, clock=ManualClock(9)
            )
        return initialize(held, material, state=state, uid=uid, clock=ManualClock(9))

    monkeypatch.setattr(owner_module, "Ledger", _no_ledger_open)
    with pytest.raises(InitRefusedError, match=r"^init ledger refused$"):
        bound_step()
    assert observed.read_bytes() == image
    assert read_binding(vault) == binding
    assert vault.generation() == generation


def test_a_bound_ledger_name_replaced_after_the_open_is_refused(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The opened sbox.db must still be the lstat'ed file (post-open identity fence)."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    path = state / "sbox.db"
    image = path.read_bytes()

    def replacing(target: Path, *, clock: ManualClock, create: bool = True) -> Ledger:
        assert (target, create) == (path, False)
        ledger = Ledger(target, clock=clock, create=create)
        target.rename(tmp_path / "opened.db")  # an exact byte copy takes the name: a new inode
        target.write_bytes(image)
        return ledger

    monkeypatch.setattr(owner_module, "Ledger", replacing)
    with pytest.raises(InitRefusedError, match=r"^init ledger refused$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))
    assert read_binding(vault) == binding


@pytest.mark.parametrize("damage", ["second-link", "unlinked"])
def test_a_bound_ledger_linked_or_unlinked_after_the_open_is_refused(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """Review round 3 finding 4: _same_ledger's nlink and lstat-failure branches both refuse."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    generation = vault.generation()
    path = state / "sbox.db"

    def changing(target: Path, *, clock: ManualClock, create: bool = True) -> Ledger:
        assert (target, create) == (path, False)
        ledger = Ledger(target, clock=clock, create=create)
        if damage == "second-link":
            os.link(target, tmp_path / "alias.db")  # a second name appears after the open
        else:
            target.unlink()  # the name vanishes after the open: never a raw FileNotFoundError
        return ledger

    monkeypatch.setattr(owner_module, "Ledger", changing)
    with pytest.raises(InitRefusedError, match=r"^init ledger refused$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))
    assert path.exists() == (damage == "second-link")  # a vanished sbox.db is never recreated
    assert read_binding(vault) == binding
    assert vault.generation() == generation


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
def test_a_bound_vault_never_writes_the_ledger_schema_into_a_foreign_sqlite_file(
    tmp_path: Path, records: Records, journal: str
) -> None:
    """Review R3: no WAL switch, no CREATE TABLE ledger and no genesis in a non-ledger sbox.db."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    generation = vault.generation()
    _without_ledger(state)
    path = state / "sbox.db"
    _foreign_sqlite(path, journal)
    image, names = path.read_bytes(), _names(state)
    assert _sqlite_tables(path) == ["notes"]
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))
    assert path.read_bytes() == image
    assert _sqlite_tables(path) == ["notes"]
    assert _names(state) == names
    assert read_binding(vault) == binding
    assert vault.generation() == generation


def test_a_bound_ledger_unlinked_after_the_lstat_is_never_recreated(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    """sbox.db vanishing between the lstat and the open: SQLite ``mode=rw`` creates nothing."""
    state, material, vault = _bound(tmp_path, records)
    binding = read_binding(vault)
    path = state / "sbox.db"
    real = Ledger

    def vanishing(target: Path, *, clock: ManualClock, create: bool = True) -> Ledger:
        _without_ledger(state)  # unlinked after _bound_ledger's lstat, before the connect
        return real(target, clock=clock, create=create)

    monkeypatch.setattr(owner_module, "Ledger", vanishing)
    with pytest.raises(LedgerError, match=r"^existing ledger unavailable$"):
        initialize(held_of(records), material, state=state, uid=os.getuid(), clock=ManualClock(9))
    assert not path.exists()
    assert not any(item.name.startswith("sbox.db") for item in state.iterdir())  # no sidecar
    assert read_binding(vault) == binding


def test_the_owner_takes_only_an_actual_intake_and_an_admitted_lease(records: Records) -> None:
    with pytest.raises(InitRefusedError, match=r"^init intake refused$"):
        InitOwner(object(), ManualClock(1))  # type: ignore[arg-type]  # Deliberate DATA.
    key = VaultKey(b"K" * 32)
    owner = InitOwner(KeyIntake(key, None, ()), ManualClock(1))
    try:
        payload = {
            "format": "trader.sbox-init-request.v1",
            "state_id": "a" * 32,
            "intent_sha256": "b" * 64,
        }
        with pytest.raises(InitRefusedError, match=r"^native admitted init required$"):
            owner.handle(object(), payload, records.fds)  # type: ignore[arg-type]
        assert not key.is_wiped
    finally:
        owner.close()
        key.wipe()
    with pytest.raises(InitRefusedError, match=r"^init owner unavailable$"):
        owner.handle(object(), {}, records.fds)  # type: ignore[arg-type]


# --- review F2: causal controls of the daemon-side refusals --------------------------------------


@pytest.fixture
def root_lease() -> Iterator[object]:
    """A socketpair-backed admitted root.sock lease (DATA: not a native Root peer)."""
    peer_end, lease = lease_for("root.sock", "root")
    try:
        yield lease
    finally:
        peer_end.close()
        if not lease.closed:
            lease.close()


def _request(records: Records, **change: str) -> dict[str, object]:
    raw = encode_intent(records.intent)
    return {
        "format": "trader.sbox-init-request.v1",
        "state_id": records.intent.state_id,
        "intent_sha256": hashlib.sha256(raw).hexdigest(),
        **change,
    }


def _test_owned_records(monkeypatch: pytest.MonkeyPatch, records: Records) -> None:
    real = held_metadata

    def test_owned(descriptors: tuple[int, ...]) -> HeldInit:
        return real(descriptors, owner=OWNER, paths=records.paths)

    monkeypatch.setattr(owner_module, "held_metadata", test_owned)


def test_a_process_outside_the_native_1010_runtime_is_refused(
    root_lease: object, records: Records
) -> None:
    assert os.getresuid() != (1010, 1010, 1010)  # the test runner is not the sbox process
    with pytest.raises(InitRefusedError, match=r"^init native process refused$"):
        owner_module._admitted(root_lease, _request(records), records.fds)  # type: ignore[arg-type]


def test_a_non_1010_owner_process_is_refused_even_with_a_root_lease(
    root_lease: object, records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(owner_module, "_native_runtime", lambda: None)  # DATA: not native proof
    _test_owned_records(monkeypatch, records)
    with pytest.raises(InitRefusedError, match=r"^init native owner refused$"):
        owner_module._admitted(root_lease, _request(records), records.fds)  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["state_id", "intent_sha256"])
def test_a_request_not_correlated_with_the_held_intent_is_refused(
    root_lease: object, records: Records, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    monkeypatch.setattr(owner_module, "_native_runtime", lambda: None)
    monkeypatch.setattr(os, "getresuid", lambda: (1010, 1010, 1010))  # DATA: not a UID drop
    _test_owned_records(monkeypatch, records)
    other = {"state_id": "c" * 32, "intent_sha256": "d" * 64}[field]
    assert owner_module._admitted(root_lease, _request(records), records.fds).intent == (  # type: ignore[arg-type]
        records.intent
    )
    with pytest.raises(InitRefusedError, match=r"^init request differs$"):
        owner_module._admitted(root_lease, _request(records, **{field: other}), records.fds)  # type: ignore[arg-type]


def test_a_record_changing_while_it_is_read_is_refused(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.pread
    paths = records.paths

    def changing(descriptor: int, size: int, offset: int) -> bytes:
        data = real(descriptor, size, offset)
        for path in paths:
            os.utime(path, ns=(1_000_000_000, 1_000_000_000))  # the held inode's times move
        return data

    monkeypatch.setattr(os, "pread", changing)
    with pytest.raises(InitRefusedError, match=r"^init descriptor changed$"):
        held_metadata(records.fds, owner=OWNER, paths=records.paths)


def test_the_transaction_takes_only_held_records_and_file_keys(
    tmp_path: Path, records: Records
) -> None:
    material = keys()
    imported(tmp_path / "state", material)
    state = tmp_path / "state"
    for held, keyset in ((object(), material), (held_of(records), object())):
        with pytest.raises(InitRefusedError, match=r"^init inputs refused$"):
            initialize(held, keyset, state=state, uid=os.getuid(), clock=ManualClock(7))  # type: ignore[arg-type]
    assert not (state / "sbox.db").exists()


def test_the_owner_cannot_be_closed_from_its_own_init_job(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = VaultKey(b"K" * 32)
    owner = InitOwner(KeyIntake(key, None, ()), ManualClock(1))
    seen: list[str] = []

    def closing(*_args: object) -> HeldInit:
        try:
            owner.close()
        except InitRefusedError as error:
            seen.append(str(error))
            raise
        raise AssertionError("a self-close must be refused")

    monkeypatch.setattr(owner_module, "_admitted", closing)
    try:
        with pytest.raises(InitRefusedError, match=r"^init owner self-close refused$"):
            owner.handle(object(), {}, records.fds)  # type: ignore[arg-type]
        assert seen == ["init owner self-close refused"]
        assert not key.is_wiped
    finally:
        owner.close()  # the outside close still completes after the job left
        key.wipe()
    with pytest.raises(InitRefusedError, match=r"^init owner unavailable$"):
        owner.handle(object(), {}, records.fds)  # type: ignore[arg-type]


def _never(*_args: object) -> dict[str, object]:
    raise AssertionError("no init owner runs without root's init verb")


@pytest.mark.parametrize(
    ("verbs", "with_importer"),
    [
        (frozenset({"restore", "vault.import_legacy"}), False),
        (frozenset({"restore", "vault.import_legacy"}), True),
        (frozenset({"init", "restore"}), True),
    ],
)
def test_the_init_handler_needs_its_verbs_in_roots_matrix_row(
    monkeypatch: pytest.MonkeyPatch, verbs: frozenset[str], with_importer: bool
) -> None:
    """Review F2: composition refuses when root's pinned row lacks init (or the import verb)."""
    assert {"init", "vault.import_legacy"} <= rootsock.root_verbs()
    monkeypatch.setattr(rootsock, "root_verbs", lambda: verbs)
    with pytest.raises(ServerError, match=r"^root init verb unavailable$"):
        rootsock.serve_root_init(_never, ManualClock(1), importer=_never if with_importer else None)


def test_genesis_and_charter_rollback_together_on_baseline_failure(
    tmp_path: Path, records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader_safebox.consent import charter  # noqa: PLC0415 -- Inject failure at the actual transaction seam.

    material = keys()
    vault = imported(tmp_path / "state", material)

    def fail(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("baseline write failed")

    monkeypatch.setattr(charter, "_seed_initial_in", fail)
    with pytest.raises(RuntimeError, match="baseline write failed"):
        initialize(
            held_of(records),
            material,
            state=tmp_path / "state",
            uid=os.getuid(),
            clock=ManualClock(7),
        )
    assert read_binding(vault) is None
    ledger = Ledger(tmp_path / "state" / "sbox.db", clock=ManualClock(8))
    try:
        assert ledger.first_row() is None
    finally:
        ledger.close()


def test_bound_init_never_reseeds_a_lost_charter_row(tmp_path: Path, records: Records) -> None:
    from trader_safebox.consent.charter import CharterError, CharterStore  # noqa: PLC0415 -- Actual existing owner, not a reconstructed baseline.
    from trader_safebox.gate.web import Devices  # noqa: PLC0415 -- Same test ledger's real device store.

    material = keys()
    imported(tmp_path / "state", material)
    held = held_of(records)
    initial = initialize(
        held, material, state=tmp_path / "state", uid=os.getuid(), clock=ManualClock(7)
    )
    ledger = Ledger(tmp_path / "state" / "sbox.db", clock=ManualClock(8))
    try:
        with ledger.transaction() as tx:
            tx.change("DELETE FROM charter_core")
        assert ledger.read("SELECT revision FROM charter_core") == []
        assert len(ledger.timeline((LedgerKind.CHARTER_BASELINE,))) == 1
    finally:
        ledger.close()
    resumed = initialize(
        held, material, state=tmp_path / "state", uid=os.getuid(), clock=ManualClock(9)
    )
    assert resumed.sbox_db_genesis_sha256 == initial.sbox_db_genesis_sha256
    ledger = Ledger(tmp_path / "state" / "sbox.db", clock=ManualClock(10))
    devices = Devices(tmp_path / "state" / "sbox.db")
    try:
        assert ledger.read("SELECT revision FROM charter_core") == []
        assert len(ledger.timeline((LedgerKind.CHARTER_BASELINE,))) == 1
        with pytest.raises(CharterError):
            CharterStore(ledger, devices, ManualClock(10), max_core_bytes=3072).history()
    finally:
        devices.close()
        ledger.close()
