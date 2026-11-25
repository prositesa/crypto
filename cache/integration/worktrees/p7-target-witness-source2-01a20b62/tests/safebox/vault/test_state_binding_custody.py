"""The binding only through the actual Linux FileVault and the actual verified sbox.db ledger.

Synthetic public fixtures in tmp directories; no Root admission, no import, no READY claim. The
writer derives the genesis hash itself from the ledger's first verified SBOX_INIT row (supplement
1c5aa56b "binding_custody"): generation CAS, authenticated readback and the genesis recheck.
"""

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.safebox.vault.writer_support import ManualClock
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind, LedgerRow
from trader_safebox.vault.errors import (
    VaultFileAbsentError,
    VaultGenerationChangedError,
    VaultUnavailableError,
)
from trader_safebox.vault.filekeys import FileKeys
from trader_safebox.vault.filevault import CommitReceipt, FileVault
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.state_binding import (
    BINDING_ENTRY,
    InitIntent,
    StateBinding,
    StateBindingError,
    binding_for,
    bound_state,
    encode_binding,
    genesis_fields,
    read_binding,
    write_binding,
)
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vaultkey import VaultKey

PINS = b'{"format":1,"pins":{},"seq":0}'
INTENT = InitIntent(
    state_id="0123456789abcdef0123456789abcdef",
    basis_sha256=hashlib.sha256(b"immutable IMAGE basis").hexdigest(),
    pins_sha256=hashlib.sha256(PINS).hexdigest(),
)
OTHER_INTENT = InitIntent(
    state_id="fedcba9876543210fedcba9876543210",
    basis_sha256=INTENT.basis_sha256,
    pins_sha256=INTENT.pins_sha256,
)


def keys(seed: bytes = b"S") -> FileKeys:
    master = VaultKey(seed * 32)
    try:
        return FileKeys(derive(master), None, ())
    finally:
        master.wipe()


def imported(path: Path, material: FileKeys, *, namespace: str = "trader") -> FileVault:
    """An existing vault holding one prior entry (the shape import-legacy leaves)."""
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    vault = FileVault.create(
        str(path), material, expected_uid=os.getuid(), namespace=namespace, clock=ManualClock(100)
    )
    with Secret(b"synthetic public fixture") as value:
        vault.store("example", value)
    return vault


def reopen(path: Path, material: FileKeys) -> FileVault:
    return FileVault.open(
        str(path), material, expected_uid=os.getuid(), namespace="trader", clock=ManualClock(200)
    )


def genesis_ledger(path: Path, intent: InitIntent = INTENT, *, at_ns: int = 500) -> Ledger:
    """A real sbox.db whose first row is the SBOX_INIT genesis of ``intent``."""
    ledger = Ledger(path, clock=ManualClock(at_ns))
    ledger.record(LedgerKind.SBOX_INIT, genesis_fields(intent))
    return ledger


def expected(ledger: Ledger, intent: InitIntent = INTENT) -> StateBinding:
    row = ledger.first_row()
    assert row is not None
    return binding_for(intent, row.sha256)


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    opened = genesis_ledger(tmp_path / "sbox.db")
    yield opened
    opened.close()


def test_absent_binding_reads_as_none(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys())
    assert read_binding(vault) is None


def test_write_once_commits_one_generation_and_reads_back_authenticated(
    tmp_path: Path, ledger: Ledger
) -> None:
    material = keys()
    vault = imported(tmp_path / "state", material)
    binding = expected(ledger)
    before = vault.generation()
    receipt = write_binding(vault, ledger, INTENT)
    assert receipt.committed
    assert receipt.generation == before + 1
    assert vault.generation() == before + 1
    assert vault.check().entry_count == 2
    with vault.fetch("example") as value:
        assert value.reveal() == b"synthetic public fixture"
    fresh = reopen(tmp_path / "state", material)
    assert read_binding(fresh) == binding
    with fresh.fetch(BINDING_ENTRY) as value:
        assert value.reveal() == (
            b'{"pins_sha256":"' + binding.pins_sha256.encode()
            + b'","sbox_db_genesis_sha256":"' + binding.sbox_db_genesis_sha256.encode()
            + b'","state_id":"' + binding.state_id.encode() + b'"}'
        )  # fmt: skip
    assert bound_state(fresh, ledger, INTENT, PINS) == binding


def test_identical_retry_returns_the_same_result_without_a_publication(
    tmp_path: Path, ledger: Ledger
) -> None:
    vault = imported(tmp_path / "state", keys())
    first = write_binding(vault, ledger, INTENT)
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    again = write_binding(vault, ledger, INTENT)
    assert not again.committed
    assert again.generation == first.generation
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_a_different_existing_binding_is_refused_and_left_unchanged(
    tmp_path: Path, ledger: Ledger
) -> None:
    vault = imported(tmp_path / "state", keys())
    write_binding(vault, ledger, INTENT)
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    generation = vault.generation()
    other = genesis_ledger(tmp_path / "other.db", at_ns=900)  # another actual genesis row
    try:
        assert expected(other) != expected(ledger)
        with pytest.raises(StateBindingError, match=r"^state binding differs$"):
            write_binding(vault, other, INTENT)
    finally:
        other.close()
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image
    assert vault.generation() == generation
    assert read_binding(vault) == expected(ledger)


def test_a_stored_value_outside_the_codec_is_never_a_missing_binding(
    tmp_path: Path, ledger: Ledger
) -> None:
    vault = imported(tmp_path / "state", keys())
    with Secret(b'{"state_id":"0123456789abcdef0123456789abcdef"}') as value:
        vault.store(BINDING_ENTRY, value)
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    with pytest.raises(StateBindingError, match=r"^state record refused$"):
        read_binding(vault)
    with pytest.raises(StateBindingError, match=r"^state record refused$"):
        write_binding(vault, ledger, INTENT)
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_a_concurrent_publication_is_the_original_generation_cas_refusal(
    tmp_path: Path, ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    original = FileVault.batch

    def racing(
        self: FileVault,
        expected_generation: int,
        *,
        stores: tuple[tuple[str, Secret], ...],
        deletes: tuple[str, ...],
    ) -> object:
        with Secret(b"another writer") as value:
            self.store("racer", value)  # publishes generation + 1 before the CAS runs
        return original(self, expected_generation, stores=stores, deletes=deletes)

    monkeypatch.setattr(FileVault, "batch", racing)
    with pytest.raises(VaultGenerationChangedError):
        write_binding(vault, ledger, INTENT)
    monkeypatch.undo()
    assert read_binding(vault) is None
    assert vault.exists("racer")


def test_a_missing_vault_is_refused_and_never_created(tmp_path: Path, ledger: Ledger) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    state.chmod(0o700)
    vault = FileVault(
        str(state), keys(), expected_uid=os.getuid(), namespace="trader", clock=ManualClock(1)
    )
    with pytest.raises(VaultFileAbsentError):
        read_binding(vault)
    with pytest.raises(VaultFileAbsentError):
        write_binding(vault, ledger, INTENT)
    assert sorted(item.name for item in state.iterdir()) == []


def test_a_vault_under_another_key_is_the_owners_refusal(tmp_path: Path, ledger: Ledger) -> None:
    imported(tmp_path / "state", keys(b"S"))
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    foreign = FileVault(
        str(tmp_path / "state"),
        keys(b"W"),
        expected_uid=os.getuid(),
        namespace="trader",
        clock=ManualClock(1),
    )
    with pytest.raises(VaultUnavailableError):
        read_binding(foreign)
    with pytest.raises(VaultUnavailableError):
        write_binding(foreign, ledger, INTENT)
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_a_foreign_namespace_or_object_is_refused_before_any_io(
    tmp_path: Path, ledger: Ledger
) -> None:
    vault = imported(tmp_path / "state", keys(), namespace="trader-test-0011223344556677")
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    for target in (vault, object()):
        with pytest.raises(StateBindingError, match=r"^state binding custody refused$"):
            read_binding(target)  # type: ignore[arg-type]  # Deliberate invalid DATA.
        with pytest.raises(StateBindingError, match=r"^state binding custody refused$"):
            write_binding(target, ledger, INTENT)  # type: ignore[arg-type]  # Deliberate DATA.
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_only_an_init_intent_and_an_actual_ledger_are_effect_inputs(
    tmp_path: Path, ledger: Ledger
) -> None:
    vault = imported(tmp_path / "state", keys())
    with pytest.raises(StateBindingError, match=r"^init intent refused$"):
        write_binding(vault, ledger, {"state_id": INTENT.state_id})  # type: ignore[arg-type]  # DATA.

    class Claimed:
        """A caller-made 'verified' first row: never a substitute for the actual Ledger."""

        def first_row(self) -> LedgerRow:
            real = ledger.first_row()
            assert real is not None
            return real

    for fake in (Claimed(), expected(ledger)):
        with pytest.raises(StateBindingError, match=r"^state binding custody refused$"):
            write_binding(vault, fake, INTENT)  # type: ignore[arg-type]  # Deliberate DATA.
    assert read_binding(vault) is None


@pytest.mark.parametrize("first", ["empty", "SBOX_START", "other_intent"])
def test_a_ledger_without_this_intents_genesis_is_refused_before_the_effect(
    tmp_path: Path, first: str
) -> None:
    vault = imported(tmp_path / "state", keys())
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    path = tmp_path / "sbox.db"
    if first == "other_intent":
        candidate = genesis_ledger(path, OTHER_INTENT)
    else:
        candidate = Ledger(path, clock=ManualClock(500))
        if first == "SBOX_START":
            candidate.record(LedgerKind.SBOX_START, {"boot_id": "x", "after_seq": 0})
    try:
        with pytest.raises(StateBindingError, match=r"^state binding genesis refused$"):
            write_binding(vault, candidate, INTENT)
    finally:
        candidate.close()
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image
    assert read_binding(vault) is None


def test_a_broken_chain_is_the_ledgers_refusal_before_the_effect(
    tmp_path: Path, ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())

    def broken(_self: Ledger) -> LedgerRow | None:
        raise LedgerError("ledger chain broken")

    monkeypatch.setattr(Ledger, "first_row", broken)
    with pytest.raises(LedgerError, match=r"^ledger chain broken$"):
        write_binding(vault, ledger, INTENT)
    monkeypatch.undo()
    assert read_binding(vault) is None


def test_a_genesis_that_moves_after_the_readback_is_refused(
    tmp_path: Path, ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    original = Ledger.first_row
    other = genesis_ledger(tmp_path / "other.db", at_ns=900)
    calls = {"n": 0}

    def moving(self: Ledger) -> LedgerRow | None:
        calls["n"] += 1
        return original(other if calls["n"] > 1 else self)

    monkeypatch.setattr(Ledger, "first_row", moving)
    try:
        with pytest.raises(StateBindingError, match=r"^state binding genesis differs$"):
            write_binding(vault, ledger, INTENT)
    finally:
        monkeypatch.undo()
        other.close()
    assert calls["n"] == 2  # rechecked before the effect and again after the readback


def test_bound_state_refuses_every_differing_held_fact(tmp_path: Path, ledger: Ledger) -> None:
    vault = imported(tmp_path / "state", keys())
    with pytest.raises(StateBindingError, match=r"^state binding missing$"):
        bound_state(vault, ledger, INTENT, PINS)
    write_binding(vault, ledger, INTENT)
    assert bound_state(vault, ledger, INTENT, PINS) == expected(ledger)
    with pytest.raises(StateBindingError, match=r"^state binding differs$"):
        bound_state(vault, ledger, INTENT, PINS + b" ")
    with pytest.raises(StateBindingError, match=r"^state binding differs$"):
        bound_state(vault, ledger, INTENT, b"")
    other = genesis_ledger(tmp_path / "other.db", at_ns=900)
    try:
        with pytest.raises(StateBindingError, match=r"^state binding differs$"):
            bound_state(vault, other, INTENT, PINS)
    finally:
        other.close()
    with pytest.raises(StateBindingError, match=r"^state binding genesis refused$"):
        bound_state(vault, ledger, OTHER_INTENT, PINS)


def test_an_unconfirmed_commit_is_refused(
    tmp_path: Path, ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    original = FileVault.batch

    def unconfirmed(self: FileVault, *args: object, **kwargs: object) -> CommitReceipt:
        receipt = original(self, *args, **kwargs)  # type: ignore[arg-type]
        return CommitReceipt(receipt.generation, committed=False)

    monkeypatch.setattr(FileVault, "batch", unconfirmed)
    with pytest.raises(StateBindingError, match="commit unconfirmed"):
        write_binding(vault, ledger, INTENT)


def test_a_readback_that_differs_after_the_commit_is_refused(
    tmp_path: Path, ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    other = genesis_ledger(tmp_path / "other.db", at_ns=900)
    foreign = expected(other)
    other.close()
    original = FileVault.fetch
    calls = {"n": 0}

    def foreign_after_commit(self: FileVault, name: str) -> Secret:
        calls["n"] += 1
        if name == BINDING_ENTRY and calls["n"] > 1:
            return Secret(encode_binding(foreign))
        return original(self, name)

    monkeypatch.setattr(FileVault, "fetch", foreign_after_commit)
    with pytest.raises(StateBindingError, match="readback differs"):
        write_binding(vault, ledger, INTENT)


def test_the_readback_authenticates_every_entry(
    tmp_path: Path, ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    checked = {"n": 0}
    original = FileVault.check

    def counted(self: FileVault) -> object:
        checked["n"] += 1
        return original(self)

    monkeypatch.setattr(FileVault, "check", counted)
    write_binding(vault, ledger, INTENT)
    assert checked["n"] >= 1
    write_binding(vault, ledger, INTENT)  # the identical retry re-authenticates too
    assert checked["n"] >= 2


def test_state_binding_custody_pins_its_subject_constants() -> None:
    assert BINDING_ENTRY == "si9_state_binding_v1"
