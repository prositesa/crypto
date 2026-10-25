"""One contract for every Vault: the in-memory fake, the Windows vault on a fake backend, and the
Windows vault on the REAL Credential Manager (marker ``windows_credman``, random namespace)."""

import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.unit.vault.support import FakeCredentialBackend, canary
from trader.admin.vault.errors import (
    InvalidNameError,
    SecretNotFoundError,
    SecretWipedError,
)
from trader.admin.vault.fileformat import FileKeys, derive
from trader.admin.vault.filevault import FileVault
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import Vault
from trader.admin.vault.vaultkey import VaultKey
from trader_domain.clock import ManualClock

windows_only = pytest.mark.skipif(os.name != "nt", reason="needs the Windows APIs")

# A value of this size does not fit a credential blob (the limit is 960 bytes once base64 and
# UTF-16 are applied) and goes to the DPAPI file: the size of an RSA-2048 PKCS#8 private key.
RSA_SIZED_VALUE_BYTES = 1300


@pytest.fixture(
    params=[
        "memory",
        "linux_file",
        pytest.param("windows_fake_backend", marks=windows_only),
        pytest.param("windows_real", marks=[windows_only, pytest.mark.windows_credman]),
    ]
)
def vault(request: pytest.FixtureRequest, test_namespace: str, tmp_path: Path) -> Vault:
    """Each implementation of the interface, with a namespace of its own."""
    if request.param == "memory":
        return InMemoryVault(test_namespace)
    if request.param == "linux_file":
        return linux_case(tmp_path, test_namespace).vault
    if request.param == "windows_fake_backend":
        from trader.admin.vault.windows import WindowsVault  # noqa: PLC0415

        return WindowsVault(
            test_namespace, overflow_dir=tmp_path / "overflow", backend=FakeCredentialBackend()
        )
    real: Vault = request.getfixturevalue("real_vault")
    return real


VALUES = [
    pytest.param(b"x", id="one-byte"),
    pytest.param(secrets.token_bytes(48), id="ed25519-pkcs8-sized"),
    pytest.param(b"\x00\x00\x00\x00", id="all-nul"),
    pytest.param(bytes(range(256)), id="every-byte-value"),
    pytest.param("päss wörd €".encode(), id="utf8-text"),
    pytest.param(secrets.token_bytes(900), id="900-bytes"),
    pytest.param(secrets.token_bytes(960), id="960-bytes-largest-blob"),
    pytest.param(secrets.token_bytes(RSA_SIZED_VALUE_BYTES), id="rsa-sized-overflow"),
]


@pytest.mark.parametrize("value", VALUES)
def test_a_stored_value_comes_back_unchanged(vault: Vault, value: bytes) -> None:
    vault.store("some_entry", Secret(value))
    with vault.fetch("some_entry") as fetched:
        assert fetched.reveal() == value


def test_store_replaces_an_existing_entry(vault: Vault) -> None:
    vault.store("some_entry", Secret(b"first-value"))
    vault.store("some_entry", Secret(b"second-value"))
    with vault.fetch("some_entry") as fetched:
        assert fetched.reveal() == b"second-value"
    assert vault.names() == ("some_entry",)


def test_replacing_a_small_value_by_a_large_one_and_back_leaves_one_entry(vault: Vault) -> None:
    small, large = b"small-value", secrets.token_bytes(RSA_SIZED_VALUE_BYTES)
    vault.store("some_entry", Secret(small))
    vault.store("some_entry", Secret(large))
    with vault.fetch("some_entry") as fetched:
        assert fetched.reveal() == large
    vault.store("some_entry", Secret(small))
    with vault.fetch("some_entry") as fetched:
        assert fetched.reveal() == small
    assert vault.names() == ("some_entry",)


def test_a_missing_entry_is_a_named_refusal(vault: Vault) -> None:
    with pytest.raises(SecretNotFoundError, match="no_such_entry"):
        vault.fetch("no_such_entry")
    assert vault.exists("no_such_entry") is False
    assert vault.delete("no_such_entry") is False


def test_exists_and_delete(vault: Vault) -> None:
    vault.store("some_entry", Secret(b"a-value-here"))
    assert vault.exists("some_entry") is True
    assert vault.delete("some_entry") is True
    assert vault.exists("some_entry") is False
    assert vault.delete("some_entry") is False
    with pytest.raises(SecretNotFoundError):
        vault.fetch("some_entry")


def test_names_are_sorted_and_filtered_by_prefix(vault: Vault) -> None:
    for name in ("zeta_one", "alpha_two", "alpha_one", "key_pair_private", "key_pair_meta"):
        vault.store(name, Secret(b"a-value-here"))
    assert vault.names() == (
        "alpha_one",
        "alpha_two",
        "key_pair_meta",
        "key_pair_private",
        "zeta_one",
    )
    assert vault.names("alpha_") == ("alpha_one", "alpha_two")
    assert vault.names("key_") == ("key_pair_meta", "key_pair_private")
    assert vault.names("nothing_") == ()


@pytest.mark.parametrize("bad", ["*", "a*", "A", "has space", "dot.ted", "a/b", "a" * 42])
def test_names_refuses_a_prefix_that_is_not_the_start_of_a_name(vault: Vault, bad: str) -> None:
    with pytest.raises(InvalidNameError):
        vault.names(bad)


def test_an_empty_vault_lists_nothing(vault: Vault) -> None:
    assert vault.names() == ()


def test_the_vault_keeps_its_own_copy(vault: Vault) -> None:
    original = Secret(b"original-value")
    vault.store("some_entry", original)
    original.wipe()
    with vault.fetch("some_entry") as fetched:
        assert fetched.reveal() == b"original-value"


def test_a_fetched_secret_is_independent_of_the_stored_one(vault: Vault) -> None:
    vault.store("some_entry", Secret(b"original-value"))
    first = vault.fetch("some_entry")
    first.wipe()
    with vault.fetch("some_entry") as second:
        assert second.reveal() == b"original-value"


def test_a_wiped_secret_cannot_be_stored(vault: Vault) -> None:
    gone = Secret(b"original-value")
    gone.wipe()
    with pytest.raises(SecretWipedError):
        vault.store("some_entry", gone)
    assert vault.exists("some_entry") is False


@pytest.mark.parametrize("bad", ["", "A", "x", "has space", "Upper_case", "dot.ted", "a" * 42])
def test_every_operation_refuses_a_bad_name(vault: Vault, bad: str) -> None:
    with pytest.raises(InvalidNameError):
        vault.store(bad, Secret(b"a-value-here"))
    with pytest.raises(InvalidNameError):
        vault.fetch(bad)
    with pytest.raises(InvalidNameError):
        vault.exists(bad)
    with pytest.raises(InvalidNameError):
        vault.delete(bad)
    with pytest.raises(InvalidNameError):
        vault.target_name(bad)


def test_the_target_is_namespaced_and_the_namespace_is_reported(vault: Vault) -> None:
    assert vault.target_name("some_entry") == f"{vault.namespace}/some_entry"
    assert vault.namespace.startswith("trader-test-")


def test_a_message_and_a_repr_never_carry_a_value(vault: Vault) -> None:
    value = canary()
    vault.store("some_entry", Secret.from_text(value))
    assert value not in repr(vault)
    assert value not in str(vault)
    with pytest.raises(SecretNotFoundError) as caught:
        vault.fetch("another_entry")
    assert value not in str(caught.value)


def test_two_in_memory_vaults_with_different_namespaces_do_not_see_each_other() -> None:
    first = InMemoryVault(f"trader-test-{secrets.token_hex(8)}")
    second = InMemoryVault(f"trader-test-{secrets.token_hex(8)}")
    first.store("some_entry", Secret(b"a-value-here"))
    assert second.names() == ()
    assert second.exists("some_entry") is False
    assert first.target_name("some_entry") != second.target_name("some_entry")


@dataclass(frozen=True)
class LinuxVaultCase:
    """Only synthetic material in an actual private native FileVault."""

    directory: Path
    keys: FileKeys
    namespace: str
    clock: ManualClock
    vault: FileVault


def linux_case(tmp_path: Path, namespace: str = "trader-test-l6") -> LinuxVaultCase:
    assert os.getuid() == tmp_path.stat().st_uid == 1000
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700
    directory = tmp_path / "file-vault"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    with VaultKey(bytes(range(32))) as master:
        keys = FileKeys(derive(master), None, ())
    clock = ManualClock(1_700_000_000_000_000_000)
    vault = FileVault.create(
        str(directory), keys, expected_uid=os.getuid(), namespace=namespace, clock=clock
    )
    return LinuxVaultCase(directory, keys, namespace, clock, vault)
