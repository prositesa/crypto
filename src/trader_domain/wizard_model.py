"""Pure ten-step Linux first-run wizard state machine (Phase 20 FN34).

Only readiness/status values live here. No credential value, provider call, PAPER account,
mode activation, network, I/O or secret text is accepted. E-mail and safety items are required
before completion; they are states reported by their owners, never collected by this model.

P17 AMENDMENT 3 (safe box) adds two more required items, kept beside the ten M§79 steps
(RULES-PRECEDENCE keeps "the same ten steps"):

- the new safe-box root certificate, installed and fully trusted on his phone and his laptop,
  with the old trader-vps root removed (FN17 TLS, si-design 4.8 touchpoints; P17-06: on iOS
  installing the profile alone does not trust it for TLS);
- his phone paired with the safe box: "اقتران هذا الجهاز" on the safe-box page, approval at
  the WinBox terminal, and his anti-phishing phrase set there (si-design 4.8 Pairing).

The same amendment makes the e-mail item `trader-safebox mail set` plus the safe-box test mail,
and removes the old "trust the sbgk and bench keys" step: image code pins them.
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


class RootCertificateState(StrEnum):
    """The new safe-box root on one device; only TRUSTED satisfies the wizard."""

    NOT_INSTALLED = "NOT_INSTALLED"
    INSTALLED_NOT_TRUSTED = "INSTALLED_NOT_TRUSTED"
    OLD_ROOT_PRESENT = "OLD_ROOT_PRESENT"
    TRUSTED = "TRUSTED"


class PhonePairingState(StrEnum):
    """His phone and the safe box; only PAIRED satisfies the wizard."""

    NOT_PAIRED = "NOT_PAIRED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    PAIRED_PHRASE_MISSING = "PAIRED_PHRASE_MISSING"
    PAIRED = "PAIRED"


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
    phone_root_certificate: RootCertificateState = RootCertificateState.NOT_INSTALLED
    laptop_root_certificate: RootCertificateState = RootCertificateState.NOT_INSTALLED
    phone_pairing: PhonePairingState = PhonePairingState.NOT_PAIRED
    completed: bool = False

    def __post_init__(self) -> None:
        if type(self.step) is not WizardStep:
            raise TypeError("step must be a WizardStep")
        for name in ("chatgpt", "claude", "gemini"):
            if type(getattr(self, name)) is not ProviderTestState:
                raise TypeError(f"{name} must be a ProviderTestState")
        if type(self.local_ai) is not LocalAIState:
            raise TypeError("local_ai must be a LocalAIState")
        for name in ("phone_root_certificate", "laptop_root_certificate"):
            if type(getattr(self, name)) is not RootCertificateState:
                raise TypeError(f"{name} must be a RootCertificateState")
        if type(self.phone_pairing) is not PhonePairingState:
            raise TypeError("phone_pairing must be a PhonePairingState")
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
            raise ValueError(
                "completed requires every wizard, e-mail, safety and safe-box requirement"
            )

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
    return (
        state.health_ready and state.email_ready and state.safety_ready and _safe_box_ready(state)
    )


def _safe_box_ready(state: WizardState) -> bool:
    """P17 AMENDMENT 3: both roots trusted with the old root gone, and the phone paired."""
    return (
        state.phone_root_certificate is RootCertificateState.TRUSTED
        and state.laptop_root_certificate is RootCertificateState.TRUSTED
        and state.phone_pairing is PhonePairingState.PAIRED
    )


def _all_ready(state: WizardState) -> bool:
    return all(_ready(state, step) for step in WizardStep)
