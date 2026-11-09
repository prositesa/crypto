"""Closed native flat PAPER genesis source, not an ENTRY or LIVE grant.

The actual Core load owns policy/seed provenance; the original public producer
owns a single funding/clock cut. Only Runtime-owned original Venue GENESIS
transitions may consume that cut. ENTRY/current conversion remains a separate
original actor/reservation adapter and is deliberately unavailable here.
"""

# ruff: noqa: SLF001, TRY301 -- Fixed original composition; cleanup retains real loan failures.

from __future__ import annotations

import asyncio
import sys
import weakref
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from types import FunctionType, MethodType, ModuleType
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import TypeAdapter

from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.state import PaperOperationClock
from trader.adapters.paper.venue import _NATIVE_FLAT_VENUE_DECLARATION, PaperVenue
from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS
from trader.config.keys import (
    DATA_MAX_AGE_MARK_MS,
    DATA_VERIFY_MAX_AGE_S,
    PAPER_FAULT_RATE,
    PAPER_IMPACT_COEFFICIENT,
    PAPER_LATENCY_SOURCE,
    PAPER_QUEUE_AHEAD_FACTOR,
    PAPER_SEED,
    PHASE_5_JOURNAL_KEYS,
)
from trader.config.settings import Settings
from trader.recon.recovery import _NATIVE_PAPER_RESTORE_ORIGINALS
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import DecisionReceipt, PreparedStateEvents
from trader.risk.native_paper import (
    _JOURNAL_ISSUER_CHECK,
    _JOURNAL_ISSUER_CLASS,
    _journal_issuer_definition,
)
from trader.risk.paper_prepared import _entry_plan_metadata, _surface
from trader.risk.prepared import _fingerprint
from trader.store.repos.paper import (
    _DECLARE_NATIVE_FLAT_SOURCE,
    _NATIVE_FLAT_CHECK_HISTORY,
    _NATIVE_FLAT_HISTORY,
    _NativeEconomicCommit,
    PaperRepository,
    _NativeFlatHistory,
)
from trader.store.runtime import (
    _NATIVE_FLAT_GENERATION_CURRENT,
    _PAPER_PROFILE_CONFIGURATION_GENERATION,
    _PAPER_PROFILE_STARTUP_CALL,
    ConfigurationGeneration,
    ExecutionStoreRuntime,
)
from trader.sys.service.paper_configuration import (
    _SETTINGS_VALUE_IDENTITY,
    NativePaperConfiguration,
)
from trader.sys.service.paper_funding import (
    _HUB,
    _OWNER_METHODS,
    NativePaperFunding,
    NativePaperFundingCut,
)
from trader.sys.service.paper_profiles import (
    _CHECK as _CHECK_PROFILE,
)
from trader.sys.service.paper_profiles import (
    NativePaperProfileInputs,
    load_native_paper_profile_inputs,
    native_usdm_paper_profile,
)
from trader.sys.service.paper_runtime import (
    _NATIVE_FLAT_RUNTIME_DECLARATION,
    NativePaperRuntime,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.paper_financial import (
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperIntentFinancial,
    PaperPoolGenesis,
    PaperPoolPrice,
    copy_financial_inputs,
    encode_financial,
    native_paper_projection,
    policy_hash,
)
from trader_domain.paper_native_flat import NativeFlatCapital, NativeFlatInstrumentGenesis
from trader_domain.paper_ports import (
    _NATIVE_PAPER_STATE_CODECS,
    PaperContractPrint,
    PaperIntentContext,
    PaperSaved,
    PaperTransition,
    encode_transition,
)
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_replay import decode_decision_context
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_ports import DispatchToken
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import (
    DAY_NS,
    RiskState,
    StateStatus,
    StateTransition,
    transition_records,
)
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.risk.native_paper import NativePaperWork
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_financial import PaperFinancialRepository
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_records import RiskEventRecord, RiskStateRecord


class NativePaperFinancialUnavailableError(ValueError):
    """Actual provenance/lifetime/current facts unavailable; never an empty fallback."""


_FUNDING = dict(_OWNER_METHODS)
_GUARD_PROFILE = dict(_LOCAL_FUNCTIONS)["_BUILD_GUARD_PROFILE_NATIVE"]
_UNIT_SOURCE = "ORIGINAL_VIRTUAL_USD_SEED_ACCOUNTING_UNIT"


def _class_declaration(declaration: tuple[object, ...]) -> None:
    kind, methods, absent = declaration
    if not isinstance(kind, type) or not isinstance(methods, tuple):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_KIND_REQUIRED")
    for name, original in methods:
        if vars(kind).get(name, absent) is not original:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_METHOD_CHANGED")


def _declaration(owner: object, declaration: tuple[object, ...]) -> None:
    _class_declaration(declaration)
    kind, methods, absent = declaration
    if type(owner) is not kind or not isinstance(methods, tuple):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_KIND_REQUIRED")
    for name, original in methods:
        if original is absent or isinstance(original, (property, classmethod)):
            continue
        actual = getattr(owner, name, None)
        if isinstance(original, staticmethod):
            if actual is not original.__func__:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_ORIGINAL_METHOD_CHANGED"
                )
        elif (
            type(actual) is not MethodType
            or actual.__self__ is not owner
            or actual.__func__ is not original
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_METHOD_CHANGED")


class _NoEntryContext:
    def context(self, key: DispatchKey) -> PaperIntentContext:  # noqa: ARG002 -- Preserve the original protocol signature; no ENTRY context exists.
        raise NativePaperFinancialUnavailableError("PAPER_ORIGINAL_ENTRY_ADAPTER_UNAVAILABLE")


class _NoContractPrice:
    def latest(self, _key: InstrumentKey) -> PaperContractPrint | None:
        return None


class _NoEntryWaiter:
    async def wait_until(self, deadline_mono_ns: int) -> None:  # noqa: ARG002 -- Preserve the original protocol signature; this port never grants ENTRY.
        raise NativePaperFinancialUnavailableError("PAPER_ORIGINAL_ENTRY_ADAPTER_UNAVAILABLE")


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _SourceOrigin:
    settings: Settings
    store: ExecutionStoreRuntime
    core: WriterThread
    generation: ConfigurationGeneration
    clock: SystemClock
    loan: NativePaperProfileInputs
    close_loan: Callable[[], None]
    market: BinanceMarketSource
    funding: NativePaperFunding
    keys: tuple[InstrumentKey, ...]
    policy: PaperFinancialPolicy
    policy_bytes: bytes
    settings_by_scope: tuple[PaperSettings, ...]
    max_age_ns: int
    read_wait_ns: int
    bound: list[_RuntimeBinding] = field(default_factory=list)
    closed: list[bool] = field(default_factory=lambda: [False])


@dataclass(slots=True)
class _RuntimeBinding:
    runtime: weakref.ReferenceType[NativePaperRuntime]
    paper: weakref.ReferenceType[PaperRepository]
    configuration: NativePaperConfiguration
    financial: PaperFinancialRepository
    financial_policy: PaperFinancialPolicy
    loop: asyncio.AbstractEventLoop
    task: weakref.ReferenceType[asyncio.Task[object]] | None = None
    cut: NativePaperFundingCut | None = None
    venues: list[PaperVenue] = field(default_factory=list)
    venue_inputs: dict[int, tuple[object, ...]] = field(default_factory=dict)
    admitted: dict[int, tuple[PaperVenue, PaperTransition, NativePaperFundingCut]] = field(
        default_factory=dict
    )
    prepared: dict[int, _Prepared] = field(default_factory=dict)
    initial_cuts: dict[_InitialStateCut, tuple[object, ...]] = field(default_factory=dict)
    economic: _EconomicBinding | None = None


@dataclass(slots=True)
class _EconomicBinding:
    records: object
    plans: object
    owners: object
    prices: object
    venue: PaperVenue
    funding: NativePaperFunding
    operations: dict[asyncio.Task[object], _EconomicOperation] = field(default_factory=dict)
    issued: dict[int, tuple[_EconomicOperation, tuple[object, ...]]] = field(default_factory=dict)
    failures: list[BaseException] = field(default_factory=list)


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _EconomicOperation:
    source: weakref.ReferenceType[NativePaperFinancialSource]
    binding: _EconomicBinding
    caller: asyncio.Task[object]
    actor_lease: object
    before: object
    previous_digest: str
    machine_before: object
    backend: object
    configuration: object
    configuration_epoch: object
    record: object
    request: object
    request_bytes: bytes
    token: object
    receipt: object
    receipt_fingerprint: str
    read_source: object
    deadline_ns: int
    phase: _EconomicPhase


@dataclass(slots=True)
class _EconomicPhase:
    task: asyncio.Task[object] | None = None
    revoked: bool = False
    clock: PaperOperationClock | None = None
    history: _NativeFlatHistory | None = None
    funding: NativePaperFundingCut | None = None
    transition: PaperTransition | None = None
    physical: object | None = None
    installed: bool = False
    reaped: bool = False


@dataclass(frozen=True, slots=True, eq=False)
class _EconomicContractPrices:
    source: weakref.ReferenceType[NativePaperFinancialSource]

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        _economic_originals()
        source = self.source()
        if source is None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_PRICE_SOURCE_RETIRED")
        return source._economic_contract_price(key)


@dataclass(frozen=True, slots=True)
class _Prepared:
    proposed: PaperTransition
    original: PaperTransition
    venue: PaperVenue
    cut: NativePaperFundingCut
    history: _NativeFlatHistory
    inputs: PaperFinancialInputs


@dataclass(frozen=True, slots=True, eq=False)
class _InitialStateCut:
    source: NativePaperFinancialSource
    runtime: NativePaperRuntime
    before: object
    task: asyncio.Task[object]
    history: _NativeFlatHistory
    controller: object
    clock: SystemClock
    configuration: object
    venues: tuple[PaperVenue, ...]
    venue_inputs: tuple[tuple[object, ...], ...]
    unit_json: bytes
    now_ns: int


class NativePaperFinancialSource:
    """One actual Core/public-source lifetime, with actual retained bootstrap work."""

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        market: BinanceMarketSource,
        keys: tuple[InstrumentKey, ...],
        *,
        deadline_ns: int,
        seal: object,
    ) -> None:
        if (
            seal is not _SOURCE_SEAL
            or hasattr(self, "_origin")
            or type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(store.clock) is not SystemClock
            or type(market) is not BinanceMarketSource
            or type(keys) is not tuple
            or not keys
            or any(type(key) is not InstrumentKey for key in keys)
            or len(set(keys)) != len(keys)
            or any(key.segment is not ContractVenue.USD_M for key in keys)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")
        if vars(NativePaperFunding).get("__init__") is not _FUNDING["__init__"]:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_FUNDING_CONSTRUCTOR_CHANGED"
            )
        funding = NativePaperFunding(market, keys)
        _FUNDING["require_source"](funding, market, keys)
        if market._bundle._clock is not store.clock:
            _FUNDING["close"](funding)
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ONE_SYSTEM_CLOCK_REQUIRED")
        loan: NativePaperProfileInputs | None = None
        close_loan: Callable[[], None] | None = None
        try:
            loan = load_native_paper_profile_inputs(settings, store, deadline_ns=deadline_ns)
            _CHECK_PROFILE(loan)
            close_loan = loan.close
            seed = loan.seed_config(deadline_ns=deadline_ns)
            if seed.book is not RiskBook.PAPER or seed.static_positions:
                raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_PRISTINE_SEED_REQUIRED")
            selection = loan.risk_selection(deadline_ns=deadline_ns)
            guard = _GUARD_PROFILE(selection, RiskBook.PAPER, store.clock)
            rtt_age = settings.get(DATA_VERIFY_MAX_AGE_S) * NS_PER_S
            market_age = settings.get(DATA_MAX_AGE_MARK_MS) * NS_PER_MS
            latency_source = settings.get(PAPER_LATENCY_SOURCE)
            if latency_source != "MEASURED_REST_RTT":
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_LATENCY_SOURCE_UNSUPPORTED"
                )
            profiles = tuple(
                native_usdm_paper_profile(
                    loan,
                    market,
                    key,
                    rtt_max_age_ns=rtt_age,
                    deadline_ns=deadline_ns,
                )
                for key in keys
            )
            if any(profile.family is not ContractFamily.CRYPTO_PERPETUAL for profile in profiles):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_NATIVE_PERPETUAL_FUNDING_REQUIRED"
                )
            identity = sha256(
                canonical_bytes(
                    {
                        "settings": _SETTINGS_VALUE_IDENTITY(settings).decode("ascii"),
                        "versions": dict(settings.versions),
                        "seed": {
                            "key": seed.origin.key,
                            "version": seed.origin.version,
                            "source": seed.origin.source,
                        },
                    }
                )
            ).hexdigest()
            # Original virtual_account._paper_account USD/USDT seed convention.
            # This is neither an observed FX quote nor a current conversion for ENTRY.
            policy = PaperFinancialPolicy(
                version=1,
                policy_id="NATIVE-FLAT-" + identity,
                pools=(
                    PaperPoolGenesis(
                        venue=VenueId.BINANCE,
                        segment=ContractVenue.USD_M,
                        asset="USDT",
                        seed_id="PAPER-CORE-" + identity,
                        wallet=seed.starting_equity_usd,
                        usd_price=Decimal(1),
                    ),
                ),
                instruments=tuple(
                    NativeFlatInstrumentGenesis(
                        kind="NATIVE_FLAT_POOL_V1",
                        profile=profile,
                        initial_wallet=seed.starting_equity_usd,
                    )
                    for profile in profiles
                ),
                ceilings=guard.ceilings,
                steps=guard.steps,
            )
            configured = tuple(
                PaperSettings(
                    scope=scope,
                    profiles=tuple(p for p in profiles if p.capabilities.scope == scope),
                    capital=tuple(
                        NativeFlatCapital(
                            kind="NATIVE_FLAT_POOL_V1", key=p.key, wallet=seed.starting_equity_usd
                        )
                        for p in profiles
                        if p.capabilities.scope == scope
                    ),
                    dual_side_position=False,
                    multi_assets_margin=False,
                    latency_source=cast('Literal["MEASURED_REST_RTT"]', latency_source),
                    rest_host="fapi",
                    rtt_max_age_ns=rtt_age,
                    market_max_age_ns=market_age,
                    impact_bps=settings.get(PAPER_IMPACT_COEFFICIENT),
                    queue_factor=settings.get(PAPER_QUEUE_AHEAD_FACTOR),
                    fault_rate=settings.get(PAPER_FAULT_RATE),
                    seed=settings.get(PAPER_SEED),
                    fill_model_version=1,
                    calibration="UNCALIBRATED",
                    financial_policy_sha256=policy_hash(policy),
                )
                for scope in dict.fromkeys(p.capabilities.scope for p in profiles)
            )
            waits = [
                key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
            ]
            if len(waits) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_REGISTERED_WAIT_REQUIRED"
                )
            read_wait_ms = settings.get(waits[0])
            if type(read_wait_ms) is not int or read_wait_ms <= 0:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_REGISTERED_WAIT_REQUIRED"
                )

            def capture_core(
                owner: WriterThread, writer: WriterConnection
            ) -> tuple[WriterThread, ConfigurationGeneration]:
                return owner, _PAPER_PROFILE_CONFIGURATION_GENERATION(store, writer)

            core, generation = _PAPER_PROFILE_STARTUP_CALL(store, capture_core)
            loan.check_current(deadline_ns=deadline_ns)
            self._origin = _SourceOrigin(
                settings,
                store,
                core,
                generation,
                store.clock,
                loan,
                close_loan,
                market,
                funding,
                keys,
                policy,
                encode_financial(policy),
                configured,
                market_age,
                read_wait_ms * NS_PER_MS,
            )
        except BaseException:
            if close_loan is not None:
                close_loan()
            _FUNDING["close"](funding)
            raise

    def _economic_metadata_check(self) -> None:
        """Fence defining holders before registry/field access, never grant an operation."""
        _economic_originals()
        _CHECK_SOURCE(self, allow_closed=True)

    def check_economic_store(self, paper: PaperRepository) -> None:
        """Authenticate the actual once-open Store even during retained FULL cleanup."""
        self._economic_metadata_check()
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_STORE_REQUIRED")
        binding = origin.bound[0]
        if (
            binding.paper() is not paper
            or paper.financial is not binding.financial
            or binding.financial.source is not self
            or binding.financial.policy is not binding.financial_policy
            or paper.owner.clock is not origin.clock
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_STORE_CHANGED")

    def bind_entry(self, records: object, plans: object, prices: object) -> None:
        """Bind only the completed original PRIMARY actor and its actual plan owners once."""
        _economic_originals()
        origin, binding = _bound(self)
        if (
            binding.economic is not None
            or binding.task is not None
            or asyncio.get_running_loop() is not binding.loop
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ONCE_ENTRY_BINDING_REQUIRED")
        metadata = _entry_plan_metadata()
        metadata.check()
        if type(plans) is not metadata.surface.cls:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_PLAN_REQUIRED")
        # The defining completed metadata fences this original method BEFORE binding.
        owned = dict(metadata.surface.slots).get("_owned")
        if type(owned) is not FunctionType:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PLAN_OWNER_REQUIRED"
            )
        owners = owned(plans)
        runtime, paper = binding.runtime(), _paper(binding)
        if (
            runtime is None
            or owners.runtime is not runtime
            or owners.financial is not self
            or owners.source is not origin
            or owners.binding is not binding
            or owners.repository is not runtime.require_started_repository()
            or owners.loop is not binding.loop
            or not any(owners.venue is venue for venue in binding.venues)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_PLAN_OWNER_REQUIRED")
        economic = _EconomicBinding(records, plans, owners, prices, owners.venue, origin.funding)
        actor_owner, _engine, _operations = _economic_actor(economic)
        if (
            actor_owner.repository is not owners.repository
            or actor_owner.runtime is not runtime
            or actor_owner.state.plans is not plans
            or actor_owner.clock is not origin.clock
            or owners.venue.store is not paper
        ):
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SAME_PRIMARY_ACTOR_REQUIRED")
        _economic_prices(economic)
        # No actor Task, order permission or operation is issued by this binding.
        binding.economic = economic

    def economic_in_task(
        self, venue: PaperVenue, token: DispatchToken, request: OrderRequest, deadline_ns: int
    ) -> bool:
        _economic_originals()
        origin = _CHECK_SOURCE(self)
        if len(origin.bound) != 1:
            return False
        binding = origin.bound[0]
        economic = binding.economic
        task = asyncio.current_task()
        return (
            economic is not None
            and venue is economic.venue
            and task is not None
            and task in economic.operations
            and economic.operations[task].token is token
            and economic.operations[task].request is request
            and economic.operations[task].deadline_ns == deadline_ns
        )

    def check_economic_lock(self, venue: PaperVenue) -> None:
        operation = _economic_operation_current(self, venue)
        if not venue._lock.locked() or operation.phase.task is not asyncio.current_task():
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_RETAINED_LOCK_REQUIRED")

    def capture_economic_clock(self, venue: PaperVenue, clock: PaperOperationClock) -> None:
        operation = _economic_operation_current(self, venue)
        if type(clock) is not PaperOperationClock or operation.phase.clock is not None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ONCE_OPERATION_CLOCK_REQUIRED"
            )
        operation.phase.clock = clock

    def context(self, key: DispatchKey) -> PaperIntentContext:
        _economic_originals()
        _origin, binding = _bound(self)
        economic = binding.economic
        if economic is None:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ENTRY_NOT_BOUND")
        operation = _economic_operation_current(self, economic.venue)
        record = cast("DispatchRecord", operation.record)
        known = cast("DecisionReceipt", operation.receipt)
        if (
            type(key) is not DispatchKey
            or key != record.key
            or _fingerprint(known) != operation.receipt_fingerprint
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_EXACT_APPROVED_DISPATCH_REQUIRED"
            )
        approval = known.answer.approval
        if approval is None or approval.provenance is None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PROVENANCE_REQUIRED"
            )
        return PaperIntentContext(
            dispatch_key=key,
            origin=record.origin.value,
            limit_set_hash=approval.limit_set_hash,
            verdict_id=approval.verdict_hash,
            reservation_id=approval.reservation_id,
            strategy_version_id=known.request.intent.strategy_version_id,
            decision_id=known.request.intent.decision_id,
        )

    def _economic_contract_price(self, key: InstrumentKey) -> PaperContractPrint | None:
        _economic_originals()
        _origin, binding = _bound(self)
        economic = binding.economic
        if economic is None:
            return None
        _economic_operation_current(self, economic.venue)
        methods = _economic_prices(economic)
        return cast("PaperContractPrint | None", methods["latest"](economic.prices, key))

    @property
    def policy(self) -> PaperFinancialPolicy:
        origin = _CHECK_SOURCE(self)
        return origin.policy

    def require_policy(self, policy: PaperFinancialPolicy) -> None:
        origin = _CHECK_SOURCE(self)
        if policy is not origin.policy or encode_financial(policy) != origin.policy_bytes:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        origin, binding = _bound(self)
        prepared = binding.prepared.get(id(transition))
        if prepared is None or prepared.proposed is not transition:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ISSUED_TRANSITION_REQUIRED")
        _core_metadata(origin)
        _FUNDING["validate"](origin.funding, prepared.cut, max_age_ns=origin.max_age_ns)
        if transition.utc_ns != prepared.cut.utc_ns:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_CUT_CHANGED")
        return copy_financial_inputs(prepared.inputs)

    def prepare_runtime(
        self,
        runtime: NativePaperRuntime,
        paper: PaperRepository,
        configuration: NativePaperConfiguration,
    ) -> None:
        """Bind the actual once-open result before GR1, never an observed Risk root."""
        origin = _CHECK_SOURCE(self)
        _declaration(runtime, _NATIVE_FLAT_RUNTIME_DECLARATION)
        _core_metadata(origin)
        if (
            origin.bound
            or runtime._settings is not origin.settings
            or runtime.require_opened_configuration_store() is not origin.store
            or runtime._open_source is not self
            or runtime._open_policy is not origin.policy
            or runtime._paper is not paper
            or runtime._configuration_load is not configuration
            or paper.owner.clock is not origin.clock
            or paper.financial is None
            or paper.financial.source is not self
            or encode_financial(paper.financial.policy) != origin.policy_bytes
            or paper._financial_scopes != tuple(row.scope for row in origin.settings_by_scope)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ACTUAL_OPEN_REQUIRED")
        _CHECK_PROFILE(origin.loan)
        origin.loan.check_runtime_configuration(
            configuration,
            deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
        )
        origin.bound.append(
            _RuntimeBinding(
                weakref.ref(runtime),
                weakref.ref(paper),
                configuration,
                paper.financial,
                paper.financial.policy,
                runtime._loop,
            )
        )

    async def bootstrap(self) -> None:
        """Actual same-loop GENESIS work, retained by the original startup worker."""
        origin, binding = _bound(self)
        task = asyncio.current_task()
        if (
            task is None
            or asyncio.get_running_loop() is not binding.loop
            or binding.task is not None
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ORIGINAL_BOOTSTRAP_TASK_REQUIRED"
            )
        binding.task = weakref.ref(cast("asyncio.Task[object]", task))
        paper = _paper(binding)
        try:
            await _core_generation(origin)
            history = await _NATIVE_FLAT_HISTORY(paper)
            _pristine_history(history)
            for key in origin.keys:
                await _FUNDING["refresh"](
                    origin.funding,
                    key,
                    deadline_ns=origin.clock.monotonic_ns() + origin.read_wait_ns,
                    max_age_ns=origin.max_age_ns,
                )
                _task(self)
            # This genuine cut precedes construction of each original transition.
            # Existing transitions are never restamped to the current clock.
            cut = _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
            for settings in origin.settings_by_scope:
                _task(self)
                _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)

                def construct(
                    writer: WriterConnection, settings: PaperSettings = settings
                ) -> PaperVenue:
                    if writer.transaction_active or not paper.owner.audit_connection_is_owned(
                        writer
                    ):
                        raise NativePaperFinancialUnavailableError(
                            "PAPER_FINANCIAL_ORIGINAL_WRITER_REQUIRED"
                        )
                    # Funding's closed graph check authenticates these actual
                    # shared native DATA owners. No market DTO grants admission.
                    _FUNDING["require_source"](origin.funding, origin.market, origin.keys)
                    hub, bundle = _HUB(origin.market), origin.market._bundle
                    _class_declaration(_NATIVE_FLAT_VENUE_DECLARATION)
                    if PaperVenue is not _NATIVE_FLAT_VENUE_DECLARATION[0]:
                        raise NativePaperFinancialUnavailableError(
                            "PAPER_FINANCIAL_ORIGINAL_VENUE_CLASS_REQUIRED"
                        )
                    venue = PaperVenue(
                        settings,
                        PaperMarket(hub._view, origin.clock, bundle._reader, _NoContractPrice()),
                        PaperWire(bundle._window, HashFaultSource()),
                        paper,
                        _NoEntryContext(),
                        _NoEntryWaiter(),
                        financial_store=paper,
                    )
                    _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
                    return venue

                venue = await paper.owner.run(construct)
                _task(self)
                binding.venues.append(venue)
                binding.venue_inputs[id(venue)] = (
                    venue.settings,
                    venue.market,
                    venue.wire,
                    venue.store,
                    venue.intents,
                    venue.waiter,
                    venue.financial_store,
                    venue._lock,
                )
                binding.cut = cut
                async with venue._lock:
                    await venue._genesis(PaperOperationClock(cut.utc_ns, cut.mono_ns))
                _task(self)
                binding.cut = None
            await _core_generation(origin)
            _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        finally:
            binding.admitted.clear()
            binding.prepared.clear()
            binding.cut = None
            binding.task = None

    async def latest(self, venue: PaperVenue) -> PaperSaved | None:
        _origin, binding = _venue(self, venue)
        paper = _paper(binding)
        return await paper.owner.run(lambda _writer: paper.latest(venue.scope))

    async def install(self, venue: PaperVenue, saved: PaperSaved) -> None:
        _origin, binding = _venue(self, venue)
        paper = _paper(binding)

        def install(writer: WriterConnection) -> None:
            if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_COMMITTED_INSTALL_REQUIRED"
                )
            current = paper.latest(venue.scope)
            if current is None or current != saved:
                raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_CURRENT_SAVED_REQUIRED")
            _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
            venue._install(current)

        await paper.owner.run(install)
        _venue(self, venue)

    def enroll(self, venue: PaperVenue, transition: PaperTransition) -> None:
        origin, binding = _venue(self, venue)
        cut = binding.cut
        if (
            cut is None
            or transition.operation != "GENESIS"
            or transition.operation_id != "GENESIS"
            or transition.scope != venue.scope
            or transition.utc_ns != cut.utc_ns
            or id(transition) in binding.admitted
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_GENESIS_REQUIRED")
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        binding.admitted[id(transition)] = venue, transition, cut

    def retire_transition(self, transition: PaperTransition) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) != 1:
            return
        binding = origin.bound[0]
        admitted = binding.admitted.get(id(transition))
        if admitted is not None and admitted[1] is transition:
            del binding.admitted[id(transition)]

    async def prepare_commit(
        self,
        paper: PaperRepository,
        original: PaperTransition,
        proposed: PaperTransition,
    ) -> None:
        origin, binding = _task(self)
        admitted = binding.admitted.get(id(original))
        if (
            _paper(binding) is not paper
            or admitted is None
            or admitted[1] is not original
            or encode_transition(original) != encode_transition(proposed)
            or id(proposed) in binding.prepared
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ORIGINAL_VENUE_TRANSITION_REQUIRED"
            )
        venue, _transition, cut = admitted
        _venue(self, venue)
        await _core_generation(origin)
        history = await _NATIVE_FLAT_HISTORY(paper)
        _pristine_history(history)
        if history.risk is not None:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_EXISTING_ROOT_CANNOT_REGENESIS"
            )
        _task(self)
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        inputs = PaperFinancialInputs(
            utc_ns=cut.utc_ns,
            source="NATIVE_CORE_AND_PUBLIC_FUNDING_GENESIS",
            prices=tuple(
                PaperPoolPrice(
                    venue=row.venue,
                    pool_id=row.pool_id,
                    usd_price=row.usd_price,
                    utc_ns=cut.utc_ns,
                    source=_UNIT_SOURCE,
                )
                for row in origin.policy.pools
            ),
            funding=cut.forecasts,
            intents=(),
            reservation_ledger=ReservationLedger(RiskBook.PAPER),
            flows=(),
            day_openings=(),
            registered_authorities={},
        )
        binding.prepared[id(proposed)] = _Prepared(proposed, original, venue, cut, history, inputs)

    def before_full(
        self,
        paper: PaperRepository,
        proposed: PaperTransition,
        writer: WriterConnection,
    ) -> None:
        origin, binding = _bound(self)
        prepared = binding.prepared.get(id(proposed))
        if _paper(binding) is not paper or prepared is None or prepared.proposed is not proposed:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ACTUAL_PREPARATION_REQUIRED"
            )
        _core_metadata(origin)
        _NATIVE_FLAT_CHECK_HISTORY(paper, prepared.history, writer)
        _FUNDING["validate"](origin.funding, prepared.cut, max_age_ns=origin.max_age_ns)

    async def after_full(self, proposed: PaperTransition) -> None:
        origin, binding = _task(self)
        prepared = binding.prepared.get(id(proposed))
        if prepared is None or prepared.proposed is not proposed:
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ACTUAL_FULL_PREPARATION_REQUIRED"
            )
        # A failed observation here cannot erase the original FULL or accounting.
        await _core_generation(origin)
        _FUNDING["validate"](origin.funding, prepared.cut, max_age_ns=origin.max_age_ns)

    def finish_commit(self, proposed: PaperTransition) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        if len(origin.bound) == 1:
            prepared = origin.bound[0].prepared.get(id(proposed))
            if prepared is not None and prepared.proposed is proposed:
                del origin.bound[0].prepared[id(proposed)]

    async def restore_initial_state(  # noqa: C901, PLR0912, PLR0915 -- One original actor/census/physical-custody scope.
        self, runtime: NativePaperRuntime
    ) -> tuple[RiskState, ...]:
        """Derive initial S9 only from complete original local PAPER reconciliation."""
        origin, binding = _bound(self)
        if binding.runtime() is not runtime or binding.task is not None or binding.initial_cuts:
            raise NativePaperFinancialUnavailableError(
                "PAPER_INITIAL_STATE_ORIGINAL_RUNTIME_REQUIRED"
            )
        task = asyncio.current_task()
        if task is None or asyncio.get_running_loop() is not binding.loop:
            raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ORIGINAL_TASK_REQUIRED")
        repository = runtime.require_started_repository()
        paper = _paper(binding)
        binding.task = weakref.ref(cast("asyncio.Task[object]", task))
        cut = None
        locks = AsyncExitStack()
        try:
            await locks.enter_async_context(repository.admission(RiskBook.PAPER))
            await _core_generation(origin)
            expected_scopes = tuple(row.scope for row in origin.settings_by_scope)
            if (
                len(binding.venues) != len(expected_scopes)
                or tuple(row.scope for row in binding.venues) != expected_scopes
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_COMPLETE_ACTORS_REQUIRED"
                )
            for venue in binding.venues:
                _initial_venue_inputs(venue)
                _venue(self, venue)
                await locks.enter_async_context(venue._lock)
                _venue(self, venue)
            history = await _NATIVE_FLAT_HISTORY(paper)
            _task(self)
            _pristine_history(history)
            if (
                history.risk is None
                or history.financial is None
                or any(saved is None for saved in history.latest)
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_COMPLETE_GR1_REQUIRED"
                )
            for venue, saved in zip(binding.venues, history.latest, strict=True):
                _initial_local_state(venue, saved)
            before = repository._capture_root()
            book = before.books[RiskBook.PAPER]
            if {row.scope for row in book.states} != {
                RiskScope.aggregate(),
                *(RiskScope.of_venue(scope.venue_id) for scope in expected_scopes),
            }:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_COMPLETE_SLOTS_REQUIRED"
                )
            now = RepositoryClock(repository).now_utc_ns()
            if (
                now is None
                or repository._capture_root() is not before
                or before.records
                or before.receipts
                or before.contexts
                or before.head != GENESIS_HASH
                or book.revision != 0
                or book.ledger.revision != 0
                or book.ledger.items
                or book.cash_holds
                or book.virtual is not None
                or history.risk.risk_revision != 0
                or history.risk.risk_audit_head != GENESIS_HASH
                or history.risk.reservation_ledger != book.ledger
                or any(
                    row.status is not StateStatus.UNRESTORED
                    or row.day.day_key != now // DAY_NS
                    or row.last_observed_ns > now
                    for row in book.states
                )
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_PRISTINE_CURRENT_DAY_REQUIRED"
                )
            projection = native_paper_projection(history.risk)
            if encode_financial(projection.policy) != origin.policy_bytes:
                raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_POLICY_CHANGED")
            if any(
                row.wallet != row.seed
                or row.available_cash != row.seed
                or row.posted_margin != 0
                or row.pending_margin != 0
                or row.undispatched_reservation_margin != 0
                for row in projection.cut.pools
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_ZERO_OBLIGATIONS_REQUIRED"
                )
            facts_kind, restore, namespace, code, globals_before = _NATIVE_PAPER_RESTORE_ORIGINALS
            if (
                restore.__code__ is not code
                or set(vars(facts_kind)) != {name for name, _value in namespace}
                or any(vars(facts_kind).get(name) is not value for name, value in namespace)
                or any(restore.__globals__.get(name) is not value for name, value in globals_before)
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_ORIGINAL_RESTORE_REQUIRED"
                )
            assets = {pool.asset for pool in projection.policy.pools}
            if len(assets) != 1:
                raise NativePaperFinancialUnavailableError(
                    "PAPER_INITIAL_STATE_ORIGINAL_UNIT_REQUIRED"
                )
            equity_asset = next(iter(assets))
            transitions = []
            for state in book.states:
                equity = (
                    projection.reference_equity
                    if state.scope.venue is None
                    else sum(
                        (
                            Fraction(pool.wallet) * Fraction(pool.usd_price)
                            for pool in projection.policy.pools
                            if pool.venue is state.scope.venue
                        ),
                        Fraction(0),
                    )
                )
                transition = restore(
                    StateTransition(state=state),
                    facts=facts_kind(
                        corrected_now_ns=now,
                        reconciled=True,
                        equity_asset=equity_asset,
                        equity_now=_down(equity),
                        unrealized_now=Decimal(0),
                        unrealized_at_midnight=None,
                        income=(),
                    ),
                )
                if transition.events or transition.state.status is not StateStatus.RESTORED:
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_INITIAL_STATE_ORIGINAL_RESTORE_REFUSED"
                    )
                transitions.append(transition)
            records: list[RiskEventRecord | RiskStateRecord] = []
            head = before.head
            for transition in transitions:
                batch = transition_records(transition, at_utc_ns=now, prev_hash=head)
                records.extend(batch)
                head = batch[-1].record_hash
            unit = PreparedStateEvents(
                repository._current(before, RiskBook.PAPER),
                tuple(row.state for row in transitions),
                tuple(records),
            )
            raw = canonical_bytes(
                TypeAdapter(PreparedStateEvents).dump_python(
                    unit, mode="json", exclude_computed_fields=True
                )
            )
            cut = _InitialStateCut(
                self,
                runtime,
                before,
                cast("asyncio.Task[object]", task),
                history,
                repository._clock_controller,
                origin.clock,
                repository._configuration,
                tuple(binding.venues),
                tuple(_initial_venue_inputs(venue) for venue in binding.venues),
                raw,
                now,
            )
            binding.initial_cuts[cut] = (
                self,
                runtime,
                before,
                task,
                history,
                cut.controller,
                origin.clock,
                cut.configuration,
                cut.venues,
                cut.venue_inputs,
                raw,
                now,
            )
            result = await repository._restore_initial_async(cut)
            _task(self)
            await _core_generation(origin)
        except BaseException:
            # The same retained worker still owns SQL. Do not release source
            # custody/actor locks while an observer's cancellation is retiring it.
            if runtime._closed and not runtime._job.physical_reaped:
                await asyncio.shield(runtime._begin_retirement())
            raise
        else:
            return result.states_after
        finally:
            await locks.aclose()
            if cut is not None:
                binding.initial_cuts.pop(cut, None)
            binding.task = None

    def initial_state_unit(
        self, cut: object, work: NativePaperWork, writer: WriterConnection
    ) -> PreparedStateEvents:
        """Authenticate original issued facts in the actual Writer, before FULL effects."""
        origin, binding = _bound(self)
        if type(cut) is not _InitialStateCut:
            raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ISSUED_CUT_REQUIRED")
        original = binding.initial_cuts.get(cut)
        actual = (
            cut.source,
            cut.runtime,
            cut.before,
            cut.task,
            cut.history,
            cut.controller,
            cut.clock,
            cut.configuration,
            cut.venues,
            cut.venue_inputs,
            cut.unit_json,
        )
        if (
            original is None
            or any(left is not right for left, right in zip(original[:11], actual, strict=True))
            or type(cut.now_ns) is not int
            or cut.now_ns != original[11]
            or cut.source is not self
            or binding.runtime() is not cut.runtime
            or binding.task is None
            or binding.task() is not cut.task
            or work._initial_state is not cut
            or work._before is not cut.before
            or work._task is not cut.task
            or cut.runtime.repository is not work._owner
            or cut.controller is not work._controller
            or cut.clock is not work._clock
            or cut.clock is not origin.clock
            or cut.configuration is not work._config
            or tuple(binding.venues) != cut.venues
            or not all(venue._lock.locked() for venue in binding.venues)
        ):
            raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_CUT_OWNER_CHANGED")
        for venue, inputs, saved in zip(
            cut.venues, cut.venue_inputs, cut.history.latest, strict=True
        ):
            current = _initial_venue_inputs(venue)
            if any(left is not right for left, right in zip(inputs, current, strict=True)):
                raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ACTOR_CHANGED")
            _initial_local_state(venue, saved)
        _NATIVE_FLAT_CHECK_HISTORY(_paper(binding), cut.history, writer)
        return TypeAdapter(PreparedStateEvents).validate_json(cut.unit_json, strict=True)

    def close(self) -> None:
        origin = _CHECK_SOURCE(self, allow_closed=True)
        origin.closed[0] = True
        origin.close_loan()
        _FUNDING["close"](origin.funding)
        origin.bound.clear()


_SOURCE_SEAL = object()


def _initial_venue_inputs(venue: PaperVenue) -> tuple[object, ...]:
    names = (
        "settings",
        "market",
        "wire",
        "store",
        "intents",
        "waiter",
        "financial_store",
        "_lock",
        "_saved",
        "_state",
    )
    kind = _NATIVE_FLAT_VENUE_DECLARATION[0]
    # The original concrete Venue has only object as its base and keeps these
    # fields in its instance dictionary. Refuse descriptors BEFORE binding them.
    if kind.__bases__ != (object,) or any(name in vars(kind) for name in names):
        raise NativePaperFinancialUnavailableError(
            "PAPER_INITIAL_STATE_ORIGINAL_ACTOR_FIELDS_REQUIRED"
        )
    _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
    return tuple(getattr(venue, name) for name in names)


def _initial_local_state(venue: PaperVenue, saved: PaperSaved | None) -> None:
    """Compare original installed DATA, retaining original actor/record custody."""
    _initial_venue_inputs(venue)  # Refuse field descriptors BEFORE these reads.
    local_saved, local_state = venue._saved, venue._state
    kind, encoder, decoder, declaration = _NATIVE_PAPER_STATE_CODECS
    if (
        encoder[0].__code__ is not encoder[1]
        or decoder[0].__code__ is not decoder[1]
        or any(vars(kind).get(name) is not original for name, original in declaration)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_INITIAL_STATE_ORIGINAL_CODEC_REQUIRED")
    if (
        saved is None
        or local_saved is None
        or local_state is None
        or type(saved) is not PaperSaved
        or type(local_saved) is not PaperSaved
        or type(local_state) is not kind
        or local_saved != saved
        or local_state.scope != venue.scope
        or encoder[0](local_state) != encoder[0](saved.transition.state)
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_INITIAL_STATE_LOCAL_RECONCILIATION_CHANGED"
        )


def _make_source_factory() -> tuple[
    Callable[..., NativePaperFinancialSource], Callable[..., _SourceOrigin]
]:
    kind, constructor = NativePaperFinancialSource, NativePaperFinancialSource.__init__
    absent = object()
    methods = tuple(
        (name, method)
        for name, method in vars(kind).items()
        if isinstance(method, (FunctionType, staticmethod, classmethod, property))
    )
    special = tuple(
        (name, vars(kind).get(name, absent))
        for name in ("__getattribute__", "__getattr__", "__new__", "__setattr__", "__delattr__")
    )
    completed: weakref.WeakKeyDictionary[
        NativePaperFinancialSource, weakref.ReferenceType[_SourceOrigin]
    ] = weakref.WeakKeyDictionary()

    def check(source: NativePaperFinancialSource, *, allow_closed: bool = False) -> _SourceOrigin:
        if type(source) is not kind or any(
            vars(kind).get(name, absent) is not value for name, value in methods + special
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ORIGINAL_CONSTRUCTOR_REQUIRED"
            )
        for name, original in methods:
            if isinstance(original, FunctionType):
                actual = getattr(source, name, None)
                if (
                    type(actual) is not MethodType
                    or actual.__self__ is not source
                    or actual.__func__ is not original
                ):
                    raise NativePaperFinancialUnavailableError(
                        "PAPER_FINANCIAL_ORIGINAL_METHOD_REQUIRED"
                    )
        witness = completed.get(source)
        origin = getattr(source, "_origin", None)
        if witness is None or witness() is not origin or type(origin) is not _SourceOrigin:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_UNISSUED_SOURCE")
        if origin.closed[0] and not allow_closed:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_SOURCE_CLOSED")
        return origin

    def load(
        settings: Settings,
        store: ExecutionStoreRuntime,
        market: BinanceMarketSource,
        keys: tuple[InstrumentKey, ...],
        *,
        deadline_ns: int,
    ) -> NativePaperFinancialSource:
        if vars(kind).get("__init__") is not constructor or any(
            vars(kind).get(name, absent) is not original for name, original in methods + special
        ):
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_CONSTRUCTOR_CHANGED")
        source = kind(settings, store, market, keys, deadline_ns=deadline_ns, seal=_SOURCE_SEAL)
        completed[source] = weakref.ref(source._origin)
        check(source)
        return source

    return load, check


load_native_flat_financial_source, _CHECK_SOURCE = _make_source_factory()


def _core_metadata(origin: _SourceOrigin) -> None:
    if (
        not _NATIVE_FLAT_GENERATION_CURRENT(
            origin.store, origin.core, origin.generation.lifetime, origin.clock
        )
        or encode_financial(origin.policy) != origin.policy_bytes
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_CORE_LIFETIME_CHANGED")
    _FUNDING["require_source"](origin.funding, origin.market, origin.keys)


def _bound(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin = _CHECK_SOURCE(source)
    _core_metadata(origin)
    if len(origin.bound) != 1:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_RUNTIME_NOT_BOUND")
    binding = origin.bound[0]
    runtime, paper = binding.runtime(), binding.paper()
    if runtime is None or paper is None:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_RUNTIME_RETIRED")
    _declaration(runtime, _NATIVE_FLAT_RUNTIME_DECLARATION)
    runtime.require_current_metadata()
    if (
        runtime.require_opened_configuration_store() is not origin.store
        or runtime._paper is not paper
        or runtime._open_source is not source
        or runtime._open_policy is not origin.policy
        or runtime._settings is not origin.settings
        or paper.financial is not binding.financial
        or binding.financial.source is not source
        or binding.financial.policy is not binding.financial_policy
        or encode_financial(binding.financial.policy) != origin.policy_bytes
        or paper._financial_scopes != tuple(row.scope for row in origin.settings_by_scope)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_RUNTIME_CHANGED")
    return origin, binding


def _paper(binding: _RuntimeBinding) -> PaperRepository:
    paper = binding.paper()
    if paper is None:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_PAPER_RETIRED")
    return paper


def _task(source: NativePaperFinancialSource) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin, binding = _bound(source)
    if (
        asyncio.get_running_loop() is not binding.loop
        or binding.task is None
        or binding.task() is not asyncio.current_task()
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_FINANCIAL_ORIGINAL_BOOTSTRAP_TASK_REQUIRED"
        )
    return origin, binding


def _venue(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> tuple[_SourceOrigin, _RuntimeBinding]:
    origin, binding = _task(source)
    _declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)
    actual_inputs = (
        venue.settings,
        venue.market,
        venue.wire,
        venue.store,
        venue.intents,
        venue.waiter,
        venue.financial_store,
        venue._lock,
    )
    captured = binding.venue_inputs.get(id(venue))
    if (
        not any(venue is actual for actual in binding.venues)
        or venue.store is not _paper(binding)
        or venue.financial_store is not _paper(binding)
        or not any(venue.settings == settings for settings in origin.settings_by_scope)
        or captured is None
        or len(captured) != len(actual_inputs)
        or any(
            before is not current for before, current in zip(captured, actual_inputs, strict=True)
        )
        or venue.market.clock is not origin.clock
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_VENUE_REQUIRED")
    return origin, binding


async def _core_generation(origin: _SourceOrigin) -> None:
    _core_metadata(origin)

    def read(writer: WriterConnection) -> ConfigurationGeneration:
        return _PAPER_PROFILE_CONFIGURATION_GENERATION(origin.store, writer)

    current = await origin.core.run(read)
    _core_metadata(origin)
    if current != origin.generation:
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_CORE_CONFIGURATION_CHANGED")


def _pristine_history(history: _NativeFlatHistory) -> None:
    # UNKNOWN is never interpreted as an empty ledger. The original same-Writer
    # census supplies every scope and has already verified mirrors/audit/pairs.
    if type(history) is not _NativeFlatHistory or len(history.scopes) != len(history.latest):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_COMPLETE_HISTORY_REQUIRED")
    for saved in history.latest:
        if saved is None:
            continue
        transition = saved.transition
        if (
            saved.revision != 1
            or transition.operation != "GENESIS"
            or transition.operation_id != "GENESIS"
            or transition.expected_revision != 0
            or transition.orders
            or transition.fills
            or transition.events
            or transition.state.contexts
            or transition.state.wire_counter
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE"
            )
        for row in transition.state.engines:
            allocation = row.native_allocation
            if (
                allocation is None
                or allocation.selected_leverage is not None
                or allocation.principal != 0
                or row.collateral != 0
                or row.quantity != 0
                or row.orders
                or row.algos
                or row.fills
                or row.income
                or row.funding_ids
                or row.budget
                or row.entry_price is not None
                or row.frame is not None
            ):
                raise NativePaperFinancialUnavailableError(
                    "PAPER_FINANCIAL_PRISTINE_GENESIS_REQUIRED"
                )
    cut = history.financial
    if cut is None:
        if any(row is not None for row in history.latest) or history.risk is not None:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_PAIR_REQUIRED")
    elif (
        cut.inputs.intents
        or cut.inputs.reservation_ledger.items
        or cut.inputs.flows
        or cut.inputs.day_openings
        or cut.inputs.registered_authorities
        or cut.fill_ids
        or cut.income_ids
        or cut.settlements
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_FINANCIAL_EXISTING_OBLIGATIONS_REQUIRE_ORIGINAL_ADAPTER"
        )
    if history.risk is not None and any(row is None for row in history.latest):
        raise NativePaperFinancialUnavailableError(
            "PAPER_FINANCIAL_RISK_ROOT_WITH_INCOMPLETE_GENESIS"
        )


def _require_source_policy(
    source: NativePaperFinancialSource, policy: PaperFinancialPolicy
) -> None:
    origin = _CHECK_SOURCE(source)
    if policy is origin.policy:
        if encode_financial(policy) != origin.policy_bytes:
            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")
        return
    current, binding = _bound(source)
    if (
        current is not origin
        or policy is not binding.financial_policy
        or encode_financial(policy) != origin.policy_bytes
    ):
        raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_POLICY_REQUIRED")


def _economic_originals() -> None:
    for name, kind, surface in _ECONOMIC_HOLDERS:
        if globals().get(name) is not kind:
            raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_HOLDER_REQUIRED")
        surface.check()


def _economic_prices(binding: _EconomicBinding) -> dict[str, FunctionType]:
    """Consume the defining price producer's originals before any lookup/callback."""
    _economic_originals()
    module = sys.modules.get("trader.sys.service.paper_contract_prices")
    if type(module) is not ModuleType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_NATIVE_PRICE_OWNER_UNAVAILABLE")
    namespace = vars(module)
    kind = namespace.get("_NATIVE_CONTRACT_PRICE_KIND")
    layout = namespace.get("_NATIVE_CONTRACT_PRICE_LAYOUT")
    methods = namespace.get("_NATIVE_CONTRACT_PRICE_METHODS")
    if (
        type(kind) is not type
        or namespace.get("NativePaperContractPrices") is not kind
        or type(binding.prices) is not kind
        or type(layout) is not tuple
        or len(layout) != len(("mro", "namespace", "lookups"))
        or type(methods) is not tuple
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_PRICE_DEFINITION_REQUIRED"
        )
    mro, declared, lookups = layout
    actual, expected = vars(kind), dict(declared)
    if (
        kind.__mro__ != mro
        or any(actual.get(name) is not original for name, original in declared)
        or any(
            name not in expected
            and not (
                name == "__slotnames__"
                and type(value) is list
                and all(type(item) is str for item in value)
                and tuple(value) == tuple(expected.get("__slots__", ()))
            )
            for name, value in actual.items()
        )
        or any(vars(base).get(name) is not value for base, name, value in lookups)
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_PRICE_LAYOUT_REQUIRED")
    originals: dict[str, FunctionType] = {}
    for name, operation, code, globals_ in methods:
        if (
            type(operation) is not FunctionType
            or operation.__code__ is not code
            or operation.__globals__ is not globals_
            or globals_ is not namespace
            or actual.get(name) is not operation
        ):
            raise NativePaperFinancialUnavailableError(
                "PAPER_ECONOMIC_ORIGINAL_PRICE_METHOD_REQUIRED"
            )
        originals[name] = operation
    if tuple(originals) != ("__init__", "latest", "require_source", "close"):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_COMPLETE_PRICE_METHODS_REQUIRED")
    owner = cast("Any", binding.owners)
    originals["require_source"](binding.prices, owner.market, clock_bundle=owner.clock_bundle)
    return originals


def _economic_actor(binding: _EconomicBinding) -> tuple[Any, Any, dict[str, FunctionType]]:
    _economic_originals()
    _journal_issuer_definition()
    module = sys.modules.get("trader.sys.service.paper_order_records")
    if type(module) is not ModuleType:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_ACTOR_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_JOURNAL_ISSUER")
    if type(issuer) is not _JOURNAL_ISSUER_CLASS:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_ACTOR_ISSUER_REQUIRED")
    _JOURNAL_ISSUER_CHECK(issuer)
    operations = {name: operation for name, operation, _code, _globals in issuer.operations}
    actor = binding.records
    if type(actor) is not issuer.actor:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_PRIMARY_ACTOR_REQUIRED")
    owner = operations["_owned"](actor)
    engine = operations["_engine"](actor, owner)
    if object.__getattribute__(engine, "__dict__").get("_writes") is not binding.venue:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_VENUE_WRITER_REQUIRED")
    return owner, engine, operations


def _economic_operation_current(
    source: NativePaperFinancialSource, venue: PaperVenue
) -> _EconomicOperation:
    _economic_originals()
    origin, binding = _bound(source)
    economic = binding.economic
    task = asyncio.current_task()
    if economic is None or venue is not economic.venue or task is None:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ACTUAL_OPERATION_REQUIRED")
    operation = economic.operations.get(task)
    if type(operation) is not _EconomicOperation:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_UNISSUED_OPERATION")
    witness = economic.issued.get(id(operation))
    if (
        witness is None
        or witness[0] is not operation
        or any(
            before is not current
            for before, current in zip(
                witness[1],
                tuple(getattr(operation, name) for name in _ECONOMIC_OPERATION_FIELDS),
                strict=True,
            )
        )
        or operation.source() is not source
        or operation.binding is not economic
        or operation.phase.task is not task
        or operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or not venue._lock.locked()
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_OPERATION_REVOKED")
    actor_owner, _engine, _methods = _economic_actor(economic)
    if (
        actor_owner.state.tasks.get(operation.caller) is not operation.actor_lease
        or actor_owner.repository._capture_root() is not operation.before
        or actor_owner.repository._backend is not operation.backend
        or actor_owner.repository._risk_digest != operation.previous_digest
        or _fingerprint(cast("DecisionReceipt", operation.receipt)) != operation.receipt_fingerprint
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_ORIGINAL_CALLER_OR_ROOT_CHANGED")
    return operation


_ECONOMIC_OPERATION_FIELDS = tuple(_EconomicOperation.__annotations__)


def _economic_known(root: object, record: DispatchRecord) -> DecisionReceipt:
    """Read the original dispatched reservation/retained answer, never caller approval DATA."""
    book = cast("Any", root).books[RiskBook.PAPER]
    items = tuple(
        item
        for item in book.ledger.items
        if item.binding is not None
        and item.binding.key == record.instrument
        and item.binding.client_order_id == record.client_id
        and item.spec.original.intent_id == record.key.intent_id
    )
    if len(items) != 1:
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_DISPATCHED_HOLD_REQUIRED"
        )
    reservation = items[0].spec.original.reservation_id
    receipts = tuple(
        receipt
        for receipt in cast("Any", root).receipts.values()
        if type(receipt) is DecisionReceipt
        and receipt.request.intent.intent_id == record.key.intent_id
        and receipt.answer.approval is not None
        and receipt.answer.approval.reservation_id == reservation
    )
    if len(receipts) != 1:
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_APPROVAL_RECEIPT_REQUIRED"
        )
    known = receipts[0]
    approval = known.answer.approval
    if approval is None or approval.provenance is None:
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_SEALED_APPROVAL_REQUIRED")
    approval.verify()
    if (
        approval.book is not RiskBook.PAPER
        or approval.symbol != record.instrument.symbol
        or approval.venue is not record.scope.segment
        or approval.provenance.origin.value != record.origin.value
        or known.context is None
        or not known.records
    ):
        raise NativePaperFinancialUnavailableError("PAPER_ECONOMIC_APPROVAL_IDENTITY_CHANGED")
    anchored = cast("Any", root).contexts.get(known.records[-1].record_hash)
    if (
        anchored is None
        or anchored.context_hash != known.context.context_hash
        or anchored.context_bytes != known.context.context_bytes
        or anchored.record_bytes != known.records[-1].to_json().encode("ascii")
    ):
        raise NativePaperFinancialUnavailableError(
            "PAPER_ECONOMIC_ORIGINAL_CONTEXT_ANCHOR_REQUIRED"
        )
    return known


_ECONOMIC_HOLDERS = tuple(
    (
        name,
        kind,
        _surface(kind, (*tuple(kind.__annotations__), "__hash__", "__eq__")),
    )
    for name, kind in (
        ("_SourceOrigin", _SourceOrigin),
        ("_RuntimeBinding", _RuntimeBinding),
        ("_EconomicBinding", _EconomicBinding),
        ("_EconomicOperation", _EconomicOperation),
        ("_EconomicPhase", _EconomicPhase),
        ("_EconomicContractPrices", _EconomicContractPrices),
        ("NativePaperFinancialSource", NativePaperFinancialSource),
    )
)


# The canonical loaded defining module is an address to this closed constructor
# registry. There is no caller registration, callback/type argument or first-use latch.
_NATIVE_FLAT_SOURCE_PORTS = _DECLARE_NATIVE_FLAT_SOURCE()
