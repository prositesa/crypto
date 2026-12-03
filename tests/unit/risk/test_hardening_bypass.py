"""P4 hardening round, adversary H1: limit bypass (Phase 4 plan section 6, H1; AMENDMENTS 1-10).

Each test is one attack of the H1 list that tries to obtain an approval beyond a limit, and
pins the answer that refuses it, with the control that the same case without the attack is
approved. The oracles are written here in Fraction from the fixture's stated prices, stops and
limit values; no engine or kernel helper supplies an expected quantity.

Three attacks found a defect, fixed at the root in the same change:

* ADD splitting: an ADD (or a widening MOVE_PROTECTION) was sized on the held position alone
  while another entry of the same symbol was still working or reserved, so two ADD legs each
  sized to the whole-trade budget (RK-46) put the trade at almost twice its per-trade risk
  (``risk_evaluate._target_codes``; ``risk_verify._Check._sole_pending``).
* A larger REPLACE_ENTRY: a replacement of a resting entry of a HELD trade was sized as a new
  trade, ignoring the held position's risk and its leverage (RK-S4a: an ADD is the only way to
  add to a held symbol). Same two places.
* A durable book after a midnight-spanning outage: a state saved before 00:00 came back RESTORED
  with yesterday's day ledger, so the first observation set today's day-start NAV to the
  post-outage NAV and a loss taken after 00:00 vanished from the daily limit
  (``risk_state.restore_state``).

Every other attack of the list is pinned here as refused with the code its rule names.
"""

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.config.support import SYSTEM, row, valid_bootstrap
from tests.unit.risk.engine_support import entry_case, management_case, on_book
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    make_modes,
    make_pool,
    make_position,
    make_reservation,
    make_working_entry,
)
from tests.unit.risk.state_support import observation, state
from tests.unit.risk.support import (
    CLIENT_ORDER_ID,
    LIMIT_VALUES,
    TRADE_ID,
    ULID_C,
)
from tests.unit.risk.test_engine_aggregate import (
    agg_policy,
    btc_long,
    judged,
    scope,
    verified,
    world,
)
from tests.unit.risk.test_engine_evaluate import _clock_config
from tests.unit.risk.test_engine_rules import protective
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config import keys as config_keys
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository
from trader_domain import risk_evaluate, risk_verify
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_book import ScopeKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import classify_effect, evaluate
from trader_domain.risk_inputs import RealizedResult, RiskInputs
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_reservations import empty_ledger, reservation_views
from trader_domain.risk_state import (
    DAY_NS,
    DayLedger,
    Rational,
    ResumeActor,
    ResumeFacts,
    ResumeRefusedError,
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateError,
    StateStatus,
    TripKind,
    establish_restored,
    evaluate_trips,
    restore_state,
    resume,
    to_record,
)
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal
ONE: Final = D(1)
SPEC: Final = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
"""The candidate of the per-trade cases: BTCUSDT at 100, a .001 step, zero fees and funding."""
PRICE: Final = D(100)
STOP: Final = D(95)
UNIT_RISK: Final = Fraction(PRICE - STOP)
"""The loss of one BTC unit from 100 to its stop at 95 with zero fees, funding and slippage."""
EQUITY: Final = Fraction(10_000)
APPROVED: Final = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
PENDING_LEG: Final = D(4)
"""The units of an earlier ADD leg that is still working or reserved."""
ADD_ORDER_ID: Final = f"add-{ULID_C}"
"""The client order id of that earlier ADD leg (GLOSSARY 2.13 role ``add``)."""
STOP_ORDER_ID: Final = f"stp-{ULID_C}"
"""The client order id of the held position's protective stop (role ``stp``)."""
RELEASE: Final = "d" * 64
"""Synthetic explicit release reference of the engine cases (not a measured release)."""


def _protection(stop: Decimal) -> dict[str, Any]:
    return {
        "stop": {"trigger_price": format(stop, "f"), "working_type": "MARK_PRICE"},
        "take_profits": [],
        "trailing": None,
    }


def _budget(case: FamilyCase) -> Fraction:
    """The whole-trade risk budget of a cold book: the smallest of the initial (cold-start
    Kelly) fraction, the per-trade cap and the working per-trade limit, on the 10,000 USD
    paying equity (no brake applies to a fresh book at its reference volatility)."""
    _, _, limits, current, _, _ = case
    fraction = min(
        limits.initial_risk_fraction,
        limits.max_risk_per_trade_fraction,
        current.working.risk_per_trade,
    )
    return Fraction(fraction) * EQUITY


def _held(quantity: Decimal = ONE) -> Any:
    """The trade's held BTC long from 100, its stop at 95, isolated at leverage 1."""
    return make_position(
        quantity=quantity,
        entry_price=PRICE,
        stop_price=STOP,
        leverage=1,
        isolated_wallet=quantity * PRICE,
        liquidation_price=D(".5"),
    )


def _add_case() -> FamilyCase:
    """An ADD of the held trade at 100 with the trade's stop at 95, asking the whole equity as
    notional (NOTIONAL_FRACTION 1): only the whole-trade risk budget bounds it."""
    intent, inputs, limits, current, derived, policy = family_case(
        SPEC, price=PRICE, notional=D(10_000), positions=(_held(),)
    )
    add = TradeIntent.model_validate(
        intent.model_dump(mode="json")
        | {
            "action": "ADD",
            "trade_ref": TRADE_ID,
            "leg": 1,
            "entry_price": format(PRICE, "f"),
            "protection": _protection(STOP),
        }
    )
    return add, inputs, limits, current, derived, policy


def _with(case: FamilyCase, **changes: Any) -> FamilyCase:
    """``case`` with its Binance account's ``positions`` or ``working_entries`` and the inputs'
    ``reservations`` replaced as named."""
    intent, inputs, limits, current, derived, policy = case
    account_changes: dict[str, Any] = {
        name: changes.pop(name) for name in ("positions", "working_entries") if name in changes
    }
    account = inputs.accounts[0].model_copy(update=account_changes)
    inputs = inputs.model_copy(update={"accounts": (account,), **changes}).canonical_snapshot()
    return intent, inputs, limits, current, derived, policy


def _pending_leg(kind: str, intent: TradeIntent) -> dict[str, Any]:
    """An earlier ADD leg of the same trade, still pending as ``kind``."""
    if kind == "working":
        return {
            "working_entries": (
                make_working_entry(
                    symbol=SPEC.symbol,
                    quantity=PENDING_LEG,
                    price=PRICE,
                    stop_price=STOP,
                    client_order_id=ADD_ORDER_ID,
                    trade_ref=TRADE_ID,
                ),
            )
        }
    first = TradeIntent.model_validate(intent.model_dump(mode="json") | {"trigger_ref": "first"})
    return {
        "reservations": (
            make_reservation(
                symbol=SPEC.symbol,
                quantity=PENDING_LEG,
                entry_price=PRICE,
                stop_price=STOP,
                margin=PENDING_LEG * PRICE,
                trade_ref=TRADE_ID,
                intent_id=first.intent_id,
            ),
        )
    }


def _codes(answer: GateAnswer) -> tuple[RiskCode, ...]:
    return answer.verdict.reason_codes


def _unguarded_targets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject the defect: decide without the position-conflict rules of its target."""
    monkeypatch.setattr(risk_evaluate, "_target_codes", lambda _intent, _inputs: [])


def _unverified_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject the defect in the verifier too: no independent sole-pending check."""
    monkeypatch.setattr(risk_verify._Check, "_sole_pending", lambda _self: None)


# --- ADD splitting (RK-46) -----------------------------------------------------------------------


def test_h1_control_an_add_fills_exactly_the_whole_trade_budget() -> None:
    case = _add_case()
    budget = _budget(case)
    assert budget == 25
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED, _codes(answer)
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_RISK_PER_TRADE
    assert answer.approval is not None
    added = Fraction(answer.approval.quantity)
    # The whole trade (held 1 + the leg) at its stop uses exactly the budget, one step more not.
    assert (1 + added) * UNIT_RISK == budget
    assert (1 + added + Fraction(SPEC.step)) * UNIT_RISK > budget


@pytest.mark.parametrize("kind", ["working", "reserved"])
def test_h1_add_split_into_a_second_leg_while_the_first_is_pending_is_refused(kind: str) -> None:
    """ATTACK: ADD leg 1 takes the whole-trade budget and is still resting (working) or not yet
    sent (reserved); ADD leg 2 is sized on the held position alone. Before the fix leg 2 was
    APPROVED_CLIPPED for 4.000 units, so the trade at its stop would lose (1 + 4 + 4) x 5 = 45
    USD on a 25 USD budget. Now the second leg is a position conflict."""
    case = _add_case()
    second = TradeIntent.model_validate(case[0].model_dump(mode="json") | {"leg": 2})
    attack = _with((second, *case[1:]), **_pending_leg(kind, second))
    answer = evaluate(*attack)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)
    assert answer.approval is None
    assert (1 + 2 * Fraction(PENDING_LEG)) * UNIT_RISK > _budget(case)


@pytest.mark.parametrize("kind", ["working", "reserved"])
def test_h1_the_verifier_refuses_a_split_add_on_its_own(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With decide's conflict rule removed, the independent verifier still refuses the split
    leg (CALC_FAILURE); with the verifier's check removed too, the defect returns (4 units)."""
    case = _add_case()
    second = TradeIntent.model_validate(case[0].model_dump(mode="json") | {"leg": 2})
    attack = _with((second, *case[1:]), **_pending_leg(kind, second))
    _unguarded_targets(monkeypatch)
    control = evaluate(*case)
    assert control.verdict.decision in APPROVED
    caught = evaluate(*attack)
    assert caught.verdict.decision is VerdictDecision.REJECTED
    assert _codes(caught) == (RiskCode.CALC_FAILURE,)
    _unverified_pending(monkeypatch)
    breached = evaluate(*attack)
    assert breached.approval is not None
    assert breached.approval.quantity == PENDING_LEG


# --- a larger REPLACE_ENTRY (RK-S4a) -------------------------------------------------------------


def _replace_case(**changes: Any) -> FamilyCase:
    """A REPLACE_ENTRY of the trade's one resting entry (1 unit at 100, its stop at 95) by a
    LIMIT at 100 asking the whole equity as notional, with ``changes`` to the account."""
    intent, inputs, limits, current, derived, policy = family_case(
        SPEC, price=PRICE, notional=D(10_000)
    )
    target = make_working_entry(
        symbol=SPEC.symbol,
        quantity=D(1),
        price=PRICE,
        stop_price=STOP,
        client_order_id=CLIENT_ORDER_ID,
        trade_ref=TRADE_ID,
    )
    replacement = TradeIntent.model_validate(
        intent.model_dump(mode="json")
        | {
            "action": "REPLACE_ENTRY",
            "trade_ref": TRADE_ID,
            "target_ref": CLIENT_ORDER_ID,
            "leg": 1,
            "entry_price": format(PRICE, "f"),
            "protection": _protection(STOP),
        }
    )
    fields: dict[str, Any] = {"working_entries": (target,), **changes}
    return _with((replacement, inputs, limits, current, derived, policy), **fields)


def test_h1_control_a_replacement_of_an_unfilled_entry_is_sized_as_the_whole_trade() -> None:
    case = _replace_case()
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED, _codes(answer)
    assert answer.approval is not None
    quantity = Fraction(answer.approval.quantity)
    assert quantity * UNIT_RISK == _budget(case)


def _flaws() -> dict[str, dict[str, Any]]:
    other = make_working_entry(
        symbol=SPEC.symbol,
        quantity=D(1),
        price=PRICE,
        stop_price=STOP,
        client_order_id=ADD_ORDER_ID,
        trade_ref=TRADE_ID,
    )
    target = make_working_entry(
        symbol=SPEC.symbol,
        quantity=D(1),
        price=PRICE,
        stop_price=STOP,
        client_order_id=CLIENT_ORDER_ID,
        trade_ref=TRADE_ID,
    )
    earlier = make_reservation(
        symbol=SPEC.symbol,
        quantity=D(5),
        entry_price=PRICE,
        stop_price=STOP,
        margin=D(500),
        trade_ref=TRADE_ID,
    )
    return {
        "held-trade": {"positions": (_held(D(4)),)},
        "a-second-replacement-reserved": {"reservations": (earlier,)},
        "another-resting-entry": {"working_entries": (target, other)},
    }


@pytest.mark.parametrize("flaw", list(_flaws()))
def test_h1_a_larger_replace_entry_cannot_add_to_a_trade(flaw: str) -> None:
    """ATTACK: replace a resting entry of a trade that already holds 4 units (an ADD order), or
    replace it a second time while the first replacement is reserved, or while another entry of
    the symbol rests. Before the fix each was APPROVED_CLIPPED for 5.000 units sized as a new
    trade: with the held 4 units the trade at its stop loses (4 + 5) x 5 = 45 USD on a 25 USD
    budget. Now each is a position conflict."""
    case = _replace_case(**_flaws()[flaw])
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)
    assert answer.approval is None
    assert _budget(case) < (4 + 5) * UNIT_RISK


def test_h1_the_verifier_refuses_a_replacement_on_a_held_trade_on_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _replace_case(**_flaws()["held-trade"])
    _unguarded_targets(monkeypatch)
    caught = evaluate(*case)
    assert _codes(caught) == (RiskCode.CALC_FAILURE,)
    _unverified_pending(monkeypatch)
    breached = evaluate(*case)
    assert breached.approval is not None
    assert Fraction(breached.approval.quantity) * UNIT_RISK == _budget(case)


# --- a widening stop disguised as MOVE_PROTECTION ------------------------------------------------


def _widening_pending(kind: str) -> dict[str, Any]:
    """A pending ADD leg of the management case's held trade (0.001 BTC at 82,760)."""
    if kind == "working":
        return {
            "working_entries": (
                make_working_entry(
                    symbol="BTCUSDT",
                    quantity=D(".001"),
                    price=D("82760.00"),
                    stop_price=D(82000),
                    client_order_id=ADD_ORDER_ID,
                    trade_ref=TRADE_ID,
                ),
            )
        }
    return {
        "reservations": (
            make_reservation(
                quantity=D(".001"),
                stop_price=D(82000),
                margin=D("82.76"),
            ),
        )
    }


def test_h1_control_a_widening_of_a_lone_position_is_judged_and_approved() -> None:
    case = management_case()
    intent, inputs = case[0], case[1]
    assert classify_effect(intent, inputs) is IntentEffect.RISK_INCREASING
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, _codes(answer)
    assert answer.protection_approval is not None
    assert answer.approval is None


@pytest.mark.parametrize("kind", ["working", "reserved"])
def test_h1_a_widening_while_another_leg_is_pending_is_refused(kind: str) -> None:
    """ATTACK: widen the trade's stop while an ADD leg of the same symbol rests or is reserved;
    the widening is judged on the held quantity alone and the pending leg on the old stop, so
    once both execute the whole trade carries the wide stop unjudged. Now a conflict."""
    answer = evaluate(*_with(management_case(), **_widening_pending(kind)))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)
    assert answer.protection_approval is None


def test_h1_the_verifier_refuses_a_widening_beside_a_pending_leg_on_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _with(management_case(), **_widening_pending("working"))
    _unguarded_targets(monkeypatch)
    assert _codes(evaluate(*case)) == (RiskCode.CALC_FAILURE,)
    _unverified_pending(monkeypatch)
    assert evaluate(*case).protection_approval is not None


@pytest.mark.parametrize(
    ("stop", "effect"),
    [
        ("81999.90", IntentEffect.RISK_INCREASING),
        ("82000", IntentEffect.RISK_REDUCING),
        ("82000.10", IntentEffect.RISK_REDUCING),
    ],
    ids=["one-tick-looser", "equal", "one-tick-tighter"],
)
def test_h1_a_stop_one_tick_looser_than_the_held_stop_is_never_protective(
    stop: str, effect: IntentEffect
) -> None:
    """The held long's stop is 82,000: one tick lower is a widening (the full chain, and on an
    AI book the brains' authority), equal or higher is protective and needs nothing."""
    intent, inputs, *_ = management_case()
    moved = TradeIntent.model_validate(
        intent.model_dump(mode="json") | {"protection": _protection(D(stop))}
    )
    assert classify_effect(moved, inputs) is effect
    if effect is IntentEffect.RISK_REDUCING:
        answer = evaluate(moved, inputs, None, None, None, None)
        assert answer.verdict.decision is VerdictDecision.APPROVED
        assert answer.verdict.effect is IntentEffect.RISK_REDUCING
        return
    ai = TradeIntent.model_validate(
        moved.model_dump(mode="json") | {"origin": "AI", "decision_id": f"dec_{ULID_C}"}
    )
    refused = evaluate(ai, *management_case()[1:])
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.NO_BRAIN_AUTHORITY in _codes(refused)


def test_h1_a_move_on_a_position_without_a_known_stop_is_a_widening() -> None:
    intent, inputs, *_rest = management_case()
    account = inputs.accounts[0]
    naked = account.model_copy(
        update={"positions": (account.positions[0].model_copy(update={"stop_price": None}),)}
    )
    inputs = inputs.model_copy(update={"accounts": (naked,)})
    tight = TradeIntent.model_validate(
        intent.model_dump(mode="json") | {"protection": _protection(D("82700"))}
    )
    assert classify_effect(tight, inputs) is IntentEffect.RISK_INCREASING
    assert evaluate(tight, inputs, None, None, None, None).verdict.decision is (
        VerdictDecision.REJECTED
    )


# --- a CANCEL_ENTRY aimed at a protective order --------------------------------------------------


def test_h1_a_cancel_entry_aimed_at_the_protective_stop_is_refused() -> None:
    """The held position's stop is not a working entry: a CANCEL_ENTRY naming it is refused
    (REDUCE_ONLY_REQUIRED, the reduction branch's only refusal); the cancel of the symbol's
    real resting entry is approved without any entry fact."""
    _, inputs, *_ = _with(
        management_case(),
        working_entries=(
            make_working_entry(
                symbol="BTCUSDT", client_order_id=CLIENT_ORDER_ID, trade_ref=TRADE_ID
            ),
        ),
    )
    at_stop = protective("CANCEL_ENTRY", target_ref=STOP_ORDER_ID)
    refused = evaluate(at_stop, inputs, None, None, None, None)
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert _codes(refused) == (RiskCode.REDUCE_ONLY_REQUIRED,)
    control = evaluate(protective("CANCEL_ENTRY"), inputs, None, None, None, None)
    assert control.verdict.decision is VerdictDecision.APPROVED
    assert control.verdict.effect is IntentEffect.RISK_REDUCING


# --- concurrency, interleaved evaluate and recheck, dry_run leaks, replayed ids ------------------


@dataclass
class _Source:
    """A declared read-only provider of one case for every intent, serving the stored ledger's
    own reservations (or none, ``drop``: a provider that leaves a reservation uncounted)."""

    case: FamilyCase
    repository: MemoryRiskRepository
    drop: bool = False

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        await asyncio.sleep(0)
        snapshot = self.repository.read(intent.book)
        assert snapshot is not None
        _, inputs, limits, _, derived, policy = self.case
        views = () if self.drop else reservation_views(snapshot.ledger).views
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=inputs.model_copy(update={"reservations": views}),
            limits=limits,
            policy=policy,
            derived=derived,
            stage_a=None,
        )


def _engine(case: FamilyCase) -> tuple[RiskEngine, _Source, MemoryRiskRepository]:
    repository = MemoryRiskRepository(
        states=(case[3],), ledgers=(empty_ledger(case[0].book),), clock_config=_clock_config()
    )
    source = _Source(case, repository)
    return RiskEngine(repository, source, release_sha256=RELEASE), source, repository


def _leg(case: FamilyCase, **changes: Any) -> TradeIntent:
    return TradeIntent.model_validate(case[0].model_dump(mode="json") | changes)


def _reserved(repository: MemoryRiskRepository, book: RiskBook) -> tuple[Decimal, ...]:
    snapshot = repository.read(book)
    assert snapshot is not None
    return tuple(view.quantity for view in reservation_views(snapshot.ledger).views)


def test_h1_concurrent_add_legs_and_an_interleaved_recheck_never_jointly_breach() -> None:
    """Two ADD legs of one trade gathered with a recheck of the first: one admission lock per
    book decides them in turn, the first takes the whole-trade budget and is reserved, the
    second sees that reservation (a conflict), and the recheck of the first, with nothing
    moved, answers the identical prior. Exactly one reservation of 4 units results."""
    case = _add_case()
    engine, _, repository = _engine(case)
    first, second = case[0], _leg(case, leg=2)

    async def scenario() -> tuple[GateAnswer, GateAnswer, GateAnswer, GateAnswer]:
        one, two = await asyncio.gather(engine.evaluate(first), engine.evaluate(second))
        kept, three = await asyncio.gather(
            engine.recheck(first, one), engine.evaluate(_leg(case, leg=3))
        )
        return one, two, kept, three

    one, two, kept, three = asyncio.run(scenario())
    assert one.approval is not None, _codes(one)
    assert one.approval.quantity == PENDING_LEG
    assert _codes(two) == (RiskCode.POSITION_CONFLICT,)
    assert two.approval is None
    assert kept == one
    assert _codes(three) == (RiskCode.POSITION_CONFLICT,)
    assert _reserved(repository, first.book) == (PENDING_LEG,)


def test_h1_a_replayed_add_answers_its_record_and_a_new_trigger_is_a_conflict() -> None:
    case = _add_case()
    engine, _, repository = _engine(case)
    original = asyncio.run(engine.evaluate(case[0]))
    assert original.approval is not None
    assert asyncio.run(engine.evaluate(case[0])) == original
    replay = asyncio.run(engine.evaluate(_leg(case, trigger_ref="replayed")))
    assert _codes(replay) == (RiskCode.POSITION_CONFLICT,)
    assert _reserved(repository, case[0].book) == (PENDING_LEG,)


def test_h1_dry_run_leaks_no_reservation_and_counts_the_stored_one() -> None:
    case = _add_case()
    engine, _, repository = _engine(case)
    for _ in range(3):
        preview = asyncio.run(engine.dry_run(case[0]))
        assert preview.verdict.decision in APPROVED
        assert preview.approval is None
        assert preview.verdict.reservation_id is None
    assert _reserved(repository, case[0].book) == ()
    committed = asyncio.run(engine.evaluate(case[0]))
    assert committed.approval is not None
    second = asyncio.run(engine.dry_run(_leg(case, leg=2)))
    assert _codes(second) == (RiskCode.POSITION_CONFLICT,)
    assert _reserved(repository, case[0].book) == (PENDING_LEG,)


def test_h1_a_provider_that_leaves_a_reservation_uncounted_is_refused() -> None:
    case = _add_case()
    engine, source, repository = _engine(case)
    assert asyncio.run(engine.evaluate(case[0])).approval is not None
    source.drop = True
    other = asyncio.run(engine.evaluate(_leg(case, leg=2)))
    assert other.verdict.decision is VerdictDecision.REJECTED
    assert _codes(other) == (RiskCode.CALC_FAILURE,)
    assert _reserved(repository, case[0].book) == (PENDING_LEG,)


# --- restart: UNRESTORED and a durable book after a midnight-spanning outage ---------------------


def _durable_at(now_ns: int) -> RiskState:
    """A durable venue state, restored and observed at ``now_ns`` (equity 200)."""
    started = state(durable=True, now_ns=now_ns)
    assert started.status is StateStatus.UNRESTORED
    return establish_restored(
        started, ledger=started.ledger, day=started.day, now_ns=now_ns, reconciled=True
    ).state


def test_h1_an_unrestored_durable_book_is_never_treated_as_fresh() -> None:
    intent, inputs, limits, current, derived, policy = entry_case()
    durable = RiskState.start(
        book=current.book,
        scope=current.scope,
        equity=D(10_000),
        durable=True,
        now_ns=current.last_observed_ns,
    )
    assert durable.status is StateStatus.UNRESTORED
    answer = evaluate(intent, inputs, limits, durable, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.STATE_NOT_RESTORED in _codes(answer)
    with pytest.raises(ValidationError):
        RiskState.model_validate(durable.model_dump() | {"status": StateStatus.FRESH})


def test_h1_a_durable_state_restored_after_a_midnight_spanning_outage_waits_for_its_baseline() -> (
    None
):
    """ATTACK: the state was saved at 23:59:59 of day 0; the book closed a 20% net loss after
    00:00 while the process was down; it restarts at 01:00 of day 1. Before the fix
    restore_state answered RESTORED with day 0's ledger, the first observation started day 1
    after the loss (a day loss of 0), and entries opened again. Now the restore is UNRESTORED
    (entries refused) until Phase 5 supplies day 1's rebuilt ledger, which counts the 20%
    closed loss against the 20% daily limit (RISK-LIMITS-USER-20261127: closed net results
    only, marks never) and latches the day."""
    saved = _durable_at(DAY_NS - NS_PER_S)
    record = to_record(saved, at_utc_ns=DAY_NS - NS_PER_S)
    restart = DAY_NS + 3600 * NS_PER_S
    restored = restore_state(record, fallback=state(durable=True, now_ns=restart), now_ns=restart)
    assert restored.state.trips == ()
    assert restored.state.status is StateStatus.UNRESTORED
    assert restored.state.blocks(IntentEffect.RISK_INCREASING)
    assert not restored.state.blocks(IntentEffect.RISK_REDUCING)
    # Phase 5's income rebuild: day 1 opened at 200 USD and closed -40 USD net since 00:00; the
    # mark (170 of 200 USD now) never enters the daily loss.
    rebuilt = DayLedger(
        day_key=1, start_nav=saved.ledger.nav, start_equity=D(200), realized_net=Rational.of(-40)
    )
    known = establish_restored(
        restored.state,
        ledger=saved.ledger.mark(D(170)),
        day=rebuilt,
        now_ns=restart,
        reconciled=True,
    ).state
    assert known.status is StateStatus.RESTORED
    assert known.day.loss(known.ledger.nav) == Fraction(20, 100)
    observed = evaluate_trips(known, observation(now_ns=restart + 1, equity=D(170)), RiskPolicy())
    assert observed.state.day.latched
    assert observed.state.blocks(IntentEffect.RISK_INCREASING)


def test_h1_control_a_same_day_restore_stays_restored() -> None:
    saved = _durable_at(DAY_NS + NS_PER_S)
    record = to_record(saved, at_utc_ns=DAY_NS + NS_PER_S)
    later = DAY_NS + 7200 * NS_PER_S
    restored = restore_state(record, fallback=state(durable=True, now_ns=later), now_ns=later)
    assert restored.state.status is StateStatus.RESTORED
    assert restored.state.day == saved.day


# --- an AI or SYSTEM resume; a host-clock jump across 00:00 --------------------------------------


@pytest.mark.parametrize("kind", [TripKind.USER_STOP, TripKind.TOTAL_LOSS])
@pytest.mark.parametrize("actor", [ResumeActor.SYSTEM, ResumeActor.HUMAN])
def test_h1_no_system_or_core_resume_releases_a_human_only_stop(
    kind: TripKind, actor: ResumeActor
) -> None:
    """Only his safe-box act releases a HUMAN-only stop; there is no AI actor at all."""
    assert "AI" not in {member.value for member in ResumeActor}
    stopped = evaluate_trips(
        state(),
        RiskObservation(now_ns=state().last_observed_ns, equity=D(200), active_conditions=(kind,)),
        RiskPolicy(),
    ).state
    trip = stopped.trip(kind)
    assert trip is not None
    facts = ResumeFacts(
        now_ns=stopped.last_observed_ns + DAY_NS,
        condition_holds=False,
        reconciled=True,
        positions_flat=True,
    )
    with pytest.raises(ResumeRefusedError):
        resume(stopped, actor, trip.trip_id, "resume attempt", facts)
    assert stopped.blocks(IntentEffect.RISK_INCREASING)


def test_h1_the_daily_latch_ignores_every_resume_and_an_unusable_clock() -> None:
    # The day latches on closed net results only: -40 of the 200 USD day start is the 20% limit.
    closed = RealizedResult(
        event_id="h1-closed",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=DAY_NS - 1,
        pnl_net=D(-40),
    )
    latched = evaluate_trips(
        state(now_ns=DAY_NS - NS_PER_S),
        observation(now_ns=DAY_NS - 1, equity=D(170), realized_results=(closed,)),
        RiskPolicy(),
    ).state
    assert latched.day.latched
    daily = latched.trip(TripKind.DAILY_LOSS)
    assert daily is not None
    facts = ResumeFacts(now_ns=DAY_NS - 1, condition_holds=False, reconciled=True)
    for actor in ResumeActor:
        with pytest.raises(ResumeRefusedError):
            resume(latched, actor, daily.trip_id, "early release", facts)
    # A host clock that jumps past 00:00 is not the exchange-corrected clock: nothing releases.
    jumped = evaluate_trips(
        latched, observation(now_ns=2 * DAY_NS, equity=D(170), clock_usable=False), RiskPolicy()
    )
    assert jumped.state == latched
    with pytest.raises(StateError):
        evaluate_trips(latched, observation(now_ns=DAY_NS - 2, equity=D(170)), RiskPolicy())


# --- LIVE with a default or loosened set; bad limit files; a SYSTEM config row -------------------


def _live_flaw(name: str, inputs: RiskInputs) -> RiskInputs:
    consent = inputs.live_authorization
    assert consent is not None
    if name == "no-consent":
        return inputs.model_copy(update={"live_authorization": None})
    if name == "consent-to-another-ceiling-set":
        return inputs.model_copy(
            update={"live_authorization": consent.model_copy(update={"limit_set_hash": "f" * 64})}
        )
    return inputs.model_copy(
        update={
            "venue_operating": tuple(
                item.model_copy(update={"live_lock_passed": False})
                for item in inputs.venue_operating
            )
        }
    )


@pytest.mark.parametrize(
    "flaw", ["no-consent", "consent-to-another-ceiling-set", "live-lock-not-passed"]
)
def test_h1_live_needs_his_consent_to_the_ceiling_set_in_force(flaw: str) -> None:
    case = on_book(entry_case(), RiskBook.LIVE)
    intent, inputs, limits, current, derived, policy = case
    assert limits.status is LimitSetStatus.REGISTRY_DEFAULT
    assert evaluate(*case).verdict.decision in APPROVED
    answer = evaluate(intent, _live_flaw(flaw, inputs), limits, current, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIVE_NOT_AUTHORIZED in _codes(answer)


def test_h1_live_with_another_ceiling_view_than_his_consent_is_refused() -> None:
    """A ceiling view other than the one his consent binds (a loosened view has another sha256,
    and the guard's facts name it too) never sizes a LIVE entry."""
    intent, inputs, limits, current, derived, policy = on_book(entry_case(), RiskBook.LIVE)
    assert policy.ceiling is not None
    assert policy.guard is not None
    loose = replace(policy.ceiling, sha256="e" * 64)
    policy = replace(
        policy, ceiling=loose, guard=replace(policy.guard, ceiling_set_sha256="e" * 64)
    )
    answer = evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIVE_NOT_AUTHORIZED in _codes(answer)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("risk.limits.max_risk_per_trade_fraction", D("NaN")),
        ("risk.limits.max_open_risk_fraction", D("-0.01")),
        ("risk.limits.max_leverage", 0),
        ("risk.limits.daily_loss_fraction", D("0.5")),
    ],
    ids=["nan", "negative", "zero-leverage", "contradictory-daily-above-drawdown"],
)
def test_h1_a_bad_limits_file_never_builds_a_set(key: str, value: object) -> None:
    with pytest.raises(ValidationError):
        RiskLimitSet.from_values({**LIMIT_VALUES, key: value}, status=LimitSetStatus.USER_SET)


def test_h1_a_partial_limits_file_names_its_missing_key_and_defaults_nothing() -> None:
    partial = {
        name: value
        for name, value in LIMIT_VALUES.items()
        if name != "risk.limits.max_open_risk_fraction"
    }
    with pytest.raises(ValueError, match=r"risk\.limits\.max_open_risk_fraction"):
        RiskLimitSet.from_values(partial, status=LimitSetStatus.USER_SET)


def test_h1_a_system_config_row_cannot_loosen_a_hard_limit() -> None:
    registry = default_registry()
    key = config_keys.RISK_MAX_RISK_PER_TRADE_FRACTION
    text = registry.adapter(key).dump_json(key.default.value).decode("utf-8")
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [row(key, text, actor=SYSTEM)], registry=registry)
    assert caught.value.kinds == {IssueKind.CLASS_VIOLATION}


# --- hedge mode, multi-assets, an apiTradingStatus lock; leverage and margin requests ------------


@pytest.mark.parametrize(
    ("modes", "code"),
    [
        ({"one_way": False}, RiskCode.ACCOUNT_MODE_UNSUPPORTED),
        ({"one_way": None}, RiskCode.ACCOUNT_MODE_UNSUPPORTED),
        ({"single_asset_ok": False}, RiskCode.ACCOUNT_MODE_UNSUPPORTED),
        ({"trading_locked": True}, RiskCode.EXCHANGE_DEGRADED),
        ({"trading_locked": None}, RiskCode.EXCHANGE_DEGRADED),
    ],
    ids=["hedge-mode", "hedge-unknown", "multi-assets", "api-lock", "api-lock-unknown"],
)
def test_h1_an_account_mode_the_engine_cannot_trade_under_refuses_entries(
    modes: dict[str, Any], code: RiskCode
) -> None:
    intent, inputs, limits, current, derived, policy = entry_case()
    account = inputs.accounts[0].model_copy(update={"modes": make_modes(**modes)})
    answer = evaluate(
        intent, inputs.model_copy(update={"accounts": (account,)}), limits, current, derived, policy
    )
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert code in _codes(answer)


def test_h1_a_leverage_request_above_the_cap_is_only_a_request() -> None:
    intent, inputs, limits, current, derived, policy = family_case(
        SPEC, price=PRICE, notional=D(5000)
    )
    family = next(item for item in limits.families if item.family is SPEC.family)
    cap = min(limits.max_leverage, family.max_leverage)
    asked = intent.model_copy(update={"leverage_request": 125})
    answer = evaluate(asked, inputs, limits, current, derived, policy)
    assert answer.approval is not None
    assert answer.approval.target_leverage <= cap < 125


def test_h1_a_crossed_preference_is_refused() -> None:
    intent, inputs, limits, current, derived, policy = family_case(SPEC, price=PRICE)
    crossed = TradeIntent.model_validate(
        intent.model_dump(mode="json") | {"margin_type_pref": "CROSSED"}
    )
    answer = evaluate(crossed, inputs, limits, current, derived, policy)
    assert _codes(answer) == (RiskCode.ACCOUNT_MODE_UNSUPPORTED,)


# --- the same underlying across USD-M, USDC, quarterly and COIN-M; collateral and pools ---------


def _usdc_spec() -> Any:
    return SPEC.model_copy(
        update={"symbol": "BTCUSDC", "quote_asset": "USDC", "margin_asset": "USDC"}
    )


def _usdc_pools() -> tuple[Any, ...]:
    return (
        make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
        make_pool(
            asset="USDC", wallet_balance=D(1000), margin_balance=D(1000), available_balance=D(1000)
        ),
    )


@pytest.mark.parametrize(
    "family",
    ["USDC", "QUARTERLY_DELIVERY", "COIN_M_PERPETUAL", "COIN_M_DELIVERY"],
)
def test_h1_the_same_underlying_on_another_family_shares_one_underlying_cap(family: str) -> None:
    """A held 2,000 USD BTCUSDT long leaves 25% x 10,000 - 2,000 = 500 USD of BTC for any other
    BTC contract: the USDC perpetual, the quarterly and both COIN-M families (100 USD per
    contract) are each clipped to exactly 500 USD by RISK.LIMIT_UNDERLYING."""
    held = make_position(
        quantity=D(20),
        entry_price=PRICE,
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(2000),
        liquidation_price=D(".5"),
        trade_ref=f"trd_{ULID_C}",
    )
    pools = None
    if family == "USDC":
        spec = _usdc_spec()
        pools = _usdc_pools()
    else:
        spec = family_spec("BTC", ContractFamily(family))
    case = family_case(
        spec, price=PRICE, notional=D(2000), extra_specs=(SPEC,), positions=(held,), pools=pools
    )
    limits = case[2]
    room = Fraction(limits.max_underlying_notional_fraction) * EQUITY - 20 * Fraction(PRICE)
    assert room == 500
    answer = evaluate(*case)
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_UNDERLYING
    assert Fraction(answer.verdict.approved_notional_usd or 0) == room


def test_h1_an_assumed_usdc_pool_pays_nothing() -> None:
    """A USDC-margined contract on an account with a USDT pool only is refused: another pool's
    balance never pays its margin."""
    answer = evaluate(*family_case(_usdc_spec(), price=PRICE, notional=D(100)))
    assert _codes(answer) == (RiskCode.INSUFFICIENT_MARGIN,)
    control = evaluate(
        *family_case(_usdc_spec(), price=PRICE, notional=D(100), pools=_usdc_pools())
    )
    assert control.approval is not None
    assert control.approval.margin_asset == "USDC"


def test_h1_an_omitted_coin_m_collateral_pool_fails_closed() -> None:
    """A COIN-M position whose coin wallet the account omits cannot be judged: CALC_FAILURE,
    never an underlying cap that forgot the wallet's coin delta."""
    coin_m = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    held = make_position(
        symbol=coin_m.symbol,
        venue=coin_m.venue,
        quantity=D(10),
        entry_price=PRICE,
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(10),
        liquidation_price=D("50.5"),
        margin_asset="BTC",
        trade_ref=f"trd_{ULID_C}",
    )
    pools = (
        make_pool(wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)),
        make_pool(
            venue=coin_m.venue,
            asset="BTC",
            wallet_balance=D(10),
            margin_balance=D(10),
            available_balance=D(0),
        ),
    )
    case = family_case(
        SPEC, price=PRICE, notional=D(2000), extra_specs=(coin_m,), pools=pools, positions=(held,)
    )
    assert evaluate(*case).approval is not None
    account = case[1].accounts[0]
    omitted = account.model_copy(
        update={"pools": tuple(pool for pool in account.pools if pool.asset != "BTC")}
    )
    answer = evaluate(case[0], case[1].model_copy(update={"accounts": (omitted,)}), *case[2:])
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)


# --- the same underlying split across two venues (AGGREGATE layer, MV14) -------------------------


def test_h1_a_bet_split_across_two_venues_meets_the_one_bet_rule_and_the_aggregate_cap() -> None:
    """Bybit holds a 2,000 USD BTC long; the same coin on Binance is refused by the one-bet rule.
    With his one-bet key off, the AGGREGATE underlying cap on E_agg = 10,000 + 1,000 leaves
    25% x 11,000 - 2,000 = 750 USD, which binds (the VENUE layer alone would allow 1,500)."""
    case = world(held=(btc_long(D(20)),))
    refused = judged(case, scope(case))
    assert _codes(refused) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    assert refused.approval is None
    off = scope(case, policy=agg_policy(one_venue_per_underlying=False))
    answer = judged(case, off)
    limits = case[2]
    room = Fraction(limits.max_underlying_notional_fraction) * 11_000 - 2_000
    assert room == 750
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_UNDERLYING
    assert answer.verdict.binding_scope is ScopeKind.AGGREGATE
    assert Fraction(answer.verdict.approved_notional_usd or 0) == room
    assert verified(case, answer, off)
    alone = judged(case, None)
    assert Fraction(alone.verdict.approved_notional_usd or 0) > room


# --- benchmark paths -----------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["bench", "benchmark", "target", "daily_pnl_display_usd"])
def test_h1_no_benchmark_or_display_field_enters_the_risk_inputs(name: str) -> None:
    _, inputs, *_ = entry_case()
    assert RiskInputs.model_validate(inputs.model_dump()) == inputs
    with pytest.raises(ValidationError):
        RiskInputs.model_validate(inputs.model_dump() | {name: "3000"})
