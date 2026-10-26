"""Pure ten-step Linux first-run wizard state machine (Phase 20 FN34).

Only readiness/status values live here. No credential value, provider call, PAPER account,
mode activation, network, I/O or secret text is accepted. E-mail and safety items are required
before completion; they are states reported by their owners, never collected by this model.
"""

from dataclasses import dataclass, replace
from enum import IntEnum, StrEnum
from types import MappingProxyType
from typing import Final


class WizardStep(IntEnum):
    VAULT_KEY = 1
    EXCHANGE_KEY = 2
    PROVIDERS = 3
    TEST_CHATGPT = 4
    TEST_CLAUDE = 5
    TEST_GEMINI = 6
    LOCAL_AI = 7
    RISK_LIMITS = 8
    MODE = 9
    HEALTH_CHECK = 10


class ProviderTestState(StrEnum):
    NOT_TESTED = "NOT_TESTED"
    CONNECTED = "CONNECTED"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    UNAVAILABLE = "UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    ERROR = "ERROR"


class LocalAIState(StrEnum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    CONFIGURED = "CONFIGURED"
    SKIPPED = "SKIPPED"


class WizardBlock(StrEnum):
    COMPLETE = "COMPLETE"
    STEP_INCOMPLETE = "STEP_INCOMPLETE"


class WizardError(ValueError):
    """A fixed refusal code; no user or credential text is copied into the error."""

    def __init__(self, code: WizardBlock) -> None:
        self.code = code
        super().__init__(code.value)


@dataclass(frozen=True, slots=True)
class WizardState:
    step: WizardStep = WizardStep.VAULT_KEY
    vault_ready: bool = False
    exchange_ready: bool = False
    providers_ready: bool = False
    chatgpt: ProviderTestState = ProviderTestState.NOT_TESTED
    claude: ProviderTestState = ProviderTestState.NOT_TESTED
    gemini: ProviderTestState = ProviderTestState.NOT_TESTED
    local_ai: LocalAIState = LocalAIState.NOT_CONFIGURED
    risk_ready: bool = False
    mode_ready: bool = False
    health_ready: bool = False
    email_ready: bool = False
    safety_ready: bool = False
    completed: bool = False

    def __post_init__(self) -> None:
        if type(self.step) is not WizardStep:
            raise TypeError("step must be a WizardStep")
        for name in ("chatgpt", "claude", "gemini"):
            if type(getattr(self, name)) is not ProviderTestState:
                raise TypeError(f"{name} must be a ProviderTestState")
        if type(self.local_ai) is not LocalAIState:
            raise TypeError("local_ai must be a LocalAIState")
        for name in (
            "vault_ready",
            "exchange_ready",
            "providers_ready",
            "risk_ready",
            "mode_ready",
            "health_ready",
            "email_ready",
            "safety_ready",
            "completed",
        ):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be a native bool")
        if self.completed and (self.step is not WizardStep.HEALTH_CHECK or not _all_ready(self)):
            raise ValueError("completed requires every wizard, e-mail and safety requirement")

    @property
    def is_complete(self) -> bool:
        return self.completed

    def can_advance(self) -> bool:
        if self.completed:
            return False
        for step in WizardStep:
            if step.value < self.step.value and not _ready(self, step):
                return False
        return _ready(self, self.step)

    def advance(self) -> "WizardState":
        """Return a new state after the current and all previous steps prove readiness."""
        if self.completed:
            raise WizardError(WizardBlock.COMPLETE)
        if not self.can_advance():
            raise WizardError(WizardBlock.STEP_INCOMPLETE)
        if self.step is WizardStep.HEALTH_CHECK:
            return replace(self, completed=True)
        return replace(self, step=WizardStep(self.step.value + 1))


_FLAG_FIELDS: Final = MappingProxyType(
    {
        WizardStep.VAULT_KEY: "vault_ready",
        WizardStep.EXCHANGE_KEY: "exchange_ready",
        WizardStep.PROVIDERS: "providers_ready",
        WizardStep.RISK_LIMITS: "risk_ready",
        WizardStep.MODE: "mode_ready",
    }
)
_PROVIDER_FIELDS: Final = MappingProxyType(
    {
        WizardStep.TEST_CHATGPT: "chatgpt",
        WizardStep.TEST_CLAUDE: "claude",
        WizardStep.TEST_GEMINI: "gemini",
    }
)


def _ready(state: WizardState, step: WizardStep) -> bool:
    flag = _FLAG_FIELDS.get(step)
    if flag is not None:
        return bool(getattr(state, flag))
    provider = _PROVIDER_FIELDS.get(step)
    if provider is not None:
        return getattr(state, provider) is ProviderTestState.CONNECTED
    if step is WizardStep.LOCAL_AI:
        return state.local_ai is not LocalAIState.NOT_CONFIGURED
    return state.health_ready and state.email_ready and state.safety_ready


def _all_ready(state: WizardState) -> bool:
    return all(_ready(state, step) for step in WizardStep)
