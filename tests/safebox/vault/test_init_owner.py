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

from tests.safebox.vault.writer_support import ManualClock
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind
from trader_safebox.vault import init_owner as owner_module
from trader_safebox.vault.errors import VaultFileAbsentError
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
    encode_intent,
    read_binding,
    write_binding,
)
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


PINS = canonical(
    {
        "format": 1,
        "pins": {
            "bench": {"container": "trader-workshop", "key": "2b" * 32},
            "sbgk": {"container": "trader-sbox", "key": "1a" * 32},
        },
        "seq": 0,
    }
)
BASIS = canonical(
    {
        "files": {},
        "format": "trader.sbox-bootstrap-source.v1",
        "source_bytes": 0,
        "source_files": 0,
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
    assert set(held.table.pins) == {"sbgk", "bench"}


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
    pins = PINS if which != "pins" else PINS.replace(b'"seq":0', b'"seq":1')
    basis = BASIS if which != "basis" else BASIS.replace(b'"source_files":0', b'"source_files":1')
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
        canonical({"format": 1, "pins": {}, "seq": 0}),
        canonical(
            {
                "format": 1,
                "pins": {"sbgk": {"container": "trader-sbox", "key": "1a" * 32}},
                "seq": 0,
            }
        ),
    ],
)
def test_missing_empty_or_incomplete_pins_refuse_the_init(tmp_path: Path, pins: bytes) -> None:
    intent = intent_for(pins=pins)
    paths = (
        write_record(tmp_path / "releases" / "INIT_INTENT", encode_intent(intent)),
        write_record(tmp_path / "trust" / "pins.json", pins),
        write_record(tmp_path / "releases" / "INIT_BASIS", BASIS),
    )
    fds = tuple(os.open(path, os.O_RDONLY | os.O_CLOEXEC) for path in paths)
    try:
        with pytest.raises(InitRefusedError, match=r"^init metadata refused$"):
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
        assert ledger.head()[0] == 1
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


def test_a_missing_vault_is_refused_and_nothing_is_created(
    tmp_path: Path, records: Records
) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    state.chmod(0o700)
    with pytest.raises(VaultFileAbsentError):
        initialize(held_of(records), keys(), state=state, uid=os.getuid(), clock=ManualClock(7))
    assert sorted(item.name for item in state.iterdir()) == []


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
        assert ledger.head()[0] == 1  # the same genesis row, never a second one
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
