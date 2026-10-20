"""Native configuration-created flat PAPER/SIMULATION account prerequisite.

The factory owns a real config load, one Binance bundle and one clock probe.
It neither creates transport credentials nor exposes a partially seeded result.
Borrowed transport and clock lifetime remain with the caller on every failure.
"""

import json
import trader.admin.ctl.clock_service as _clock_service_module
import trader.config.keys as _keys_module
import trader.config.settings as _settings_module
import trader_domain.clock as _clock_module
import trader_domain.clock_plan as _clock_plan_module
from types import GetSetDescriptorType, MappingProxyType
from typing import cast

from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.config.keys import PAPER_FEE_MAKER_RATE, PAPER_FEE_TAKER_RATE
from trader.config.registry import DefaultKind, Key
from trader.marketdata.clock_sync import RestTimeSource
from trader.marketdata.restmeter import MeteredRest
from trader.risk.memory_store import MemoryRiskRepository, OwnedClockController
from trader.risk.paper_config import (
    PaperConfigInitialStatus,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
    _NATIVE_ABSENT,
    _NativeIdentityLink,
    _NativePaperConfigLoad,
    _NativeStorage,
)
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.clock import ClockOffsetEstimator, SystemClock
from trader_domain.paper_config import (
    PaperConfigKeyOrigin,
    PaperConfigRowOrigin,
    PaperConfigView,
    PaperFeeSelection,
    copy_paper_fee_selection,
)
from trader_domain.venues import VenueId

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel

from trader.adapters.base.transport import HttpTransport
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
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
from trader.config.keys import PAPER_STARTING_EQUITY_USD
from trader.config.rows import ActorRef, ConfigRow
from trader.config.settings import Settings, build_settings
from trader.config.vocab import ActorKind, IpcKind, KeyClass
from trader.risk.virtual_account import (
    VirtualAccount,
    VirtualGenesisCommitted,
    VirtualGenesisReceipt,
    VirtualGenesisUnavailable,
)
from trader_domain.clock import Clock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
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


