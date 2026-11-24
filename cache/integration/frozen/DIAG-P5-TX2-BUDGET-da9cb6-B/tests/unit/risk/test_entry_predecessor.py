"""ENTRY-PREDECESSOR-OWN-RESERVATION-20261122: the ENTRY's economic predecessor check.

Measured (DIAG-PATHNEXT-d24a0861-B): between the decision and its ENTRY two market
observations wrote newer cuts; besides valuation and time, the only amount that moved was the
undispatched reservation margin (0 -> 82.76) because the cut caught up with the entry's own
committed reservation; wallet, cash, margin, positions, orders, fills, income, flows and
settlements were unchanged. The ENTRY accepts exactly that and refuses a fill, another
reservation, a wallet change, or its own reservation no longer RESERVED.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar, cast

from tests.unit.risk.input_support import make_reservation
from trader.risk.native_paper import (
    _entry_economic_predecessor_holds,
    _entry_engines_unchanged,
    _entry_own_reservation,
    _entry_pools_hold,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_cash import PaperCashAmount
from trader_domain.paper_financial import encode_financial
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import NativePaperSource
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    ReservationSpec,
    empty_ledger,
    mark_dispatched,
    reservation_views,
    reserve,
)
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.risk.memory_store import DecisionReceipt, RequestKey
    from trader_domain.paper_financial import PaperFinancialCut

_OWN = make_reservation()
_OTHER = make_reservation(reservation_id="rsv-other")
_SCOPE = RiskScope.of_venue(VenueId.BINANCE)


@dataclass(frozen=True)
class _Profile:
    model_fields: ClassVar[dict[str, object]] = dict.fromkeys(("latency_ns", "tick_size"))
    latency_ns: int = 10_594_019
    tick_size: Decimal = Decimal("0.10")


@dataclass(frozen=True)
class _Engine:
    model_fields: ClassVar[dict[str, object]] = dict.fromkeys(
        ("profile", "quantity", "orders", "fills", "income", "wallet", "frame", "serial")
    )
    profile: _Profile = field(default_factory=_Profile)
    quantity: Decimal = Decimal(0)
    orders: tuple[object, ...] = ()
    fills: tuple[object, ...] = ()
    income: tuple[object, ...] = ()
    wallet: Decimal = Decimal(10000)
    frame: object = None
    serial: int = 0


@dataclass(frozen=True)
class _Pool:
    venue: VenueId = VenueId.BINANCE
    segment: ContractVenue = ContractVenue.USD_M
    asset: str = "USDT"
    seed: Decimal = Decimal(10000)
    external_flows: Decimal = Decimal(0)
    realized_pnl: Decimal = Decimal(0)
    commissions: Decimal = Decimal(0)
    funding: Decimal = Decimal(0)
    posted_margin: Decimal = Decimal(0)
    pending_margin: Decimal = Decimal(0)
    undispatched_reservation_margin: Decimal = Decimal(0)
    isolated_debt: Decimal = Decimal(0)
    available_cash: Decimal = Decimal(10000)
    unrealized_pnl: Decimal = Decimal(0)
    wallet: Decimal = Decimal(10000)
    margin: Decimal = Decimal(10000)
    extra: tuple[object, ...] = field(default=())


def _ledger(*originals: object) -> ReservationLedger:
    ledger = empty_ledger(RiskBook.PAPER)
    for original in originals:
        ledger = reserve(ledger, ReservationSpec(original, _SCOPE)).ledger  # type: ignore[arg-type]
    return ledger


def _cut(ledger: ReservationLedger, engine: _Engine, pool: _Pool) -> PaperFinancialCut:
    return cast(
        "PaperFinancialCut",
        SimpleNamespace(
            inputs=SimpleNamespace(flows=(), reservation_ledger=ledger),
            settlements=(),
            unpublished_scopes=(),
            states=(SimpleNamespace(contexts=(), engines=(engine,)),),
            pools=(pool,),
        ),
    )


def _holds(then: PaperFinancialCut, now: PaperFinancialCut, risk: ReservationLedger) -> bool:
    own = _entry_own_reservation(then, now, _OWN.reservation_id, risk)
    return (
        own is not None
        and _entry_engines_unchanged(then, now)
        and _entry_pools_hold(then, now, own)
    )


def _margin(ledger: ReservationLedger) -> Decimal:
    (view,) = reservation_views(ledger).views
    return view.margin


def test_valuation_and_the_own_reservation_catching_up_still_commits() -> None:
    reserved = _ledger(_OWN)
    then = _cut(empty_ledger(RiskBook.PAPER), _Engine(), _Pool())
    now = _cut(
        reserved,
        _Engine(frame="newer marks", serial=2),
        _Pool(undispatched_reservation_margin=_margin(reserved)),
    )
    assert _holds(then, now, reserved)


def test_a_fill_carrying_cut_refuses() -> None:
    reserved = _ledger(_OWN)
    then = _cut(empty_ledger(RiskBook.PAPER), _Engine(), _Pool())
    now = _cut(
        reserved,
        _Engine(fills=("fill",), quantity=Decimal("0.03")),
        _Pool(undispatched_reservation_margin=_margin(reserved)),
    )
    assert not _holds(then, now, reserved)


def test_another_reservation_refuses() -> None:
    both = _ledger(_OWN, _OTHER)
    then = _cut(empty_ledger(RiskBook.PAPER), _Engine(), _Pool())
    now = _cut(both, _Engine(), _Pool())
    assert not _holds(then, now, both)


def test_a_wallet_change_refuses() -> None:
    reserved = _ledger(_OWN)
    then = _cut(empty_ledger(RiskBook.PAPER), _Engine(), _Pool())
    moved = replace(_Pool(undispatched_reservation_margin=_margin(reserved)), wallet=Decimal(9999))
    now = _cut(reserved, _Engine(), moved)
    assert not _holds(then, now, reserved)


def test_the_own_reservation_already_sent_refuses() -> None:
    reserved = _ledger(_OWN)
    binding = OrderBinding(_OWN.book, _OWN.key, _OWN.trade_ref, "primary-0")
    event = ReservationEvent(ReservationEventKind.DISPATCH, "dispatch", binding, None, "a" * 64)
    sent = mark_dispatched(reserved, _OWN.reservation_id, event).ledger
    then = _cut(empty_ledger(RiskBook.PAPER), _Engine(), _Pool())
    now = _cut(reserved, _Engine(), _Pool(undispatched_reservation_margin=_margin(reserved)))
    assert not _holds(then, now, sent)


def test_an_observed_profile_latency_change_still_commits_and_a_listing_change_refuses() -> None:
    """Measured DIAG-PATHNEXT-71e16ed2-B: the only engine profile field that moved was its
    observed latency_ns (10594019 -> 3840471): an observation. A listing fact (tick size)
    moving still refuses."""
    reserved = _ledger(_OWN)
    then = _cut(empty_ledger(RiskBook.PAPER), _Engine(), _Pool())
    margin = _Pool(undispatched_reservation_margin=_margin(reserved))
    faster = _cut(reserved, _Engine(profile=_Profile(latency_ns=3_840_471)), margin)
    assert _holds(then, faster, reserved)
    relisted = _cut(reserved, _Engine(profile=_Profile(tick_size=Decimal("0.20"))), margin)
    assert not _holds(then, relisted, reserved)


def assert_committed_recheck_predecessor(
    decided: NativePaperSource,
    current: NativePaperSource,
    known: DecisionReceipt,
    ledger: ReservationLedger,
    receipts: Mapping[RequestKey, DecisionReceipt],
) -> None:
    """Actual native service supplies its committed DATA; no Root or receipt is fabricated."""
    before, _policy = decided.validated_originals()
    now, _policy = current.validated_originals()
    assert now.inputs.reservation_ledger == ledger
    approval = known.answer.approval
    assert approval is not None
    old_ids = {row.spec.original.reservation_id for row in before.inputs.reservation_ledger.items}
    parent = next(
        receipt
        for receipt in receipts.values()
        if receipt.answer.approval is not None and receipt.answer.approval.reservation_id in old_ids
    )
    assert parent.answer.approval is not None
    assert parent.answer.approval.reservation_id != approval.reservation_id
    assert _entry_economic_predecessor_holds(decided, current, known, ledger, receipts)
    assert not _entry_economic_predecessor_holds(decided, current, known, ledger, {})
    assert not _entry_economic_predecessor_holds(decided, current, parent, ledger, receipts)
    assert not _entry_economic_predecessor_holds(
        decided, current, known, before.inputs.reservation_ledger, receipts
    )

    document = loads_strict(encode_financial(now))
    assert isinstance(document, dict)
    pools = document["pools"]
    assert isinstance(pools, list)
    pool_document = pools[0]
    assert isinstance(pool_document, dict)

    def changed_source(changes: dict[str, object]) -> NativePaperSource:
        return NativePaperSource(
            version=1,
            cut_json=canonical_bytes(document | changes).decode("ascii"),
            policy_json=current.policy_json,
        )

    # Independent financial field names: each real pool guard must reject its own change.
    for name in (
        "seed",
        "external_flows",
        "realized_pnl",
        "commissions",
        "funding",
        "posted_margin",
        "pending_margin",
        "isolated_debt",
        "available_cash",
        "unrealized_pnl",
        "wallet",
        "margin",
        "undispatched_reservation_margin",
    ):
        pool = now.pools[0]
        terms: PaperCashAmount = getattr(pool, name + "_terms")
        one = PaperCashAmount.identity(
            one=True,
            unit=terms.unit,
            dimensions=terms.dimensions,
            root=terms.root_sha256,
            utc=terms.utc_ns,
        )
        increased = terms.combine(
            one, "ADD", unit=terms.unit, root=terms.root_sha256, utc=terms.utc_ns
        )
        changed_pool = pool_document | {name + "_terms": increased.model_dump(mode="json")}
        assert not _entry_economic_predecessor_holds(
            decided, changed_source({"pools": [changed_pool, *pools[1:]]}), known, ledger, receipts
        ), name

    states = document["states"]
    assert isinstance(states, list)
    state = states[0]
    assert isinstance(state, dict)
    engines = state["engines"]
    assert isinstance(engines, list)
    engine = engines[0]
    assert isinstance(engine, dict)
    allocation = engine["native_allocation"]
    assert isinstance(allocation, dict)
    leverage = now.states[0].engines[0].leverage + 1
    assert leverage <= now.states[0].engines[0].profile.brackets.tiers[0].max_leverage
    changed_engine = engine | {
        "leverage": leverage,
        "native_allocation": allocation | {"selected_leverage": leverage},
    }
    changed_state = state | {"engines": [changed_engine, *engines[1:]]}
    assert not _entry_economic_predecessor_holds(
        decided, changed_source({"states": [changed_state, *states[1:]]}), known, ledger, receipts
    )
