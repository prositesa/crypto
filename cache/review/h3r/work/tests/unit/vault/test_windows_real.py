"""The Windows vault on the REAL Credential Manager (marker ``windows_credman``).

Every test uses the ``real_vault`` fixture: a random ``trader-test-<hex>`` namespace, removed in a
``finally`` and checked empty afterwards. A test that leaks an entry therefore fails (as a teardown
error) instead of leaving debris in the user's Credential Manager.
"""

import base64
import secrets
import sys
from pathlib import Path

import pytest

from tests.unit.vault.support import canary, credman_unavailable

# Off Windows this module is skipped, or FAILS when the run requires the real store
# (RUN_REQUIRE_CREDMAN=1). On Windows pywin32 is a locked dependency of the core group: the plain
# imports below must fail loudly if it is missing, never turn the 52 real-store tests into skips.
if sys.platform != "win32":
    credman_unavailable("the Windows Credential Manager exists on Windows only")

import pywintypes  # type: ignore[import-untyped]
import win32cred  # type: ignore[import-untyped]
import winerror  # type: ignore[import-untyped]

from trader.admin.vault import windows
from trader.admin.vault.errors import SecretNotFoundError, VaultUnavailableError
from trader.admin.vault.secret import Secret
from trader.admin.vault.windows import (
    CRED_BLOB_LIMIT_BYTES,
    Win32CredentialBackend,
    WindowsVault,
)

pytestmark = pytest.mark.windows_credman


def test_the_named_constant_is_the_windows_error_number() -> None:
    assert windows.ERROR_NOT_FOUND == winerror.ERROR_NOT_FOUND == 1168


def raw_credential(target: str) -> dict[str, object]:
    """Read a credential straight from Windows, bypassing the code under test."""
    credential: dict[str, object] = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC, 0)
    return credential


def test_the_credential_is_generic_machine_persistent_and_namespaced(
    real_vault: WindowsVault, test_namespace: str
) -> None:
    value = secrets.token_bytes(48)
    real_vault.store("binance_read", Secret(value))
    credential = raw_credential(f"{test_namespace}/binance_read")
    assert credential["Type"] == win32cred.CRED_TYPE_GENERIC
    assert credential["Persist"] == win32cred.CRED_PERSIST_LOCAL_MACHINE  # CRED-01
    assert credential["TargetName"] == f"{test_namespace}/binance_read"
    assert credential["UserName"] == "trader-desktop"
    assert "SECURITY.md" in str(credential["Comment"])


def test_the_stored_blob_is_the_value_in_base64_never_the_raw_value(
    real_vault: WindowsVault, test_namespace: str
) -> None:
    value = secrets.token_bytes(48)
    real_vault.store("binance_read", Secret(value))
    blob = bytes(raw_credential(f"{test_namespace}/binance_read")["CredentialBlob"])  # type: ignore[call-overload]
    assert base64.b64decode(blob.decode("utf-16-le"), validate=True) == value
    assert value not in blob


def test_the_blob_limit_of_the_code_is_the_limit_of_windows(test_namespace: str) -> None:
    """960 raw bytes is the largest value the code sends to Windows; Windows takes exactly that."""
    backend = Win32CredentialBackend()
    target = f"{test_namespace}/limit_probe"
    chars_at_limit = CRED_BLOB_LIMIT_BYTES // windows.BYTES_PER_UTF16_CHAR
    try:
        backend.write(target, "A" * chars_at_limit)
        assert backend.read(target) == "A" * chars_at_limit
        with pytest.raises(VaultUnavailableError, match="CredWrite failed with Windows error"):
            backend.write(f"{target}_over", "A" * (chars_at_limit + 1))
    finally:
        for stale in backend.targets(f"{test_namespace}/"):
            backend.delete(stale)
    assert backend.targets(f"{test_namespace}/") == ()


def test_names_see_only_the_own_namespace(real_vault: WindowsVault, test_namespace: str) -> None:
    other = WindowsVault(f"{test_namespace}-b")
    try:
        real_vault.store("own_entry", Secret(b"own-value-here"))
        other.store("other_entry", Secret(b"other-value-here"))
        assert real_vault.names() == ("own_entry",)
        assert other.names() == ("other_entry",)
        assert real_vault.exists("other_entry") is False
    finally:
        for name in other.names():
            other.delete(name)
    assert other.names() == ()


def test_a_fresh_namespace_lists_nothing_whatever_else_the_user_stored(
    real_vault: WindowsVault,
) -> None:
    assert real_vault.names() == ()
    assert real_vault.names("key_") == ()


def test_a_missing_credential_is_none_not_an_error(real_vault: WindowsVault) -> None:
    backend = Win32CredentialBackend()
    assert backend.read(f"{real_vault.namespace}/never_written") is None
    assert backend.delete(f"{real_vault.namespace}/never_written") is False
    assert backend.targets(f"{real_vault.namespace}/") == ()


def test_the_overflow_file_round_trips_on_the_real_dpapi(
    real_vault: WindowsVault, tmp_path: Path
) -> None:
    value = secrets.token_bytes(1300)
    real_vault.store("rsa_sized", Secret(value))
    files = list((tmp_path / "overflow").iterdir())
    assert len(files) == 1
    assert value[:16] not in files[0].read_bytes()
    with real_vault.fetch("rsa_sized") as fetched:
        assert fetched.reveal() == value
    assert real_vault.delete("rsa_sized") is True
    assert list((tmp_path / "overflow").iterdir()) == []


def test_replacing_does_not_leave_a_second_credential(
    real_vault: WindowsVault, test_namespace: str
) -> None:
    real_vault.store("same_entry", Secret(b"first-value-here"))
    real_vault.store("same_entry", Secret(b"second-value-here"))
    assert Win32CredentialBackend().targets(f"{test_namespace}/") == (
        f"{test_namespace}/same_entry",
    )


def test_fetching_a_credential_not_written_by_the_vault_is_refused_not_misread(
    real_vault: WindowsVault, test_namespace: str
) -> None:
    """A foreign credential in our namespace is not in the base64 format: refused, not returned."""
    Win32CredentialBackend().write(f"{test_namespace}/foreign_one", "not base64 at all!")
    with pytest.raises(VaultUnavailableError, match="not in the vault format"):
        real_vault.fetch("foreign_one")


def test_deleting_everything_leaves_nothing_behind(
    real_vault: WindowsVault, test_namespace: str
) -> None:
    for index in range(5):
        real_vault.store(f"entry_{index}", Secret(canary().encode()))
    assert len(real_vault.names()) == 5
    for name in real_vault.names():
        assert real_vault.delete(name) is True
    assert Win32CredentialBackend().targets(f"{test_namespace}/") == ()
    with pytest.raises(SecretNotFoundError):
        real_vault.fetch("entry_0")


# --- the mapping of Windows errors (no real failure needed: pywin32 is patched) --------------


def windows_error(code: int, function: str) -> pywintypes.error:
    """The exception pywin32 raises, with Windows' own message text."""
    return pywintypes.error(code, function, "text from Windows")


@pytest.mark.parametrize(
    ("function", "call"),
    [
        ("CredRead", lambda backend: backend.read("trader-test-x/some_entry")),
        ("CredWrite", lambda backend: backend.write("trader-test-x/some_entry", "abc")),
        ("CredDelete", lambda backend: backend.delete("trader-test-x/some_entry")),
        ("CredEnumerate", lambda backend: backend.targets("trader-test-x/")),
    ],
)
def test_access_denied_is_reported_with_the_call_and_the_number_only(
    monkeypatch: pytest.MonkeyPatch, function: str, call: object
) -> None:
    secret_in_message = canary()

    def refuse(*_args: object, **_kwargs: object) -> object:
        raise pywintypes.error(5, function, f"Access is denied. {secret_in_message}")

    monkeypatch.setattr(win32cred, function, refuse)
    with pytest.raises(VaultUnavailableError) as caught:
        call(Win32CredentialBackend())  # type: ignore[operator]
    assert str(caught.value) == f"{function} failed with Windows error 5"
    assert secret_in_message not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize(
    ("function", "call", "expected"),
    [
        ("CredRead", lambda backend: backend.read("trader-test-x/some_entry"), None),
        ("CredDelete", lambda backend: backend.delete("trader-test-x/some_entry"), False),
        ("CredEnumerate", lambda backend: backend.targets("trader-test-x/"), ()),
    ],
)
def test_element_not_found_is_an_ordinary_answer(
    monkeypatch: pytest.MonkeyPatch, function: str, call: object, expected: object
) -> None:
    def not_found(*_args: object, **_kwargs: object) -> object:
        raise windows_error(1168, function)

    monkeypatch.setattr(win32cred, function, not_found)
    assert call(Win32CredentialBackend()) == expected  # type: ignore[operator]
