"""Pure, secret-free payload of the future ``wizard.status`` read verb (Phase 20 FN34).

P17 PLAN l.608 lists ``wizard.status`` as a read verb for peers 0 and 1002 with no arguments;
this module is only its typed view and its plain payload. The verb, its wiring and every API
file are outside this module. The view is built from an existing ``WizardState`` through its
public API only (``missing_steps()``, ``can_advance()``, its public fields); readiness is never
recomputed here.

Where his act happens (``ActSurface``). Every step row carries the closed list of its items
(``WizardItem``), each with its own readiness and its own surface, so a row that is not ready
also says WHICH requirement is missing and WHERE he does it (FN34 slice: "SHELL for vault
key/e-mail items"). A step's own surface is where the step is shown; a consumer points him at
the surfaces of the step's items that are not ready:

- ``SHELL``: step 1 (P17 PLAN l.1586: "vault key (shell; state only)"), both of its items: the
  LA-4 removal of the trial AI CLIs and logins with its names-only scan (PLAN l.747,
  wizard_model.py l.9-11) and the vault key; and the e-mail item of step 10 (``trader-safebox
  mail set`` plus the safe-box test mail: PLAN l.1594 "the shell wrapper and a test message",
  AMENDMENT 3 FN12 l.1934, wizard_model.py l.26-27). The SMTP app password is typed only there.
- ``SAFE_BOX_PAGE``: exactly ``wizard_model.SAFE_BOX_PAGE_STEPS`` and their items
  (wizard_model.py l.16-19 and l.112-113: the exchange-key connect wizard and the ceilings Save
  are on the paired safe-box page); the both-roots-and-pairing prerequisite is the ``safe_box``
  block, not an item.
- ``ROUTEROS``: the RS8 item of step 10, re-creating the phone WireGuard peer with the
  hygiene.rsc block at the RouterOS terminal (PLAN l.1369, l.1594, l.1607, l.1764, l.1953;
  wizard_model.py l.26-28); DONE or DECLINED satisfies it, its state is ``phone_peer_recreation``.
- ``PORTAL``: every other step and item, among them the step-10 health check itself and the
  step-7 local AI, whose state is ``local_ai`` (SKIPPED needs a CONNECTED provider,
  wizard_model.py l.24-25). No item that takes a secret is a portal item (PLAN l.1596).

The payload holds no free text and no field that can carry a credential: every leaf is a native
bool, a native int (the version, or a ``WizardStep`` value) or the value of a closed enum.
``to_payload()`` writes the keys in one fixed order; ``from_payload()`` accepts any key order
(canonical JSON sorts keys) and refuses unknown or missing keys, wrong native types, unknown
enum values and every view that no ``WizardState`` can produce from the facts it carries.
Item readiness is read from the model's public fields (one bool field per flag item, the RS8
state for the peer item, ``missing_steps()`` for a step with one item); ``from_payload()`` only
checks that items, rows, ``local_ai`` and ``phone_peer_recreation`` agree.
``regressions`` are the steps missing after completion; completion itself is never undone
(wizard_model.py l.31-34).
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

from trader_domain.wizard_model import (
    SAFE_BOX_PAGE_STEPS,
    LocalAIState,
    PeerRecreationState,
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
    ROUTEROS = "ROUTEROS"
    PORTAL = "PORTAL"


class WizardItem(StrEnum):
    """One requirement of a step, as the model's public state fields carry it."""

    TRIAL_AI_LOGINS_REMOVED = "TRIAL_AI_LOGINS_REMOVED"
    VAULT_KEY = "VAULT_KEY"
    EXCHANGE_KEY = "EXCHANGE_KEY"
    PROVIDERS = "PROVIDERS"
    TEST_CHATGPT = "TEST_CHATGPT"
    TEST_CLAUDE = "TEST_CLAUDE"
    TEST_GEMINI = "TEST_GEMINI"
    LOCAL_AI = "LOCAL_AI"
    RISK_LIMITS = "RISK_LIMITS"
    MODE = "MODE"
    HEALTH_CHECK = "HEALTH_CHECK"
    EMAIL = "EMAIL"
    PHONE_PEER_RECREATION = "PHONE_PEER_RECREATION"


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
    ITEMS = "ITEMS"
    CURRENT = "CURRENT"
    MISSING = "MISSING"
    REGRESSIONS = "REGRESSIONS"
    COMPLETED_STEP = "COMPLETED_STEP"
    CAN_ADVANCE = "CAN_ADVANCE"
    SAFE_BOX = "SAFE_BOX"
    SAFE_BOX_READY = "SAFE_BOX_READY"
    PROVIDER = "PROVIDER"
    ITEM_READY = "ITEM_READY"
    LOCAL_AI = "LOCAL_AI"
    PEER = "PEER"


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

_I = WizardItem
STEP_ITEMS: Final = MappingProxyType(
    {
        WizardStep.VAULT_KEY: (_I.TRIAL_AI_LOGINS_REMOVED, _I.VAULT_KEY),
        WizardStep.EXCHANGE_KEY: (_I.EXCHANGE_KEY,),
        WizardStep.PROVIDERS: (_I.PROVIDERS,),
        WizardStep.TEST_CHATGPT: (_I.TEST_CHATGPT,),
        WizardStep.TEST_CLAUDE: (_I.TEST_CLAUDE,),
        WizardStep.TEST_GEMINI: (_I.TEST_GEMINI,),
        WizardStep.LOCAL_AI: (_I.LOCAL_AI,),
        WizardStep.RISK_LIMITS: (_I.RISK_LIMITS,),
        WizardStep.MODE: (_I.MODE,),
        WizardStep.HEALTH_CHECK: (_I.HEALTH_CHECK, _I.EMAIL, _I.PHONE_PEER_RECREATION),
    }
)
"""The items of each step in a fixed order; together they are every requirement of the step."""

ITEM_SURFACES: Final = MappingProxyType(
    {
        **{item: STEP_SURFACES[step] for step, items in STEP_ITEMS.items() for item in items},
        _I.EMAIL: ActSurface.SHELL,
        _I.PHONE_PEER_RECREATION: ActSurface.ROUTEROS,
    }
)

_FLAG_ITEMS: Final = MappingProxyType(
    {
        _I.TRIAL_AI_LOGINS_REMOVED: "trial_ai_logins_removed",
        _I.VAULT_KEY: "vault_ready",
        _I.EXCHANGE_KEY: "exchange_ready",
        _I.PROVIDERS: "providers_ready",
        _I.RISK_LIMITS: "risk_ready",
        _I.MODE: "mode_ready",
        _I.HEALTH_CHECK: "health_ready",
        _I.EMAIL: "email_ready",
    }
)
"""Items that are one public bool field of ``WizardState``."""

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
    "local_ai",
    "phone_peer_recreation",
)
_ROW_KEYS: Final = ("step", "ready", "is_current", "surface", "items")
_ITEM_KEYS: Final = ("item", "ready", "surface")
_SAFE_BOX_KEYS: Final = (
    "phone_root_certificate",
    "laptop_root_certificate",
    "phone_pairing",
    "ready",
)
_PROVIDER_KEYS: Final = ("chatgpt", "claude", "gemini")


@dataclass(frozen=True, slots=True)
class WizardItemRow:
    item: WizardItem
    ready: bool
    surface: ActSurface

    def __post_init__(self) -> None:
        if not (
            _is(self.item, WizardItem) and _is(self.ready, bool) and _is(self.surface, ActSurface)
        ):
            raise WizardStatusError(WizardStatusBlock.FIELD_TYPE)
        if self.surface is not ITEM_SURFACES[self.item]:
            raise WizardStatusError(WizardStatusBlock.SURFACE)

    def to_payload(self) -> dict[str, object]:
        return {"item": self.item.value, "ready": self.ready, "surface": self.surface.value}


@dataclass(frozen=True, slots=True)
class WizardStepRow:
    step: WizardStep
    ready: bool
    is_current: bool
    surface: ActSurface
    items: tuple[WizardItemRow, ...]

    def __post_init__(self) -> None:
        if not (
            _is(self.step, WizardStep)
            and _is(self.ready, bool)
            and _is(self.is_current, bool)
            and _is(self.surface, ActSurface)
            and _tuple_of(self.items, WizardItemRow)
        ):
            raise WizardStatusError(WizardStatusBlock.FIELD_TYPE)
        if self.surface is not STEP_SURFACES[self.step]:
            raise WizardStatusError(WizardStatusBlock.SURFACE)
        if tuple(row.item for row in self.items) != STEP_ITEMS[self.step]:
            raise WizardStatusError(WizardStatusBlock.ITEMS)

    def item(self, item: WizardItem) -> WizardItemRow:
        return next(row for row in self.items if row.item is item)

    def to_payload(self) -> dict[str, object]:
        return {
            "step": self.step.value,
            "ready": self.ready,
            "is_current": self.is_current,
            "surface": self.surface.value,
            "items": [row.to_payload() for row in self.items],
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
    local_ai: LocalAIState
    phone_peer_recreation: PeerRecreationState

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
        if any(row.ready is not self._items_ready(row) for row in self.steps):
            raise WizardStatusError(WizardStatusBlock.ITEM_READY)
        local = self.steps[WizardStep.LOCAL_AI.value - 1].item(WizardItem.LOCAL_AI)
        if local.ready is not _local_ai_ready(self.local_ai, self.providers):
            raise WizardStatusError(WizardStatusBlock.LOCAL_AI)
        peer = self.steps[-1].item(WizardItem.PHONE_PEER_RECREATION)
        if peer.ready is not (self.phone_peer_recreation is not PeerRecreationState.PENDING):
            raise WizardStatusError(WizardStatusBlock.PEER)

    def _items_ready(self, row: WizardStepRow) -> bool:
        """A step is ready exactly when all its items are, plus the safe box for its page steps."""
        if row.step in SAFE_BOX_PAGE_STEPS and not self.safe_box.ready:
            return False
        return all(item.ready for item in row.items)

    def _check_types(self) -> None:
        if not (
            _is(self.current_step, WizardStep)
            and _is(self.completed, bool)
            and _is(self.can_advance, bool)
            and _is(self.safe_box, SafeBoxPrerequisites)
            and _is(self.providers, ProviderOutcomes)
            and _is(self.local_ai, LocalAIState)
            and _is(self.phone_peer_recreation, PeerRecreationState)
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
                    items=tuple(
                        WizardItemRow(
                            item=item,
                            ready=_item_ready(state, item, step_ready=step not in missing),
                            surface=ITEM_SURFACES[item],
                        )
                        for item in STEP_ITEMS[step]
                    ),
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
            local_ai=state.local_ai,
            phone_peer_recreation=state.phone_peer_recreation,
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
            "local_ai": self.local_ai.value,
            "phone_peer_recreation": self.phone_peer_recreation.value,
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
            local_ai=LocalAIState(_member(LocalAIState, top["local_ai"])),
            phone_peer_recreation=PeerRecreationState(
                _member(PeerRecreationState, top["phone_peer_recreation"])
            ),
        )


def _item_ready(state: WizardState, item: WizardItem, *, step_ready: bool) -> bool:
    """An item's readiness from the model's public fields; a lone-item step is its step."""
    flag = _FLAG_ITEMS.get(item)
    if flag is not None:
        return getattr(state, flag) is True
    if item is WizardItem.PHONE_PEER_RECREATION:
        return state.phone_peer_recreation is not PeerRecreationState.PENDING
    return step_ready


def _local_ai_ready(local_ai: LocalAIState, providers: ProviderOutcomes) -> bool:
    """wizard_model.py l.24-25: CONFIGURED, or SKIPPED while a provider is CONNECTED."""
    if local_ai is LocalAIState.CONFIGURED:
        return True
    connected = ProviderTestState.CONNECTED
    return local_ai is LocalAIState.SKIPPED and connected in (
        providers.chatgpt,
        providers.claude,
        providers.gemini,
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
        items=tuple(_item(entry) for entry in _list(raw["items"])),
    )


def _item(value: object) -> WizardItemRow:
    raw = _closed(value, _ITEM_KEYS)
    return WizardItemRow(
        item=WizardItem(_member(WizardItem, raw["item"])),
        ready=_bool(raw["ready"]),
        surface=ActSurface(_member(ActSurface, raw["surface"])),
    )


_STEP_VALUES: Final = frozenset(step.value for step in WizardStep)
