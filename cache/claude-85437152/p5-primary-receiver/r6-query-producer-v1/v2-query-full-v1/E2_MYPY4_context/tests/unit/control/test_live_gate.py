"""P5 E16 LG-1 (the 128-row truth table) and LG-2 (restart; zero LIVE risk-increasing writes).

The truth table uses the pure decision only. Every LiveGate.check in this file reads a phase
producer whose lock is CLOSED (phases 1..5, a failing producer, no producer), so the software
live lock stays closed. LG-2 runs the real core dispatch path behind the licence, the
BinanceTradeFace, whose gate writer is a recording transport spy (the trade-face test rig): no
network, no safe box and no key are reached.
"""

import asyncio
import itertools
from dataclasses import dataclass, field

import pytest

from tests.unit.adapters.binance.test_trade_face import declared, expected_order, rig
from tests.unit.control.support import (
    CEILING_SHA,
    EARLY_PHASES,
    OTHER_SHA,
    PhaseSource,
    authority,
    consent,
    package,
)
from tests.unit.execution.test_venue_models import order as venue_order
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.sys.control.authority import AuthorityState
from trader.sys.control.live_gate import (
    CONDITIONS,
    DispatchContext,
    LiveCondition,
    LiveGate,
    LiveGateFacts,
    OperatingView,
    evaluate,
    gated,
)
from trader_domain.guard_wire import GateEffect
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook
from trader_domain.venue_models import OrderRequest, OrderSide, StpMode
from trader_domain.venues import VenueId

DEADLINE = 10**18
ROWS = tuple(itertools.product((False, True), repeat=7))


def facts_for(row: tuple[bool, ...]) -> LiveGateFacts:
    lock, authorized, attested, not_stopped, no_permission, gate_open, paired = row
    return LiveGateFacts(
        lock_open=lock,
        live_authorized=authorized,
        venue_authorized=True,
        guard_live_on=True,
        ceiling_view_sha256=CEILING_SHA,
        guard_ceiling_set_sha256=CEILING_SHA if attested else OTHER_SHA,
        consent_ceiling_set_sha256=CEILING_SHA,
        stop_live=not not_stopped,
        emergency=False,
        withdrawal_permission_detected=not no_permission,
        entry_gate_code=None if gate_open else RiskCode.RECONCILIATION_PENDING,
        origin=IntentOrigin.MANUAL,
        paired_device_request=paired,
    )


def test_lg1_the_table_has_exactly_128_rows_of_seven_conditions() -> None:
    assert len(CONDITIONS) == 7
    assert len(ROWS) == 128
    assert len(set(ROWS)) == 128


@pytest.mark.parametrize("row", ROWS)
def test_lg1_licence_only_on_the_all_true_row(row: tuple[bool, ...]) -> None:
    facts = facts_for(row)
    held = facts.conditions()
    assert tuple(held[condition] for condition in CONDITIONS) == row
    verdict = evaluate(book=RiskBook.LIVE, effect=IntentEffect.RISK_INCREASING, facts=facts)
    assert verdict.gated is True
    assert verdict.licensed is all(row)
    assert verdict.failed == tuple(c for c, ok in zip(CONDITIONS, row, strict=True) if not ok)
    if all(row):
        assert verdict.code is None
    else:
        assert verdict.code is not None


def _good(**changes: object) -> LiveGateFacts:
    base = facts_for((True,) * 7)
    values = {name: getattr(base, name) for name in LiveGateFacts.__dataclass_fields__}
    values.update(changes)
    return LiveGateFacts(**values)


@pytest.mark.parametrize(
    ("changes", "condition"),
    [
        ({"live_authorized": False}, LiveCondition.AUTHORIZED),
        ({"venue_authorized": False}, LiveCondition.AUTHORIZED),
        ({"guard_live_on": False}, LiveCondition.AUTHORIZED),
        ({"ceiling_view_sha256": None}, LiveCondition.CEILINGS_ATTESTED),
        ({"ceiling_view_sha256": OTHER_SHA}, LiveCondition.CEILINGS_ATTESTED),
        ({"consent_ceiling_set_sha256": OTHER_SHA}, LiveCondition.CEILINGS_ATTESTED),
        ({"consent_ceiling_set_sha256": None}, LiveCondition.CEILINGS_ATTESTED),
        ({"emergency": True}, LiveCondition.NOT_STOPPED),
        ({"paired_device_request": False}, LiveCondition.MANUAL_PAIRED),
    ],
)
def test_each_part_of_a_composite_condition_is_required(
    changes: dict[str, object], condition: LiveCondition
) -> None:
    verdict = evaluate(
        book=RiskBook.LIVE, effect=IntentEffect.RISK_INCREASING, facts=_good(**changes)
    )
    assert not verdict.licensed
    assert verdict.failed == (condition,)


def test_an_ai_intent_needs_no_paired_device_request() -> None:
    facts = _good(origin=IntentOrigin.AI, paired_device_request=False)
    assert evaluate(book=RiskBook.LIVE, effect=IntentEffect.RISK_INCREASING, facts=facts).licensed


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"emergency": True, "withdrawal_permission_detected": True}, RiskCode.EMERGENCY_ACTIVE),
        ({"stop_live": True}, RiskCode.STOP_LIVE_ACTIVE),
        ({"withdrawal_permission_detected": True}, RiskCode.WITHDRAWAL_PERMISSION_DETECTED),
        ({"entry_gate_code": RiskCode.CLOCK_SKEW}, RiskCode.CLOCK_SKEW),
        ({"lock_open": False}, RiskCode.LIVE_NOT_AUTHORIZED),
        ({"live_authorized": False}, RiskCode.LIVE_NOT_AUTHORIZED),
    ],
)
def test_the_specific_code_or_live_not_authorized(
    changes: dict[str, object], code: RiskCode
) -> None:
    verdict = evaluate(
        book=RiskBook.LIVE, effect=IntentEffect.RISK_INCREASING, facts=_good(**changes)
    )
    assert (verdict.licensed, verdict.code) == (False, code)


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST])
def test_other_books_are_not_gated_and_never_rerouted(book: RiskBook) -> None:
    assert not gated(book, IntentEffect.RISK_INCREASING)
    verdict = evaluate(book=book, effect=IntentEffect.RISK_INCREASING, facts=None)
    assert (verdict.licensed, verdict.gated) == (True, False)


def test_live_reductions_are_not_gated_and_missing_facts_refuse_increases() -> None:
    assert evaluate(book=RiskBook.LIVE, effect=IntentEffect.RISK_REDUCING, facts=None).licensed
    refused = evaluate(book=RiskBook.LIVE, effect=IntentEffect.RISK_INCREASING, facts=None)
    assert (refused.licensed, refused.failed) == (False, CONDITIONS)
    assert gated("LIVE", IntentEffect.RISK_INCREASING)  # type: ignore[arg-type]


# ----- LiveGate over real AuthorityState, the lock CLOSED -----------------------------------


def _context(effect: IntentEffect, book: RiskBook = RiskBook.LIVE) -> DispatchContext:
    return DispatchContext(
        book=book,
        effect=effect,
        venue=VenueId.BINANCE,
        origin=IntentOrigin.AI,
        paired_device_request=False,
    )


VIEW = OperatingView(
    guard_live_on=True,
    guard_ceiling_set_sha256=CEILING_SHA,
    consent_ceiling_set_sha256=CEILING_SHA,
    ceiling_view_sha256=CEILING_SHA,
    withdrawal_permission_detected=False,
    entry_gate_code=None,
)


@pytest.mark.parametrize(
    "source",
    [PhaseSource(EARLY_PHASES), PhaseSource(None), PhaseSource(EARLY_PHASES, fail=True), None],
)
def test_the_lock_is_closed_without_passed_rows_1_to_19(source: PhaseSource | None) -> None:
    gate = LiveGate(authority=authority(), phases=source, live_requires=19)
    assert asyncio.run(gate.lock_open(deadline_ns=DEADLINE)) is False
    verdict = asyncio.run(
        gate.check(_context(IntentEffect.RISK_INCREASING), VIEW, deadline_ns=DEADLINE)
    )
    assert not verdict.licensed
    assert LiveCondition.LOCK_OPEN in verdict.failed


def test_a_smaller_live_requires_never_opens_the_lock() -> None:
    gate = LiveGate(authority=authority(), phases=PhaseSource(EARLY_PHASES), live_requires=5)
    assert asyncio.run(gate.lock_open(deadline_ns=DEADLINE)) is False


@dataclass
class TransportSpy:
    """Every gate.write that left the REAL trade face, with its WRITE_TABLE HTTP method."""

    writes: list[tuple[str, str]] = field(default_factory=list)

    def non_get(self) -> list[tuple[str, str]]:
        return [write for write in self.writes if write[1] != "GET"]


_METHODS = {row.endpoint_id: row.method for row in WRITE_TABLE}


def _proposed(effect: IntentEffect) -> tuple[OrderRequest, dict[str, str]]:
    """A LIVE entry (risk-increasing) or a LIVE reduce-only order, with its exact wire params."""
    if effect is IntentEffect.RISK_INCREASING:
        return venue_order(envelope=declared()), expected_order()
    reducing = venue_order(
        envelope=declared(GateEffect.RISK_REDUCING),
        reduce_only=True,
        stp=StpMode.EXPIRE_MAKER,
        side=OrderSide.SELL,
    )
    params = expected_order() | {
        "side": "SELL",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "reduceOnly": "true",
    }
    return reducing, params


async def _dispatch(gate: LiveGate, spy: TransportSpy, effect: IntentEffect) -> bool:
    """The real dispatch path of core for one LIVE intent: the LiveGate licence, then the
    BinanceTradeFace with its gate writer as the transport spy (the only LIVE write boundary
    of core: every request it sends is a non-GET gate.write to the safe box)."""
    proposed, params = _proposed(effect)
    data = rig(proposed, params)
    verdict = await gate.check(_context(effect), VIEW, deadline_ns=DEADLINE)
    if verdict.licensed:
        await data.face.submit_order(data.token, proposed, deadline_ns=10**9)
    spy.writes += [(sent.endpoint_id, _METHODS[sent.endpoint_id]) for sent in data.gate.calls]
    return verdict.licensed


def test_lg2_after_every_restart_live_authorized_is_false_and_no_increase_is_sent() -> None:
    first = authority()
    first.go_live(consent=consent(package()), package=package(), actor="HUMAN")
    assert first.live_authorized is True
    for _restart in range(3):
        restarted = authority()
        assert restarted.live_authorized is False
        gate = LiveGate(authority=restarted, phases=PhaseSource(EARLY_PHASES), live_requires=19)
        spy = TransportSpy()
        for _ in range(5):
            assert asyncio.run(_dispatch(gate, spy, IntentEffect.RISK_INCREASING)) is False
        assert spy.non_get() == []  # zero non-GET for LIVE risk-increasing intents
        for _ in range(3):
            assert asyncio.run(_dispatch(gate, spy, IntentEffect.RISK_REDUCING)) is True
        # reductions still reach the LIVE book through the same path
        assert spy.non_get() == [("BN-UM-ORDER-NEW", "POST")] * 3
        verdict = asyncio.run(
            gate.check(_context(IntentEffect.RISK_INCREASING), VIEW, deadline_ns=DEADLINE)
        )
        assert LiveCondition.AUTHORIZED in verdict.failed


def test_lg2_the_spy_sees_an_increase_when_the_gate_is_bypassed() -> None:
    """The spy is behind the real path: an unlicensed increase sent anyway WOULD be counted."""
    spy = TransportSpy()
    proposed, params = _proposed(IntentEffect.RISK_INCREASING)
    data = rig(proposed, params)
    asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=10**9))
    spy.writes += [(sent.endpoint_id, _METHODS[sent.endpoint_id]) for sent in data.gate.calls]
    assert spy.non_get() == [("BN-UM-ORDER-NEW", "POST")]


def test_a_missing_guard_hash_fails_the_gate_without_voiding() -> None:
    state = authority()
    state.go_live(consent=consent(package()), package=package(), actor="HUMAN")
    gate = LiveGate(authority=state, phases=PhaseSource(EARLY_PHASES), live_requires=19)
    outage = OperatingView(
        guard_live_on=True,
        guard_ceiling_set_sha256=None,
        consent_ceiling_set_sha256=CEILING_SHA,
        ceiling_view_sha256=CEILING_SHA,
        withdrawal_permission_detected=False,
        entry_gate_code=None,
    )
    verdict = asyncio.run(
        gate.check(_context(IntentEffect.RISK_INCREASING), outage, deadline_ns=DEADLINE)
    )
    assert not verdict.licensed
    assert LiveCondition.CEILINGS_ATTESTED in verdict.failed
    assert state.live_authorized is True


def test_an_unattested_ceiling_seen_by_the_gate_voids_the_lva() -> None:
    state = authority()
    state.go_live(consent=consent(package()), package=package(), actor="HUMAN")
    gate = LiveGate(authority=state, phases=PhaseSource(EARLY_PHASES), live_requires=19)
    drifted = OperatingView(
        guard_live_on=True,
        guard_ceiling_set_sha256=CEILING_SHA,
        consent_ceiling_set_sha256=CEILING_SHA,
        ceiling_view_sha256=OTHER_SHA,
        withdrawal_permission_detected=False,
        entry_gate_code=None,
    )
    verdict = asyncio.run(
        gate.check(_context(IntentEffect.RISK_INCREASING), drifted, deadline_ns=DEADLINE)
    )
    assert not verdict.licensed
    assert state.live_authorized is False


def test_the_gate_refuses_malformed_inputs_and_needs_the_real_authority() -> None:
    gate = LiveGate(authority=authority(), phases=None, live_requires=19)
    verdict = asyncio.run(gate.check("x", VIEW, deadline_ns=DEADLINE))  # type: ignore[arg-type]
    assert not verdict.licensed
    with pytest.raises(ValueError, match="AuthorityState"):
        LiveGate(authority=object(), phases=None, live_requires=19)  # type: ignore[arg-type]
    assert isinstance(authority(), AuthorityState)
