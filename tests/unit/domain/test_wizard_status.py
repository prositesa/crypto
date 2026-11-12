"""FN34 wizard.status payload-model tests; states only, no credentials, no verb wiring."""

import ast
import copy
import dataclasses
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from types import ModuleType
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import wizard_status
from trader_domain.canonical_json import canonical_bytes, loads_strict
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
from trader_domain.wizard_status import (
    ITEM_SURFACES,
    PAYLOAD_VERSION,
    STEP_ITEMS,
    STEP_SURFACES,
    ActSurface,
    ProviderOutcomes,
    SafeBoxPrerequisites,
    WizardItem,
    WizardItemRow,
    WizardStatus,
    WizardStatusBlock,
    WizardStatusError,
    WizardStepRow,
)

_S = WizardStep
_P = ProviderTestState
_B = WizardStatusBlock
_SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "wizard_status.py"
_TOP_KEYS = [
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
]
# (item, surface) of every step, written out from the plan text (module docstring).
_ITEMS: dict[int, list[tuple[str, str]]] = {
    1: [("TRIAL_AI_LOGINS_REMOVED", "SHELL"), ("VAULT_KEY", "SHELL")],
    2: [("EXCHANGE_KEY", "SAFE_BOX_PAGE")],
    3: [("PROVIDERS", "PORTAL")],
    4: [("TEST_CHATGPT", "PORTAL")],
    5: [("TEST_CLAUDE", "PORTAL")],
    6: [("TEST_GEMINI", "PORTAL")],
    7: [("LOCAL_AI", "PORTAL")],
    8: [("RISK_LIMITS", "SAFE_BOX_PAGE")],
    9: [("MODE", "PORTAL")],
    10: [("HEALTH_CHECK", "PORTAL"), ("EMAIL", "SHELL"), ("PHONE_PEER_RECREATION", "ROUTEROS")],
}
_ALL_ITEMS = frozenset(name for items in _ITEMS.values() for name, _ in items)
_SURFACES = {
    1: "SHELL",
    2: "SAFE_BOX_PAGE",
    3: "PORTAL",
    4: "PORTAL",
    5: "PORTAL",
    6: "PORTAL",
    7: "PORTAL",
    8: "SAFE_BOX_PAGE",
    9: "PORTAL",
    10: "PORTAL",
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


def _mid() -> WizardState:
    """At step 5: steps 1-4 done, Claude tested RATE_LIMITED and not skipped."""
    return WizardState(
        step=_S.TEST_CLAUDE,
        trial_ai_logins_removed=True,
        vault_ready=True,
        exchange_ready=True,
        providers_ready=True,
        chatgpt=_P.CONNECTED,
        claude=_P.RATE_LIMITED,
        phone_root_certificate=RootCertificateState.TRUSTED,
        laptop_root_certificate=RootCertificateState.TRUSTED,
        phone_pairing=PhonePairingState.PAIRED,
    )


def _completed() -> WizardState:
    return _all_ready().advance()


def _regressed() -> WizardState:
    """Completed, then the phone lost its pairing and the Gemini test turned ERROR."""
    return replace(_completed(), phone_pairing=PhonePairingState.PENDING_APPROVAL, gemini=_P.ERROR)


def _health_email_missing() -> WizardState:
    """At step 10: health check passed, RS8 declined, the e-mail item (a shell act) not done."""
    return replace(
        _all_ready(),
        email_ready=False,
        phone_peer_recreation=PeerRecreationState.DECLINED,
    )


def _rows(ready: set[int], current: int, items_ready: frozenset[str]) -> list[dict[str, object]]:
    return [
        {
            "step": number,
            "ready": number in ready,
            "is_current": number == current,
            "surface": _SURFACES[number],
            "items": [
                {"item": name, "ready": name in items_ready, "surface": surface}
                for name, surface in _ITEMS[number]
            ],
        }
        for number in range(1, 11)
    ]


_SAFE_BOX_READY = {
    "phone_root_certificate": "TRUSTED",
    "laptop_root_certificate": "TRUSTED",
    "phone_pairing": "PAIRED",
    "ready": True,
}
_ALL_CONNECTED = {"chatgpt": "CONNECTED", "claude": "CONNECTED", "gemini": "CONNECTED"}


_GOLDENS: dict[str, tuple[Callable[[], WizardState], dict[str, object]]] = {
    "initial": (
        WizardState,
        {
            "v": 1,
            "current_step": 1,
            "completed": False,
            "can_advance": False,
            "steps": _rows(set(), 1, frozenset()),
            "missing_steps": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
            "regressions": [],
            "safe_box": {
                "phone_root_certificate": "NOT_INSTALLED",
                "laptop_root_certificate": "NOT_INSTALLED",
                "phone_pairing": "NOT_PAIRED",
                "ready": False,
            },
            "providers": {"chatgpt": "NOT_TESTED", "claude": "NOT_TESTED", "gemini": "NOT_TESTED"},
            "local_ai": "NOT_CONFIGURED",
            "phone_peer_recreation": "PENDING",
        },
    ),
    "mid": (
        _mid,
        {
            "v": 1,
            "current_step": 5,
            "completed": False,
            "can_advance": False,
            "steps": _rows(
                {1, 2, 3, 4},
                5,
                frozenset(
                    {
                        "TRIAL_AI_LOGINS_REMOVED",
                        "VAULT_KEY",
                        "EXCHANGE_KEY",
                        "PROVIDERS",
                        "TEST_CHATGPT",
                    }
                ),
            ),
            "missing_steps": [5, 6, 7, 8, 9, 10],
            "regressions": [],
            "safe_box": _SAFE_BOX_READY,
            "providers": {"chatgpt": "CONNECTED", "claude": "RATE_LIMITED", "gemini": "NOT_TESTED"},
            "local_ai": "NOT_CONFIGURED",
            "phone_peer_recreation": "PENDING",
        },
    ),
    "completed": (
        _completed,
        {
            "v": 1,
            "current_step": 10,
            "completed": True,
            "can_advance": False,
            "steps": _rows(set(range(1, 11)), 10, _ALL_ITEMS),
            "missing_steps": [],
            "regressions": [],
            "safe_box": _SAFE_BOX_READY,
            "providers": _ALL_CONNECTED,
            "local_ai": "CONFIGURED",
            "phone_peer_recreation": "DONE",
        },
    ),
    "completed_then_regressed": (
        _regressed,
        {
            "v": 1,
            "current_step": 10,
            "completed": True,
            "can_advance": False,
            # steps 2 and 8 are missing for the safe box, not for their own items.
            "steps": _rows({1, 3, 4, 5, 7, 9, 10}, 10, _ALL_ITEMS - {"TEST_GEMINI"}),
            "missing_steps": [2, 6, 8],
            "regressions": [2, 6, 8],
            "safe_box": {
                "phone_root_certificate": "TRUSTED",
                "laptop_root_certificate": "TRUSTED",
                "phone_pairing": "PENDING_APPROVAL",
                "ready": False,
            },
            "providers": {"chatgpt": "CONNECTED", "claude": "CONNECTED", "gemini": "ERROR"},
            "local_ai": "CONFIGURED",
            "phone_peer_recreation": "DONE",
        },
    ),
    "health_check_email_missing": (
        _health_email_missing,
        {
            "v": 1,
            "current_step": 10,
            "completed": False,
            "can_advance": False,
            "steps": _rows(set(range(1, 10)), 10, _ALL_ITEMS - {"EMAIL"}),
            "missing_steps": [10],
            "regressions": [],
            "safe_box": _SAFE_BOX_READY,
            "providers": _ALL_CONNECTED,
            "local_ai": "CONFIGURED",
            "phone_peer_recreation": "DECLINED",
        },
    ),
}


@pytest.mark.parametrize("name", list(_GOLDENS))
def test_golden_payloads(name: str) -> None:
    build, expected = _GOLDENS[name]
    payload = WizardStatus.from_state(build()).to_payload()
    assert payload == expected
    assert list(payload) == _TOP_KEYS
    assert canonical_bytes(payload) == canonical_bytes(expected)


def test_regression_never_undoes_completion() -> None:
    state = _regressed()
    status = WizardStatus.from_state(state)
    assert status.completed is True
    assert status.can_advance is False
    assert status.regressions == (_S.EXCHANGE_KEY, _S.TEST_GEMINI, _S.RISK_LIMITS)
    assert status.regressions == state.missing_steps()
    before = WizardStatus.from_state(replace(_all_ready(), gemini=_P.ERROR))
    assert before.completed is False
    assert before.missing_steps == (_S.TEST_GEMINI,)
    assert before.regressions == ()


def test_a_ready_state_can_advance_at_every_step() -> None:
    state = _all_ready(_S.VAULT_KEY)
    for step in WizardStep:
        status = WizardStatus.from_state(state)
        assert status.current_step is step
        assert status.can_advance is True
        assert [row.step for row in status.steps if row.is_current] == [step]
        state = state.advance()
    assert WizardStatus.from_state(state).completed is True


def test_view_matches_the_model_public_api() -> None:
    for state in _states():
        status = WizardStatus.from_state(state)
        assert status.current_step is state.step
        assert status.completed is state.is_complete
        assert status.can_advance is state.can_advance()
        assert status.missing_steps == state.missing_steps()
        assert [row.step for row in status.steps] == list(WizardStep)
        assert [row.step for row in status.steps if not row.ready] == list(state.missing_steps())


def test_surfaces_are_one_shell_step_the_safe_box_page_steps_and_the_portal() -> None:
    assert {step.value: surface.value for step, surface in STEP_SURFACES.items()} == _SURFACES
    assert {
        step for step, surface in STEP_SURFACES.items() if surface is ActSurface.SAFE_BOX_PAGE
    } == set(SAFE_BOX_PAGE_STEPS)
    assert [member.value for member in ActSurface] == [
        "SHELL",
        "SAFE_BOX_PAGE",
        "ROUTEROS",
        "PORTAL",
    ]


def test_items_and_their_surfaces_follow_the_plan_text() -> None:
    assert {
        step.value: [(item.value, ITEM_SURFACES[item].value) for item in items]
        for step, items in STEP_ITEMS.items()
    } == _ITEMS
    assert set(ITEM_SURFACES) == set(WizardItem) == {WizardItem(name) for name in _ALL_ITEMS}
    shell = {item for item, surface in ITEM_SURFACES.items() if surface is ActSurface.SHELL}
    assert shell == {WizardItem.TRIAL_AI_LOGINS_REMOVED, WizardItem.VAULT_KEY, WizardItem.EMAIL}
    # no item where a secret is typed is a portal item (PLAN l.1596).
    secret_acts = {WizardItem.VAULT_KEY, WizardItem.EXCHANGE_KEY, WizardItem.EMAIL}
    assert not any(ITEM_SURFACES[item] is ActSurface.PORTAL for item in secret_acts)


_ITEM_FLAGS: dict[str, tuple[str, int]] = {
    "trial_ai_logins_removed": ("TRIAL_AI_LOGINS_REMOVED", 1),
    "vault_ready": ("VAULT_KEY", 1),
    "exchange_ready": ("EXCHANGE_KEY", 2),
    "providers_ready": ("PROVIDERS", 3),
    "risk_ready": ("RISK_LIMITS", 8),
    "mode_ready": ("MODE", 9),
    "health_ready": ("HEALTH_CHECK", 10),
    "email_ready": ("EMAIL", 10),
}


def _off(flag: str) -> dict[str, Any]:
    """``replace()`` keyword arguments that turn one bool requirement off."""
    return {flag: False}


def _not_ready_items(status: WizardStatus) -> list[tuple[int, str, str]]:
    return [
        (row.step.value, item.item.value, item.surface.value)
        for row in status.steps
        for item in row.items
        if not item.ready
    ]


@pytest.mark.parametrize("flag", list(_ITEM_FLAGS))
def test_a_missing_item_names_itself_and_where_his_act_is(flag: str) -> None:
    name, step = _ITEM_FLAGS[flag]
    status = WizardStatus.from_state(replace(_all_ready(), **_off(flag)))
    assert status.missing_steps == (WizardStep(step),)
    assert _not_ready_items(status) == [(step, name, ITEM_SURFACES[WizardItem(name)].value)]


def test_step_ten_points_to_the_shell_for_the_email_and_routeros_for_rs8() -> None:
    email = WizardStatus.from_state(_health_email_missing())
    assert email.steps[-1].surface is ActSurface.PORTAL
    assert _not_ready_items(email) == [(10, "EMAIL", "SHELL")]
    for peer, ready in (
        (PeerRecreationState.PENDING, False),
        (PeerRecreationState.DONE, True),
        (PeerRecreationState.DECLINED, True),
    ):
        status = WizardStatus.from_state(replace(_all_ready(), phone_peer_recreation=peer))
        assert status.phone_peer_recreation is peer
        assert status.to_payload()["phone_peer_recreation"] == peer.value
        assert status.steps[-1].item(WizardItem.PHONE_PEER_RECREATION).ready is ready
        assert _not_ready_items(status) == (
            [] if ready else [(10, "PHONE_PEER_RECREATION", "ROUTEROS")]
        )


def test_step_one_tells_la4_from_the_vault_key() -> None:
    la4 = WizardStatus.from_state(replace(_all_ready(), trial_ai_logins_removed=False))
    vault = WizardStatus.from_state(replace(_all_ready(), vault_ready=False))
    assert _not_ready_items(la4) == [(1, "TRIAL_AI_LOGINS_REMOVED", "SHELL")]
    assert _not_ready_items(vault) == [(1, "VAULT_KEY", "SHELL")]


def test_local_ai_state_tells_not_configured_from_skipped_without_a_provider() -> None:
    none_connected = {"chatgpt": _P.ERROR, "claude": _P.ERROR, "gemini": _P.ERROR}
    skips = {"chatgpt_skipped": True, "claude_skipped": True, "gemini_skipped": True}
    cases: list[tuple[LocalAIState, dict[str, Any], bool]] = [
        (LocalAIState.NOT_CONFIGURED, {}, False),
        (LocalAIState.SKIPPED, {}, True),
        (LocalAIState.SKIPPED, {**none_connected, **skips}, False),
        (LocalAIState.CONFIGURED, {**none_connected, **skips}, True),
    ]
    for local, changes, ready in cases:
        status = WizardStatus.from_state(replace(_all_ready(), local_ai=local, **changes))
        assert status.local_ai is local
        assert status.to_payload()["local_ai"] == local.value
        assert status.steps[6].item(WizardItem.LOCAL_AI).ready is ready
        assert (_S.LOCAL_AI in status.missing_steps) is not ready


def test_item_readiness_agrees_with_row_readiness() -> None:
    for state in _states():
        status = WizardStatus.from_state(state)
        for row in status.steps:
            items_ready = all(item.ready for item in row.items)
            if row.step in SAFE_BOX_PAGE_STEPS:
                items_ready = items_ready and status.safe_box.ready
            assert row.ready is items_ready


_NOT_SAFE: dict[str, dict[str, Any]] = {
    **{
        f"phone_root_{value.name}": {"phone_root_certificate": value}
        for value in RootCertificateState
        if value is not RootCertificateState.TRUSTED
    },
    **{
        f"laptop_root_{value.name}": {"laptop_root_certificate": value}
        for value in RootCertificateState
        if value is not RootCertificateState.TRUSTED
    },
    **{
        f"pairing_{value.name}": {"phone_pairing": value}
        for value in PhonePairingState
        if value is not PhonePairingState.PAIRED
    },
}


@pytest.mark.parametrize("name", list(_NOT_SAFE))
def test_safe_box_page_steps_not_ready_until_both_roots_trusted_and_phone_paired(
    name: str,
) -> None:
    assert len(_NOT_SAFE) == 9
    status = WizardStatus.from_state(replace(_all_ready(), **_NOT_SAFE[name]))
    assert status.safe_box.ready is False
    assert status.to_payload()["safe_box"] == {
        "phone_root_certificate": status.safe_box.phone_root_certificate.value,
        "laptop_root_certificate": status.safe_box.laptop_root_certificate.value,
        "phone_pairing": status.safe_box.phone_pairing.value,
        "ready": False,
    }
    assert {row.step for row in status.steps if not row.ready} == set(SAFE_BOX_PAGE_STEPS)
    assert status.missing_steps == (_S.EXCHANGE_KEY, _S.RISK_LIMITS)
    good = WizardStatus.from_state(_all_ready())
    assert good.safe_box.ready is True
    assert good.missing_steps == ()


def _states() -> Iterator[WizardState]:
    for build, _ in _GOLDENS.values():
        yield build()
    state = _all_ready(_S.VAULT_KEY)
    for _ in WizardStep:
        yield state
        state = state.advance()
    for changes in _NOT_SAFE.values():
        yield replace(_all_ready(), **changes)
    for outcome in ProviderTestState:
        for skipped in (False, True):
            yield replace(_all_ready(_S.TEST_GEMINI), gemini=outcome, gemini_skipped=skipped)
    for flag in _ITEM_FLAGS:
        yield replace(_all_ready(), **_off(flag))
    for peer in PeerRecreationState:
        yield replace(_all_ready(), phone_peer_recreation=peer)
    for local in LocalAIState:
        yield replace(_all_ready(_S.LOCAL_AI), local_ai=local)
        yield replace(
            _all_ready(_S.LOCAL_AI),
            local_ai=local,
            chatgpt=_P.ERROR,
            claude=_P.UNAVAILABLE,
            gemini=_P.RATE_LIMITED,
            chatgpt_skipped=True,
            claude_skipped=True,
            gemini_skipped=True,
        )


def test_round_trip_equality() -> None:
    count = 0
    for state in _states():
        status = WizardStatus.from_state(state)
        payload = status.to_payload()
        assert WizardStatus.from_payload(payload) == status
        assert WizardStatus.from_payload(payload).to_payload() == payload
        # canonical JSON sorts the keys: the reader accepts another key order.
        decoded = loads_strict(canonical_bytes(payload))
        assert type(decoded) is dict
        assert list(decoded) == sorted(_TOP_KEYS) != _TOP_KEYS
        assert WizardStatus.from_payload(decoded) == status
        count += 1
    assert count == 53


_ENUM_VALUES = frozenset(
    member.value
    for kind in (
        ActSurface,
        WizardItem,
        ProviderTestState,
        RootCertificateState,
        PhonePairingState,
        LocalAIState,
        PeerRecreationState,
    )
    for member in kind
)
_INT_VALUES = frozenset({PAYLOAD_VERSION} | {step.value for step in WizardStep})


def _leaves(value: object) -> Iterator[object]:
    if type(value) is dict:
        for key, item in value.items():
            assert type(key) is str
            yield from _leaves(item)
    elif type(value) is list:
        for item in value:
            yield from _leaves(item)
    else:
        yield value


def _leaf_is_closed(leaf: object) -> bool:
    if type(leaf) is bool:
        return True
    if type(leaf) is int:
        return leaf in _INT_VALUES
    return type(leaf) is str and leaf in _ENUM_VALUES


def test_every_leaf_is_a_bool_an_int_or_a_closed_enum_value() -> None:
    seen = 0
    for state in _states():
        for leaf in _leaves(WizardStatus.from_state(state).to_payload()):
            assert _leaf_is_closed(leaf), leaf
            seen += 1
    assert seen > 53 * 90
    # the control bites: free text, a float, None and an open int are not closed leaves.
    assert not any(_leaf_is_closed(bad) for bad in ("sk-live-text", 1.0, None, 11, ""))


def test_payload_has_no_secret_or_free_text_field() -> None:
    payload = WizardStatus.from_state(_mid()).to_payload()
    names: set[str] = set(payload)
    for key in ("safe_box", "providers"):
        inner = payload[key]
        assert type(inner) is dict
        names |= set(inner)
    steps = payload["steps"]
    assert type(steps) is list
    for row in steps:
        names |= set(row)
        for item in row["items"]:
            names |= set(item)
    assert names == {
        *_TOP_KEYS,
        "step",
        "ready",
        "is_current",
        "surface",
        "items",
        "item",
        "phone_root_certificate",
        "laptop_root_certificate",
        "phone_pairing",
        "chatgpt",
        "claude",
        "gemini",
    }
    banned = ("secret", "password", "token", "credential", "private", "paper", "phrase", "text")
    fields = {
        field.name
        for kind in (
            WizardStatus,
            WizardStepRow,
            WizardItemRow,
            SafeBoxPrerequisites,
            ProviderOutcomes,
        )
        for field in dataclasses.fields(kind)
    }
    assert not any(part in name.lower() for name in names | fields for part in banned)


def test_view_is_immutable() -> None:
    status = WizardStatus.from_state(_mid())
    with pytest.raises(dataclasses.FrozenInstanceError):
        status.completed = True  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        status.steps[0].ready = False  # type: ignore[misc]
    assert status == WizardStatus.from_state(_mid())


def test_error_carries_only_its_fixed_code() -> None:
    with pytest.raises(WizardStatusError) as caught:
        WizardStatus.from_payload({"sk-live-canary": "sk-live-canary"})
    assert caught.value.code is _B.KEYS
    assert caught.value.args == ("KEYS",)
    assert "canary" not in repr(caught.value)


# ---- refusal table: each case runs the subject (module ``m``) on one concrete input. ----

_Case = Callable[[ModuleType], object]


def _payload(build: Callable[[], WizardState]) -> dict[str, Any]:
    return copy.deepcopy(WizardStatus.from_state(build()).to_payload())


def _edited(build: Callable[[], WizardState], edit: Callable[[dict[str, Any]], None]) -> _Case:
    payload = _payload(build)
    edit(payload)

    def run(m: ModuleType) -> object:
        return m.WizardStatus.from_payload(copy.deepcopy(payload))

    return run


def _set(*path: Any, to: Any) -> Callable[[dict[str, Any]], None]:
    *parents, last = path

    def edit(payload: dict[str, Any]) -> None:
        target: Any = payload
        for part in parents:
            target = target[part]
        target[last] = to

    return edit


def _drop(*path: Any) -> Callable[[dict[str, Any]], None]:
    *parents, last = path

    def edit(payload: dict[str, Any]) -> None:
        target: Any = payload
        for part in parents:
            target = target[part]
        del target[last]

    return edit


def _many(*edits: Callable[[dict[str, Any]], None]) -> Callable[[dict[str, Any]], None]:
    def edit(payload: dict[str, Any]) -> None:
        for one in edits:
            one(payload)

    return edit


def _swap_rows(payload: dict[str, Any]) -> None:
    payload["steps"][2], payload["steps"][3] = payload["steps"][3], payload["steps"][2]


def _status_kwargs(m: ModuleType, **changes: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "current_step": _S.VAULT_KEY,
        "completed": False,
        "can_advance": False,
        "steps": tuple(
            m.WizardStepRow(
                step=step,
                ready=False,
                is_current=step is _S.VAULT_KEY,
                surface=m.STEP_SURFACES[step],
                items=_item_rows(m, step),
            )
            for step in WizardStep
        ),
        "missing_steps": tuple(WizardStep),
        "regressions": (),
        "safe_box": m.SafeBoxPrerequisites(
            phone_root_certificate=RootCertificateState.NOT_INSTALLED,
            laptop_root_certificate=RootCertificateState.NOT_INSTALLED,
            phone_pairing=PhonePairingState.NOT_PAIRED,
        ),
        "providers": m.ProviderOutcomes(
            chatgpt=_P.NOT_TESTED, claude=_P.NOT_TESTED, gemini=_P.NOT_TESTED
        ),
        "local_ai": LocalAIState.NOT_CONFIGURED,
        "phone_peer_recreation": PeerRecreationState.PENDING,
    }
    kwargs.update(changes)
    return kwargs


def _item_rows(m: ModuleType, step: WizardStep) -> tuple[object, ...]:
    """The not-ready item rows of ``step``, built from the subject's own classes."""
    return tuple(
        m.WizardItemRow(item=item, ready=False, surface=m.ITEM_SURFACES[item])
        for item in m.STEP_ITEMS[step]
    )


def _direct(**changes: Any) -> _Case:
    return lambda m: m.WizardStatus(**_status_kwargs(m, **changes))


def _plain_row(m: ModuleType) -> object:
    return m.WizardStepRow(
        step=1, ready=False, is_current=True, surface=m.ActSurface.SHELL, items=()
    )


def _skipped_local_ai() -> WizardState:
    """Local AI SKIPPED; ChatGPT is the one CONNECTED provider, the others tested and skipped."""
    return replace(
        _all_ready(_S.LOCAL_AI),
        local_ai=LocalAIState.SKIPPED,
        claude=_P.ERROR,
        gemini=_P.ERROR,
        claude_skipped=True,
        gemini_skipped=True,
    )


def _move_item(payload: dict[str, Any]) -> None:
    payload["steps"][2]["items"] = copy.deepcopy(payload["steps"][3]["items"])


def _swap_items(payload: dict[str, Any]) -> None:
    items = payload["steps"][9]["items"]
    items[0], items[1] = items[1], items[0]


_REFUSALS: dict[str, tuple[WizardStatusBlock, _Case]] = {
    # from_state
    "state_none": (_B.NOT_A_STATE, lambda m: m.WizardStatus.from_state(None)),
    "state_payload_dict": (
        _B.NOT_A_STATE,
        lambda m: m.WizardStatus.from_state(_payload(_mid)),
    ),
    # objects and keys
    "payload_none": (_B.NOT_AN_OBJECT, lambda m: m.WizardStatus.from_payload(None)),
    "payload_list": (_B.NOT_AN_OBJECT, lambda m: m.WizardStatus.from_payload([])),
    "payload_is_the_view": (
        _B.NOT_AN_OBJECT,
        lambda m: m.WizardStatus.from_payload(WizardStatus.from_state(_mid())),
    ),
    "row_is_a_list": (_B.NOT_AN_OBJECT, _edited(_mid, _set("steps", 0, to=[1, False, False]))),
    "safe_box_is_text": (_B.NOT_AN_OBJECT, _edited(_mid, _set("safe_box", to="TRUSTED"))),
    "providers_is_none": (_B.NOT_AN_OBJECT, _edited(_mid, _set("providers", to=None))),
    "top_key_missing": (_B.KEYS, _edited(_mid, _drop("regressions"))),
    "top_key_unknown": (_B.KEYS, _edited(_mid, _set("note", to=True))),
    "top_key_renamed": (_B.KEYS, _edited(_mid, _many(_drop("v"), _set("version", to=1)))),
    "row_key_missing": (_B.KEYS, _edited(_mid, _drop("steps", 4, "surface"))),
    "row_key_unknown": (_B.KEYS, _edited(_mid, _set("steps", 4, "label", to="PORTAL"))),
    "safe_box_key_unknown": (_B.KEYS, _edited(_mid, _set("safe_box", "phrase", to="PAIRED"))),
    "safe_box_key_missing": (_B.KEYS, _edited(_mid, _drop("safe_box", "ready"))),
    "providers_key_missing": (_B.KEYS, _edited(_mid, _drop("providers", "gemini"))),
    "providers_key_unknown": (_B.KEYS, _edited(_mid, _set("providers", "grok", to="CONNECTED"))),
    # version
    "version_two": (_B.VERSION, _edited(_mid, _set("v", to=2))),
    "version_zero": (_B.VERSION, _edited(_mid, _set("v", to=0))),
    "version_bool": (_B.NATIVE_TYPE, _edited(_mid, _set("v", to=True))),
    "version_text": (_B.NATIVE_TYPE, _edited(_mid, _set("v", to="1"))),
    # native types
    "completed_int": (_B.NATIVE_TYPE, _edited(_mid, _set("completed", to=0))),
    "can_advance_text": (_B.NATIVE_TYPE, _edited(_mid, _set("can_advance", to="false"))),
    "row_ready_int": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 0, "ready", to=1))),
    "row_is_current_none": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 0, "is_current", to=None))),
    "safe_box_ready_int": (_B.NATIVE_TYPE, _edited(_mid, _set("safe_box", "ready", to=1))),
    "steps_is_an_object": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", to={}))),
    "missing_steps_is_text": (_B.NATIVE_TYPE, _edited(_mid, _set("missing_steps", to="5"))),
    "regressions_is_a_tuple": (_B.NATIVE_TYPE, _edited(_mid, _set("regressions", to=()))),
    "current_step_bool": (_B.NATIVE_TYPE, _edited(WizardState, _set("current_step", to=True))),
    "current_step_text": (_B.NATIVE_TYPE, _edited(_mid, _set("current_step", to="5"))),
    "row_step_bool": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 0, "step", to=True))),
    "missing_step_text": (_B.NATIVE_TYPE, _edited(_mid, _set("missing_steps", 0, to="5"))),
    "surface_int": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 0, "surface", to=1))),
    "provider_none": (_B.NATIVE_TYPE, _edited(_mid, _set("providers", "chatgpt", to=None))),
    "pairing_bool": (_B.NATIVE_TYPE, _edited(_mid, _set("safe_box", "phone_pairing", to=True))),
    # closed enums
    "current_step_zero": (_B.ENUM_VALUE, _edited(_mid, _set("current_step", to=0))),
    "current_step_eleven": (_B.ENUM_VALUE, _edited(_mid, _set("current_step", to=11))),
    "missing_step_twelve": (_B.ENUM_VALUE, _edited(_mid, _set("missing_steps", 0, to=12))),
    "surface_unknown": (_B.ENUM_VALUE, _edited(_mid, _set("steps", 0, "surface", to="WEB"))),
    "provider_free_text": (
        _B.ENUM_VALUE,
        _edited(_mid, _set("providers", "claude", to="sk-live-canary")),
    ),
    "root_lower_case": (
        _B.ENUM_VALUE,
        _edited(_mid, _set("safe_box", "laptop_root_certificate", to="trusted")),
    ),
    # direct construction with plain values
    "row_plain_step": (_B.FIELD_TYPE, _plain_row),
    "row_plain_surface": (
        _B.FIELD_TYPE,
        lambda m: m.WizardStepRow(
            step=_S.VAULT_KEY, ready=False, is_current=True, surface="SHELL", items=()
        ),
    ),
    "safe_box_plain_text": (
        _B.FIELD_TYPE,
        lambda m: m.SafeBoxPrerequisites(
            phone_root_certificate="TRUSTED",
            laptop_root_certificate=RootCertificateState.TRUSTED,
            phone_pairing=PhonePairingState.PAIRED,
        ),
    ),
    "providers_plain_text": (
        _B.FIELD_TYPE,
        lambda m: m.ProviderOutcomes(chatgpt="CONNECTED", claude=_P.ERROR, gemini=_P.ERROR),
    ),
    "status_plain_step": (_B.FIELD_TYPE, _direct(current_step=1)),
    "status_missing_is_a_list": (_B.FIELD_TYPE, _direct(missing_steps=list(WizardStep))),
    "status_regressions_plain_ints": (_B.FIELD_TYPE, _direct(regressions=(2,))),
    # consistency: only views a WizardState can produce
    "rows_last_dropped": (_B.STEP_ROWS, _edited(_completed, _drop("steps", 9))),
    "rows_swapped": (_B.STEP_ROWS, _edited(_mid, _swap_rows)),
    "rows_empty": (_B.STEP_ROWS, _edited(_mid, _set("steps", to=[]))),
    "surface_vault_on_portal": (
        _B.SURFACE,
        _edited(_mid, _set("steps", 0, "surface", to="PORTAL")),
    ),
    "surface_exchange_on_portal": (
        _B.SURFACE,
        _edited(_mid, _set("steps", 1, "surface", to="PORTAL")),
    ),
    "surface_providers_at_shell": (
        _B.SURFACE,
        _edited(_mid, _set("steps", 2, "surface", to="SHELL")),
    ),
    "two_current_rows": (_B.CURRENT, _edited(_mid, _set("steps", 0, "is_current", to=True))),
    "no_current_row": (_B.CURRENT, _edited(_mid, _set("steps", 4, "is_current", to=False))),
    "missing_omits_a_step": (_B.MISSING, _edited(_mid, _set("missing_steps", to=[6, 7, 8, 9, 10]))),
    "missing_names_a_ready_step": (
        _B.MISSING,
        _edited(_mid, _set("missing_steps", to=[1, 5, 6, 7, 8, 9, 10])),
    ),
    "missing_out_of_order": (
        _B.MISSING,
        _edited(_mid, _set("missing_steps", to=[6, 5, 7, 8, 9, 10])),
    ),
    "regressions_hidden": (_B.REGRESSIONS, _edited(_regressed, _set("regressions", to=[]))),
    "regressions_before_completion": (
        _B.REGRESSIONS,
        _edited(_mid, _set("regressions", to=[5, 6, 7, 8, 9, 10])),
    ),
    "completed_before_the_last_step": (
        _B.COMPLETED_STEP,
        _edited(
            _mid,
            _many(_set("completed", to=True), _set("regressions", to=[5, 6, 7, 8, 9, 10])),
        ),
    ),
    "can_advance_claimed": (_B.CAN_ADVANCE, _edited(WizardState, _set("can_advance", to=True))),
    "can_advance_denied": (_B.CAN_ADVANCE, _edited(_all_ready, _set("can_advance", to=False))),
    "can_advance_after_completion": (
        _B.CAN_ADVANCE,
        _edited(_completed, _set("can_advance", to=True)),
    ),
    "safe_box_step_ready_while_unpaired": (
        _B.SAFE_BOX,
        _edited(
            _all_ready,
            _many(
                _set("safe_box", "phone_pairing", to="NOT_PAIRED"),
                _set("safe_box", "ready", to=False),
            ),
        ),
    ),
    "safe_box_step_ready_with_old_root": (
        _B.SAFE_BOX,
        _edited(
            _all_ready,
            _many(
                _set("safe_box", "laptop_root_certificate", to="OLD_ROOT_PRESENT"),
                _set("safe_box", "ready", to=False),
            ),
        ),
    ),
    "safe_box_ready_claimed": (
        _B.SAFE_BOX_READY,
        _edited(WizardState, _set("safe_box", "ready", to=True)),
    ),
    "safe_box_ready_denied": (
        _B.SAFE_BOX_READY,
        _edited(_mid, _set("safe_box", "ready", to=False)),
    ),
    "connected_provider_not_ready": (
        _B.PROVIDER,
        _edited(
            _all_ready,
            _many(
                _set("steps", 3, "ready", to=False),
                _set("missing_steps", to=[4]),
                _set("can_advance", to=False),
            ),
        ),
    ),
    "untested_provider_ready": (
        _B.PROVIDER,
        _edited(
            WizardState,
            _many(
                _set("steps", 5, "ready", to=True),
                _set("missing_steps", to=[1, 2, 3, 4, 5, 7, 8, 9, 10]),
            ),
        ),
    ),
    # items, local AI and RS8
    "item_is_text": (_B.NOT_AN_OBJECT, _edited(_mid, _set("steps", 9, "items", 1, to="EMAIL"))),
    "item_key_missing": (_B.KEYS, _edited(_mid, _drop("steps", 9, "items", 1, "surface"))),
    "item_key_unknown": (_B.KEYS, _edited(_mid, _set("steps", 0, "items", 0, "label", to="X"))),
    "row_items_key_missing": (_B.KEYS, _edited(_mid, _drop("steps", 9, "items"))),
    "local_ai_key_missing": (_B.KEYS, _edited(_mid, _drop("local_ai"))),
    "peer_key_missing": (_B.KEYS, _edited(_mid, _drop("phone_peer_recreation"))),
    "items_is_an_object": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 0, "items", to={}))),
    "item_ready_int": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 9, "items", 1, "ready", to=0))),
    "item_name_int": (_B.NATIVE_TYPE, _edited(_mid, _set("steps", 9, "items", 1, "item", to=12))),
    "local_ai_none": (_B.NATIVE_TYPE, _edited(_mid, _set("local_ai", to=None))),
    "peer_bool": (_B.NATIVE_TYPE, _edited(_mid, _set("phone_peer_recreation", to=True))),
    "item_unknown": (
        _B.ENUM_VALUE,
        _edited(_mid, _set("steps", 9, "items", 1, "item", to="SMTP_PASSWORD")),
    ),
    "item_surface_unknown": (
        _B.ENUM_VALUE,
        _edited(_mid, _set("steps", 9, "items", 2, "surface", to="WINBOX")),
    ),
    "local_ai_unknown": (_B.ENUM_VALUE, _edited(_mid, _set("local_ai", to="LOCAL"))),
    "peer_unknown": (_B.ENUM_VALUE, _edited(_mid, _set("phone_peer_recreation", to="SKIPPED"))),
    "item_row_plain_item": (
        _B.FIELD_TYPE,
        lambda m: m.WizardItemRow(item="EMAIL", ready=False, surface=m.ActSurface.SHELL),
    ),
    "item_row_ready_int": (
        _B.FIELD_TYPE,
        lambda m: m.WizardItemRow(item=m.WizardItem.EMAIL, ready=0, surface=m.ActSurface.SHELL),
    ),
    "row_items_is_a_list": (
        _B.FIELD_TYPE,
        lambda m: m.WizardStepRow(
            step=_S.VAULT_KEY,
            ready=False,
            is_current=True,
            surface=m.ActSurface.SHELL,
            items=list(_item_rows(m, _S.VAULT_KEY)),
        ),
    ),
    "status_local_ai_plain_text": (_B.FIELD_TYPE, _direct(local_ai="CONFIGURED")),
    "status_peer_plain_text": (_B.FIELD_TYPE, _direct(phone_peer_recreation="DONE")),
    "email_item_on_the_portal": (
        _B.SURFACE,
        _edited(_mid, _set("steps", 9, "items", 1, "surface", to="PORTAL")),
    ),
    "rs8_item_at_the_shell": (
        _B.SURFACE,
        _edited(_mid, _set("steps", 9, "items", 2, "surface", to="SHELL")),
    ),
    "la4_item_on_the_portal": (
        _B.SURFACE,
        _edited(_mid, _set("steps", 0, "items", 0, "surface", to="PORTAL")),
    ),
    "items_email_dropped": (_B.ITEMS, _edited(_mid, _drop("steps", 9, "items", 1))),
    "items_swapped": (_B.ITEMS, _edited(_mid, _swap_items)),
    "items_empty": (_B.ITEMS, _edited(_mid, _set("steps", 0, "items", to=[]))),
    "items_of_another_step": (_B.ITEMS, _edited(_mid, _move_item)),
    "row_ready_while_email_item_not": (
        _B.ITEM_READY,
        _edited(
            _health_email_missing,
            _many(
                _set("steps", 9, "ready", to=True),
                _set("missing_steps", to=[]),
                _set("can_advance", to=True),
            ),
        ),
    ),
    "item_not_ready_while_row_ready": (
        _B.ITEM_READY,
        _edited(_all_ready, _set("steps", 0, "items", 0, "ready", to=False)),
    ),
    "safe_box_step_not_ready_with_everything_ready": (
        _B.ITEM_READY,
        _edited(
            _all_ready,
            _many(
                _set("steps", 1, "ready", to=False),
                _set("missing_steps", to=[2]),
                _set("can_advance", to=False),
            ),
        ),
    ),
    "local_ai_not_configured_but_ready": (
        _B.LOCAL_AI,
        _edited(_all_ready, _set("local_ai", to="NOT_CONFIGURED")),
    ),
    "local_ai_skipped_ready_without_a_connected_provider": (
        _B.LOCAL_AI,
        _edited(_skipped_local_ai, _set("providers", "chatgpt", to="ERROR")),
    ),
    "local_ai_configured_not_ready": (
        _B.LOCAL_AI,
        _edited(WizardState, _set("local_ai", to="CONFIGURED")),
    ),
    "rs8_pending_but_ready": (
        _B.PEER,
        _edited(_completed, _set("phone_peer_recreation", to="PENDING")),
    ),
    "rs8_declined_but_not_ready": (
        _B.PEER,
        _edited(WizardState, _set("phone_peer_recreation", to="DECLINED")),
    ),
}


def _refused_with(case: _Case, m: ModuleType, code: WizardStatusBlock) -> bool:
    """Run the subject; True only when it refuses with exactly ``code``."""
    try:
        case(m)
    except m.WizardStatusError as refusal:
        return bool(refusal.code == code)
    except Exception:  # noqa: BLE001 - a mutant may fail in any other way; that is not the refusal.
        return False
    return False


@pytest.mark.parametrize("name", list(_REFUSALS))
def test_refusal_table(name: str) -> None:
    code, case = _REFUSALS[name]
    with pytest.raises(WizardStatusError) as caught:
        case(wizard_status)
    assert caught.value.code is code
    assert _refused_with(case, wizard_status, code)


def test_every_refusal_code_has_a_case() -> None:
    assert {code for code, _ in _REFUSALS.values()} == set(WizardStatusBlock)


_GUARD = re.compile(r"raise WizardStatusError\(WizardStatusBlock\.([A-Z_]+)\)")
_GUARD_SITES = [
    (match.start(), match.end(), match.group(1))
    for match in _GUARD.finditer(_SOURCE.read_text(encoding="utf-8"))
]


def _mutant(
    start: int, end: int, monkeypatch: pytest.MonkeyPatch, replacement: str = "pass"
) -> ModuleType:
    """The module with ONE guard's raise replaced by ``pass``."""
    source = _SOURCE.read_text(encoding="utf-8")
    mutated = source[:start] + replacement + source[end:]
    module = ModuleType("wizard_status_mutant")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(compile(mutated, str(_SOURCE), "exec"), module.__dict__)  # noqa: S102 - our own source
    return module


def test_guard_census() -> None:
    assert len(_GUARD_SITES) == 31
    assert {code for _, _, code in _GUARD_SITES} == {code.value for code in WizardStatusBlock}


@pytest.mark.parametrize("site", range(31))
def test_one_mutant_per_guard_turns_its_refusal_red(
    site: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    start, end, code_name = _GUARD_SITES[site]
    code = WizardStatusBlock(code_name)
    cases = {name: case for name, (wanted, case) in _REFUSALS.items() if wanted is code}
    assert cases
    assert all(_refused_with(case, wizard_status, code) for case in cases.values())
    mutant = _mutant(start, end, monkeypatch)
    red = [name for name, case in cases.items() if not _refused_with(case, mutant, code)]
    assert red, f"guard {code_name} at offset {start} has no case that notices its removal"


def test_unmutated_source_copy_behaves_like_the_module(monkeypatch: pytest.MonkeyPatch) -> None:
    """Control of the mutation rig itself: with nothing removed every refusal stays."""
    start, end, code_name = _GUARD_SITES[0]
    intact = f"raise WizardStatusError(WizardStatusBlock.{code_name})"
    same = _mutant(start, end, monkeypatch, replacement=intact)
    assert same is not wizard_status
    assert all(_refused_with(case, same, code) for code, case in _REFUSALS.values())
    assert same.WizardStatus.from_state(_mid()).to_payload() == _GOLDENS["mid"][1]


def test_wizard_status_imports_only_the_stdlib_and_the_wizard_model() -> None:
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported == {"dataclasses", "enum", "types", "typing", "trader_domain.wizard_model"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )
    # only the model's public names are read: readiness is never recomputed from its privates.
    assert not any(
        isinstance(node, ast.Attribute) and node.attr.startswith("_ready")
        for node in ast.walk(tree)
    )
    assert "wizard_model._" not in _SOURCE.read_text(encoding="utf-8")
