"""Owned PAPER plan DATA and once-only final-plan provenance.

This producer neither admits an entry nor publishes TX1. A later concrete PAPER
machine must authenticate its own actor/receipt and consume this same-task DATA.
No LIVE native records, donated profile, approval or readiness substitutes exist.
"""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import dataclass
from types import FunctionType
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.adapters.paper.venue import PaperVenue
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values

# ruff: noqa: SLF001 -- Original concrete owner metadata, never caller port authority.
from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS as _SEGMENT_LOCAL_FUNCTIONS
from trader.admin.ctl.virtual_account import _NATIVE_GLOBALS as _SEGMENT_NATIVE_GLOBALS
from trader.config.keys import (
    EXEC_ENTRY_GTD_S,
    EXEC_ENTRY_GTX_TTL_S,
    EXEC_ENTRY_REMAINDER_POLICY,
    EXEC_ENTRY_RESTING_ALLOWED,
    EXEC_REPORT_WAIT_MS,
    EXEC_SETTLE_WINDOW_MS,
    PROTECT_VERIFY_DEADLINE_MS,
)
from trader.execution.engine import ExecEngine
from trader.execution.intake import IntakeResult, IntentIntake
from trader.marketdata.session import MarketHub
from trader.risk.commit_admission import same_financial_root
from trader.risk.engine import (
    _NATIVE_PAPER_ENTRY_PREPARATION,
    _NATIVE_PAPER_SETTING_READ_COMPLETION,
    PaperSettingInputs,
    RiskEngine,
    _require_native_paper_setting_read,
    observe_before_tx1,
)
from trader.risk.inputs import OwnedInstruments, RepositoryClock
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    _NATIVE_PAPER_READ_CLASS,
    _NATIVE_PAPER_READ_ORIGINALS,
    NativePaperRiskRepository,
)
from trader.risk.paper_config import NativePaperConfigurationOwner, PaperConfigurationUnavailable
from trader.risk.paper_prepared import (
    _ENGINE_METADATA_CHECK,
    _ENTRY_PLAN_METADATA_CHECK,
    _complete_paper_entry_plan_metadata,
    _EngineMetadata,
    _entry_plan_data_type,
    _EntryPlanData,
    _runtime_storage,
    _RuntimeMetadata,
    _Surface,
    _surface,
)
from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL
from trader.sys.service.paper_runtime import (
    _NATIVE_PAPER_PREPARATION_METADATA,
    NativePaperRuntime,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import ENTRY_ACTIONS, RiskBook, TradeIntent
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict
from trader_domain.venue_models import OrderRequest, VenueScope
from trader_domain.venues import MarginModel, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable
    from decimal import Decimal

    from trader.config.settings import Settings
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader_domain.paper_config import NativePaperConfigView
    from trader_domain.venue_profile import VenueProfile


class NativePaperPlanUnavailableError(RuntimeError):
    """An actual owned input changed or has not been produced."""


# Authenticate the defining completion BEFORE reading its callable/storage fields.
# A consumer-import snapshot must never bless an earlier Runtime replacement.
if type(_NATIVE_PAPER_PREPARATION_METADATA) is not _RuntimeMetadata:
    raise InvalidCommit("PAPER_PREPARATION_RUNTIME_METADATA_REQUIRED")
_RuntimeMetadata.check(_NATIVE_PAPER_PREPARATION_METADATA)
_RUNTIME_METADATA = _NATIVE_PAPER_PREPARATION_METADATA
_SETTINGS = _RUNTIME_METADATA.settings
_CLOCK = _surface(SystemClock)
_INSTRUMENTS = _surface(OwnedInstruments)
_CORRECTED = _surface(RepositoryClock)
_GET = _RUNTIME_METADATA.get
_MONO = SystemClock.monotonic_ns
_RUNTIME = _RUNTIME_METADATA.runtime
_REPOSITORY = _surface(NativePaperRiskRepository)
_MARKET = _surface(BinanceMarketSource)
_HUB = _surface(MarketHub)
_INTAKE = _surface(IntentIntake)
_ENGINE = _surface(ExecEngine)
_VENUE = _surface(PaperVenue)
_CONFIGURATION = _surface(NativePaperConfigurationOwner)
_RUNTIME_STORE = _RUNTIME_METADATA.store
_RUNTIME_REPOSITORY = _RUNTIME_METADATA.started
_INTAKE_LATEST = IntentIntake.latest
_REPOSITORY_ROOT = NativePaperRiskRepository._capture_root
_REPOSITORY_MARKET = NativePaperRiskRepository.market_source
_REPOSITORY_CONFIG = NativePaperRiskRepository.paper_configuration
_CONFIGURATION_CAPTURE = NativePaperConfigurationOwner.capture
_CONFIGURATION_CURRENT = NativePaperConfigurationOwner._current
_CONFIGURATION_MATCH = NativePaperConfigurationOwner._match_record
_MARKET_HUB = BinanceMarketSource._hub_required
_MARKET_LINKS = BinanceMarketSource._check_links
_MARKET_RISK_LINKS = BinanceMarketSource._check_risk_client
_INSTRUMENT = OwnedInstruments.instrument
_UTC = RepositoryClock.now_utc_ns
_VENUE_CAPABILITIES = PaperVenue.capabilities


def _original(value: object, surface: _Surface) -> None:
    # The defining class fence precedes instance getters, including descriptors.
    surface.check()
    if type(value) is not surface.cls:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_OWNER_REQUIRED")
    own = object.__getattribute__(value, "__dict__")
    if type(own) is not dict or any(
        name in own and isinstance(original, (FunctionType, property, classmethod, staticmethod))
        for name, original in surface.slots
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_INSTANCE_METHOD_CHANGED")


# Source eagerly completes protection, which consumes the defining Plan fences above.
from trader.sys.service.paper_financial_source import (  # noqa: E402 -- Original Plan fences precede Source completion.
    _NATIVE_FLAT_SOURCE_PORTS,
    NativePaperFinancialSource,
    _RuntimeBinding,
    _SourceOrigin,
)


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
    values: object
    versions: object
    loop: asyncio.AbstractEventLoop
    state: _State


@dataclass(frozen=True, slots=True)
class _Planned:
    approved: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    approval_json: str
    spec_json: str
    facts_json: str
    root: object
    configuration: object
    deadline_ns: int
    coordinate: object


@dataclass(frozen=True, slots=True)
class _Final:
    engine: weakref.ReferenceType[ExecEngine]
    record: DispatchRecord
    record_json: bytes
    planned: _Planned
    payload: bytes


@dataclass(slots=True)
class _State:
    planned: weakref.WeakKeyDictionary[asyncio.Task[object], _Planned]
    final: weakref.WeakKeyDictionary[asyncio.Task[object], _Final]
    last_mono: int = -1


_ATTEMPTED: weakref.WeakSet[NativePaperPlans] = weakref.WeakSet()


# Values have no plans/Task backreference. Failed construction never registers.
_OWNERS: weakref.WeakKeyDictionary[NativePaperPlans, _Owners] = weakref.WeakKeyDictionary()


class NativePaperPlans:
    """Original PlanInputs/PlanOriginObserver interfaces, without admission power."""

    def __init__(
        self,
        *,
        runtime: NativePaperRuntime,
        financial: NativePaperFinancialSource,
        clock_bundle: NativePaperClockBundle,
        market: BinanceMarketSource,
        intake: IntentIntake,
        scope: VenueScope,
    ) -> None:
        _PLAN_SURFACE.check()
        if type(self) is not NativePaperPlans or self in _ATTEMPTED:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_CONSTRUCTION_ONCE")
        _ATTEMPTED.add(self)
        if (
            type(scope) is not VenueScope
            or scope.book is not RiskBook.PAPER
            or scope.venue_id is not VenueId.BINANCE
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")
        require_binance_segment, _ = self._segment_originals()
        try:
            require_binance_segment(scope.segment)
        except ValueError:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED") from None
        if scope.segment is not ContractVenue.USD_M:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")
        _runtime_storage(_RUNTIME_METADATA, runtime)
        store = cast("ExecutionStoreRuntime", _RUNTIME_STORE(runtime))
        repository = cast("NativePaperRiskRepository", _RUNTIME_REPOSITORY(runtime))
        _original(repository, _REPOSITORY)
        _read_operations(repository)
        # The existing defining Store issuer authenticates its declaration before
        # any tuple member/callback. A copied exact tuple is not an issued source.
        _NATIVE_FLAT_PORTS_CANONICAL(_NATIVE_FLAT_SOURCE_PORTS)
        kind, check = (tuple.__getitem__(_NATIVE_FLAT_SOURCE_PORTS, i) for i in (0, 1))
        if type(financial) is not kind:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED")
        source = cast("_SourceOrigin", check(financial))
        _SETTINGS.check()
        _CLOCK.check()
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
        selected = [venue for venue in binding.venues if _venue_scope(venue) == scope]
        if len(selected) != 1:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_EXACT_OWNED_VENUE_REQUIRED")
        venue = selected[0]
        if not _venue_inputs(binding, venue):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_VENUE_INPUTS_REQUIRED")
        values = native_paper_market_bundle_values(clock_bundle)
        _original(market, _MARKET)
        hub = _MARKET_HUB(market)
        _original(hub, _HUB)
        _original(intake, _INTAKE)
        risk = cast("RiskEngine", intake._risk_gate)
        _check_risk(risk)
        if (
            values["_runtime"] is not runtime
            or values["_repository"] is not repository
            or values["_clock"] is not source.clock
            or market._bundle is not clock_bundle
            or market._controller is not _REPOSITORY_MARKET(repository)
            or hub._clock is not source.clock
            or risk._repository is not repository
            or repository._store._writer is not runtime._writer
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_CLOCK_MARKET_INTAKE_CHANGED")
        _MARKET_LINKS(market, hub)
        _MARKET_RISK_LINKS(market)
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
            source.settings.values,
            source.settings.versions,
            asyncio.get_running_loop(),
            _State(weakref.WeakKeyDictionary(), weakref.WeakKeyDictionary()),
        )
        _check_owners(owner)
        _OWNERS[self] = owner

    def _owned(self) -> _Owners:
        _PLAN_SURFACE.check()
        if type(self) is not NativePaperPlans:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_COMPLETED_ORIGIN_REQUIRED")
        owner = _OWNERS.get(self)
        if owner is None:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_COMPLETED_ORIGIN_REQUIRED")
        _check_owners(owner)
        return owner

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        owner = _PLAN_OWNED(self)
        task = asyncio.current_task()
        if task is None:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_TASK_REQUIRED")
        owner.state.planned.pop(task, None)
        owner.state.final.pop(task, None)
        if type(approved) is not ApprovedOrderIntent or type(key) is not DispatchKey:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_INPUT_TYPES_REQUIRED")
        approved.verify()
        now_mono = _MONO(owner.source.clock)
        if (
            type(deadline_ns) is not int
            or now_mono < owner.state.last_mono
            or now_mono >= deadline_ns
        ):
            __import__("sys").stderr.write("DIAGN inputs:L363" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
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
            __import__("sys").stderr.write("DIAGN inputs:L373" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
            return None
        await observe_before_tx1()
        read, capture, root_capture = _plan_read_operations(owner.repository)
        root_capture(owner.repository)
        root, coordinate = owner.repository._root_and_coordinate()
        configuration = _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER)
        snapshot = read(owner.repository, RiskBook.PAPER)
        if snapshot is None or type(configuration) is not NativePaperConfigurationOwner:
            __import__("sys").stderr.write("DIAGN inputs:L381" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
            return None
        _original(configuration, _CONFIGURATION)
        configuration_epoch = configuration._epoch
        await capture(owner.repository, snapshot.stamp, deadline_ns=deadline_ns)
        _check_owners(owner)
        _read_operations(owner.repository)
        _original(configuration, _CONFIGURATION)
        now_mono = _MONO(owner.source.clock)
        __import__("sys").stderr.write("DIAGN inputs:composite task=" + str(asyncio.current_task() is task) + " fin_unmoved=" + str(_financially_unmoved(owner.repository, root, coordinate)) + " cfg=" + str(_REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is configuration) + " epoch=" + str(configuration._epoch is configuration_epoch) + " held=" + str(_held(owner, approved) is held) + " now=" + str(now_mono) + " last=" + str(owner.state.last_mono) + " dl=" + str(deadline_ns) + "\n")  # DIAG
        # PRICE-MOVES-LIMIT-ORDERS-20261119: a clock, market or quality publication during
        # the awaited capture replaces the Root pointer without changing its financial content
        # (measured: "root_ne= True" alone refused the first TX1 plan, NTC.STALE_MARKET_DATA);
        # only a financial change (another decision, fill, expiry or economic FULL) refuses.
        if (
            asyncio.current_task() is not task
            or not _financially_unmoved(owner.repository, root, coordinate)
            or _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is not configuration
            or configuration._epoch is not configuration_epoch
            or _held(owner, approved) is not held
            or now_mono < owner.state.last_mono
            or now_mono >= deadline_ns
        ):
            __import__("sys").stderr.write("DIAGN inputs:L403" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
            return None
        planned = _build_planned(owner, approved, key, held, now_mono, deadline_ns)
        if planned is None:
            __import__("sys").stderr.write("DIAGN inputs:L406" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
            return None
        owner.state.last_mono = planned.facts.now_mono_ns
        owner.state.planned[task] = planned
        return planned.spec, planned.facts

    async def setting_inputs(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> NativePaperSettingInputs:
        """Bind the real latest P4 and read current H5 DATA, without an H1 lease."""
        check = _require_native_paper_setting_parent(_NATIVE_PAPER_SETTING_PARENT_COMPLETION)
        if type(check) is not FunctionType:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_INPUTS_REQUIRED")
        check()
        owner = _PLAN_OWNED(self)
        if (
            type(intent) is not TradeIntent
            or intent.book is not RiskBook.PAPER
            or intent.action not in ENTRY_ACTIONS
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_ENTRY_INTENT_REQUIRED")
        task = asyncio.current_task()
        now = _MONO(owner.source.clock)
        wait = _GET(owner.settings, EXEC_REPORT_WAIT_MS)
        if task is None or type(deadline_ns) is not int or type(wait) is not int or wait <= 0:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_INPUT_HORIZON_REQUIRED")
        deadline = min(deadline_ns, now + wait * NS_PER_MS)
        if now >= deadline:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_INPUT_HORIZON_REQUIRED")
        held = _INTAKE_LATEST(owner.intake, intent)
        if held is None or held.answer is None or held.answer.approval is None:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED")
        approval = held.answer.approval
        if _held(owner, approval) is not held:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED")
        active = _active(owner)
        if active is None:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTIVE_CONFIGURATION_REQUIRED")
        configuration, view = active
        root, coordinate = owner.repository._root_and_coordinate()
        role = _require_native_paper_setting_read(_NATIVE_PAPER_SETTING_READ_COMPLETION)
        if type(role) is not FunctionType:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_RISK_READ_REQUIRED")
        read = role(owner.risk)
        inputs = await read(owner.risk, held.intent, deadline_ns=deadline)
        if (
            _require_native_paper_setting_parent(_NATIVE_PAPER_SETTING_PARENT_COMPLETION)
            is not check
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_INPUTS_REQUIRED")
        check()
        _check_owners(owner)
        _check_risk(owner.risk)
        end = _MONO(owner.source.clock)
        if (
            asyncio.current_task() is not task
            or not _financially_unmoved(owner.repository, root, coordinate)
            or _held(owner, approval) is not held
            or _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is not configuration
            or _CONFIGURATION_CAPTURE(configuration) != view
            or type(inputs) is not PaperSettingInputs
            or end < now
            or end >= deadline
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CURRENT_PARENT_CHANGED")
        spec = _INSTRUMENT(OwnedInstruments(_REPOSITORY_MARKET(owner.repository)), approval.key)
        profile = next(
            (row for row in owner.venue.settings.profiles if row.key == approval.key), None
        )
        if spec is None or profile is None or not _profile_matches(profile, spec):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PROFILE_REQUIRED")
        kind = _setting_inputs_type()
        return kind(held, inputs, spec, profile, view, deadline)

    def retain_dispatch(
        self,
        engine: ExecEngine,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        request: OrderRequest,
        record: DispatchRecord,
    ) -> None:
        owner = _PLAN_OWNED(self)
        task = asyncio.current_task()
        _engine(owner, self, engine)
        planned = None if task is None else owner.state.planned.pop(task, None)
        if task is None or planned is None:
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_TASK_INPUTS_REQUIRED")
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
        payload = canonical_bytes(
            {
                "format": "trader.native-plan-origin.v1",
                "approval_json": planned.approval_json,
                "spec_json": planned.spec_json,
                "facts_json": planned.facts_json,
                "request_json": _json(OrderRequest, request),
                "record_json": body.decode("ascii"),
            }
        )
        owner.state.final[task] = _Final(weakref.ref(engine), record, body, planned, payload)

    def take_dispatch_origin(
        self, engine: ExecEngine, admitted_approval: ApprovedOrderIntent, record: DispatchRecord
    ) -> bytes:
        owner = _PLAN_OWNED(self)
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

    (_segment_root_record,) = (
        expected for name, expected in _SEGMENT_LOCAL_FUNCTIONS if name == "_PAPER_SEGMENT_ROOT"
    )
    _segment_configuration = (
        _segment_root_record,
        _SEGMENT_LOCAL_FUNCTIONS,
        _SEGMENT_NATIVE_GLOBALS,
        (type, FunctionType, tuple, dict, str, len, any, zip, ValueError),
        NativePaperPlanUnavailableError,
        "PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED",
        PaperConfigurationUnavailable,
    )
    del _segment_root_record

    def _segment_originals(
        self,
    ) -> tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]:
        """Delegate only the earlier original guard held by the existing VA owner."""
        root, local_table, global_table, primitives, refusal, _scope_code, root_error = (
            self.__class__.__dict__["_segment_configuration"]
        )
        (
            kind_of,
            function_kind,
            tuple_kind,
            dict_kind,
            str_kind,
            length_of,
            any_true,
            paired,
            value_error,
        ) = primitives
        own_role = self.__class__.__dict__["_segment_helper_shape"]
        operation = own_role[0]
        if (
            operation.__code__ is not own_role[1]
            or operation.__globals__ is not own_role[2]
            or operation.__closure__ is not own_role[3]
            or operation.__defaults__ is not own_role[5]
            or operation.__kwdefaults__ is not own_role[6]
            or any_true(
                cell.cell_contents is not value
                for cell, value in paired(operation.__closure__ or (), own_role[4], strict=True)
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        root_size, early_size, role_size, roles_size, binding_size = 2, 7, 7, 4, 3
        if (
            kind_of(root) is not tuple_kind
            or length_of(root) != root_size
            or kind_of(root[0]) is not tuple_kind
            or length_of(root[0]) != early_size
            or kind_of(root[0][0]) is not tuple_kind
            or length_of(root[0][0]) != roles_size
            or any_true(
                kind_of(role) is not tuple_kind
                or length_of(role) != role_size
                or kind_of(role[0]) is not function_kind
                for role in root[0][0]
            )
            or kind_of(root[0][2]) is not dict_kind
            or kind_of(root[0][3]) is not dict_kind
            or kind_of(root[0][4]) is not tuple_kind
            or kind_of(root[1]) is not tuple_kind
            or any_true(
                kind_of(binding) is not tuple_kind
                or length_of(binding) != binding_size
                or kind_of(binding[0]) is not dict_kind
                or kind_of(binding[1]) is not str_kind
                for binding in (*root[0][4], *root[1])
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        early, bindings = root
        roles, declared, defining_scope, home, primitive_bindings, guard_row, absent = early
        if (
            home.get("_PAPER_SEGMENT_EARLY") is not early
            or home.get("_PAPER_SEGMENT_ROOT") is not root
            or home.get("_LOCAL_FUNCTIONS") is not local_table
            or home.get("_NATIVE_GLOBALS") is not global_table
            or not any_true(row is guard_row for row in global_table)
            or roles[0][0] is not guard_row[2]
            or defining_scope.get("_NATIVE_SEGMENT_SUPPLIER") is not declared
            or defining_scope.get("_native_segment_operations") is not roles[1][0]
            or home.get("_original_native_functions") is not roles[2][0]
            or home.get("_original_ordering_fields") is not roles[3][0]
            or any_true(
                scope.get(key, absent) is not value
                for scope, key, value in (*primitive_bindings, *bindings)
            )
            or any_true(
                current.__code__ is not code
                or current.__globals__ is not scope
                or current.__closure__ is not cells
                or current.__defaults__ is not defaults
                or current.__kwdefaults__ is not keywords
                or length_of(current.__closure__ or ()) != length_of(values)
                or any_true(
                    cell.cell_contents is not value
                    for cell, value in paired(current.__closure__ or (), values, strict=True)
                )
                for current, code, scope, cells, values, defaults, keywords in roles
            )
        ):
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        check, getter = roles[2][0], roles[1][0]
        try:
            check()
            guard, model = getter()
        except (value_error, root_error) as cause:
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from cause
        if guard is not roles[0][0]:
            raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return guard, model

    _segment_helper_shape = (
        _segment_originals,
        _segment_originals.__code__,
        _segment_originals.__globals__,
        _segment_originals.__closure__,
        tuple(cell.cell_contents for cell in _segment_originals.__closure__ or ()),
        _segment_originals.__defaults__,
        _segment_originals.__kwdefaults__,
    )


def _venue_scope(venue: PaperVenue) -> VenueScope:
    _original(venue, _VENUE)
    return venue.settings.scope


def _venue_inputs(binding: _RuntimeBinding, venue: PaperVenue) -> bool:
    _original(venue, _VENUE)
    originals = binding.venue_inputs.get(id(venue))
    namespace = object.__getattribute__(venue, "__dict__")
    names = (
        "settings",
        "market",
        "wire",
        "store",
        "intents",
        "waiter",
        "financial_store",
        "_lock",
    )
    if any(name not in namespace for name in names):
        return False
    actuals = tuple(namespace[name] for name in names)
    return (
        type(originals) is tuple
        and len(originals) == len(names)
        and all(actual is original for actual, original in zip(actuals, originals, strict=True))
    )


def _read_operations(repository: NativePaperRiskRepository) -> tuple[FunctionType, ...]:
    # Defining-module originals precede every binding; these are code fences, not issuance.
    if type(repository) is not _NATIVE_PAPER_READ_CLASS:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_READ_REQUIRED")
    operations = []
    for name, operation, code, namespace in _NATIVE_PAPER_READ_ORIGINALS:
        if (
            vars(_NATIVE_PAPER_READ_CLASS).get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
        ):
            raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_READ_REQUIRED")
        operations.append(operation)
    return tuple(operations)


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


def _plan_read_operations(
    repository: NativePaperRiskRepository,
) -> tuple[FunctionType, FunctionType, FunctionType]:
    """The plan's own three read originals, by name, out of the whole checked census.

    The census also holds the physical-accounting originals since 419a7396a3 (six rows); a
    plan reads with ``read``, ``capture_source_async`` and ``_capture_root`` only.
    """
    named = {operation.__name__: operation for operation in _read_operations(repository)}
    return named["read"], named["capture_source_async"], named["_capture_root"]


def _check_owners(owner: _Owners) -> None:
    _read_operations(owner.repository)
    if asyncio.get_running_loop() is not owner.loop:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ORIGINAL_LOOP_REQUIRED")
    _runtime_storage(_RUNTIME_METADATA, owner.runtime)
    _check_risk(owner.risk)
    for value, surface in (
        (owner.runtime, _RUNTIME),
        (owner.repository, _REPOSITORY),
        (owner.market, _MARKET),
        (owner.hub, _HUB),
        (owner.intake, _INTAKE),
        (owner.venue, _VENUE),
    ):
        _original(value, surface)
    _SETTINGS.check()
    _CLOCK.check()
    _INSTRUMENTS.check()
    _CORRECTED.check()
    _NATIVE_FLAT_PORTS_CANONICAL(_NATIVE_FLAT_SOURCE_PORTS)
    source = tuple.__getitem__(_NATIVE_FLAT_SOURCE_PORTS, 1)(owner.financial)
    values = native_paper_market_bundle_values(owner.clock_bundle)
    if (
        source is not owner.source
        or source.closed[0]
        or len(source.bound) != 1
        or source.bound[0] is not owner.binding
        or owner.binding.runtime() is not owner.runtime
        or owner.binding.paper() is not owner.runtime._paper
        or owner.binding.loop is not owner.loop
        or owner.runtime._loop is not owner.loop
        or owner.runtime._configuration_load is not owner.binding.configuration
        or _RUNTIME_STORE(owner.runtime) is not source.store
        or _RUNTIME_REPOSITORY(owner.runtime) is not owner.repository
        or source.store is not owner.runtime._store
        or source.clock is not owner.runtime._clock
        or owner.runtime._paper is None
        or owner.runtime._paper.financial is not owner.binding.financial
        or owner.venue.store is not owner.runtime._paper
        or owner.venue.financial_store is not owner.runtime._paper
        or owner.runtime._paper._financial_scopes
        != tuple(row.scope for row in source.settings_by_scope)
        or owner.binding.financial.source is not owner.financial
        or owner.runtime._open_source is not owner.financial
        or owner.runtime._open_policy is not source.policy
        or owner.runtime._settings is not owner.settings
        or owner.settings is not source.settings
        or owner.settings.values is not owner.values
        or owner.settings.versions is not owner.versions
        or owner.intake._risk_gate is not owner.risk
        or owner.risk._repository is not owner.repository
        or owner.risk._source is not owner.risk_source
        or values["_runtime"] is not owner.runtime
        or values["_repository"] is not owner.repository
        or values["_clock"] is not source.clock
        or owner.market._bundle is not owner.clock_bundle
        or owner.market._controller is not _REPOSITORY_MARKET(owner.repository)
        or _MARKET_HUB(owner.market) is not owner.hub
        or owner.hub._clock is not source.clock
        or not any(venue is owner.venue for venue in owner.binding.venues)
        or not _venue_inputs(owner.binding, owner.venue)
        or _venue_scope(owner.venue) != owner.scope
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_OWNERS_CHANGED")
    _MARKET_LINKS(owner.market, owner.hub)
    _MARKET_RISK_LINKS(owner.market)


def _check_risk(engine: RiskEngine) -> None:
    metadata = _NATIVE_PAPER_ENTRY_PREPARATION
    if type(metadata) is not _EngineMetadata:
        raise InvalidCommit("PAPER_PREPARATION_ORIGINAL_ENGINE_REQUIRED")
    _ENGINE_METADATA_CHECK(metadata, engine)
    _original(engine, metadata.surface)


def _held(owner: _Owners, approved: ApprovedOrderIntent) -> IntakeResult | None:
    record = owner.intake._records.get(approved.intent_id)
    if record is None or record.result is None:
        return None
    held = _INTAKE_LATEST(owner.intake, record.intent)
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
    configuration = _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER)
    if type(configuration) is not NativePaperConfigurationOwner:
        return None
    _original(configuration, _CONFIGURATION)
    if configuration._source is not owner.binding.configuration:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_CONFIGURATION_SOURCE_CHANGED")
    view = _CONFIGURATION_CAPTURE(configuration)
    if view.availability is not PaperConfigAvailability.ACTIVE or view.activation is None:
        return None
    return configuration, view


def _prices(owner: _Owners, approved: ApprovedOrderIntent, mono_ns: int) -> _Prices | None:
    snapshot = owner.hub.view.symbol(approved.symbol)
    now = _UTC(RepositoryClock(owner.repository))
    if (
        snapshot is None
        or snapshot.record.venue is not approved.venue
        or now is None
        or now >= approved.valid_until_utc_ns
    ):
        __import__("sys").stderr.write("DIAGN prices:L873" + " " + repr({n: locals().get(n) for n in ("now", "mono_ns", "mark_at", "top_at")}) + " valid_until=" + str(getattr(locals().get("approved"), "valid_until_utc_ns", None)) + " q=" + repr(getattr(locals().get("quality"), "max_age_mark_ms", None)) + "/" + repr(getattr(locals().get("quality"), "max_age_book_top_ms", None)) + "\n")  # DIAG
        return None
    mark, top = snapshot.mark, snapshot.top
    mark_at, top_at = snapshot.mark_received_mono_ns, snapshot.top_received_mono_ns
    if mark is None or top is None or mark_at is None or top_at is None:
        __import__("sys").stderr.write("DIAGN prices:L877" + " " + repr({n: locals().get(n) for n in ("now", "mono_ns", "mark_at", "top_at")}) + " valid_until=" + str(getattr(locals().get("approved"), "valid_until_utc_ns", None)) + " q=" + repr(getattr(locals().get("quality"), "max_age_mark_ms", None)) + "/" + repr(getattr(locals().get("quality"), "max_age_book_top_ms", None)) + "\n")  # DIAG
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
        __import__("sys").stderr.write("DIAGN prices:L888" + " " + repr({n: locals().get(n) for n in ("now", "mono_ns", "mark_at", "top_at")}) + " valid_until=" + str(getattr(locals().get("approved"), "valid_until_utc_ns", None)) + " q=" + repr(getattr(locals().get("quality"), "max_age_mark_ms", None)) + "/" + repr(getattr(locals().get("quality"), "max_age_book_top_ms", None)) + "\n")  # DIAG
        return None
    return _Prices(mark.mark, top.ask if approved.side is Side.BUY else top.bid, now)


def _build_planned(
    owner: _Owners,
    approved: ApprovedOrderIntent,
    key: DispatchKey,
    held: IntakeResult,
    before: int,
    deadline_ns: int,
) -> _Planned | None:
    active = _active(owner)
    if active is None:
        __import__("sys").stderr.write("DIAGN build:L906" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
        return None
    configuration, view = active
    if view.activation is None:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_ACTIVE_VIEW_CHANGED")
    spec = _INSTRUMENT(OwnedInstruments(_REPOSITORY_MARKET(owner.repository)), approved.key)
    profile = next((row for row in owner.venue.settings.profiles if row.key == approved.key), None)
    if spec is None or profile is None or not _profile_matches(profile, spec):
        __import__("sys").stderr.write("DIAGN build:L913" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
        return None
    selection = view.activation.selection
    cap = owner.source.policy.ceilings.max_slippage_bps.get(approved.family)
    if (
        profile.maker_fee != selection.maker_rate
        or profile.taker_fee != selection.taker_rate
        or cap is None
    ):
        __import__("sys").stderr.write("DIAGN build:L921" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
        return None
    prices = _prices(owner, approved, before)
    if prices is None:
        __import__("sys").stderr.write("DIAGN build:L924" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
        return None
    end = _MONO(owner.source.clock)
    _check_owners(owner)
    if (
        end < before
        or end >= deadline_ns
        or _held(owner, approved) is not held
        or _CONFIGURATION_CAPTURE(configuration) != view
    ):
        __import__("sys").stderr.write("DIAGN build:L933" + " now=" + str(locals().get("now_mono")) + " end=" + str(locals().get("end")) + " dl=" + str(locals().get("deadline_ns")) + "\n")  # DIAG
        return None
    if held.answer is None:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_RETAINED_ANSWER_CHANGED")
    liquidation = held.answer.verdict.liq_price_estimate
    facts = PlanFacts(
        scope=owner.scope,
        capabilities=_VENUE_CAPABILITIES(owner.venue, approved.key),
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
        gtd_s=_GET(owner.settings, EXEC_ENTRY_GTD_S),
        gtx_ttl_s=_GET(owner.settings, EXEC_ENTRY_GTX_TTL_S),
        resting_allowed=_GET(owner.settings, EXEC_ENTRY_RESTING_ALLOWED),
        remainder_policy=RemainderPolicy(_GET(owner.settings, EXEC_ENTRY_REMAINDER_POLICY)),
        protection_deadline_mono_ns=end
        + _GET(owner.settings, PROTECT_VERIFY_DEADLINE_MS) * NS_PER_MS,
    )
    return _Planned(
        approved,
        spec,
        facts,
        _json(ApprovedOrderIntent, approved),
        _json(InstrumentRiskSpec, spec),
        _json(PlanFacts, facts),
        *_root_with_coordinate(owner.repository, view, deadline_ns),
    )


def _root_with_coordinate(
    repository: NativePaperRiskRepository, view: object, deadline_ns: int
) -> tuple[object, object, int, object]:
    root, coordinate = repository._root_and_coordinate()
    return root, view, deadline_ns, coordinate


def _current_plan(owner: _Owners, planned: _Planned) -> None:
    configuration = _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER)
    if type(configuration) is not NativePaperConfigurationOwner:
        raise NativePaperPlanUnavailableError("PAPER_PLAN_CONFIGURATION_UNAVAILABLE")
    _original(configuration, _CONFIGURATION)
    now = _MONO(owner.source.clock)
    if (
        now < planned.facts.now_mono_ns
        or now >= planned.deadline_ns
        or not _financially_unmoved(owner.repository, planned.root, planned.coordinate)
        or _CONFIGURATION_CAPTURE(configuration) != planned.configuration
        or _held(owner, planned.approved) is None
    ):
        raise NativePaperPlanUnavailableError("PAPER_PLAN_CAPTURE_CHANGED")


def _engine(owner: _Owners, plans: NativePaperPlans, engine: ExecEngine) -> None:
    _original(engine, _ENGINE)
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


_PLAN_SURFACE = _surface(
    NativePaperPlans, ("_segment_configuration", "_segment_helper_shape", "__class__")
)
_PLAN_OWNED = NativePaperPlans._owned

# Original defining refs for a future concrete PAPER consumer; DATA, not a grant.
_NATIVE_PAPER_PLAN_ORIGINAL_METHODS = (
    ("__init__", NativePaperPlans.__init__),
    ("_owned", NativePaperPlans._owned),
    ("inputs", NativePaperPlans.inputs),
    ("retain_dispatch", NativePaperPlans.retain_dispatch),
    ("take_dispatch_origin", NativePaperPlans.take_dispatch_origin),
)


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperEntryStage:
    """One original final-stage loan; shape/bytes alone are never issuance."""

    plans: NativePaperPlans
    owner: _Owners
    final: _Final
    task: weakref.ReferenceType[asyncio.Task[object]]
    deadline_ns: int


_ENTRY_STAGES: weakref.WeakKeyDictionary[
    _NativePaperEntryStage,
    tuple[NativePaperPlans, _Owners, _Final, weakref.ReferenceType[asyncio.Task[object]], int],
] = weakref.WeakKeyDictionary()
_ENTRY_STAGE_SURFACE = _surface(_NativePaperEntryStage, ("__hash__", "__eq__"))


def _take_native_paper_entry_stage(
    plans: NativePaperPlans,
    engine: ExecEngine,
    approval: ApprovedOrderIntent,
    record: DispatchRecord,
    *,
    deadline_ns: int,
) -> _NativePaperEntryStage:
    metadata = _NATIVE_PAPER_ENTRY_STAGE_METADATA
    if metadata is None:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_CANONICAL_STAGE_DEFINITION_REQUIRED")
    _ENTRY_PLAN_METADATA_CHECK(metadata)
    owner = _PLAN_OWNED(plans)
    task = asyncio.current_task()
    final = None if task is None else owner.state.final.get(task)
    if (
        final is None
        or task is None
        or type(deadline_ns) is not int
        or deadline_ns <= _MONO(owner.source.clock)
    ):
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_ORIGINAL_FINAL_STAGE_REQUIRED")
    # The unchanged original observer consumes its own once-only final origin.
    original = cast(
        "FunctionType", dict(_NATIVE_PAPER_PLAN_ORIGINAL_METHODS)["take_dispatch_origin"]
    )
    payload = original(plans, engine, approval, record)
    if payload != final.payload:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_FINAL_STAGE_CHANGED")
    stage_type = _entry_stage_type()
    stage = stage_type(
        plans, owner, final, weakref.ref(task), min(final.planned.deadline_ns, deadline_ns)
    )
    _ENTRY_STAGES[stage] = (plans, owner, final, stage.task, stage.deadline_ns)
    return stage


def _check_native_paper_entry_stage(stage: object, *, caller: bool) -> _EntryPlanData:
    metadata = _NATIVE_PAPER_ENTRY_STAGE_METADATA
    if metadata is None:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_CANONICAL_STAGE_DEFINITION_REQUIRED")
    _ENTRY_PLAN_METADATA_CHECK(metadata)
    stage_type = _entry_stage_type()
    if type(stage) is not stage_type or stage not in _ENTRY_STAGES:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_UNISSUED_FINAL_STAGE")
    original = _ENTRY_STAGES[stage]
    if any(
        actual is not captured
        for actual, captured in zip(
            (stage.plans, stage.owner, stage.final, stage.task), original[:4], strict=True
        )
    ):
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_IMMUTABLE_STAGE_CHANGED")
    if type(stage.deadline_ns) is not int or stage.deadline_ns != original[4]:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_IMMUTABLE_STAGE_HORIZON_CHANGED")
    owner, final = stage.owner, stage.final
    if final.record.client_id is None or final.record.quantity is None:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_QUANTIFIED_FINAL_RECORD_REQUIRED")
    _PLAN_SURFACE.check()
    if (
        _OWNERS.get(stage.plans) is not owner
        or stage.task() is None
        or final.engine() is None
        or final.record_json != canonical_bytes(final.record.body())
        or _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is None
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
            settle_window_ns=_GET(owner.settings, EXEC_SETTLE_WINDOW_MS) * NS_PER_MS,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.CREATED,
        ),
        final.planned.approval_json,
        stage.deadline_ns,
    )


# Only the canonical defining namespace completes executable-stage metadata.
# Isolated copies may still exercise the unchanged DATA/refusal APIs; they cannot
# complete or issue this native stage, and do not replace the canonical capsule.
_NATIVE_PAPER_ENTRY_STAGE_METADATA = (
    _complete_paper_entry_plan_metadata() if __name__ == "trader.sys.service.paper_plans" else None
)


def _entry_stage_type() -> type[_NativePaperEntryStage]:
    _ENTRY_STAGE_SURFACE.check()
    if _NativePaperEntryStage is not _ENTRY_STAGE_SURFACE.cls:
        raise NativePaperPlanUnavailableError("PAPER_ENTRY_ORIGINAL_STAGE_DEFINITION_REQUIRED")
    return _NativePaperEntryStage


@dataclass(frozen=True, slots=True)
class NativePaperSettingInputs:
    """Original latest P4 and current H5 DATA; no SYSTEM send/ENTRY permission."""

    held: IntakeResult
    inputs: PaperSettingInputs
    spec: InstrumentRiskSpec
    profile: VenueProfile
    configuration: NativePaperConfigView
    deadline_ns: int


_SETTING_INPUT_SURFACE = _surface(NativePaperSettingInputs)


def _setting_inputs_type() -> type[NativePaperSettingInputs]:
    _SETTING_INPUT_SURFACE.check()
    if NativePaperSettingInputs is not _SETTING_INPUT_SURFACE.cls:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_DATA_REQUIRED")
    return NativePaperSettingInputs


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _SettingParentMetadata:
    owner: _Owners
    configuration: NativePaperConfigurationOwner
    record: object
    epoch: object
    raw: bytes


_SETTING_PARENT_METADATA_SURFACE = _surface(_SettingParentMetadata)


def _setting_parent_capture(
    plans: NativePaperPlans, inputs: NativePaperSettingInputs
) -> _SettingParentMetadata:
    if type(inputs) is not _setting_inputs_type():
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_DATA_REQUIRED")
    owner = _PLAN_OWNED(plans)
    active = _active(owner)
    if active is None or active[1] != inputs.configuration:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CURRENT_CONFIGURATION_REQUIRED")
    configuration = active[0]
    record = configuration._record
    if record is None:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_CONFIGURATION_REQUIRED")
    _SETTING_PARENT_METADATA_SURFACE.check()
    result = _SettingParentMetadata(owner, configuration, record, configuration._epoch, record.raw)
    _setting_parent_metadata(plans, result, inputs)
    return result


def _setting_parent_metadata(
    plans: NativePaperPlans, owner: object, inputs: NativePaperSettingInputs
) -> _Owners:
    """Recheck original captured ownership on a genuine worker; no loop API."""
    _SETTING_PARENT_METADATA_SURFACE.check()
    if (
        _SettingParentMetadata is not _SETTING_PARENT_METADATA_SURFACE.cls
        or type(owner) is not _SettingParentMetadata
        or type(inputs) is not _setting_inputs_type()
    ):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_CAPTURE_REQUIRED")
    parent = owner
    original_owner, configuration, record, epoch, raw = (
        parent.owner,
        parent.configuration,
        parent.record,
        parent.epoch,
        parent.raw,
    )
    owner = original_owner
    _PLAN_SURFACE.check()
    _SETTING_INPUT_SURFACE.check()
    if (
        type(plans) is not NativePaperPlans
        or _OWNERS.get(plans) is not owner
        or type(owner) is not _Owners
    ):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_OWNER_REQUIRED")
    _original(plans, _PLAN_SURFACE)
    for value, surface in (
        (owner.runtime, _RUNTIME),
        (owner.repository, _REPOSITORY),
        (owner.market, _MARKET),
        (owner.hub, _HUB),
        (owner.intake, _INTAKE),
        (owner.venue, _VENUE),
    ):
        _original(value, surface)
    _SETTINGS.check()
    _CLOCK.check()
    _check_risk(owner.risk)
    _runtime_storage(_RUNTIME_METADATA, owner.runtime)
    _NATIVE_FLAT_PORTS_CANONICAL(_NATIVE_FLAT_SOURCE_PORTS)
    source = tuple.__getitem__(_NATIVE_FLAT_SOURCE_PORTS, 1)(owner.financial)
    _original(configuration, _CONFIGURATION)
    _CONFIGURATION_CURRENT(configuration)
    actual_record = configuration._record
    if (
        actual_record is None
        or actual_record is not record
        or configuration._epoch is not epoch
        or actual_record.raw != raw
    ):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_CONFIGURATION_CHANGED")
    _CONFIGURATION_MATCH(configuration, actual_record)
    held = inputs.held
    if (
        type(inputs) is not NativePaperSettingInputs
        or held.answer is None
        or held.answer.approval is None
        or _held(owner, held.answer.approval) is not held
        or _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is not configuration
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
        or owner.settings.values is not owner.values
        or owner.settings.versions is not owner.versions
        or _RUNTIME_REPOSITORY(owner.runtime) is not owner.repository
        or _RUNTIME_STORE(owner.runtime) is not source.store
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


def _setting_parent_operations_current() -> None:
    for name, operation, code, namespace in _SETTING_PARENT_OPERATIONS:
        if (
            globals().get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_INPUTS_REQUIRED")


_SETTING_PARENT_CHECK_ROLE = (
    _setting_parent_operations_current,
    _setting_parent_operations_current.__code__,
    _setting_parent_operations_current.__globals__,
)


_SETTING_PARENT_OPERATIONS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "_setting_parent_capture",
        "_setting_parent_metadata",
        "_CONFIGURATION_CURRENT",
        "_CONFIGURATION_MATCH",
        "_PLAN_OWNED",
        "_check_owners",
        "_check_risk",
        "_held",
        "_active",
        "_profile_matches",
        "_setting_inputs_type",
        "_INTAKE_LATEST",
        "_REPOSITORY_ROOT",
        "_REPOSITORY_CONFIG",
        "_CONFIGURATION_CAPTURE",
        "_MONO",
        "_GET",
        "_INSTRUMENT",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)


def _issue_native_paper_setting_parent_completion() -> tuple[
    object, Callable[[object], FunctionType]
]:
    namespace = globals()
    original = cast("FunctionType", _setting_parent_operations_current)
    declaration = _SETTING_PARENT_CHECK_ROLE
    operations = _SETTING_PARENT_OPERATIONS
    code, original_globals = original.__code__, original.__globals__
    closure = original.__closure__
    contents = tuple(cell.cell_contents for cell in closure or ())
    issued = object()

    def require(candidate: object) -> FunctionType:
        if candidate is not issued:
            raise ValueError("PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION")
        if (
            namespace.get("_NATIVE_PAPER_SETTING_PARENT_COMPLETION") is not issued
            or namespace.get("_setting_parent_operations_current") is not original
            or namespace.get("_SETTING_PARENT_CHECK_ROLE") is not declaration
            or namespace.get("_SETTING_PARENT_OPERATIONS") is not operations
            or original.__code__ is not code
            or original.__globals__ is not original_globals
            or original.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise ValueError("PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED")
        return cast("FunctionType", original)

    return issued, require


_NATIVE_PAPER_SETTING_PARENT_COMPLETION, _require_native_paper_setting_parent = (
    _issue_native_paper_setting_parent_completion()
)
del _issue_native_paper_setting_parent_completion
