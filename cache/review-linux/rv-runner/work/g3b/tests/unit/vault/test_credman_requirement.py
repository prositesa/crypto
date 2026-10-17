"""The real-Credential-Manager tests cannot be skipped by a gate that requires them.

``tests/unit/vault/test_windows_real.py`` (52 tests) is the only evidence that the Vault works on
the real Windows store. A skip is silent in a summary, so the gate run sets
``RUN_REQUIRE_CREDMAN=1`` and from then on every reason to skip (not Windows, a session that
cannot use the Credential Manager) is a FAILURE. These tests pin that switch; they touch no real
store.
"""

import pytest

from tests.unit.vault.support import (
    REQUIRE_CREDMAN_ENV,
    FakeCredentialBackend,
    credman_required,
    credman_unavailable,
    ensure_credman_usable,
    require_windows_credential_manager,
)

REASON = "no credential manager in this session"


def test_the_switch_is_the_documented_variable() -> None:
    assert REQUIRE_CREDMAN_ENV == "RUN_REQUIRE_CREDMAN"


@pytest.mark.parametrize("value", ["", "0", "true", "yes", "11", "one"])
def test_only_the_exact_value_one_requires_the_real_store(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(REQUIRE_CREDMAN_ENV, value)
    assert credman_required() is False


def test_one_requires_the_real_store_and_so_does_one_with_blanks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(REQUIRE_CREDMAN_ENV, "1")
    assert credman_required() is True
    monkeypatch.setenv(REQUIRE_CREDMAN_ENV, " 1 ")
    assert credman_required() is True


def test_without_the_variable_nothing_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(REQUIRE_CREDMAN_ENV, raising=False)
    assert credman_required() is False


def test_an_unusable_store_is_a_skip_when_it_is_not_required(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(REQUIRE_CREDMAN_ENV, raising=False)
    with pytest.raises(pytest.skip.Exception, match=REASON):
        credman_unavailable(REASON)


def test_an_unusable_store_is_a_failure_when_it_is_required(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(REQUIRE_CREDMAN_ENV, "1")
    with pytest.raises(pytest.fail.Exception) as caught:
        credman_unavailable(REASON)
    message = str(caught.value)
    assert REQUIRE_CREDMAN_ENV in message
    assert REASON in message


def test_a_platform_other_than_windows_skips_or_fails_by_the_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_windows_credential_manager("win32")  # returns
    monkeypatch.delenv(REQUIRE_CREDMAN_ENV, raising=False)
    with pytest.raises(pytest.skip.Exception, match="exists on Windows only"):
        require_windows_credential_manager("linux")
    monkeypatch.setenv(REQUIRE_CREDMAN_ENV, "1")
    with pytest.raises(pytest.fail.Exception, match="exists on Windows only"):
        require_windows_credential_manager("linux")


def test_a_store_that_cannot_be_enumerated_skips_or_fails_by_the_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken = FakeCredentialBackend()
    broken.fail_on.add("targets")
    monkeypatch.delenv(REQUIRE_CREDMAN_ENV, raising=False)
    with pytest.raises(pytest.skip.Exception, match="cannot be used in this session"):
        ensure_credman_usable(broken, "trader-test-x/")
    monkeypatch.setenv(REQUIRE_CREDMAN_ENV, "1")
    with pytest.raises(pytest.fail.Exception, match="cannot be used in this session"):
        ensure_credman_usable(broken, "trader-test-x/")


def test_a_store_that_can_be_enumerated_is_neither_skipped_nor_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for value in ("1", "0"):
        monkeypatch.setenv(REQUIRE_CREDMAN_ENV, value)
        ensure_credman_usable(FakeCredentialBackend(), "trader-test-x/")
