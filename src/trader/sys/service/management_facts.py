"""Normal PAPER facts from the original already captured Writer observation.

The pure builder neither reads a database nor issues authority. The owner reuses
that SAME current cut; it never queries Paper again or manufactures an original
operation horizon, context evidence reference or study lifecycle.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Composition checks the SAME original native owner graph.
from decimal import Context, Decimal, localcontext
from typing import TYPE_CHECKING, Literal

from trader.config.keys import DATA_MAX_AGE_MARK_MS
from trader.risk.inputs import OwnedInstruments
from trader.sys.service.brain_market import HubFacts
from trader_domain.brain_targets import TARGET_HISTORY_HOURS, frozen_targets_of
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.manage_liquidation import liquidation_buffer
from trader_domain.manage_vocab import (
    EvidenceKind,
    InvalidationReading,
    LiquidationFacts,
    ManageFacts,
    Truth,
)
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import TopSample
from trader_domain.risk_intent import RiskBook, TimeInForce
from trader_domain.risk_sizing import round_trip_cost_fraction

if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.config.settings import Settings
    from trader.marketdata.session import MarketHub
    from trader.positions.manager import ManagementRecord
    from trader.store.repos.paper_protection import PaperManagementCurrentCut
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader_domain.management_horizon import ManagementOperationHorizonV1
    from trader_domain.paper_ports import PaperEngineRecord
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_ports import RiskGate


class NativeManagementFactsUnavailableError(ValueError):
    """An actual native input or borrowed lifetime is unavailable."""


def _engine(
    current: PaperManagementCurrentCut, record: ManagementRecord
) -> PaperEngineRecord | None:
    key = record.trade.entry.instrument_key
    rows = tuple(row for row in current.saved.transition.state.engines if row.profile.key == key)
    return rows[0] if len(rows) == 1 else None


def management_facts_of(
    record: ManagementRecord,
    current: PaperManagementCurrentCut,
    spec: InstrumentRiskSpec,
    *,
    now_ns: int,
    atr: Decimal | None,
    buffer_ratio: Decimal,
) -> ManageFacts | None:
    """Join actual Core size and one current PAPER cut, without assuming a stop.

    ATR must be an actual positive reading or None. The original entry/R stay in
    record.trade.profile; a later average entry never replaces that denominator.
    BTC, cluster and invalidation producers remain explicitly unavailable here.
    """
    trade, state, key = record.trade, record.state, record.trade.entry.instrument_key
    engine = _engine(current, record)
    if (
        record.closed
        or trade.entry.book is not RiskBook.PAPER
        or key.segment is not ContractVenue.USD_M
        or spec.key != key
        or spec.family is not ContractFamily.CRYPTO_PERPETUAL
        or current.trade.trade_id != trade.trade_ref
        or current.origin.trade_id != trade.trade_ref
        or current.trade.key != key
        or current.trade.open_quantity != state.quantity
        or current.trade.scope != current.saved.transition.scope
        or current.origin.dispatch.key.purpose is not DispatchPurpose.PRIMARY
        or current.origin.dispatch.key.intent_id != trade.entry.intent_id
        or trade.profile.session is not None
        or engine is None
        or engine.frame is None
    ):
        return None
    frame, profile = engine.frame, engine.profile
    if now_ns < frame.utc_ns or not frame.bids or not frame.asks:
        return None
    projection = native_paper_projection(current.source)
    accounts = tuple(account for account in projection.accounts if account.venue_id is key.venue)
    if len(accounts) != 1 or not accounts[0].reconciled:
        return None
    account = accounts[0]
    positions = tuple(
        row for row in account.positions if row.key == key and row.trade_ref == trade.trade_ref
    )
    working = tuple(row for row in account.working_entries if row.key == key)
    # A PRIMARY reservation legitimately predates its trade and can retain a
    # missing trade_ref. The actual OMS entry client IDs retain its lineage.
    # An unrelated/mixed order cannot prove the absence of our entry remainder.
    if len(positions) != 1 or any(
        row.client_order_id not in current.trade.entry_client_ids
        or row.trade_ref not in {None, trade.trade_ref}
        for row in working
    ):
        return None
    position = positions[0]
    if position.quantity != state.quantity or position.direction is not trade.profile.side:
        return None
    # The PAPER core already computed this actual isolated-position liquidation
    # price. Only its unchanged P4 buffer function is used at the frozen entry R.
    liquidation = (
        None
        if position.liquidation_price is None
        else LiquidationFacts(
            price=position.liquidation_price,
            buffer=liquidation_buffer(
                side=trade.profile.side,
                entry_price=trade.profile.entry_price,
                entry_stop=trade.profile.stop,
                buffer_ratio=buffer_ratio,
            ),
        )
    )
    touch = TopSample(
        best_bid=frame.bids[0].price, best_ask=frame.asks[0].price, as_of_utc_ns=frame.utc_ns
    )
    entry_fee = (
        profile.maker_fee if trade.entry.time_in_force is TimeInForce.GTX else profile.taker_fee
    )
    with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS)):
        spread = touch.spread_bps.scaleb(-4)
    return ManageFacts(
        now_ns=now_ns,
        mark=frame.mark_price,
        atr=atr,
        spread=spread,
        cost_rt=round_trip_cost_fraction(entry_fee_rate=entry_fee, exit_fee_rate=profile.taker_fee),
        bar_closed=False,
        invalidation=(InvalidationReading(truth=Truth.UNKNOWN, evidence=EvidenceKind.DATA),),
        funding=None,  # This cut has no observed FOLLOWING discrete settlement time.
        session_close_ns=None,  # The actual supported native scope is crypto perpetual.
        session_close_weekend=False,
        btc_shock_down=None,
        cluster_longs=None,
        cluster_cap_drift=None,
        liquidation=liquidation,
        entry_working=bool(working),
    )


class NativePaperManagementFacts:
    """Borrow original actors; consume the current cut supplied by their caller.

    This owner creates no task, queue, cache, Writer or native model. Existing
    retained manager calls own every actual handle and its physical cleanup.
    Missing original H permits DATA only; it never prepares a financial pending.
    """

    normal_response_duration_authority: Literal["MISSING"] = "MISSING"

    def __init__(
        self,
        *,
        risk: RiskGate,
        management: NativeManagementRuntime,
        source: NativePaperFinancialSource,
        market: BinanceMarketSource,
        hub: MarketHub,
        clock_bundle: NativePaperClockBundle,
        settings: Settings,
    ) -> None:
        from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values  # noqa: PLC0415
        from trader.sys.service import paper_financial_source  # noqa: PLC0415 -- Native composition only.
        from trader.sys.service.paper_execution import observation_facts_max_age_ns  # noqa: PLC0415 -- Reuse the actual registered DATA policy after its module is loaded.

        origin, binding = paper_financial_source._economic_bound(source)
        values = native_paper_market_bundle_values(clock_bundle)
        runtime = binding.runtime()
        if runtime is None:
            raise NativeManagementFactsUnavailableError("PAPER_MANAGEMENT_FACTS_RUNTIME_RETIRED")
        repository = runtime.require_started_repository()
        if (
            management._manager._risk is not risk
            or origin.settings is not settings
            or origin.store is not management._owner._store
            or values["_repository"] is not repository
            or values["_clock"] is not origin.clock
            or values["_runtime"] is not binding.runtime()
            or market._hub_required() is not hub
            or market._bundle is not clock_bundle
        ):
            raise NativeManagementFactsUnavailableError(
                "PAPER_MANAGEMENT_FACTS_SAME_OWNERS_REQUIRED"
            )
        self.management, self.source, self.clock_bundle = management, source, clock_bundle
        self.risk, self._native_market = risk, market
        self._origin, self._binding, self._repository = origin, binding, repository
        self._hub, self._market = hub, HubFacts(hub)
        self._max_age_ns = observation_facts_max_age_ns(settings)
        self._frame_age_ns = settings.get(DATA_MAX_AGE_MARK_MS) * NS_PER_MS
        self._settings = settings

    def _current(self) -> None:
        from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values  # noqa: PLC0415
        from trader.sys.service import paper_financial_source  # noqa: PLC0415

        origin, binding = paper_financial_source._economic_bound(self.source)
        values = native_paper_market_bundle_values(self.clock_bundle)
        if (
            origin is not self._origin
            or binding is not self._binding
            or origin.settings is not self._settings
            or values["_repository"] is not self._repository
            or values["_runtime"] is not binding.runtime()
            or self.management._owner._store is not origin.store
            or self.management._manager._risk is not self.risk
            or self._native_market._hub_required() is not self._hub
            or self._native_market._bundle is not self.clock_bundle
        ):
            raise NativeManagementFactsUnavailableError("PAPER_MANAGEMENT_FACTS_OWNER_RETIRED")

    def prepare_current(
        self, current: PaperManagementCurrentCut, record: ManagementRecord
    ) -> ManageFacts | None:
        """No I/O: one already captured cut, actual native listing and bounded bars."""
        from trader_domain.guard_wire import CeilingKey  # noqa: PLC0415

        self._current()
        now = self.clock_bundle.exchange_time.corrected_utc_ns()
        engine = _engine(current, record)
        if (
            type(now) is not int
            or engine is None
            or engine.frame is None
            or not 0 <= now - engine.frame.utc_ns <= self._frame_age_ns
            or not 0 <= now - current.saved.transition.utc_ns <= self._max_age_ns
        ):
            return None
        spec = OwnedInstruments(self._repository.market_source()).instrument(
            record.trade.entry.instrument_key
        )
        if spec is None:
            return None
        # Only the existing genuine H1 feature has a current canonical producer.
        # Other entry timeframes stay unavailable instead of borrowing H1 ATR.
        atr = None
        if record.trade.entry.timeframe is Timeframe.H1:
            as_of = engine.frame.utc_ns // NS_PER_MS
            bars = self._market.closed_candles(
                record.trade.entry.symbol, Timeframe.H1, TARGET_HISTORY_HOURS + 1, as_of
            )
            targets = frozen_targets_of(bars, as_of)
            if targets is not None and targets.stats.atr14_1h > 0:
                atr = targets.stats.atr14_1h
        selected = self._binding.configuration.risk_selection()
        guard_buffer = self._binding.financial_policy.ceilings.values[CeilingKey.LIQ_BUFFER_MULT]
        if type(guard_buffer) is not Decimal:
            raise NativeManagementFactsUnavailableError("PAPER_MANAGEMENT_FACTS_BUFFER_UNAVAILABLE")
        result = management_facts_of(
            record,
            current,
            spec,
            now_ns=now,
            atr=atr,
            buffer_ratio=max(selected.configured_limits.min_liq_buffer_ratio, guard_buffer),
        )
        self._current()
        return result

    async def observe_current(
        self,
        current: PaperManagementCurrentCut,
        record: ManagementRecord,
        *,
        journal_deadline_ns: int,
        operation_horizon: ManagementOperationHorizonV1 | None,
    ) -> tuple[ManagementRecord, ManageFacts] | None:
        """Consume the SAME original input; no Paper read and no new response H.

        The actual caller supplies original H before its first I/O. Until that
        producer exists None returns DATA only, with no handle/Risk/send/pending.
        """
        from trader.positions.manager import EventKind, ManagementEvent  # noqa: PLC0415
        from trader.sys.service.management_entry import _collect_original_management_call  # noqa: PLC0415 -- Reuse original logical/physical call cleanup.

        facts = self.prepare_current(current, record)
        if facts is None:
            return None
        if operation_horizon is None:
            return record, facts
        event_ref = "paper-management-facts:" + current.saved.event_id
        if record.event_ref == event_ref:
            return record, facts
        event = ManagementEvent(
            trade_ref=record.trade.trade_ref,
            sequence=record.event_sequence + 1,
            event_ref=event_ref,
            kind=EventKind.MARK,
            expected_state_ver=record.state.state_ver,
            facts=facts,
            availability=record.availability,
        )
        updated = await _collect_original_management_call(
            self.management,
            ("handle", event, journal_deadline_ns, operation_horizon),
            lambda: self.management.handle(
                event, journal_deadline_ns=journal_deadline_ns, operation_horizon=operation_horizon
            ),
        )
        return updated, facts
