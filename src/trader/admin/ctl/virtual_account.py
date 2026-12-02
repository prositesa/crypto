# ruff: noqa: SLF001 -- This composition owns the actual Clock, runtime and repository links.
"""Native configuration-created flat PAPER/SIMULATION account prerequisite.

The factory owns a real config load, one Binance bundle and one clock probe.
It neither creates transport credentials nor exposes a partially seeded result.
Borrowed transport and clock lifetime remain with the caller on every failure.

The risk composition root (task R11-C6) builds the read-only RiskEngine of such a runtime from
the settings: ``policy_terms_from_settings`` (with decision D13, ``unkeyed_terms_from_settings``,
for the terms no Phase 4 key governs), ``build_risk_engine`` (with the book's virtual leverage
bound, ``PaperLeverageBound``) and the release identity ``risk_release_sha256`` (decision D8).
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import (
    MappingProxyType,
)
from typing import Final, Literal, cast

from pydantic import BaseModel

import trader.config.keys as _keys_module
import trader.risk as _risk_package
import trader_domain as _domain_package
import trader_domain.paper_config as _paper_domain_module
import trader_domain.risk_limits as _risk_limits_module
from trader.adapters.base.transport import HttpTransport
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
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
from trader.config.registry import DefaultKind, Key
from trader.config.rows import ActorRef, ConfigRow
from trader.config.settings import Settings, build_settings
from trader.config.vocab import ActorKind, IpcKind, KeyClass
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
from trader.risk.paper_config import (
    PaperConfigInitialStatus,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
    _ConfigActive,
    _ConfigUnavailable,
    _NativePaperConfigLoad,
)
from trader.risk.paper_guard import (
    PaperGuardAvailability,
    PaperGuardInitialStatus,
    PaperGuardOwner,
    PaperGuardProfile,
    PaperGuardUnavailable,
    PaperGuardView,
    _build_initial_profile,
    _GuardActive,
    _NativePaperGuardLoad,
)
from trader.risk.paper_leverage import PaperLeverageBound
from trader.risk.virtual_account import (
    VirtualAccount,
    VirtualGenesisCommitted,
    VirtualGenesisReceipt,
    VirtualGenesisUnavailable,
    _OwnedVirtual,
)
from trader_domain.clock import Clock, SystemClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.paper_config import (
    PAPER_OP2_KEYS,
    PAPER_RISK_CONTROL_KEYS,
    PAPER_RISK_KEYS,
    PAPER_RISK_OP2_KEYS,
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
from trader_domain.risk_evaluate import GatePolicy
from trader_domain.risk_intent import LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import (
    LIMIT_KEYS,
    FamilyLimits,
    FastLimits,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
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
        *_keys_module.PHASE_10_RISK_KEYS,
    )
    names = tuple(key.name for key in supplied)
    if len(set(names)) != len(names) or set(names) != set(PAPER_RISK_OP2_KEYS):
        raise TypeError("native risk projection requires its exact declared key set")
    if tuple(key.name for key in _RISK_CONTROL_KEYS_NATIVE) != PAPER_RISK_CONTROL_KEYS:
        raise TypeError("native risk control key order differs from its domain contract")
    by_name = {key.name: key for key in supplied}
    return tuple(by_name[name] for name in PAPER_RISK_OP2_KEYS)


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
        partial_depth_max_age_ns=(
            integer(settings, _keys_module.DATA_MAX_AGE_PARTIAL_DEPTH_MS.name) * 1_000_000
            if _keys_module.DATA_MAX_AGE_PARTIAL_DEPTH_MS.name in settings.values
            else None
        ),
    )


def _fast_limits(settings: Settings) -> FastLimits | None:
    """Read a complete selected OP2 extension; legacy Settings retain explicit absence."""
    present = tuple(name for name in PAPER_OP2_KEYS if name in settings.values)
    if present and len(present) != len(PAPER_OP2_KEYS):
        raise PaperConfigurationUnavailable("native risk projection has incomplete OP2 keys")
    return FastLimits.from_values(settings.values) if present else None


def _risk_selection(
    settings: Settings, rows: tuple[ConfigRow, ...], book: RiskBook
) -> PaperRiskSelection:
    origin = _RISK_ORIGIN_NATIVE
    controls = _RISK_CONTROLS_NATIVE
    limits_factory, method_factory = _LIMITS_FROM_VALUES_NATIVE, _METHOD_FROM_VALUES_NATIVE
    copy_selection = _COPY_RISK_SELECTION_NATIVE
    if any(
        name not in settings.values or name not in settings.versions for name in PAPER_RISK_KEYS
    ):
        raise PaperConfigurationUnavailable("native risk projection requires every original key")
    fast_limits = _FAST_LIMITS_NATIVE(settings)
    selected_keys = PAPER_RISK_KEYS if fast_limits is None else PAPER_RISK_OP2_KEYS
    if any(name not in settings.versions for name in selected_keys):
        raise PaperConfigurationUnavailable("native risk projection requires original versions")
    origins = tuple(
        origin(key, settings, rows) for key in _RISK_KEYS_NATIVE if key.name in selected_keys
    )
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
            fast_limits=fast_limits,
        )
    )


_RISK_ROW_ORIGIN_NATIVE = _risk_row_origin
_RISK_ORIGIN_NATIVE = _risk_origin
_COPY_RISK_ORIGIN_NATIVE = copy_paper_risk_key_origin
_RISK_INTEGER_NATIVE = _risk_integer
_RISK_CONTROLS_NATIVE = _risk_controls
_FAST_LIMITS_NATIVE = _fast_limits
_RISK_SELECTION_NATIVE = _risk_selection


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


def _fixed_configuration_owner(
    bundle: BinanceClockBundle, book: RiskBook
) -> PaperConfigurationOwner:
    owner = bundle.repository._paper_configurations[book]
    if type(owner) is not PaperConfigurationOwner:
        raise PaperConfigurationUnavailable("native configuration owner was replaced")
    return owner


def _fixed_guard_owner(bundle: BinanceClockBundle, book: RiskBook) -> PaperGuardOwner:
    owner = bundle.repository._paper_guards[book]
    if type(owner) is not PaperGuardOwner:
        raise PaperGuardUnavailable("native guard owner was replaced")
    return owner


class _NativeClockGraph:
    """The initial composition's actual resource owners."""

    def __init__(
        self,
        bundle: BinanceClockBundle,
        clock: Clock,
        book: RiskBook,
        risk_selection: PaperRiskSelection,
    ) -> None:
        del risk_selection
        self.bundle, self.clock, self.book = (bundle, clock, book)
        self.configuration_owner = _fixed_configuration_owner(bundle, book)
        self.guard_owner = _fixed_guard_owner(bundle, book)
        self.validate()

    def validate(self) -> None:
        repository = self.bundle.repository
        owner = repository.clock_source()
        if (
            not self.bundle._ready
            or self.bundle._clock is not self.clock
            or owner._repository is not repository
            or (owner._clock is not self.clock)
            or (self.configuration_owner is not repository._paper_configurations[self.book])
            or (self.guard_owner is not repository._paper_guards[self.book])
        ):
            raise PaperConfigurationUnavailable("native configuration resource owner changed")


_VALIDATE_GRAPH_NATIVE = _NativeClockGraph.validate
_REGISTER_PAPER_NATIVE = PaperConfigurationOwner._register_native
_ACTIVATE_PAPER_NATIVE = PaperConfigurationOwner._activate_initial_native
_REGISTER_GUARD_NATIVE = PaperGuardOwner._register_native
_ACTIVATE_GUARD_NATIVE = PaperGuardOwner._activate_initial_native
_CAPTURE_GUARD_NATIVE = PaperGuardOwner.capture
_BUILD_GUARD_PROFILE_NATIVE = _build_initial_profile
_COPY_BOOTSTRAP_NATIVE = _copy_bootstrap
_COPY_ROW_NATIVE = _copy_row
_BUILD_SETTINGS_NATIVE = build_settings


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
        if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise ValueError("native configured model supports PAPER and SIMULATION only")
        if type(rows) is not tuple:
            raise TypeError("original configuration rows must be a native tuple")
        if type(static_positions) is not tuple:
            raise TypeError("static positions must be a native tuple")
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
        base = bundle.repository._capture_root()
        owned = base.books[self.book].virtual
        if type(owned) is not _OwnedVirtual:
            raise PaperConfigurationUnavailable("native genesis has no actual owned root")
        self.account, self.result, self.genesis = (account, result, owned.receipt)
        self.terminal = object()
        self.stage = "COMPLETE"
        self._bind_terminal()
        self.validate()

    def _bind_terminal(self) -> None:
        if self.graph is None or self.stage != "COMPLETE" or self.terminal is None:
            raise PaperConfigurationUnavailable("native configuration terminal is incomplete")

    def _binding_record(self) -> _NativePaperConfigLoad:
        if self._binding is not None:
            raise PaperConfigurationUnavailable("native configuration binding is one-shot")
        self.validate()
        bundle, graph = (self.bundle, self.graph)
        if bundle is None or graph is None:
            raise PaperConfigurationUnavailable("native configuration graph is incomplete")
        binding = _NativePaperConfigLoad(
            producer=self,
            invocation=self.invocation,
            terminal=self.terminal,
            loader_result=self.settings,
            genesis=self.genesis,
            selection=self.selection,
            risk_selection=self.risk_selection,
            clock=bundle._clock,
            validate=self.validate,
        )
        self._binding = binding
        self.validate(binding)
        return binding

    def validate(self, binding: _NativePaperConfigLoad | None = None) -> None:
        validate_graph = _VALIDATE_GRAPH_NATIVE
        if (
            not self.alive
            or self.stage != "COMPLETE"
            or self.graph is None
            or (type(self.graph) is not _NativeClockGraph)
            or (self.bundle is None)
            or (self.account is None)
            or (self.result is None)
            or (self.genesis is None)
            or (self.terminal is None)
        ):
            raise PaperConfigurationUnavailable(
                "native configuration invocation incomplete or ended"
            )
        validate_graph(self.graph)
        if binding is not None:
            if type(binding) is not _NativePaperConfigLoad or binding is not self._binding:
                raise PaperConfigurationUnavailable("native configuration binding is not original")
            if (
                binding.producer is not self
                or binding.invocation is not self.invocation
                or binding.terminal is not self.terminal
                or (binding.genesis is not self.genesis)
                or (binding.clock is not self.bundle._clock)
            ):
                raise PaperConfigurationUnavailable(
                    "native configuration owner association changed"
                )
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
        if selected != self.selection or any((a.as_tuple() != b.as_tuple() for a, b in pairs)):
            raise PaperConfigurationUnavailable("native selected configured model changed")

    def _guard_binding_record(self) -> _NativePaperGuardLoad:
        validate_configuration = _NativePaperConfiguration.validate
        build_profile = _BUILD_GUARD_PROFILE_NATIVE
        validate_guard = _NativePaperConfiguration.validate_guard
        if self._guard_binding is not None or self._guard_profile is not None:
            raise PaperGuardUnavailable("native guard binding is one-shot")
        configuration_load = self._binding
        if configuration_load is None or self.bundle is None or self.graph is None:
            raise PaperGuardUnavailable("native guard needs its original configuration")
        validate_configuration(self, configuration_load)
        root = self.bundle.repository._capture_root()
        virtual = root.books[self.book].virtual
        if (
            type(virtual) is not _OwnedVirtual
            or virtual.receipt is not self.genesis
            or root.head != virtual.receipt.after.audit_head
            or (root.books[self.book].revision != virtual.receipt.after.revision)
        ):
            raise PaperGuardUnavailable("native guard genesis association changed")
        configuration = virtual.config
        activation = None
        profile = None
        clock = self.bundle._clock
        if type(clock) is SystemClock:
            if (
                type(configuration) is not _ConfigActive
                or configuration.registration is not configuration_load
            ):
                raise PaperGuardUnavailable("native guard needs its private active configuration")
            activation = configuration.activation
            profile = build_profile(self.risk_selection, self.book, clock)
            validate_configuration(self, configuration_load)
            if self.bundle.repository._capture_root() is not root:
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
        binding = _NativePaperGuardLoad(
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
        )
        self._guard_binding = binding
        validate_guard(self, binding)
        return binding

    def validate_guard(self, binding: _NativePaperGuardLoad | None = None) -> None:
        validate_configuration = _NativePaperConfiguration.validate
        configuration_load = self._binding
        if configuration_load is None or self.bundle is None or self.graph is None:
            raise PaperGuardUnavailable("native guard configuration is incomplete")
        validate_configuration(self, configuration_load)
        if binding is None:
            return
        if type(binding) is not _NativePaperGuardLoad or binding is not self._guard_binding:
            raise PaperGuardUnavailable("native guard binding is not original")
        if (
            binding.producer is not self
            or binding.configuration_load is not configuration_load
            or binding.genesis is not self.genesis
            or (binding.clock is not self.bundle._clock)
        ):
            raise PaperGuardUnavailable("native guard owner association changed")
        root = self.bundle.repository._capture_root()
        virtual = root.books[self.book].virtual
        if (
            type(virtual) is not _OwnedVirtual
            or virtual.receipt is not self.genesis
            or root.head != virtual.receipt.after.audit_head
            or (root.books[self.book].revision != virtual.receipt.after.revision)
        ):
            raise PaperGuardUnavailable("native guard private genesis changed")
        configuration = virtual.config
        if type(binding.clock) is SystemClock:
            if (
                type(configuration) is not _ConfigActive
                or configuration.registration is not configuration_load
                or binding.configuration_activation is not configuration.activation
                or (type(binding.profile) is not PaperGuardProfile)
            ):
                raise PaperGuardUnavailable("native guard private configuration changed")
        elif (
            type(configuration) is not _ConfigUnavailable
            or configuration.registration is not configuration_load
            or configuration.reason
            is not _paper_domain_module.PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
            or (binding.configuration_activation is not None)
            or (binding.profile is not None)
        ):
            raise PaperGuardUnavailable("native unsupported guard association changed")

    def finish(self) -> None:
        self.alive = False
        self.stage = "ENDED"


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
    validate_native = _NativePaperConfiguration.validate
    register_guard, activate_guard = _REGISTER_GUARD_NATIVE, _ACTIVATE_GUARD_NATIVE
    capture_guard = _CAPTURE_GUARD_NATIVE
    validate_guard = _NativePaperConfiguration.validate_guard
    source = _NativePaperConfiguration(bootstrap, rows, book, static_positions)
    try:
        await source._materialize(transport, clock, budgets)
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
        if owner is not bundle.repository._paper_configurations[book]:
            raise PaperConfigurationUnavailable("native configuration owner association changed")
        binding = source._binding_record()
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
        if guard_owner is not bundle.repository._paper_guards[book]:
            raise PaperGuardUnavailable("native guard owner association changed")
        guard_binding = source._guard_binding_record()
        register_guard(guard_owner, guard_binding)
        validate_guard(source, guard_binding)
        guard_result = activate_guard(guard_owner)
        validate_guard(source, guard_binding)
        if type(clock) is SystemClock:
            root = bundle.repository._capture_root()
            virtual = root.books[book].virtual
            if (
                type(virtual) is not _OwnedVirtual
                or type(virtual.guard) is not _GuardActive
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
        source.finish()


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
        fast_limits=_FAST_LIMITS_NATIVE(settings),
        capture_used_risk=True,
        gate_policy=GatePolicy(
            instrument_max_age_ns=controls.instrument_max_age_ns,
            depth_snapshot_max_age_ns=controls.depth_snapshot_max_age_ns,
            partial_depth_max_age_ns=controls.partial_depth_max_age_ns,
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
        or selection.fast_limits != terms.fast_limits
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
