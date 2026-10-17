"""``WindowsVault`` logic on a fake Credential Manager: routing, the blob limit, DPAPI overflow,
error mapping. Nothing here touches the real Credential Manager; the DPAPI file tests use a
temporary directory and the current Windows user's DPAPI."""

import base64
import os
import secrets
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.vault.support import FakeCredentialBackend, canary
from trader.admin.vault.errors import (
    SecretNotFoundError,
    SecretTooLargeError,
    VaultUnavailableError,
)
from trader.admin.vault.secret import Secret

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.admin.vault.windows import WindowsVault

pytestmark = pytest.mark.skipif(os.name != "nt", reason="needs the Windows APIs")

# CRED-01: 5 * 512 bytes of blob, stored as UTF-16 text of the base64 form of the value.
LARGEST_VALUE_IN_A_BLOB = 960
ONE_BYTE_TOO_MANY = LARGEST_VALUE_IN_A_BLOB + 1


def test_the_blob_limit_is_the_one_of_the_research_note() -> None:
    from trader.admin.vault.windows import CRED_BLOB_LIMIT_BYTES  # noqa: PLC0415

    assert CRED_BLOB_LIMIT_BYTES == 2560  # runtime.md CRED-01: 5 * 512 bytes


@pytest.fixture
def backend() -> FakeCredentialBackend:
    """A fake Credential Manager."""
    return FakeCredentialBackend()


@pytest.fixture
def overflow_dir(tmp_path: Path) -> Path:
    """Where DPAPI files go."""
    return tmp_path / "overflow"


def make_vault(
    namespace: str, backend: FakeCredentialBackend, overflow_dir: Path | None
) -> "WindowsVault":
    from trader.admin.vault.windows import WindowsVault  # noqa: PLC0415

    return WindowsVault(namespace, backend=backend, overflow_dir=overflow_dir)


def test_the_target_is_namespace_slash_name_and_the_blob_is_base64_text(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    vault = make_vault(test_namespace, backend, None)
    value = secrets.token_bytes(48)
    vault.store("binance_read", Secret(value))
    assert list(backend.blobs) == [f"{test_namespace}/binance_read"]
    blob = backend.blobs[f"{test_namespace}/binance_read"]
    assert base64.b64decode(blob, validate=True) == value
    assert value.hex() not in blob
    assert value not in blob.encode("latin-1", errors="ignore")


def test_the_largest_value_that_fits_a_blob_goes_to_the_credential_manager(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("big_but_fits", Secret(secrets.token_bytes(LARGEST_VALUE_IN_A_BLOB)))
    blob = backend.blobs[f"{test_namespace}/big_but_fits"]
    assert len(blob) * 2 == 2560  # exactly the limit of CRED-01, in UTF-16 bytes
    assert not overflow_dir.exists()


def test_one_byte_more_goes_to_the_dpapi_file_and_never_in_plaintext(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    value = secrets.token_bytes(ONE_BYTE_TOO_MANY)
    vault.store("too_big", Secret(value))
    assert backend.blobs == {}
    files = sorted(overflow_dir.iterdir())
    assert [file.suffix for file in files] == [".dpapi"]
    assert value[:16] not in files[0].read_bytes()
    assert base64.b64encode(value)[:16] not in files[0].read_bytes()
    with vault.fetch("too_big") as fetched:
        assert fetched.reveal() == value


def test_a_value_that_does_not_fit_is_refused_when_no_overflow_directory_is_set(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    vault = make_vault(test_namespace, backend, None)
    with pytest.raises(SecretTooLargeError):
        vault.store("too_big", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    assert backend.blobs == {}


def test_moving_between_blob_and_file_removes_the_other_copy(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("moving", Secret(b"small-value"))
    assert len(backend.blobs) == 1
    vault.store("moving", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    assert backend.blobs == {}
    assert len(list(overflow_dir.iterdir())) == 1
    vault.store("moving", Secret(b"small-value-again"))
    assert len(backend.blobs) == 1
    assert list(overflow_dir.iterdir()) == []
    assert vault.names() == ("moving",)


def test_delete_removes_the_blob_and_the_file(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("small_one", Secret(b"small-value"))
    vault.store("large_one", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    assert vault.names() == ("large_one", "small_one")
    assert vault.delete("large_one") is True
    assert vault.delete("small_one") is True
    assert vault.names() == ()
    assert backend.blobs == {}
    assert list(overflow_dir.iterdir()) == []


def test_exists_sees_a_file_only_entry(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("large_one", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    assert vault.exists("large_one") is True
    assert vault.exists("other_one") is False


def test_the_prefix_is_part_of_the_enumeration_filter(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    """Listing the key pairs asks Windows for ``<namespace>/key_*`` only, not for everything."""
    vault = make_vault(test_namespace, backend, None)
    vault.store("key_one_private", Secret(b"a-value-here"))
    vault.store("fred_api_key", Secret(b"a-value-here"))
    assert vault.names("key_") == ("key_one_private",)
    assert backend.enumerations == [f"{test_namespace}/key_"]
    vault.names()
    assert backend.enumerations[-1] == f"{test_namespace}/"


def test_names_ignore_foreign_and_malformed_targets(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    vault = make_vault(test_namespace, backend, None)
    vault.store("mine_one", Secret(b"a-value-here"))
    backend.blobs[f"{test_namespace}/Not A Valid Name"] = "x"
    backend.blobs[f"{test_namespace}-other/mine_two"] = "x"
    backend.blobs["somebody_else/mine_three"] = "x"
    assert vault.names() == ("mine_one",)


def test_namespaces_do_not_share_entries(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    first = make_vault(test_namespace, backend, None)
    second = make_vault(f"{test_namespace}x", backend, None)
    first.store("same_name", Secret(b"value-of-first"))
    second.store("same_name", Secret(b"value-of-second"))
    assert first.names() == second.names() == ("same_name",)
    with first.fetch("same_name") as one, second.fetch("same_name") as two:
        assert one.reveal() == b"value-of-first"
        assert two.reveal() == b"value-of-second"
    first.delete("same_name")
    assert second.exists("same_name") is True


@pytest.mark.parametrize("operation", ["write", "read", "delete", "targets"])
def test_a_backend_failure_is_a_vault_error_without_a_value(
    test_namespace: str, backend: FakeCredentialBackend, operation: str
) -> None:
    vault = make_vault(test_namespace, backend, None)
    value = canary()
    vault.store("some_entry", Secret.from_text(value))
    backend.fail_on = {operation}
    calls: dict[str, Callable[[], object]] = {
        "write": lambda: vault.store("some_entry", Secret.from_text(value)),
        "read": lambda: vault.fetch("some_entry"),
        "delete": lambda: vault.delete("some_entry"),
        "targets": vault.names,
    }
    with pytest.raises(VaultUnavailableError) as caught:
        calls[operation]()
    assert value not in str(caught.value)


def test_a_stored_entry_that_is_not_base64_is_reported_not_trusted(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    vault = make_vault(test_namespace, backend, None)
    backend.blobs[f"{test_namespace}/foreign_one"] = "this is not base64 !!"
    with pytest.raises(VaultUnavailableError, match="not in the vault format"):
        vault.fetch("foreign_one")


def test_an_empty_stored_entry_is_refused_not_returned_as_a_secret(
    test_namespace: str, backend: FakeCredentialBackend
) -> None:
    vault = make_vault(test_namespace, backend, None)
    backend.blobs[f"{test_namespace}/empty_one"] = ""
    with pytest.raises(ValueError, match="empty"):
        vault.fetch("empty_one")


def test_a_dpapi_file_copied_under_another_name_does_not_decrypt(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("first_big", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    (source,) = overflow_dir.iterdir()
    target = overflow_dir / source.name.replace("first_big", "second_big")
    target.write_bytes(source.read_bytes())
    assert vault.exists("second_big") is True
    with pytest.raises(VaultUnavailableError, match="CryptUnprotectData failed"):
        vault.fetch("second_big")


def test_a_dpapi_file_copied_into_another_namespace_does_not_decrypt(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    first = make_vault(test_namespace, backend, overflow_dir)
    first.store("shared_big", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    (source,) = overflow_dir.iterdir()
    other_namespace = f"{test_namespace}-other"
    renamed = overflow_dir / source.name.replace(test_namespace, other_namespace)
    renamed.write_bytes(source.read_bytes())
    second = make_vault(other_namespace, backend, overflow_dir)
    with pytest.raises(VaultUnavailableError, match="CryptUnprotectData failed"):
        second.fetch("shared_big")


def test_a_damaged_dpapi_file_is_a_vault_error(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("damaged_big", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    (file,) = overflow_dir.iterdir()
    data = bytearray(file.read_bytes())
    data[len(data) // 2] ^= 0xFF
    file.write_bytes(bytes(data))
    with pytest.raises(VaultUnavailableError):
        vault.fetch("damaged_big")


def test_an_unwritable_overflow_directory_is_a_vault_error(
    test_namespace: str, backend: FakeCredentialBackend, tmp_path: Path
) -> None:
    blocker = tmp_path / "a_file_not_a_directory"
    blocker.write_bytes(b"x")
    vault = make_vault(test_namespace, backend, blocker / "overflow")
    with pytest.raises(VaultUnavailableError, match="could not be written"):
        vault.store("too_big", Secret(secrets.token_bytes(ONE_BYTE_TOO_MANY)))
    assert backend.blobs == {}


def test_a_missing_entry_is_not_found_in_both_places(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    with pytest.raises(SecretNotFoundError):
        vault.fetch("nothing_here")


def test_the_repr_names_the_namespace_and_the_overflow_state_only(
    test_namespace: str, backend: FakeCredentialBackend, overflow_dir: Path
) -> None:
    vault = make_vault(test_namespace, backend, overflow_dir)
    vault.store("some_entry", Secret.from_text(canary()))
    assert repr(vault) == f"WindowsVault(namespace='{test_namespace}', overflow=on)"
    assert repr(make_vault(test_namespace, backend, None)).endswith("overflow=off)")
