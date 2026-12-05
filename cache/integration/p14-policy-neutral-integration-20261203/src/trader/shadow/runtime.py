"""One bounded forward shadow coordinator on the original VenueCore at STRESS.

There is no transport, dispatch, reservation, scheduler or financial Store here.
Every leg is a private SIMULATION instance of the same original matching code.
Original event coordinates and captured clocks are supplied by the source owner.
The shared governor is consumed, never measured again. Durable data goes only to
the original Store sink; cancellation collects its bounded owned append before
installing completed results and propagating cancellation.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from typing import TYPE_CHECKING, Final

from trader.shadow.ledger import (
    ShadowBatch,
    ShadowGap,
    ShadowLedger,
    ShadowRegistration,
    ShadowResult,
    ShadowTrigger,
)
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    AlgoStatus,
    OrderStatus,
    Side,
    to_decimal,
)
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_results import PaperResultQuality
from trader_domain.paper_twin import paper_twin_key, twin_pair
from trader_domain.risk_intent import IntentKey, RiskBook, trade_intent_id
from trader_domain.shadow_admission import AdmissionDecision, ShadowWork, admit_shadow_work
from trader_domain.shadow_thinning import (
    MAX_REF_CHARS,
    CapDecision,
    GovernorVerdict,
    ShadowInstance,
    ShadowObservation,
    admit_studies,
    admit_variants,
    exchange_hour,
)
from trader_domain.venue_core import CoreSnapshot, VenueCore

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock
    from trader_domain.venue_core import CoreAlgo, CoreFill, CoreOrder, CoreTrade, MarketFrame
    from trader_domain.venue_models import AlgoRequest, OrderRequest
    from trader_domain.venue_profile import VenueProfile
    from trader_domain.venues import InstrumentKey

_MONEY: Final = Context(prec=400)
_REPORT: Final = Context(prec=DECIMAL_MAX_DIGITS)
_BPS: Final = Decimal(10_000)
_WORKING: Final = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})


def _ref(value: object) -> None:
    if (
        type(value) is not str
        or not 1 <= len(value) <= MAX_REF_CHARS
        or not value.isascii()
        or not value.isprintable()
    ):
        raise ValueError("an original printable source reference is required")


def _positive(value: Decimal) -> None:
    paper_decimal_text(value)
    if value <= 0:
        raise ValueError("a positive original Decimal is required")


def _forward_flag(value: object) -> None:
    if type(value) is not bool:
        raise TypeError("forward-only is an explicit original feature-history flag")


def _utc_ns(value: object) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("the original source-clock UTC nanoseconds are required")


def simulation_key(original: IntentKey) -> IntentKey:
    """Original decision fields retained; only its private simulated book changes."""
    return IntentKey.model_validate({**dict(original), "book": RiskBook.SIMULATION}, strict=True)


def _opportunity(key: IntentKey) -> tuple[object, str, str]:
    return key.venue, key.symbol, key.trigger_ref


def _paper_key(original: IntentKey) -> IntentKey:
    if original.book is RiskBook.LIVE:
        return paper_twin_key(original)
    if original.book is not RiskBook.PAPER:
        raise ValueError("an original LIVE/PAPER decision is required for PAPER twin attribution")
    return original


@dataclass(frozen=True, slots=True)
class ShadowModel:
    cost_model_version: str
    haircut_bps: Decimal

    def __post_init__(self) -> None:
        _ref(self.cost_model_version)
        if type(self.haircut_bps) is not Decimal or to_decimal(self.haircut_bps) < 0:
            raise ValueError("the supplied BT19 haircut must be a nonnegative Decimal")


@dataclass(frozen=True, slots=True)
class ShadowCapital:
    wallet: Decimal
    isolated_collateral: Decimal
    leverage: int


@dataclass(frozen=True, slots=True)
class ShadowRunSpec:
    run_ref: str
    lineage_ref: str
    instance: ShadowInstance
    intent_key: IntentKey
    risk_budget: Decimal
    profile: VenueProfile
    capital: ShadowCapital
    forward_only: bool

    def __post_init__(self) -> None:
        _ref(self.run_ref)
        _ref(self.lineage_ref)
        _positive(self.risk_budget)
        _forward_flag(self.forward_only)
        if (
            self.profile.capabilities.scope.book is not RiskBook.SIMULATION
            or self.profile.maker_queue is None
            or self.profile.maker_queue.profile != "STRESS"
            or self.intent_key.venue is not self.profile.key.segment
            or self.intent_key.symbol != self.profile.key.symbol
        ):
            raise ValueError("shadow legs require original matching identity and SIMULATION STRESS")


@dataclass(frozen=True, slots=True)
class ShadowStudy:
    """Original window identity and source UTC; exchange milliseconds label thinning only."""

    study_ref: str
    cluster_ref: str
    trigger_exchange_ms: int
    window_ref: str
    trigger_utc_ns: int
    work: ShadowWork
    model: ShadowModel
    champion: ShadowRunSpec
    variants: tuple[ShadowRunSpec, ...]

    def __post_init__(self) -> None:
        _ref(self.study_ref)
        _ref(self.cluster_ref)
        _ref(self.window_ref)
        _utc_ns(self.trigger_utc_ns)
        exchange_hour(self.trigger_exchange_ms)
        runs = (self.champion, *self.variants)
        if self.champion.instance is not ShadowInstance.SH_1:
            raise ValueError("the paired champion is the original SH-1 twin")
        if not self.variants or len({run.run_ref for run in runs}) != len(runs):
            raise ValueError("a paired study needs distinct original run references")
        if any(run.profile != self.champion.profile for run in self.variants):
            raise ValueError("both sides must use the same original STRESS profile and fill model")
        if any(
            _opportunity(run.intent_key) != _opportunity(self.champion.intent_key)
            for run in self.variants
        ):
            raise ValueError("paired variants must share the original causal opportunity")


@dataclass(frozen=True, slots=True)
class ShadowCaps:
    max_variants: int
    max_studies: int
    measurement_ref: str

    def __post_init__(self) -> None:
        _ref(self.measurement_ref)
        admit_variants(0, self.max_variants)
        admit_studies(0, self.max_studies)


@dataclass(frozen=True, slots=True)
class ShadowChampionAudit:
    """Original PAPER economic cuts and the source owner's unrounded trigger/window facts."""

    opening: CoreSnapshot
    snapshot: CoreSnapshot
    original_intent: IntentKey
    window_ref: str
    trigger_utc_ns: int
    related_intents: tuple[IntentKey, ...]
    risk_budget: Decimal
    settlement_asset: str
    cost_model_version: str
    source_ref: str
    quality: PaperResultQuality

    def __post_init__(self) -> None:
        _positive(self.risk_budget)
        _ref(self.cost_model_version)
        _ref(self.source_ref)
        _ref(self.window_ref)
        _utc_ns(self.trigger_utc_ns)
        if (
            self.quality is not PaperResultQuality.COMPLETE
            or self.snapshot.profile.capabilities.scope.book is not RiskBook.PAPER
            or self.opening.profile != self.snapshot.profile
            or self.opening.quantity != 0
            or self.snapshot.quantity != 0
            or self.snapshot.last_time_ns < self.opening.last_time_ns
            or self.settlement_asset != self.snapshot.profile.margin_asset
            or self.snapshot.profile.maker_queue is None
            or self.snapshot.profile.maker_queue.profile != "STRESS"
            or not self.snapshot.fill_audits
        ):
            raise ValueError("the champion reference requires actual original STRESS FillAudit")
        entry_id = trade_intent_id(_paper_key(self.original_intent))
        ids: set[str] = set()
        for key in self.related_intents:
            if key.strategy_version_id != self.original_intent.strategy_version_id or _opportunity(
                key
            ) != _opportunity(self.original_intent):
                raise ValueError("PAPER episode contains a different causal opportunity")
            ids.add(trade_intent_id(_paper_key(key)))
        if entry_id not in ids:
            raise ValueError("PAPER episode is missing its original entry decision")
        if (
            self.snapshot.fills[: len(self.opening.fills)] != self.opening.fills
            or self.snapshot.income[: len(self.opening.income)] != self.opening.income
        ):
            raise ValueError("PAPER economic cuts do not share the original history")
        orders = {row.order_id: row for row in self.snapshot.orders}
        delta = self.snapshot.fills[len(self.opening.fills) :]
        if not delta or any(
            orders[fill.order_id].request.dispatch_key.intent_id not in ids for fill in delta
        ):
            raise ValueError("PAPER economic window has unattributed episode fills")
        if not any(
            orders[fill.order_id].request.dispatch_key.intent_id == entry_id for fill in delta
        ):
            raise ValueError("PAPER economic window is missing its entry fill")
        with localcontext(_MONEY):
            quantity = sum(
                (
                    fill.quantity
                    if orders[fill.order_id].request.side is Side.BUY
                    else -fill.quantity
                    for fill in delta
                ),
                Decimal(0),
            )
        if quantity != 0:
            raise ValueError("PAPER episode fill quantities do not close independently")

    def economics(self) -> tuple[tuple[CoreFill, ...], Decimal]:
        """Original attributed native PnL, commissions and funding in settlement units."""
        fills = self.snapshot.fills[len(self.opening.fills) :]
        income = self.snapshot.income[len(self.opening.income) :]
        with localcontext(_MONEY):
            net = sum((fill.realized_pnl - fill.commission for fill in fills), Decimal(0))
            net += sum((row.amount for row in income), Decimal(0))
        return fills, net


@dataclass(slots=True)
class _Run:
    spec: ShadowRunSpec
    core: VenueCore
    quality: PaperResultQuality = PaperResultQuality.COMPLETE

    def copy(self, clock: Clock) -> _Run:
        capital = self.spec.capital
        copied = VenueCore.restore_snapshot(
            self.core.export_state(),
            self.core.clock,
            initial_wallet=capital.wallet,
            initial_collateral=capital.isolated_collateral,
            initial_leverage=capital.leverage,
        )
        copied.clock = clock
        return _Run(self.spec, copied, self.quality)


@dataclass(slots=True)
class _Study:
    spec: ShadowStudy
    runs: dict[str, _Run]
    champion_audit: ShadowChampionAudit | None = None

    def copy(self, clock: Clock) -> _Study:
        return _Study(
            self.spec, {ref: run.copy(clock) for ref, run in self.runs.items()}, self.champion_audit
        )


class ShadowEngine:
    def __init__(self, ledger: ShadowLedger, caps: ShadowCaps, *, lifetime_clock: Clock) -> None:
        self._ledger, self._caps = ledger, caps
        self._lifetime_clock = lifetime_clock
        self._studies: dict[str, _Study] = {}
        self._closed = False
        self._busy = False
        self._idle = asyncio.Event()
        self._idle.set()
        self._pending_append: asyncio.Task[None] | None = None
        self._append_error: BaseException | None = None

    @property
    def append_pending(self) -> bool:
        return self._pending_append is not None

    @property
    def append_error(self) -> BaseException | None:
        return self._append_error

    def _check(self, deadline_ns: int) -> None:
        if self._closed or self._busy:
            raise RuntimeError("shadow owner is closed or has one original append in flight")
        if type(deadline_ns) is not int or self._lifetime_clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original shadow operation deadline expired")

    def _copy(self, clock: Clock) -> dict[str, _Study]:
        return {ref: study.copy(clock) for ref, study in self._studies.items()}

    async def _publish(
        self, candidate: dict[str, _Study], batch: ShadowBatch | None, *, deadline_ns: int
    ) -> None:
        if self._lifetime_clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original shadow operation deadline expired before publication")
        if batch is None:
            self._studies = candidate
            return
        self._busy = True
        self._idle.clear()
        task = asyncio.create_task(self._ledger.append(batch, deadline_ns=deadline_ns))
        self._pending_append = task
        cancelled = False
        try:
            while True:
                try:
                    await asyncio.shield(task)
                    break
                except asyncio.CancelledError:
                    if task.done():
                        task.result()
                    cancelled = True
            self._studies = candidate
        except BaseException as error:
            if not isinstance(error, asyncio.CancelledError) or task.cancelled():
                self._append_error = error
            raise
        finally:
            self._pending_append = None
            self._busy = False
            self._idle.set()
        if cancelled:
            raise asyncio.CancelledError

    @staticmethod
    def _admitted(study: ShadowStudy, governor: GovernorVerdict) -> bool:
        for run in (study.champion, *study.variants):
            if run.forward_only and study.work is not ShadowWork.LIVE_FORWARD:
                return False
            if (
                admit_shadow_work(run.instance, study.work, governor).decision
                is not AdmissionDecision.ADMIT
            ):
                return False
        return True

    @staticmethod
    def _trigger(
        study: ShadowStudy, run: ShadowRunSpec, key: IntentKey, reason: str
    ) -> ShadowTrigger:
        return ShadowTrigger(
            study.study_ref,
            run.run_ref,
            key,
            study.trigger_exchange_ms,
            study.window_ref,
            study.trigger_utc_ns,
            reason,
        )

    async def start(
        self, study: ShadowStudy, clock: Clock, governor: GovernorVerdict, *, deadline_ns: int
    ) -> bool:
        self._check(deadline_ns)
        if study.study_ref in self._studies:
            raise ValueError("study is already active")
        specs = (study.champion, *study.variants)
        active_refs = {ref for held in self._studies.values() for ref in held.runs}
        if active_refs.intersection(run.run_ref for run in specs):
            raise ValueError("run reference already belongs to an active study")
        admitted = (
            self._admitted(study, governor)
            and admit_variants(len(study.variants), self._caps.max_variants) is CapDecision.ADMIT
            and admit_studies(len(self._studies) + 1, self._caps.max_studies) is CapDecision.ADMIT
        )
        candidate = dict(self._studies)
        registrations: tuple[ShadowRegistration, ...] = ()
        if admitted:
            runs = {
                run.run_ref: _Run(
                    run,
                    VenueCore(
                        run.profile,
                        clock,
                        wallet=run.capital.wallet,
                        isolated_collateral=run.capital.isolated_collateral,
                        leverage=run.capital.leverage,
                    ),
                )
                for run in specs
            }
            candidate[study.study_ref] = _Study(study, runs)
            registrations = tuple(
                ShadowRegistration(
                    study.study_ref,
                    run.run_ref,
                    run.lineage_ref,
                    study.cluster_ref,
                    run.intent_key,
                    trade_intent_id(simulation_key(run.intent_key)),
                    twin_pair(run.intent_key) if run.intent_key.book is RiskBook.LIVE else None,
                    study.trigger_exchange_ms,
                    study.window_ref,
                    study.trigger_utc_ns,
                    study.model.cost_model_version,
                    study.model.haircut_bps,
                )
                for run in specs
            )
        batch = self._ledger.batch(
            registrations=registrations,
            raw_triggers=tuple(
                self._trigger(study, run, run.intent_key, "ADMITTED" if admitted else "REFUSED")
                for run in specs
            ),
        )
        await self._publish(candidate, batch, deadline_ns=deadline_ns)
        return admitted

    def snapshot(self, run_ref: str) -> CoreSnapshot:
        study, run = self._run(self._studies, run_ref)
        if run_ref == study.spec.champion.run_ref and study.champion_audit is not None:
            return study.champion_audit.snapshot.detached()
        return run.core.export_state()

    @staticmethod
    def _champion(study: ShadowStudy, audit: ShadowChampionAudit, through_utc_ns: int) -> None:
        expected = study.champion.profile.model_dump(mode="python")
        actual = audit.snapshot.profile.model_dump(mode="python")
        actual["capabilities"]["scope"]["book"] = RiskBook.SIMULATION
        if (
            audit.cost_model_version != study.model.cost_model_version
            or actual != expected
            or audit.original_intent != study.champion.intent_key
            or audit.risk_budget != study.champion.risk_budget
            or audit.settlement_asset != study.champion.profile.margin_asset
            or audit.window_ref != study.window_ref
            or audit.trigger_utc_ns != study.trigger_utc_ns
            or not audit.opening.last_time_ns <= audit.trigger_utc_ns <= audit.snapshot.last_time_ns
            or audit.snapshot.last_time_ns > through_utc_ns
        ):
            raise ValueError("original champion twin model/profile differs from the paired study")

    async def use_champion_audit(
        self,
        study_ref: str,
        audit: ShadowChampionAudit,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> None:
        """Consume an available original twin instead of re-marking SH-1 again."""
        self._check(deadline_ns)
        candidate = self._copy(clock)
        study = candidate[study_ref]
        if not self._admitted(study.spec, governor):
            raise ValueError("the original governor has not admitted champion audit consumption")
        self._champion(study.spec, audit, clock.now_utc_ns())
        study.champion_audit = audit
        await self._publish(candidate, None, deadline_ns=deadline_ns)

    @staticmethod
    def _run(studies: dict[str, _Study], run_ref: str) -> tuple[_Study, _Run]:
        for study in studies.values():
            if run_ref in study.runs:
                return study, study.runs[run_ref]
        raise KeyError(run_ref)

    async def _market(
        self,
        key: InstrumentKey,
        clock: Clock,
        governor: GovernorVerdict,
        change: Callable[[VenueCore], object],
        source_ref: str,
        *,
        deadline_ns: int,
    ) -> None:
        self._check(deadline_ns)
        candidate = self._copy(clock)
        gaps: list[ShadowGap] = []
        for study in candidate.values():
            if study.spec.champion.profile.key != key:
                continue
            if not self._admitted(study.spec, governor):
                for run in study.runs.values():
                    run.quality = PaperResultQuality.INCOMPLETE
                gaps.append(ShadowGap(study.spec.study_ref, source_ref, tuple(study.runs)))
                continue
            for ref, run in study.runs.items():
                if ref != study.spec.champion.run_ref or study.champion_audit is None:
                    change(run.core)
        batch = self._ledger.batch(gaps=tuple(gaps)) if gaps else None
        await self._publish(candidate, batch, deadline_ns=deadline_ns)

    async def observe(
        self,
        key: InstrumentKey,
        frame: MarketFrame,
        book_sequence: int,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> None:
        await self._market(
            key,
            clock,
            governor,
            lambda core: core.observe(frame, book_sequence=book_sequence),
            f"book:{book_sequence}",
            deadline_ns=deadline_ns,
        )

    async def trade(
        self,
        key: InstrumentKey,
        trade: CoreTrade,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> None:
        await self._market(
            key,
            clock,
            governor,
            lambda core: core.observe_trade(trade),
            trade.source_event_ref,
            deadline_ns=deadline_ns,
        )

    @staticmethod
    def _request(run: _Run, key: IntentKey, request: OrderRequest | AlgoRequest) -> None:
        if (
            key.strategy_version_id != run.spec.intent_key.strategy_version_id
            or key.book is not run.spec.intent_key.book
            or _opportunity(key) != _opportunity(run.spec.intent_key)
            or key.venue is not run.spec.profile.key.segment
            or key.symbol != run.spec.profile.key.symbol
            or request.scope != run.spec.profile.capabilities.scope
            or request.key != run.spec.profile.key
            or request.dispatch_key.intent_id != trade_intent_id(simulation_key(key))
            or request.envelope is not None
        ):
            raise ValueError("original simulated request identity/scope required")

    async def _action[T](
        self,
        run_ref: str,
        key: IntentKey,
        clock: Clock,
        governor: GovernorVerdict,
        action: Callable[[VenueCore], T],
        *,
        deadline_ns: int,
    ) -> T | None:
        self._check(deadline_ns)
        candidate = self._copy(clock)
        study, run = self._run(candidate, run_ref)
        admitted = self._admitted(study.spec, governor)
        if run_ref == study.spec.champion.run_ref and study.champion_audit is not None:
            admitted = False
        result = action(run.core) if admitted else None
        batch = self._ledger.batch(
            raw_triggers=(
                self._trigger(study.spec, run.spec, key, "ADMITTED" if admitted else "REFUSED"),
            )
        )
        await self._publish(candidate, batch, deadline_ns=deadline_ns)
        return result

    async def order(
        self,
        run_ref: str,
        intent_key: IntentKey,
        request: OrderRequest,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> CoreOrder | None:
        _, run = self._run(self._studies, run_ref)
        self._request(run, intent_key, request)
        return await self._action(
            run_ref,
            intent_key,
            clock,
            governor,
            lambda core: core.accept(request),
            deadline_ns=deadline_ns,
        )

    async def conditional(
        self,
        run_ref: str,
        intent_key: IntentKey,
        request: AlgoRequest,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> CoreAlgo | None:
        _, run = self._run(self._studies, run_ref)
        self._request(run, intent_key, request)
        return await self._action(
            run_ref,
            intent_key,
            clock,
            governor,
            lambda core: core.conditional(request),
            deadline_ns=deadline_ns,
        )

    async def cancel(
        self,
        run_ref: str,
        order_id: str,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> CoreOrder | None:
        _, run = self._run(self._studies, run_ref)
        return await self._action(
            run_ref,
            run.spec.intent_key,
            clock,
            governor,
            lambda core: core.cancel(order_id),
            deadline_ns=deadline_ns,
        )

    async def cancel_conditional(
        self,
        run_ref: str,
        algo_id: str,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> CoreAlgo | None:
        _, run = self._run(self._studies, run_ref)
        return await self._action(
            run_ref,
            run.spec.intent_key,
            clock,
            governor,
            lambda core: core.cancel_conditional(algo_id),
            deadline_ns=deadline_ns,
        )

    async def funding(
        self,
        key: InstrumentKey,
        transaction_id: str,
        rate: Decimal,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
    ) -> None:
        await self._market(
            key,
            clock,
            governor,
            lambda core: core.funding(transaction_id, rate, utc_ns=clock.now_utc_ns()),
            transaction_id,
            deadline_ns=deadline_ns,
        )

    async def mark_gap(
        self, key: InstrumentKey, source_ref: str, clock: Clock, *, deadline_ns: int
    ) -> None:
        self._check(deadline_ns)
        _ref(source_ref)
        candidate = self._copy(clock)
        gaps: list[ShadowGap] = []
        for study in candidate.values():
            if study.spec.champion.profile.key == key:
                for run in study.runs.values():
                    run.quality = PaperResultQuality.INCOMPLETE
                gaps.append(ShadowGap(study.spec.study_ref, source_ref, tuple(study.runs)))
        await self._publish(
            candidate, self._ledger.batch(gaps=tuple(gaps)), deadline_ns=deadline_ns
        )

    @staticmethod
    def _result(
        study: ShadowStudy,
        run: _Run,
        snapshot: CoreSnapshot,
        source_ref: str,
        *,
        aborted: bool = False,
        economic_result: tuple[tuple[CoreFill, ...], Decimal] | None = None,
    ) -> ShadowResult:
        complete = (
            not aborted
            and run.quality is PaperResultQuality.COMPLETE
            and bool(snapshot.fills)
            and snapshot.quantity == 0
            and not any(order.status in _WORKING for order in snapshot.orders)
            and not any(algo.status is AlgoStatus.NEW for algo in snapshot.algos)
        )
        observation = None
        quality = run.quality if not aborted else PaperResultQuality.UNKNOWN
        if complete:
            with localcontext(_MONEY):
                fills = snapshot.fills if economic_result is None else economic_result[0]
                cost = sum(
                    (
                        run.core.margin_value(fill.quantity, fill.price)
                        * study.model.haircut_bps
                        / _BPS
                        for fill in fills
                    ),
                    Decimal(0),
                )
                native_net = (
                    snapshot.wallet - run.spec.capital.wallet
                    if economic_result is None
                    else economic_result[1]
                )
                net = native_net - cost
            with localcontext(_REPORT):
                net_r = net / run.spec.risk_budget
            observation = ShadowObservation(
                run.spec.lineage_ref,
                run.spec.instance,
                study.cluster_ref,
                run.spec.profile.key.symbol,
                study.trigger_exchange_ms,
                net_r,
            )
        elif quality is PaperResultQuality.COMPLETE:
            quality = PaperResultQuality.UNKNOWN
        return ShadowResult(
            study.study_ref,
            run.spec.run_ref,
            study.model.cost_model_version,
            study.model.haircut_bps,
            quality,
            source_ref,
            snapshot,
            observation,
        )

    async def finish(
        self,
        study_ref: str,
        clock: Clock,
        governor: GovernorVerdict,
        *,
        deadline_ns: int,
        champion_audit: ShadowChampionAudit | None = None,
    ) -> tuple[ShadowResult, ...]:
        self._check(deadline_ns)
        study = self._studies[study_ref]
        if not self._admitted(study.spec, governor):
            raise ValueError("the original governor has not admitted shadow completion")
        champion_audit = champion_audit if champion_audit is not None else study.champion_audit
        results: list[ShadowResult] = []
        for ref, run in study.runs.items():
            snapshot = run.core.export_state()
            source_ref = f"shadow-cut:{clock.now_utc_ns()}"
            economic_result = None
            if ref == study.spec.champion.run_ref and champion_audit is not None:
                self._champion(study.spec, champion_audit, clock.now_utc_ns())
                snapshot = champion_audit.snapshot
                economic_result = champion_audit.economics()
                source_ref = champion_audit.source_ref
            if (
                snapshot.quantity
                or any(order.status in _WORKING for order in snapshot.orders)
                or any(algo.status is AlgoStatus.NEW for algo in snapshot.algos)
            ):
                raise ValueError("actual shadow exposure/orders must terminate before completion")
            results.append(
                self._result(
                    study.spec,
                    run,
                    snapshot,
                    source_ref,
                    economic_result=economic_result,
                )
            )
        candidate = dict(self._studies)
        del candidate[study_ref]
        frozen = tuple(results)
        await self._publish(candidate, self._ledger.batch(results=frozen), deadline_ns=deadline_ns)
        return frozen

    async def close(self, clock: Clock, *, deadline_ns: int) -> None:
        self._closed = True
        cancelled = False
        remaining_ns = deadline_ns - self._lifetime_clock.monotonic_ns()
        if remaining_ns <= 0:
            raise TimeoutError("original shadow close deadline expired")
        async with asyncio.timeout(remaining_ns / NS_PER_S) as budget:
            while True:
                try:
                    await self._idle.wait()
                    break
                except asyncio.CancelledError:
                    if budget.expired():
                        raise
                    cancelled = True
        if not self._studies:
            if cancelled:
                raise asyncio.CancelledError
            return
        if self._lifetime_clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original shadow close deadline expired")
        results = tuple(
            self._result(
                study.spec,
                run,
                run.core.export_state(),
                f"shadow-close:{clock.now_utc_ns()}",
                aborted=True,
            )
            for study in self._studies.values()
            for run in study.runs.values()
        )
        await self._publish({}, self._ledger.batch(results=results), deadline_ns=deadline_ns)
        if cancelled:
            raise asyncio.CancelledError
