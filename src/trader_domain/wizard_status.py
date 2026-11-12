"""Pure, secret-free payload of the future ``wizard.status`` read verb (Phase 20 FN34).

P17 PLAN l.608 lists ``wizard.status`` as a read verb for peers 0 and 1002 with no arguments;
this module is only its typed view and its plain payload. The verb, its wiring and every API
file are outside this module. The view is built from an existing ``WizardState`` through its
public API only (``missing_steps()``, ``can_advance()``, its public fields); readiness is never
recomputed here.

Where his act happens (``ActSurface``), one value per step:

- ``SHELL``: step 1, the vault key (P17 PLAN l.1586: "vault key (shell; state only)").
- ``SAFE_BOX_PAGE``: exactly ``wizard_model.SAFE_BOX_PAGE_STEPS`` (wizard_model.py l.16-19 and
  l.112-113: the exchange-key connect wizard and the ceilings Save are on the paired safe-box
  page).
- ``PORTAL``: every other step. Step 10 is the portal health check; its e-mail item
  (``trader-safebox mail set``, wizard_model.py l.26-27) is done at the shell, but it is an item
  of step 10, not a step, so it has no row of its own here.

The payload holds no free text and no field that can carry a credential: every leaf is a native
bool, a native int (the version, or a ``WizardStep`` value) or the value of a closed enum.
``to_payload()`` writes the keys in one fixed order; ``from_payload()`` accepts any key order
(canonical JSON sorts keys) and refuses unknown or missing keys, wrong native types, unknown
enum values and every view that no ``WizardState`` can produce from the facts it carries.
``regressions`` are the steps missing after completion; completion itself is never undone
(wizard_model.py l.31-34).
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

from trader_domain.wizard_model import (
    SAFE_BOX_PAGE_STEPS,
    PhonePairingState,
    ProviderTestState,
    RootCertificateState,
    WizardState,
    WizardStep,
)

PAYLOAD_VERSION: Final = 1


class ActSurface(StrEnum):
    """Where his act for a step happens; the portal never takes a secret."""

    SHELL = "SHELL"
    SAFE_BOX_PAGE = "SAFE_BOX_PAGE"
    PORTAL = "PORTAL"


class WizardStatusBlock(StrEnum):
    NOT_A_STATE = "NOT_A_STATE"
    NOT_AN_OBJECT = "NOT_AN_OBJECT"
    KEYS = "KEYS"
    VERSION = "VERSION"
    NATIVE_TYPE = "NATIVE_TYPE"
    ENUM_VALUE = "ENUM_VALUE"
    FIELD_TYPE = "FIELD_TYPE"
    STEP_ROWS = "STEP_ROWS"
    SURFACE = "SURFACE"
    CURRENT = "CURRENT"
    MISSING = "MISSING"
    REGRESSIONS = "REGRESSIONS"
    COMPLETED_STEP = "COMPLETED_STEP"
    CAN_ADVANCE = "CAN_ADVANCE"
    SAFE_BOX = "SAFE_BOX"
    SAFE_BOX_READY = "SAFE_BOX_READY"
    PROVIDER = "PROVIDER"


class WizardStatusError(ValueError):
    """A fixed refusal code; no payload text is copied into the error."""

    def __init__(self, code: WizardStatusBlock) -> None:
        self.code = code
        super().__init__(code.value)


def _surface(step: WizardStep) -> ActSurface:
    if step is WizardStep.VAULT_KEY:
        return ActSurface.SHELL
    if step in SAFE_BOX_PAGE_STEPS:
        return ActSurface.SAFE_BOX_PAGE
    return ActSurface.PORTAL


STEP_SURFACES: Final = MappingProxyType({step: _surface(step) for step in WizardStep})

_PROVIDER_STEPS: Final = MappingProxyType(
    {
        WizardStep.TEST_CHATGPT: "chatgpt",
        WizardStep.TEST_CLAUDE: "claude",
        WizardStep.TEST_GEMINI: "gemini",
    }
)

_TOP_KEYS: Final = (
    "v",
    "current_step",
    "completed",
    "can_advance",
    "steps",
    "missing_steps",
    "regressions",
    "safe_box",
    "providers",
)
_ROW_KEYS: Final = ("step", "ready", "is_current", "surface")
_SAFE_BOX_KEYS: Final = (
    "phone_root_certificate",
    "laptop_root_certificate",
    "phone_pairing",
    "ready",
)
_PROVIDER_KEYS: Final = ("chatgpt", "claude", "gemini")


@dataclass(frozen=True, slots=True)
class WizardStepRow:
    step: WizardStep
    ready: bool
    is_current: bool
    surface: ActSurface

    def __post_init__(self) -> None:
        if not (
            _is(self.step, WizardStep)
            and _is(self.ready, bool)
            and _is(self.is_current, bool)
            and _is(self.surface, ActSurface)
        ):
            raise WizardStatusError(WizardStatusBlock.FIELD_TYPE)
        if self.surface is not STEP_SURFACES[self.step]:
            raise WizardStatusError(WizardStatusBlock.SURFACE)

    def to_payload(self) -> dict[str, object]:
        return {
            "step": self.step.value,
            "ready": self.ready,
            "is_current": self.is_current,
            "surface": self.surface.value,
        }


@dataclass(frozen=True, slots=True)
class SafeBoxPrerequisites:
    """Both root certificates and the pairing, as their owners report them."""

    phone_root_certificate: RootCertificateState
    laptop_root_certificate: RootCertificateState
    phone_pairing: PhonePairingState

    def __post_init__(self) -> None:
        if not (
            _is(self.phone_root_certificate, RootCertificateState)
            and _is(self.laptop_root_certificate, RootCertificateState)
            and _is(self.phone_pairing, PhonePairingState)
        ):
            raise WizardStatusError(WizardStatusBlock.FIELD_TYPE)

    @property
    def ready(self) -> bool:
        return (
            self.phone_root_certificate is RootCertificateState.TRUSTED
            and self.laptop_root_certificate is RootCertificateState.TRUSTED
            and self.phone_pairing is PhonePairingState.PAIRED
        )

    def to_payload(self) -> dict[str, object]:
        return {
            "phone_root_certificate": self.phone_root_certificate.value,
            "laptop_root_certificate": self.laptop_root_certificate.value,
            "phone_pairing": self.phone_pairing.value,
            "ready": self.ready,
        }


@dataclass(frozen=True, slots=True)
class ProviderOutcomes:
    chatgpt: ProviderTestState
    claude: ProviderTestState
    gemini: ProviderTestState

    def __post_init__(self) -> None:
        if not (
            _is(self.chatgpt, ProviderTestState)
            and _is(self.claude, ProviderTestState)
            and _is(self.gemini, ProviderTestState)
        ):
            raise WizardStatusError(WizardStatusBlock.FIELD_TYPE)

    def to_payload(self) -> dict[str, object]:
        return {
            "chatgpt": self.chatgpt.value,
            "claude": self.claude.value,
            "gemini": self.gemini.value,
        }


@dataclass(frozen=True, slots=True)
class WizardStatus:
    current_step: WizardStep
    completed: bool
    can_advance: bool
    steps: tuple[WizardStepRow, ...]
    missing_steps: tuple[WizardStep, ...]
    regressions: tuple[WizardStep, ...]
    safe_box: SafeBoxPrerequisites
    providers: ProviderOutcomes

    def __post_init__(self) -> None:
        self._check_types()
        if tuple(row.step for row in self.steps) != tuple(WizardStep):
            raise WizardStatusError(WizardStatusBlock.STEP_ROWS)
        if any(row.is_current is not (row.step is self.current_step) for row in self.steps):
            raise WizardStatusError(WizardStatusBlock.CURRENT)
        not_ready = tuple(row.step for row in self.steps if not row.ready)
        if self.missing_steps != not_ready:
            raise WizardStatusError(WizardStatusBlock.MISSING)
        if self.regressions != (not_ready if self.completed else ()):
            raise WizardStatusError(WizardStatusBlock.REGRESSIONS)
        if self.completed and self.current_step is not WizardStep.HEALTH_CHECK:
            raise WizardStatusError(WizardStatusBlock.COMPLETED_STEP)
        if self.can_advance is not self._derived_can_advance():
            raise WizardStatusError(WizardStatusBlock.CAN_ADVANCE)
        if not self.safe_box.ready and any(
            row.ready for row in self.steps if row.step in SAFE_BOX_PAGE_STEPS
        ):
            raise WizardStatusError(WizardStatusBlock.SAFE_BOX)
        if any(_provider_contradicts(row, self.providers) for row in self.steps):
            raise WizardStatusError(WizardStatusBlock.PROVIDER)

    def _check_types(self) -> None:
        if not (
            _is(self.current_step, WizardStep)
            and _is(self.completed, bool)
            and _is(self.can_advance, bool)
            and _is(self.safe_box, SafeBoxPrerequisites)
            and _is(self.providers, ProviderOutcomes)
            and _tuple_of(self.steps, WizardStepRow)
            and _tuple_of(self.missing_steps, WizardStep)
            and _tuple_of(self.regressions, WizardStep)
        ):
            raise WizardStatusError(WizardStatusBlock.FIELD_TYPE)

    def _derived_can_advance(self) -> bool:
        if self.completed:
            return False
        return all(row.ready for row in self.steps if row.step <= self.current_step)

    @classmethod
    def from_state(cls, state: WizardState) -> Self:
        """The view of ``state`` now; only its public API is read."""
        if type(state) is not WizardState:
            raise WizardStatusError(WizardStatusBlock.NOT_A_STATE)
        missing = state.missing_steps()
        return cls(
            current_step=state.step,
            completed=state.completed,
            can_advance=state.can_advance(),
            steps=tuple(
                WizardStepRow(
                    step=step,
                    ready=step not in missing,
                    is_current=step is state.step,
                    surface=STEP_SURFACES[step],
                )
                for step in WizardStep
            ),
            missing_steps=missing,
            regressions=missing if state.completed else (),
            safe_box=SafeBoxPrerequisites(
                phone_root_certificate=state.phone_root_certificate,
                laptop_root_certificate=state.laptop_root_certificate,
                phone_pairing=state.phone_pairing,
            ),
            providers=ProviderOutcomes(
                chatgpt=state.chatgpt, claude=state.claude, gemini=state.gemini
            ),
        )

    def to_payload(self) -> dict[str, object]:
        """A closed-key plain dict (bool, int, str, list, dict only) in one fixed key order."""
        return {
            "v": PAYLOAD_VERSION,
            "current_step": self.current_step.value,
            "completed": self.completed,
            "can_advance": self.can_advance,
            "steps": [row.to_payload() for row in self.steps],
            "missing_steps": [step.value for step in self.missing_steps],
            "regressions": [step.value for step in self.regressions],
            "safe_box": self.safe_box.to_payload(),
            "providers": self.providers.to_payload(),
        }

    @classmethod
    def from_payload(cls, payload: object) -> Self:
        """Strict reader of ``to_payload()``; every refusal is a fixed code."""
        top = _closed(payload, _TOP_KEYS)
        version = top["v"]
        if type(version) is not int:
            raise WizardStatusError(WizardStatusBlock.NATIVE_TYPE)
        if version != PAYLOAD_VERSION:
            raise WizardStatusError(WizardStatusBlock.VERSION)
        safe_box_raw = _closed(top["safe_box"], _SAFE_BOX_KEYS)
        safe_box = SafeBoxPrerequisites(
            phone_root_certificate=RootCertificateState(
                _member(RootCertificateState, safe_box_raw["phone_root_certificate"])
            ),
            laptop_root_certificate=RootCertificateState(
                _member(RootCertificateState, safe_box_raw["laptop_root_certificate"])
            ),
            phone_pairing=PhonePairingState(
                _member(PhonePairingState, safe_box_raw["phone_pairing"])
            ),
        )
        if _bool(safe_box_raw["ready"]) is not safe_box.ready:
            raise WizardStatusError(WizardStatusBlock.SAFE_BOX_READY)
        providers_raw = _closed(top["providers"], _PROVIDER_KEYS)
        return cls(
            current_step=_step(top["current_step"]),
            completed=_bool(top["completed"]),
            can_advance=_bool(top["can_advance"]),
            steps=tuple(_row(item) for item in _list(top["steps"])),
            missing_steps=tuple(_step(item) for item in _list(top["missing_steps"])),
            regressions=tuple(_step(item) for item in _list(top["regressions"])),
            safe_box=safe_box,
            providers=ProviderOutcomes(
                chatgpt=ProviderTestState(_member(ProviderTestState, providers_raw["chatgpt"])),
                claude=ProviderTestState(_member(ProviderTestState, providers_raw["claude"])),
                gemini=ProviderTestState(_member(ProviderTestState, providers_raw["gemini"])),
            ),
        )


def _provider_contradicts(row: WizardStepRow, providers: ProviderOutcomes) -> bool:
    """CONNECTED is always ready and NOT_TESTED never is (a skip needs a tested outcome)."""
    name = _PROVIDER_STEPS.get(row.step)
    if name is None:
        return False
    outcome = getattr(providers, name)
    if outcome is ProviderTestState.CONNECTED:
        return not row.ready
    return outcome is ProviderTestState.NOT_TESTED and row.ready


def _is(value: object, kind: type) -> bool:
    """Exact native type: a bool is not an int and a plain value is not its enum member."""
    return type(value) is kind


def _tuple_of(value: object, kind: type) -> bool:
    return type(value) is tuple and all(_is(item, kind) for item in value)


def _closed(value: object, keys: tuple[str, ...]) -> dict[str, object]:
    if type(value) is not dict:
        raise WizardStatusError(WizardStatusBlock.NOT_AN_OBJECT)
    if len(value) != len(keys) or any(key not in value for key in keys):
        raise WizardStatusError(WizardStatusBlock.KEYS)
    return {key: value[key] for key in keys}


def _bool(value: object) -> bool:
    if type(value) is not bool:
        raise WizardStatusError(WizardStatusBlock.NATIVE_TYPE)
    return value


def _list(value: object) -> list[object]:
    if type(value) is not list:
        raise WizardStatusError(WizardStatusBlock.NATIVE_TYPE)
    return list(value)


def _step(value: object) -> WizardStep:
    if type(value) is not int:
        raise WizardStatusError(WizardStatusBlock.NATIVE_TYPE)
    if value not in _STEP_VALUES:
        raise WizardStatusError(WizardStatusBlock.ENUM_VALUE)
    return WizardStep(value)


def _member(kind: type[StrEnum], value: object) -> str:
    if type(value) is not str:
        raise WizardStatusError(WizardStatusBlock.NATIVE_TYPE)
    if value not in {member.value for member in kind}:
        raise WizardStatusError(WizardStatusBlock.ENUM_VALUE)
    return value


def _row(value: object) -> WizardStepRow:
    raw = _closed(value, _ROW_KEYS)
    return WizardStepRow(
        step=_step(raw["step"]),
        ready=_bool(raw["ready"]),
        is_current=_bool(raw["is_current"]),
        surface=ActSurface(_member(ActSurface, raw["surface"])),
    )


_STEP_VALUES: Final = frozenset(step.value for step in WizardStep)
