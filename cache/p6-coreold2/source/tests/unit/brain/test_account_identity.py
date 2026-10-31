"""Synthetic L0 identity oracles, never account captures or runtime authentication.

Every address uses domain.test. No CLI, credential, token decoder, network,
clock or model is used. Tests cover the proposed private display projection;
AuthStatus, admission and the existing wire-v1 schemas remain separate.
"""

import json
import traceback
from dataclasses import FrozenInstanceError, replace
from typing import Final, cast

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_identity import (
    MAX_EMAIL_BYTES,
    MAX_METADATA_BYTES,
    EmailState,
    IdentityBinding,
    IdentityObservation,
    IdentityReason,
    IdentitySource,
    IdentityView,
    RefreshState,
    parse_identity,
    project_identity,
)
from trader_domain.brain_ids import MAX_INT64
from trader_domain.canonical_json import MAX_NESTING

CLAUDE: Final = ProviderId.CLAUDE_CLI
CODEX: Final = ProviderId.CODEX_CLI
CLAUDE_SOURCE: Final = IdentitySource.CLAUDE_AUTH_STATUS_JSON
CODEX_SOURCE: Final = IdentitySource.CODEX_ACCOUNT_READ
ACCOUNT: Final = "acc_" + "0" * 26
OTHER_ACCOUNT: Final = "acc_" + "1" * 26
CONTEXT: Final = "router-trader-profile"
GENERATION: Final = 7
OBSERVED: Final = 100
REQUEST: Final = 3
EMAIL: Final = "Alice+Display@domain.test"
PRIVATE_MARKER: Final = "SYNTHETIC_PRIVATE_METADATA"


def _binding(provider: ProviderId = CLAUDE) -> IdentityBinding:
    return IdentityBinding(provider, ACCOUNT, CONTEXT, GENERATION)


def _json(document: object) -> bytes:
    return json.dumps(document, ensure_ascii=True).encode("utf-8")


def _claude(**changes: object) -> bytes:
    return _json(
        {
            "loggedIn": True,
            "authMethod": "claude.ai",
            "apiProvider": "firstParty",
            "subscriptionType": "max",
            "email": EMAIL,
            **changes,
        }
    )


def _chatgpt(**changes: object) -> dict[str, object]:
    return {"type": "chatgpt", "email": EMAIL, "planType": "plus", **changes}


def _reply(account: object, *, requires: object = True, identity: object = REQUEST) -> bytes:
    return _json({"id": identity, "result": {"account": account, "requiresOpenaiAuth": requires}})


def _parse(
    data: bytes,
    *,
    binding: IdentityBinding | None = None,
    source: IdentitySource = CLAUDE_SOURCE,
    observed: int = OBSERVED,
    request: int | None = None,
) -> IdentityObservation:
    return parse_identity(
        data,
        binding=_binding() if binding is None else binding,
        source=source,
        observed_utc_ns=observed,
        request_id=request,
    )


def _codex(data: bytes, *, request: int | None = REQUEST) -> IdentityObservation:
    return _parse(data, binding=_binding(CODEX), source=CODEX_SOURCE, request=request)


def _alter_binding(binding: IdentityBinding, changes: dict[str, object]) -> IdentityBinding:
    return IdentityBinding(
        cast("ProviderId", changes.get("provider_id", binding.provider_id)),
        cast("str", changes.get("account_id", binding.account_id)),
        cast("str", changes.get("context_ref", binding.context_ref)),
        cast("int", changes.get("generation", binding.generation)),
    )


def _alter_observation(
    observation: IdentityObservation, changes: dict[str, object]
) -> IdentityObservation:
    return IdentityObservation(
        binding=cast("IdentityBinding", changes.get("binding", observation.binding)),
        auth_reported=cast("bool | None", changes.get("auth_reported", observation.auth_reported)),
        email_state=cast("EmailState", changes.get("email_state", observation.email_state)),
        email=cast("str | None", changes.get("email", observation.email)),
        source=cast("IdentitySource", changes.get("source", observation.source)),
        observed_utc_ns=cast("int", changes.get("observed_utc_ns", observation.observed_utc_ns)),
        reason=cast("IdentityReason | None", changes.get("reason", observation.reason)),
    )


def test_claude_uses_only_official_email_and_preserves_exact_display_text() -> None:
    observation = _parse(
        _claude(
            accountLabel="Other@domain.test",
            username="different-user",
            token=PRIVATE_MARKER,
            organisation={"email": "Organisation@domain.test"},
        )
    )
    assert observation.binding == _binding()
    assert observation.auth_reported is True
    assert observation.email_state is EmailState.KNOWN
    assert observation.email == EMAIL
    assert observation.source is CLAUDE_SOURCE
    assert observation.observed_utc_ns == OBSERVED
    assert observation.reason is None
    assert PRIVATE_MARKER not in repr(observation)


def test_codex_reads_one_documented_account_reply_without_model_or_plan_assumptions() -> None:
    observation = _codex(_reply(_chatgpt(planType="future-plan-name")))
    assert observation.binding == _binding(CODEX)
    assert observation.auth_reported is True
    assert observation.email_state is EmailState.KNOWN
    assert observation.email == EMAIL
    assert observation.source is CODEX_SOURCE
    assert observation.reason is None


def test_only_explicit_codex_null_is_documented_absence() -> None:
    observation = _codex(_reply(_chatgpt(email=None)))
    assert observation.auth_reported is True
    assert observation.email_state is EmailState.ABSENT
    assert observation.email is None
    assert observation.reason is None


@pytest.mark.parametrize("value", [None, ""])
def test_claude_null_or_empty_email_never_claims_absence(value: object) -> None:
    observation = _parse(_claude(email=value))
    assert observation.auth_reported is True
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.email is None
    assert observation.reason is IdentityReason.INVALID_EMAIL


@pytest.mark.parametrize("provider", [CLAUDE, CODEX])
def test_missing_email_does_not_fall_back_to_account_labels_or_nested_fields(
    provider: ProviderId,
) -> None:
    if provider is CLAUDE:
        document = json.loads(_claude())
        del document["email"]
        document.update(accountLabel=EMAIL, username=EMAIL, token=EMAIL, profile={"email": EMAIL})
        observation = _parse(_json(document))
    else:
        account = _chatgpt()
        del account["email"]
        account.update(label=EMAIL, username=EMAIL, token=EMAIL, profile={"email": EMAIL})
        observation = _codex(_reply(account))
    assert observation.auth_reported is True
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.email is None
    assert observation.reason is IdentityReason.EMAIL_NOT_REPORTED


@pytest.mark.parametrize(
    "value",
    [
        False,
        1,
        [],
        {"email": EMAIL},
        "managed:kimi-code",
        "synthetic-github-user",
        "sk-synthetic-token-only",
        "@domain.test",
        "Alice@",
        "Alice@@domain.test",
        "Alice\n@domain.test",
        "Alice\r@domain.test",
        "Alice\x00@domain.test",
        "Alice\x7f@domain.test",
        "Alice\x85@domain.test",
        "Alice\x1b[31m@domain.test",
        "Alice\u202e@domain.test",
        "Alice\u2066@domain.test",
        "Alice\u200b@domain.test",
        "Alice\u00a0@domain.test",
        "Alice\ud800@domain.test",
        "<Alice>@domain.test",
        '"Alice"@domain.test',
        " Alice@domain.test",
        "Alice@domain.test ",
    ],
)
def test_invalid_email_is_unknown_without_echo_or_authentication_coercion(value: object) -> None:
    observation = _codex(_reply(_chatgpt(email=value)))
    assert observation.auth_reported is True
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.email is None
    assert observation.reason is IdentityReason.INVALID_EMAIL
    assert "domain.test" not in repr(observation)


@pytest.mark.parametrize(
    "email", ["بريد@domain.test", "École+日本@domain.test", "A\u0301@domain.test"]
)
def test_unicode_letters_and_combining_characters_are_preserved_not_normalized(email: str) -> None:
    observation = _parse(_claude(email=email))
    assert observation.email_state is EmailState.KNOWN
    assert observation.email == email


def test_email_cap_is_utf8_bytes_at_exact_boundary() -> None:
    tail = "@domain.test"
    local_bytes = MAX_EMAIL_BYTES - len(tail.encode("utf-8"))
    email = "é" * (local_bytes // len("é".encode())) + tail
    assert len(email.encode("utf-8")) == MAX_EMAIL_BYTES
    assert _parse(_claude(email=email)).email == email
    refused = _parse(_claude(email="x" + email))
    assert refused.email_state is EmailState.UNKNOWN
    assert refused.email is None
    assert refused.reason is IdentityReason.INVALID_EMAIL


def test_metadata_size_cap_is_applied_before_strict_json_parse() -> None:
    data = _claude()
    bounded = data + b" " * (MAX_METADATA_BYTES - len(data))
    assert len(bounded) == MAX_METADATA_BYTES
    assert _parse(bounded).email == EMAIL
    refused = _parse(bounded + b" ")
    assert refused.email is None
    assert refused.reason is IdentityReason.MALFORMED_METADATA


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not-json-SYNTHETIC_PRIVATE_METADATA",
        b"\xff",
        b"\xef\xbb\xbf{}",
        b"[]",
        b"null",
        b"true",
        b'{"loggedIn":true,"loggedIn":false}',
        b'{"ignored":{"email":"A@domain.test","email":"B@domain.test"}}',
        b'{"ignored":NaN}',
        b'{"ignored":Infinity}',
        b'{"ignored":1.2}',
        b'{"ignored":1e3}',
        b"[" * (MAX_NESTING + 1) + b"0" + b"]" * (MAX_NESTING + 1),
        b"\x1b[31m{}",
    ],
)
def test_malformed_or_ambiguous_json_never_retains_identity(data: bytes) -> None:
    observation = _parse(data)
    assert observation.auth_reported is None
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.email is None
    assert observation.reason is IdentityReason.MALFORMED_METADATA
    assert PRIVATE_MARKER not in repr(observation)


@pytest.mark.parametrize("method", ["api_key", "api_key_helper", "oauth_token", "third_party"])
def test_claude_other_auth_modes_cannot_supply_subscription_identity(method: str) -> None:
    observation = _parse(_claude(authMethod=method))
    assert observation.auth_reported is True
    assert observation.email is None
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.reason is IdentityReason.UNSUPPORTED_AUTH


def test_claude_signed_out_discards_even_a_returned_email() -> None:
    observation = _parse(_claude(loggedIn=False))
    assert observation.auth_reported is False
    assert observation.email is None
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.reason is IdentityReason.SIGNED_OUT


@pytest.mark.parametrize("flag", [1, 0, "true", None])
def test_claude_auth_flag_must_be_native_boolean(flag: object) -> None:
    observation = _parse(_claude(loggedIn=flag))
    assert observation.auth_reported is None
    assert observation.email is None
    assert observation.email_state is EmailState.UNKNOWN


@pytest.mark.parametrize("kind", ["apiKey", "amazonBedrock", "unknownFutureAccount"])
def test_codex_non_chatgpt_account_does_not_infer_an_email(kind: str) -> None:
    observation = _codex(_reply(_chatgpt(type=kind)))
    assert observation.auth_reported is None
    assert observation.email is None
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.reason is IdentityReason.UNSUPPORTED_AUTH


def test_codex_null_account_and_non_openai_provider_have_distinct_auth_meanings() -> None:
    signed_out = _codex(_reply(None))
    assert signed_out.auth_reported is False
    assert signed_out.reason is IdentityReason.SIGNED_OUT
    custom = _codex(_reply(None, requires=False))
    assert custom.auth_reported is None
    assert custom.reason is IdentityReason.UNSUPPORTED_AUTH
    cached = _codex(_reply(_chatgpt(), requires=False))
    assert cached.auth_reported is None
    assert cached.email is None
    assert cached.reason is IdentityReason.UNSUPPORTED_AUTH


@pytest.mark.parametrize("flag", [1, 0, "true", None])
def test_codex_requires_auth_flag_is_not_coerced(flag: object) -> None:
    observation = _codex(_reply(_chatgpt(), requires=flag))
    assert observation.auth_reported is None
    assert observation.email is None
    assert observation.reason is IdentityReason.MALFORMED_METADATA


@pytest.mark.parametrize(
    "data",
    [
        _reply(_chatgpt(), identity=REQUEST + 1),
        _reply(_chatgpt(), identity=True),
        _json({"result": {"account": _chatgpt(), "requiresOpenaiAuth": True}}),
        _json({"id": REQUEST, "result": {}, "error": {"message": PRIVATE_MARKER}}),
        _json({"id": REQUEST, "method": "account/updated", "params": {"email": EMAIL}}),
        _json([{"id": REQUEST, "result": {}}, {"id": REQUEST, "result": {}}]),
        _reply(_chatgpt()) + b"\n" + _reply(_chatgpt()),
    ],
)
def test_codex_rpc_correlation_and_single_reply_cardinality_are_required(data: bytes) -> None:
    observation = _codex(data)
    assert observation.auth_reported is None
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.email is None
    assert PRIVATE_MARKER not in repr(observation)


@pytest.mark.parametrize("caller_request_id", [None, True, -1, MAX_INT64 + 1])
def test_invalid_caller_request_id_is_fixed_and_data_free(caller_request_id: int | None) -> None:
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_REQUEST$") as caught:
        _codex(_reply(_chatgpt()), request=caller_request_id)
    assert EMAIL not in str(caught.value)


@pytest.mark.parametrize(
    "provider",
    [ProviderId.GROK_CLI, ProviderId.COPILOT_CLI, ProviderId.KIMI_CLI, ProviderId.AGY_CLI],
)
def test_unsupported_providers_do_not_promote_labels_or_login_text_to_identity(
    provider: ProviderId,
) -> None:
    observation = _parse(
        _json({"email": EMAIL, "loggedIn": True, "account": "managed:kimi-code"}),
        binding=_binding(provider),
        source=IdentitySource.UNSUPPORTED,
    )
    assert observation.binding.provider_id is provider
    assert observation.auth_reported is None
    assert observation.email_state is EmailState.UNKNOWN
    assert observation.email is None
    assert observation.reason is IdentityReason.UNSUPPORTED


def test_agy_ui_observation_is_not_an_implemented_metadata_parser() -> None:
    observation = _parse(
        b"Signed in: Alice@domain.test Google AI Plus",
        binding=_binding(ProviderId.AGY_CLI),
        source=IdentitySource.AGY_OFFICIAL_ACCOUNT_UI,
    )
    assert observation.auth_reported is None
    assert observation.email is None
    assert observation.reason is IdentityReason.UNSUPPORTED


def test_supported_source_cannot_be_relabelled_as_another_provider() -> None:
    observation = _parse(_claude(), binding=_binding(ProviderId.KIMI_CLI))
    assert observation.source is IdentitySource.UNSUPPORTED
    assert observation.email is None
    assert observation.reason is IdentityReason.SOURCE_MISMATCH


@pytest.mark.parametrize(
    "changes",
    [
        {"provider_id": "claude_cli"},
        {"account_id": EMAIL},
        {"account_id": "acc_" + "0" * 25},
        {"context_ref": EMAIL},
        {"context_ref": "/private/home"},
        {"context_ref": "x" * 65},
        {"generation": True},
        {"generation": -1},
        {"generation": MAX_INT64 + 1},
    ],
)
def test_invalid_scope_is_refused_without_echo(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_BINDING$") as caught:
        _alter_binding(_binding(), changes)
    assert EMAIL not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("timestamp", [True, -1, MAX_INT64 + 1])
def test_observation_time_uses_the_existing_strict_utc_bound(timestamp: int) -> None:
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_TIME$"):
        _parse(_claude(), observed=timestamp)
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_TIME$"):
        project_identity(_binding(), None, minimum_observed_utc_ns=timestamp)


def test_zero_time_and_maximum_generation_are_valid_without_reading_a_clock() -> None:
    binding = replace(_binding(), generation=MAX_INT64, context_ref="x" * 64)
    observation = _parse(_claude(), binding=binding, observed=0)
    assert project_identity(binding, observation).observed_utc_ns == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"auth_reported": False},
        {"auth_reported": 1},
        {"email": None},
        {"email": PRIVATE_MARKER},
        {"email_state": EmailState.ABSENT, "email": None},
        {"email_state": EmailState.UNKNOWN, "reason": IdentityReason.INVALID_EMAIL},
        {"source": IdentitySource.UNSUPPORTED},
        {"reason": IdentityReason.INVALID_EMAIL},
    ],
)
def test_inconsistent_observation_cannot_be_constructed_or_leak_email(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_OBSERVATION$") as caught:
        _alter_observation(_parse(_claude()), changes)
    assert EMAIL not in "".join(traceback.format_exception(caught.value))


def test_projection_reuses_one_matched_observation_and_hides_email_from_repr() -> None:
    observation = _parse(_claude())
    view = project_identity(_binding(), observation)
    assert view.observation is observation
    assert view.email == EMAIL
    assert view.email_state is EmailState.KNOWN
    assert view.auth_reported is True
    assert view.observed_utc_ns == OBSERVED
    assert view.refresh_state is RefreshState.IDLE
    assert view.reason is None
    assert EMAIL not in repr(view)
    assert EMAIL not in repr(observation)


@pytest.mark.parametrize(
    "changes",
    [
        {"provider_id": CODEX},
        {"account_id": OTHER_ACCOUNT},
        {"context_ref": "production-ai-claude"},
        {"generation": GENERATION + 1},
    ],
)
def test_late_provider_account_context_or_generation_reply_cannot_cross_bindings(
    changes: dict[str, object],
) -> None:
    observation = _parse(_claude())
    current = _alter_binding(_binding(), changes)
    view = project_identity(current, observation)
    assert view.binding is current
    assert view.observation is None
    assert view.email is None
    assert view.auth_reported is None
    assert view.observed_utc_ns is None
    assert view.email_state is EmailState.UNKNOWN
    assert view.reason is IdentityReason.STALE_BINDING


def test_old_timestamp_is_rejected_but_exact_watermark_is_accepted() -> None:
    observation = _parse(_claude())
    stale = project_identity(_binding(), observation, minimum_observed_utc_ns=OBSERVED + 1)
    assert stale.email is None
    assert stale.reason is IdentityReason.STALE_OBSERVATION
    current = project_identity(_binding(), observation, minimum_observed_utc_ns=OBSERVED)
    assert current.email == EMAIL


def test_signout_generation_invalidation_prevents_a_delayed_signed_in_reply() -> None:
    old = _parse(_claude())
    current = replace(_binding(), generation=GENERATION + 1)
    signed_out = _parse(_claude(loggedIn=False), binding=current)
    assert project_identity(current, signed_out).auth_reported is False
    assert project_identity(current, signed_out).email is None
    delayed = project_identity(current, old)
    assert delayed.email is None
    assert delayed.reason is IdentityReason.STALE_BINDING


def test_failed_refresh_never_presents_old_email_as_current_or_absent() -> None:
    observation = _parse(_claude())
    running = project_identity(_binding(), observation, refresh_state=RefreshState.RUNNING)
    assert running.email == EMAIL
    assert running.observed_utc_ns == OBSERVED
    assert running.refresh_state is RefreshState.RUNNING
    failed = project_identity(_binding(), observation, refresh_state=RefreshState.FAILED)
    assert failed.email is None
    assert failed.auth_reported is None
    assert failed.email_state is EmailState.UNKNOWN
    assert failed.reason is IdentityReason.REFRESH_FAILED
    missing = project_identity(_binding(), None)
    assert missing.email_state is EmailState.UNKNOWN
    assert missing.email is None
    assert missing.reason is IdentityReason.NO_OBSERVATION


def test_view_constructor_refuses_scope_mismatch_or_failed_refresh_with_old_value() -> None:
    observation = _parse(_claude())
    other = replace(_binding(), account_id=OTHER_ACCOUNT)
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_VIEW$"):
        IdentityView(other, observation, RefreshState.IDLE, None)
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_VIEW$"):
        IdentityView(_binding(), observation, RefreshState.FAILED, None)
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_VIEW$"):
        IdentityView(_binding(), None, RefreshState.IDLE, None)


def test_native_type_checks_do_not_coerce_untrusted_scope_source_or_data() -> None:
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_SCOPE$"):
        _parse(_claude(), binding=cast("IdentityBinding", {"account_id": ACCOUNT}))
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_SCOPE$"):
        _parse(_claude(), source=cast("IdentitySource", "CLAUDE_AUTH_STATUS_JSON"))
    malformed = _parse(cast("bytes", "Alice@domain.test"))
    assert malformed.email is None
    assert malformed.reason is IdentityReason.MALFORMED_METADATA


@pytest.mark.parametrize("attribute", ["email", "reason"])
def test_observation_is_immutable(attribute: str) -> None:
    observation = _parse(_claude())
    with pytest.raises(FrozenInstanceError):
        setattr(observation, attribute, "Other@domain.test")


def test_binding_and_view_representations_never_include_raw_context_or_body() -> None:
    binding = replace(_binding(), context_ref=PRIVATE_MARKER)
    observation = _parse(_claude(body=PRIVATE_MARKER), binding=binding)
    view = project_identity(binding, observation)
    for value in (binding, observation, view):
        assert PRIVATE_MARKER not in repr(value)
        assert PRIVATE_MARKER not in str(value)
        assert EMAIL not in repr(value)
        assert EMAIL not in str(value)
    assert view.email == EMAIL
    assert binding.context_ref == PRIVATE_MARKER


def test_signed_out_observation_reason_cannot_contradict_authentication() -> None:
    observation = _parse(_claude(loggedIn=False))
    with pytest.raises(ValueError, match=r"^IDENTITY_INVALID_OBSERVATION$"):
        replace(observation, auth_reported=True)
