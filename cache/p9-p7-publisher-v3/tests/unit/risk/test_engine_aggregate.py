"""decide = min(VENUE layer, AGGREGATE layer) across venues (multi-venue task MV14, slice MV14b).

What is pinned here (.cache/mv-design/PLAN.md 4.4 and MV14; P4 AMENDMENTS 5 and 7), in L0
(``risk_evaluate.evaluate`` with an ``AggregateContext``), in its independent verifier
(``risk_verify.verify_approval``) and in the application (``RiskEngine``):

* the approved quantity is the minimum over both layers: a cap of the AGGREGATE layer (the P4
  portfolio caps on ``E_agg``, the sum of the fresh venues' equity) binds only when strictly
  tighter; at the exact boundary (a tie) the VENUE layer names the binding cap, one quantity step
  tighter the AGGREGATE layer does, and ``binding_scope`` says so in the verdict and in each
  ``LimitUse``. The oracle is written here in Fraction from the limit values and the held rows;
  no engine or kernel helper supplies an expected value;
* rule MV-0: a stale venue (read too long ago, not reconciled, or on LIVE in the state
  UNKNOWN) adds nothing to ``E_agg`` while what it holds counts, its positions and resting
  entries at no less than ``|N| x s`` (the one-bet rule refuses BTC everywhere while a stale
  Bybit holds BTC as a position, an entry or a reservation, and allows ETH); another venue's
  reservation counts in the AGGREGATE layer; an AGGREGATE net beyond its limit admits only an
  entry that brings it back; a refusal of the size search names the layer of its limit;
* every slot whose stops may cover the venue (the AGGREGATE slot and each connected venue's)
  must be present and restored;
* each exchange stops alone (AMENDMENT 7): a venue's daily latch and loss trips, engaged exactly
  at their boundary, leave the other venue's entries approved; an AGGREGATE-scoped stop (the
  total-loss stop exactly at 60 percent of the reference capital, a HUMAN-only stop engaged on any
  venue's slot) refuses every venue, and one quantum before its boundary it does not;
* rule C26: a withdraw permission found on another venue (or not known to be OFF there) pauses
  entries everywhere until his one tap clears that venue; the venue itself stays refused; his
  switch, the manual lock and the FAST budget across venues;
* a risk-reducing intent is never refused by the AGGREGATE layer (INV-20);
* the verifier checks the AGGREGATE layer again from raw facts: an approval is refused when it is
  checked without its scope or with other AGGREGATE facts;
* the engine binds the scope to its own book's state slots, keeps ONE admission lock per book
  (two venues' entries of one book are decided one at a time) and commits a scoped decision
  with a v2 context that stores the scope, so its replay decides both layers again.

Every case is built fresh by its test (the cases are plain frozen data; no runtime is shared).
With Binance alone nothing here applies: the P4 goldens (test_determinism.py and the golden
files) are run unchanged beside this file.
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.safebox import samples
from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    LVA_ID,
    NOW_UTC_NS,
    make_account,
    make_bybit_spec,
    make_pool,
    make_position,
    make_reservation,
    make_vau,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.support import (
    DECISION_ID,
    LIMIT_VALUES,
    TRADE_ID,
    ULID_B,
    ULID_C,
    make_limits,
)
from tests.unit.risk.test_engine_evaluate import _clock_config
from tests.unit.risk.test_engine_rules import protective
from trader.risk import engine as engine_module
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.memory_store import AdmissionStamp, EvaluationRequest, MemoryRiskRepository
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import GuardFacts, VenueGuardFacts, decode
from trader_domain.risk_aggregate import AggregatePolicy, CoinHolding, FastBudget, FastUse
from trader_domain.risk_book import RiskScope, ScopeKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    AggregateContext,
    decide,
    decision_policy_hash,
    evaluate,
    evaluate_minimum,
)
from trader_domain.risk_inputs import (
    BracketSource,
    CanarySource,
    GuardOrigin,
    GuardSource,
    HeldPosition,
    LiveAuthorization,
    RealizedResult,
    ReservationView,
    RiskInputs,
    VenueActivationFacts,
    VenueOperatingFacts,
    VenueStateName,
    WorkingEntry,
)
from trader_domain.risk_intent import IntentEffect, LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import LimitSetStatus, LockScope, RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import RiskCheckRecord, content_hash, plain_object
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import empty_ledger, reservation_views
from trader_domain.risk_state import (
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateStatus,
    TripKind,
    TripSource,
    evaluate_trips,
)
from trader_domain.risk_stats import ScenarioSet
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId
from trader_safebox import wire

D = Decimal
BINANCE, BYBIT, OKX = VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX
LINEAR: Final = ContractVenue.BYBIT_LINEAR
CRYPTO: Final = ContractFamily.CRYPTO_PERPETUAL
LONG, SHORT = PositionDirection.LONG, PositionDirection.SHORT
APPROVED: Final = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
BYBIT_BTC: Final = make_bybit_spec()
BYBIT_ETH: Final = make_bybit_spec(symbol="ETHUSDT", base_asset="ETH")
PRICE: Final = D(100)
"""Every coin of these cases is priced 100 USD: a BTC long from 100 with its stop at 99 risks
exactly 1 USD per unit (no fee, funding or slippage in ``family_case``)."""
BINANCE_EQUITY: Final = Fraction(10_000)
BYBIT_EQUITY: Final = D(1_000)
OKX_EQUITY: Final = D(5_000)
STEP: Final = Fraction(1, 1000)
"""The quantity step of the synthetic USD-M candidate (``family_spec``)."""
STALE_UTC_NS: Final = NOW_UTC_NS - 60 * NS_PER_S
"""An account read a minute ago: older than the cases' 10 s account age (rule MV-0)."""
TIE_SHORT: Final = D(15)
"""The Bybit ETH short whose risk (10 USD per ETH to its stop at 110) leaves the AGGREGATE layer
room for exactly the 15 units the VENUE layer allows (``test_..._exact_boundary``)."""
TIGHTER_SHORT: Final = D("15.0001")
"""One step of BTC risk (0.001 USD) more: the AGGREGATE room is one quantity step less."""
SHORT_STOP: Final = D(110)
VALID_UNTIL: Final = NOW_UTC_NS + 3600 * NS_PER_S


def _limit(name: str) -> Fraction:
    value = LIMIT_VALUES[f"risk.limits.{name}"]
    assert isinstance(value, Decimal)
    return Fraction(value)


def eth_short(quantity: Decimal) -> HeldPosition:
    """An isolated Bybit ETH short from 100 at leverage 2, its stop at 110 (10 USD of risk per
    ETH)."""
    return make_position(
        symbol="ETHUSDT",
        venue=LINEAR,
        direction=SHORT,
        quantity=quantity,
        entry_price=PRICE,
        stop_price=SHORT_STOP,
        isolated_wallet=quantity * PRICE / 2,
        leverage=2,
        liquidation_price=D(150),
        trade_ref=f"trd_{ULID_B}",
    )


def btc_long(quantity: Decimal) -> HeldPosition:
    """An isolated Bybit BTC long from 100 at leverage 1, its stop at 99."""
    return make_position(
        symbol="BTCUSDT",
        venue=LINEAR,
        quantity=quantity,
        entry_price=PRICE,
        stop_price=D(99),
        isolated_wallet=quantity * PRICE,
        leverage=1,
        liquidation_price=D(1),
        trade_ref=f"trd_{ULID_C}",
    )


def btc_entry_on_bybit() -> WorkingEntry:
    """A resting Bybit BTC long entry of 0.001 from 100, its stop at 99."""
    return make_working_entry(
        symbol="BTCUSDT",
        venue=LINEAR,
        quantity=D("0.001"),
        price=PRICE,
        stop_price=D(99),
    )


def btc_reservation_on_bybit() -> ReservationView:
    """A dispatched reservation of a Bybit BTC long of 0.001 from 100, its stop at 99."""
    return make_reservation(
        symbol="BTCUSDT",
        venue=LINEAR,
        quantity=D("0.001"),
        entry_price=PRICE,
        stop_price=D(99),
        margin=D("0.1"),
        dispatched=True,
        trade_ref=None,
    )


def world(  # noqa: PLR0913 - the explicit facts of each venue of one case
    coin: str = "BTC",
    *,
    held: tuple[HeldPosition, ...] = (),
    bybit_as_of: int = NOW_UTC_NS,
    reservations: tuple[ReservationView, ...] = (),
    okx_as_of: int | None = None,
    bybit_permission: bool = False,
    binance_permission: bool = False,
    own: tuple[HeldPosition, ...] = (),
    working: tuple[WorkingEntry, ...] = (),
    limits: RiskLimitSet | None = None,
) -> FamilyCase:
    """A PAPER entry on Binance in ``coin`` at 100 (the BTC one asks 2,500 USD, which the VENUE
    layer clips to 15 units by its position stress cap at this case's explicit 5x leverage cap)
    on a 10,000 USD account holding ``own``,
    beside a 1,000 USD Bybit account holding ``held`` and the resting entries ``working`` (read
    at ``bybit_as_of``), Bybit's ``reservations`` and, with ``okx_as_of``, a flat 5,000 USD OKX
    account read then (``limits``: the case's limit set, the default one without)."""
    spec = family_spec(coin, CRYPTO)
    other = "ETH" if coin == "BTC" else "BTC"
    intent, inputs, limits, state, derived, policy = family_case(
        spec,
        price=PRICE,
        notional=D(2_500) if coin == "BTC" else D(100),
        extra_specs=(BYBIT_BTC, BYBIT_ETH),
        prices={other: PRICE},
        positions=own,
        limits=limits,
    )
    intent = TradeIntent.model_validate({**intent.model_dump(mode="json"), "leverage_request": 5})
    bybit = make_account(
        venue_id=BYBIT,
        as_of_utc_ns=bybit_as_of,
        pools=(
            make_pool(
                venue=LINEAR,
                wallet_balance=BYBIT_EQUITY,
                margin_balance=BYBIT_EQUITY,
                available_balance=BYBIT_EQUITY,
            ),
        ),
        positions=held,
        working_entries=working,
    )
    accounts = [*inputs.accounts, bybit]
    if okx_as_of is not None:
        accounts.append(
            make_account(
                venue_id=OKX,
                as_of_utc_ns=okx_as_of,
                pools=(
                    make_pool(
                        venue=ContractVenue.OKX_SWAP,
                        wallet_balance=OKX_EQUITY,
                        margin_balance=OKX_EQUITY,
                        available_balance=OKX_EQUITY,
                    ),
                ),
            )
        )
    operating = (
        inputs.venue_operating[0].model_copy(
            update={"withdrawal_permission_detected": binance_permission}
        ),
        make_venue_operating(venue_id=BYBIT, withdrawal_permission_detected=bybit_permission),
        *(() if okx_as_of is None else (make_venue_operating(venue_id=OKX),)),
    )
    inputs = inputs.model_copy(
        update={
            "accounts": tuple(accounts),
            "venue_operating": operating,
            "reservations": reservations,
        }
    ).canonical_snapshot()
    return intent, inputs, limits, state, derived, policy


def slot(case: FamilyCase, venue: VenueId | None, equity: Decimal) -> RiskState:
    """A fresh state slot of the case's book: of ``venue``, or the AGGREGATE slot (None)."""
    return RiskState.start(
        book=case[0].book,
        scope=RiskScope.aggregate() if venue is None else RiskScope.of_venue(venue),
        equity=equity,
        durable=False,
        now_ns=NOW_UTC_NS,
    )


def agg_policy(**changes: Any) -> AggregatePolicy:
    """The plan's defaults: one bet per coin, the coin lock, every switch ON."""
    fields: dict[str, Any] = {
        "one_venue_per_underlying": True,
        "lock_scope": LockScope.UNDERLYING,
        "trading_enabled": dict.fromkeys(VenueId, True),
    }
    fields.update(changes)
    return AggregatePolicy(**fields)


def scope(case: FamilyCase, **changes: Any) -> AggregateContext:
    """The AGGREGATE scope of ``case``: every venue with an account connected, the case's own
    Binance slot, a fresh slot of each other venue and of AGGREGATE, then ``changes``."""
    venues = tuple(account.venue_id for account in case[1].accounts)
    states = (
        case[3],
        *(slot(case, venue, D(1_000)) for venue in venues if venue is not BINANCE),
        slot(case, None, D(11_000)),
    )
    fields: dict[str, Any] = {"policy": agg_policy(), "venues": venues, "states": states}
    fields.update(changes)
    return AggregateContext(**fields)


def with_slot(context: AggregateContext, state: RiskState) -> AggregateContext:
    """``context`` with ``state`` in place of the slot of its scope."""
    kept = tuple(item for item in context.states if item.scope != state.scope)
    return context.with_states((*kept, state))


def judged(case: FamilyCase, context: AggregateContext | None) -> GateAnswer:
    return evaluate(*case, aggregate=context)


def codes(answer: GateAnswer) -> tuple[RiskCode, ...]:
    return answer.verdict.reason_codes


def verified(case: FamilyCase, answer: GateAnswer, context: AggregateContext | None) -> bool:
    return verify_approval(*case, answer, aggregate=context)


# --- decide = min over both layers, at the exact boundary --------------------------------------


def _aggregate_room(short: Decimal) -> Fraction:
    """The largest BTC quantity the AGGREGATE layer allows beside a Bybit ETH short of ``short``,
    on E_agg = 10,000 + 1,000: the family-risk and open-risk caps (1 USD of risk per unit, the
    short risks 10 x ``short`` USD) and the gross cap (100 USD a unit, the short is 100 x
    ``short``), each floored to the step. Every other AGGREGATE cap is looser in these cases."""
    equity = BINANCE_EQUITY + Fraction(BYBIT_EQUITY)
    family = _limit("family.crypto_perpetual.max_risk_fraction")
    risk = Fraction(short) * (Fraction(SHORT_STOP) - Fraction(PRICE))
    rooms = (
        family * equity - risk,
        _limit("max_open_risk_fraction") * equity - risk,
        (_limit("max_gross_exposure_fraction") * equity - 100 * Fraction(short)) / 100,
    )
    return min((room // STEP) * STEP for room in rooms)


@pytest.mark.parametrize("short", [TIE_SHORT, TIGHTER_SHORT], ids=["tie", "tighter"])
def test_decide_is_the_minimum_of_both_layers_at_the_exact_boundary(short: Decimal) -> None:
    case = world(held=(eth_short(short),))
    alone = judged(case, None)
    assert alone.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert alone.verdict.binding_constraint is RiskCode.LIMIT_STRESS_LOSS
    assert alone.verdict.binding_scope is ScopeKind.VENUE
    venue_q = Fraction(alone.verdict.approved_quantity or 0)
    room = _aggregate_room(short)
    assert room == (venue_q if short == TIE_SHORT else venue_q - STEP)
    context = scope(case)
    answer = judged(case, context)
    verdict = answer.verdict
    assert verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert Fraction(verdict.approved_quantity or 0) == min(venue_q, room)
    if room < venue_q:
        # one step tighter: the AGGREGATE layer binds, the first of its caps in the cap order
        assert verdict.binding_scope is ScopeKind.AGGREGATE
        assert verdict.binding_constraint is RiskCode.LIMIT_FAMILY
        assert codes(answer) == (RiskCode.SIZE_CLIPPED, RiskCode.LIMIT_FAMILY)
    else:
        # the tie names the VENUE layer and its own cap
        assert verdict.binding_scope is ScopeKind.VENUE
        assert verdict.binding_constraint is RiskCode.LIMIT_STRESS_LOSS
    layers = {use.binding_scope for use in verdict.utilization}
    assert layers == {ScopeKind.VENUE, ScopeKind.AGGREGATE}
    venue_rows = [use for use in verdict.utilization if use.binding_scope is ScopeKind.VENUE]
    if room >= venue_q:
        # the same quantity: the VENUE rows are the venue's own answer's rows
        assert venue_rows == list(alone.verdict.utilization)
    family = next(
        use
        for use in verdict.utilization
        if use.binding_scope is ScopeKind.AGGREGATE and use.code is RiskCode.LIMIT_FAMILY
    )
    equity = BINANCE_EQUITY + Fraction(BYBIT_EQUITY)
    limit = _limit("family.crypto_perpetual.max_risk_fraction")
    assert Fraction(family.limit) == limit * equity
    # The caps of one instrument or one margin pool are the venue's alone (plan 4.4: margin
    # cannot move between venues): no AGGREGATE position-notional, position-stress or pool row;
    # its one stress row is the total-stress cap on E_agg.
    whole = [use for use in verdict.utilization if use.binding_scope is ScopeKind.AGGREGATE]
    assert not {RiskCode.LIMIT_POSITION_NOTIONAL, RiskCode.INSUFFICIENT_MARGIN} & {
        use.code for use in whole
    }
    stress = [Fraction(use.limit) for use in whole if use.code is RiskCode.LIMIT_STRESS_LOSS]
    assert stress == [_limit("max_stress_loss_fraction") * equity]
    risk = Fraction(short) * (Fraction(SHORT_STOP) - Fraction(PRICE))
    assert Fraction(family.used) == risk + Fraction(verdict.approved_quantity or 0)
    assert 0 <= Fraction(family.headroom_after) < STEP
    assert verified(case, answer, context)
    # The verdict names its AGGREGATE facts: checked without them, or on others, it fails.
    assert not verified(case, answer, None)
    assert not verified(
        case, answer, scope(case, policy=agg_policy(one_venue_per_underlying=False))
    )
    assert verdict.policy_hash == decision_policy_hash(case[5], context)


def _gap(case: FamilyCase, gap: str) -> FamilyCase:
    """``case`` with the safe box's gap headroom at ``gap`` USD (a fence of the venue)."""
    policy = case[5]
    assert type(policy.guard) is GuardFacts
    facts = policy.guard.venues[BINANCE]
    return (
        *case[:5],
        replace(
            policy,
            guard=replace(
                policy.guard,
                venues={**policy.guard.venues, BINANCE: replace(facts, headroom_gap_usd=D(gap))},
            ),
        ),
    )


def test_a_venue_fence_below_the_aggregate_cap_names_the_venue_layer() -> None:
    """The AGGREGATE family-risk cap one step tighter than the VENUE caps (the tighter short)
    bounds the search, and the safe box's gap headroom (300 USD) then cuts the size further: the
    clip is the venue's fence (RISK.CEILING_HEADROOM) and the verdict names the VENUE layer.
    With no gap headroom the refusal names the VENUE layer too; without a scope a refusal names
    no layer (the P4 verdict, byte for byte)."""
    case = _gap(world(held=(eth_short(TIGHTER_SHORT),)), "300")
    context = scope(case)
    answer = judged(case, context)
    verdict = answer.verdict
    assert verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert 0 < Fraction(verdict.approved_quantity or 0) < _aggregate_room(TIGHTER_SHORT)
    assert verdict.binding_constraint is RiskCode.CEILING_HEADROOM
    assert verdict.binding_scope is ScopeKind.VENUE
    assert verified(case, answer, context)
    closed = _gap(world(held=(eth_short(TIGHTER_SHORT),)), "0")
    refused = judged(closed, scope(closed))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.CEILING_HEADROOM,)
    assert refused.verdict.binding_scope is ScopeKind.VENUE
    plain = judged(closed, None)
    assert codes(plain) == (RiskCode.CEILING_HEADROOM,)
    assert plain.verdict.binding_scope is None


def test_the_policy_hash_names_the_scope_as_the_verifier_reads_it() -> None:
    case = world(held=(eth_short(TIE_SHORT),))
    context = scope(case)
    policy = case[5]
    expected = content_hash({"policy_hash": policy.policy_hash, "aggregate": context.content_hash})
    assert decision_policy_hash(policy, context) == expected
    assert decision_policy_hash(policy, None) == policy.policy_hash
    assert context.content_hash == content_hash(context.to_record())


def test_without_a_scope_a_two_venue_case_is_the_venue_layer_alone() -> None:
    """No context, no AGGREGATE layer: the P4 answer of the venue (byte for byte), whatever the
    other venues hold; decide is evaluate."""
    case = world(held=(btc_long(D(1)), eth_short(TIE_SHORT + 5)))
    answer = judged(case, None)
    assert answer == evaluate(*case) == decide(*case)
    assert answer.verdict.decision in APPROVED
    assert {use.binding_scope for use in answer.verdict.utilization} == {ScopeKind.VENUE}
    assert verified(case, answer, None)


# --- rule MV-0 and the one-bet rule ------------------------------------------------------------


BTC_ON_BYBIT: Final = ("position", "working-entry", "reservation")
"""Each kind of bet on BTC that Bybit can hold (rule C8 names positions, entries and
reservations)."""


def bybit_btc(kind: str) -> dict[str, Any]:
    """The ``world`` facts of Bybit holding BTC as ``kind``."""
    if kind == "position":
        return {"held": (btc_long(D(1)),)}
    if kind == "working-entry":
        return {"working": (btc_entry_on_bybit(),)}
    return {"reservations": (btc_reservation_on_bybit(),)}


@pytest.mark.parametrize("kind", BTC_ON_BYBIT)
@pytest.mark.parametrize("as_of", [NOW_UTC_NS, STALE_UTC_NS], ids=["fresh", "stale"])
def test_btc_held_on_bybit_refuses_btc_on_binance_and_allows_eth(as_of: int, kind: str) -> None:
    """The golden of the plan at decide: one venue (fresh, or stale: it still holds BTC at its
    last reconciled snapshot) holding BTC as a position, a resting entry or a reservation
    refuses BTC on Binance (RISK.UNDERLYING_HELD_ON_OTHER_VENUE) and allows ETH; without the
    scope, or with the key off, the BTC entry is approved."""
    held = bybit_btc(kind)
    btc = world(bybit_as_of=as_of, **held)
    assert judged(btc, None).verdict.decision in APPROVED
    refused = judged(btc, scope(btc))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    assert refused.approval is None
    allowed = scope(btc, policy=agg_policy(one_venue_per_underlying=False))
    assert judged(btc, allowed).verdict.decision in APPROVED
    eth = world("ETH", bybit_as_of=as_of, **held)
    approved = judged(eth, scope(eth))
    assert approved.verdict.decision in APPROVED
    assert verified(eth, approved, scope(eth))


@pytest.mark.parametrize("flaw", ["stale", "unreconciled"])
def test_a_stale_venue_adds_no_equity_to_the_aggregate_caps(flaw: str) -> None:
    """A flat OKX account of 5,000 USD read now raises E_agg so far that the VENUE cap binds;
    the same account read a minute ago, or not reconciled, adds nothing (rule MV-0), so the
    AGGREGATE cap binds at the oracle's room on 10,000 + 1,000."""
    short = TIGHTER_SHORT
    fresh = world(held=(eth_short(short),), okx_as_of=NOW_UTC_NS)
    if flaw == "stale":
        stale = world(held=(eth_short(short),), okx_as_of=STALE_UTC_NS)
    else:
        accounts = fresh[1].accounts
        okx = accounts[2].model_copy(update={"reconciled": False})
        inputs = fresh[1].model_copy(update={"accounts": (*accounts[:2], okx)})
        stale = (fresh[0], inputs, *fresh[2:])
    venue_q = Fraction(judged(fresh, None).verdict.approved_quantity or 0)
    both = judged(fresh, scope(fresh)).verdict
    assert both.binding_scope is ScopeKind.VENUE
    assert Fraction(both.approved_quantity or 0) == venue_q
    alone = judged(stale, scope(stale))
    assert alone.verdict.binding_scope is ScopeKind.AGGREGATE
    assert Fraction(alone.verdict.approved_quantity or 0) == _aggregate_room(short) < venue_q
    assert verified(stale, alone, scope(stale))


SMALL_SHORT: Final = D(5)
"""A Bybit ETH short whose stop risks 50 USD but whose stress move is 500 x 0.3 = 150 USD: the
whole AGGREGATE family-risk cap on 10,000 when its stop cannot be verified (rule MV-0)."""


def eth_entry_short(quantity: Decimal) -> WorkingEntry:
    """A resting Bybit ETH short entry from 100, its stop at 110 (10 USD of risk per ETH)."""
    return make_working_entry(
        symbol="ETHUSDT",
        venue=LINEAR,
        direction=SHORT,
        quantity=quantity,
        price=PRICE,
        stop_price=SHORT_STOP,
    )


def small_short(kind: str) -> dict[str, Any]:
    """The ``world`` facts of Bybit holding ``SMALL_SHORT`` ETH as a position or an entry."""
    if kind == "position":
        return {"held": (eth_short(SMALL_SHORT),)}
    return {"working": (eth_entry_short(SMALL_SHORT),)}


@pytest.mark.parametrize("kind", ["position", "working-entry"])
def test_a_stale_venue_counts_what_it_holds_at_no_less_than_its_stress_move(kind: str) -> None:
    """A Bybit ETH short (a position or a resting entry) read a minute ago: its equity adds
    nothing and its stop cannot be verified, so its risk is |N| x s (500 x 0.3 = 150), the whole
    AGGREGATE family-risk cap on 10,000: the Binance entry is refused. Read now, its stop risk
    (50) leaves the room the VENUE layer uses, and on its stop risk alone (150 - 50) a stale one
    would too."""
    fresh = world(**small_short(kind))
    stale = world(bybit_as_of=STALE_UTC_NS, **small_short(kind))
    venue = judged(fresh, None).verdict
    both = judged(fresh, scope(fresh)).verdict
    assert both.binding_scope is ScopeKind.VENUE
    assert both.approved_quantity == venue.approved_quantity
    family = _limit("family.crypto_perpetual.max_risk_fraction")
    floor = Fraction(SMALL_SHORT) * Fraction(PRICE) * Fraction(D("0.3"))
    stop_risk = Fraction(SMALL_SHORT) * (Fraction(SHORT_STOP) - Fraction(PRICE))
    assert family * BINANCE_EQUITY - floor == 0 < family * BINANCE_EQUITY - stop_risk
    refused = judged(stale, scope(stale))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert refused.verdict.reason_codes == (RiskCode.LIMIT_FAMILY,)
    # The refusal names the layer whose cap had no room (the code alone is the venue's too).
    assert refused.verdict.binding_scope is ScopeKind.AGGREGATE


def live_world(coin: str, bybit: VenueStateName, **changes: Any) -> FamilyCase:
    """``world(coin, **changes)`` on the LIVE book (as test_engine_execution_caps builds a FULL
    LIVE stage on a flat 10,000 USD account): his consent and the venue authorization on the
    ceiling set, the signed bracket tables, a quiet safe-box guard of Binance, Binance ACTIVE and
    Bybit's activation state ``bybit``, every fact read now."""
    limits = make_limits(status=LimitSetStatus.LIVE_CONFIRMED)
    intent, inputs, limits, state, derived, policy = world(coin, limits=limits, **changes)
    intent = TradeIntent.model_validate({**intent.model_dump(mode="json"), "book": "LIVE"})
    state = RiskState.start(
        book=RiskBook.LIVE, scope=state.scope, equity=D(10_000), durable=False, now_ns=NOW_UTC_NS
    )
    tables = tuple(
        table.model_copy(update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": NOW_UTC_NS})
        for table in inputs.brackets
    )
    own = next(table for table in tables if table.key == intent.instrument_key)
    assert policy.guard_leverage is not None
    assert policy.ceiling is not None
    ceiling = policy.ceiling.sha256
    facts = replace(
        decode(VenueGuardFacts, wire.encode(samples.venue_guard_facts(quiet=True))),
        equity_guard_usd=D(10_000),
        day_start_equity_usd=D(10_000),
        hwm_nav=D(1),
        nav_units=D(10_000),
        headroom_daily_usd=D(1_000),
        headroom_drawdown_usd=D(1_500),
        headroom_fast_usd=D(200),
        funding_reserve_usd=D(0),
        permission_read_at_ns=NOW_UTC_NS,
        state_age_ms=0,
    )
    guard = replace(
        decode(GuardFacts, wire.encode(samples.guard_facts())),
        venues={BINANCE: facts},
        headroom_total_usd=D(4_000),
        headroom_fast_total_usd=D(200),
        open_count=0,
        human_resumes=(),
        registered_authorities={},
        gap_exposure_usd=D(0),
        headroom_gap_usd=D(4_000),
        release_suspect=None,
        ceiling_set_sha256=ceiling,
        consent_id=LVA_ID,
        facts_seq=1,
        as_of_ns=NOW_UTC_NS,
    )
    policy = replace(
        policy,
        live_stage=LiveStage.FULL,
        reference_equity=D(10_000),
        guard=guard,
        guard_origin=GuardOrigin(
            book=RiskBook.LIVE,
            source=GuardSource.SBOX_CLIENT,
            virtual_account_hash=None,
            canary_source=CanarySource.SBOX_LAST,
            canary_other_venues=None,
        ),
        guard_leverage=policy.guard_leverage.model_copy(
            update={"bracket_sha256": canonical_sha256(own.model_dump())}
        ),
    )
    binance, *others = inputs.venue_operating
    inputs = inputs.model_copy(
        update={
            "book": RiskBook.LIVE,
            "brackets": tables,
            "venue_operating": (binance.model_copy(update={"live_lock_passed": True}), *others),
            "live_authorization": LiveAuthorization(
                confirmation_id=LVA_ID,
                limit_set_hash=ceiling,
                stage=LiveStage.FULL,
                confirmed_utc_ns=NOW_UTC_NS,
            ),
            "venue_authorizations": (make_vau(limit_set_hash=ceiling),),
            "venue_activations": tuple(
                VenueActivationFacts(venue_id=venue, state=state, as_of_utc_ns=NOW_UTC_NS)
                for venue, state in ((BINANCE, VenueStateName.ACTIVE), (BYBIT, bybit))
            ),
        }
    ).canonical_snapshot()
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize("bybit", [VenueStateName.ACTIVE, VenueStateName.UNKNOWN])
def test_one_unknown_venue_holding_btc_refuses_btc_everywhere_and_allows_eth(
    bybit: VenueStateName,
) -> None:
    """The plan's golden on a LIVE book (rule MV-0): Bybit's activation state UNKNOWN makes it
    stale, so its 1,000 USD add nothing to E_agg (the ETH entry's AGGREGATE family-risk cap is
    1.5 percent of 10,000, not of 11,000) while the BTC it holds still counts: BTC on Binance is
    refused, ETH approved, in L0 and in the verifier. ACTIVE is the control (11,000)."""
    btc = live_world("BTC", bybit, held=(btc_long(D(1)),))
    assert judged(btc, None).verdict.decision in APPROVED
    refused = judged(btc, scope(btc))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    eth = live_world("ETH", bybit, held=(btc_long(D(1)),))
    context = scope(eth)
    approved = judged(eth, context)
    assert approved.verdict.decision in APPROVED
    family = next(
        use
        for use in approved.verdict.utilization
        if use.binding_scope is ScopeKind.AGGREGATE and use.code is RiskCode.LIMIT_FAMILY
    )
    equity = BINANCE_EQUITY + (0 if bybit is VenueStateName.UNKNOWN else Fraction(BYBIT_EQUITY))
    assert Fraction(family.limit) == _limit("family.crypto_perpetual.max_risk_fraction") * equity
    assert verified(eth, approved, context)


def test_the_verifier_counts_no_equity_of_a_live_venue_whose_state_is_unknown() -> None:
    """The LIVE BTC entry beside an ACTIVE Bybit holding the tie short is approved at the
    VENUE layer's quantity on 11,000; re-sealed to the same facts with Bybit's state UNKNOWN,
    its equity no longer pays for that room and its unverifiable stop is |N| x s: the verifier
    refuses it, and L0 refuses the same facts."""
    active = live_world("BTC", VenueStateName.ACTIVE, held=(eth_short(TIE_SHORT),))
    context = scope(active)
    answer = judged(active, context)
    assert answer.verdict.decision in APPROVED
    assert verified(active, rebound(active, answer, context, active[1]), context)
    unknown = live_world("BTC", VenueStateName.UNKNOWN, held=(eth_short(TIE_SHORT),))
    assert not verified(unknown, rebound(active, answer, context, unknown[1]), context)
    refused = judged(unknown, scope(unknown))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.LIMIT_FAMILY,)


def test_another_venues_reservation_counts_in_the_aggregate_layer() -> None:
    """A dispatched Bybit reservation of the tighter short holds the AGGREGATE room as the short
    itself does; the VENUE layer of Binance never counts it."""
    short = TIGHTER_SHORT
    reservation = make_reservation(
        symbol="ETHUSDT",
        venue=LINEAR,
        direction=SHORT,
        quantity=short,
        entry_price=PRICE,
        stop_price=SHORT_STOP,
        margin=short * PRICE / 2,
        dispatched=True,
        trade_ref=None,
    )
    case = world(reservations=(reservation,))
    venue_q = Fraction(judged(case, None).verdict.approved_quantity or 0)
    answer = judged(case, scope(case))
    assert answer.verdict.binding_scope is ScopeKind.AGGREGATE
    assert Fraction(answer.verdict.approved_quantity or 0) == _aggregate_room(short) < venue_q
    assert verified(case, answer, scope(case))


def test_an_unread_connected_venue_holds_what_is_unknown() -> None:
    """A connected venue without an account in the inputs (its state slot and its operating row
    known): what it holds is unknown, so the entry is refused NTC.VENUE_STATE_UNKNOWN (never
    sized as if it were flat)."""
    plain = world()
    rows = (*plain[1].venue_operating, make_venue_operating(venue_id=OKX))
    case = (plain[0], plain[1].model_copy(update={"venue_operating": rows}), *plain[2:])
    context = scope(case, venues=(BINANCE, BYBIT, OKX))
    context = context.with_states((*context.states, slot(case, OKX, OKX_EQUITY)))
    answer = judged(case, context)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert codes(answer) == (RiskCode.VENUE_STATE_UNKNOWN,)


# --- each exchange stops alone (AMENDMENT 7) ---------------------------------------------------


def _observed(
    state: RiskState,
    equity: Decimal,
    *,
    realized: Decimal | None = None,
) -> RiskState:
    results: tuple[RealizedResult, ...] = ()
    if realized is not None:
        assert state.scope.venue is not None
        results = (
            RealizedResult(
                event_id="actual-close-result",
                book=state.book,
                venue=state.scope.venue,
                at_ns=NOW_UTC_NS,
                pnl_net=realized,
            ),
        )
    return evaluate_trips(
        state,
        RiskObservation(now_ns=NOW_UTC_NS, equity=equity, realized_results=results),
        RiskPolicy(),
    ).state


def test_a_venue_latch_at_its_exact_boundary_leaves_the_other_venue_approved() -> None:
    """Bybit realizes exactly its daily limit: its daily latch and its loss
    trips engage on its own slot, scoped to Bybit alone, and the Binance entry keeps its whole
    answer (each exchange stops alone)."""
    case = world()
    context = scope(case)
    bybit = slot(case, BYBIT, D(1_000))
    loss = D(1_000) * bybit.working.daily_loss
    tripped = _observed(bybit, D(1_000) - loss, realized=-loss)
    assert tripped.day.latched
    assert tripped.trips
    assert {trip.scope for trip in tripped.trips} == {RiskScope.of_venue(BYBIT)}
    assert {trip.kind for trip in tripped.trips} >= {TripKind.DAILY_LOSS}
    clean = judged(case, context)
    latched_context = with_slot(context, tripped)
    answer = judged(case, latched_context)
    assert answer.verdict.decision in APPROVED
    size_fields = ("decision", "approved_quantity", "binding_constraint", "utilization")
    assert all(
        getattr(answer.verdict, name) == getattr(clean.verdict, name) for name in size_fields
    )
    assert verified(case, answer, latched_context)
    # The same latch on the Binance slot stops Binance (the venue layer's own state).
    own_loss = D(10_000) * case[3].working.daily_loss
    own = _observed(case[3], D(10_000) - own_loss, realized=-own_loss)
    assert own.day.latched
    stopped = judged((*case[:3], own, *case[4:]), with_slot(context, own))
    assert stopped.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIMIT_DAILY_LOSS in codes(stopped)


@pytest.mark.parametrize("cents", [0, 1], ids=["at-the-boundary", "one-cent-above"])
def test_an_aggregate_money_summary_has_no_total_loss_stop_authority(
    cents: int,
) -> None:
    """A summed valuation alone cannot trip any venue's independent total-loss stop."""
    case = world()
    context = scope(case)
    whole = slot(case, None, D(11_000))
    total = Fraction(RiskPolicy().total_loss_fraction)
    boundary = Fraction(11_000) * (1 - total)
    marked = _observed(whole, D(boundary.numerator) / D(boundary.denominator) + D(cents) / 100)
    answer = judged(case, with_slot(context, marked))
    assert not marked.trips
    assert answer.verdict.decision in APPROVED
    assert verified(case, answer, with_slot(context, marked))


@pytest.mark.parametrize(
    ("kind", "stops"),
    [
        (TripKind.WITHDRAWALS_ENABLED, True),
        (TripKind.USER_STOP, True),
        (TripKind.DATA_OUTAGE, False),
        (TripKind.EXCHANGE_FAULT, False),
    ],
)
def test_a_trip_on_another_venues_slot_stops_binance_only_when_its_scope_covers_it(
    kind: TripKind, stops: bool
) -> None:
    """A HUMAN-only stop engaged on the Bybit slot is AGGREGATE-scoped and stops every venue; a
    Bybit outage or exchange fault is scoped to Bybit and leaves Binance approved."""
    case = world()
    context = scope(case)
    observation = RiskObservation(
        now_ns=NOW_UTC_NS,
        equity=D(1_000),
        active_conditions=(kind,),
    )
    tripped = evaluate_trips(slot(case, BYBIT, D(1_000)), observation, RiskPolicy()).state
    trip = tripped.trip(kind, TripSource.ENGINE)
    assert trip is not None
    assert (trip.scope == RiskScope.aggregate()) is stops
    answer = judged(case, with_slot(context, tripped))
    if stops:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert codes(answer) == (RiskCode.KILL_SWITCH_ACTIVE,)
    else:
        assert answer.verdict.decision in APPROVED
        assert verified(case, answer, with_slot(context, tripped))


@pytest.mark.parametrize("broken", ["missing", "unrestored"])
@pytest.mark.parametrize("venue", [None, BYBIT], ids=["aggregate-slot", "bybit-slot"])
def test_a_missing_or_unrestored_slot_of_the_scope_refuses_the_entry(
    venue: VenueId | None, broken: str
) -> None:
    """Every slot whose stops may cover Binance must be known: the AGGREGATE slot and each
    connected venue's (a HUMAN-only stop engaged on Bybit is AGGREGATE-scoped but kept on
    Bybit's slot). A missing slot, or a durable one not restored yet, holds stops that are
    unknown: the entry is refused RISK.STATE_NOT_RESTORED in L0, and the clean approval
    re-sealed to that scope is refused by the verifier."""
    case = world()
    context = scope(case)
    clean = judged(case, context)
    assert clean.verdict.decision in APPROVED
    gone = RiskScope.aggregate() if venue is None else RiskScope.of_venue(venue)
    if broken == "missing":
        bad = context.with_states(tuple(item for item in context.states if item.scope != gone))
    else:
        unrestored = RiskState.start(
            book=case[0].book, scope=gone, equity=D(1_000), durable=True, now_ns=NOW_UTC_NS
        )
        assert unrestored.status is StateStatus.UNRESTORED
        bad = with_slot(context, unrestored)
    answer = judged(case, bad)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert codes(answer) == (RiskCode.STATE_NOT_RESTORED,)
    assert verified(case, rebound(case, clean, context, case[1]), context)
    assert not verified(case, rebound(case, clean, bad, case[1]), bad)


# --- rule C26, his switch, the manual lock and the FAST budget ---------------------------------


def test_a_withdraw_permission_on_another_venue_pauses_entries_until_his_tap() -> None:
    case = world(bybit_permission=True)
    paused = judged(case, scope(case))
    assert paused.verdict.decision is VerdictDecision.REJECTED
    assert codes(paused) == (RiskCode.WITHDRAWAL_PERMISSION_DETECTED,)
    # P4 without the scope: any venue's permission refuses, as before.
    assert codes(judged(case, None)) == (RiskCode.WITHDRAWAL_PERMISSION_DETECTED,)
    cleared = scope(case, pause_cleared=(BYBIT,))
    answer = judged(case, cleared)
    assert answer.verdict.decision in APPROVED
    assert verified(case, answer, cleared)
    assert not verified(case, answer, scope(case))
    # The venue itself stays refused, whatever he cleared.
    own = world(binance_permission=True)
    for context in (scope(own), scope(own, pause_cleared=(BINANCE,))):
        refused = judged(own, context)
        assert refused.verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.WITHDRAWAL_PERMISSION_DETECTED in codes(refused)


@pytest.mark.parametrize(
    ("fact", "code"),
    [
        ("permission-unknown", RiskCode.WITHDRAWAL_PERMISSION_DETECTED),
        ("row-missing", RiskCode.VENUE_STATE_UNKNOWN),
        ("row-stale", RiskCode.VENUE_STATE_UNKNOWN),
    ],
    ids=["permission-unknown", "row-missing", "row-stale"],
)
def test_an_unknown_withdraw_permission_on_another_venue_pauses_entries_until_his_tap(
    fact: str, code: RiskCode
) -> None:
    """Unknown only shrinks (rule MV-0) and C26 pauses on a permission that is not known OFF:
    Bybit's permission unknown (None reads as failing, as on the venue itself), its operating
    row missing, or older than the operating age by one nanosecond, pauses the Binance entry in
    L0 and in the verifier, until his tap clears Bybit; without the scope P4 ignores Bybit's
    row."""
    case = world()
    clean = judged(case, scope(case))
    assert clean.verdict.decision in APPROVED
    binance, bybit = case[1].venue_operating
    if fact == "permission-unknown":
        rows: tuple[VenueOperatingFacts, ...] = (
            binance,
            bybit.model_copy(update={"withdrawal_permission_detected": None}),
        )
    elif fact == "row-missing":
        rows = (binance,)
    else:
        age = case[5].gate_policy.operating_max_age_ns if case[5].gate_policy else None
        assert age is not None
        rows = (binance, bybit.model_copy(update={"as_of_utc_ns": NOW_UTC_NS - age - 1}))
    inputs = case[1].model_copy(update={"venue_operating": rows})
    unknown = (case[0], inputs, *case[2:])
    assert judged(unknown, None).verdict.decision in APPROVED
    paused = judged(unknown, scope(unknown))
    assert paused.verdict.decision is VerdictDecision.REJECTED
    assert codes(paused) == (code,)
    assert not verified(unknown, rebound(case, clean, scope(case), inputs), scope(case))
    cleared = scope(unknown, pause_cleared=(BYBIT,))
    answer = judged(unknown, cleared)
    assert answer.verdict.decision in APPROVED
    assert verified(unknown, answer, cleared)


def test_his_switch_stops_new_entries_on_its_own_venue_only() -> None:
    case = world()
    off = dict.fromkeys(VenueId, True)
    off[BINANCE] = False
    refused = judged(case, scope(case, policy=agg_policy(trading_enabled=off)))
    assert codes(refused) == (RiskCode.VENUE_NOT_ACTIVE,)
    other = dict.fromkeys(VenueId, True)
    other[BYBIT] = False
    context = scope(case, policy=agg_policy(trading_enabled=other))
    answer = judged(case, context)
    assert answer.verdict.decision in APPROVED
    assert verified(case, answer, context)


def _ai(case: FamilyCase) -> FamilyCase:
    """``case``'s entry as an AI intent under a registered brain PLAN."""
    intent, inputs, limits, state, derived, policy = case
    document = intent.model_dump(mode="json") | {
        "origin": "AI",
        "authority_ref": DECISION_ID,
        "authority_kind": "PLAN",
        "authority_valid_until_utc_ns": VALID_UNTIL,
        "authority_scope": {
            "symbols": [intent.reference_symbol],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": [LONG.value],
        },
    }
    changed = TradeIntent.model_validate(document)
    assert policy.guard is not None
    guard = replace(policy.guard, registered_authorities={DECISION_ID: registered_for(changed)})
    return changed, inputs, limits, state, derived, replace(policy, guard=guard)


@pytest.mark.parametrize("lock", list(LockScope))
def test_his_manual_trade_locks_the_coin_on_every_venue_for_the_program(lock: LockScope) -> None:
    case = world()
    ai = _ai(case)
    free = scope(ai, policy=agg_policy(lock_scope=lock))
    assert judged(ai, free).verdict.decision in APPROVED
    bybit_btc = CoinHolding(BYBIT_BTC.key, "BTC")
    locked = scope(ai, policy=agg_policy(lock_scope=lock), manual=(bybit_btc,))
    answer = judged(ai, locked)
    if lock is LockScope.UNDERLYING:
        assert codes(answer) == (RiskCode.POSITION_CONFLICT,)
    else:
        # the SYMBOL scope locks his own instrument only
        assert answer.verdict.decision in APPROVED
        assert verified(ai, answer, locked)
    own = CoinHolding(ai[0].instrument_key, "BTC")
    symbol = scope(ai, policy=agg_policy(lock_scope=lock), manual=(own,))
    assert codes(judged(ai, symbol)) == (RiskCode.POSITION_CONFLICT,)
    # His own MANUAL order is never locked by his manual trades.
    assert judged(case, scope(case, manual=(own, bybit_btc))).verdict.decision in APPROVED


def _fast(case: FamilyCase) -> FamilyCase:
    return (*case[:5], replace(case[5], fast=True))


def test_a_fast_entry_needs_its_own_concurrent_room_without_foreign_financial_stops() -> None:
    case = _fast(world())
    unknown = judged(case, scope(case))
    assert codes(unknown) == (RiskCode.CALC_FAILURE,)
    full = FastBudget(
        max_trades=2,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(11_000),
        uses=(FastUse(venue=BYBIT, trades=2, day_loss_usd=D(0)),),
    )
    foreign = scope(case, fast=full)
    answer = judged(case, foreign)
    assert answer.verdict.decision in APPROVED
    assert verified(case, answer, foreign)
    own_full = replace(full, uses=(FastUse(venue=BINANCE, trades=2, day_loss_usd=D(0)),))
    assert codes(judged(case, scope(case, fast=own_full))) == (
        RiskCode("RISK.LIMIT_OPEN_POSITIONS"),
    )
    lost = replace(full, uses=(FastUse(venue=BYBIT, trades=1, day_loss_usd=D(220)),))
    foreign_loss = scope(case, fast=lost)
    answer = judged(case, foreign_loss)
    assert answer.verdict.decision in APPROVED
    assert verified(case, answer, foreign_loss)
    room = replace(full, uses=(FastUse(venue=BYBIT, trades=1, day_loss_usd=D("219.99")),))
    context = scope(case, fast=room)
    answer = judged(case, context)
    assert answer.verdict.decision in APPROVED
    assert verified(case, answer, context)


# --- INV-20 and the minimum query --------------------------------------------------------------


def test_a_reduction_is_never_refused_by_the_aggregate_layer() -> None:
    """A CLOSE of the held Binance BTC long under a scope that refuses every entry (all switches
    OFF, a HUMAN-only stop, an unread venue, a withdraw permission, BTC held on Bybit) is
    approved exactly as without it."""
    held = make_position(
        symbol="BTCUSDT", quantity=D(1), entry_price=PRICE, stop_price=D(99), leverage=1,
        isolated_wallet=PRICE, liquidation_price=D(1),
    )  # fmt: skip
    case = world(held=(btc_long(D(1)),), bybit_permission=True)
    account = case[1].accounts[0].model_copy(update={"positions": (held,)})
    inputs = case[1].model_copy(update={"accounts": (account, *case[1].accounts[1:])})
    close = protective("CLOSE", trade_ref=TRADE_ID, book=case[0].book.value)
    stop = evaluate_trips(
        slot(case, BYBIT, D(1_000)),
        RiskObservation(
            now_ns=NOW_UTC_NS, equity=D(1_000), active_conditions=(TripKind.USER_STOP,)
        ),
        RiskPolicy(),
    ).state
    hostile = with_slot(
        scope(
            case,
            policy=agg_policy(trading_enabled=dict.fromkeys(VenueId, False)),
            venues=(BINANCE, BYBIT, OKX),
        ),
        stop,
    )
    plain = evaluate(close, inputs, *case[2:])
    answer = evaluate(close, inputs, *case[2:], aggregate=hostile)
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer == plain


def test_the_minimum_query_must_fit_the_aggregate_layer() -> None:
    held = (btc_long(D(1)),)
    case = world(held=held)
    assert evaluate_minimum(*case).verdict.decision in APPROVED
    refused = evaluate_minimum(*case, aggregate=scope(case))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    eth = world("ETH", held=held)
    answer = evaluate_minimum(*eth, aggregate=scope(eth))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.dry_run
    assert answer.approval is None


# --- the scope itself ---------------------------------------------------------------------------


def test_the_scope_is_a_canonical_record_that_reads_back_exactly() -> None:
    case = world(held=(eth_short(TIE_SHORT),))
    context = scope(
        case,
        manual=(CoinHolding(BYBIT_ETH.key, "ETH"), CoinHolding(BYBIT_BTC.key, "BTC")),
        fast=FastBudget(
            max_trades=2,
            daily_loss_fraction=D("0.02"),
            day_start_equity_usd=D(11_000),
            uses=(FastUse(venue=BYBIT, trades=1, day_loss_usd=D("3.5")),),
        ),
        pause_cleared=(BYBIT,),
        policy=agg_policy(lock_scope=LockScope.SYMBOL),
    )
    record = plain_object(context.to_record())
    again = AggregateContext.from_record(record, states=context.states)
    assert again == context
    assert again.content_hash == context.content_hash
    with pytest.raises(ValueError, match="state slots differ"):
        AggregateContext.from_record(record, states=context.states[1:])
    reordered = AggregateContext(
        policy=context.policy,
        venues=tuple(reversed(context.venues)),
        states=tuple(reversed(context.states)),
        manual=tuple(reversed(context.manual)),
        fast=context.fast,
        pause_cleared=context.pause_cleared,
    )
    assert reordered == context
    with pytest.raises(ValueError, match="only a connected venue is cleared"):
        scope(case, pause_cleared=(OKX,))
    with pytest.raises(ValueError, match="one slot per scope"):
        scope(case, states=(case[3], case[3]))
    with pytest.raises(TypeError):
        scope(case, venues=("BINANCE",))


def test_a_scope_that_does_not_hold_the_decisions_own_slot_is_refused() -> None:
    case = world()
    context = scope(case)
    other = case[3].model_copy(update={"consecutive_losses": 1})
    for broken in (with_slot(context, other), scope(case, venues=(BYBIT,))):
        answer = judged(case, broken)
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert codes(answer) == (RiskCode.CALC_FAILURE,)


# --- the independent verifier of the AGGREGATE layer --------------------------------------------


def rebound(
    case: FamilyCase, answer: GateAnswer, context: AggregateContext, inputs: RiskInputs
) -> GateAnswer:
    """``answer``'s approval (of an entry or of a protection move), re-sealed as if it had been
    judged on ``inputs`` and ``context`` (its policy hash names that scope, its inputs hash those
    inputs): only the verifier's own AGGREGATE checks can then refuse it."""
    inputs_hash = content_hash(inputs.canonical_snapshot())
    verdict = answer.verdict.model_copy(
        update={
            "policy_hash": decision_policy_hash(case[5], context),
            "inputs_hash": inputs_hash,
        }
    )
    update = {"verdict_hash": verdict.verdict_hash, "inputs_hash": inputs_hash}
    if answer.protection_approval is not None:
        moved = answer.protection_approval.model_copy(update=update).sealed()
        return GateAnswer(verdict=verdict, approval=None, protection_approval=moved)
    approval = answer.approval
    assert approval is not None
    return GateAnswer(verdict=verdict, approval=approval.model_copy(update=update).sealed())


def _tighter_inputs(case: FamilyCase) -> RiskInputs:
    """The Bybit ETH short one step larger: the AGGREGATE layer's room is one step less."""
    bybit = case[1].accounts[1].model_copy(update={"positions": (eth_short(TIGHTER_SHORT),)})
    return case[1].model_copy(update={"accounts": (case[1].accounts[0], bybit)})


def _flaws(case: FamilyCase) -> dict[str, tuple[AggregateContext, RiskInputs]]:
    """Each AGGREGATE fact the tie approval would be refused on, with the inputs it holds."""
    context, inputs = scope(case), case[1]
    off = dict.fromkeys(VenueId, True)
    off[BINANCE] = False
    stop = evaluate_trips(
        slot(case, BYBIT, D(1_000)),
        RiskObservation(
            now_ns=NOW_UTC_NS, equity=D(1_000), active_conditions=(TripKind.USER_STOP,)
        ),
        RiskPolicy(),
    ).state
    unrestored = slot(case, None, D(11_000)).model_copy(update={"status": StateStatus.UNRESTORED})
    btc = (
        case[1]
        .accounts[1]
        .model_copy(update={"positions": (*case[1].accounts[1].positions, btc_long(D("0.001")))})
    )
    stale = case[1].accounts[1].model_copy(update={"as_of_utc_ns": STALE_UTC_NS})
    permission = make_venue_operating(venue_id=BYBIT, withdrawal_permission_detected=True)
    reservation = make_reservation(
        symbol="ETHUSDT",
        venue=LINEAR,
        direction=SHORT,
        quantity=D("0.0001"),
        entry_price=PRICE,
        stop_price=SHORT_STOP,
        margin=D("0.005"),
        dispatched=True,
        trade_ref=None,
    )
    return {
        "switch-off": (scope(case, policy=agg_policy(trading_enabled=off)), inputs),
        "human-stop-on-bybit": (with_slot(context, stop), inputs),
        "aggregate-slot-unrestored": (with_slot(context, unrestored), inputs),
        "unread-venue": (scope(case, venues=(BINANCE, BYBIT, OKX)), inputs),
        "btc-held-on-bybit": (
            context,
            inputs.model_copy(update={"accounts": (inputs.accounts[0], btc)}),
        ),
        "bybit-withdraw-permission": (
            context,
            inputs.model_copy(update={"venue_operating": (inputs.venue_operating[0], permission)}),
        ),
        "bybit-stale": (
            context,
            inputs.model_copy(update={"accounts": (inputs.accounts[0], stale)}),
        ),
        "aggregate-cap-one-step-tighter": (context, _tighter_inputs(case)),
        "bybit-reservation": (context, inputs.model_copy(update={"reservations": (reservation,)})),
    }


@pytest.mark.parametrize(
    "flaw",
    [
        "switch-off",
        "human-stop-on-bybit",
        "aggregate-slot-unrestored",
        "unread-venue",
        "btc-held-on-bybit",
        "bybit-withdraw-permission",
        "bybit-stale",
        "aggregate-cap-one-step-tighter",
        "bybit-reservation",
    ],
)
def test_the_verifier_refuses_an_approval_the_aggregate_layer_refuses(flaw: str) -> None:
    case = world(held=(eth_short(TIE_SHORT),))
    context = scope(case)
    answer = judged(case, context)
    assert answer.verdict.decision in APPROVED
    # The control: re-sealed on its own facts, it verifies.
    assert verified(case, rebound(case, answer, context, case[1]), context)
    forged_context, forged_inputs = _flaws(case)[flaw]
    forged = rebound(case, answer, forged_context, forged_inputs)
    forged_case = (case[0], forged_inputs, *case[2:])
    assert not verified(forged_case, forged, forged_context)
    # L0 itself refuses or clips the same facts (the verifier agrees with the decision).
    decided = judged(forged_case, forged_context)
    assert decided.verdict.decision is VerdictDecision.REJECTED or (
        Fraction(decided.verdict.approved_quantity or 0)
        < Fraction(answer.verdict.approved_quantity or 0)
    )


@pytest.mark.parametrize(
    "flaw",
    ["okx-stale", "okx-unreconciled", "bybit-small-short-stale", "bybit-small-entry-stale"],
)
def test_the_verifier_counts_no_stale_equity_and_floors_a_stale_venues_risk(flaw: str) -> None:
    """Rule MV-0 in the verifier: an approval decided while OKX (5,000 USD) and Bybit were fresh
    is refused once re-sealed to the same facts with OKX stale or not reconciled (its equity no
    longer pays for the AGGREGATE room), or with a small Bybit short (a position or a resting
    entry) stale (its unverifiable stop is |N| x s)."""
    if flaw.startswith("okx"):
        case = world(held=(eth_short(TIGHTER_SHORT),), okx_as_of=NOW_UTC_NS)
        accounts = case[1].accounts
        change = {"as_of_utc_ns": STALE_UTC_NS} if flaw == "okx-stale" else {"reconciled": False}
        stale_okx = accounts[2].model_copy(update=change)
        forged = case[1].model_copy(update={"accounts": (*accounts[:2], stale_okx)})
    else:
        kind = "position" if flaw == "bybit-small-short-stale" else "working-entry"
        case = world(**small_short(kind))
        accounts = case[1].accounts
        stale_bybit = accounts[1].model_copy(update={"as_of_utc_ns": STALE_UTC_NS})
        forged = case[1].model_copy(update={"accounts": (accounts[0], stale_bybit)})
    context = scope(case)
    answer = judged(case, context)
    assert answer.verdict.binding_scope is ScopeKind.VENUE
    assert verified(case, rebound(case, answer, context, case[1]), context)
    forged_case = (case[0], forged, *case[2:])
    assert not verified(forged_case, rebound(case, answer, context, forged), context)


@pytest.mark.parametrize("kind", BTC_ON_BYBIT)
def test_the_verifier_refuses_a_second_bet_on_a_coin_held_on_another_venue(kind: str) -> None:
    """An approval made while Bybit held nothing, re-sealed to Bybit holding a little BTC as a
    position, a resting entry or a reservation: with one bet per coin the verifier refuses it;
    with the key off the same holding refuses nothing (the AGGREGATE caps have room for it)."""
    case = world()
    bybit, inputs = case[1].accounts[1], case[1]
    if kind == "position":
        bybit = bybit.model_copy(update={"positions": (btc_long(D("0.001")),)})
    elif kind == "working-entry":
        bybit = bybit.model_copy(update={"working_entries": (btc_entry_on_bybit(),)})
    else:
        inputs = inputs.model_copy(update={"reservations": (btc_reservation_on_bybit(),)})
    forged = inputs.model_copy(update={"accounts": (inputs.accounts[0], bybit)})
    forged_case = (case[0], forged, *case[2:])
    for one_bet in (True, False):
        context = scope(case, policy=agg_policy(one_venue_per_underlying=one_bet))
        answer = judged(case, context)
        assert answer.verdict.decision in APPROVED
        assert verified(forged_case, rebound(case, answer, context, forged), context) is not one_bet


def test_the_verifier_refuses_a_locked_coin_and_an_exhausted_fast_budget() -> None:
    """The manual lock (for an AI entry) and the FAST budget (for a fast entry), checked again by
    the verifier on an approval re-sealed to the refusing scope."""
    ai = _ai(world())
    free = scope(ai)
    answer = judged(ai, free)
    assert answer.verdict.decision in APPROVED
    locked = replace(free, manual=(CoinHolding(BYBIT_BTC.key, "BTC"),))
    assert not verified(ai, rebound(ai, answer, locked, ai[1]), locked)
    assert verified(ai, rebound(ai, answer, free, ai[1]), free)
    fast = _fast(world())
    budget = FastBudget(
        max_trades=2,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(11_000),
        uses=(FastUse(venue=BYBIT, trades=1, day_loss_usd=D(0)),),
    )
    room = scope(fast, fast=budget)
    approved = judged(fast, room)
    assert approved.verdict.decision in APPROVED
    assert verified(fast, rebound(fast, approved, room, fast[1]), room)
    for refusing in (
        replace(room, fast=None),
        replace(
            room, fast=replace(budget, uses=(FastUse(venue=BINANCE, trades=2, day_loss_usd=D(0)),))
        ),
    ):
        assert not verified(fast, rebound(fast, approved, refusing, fast[1]), refusing)
    for venue in (BYBIT, OKX):
        foreign = replace(
            room, fast=replace(budget, uses=(FastUse(venue=venue, trades=2, day_loss_usd=D(220)),))
        )
        assert verified(fast, rebound(fast, approved, foreign, fast[1]), foreign)


# --- the application: the engine binds the scope, one lock per book ----------------------------

RELEASE: Final = "e" * 64  # Synthetic explicit release reference, not a measured release.


@dataclass
class ScopedSource:
    """A declared read-only provider of one case for every intent, serving the stored ledger's
    own reservations and ``aggregate`` (the provider's copy of the scope). Each collection logs
    its start and its end around two yields, so gathered evaluations interleave unless a lock
    keeps them apart."""

    case: FamilyCase
    repository: MemoryRiskRepository
    aggregate: AggregateContext | None
    log: list[str] = field(default_factory=list)

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        self.log.append(f"start {intent.venue.value}")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.log.append(f"end {intent.venue.value}")
        snapshot = self.repository.read(intent.book)
        assert snapshot is not None
        _, inputs, limits, _, derived, policy = self.case
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=inputs.model_copy(
                update={"reservations": reservation_views(snapshot.ledger).views}
            ),
            limits=limits,
            policy=policy,
            derived=derived,
            stage_a=None,
            aggregate=self.aggregate,
        )


def _engine(
    case: FamilyCase, slots: tuple[RiskState, ...], aggregate: AggregateContext | None
) -> tuple[RiskEngine, ScopedSource, MemoryRiskRepository]:
    repository = MemoryRiskRepository(
        states=slots, ledgers=(empty_ledger(case[0].book),), clock_config=_clock_config()
    )
    source = ScopedSource(case, repository, aggregate)
    return RiskEngine(repository, source, release_sha256=RELEASE), source, repository


def _slots(case: FamilyCase, bybit: RiskState | None = None) -> tuple[RiskState, ...]:
    return (case[3], bybit or slot(case, BYBIT, D(1_000)), slot(case, None, D(11_000)))


def _stopped_bybit(case: FamilyCase) -> RiskState:
    """The Bybit slot with his STOP: a HUMAN-only stop, AGGREGATE-scoped."""
    return evaluate_trips(
        slot(case, BYBIT, D(1_000)),
        RiskObservation(
            now_ns=NOW_UTC_NS, equity=D(1_000), active_conditions=(TripKind.USER_STOP,)
        ),
        RiskPolicy(),
    ).state


def test_the_engine_judges_on_its_own_book_slots_never_the_providers() -> None:
    """dry_run binds the packet's scope to the repository's state slots: his STOP on the stored
    Bybit slot refuses the entry although the provider's copy is clean, and a forged STOP in
    the provider's copy refuses nothing when the stored slots are clean. The preview equals L0
    on the bound scope."""
    case = world()
    clean = scope(case)
    stopped = _stopped_bybit(case)
    engine, _, repository = _engine(case, _slots(case, stopped), clean)
    refused = asyncio.run(engine.dry_run(case[0]))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.KILL_SWITCH_ACTIVE,)
    engine, _, repository = _engine(case, _slots(case), with_slot(clean, stopped))
    preview = asyncio.run(engine.dry_run(case[0]))
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    expected = judged(case, clean.with_states(snapshot.states))
    assert preview.verdict.decision in APPROVED
    assert preview.verdict.model_dump(exclude={"dry_run"}) == expected.verdict.model_dump(
        exclude={"dry_run"}
    )
    assert preview.approval is None


def test_the_engine_previews_the_minimum_on_the_scope() -> None:
    case = world(held=(btc_long(D(1)),))
    engine, _, _ = _engine(case, _slots(case), scope(case))
    assert codes(asyncio.run(engine.dry_run(case[0]))) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    assert not asyncio.run(engine.feasibility(case[0])).feasible
    engine, _, _ = _engine(case, _slots(case), None)
    assert asyncio.run(engine.feasibility(case[0])).feasible


def test_the_engine_verifies_a_scoped_approval_on_its_bound_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The engine's own verify_approval call of a scoped approval receives the scope bound to
    the book's slots, never the provider's copy (here holding a forged Bybit STOP) and never
    none: verifying without the scope, or skipping the check on one, is seen here (until the
    stored context carries the scope, the commit is then refused CALC_FAILURE anyway)."""
    case = world()
    clean = scope(case)
    engine, _, _ = _engine(case, _slots(case), with_slot(clean, _stopped_bybit(case)))
    calls: list[dict[str, Any]] = []
    original = verify_approval

    def spy(*args: Any, **kwargs: Any) -> bool:
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(engine_module, "verify_approval", spy)
    asyncio.run(engine.evaluate(case[0]))
    assert calls == [{"aggregate": clean}]


def test_evaluate_commits_a_scoped_decision_whose_context_replays_both_layers() -> None:
    """A refusal of the AGGREGATE layer is committed with its record. An approval on a scope is
    committed with its reservation and a v2 context that stores the scope bound to the book:
    its replay gives the same answer, decided on both layers; without a scope the context stores
    no AGGREGATE field at all (every earlier context keeps its bytes)."""
    refusing = world(held=(btc_long(D(1)),))
    engine, _, repository = _engine(refusing, _slots(refusing), scope(refusing))
    refused = asyncio.run(engine.evaluate(refusing[0]))
    assert codes(refused) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    receipt = repository.lookup(EvaluationRequest(refusing[0]))
    assert receipt is not None
    assert receipt.answer == refused
    case = world()
    engine, _, repository = _engine(case, _slots(case), scope(case))
    before = repository.read(case[0].book)
    assert before is not None
    answer = asyncio.run(engine.evaluate(case[0]))
    assert answer.verdict.decision in APPROVED
    assert answer.approval is not None
    bound = scope(case).with_states(before.states)
    excluded = {"reservation_id", "policy_hash"}
    assert answer.verdict.model_dump(exclude=excluded) == judged(case, bound).verdict.model_dump(
        exclude=excluded
    )
    stored = repository.lookup(EvaluationRequest(case[0]))
    assert stored is not None
    assert stored.answer == answer
    binding = stored.context
    assert binding is not None
    context = DecisionContextV2.from_bytes(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    assert context.payload.aggregate_context() == bound
    final = stored.records[-1]
    assert type(final) is RiskCheckRecord
    replayed = context.replay(
        expected_context_hash=binding.context_hash,
        expected_release_sha256=RELEASE,
        expected_record_bytes=final.to_json().encode("ascii"),
    )
    assert replayed.answer == answer
    after = repository.read(case[0].book)
    assert after is not None
    assert len(after.ledger.items) == 1
    # Without the scope the context names no AGGREGATE field.
    engine, _, repository = _engine(case, _slots(case), None)
    plain = asyncio.run(engine.evaluate(case[0]))
    assert plain.approval is not None
    alone = repository.lookup(EvaluationRequest(case[0]))
    assert alone is not None
    assert alone.context is not None
    assert b'"aggregate' not in alone.context.context_bytes


def _bybit_entry(case: FamilyCase) -> TradeIntent:
    """An entry of the same book on Bybit BTCUSDT."""
    document = case[0].model_dump(mode="json") | {
        "venue": LINEAR.value,
        "symbol": BYBIT_BTC.symbol,
    }
    entry = TradeIntent.model_validate(document)
    assert entry.intent_id != case[0].intent_id
    return entry


def test_one_admission_lock_per_book_serializes_the_entries_of_every_venue() -> None:
    """Two entries of one book on two venues, gathered: the second is collected only after the
    first is decided and committed (RK-12 with the AGGREGATE layer: the lock is the book's,
    never one per venue of the book)."""
    case = world()
    engine, source, repository = _engine(case, _slots(case), scope(case))
    binance, bybit = case[0], _bybit_entry(case)

    async def run() -> tuple[GateAnswer, GateAnswer]:
        return await asyncio.gather(engine.evaluate(binance), engine.evaluate(bybit))

    answers = asyncio.run(run())
    assert source.log == ["start USD_M", "end USD_M", "start BYBIT_LINEAR", "end BYBIT_LINEAR"]
    for intent, answer in zip((binance, bybit), answers, strict=True):
        receipt = repository.lookup(EvaluationRequest(intent))
        assert receipt is not None
        assert receipt.answer == answer


def test_a_recheck_decides_again_when_the_aggregate_scope_moved() -> None:
    """An approval made with Binance alone is kept by a recheck while nothing moved; once the
    provider names the AGGREGATE scope (Bybit connected, holding BTC) the governing inputs moved
    and the intent is decided again on both layers, and its reservation is released."""
    case = world(held=(btc_long(D(1)),))
    engine, source, repository = _engine(case, _slots(case), None)
    prior = asyncio.run(engine.evaluate(case[0]))
    assert prior.approval is not None
    assert asyncio.run(engine.recheck(case[0], prior)) == prior
    source.aggregate = scope(case)
    again = asyncio.run(engine.recheck(case[0], prior))
    assert again.verdict.decision is VerdictDecision.REJECTED
    assert codes(again) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    assert reservation_views(snapshot.ledger).views == ()


# --- the portfolio CVaR on the AGGREGATE book ---------------------------------------------------

VOLATILE_ETH: Final = D("0.03")
"""An ETH scenario sigma six times BTC's, so the ETH short dominates the AGGREGATE CVaR."""
CVAR_SHORT: Final = D("44.8")
"""A Bybit ETH short (4,480 USD, stop at 101) whose CVaR leaves the AGGREGATE book little room."""


def _volatile(case: FamilyCase) -> FamilyCase:
    """``case`` with ETH's scenario sigma at ``VOLATILE_ETH``."""
    derived = case[4]
    model = derived.cvar_model
    old = model.scenarios
    scenarios = ScenarioSet(
        coins=old.coins,
        days=old.days,
        moves=old.moves,
        sigmas={**old.sigmas, "ETH": VOLATILE_ETH},
        short_history=old.short_history,
    )
    changed = replace(
        derived,
        cvar_model=replace(model, scenarios=scenarios),
        scenario_set_hash=scenarios.scenario_set_hash,
    )
    return (*case[:4], changed, case[5])


def _cvar_short(quantity: Decimal) -> HeldPosition:
    return make_position(
        symbol="ETHUSDT",
        venue=LINEAR,
        direction=SHORT,
        quantity=quantity,
        entry_price=PRICE,
        stop_price=D(101),
        isolated_wallet=quantity * PRICE / 20,
        leverage=20,
        liquidation_price=D(104),
        trade_ref=f"trd_{ULID_B}",
    )


def _cvar_fits(short: Decimal, quantity: Fraction) -> bool:
    """The oracle: the parametric CVaR of the AGGREGATE book (1.4 x 2.3378 x sigma_p, sigma_p
    over the absolute notionals at rho 0: the ETH short and ``quantity`` BTC at 100) within 4
    percent of 11,000, compared in squares (no root is taken). The scenario tail of these two
    days is far below it."""
    multiplier = Fraction(14, 10) * Fraction(23378, 10_000)
    budget = _limit("max_portfolio_cvar_fraction") * (BINANCE_EQUITY + Fraction(BYBIT_EQUITY))
    eth = Fraction(VOLATILE_ETH) * Fraction(short) * Fraction(PRICE)
    btc = Fraction(D("0.005")) * quantity * Fraction(PRICE)
    return multiplier**2 * (eth**2 + btc**2) <= budget**2


def test_the_minimum_query_must_fit_the_aggregate_caps_and_cvar() -> None:
    """The AGGREGATE layer, not the venue, refuses the least legal quantity (0.5 BTC): a stale
    Bybit short at |N| x s fills the AGGREGATE family-risk cap (RISK.LIMIT_FAMILY), in L0 and in
    the engine's feasibility; and the AGGREGATE CVaR refuses it one short step past the
    oracle's boundary (RISK.LIMIT_CVAR). The venue alone allows the minimum every time."""
    minimum = Fraction(1, 2)
    stale = world(held=(eth_short(SMALL_SHORT),), bybit_as_of=STALE_UTC_NS)
    venue = evaluate_minimum(*stale)
    assert venue.verdict.decision in APPROVED
    assert Fraction(venue.verdict.approved_quantity or 0) == minimum
    refused = evaluate_minimum(*stale, aggregate=scope(stale))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.LIMIT_FAMILY,)
    assert refused.verdict.binding_scope is ScopeKind.AGGREGATE
    engine, _, _ = _engine(stale, _slots(stale), scope(stale))
    assert not asyncio.run(engine.feasibility(stale[0])).feasible
    for short, fits in ((D("44.81"), True), (D("44.82"), False)):
        assert _cvar_fits(short, minimum) is fits
        case = _volatile(world(held=(_cvar_short(short),)))
        assert evaluate_minimum(*case).verdict.decision in APPROVED
        answer = evaluate_minimum(*case, aggregate=scope(case))
        if fits:
            assert answer.verdict.decision in APPROVED
        else:
            assert answer.verdict.decision is VerdictDecision.REJECTED
            assert codes(answer) == (RiskCode.LIMIT_CVAR,)
            assert answer.verdict.binding_scope is ScopeKind.AGGREGATE


@pytest.mark.parametrize(
    ("short", "fits"), [(D(125), True), (D(130), False)], ids=["brought-back", "left-beyond"]
)
def test_an_aggregate_net_beyond_its_limit_admits_only_an_entry_that_brings_it_back(
    short: Decimal, fits: bool
) -> None:
    """A Bybit ETH short of 100 x ``short`` USD at leverage 20 holds the AGGREGATE net beyond
    its limit (1.0 x 11,000). The Binance BTC long against it must bring the net back within
    the limit, |net + 100 q| <= 11,000, as the verifier checks: at 12,500 the VENUE layer's 15
    units do (the least is 15); at 13,000 they cannot (the least is 20), so the entry is refused
    RISK.LIMIT_ACCOUNT_EXPOSURE by the AGGREGATE layer, never a CALC_FAILURE."""
    case = world(held=(_cvar_short(short),))
    venue = judged(case, None).verdict
    venue_q = Fraction(venue.approved_quantity or 0)
    assert venue_q == 15
    limit = _limit("max_net_exposure_fraction") * (BINANCE_EQUITY + Fraction(BYBIT_EQUITY))
    least = (Fraction(short) * Fraction(PRICE) - limit) / Fraction(PRICE)
    assert (least <= venue_q) is fits
    context = scope(case)
    answer = judged(case, context)
    if fits:
        assert answer.verdict.decision in APPROVED
        quantity = Fraction(answer.verdict.approved_quantity or 0)
        assert abs(-Fraction(short) * Fraction(PRICE) + Fraction(PRICE) * quantity) <= limit
        assert verified(case, answer, context)
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert codes(answer) == (RiskCode.LIMIT_ACCOUNT_EXPOSURE,)
        assert answer.verdict.binding_scope is ScopeKind.AGGREGATE


def test_the_portfolio_cvar_binds_on_the_aggregate_book() -> None:
    case = _volatile(world(held=(_cvar_short(CVAR_SHORT),)))
    venue = judged(case, None).verdict
    context = scope(case)
    answer = judged(case, context)
    verdict = answer.verdict
    quantity = Fraction(verdict.approved_quantity or 0)
    assert quantity < Fraction(venue.approved_quantity or 0)
    assert verdict.binding_scope is ScopeKind.AGGREGATE
    assert verdict.binding_constraint is RiskCode.LIMIT_CVAR
    assert _cvar_fits(CVAR_SHORT, quantity)
    assert not _cvar_fits(CVAR_SHORT, quantity + STEP)
    assert verified(case, answer, context)
    # A short 0.1 ETH larger and the same approval no longer fits (the verifier's own CVaR).
    larger = _volatile(world(held=(_cvar_short(CVAR_SHORT + D("0.1")),)))
    assert not _cvar_fits(CVAR_SHORT + D("0.1"), quantity)
    assert not verified(larger, rebound(case, answer, context, larger[1]), context)


# --- a protection widening is judged on both layers --------------------------------------------


def _widening(**changes: Any) -> FamilyCase:
    """His held Binance BTC long (0.01 at 100, stop at 99) with a MOVE_PROTECTION that widens
    its stop to 98.5: a risk-increasing management action, beside the Bybit facts of
    ``changes``."""
    held = make_position(
        symbol="BTCUSDT",
        quantity=D("0.01"),
        entry_price=PRICE,
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(1),
        liquidation_price=D("0.5"),
    )
    case = world(own=(held,), **changes)
    document = case[0].model_dump(mode="json") | {
        "action": "MOVE_PROTECTION",
        "trade_ref": TRADE_ID,
        "leg": 1,
        "order_kind": None,
        "entry_price": None,
        "time_in_force": None,
        "sizing": None,
        "invalidation_price": None,
        "leverage_request": None,
        "margin_type_pref": None,
        "protection": {
            "stop": {"trigger_price": "98.5", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    }
    return (TradeIntent.model_validate(document), *case[1:])


def test_a_protection_widening_is_judged_on_both_layers() -> None:
    case = _widening()
    assert judged(case, None).protection_approval is not None
    context = scope(case)
    answer = judged(case, context)
    assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert answer.protection_approval is not None
    assert answer.verdict.management_action is not None
    assert verified(case, answer, context)
    assert not verified(case, answer, None)
    stopped = judged(case, with_slot(context, _stopped_bybit(case)))
    assert stopped.verdict.decision is VerdictDecision.REJECTED
    assert codes(stopped) == (RiskCode.KILL_SWITCH_ACTIVE,)
    # A stale Bybit short at |N| x s fills the AGGREGATE family-risk cap: the widening, which
    # adds risk, is refused, as an entry would be.
    stale = _widening(held=(eth_short(SMALL_SHORT),), bybit_as_of=STALE_UTC_NS)
    assert judged(stale, None).protection_approval is not None
    refused = judged(stale, scope(stale))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert codes(refused) == (RiskCode.LIMIT_FAMILY,)
    assert refused.verdict.binding_scope is ScopeKind.AGGREGATE
    # The verifier judges the AGGREGATE layer of a protection move again: the approval made
    # while that short was fresh is refused once re-sealed to the same short read stale.
    fresh = _widening(held=(eth_short(SMALL_SHORT),))
    moved = judged(fresh, scope(fresh))
    assert moved.protection_approval is not None
    assert verified(fresh, rebound(fresh, moved, scope(fresh), fresh[1]), scope(fresh))
    assert not verified(stale, rebound(fresh, moved, scope(fresh), stale[1]), scope(fresh))
    # A Bybit short that leaves the AGGREGATE family-risk cap 0.02 USD of room: the widening's
    # whole-position risk (0.01 x 1.5 = 0.015) fits once, without the held position counted
    # again beside it (0.01 more), in L0 and in its verifier.
    tight_short = (
        _limit("family.crypto_perpetual.max_risk_fraction") * 11_000 - Fraction(2, 100)
    ) / 10
    tight = _widening(held=(eth_short(D(tight_short.numerator) / D(tight_short.denominator)),))
    approved = judged(tight, scope(tight))
    assert approved.protection_approval is not None
    assert verified(tight, approved, scope(tight))


def test_fast_position_limit_reason_code() -> None:
    assert RiskCode.LIMIT_OPEN_POSITIONS.value == "RISK.LIMIT_OPEN_POSITIONS"
