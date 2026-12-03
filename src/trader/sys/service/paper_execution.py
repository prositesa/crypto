"""The service-owned, keyless PAPER primary and paired MARKET lifetime.

Construction links original actors only. ``start`` opens the SAME native Hub;
all financial observations use the original Source writer, outside collection.
"""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Never
from uuid import uuid4

from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.market import PaperMarketUnavailableError
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.config.keys import (
    EXEC_REPORT_WAIT_MS,
    RECON_ACCOUNT_MAX_AGE_MS,
    REGISTERED_KEYS,
    RISK_GUARD_FACTS_MAX_AGE_MS,
)
from trader.execution.engine import ExecEngine, ExecTiming
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.marketdata.events import EventSubscription, MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.risk.engine import retry_observation
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import InvalidCommit
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_entry_cancel, paper_inputs
from trader.sys.service.management_entry import open_protected_primary, recover_management_entry
from trader.sys.service.management_runtime import NativeManagementBusyError
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_entry_used import (
    EntryUsedCell,
    EntryUsedGenerationSnapshot,
    EntryUsedReplayNeeded,
    EntryUsedUnavailableError,
    joined_entry_used_recovery_cut,
    observe_entry_used_task,
    observe_financial,
    run_entry_used_request,
)
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
    NativePaperPrimaryReceiver,
)
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlans
from trader.sys.service.paper_processing_waits import paper_processing_wait_ms
from trader.sys.service.paper_settings import NativePaperSettings
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_machine import EffectKind
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Coroutine

    from trader.config.settings import Settings
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.marketdata.session import MarketHub
    from trader.risk.engine import RiskEngine
    from trader.risk.inputs import AuthoritySource
    from trader.store.repos.paper_entry_used import EntryUsedSourcePage
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_entry_used import (
        EntryUsedCoreProgressPort,
        EntryUsedReceiver,
        EntryUsedRecoveryCut,
    )
    from trader.sys.service.paper_inputs import NativePaperInputs
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader.sys.service.tool_intake import ToolSubmission
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.plan_records import PendingPlanFire
    from trader_domain.venues import InstrumentKey


class NativePaperExecutionUnavailable(InvalidCommit):
    """Original ownership or actual public inputs do not permit this operation."""


def _registered(settings: Settings, name: str) -> int:
    rows = tuple(key for key in REGISTERED_KEYS if key.name == name)
    if len(rows) != 1:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_REGISTERED_KEY_REQUIRED")
    value = settings.get(rows[0])
    if type(value) is not int or value <= 0:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_REGISTERED_WAIT_REQUIRED")
    return value


def observation_facts_max_age_ns(settings: Settings) -> int:
    """The smallest unchanged age limit of the facts a MARKET observation supplies: its
    financial cut's account graph, from which the native guard facts
    (``risk.guard.facts_max_age_ms``) and the account state (``recon.account_max_age_ms``) are
    derived. Marks, book tops, quality verdicts and funding are read live at every collection
    and plan, never from the observation."""
    return (
        min(
            _registered(settings, RISK_GUARD_FACTS_MAX_AGE_MS.name),
            _registered(settings, RECON_ACCOUNT_MAX_AGE_MS.name),
        )
        * NS_PER_MS
    )


def observation_current(
    saved: PaperSaved | None, now_utc_ns: int | None, max_age_ns: int, *, unmoved: bool
) -> bool:
    """OBSERVE-ONCE-PER-SUBMIT-20261121: whether the latest production observation still
    supplies every fact within its unchanged age limit. Its facts are stamped at its MARKET
    transition's corrected UTC (the cut). ``unmoved``: no financial FULL (a decision, fill or
    expiry) followed it, so its cut is still the current one (a later decision's reservation is
    caught up only by a new observation). Unknown time, no MARKET observation or a moved
    financial coordinate: not current."""
    return (
        unmoved
        and saved is not None
        and saved.transition.operation == "MARKET"
        and now_utc_ns is not None
        and 0 <= now_utc_ns - saved.transition.utc_ns <= max_age_ns
    )


class _UnavailableLegacySettlement:
    def acknowledge(self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence) -> Never:
        del key, order, evidence
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_SETTLEMENT_REQUIRED")

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> Never:
        del key, order, evidence
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_SETTLEMENT_REQUIRED")


class _NativeUncertainty:
    def __init__(self, owner: NativePaperExecution, bundle: NativePaperClockBundle) -> None:
        self._owner = weakref.ref(owner)
        self._bundle = bundle

    def uncertainty_ns(self) -> int | None:
        owner = self._owner()
        if owner is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_UNCERTAINTY_OWNER_RETIRED")
        owner._current(retiring=True)  # noqa: SLF001 -- Same loop; retiring allowed.
        values = native_paper_market_bundle_values(self._bundle)
        if values["_clock"] is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_CLOCK_REQUIRED")
        estimate = self._bundle.exchange_time.estimate()
        return estimate.uncertainty_ns if estimate.usable_for_signing else None


class _NativeOccupancy:
    def __init__(self, owner: NativePaperExecution, records: NativePaperOrderRecords) -> None:
        self._owner = weakref.ref(owner)
        self._records = records

    def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:
        owner = self._owner()
        if owner is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_OCCUPANCY_OWNER_RETIRED")
        owner._current(retiring=True)  # noqa: SLF001 -- Same loop; retiring allowed.
        owners: dict[InstrumentKey, IntentOrigin] = {}
        for key in self._records.load_keys():
            # Margin/leverage settings have no order or position to occupy the symbol.
            if key.purpose in (
                DispatchPurpose.SETTING_MARGIN,
                DispatchPurpose.SETTING_LEVERAGE,
                DispatchPurpose.CANCEL_ENTRY,
            ):
                continue
            row = self._records.record(key)
            if row is None:
                raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_RECORD_REQUIRED")
            previous = owners.get(row.instrument)
            origin = IntentOrigin(row.origin.value)
            if previous is not None and previous is not origin:
                raise NativePaperExecutionUnavailable("PAPER_EXECUTION_OCCUPANCY_CONFLICT")
            owners[row.instrument] = origin
        return OccupiedInstruments(owners)


def _task_finished(task: asyncio.Task[object]) -> None:
    if not task.cancelled():
        task.exception()


def _entry_origin_allowed(origin: object) -> bool:
    """Retain the actual caller-origin boundary without typed-enum exhaustiveness."""
    return origin in (IntentOrigin.MANUAL, IntentOrigin.AI)


def _new_entry_used_frontier(
    runtime: NativePaperRuntime, scope: VenueScope, receiver: EntryUsedReceiver[object] | None
) -> EntryUsedReplayNeeded | None:
    if receiver is None:
        return None
    paper = runtime._paper  # noqa: SLF001 -- Original runtime owns the physical PAPER Store.
    if paper is None:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ENTRY_USED_STORE_REQUIRED")
    # Kernel boot ID does not distinguish two actor lifetimes in the same boot.
    # This technical epoch is minted once; snapshot/clear perform no I/O/clock read.
    return EntryUsedReplayNeeded(
        scope,
        None,
        EntryUsedGenerationSnapshot(uuid4().hex, 0, paper.owner.settings.path.as_posix()),
    )


class NativePaperExecution:
    """One actual service's actors, admission queue and original MARKET worker.

    The owner supplies no Risk or venue substitutes and never changes deadlines.
    Calls remain retained after their observer leaves; ``close`` joins them before
    their Source, Hub, clock or Store may be disposed.
    """

    _startup: asyncio.Task[None] | None
    _recovery: asyncio.Task[tuple[ExecutionReport, ...]] | None

    def __init__(  # noqa: PLR0913 -- Original owner graph plus optional actual auxiliary receiver.
        self,
        runtime: NativePaperRuntime,
        preview: NativePaperInputs,
        bundle: NativePaperClockBundle,
        financial: NativePaperFinancialSource,
        hub: MarketHub,
        *,
        authorities: AuthoritySource | None = None,
        management: NativeManagementRuntime | None = None,
        entry_used_receiver: EntryUsedReceiver[object] | None = None,
    ) -> None:
        parts = _selected_parts(preview)
        # Composition joins, checked once: the SAME runtime, Source, clock and Hub.
        paper_inputs.require_native_paper_inputs(preview, runtime, parts.quotes)
        source, origin, _funding = paper_inputs._financial_owner(parts)  # noqa: SLF001 -- Exact original native owner association.
        if source is not financial or parts.runtime is not runtime:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SAME_SOURCE_REQUIRED")
        values = native_paper_market_bundle_values(bundle)
        if (
            values["_runtime"] is not runtime
            or values["_repository"] is not preview.risk._repository  # noqa: SLF001 -- Exact original native owner association.
            or values["_clock"] is not parts.clock
            or parts.market._hub_required() is not hub  # noqa: SLF001 -- Exact original native owner association.
            or parts.market._bundle is not bundle  # noqa: SLF001 -- Exact original native owner association.
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SAME_MARKET_REQUIRED")
        self._runtime, self._preview = runtime, preview
        self._bundle, self._financial, self._hub = bundle, financial, hub
        self._origin = origin
        if management is not None and (
            management._owner._store is not origin.store  # noqa: SLF001 -- Concrete same-owner composition.
            or management._manager._risk is not preview.risk  # noqa: SLF001 -- Same actual Risk, never a substitute.
        ):
            raise NativePaperExecutionUnavailable("PAPER_MANAGEMENT_SAME_NATIVE_OWNERS_REQUIRED")
        self._management, self._entry_used_receiver = management, entry_used_receiver
        self._repository = preview.risk._repository  # noqa: SLF001 -- Exact original native owner association.
        self._loop = asyncio.get_running_loop()
        self._clock, self._keys = parts.clock, parts.keys
        report_wait = _registered(parts.settings, EXEC_REPORT_WAIT_MS.name)
        self._wait_ns = paper_processing_wait_ms(report_wait) * NS_PER_MS
        self._facts_max_age_ns = observation_facts_max_age_ns(parts.settings)
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._subscription: EventSubscription | None = None
        self._startup = self._recovery = None
        self._events: asyncio.Task[None] | None = None
        self._market: asyncio.Task[None] | None = None
        # The one retirement Task. It is created once, retained in _requests even
        # when its observer is cancelled, and excluded from pending and the gather.
        self._closing: asyncio.Task[tuple[BaseException, ...]] | None = None
        self._requests: set[asyncio.Task[object]] = set()
        self._dirty, self._observed_dirty = 0, -1
        self._last_market_dirty = -1
        self._last_error: BaseException | None = None
        self._last_market: PaperSaved | None = None
        self._observed_coordinate: tuple[str, str | None] | None = None
        self._started, self._closed = False, False
        self._intake = IntentIntake(preview.risk)
        self._plans = NativePaperPlans(
            runtime=runtime,
            financial=financial,
            clock_bundle=bundle,
            market=parts.market,
            intake=self._intake,
            scope=VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
            ),
            authorities=authorities,
            retained_requests=self._requests,
        )
        self._entry_used_replay_needed = _new_entry_used_frontier(
            runtime,
            self._plans._owned().scope,  # noqa: SLF001 -- SAME original PAPER namespace.
            entry_used_receiver,
        )
        publication = NativePaperEntryPublication(
            runtime=runtime,
            risk=preview.risk,
            plans=self._plans,
            entry_used_receiver=entry_used_receiver,
        )
        self._admission = NativePaperEntryAdmission(
            runtime=runtime, risk=preview.risk, publication=publication
        )
        self._records = NativePaperOrderRecords(runtime, self._admission)
        self._prices = NativePaperContractPrices(parts.market, clock_bundle=bundle)
        refusal = _UnavailableLegacySettlement()
        timing = ExecTiming(
            recv_window_write_ms=_registered(parts.settings, "exec.recv_window_write_ms"),
            acceptance_margin_ms=_registered(parts.settings, "exec.acceptance_margin_ms"),
            gate_write_timeout_ms=_registered(parts.settings, "exec.gate.write_timeout_ms"),
            max_clock_uncertainty_ms=bundle.service.policy.max_uncertainty_ms,
        )
        self._occupancy = _NativeOccupancy(self, self._records)
        self._uncertainty = _NativeUncertainty(self, bundle)
        self._engine = ExecEngine(
            clock=parts.clock,
            journal=self._records,
            writes=self._plans._owned().venue,  # noqa: SLF001 -- Exact original native owner association.
            rows=WRITE_TABLE,
            admission=self._admission,
            plans=self._plans,
            uncertainty=self._uncertainty,
            orders=self._records,
            oms=refusal,
            outcomes=refusal,
            occupancy=self._occupancy,
            intake=self._intake,
            timing=timing,
            boot_id=read_boot_id(),
            settlement=self._records,
            system=self._records.system_ledger(),
        )
        self._engine.bind_order_machine(self._records)
        self._records.bind_engine(self._engine)
        self._settings = NativePaperSettings(
            runtime=runtime, records=self._records, plans=self._plans
        )
        financial.bind_entry(self._records, self._plans, self._prices)

    def _current(self, *, retiring: bool = False) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_LOOP_REQUIRED")
        if self._closed and not retiring:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_CLOSED")

    def _is_closed(self) -> bool:
        # Read after each await: retirement can close this owner while it is suspended.
        return self._closed

    async def recover_before_s9(self) -> None:
        """Retain original journal recovery without starting public market operations."""
        self._current()
        if self._recovery is None:
            if self._requests:
                raise NativePaperExecutionUnavailable(
                    "PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED"
                )
            self._recovery = self._loop.create_task(self._recover_orders())
            self._requests.add(self._recovery)
            self._recovery.add_done_callback(_task_finished)
        elif self._recovery not in self._requests:
            # Once only: a successful recovery was released; a failed one stays retained.
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED")
        recovery = self._recovery
        await asyncio.shield(recovery)
        self._current()
        self._requests.discard(recovery)

    async def _recover_orders(self) -> tuple[ExecutionReport, ...]:
        """Drain real durable effects before the original closed-obligations/S9 check."""
        reports = await self._engine.resume()
        self._current()
        deadline = self._clock.monotonic_ns() + self._wait_ns
        debts = await self._records.pending_primary_effects(deadline_ns=deadline)
        self._current()
        if not debts:
            return reports
        # The observed fill owns the debt. No delivery, approval, fill or
        # completion is supplied by this caller; each parent is replayed once.
        protected: set[DispatchKey] = set()
        for debt in debts:
            if debt.dispatch_key in protected or not any(
                effect.kind is EffectKind.PROTECT_FILL for effect in debt.effects
            ):
                continue
            await self._runtime.require_native_protection().recover_primary(
                debt.publication_id, debt.event_ordinal, deadline_ns=deadline
            )
            self._current()
            protected.add(debt.dispatch_key)
        # One genuine query per PRIMARY key closes the original whole debts
        # through the original atomic publisher. HELD still blocks the real S9
        # Source gate; this caller never manufactures READY.
        receiver = NativePaperPrimaryReceiver(self._runtime)
        for key in await receiver.open(deadline_ns=deadline):
            await receiver.verify(key)
            self._current()
        await receiver.finish()
        self._current()
        return reports

    async def start(self) -> None:
        self._current()
        if self._startup is None:
            self._startup = self._loop.create_task(self._start())
            self._startup.add_done_callback(_task_finished)
        await asyncio.shield(self._startup)
        self._current()

    async def _start(self) -> None:
        self._current()
        deadline = self._clock.monotonic_ns() + self._wait_ns
        await self._hub.start()
        if self._is_closed():
            return
        remaining = deadline - self._clock.monotonic_ns()
        if remaining <= 0:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_START_DEADLINE")
        ready = await self._hub.wait_until_ready(remaining / 1_000_000_000)
        if self._is_closed():
            return
        if not ready.ready:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_HUB_UNAVAILABLE")
        await self._start_market(deadline)

    async def _start_market(self, deadline: int) -> None:
        result = self._hub.watch(tuple(key.symbol for key in self._keys))
        if (
            result.unknown
            or result.not_trading
            or result.over_limit
            or {*result.added, *result.already} != {key.symbol for key in self._keys}
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ALL_SELECTED_KEYS_REQUIRED")
        kinds = (
            MarketEventKind.TOP,
            MarketEventKind.MARK,
            MarketEventKind.UNIVERSE,
            MarketEventKind.INVALIDATED,
            MarketEventKind.HEALTH,
        )
        self._subscription = self._hub.subscribe_events(
            kinds,
            tuple(key.symbol for key in self._keys),
            len(self._keys) * 4 + 3,
            FeedPolicy.CONFLATE_BY_KEY,
        )
        self._events = self._loop.create_task(self._read_events())
        self._events.add_done_callback(_task_finished)
        await self._wait_public_keys(deadline)
        if self._is_closed():
            return
        async with self._lock:
            if self._is_closed():
                return
            await self._observe_market(deadline)
        if self._is_closed():
            return
        self._started = True
        self._market = self._loop.create_task(self._market_events())
        self._market.add_done_callback(_task_finished)
        if self._dirty != self._observed_dirty:
            self._wake.set()

    async def _wait_public_keys(self, deadline_ns: int) -> None:
        while not self._is_closed():
            if self._last_error is not None:
                raise NativePaperExecutionUnavailable(
                    "PAPER_EXECUTION_PUBLIC_OBSERVATION_UNAVAILABLE"
                ) from self._last_error
            if all(self._hub.view.verdict(key.symbol).gate_open for key in self._keys):
                return
            remaining = deadline_ns - self._clock.monotonic_ns()
            if remaining <= 0:
                raise NativePaperExecutionUnavailable("PAPER_EXECUTION_PUBLIC_KEYS_UNAVAILABLE")
            async with asyncio.timeout(remaining / 1_000_000_000):
                await self._wake.wait()
            self._wake.clear()

    async def _read_events(self) -> None:
        subscription = self._subscription
        if subscription is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_EVENT_SUBSCRIPTION_REQUIRED")
        while not self._is_closed():
            try:
                event = await subscription.get()
            except FeedClosedError:
                if not self._is_closed():
                    self._last_error = NativePaperExecutionUnavailable(
                        "PAPER_EXECUTION_FEED_CLOSED"
                    )
                    self._wake.set()
                return
            if self._is_closed():
                return
            counters = subscription.counters
            if counters.dropped or counters.rejected:
                self._last_error = NativePaperExecutionUnavailable("PAPER_EXECUTION_EVENT_LOSS")
            if event.kind not in (
                MarketEventKind.TOP,
                MarketEventKind.MARK,
                MarketEventKind.UNIVERSE,
                MarketEventKind.INVALIDATED,
                MarketEventKind.HEALTH,
            ):
                continue
            self._dirty += 1
            self._wake.set()

    async def _market_events(self) -> None:
        while not self._is_closed():
            await self._wake.wait()
            self._wake.clear()
            if self._is_closed():
                return
            deadline = self._clock.monotonic_ns() + self._wait_ns
            try:
                async with self._lock:
                    if self._is_closed():
                        return
                    if self._dirty == self._observed_dirty:
                        continue
                    await self._observe_market(deadline)
                    dirty = self._last_market_dirty
                await self._bind_management(deadline)
                self._observed_dirty = max(self._observed_dirty, dirty)
            except (
                NativePaperFinancialUnavailableError,
                NativeManagementBusyError,
                PaperMarketUnavailableError,
                TimeoutError,
            ) as failure:
                self._last_error = failure
            except BaseException as failure:
                self._last_error = failure
                raise

    async def _bind_management(self, deadline_ns: int) -> None:
        # This runs on the same original request/MARKET Task after both native
        # serialization locks have exited. A DB wait is never a financial horizon.
        task = asyncio.current_task()
        if task is not self._market and task not in self._requests:
            raise NativePaperExecutionUnavailable("PAPER_MANAGEMENT_RETAINED_CALLER_REQUIRED")
        recovery: tuple[str, ...] = ()
        if self._management is not None:
            recovery = await self._management._owner.read_recovery_refs(  # noqa: SLF001 -- Original Core audit is the recovery index, including flat/removed covers.
                book=RiskBook.PAPER, segment=self._keys[0].segment, deadline_ns=deadline_ns
            )
            for reference in recovery:
                await recover_management_entry(self._management, reference, deadline_ns=deadline_ns)
        protection = self._runtime.require_native_protection()
        for cover in protection._owner.desk.covers():  # noqa: SLF001 -- Same actual protection graph, DATA only.
            if cover.trade.trade_id in recovery:
                continue
            if cover.trade.open_quantity <= 0:
                continue
            originals = tuple(
                row
                for key in self._records.load_keys()
                if key.purpose is DispatchPurpose.PRIMARY
                and (row := self._records.record(key)) is not None
                and row.trade_id == cover.trade.trade_id
                and row.client_id in cover.trade.entry_client_ids
            )
            if len(originals) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_MANAGEMENT_ORIGINAL_PRIMARY_AMBIGUOUS"
                )
            if originals[0].origin is GateOrigin.MANUAL:
                continue
            if self._management is None:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_MANAGEMENT_NATIVE_RUNTIME_REQUIRED"
                )
            await open_protected_primary(
                self._management,
                protection,
                self._financial,
                cover.trade.trade_id,
                deadline_ns=deadline_ns,
            )

    async def _observe_market(self, deadline_ns: int) -> None:
        # A closed market gate cancels already-working zero-fill entries before
        # any new observation/entry. A missing book must not block its own exit.
        await paper_entry_cancel.cancel_closed_entries(
            self._records, self._financial, self._hub, deadline_ns=deadline_ns
        )
        if any(not self._hub.view.verdict(key.symbol).gate_open for key in self._keys):
            # The actual Hub NoTrade remains visible to Risk. No matching frame,
            # financial observation or fresh coordinate exists while the gate is closed.
            return
        dirty = self._dirty
        snapshot = self._repository.machine_snapshot()
        if not snapshot.orders and not snapshot.dispatches and not snapshot.dispatch_states:
            result = await self._financial.observe_flat_market(
                self._runtime, deadline_ns=deadline_ns
            )
        elif snapshot.orders:
            result = await self._financial.refresh_market(self._runtime, deadline_ns=deadline_ns)
        else:
            result = await self._financial.observe_settings_market(
                self._runtime, deadline_ns=deadline_ns
            )
        self._last_market = result
        self._observed_coordinate = self._repository._financial_coordinate()  # noqa: SLF001 -- Exact original native owner association.
        self._last_market_dirty = dirty
        self._last_error = None

    async def _observe_market_unless_current(self, deadline_ns: int) -> None:
        """OBSERVE-ONCE-PER-SUBMIT-20261121: reuse the latest production observation while
        every fact it supplies is within its unchanged age limit and no financial FULL followed
        it; observe afresh otherwise. The TX1 read still judges every fact against its limit."""
        repository = self._repository
        unmoved = repository._financial_coordinate() == self._observed_coordinate  # noqa: SLF001 -- Exact original native owner association.
        now = RepositoryClock(repository).now_utc_ns()
        if not observation_current(self._last_market, now, self._facts_max_age_ns, unmoved=unmoved):
            await self._observe_market(deadline_ns)

    def _admit(self, intent: TradeIntent, deadline_ns: int) -> None:
        self._current()
        if (
            not self._started
            or type(intent) is not TradeIntent
            or intent.book is not RiskBook.PAPER
            or not _entry_origin_allowed(intent.origin)
            or intent.action not in NEW_TRADE_ACTIONS
            or intent.instrument_key not in self._keys
            or type(deadline_ns) is not int
            or deadline_ns <= self._clock.monotonic_ns()
        ):
            raise NativePaperExecutionUnavailable(
                "PAPER_EXECUTION_ORIGINAL_MANUAL_REQUEST_REQUIRED"
            )
        subscription = self._subscription
        if self._events is not None and self._events.done() and not self._closed:
            error = self._events.exception()
            if error is not None:
                raise NativePaperExecutionUnavailable(
                    "PAPER_EXECUTION_EVENT_READER_FAILED"
                ) from error
        if (
            subscription is None
            or subscription.closed
            or subscription.counters.dropped
            or subscription.counters.rejected
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_PUBLIC_OBSERVATION_UNAVAILABLE")

    async def _retain[T](self, operation: Coroutine[object, object, T]) -> T:
        receiver = self._entry_used_receiver
        if receiver is not None:
            return await self._retain_entry_used(operation, receiver)
        requests = self._requests
        task = self._loop.create_task(operation)
        requests.add(task)
        # Observe logging only. The SAME ledger retains the actual Task/result
        # until the waiting caller receives it or physical retirement drains it.
        task.add_done_callback(_task_finished)
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError:
            raise
        except BaseException:
            if task.done():
                requests.discard(task)
            raise
        else:
            requests.discard(task)
            return result

    async def _retain_entry_used[T](
        self, operation: Coroutine[object, object, T], receiver: EntryUsedReceiver[object]
    ) -> T:
        # This is the existing request Task creation point, BEFORE admission.
        # There is no child Task around a prepared loan or repository commit.
        requests = self._requests
        financial: asyncio.Future[T] = self._loop.create_future()
        financial.add_done_callback(observe_financial)
        cell = EntryUsedCell(financial, receiver, self._clock, self._record_entry_used_completion)
        task = self._loop.create_task(run_entry_used_request(operation, cell))
        requests.add(task)
        task.add_done_callback(
            lambda done: observe_entry_used_task(
                done, cell, requests, operation, self._record_entry_used_debt
            )
        )
        try:
            result = await asyncio.shield(financial)
        except asyncio.CancelledError:
            # The SAME request/cell owns financial and auxiliary completion.
            raise
        except BaseException:
            cell.observed = True
            if task.done():
                requests.discard(task)
            raise
        else:
            cell.observed = True
            if task.done():
                requests.discard(task)
            return result

    @property
    def entry_used_replay_needed(self) -> EntryUsedReplayNeeded | None:
        """Detached recovery DATA, never readiness or a CoreAudit acknowledgment."""
        return self._entry_used_replay_needed

    def entry_used_generation_snapshot(self) -> EntryUsedGenerationSnapshot:
        self._current()
        frontier = self._entry_used_replay_needed
        if frontier is None:
            raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_NOT_CONFIGURED")
        return frontier.generation

    def clear_entry_used_replay(
        self,
        snapshot: EntryUsedGenerationSnapshot,
        *,
        page: EntryUsedSourcePage,
        progress: EntryUsedCoreProgressPort | None,
        paper_ack: tuple[int, int] | None,
    ) -> EntryUsedRecoveryCut:
        self._current()
        frontier = self._entry_used_replay_needed
        if frontier is None:
            raise EntryUsedUnavailableError("ENTRY_USED_RECOVERY_NOT_CONFIGURED")
        cut = joined_entry_used_recovery_cut(
            frontier.generation, snapshot, page=page, progress=progress, paper_ack=paper_ack
        )
        self._entry_used_replay_needed = replace(
            frontier, last_error=None, full_replay_needed=False, last_clear=cut
        )
        return cut

    def _record_entry_used_completion(self) -> None:
        # This remains live during retirement of the SAME retained request; a
        # close cannot erase a physical ENTRY's completed recovery obligation.
        frontier = self._entry_used_replay_needed
        if frontier is not None:
            generation = replace(frontier.generation, revision=frontier.generation.revision + 1)
            self._entry_used_replay_needed = replace(
                frontier, generation=generation, full_replay_needed=True
            )

    def _record_entry_used_debt(self, error: BaseException) -> None:
        frontier = self._entry_used_replay_needed
        if frontier is not None:
            self._entry_used_replay_needed = replace(
                frontier, last_error=error, full_replay_needed=True
            )

    async def submit(
        self,
        intent: TradeIntent,
        *,
        deadline_ns: int,
        pending_plan_fire: PendingPlanFire | None = None,
    ) -> ExecutionReport:
        self._admit(intent, deadline_ns)
        if intent.action not in NEW_TRADE_ACTIONS:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ENTRY_REQUIRED")
        if pending_plan_fire is not None:
            return await self._retain(self._submit(intent, deadline_ns, pending_plan_fire))
        if intent.plan_id is not None:
            raise NativePaperExecutionUnavailable("PAPER_CONDITIONAL_FIRE_REQUIRED")
        return await self._retain(self._submit(intent, deadline_ns))

    async def submit_tool(self, intent: TradeIntent, *, deadline_ns: int) -> ToolSubmission:
        self._admit(intent, deadline_ns)
        if intent.origin is not IntentOrigin.AI:
            raise NativePaperExecutionUnavailable("PAPER_TOOL_AI_ORIGIN_REQUIRED")
        return await self._retain(self._submit_result(intent, deadline_ns))

    async def _submit(
        self,
        intent: TradeIntent,
        deadline_ns: int,
        pending_plan_fire: PendingPlanFire | None = None,
    ) -> ExecutionReport:
        if pending_plan_fire is not None:
            with self._plans.bind_pending_plan_fire(intent, pending_plan_fire):
                return (await self._submit_result(intent, deadline_ns)).report
        return (await self._submit_result(intent, deadline_ns)).report

    async def _submit_result(self, intent: TradeIntent, deadline_ns: int) -> ToolSubmission:
        self._admit(intent, deadline_ns)
        captured = await self._plans.capture_entry(intent, deadline_ns=deadline_ns)
        try:
            result = await self._submit_captured_result(intent, deadline_ns)
            dirty = self._last_market_dirty
            await self._bind_management(deadline_ns)
            self._observed_dirty = max(self._observed_dirty, dirty)
            return result
        finally:
            self._plans.retire_entry(captured)

    async def _submit_captured_result(
        self, intent: TradeIntent, deadline_ns: int
    ) -> ToolSubmission:
        from trader.sys.service.tool_intake import ToolSubmission  # noqa: PLC0415 -- DATA return avoids a composition import cycle.

        async with self._lock:
            self._admit(intent, deadline_ns)
            await self._observe_market(deadline_ns)
            # FRESH-FACTS-AT-RECHECK-20261121: every read the risk engine must take again (a
            # retry after a Stale commit, the recheck loop) first runs this same production
            # observation, taken afresh. OBSERVE-ONCE-PER-SUBMIT-20261121: the TX1 plan reuses
            # the recheck's observation while its facts are within their limits.
            with retry_observation(
                partial(self._observe_market, deadline_ns),
                before_tx1=partial(self._observe_market_unless_current, deadline_ns),
            ):
                await self._intake.evaluate(intent, self._occupancy.occupied(intent))
                # The engine rechecks the answer against the CURRENT state, so it gets a fresh
                # market observation (the same production step), not the facts of the
                # start-of-submit observation; every limit is unchanged.
                await self._observe_market(deadline_ns)
                report = await self._engine.submit(intent, deadline_ns=deadline_ns)
                final = self._intake.latest(intent)
                verdict = None if final is None or final.answer is None else final.answer.verdict
                return ToolSubmission(verdict, report)

    async def evaluate(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        self._admit(intent, deadline_ns)
        return await self._retain(self._evaluate(intent, deadline_ns))

    async def _evaluate(self, intent: TradeIntent, deadline_ns: int) -> IntakeResult:
        async with self._lock:
            self._admit(intent, deadline_ns)
            await self._observe_market(deadline_ns)
            result = await self._intake.evaluate(intent, self._occupancy.occupied(intent))
            dirty = self._last_market_dirty
        await self._bind_management(deadline_ns)
        self._observed_dirty = max(self._observed_dirty, dirty)
        return result

    async def prepare_settings(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:
        self._admit(intent, deadline_ns)
        return await self._retain(self._prepare_settings(intent, deadline_ns))

    async def _prepare_settings(self, intent: TradeIntent, deadline_ns: int) -> SettingsOutcome:
        async with self._lock:
            self._admit(intent, deadline_ns)
            await self._observe_market(deadline_ns)
            await self._intake.evaluate(intent, self._occupancy.occupied(intent))
            result = await self._settings.prepare(intent, deadline_ns=deadline_ns)
            dirty = self._last_market_dirty
        await self._bind_management(deadline_ns)
        self._observed_dirty = max(self._observed_dirty, dirty)
        return result

    @property
    def risk(self) -> RiskEngine:
        self._current()
        return self._preview.risk

    @property
    def started(self) -> bool:
        self._current()
        return self._started

    @property
    def observation_error(self) -> str | None:
        self._current(retiring=True)
        return None if self._last_error is None else type(self._last_error).__name__

    @property
    def pending(self) -> int:
        self._current(retiring=True)
        closing = self._closing
        return sum(task is not closing and not task.done() for task in self._requests)

    def state(self) -> tuple[bool, int]:
        """Detached state (started, retained unfinished Tasks), never an owner reference."""
        self._current()
        return self._started, sum(not task.done() for task in self._requests)

    async def close(self) -> None:
        errors = await self.drain()
        if errors:
            raise BaseExceptionGroup("PAPER execution retained operation failures", errors)

    async def drain(self) -> tuple[BaseException, ...]:
        """Return prior errors only after this owner's original physical retirement."""
        self._current(retiring=True)
        closing = self._closing
        if closing is None:
            self._closed = True
            closing = self._loop.create_task(self._close(self._requests))
            self._closing = closing
            self._requests.add(closing)
            closing.add_done_callback(_task_finished)
        return await asyncio.shield(closing)

    async def _close(self, requests: set[asyncio.Task[object]]) -> tuple[BaseException, ...]:
        errors: list[BaseException] = []
        # This Task is the one retirement Task (self._closing); it never joins itself.
        retirement = asyncio.current_task()
        self._wake.set()
        if self._subscription is not None:
            self._subscription.close()
        tasks = tuple(
            dict.fromkeys(
                task
                for task in (self._startup, self._events, self._market, *requests)
                if task is not None and task is not retirement
            )
        )
        if tasks:
            outcomes = await asyncio.gather(
                *(asyncio.shield(task) for task in tasks), return_exceptions=True
            )
            for value in outcomes:
                if isinstance(value, EntryUsedCell):
                    # Idempotent original receiver replay uses the SAME deadline;
                    # only its actual receipt permits releasing this cell.
                    if value.debt and not value.observed:
                        await value.deliver()
                    errors.extend(value.errors)
                    debt_error = value.retry_error or value.error
                    if debt_error is not None:
                        self._record_entry_used_debt(debt_error)
                elif isinstance(value, BaseException):
                    errors.append(value)
        # A request observer can finish while its Source still owns a retained
        # MARKET/receiver child. Drain the physical owner even with no request
        # Tasks left in this facade.
        try:
            await self._financial.quiesce_economic()
        except BaseException as failure:
            if errors:
                raise BaseExceptionGroup(
                    "PAPER execution physical retirement held", [*errors, failure]
                ) from None
            raise
        frontier = self._entry_used_replay_needed
        if (
            frontier is not None
            and frontier.last_error is not None
            and all(frontier.last_error is not error for error in errors)
        ):
            errors.append(frontier.last_error)
        requests.clear()
        self._admission.close()
        self._settings.close()
        self._prices.close()
        return tuple(errors)


def _selected_parts(preview: NativePaperInputs) -> paper_inputs.NativePaperInputParts:
    parts = preview.parts
    if not parts.keys:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SELECTED_KEYS_REQUIRED")
    return parts
