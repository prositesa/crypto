"""FN34 first-run wizard state-machine tests; no credentials or provider calls."""

import ast
from dataclasses import replace

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.wizard_model import (
    LocalAIState,
    PhonePairingState,
    ProviderTestState,
    RootCertificateState,
    WizardBlock,
    WizardError,
    WizardState,
    WizardStep,
)


def _with_safe_box_ready(state: WizardState) -> WizardState:
    """P17 AMENDMENT 3 items done: both roots trusted, old root gone, phone paired."""
    return replace(
        state,
        phone_root_certificate=RootCertificateState.TRUSTED,
        laptop_root_certificate=RootCertificateState.TRUSTED,
        phone_pairing=PhonePairingState.PAIRED,
    )


def test_ten_step_golden_path_finishes_only_after_email_safety_and_safe_box() -> None:
    state = WizardState()
    assert state.step is WizardStep.VAULT_KEY
    assert not state.can_advance()
    state = replace(state, vault_ready=True, exchange_ready=True, providers_ready=True)
    state = state.advance()
    assert state.step is WizardStep.EXCHANGE_KEY
    state = state.advance()
    assert state.step is WizardStep.PROVIDERS
    state = state.advance()
    assert state.step is WizardStep.TEST_CHATGPT
    state = replace(state, chatgpt=ProviderTestState.CONNECTED)
    state = state.advance()
    assert state.step is WizardStep.TEST_CLAUDE
    state = replace(state, claude=ProviderTestState.CONNECTED)
    state = state.advance()
    assert state.step is WizardStep.TEST_GEMINI
    state = replace(state, gemini=ProviderTestState.CONNECTED)
    state = state.advance()
    assert state.step is WizardStep.LOCAL_AI
    state = replace(state, local_ai=LocalAIState.SKIPPED)
    state = state.advance()
    assert state.step is WizardStep.RISK_LIMITS
    state = replace(state, risk_ready=True)
    state = state.advance()
    assert state.step is WizardStep.MODE
    state = replace(state, mode_ready=True)
    state = state.advance()
    assert state.step is WizardStep.HEALTH_CHECK
    state = replace(state, health_ready=True)
    assert not state.can_advance()
    state = replace(state, email_ready=True, safety_ready=True)
    assert not state.can_advance()
    with pytest.raises(WizardError, match=WizardBlock.STEP_INCOMPLETE.value):
        state.advance()
    state = _with_safe_box_ready(state)
    state = state.advance()
    assert state.is_complete
    assert not state.can_advance()
    with pytest.raises(WizardError, match=WizardBlock.COMPLETE.value):
        state.advance()


def _provider_step(step: WizardStep) -> WizardState:
    return WizardState(
        step=step,
        vault_ready=True,
        exchange_ready=True,
        providers_ready=True,
        chatgpt=ProviderTestState.CONNECTED,
        claude=ProviderTestState.CONNECTED,
        gemini=ProviderTestState.CONNECTED,
    )


def _with_provider_state(
    state: WizardState, step: WizardStep, blocked: ProviderTestState
) -> WizardState:
    if step is WizardStep.TEST_CHATGPT:
        return replace(state, chatgpt=blocked)
    if step is WizardStep.TEST_CLAUDE:
        return replace(state, claude=blocked)
    return replace(state, gemini=blocked)


@pytest.mark.parametrize(
    "blocked",
    [
        ProviderTestState.NOT_TESTED,
        ProviderTestState.AUTHENTICATION_REQUIRED,
        ProviderTestState.UNAVAILABLE,
        ProviderTestState.RATE_LIMITED,
        ProviderTestState.ERROR,
    ],
)
@pytest.mark.parametrize(
    "step", [WizardStep.TEST_CHATGPT, WizardStep.TEST_CLAUDE, WizardStep.TEST_GEMINI]
)
def test_only_connected_advances_provider_steps(
    step: WizardStep, blocked: ProviderTestState
) -> None:
    state = _with_provider_state(_provider_step(step), step, blocked)
    assert not state.can_advance()
    with pytest.raises(WizardError, match=WizardBlock.STEP_INCOMPLETE.value):
        state.advance()


def test_local_ai_requires_explicit_choice_and_allows_skip() -> None:
    state = _provider_step(WizardStep.LOCAL_AI)
    assert not state.can_advance()
    state = replace(state, local_ai=LocalAIState.CONFIGURED)
    assert state.can_advance()
    state = replace(state, local_ai=LocalAIState.SKIPPED)
    assert state.can_advance()


def test_final_step_requires_email_safety_and_all_previous_steps() -> None:
    state = _with_safe_box_ready(
        WizardState(
            step=WizardStep.HEALTH_CHECK,
            health_ready=True,
            email_ready=True,
            safety_ready=True,
        )
    )
    assert not state.can_advance()
    with pytest.raises(ValueError, match="completed requires every"):
        replace(state, completed=True)


def _final_step_ready() -> WizardState:
    return _with_safe_box_ready(
        WizardState(
            step=WizardStep.HEALTH_CHECK,
            vault_ready=True,
            exchange_ready=True,
            providers_ready=True,
            chatgpt=ProviderTestState.CONNECTED,
            claude=ProviderTestState.CONNECTED,
            gemini=ProviderTestState.CONNECTED,
            local_ai=LocalAIState.CONFIGURED,
            risk_ready=True,
            mode_ready=True,
            health_ready=True,
            email_ready=True,
            safety_ready=True,
        )
    )


def test_every_requirement_ready_completes() -> None:
    state = _final_step_ready()
    assert state.can_advance()
    assert state.advance().is_complete
    assert replace(state, completed=True).is_complete


@pytest.mark.parametrize(
    "blocked",
    [
        RootCertificateState.NOT_INSTALLED,
        RootCertificateState.INSTALLED_NOT_TRUSTED,
        RootCertificateState.OLD_ROOT_PRESENT,
    ],
)
@pytest.mark.parametrize("device", ["phone", "laptop"])
def test_root_certificate_must_be_trusted_with_old_root_removed(
    device: str, blocked: RootCertificateState
) -> None:
    if device == "phone":
        state = replace(_final_step_ready(), phone_root_certificate=blocked)
    else:
        state = replace(_final_step_ready(), laptop_root_certificate=blocked)
    assert not state.can_advance()
    with pytest.raises(WizardError, match=WizardBlock.STEP_INCOMPLETE.value):
        state.advance()
    with pytest.raises(ValueError, match="completed requires every"):
        replace(state, completed=True)


@pytest.mark.parametrize(
    "blocked",
    [
        PhonePairingState.NOT_PAIRED,
        PhonePairingState.PENDING_APPROVAL,
        PhonePairingState.PAIRED_PHRASE_MISSING,
    ],
)
def test_phone_must_be_paired_with_phrase_set(blocked: PhonePairingState) -> None:
    state = replace(_final_step_ready(), phone_pairing=blocked)
    assert not state.can_advance()
    with pytest.raises(WizardError, match=WizardBlock.STEP_INCOMPLETE.value):
        state.advance()
    with pytest.raises(ValueError, match="completed requires every"):
        replace(state, completed=True)


def test_safe_box_items_do_not_block_earlier_steps() -> None:
    state = _provider_step(WizardStep.TEST_CLAUDE)
    assert state.phone_pairing is PhonePairingState.NOT_PAIRED
    assert state.phone_root_certificate is RootCertificateState.NOT_INSTALLED
    assert state.can_advance()
    assert state.advance().step is WizardStep.TEST_GEMINI


def test_still_ten_steps_and_no_sbgk_or_bench_trust_step() -> None:
    assert [step.value for step in WizardStep] == list(range(1, 11))
    names = {step.name.lower() for step in WizardStep} | set(WizardState.__dataclass_fields__)
    assert not any(part in name for name in names for part in ("sbgk", "bench", "tofu"))


def test_invalid_native_values_are_refused() -> None:
    with pytest.raises(TypeError, match="native bool"):
        WizardState(vault_ready=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="WizardStep"):
        WizardState(step=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="RootCertificateState"):
        WizardState(phone_root_certificate="TRUSTED")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="RootCertificateState"):
        WizardState(laptop_root_certificate="TRUSTED")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="PhonePairingState"):
        WizardState(phone_pairing="PAIRED")  # type: ignore[arg-type]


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
