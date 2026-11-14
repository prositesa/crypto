"""Native configuration-created flat PAPER/SIMULATION account prerequisite.

The factory owns a real config load, one Binance bundle and one clock probe.
It neither creates transport credentials nor exposes a partially seeded result.
Borrowed transport and clock lifetime remain with the caller on every failure.

The risk composition root (task R11-C6) builds the read-only RiskEngine of such a runtime from
the settings: ``policy_terms_from_settings`` (with decision D13, ``unkeyed_terms_from_settings``,
for the terms no Phase 4 key governs), ``build_risk_engine`` (with the book's virtual leverage
bound, ``PaperLeverageBound``) and the release identity ``risk_release_sha256`` (decision D8).
"""

from types import CellType, CodeType
from typing import TYPE_CHECKING
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import (
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
    MethodType,
    ModuleType,
)
from typing import Final, Literal, cast

from pydantic import BaseModel

import trader.admin.ctl.clock_service as _clock_service_module
import trader.config.keys as _keys_module
import trader.config.settings as _settings_module
import trader.risk as _risk_package
import trader.risk.memory_store as _memory_store_module
import trader.risk.paper_config as _paper_config_module
import trader.risk.paper_guard as _paper_guard_module
import trader_domain as _domain_package
import trader_domain.canonical_json as _canonical_json_module
import trader_domain.clock as _clock_module
import trader_domain.clock_plan as _clock_plan_module
import trader_domain.guard_wire as _guard_wire_module
import trader_domain.paper_config as _paper_domain_module
import trader_domain.risk_ceilings as _risk_ceilings_module
import trader_domain.risk_inputs as _risk_inputs_module
import trader_domain.risk_limits as _risk_limits_module
import trader_domain.risk_records as _risk_records_module
from trader.adapters.base.transport import HttpTransport
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.public_settings import production_read_settings
from trader.config.bootstrap import (
    BootstrapConfig,
    DashboardSection,
    IpcSection,
    PathsSection,
    ReleaseSection,
    ServiceSection,
    parse_bootstrap,
)
from trader.config.keys import (
    DATA_MAX_AGE_DEPTH_SNAPSHOT_MS,
    DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
    DATA_MAX_AGE_MARK_MS,
    DATA_MAX_AGE_MARK_REST_MS,
    EXEC_INTENT_TTL_S,
    EXEC_RISK_MAX_VERDICT_AGE_MS,
    PAPER_FEE_MAKER_RATE,
    PAPER_FEE_TAKER_RATE,
    PAPER_STARTING_EQUITY_USD,
    RECON_ACCOUNT_MAX_AGE_MS,
    RISK_GUARD_AUTHORITY_MARGIN_MS,
    RISK_GUARD_FACTS_MAX_AGE_MS,
    RISK_GUARD_FENCE_MARGIN,
)
from trader.config.registry import DefaultKind, DefaultSpec, Key
from trader.config.rows import ActorRef, ConfigRow
from trader.config.settings import Settings, build_settings
from trader.config.vocab import ActorKind, IpcKind, KeyClass
from trader.marketdata.clock_sync import RestTimeSource
from trader.marketdata.restmeter import MeteredRest
from trader.risk.engine import RiskEngine
from trader.risk.inputs import (
    FundingReader,
    GuardSources,
    LeverageBoundSource,
    NativeStageA,
    OperatingReader,
    OwnedInstruments,
    PolicyTerms,
    QuoteReader,
    RepositoryClock,
    RiskCollector,
    SyntheticBrackets,
    VenueSources,
    VenueStatusReader,
)
from trader.risk.memory_store import MemoryRiskRepository, OwnedClockController
from trader.risk.paper_config import (
    _NATIVE_ABSENT,
    _OWNER_DISPATCH_NATIVE,
    PaperConfigInitialStatus,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
    _ConfigActive,
    _ConfigUnavailable,
    _make_native_composition,
    _NativeIdentityLink,
    _NativePaperConfigLoad,
    _NativeStorage,
    _OwnerDispatch,
    _RiskSlotSnapshot,
)
from trader.risk.paper_guard import (
    _GUARD_DISPATCH_NATIVE,
    PaperGuardAvailability,
    PaperGuardInitialStatus,
    PaperGuardOwner,
    PaperGuardProfile,
    PaperGuardUnavailable,
    PaperGuardView,
    _build_initial_profile,
    _make_native_guard_composition,
    _NativePaperGuardLoad,
)
from trader.risk.paper_guard import (
    _FinancialAnchor as _GuardNativeFinancialAnchor,
)
from trader.risk.paper_guard import (
    _GuardActive as _GuardNativeGuardActive,
)
from trader.risk.paper_guard import (
    _GuardClosed as _GuardNativeGuardClosed,
)
from trader.risk.paper_guard import (
    _GuardDispatch as _GuardNativeGuardDispatch,
)
from trader.risk.paper_guard import (
    _GuardUnavailable as _GuardNativeGuardUnavailable,
)
from trader.risk.paper_guard import (
    _HistoricalCopies as _GuardNativeHistoricalCopies,
)
from trader.risk.paper_guard import (
    _NativeBinding as _GuardNativeNativeBinding,
)
from trader.risk.paper_guard import (
    _NativeGuardCompositionSeal as _GuardNativeNativeGuardCompositionSeal,
)
from trader.risk.paper_guard import (
    _NativePaperGuardLoad as _GuardNativeNativePaperGuardLoad,
)
from trader.risk.paper_guard import (
    _Prepared as _GuardNativePrepared,
)
from trader.risk.paper_guard import (
    _PreparedAssociation as _GuardNativePreparedAssociation,
)
from trader.risk.paper_guard import (
    _Shells as _GuardNativeShells,
)
from trader.risk.paper_leverage import PaperLeverageBound
from trader.risk.virtual_account import (
    VirtualAccount,
    VirtualGenesisCommitted,
    VirtualGenesisReceipt,
    VirtualGenesisUnavailable,
    _OwnedVirtual,
)
from trader_domain import venues as _venues_module
from trader_domain.clock import Clock, ClockOffsetEstimator, SystemClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.contract_family import ContractFamily
from trader_domain.paper_config import (
    PAPER_RISK_CONTROL_KEYS,
    PAPER_RISK_KEYS,
    PaperConfigAvailability,
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    PaperConfigView,
    PaperFeeSelection,
    PaperRiskControls,
    PaperRiskKeyOrigin,
    PaperRiskRowOrigin,
    PaperRiskSelection,
    PaperRiskValue,
    copy_paper_fee_selection,
    copy_paper_risk_key_origin,
    copy_paper_risk_selection,
    same_paper_risk_selection,
)
from trader_domain.risk_book import BookTerms
from trader_domain.risk_ceilings import _PaperAmounts
from trader_domain.risk_evaluate import GatePolicy
from trader_domain.risk_inputs import _Input as _GuardInput
from trader_domain.risk_intent import LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import (
    LIMIT_KEYS,
    FamilyLimits,
    LimitOrdering,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
    _Limits,
)
from trader_domain.risk_ports import (
    CandleReader,
    DepthSource,
    InstrumentSource,
    IntegritySource,
    NativePaperReader,
    OutcomeReader,
    SessionCalendar,
)
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venues import VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualSeedOrigin,
    VirtualStaticPosition,
    copy_virtual_account_config,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtualAccountRuntime:
    """A fully materialized native composition, not a complete trading runtime."""

    clock_bundle: BinanceClockBundle
    account: VirtualAccount
    genesis: VirtualGenesisReceipt

    @property
    def configuration(self) -> PaperConfigurationOwner | None:
        """Resolve only actual native registration; this Runtime DTO grants none."""
        return self.clock_bundle.repository.paper_configuration(self.genesis.book)

    @property
    def configuration_view(self) -> PaperConfigView | None:
        """Capture current root state without a new loader or clock observation."""
        owner = self.configuration
        return None if owner is None else owner.capture()

    @property
    def guard(self) -> PaperGuardOwner | None:
        return self.clock_bundle.repository.paper_guard(self.genesis.book)

    @property
    def guard_view(self) -> PaperGuardView | None:
        owner = self.guard
        return None if owner is None else owner.capture()


def _storage[ModelT: BaseModel](original: ModelT, kind: type[ModelT]) -> dict[str, object]:
    if type(original) is not kind:
        raise TypeError("native configuration model types must be exact")
    try:
        raw = dict(original.__dict__)
        extra = original.__pydantic_extra__
        private = original.__pydantic_private__
    except AttributeError as exc:
        raise ValueError("original configuration storage is incomplete") from exc
    if (
        set(raw) != set(kind.model_fields)
        or any(type(key) is not str for key in raw)
        or extra is not None
        or private is not None
    ):
        raise ValueError("original configuration fields must be complete and exact")
    return raw


def _copy_bootstrap(original: BootstrapConfig) -> BootstrapConfig:
    """Validate native originals before the actual public bootstrap parser."""
    raw = _storage(original, BootstrapConfig)
    sections = (
        ("paths", PathsSection),
        ("dashboard", DashboardSection),
        ("ipc", IpcSection),
        ("release", ReleaseSection),
        ("service", ServiceSection),
    )
    lines: list[str] = []
    for name, kind in sections:
        section = raw[name]
        if not isinstance(section, BaseModel):
            raise TypeError("bootstrap sections must keep their native model types")
        fields = _storage(section, kind)
        lines.append(f"[{name}]")
        for field, value in fields.items():
            if name == "ipc" and field == "kind":
                if type(value) is not IpcKind:
                    raise TypeError("original IPC kind must remain a native IpcKind")
                scalar: str | int | tuple[int, ...] = value.value
            elif name == "ipc" and field == "allowed_peer_uids":
                if type(value) is not tuple or any(type(uid) is not int for uid in value):
                    raise TypeError("original IPC peer UIDs must remain a native integer tuple")
                scalar = value
            elif name == "ipc" and field == "socket_path" and value is None:
                # TOML has no null. Only this optional native field may be absent.
                continue
            elif (name == "dashboard" and field == "port") or name == "service":
                if type(value) is not int:
                    raise TypeError("original bootstrap numbers must remain native integers")
                scalar = value
            else:
                if type(value) is not str:
                    raise TypeError("original bootstrap text must remain native strings")
                scalar = value
            lines.append(f"{field} = {json.dumps(scalar, ensure_ascii=False)}")
    # The real parser also checks cross-section/path rules; model_validate alone
    # would not establish those original bootstrap invariants.
    return parse_bootstrap("\n".join(lines))


def _copy_row(original: ConfigRow) -> ConfigRow:
    raw = _storage(original, ConfigRow)
    if type(raw["key_class"]) is not KeyClass:
        raise TypeError("configuration class must keep its native enum")
    for name in ("key", "type_name", "value_json"):
        if type(raw[name]) is not str:
            raise TypeError("original configuration text must remain native strings")
    for name in ("version", "ts_utc_ns"):
        if type(raw[name]) is not int:
            raise TypeError("original configuration coordinates must remain native integers")
    if raw["rationale"] is not None and type(raw["rationale"]) is not str:
        raise TypeError("original rationale must remain text or None")
    evidence = raw["evidence_refs"]
    if type(evidence) is not tuple or any(type(item) is not str for item in evidence):
        raise TypeError("original evidence references require a native text tuple")
    actor = raw["actor"]
    if type(actor) is not ActorRef:
        raise TypeError("original row actor must keep its native model type")
    actor_fields = _storage(actor, ActorRef)
    if type(actor_fields["kind"]) is not ActorKind:
        raise TypeError("original actor must keep its native enum")
    if any(
        actor_fields[name] is not None and type(actor_fields[name]) is not str
        for name in ("role", "episode_id")
    ):
        raise TypeError("original actor metadata must remain text or None")
    raw["actor"] = ActorRef.model_validate(actor_fields, strict=True)
    raw["evidence_refs"] = tuple(item for item in evidence)
    return ConfigRow.model_validate(raw, strict=True)


def _seed_config(
    settings: Settings,
    rows: tuple[ConfigRow, ...],
    book: RiskBook,
    static_positions: tuple[VirtualStaticPosition, ...] = (),
) -> VirtualAccountConfig:
    """Retain the actual loader's selected nonsecret scalar/version association."""
    name = PAPER_STARTING_EQUITY_USD.name
    if name not in settings.values or name not in settings.versions:
        raise ValueError("the actual loader must supply the selected capital and version")
    capital, version = settings.values[name], settings.versions[name]
    if type(capital) is not Decimal or not capital.is_finite() or capital <= 0:
        raise ValueError("starting equity must be its original finite positive Decimal")
    if type(version) is not int or version < 0:
        raise ValueError("selected capital version must be a native nonnegative integer")
    matching = tuple(row for row in rows if row.key == name)
    if version == 0:
        if matching:
            raise ValueError("a selected registry default cannot hide supplied capital rows")
        origin = VirtualSeedOrigin(
            key=name,
            version=version,
            source="REGISTRY_DEFAULT",
            row_timestamp_utc_ns=None,
            actor_kind=None,
        )
    else:
        selected = tuple(row for row in matching if row.version == version)
        if len(selected) != 1:
            raise ValueError("selected capital must bind its one actual version row")
        row = selected[0]
        origin = VirtualSeedOrigin(
            key=name,
            version=version,
            source="CONFIG_ROW",
            row_timestamp_utc_ns=row.ts_utc_ns,
            actor_kind=row.actor.kind.value,
        )
    return copy_virtual_account_config(
        VirtualAccountConfig(
            book=book, starting_equity_usd=capital, origin=origin, static_positions=static_positions
        )
    )


_RISK_CONTROL_KEYS_NATIVE = (
    RISK_GUARD_FACTS_MAX_AGE_MS,
    RISK_GUARD_AUTHORITY_MARGIN_MS,
    RISK_GUARD_FENCE_MARGIN,
    DATA_MAX_AGE_DEPTH_SNAPSHOT_MS,
    DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
    RECON_ACCOUNT_MAX_AGE_MS,
    EXEC_RISK_MAX_VERDICT_AGE_MS,
    EXEC_INTENT_TTL_S,
)


def _risk_keys_native() -> tuple[Key[object], ...]:
    supplied = (
        *_keys_module.RISK_LIMIT_KEYS,
        *_keys_module.RISK_INV_KEYS,
        *_RISK_CONTROL_KEYS_NATIVE,
    )
    names = tuple(key.name for key in supplied)
    if len(set(names)) != len(names) or set(names) != set(PAPER_RISK_KEYS):
        raise TypeError("native risk projection requires its exact declared key set")
    if tuple(key.name for key in _RISK_CONTROL_KEYS_NATIVE) != PAPER_RISK_CONTROL_KEYS:
        raise TypeError("native risk control key order differs from its domain contract")
    by_name = {key.name: key for key in supplied}
    return tuple(by_name[name] for name in PAPER_RISK_KEYS)


_RISK_KEYS_NATIVE = _risk_keys_native()
_BASE_MODEL_DICT_NATIVE = BaseModel.__dict__["__dict__"]
_RISK_MODEL_FIELDS_NATIVE: MappingProxyType[type[BaseModel], tuple[str, ...]] = MappingProxyType(
    {kind: tuple(kind.model_fields) for kind in (RiskLimitSet, RiskMethod, FamilyLimits)}
)
_LIMITS_FROM_VALUES_NATIVE = RiskLimitSet.from_values
_METHOD_FROM_VALUES_NATIVE = RiskMethod.from_values
_COPY_RISK_SELECTION_NATIVE = copy_paper_risk_selection
_SAME_RISK_SELECTION_NATIVE = same_paper_risk_selection


# Fixed native implementation identities are retained before any supplied callback.
# These are local-custody associations, never human/store-history authentication.
_NATIVE_KEY_FIELDS = tuple(
    (
        key,
        tuple(
            (name, object.__getattribute__(key, name))
            for name in (
                "name",
                "cls",
                "annotation",
                "type_name",
                "default",
                "source",
                "check",
                "restrictable",
                "secret_reference",
            )
        ),
        tuple((name, object.__getattribute__(key.default, name)) for name in ("kind", "value")),
    )
    for key in (PAPER_FEE_MAKER_RATE, PAPER_FEE_TAKER_RATE, *_RISK_KEYS_NATIVE)
)
_NATIVE_ORDERING_FIELDS = tuple(
    (
        ordering,
        tuple(
            (LimitOrdering.__dict__[name], object.__getattribute__(ordering, name))
            for name in ("rule", "smaller", "larger")
        ),
    )
    for ordering in _risk_limits_module.HARD_LIMIT_ORDERINGS
)

_GUARD_RECORD_KINDS = (
    PaperFeeSelection,
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    _paper_guard_module.PaperGuardCoordinate,
    _paper_guard_module.PaperGuardEvent,
    _paper_guard_module.PaperGuardProfile,
    _paper_guard_module.PaperGuardActivationPayload,
    _paper_guard_module.PaperGuardActivation,
    _paper_guard_module.PaperGuardClosure,
    _paper_guard_module.PaperGuardView,
    _paper_guard_module.PaperGuardInitialResult,
    _GuardNativeNativeGuardCompositionSeal,
    _GuardNativeNativePaperGuardLoad,
    _GuardNativeGuardUnavailable,
    _GuardNativeFinancialAnchor,
    _GuardNativePreparedAssociation,
    _GuardNativeGuardActive,
    _GuardNativeGuardClosed,
    _GuardNativeNativeBinding,
    _GuardNativeGuardDispatch,
    _GuardNativeHistoricalCopies,
    _GuardNativeShells,
    _GuardNativePrepared,
    _guard_wire_module.BandToleranceRule,
    _guard_wire_module.LiquidityLimits,
    _guard_wire_module.CeilingView,
    _guard_wire_module.VenueSteps,
    _guard_wire_module.GlobalSteps,
    _guard_wire_module.StepsPending,
    _guard_wire_module.B3Steps,
    _guard_wire_module.PositionFact,
    _guard_wire_module.CanaryFacts,
    _guard_wire_module.VenueGuardFacts,
    _guard_wire_module.GuardFacts,
    _risk_ceilings_module.PaperPool,
    _risk_ceilings_module.PaperPosition,
    _risk_ceilings_module.PaperPendingEntry,
    _risk_ceilings_module.PaperVenueAccount,
    _risk_ceilings_module.PaperAccount,
    _risk_ceilings_module.PaperSteps,
    _PaperAmounts,
    _risk_ceilings_module.FenceLeg,
    _risk_ceilings_module.FenceRiskCase,
    _risk_ceilings_module.FenceRiskResult,
    _risk_ceilings_module.FenceFundingCase,
    _risk_ceilings_module.FenceFundingResult,
)
_GUARD_ENUM_KINDS = (
    RiskBook,
    VenueId,
    _guard_wire_module.CeilingKey,
    _guard_wire_module.MarginMode,
    _guard_wire_module.PermissionState,
    _guard_wire_module.VenueSwitchState,
    _risk_inputs_module.GuardSource,
    _risk_inputs_module.CanarySource,
    _risk_inputs_module.CanaryOtherVenues,
    _paper_guard_module.PaperGuardAvailability,
    _paper_guard_module.PaperGuardUnavailableReason,
    _paper_guard_module.PaperGuardInitialStatus,
    _paper_guard_module.PaperGuardCloseReason,
    _paper_guard_module.PaperGuardReloadStatus,
)
_GUARD_METHOD_NAMES = (
    *tuple(
        (kind, ("__init__", "__slots__", *kind.__dict__["__slots__"]))
        for kind in _GUARD_RECORD_KINDS
    ),
    *tuple((kind, ()) for kind in _GUARD_ENUM_KINDS),
    (
        PaperGuardOwner,
        (
            "__init__",
            "__dict__",
            "_registered_in",
            "_register_native",
            "capture",
            "ceilings",
            "facts",
            "close",
            "reload",
            "_prepare",
            "_historical_result",
            "_retire",
            "_activate_initial_native",
            "_publish_initial",
            "_check_guard_model",
            "_guard_current",
        ),
    ),
    (
        _risk_inputs_module.GuardOrigin,
        (
            "model_config",
            "__pydantic_fields__",
            "__pydantic_validator__",
            "__pydantic_core_schema__",
            "__pydantic_decorators__",
        ),
    ),
    (_GuardInput, ("model_config",)),
)

_NATIVE_METHOD_NAMES = (
    *_GUARD_METHOD_NAMES,
    (LimitOrdering, ("__init__", "__slots__", "rule", "smaller", "larger")),
    (ContractFamily, ("is_known",)),
    (ActorKind, ()),
    (KeyClass, ()),
    (_Limits, ("model_config",)),
    (
        _RiskSlotSnapshot,
        ("__init__", "__slots__", "owner", "kind", "name", "descriptor", "expected"),
    ),
    (
        PaperRiskRowOrigin,
        (
            "__init__",
            "__slots__",
            "key",
            "key_class",
            "type_name",
            "value_json",
            "version",
            "ts_utc_ns",
            "actor_kind",
            "actor_role",
            "actor_episode_id",
            "rationale",
            "evidence_refs",
        ),
    ),
    (
        PaperRiskKeyOrigin,
        (
            "__init__",
            "__slots__",
            "key",
            "key_class",
            "type_name",
            "default_kind",
            "default_value",
            "registry_source",
            "selected_version",
            "source",
            "history",
            "selected_history_index",
        ),
    ),
    (
        PaperRiskControls,
        (
            "__init__",
            "__slots__",
            "facts_max_age_ns",
            "authority_margin_ns",
            "fence_margin",
            "depth_snapshot_max_age_ns",
            "instrument_max_age_ns",
            "account_max_age_ns",
            "execution_verdict_max_age_ns",
            "intent_ttl_ns",
        ),
    ),
    (
        PaperRiskSelection,
        (
            "__init__",
            "__slots__",
            "book",
            "source_kind",
            "configured_limits",
            "method",
            "controls",
            "origins",
        ),
    ),
    (
        BaseModel,
        (
            "__init__",
            "__dict__",
            "model_validate",
            "__getattr__",
            "__setattr__",
            "__delattr__",
            "__pydantic_fields_set__",
            "__pydantic_extra__",
            "__pydantic_private__",
        ),
    ),
    (
        RiskLimitSet,
        (
            "from_values",
            "to_values",
            "_one_entry_per_family",
            "_no_contradiction",
            "model_config",
            "__pydantic_fields__",
            "__pydantic_validator__",
            "__pydantic_core_schema__",
            "__pydantic_decorators__",
        ),
    ),
    (
        RiskMethod,
        (
            "from_values",
            "_lambda_of_the_half_life",
            "model_config",
            "__pydantic_fields__",
            "__pydantic_validator__",
            "__pydantic_core_schema__",
            "__pydantic_decorators__",
        ),
    ),
    (
        FamilyLimits,
        (
            "_known_family",
            "model_config",
            "__pydantic_fields__",
            "__pydantic_validator__",
            "__pydantic_core_schema__",
            "__pydantic_decorators__",
        ),
    ),
    (
        Key,
        (
            "__init__",
            "name",
            "cls",
            "annotation",
            "type_name",
            "default",
            "source",
            "check",
            "restrictable",
            "secret_reference",
        ),
    ),
    (DefaultSpec, ("__init__", "kind", "value")),
    (BinanceClockBundle, ("__init__", "_require_ready", "repository", "service")),
    (_clock_service_module._BinanceClockService, ("__init__", "refresh_once")),  # noqa: SLF001 - fixed native custody binding
    (
        _clock_service_module._Provider,  # noqa: SLF001 - fixed native custody binding
        ("__init__", "bind", "reject_reentry", "begin", "activate", "end", "server_time_ms"),
    ),
    (_clock_service_module._OwnedExchangeTime, ("__init__", "estimate")),  # noqa: SLF001 - fixed native custody binding
    (_clock_service_module._InvalidationCell, ("__init__", "bind", "invalidate")),  # noqa: SLF001 - fixed native custody binding
    (MemoryRiskRepository, ("__init__", "_capture_root", "clock_source", "virtual_account")),
    (
        PaperConfigurationOwner,
        (
            "__init__",
            "__dict__",
            "fee_rates",
            "risk_selection",
            "_read_risk_selection",
            "_check_fee_model",
            "_fee_current",
            "_check_risk_model",
            "_risk_current",
            "_registered_in",
            "_register_native",
            "capture",
            "close",
            "reload",
            "_prepare",
            "_historical_result",
            "_retire",
            "_activate_initial_native",
            "_publish_initial",
        ),
    ),
    (
        _OwnerDispatch,
        (
            "__init__",
            "__slots__",
            "prepare",
            "publish",
            "historical",
            "retire",
            "registered",
            "core",
        ),
    ),
    (OwnedClockController, ("__init__", "probe_once", "invalidate")),
    (
        ClockOffsetEstimator,
        ("__init__", "probe_once_async", "_probe_start", "_probe_finish", "_allowance_ns"),
    ),
    (RestTimeSource, ("__init__", "server_time_ms")),
    (MeteredRest, ("__init__", "fetch_server_time", "_note")),
    (BinanceMarketClient, ("__init__", "fetch_server_time", "_get", "_local", "_whole")),
    (ReadClient, ("__init__", "get", "require_clock_binding", "_request", "_send", "_interpret")),
    (VirtualAccount, ("__init__", "initialize")),
    (SystemClock, ("read_bracket", "now_utc_ns", "monotonic_ns")),
    (
        _clock_module.ClockBracketRead,
        (
            "__init__",
            "__post_init__",
            "monotonic_before_ns",
            "host_utc_ns",
            "monotonic_after_ns",
        ),
    ),
)
_NATIVE_METHODS = tuple(
    (kind, name, kind.__dict__[name]) for kind, names in _NATIVE_METHOD_NAMES for name in names
)
_NATIVE_DISPATCH = (
    (
        tuple(
            (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))
            for kind, _ in _NATIVE_METHOD_NAMES
            for name in (
                "__getattribute__",
                "__getattr__",
                "__setattr__",
                "__delattr__",
                "__new__",
                "__post_init__",
                *(("_initial_guard",) if kind is VirtualAccount else ()),
            )
        )
        + tuple(
            (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))
            for kind, names in _RISK_MODEL_FIELDS_NATIVE.items()
            for name in ("model_validate", "__init__", *names)
        )
        + tuple(
            (_Limits, name, _Limits.__dict__.get(name, _NATIVE_ABSENT))
            for name in (
                "model_validate",
                "__init__",
                *tuple(name for names in _RISK_MODEL_FIELDS_NATIVE.values() for name in names),
            )
        )
    )
    + tuple(
        (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))
        for kind in _GUARD_ENUM_KINDS
        for name in ("value", "__hash__", "__eq__")
    )
    + tuple(
        (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))
        for kind in (_risk_inputs_module.GuardOrigin, _GuardInput)
        for name in (
            "model_validate",
            "__init__",
            "book",
            "source",
            "virtual_account_hash",
            "canary_source",
            "canary_other_venues",
        )
    )
    + (
        (ContractFamily, "value", ContractFamily.__dict__.get("value", _NATIVE_ABSENT)),
        (ActorKind, "value", _NATIVE_ABSENT),
        (KeyClass, "value", _NATIVE_ABSENT),
    )
)
_NATIVE_GLOBAL_NAMES = (
    (
        _memory_store_module.__dict__,
        (
            "_make_guard_operation_binding",
            "_BIND_GUARD_COMMIT_OPERATIONS",
            "_READ_GUARD_COMMIT_OPERATIONS",
        ),
    ),
    (json.__dict__, ("dumps",)),
    (hashlib.__dict__, ("sha256",)),
    (
        _paper_guard_module.__dict__,
        (
            "PaperGuardOwner",
            "_GUARD_DISPATCH_NATIVE",
            "_HISTORICAL_COPIES_NATIVE",
            "_build_initial_profile",
            "_make_profile_builder",
            "_GUARD_COMMIT_CELL_PARTS",
            "_GUARD_COMMIT_CUTSET_PARTS",
            "_GUARD_COMMIT_FINANCIAL_PARTS",
            "_GUARD_COMMIT_OWNER_VALUES",
            "_guard_commit_slots",
            "_guard_commit_native_keys",
            "_make_guard_map_retainer",
            "_make_guard_origin_retention",
            "_guard_commit_record_slots",
            "_guard_commit_evidence_keys",
            "_make_guard_evidence_visitor",
            "_guard_commit_capture_native",
            "_guard_commit_slots_current",
            "_guard_commit_storages_current",
            "_guard_commit_completion",
            "_make_guard_link_current",
            "_make_guard_evidence_current",
            "_make_guard_owner_current",
            "_guard_commit_require_finite",
            "_guard_commit_cutset_shape",
            "_guard_commit_evidence_entry",
            "_make_guard_commit_cutset",
            "_CAPTURE_GUARD_COMMIT",
            "_GUARD_COMMIT_SOURCE_CURRENT",
            "_GUARD_COMMIT_SLOTS",
            "_GUARD_COMMIT_ENCODE",
            "_make_guard_commit_cell",
            "_make_guard_commit_cell_reader",
            "_GUARD_COMMIT_READ_CELL",
            "_BIND_GUARD_COMMIT_OPERATIONS",
            "_make_retained_copier",
            "_make_typed_copier",
            "_make_native_guard_composition",
            "_native_composition_descriptor",
            "_checked_composition",
            "_checked_load",
            "_binding_current",
            "_native_validate",
            "_core_current",
            "_capture_core_guards",
            "_record",
            "_state",
            "_current_reason",
            "_prepare_guard_activation",
            "_copy_guard_activation_payload",
            "_copy_guard_activation",
            "_copy_guard_view",
            "_READ_BRACKET",
            "_PAPER_GUARD_SNAPSHOT",
            "_LOAD_FIELDS",
            "_LOAD_DESCRIPTORS",
            "_RAW_COPY",
            "_COPY_DECIMAL",
            "_LEAF_COPY",
            "PaperRiskSelection",
            "copy_paper_risk_selection",
            "SystemClock",
            "PaperAccount",
            "PaperSteps",
            "paper_guard_snapshot",
            "GuardOrigin",
            "content_hash",
            "ContractFamily",
            "RiskBook",
            "VenueId",
            "Decimal",
            "MappingProxyType",
            "PaperGuardCoordinate",
            "PaperGuardEvent",
            "PaperGuardProfile",
            "PaperGuardActivationPayload",
            "PaperGuardActivation",
            "PaperGuardClosure",
            "PaperGuardView",
            "PaperGuardInitialResult",
            "_NativeGuardCompositionSeal",
            "_NativePaperGuardLoad",
            "_GuardUnavailable",
            "_FinancialAnchor",
            "_PreparedAssociation",
            "_GuardActive",
            "_GuardClosed",
            "_NativeBinding",
            "_GuardDispatch",
            "_HistoricalCopies",
            "_Shells",
            "_Prepared",
            "PaperGuardUnavailable",
            "PaperGuardAvailability",
            "PaperGuardUnavailableReason",
            "PaperGuardInitialStatus",
            "PaperGuardCloseReason",
            "PaperGuardReloadStatus",
            "_make_decimal_copier",
            "_make_leaf_copier",
            "_record_descriptors",
            "_unregistered_guard",
            "_capture_profile_slots",
            "_class_guards",
            "_active",
            "_coordinate",
            "_slots",
            "_install_state",
            "_initial_financial_current",
            "_financial_anchor",
            "_view",
            "_owner_storage_preflight",
            "_hold_owner_core",
            "_make_prepare_guard_activation",
            "_capture_import_guards",
            "_PROFILE_SLOTS_CURRENT",
            "_NATIVE_ABSENT",
            "_BOOKS",
            "_PROFILE_DOMAIN",
            "_EVENT_BASIS",
            "_GUARD_OWNER_FIELDS",
            "_CONTROL_IMPORT_GUARDS",
            "_POSITIVE_IMPORT_GUARDS",
            "_RETAINED_CLOCK_RECORDS",
            "_RETAINED_CONFIG_RECORDS",
            "_RETAINED_WIRE_RECORDS",
            "_read_retained_slots",
            "_RiskSlotSnapshot",
            "_risk_slots_current",
            "_Root",
            "_Book",
            "_OwnedVirtual",
            "AdmissionStamp",
            "VirtualGenesisReceipt",
            "_ConfigActive",
            "_ConfigClosed",
            "_ConfigUnavailable",
            "ClockOffsetPolicy",
            "BaseModel",
            "MemberDescriptorType",
            "GetSetDescriptorType",
            "FunctionType",
            "MethodType",
            "fields",
            "cast",
        ),
    ),
    (
        _guard_wire_module.__dict__,
        (
            "BandToleranceRule",
            "LiquidityLimits",
            "CeilingView",
            "VenueSteps",
            "GlobalSteps",
            "StepsPending",
            "B3Steps",
            "PositionFact",
            "CanaryFacts",
            "VenueGuardFacts",
            "GuardFacts",
            "CeilingKey",
            "MarginMode",
            "PermissionState",
            "VenueSwitchState",
            "_BAND_MIN_BPS",
            "_BAND_MIN_TICKS",
        ),
    ),
    (
        _risk_ceilings_module.__dict__,
        (
            "PaperPool",
            "PaperPosition",
            "PaperPendingEntry",
            "PaperVenueAccount",
            "PaperAccount",
            "PaperSteps",
            "_PaperAmounts",
            "FenceLeg",
            "FenceRiskCase",
            "FenceRiskResult",
            "FenceFundingCase",
            "FenceFundingResult",
            "_ceiling_fraction",
            "_coin_pool_k",
            "_decimal",
            "_money",
            "_next_funding",
            "_nonnegative",
            "_paper_amounts",
            "_paper_collateral_stop",
            "_paper_projection",
            "_paper_venue_facts",
            "_pending_n",
            "_pending_w",
            "_require_type",
            "_share",
            "_side",
            "paper_guard_facts",
            "paper_guard_snapshot",
            "CeilingView",
            "CeilingKey",
            "GuardFacts",
            "VenueGuardFacts",
            "GuardOrigin",
            "GuardSource",
            "CanarySource",
            "CanaryOtherVenues",
            "RiskBook",
            "VenueId",
            "Decimal",
            "MappingProxyType",
            "B3Steps",
            "CanaryFacts",
            "Fraction",
            "GlobalSteps",
            "Mapping",
            "PermissionState",
            "PositionDirection",
            "PositionFact",
            "RegisteredAuthority",
            "StepsPending",
            "StrEnum",
            "VenueSteps",
            "VenueSwitch",
            "VenueSwitchState",
            "_EXACT",
            "_MONEY_QUANTUM",
            "_NS_PER_SECOND",
            "_TWO",
            "_boolean",
            "_integer",
            "_label",
            "_positive",
            "_records",
            "content_hash",
            "dataclass",
            "field",
            "fields",
            "is_dataclass",
            "math",
            "replace",
        ),
    ),
    (
        _risk_inputs_module.__dict__,
        (
            "GuardOrigin",
            "_Input",
            "GuardSource",
            "CanarySource",
            "CanaryOtherVenues",
            "RiskBook",
            "BaseModel",
            "_label",
        ),
    ),
    (
        _risk_records_module.__dict__,
        (
            "content_hash",
            "plain_object",
            "plain",
            "canonical_sha256",
            "_plain_object",
            "Decimal",
            "Enum",
            "BaseModel",
            "Mapping",
            "Sequence",
            "decimal_text",
        ),
    ),
    (
        _canonical_json_module.__dict__,
        (
            "canonical_sha256",
            "canonical_bytes",
            "_plain",
            "_scalar",
            "_decimal",
            "_text",
            "Decimal",
            "Mapping",
            "decimal_text",
            "json",
            "hashlib",
            "CanonicalJsonError",
            "DECIMAL_MAX_DIGITS",
            "DECIMAL_MAX_EXPONENT",
            "MAX_NESTING",
            "_SEPARATORS",
        ),
    ),
    (
        _risk_limits_module.__dict__,
        (
            "RiskLimitSet",
            "RiskMethod",
            "FamilyLimits",
            "_Limits",
            "LimitSetStatus",
            "LimitOrdering",
            "LIMIT_KEYS",
            "METHOD_KEYS",
            "LIMIT_FAMILIES",
            "SCALAR_LIMIT_FIELDS",
            "FAMILY_LIMIT_NAMES",
            "LIMIT_PREFIX",
            "METHOD_PREFIX",
            "FAMILY_PREFIX",
            "_KNOWN_KEYS",
            "family_key",
            "limit_contradictions",
            "ewma_lambda_for",
            "_hourly",
            "Timeframe",
            "Decimal",
            "Fraction",
            "ContractFamily",
            "_LAMBDA_CONTEXT",
            "_ONE",
            "_HALF",
            "_exact",
            "ordering_contradictions",
            "HARD_LIMIT_ORDERINGS",
            "LimitContradiction",
            "MARGIN_RULE",
            "_GROSS",
            "_LEVERAGE",
            "_MARGIN",
        ),
    ),
    (
        _paper_domain_module.__dict__,
        (
            "PaperFeeSelection",
            "PaperConfigKeyOrigin",
            "PaperConfigRowOrigin",
            "copy_paper_fee_selection",
            "copy_paper_config_key_origin",
            "copy_paper_config_row",
            "_rate",
            "_fee_key",
            "_class_label",
            "_type_name",
            "paper_fee_selection_record",
            "paper_fee_model_record",
            "_fee_origin_record",
            "_fee_row_record",
            "plain_object",
            "MAX_INT64",
            "_storage",
            "_text",
            "_integer",
            "_tuple",
            "_book",
            "_actor_kind",
            "_none",
            "_origin_source",
            "_default_kind",
            "_risk_decimal",
            "_risk_enum_tuple",
            "_risk_field_kind",
            "_risk_key_shape",
            "_risk_value",
            "_risk_model_storage",
            "_risk_limit_values",
            "_risk_method_values",
            "_same_risk_scalar",
            "_same_risk_objects",
            "_same_risk_native",
            "_risk_control_values",
            "_risk_controls_from_values",
            "_risk_default_matches",
            "copy_paper_risk_row",
            "copy_paper_risk_key_origin",
            "copy_paper_risk_controls",
            "copy_paper_risk_selection",
            "same_paper_risk_selection",
            "_make_retained_enum_copier",
            "_make_retained_family_copier",
            "_make_retained_leaf_copier",
            "_make_retained_model_cloner",
            "_make_retained_paper_risk_copier",
            "_clone_retained_risk_model",
            "_copy_retained_paper_risk_selection",
            "_BASE_MODEL_DICT_DESCRIPTOR",
            "_LIMIT_FROM_VALUES",
            "_METHOD_FROM_VALUES",
            "_LIMIT_MODEL_FIELDS",
            "_METHOD_MODEL_FIELDS",
            "_FAMILY_MODEL_FIELDS",
            "_LIMIT_INTEGER_FIELDS",
            "_METHOD_INTEGER_FIELDS",
            "_RISK_DURATION_FIELDS",
            "_MAX_JSON_INTEGER",
            "PAPER_RISK_CONTROL_KEYS",
            "PAPER_RISK_KEYS",
            "LIMIT_KEYS",
            "METHOD_KEYS",
            "SCALAR_LIMIT_FIELDS",
            "LIMIT_PREFIX",
            "FAMILY_LIMIT_NAMES",
            "LIMIT_FAMILIES",
            "NS_PER_MS",
            "NS_PER_S",
            "Decimal",
            "isfinite",
            "cast",
            "fields",
            "is_dataclass",
            "family_key",
            "GetSetDescriptorType",
            "BaseModel",
            "Timeframe",
            "ContractFamily",
            "MarginType",
            "DrawdownAction",
            "FamilyLimits",
            "LimitSetStatus",
            "RiskLimitSet",
            "RiskMethod",
            "RiskBook",
            "PaperRiskSelection",
            "PaperRiskControls",
            "PaperRiskKeyOrigin",
            "PaperRiskRowOrigin",
            "MemberDescriptorType",
            "_MODEL_ALLOCATOR",
            "_BASE_MODEL_FIELDS_SET_DESCRIPTOR",
            "_BASE_MODEL_EXTRA_DESCRIPTOR",
            "_BASE_MODEL_PRIVATE_DESCRIPTOR",
        ),
    ),
    (
        _paper_config_module.__dict__,
        (
            "PaperConfigurationOwner",
            "PaperConfigActivationPayload",
            "_OWNER_DISPATCH_NATIVE",
            "_OwnerDispatch",
            "PaperRiskSelection",
            "PaperRiskControls",
            "PaperRiskKeyOrigin",
            "PaperRiskRowOrigin",
            "PAPER_RISK_KEYS",
            "copy_paper_risk_selection",
            "same_paper_risk_selection",
            "_RiskSlotSnapshot",
            "_risk_slot_rows",
            "_capture_risk_slots",
            "_risk_slots_current",
            "_RISK_SELECTION_FIELDS",
            "_FEE_SELECTION_FIELDS",
            "_capture_fee_slots",
            "_retained_model_links_current",
            "PaperFeeSelection",
            "PaperConfigKeyOrigin",
            "PaperConfigRowOrigin",
            "copy_paper_fee_selection",
            "paper_fee_model_record",
            "FeeRates",
            "InstrumentKey",
            "require_binance_segment",
            "_RISK_CONTROL_FIELDS",
            "_RISK_ORIGIN_FIELDS",
            "MemberDescriptorType",
            "_copy_retained_paper_risk_selection",
            "_copy_payload",
            "_make_activation_copier",
            "_make_payload_copier",
            "_risk_read_slots",
            "_risk_read_model_guards",
            "_risk_read_models_current",
            "_RISK_READ_ROW_FIELDS",
            "_RISK_READ_MODEL_FIELDS",
            "BaseModel",
            "RiskLimitSet",
            "RiskMethod",
            "FamilyLimits",
            "LIMIT_FAMILIES",
            "_BASE_MODEL_DICT_DESCRIPTOR",
            "_BASE_MODEL_EXTRA_DESCRIPTOR",
            "_BASE_MODEL_FIELDS_SET_DESCRIPTOR",
            "_BASE_MODEL_PRIVATE_DESCRIPTOR",
            "_FAMILY_MODEL_FIELDS",
            "_LIMIT_MODEL_FIELDS",
            "_METHOD_MODEL_FIELDS",
            "_risk_read_model_storage",
            "_same_context_risk_value",
            "_same_risk_native",
        ),
    ),
    (
        _settings_module.__dict__,
        (
            "build_settings",
            "default_registry",
            "_current_value",
            "_check_row",
            "_check_class_a_row",
            "_apply_defaults",
            "check_consistency",
            "directories_within",
        ),
    ),
    (
        _keys_module.__dict__,
        (
            "PAPER_FEE_MAKER_RATE",
            "PAPER_FEE_TAKER_RATE",
            "RISK_LIMIT_KEYS",
            "RISK_INV_KEYS",
            "RISK_GUARD_KEYS",
            "PHASE_4_KEYS",
            "RISK_GUARD_FACTS_MAX_AGE_MS",
            "RISK_GUARD_AUTHORITY_MARGIN_MS",
            "RISK_GUARD_FENCE_MARGIN",
            "DATA_MAX_AGE_DEPTH_SNAPSHOT_MS",
            "DATA_MAX_AGE_INSTRUMENT_SPEC_MS",
            "RECON_ACCOUNT_MAX_AGE_MS",
            "EXEC_RISK_MAX_VERDICT_AGE_MS",
            "EXEC_INTENT_TTL_S",
        ),
    ),
    (
        _clock_module.__dict__,
        ("SystemClock", "ClockBracketRead", "time", "_offset_allowance_ns", "OffsetSample"),
    ),
    (
        cast(
            "ModuleType",
            cast("FunctionType", SystemClock.__dict__["read_bracket"]).__globals__["time"],
        ).__dict__,
        ("time_ns", "monotonic_ns"),
    ),
    (
        _clock_plan_module.__dict__,
        (
            "compile_clock_plan",
            "check_clock_plan",
            "_reading",
            "_ceil_div",
            "_keep_uncertainty",
            "_health_component",
            "_covers",
            "_disjoint",
            "_usable_interval",
            "_membership",
            "ClockMismatch",
            "NS_PER_MS",
        ),
    ),
)
_NATIVE_GLOBALS = tuple(
    (storage, name, storage[name]) for storage, names in _NATIVE_GLOBAL_NAMES for name in names
)


def _original_ordering_fields() -> None:
    """Only original finite ordering records and held builtin slot reads."""
    for ordering, fields in _NATIVE_ORDERING_FIELDS:
        if type(ordering) is not LimitOrdering:
            raise PaperConfigurationUnavailable("native ordering record class changed")
        for descriptor, expected in fields:
            if (
                type(descriptor) is not MemberDescriptorType
                or descriptor.__get__(ordering, LimitOrdering) is not expected
            ):
                raise PaperConfigurationUnavailable("native ordering record field changed")


def _original_native_functions() -> None:
    for kind, name, expected in (*_NATIVE_METHODS, *_NATIVE_DISPATCH):
        if kind.__dict__.get(name, _NATIVE_ABSENT) is not expected:
            raise PaperConfigurationUnavailable("native configuration implementation changed")
    for key, fields, defaults in _NATIVE_KEY_FIELDS:
        if any(object.__getattribute__(key, name) is not expected for name, expected in fields):
            raise PaperConfigurationUnavailable("native fee key definition changed")
        if any(
            object.__getattribute__(key.default, name) is not expected
            for name, expected in defaults
        ):
            raise PaperConfigurationUnavailable("native fee key default changed")
    for storage, name, expected in _NATIVE_GLOBALS:
        if storage.get(name, _NATIVE_ABSENT) is not expected:
            raise PaperConfigurationUnavailable("native configuration implementation changed")
    for local_kind, local_name, local_expected in (*_LOCAL_METHODS, *_LOCAL_DISPATCH):
        if local_kind.__dict__.get(local_name, _NATIVE_ABSENT) is not local_expected:
            raise PaperConfigurationUnavailable("native source implementation changed")
    for name, expected in _LOCAL_FUNCTIONS:
        if globals().get(name, _NATIVE_ABSENT) is not expected or (
            name == "_PAPER_SEGMENT_ROOT"
            and (
                _PAPER_SEGMENT_ROOT[0] is not _PAPER_SEGMENT_EARLY
                or _PAPER_SEGMENT_ROOT[0][2].get("_NATIVE_SEGMENT_SUPPLIER")
                is not _PAPER_SEGMENT_ROOT[0][1]
                or _PAPER_SEGMENT_ROOT[0][2].get("_native_segment_operations")
                is not _PAPER_SEGMENT_ROOT[0][0][1][0]
                or _PAPER_SEGMENT_ROOT[0][3].get("_original_native_functions")
                is not _PAPER_SEGMENT_ROOT[0][0][2][0]
                or _PAPER_SEGMENT_ROOT[0][3].get("_original_ordering_fields")
                is not _PAPER_SEGMENT_ROOT[0][0][3][0]
                or _PAPER_SEGMENT_ROOT[0][0][0][0] is not _PAPER_SEGMENT_ROOT[0][5][2]
                or any(
                    type(operation) is not FunctionType
                    or operation.__code__ is not code
                    or operation.__globals__ is not scope
                    or operation.__closure__ is not cells
                    or operation.__defaults__ is not defaults
                    or operation.__kwdefaults__ is not keywords
                    or len(operation.__closure__ or ()) != len(values)
                    or any(
                        cell.cell_contents is not value
                        for cell, value in zip(operation.__closure__ or (), values, strict=True)
                    )
                    for (
                        operation,
                        code,
                        scope,
                        cells,
                        values,
                        defaults,
                        keywords,
                    ) in _PAPER_SEGMENT_ROOT[0][0]
                )
                or any(
                    scope.get(key, _PAPER_SEGMENT_ROOT[0][6]) is not value
                    for scope, key, value in (*_PAPER_SEGMENT_ROOT[0][4], *_PAPER_SEGMENT_ROOT[1])
                )
            )
        ):
            raise PaperConfigurationUnavailable("native configuration invocation changed")
    _original_ordering_fields()


_paper_segment_rows = tuple(
    row
    for row in _NATIVE_GLOBALS
    if row[0] is _paper_config_module.__dict__ and row[1] == "require_binance_segment"
)
if len(_paper_segment_rows) != 1 or any(
    type(operation) is not FunctionType
    for operation in (
        _paper_segment_rows[0][2],
        _venues_module.__dict__["_native_segment_operations"],
        _original_native_functions,
        _original_ordering_fields,
    )
):
    raise PaperConfigurationUnavailable("native original segment dependencies required")
_paper_segment_home = globals()
_paper_segment_builtins = object.__getattribute__(_original_native_functions, "__builtins__")
type _PaperSegmentFunction = tuple[object, CodeType, dict[str, object], tuple[CellType, ...] | None, tuple[object, ...], tuple[object, ...] | None, dict[str, object] | None]

_paper_segment_functions: tuple[_PaperSegmentFunction, ...] = tuple(
        (
            operation,
            operation.__code__,
            operation.__globals__,
            operation.__closure__,
            tuple(cell.cell_contents for cell in operation.__closure__ or ()),
            operation.__defaults__,
            operation.__kwdefaults__,
        )
        for operation in (
            _paper_segment_rows[0][2],
            _venues_module.__dict__["_native_segment_operations"],
            _original_native_functions,
            _original_ordering_fields,
        )
        if isinstance(operation, FunctionType)
    )
_PAPER_SEGMENT_EARLY = (
    _paper_segment_functions,
    _venues_module.__dict__["_NATIVE_SEGMENT_SUPPLIER"],
    _venues_module.__dict__,
    _paper_segment_home,
    tuple(
        (scope, name, scope.get(name, _NATIVE_ABSENT))
        for scope, names in (
            (
                _paper_segment_home,
                (
                    "globals",
                    "type",
                    "any",
                    "object",
                    "len",
                    "zip",
                    "FunctionType",
                    "PaperConfigurationUnavailable",
                    "_NATIVE_ABSENT",
                ),
            ),
            (_paper_segment_builtins, ("globals", "type", "any", "object", "len", "zip")),
        )
        for name in names
    ),
    _paper_segment_rows[0],
    _NATIVE_ABSENT,
)
del _paper_segment_rows, _paper_segment_home, _paper_segment_builtins, _paper_segment_functions


def _risk_row_origin(row: ConfigRow, key: Key[object]) -> PaperRiskRowOrigin:
    human_only = key.name.startswith(("risk.limits.", "risk.guard."))
    if (
        row.key_class is not KeyClass.H
        or row.type_name != key.type_name
        or row.actor.kind not in (ActorKind.HUMAN, ActorKind.SYSTEM)
        or (human_only and row.actor.kind is not ActorKind.HUMAN)
        or row.actor.role is not None
        or row.actor.episode_id is not None
    ):
        raise PaperConfigurationUnavailable("native risk row metadata changed")
    return PaperRiskRowOrigin(
        key=row.key,
        key_class="H",
        type_name=row.type_name,
        value_json=row.value_json,
        version=row.version,
        ts_utc_ns=row.ts_utc_ns,
        actor_kind=cast("Literal['HUMAN', 'SYSTEM']", row.actor.kind.value),
        actor_role=None,
        actor_episode_id=None,
        rationale=row.rationale,
        evidence_refs=tuple(item for item in row.evidence_refs),
    )


def _risk_origin(
    key: Key[object], settings: Settings, rows: tuple[ConfigRow, ...]
) -> PaperRiskKeyOrigin:
    if not any(key is original for original in _RISK_KEYS_NATIVE):
        raise PaperConfigurationUnavailable("native risk origin has no original key")
    if key.default.kind is not DefaultKind.VALUE or key.cls not in (KeyClass.H, KeyClass.C):
        raise PaperConfigurationUnavailable("native risk key descriptor changed")
    version = settings.versions[key.name]
    if type(version) is not int or version < 0:
        raise PaperConfigurationUnavailable("native risk version is incomplete")
    matching = tuple(row for row in rows if row.key == key.name)
    if key.cls is KeyClass.C and (version != 0 or matching):
        raise PaperConfigurationUnavailable("method constants have no row provenance")
    if len(matching) != version:
        raise PaperConfigurationUnavailable("native risk history does not match its version")
    if tuple(sorted(row.version for row in matching)) != tuple(range(1, version + 1)):
        raise PaperConfigurationUnavailable("native risk history lost contiguous versions")
    row_origin = _RISK_ROW_ORIGIN_NATIVE
    history = tuple(row_origin(row, key) for row in matching)
    selected = next((i for i, row in enumerate(history) if row.version == version), None)
    return _COPY_RISK_ORIGIN_NATIVE(
        PaperRiskKeyOrigin(
            key=key.name,
            key_class=cast("Literal['H', 'C']", key.cls.value),
            type_name=key.type_name,
            default_kind="VALUE",
            default_value=cast("PaperRiskValue", key.default.value),
            registry_source=key.source,
            selected_version=version,
            source="REGISTRY_DEFAULT" if version == 0 else "CONFIG_ROW",
            history=history,
            selected_history_index=selected,
        )
    )


def _risk_integer(settings: Settings, name: str) -> int:
    value = settings.values[name]
    if type(value) is not int:
        raise PaperConfigurationUnavailable("native risk control requires an original integer")
    return value


def _risk_controls(settings: Settings) -> PaperRiskControls:
    fence = settings.values[RISK_GUARD_FENCE_MARGIN.name]
    if type(fence) is not Decimal:
        raise PaperConfigurationUnavailable("native risk fence requires an original Decimal")
    integer = _RISK_INTEGER_NATIVE
    return PaperRiskControls(
        facts_max_age_ns=integer(settings, RISK_GUARD_FACTS_MAX_AGE_MS.name) * 1_000_000,
        authority_margin_ns=integer(settings, RISK_GUARD_AUTHORITY_MARGIN_MS.name) * 1_000_000,
        fence_margin=fence,
        depth_snapshot_max_age_ns=integer(settings, DATA_MAX_AGE_DEPTH_SNAPSHOT_MS.name)
        * 1_000_000,
        instrument_max_age_ns=integer(settings, DATA_MAX_AGE_INSTRUMENT_SPEC_MS.name) * 1_000_000,
        account_max_age_ns=integer(settings, RECON_ACCOUNT_MAX_AGE_MS.name) * 1_000_000,
        execution_verdict_max_age_ns=integer(settings, EXEC_RISK_MAX_VERDICT_AGE_MS.name)
        * 1_000_000,
        intent_ttl_ns=integer(settings, EXEC_INTENT_TTL_S.name) * 1_000_000_000,
    )


def _risk_selection(
    settings: Settings, rows: tuple[ConfigRow, ...], book: RiskBook
) -> PaperRiskSelection:
    _original_native_functions()
    origin = _RISK_ORIGIN_NATIVE
    controls = _RISK_CONTROLS_NATIVE
    limits_factory, method_factory = _LIMITS_FROM_VALUES_NATIVE, _METHOD_FROM_VALUES_NATIVE
    copy_selection = _COPY_RISK_SELECTION_NATIVE
    if any(
        name not in settings.values or name not in settings.versions for name in PAPER_RISK_KEYS
    ):
        raise PaperConfigurationUnavailable("native risk projection requires every original key")
    origins = tuple(origin(key, settings, rows) for key in _RISK_KEYS_NATIVE)
    selected_limits = origins[: len(_risk_limits_module.LIMIT_KEYS)]
    status = (
        LimitSetStatus.USER_SET
        if any(item.selected_version != 0 for item in selected_limits)
        else LimitSetStatus.REGISTRY_DEFAULT
    )
    configured = limits_factory(settings.values, status=status)
    method = method_factory(settings.values)
    return copy_selection(
        PaperRiskSelection(
            book=book,
            source_kind="PAPER_CONFIGURED_MODEL",
            configured_limits=configured,
            method=method,
            controls=controls(settings),
            origins=origins,
        )
    )


def _risk_model_storage(original: object, kind: type[BaseModel]) -> _NativeStorage:
    if (
        not any(kind is allowed for allowed in (RiskLimitSet, RiskMethod, FamilyLimits))
        or type(original) is not kind
    ):
        raise PaperConfigurationUnavailable("native risk model class changed")
    descriptor = _BASE_MODEL_DICT_NATIVE
    if type(descriptor) is not GetSetDescriptorType:
        raise PaperConfigurationUnavailable("native risk model storage primitive changed")
    raw: object = descriptor.__get__(original, kind)
    if type(raw) is not dict or any(type(name) is not str for name in raw):
        raise PaperConfigurationUnavailable("native risk model storage is not original")
    names = _RISK_MODEL_FIELDS_NATIVE[kind]
    if set(raw) != set(names):
        raise PaperConfigurationUnavailable("native risk model fields are incomplete")
    return _NativeStorage(owner=original, kind=kind, descriptor=descriptor, storage=raw)


def _risk_model_guards(
    selection: PaperRiskSelection,
) -> tuple[tuple[_NativeStorage, ...], tuple[_NativeIdentityLink, ...]]:
    copy_selection = _COPY_RISK_SELECTION_NATIVE
    storage_for = _RISK_MODEL_STORAGE_NATIVE
    copy_selection(selection)
    models = (selection.configured_limits, selection.method, *selection.configured_limits.families)
    if len(selection.configured_limits.families) != len(_risk_limits_module.LIMIT_FAMILIES):
        raise PaperConfigurationUnavailable("native risk family model set changed")
    storages = []
    links = []
    for model in models:
        guard = storage_for(model, type(model))
        storages.append(guard)
        for name in _RISK_MODEL_FIELDS_NATIVE[type(model)]:
            links.append(
                _NativeIdentityLink(storage=guard.storage, name=name, expected=guard.storage[name])
            )
            links.append(
                _NativeIdentityLink(
                    storage=guard.kind.__dict__,
                    name=name,
                    expected=guard.kind.__dict__.get(name, _NATIVE_ABSENT),
                )
            )
    return tuple(storages), tuple(links)


_RISK_ROW_ORIGIN_NATIVE = _risk_row_origin
_RISK_ORIGIN_NATIVE = _risk_origin
_COPY_RISK_ORIGIN_NATIVE = copy_paper_risk_key_origin
_RISK_INTEGER_NATIVE = _risk_integer
_RISK_CONTROLS_NATIVE = _risk_controls
_RISK_SELECTION_NATIVE = _risk_selection
_RISK_MODEL_STORAGE_NATIVE = _risk_model_storage
_RISK_MODEL_GUARDS_NATIVE = _risk_model_guards


def _fee_origin(
    key: Key[Decimal], settings: Settings, rows: tuple[ConfigRow, ...]
) -> PaperConfigKeyOrigin:
    if key is not PAPER_FEE_MAKER_RATE and key is not PAPER_FEE_TAKER_RATE:
        raise PaperConfigurationUnavailable("fee origin has no original native key")
    if (
        type(key) is not Key
        or key.cls is not KeyClass.H
        or key.type_name != "decimal"
        or key.default.kind is not DefaultKind.VALUE
        or type(key.default.value) is not Decimal
        or type(key.source) is not str
        or key.check is not None
        or key.restrictable
        or key.secret_reference
    ):
        raise PaperConfigurationUnavailable("native fee key metadata changed")
    version = settings.versions[key.name]
    history = tuple(
        PaperConfigRowOrigin(
            key=row.key,
            key_class="H",
            type_name=cast("Literal['decimal']", row.type_name),
            value_json=row.value_json,
            version=row.version,
            ts_utc_ns=row.ts_utc_ns,
            actor_kind=cast("Literal['HUMAN', 'SYSTEM']", row.actor.kind.value),
            actor_role=None,
            actor_episode_id=None,
            rationale=row.rationale,
            evidence_refs=tuple(item for item in row.evidence_refs),
        )
        for row in rows
        if row.key == key.name
    )
    # The actual whole-loader call checked every row's class/type/actor/history.
    # Historical value_json remains the original raw text; only latest was parsed.
    for row in rows:
        if row.key == key.name and (
            row.key_class is not KeyClass.H
            or row.type_name != "decimal"
            or row.actor.kind not in (ActorKind.HUMAN, ActorKind.SYSTEM)
            or row.actor.role is not None
            or row.actor.episode_id is not None
        ):
            raise PaperConfigurationUnavailable("native fee row metadata changed")
    selected = None
    if version != 0:
        indexes = tuple(i for i, row in enumerate(history) if row.version == version)
        if len(indexes) != 1:
            raise PaperConfigurationUnavailable("selected fee version lost its original row")
        selected = indexes[0]
    return PaperConfigKeyOrigin(
        key=cast("Literal['paper.fee.maker_rate', 'paper.fee.taker_rate']", key.name),
        key_class="H",
        type_name="decimal",
        default_kind="VALUE",
        default_value=key.default.value,
        registry_source=key.source,
        selected_version=version,
        source="REGISTRY_DEFAULT" if version == 0 else "CONFIG_ROW",
        history=history,
        selected_history_index=selected,
    )


def _fee_selection(
    settings: Settings, rows: tuple[ConfigRow, ...], book: RiskBook
) -> PaperFeeSelection:
    if type(settings) is not Settings or type(settings.values) is not MappingProxyType:
        raise PaperConfigurationUnavailable("actual native loader result was replaced")
    if type(settings.versions) is not MappingProxyType:
        raise PaperConfigurationUnavailable("actual native loader versions were replaced")
    maker, taker = (
        settings.values[PAPER_FEE_MAKER_RATE.name],
        settings.values[PAPER_FEE_TAKER_RATE.name],
    )
    if type(maker) is not Decimal or type(taker) is not Decimal:
        raise PaperConfigurationUnavailable("native configured fee values lost their Decimal types")
    return copy_paper_fee_selection(
        PaperFeeSelection(
            book=book,
            source_kind="PAPER_CONFIGURED_MODEL",
            maker_rate=maker,
            taker_rate=taker,
            maker_origin=_fee_origin(PAPER_FEE_MAKER_RATE, settings, rows),
            taker_origin=_fee_origin(PAPER_FEE_TAKER_RATE, settings, rows),
        )
    )


def _native_storage(obj: object) -> _NativeStorage:
    kind = type(obj)
    descriptor = kind.__dict__.get("__dict__")
    if type(descriptor) is not GetSetDescriptorType:
        raise PaperConfigurationUnavailable("native instance storage descriptor changed")
    storage = descriptor.__get__(obj, kind)
    if type(storage) is not dict:
        raise PaperConfigurationUnavailable("native instance storage is not exact")
    return _NativeStorage(owner=obj, kind=kind, descriptor=descriptor, storage=storage)


def _fixed_configuration_owner(
    bundle: BinanceClockBundle, book: RiskBook
) -> PaperConfigurationOwner:
    owner = bundle.repository._paper_configurations[book]  # noqa: SLF001 - fixed native owner registry
    if type(owner) is not PaperConfigurationOwner:
        raise PaperConfigurationUnavailable("native configuration owner was replaced")
    return owner


def _fixed_guard_owner(bundle: BinanceClockBundle, book: RiskBook) -> PaperGuardOwner:
    owner = bundle.repository._paper_guards[book]  # noqa: SLF001 - fixed native owner registry
    if type(owner) is not PaperGuardOwner:
        raise PaperGuardUnavailable("native guard owner was replaced")
    return owner


class _NativeClockGraph:
    """Finite held identities; no public DTO creates this native call-chain."""

    def __init__(
        self,
        bundle: BinanceClockBundle,
        clock: Clock,
        book: RiskBook,
        risk_selection: PaperRiskSelection,
    ) -> None:
        if type(self) is not _NativeClockGraph or hasattr(self, "_started"):
            raise RuntimeError("native clock graph cannot be reinitialized")
        self._started = True
        _original_native_functions()
        if type(bundle) is not BinanceClockBundle:
            raise PaperConfigurationUnavailable("native clock bundle was replaced")
        owner = bundle.repository.clock_source()
        configuration_owner = _fixed_configuration_owner(bundle, book)
        self.configuration_owner = configuration_owner
        guard_owner = _fixed_guard_owner(bundle, book)
        self.guard_owner = guard_owner
        service = bundle._service  # noqa: SLF001 - fixed native custody binding
        provider = service._provider  # noqa: SLF001 - fixed native custody binding
        sync = provider._sync  # noqa: SLF001 - fixed native custody binding
        if (
            type(owner) is not OwnedClockController
            or type(service) is not _clock_service_module._BinanceClockService  # noqa: SLF001 - fixed native custody binding
            or type(provider) is not _clock_service_module._Provider  # noqa: SLF001 - fixed native custody binding
            or type(sync) is not RestTimeSource
            or type(bundle._metered) is not MeteredRest  # noqa: SLF001 - fixed native custody binding
            or type(bundle._market) is not BinanceMarketClient  # noqa: SLF001 - fixed native custody binding
            or type(bundle._raw_client) is not ReadClient  # noqa: SLF001 - fixed native custody binding
            or type(owner._prober) is not ClockOffsetEstimator  # noqa: SLF001 - fixed native custody binding
            or type(bundle._reader) is not _clock_service_module._OwnedExchangeTime  # noqa: SLF001 - fixed native custody binding
            or type(bundle._cell) is not _clock_service_module._InvalidationCell  # noqa: SLF001 - fixed native custody binding
        ):
            raise PaperConfigurationUnavailable("native clock producer graph was replaced")
        # Validate actual cross-object associations before retaining literal links.
        required = (
            (bundle, "_clock", clock),
            (owner, "_clock", clock),
            (owner, "_repository", bundle.repository),
            (configuration_owner, "_repository", bundle.repository),
            (configuration_owner, "_book", book),
            (configuration_owner, "_dispatch", _OWNER_DISPATCH_NATIVE),
            (guard_owner, "_repository", bundle.repository),
            (guard_owner, "_book", book),
            (guard_owner, "_dispatch", _GUARD_DISPATCH_NATIVE),
            (owner, "_source", VenueId.BINANCE),
            (owner, "_time_source", provider),
            (owner._prober, "_clock", clock),  # noqa: SLF001 - fixed native custody binding
            (service, "_owner", owner),
            (service, "_reader", bundle._reader),  # noqa: SLF001 - fixed native custody binding
            (service, "_settings", bundle._settings),  # noqa: SLF001 - fixed native custody binding
            (service, "_transport", bundle._transport),  # noqa: SLF001 - fixed native custody binding
            (service, "_client", bundle._raw_client),  # noqa: SLF001 - fixed native custody binding
            (service, "_clock_refused", bundle._handler),  # noqa: SLF001 - fixed native custody binding
            (provider, "_owner", owner),
            (sync, "_rest", bundle._metered),  # noqa: SLF001 - fixed native custody binding
            (bundle._metered, "_inner", bundle._market),  # noqa: SLF001 - fixed native custody binding
            (bundle._metered, "_clock", clock),  # noqa: SLF001 - fixed native custody binding
            (bundle._metered, "_window", bundle._window),  # noqa: SLF001 - fixed native custody binding
            (bundle._market, "_client", bundle._raw_client),  # noqa: SLF001 - fixed native custody binding
            (bundle._market, "_clock", clock),  # noqa: SLF001 - fixed native custody binding
            (bundle._reader, "_owner", owner),  # noqa: SLF001 - fixed native custody binding
            (bundle._reader, "_clock", clock),  # noqa: SLF001 - fixed native custody binding
            (bundle._cell, "_owner", owner),  # noqa: SLF001 - fixed native custody binding
            (bundle._raw_client, "_settings", bundle._settings),  # noqa: SLF001 - fixed native custody binding
            (bundle._raw_client, "_transport", bundle._transport),  # noqa: SLF001 - fixed native custody binding
            (bundle._raw_client, "_on_clock_refused", bundle._handler),  # noqa: SLF001 - fixed native custody binding
            (bundle._raw_client, "_budgets", bundle._budgets),  # noqa: SLF001 - fixed native custody binding
            (bundle._raw_client, "_signer", None),  # noqa: SLF001 - fixed native custody binding
            (bundle, "_ready", True),
        )
        if any(
            getattr(obj, name, _NATIVE_ABSENT) is not expected for obj, name, expected in required
        ):
            raise PaperConfigurationUnavailable("native clock graph association changed")
        if owner._prober._policy != owner._policy:  # noqa: SLF001 - fixed native custody binding
            raise PaperConfigurationUnavailable("native probe policy differs from owner policy")
        handler = bundle._handler  # noqa: SLF001 - fixed native custody binding
        if (
            type(handler) is not MethodType
            or handler.__self__ is not bundle._cell  # noqa: SLF001 - fixed native custody binding
            or handler.__func__ is not _clock_service_module._InvalidationCell.invalidate  # noqa: SLF001 - fixed native custody binding
        ):
            raise PaperConfigurationUnavailable("native invalidation function changed")
        storages: list[_NativeStorage] = []
        links = [
            _NativeIdentityLink(storage=storage, name=name, expected=expected)
            for storage, name, expected in _NATIVE_GLOBALS
        ]
        links.extend(
            _NativeIdentityLink(storage=kind.__dict__, name=name, expected=expected)
            for kind, name, expected in (
                *_NATIVE_METHODS,
                *_NATIVE_DISPATCH,
                *_LOCAL_METHODS,
                *_LOCAL_DISPATCH,
            )
        )
        links.extend(
            _NativeIdentityLink(storage=globals(), name=name, expected=expected)
            for name, expected in _LOCAL_FUNCTIONS
        )
        objects: tuple[object, ...] = (
            self,
            configuration_owner,
            guard_owner,
            bundle,
            bundle.repository,
            owner,
            owner._prober,  # noqa: SLF001 - fixed native custody binding
            service,
            provider,
            sync,
            bundle._metered,  # noqa: SLF001 - fixed native custody binding
            bundle._market,  # noqa: SLF001 - fixed native custody binding
            bundle._raw_client,  # noqa: SLF001 - fixed native custody binding
            bundle._reader,  # noqa: SLF001 - fixed native custody binding
            bundle._cell,  # noqa: SLF001 - fixed native custody binding
        )
        if type(clock) is SystemClock:
            objects = (*objects, clock)
        for obj in objects:
            guard = _native_storage(obj)
            kind, storage = guard.kind, guard.storage
            storages.append(guard)
            # Select fields explicitly; mutable counters and provider ContextVars' contents
            # are not source authority and must not be frozen across the actual probe.
            names = _GRAPH_FIELDS[kind]
            links.extend(
                _NativeIdentityLink(storage=storage, name=name, expected=storage[name])
                for name in names
            )
            # A class data descriptor must not shadow the retained raw field.
            links.extend(
                _NativeIdentityLink(
                    storage=kind.__dict__,
                    name=name,
                    expected=kind.__dict__.get(name, _NATIVE_ABSENT),
                )
                for name in names
            )
            for method_kind, method_name, _ in (*_NATIVE_METHODS, *_LOCAL_METHODS):
                if kind is method_kind:
                    if method_name in storage:
                        raise PaperConfigurationUnavailable("native instance method shadowed")
                    links.append(
                        _NativeIdentityLink(
                            storage=storage, name=method_name, expected=_NATIVE_ABSENT
                        )
                    )
        risk_storages, risk_links = _RISK_MODEL_GUARDS_NATIVE(risk_selection)
        self.owner = owner
        self.links = (*links, *risk_links)
        self.storages = (*storages, *risk_storages)
        _VALIDATE_GRAPH_NATIVE(self)

    def validate(self) -> None:
        _original_native_functions()
        for storage_guard in self.storages:
            descriptor = cast("GetSetDescriptorType", storage_guard.descriptor)
            if (
                type(storage_guard.owner) is not storage_guard.kind
                or descriptor.__get__(storage_guard.owner, storage_guard.kind)
                is not storage_guard.storage
            ):
                raise PaperConfigurationUnavailable("native instance storage changed")
        for identity_link in self.links:
            if (
                identity_link.storage.get(identity_link.name, _NATIVE_ABSENT)
                is not identity_link.expected
            ):
                raise PaperConfigurationUnavailable("native clock implementation binding changed")


_GRAPH_FIELDS: dict[type, tuple[str, ...]] = {
    _NativeClockGraph: ("configuration_owner", "guard_owner"),
    PaperConfigurationOwner: (
        "_repository",
        "_book",
        "_shells",
        "_core_guards",
        "_control_guards",
        "_core_check",
        "_dispatch",
    ),
    PaperGuardOwner: (
        "_repository",
        "_book",
        "_shells",
        "_core_guards",
        "_control_guards",
        "_dispatch",
        "_commit_source",
    ),
    BinanceClockBundle: (
        "_ready",
        "_repository",
        "_service",
        "_reader",
        "_metered",
        "_market",
        "_raw_client",
        "_cell",
        "_handler",
        "_settings",
        "_transport",
        "_budgets",
        "_clock",
        "_window",
    ),
    MemoryRiskRepository: (
        "_publication",
        "_clock_controller",
        "_virtual_accounts",
        "_paper_configurations",
        "_paper_guards",
    ),
    OwnedClockController: (
        "_repository",
        "_source",
        "_clock",
        "_time_source",
        "_policy",
        "_prober",
    ),
    ClockOffsetEstimator: ("_clock", "_policy"),
    _clock_service_module._BinanceClockService: (  # noqa: SLF001 - fixed native custody binding
        "_owner",
        "_provider",
        "_reader",
        "_settings",
        "_transport",
        "_client",
        "_clock_refused",
        "_measurement",
    ),
    _clock_service_module._Provider: ("_owner", "_sync", "_operation", "_reading"),  # noqa: SLF001 - fixed native custody binding
    RestTimeSource: ("_rest",),
    MeteredRest: ("_inner", "_clock", "_window"),
    BinanceMarketClient: ("_client", "_budgets", "_clock", "_exchange_now"),
    ReadClient: (
        "_settings",
        "_transport",
        "_budgets",
        "_signer",
        "_on_clock_refused",
        "_deadlines",
    ),
    _clock_service_module._OwnedExchangeTime: ("_owner", "_clock"),  # noqa: SLF001 - fixed native custody binding
    _clock_service_module._InvalidationCell: ("_owner",),  # noqa: SLF001 - fixed native custody binding
    SystemClock: (),
}


_VALIDATE_GRAPH_NATIVE = _NativeClockGraph.validate
_REGISTER_PAPER_NATIVE = PaperConfigurationOwner._register_native  # noqa: SLF001 - original native operation
_ACTIVATE_PAPER_NATIVE = PaperConfigurationOwner._activate_initial_native  # noqa: SLF001 - original native operation
_REGISTER_GUARD_NATIVE = PaperGuardOwner._register_native  # noqa: SLF001 - original native operation
_ACTIVATE_GUARD_NATIVE = PaperGuardOwner._activate_initial_native  # noqa: SLF001 - original native operation
_CAPTURE_GUARD_NATIVE = PaperGuardOwner.capture
_BUILD_GUARD_PROFILE_NATIVE = _build_initial_profile
_COPY_BOOTSTRAP_NATIVE = _copy_bootstrap
_COPY_ROW_NATIVE = _copy_row
_BUILD_SETTINGS_NATIVE = build_settings


def _validate_guard_links(
    source: "_NativePaperConfiguration", binding: _NativePaperGuardLoad
) -> None:
    graph = source.graph
    if graph is None:
        raise PaperGuardUnavailable("native guard graph is incomplete")
    expected_links = graph.links
    if (
        type(binding.identity_links) is not tuple
        or len(binding.identity_links) != len(expected_links) + 5
        or any(
            a is not b
            for a, b in zip(
                binding.identity_links[: len(expected_links)], expected_links, strict=True
            )
        )
    ):
        raise PaperGuardUnavailable("native guard cutset changed")
    storage = _native_storage(source)
    suffix = (
        (storage.storage, "_guard_profile", storage.storage["_guard_profile"]),
        (storage.storage, "_guard_binding_record", _NATIVE_ABSENT),
        (storage.storage, "validate_guard", _NATIVE_ABSENT),
        (_NATIVE_GUARD_NAMESPACE, "_guard_binding", _NATIVE_ABSENT),
        (_NATIVE_GUARD_NAMESPACE, "_guard_profile", _NATIVE_ABSENT),
    )
    for link, (owner, name, expected) in zip(binding.identity_links[-5:], suffix, strict=True):
        if (
            type(link) is not _NativeIdentityLink
            or link.storage is not owner
            or type(link.name) is not str
            or link.name != name
            or link.expected is not expected
        ):
            raise PaperGuardUnavailable("native guard cutset fields changed")
    for link in binding.identity_links:
        if link.storage.get(link.name, _NATIVE_ABSENT) is not link.expected:
            raise PaperGuardUnavailable("native guard source link changed")


_VALIDATE_GUARD_LINKS_NATIVE = _validate_guard_links


def _hold_guard_operation[**P, R](operation: Callable[P, R]) -> Callable[P, R]:
    """Run the held pre-callback guard before reading any native source field."""
    check = _original_native_functions
    check_shape = _PAPER_SEGMENT_EARLY[0][2]
    original_check = check_shape[0]
    if not isinstance(original_check, FunctionType):
        raise PaperConfigurationUnavailable("native original configuration checker changed")
    primitive_bindings = _PAPER_SEGMENT_EARLY[4]
    absent = _PAPER_SEGMENT_EARLY[6]
    kind_of, function_kind, length_of, any_true, paired, error = (
        type,
        FunctionType,
        len,
        any,
        zip,
        PaperConfigurationUnavailable,
    )

    def held(*args: P.args, **kwargs: P.kwargs) -> R:
        if (
            kind_of(check) is not function_kind
            or check is not check_shape[0]
            or original_check.__code__ is not check_shape[1]
            or original_check.__globals__ is not check_shape[2]
            or original_check.__closure__ is not check_shape[3]
            or original_check.__defaults__ is not check_shape[5]
            or original_check.__kwdefaults__ is not check_shape[6]
            or length_of(original_check.__closure__ or ()) != length_of(check_shape[4])
            or any_true(
                cell.cell_contents is not value
                for cell, value in paired(
                    original_check.__closure__ or (), check_shape[4], strict=True
                )
            )
            or any_true(
                scope.get(name, absent) is not value for scope, name, value in primitive_bindings
            )
        ):
            raise error("native original configuration checker changed")
        check()
        return operation(*args, **kwargs)

    return held


class _NativePaperConfiguration:
    """One original load and its own native bundle/probe/genesis invocation."""

    def __init__(
        self,
        bootstrap: BootstrapConfig,
        rows: tuple[ConfigRow, ...],
        book: RiskBook,
        static_positions: tuple[VirtualStaticPosition, ...] = (),
    ) -> None:
        if type(self) is not _NativePaperConfiguration or hasattr(self, "invocation"):
            raise RuntimeError("native configured model invocation cannot be reinitialized")
        _original_native_functions()
        if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise ValueError("native configured model supports PAPER and SIMULATION only")
        if type(rows) is not tuple:
            raise TypeError("original configuration rows must be a native tuple")
        if type(static_positions) is not tuple:
            raise TypeError("static positions must be a native tuple")
        # This invocation exists BEFORE the actual copies and loader call. No
        # constructor or completion operation accepts Settings as authority.
        self.invocation = object()
        self.alive = True
        self.stage = "LOADING"
        project_risk = _RISK_SELECTION_NATIVE
        copy_bootstrap, copy_row, actual_load = (
            _COPY_BOOTSTRAP_NATIVE,
            _COPY_ROW_NATIVE,
            _BUILD_SETTINGS_NATIVE,
        )
        copied_bootstrap = copy_bootstrap(bootstrap)
        copied_rows = tuple(copy_row(row) for row in rows)
        loaded = actual_load(copied_bootstrap, copied_rows)
        _original_native_functions()
        self.settings = loaded
        self.rows = copied_rows
        self.book = book
        self.static_positions = static_positions
        self.selection = _fee_selection(self.settings, copied_rows, book)
        self.risk_selection = project_risk(self.settings, copied_rows, book)
        self.bundle: BinanceClockBundle | None = None
        self.graph: _NativeClockGraph | None = None
        self.account: VirtualAccount | None = None
        self.result: VirtualGenesisCommitted | None = None
        self.genesis: VirtualGenesisReceipt | None = None
        self.terminal: object | None = None
        self._binding: _NativePaperConfigLoad | None = None
        self._guard_binding: _NativePaperGuardLoad | None = None
        self._guard_profile: PaperGuardProfile | None = None
        self.stage = "LOADED"

    def _build_bundle(
        self, transport: HttpTransport, clock: Clock, budgets: Mapping[HostKind, WeightBudget]
    ) -> BinanceClockBundle:
        _original_native_functions()
        if not self.alive or self.stage != "LOADED" or self.bundle is not None:
            raise PaperConfigurationUnavailable("native configuration bundle stage is one-shot")
        self.stage = "BUILDING"
        config = _seed_config(self.settings, self.rows, self.book, self.static_positions)
        self.static_positions = config.static_positions
        bundle = BinanceClockBundle(
            settings=production_read_settings(self.settings),
            transport=transport,
            clock=clock,
            budgets=budgets,
            states=(),
            ledgers=(ReservationLedger(book=self.book),),
            pending_virtual=(config,),
        )
        self.bundle = bundle
        self.graph = _NativeClockGraph(bundle, clock, self.book, self.risk_selection)
        self.stage = "BUNDLED"
        return bundle

    async def _materialize(
        self, transport: HttpTransport, clock: Clock, budgets: Mapping[HostKind, WeightBudget]
    ) -> None:
        # Probe and genesis can operate only on THIS invocation's own bundle.
        # No bundle, receipt, Settings or completion DTO is an input.
        validate_graph = _VALIDATE_GRAPH_NATIVE
        bundle = self._build_bundle(transport, clock, budgets)
        self.stage = "PROBING"
        refreshed = await bundle.service.refresh_once()
        if refreshed is not ClockRefreshResult.INSTALLED:
            raise VirtualGenesisUnavailable("the actual initial clock probe did not install")
        graph = self.graph
        if graph is None or type(graph) is not _NativeClockGraph:
            raise PaperConfigurationUnavailable("native clock graph is incomplete")
        validate_graph(graph)
        account = bundle.repository.virtual_account(self.book)
        if account is None:
            raise VirtualGenesisUnavailable("native composition has no fixed pending account owner")
        result = account.initialize()
        if type(result) is not VirtualGenesisCommitted:
            raise VirtualGenesisUnavailable("the actual genesis lost its predecessor root")
        base = bundle.repository._capture_root()  # noqa: SLF001 - fixed native source binding
        owned = base.books[self.book].virtual
        if type(owned) is not _OwnedVirtual:
            raise PaperConfigurationUnavailable("native genesis has no actual owned root")
        self.account, self.result, self.genesis = account, result, owned.receipt
        self.terminal = object()
        self.stage = "COMPLETE"
        self._bind_terminal()
        self.validate()

    def _bind_terminal(self) -> None:
        graph = self.graph
        if graph is None or self.stage != "COMPLETE" or self.terminal is None:
            raise PaperConfigurationUnavailable("native configuration terminal is incomplete")
        guard = _native_storage(self)
        names = (
            "invocation",
            "terminal",
            "settings",
            "rows",
            "book",
            "static_positions",
            "selection",
            "risk_selection",
            "graph",
            "bundle",
            "account",
            "result",
            "genesis",
            "alive",
            "stage",
        )
        methods = (
            "_build_bundle",
            "_materialize",
            "_bind_terminal",
            "_binding_record",
            "validate",
            "finish",
        )
        if any(name in guard.storage for name in methods):
            raise PaperConfigurationUnavailable("native source method shadowed")
        source_links = tuple(
            _NativeIdentityLink(storage=guard.storage, name=name, expected=guard.storage[name])
            for name in names
        )
        shadows = tuple(
            _NativeIdentityLink(storage=guard.storage, name=name, expected=_NATIVE_ABSENT)
            for name in methods
        )
        class_fields = tuple(
            _NativeIdentityLink(
                storage=guard.kind.__dict__,
                name=name,
                expected=guard.kind.__dict__.get(name, _NATIVE_ABSENT),
            )
            for name in (*names, "_binding")
        )
        graph.storages = (*graph.storages, guard)
        graph.links = (*graph.links, *source_links, *shadows, *class_fields)

    def _binding_record(self) -> _NativePaperConfigLoad:
        if self._binding is not None:
            raise PaperConfigurationUnavailable("native configuration binding is one-shot")
        self.validate()
        bundle, graph = self.bundle, self.graph
        if bundle is None or graph is None:
            raise PaperConfigurationUnavailable("native configuration graph is incomplete")
        binding = _NativePaperConfigLoad(
            composition=_NATIVE_COMPOSITION,
            producer=self,
            invocation=self.invocation,
            terminal=self.terminal,
            loader_result=self.settings,
            genesis=self.genesis,
            selection=self.selection,
            risk_selection=self.risk_selection,
            clock=bundle._clock,  # noqa: SLF001 - actual held native clock
            validate=self.validate,
            identity_links=graph.links,
            identity_storages=graph.storages,
        )
        self._binding = binding
        self.validate(binding)
        return binding

    def validate(self, binding: _NativePaperConfigLoad | None = None) -> None:
        validate_graph = _VALIDATE_GRAPH_NATIVE
        _original_native_functions()
        if (
            not self.alive
            or self.stage != "COMPLETE"
            or self.graph is None
            or type(self.graph) is not _NativeClockGraph
            or self.bundle is None
            or self.account is None
            or self.result is None
            or self.genesis is None
            or self.terminal is None
        ):
            raise PaperConfigurationUnavailable(
                "native configuration invocation incomplete or ended"
            )
        validate_graph(self.graph)
        if binding is not None:
            if type(binding) is not _NativePaperConfigLoad or binding is not self._binding:
                raise PaperConfigurationUnavailable("native configuration binding is not original")
            validator = binding.validate
            if (
                type(validator) is not MethodType
                or binding.composition is not _NATIVE_COMPOSITION
                or binding.producer is not self
                or binding.invocation is not self.invocation
                or binding.terminal is not self.terminal
                or binding.loader_result is not self.settings
                or binding.genesis is not self.genesis
                or binding.selection is not self.selection
                or binding.risk_selection is not self.risk_selection
                or binding.clock is not self.bundle._clock  # noqa: SLF001 - same invocation
                or binding.identity_links is not self.graph.links
                or binding.identity_storages is not self.graph.storages
                or validator.__self__ is not self
                or validator.__func__ is not _NativePaperConfiguration.__dict__["validate"]
            ):
                raise PaperConfigurationUnavailable("native configuration binding fields changed")
        risk = _RISK_SELECTION_NATIVE(self.settings, self.rows, self.book)
        if not _SAME_RISK_SELECTION_NATIVE(risk, self.risk_selection):
            raise PaperConfigurationUnavailable("native selected risk model changed")
        selected = _fee_selection(self.settings, self.rows, self.book)
        pairs = (
            (selected.maker_rate, self.selection.maker_rate),
            (selected.taker_rate, self.selection.taker_rate),
            (selected.maker_origin.default_value, self.selection.maker_origin.default_value),
            (selected.taker_origin.default_value, self.selection.taker_origin.default_value),
        )
        if selected != self.selection or any(a.as_tuple() != b.as_tuple() for a, b in pairs):
            raise PaperConfigurationUnavailable("native selected configured model changed")

    @_hold_guard_operation
    def _guard_binding_record(self) -> _NativePaperGuardLoad:
        check = _original_native_functions
        validate_configuration = _NATIVE_COMPOSITION.validate
        build_profile = _BUILD_GUARD_PROFILE_NATIVE
        validate_guard = _NATIVE_GUARD_COMPOSITION.validate
        if self._guard_binding is not None or self._guard_profile is not None:
            raise PaperGuardUnavailable("native guard binding is one-shot")
        configuration_load = self._binding
        if configuration_load is None or self.bundle is None or self.graph is None:
            raise PaperGuardUnavailable("native guard needs its original configuration")
        validate_configuration(self, configuration_load)
        root = self.bundle.repository._capture_root()  # noqa: SLF001 - original owned genesis
        virtual = root.books[self.book].virtual
        if (
            type(virtual) is not _OwnedVirtual
            or virtual.receipt is not self.genesis
            or root.head != virtual.receipt.after.audit_head
            or root.books[self.book].revision != virtual.receipt.after.revision
        ):
            raise PaperGuardUnavailable("native guard genesis association changed")
        configuration = virtual.config
        activation = None
        profile = None
        clock = self.bundle._clock  # noqa: SLF001 - original native clock
        if type(clock) is SystemClock:
            if (
                type(configuration) is not _ConfigActive
                or configuration.registration is not configuration_load
            ):
                raise PaperGuardUnavailable("native guard needs its private active configuration")
            activation = configuration.activation
            profile = build_profile(self.risk_selection, self.book, clock)
            check()
            validate_configuration(self, configuration_load)
            check()
            if self.bundle.repository._capture_root() is not root:  # noqa: SLF001 - same initial predecessor
                raise PaperGuardUnavailable("native guard profile predecessor changed")
        elif (
            type(configuration) is not _ConfigUnavailable
            or configuration.registration is not configuration_load
            or configuration.reason
            is not _paper_domain_module.PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
        ):
            raise PaperGuardUnavailable(
                "unsupported guard clock needs original unavailable configuration"
            )
        self._guard_profile = profile
        guard = _native_storage(self)
        methods = ("_guard_binding_record", "validate_guard")
        if any(name in guard.storage for name in methods):
            raise PaperGuardUnavailable("native guard method shadowed")
        links = (
            *self.graph.links,
            _NativeIdentityLink(storage=guard.storage, name="_guard_profile", expected=profile),
            *tuple(
                _NativeIdentityLink(storage=guard.storage, name=name, expected=_NATIVE_ABSENT)
                for name in methods
            ),
            *tuple(
                _NativeIdentityLink(
                    storage=_NATIVE_GUARD_NAMESPACE,
                    name=name,
                    expected=_NATIVE_GUARD_NAMESPACE.get(name, _NATIVE_ABSENT),
                )
                for name in ("_guard_binding", "_guard_profile")
            ),
        )
        binding = _NativePaperGuardLoad(
            composition=_NATIVE_GUARD_COMPOSITION,
            producer=self,
            invocation=self.invocation,
            terminal=self.terminal,
            configuration_load=configuration_load,
            configuration_activation=activation,
            genesis=virtual.receipt,
            risk_selection=self.risk_selection,
            profile=profile,
            clock=clock,
            validate=self.validate_guard,
            identity_links=links,
            identity_storages=self.graph.storages,
        )
        self._guard_binding = binding
        validate_guard(self, binding)
        return binding

    @_hold_guard_operation
    def validate_guard(self, binding: _NativePaperGuardLoad | None = None) -> None:
        check = _original_native_functions
        validate_configuration = _NATIVE_COMPOSITION.validate
        validate_links = _VALIDATE_GUARD_LINKS_NATIVE
        configuration_load = self._binding
        if configuration_load is None or self.bundle is None or self.graph is None:
            raise PaperGuardUnavailable("native guard configuration is incomplete")
        validate_configuration(self, configuration_load)
        check()
        if binding is None:
            return
        if type(binding) is not _NativePaperGuardLoad or binding is not self._guard_binding:
            raise PaperGuardUnavailable("native guard binding is not original")
        validator = binding.validate
        if (
            type(validator) is not MethodType
            or binding.composition is not _NATIVE_GUARD_COMPOSITION
            or binding.producer is not self
            or binding.invocation is not self.invocation
            or binding.terminal is not self.terminal
            or binding.configuration_load is not configuration_load
            or binding.genesis is not self.genesis
            or binding.risk_selection is not self.risk_selection
            or binding.profile is not self._guard_profile
            or binding.clock is not self.bundle._clock  # noqa: SLF001 - original native clock
            or binding.identity_storages is not self.graph.storages
            or validator.__self__ is not self
            or validator.__func__ is not _NativePaperConfiguration.__dict__["validate_guard"]
        ):
            raise PaperGuardUnavailable("native guard binding fields changed")
        validate_links(self, binding)
        root = self.bundle.repository._capture_root()  # noqa: SLF001 - original private state
        virtual = root.books[self.book].virtual
        if (
            type(virtual) is not _OwnedVirtual
            or virtual.receipt is not self.genesis
            or root.head != virtual.receipt.after.audit_head
            or root.books[self.book].revision != virtual.receipt.after.revision
        ):
            raise PaperGuardUnavailable("native guard private genesis changed")
        configuration = virtual.config
        if type(binding.clock) is SystemClock:
            if (
                type(configuration) is not _ConfigActive
                or configuration.registration is not configuration_load
                or binding.configuration_activation is not configuration.activation
                or type(binding.profile) is not PaperGuardProfile
            ):
                raise PaperGuardUnavailable("native guard private configuration changed")
        elif (
            type(configuration) is not _ConfigUnavailable
            or configuration.registration is not configuration_load
            or configuration.reason
            is not _paper_domain_module.PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
            or binding.configuration_activation is not None
            or binding.profile is not None
        ):
            raise PaperGuardUnavailable("native unsupported guard association changed")

    def finish(self) -> None:
        self.alive = False
        self.stage = "ENDED"


def _make_native_finalizer(
    kind: type[_NativePaperConfiguration], descriptor: object
) -> Callable[[_NativePaperConfiguration], Callable[[], None]]:
    """Hold the original native storage primitive before any runtime callback."""
    if type(descriptor) is not GetSetDescriptorType or descriptor.__objclass__ is not kind:
        raise TypeError("native finalizer requires the original source storage descriptor")

    def bind(source: _NativePaperConfiguration) -> Callable[[], None]:
        if type(source) is not kind:
            raise TypeError("native finalizer requires its exact original source")
        raw: object = descriptor.__get__(source, kind)
        if type(raw) is not dict:
            raise TypeError("native finalizer requires exact native source storage")
        storage: dict[str, object] = raw

        def finish() -> None:
            if type(source) is not kind:
                raise TypeError("native finalizer source identity changed")
            storage["alive"] = False
            storage["stage"] = "ENDED"

        return finish

    return bind


_NATIVE_GUARD_NAMESPACE = _NativePaperConfiguration.__dict__


# Immutable trusted composition metadata; its identity belongs to this module.
_NATIVE_COMPOSITION = _make_native_composition(
    _NativePaperConfiguration, _NativePaperConfiguration.__dict__["validate"]
)


_NATIVE_GUARD_COMPOSITION = _make_native_guard_composition(
    _NativePaperConfiguration, _NativePaperConfiguration.__dict__["validate_guard"]
)
_BIND_GUARD_NATIVE = _NativePaperConfiguration._guard_binding_record  # noqa: SLF001 - original native operation


_FINISH_PAPER_NATIVE = _make_native_finalizer(
    _NativePaperConfiguration, _NativePaperConfiguration.__dict__["__dict__"]
)


_LOCAL_METHODS = tuple(
    (kind, name, kind.__dict__[name])
    for kind, names in (
        (_NativeClockGraph, ("__init__", "validate")),
        (
            _NativePaperConfiguration,
            (
                "__init__",
                "_build_bundle",
                "_materialize",
                "_bind_terminal",
                "_binding_record",
                "validate",
                "finish",
                "_guard_binding_record",
                "validate_guard",
            ),
        ),
    )
    for name in names
)
_LOCAL_DISPATCH = tuple(
    (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))
    for kind in (_NativeClockGraph, _NativePaperConfiguration)
    for name in (
        "__getattribute__",
        "__getattr__",
        "__setattr__",
        "__delattr__",
        "__new__",
        *(
            ("configuration_owner", "guard_owner", "__dict__")
            if kind is _NativeClockGraph
            else ("alive", "stage", "risk_selection", "_guard_binding", "_guard_profile")
        ),
    )
)
if TYPE_CHECKING:
    _LOCAL_FUNCTIONS: tuple[tuple[str, object], ...]

_LOCAL_FUNCTIONS = (
    ("_fixed_guard_owner", _fixed_guard_owner),
    ("_hold_guard_operation", _hold_guard_operation),
    ("_NATIVE_GUARD_COMPOSITION", _NATIVE_GUARD_COMPOSITION),
    ("_NATIVE_GUARD_NAMESPACE", _NATIVE_GUARD_NAMESPACE),
    ("_validate_guard_links", _validate_guard_links),
    ("_VALIDATE_GUARD_LINKS_NATIVE", _VALIDATE_GUARD_LINKS_NATIVE),
    ("_BIND_GUARD_NATIVE", _BIND_GUARD_NATIVE),
    ("_REGISTER_GUARD_NATIVE", _REGISTER_GUARD_NATIVE),
    ("_ACTIVATE_GUARD_NATIVE", _ACTIVATE_GUARD_NATIVE),
    ("_CAPTURE_GUARD_NATIVE", _CAPTURE_GUARD_NATIVE),
    ("_BUILD_GUARD_PROFILE_NATIVE", _BUILD_GUARD_PROFILE_NATIVE),
    ("_GUARD_DISPATCH_NATIVE", _GUARD_DISPATCH_NATIVE),
    ("_GUARD_RECORD_KINDS", _GUARD_RECORD_KINDS),
    ("_GUARD_ENUM_KINDS", _GUARD_ENUM_KINDS),
    ("_GUARD_METHOD_NAMES", _GUARD_METHOD_NAMES),
    ("PaperGuardOwner", PaperGuardOwner),
    ("PaperGuardProfile", PaperGuardProfile),
    ("PaperGuardView", PaperGuardView),
    ("PaperGuardAvailability", PaperGuardAvailability),
    ("PaperGuardInitialStatus", PaperGuardInitialStatus),
    ("PaperGuardUnavailable", PaperGuardUnavailable),
    ("_NativePaperGuardLoad", _NativePaperGuardLoad),
    ("_build_initial_profile", _build_initial_profile),
    ("_make_native_guard_composition", _make_native_guard_composition),
    ("_paper_guard_module", _paper_guard_module),
    ("_guard_wire_module", _guard_wire_module),
    ("_risk_ceilings_module", _risk_ceilings_module),
    ("_risk_inputs_module", _risk_inputs_module),
    ("_risk_records_module", _risk_records_module),
    ("_canonical_json_module", _canonical_json_module),
    ("_original_ordering_fields", _original_ordering_fields),
    ("_NATIVE_ORDERING_FIELDS", _NATIVE_ORDERING_FIELDS),
    ("LimitOrdering", LimitOrdering),
    ("MemberDescriptorType", MemberDescriptorType),
    ("_risk_keys_native", _risk_keys_native),
    ("_RISK_CONTROL_KEYS_NATIVE", _RISK_CONTROL_KEYS_NATIVE),
    ("_RISK_KEYS_NATIVE", _RISK_KEYS_NATIVE),
    ("_BASE_MODEL_DICT_NATIVE", _BASE_MODEL_DICT_NATIVE),
    ("_RISK_MODEL_FIELDS_NATIVE", _RISK_MODEL_FIELDS_NATIVE),
    ("_LIMITS_FROM_VALUES_NATIVE", _LIMITS_FROM_VALUES_NATIVE),
    ("_METHOD_FROM_VALUES_NATIVE", _METHOD_FROM_VALUES_NATIVE),
    ("_COPY_RISK_SELECTION_NATIVE", _COPY_RISK_SELECTION_NATIVE),
    ("_SAME_RISK_SELECTION_NATIVE", _SAME_RISK_SELECTION_NATIVE),
    ("_RISK_ROW_ORIGIN_NATIVE", _RISK_ROW_ORIGIN_NATIVE),
    ("_RISK_ORIGIN_NATIVE", _RISK_ORIGIN_NATIVE),
    ("_COPY_RISK_ORIGIN_NATIVE", _COPY_RISK_ORIGIN_NATIVE),
    ("_RISK_INTEGER_NATIVE", _RISK_INTEGER_NATIVE),
    ("_RISK_CONTROLS_NATIVE", _RISK_CONTROLS_NATIVE),
    ("_RISK_SELECTION_NATIVE", _RISK_SELECTION_NATIVE),
    ("_RISK_MODEL_STORAGE_NATIVE", _RISK_MODEL_STORAGE_NATIVE),
    ("_RISK_MODEL_GUARDS_NATIVE", _RISK_MODEL_GUARDS_NATIVE),
    ("_risk_row_origin", _risk_row_origin),
    ("_risk_origin", _risk_origin),
    ("_risk_integer", _risk_integer),
    ("_risk_controls", _risk_controls),
    ("_risk_selection", _risk_selection),
    ("_risk_model_storage", _risk_model_storage),
    ("_risk_model_guards", _risk_model_guards),
    ("_paper_domain_module", _paper_domain_module),
    ("_risk_limits_module", _risk_limits_module),
    ("RiskLimitSet", RiskLimitSet),
    ("RiskMethod", RiskMethod),
    ("FamilyLimits", FamilyLimits),
    ("_Limits", _Limits),
    ("ContractFamily", ContractFamily),
    ("LimitSetStatus", LimitSetStatus),
    ("PAPER_RISK_CONTROL_KEYS", PAPER_RISK_CONTROL_KEYS),
    ("PAPER_RISK_KEYS", PAPER_RISK_KEYS),
    ("PaperRiskSelection", PaperRiskSelection),
    ("PaperRiskControls", PaperRiskControls),
    ("PaperRiskKeyOrigin", PaperRiskKeyOrigin),
    ("PaperRiskRowOrigin", PaperRiskRowOrigin),
    ("copy_paper_risk_key_origin", copy_paper_risk_key_origin),
    ("copy_paper_risk_selection", copy_paper_risk_selection),
    ("same_paper_risk_selection", same_paper_risk_selection),
    ("RISK_GUARD_FACTS_MAX_AGE_MS", RISK_GUARD_FACTS_MAX_AGE_MS),
    ("RISK_GUARD_AUTHORITY_MARGIN_MS", RISK_GUARD_AUTHORITY_MARGIN_MS),
    ("RISK_GUARD_FENCE_MARGIN", RISK_GUARD_FENCE_MARGIN),
    ("DATA_MAX_AGE_DEPTH_SNAPSHOT_MS", DATA_MAX_AGE_DEPTH_SNAPSHOT_MS),
    ("DATA_MAX_AGE_INSTRUMENT_SPEC_MS", DATA_MAX_AGE_INSTRUMENT_SPEC_MS),
    ("RECON_ACCOUNT_MAX_AGE_MS", RECON_ACCOUNT_MAX_AGE_MS),
    ("EXEC_RISK_MAX_VERDICT_AGE_MS", EXEC_RISK_MAX_VERDICT_AGE_MS),
    ("EXEC_INTENT_TTL_S", EXEC_INTENT_TTL_S),
    ("_fixed_configuration_owner", _fixed_configuration_owner),
    ("_make_native_finalizer", _make_native_finalizer),
    ("_FINISH_PAPER_NATIVE", _FINISH_PAPER_NATIVE),
    ("_OWNER_DISPATCH_NATIVE", _OWNER_DISPATCH_NATIVE),
    ("_OwnerDispatch", _OwnerDispatch),
    ("_paper_config_module", _paper_config_module),
    ("_VALIDATE_GRAPH_NATIVE", _VALIDATE_GRAPH_NATIVE),
    ("_REGISTER_PAPER_NATIVE", _REGISTER_PAPER_NATIVE),
    ("_ACTIVATE_PAPER_NATIVE", _ACTIVATE_PAPER_NATIVE),
    ("PaperConfigurationOwner", PaperConfigurationOwner),
    ("_NATIVE_COMPOSITION", _NATIVE_COMPOSITION),
    ("_COPY_BOOTSTRAP_NATIVE", _COPY_BOOTSTRAP_NATIVE),
    ("_COPY_ROW_NATIVE", _COPY_ROW_NATIVE),
    ("_BUILD_SETTINGS_NATIVE", _BUILD_SETTINGS_NATIVE),
    ("copy_paper_fee_selection", copy_paper_fee_selection),
    ("PAPER_FEE_MAKER_RATE", PAPER_FEE_MAKER_RATE),
    ("PAPER_FEE_TAKER_RATE", PAPER_FEE_TAKER_RATE),
    ("BinanceClockBundle", BinanceClockBundle),
    ("SystemClock", SystemClock),
    ("Settings", Settings),
    ("ActorRef", ActorRef),
    ("ConfigRow", ConfigRow),
    ("KeyClass", KeyClass),
    ("ActorKind", ActorKind),
    ("parse_bootstrap", parse_bootstrap),
    ("_NativeClockGraph", _NativeClockGraph),
    ("_NativePaperConfiguration", _NativePaperConfiguration),
    ("_storage", _storage),
    ("_copy_bootstrap", _copy_bootstrap),
    ("_copy_row", _copy_row),
    ("_seed_config", _seed_config),
    ("build_settings", build_settings),
    ("production_read_settings", production_read_settings),
    ("_native_storage", _native_storage),
    ("_fee_origin", _fee_origin),
    ("_fee_selection", _fee_selection),
    ("_original_native_functions", _original_native_functions),
)


_PAPER_SEGMENT_ROOT = (
    _PAPER_SEGMENT_EARLY,
    tuple(
        (_PAPER_SEGMENT_EARLY[3], name, _PAPER_SEGMENT_EARLY[3][name])
        for name in (
            "_NATIVE_METHODS",
            "_NATIVE_DISPATCH",
            "_NATIVE_KEY_FIELDS",
            "_NATIVE_GLOBALS",
            "_LOCAL_METHODS",
            "_LOCAL_DISPATCH",
            "_original_ordering_fields",
            "_NATIVE_ORDERING_FIELDS",
            "LimitOrdering",
            "MemberDescriptorType",
        )
    ),
)
_LOCAL_FUNCTIONS += (
    ("_PAPER_SEGMENT_EARLY", _PAPER_SEGMENT_EARLY),
    ("_PAPER_SEGMENT_ROOT", _PAPER_SEGMENT_ROOT),
)


async def build_virtual_account_runtime(
    *,
    bootstrap: BootstrapConfig,
    rows: tuple[ConfigRow, ...],
    transport: HttpTransport,
    clock: Clock,
    budgets: Mapping[HostKind, WeightBudget],
    book: RiskBook,
    static_positions: tuple[VirtualStaticPosition, ...] = (),
) -> VirtualAccountRuntime:
    """Load full native settings, seed one book and retain configured-model custody.

    Static positions are native construction data validated by VirtualAccountConfig before
    bundle construction and genesis; the empty default keeps the original flat account.
    This retains one initial local guard profile, with no fee-tier,
    full RiskConfiguration or ENTRY claim.
    The borrowed transport/clock/budgets remain caller-owned on every failure.
    """
    if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise ValueError("native flat genesis supports PAPER and SIMULATION only")
    if type(rows) is not tuple:
        raise TypeError("original configuration rows must be a native tuple")
    if type(static_positions) is not tuple:
        raise TypeError("static positions must be a native tuple")
    register_native = _REGISTER_PAPER_NATIVE
    activate_native = _ACTIVATE_PAPER_NATIVE
    validate_native = _NATIVE_COMPOSITION.validate
    bind_finalizer = _FINISH_PAPER_NATIVE
    register_guard, activate_guard = _REGISTER_GUARD_NATIVE, _ACTIVATE_GUARD_NATIVE
    capture_guard, bind_guard = _CAPTURE_GUARD_NATIVE, _BIND_GUARD_NATIVE
    validate_guard = _NATIVE_GUARD_COMPOSITION.validate
    source = _NativePaperConfiguration(bootstrap, rows, book, static_positions)
    finish_native = bind_finalizer(source)
    try:
        await source._materialize(transport, clock, budgets)  # noqa: SLF001 - fixed native custody operation
        bundle, account, result, graph = source.bundle, source.account, source.result, source.graph
        if (
            bundle is None
            or account is None
            or result is None
            or graph is None
            or source.genesis is None
        ):
            raise PaperConfigurationUnavailable(
                "actual native configuration composition is incomplete"
            )
        owner = graph.configuration_owner
        if owner is not bundle.repository._paper_configurations[book]:  # noqa: SLF001 - same fixed owner
            raise PaperConfigurationUnavailable("native configuration owner association changed")
        binding = source._binding_record()  # noqa: SLF001 - actual native binding
        register_native(owner, binding)
        validate_native(source, binding)
        activated = activate_native(owner)
        validate_native(source, binding)
        if type(clock) is SystemClock and activated.status not in (
            PaperConfigInitialStatus.INSTALLED,
            PaperConfigInitialStatus.ORIGINAL_DUPLICATE,
        ):
            raise PaperConfigurationUnavailable("native configured model activation unavailable")
        guard_owner = graph.guard_owner
        if guard_owner is not bundle.repository._paper_guards[book]:  # noqa: SLF001 - same fixed owner
            raise PaperGuardUnavailable("native guard owner association changed")
        guard_binding = bind_guard(source)
        register_guard(guard_owner, guard_binding)
        validate_guard(source, guard_binding)
        guard_result = activate_guard(guard_owner)
        validate_guard(source, guard_binding)
        if type(clock) is SystemClock:
            root = bundle.repository._capture_root()  # noqa: SLF001 - actual owned guard state
            virtual = root.books[book].virtual
            if (
                type(virtual) is not _OwnedVirtual
                or type(virtual.guard) is not _GuardNativeGuardActive
                or virtual.guard.registration is not guard_binding
                or guard_result.status
                not in (
                    PaperGuardInitialStatus.INSTALLED,
                    PaperGuardInitialStatus.ORIGINAL_DUPLICATE,
                )
                or capture_guard(guard_owner).availability is not PaperGuardAvailability.ACTIVE
            ):
                raise PaperGuardUnavailable("native guard activation unavailable")
        return VirtualAccountRuntime(clock_bundle=bundle, account=account, genesis=result.receipt)
    finally:
        finish_native()


# ---------------------------------------------------------------------------------------------
# The risk composition root (task R11-C6; P4:1119, 476)
# ---------------------------------------------------------------------------------------------

RISK_ENGINE_VERSION: Final = "p4-r11"
"""The engine label of every verdict this composition gives (RiskVerdict.engine_version)."""
RISK_RELEASE_SOURCES: Final = (("trader_domain", "risk_*.py"), ("trader/risk", "*.py"))
"""Decision D8: the source files whose bytes name a release of the risk engine."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UnkeyedTerms:
    """The EvaluationPolicy terms that no Phase 4 key governs (task R11-C6).

    ``policy_terms_from_settings`` reads every Phase 4 key a decision uses. These terms have no
    Phase 4 key of their own: decision D13 (``unkeyed_terms_from_settings``) derives each from
    existing keys or names its code constant and owner, and a caller may still state them all.
    A None age is unknown and closes the gate that needs it (GatePolicy).

    ``max_price_age_ns`` is the age a mark, an index, a last price, a 24 h volume, a book top or
    a price impact may have (BookTerms; L0 also bounds the depth of its liquidity cap with it);
    ``stop_slippage_bps`` the stop slippage that ``risk.inv.slippage_k`` multiplies (P4:686);
    ``entry_slippage_bps`` the market-entry cap besides the family's ``max_slippage_bps`` of the
    ceiling view (L0 takes the smaller, P4:1732) and the price-impact budget; then the ages of
    the operating facts, of a native bracket table (a synthetic paper table needs none), of a
    TradFi schedule and of an integrity fact, and whether the integrity gate is active.
    """

    max_price_age_ns: int
    stop_slippage_bps: Decimal
    entry_slippage_bps: Decimal
    operating_max_age_ns: int | None
    bracket_max_age_ns: int | None
    schedule_max_age_ns: int | None
    integrity_enabled: bool
    integrity_max_age_ns: int | None

    def __post_init__(self) -> None:
        """Exact types; the ranges are checked where the terms are built (GatePolicy,
        BookTerms, EvaluationPolicy)."""
        age = (int, type(None))
        fields: tuple[tuple[object, tuple[type, ...]], ...] = (
            (self.max_price_age_ns, (int,)),
            (self.stop_slippage_bps, (Decimal,)),
            (self.entry_slippage_bps, (Decimal,)),
            (self.operating_max_age_ns, age),
            (self.bracket_max_age_ns, age),
            (self.schedule_max_age_ns, age),
            (self.integrity_enabled, (bool,)),
            (self.integrity_max_age_ns, age),
        )
        if not all(type(value) in kinds for value, kinds in fields):
            raise TypeError("unkeyed terms hold exact integers, Decimals and one Boolean")


D13_STOP_SLIPPAGE_BPS: Final = Decimal(20)
"""Decision D13: the stop slippage that ``risk.inv.slippage_k`` multiplies (P4:686), in bps of
the stop: 10^4 x the guard's slippage allowance a = 0.002 (P4 AMENDMENT 8 section 2, the
``CeilingView.slippage_allowance`` of the offline ceiling copy), so core's own loss per unit is
never below the guard's a x S. No key exists; owner: this root, until P5 measures stop fills."""
D13_ENTRY_SLIPPAGE_BPS: Final = Decimal(15)
"""Decision D13: the market-entry cap and the price-impact budget (L0 takes the smaller of it
and the view's family ``exec.entry.max_slippage_bps`` for the MARKET price, P4:1732): the
smallest family value of the offline ceiling copy (CRYPTO_PERPETUAL 15 bps). No core key exists;
owner: P5, which registers ``exec.entry.max_slippage_bps.<family>``. The price-impact budget
(risk_evaluate's impact cap, risk_verify) reads this term alone, not its min with the view: a
virtual guard reads only the offline copy today, so the two agree; once PAPER reads a mirrored
CeilingSource (P4:1689, SI9/P5), the term must follow the selected view per decision (handed to
SI9/P5)."""
D13_TIER_TABLE_MAX_AGE_MS: Final = 3_600_000
"""Decision D13: the longest age of a native bracket table: the safe box's fixed
INSTRUMENTS_MAX_AGE_S 3600 (si-design G7: a tier table older than 1 h is VIEW_STALE). No key
exists; owner: the safe box (SI). The bracket age is the shorter of it and
``data.max_age_ms.instrument_spec``, so a raised metadata age never admits a table the guard
calls stale (P4:1706, decide() at least as strict as the guard)."""
D13_INTEGRITY_ENABLED: Final = False
"""Decision D13: the market-integrity gate stays inactive (P4:1548, AMENDMENT 2: until the
Phase 3 integrity verdict exists, by a HUMAN-owned row whose default is inactive; that row is not
registered yet), so it reads no fact and needs no age; L0 notes it on every entry."""


def unkeyed_terms_from_settings(settings: Settings) -> UnkeyedTerms:
    """Decision D13: the unkeyed terms of ``settings``, each from existing keys (the shorter age
    where several fit) or from a named code constant:

    - ``max_price_age_ns``: min(``data.max_age_ms.mark``, ``data.max_age_ms.mark_rest``), the
      Phase 3 ages of a streamed and a REST mark (``data.max_age_ms.book_top`` is a silence
      floor, not an age);
    - ``stop_slippage_bps`` and ``entry_slippage_bps``: ``D13_STOP_SLIPPAGE_BPS`` and
      ``D13_ENTRY_SLIPPAGE_BPS``;
    - ``operating_max_age_ns``: min(``recon.account_max_age_ms``,
      ``risk.guard.facts_max_age_ms``): a venue's operating facts carry its reconciled account
      state and repeat the guard's own state facts (withdrawal permission, M3);
    - ``schedule_max_age_ns``: ``data.max_age_ms.instrument_spec``, the age of an instrument's
      other exchange metadata (the TradFi schedule, which Phase 3 reads every 30 minutes);
    - ``bracket_max_age_ns``: min(``data.max_age_ms.instrument_spec``,
      ``D13_TIER_TABLE_MAX_AGE_MS``), a native bracket table never older than the guard admits;
    - ``integrity_enabled`` ``D13_INTEGRITY_ENABLED`` with no ``integrity_max_age_ns``.

    Raises:
        TypeError: ``settings`` is not exact.
        PaperConfigurationUnavailable: an age key lost its original integer type.
    """
    if type(settings) is not Settings:
        raise TypeError("decision D13 reads exact Settings")
    integer = _RISK_INTEGER_NATIVE
    price = min(
        integer(settings, DATA_MAX_AGE_MARK_MS.name),
        integer(settings, DATA_MAX_AGE_MARK_REST_MS.name),
    )
    operating = min(
        integer(settings, RECON_ACCOUNT_MAX_AGE_MS.name),
        integer(settings, RISK_GUARD_FACTS_MAX_AGE_MS.name),
    )
    metadata = integer(settings, DATA_MAX_AGE_INSTRUMENT_SPEC_MS.name)
    return UnkeyedTerms(
        max_price_age_ns=price * 1_000_000,
        stop_slippage_bps=D13_STOP_SLIPPAGE_BPS,
        entry_slippage_bps=D13_ENTRY_SLIPPAGE_BPS,
        operating_max_age_ns=operating * 1_000_000,
        bracket_max_age_ns=min(metadata, D13_TIER_TABLE_MAX_AGE_MS) * 1_000_000,
        schedule_max_age_ns=metadata * 1_000_000,
        integrity_enabled=D13_INTEGRITY_ENABLED,
        integrity_max_age_ns=None,
    )


def policy_terms_from_settings(
    settings: Settings, *, unkeyed: UnkeyedTerms | None = None
) -> PolicyTerms:
    """The PolicyTerms of ``settings`` (task R11-C6).

    From the keys: the method constants ``risk.inv.*`` (RiskMethod.from_values), the funding
    intervals among them; ``exec.intent.ttl_s``, ``exec.risk.max_verdict_age_ms``,
    ``risk.guard.facts_max_age_ms``, ``risk.guard.authority_margin_ms``,
    ``risk.guard.fence_margin``, ``recon.account_max_age_ms`` and both ``data.max_age_ms.*``
    through the projection of the configured model's controls (``_risk_controls``), so the
    terms equal the controls a virtual book's commit checks (paper_config.py
    ``_check_risk_model``). ``unkeyed`` states the terms no Phase 4 key governs; None takes
    decision D13's (``unkeyed_terms_from_settings`` of the same settings).

    Fixed here: no stress move or cluster (the collector binds each entry's own from its Stage A
    graph); no further downward multiplier (amendment 2's event multiplier and D-08 have no
    producer; L0 applies the RK-41 brakes itself); the standard path, not the fast one; the
    CONTROLLED stage (read on LIVE only, which this root never builds); no fee observation age
    (a virtual book's fees are its configured model, P4:1334; LIVE fees are P5 H5-09's); no
    venue margin terms (Bybit and OKX only) and no canary.other_venues policy (SI28).

    Raises:
        TypeError: ``settings`` or ``unkeyed`` is not exact.
        ValueError: a method constant or a term lies outside its range.
        PaperConfigurationUnavailable: a control lost its original type.
    """
    if type(settings) is not Settings or (
        unkeyed is not None and type(unkeyed) is not UnkeyedTerms
    ):
        raise TypeError("policy terms need exact Settings and UnkeyedTerms")
    if unkeyed is None:
        unkeyed = unkeyed_terms_from_settings(settings)
    method = _METHOD_FROM_VALUES_NATIVE(settings.values)
    controls = _RISK_CONTROLS_NATIVE(settings)
    return PolicyTerms(
        method=method,
        book_terms=BookTerms(
            max_account_age_ns=controls.account_max_age_ns,
            max_price_age_ns=unkeyed.max_price_age_ns,
            stress_moves={},
            clusters=(),
        ),
        intent_ttl_ns=controls.intent_ttl_ns,
        verdict_max_age_ns=controls.execution_verdict_max_age_ns,
        max_guard_age_ns=controls.facts_max_age_ns,
        authority_margin_ns=controls.authority_margin_ns,
        stop_slippage_bps=unkeyed.stop_slippage_bps,
        entry_slippage_bps=unkeyed.entry_slippage_bps,
        funding_intervals=method.funding_intervals,
        live_stage=LiveStage.CONTROLLED,
        downward_multipliers=(),
        fence_margin=controls.fence_margin,
        fast=False,
        engine_version=RISK_ENGINE_VERSION,
        gate_policy=GatePolicy(
            instrument_max_age_ns=controls.instrument_max_age_ns,
            depth_snapshot_max_age_ns=controls.depth_snapshot_max_age_ns,
            operating_max_age_ns=unkeyed.operating_max_age_ns,
            fee_max_age_ns=None,
            bracket_max_age_ns=unkeyed.bracket_max_age_ns,
            schedule_max_age_ns=unkeyed.schedule_max_age_ns,
            integrity_enabled=unkeyed.integrity_enabled,
            integrity_max_age_ns=unkeyed.integrity_max_age_ns,
        ),
    )


def _offline_limits(settings: Settings) -> RiskLimitSet:
    """The core working limits: every ``risk.limits.*`` key through RiskLimitSet.from_values,
    USER_SET once any of them has a row (the configured model's own rule, ``_risk_selection``)."""
    status = (
        LimitSetStatus.USER_SET
        if any(settings.versions.get(name, 0) != 0 for name in LIMIT_KEYS)
        else LimitSetStatus.REGISTRY_DEFAULT
    )
    return _LIMITS_FROM_VALUES_NATIVE(settings.values, status=status)


def _configured_model(
    settings: Settings, runtime: VirtualAccountRuntime, terms: PolicyTerms, limits: RiskLimitSet
) -> PaperConfigurationOwner:
    """The runtime's ACTIVE configured model, refused unless it was loaded from these same
    settings: its starting equity (``paper.starting_equity_usd``), its fee rates
    (``paper.fee.*``), its hard limits and their status (the content hash leaves the status
    out), method constants and controls. A preview never mixes two configurations, and the
    commit of a virtual book checks the same operands against this model (paper_config.py
    ``_check_risk_model``)."""
    owner = runtime.configuration
    view = None if owner is None else owner.capture()
    selection = None if owner is None else owner.risk_selection()
    activation = None if view is None else view.activation
    if (
        owner is None
        or view is None
        or view.availability is not PaperConfigAvailability.ACTIVE
        or activation is None
        or selection is None
    ):
        raise PaperConfigurationUnavailable("the runtime has no active configured model")
    values, fees = settings.values, activation.payload.selection
    if (
        runtime.genesis.genesis.starting_equity_usd != values[PAPER_STARTING_EQUITY_USD.name]
        or fees.maker_rate != values[PAPER_FEE_MAKER_RATE.name]
        or fees.taker_rate != values[PAPER_FEE_TAKER_RATE.name]
        or selection.configured_limits.content_hash != limits.content_hash
        or selection.configured_limits.status is not limits.status
        or selection.method != terms.method
        or selection.controls != _RISK_CONTROLS_NATIVE(settings)
    ):
        raise ValueError("the runtime was built from other settings")
    return owner


def build_risk_engine(  # noqa: PLR0913 - the injected hub ports of one composition root
    settings: Settings,
    runtime: VirtualAccountRuntime,
    *,
    unkeyed: UnkeyedTerms | None = None,
    operating: OperatingReader,
    quotes: QuoteReader,
    funding: FundingReader,
    status: VenueStatusReader,
    candles: CandleReader,
    depth: DepthSource,
    sessions: SessionCalendar,
    instruments: InstrumentSource | None = None,
    integrity: IntegritySource | None = None,
    stage_a: Callable[[TradeIntent], NativeStageA] | None = None,
    leverage: LeverageBoundSource | None = None,
    outcomes: OutcomeReader | None = None,
    native_paper: NativePaperReader | None = None,
) -> RiskEngine:
    """The read-only RiskEngine of one virtual runtime, composed from ``settings`` (R11-C6).

    One production wiring of RiskEngine and the C5 RiskCollector over the runtime's own
    sources: its VirtualAccount (the account port), its PaperConfigurationOwner (the configured
    fees), its PaperGuardOwner (the book's virtual guard), the synthetic paper bracket tables,
    the owned native risk listings unless ``instruments`` is given, and its RepositoryClock (the
    decision moment). The book's leverage bound is ``PaperLeverageBound`` over that guard, those
    brackets and that clock unless ``leverage`` is given (gap G1). The policy terms and the core
    working limits come from ``settings``, the terms no key governs from decision D13 unless
    ``unkeyed`` is given, and the runtime must have been built from the same settings
    (``_configured_model``).

    Injected (R12 wires them): the Phase 3 hub's projections (quotes, funding, venue status,
    bars, depth, schedule, integrity), the global operating facts, Stage A and the trade
    outcomes. Binance is the one connected venue. The engine evaluates, reserves and commits in
    its memory repository and sends nothing; the root computes ``risk_release_sha256()`` once
    per build and passes it as the engine's ``release_sha256`` (decision D8), which every
    executable answer binds.

    ``native_paper`` (PAPER book only) is passed through unchanged to the collector's original
    native PAPER hook (one same-cut financial read, reservation-cut equality, native GR1 guard);
    None keeps the previous composition exactly. It grants no PAPER executable path.

    Raises:
        TypeError: ``settings`` or ``runtime`` is not exact, a port does not serve its slot, or
            a native PAPER reader is given for a book other than PAPER.
        ValueError: ``runtime`` was built from other settings, or a term lies out of range.
        PaperConfigurationUnavailable: the runtime has no active configured model.
    """
    if type(settings) is not Settings or type(runtime) is not VirtualAccountRuntime:
        raise TypeError("the risk engine composes exact Settings and a VirtualAccountRuntime")
    book, repository = runtime.genesis.book, runtime.clock_bundle.repository
    if native_paper is not None and book is not RiskBook.PAPER:
        raise TypeError("a native PAPER source composes only the PAPER book")
    terms = policy_terms_from_settings(settings, unkeyed=unkeyed)
    limits = _offline_limits(settings)
    fees = _configured_model(settings, runtime, terms, limits)
    owned = OwnedInstruments(repository.market_source()) if instruments is None else instruments
    guard, brackets, clock = runtime.guard, SyntheticBrackets(owned), RepositoryClock(repository)
    if leverage is None and guard is not None:
        leverage = PaperLeverageBound(book, guard=guard, brackets=brackets, clock=clock)
    venue = VenueSources(
        account=runtime.account,
        instruments=owned,
        brackets=brackets,
        fees=fees,
        candles=candles,
        depth=depth,
        sessions=sessions,
        quotes=quotes,
        funding=funding,
        status=status,
        integrity=integrity,
    )
    collector = RiskCollector(
        repository,
        venues={VenueId.BINANCE: venue},
        operating=operating,
        clock=clock,
        terms=terms,
        offline_limits=limits,
        guards=GuardSources(
            virtual=None if guard is None else {book: guard},
            virtual_leverage=None if leverage is None else {book: leverage},
        ),
        stage_a=stage_a,
        outcomes=outcomes,
        native_paper=native_paper,
    )
    return RiskEngine(repository, collector, release_sha256=risk_release_sha256())


def risk_release_sha256(source_root: Path | None = None) -> str:
    """Decision D8: the release identity of the risk engine for its stored decision contexts.

    The SHA-256 over the files ``trader_domain/risk_*.py`` and ``trader/risk/*.py`` under
    ``source_root`` (default: the source tree the running ``trader_domain`` and ``trader.risk``
    were imported from), sorted by their relative POSIX path. Each file enters as its path, its
    byte length and its exact bytes (nothing is normalized: the repository keeps LF on every
    platform), so an edited, renamed or moved file changes the identity and two framings never
    collide. It names the code; it is no producer or release authority (risk_replay.py).

    Raises:
        ValueError: the two packages come from different trees, or a source folder is empty.
        OSError: a source file cannot be read.
    """
    if source_root is None:
        root = Path(_domain_package.__file__).resolve().parent.parent
        if Path(_risk_package.__file__).resolve().parent != root / "trader" / "risk":
            raise ValueError("trader_domain and trader.risk come from different source trees")
    else:
        root = source_root
    files: list[tuple[str, Path]] = []
    for folder, pattern in RISK_RELEASE_SOURCES:
        found = [
            (path.relative_to(root).as_posix(), path) for path in (root / folder).glob(pattern)
        ]
        if not found:
            raise ValueError(f"no {pattern} source under {folder}")
        files.extend(found)
    digest = hashlib.sha256()
    for name, path in sorted(files):
        data = path.read_bytes()
        digest.update(name.encode("utf-8") + b"\0" + str(len(data)).encode("ascii") + b"\0")
        digest.update(data)
    return digest.hexdigest()
