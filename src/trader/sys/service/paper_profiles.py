"""MV20 native PAPER profile DATA, loaded before immutable financial composition.

The original Core Writer/compiler owns configuration provenance. The original
bound public source owns listing filters and measured REST RTT. Neither a
profile nor this read-only loan is Risk, ACTIVE, GR1, a balance or entry authority.
Only funded Binance USD-M USDT is selected here; other wallets stay unfunded.
"""

from __future__ import annotations

import weakref
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import FunctionType, MappingProxyType, MethodType
from typing import TYPE_CHECKING, cast

from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader.admin.ctl import virtual_account as _virtual_configuration
from trader.admin.ctl.market_source import (
    _NQ_METHODS,
    _PAPER_PROFILE_CHECK_RISK_CLIENT,
    BinanceMarketSource,
)
from trader.admin.ctl.virtual_account import (
    _LOCAL_FUNCTIONS,
    _LOCAL_METHODS,
    _NativePaperConfiguration,
)
from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS as _SEGMENT_LOCAL_FUNCTIONS
from trader.admin.ctl.virtual_account import _NATIVE_GLOBALS as _SEGMENT_NATIVE_GLOBALS
from trader.config.keys import PAPER_FAULT_RATE, PAPER_SEED
from trader.config.rows import ConfigRow
from trader.config.settings import Settings
from trader.marketdata.restmeter import MeteredRest
from trader.risk.inputs import _PAPER_PROFILE_INSTRUMENT, OwnedInstruments
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store.audit_db import AuditLog
from trader.store.repos.configuration import (
    _PAPER_PROFILE_CAPTURE,
    _PAPER_PROFILE_CAPTURE_ROWS,
    _PAPER_PROFILE_REPOSITORY_INIT,
    NativeConfigurationRepository,
)
from trader.store.runtime import (
    _PAPER_PROFILE_CONFIGURATION_GENERATION,
    _PAPER_PROFILE_OBSERVE_CONFIGURATION,
    _PAPER_PROFILE_STARTUP_CALL,
    ExecutionStoreRuntime,
)
from trader.sys.service.paper_configuration import (
    _BOOTSTRAP_PROFILE_DATA,
    _SETTINGS_VALUE_IDENTITY,
    NativePaperConfiguration,
    PaperBootstrapProfileData,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.exchange_models import TimeInForce
from trader_domain.paper_config import (
    PaperFeeSelection,
    PaperRiskSelection,
    copy_paper_fee_selection,
    copy_paper_risk_selection,
    native_paper_risk_selection_record,
    paper_fee_selection_record,
)
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AckSemantics,
    CapabilityStatus,
    ConditionalStore,
    MarginModeScope,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, MarginModel, VenueId
from trader_domain.virtual_account import VirtualAccountConfig, copy_virtual_account_config

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.marketdata.session import MarketHub
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock

_STARTUP = _PAPER_PROFILE_STARTUP_CALL
_GENERATION = _PAPER_PROFILE_CONFIGURATION_GENERATION
_OBSERVE = _PAPER_PROFILE_OBSERVE_CONFIGURATION
_COMPILER = next(
    function
    for kind, name, function in _LOCAL_METHODS
    if kind is _NativePaperConfiguration and name == "__init__"
)
_SEED = cast(
    "Callable[[Settings, tuple[ConfigRow, ...], RiskBook], VirtualAccountConfig]",
    dict(_LOCAL_FUNCTIONS)["_seed_config"],
)
_REPOSITORY_INIT = _PAPER_PROFILE_REPOSITORY_INIT
_CAPTURE = _PAPER_PROFILE_CAPTURE
_CAPTURE_ROWS = _PAPER_PROFILE_CAPTURE_ROWS
_PROFILE_DATA = _BOOTSTRAP_PROFILE_DATA
_HUB = cast(
    "Callable[[BinanceMarketSource], MarketHub]",
    next(
        function
        for kind, name, function in _NQ_METHODS
        if kind is BinanceMarketSource and name == "_hub_required"
    ),
)
_LINKS = cast(
    "Callable[[BinanceMarketSource, MarketHub], None]",
    next(
        function
        for kind, name, function in _NQ_METHODS
        if kind is BinanceMarketSource and name == "_check_links"
    ),
)
_RISK_LINKS = _PAPER_PROFILE_CHECK_RISK_CLIENT
_INSTRUMENT = _PAPER_PROFILE_INSTRUMENT
_SEAL = object()


def _bound(actual: object, owner: object, function: object) -> bool:
    return type(actual) is MethodType and actual.__self__ is owner and actual.__func__ is function


def _original_core(store: ExecutionStoreRuntime) -> None:
    if (
        ExecutionStoreRuntime.startup_call is not _STARTUP
        or ExecutionStoreRuntime.configuration_generation is not _GENERATION
        or ExecutionStoreRuntime.observe_configuration is not _OBSERVE
        or _NativePaperConfiguration.__init__ is not _COMPILER
        or _virtual_configuration._seed_config is not _SEED  # noqa: SLF001 -- Current defining-module slot against its frozen original.
        or NativeConfigurationRepository.__init__ is not _REPOSITORY_INIT
        or NativeConfigurationRepository.capture is not _CAPTURE
        or NativeConfigurationRepository._capture is not _CAPTURE_ROWS  # noqa: SLF001
        or not _bound(store.startup_call, store, _STARTUP)
        or not _bound(store.configuration_generation, store, _GENERATION)
        or not _bound(store.observe_configuration, store, _OBSERVE)
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_CORE_CHANGED")


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _ProfileOrigin:
    store: ExecutionStoreRuntime
    owner: WriterThread
    clock: Clock
    compiled: _NativePaperConfiguration
    data: PaperBootstrapProfileData
    seed: VirtualAccountConfig
    # SETTINGS-IDENTITY-ONCE-20261122: the exact loaded Settings and its values mapping the
    # identity in ``data`` was computed from, held by this loan only (no process-global cache).
    settings: Settings
    values: object


class NativePaperProfileInputs:
    """Closed original Core load; DATA usable before a PaperRepository exists."""

    def __init__(
        self, settings: Settings, store: ExecutionStoreRuntime, *, deadline_ns: int, seal: object
    ) -> None:
        if (
            seal is not _SEAL
            or type(self) is not NativePaperProfileInputs
            or hasattr(self, "_origin")
            or type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(deadline_ns) is not int
            or store.clock.monotonic_ns() >= deadline_ns
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_LOAD_REQUIRED")
        _original_core(store)
        self._closed = False
        clock = store.clock

        def capture(owner: WriterThread, writer: WriterConnection) -> _ProfileOrigin:
            if (
                owner.settings.path.parent != Path(settings.bootstrap.paths.data_dir)
                or owner.clock is not clock
                or store.clock is not clock
                or store.clock.monotonic_ns() >= deadline_ns
            ):
                raise PaperConfigurationUnavailable("PAPER_PROFILE_CORE_OWNER_MISMATCH")
            before = _GENERATION(store, writer)
            captured = _CAPTURE(NativeConfigurationRepository(owner))
            if captured is None:
                rows: tuple[bytes, ...] = ()
                head = AuditLog(writer, owner.clock).verify()
            else:
                if (
                    captured.owner is not owner
                    or captured.clock is not store.clock
                    or captured.data_version != before.data_version
                    or captured.schema_version != before.schema_version
                ):
                    raise PaperConfigurationUnavailable("PAPER_PROFILE_CORE_CAPTURE_CHANGED")
                rows, head = captured.rows, captured.head
            compiled = _NativePaperConfiguration(
                settings.bootstrap,
                tuple(ConfigRow.model_validate_json(raw, strict=True) for raw in rows),
                RiskBook.PAPER,
            )
            if (
                _GENERATION(store, writer) != before
                or compiled.settings.values != settings.values
                or compiled.settings.versions != settings.versions
                or store.clock.monotonic_ns() >= deadline_ns
            ):
                raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_LOAD_CHANGED")
            seed = _SEED(compiled.settings, compiled.rows, RiskBook.PAPER)
            held, values = compiled.settings, compiled.settings.values
            data = PaperBootstrapProfileData(
                store,
                before,
                head,
                rows,
                _SETTINGS_VALUE_IDENTITY(held),
                canonical_bytes(dict(compiled.settings.versions)),
                (
                    canonical_bytes(paper_fee_selection_record(compiled.selection)),
                    canonical_bytes(native_paper_risk_selection_record(compiled.risk_selection)),
                ),
                copy_virtual_account_config(seed),
            )
            if compiled.settings is not held or held.values is not values:
                raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_LOAD_CHANGED")
            return _ProfileOrigin(store, owner, clock, compiled, data, seed, held, values)

        self._origin = _STARTUP(store, capture)
        if store.clock.monotonic_ns() >= deadline_ns:
            self._closed = True
            raise PaperConfigurationUnavailable("PAPER_PROFILE_LOAD_OBSERVATION_EXPIRED")

    def check_current(self, *, deadline_ns: int) -> None:
        _CHECK(self)
        origin = self._origin
        _original_core(origin.store)
        compiled, data = origin.compiled, origin.data
        # SETTINGS-IDENTITY-ONCE-20261122 (measured DIAG-SERVICE4-6843ce8f-B, trader-test: 7 of 10
        # identity computations, 3606 ms of the 30000 ms start bound, were these checks re-encoding
        # the Settings this loan encoded at load). The load's identity is reused only while the
        # same Settings object holds the same read-only values mapping; otherwise it is recomputed.
        held = compiled.settings
        identity = (
            data.settings_values
            if held is origin.settings
            and held.values is origin.values
            and type(origin.values) is MappingProxyType
            else _SETTINGS_VALUE_IDENTITY(held)
        )
        if (
            self._closed
            or origin.owner.clock is not origin.clock
            or origin.store.clock is not origin.clock
            or compiled.stage != "LOADED"
            or compiled.alive is not True
            or compiled.bundle is not None
            or compiled.account is not None
            or compiled.genesis is not None
            or identity != data.settings_values
            or canonical_bytes(dict(compiled.settings.versions)) != data.settings_versions
            or canonical_bytes(paper_fee_selection_record(compiled.selection))
            != data.publication_inputs[0]
            or canonical_bytes(native_paper_risk_selection_record(compiled.risk_selection))
            != data.publication_inputs[1]
            or _SEED(compiled.settings, compiled.rows, RiskBook.PAPER) != data.seed_inputs
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_LOAD_LIFETIME_CHANGED")
        observed = _OBSERVE(origin.store, data.generation, deadline_ns=deadline_ns)
        _CHECK(self)
        if (
            self._closed  # type: ignore[redundant-expr]  # Another observer may close during the original wait.
            or observed is None
            or observed != data.generation
            or origin.store.clock.monotonic_ns() >= deadline_ns
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_GENERATION_UNAVAILABLE")

    def fee_selection(self, *, deadline_ns: int) -> PaperFeeSelection:
        self.check_current(deadline_ns=deadline_ns)
        return copy_paper_fee_selection(self._origin.compiled.selection)

    def risk_selection(self, *, deadline_ns: int) -> PaperRiskSelection:
        self.check_current(deadline_ns=deadline_ns)
        return copy_paper_risk_selection(self._origin.compiled.risk_selection)

    def seed_config(self, *, deadline_ns: int) -> VirtualAccountConfig:
        """Original selected equity and row/default provenance, not per-key capital."""
        self.check_current(deadline_ns=deadline_ns)
        return copy_virtual_account_config(self._origin.seed)

    def check_runtime_configuration(
        self, source: NativePaperConfiguration, *, deadline_ns: int
    ) -> None:
        """Mandatory future pre-GR1 join to the actual Runtime's original Core load."""
        self.check_current(deadline_ns=deadline_ns)
        if (
            type(source) is not NativePaperConfiguration
            or NativePaperConfiguration.bootstrap_profile_data is not _PROFILE_DATA
            or not _bound(source.bootstrap_profile_data, source, _PROFILE_DATA)
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_RUNTIME_LOAD_REQUIRED")
        data = _PROFILE_DATA(source, deadline_ns=deadline_ns)
        self.check_current(deadline_ns=deadline_ns)
        if data != self._origin.data:
            raise PaperConfigurationUnavailable("PAPER_PROFILE_RUNTIME_LOAD_CHANGED")

    def close(self) -> None:
        """Withdraw this DATA loan only; never close or reopen an owner's Store."""
        self._closed = True

    (_segment_root_record,) = (
        expected for name, expected in _SEGMENT_LOCAL_FUNCTIONS if name == "_PAPER_SEGMENT_ROOT"
    )
    _segment_configuration = (
        _segment_root_record,
        _SEGMENT_LOCAL_FUNCTIONS,
        _SEGMENT_NATIVE_GLOBALS,
        (type, FunctionType, tuple, dict, str, len, any, zip, ValueError),
        PaperConfigurationUnavailable,
        "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED",
        PaperConfigurationUnavailable,
    )
    del _segment_root_record

    def segment_operations(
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
        segment_operations,
        segment_operations.__code__,
        segment_operations.__globals__,
        segment_operations.__closure__,
        tuple(cell.cell_contents for cell in segment_operations.__closure__ or ()),
        segment_operations.__defaults__,
        segment_operations.__kwdefaults__,
    )


def _make_profile_loader() -> tuple[
    Callable[..., NativePaperProfileInputs], Callable[[NativePaperProfileInputs], None]
]:
    completed: weakref.WeakKeyDictionary[
        NativePaperProfileInputs, weakref.ReferenceType[_ProfileOrigin]
    ] = weakref.WeakKeyDictionary()
    constructor = NativePaperProfileInputs.__init__
    methods = MappingProxyType(
        {
            name: method
            for name, method in vars(NativePaperProfileInputs).items()
            if callable(method)
        }
    )

    segment_kind = NativePaperProfileInputs
    segment_fields = vars
    segment_shape = segment_fields(segment_kind)["_segment_helper_shape"]
    segment_function = segment_fields(segment_kind)["segment_operations"]
    if type(segment_function) is not FunctionType:
        raise PaperConfigurationUnavailable("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    (
        segment_original,
        segment_code,
        segment_namespace,
        segment_cells,
        segment_values,
        segment_defaults,
        segment_keywords,
    ) = segment_shape
    segment_configuration = segment_fields(segment_kind)["_segment_configuration"]
    segment_class = segment_fields(segment_kind).get("__class__")
    segment_any = any
    segment_paired = zip

    def check(source: NativePaperProfileInputs) -> None:
        if (
            type(source) is not NativePaperProfileInputs
            or (
                segment_function is not segment_original
                or segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape
                or segment_fields(segment_kind).get("_segment_configuration")
                is not segment_configuration
                or segment_fields(segment_kind).get("__class__") is not segment_class
                or segment_fields(segment_kind).get("segment_operations") is not segment_original
                or segment_function.__code__ is not segment_code
                or segment_function.__globals__ is not segment_namespace
                or segment_function.__closure__ is not segment_cells
                or segment_function.__defaults__ is not segment_defaults
                or segment_function.__kwdefaults__ is not segment_keywords
                or segment_any(
                    cell.cell_contents is not value
                    for cell, value in segment_paired(
                        segment_function.__closure__ or (), segment_values, strict=True
                    )
                )
            )
            or any(
                vars(NativePaperProfileInputs).get(name) is not method
                or not _bound(getattr(source, name, None), source, method)
                for name, method in methods.items()
            )
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_SOURCE_REQUIRED")
        witness = completed.get(source)
        if witness is None or witness() is not source._origin:  # noqa: SLF001 -- Completed original constructor witness only.
            raise PaperConfigurationUnavailable("PAPER_PROFILE_UNISSUED_SOURCE")

    def load(
        settings: Settings, store: ExecutionStoreRuntime, *, deadline_ns: int
    ) -> NativePaperProfileInputs:
        if NativePaperProfileInputs.__init__ is not constructor or (
            segment_function is not segment_original
            or segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape
            or segment_fields(segment_kind).get("_segment_configuration")
            is not segment_configuration
            or segment_fields(segment_kind).get("__class__") is not segment_class
            or segment_fields(segment_kind).get("segment_operations") is not segment_original
            or segment_function.__code__ is not segment_code
            or segment_function.__globals__ is not segment_namespace
            or segment_function.__closure__ is not segment_cells
            or segment_function.__defaults__ is not segment_defaults
            or segment_function.__kwdefaults__ is not segment_keywords
            or segment_any(
                cell.cell_contents is not value
                for cell, value in segment_paired(
                    segment_function.__closure__ or (), segment_values, strict=True
                )
            )
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_CONSTRUCTOR_CHANGED")
        source = NativePaperProfileInputs(settings, store, deadline_ns=deadline_ns, seal=_SEAL)
        completed[source] = weakref.ref(source._origin)  # noqa: SLF001
        check(source)
        return source

    return load, check


load_native_paper_profile_inputs, _CHECK = _make_profile_loader()


def native_usdm_paper_profile(
    inputs: NativePaperProfileInputs,
    market: BinanceMarketSource,
    key: InstrumentKey,
    *,
    rtt_max_age_ns: int,
    deadline_ns: int,
) -> VenueProfile:
    """Select actual owned filters/model fees/RTT, without any caller profile DTO.

    The raw host timestamp is preserved by OwnedInstruments. This DATA selection
    is not an instrument-freshness or future financial-source approval.
    """
    _CHECK(inputs)
    inputs.check_current(deadline_ns=deadline_ns)
    if type(market) is not BinanceMarketSource or type(key) is not InstrumentKey:
        raise PaperConfigurationUnavailable("PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED")
    require_binance_segment, _ = inputs.segment_operations()
    try:
        require_binance_segment(key.segment)
    except ValueError:
        raise PaperConfigurationUnavailable(
            "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED"
        ) from None
    if (
        key.segment is not ContractVenue.USD_M
        or type(rtt_max_age_ns) is not int
        or rtt_max_age_ns <= 0
        or not _bound(market._hub_required, market, _HUB)  # noqa: SLF001
        or not _bound(market._check_links, market, _LINKS)  # noqa: SLF001
        or not _bound(market._check_risk_client, market, _RISK_LINKS)  # noqa: SLF001
        or OwnedInstruments.instrument is not _INSTRUMENT
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED")
    hub = _HUB(market)
    _LINKS(market, hub)
    _RISK_LINKS(market)
    controller = market._controller  # noqa: SLF001 -- Original fixed source/controller binding, not a supplied InstrumentSource.
    repository = market._bundle.repository  # noqa: SLF001 -- SAME retained original public-source root.
    origin = inputs._origin  # noqa: SLF001 -- Closed original loan registry checked above.
    rest = hub._rest  # noqa: SLF001 -- Actual original metered producer, not a donated RTT window.
    if (
        not market._ready  # noqa: SLF001
        or controller._owner is not market  # noqa: SLF001
        or controller._repository is not repository  # noqa: SLF001
        or controller is not repository._market_controller  # noqa: SLF001
        or hub._clock is not origin.store.clock  # noqa: SLF001
        or type(rest) is not MeteredRest
        or rest is not market._bundle.metered_rest  # noqa: SLF001
        or rest._clock is not origin.store.clock  # noqa: SLF001
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_FOREIGN_MARKET_OWNER")
    spec = _INSTRUMENT(OwnedInstruments(controller), key)
    if (
        spec is None
        or spec.margin_asset != "USDT"
        or spec.quote_asset != "USDT"
        or spec.status_raw != "TRADING"
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE")
    if (
        spec.min_notional is None
        or spec.percent_price_down is None
        or spec.percent_price_up is None
        or spec.trigger_protect is None
        or spec.market_take_bound is None
        or spec.liquidation_fee is None
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_REQUIRED_FILTER_UNAVAILABLE")
    if spec.market_min_qty <= 0 or spec.market_step <= 0 or spec.market_max_qty <= 0:
        # A missing/disabled native MARKET filter is not a LOT_SIZE fallback.
        raise PaperConfigurationUnavailable("PAPER_PROFILE_MARKET_FILTER_UNAVAILABLE")
    table = synthetic_paper_table(key, spec.family)
    if table is None:
        raise PaperConfigurationUnavailable("PAPER_PROFILE_SYNTHETIC_TABLE_UNAVAILABLE")
    settings = origin.compiled.settings
    plan = PaperWire(rest.window, HashFaultSource()).plan(
        host="fapi",
        mono_ns=origin.store.clock.monotonic_ns(),
        max_age_ns=rtt_max_age_ns,
        seed=settings.get(PAPER_SEED),
        counter=0,
        rate=settings.get(PAPER_FAULT_RATE),
    )
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=key.segment)
    selection = copy_paper_fee_selection(origin.compiled.selection)
    # These are implementation facts of PaperVenue/VenueCore, not LIVE probes.
    caps = VenueCapabilities(
        scope=scope,
        algo_query_by_id=True,
        algo_push=True,
        gtd=True,
        close_position_stop=CapabilityStatus.VERIFIED,
        algo_params_verified=True,
        amend=True,
        margin_mode_scope=MarginModeScope.PER_SYMBOL,
        ack_semantics=AckSemantics.SYNC_STATE,
        conditional_store=ConditionalStore.SEPARATE_ALGO,
        qty_unit=QuantityUnit.BASE,
        price_band=True,
        post_only_tif=TimeInForce.GTX,
    )
    profile = VenueProfile(
        profile_id=f"NATIVE-PAPER-USD-M-V1:{key.symbol}",
        key=key,
        family=spec.family,
        qty_unit=spec.quantity_unit,
        contract_value=Decimal(1),
        margin_asset=spec.margin_asset,
        commission_asset=spec.margin_asset,
        quantity_step=spec.step,
        minimum_quantity=spec.min_qty,
        maximum_quantity=spec.max_qty,
        market_quantity_step=spec.market_step,
        market_minimum_quantity=spec.market_min_qty,
        market_maximum_quantity=spec.market_max_qty,
        price_tick=spec.tick,
        minimum_notional=spec.min_notional,
        percent_price_down=spec.percent_price_down,
        percent_price_up=spec.percent_price_up,
        trigger_protect=spec.trigger_protect,
        market_take_bound=spec.market_take_bound,
        maker_fee=selection.maker_rate,
        taker_fee=selection.taker_rate,
        liquidation_fee=spec.liquidation_fee,
        fee_source="PAPER_CONFIGURED_MODEL",
        funding_source="PHASE3_MARK_PRICE_EVENT",
        liquidation_model="SYNTHETIC_PAPER_ISOLATED",
        brackets=table,
        capabilities=caps,
        latency_ns=plan.rtt_ns,
    )
    _LINKS(market, hub)
    _RISK_LINKS(market)
    if _INSTRUMENT(OwnedInstruments(controller), key) != spec:
        raise PaperConfigurationUnavailable("PAPER_PROFILE_INSTRUMENT_CHANGED")
    inputs.check_current(deadline_ns=deadline_ns)
    return profile
