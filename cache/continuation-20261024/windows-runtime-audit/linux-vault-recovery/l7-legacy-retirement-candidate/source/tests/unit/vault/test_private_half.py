"""Private-half access at the native authenticated FileVault entry-opener boundary.

The portable command/key laws below retain the former backend witnesses. The spy wraps the
actual held open_entry_record consumer, so metadata-only operations and private decrypts are
distinguished. Native index-only exists/names/delete never decrypt an entry; only successful
verify/signer/generate read-back decrypt the private entry. No Windows adapter or skip is used.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.unit.vault.support import run
from tests.unit.vault.test_vault_contract import LinuxVaultCase, linux_case
from trader.admin.vault import fileformat as crypto
from trader.admin.vault import filevault as owner
from trader.admin.vault.errors import KeyExistsError, KeyNotFoundError
from trader.admin.vault.fileformat import open_entry_record
from trader.admin.vault.filevault import FileVault
from trader.admin.vault.keypairs import KeyManager, KeyStatus, private_entry, record_entry
from trader.admin.vault.secret import Secret

LABEL = "binance_read"
OTHER_LABEL = "binance_trade"
API_KEY_ID = "Ab1" * 21 + "x"


@dataclass
class Pair:
    """A real native pair and the exact entries decrypted by its held opener."""

    vault: FileVault
    keys: KeyManager
    decrypted: list[str]
    directory: Path

    def private_target(self, label: str = LABEL) -> str:
        return private_entry(label)

    def record_target(self, label: str = LABEL) -> str:
        return record_entry(label)

    def private_reads(self) -> list[str]:
        return [name for name in self.decrypted if name.endswith("_private")]


@pytest.fixture
def pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Pair:
    case = linux_case(tmp_path)
    keys = KeyManager(case.vault, case.clock)
    keys.generate(LABEL)
    decrypted: list[str] = []
    original = open_entry_record
    assert _same_entry_opener(vars(owner)["open_entry_record"], original)

    def observed(subkeys: crypto.Subkeys, namespace: str, record: crypto.EntryRecord) -> Secret:
        decrypted.append(record.name)
        return original(subkeys, namespace, record)

    monkeypatch.setattr(owner, "open_entry_record", observed)
    return Pair(case.vault, keys, decrypted, case.directory)


def _command(
    *argv: str, hidden: tuple[str, ...] = (), visible: tuple[str, ...] = ()
) -> Callable[[Pair], None]:
    def call(p: Pair) -> None:
        result = run(list(argv), vault=p.vault, hidden=hidden, visible=visible)
        assert result.code == 0, result.stderr

    return call


def _generate_again(p: Pair) -> None:
    with pytest.raises(KeyExistsError):
        p.keys.generate(LABEL)


# -- operations that must leave the private entry alone ---------------------------------------

NEVER_READ_THE_PRIVATE_ENTRY: dict[str, Callable[[Pair], object]] = {
    "KeyManager.record": lambda p: p.keys.record(LABEL),
    "KeyManager.public_key_pem": lambda p: p.keys.public_key_pem(LABEL),
    "KeyManager.api_key_id": lambda p: p.keys.api_key_id(LABEL),
    "KeyManager.list_keys": lambda p: p.keys.list_keys(),
    "KeyManager.set_api_key_id": lambda p: p.keys.set_api_key_id(LABEL, API_KEY_ID),
    "KeyManager.delete": lambda p: p.keys.delete(LABEL),
    "KeyManager.generate over a complete pair": _generate_again,
    "command key public": _command("key", "public", LABEL),
    "command key list": _command("key", "list"),
    "command key set-id": _command("key", "set-id", LABEL, hidden=(API_KEY_ID, API_KEY_ID)),
    "command key delete": _command("key", "delete", LABEL, visible=(LABEL,)),
}


@pytest.mark.parametrize("name", list(NEVER_READ_THE_PRIVATE_ENTRY))
def test_these_operations_never_read_the_blob_of_the_private_key(pair: Pair, name: str) -> None:
    NEVER_READ_THE_PRIVATE_ENTRY[name](pair)
    assert pair.private_reads() == []


def test_listing_reads_the_record_entries_and_nothing_else(pair: Pair) -> None:
    pair.keys.generate(OTHER_LABEL)
    pair.decrypted.clear()
    pair.keys.list_keys()
    assert set(pair.decrypted) == {pair.record_target(), pair.record_target(OTHER_LABEL)}


# -- operations that must read it (they prove the recorder can see a read) ---------------------

READ_THE_PRIVATE_ENTRY: dict[str, Callable[[Pair], object]] = {
    "KeyManager.verify": lambda p: p.keys.verify(LABEL),
    "KeyManager.signer": lambda p: p.keys.signer(LABEL),
    "command key verify": _command("key", "verify", LABEL),
}


@pytest.mark.parametrize("name", list(READ_THE_PRIVATE_ENTRY))
def test_these_operations_do_read_the_blob_of_the_private_key(pair: Pair, name: str) -> None:
    READ_THE_PRIVATE_ENTRY[name](pair)
    assert pair.private_reads() == [pair.private_target()]


def test_generate_reads_back_only_the_private_key_it_has_just_written(pair: Pair) -> None:
    pair.keys.generate(OTHER_LABEL)
    assert set(pair.private_reads()) == {pair.private_target(OTHER_LABEL)}


def test_a_leftover_private_entry_without_a_record_refuses_generation_without_decrypting(
    pair: Pair,
) -> None:
    """The native authenticated index proves existence without decrypting the leftover."""
    pair.vault.store(private_entry("left_over"), Secret(b"left-over-value"))
    pair.decrypted.clear()
    before = pair.vault.names()
    sealed = (pair.directory / "vault.tv1").read_bytes()
    with pytest.raises(KeyExistsError):
        pair.keys.generate("left_over")
    assert pair.private_reads() == []
    assert pair.vault.names() == before
    assert (pair.directory / "vault.tv1").read_bytes() == sealed


# -- a pair that has lost its private half -----------------------------------------------------


def test_a_pair_without_its_private_half_takes_an_id_and_is_flagged_where_the_key_is_needed(
    pair: Pair,
) -> None:
    pair.vault.delete(private_entry(LABEL))
    pair.decrypted.clear()
    pair.keys.set_api_key_id(LABEL, API_KEY_ID)
    assert pair.keys.api_key_id(LABEL) == API_KEY_ID
    assert pair.private_reads() == []
    (summary,) = pair.keys.list_keys()
    assert summary.status is KeyStatus.MISSING_PRIVATE
    with pytest.raises(KeyNotFoundError, match="private"):
        pair.keys.verify(LABEL)
    with pytest.raises(KeyNotFoundError, match="private"):
        pair.keys.signer(LABEL)


def test_an_id_is_never_stored_for_a_label_that_has_no_record(pair: Pair) -> None:
    sealed = (pair.directory / "vault.tv1").read_bytes()
    with pytest.raises(KeyNotFoundError):
        pair.keys.set_api_key_id("missing_key", API_KEY_ID)
    assert pair.private_reads() == []
    assert pair.vault.names() == (record_entry(LABEL), private_entry(LABEL))
    assert (pair.directory / "vault.tv1").read_bytes() == sealed


def test_key_delete_of_a_record_less_leftover_still_cleans_it(pair: Pair) -> None:
    pair.vault.delete(record_entry(LABEL))
    result = run(["key", "delete", LABEL], vault=pair.vault, visible=[LABEL])
    assert result.code == 0
    assert pair.vault.names() == ()


@pytest.fixture
def file_pair(tmp_path: Path) -> tuple[LinuxVaultCase, KeyManager]:
    case = linux_case(tmp_path)
    keys = KeyManager(case.vault, case.clock)
    keys.generate(LABEL)
    return case, keys


def _file_operation(case: LinuxVaultCase, keys: KeyManager, operation: str) -> None:
    if operation == "exists":
        assert case.vault.exists(private_entry(LABEL))
    elif operation == "names":
        assert private_entry(LABEL) in case.vault.names()
    elif operation == "record":
        keys.record(LABEL)
    elif operation == "list":
        keys.list_keys()
    elif operation == "public":
        keys.public_key_pem(LABEL)
    elif operation == "set-id":
        keys.set_api_key_id(LABEL, API_KEY_ID)
    else:
        assert operation == "delete"
        assert keys.delete(LABEL)


@pytest.mark.parametrize(
    "operation", ["exists", "names", "record", "list", "public", "set-id", "delete"]
)
def test_native_file_public_paths_never_decrypt_the_private_entry(
    file_pair: tuple[LinuxVaultCase, KeyManager], monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    case, keys = file_pair
    decrypted: list[str] = []
    original = open_entry_record
    assert _same_entry_opener(vars(owner)["open_entry_record"], original)

    def observed(subkeys: crypto.Subkeys, namespace: str, record: crypto.EntryRecord) -> Secret:
        decrypted.append(record.name)
        return original(subkeys, namespace, record)

    monkeypatch.setattr(owner, "open_entry_record", observed)
    _file_operation(case, keys, operation)
    assert decrypted.count(private_entry(LABEL)) == 0
    if operation in {"exists", "names", "delete"}:
        assert decrypted == []
    else:
        assert record_entry(LABEL) in decrypted


@pytest.mark.parametrize("operation", ["verify", "signer"])
def test_native_file_private_operations_decrypt_exactly_once_as_a_positive_control(
    file_pair: tuple[LinuxVaultCase, KeyManager], monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    _, keys = file_pair
    decrypted: list[str] = []
    original = open_entry_record
    assert _same_entry_opener(vars(owner)["open_entry_record"], original)

    def observed(subkeys: crypto.Subkeys, namespace: str, record: crypto.EntryRecord) -> Secret:
        decrypted.append(record.name)
        return original(subkeys, namespace, record)

    monkeypatch.setattr(owner, "open_entry_record", observed)
    if operation == "verify":
        keys.verify(LABEL)
    else:
        assert len(keys.signer(LABEL).sign(b"synthetic-positive-control")) == 64
    assert decrypted.count(private_entry(LABEL)) == 1
    assert record_entry(LABEL) in decrypted


def _same_entry_opener(consumer: object, original: object) -> bool:
    """Keep exact identity comparison without narrowing a held callable to Any."""
    return consumer is original


def test_a_record_only_leftover_blocks_generation_without_changing_the_native_vault(
    pair: Pair,
) -> None:
    assert pair.vault.delete(private_entry(LABEL))
    pair.decrypted.clear()
    names = pair.vault.names()
    sealed = (pair.directory / "vault.tv1").read_bytes()
    with pytest.raises(KeyExistsError):
        pair.keys.generate(LABEL)
    assert pair.decrypted == []
    assert pair.vault.names() == names == (record_entry(LABEL),)
    assert (pair.directory / "vault.tv1").read_bytes() == sealed
