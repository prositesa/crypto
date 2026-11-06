"""Pure ten-step Linux first-run wizard state machine (Phase 20 FN34).

Only readiness/status values live here. No credential value, provider call, PAPER account,
mode activation, network, I/O or secret text is accepted. Every item is a state reported by its
owner, never collected by this model.

The ten M§79 steps stay (RULES-PRECEDENCE keeps "the same ten steps"). Their order rules:

- LA-4 (the trial AI CLIs and logins under /home/trader removed and checked by a names-only
  scan) is a SAFETY item that must be done before the vault key exists (P17 PLAN LA-4), so it
  is part of step 1.
- P17 AMENDMENT 3 (safe box) adds the new safe-box root certificate, installed and fully trusted
  on his phone and his laptop with the old trader-vps root removed (FN17 TLS; P17-06: on iOS
  installing the profile alone does not trust it for TLS), and his phone paired with the safe
  box ("اقتران هذا الجهاز", approval at the WinBox terminal, his anti-phishing phrase set there;
  si-design 4.8 Pairing). Every step whose act is on the safe-box page needs both first
  (SAFE_BOX_PAGE_STEPS): the exchange-key connect wizard (si-design Q2 as amended: keys are typed
  only on the page that shows his phrase) and the ceilings Save (AMENDMENT 3 FN4).
- Steps 4-6 test ChatGPT, Claude and Gemini independently (M§80). Each step is done when the
  provider is CONNECTED, or when he chose to go on without it after an honest tested outcome
  (M§4: report the outcome "and let the user configure another legitimate provider"). A
  provider DISABLED by a vendor's written no (RD-Q-22) reports UNAVAILABLE here, the M§80
  sentence. Skipping never turns the outcome into CONNECTED ("Never fake support").
- Step 7 refuses to finish with no AI at all: at least one provider CONNECTED or a local model
  CONFIGURED (M§4 lists a local model endpoint as a legitimate mechanism).
- Step 10 also needs the e-mail item (`trader-safebox mail set` plus the safe-box test mail,
  AMENDMENT 3 FN12) and RS8 (re-create the phone WireGuard peer) done or explicitly declined
  (P17 Q2; FN35 checklist). AMENDMENT 3 removed the old "trust the sbgk and bench keys" step:
  image code pins them.

Completion is a durable fact. Only advance() sets it, after every step is ready. Provider
tests, the health check, certificates and pairing are live states that can change after the
first run; missing_steps() reports such a regression and it never undoes or invalidates the
completion.
"""

from dataclasses import dataclass, replace
from enum import Enum, IntEnum, StrEnum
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
    """NOT_TESTED, then one of the five M§80 outcomes."""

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


class PeerRecreationState(StrEnum):
    """RS8, re-create the phone WireGuard peer (P17 Q2); DONE or DECLINED satisfies the wizard."""

    PENDING = "PENDING"
    DONE = "DONE"
    DECLINED = "DECLINED"


class WizardBlock(StrEnum):
    COMPLETE = "COMPLETE"
    STEP_INCOMPLETE = "STEP_INCOMPLETE"


class WizardError(ValueError):
    """A fixed refusal code; no user or credential text is copied into the error."""

    def __init__(self, code: WizardBlock) -> None:
        self.code = code
        super().__init__(code.value)


SAFE_BOX_PAGE_STEPS: Final = frozenset({WizardStep.EXCHANGE_KEY, WizardStep.RISK_LIMITS})
"""Steps whose act is on the paired safe-box page; both roots TRUSTED and the phone PAIRED first."""


@dataclass(frozen=True, slots=True)
class WizardState:
    step: WizardStep = WizardStep.VAULT_KEY
    trial_ai_logins_removed: bool = False
    vault_ready: bool = False
    exchange_ready: bool = False
    providers_ready: bool = False
    chatgpt: ProviderTestState = ProviderTestState.NOT_TESTED
    claude: ProviderTestState = ProviderTestState.NOT_TESTED
    gemini: ProviderTestState = ProviderTestState.NOT_TESTED
    chatgpt_skipped: bool = False
    claude_skipped: bool = False
    gemini_skipped: bool = False
    local_ai: LocalAIState = LocalAIState.NOT_CONFIGURED
    risk_ready: bool = False
    mode_ready: bool = False
    health_ready: bool = False
    email_ready: bool = False
    phone_peer_recreation: PeerRecreationState = PeerRecreationState.PENDING
    phone_root_certificate: RootCertificateState = RootCertificateState.NOT_INSTALLED
    laptop_root_certificate: RootCertificateState = RootCertificateState.NOT_INSTALLED
    phone_pairing: PhonePairingState = PhonePairingState.NOT_PAIRED
    completed: bool = False

    def __post_init__(self) -> None:
        for name, kind in _ENUM_FIELDS.items():
            if type(getattr(self, name)) is not kind:
                raise TypeError(f"{name} must be a {kind.__name__}")
        for name in _BOOL_FIELDS:
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be a native bool")
        if self.completed and self.step is not WizardStep.HEALTH_CHECK:
            raise ValueError("a completed wizard stays at the health-check step")

    @property
    def is_complete(self) -> bool:
        return self.completed

    def missing_steps(self) -> tuple[WizardStep, ...]:
        """Steps whose requirements are not met now, in order; also after completion."""
        return tuple(step for step in WizardStep if not _ready(self, step))

    def can_advance(self) -> bool:
        if self.completed:
            return False
        return all(_ready(self, step) for step in WizardStep if step <= self.step)

    def advance(self) -> "WizardState":
        """Return a new state after the current and all previous steps prove readiness."""
        if self.completed:
            raise WizardError(WizardBlock.COMPLETE)
        if not self.can_advance():
            raise WizardError(WizardBlock.STEP_INCOMPLETE)
        if self.step is WizardStep.HEALTH_CHECK:
            return replace(self, completed=True)
        return replace(self, step=WizardStep(self.step.value + 1))


_ENUM_FIELDS: Final[MappingProxyType[str, type[Enum]]] = MappingProxyType(
    {
        "step": WizardStep,
        "chatgpt": ProviderTestState,
        "claude": ProviderTestState,
        "gemini": ProviderTestState,
        "local_ai": LocalAIState,
        "phone_peer_recreation": PeerRecreationState,
        "phone_root_certificate": RootCertificateState,
        "laptop_root_certificate": RootCertificateState,
        "phone_pairing": PhonePairingState,
    }
)
_BOOL_FIELDS: Final = (
    "trial_ai_logins_removed",
    "vault_ready",
    "exchange_ready",
    "providers_ready",
    "chatgpt_skipped",
    "claude_skipped",
    "gemini_skipped",
    "risk_ready",
    "mode_ready",
    "health_ready",
    "email_ready",
    "completed",
)
_FLAG_FIELDS: Final = MappingProxyType(
    {
        WizardStep.VAULT_KEY: ("trial_ai_logins_removed", "vault_ready"),
        WizardStep.EXCHANGE_KEY: ("exchange_ready",),
        WizardStep.PROVIDERS: ("providers_ready",),
        WizardStep.RISK_LIMITS: ("risk_ready",),
        WizardStep.MODE: ("mode_ready",),
        WizardStep.HEALTH_CHECK: ("health_ready", "email_ready"),
    }
)
_PROVIDER_FIELDS: Final = MappingProxyType(
    {
        WizardStep.TEST_CHATGPT: ("chatgpt", "chatgpt_skipped"),
        WizardStep.TEST_CLAUDE: ("claude", "claude_skipped"),
        WizardStep.TEST_GEMINI: ("gemini", "gemini_skipped"),
    }
)


def _ready(state: WizardState, step: WizardStep) -> bool:
    """Whether ``step``'s own requirements are met now (order is can_advance's job)."""
    if step in SAFE_BOX_PAGE_STEPS and not _safe_box_ready(state):
        return False
    if not all(getattr(state, name) is True for name in _FLAG_FIELDS.get(step, ())):
        return False
    provider = _PROVIDER_FIELDS.get(step)
    if provider is not None:
        outcome, skipped = provider
        return _provider_ready(getattr(state, outcome), skipped=getattr(state, skipped) is True)
    if step is WizardStep.LOCAL_AI:
        return _local_ai_ready(state)
    if step is WizardStep.HEALTH_CHECK:
        return state.phone_peer_recreation is not PeerRecreationState.PENDING
    return step in _FLAG_FIELDS


def _provider_ready(outcome: ProviderTestState, *, skipped: bool) -> bool:
    """CONNECTED, or his choice to go on without it after a tested outcome (never untested)."""
    if outcome is ProviderTestState.CONNECTED:
        return True
    return skipped and outcome is not ProviderTestState.NOT_TESTED


def _local_ai_ready(state: WizardState) -> bool:
    """A local model CONFIGURED, or SKIPPED while at least one provider is CONNECTED."""
    if state.local_ai is LocalAIState.CONFIGURED:
        return True
    return state.local_ai is LocalAIState.SKIPPED and any(
        outcome is ProviderTestState.CONNECTED
        for outcome in (state.chatgpt, state.claude, state.gemini)
    )


def _safe_box_ready(state: WizardState) -> bool:
    """P17 AMENDMENT 3: both roots trusted with the old root gone, and the phone paired."""
    return (
        state.phone_root_certificate is RootCertificateState.TRUSTED
        and state.laptop_root_certificate is RootCertificateState.TRUSTED
        and state.phone_pairing is PhonePairingState.PAIRED
    )
