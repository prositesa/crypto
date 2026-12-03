"""FN34 first-run wizard state-machine tests; no credentials or provider calls."""

import ast
import dataclasses
from dataclasses import replace
from enum import Enum
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.wizard_model import (
    SAFE_BOX_PAGE_STEPS,
    LocalAIState,
    PeerRecreationState,
    PhonePairingState,
    ProviderTestState,
    RootCertificateState,
    WizardBlock,
    WizardError,
    WizardState,
    WizardStep,
)

_S = WizardStep
_P = ProviderTestState
_NOT_CONNECTED = (
    _P.AUTHENTICATION_REQUIRED,
    _P.UNAVAILABLE,
    _P.RATE_LIMITED,
    _P.ERROR,
)
_PROVIDER_FIELDS = {
    _S.TEST_CHATGPT: ("chatgpt", "chatgpt_skipped"),
    _S.TEST_CLAUDE: ("claude", "claude_skipped"),
    _S.TEST_GEMINI: ("gemini", "gemini_skipped"),
}
_NO_AI_AT_ALL: dict[str, Any] = {
    "chatgpt": _P.UNAVAILABLE,
    "chatgpt_skipped": True,
    "claude": _P.AUTHENTICATION_REQUIRED,
    "claude_skipped": True,
    "gemini": _P.UNAVAILABLE,
    "gemini_skipped": True,
    "local_ai": LocalAIState.SKIPPED,
}


def _all_ready(step: WizardStep = _S.HEALTH_CHECK) -> WizardState:
    """Every requirement met, at ``step``, not yet completed."""
    return WizardState(
        step=step,
        trial_ai_logins_removed=True,
        vault_ready=True,
        exchange_ready=True,
        providers_ready=True,
        chatgpt=_P.CONNECTED,
        claude=_P.CONNECTED,
        gemini=_P.CONNECTED,
        local_ai=LocalAIState.CONFIGURED,
        risk_ready=True,
        mode_ready=True,
        health_ready=True,
        email_ready=True,
        phone_peer_recreation=PeerRecreationState.DONE,
        phone_root_certificate=RootCertificateState.TRUSTED,
        laptop_root_certificate=RootCertificateState.TRUSTED,
        phone_pairing=PhonePairingState.PAIRED,
    )


def _provider_breakers(step: WizardStep) -> dict[str, dict[str, Any]]:
    outcome, skipped = _PROVIDER_FIELDS[step]
    return {
        f"{outcome}_not_tested": {outcome: _P.NOT_TESTED},
        f"{outcome}_not_tested_skipped": {outcome: _P.NOT_TESTED, skipped: True},
        f"{outcome}_unavailable_not_skipped": {outcome: _P.UNAVAILABLE},
    }


# Each entry breaks exactly ONE step of an otherwise ready state (checked below).
_BREAKERS: dict[WizardStep, dict[str, dict[str, Any]]] = {
    _S.VAULT_KEY: {
        "vault_ready": {"vault_ready": False},
        "la4_trial_ai_logins": {"trial_ai_logins_removed": False},
    },
    _S.EXCHANGE_KEY: {"exchange_ready": {"exchange_ready": False}},
    _S.PROVIDERS: {"providers_ready": {"providers_ready": False}},
    _S.TEST_CHATGPT: _provider_breakers(_S.TEST_CHATGPT),
    _S.TEST_CLAUDE: _provider_breakers(_S.TEST_CLAUDE),
    _S.TEST_GEMINI: _provider_breakers(_S.TEST_GEMINI),
    _S.LOCAL_AI: {
        "local_ai_not_configured": {"local_ai": LocalAIState.NOT_CONFIGURED},
        "no_ai_at_all": _NO_AI_AT_ALL,
    },
    _S.RISK_LIMITS: {"risk_ready": {"risk_ready": False}},
    _S.MODE: {"mode_ready": {"mode_ready": False}},
    _S.HEALTH_CHECK: {
        "health_ready": {"health_ready": False},
        "email_ready": {"email_ready": False},
        "rs8_pending": {"phone_peer_recreation": PeerRecreationState.PENDING},
    },
}
_BREAKER_CASES = [
    pytest.param(owner, changes, id=f"{owner.name}-{name}")
    for owner, breakers in _BREAKERS.items()
    for name, changes in breakers.items()
]
_STAGE_CASES = [
    pytest.param(stage, owner, changes, id=f"at_{stage.name}-{owner.name}-{name}")
    for owner, breakers in _BREAKERS.items()
    for name, changes in breakers.items()
    for stage in WizardStep
]
_SAFE_BOX_BREAKERS = [
    pytest.param({field: blocked}, id=f"{field}-{blocked.value}")
    for field in ("phone_root_certificate", "laptop_root_certificate")
    for blocked in (
        RootCertificateState.NOT_INSTALLED,
        RootCertificateState.INSTALLED_NOT_TRUSTED,
        RootCertificateState.OLD_ROOT_PRESENT,
    )
] + [
    pytest.param({"phone_pairing": blocked}, id=f"phone_pairing-{blocked.value}")
    for blocked in (
        PhonePairingState.NOT_PAIRED,
        PhonePairingState.PENDING_APPROVAL,
        PhonePairingState.PAIRED_PHRASE_MISSING,
    )
]


def _set(state: WizardState, name: str, *, value: object) -> WizardState:
    changes: dict[str, Any] = {name: value}
    return replace(state, **changes)


def _refused(state: WizardState, code: WizardBlock) -> None:
    with pytest.raises(WizardError) as caught:
        state.advance()
    assert caught.value.code is code
    assert str(caught.value) == code.value


def test_ten_step_golden_path_in_plan_order() -> None:
    state = WizardState()
    assert state.step is _S.VAULT_KEY
    assert not state.can_advance()
    state = replace(state, vault_ready=True)
    assert not state.can_advance()  # LA-4 comes before the vault key exists
    state = replace(state, trial_ai_logins_removed=True).advance()
    assert state.step is _S.EXCHANGE_KEY
    state = replace(state, exchange_ready=True)
    assert not state.can_advance()  # the key wizard is on the safe-box page
    state = replace(
        state,
        phone_root_certificate=RootCertificateState.TRUSTED,
        laptop_root_certificate=RootCertificateState.TRUSTED,
    )
    assert not state.can_advance()
    state = replace(state, phone_pairing=PhonePairingState.PAIRED).advance()
    assert state.step is _S.PROVIDERS
    assert not state.can_advance()
    state = replace(state, providers_ready=True).advance()
    assert state.step is _S.TEST_CHATGPT
    state = replace(state, chatgpt=_P.UNAVAILABLE)
    assert not state.can_advance()
    state = replace(state, chatgpt_skipped=True).advance()
    assert state.step is _S.TEST_CLAUDE
    state = replace(state, claude=_P.CONNECTED).advance()
    assert state.step is _S.TEST_GEMINI
    state = replace(state, gemini=_P.UNAVAILABLE, gemini_skipped=True).advance()
    assert state.step is _S.LOCAL_AI
    assert not state.can_advance()
    state = replace(state, local_ai=LocalAIState.SKIPPED).advance()
    assert state.step is _S.RISK_LIMITS
    assert not state.can_advance()
    state = replace(state, risk_ready=True).advance()
    assert state.step is _S.MODE
    assert not state.can_advance()
    state = replace(state, mode_ready=True).advance()
    assert state.step is _S.HEALTH_CHECK
    state = replace(state, health_ready=True)
    assert not state.can_advance()
    state = replace(state, email_ready=True)
    assert not state.can_advance()
    _refused(state, WizardBlock.STEP_INCOMPLETE)
    state = replace(state, phone_peer_recreation=PeerRecreationState.DECLINED)
    assert state.missing_steps() == ()
    state = state.advance()
    assert state.is_complete
    assert state.chatgpt is _P.UNAVAILABLE  # skipping never fakes support
    assert state.gemini is _P.UNAVAILABLE
    assert not state.can_advance()
    _refused(state, WizardBlock.COMPLETE)


def test_every_step_has_a_requirement_that_can_be_missing() -> None:
    assert set(_BREAKERS) == set(WizardStep)
    assert WizardState().missing_steps() == tuple(WizardStep)


@pytest.mark.parametrize(("owner", "changes"), _BREAKER_CASES)
def test_each_requirement_belongs_to_exactly_its_step(
    owner: WizardStep, changes: dict[str, Any]
) -> None:
    assert _all_ready().missing_steps() == ()
    assert replace(_all_ready(), **changes).missing_steps() == (owner,)


@pytest.mark.parametrize(("owner", "changes"), _BREAKER_CASES)
def test_final_step_refuses_with_any_one_requirement_missing(
    owner: WizardStep, changes: dict[str, Any]
) -> None:
    del owner
    ready = _all_ready()
    assert ready.can_advance()
    state = replace(ready, **changes)
    assert not state.can_advance()
    _refused(state, WizardBlock.STEP_INCOMPLETE)
    assert not state.is_complete


@pytest.mark.parametrize(("stage", "owner", "changes"), _STAGE_CASES)
def test_a_step_rechecks_itself_and_every_earlier_step_only(
    stage: WizardStep, owner: WizardStep, changes: dict[str, Any]
) -> None:
    state = replace(_all_ready(stage), **changes)
    if owner <= stage:
        assert not state.can_advance()
        _refused(state, WizardBlock.STEP_INCOMPLETE)
    else:
        assert state.can_advance()
        assert state.advance().step is WizardStep(stage + 1)


@pytest.mark.parametrize("outcome", list(ProviderTestState))
@pytest.mark.parametrize("step", list(_PROVIDER_FIELDS))
def test_provider_step_is_done_by_connected_or_by_skip_after_a_tested_outcome(
    step: WizardStep, outcome: ProviderTestState
) -> None:
    outcome_field, skipped_field = _PROVIDER_FIELDS[step]
    plain = _set(_all_ready(), outcome_field, value=outcome)
    skipped = _set(plain, skipped_field, value=True)
    assert (step not in plain.missing_steps()) is (outcome is _P.CONNECTED)
    assert (step not in skipped.missing_steps()) is (outcome is not _P.NOT_TESTED)
    assert getattr(skipped, outcome_field) is outcome


@pytest.mark.parametrize("outcome", _NOT_CONNECTED)
@pytest.mark.parametrize("step", list(_PROVIDER_FIELDS))
def test_one_provider_not_connected_never_blocks_the_others(
    step: WizardStep, outcome: ProviderTestState
) -> None:
    outcome_field, skipped_field = _PROVIDER_FIELDS[step]
    state = _set(_all_ready(), outcome_field, value=outcome)
    assert state.missing_steps() == (step,)
    for later in WizardStep:
        if later > step:
            assert not replace(state, step=later).can_advance()
    state = _set(state, skipped_field, value=True)
    for stage in WizardStep:
        assert replace(state, step=stage).can_advance()
    assert state.advance().is_complete


def test_claude_is_tested_while_chatgpt_is_not_connected() -> None:
    state = replace(
        _all_ready(_S.TEST_CLAUDE),
        chatgpt=_P.AUTHENTICATION_REQUIRED,
        chatgpt_skipped=True,
        claude=_P.NOT_TESTED,
        gemini=_P.NOT_TESTED,
    )
    assert not state.can_advance()
    assert replace(state, claude=_P.CONNECTED).advance().step is _S.TEST_GEMINI


def test_no_ai_at_all_is_refused_and_a_local_model_alone_is_enough() -> None:
    state = replace(_all_ready(_S.LOCAL_AI), **_NO_AI_AT_ALL)
    assert state.missing_steps() == (_S.LOCAL_AI,)
    assert not state.can_advance()
    _refused(state, WizardBlock.STEP_INCOMPLETE)
    local_only = replace(state, local_ai=LocalAIState.CONFIGURED)
    assert local_only.advance().step is _S.RISK_LIMITS
    assert replace(local_only, step=_S.HEALTH_CHECK).advance().is_complete
    for connected in ("chatgpt", "claude", "gemini"):
        one = _set(state, connected, value=_P.CONNECTED)
        assert one.can_advance()


def test_la4_gates_the_vault_key_step() -> None:
    assert not WizardState(vault_ready=True).can_advance()
    assert WizardState(vault_ready=True).missing_steps()[0] is _S.VAULT_KEY
    assert not WizardState(trial_ai_logins_removed=True).can_advance()
    state = WizardState(vault_ready=True, trial_ai_logins_removed=True)
    assert state.can_advance()
    assert state.advance().step is _S.EXCHANGE_KEY


def test_safe_box_page_steps_are_the_key_wizard_and_the_ceilings_save() -> None:
    assert frozenset({_S.EXCHANGE_KEY, _S.RISK_LIMITS}) == SAFE_BOX_PAGE_STEPS


@pytest.mark.parametrize("changes", _SAFE_BOX_BREAKERS)
def test_safe_box_items_come_before_every_safe_box_page_step(changes: dict[str, Any]) -> None:
    assert replace(_all_ready(), **changes).missing_steps() == (_S.EXCHANGE_KEY, _S.RISK_LIMITS)
    at_vault = replace(_all_ready(_S.VAULT_KEY), **changes)
    assert at_vault.advance().step is _S.EXCHANGE_KEY  # step 1 is a shell act
    for stage in WizardStep:
        if stage >= _S.EXCHANGE_KEY:
            state = replace(_all_ready(stage), **changes)
            assert not state.can_advance()
            _refused(state, WizardBlock.STEP_INCOMPLETE)
    risk_only = replace(
        _all_ready(_S.RISK_LIMITS), phone_pairing=PhonePairingState.NOT_PAIRED, risk_ready=True
    )
    assert not risk_only.can_advance()


@pytest.mark.parametrize(
    "rs8", [PeerRecreationState.DONE, PeerRecreationState.DECLINED], ids=lambda s: s.value
)
def test_rs8_done_or_explicitly_declined_both_finish(rs8: PeerRecreationState) -> None:
    state = replace(_all_ready(), phone_peer_recreation=rs8)
    assert state.advance().is_complete


@pytest.mark.parametrize(
    ("regression", "missing"),
    [
        pytest.param({"gemini": _P.RATE_LIMITED}, (_S.TEST_GEMINI,), id="gemini-rate-limited"),
        pytest.param({"claude": _P.ERROR}, (_S.TEST_CLAUDE,), id="claude-error"),
        pytest.param({"health_ready": False}, (_S.HEALTH_CHECK,), id="health"),
        pytest.param(
            {"phone_pairing": PhonePairingState.PENDING_APPROVAL},
            (_S.EXCHANGE_KEY, _S.RISK_LIMITS),
            id="pairing",
        ),
        pytest.param(
            {"laptop_root_certificate": RootCertificateState.INSTALLED_NOT_TRUSTED},
            (_S.EXCHANGE_KEY, _S.RISK_LIMITS),
            id="laptop-root",
        ),
    ],
)
def test_completion_is_durable_and_a_later_regression_is_reported(
    regression: dict[str, Any], missing: tuple[WizardStep, ...]
) -> None:
    done = _all_ready().advance()
    assert done.is_complete
    assert done.missing_steps() == ()
    later = replace(done, **regression)
    assert later.is_complete
    assert later.missing_steps() == missing
    assert not later.can_advance()
    _refused(later, WizardBlock.COMPLETE)


def test_a_restored_completion_record_reports_every_live_gap() -> None:
    restored = WizardState(step=_S.HEALTH_CHECK, completed=True)
    assert restored.is_complete
    assert restored.missing_steps() == tuple(WizardStep)
    _refused(restored, WizardBlock.COMPLETE)


@pytest.mark.parametrize("step", [step for step in WizardStep if step is not _S.HEALTH_CHECK])
def test_completed_stays_at_the_health_check_step(step: WizardStep) -> None:
    with pytest.raises(ValueError, match="health-check step"):
        WizardState(step=step, completed=True)
    with pytest.raises(ValueError, match="health-check step"):
        replace(_all_ready().advance(), step=step)


def test_completion_is_set_only_by_advance_from_the_last_step() -> None:
    state = _all_ready(_S.MODE)
    following = state.advance()
    assert following.step is _S.HEALTH_CHECK
    assert not following.is_complete
    assert following.advance().is_complete


def test_still_ten_steps_and_no_sbgk_or_bench_trust_step() -> None:
    assert [step.value for step in WizardStep] == list(range(1, 11))
    names = {step.name.lower() for step in WizardStep} | set(WizardState.__dataclass_fields__)
    assert not any(part in name for name in names for part in ("sbgk", "bench", "tofu"))


_FIELDS = dataclasses.fields(WizardState)
_ENUM_FIELDS = [field for field in _FIELDS if isinstance(field.default, Enum)]
_BOOL_FIELDS = [field for field in _FIELDS if type(field.default) is bool]


def test_every_field_is_a_guarded_enum_or_native_bool() -> None:
    assert {field.name for field in _ENUM_FIELDS} | {field.name for field in _BOOL_FIELDS} == {
        field.name for field in _FIELDS
    }
    assert len(_BOOL_FIELDS) == 12
    assert len(_ENUM_FIELDS) == 9


@pytest.mark.parametrize("field", _ENUM_FIELDS, ids=lambda field: field.name)
def test_plain_values_are_refused_for_every_enum_field(field: dataclasses.Field[Any]) -> None:
    default = field.default
    assert isinstance(default, Enum)
    with pytest.raises(TypeError, match=f"{field.name} must be a {type(default).__name__}"):
        WizardState(**{field.name: default.value})


def test_local_ai_plain_string_is_refused() -> None:
    with pytest.raises(TypeError, match="LocalAIState"):
        WizardState(local_ai="NOT_CONFIGURED")  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [1, "False"], ids=["int-1", "str-False"])
@pytest.mark.parametrize("field", _BOOL_FIELDS, ids=lambda field: field.name)
def test_non_bool_values_are_refused_for_every_bool_field(
    field: dataclasses.Field[Any], value: object
) -> None:
    kwargs: dict[str, Any] = {field.name: value}
    with pytest.raises(TypeError, match=f"{field.name} must be a native bool"):
        WizardState(**kwargs)


def test_state_is_immutable() -> None:
    state = WizardState()
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.completed = True  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.vault_ready = True  # type: ignore[misc]
    assert not state.completed
    assert not state.vault_ready


def test_model_has_no_secret_or_paper_account_fields() -> None:
    field_names = set(WizardState.__dataclass_fields__)
    banned = {"secret", "password", "token", "credential", "private", "paper"}
    assert not any(part in name.lower() for name in field_names for part in banned)


def test_wizard_model_is_stdlib_only() -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / "wizard_model.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported <= {"dataclasses", "enum", "types", "typing"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )
