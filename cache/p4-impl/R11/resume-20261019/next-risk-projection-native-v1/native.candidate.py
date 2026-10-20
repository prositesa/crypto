"""Native configuration-created flat PAPER/SIMULATION account prerequisite.

The factory owns a real config load, one Binance bundle and one clock probe.
It neither creates transport credentials nor exposes a partially seeded result.
Borrowed transport and clock lifetime remain with the caller on every failure.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import FunctionType, GetSetDescriptorType, MappingProxyType, MethodType, ModuleType
from typing import Literal, cast

from pydantic import BaseModel

import trader.admin.ctl.clock_service as _clock_service_module
import trader.config.keys as _keys_module
import trader.config.settings as _settings_module
import trader.risk.paper_config as _paper_config_module
import trader_domain.paper_config as _paper_domain_module
import trader_domain.risk_limits as _risk_limits_module
import trader_domain.clock as _clock_module
import trader_domain.clock_plan as _clock_plan_module
from trader.adapters.base.transport import HttpTransport
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.market_real_wiring import production_read_settings
from trader.config.bootstrap import (
    BootstrapConfig,
    DashboardSection,
    IpcSection,
    PathsSection,
    ReleaseSection,
    parse_bootstrap,
)
from trader.config.keys import (
    DATA_MAX_AGE_DEPTH_SNAPSHOT_MS,
    DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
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
from trader.risk.memory_store import MemoryRiskRepository, OwnedClockController
from trader.risk.paper_config import (
    _NATIVE_ABSENT,
    _OWNER_DISPATCH_NATIVE,
    PaperConfigInitialStatus,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
    _make_native_composition,
    _NativeIdentityLink,
    _NativePaperConfigLoad,
    _NativeStorage,
    _OwnerDispatch,
)
from trader.risk.virtual_account import (
    VirtualAccount,
    VirtualGenesisCommitted,
    VirtualGenesisReceipt,
    VirtualGenesisUnavailable,
    _OwnedVirtual,
)
from trader_domain.clock import Clock, ClockOffsetEstimator, SystemClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.paper_config import (
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    PaperConfigView,
    PAPER_RISK_CONTROL_KEYS,
    PAPER_RISK_KEYS,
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
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import FamilyLimits, LimitSetStatus, RiskLimitSet, RiskMethod
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venues import VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualSeedOrigin,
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
    )
    lines: list[str] = []
    for name, kind in sections:
        section = raw[name]
        if not isinstance(section, BaseModel):
            raise TypeError("bootstrap sections must keep their native model types")
        fields = _storage(section, kind)
        lines.append(f"[{name}]")
        for field, value in fields.items():
            if name == "ipc":
                if type(value) is not IpcKind:
                    raise TypeError("original IPC kind must remain a native IpcKind")
                scalar: str | int = value.value
            elif name == "dashboard":
                if type(value) is not int:
                    raise TypeError("original dashboard port must remain a native integer")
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
    settings: Settings, rows: tuple[ConfigRow, ...], book: RiskBook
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
        VirtualAccountConfig(book=book, starting_equity_usd=capital, origin=origin)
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
    supplied = (*_keys_module.RISK_LIMIT_KEYS, *_keys_module.RISK_INV_KEYS, *_RISK_CONTROL_KEYS_NATIVE)
    names = tuple(key.name for key in supplied)
    if len(set(names)) != len(names) or set(names) != set(PAPER_RISK_KEYS):
        raise TypeError("native risk projection requires its exact declared key set")
    if tuple(key.name for key in _RISK_CONTROL_KEYS_NATIVE) != PAPER_RISK_CONTROL_KEYS:
        raise TypeError("native risk control key order differs from its domain contract")
    by_name = {key.name: key for key in supplied}
    return tuple(cast("Key[object]", by_name[name]) for name in PAPER_RISK_KEYS)


_RISK_KEYS_NATIVE = _risk_keys_native()
_BASE_MODEL_DICT_NATIVE = BaseModel.__dict__["__dict__"]
_RISK_MODEL_FIELDS_NATIVE = MappingProxyType(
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
_NATIVE_METHOD_NAMES = (
    (BaseModel, ("__init__", "__dict__", "model_validate", "__getattr__", "__setattr__", "__delattr__")),
    (
        RiskLimitSet,
        ("from_values", "to_values", "_one_entry_per_family", "_no_contradiction",
         "__pydantic_fields__", "__pydantic_validator__", "__pydantic_core_schema__",
         "__pydantic_decorators__"),
    ),
    (
        RiskMethod,
        ("from_values", "_lambda_of_the_half_life", "__pydantic_fields__",
         "__pydantic_validator__", "__pydantic_core_schema__", "__pydantic_decorators__"),
    ),
    (
        FamilyLimits,
        ("_known_family", "__pydantic_fields__", "__pydantic_validator__",
         "__pydantic_core_schema__", "__pydantic_decorators__"),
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
_NATIVE_DISPATCH = tuple(
    (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))
    for kind, _ in _NATIVE_METHOD_NAMES
    for name in ("__getattribute__", "__getattr__", "__setattr__", "__delattr__", "__new__")
)
_NATIVE_GLOBAL_NAMES = (
    (_paper_config_module.__dict__, ("_OWNER_DISPATCH_NATIVE", "_OwnerDispatch")),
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
    (_keys_module.__dict__, ("PAPER_FEE_MAKER_RATE", "PAPER_FEE_TAKER_RATE")),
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
        if globals().get(name, _NATIVE_ABSENT) is not expected:
            raise PaperConfigurationUnavailable("native configuration invocation changed")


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


class _NativeClockGraph:
    """Finite held identities; no public DTO creates this native call-chain."""

    def __init__(self, bundle: BinanceClockBundle, clock: Clock, book: RiskBook) -> None:
        if type(self) is not _NativeClockGraph or hasattr(self, "_started"):
            raise RuntimeError("native clock graph cannot be reinitialized")
        self._started = True
        _original_native_functions()
        if type(bundle) is not BinanceClockBundle:
            raise PaperConfigurationUnavailable("native clock bundle was replaced")
        owner = bundle.repository.clock_source()
        configuration_owner = _fixed_configuration_owner(bundle, book)
        self.configuration_owner = configuration_owner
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
        self.owner = owner
        self.links = tuple(links)
        self.storages = tuple(storages)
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
    _NativeClockGraph: ("configuration_owner",),
    PaperConfigurationOwner: (
        "_repository",
        "_book",
        "_shells",
        "_core_guards",
        "_control_guards",
        "_core_check",
        "_dispatch",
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
_COPY_BOOTSTRAP_NATIVE = _copy_bootstrap
_COPY_ROW_NATIVE = _copy_row
_BUILD_SETTINGS_NATIVE = build_settings


class _NativePaperConfiguration:
    """One original load and its own native bundle/probe/genesis invocation."""

    def __init__(
        self, bootstrap: BootstrapConfig, rows: tuple[ConfigRow, ...], book: RiskBook
    ) -> None:
        if type(self) is not _NativePaperConfiguration or hasattr(self, "invocation"):
            raise RuntimeError("native configured model invocation cannot be reinitialized")
        _original_native_functions()
        if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise ValueError("native configured model supports PAPER and SIMULATION only")
        if type(rows) is not tuple:
            raise TypeError("original configuration rows must be a native tuple")
        # This invocation exists BEFORE the actual copies and loader call. No
        # constructor or completion operation accepts Settings as authority.
        self.invocation = object()
        self.alive = True
        self.stage = "LOADING"
        copy_bootstrap, copy_row, actual_load = (
            _COPY_BOOTSTRAP_NATIVE,
            _COPY_ROW_NATIVE,
            _BUILD_SETTINGS_NATIVE,
        )
        copied_bootstrap = copy_bootstrap(bootstrap)
        copied_rows = tuple(copy_row(row) for row in rows)
        self.settings = actual_load(copied_bootstrap, copied_rows)
        self.rows = copied_rows
        self.book = book
        self.selection = _fee_selection(self.settings, copied_rows, book)
        self.bundle: BinanceClockBundle | None = None
        self.graph: _NativeClockGraph | None = None
        self.account: VirtualAccount | None = None
        self.result: VirtualGenesisCommitted | None = None
        self.genesis: VirtualGenesisReceipt | None = None
        self.terminal: object | None = None
        self._binding: _NativePaperConfigLoad | None = None
        self.stage = "LOADED"

    def _build_bundle(
        self, transport: HttpTransport, clock: Clock, budgets: Mapping[HostKind, WeightBudget]
    ) -> BinanceClockBundle:
        _original_native_functions()
        if not self.alive or self.stage != "LOADED" or self.bundle is not None:
            raise PaperConfigurationUnavailable("native configuration bundle stage is one-shot")
        self.stage = "BUILDING"
        config = _seed_config(self.settings, self.rows, self.book)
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
        self.graph = _NativeClockGraph(bundle, clock, self.book)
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
            "selection",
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
                or binding.clock is not self.bundle._clock  # noqa: SLF001 - same invocation
                or binding.identity_links is not self.graph.links
                or binding.identity_storages is not self.graph.storages
                or validator.__self__ is not self
                or validator.__func__ is not _NativePaperConfiguration.__dict__["validate"]
            ):
                raise PaperConfigurationUnavailable("native configuration binding fields changed")
        selected = _fee_selection(self.settings, self.rows, self.book)
        pairs = (
            (selected.maker_rate, self.selection.maker_rate),
            (selected.taker_rate, self.selection.taker_rate),
            (selected.maker_origin.default_value, self.selection.maker_origin.default_value),
            (selected.taker_origin.default_value, self.selection.taker_origin.default_value),
        )
        if selected != self.selection or any(a.as_tuple() != b.as_tuple() for a, b in pairs):
            raise PaperConfigurationUnavailable("native selected configured model changed")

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


# Immutable trusted composition metadata; its identity belongs to this module.
_NATIVE_COMPOSITION = _make_native_composition(
    _NativePaperConfiguration, _NativePaperConfiguration.__dict__["validate"]
)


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
        *(("configuration_owner", "__dict__") if kind is _NativeClockGraph else ("alive", "stage")),
    )
)
_LOCAL_FUNCTIONS = (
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


async def build_virtual_account_runtime(
    *,
    bootstrap: BootstrapConfig,
    rows: tuple[ConfigRow, ...],
    transport: HttpTransport,
    clock: Clock,
    budgets: Mapping[HostKind, WeightBudget],
    book: RiskBook,
) -> VirtualAccountRuntime:
    """Load full native settings, seed one book and retain configured-model custody.

    This makes no current fee-tier, full RiskConfiguration, guard or ENTRY claim.
    The borrowed transport/clock/budgets remain caller-owned on every failure.
    """
    if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise ValueError("native flat genesis supports PAPER and SIMULATION only")
    if type(rows) is not tuple:
        raise TypeError("original configuration rows must be a native tuple")
    register_native = _REGISTER_PAPER_NATIVE
    activate_native = _ACTIVATE_PAPER_NATIVE
    validate_native = _NATIVE_COMPOSITION.validate
    bind_finalizer = _FINISH_PAPER_NATIVE
    source = _NativePaperConfiguration(bootstrap, rows, book)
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
        return VirtualAccountRuntime(clock_bundle=bundle, account=account, genesis=result.receipt)
    finally:
        finish_native()
