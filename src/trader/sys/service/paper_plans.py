"""Owned PAPER plan DATA and once-only final-plan provenance.

This producer neither admits an entry nor publishes TX1. A later concrete PAPER
machine must authenticate its own actor/receipt and consume this same-task DATA.
No LIVE native records, donated profile, approval or readiness substitutes exist.
"""

from __future__ import annotations

import asyncio
import weakref
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values

# ruff: noqa: SLF001 -- Original concrete owner metadata, never caller port authority.
from trader.config.keys import (
    EXEC_ENTRY_GTD_S,
    EXEC_ENTRY_GTX_TTL_S,
    EXEC_ENTRY_REMAINDER_POLICY,
    EXEC_ENTRY_RESTING_ALLOWED,
    EXEC_REPORT_WAIT_MS,
    EXEC_SETTLE_WINDOW_MS,
    PROTECT_VERIFY_DEADLINE_MS,
)
from trader.risk.commit_admission import same_financial_root
from trader.risk.engine import (
    PaperSettingInputs,
    RiskEngine,
    observe_before_tx1,
)
from trader.risk.inputs import OwnedInstruments, RepositoryClock
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.risk.paper_prepared import _entry_plan_data_type, _EntryPlanData
from trader.sys.service.management_entry import (
    AcceptedManagementEntries,
    capture_management_entry,
    management_entry_bytes,
)
from trader.sys.service.paper_processing_waits import paper_processing_wait_ms
from trader_domain.brain_entry_terms import CapturedEntryTerms
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.plan_fire import bind_plan_origin
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import ENTRY_ACTIONS, IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict
from trader_domain.venue_models import OrderRequest, VenueScope
from trader_domain.venues import VenueId, require_binance_segment

if TYPE_CHECKING:
    from collections.abc import Iterator
    from decimal import Decimal

    from trader.adapters.paper.venue import PaperVenue
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.config.settings import Settings
    from trader.execution.engine import ExecEngine
    from trader.execution.intake import IntakeResult, IntentIntake
    from trader.marketdata.session import MarketHub
    from trader.risk.inputs import AuthoritySource
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.runtime import ConfigurationGeneration
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_financial_source import (
        NativePaperFinancialSource,
        _RuntimeBinding,
        _SourceOrigin,
    )
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.brain_used_weights import UsedWeightsBundleV1
    from trader_domain.paper_config import NativePaperConfigView
    from trader_domain.plan_records import PendingPlanFire
    from trader_domain.venue_profile import VenueProfile


class NativePaperPlanUnavailableError(RuntimeError):
    """An actual owned input changed or has not been produced."""


def _json[T](model: type[T], value: T) -> str:
    return canonical_bytes(
        loads_strict(TypeAdapter(model).dump_json(value, warnings="error"))
    ).decode("ascii")


@dataclass(frozen=True, slots=True)
class _Owners:
    runtime: NativePaperRuntime
    financial: NativePaperFinancialSource
    source: _SourceOrigin
    binding: _RuntimeBinding
    clock_bundle: NativePaperClockBundle
    market: BinanceMarketSource
    intake: IntentIntake
    risk: RiskEngine
    risk_source: object
    repository: NativePaperRiskRepository
    venue: PaperVenue
    hub: MarketHub
    scope: VenueScope
    settings: Settings
    authorities: AuthoritySource | None
    entry_identity: ContextIdentityReader | None
    retained_requests: set[asyncio.Task[object]] | None
    loop: asyncio.AbstractEventLoop
    state: _State


@dataclass(frozen=True, slots=True)
class _Planned:
    approved: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    original_intent: TradeIntent
    approval_json: str
    spec_json: str
    facts_json: str
    root: object
    configuration: object
    deadline_ns: int
    coordinate: object
    management_entry_json: str | None
    management_generation: ConfigurationGeneration | None


@dataclass(frozen=True, slots=True)
class _EntryCapture:
    intent: TradeIntent
    deadline_ns: int
    management_entry_json: str | None
    generation: ConfigurationGeneration | None
    original_entry_terms: CapturedEntryTerms | None = None


@dataclass(slots=True)
class _RequestPlan:
    capture: _EntryCapture
    planned: _Planned | None = None


@dataclass(frozen=True, slots=True)
class _Final:
    engine: weakref.ReferenceType[ExecEngine]
    record: DispatchRecord
    record_json: bytes
    planned: _Planned
    payload: bytes


@dataclass(slots=True)
class _State:
    planned: weakref.WeakKeyDictionary[asyncio.Task[object], _RequestPlan]
    final: weakref.WeakKeyDictionary[asyncio.Task[object], _Final]
    last_mono: int = -1
    pending_fire: weakref.WeakKeyDictionary[asyncio.Task[object], PendingPlanFire] = field(
        default_factory=weakref.WeakKeyDictionary
    )


class NativePaperPlans:
    """Original PlanInputs/PlanOriginObserver interfaces, without admission power."""

    def __init__(  # noqa: PLR0913 -- Original owners plus their existing retained Task ledger.
        self,
        *,
        runtime: NativePaperRuntime,
        financial: NativePaperFinancialSource,
        clock_bundle: NativePaperClockBundle,
        market: BinanceMarketSource,
        intake: IntentIntake,
        scope: VenueScope,
        authorities: AuthoritySource | None = None,
        retained_requests: set[asyncio.Task[object]] | None = None,
        entry_identity: ContextIdentityReader | None = None,
    ) -> None:
        if (
            type(scope) is not VenueScope
            or scope.book is not RiskBook.PAPER
            or scope.venue_id is not VenueId.BINANCE
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")
        try:
            require_binance_segment(scope.segment)
        except ValueError:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED") from None
        if scope.segment is not ContractVenue.USD_M:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")
        from trader.sys.service.paper_financial_source import NativePaperFinancialSource  # noqa: PLC0415 -- Avoid the Source/protection import cycle.

        store = runtime.require_configuration_store()
        repository = runtime.require_started_repository()
        if not isinstance(financial, NativePaperFinancialSource):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED")
        source = financial._origin
        if len(source.bound) != 1:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ONE_BOUND_SOURCE_REQUIRED")
        binding = source.bound[0]
        if (
            source.store is not store
            or source.clock is not store.clock
            or source.settings is not runtime._settings
            or binding.runtime() is not runtime
            or binding.paper() is not runtime._paper
            or runtime._open_source is not financial
            or runtime._open_policy is not source.policy
            or runtime._paper is None
            or runtime._paper.financial is not binding.financial
            or binding.financial.source is not financial
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_FINANCIAL_OWNER_CHANGED")
        selected = [venue for venue in binding.venues if venue.settings.scope == scope]
        if len(selected) != 1:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_EXACT_OWNED_VENUE_REQUIRED")
        venue = selected[0]
        values = native_paper_market_bundle_values(clock_bundle)
        hub = market._hub_required()
        risk = cast("RiskEngine", intake._risk_gate)
        if (
            values["_runtime"] is not runtime
            or values["_repository"] is not repository
            or values["_clock"] is not source.clock
            or market._bundle is not clock_bundle
            or market._controller is not repository.market_source()
            or hub._clock is not source.clock
            or risk._repository is not repository
            or repository._store._writer is not runtime._writer
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_CLOCK_MARKET_INTAKE_CHANGED")
        owner = _Owners(
            runtime,
            financial,
            source,
            binding,
            clock_bundle,
            market,
            intake,
            risk,
            risk._source,
            repository,
            venue,
            hub,
            scope,
            source.settings,
            authorities,
            entry_identity,
            retained_requests,
            asyncio.get_running_loop(),
            _State(weakref.WeakKeyDictionary(), weakref.WeakKeyDictionary()),
        )
        _check_owners(owner)
        self._owner = owner

    def _owned(self) -> _Owners:
        owner = self._owner
        _check_owners(owner)
        return owner

    def bind_entry_identity(self, reader: ContextIdentityReader) -> None:
        """Bind the existing Core reader once before any retained entry operation."""
        owner = self._owned()
        if owner.entry_identity is reader:
            return
        if (
            owner.entry_identity is not None
            or owner.state.planned
            or owner.state.final
            or (
                owner.retained_requests is not None
                and any(not task.done() for task in owner.retained_requests)
            )
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ENTRY_IDENTITY_ALREADY_ACTIVE")
        self._owner = replace(owner, entry_identity=reader)

    async def capture_entry(
        self,
        intent: TradeIntent,
        *,
        deadline_ns: int,
        original_entry_terms: CapturedEntryTerms | None = None,
        used_weights: UsedWeightsBundleV1 | None = None,
    ) -> _EntryCapture:
        """Capture once in the original retained submit Task, before its locks."""
        owner = self._owned()
        task = asyncio.current_task()
        if (
            task is None
            or owner.retained_requests is None
            or task not in owner.retained_requests
            or task in owner.state.planned
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_RETAINED_ENTRY_TASK_REQUIRED")
        if (
            type(intent) is not TradeIntent
            or intent.book is not RiskBook.PAPER
            or intent.action not in ENTRY_ACTIONS
            or type(deadline_ns) is not int
            or owner.source.clock.monotonic_ns() >= deadline_ns
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_ENTRY_REQUIRED")
        if used_weights is not None and original_entry_terms is None:
            raise NativePaperPlanUnavailableError(
                "PAPER_PLAN_ORIGINAL_WEIGHTED_ENTRY_TERMS_REQUIRED"
            )
        _capture_entry_domain(owner, intent, original_entry_terms)
        image, generation = await _capture_management_origin(
            owner,
            intent,
            deadline_ns=deadline_ns,
            original_entry_terms=original_entry_terms,
            used_weights=used_weights,
        )
        _check_owners(owner)
        if (
            asyncio.current_task() is not task
            or task not in owner.retained_requests
            or task in owner.state.planned
            or owner.source.clock.monotonic_ns() >= deadline_ns
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_RETAINED_ENTRY_CHANGED")
        captured = _EntryCapture(intent, deadline_ns, image, generation, original_entry_terms)
        owner.state.planned[task] = _RequestPlan(captured)
        return captured

    def retire_entry(self, captured: _EntryCapture) -> None:
        """Retire only this operation's capture, including on failure/cancellation."""
        owner = self._owner
        task = asyncio.current_task()
        request = None if task is None else owner.state.planned.get(task)
        if task is not None and request is not None and request.capture is captured:
            owner.state.planned.pop(task)
            final = owner.state.final.get(task)
            if final is not None and final.planned.original_intent == captured.intent:
                owner.state.final.pop(task)

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        owner = self._owned()
        task = asyncio.current_task()
        if task is None:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_TASK_REQUIRED")
        request = owner.state.planned.get(task)
        if request is not None:
            request.planned = None
        owner.state.final.pop(task, None)
        if type(approved) is not ApprovedOrderIntent or type(key) is not DispatchKey:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_INPUT_TYPES_REQUIRED")
        approved.verify()
        now_mono = owner.source.clock.monotonic_ns()
        if (
            type(deadline_ns) is not int
            or now_mono < owner.state.last_mono
            or now_mono >= deadline_ns
        ):
            return None
        owner.state.last_mono = now_mono
        held = _held(owner, approved)
        if (
            key.purpose is not DispatchPurpose.PRIMARY
            or held is None
            or held.answer is None
            or (approved.book, approved.venue, key.intent_id)
            != (RiskBook.PAPER, owner.scope.segment, approved.intent_id)
        ):
            return None
        request = _entry_request(owner, task, held.intent, deadline_ns)
        await observe_before_tx1()
        root, coordinate = owner.repository._root_and_coordinate()
        configuration = owner.repository.paper_configuration(RiskBook.PAPER)
        snapshot = owner.repository.read(RiskBook.PAPER)
        if snapshot is None or type(configuration) is not NativePaperConfigurationOwner:
            return None
        configuration_epoch = configuration._epoch
        await owner.repository.capture_source_async(snapshot.stamp, deadline_ns=deadline_ns)
        _check_owners(owner)
        now_mono = owner.source.clock.monotonic_ns()
        # PRICE-MOVES-LIMIT-ORDERS-20261119: a clock, market or quality publication during
        # the awaited capture replaces the Root pointer without changing its financial content
        # (measured: "root_ne= True" alone refused the first TX1 plan, NTC.STALE_MARKET_DATA);
        # only a financial change (another decision, fill, expiry or economic FULL) refuses.
        if (
            asyncio.current_task() is not task
            or not _financially_unmoved(owner.repository, root, coordinate)
            or owner.repository.paper_configuration(RiskBook.PAPER) is not configuration
            or configuration._epoch is not configuration_epoch
            or _held(owner, approved) is not held
            or now_mono < owner.state.last_mono
            or now_mono >= deadline_ns
        ):
            return None
        if (
            owner.state.planned.get(task) is not request
            or request.capture.intent != held.intent
            or request.capture.deadline_ns != deadline_ns
            or (
                request.capture.management_entry_json is not None
                and request.capture.generation != owner.source.generation
            )
        ):
            return None
        planned = _build_planned(
            owner,
            approved,
            key,
            held,
            now_mono,
            deadline_ns,
            management_capture=request.capture,
        )
        if planned is not None:
            owner.state.last_mono = planned.facts.now_mono_ns
            request.planned = planned
        return None if planned is None else (planned.spec, planned.facts)

    async def setting_inputs(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> NativePaperSettingInputs:
        """Bind the real latest P4 and read current H5 DATA, without an H1 lease."""
        owner = self._owned()
        if (
            type(intent) is not TradeIntent
            or intent.book is not RiskBook.PAPER
            or intent.action not in ENTRY_ACTIONS
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_ENTRY_INTENT_REQUIRED")
        task = asyncio.current_task()
        now = owner.source.clock.monotonic_ns()
        wait = owner.settings.get(EXEC_REPORT_WAIT_MS)
        if task is None or type(deadline_ns) is not int or type(wait) is not int or wait <= 0:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_INPUT_HORIZON_REQUIRED")
        processing_wait = paper_processing_wait_ms(wait)
        deadline = min(deadline_ns, now + processing_wait * NS_PER_MS)
        if now >= deadline:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_INPUT_HORIZON_REQUIRED")
        held = owner.intake.latest(intent)
        if held is None or held.answer is None or held.answer.approval is None:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED")
        approval = held.answer.approval
        if _held(owner, approval) is not held:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED")
        root, coordinate = owner.repository._root_and_coordinate()
        inputs = await owner.risk.read_paper_setting_inputs(
            held.intent, deadline_ns=deadline, prior=held.answer
        )
        _check_owners(owner)
        # The configuration is judged on this Task's observation from the setting READ just
        # taken: the native READ replaces the Task's configuration observation with one at the
        # current Root. An observation taken before the intake's DECISION FULL is at an older
        # financial content and never supplies ACTIVE (paper_config capture).
        active = _active(owner)
        if active is None:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTIVE_CONFIGURATION_REQUIRED")
        configuration, view = active
        end = owner.source.clock.monotonic_ns()
        if (
            asyncio.current_task() is not task
            or not _financially_unmoved(owner.repository, root, coordinate)
            or _held(owner, approval) is not held
            or owner.repository.paper_configuration(RiskBook.PAPER) is not configuration
            or configuration.capture() != view
            or type(inputs) is not PaperSettingInputs
            or end < now
            or end >= deadline
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CURRENT_PARENT_CHANGED")
        spec = OwnedInstruments(owner.repository.market_source()).instrument(approval.key)
        profile = next(
            (row for row in owner.venue.settings.profiles if row.key == approval.key), None
        )
        if spec is None or profile is None or not _profile_matches(profile, spec):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PROFILE_REQUIRED")
        kind = _setting_inputs_type()
        return kind(held, inputs, spec, profile, view, deadline)

    @contextmanager
    def bind_pending_plan_fire(self, intent: TradeIntent, batch: PendingPlanFire) -> Iterator[None]:
        """Borrow this immutable batch in the original retained execution Task only."""
        owner = self._owned()
        task = asyncio.current_task()
        if task is None or batch.intent != intent or task in owner.state.pending_fire:
            raise NativePaperPlanUnavailableError("PAPER_CONDITIONAL_ORIGINAL_TASK_REQUIRED")
        owner.state.pending_fire[task] = batch
        try:
            yield
        finally:
            # The original execution owner shields/retains this Task through actual
            # publication and cancellation. There is no second queue or I/O lock.
            owner.state.pending_fire.pop(task, None)

    def retain_dispatch(
        self,
        engine: ExecEngine,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        request: OrderRequest,
        record: DispatchRecord,
    ) -> None:
        owner = self._owned()
        task = asyncio.current_task()
        _engine(owner, self, engine)
        request_plan = None if task is None else owner.state.planned.get(task)
        planned = None if request_plan is None else request_plan.planned
        if task is None or planned is None:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_TASK_INPUTS_REQUIRED")
        if request_plan is not None:
            request_plan.planned = None
            if owner.retained_requests is None or task not in owner.retained_requests:
                owner.state.planned.pop(task)
        _current_plan(owner, planned)
        if (
            planned.approved is not approved
            or planned.spec is not spec
            or planned.facts is not facts
            or planned.approval_json != _json(ApprovedOrderIntent, approved)
            or planned.spec_json != _json(InstrumentRiskSpec, spec)
            or planned.facts_json != _json(PlanFacts, facts)
            or type(request) is not OrderRequest
            or type(record) is not DispatchRecord
            or request.scope != owner.scope
            or record.scope != owner.scope
            or request.dispatch_key != facts.dispatch_key
            or record.key != facts.dispatch_key
            or request.key != approved.key
            or request.key != record.instrument
            or request.client_id != record.client_id
            or record.family is not approved.family
            or request.quantity != record.quantity
            or request.side is not record.side
            or request.reduce_only != record.reduce_only
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_FINAL_RECORD_CHANGED")
        body = canonical_bytes(record.body())
        document = {
            "format": "trader.native-plan-origin.v1",
            "approval_json": planned.approval_json,
            "spec_json": planned.spec_json,
            "facts_json": planned.facts_json,
            "request_json": _json(OrderRequest, request),
            "record_json": body.decode("ascii"),
        }
        if planned.management_entry_json is not None:
            document["format"] = "trader.native-plan-origin.v2"
            document["management_entry_json"] = planned.management_entry_json
        payload = canonical_bytes(document)
        retained = owner.intake._records.get(approved.intent_id)
        batch = owner.state.pending_fire.get(task)
        if retained is None:
            raise NativePaperPlanUnavailableError("PAPER_CONDITIONAL_ORIGINAL_INTENT_REQUIRED")
        if (retained.intent.plan_id is not None) != (batch is not None):
            raise NativePaperPlanUnavailableError("PAPER_CONDITIONAL_FIRE_BINDING_REQUIRED")
        if batch is not None:
            payload = bind_plan_origin(payload, batch, intent=retained.intent, dispatch=record)
        owner.state.final[task] = _Final(weakref.ref(engine), record, body, planned, payload)

    def take_dispatch_origin(
        self, engine: ExecEngine, admitted_approval: ApprovedOrderIntent, record: DispatchRecord
    ) -> bytes:
        owner = self._owned()
        _engine(owner, self, engine)
        task = asyncio.current_task()
        final = None if task is None else owner.state.final.pop(task, None)
        if final is None:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ONCE_ORIGIN_REQUIRED")
        _current_plan(owner, final.planned)
        admitted_approval.verify()
        if (
            final.engine() is not engine
            or final.record is not record
            or final.record_json != canonical_bytes(record.body())
            or final.planned.approval_json != _json(ApprovedOrderIntent, admitted_approval)
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_FINAL_ORIGIN_CHANGED")
        return final.payload


def _financially_unmoved(
    repository: NativePaperRiskRepository, root: object, coordinate: object
) -> bool:
    """CONTENT-NOT-POINTER-ON-ORDER-PATH-20261122 (PRICE-MOVES-LIMIT-ORDERS-20261119): the
    current Root still carries ``root``'s financial content and the durable financial
    coordinate is still ``coordinate``. A clock, market or quality publication replaces the
    Root pointer and changes neither; every financial FULL (risk, journal or economic, a PAPER
    fill included) changes the coordinate, so it still refuses."""
    current, current_coordinate = repository._root_and_coordinate()
    return (
        type(root) is type(current)
        and same_financial_root(current, root)
        and current_coordinate == coordinate
    )


def _check_owners(owner: _Owners) -> None:
    if asyncio.get_running_loop() is not owner.loop:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_LOOP_REQUIRED")
    if owner.source.closed[0] or owner.runtime.require_started_repository() is not owner.repository:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_OWNERS_CHANGED")
    owner.runtime.require_configuration_store()
    owner.clock_bundle.require_current_metadata()


def _held(owner: _Owners, approved: ApprovedOrderIntent) -> IntakeResult | None:
    record = owner.intake._records.get(approved.intent_id)
    if record is None or record.result is None:
        return None
    held = owner.intake.latest(record.intent)
    if (
        held is not record.result
        or held.intent is not record.intent
        or held.answer is None
        or held.answer.approval is not approved
        or type(held.answer.verdict) is not RiskVerdict
        or held.answer.verdict.dry_run
        or RiskVerdict.from_record(held.answer.verdict.to_record()).verdict_hash
        != approved.verdict_hash
    ):
        return None
    approved.verify()
    return held


@dataclass(frozen=True, slots=True)
class _Prices:
    mark: Decimal
    opposite: Decimal
    utc_ns: int


def _active(owner: _Owners) -> tuple[NativePaperConfigurationOwner, NativePaperConfigView] | None:
    configuration = owner.repository.paper_configuration(RiskBook.PAPER)
    if type(configuration) is not NativePaperConfigurationOwner:
        return None
    if configuration._source is not owner.binding.configuration:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_CONFIGURATION_SOURCE_CHANGED")
    view = configuration.capture()
    if view.availability is not PaperConfigAvailability.ACTIVE or view.activation is None:
        return None
    return configuration, view


def _prices(owner: _Owners, approved: ApprovedOrderIntent, mono_ns: int) -> _Prices | None:
    snapshot = owner.hub.view.symbol(approved.symbol)
    now = RepositoryClock(owner.repository).now_utc_ns()
    if (
        snapshot is None
        or snapshot.record.venue is not approved.venue
        or now is None
        or now >= approved.valid_until_utc_ns
    ):
        return None
    mark, top = snapshot.mark, snapshot.top
    mark_at, top_at = snapshot.mark_received_mono_ns, snapshot.top_received_mono_ns
    if mark is None or top is None or mark_at is None or top_at is None:
        return None
    quality = owner.hub._policy
    top_age = (
        quality.max_age_book_top_throttled_ms
        if snapshot.top_throttled
        else quality.max_age_book_top_ms
    )
    if not (
        0 <= mono_ns - mark_at <= quality.max_age_mark_ms * NS_PER_MS
        and 0 <= mono_ns - top_at <= top_age * NS_PER_MS
    ):
        return None
    return _Prices(mark.mark, top.ask if approved.side is Side.BUY else top.bid, now)


def _entry_request(
    owner: _Owners, task: asyncio.Task[object], intent: TradeIntent, deadline_ns: int
) -> _RequestPlan:
    retained = owner.retained_requests
    if retained is None or task not in retained:
        # Existing direct MANUAL plan callers have no retained AI entry.
        if intent.origin is not IntentOrigin.MANUAL:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_RETAINED_ENTRY_TASK_REQUIRED")
        owner.state.planned[task] = _RequestPlan(_EntryCapture(intent, deadline_ns, None, None))
    request = owner.state.planned.get(task)
    if (
        request is None
        or request.capture.intent != intent
        or request.capture.deadline_ns != deadline_ns
        or (
            intent.origin is IntentOrigin.AI
            and (
                request.capture.management_entry_json is None
                or request.capture.generation != owner.source.generation
            )
        )
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_ENTRY_CAPTURE_REQUIRED")
    return request


def _capture_entry_domain(
    owner: _Owners, intent: TradeIntent, terms: CapturedEntryTerms | None
) -> None:
    """Measure the existing Core identity reader before any entry/venue lock."""
    if terms is None:
        return
    reader = owner.entry_identity
    if (
        type(terms) is not CapturedEntryTerms
        or reader is None
        or intent.origin is not IntentOrigin.AI
        or terms.decision_id != intent.decision_id
        or terms.entry_expires_mono_ns is None
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_ENTRY_TERMS_REQUIRED")
    current = reader.measure()
    now = owner.source.clock.monotonic_ns()
    if (
        (current.boot_id, current.time_namespace) != (terms.boot_id, terms.time_namespace)
        or now >= terms.dispatch_deadline_mono_ns
        or now >= terms.entry_expires_mono_ns
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_ENTRY_WINDOW_UNAVAILABLE")


async def _capture_management_origin(
    owner: _Owners,
    intent: TradeIntent,
    *,
    deadline_ns: int,
    original_entry_terms: CapturedEntryTerms | None = None,
    used_weights: UsedWeightsBundleV1 | None = None,
) -> tuple[str | None, ConfigurationGeneration | None]:
    """Capture the original AI entry inside its retained operation, before TX1.

    Actual Core metadata brackets the P9 read and Settings selection. Neither
    Core job holds a transaction or lock across the brain read or Paper I/O.
    """
    if intent.origin is IntentOrigin.MANUAL:
        return None, None
    authorities: object = owner.authorities
    if intent.decision_id is None or not isinstance(authorities, AcceptedManagementEntries):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_MANAGEMENT_ENTRY_SOURCE_UNAVAILABLE")
    _check_owners(owner)
    if owner.source.clock.monotonic_ns() >= deadline_ns:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_MANAGEMENT_ENTRY_DEADLINE")
    before = await owner.source.core.run(owner.source.store.configuration_generation)
    _check_owners(owner)
    if before != owner.source.generation or owner.source.clock.monotonic_ns() >= deadline_ns:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_MANAGEMENT_GENERATION_CHANGED")
    accepted = authorities.accepted_entry(intent.decision_id)
    if accepted is None:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_MANAGEMENT_ENTRY_UNAVAILABLE")
    if used_weights is not None:
        captured = capture_management_entry(
            owner.source.settings,
            intent,
            accepted,
            original_entry_terms=original_entry_terms,
            used_weights=used_weights,
        )
    else:
        captured = (
            capture_management_entry(owner.source.settings, intent, accepted)
            if original_entry_terms is None
            else capture_management_entry(
                owner.source.settings, intent, accepted, original_entry_terms=original_entry_terms
            )
        )
    image = management_entry_bytes(captured).decode("ascii")
    after = await owner.source.core.run(owner.source.store.configuration_generation)
    _check_owners(owner)
    if (
        before != after
        or after != owner.source.generation
        or owner.source.clock.monotonic_ns() >= deadline_ns
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_MANAGEMENT_GENERATION_CHANGED")
    return image, after


def _build_planned(
    owner: _Owners,
    approved: ApprovedOrderIntent,
    key: DispatchKey,
    held: IntakeResult,
    before: int,
    deadline_ns: int,
    *,
    management_capture: _EntryCapture,
) -> _Planned | None:
    active = _active(owner)
    if active is None:
        return None
    configuration, view = active
    if view.activation is None:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ACTIVE_VIEW_CHANGED")
    spec = OwnedInstruments(owner.repository.market_source()).instrument(approved.key)
    profile = next((row for row in owner.venue.settings.profiles if row.key == approved.key), None)
    if spec is None or profile is None or not _profile_matches(profile, spec):
        return None
    selection = view.activation.selection
    cap = owner.source.policy.ceilings.max_slippage_bps.get(approved.family)
    if (
        profile.maker_fee != selection.maker_rate
        or profile.taker_fee != selection.taker_rate
        or cap is None
    ):
        return None
    prices = _prices(owner, approved, before)
    if prices is None:
        return None
    end = owner.source.clock.monotonic_ns()
    _check_owners(owner)
    if (
        end < before
        or end >= deadline_ns
        or _held(owner, approved) is not held
        or configuration.capture() != view
    ):
        return None
    if held.answer is None:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_RETAINED_ANSWER_CHANGED")
    liquidation = held.answer.verdict.liq_price_estimate
    facts = PlanFacts(
        scope=owner.scope,
        capabilities=owner.venue.capabilities(approved.key),
        dispatch_key=key,
        role=ClientIdRole.ENT,
        revision=0,
        reference_price=prices.mark,
        mark_price=prices.mark,
        liquidation_price=liquidation,
        liquidation_status=LiquidationStatus.NONE
        if liquidation is None
        else LiquidationStatus.PRICE,
        best_opposite=prices.opposite,
        max_slippage_bps=cap,
        now_utc_ns=prices.utc_ns,
        now_mono_ns=end,
        gtd_s=owner.settings.get(EXEC_ENTRY_GTD_S),
        gtx_ttl_s=owner.settings.get(EXEC_ENTRY_GTX_TTL_S),
        original_entry_terms=management_capture.original_entry_terms,
        resting_allowed=owner.settings.get(EXEC_ENTRY_RESTING_ALLOWED),
        remainder_policy=RemainderPolicy(owner.settings.get(EXEC_ENTRY_REMAINDER_POLICY)),
        protection_deadline_mono_ns=end
        + owner.settings.get(PROTECT_VERIFY_DEADLINE_MS) * NS_PER_MS,
    )
    return _Planned(
        approved,
        spec,
        facts,
        held.intent,
        _json(ApprovedOrderIntent, approved),
        _json(InstrumentRiskSpec, spec),
        _json(PlanFacts, facts),
        *_root_with_coordinate(owner.repository, view, deadline_ns),
        management_capture.management_entry_json,
        management_capture.generation,
    )


def _root_with_coordinate(
    repository: NativePaperRiskRepository, view: object, deadline_ns: int
) -> tuple[object, object, int, object]:
    root, coordinate = repository._root_and_coordinate()
    return root, view, deadline_ns, coordinate


def _current_plan(owner: _Owners, planned: _Planned) -> None:
    configuration = owner.repository.paper_configuration(RiskBook.PAPER)
    if type(configuration) is not NativePaperConfigurationOwner:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_CONFIGURATION_UNAVAILABLE")
    now = owner.source.clock.monotonic_ns()
    terms = planned.facts.original_entry_terms
    if terms is not None and (
        terms.entry_expires_mono_ns is None
        or now >= terms.dispatch_deadline_mono_ns
        or now >= terms.entry_expires_mono_ns
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_ENTRY_WINDOW_EXPIRED")
    held = _held(owner, planned.approved)
    if (
        now < planned.facts.now_mono_ns
        or now >= planned.deadline_ns
        or not _financially_unmoved(owner.repository, planned.root, planned.coordinate)
        or configuration.capture() != planned.configuration
        or held is None
        or held.intent is not planned.original_intent
        or (
            planned.management_entry_json is not None
            and planned.management_generation != owner.source.generation
        )
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_CAPTURE_CHANGED")


def _engine(owner: _Owners, plans: NativePaperPlans, engine: ExecEngine) -> None:
    if (
        engine._plans is not plans
        or engine._intake is not owner.intake
        or engine._clock is not owner.source.clock
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_ENGINE_REQUIRED")


def _profile_matches(profile: VenueProfile, spec: InstrumentRiskSpec) -> bool:
    # Equality of original validated DATA, not new filter/math/fee production.
    return all(
        left == right
        for left, right in (
            (profile.key, spec.key),
            (profile.family, spec.family),
            (profile.qty_unit, spec.quantity_unit),
            (profile.margin_asset, spec.margin_asset),
            (profile.quantity_step, spec.step),
            (profile.minimum_quantity, spec.min_qty),
            (profile.maximum_quantity, spec.max_qty),
            (profile.market_quantity_step, spec.market_step),
            (profile.market_minimum_quantity, spec.market_min_qty),
            (profile.market_maximum_quantity, spec.market_max_qty),
            (profile.price_tick, spec.tick),
            (profile.minimum_notional, spec.min_notional),
            (profile.percent_price_down, spec.percent_price_down),
            (profile.percent_price_up, spec.percent_price_up),
            (profile.trigger_protect, spec.trigger_protect),
            (profile.market_take_bound, spec.market_take_bound),
            (profile.liquidation_fee, spec.liquidation_fee),
        )
    )


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperEntryStage:
    """One original final-stage loan; shape/bytes alone are never issuance."""

    plans: NativePaperPlans
    owner: _Owners
    final: _Final
    task: weakref.ReferenceType[asyncio.Task[object]]
    deadline_ns: int


def _take_native_paper_entry_stage(
    plans: NativePaperPlans,
    engine: ExecEngine,
    approval: ApprovedOrderIntent,
    record: DispatchRecord,
    *,
    deadline_ns: int,
) -> _NativePaperEntryStage:
    owner = plans._owned()
    task = asyncio.current_task()
    final = None if task is None else owner.state.final.get(task)
    if (
        final is None
        or task is None
        or type(deadline_ns) is not int
        or deadline_ns <= owner.source.clock.monotonic_ns()
    ):
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_ORIGINAL_FINAL_STAGE_REQUIRED")
    # The unchanged original observer consumes its own once-only final origin.
    payload = plans.take_dispatch_origin(engine, approval, record)
    if payload != final.payload:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_FINAL_STAGE_CHANGED")
    return _NativePaperEntryStage(
        plans, owner, final, weakref.ref(task), min(final.planned.deadline_ns, deadline_ns)
    )


def _check_native_paper_entry_stage(stage: object, *, caller: bool) -> _EntryPlanData:
    if not isinstance(stage, _NativePaperEntryStage):
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_ORIGINAL_FINAL_STAGE_REQUIRED")
    owner, final = stage.owner, stage.final
    if final.record.client_id is None or final.record.quantity is None:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_QUANTIFIED_FINAL_RECORD_REQUIRED")
    if (
        stage.plans._owner is not owner
        or stage.task() is None
        or final.engine() is None
        or final.record_json != canonical_bytes(final.record.body())
        or owner.repository.paper_configuration(RiskBook.PAPER) is None
    ):
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_FINAL_STAGE_CUSTODY_CHANGED")
    if caller:
        if asyncio.current_task() is not stage.task():
            raise NativePaperPlanUnavailableError("PAPER_ENTRY_ORIGINAL_TASK_REQUIRED")
        _check_owners(owner)
        _current_plan(owner, final.planned)
    data_type = _entry_plan_data_type()
    return data_type(
        owner.repository,
        owner.risk,
        owner.runtime,
        final.engine(),
        final.planned.root,
        stage.task,
        final.record,
        final.payload,
        OrderRecord(
            scope=final.record.scope,
            key=final.record.instrument,
            family=final.record.family,
            client_id=final.record.client_id,
            quantity=final.record.quantity,
            settle_window_ns=owner.settings.get(EXEC_SETTLE_WINDOW_MS) * NS_PER_MS,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.CREATED,
        ),
        final.planned.approval_json,
        stage.deadline_ns,
    )


@dataclass(frozen=True, slots=True)
class NativePaperSettingInputs:
    """Original latest P4 and current H5 DATA; no SYSTEM send/ENTRY permission."""

    held: IntakeResult
    inputs: PaperSettingInputs
    spec: InstrumentRiskSpec
    profile: VenueProfile
    configuration: NativePaperConfigView
    deadline_ns: int


def _setting_inputs_type() -> type[NativePaperSettingInputs]:
    return NativePaperSettingInputs


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _SettingParentMetadata:
    owner: _Owners
    configuration: NativePaperConfigurationOwner
    record: object
    epoch: object
    raw: bytes


def _setting_parent_capture(
    plans: NativePaperPlans, inputs: NativePaperSettingInputs
) -> _SettingParentMetadata:
    if type(inputs) is not _setting_inputs_type():
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_DATA_REQUIRED")
    owner = plans._owned()
    active = _active(owner)
    if active is None or active[1] != inputs.configuration:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CURRENT_CONFIGURATION_REQUIRED")
    configuration = active[0]
    record = configuration._record
    if record is None:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_CONFIGURATION_REQUIRED")
    result = _SettingParentMetadata(owner, configuration, record, configuration._epoch, record.raw)
    _setting_parent_metadata(plans, result, inputs)
    return result


def _setting_parent_metadata(
    plans: NativePaperPlans, owner: object, inputs: NativePaperSettingInputs
) -> _Owners:
    """Recheck original captured ownership on a genuine worker; no loop API."""
    if (
        not isinstance(owner, _SettingParentMetadata)
        or type(inputs) is not NativePaperSettingInputs
    ):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_CAPTURE_REQUIRED")
    parent = owner
    original_owner, configuration, _record, epoch, raw = (
        parent.owner,
        parent.configuration,
        parent.record,
        parent.epoch,
        parent.raw,
    )
    owner = original_owner
    if plans._owner is not owner:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_OWNER_REQUIRED")
    owner.runtime.require_current_metadata()
    source = owner.source
    configuration._current()
    actual_record = configuration._record
    if actual_record is None or configuration._epoch is not epoch or actual_record.raw != raw:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_CONFIGURATION_CHANGED")
    configuration._match_record(actual_record)
    held = inputs.held
    if (
        type(inputs) is not NativePaperSettingInputs
        or held.answer is None
        or held.answer.approval is None
        or _held(owner, held.answer.approval) is not held
        or owner.repository.paper_configuration(RiskBook.PAPER) is not configuration
        or actual_record.activation is not inputs.configuration.activation
        or actual_record.publication_id != inputs.configuration.publication_id
        or owner.repository._configuration is not epoch
        or source is not owner.source
        or source.closed[0]
        or len(source.bound) != 1
        or source.bound[0] is not owner.binding
        or owner.binding.runtime() is not owner.runtime
        or owner.runtime._paper is None
        or owner.binding.financial is not owner.runtime._paper.financial
        or owner.binding.configuration is not owner.runtime._configuration_load
        or owner.runtime._open_source is not owner.financial
        or owner.runtime._open_policy is not source.policy
        or owner.runtime._settings is not owner.settings
        or owner.settings is not source.settings
        or owner.runtime.require_started_repository() is not owner.repository
        or owner.runtime.require_configuration_store() is not source.store
        or owner.runtime._clock is not source.clock
        or owner.runtime._store is not source.store
        or owner.venue.store is not owner.runtime._paper
        or owner.venue.financial_store is not owner.runtime._paper
        or owner.intake._risk_gate is not owner.risk
        or owner.risk._repository is not owner.repository
        or owner.risk._source is not owner.risk_source
    ):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CAPTURED_PARENT_METADATA_CHANGED")
    return owner
