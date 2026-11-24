"""Private projection DATA contracts; no runtime, account or authentication authority."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from pydantic import ValidationError

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_identity import EmailState
from trader_domain.brain_portal_view import (
    MAX_PRIVATE_PAGE_ROWS,
    BrainPortalView,
    PortalAccount,
    PortalIdentityUnavailable,
    PortalRead,
    PortalSettingsIdentity,
    PortalSignIn,
    PortalTerms,
    PrivateProjectionRefusedError,
    private_view_bytes,
)
from trader_domain.brain_wire import SignInState
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import MAX_FRAME_BYTES

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import BaseModel

P = ProviderId.CLAUDE_CLI
AT = 1000
URL = "https://claude.ai/oauth/authorize?synthetic-private-challenge=1"
USER_CODE = "ABCD-1234"
SID = "sgn_" + "1" * 26
TIP = "a" * 64


def _id(index: int) -> str:
    return f"acc_{index:026d}"


def _terms(**changes: object) -> PortalTerms:
    values: dict[str, object] = {
        "register_version": 3,
        "status": None,
        "reason": None,
        "source": None,
        "checked_utc": None,
        "warn": None,
        "recheck_note": None,
    }
    values.update(changes)
    return PortalTerms.model_validate(values, strict=True)


def _account(index: int = 1, **changes: object) -> PortalAccount:
    values: dict[str, object] = {
        "provider_id": P,
        "account_id": _id(index),
        "plan": None,
        "added_utc_ns": 1,
        "removed_utc_ns": None,
        "terms": _terms(),
        "last_state": None,
    }
    values.update(changes)
    return PortalAccount.model_validate(values, strict=True)


def _signin(**changes: object) -> PortalSignIn:
    values: dict[str, object] = {
        "provider_id": P,
        "account_id": _id(1),
        "session_id": SID,
        "state": SignInState.WAITING_USER,
        "url": URL,
        "user_code": USER_CODE,
        "needs_paste": False,
        "expires_utc_ns": AT + 1,
        "challenge_expired": False,
    }
    values.update(changes)
    return PortalSignIn.model_validate(values, strict=True)


def _settings(**changes: object) -> PortalSettingsIdentity:
    values: dict[str, object] = {
        "generation": 2,
        "sha256": "b" * 64,
        "record_hash": "c" * 64,
        "storage_revision": 2,
    }
    values.update(changes)
    return PortalSettingsIdentity.model_validate(values, strict=True)


def _view(**changes: object) -> BrainPortalView:
    values: dict[str, object] = {
        "as_of_utc_ns": AT,
        "provider_id": P,
        "settings": _settings(),
        "journal_tip": TIP,
        "accounts_sha256": "d" * 64,
        "active": None,
        "pending": None,
        "models": {"forecaster": None, "advisor": None, "final": None},
        "accounts": (_account(),),
        "total_accounts": 1,
        "next_after_account_id": None,
        "signin": None,
    }
    values.update(changes)
    return BrainPortalView.model_validate(values, strict=True)


def test_private_bytes_preserve_closed_explicit_unknowns_without_invented_generations() -> None:
    view = _view(signin=_signin())
    raw = private_view_bytes(view)
    decoded = loads_strict(raw)
    assert raw == canonical_bytes(view.model_dump(mode="json"))
    assert type(decoded) is dict
    assert decoded["dispatch_capability"] == "UNVERIFIED"
    assert view.models.available_models == "UNKNOWN"
    identity = view.accounts[0].identity
    assert identity.email_state is EmailState.UNKNOWN
    assert identity.email is None
    assert identity.source is None
    assert identity.observed_utc_ns is None
    assert "generation" not in identity.model_dump()
    assert view.settings.record_hash != view.journal_tip


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("page_size", True),
        ("page_size", 1.0),
        ("page_size", "1"),
        ("page_size", 0),
        ("page_size", MAX_PRIVATE_PAGE_ROWS + 1),
        ("expected_settings_generation", False),
        ("expected_settings_generation", 1.0),
        ("provider_id", P.value),
    ],
)
def test_selectors_require_native_types_and_engineering_bounds(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        PortalRead.model_validate({"provider_id": P, field: value}, strict=True)


@pytest.mark.parametrize("value", [True, False, 1.0, 2.0, "1"])
def test_settings_storage_revision_requires_native_integer(value: object) -> None:
    with pytest.raises(ValidationError):
        _settings(storage_revision=value)


@pytest.mark.parametrize("value", [True, 1.0, "1"])
def test_projection_schema_revision_requires_native_integer(value: object) -> None:
    with pytest.raises(ValidationError):
        _view(schema_version=value)


@pytest.mark.parametrize(
    ("model", "values"),
    [
        (PortalRead, {"provider_id": P, "authenticated": True}),
        (PortalIdentityUnavailable, {"email": "synthetic-private@example.invalid"}),
        (PortalIdentityUnavailable, {"activation_generation": 7}),
        (PortalIdentityUnavailable, {"observed_utc_ns": 0}),
        (PortalIdentityUnavailable, {"email_state": EmailState.KNOWN}),
    ],
)
def test_closed_models_refuse_extra_authority_or_unobserved_identity(
    model: type[BaseModel], values: dict[str, object]
) -> None:
    with pytest.raises(ValidationError) as refused:
        model.model_validate(values, strict=True)
    assert "synthetic-private@example.invalid" not in str(refused.value)


@pytest.mark.parametrize(
    "values",
    [
        {"session_id": SID},
        {"after_account_id": _id(1)},
        {"after_account_id": _id(1), "expected_journal_tip": TIP, "account_id": _id(2)},
    ],
)
def test_session_and_cursor_selectors_require_their_actual_scope(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PortalRead.model_validate({"provider_id": P, **values}, strict=True)


def test_cursor_and_signin_selection_are_data_with_explicit_provenance() -> None:
    cursor = PortalRead(
        provider_id=P,
        after_account_id=_id(1),
        expected_journal_tip=TIP,
        expected_settings_generation=2,
        page_size=1,
    )
    signin = PortalRead(provider_id=P, account_id=_id(1), session_id=SID)
    assert cursor.expected_journal_tip == TIP
    assert cursor.expected_settings_generation == 2
    assert signin.account_id == _id(1)
    assert signin.session_id == SID
    assert _id(1) not in repr(signin)
    assert SID not in repr(signin)


@pytest.mark.parametrize(
    "state", ["DONE_OK", "FAILED", "EXPIRED", "CANCELLED", "expired_challenge"]
)
@pytest.mark.parametrize("material", ["url", "user_code", "needs_paste"])
def test_finished_or_expired_challenges_refuse_each_private_material_field(
    state: str, material: str
) -> None:
    values: dict[str, object] = {"url": None, "user_code": None, "needs_paste": False}
    values["state"] = (
        SignInState.WAITING_USER if state == "expired_challenge" else SignInState(state)
    )
    values["challenge_expired"] = state == "expired_challenge"
    values[material] = {"url": URL, "user_code": USER_CODE, "needs_paste": True}[material]
    with pytest.raises(ValidationError) as refused:
        _signin(**values)
    assert URL not in str(refused.value)
    assert USER_CODE not in str(refused.value)


@pytest.mark.parametrize("expiry", [AT - 1, AT])
def test_view_refuses_unsuppressed_material_at_the_actual_expiry_join(expiry: int) -> None:
    with pytest.raises(ValidationError):
        _view(signin=_signin(expires_utc_ns=expiry, challenge_expired=False))


@pytest.mark.parametrize("expiry", [AT - 1, AT])
def test_expiry_suppression_keeps_native_signin_state_without_material(expiry: int) -> None:
    signin = _signin(
        expires_utc_ns=expiry,
        challenge_expired=True,
        url=None,
        user_code=None,
        needs_paste=False,
    )
    view = _view(signin=signin)
    assert view.signin is not None
    assert view.signin.state is SignInState.WAITING_USER
    assert view.signin.challenge_expired
    assert view.signin.url is view.signin.user_code is None
    assert not view.signin.needs_paste
    assert private_view_bytes(view)


def test_unknown_expiry_and_live_challenge_remain_private_without_fabricated_deadline() -> None:
    signin = _signin(expires_utc_ns=None)
    view = _view(signin=signin)
    assert view.signin is not None
    assert view.signin.expires_utc_ns is None
    assert view.signin.url == URL
    assert view.signin.user_code == USER_CODE
    assert URL not in repr(signin) + repr(view)
    assert USER_CODE not in repr(signin) + repr(view)
    assert SID not in repr(signin) + repr(view)
    assert _id(1) not in repr(signin) + repr(view)


@pytest.mark.parametrize(
    "violation", ["provider", "duplicate", "signin_provider", "signin_account"]
)
def test_view_refuses_cross_scope_and_duplicate_accounts(violation: str) -> None:
    changes: dict[str, object] = {}
    if violation == "provider":
        changes["accounts"] = (_account(provider_id=ProviderId.CODEX_CLI),)
    elif violation == "duplicate":
        changes.update(accounts=(_account(), _account()), total_accounts=2)
    elif violation == "signin_provider":
        changes["signin"] = _signin(provider_id=ProviderId.CODEX_CLI)
    else:
        changes["signin"] = _signin(account_id=_id(2))
    with pytest.raises(ValidationError):
        _view(**changes)


@pytest.mark.parametrize("violation", ["wrong_cursor", "empty_cursor", "wrong_count"])
def test_page_metadata_cannot_silently_hide_or_relabel_returned_rows(violation: str) -> None:
    changes: dict[str, object] = {}
    if violation == "wrong_cursor":
        changes["next_after_account_id"] = _id(2)
    elif violation == "empty_cursor":
        changes.update(accounts=(), next_after_account_id=_id(1))
    else:
        changes["total_accounts"] = 0
    with pytest.raises(ValidationError):
        _view(**changes)


@pytest.mark.parametrize("field", ["reason", "source", "recheck_note"])
def test_terms_fields_refuse_oversized_source_text_without_echo(field: str) -> None:
    marker = "synthetic-private-" + "x" * 4096
    with pytest.raises(ValidationError) as refused:
        _terms(**{field: marker})
    assert marker not in str(refused.value)


@pytest.mark.parametrize("corruption", ["unknown", "duplicate", "bounds", "expiry"])
def test_private_encoder_revalidates_bypass_constructed_data_with_redacted_refusal(
    corruption: str,
) -> None:
    original = _view(signin=_signin())
    values: dict[str, object] = {
        name: getattr(original, name) for name in BrainPortalView.model_fields
    }
    if corruption == "unknown":
        values["dispatch_capability"] = "SYNTHETIC_READY"
    elif corruption == "duplicate":
        values.update(accounts=(_account(), _account()), total_accounts=2)
    elif corruption == "bounds":
        values.update(
            accounts=tuple(_account(index) for index in range(MAX_PRIVATE_PAGE_ROWS + 1)),
            total_accounts=MAX_PRIVATE_PAGE_ROWS + 1,
        )
    else:
        values["signin"] = _signin(expires_utc_ns=AT, challenge_expired=False)
    construct = cast("Callable[..., BrainPortalView]", BrainPortalView.model_construct)
    bypass = construct(**values)
    with pytest.raises(PrivateProjectionRefusedError) as refused:
        private_view_bytes(bypass)
    assert str(refused.value) == "PRIVATE_BRAIN_PROJECTION_REFUSED"
    assert URL not in repr(refused.value)
    assert USER_CODE not in repr(refused.value)


@pytest.mark.parametrize("wrong", [None, {}, "synthetic-private-object"])
def test_private_encoder_requires_exact_projection_type(wrong: object) -> None:
    with pytest.raises(PrivateProjectionRefusedError):
        private_view_bytes(cast("BrainPortalView", wrong))


def test_private_frame_bound_refuses_large_valid_page_without_account_eviction() -> None:
    large = _terms(reason="r" * 4096, source="s" * 4096, recheck_note="n" * 4096)
    accounts = tuple(_account(index, terms=large) for index in range(MAX_PRIVATE_PAGE_ROWS))
    view = _view(accounts=accounts, total_accounts=len(accounts))
    assert len(view.accounts) == MAX_PRIVATE_PAGE_ROWS
    assert len(canonical_bytes(view.model_dump(mode="json"))) > MAX_FRAME_BYTES == 256 * 1024
    with pytest.raises(PrivateProjectionRefusedError) as refused:
        private_view_bytes(view)
    assert str(refused.value) == "PRIVATE_BRAIN_PROJECTION_REFUSED"
    small = _view(accounts=accounts[:1], total_accounts=len(accounts), next_after_account_id=_id(0))
    assert len(private_view_bytes(small)) <= MAX_FRAME_BYTES
    assert small.total_accounts == len(accounts)
    assert small.next_after_account_id == _id(0)


def test_brain_portal_view_pins_its_subject_constants() -> None:
    assert EmailState.KNOWN.value == "KNOWN"
    assert MAX_FRAME_BYTES == 262144
    assert MAX_PRIVATE_PAGE_ROWS == 128
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
    assert SignInState.WAITING_USER.value == "WAITING_USER"
