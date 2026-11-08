"""The binding only through the actual Linux FileVault: generation CAS and authenticated readback.

Synthetic public fixtures in tmp directories; no Root admission, no import, no READY claim.
"""

import hashlib
import os
from pathlib import Path

import pytest

from tests.safebox.vault.writer_support import ManualClock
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
    StateBinding,
    StateBindingError,
    encode_binding,
    read_binding,
    write_binding,
)
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vaultkey import VaultKey

BINDING = StateBinding(
    sbox_db_genesis_sha256=hashlib.sha256(b"actual first ledger row").hexdigest(),
    pins_sha256=hashlib.sha256(b"held trust pins").hexdigest(),
    state_id="0123456789abcdef0123456789abcdef",
)
OTHER = StateBinding(
    sbox_db_genesis_sha256=hashlib.sha256(b"another ledger row").hexdigest(),
    pins_sha256=BINDING.pins_sha256,
    state_id=BINDING.state_id,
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


def test_absent_binding_reads_as_none(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys())
    assert read_binding(vault) is None


def test_write_once_commits_one_generation_and_reads_back_authenticated(tmp_path: Path) -> None:
    material = keys()
    vault = imported(tmp_path / "state", material)
    before = vault.generation()
    receipt = write_binding(vault, BINDING)
    assert receipt.committed
    assert receipt.generation == before + 1
    assert vault.generation() == before + 1
    assert vault.check().entry_count == 2
    with vault.fetch("example") as value:
        assert value.reveal() == b"synthetic public fixture"
    fresh = reopen(tmp_path / "state", material)
    assert read_binding(fresh) == BINDING
    with fresh.fetch(BINDING_ENTRY) as value:
        assert value.reveal() == (
            b'{"pins_sha256":"' + BINDING.pins_sha256.encode()
            + b'","sbox_db_genesis_sha256":"' + BINDING.sbox_db_genesis_sha256.encode()
            + b'","state_id":"' + BINDING.state_id.encode() + b'"}'
        )  # fmt: skip


def test_identical_retry_returns_the_same_result_without_a_publication(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys())
    first = write_binding(vault, BINDING)
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    again = write_binding(vault, BINDING)
    assert not again.committed
    assert again.generation == first.generation
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_a_different_existing_binding_is_refused_and_left_unchanged(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys())
    write_binding(vault, BINDING)
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    generation = vault.generation()
    with pytest.raises(StateBindingError, match=r"^state binding differs$"):
        write_binding(vault, OTHER)
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image
    assert vault.generation() == generation
    assert read_binding(vault) == BINDING


def test_a_stored_value_outside_the_codec_is_never_a_missing_binding(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys())
    with Secret(b'{"state_id":"0123456789abcdef0123456789abcdef"}') as value:
        vault.store(BINDING_ENTRY, value)
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    with pytest.raises(StateBindingError, match=r"^state record refused$"):
        read_binding(vault)
    with pytest.raises(StateBindingError, match=r"^state record refused$"):
        write_binding(vault, BINDING)
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_a_concurrent_publication_is_the_original_generation_cas_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
        write_binding(vault, BINDING)
    monkeypatch.undo()
    assert read_binding(vault) is None
    assert vault.exists("racer")


def test_a_missing_vault_is_refused_and_never_created(tmp_path: Path) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    state.chmod(0o700)
    vault = FileVault(
        str(state), keys(), expected_uid=os.getuid(), namespace="trader", clock=ManualClock(1)
    )
    with pytest.raises(VaultFileAbsentError):
        read_binding(vault)
    with pytest.raises(VaultFileAbsentError):
        write_binding(vault, BINDING)
    assert sorted(item.name for item in state.iterdir()) == []


def test_a_vault_under_another_key_is_the_owners_refusal(tmp_path: Path) -> None:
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
        write_binding(foreign, BINDING)
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_a_foreign_namespace_or_object_is_refused_before_any_io(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys(), namespace="trader-test-0011223344556677")
    image = (tmp_path / "state" / "vault.tv1").read_bytes()
    for target in (vault, object()):
        with pytest.raises(StateBindingError, match=r"^state binding custody refused$"):
            read_binding(target)  # type: ignore[arg-type]  # Deliberate invalid DATA.
        with pytest.raises(StateBindingError, match=r"^state binding custody refused$"):
            write_binding(target, BINDING)  # type: ignore[arg-type]  # Deliberate invalid DATA.
    assert (tmp_path / "state" / "vault.tv1").read_bytes() == image


def test_only_a_state_binding_is_written(tmp_path: Path) -> None:
    vault = imported(tmp_path / "state", keys())
    with pytest.raises(StateBindingError, match=r"^state binding refused$"):
        write_binding(vault, {"state_id": BINDING.state_id})  # type: ignore[arg-type]  # DATA.
    assert read_binding(vault) is None


def test_an_unconfirmed_commit_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vault = imported(tmp_path / "state", keys())
    original = FileVault.batch

    def unconfirmed(self: FileVault, *args: object, **kwargs: object) -> CommitReceipt:
        receipt = original(self, *args, **kwargs)  # type: ignore[arg-type]
        return CommitReceipt(receipt.generation, committed=False)

    monkeypatch.setattr(FileVault, "batch", unconfirmed)
    with pytest.raises(StateBindingError, match="commit unconfirmed"):
        write_binding(vault, BINDING)


def test_a_readback_that_differs_after_the_commit_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    original = FileVault.fetch
    calls = {"n": 0}

    def foreign_after_commit(self: FileVault, name: str) -> Secret:
        calls["n"] += 1
        if name == BINDING_ENTRY and calls["n"] > 1:
            return Secret(encode_binding(OTHER))
        return original(self, name)

    monkeypatch.setattr(FileVault, "fetch", foreign_after_commit)
    with pytest.raises(StateBindingError, match="readback differs"):
        write_binding(vault, BINDING)


def test_the_readback_authenticates_every_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = imported(tmp_path / "state", keys())
    checked = {"n": 0}
    original = FileVault.check

    def counted(self: FileVault) -> object:
        checked["n"] += 1
        return original(self)

    monkeypatch.setattr(FileVault, "check", counted)
    write_binding(vault, BINDING)
    assert checked["n"] >= 1
    write_binding(vault, BINDING)  # the identical retry re-authenticates too
    assert checked["n"] >= 2
