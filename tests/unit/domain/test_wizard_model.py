"""FN34 first-run wizard state-machine tests; no credentials or provider calls."""

import ast
from dataclasses import replace

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.wizard_model import (
    LocalAIState,
    ProviderTestState,
    WizardBlock,
    WizardError,
    WizardState,
    WizardStep,
)


def test_ten_step_golden_path_finishes_only_after_email_and_safety() -> None:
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
    state = WizardState(
        step=WizardStep.HEALTH_CHECK,
        health_ready=True,
        email_ready=True,
        safety_ready=True,
    )
    assert not state.can_advance()
    with pytest.raises(ValueError, match="completed requires every"):
        replace(state, completed=True)


def test_invalid_native_values_are_refused() -> None:
    with pytest.raises(TypeError, match="native bool"):
        WizardState(vault_ready=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="WizardStep"):
        WizardState(step=1)  # type: ignore[arg-type]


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
