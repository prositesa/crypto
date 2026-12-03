"""MV20 native PAPER profile DATA, loaded before immutable financial composition.

The original Core Writer/compiler owns configuration provenance. The original
bound public source owns listing filters and measured REST RTT. Neither a
profile nor this read-only loan is Risk, ACTIVE, GR1, a balance or entry authority.
Only funded Binance USD-M USDT is selected here; other wallets stay unfunded.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.virtual_account import _NativePaperConfiguration, _seed_config
from trader.config.keys import PAPER_FAULT_RATE, PAPER_QUEUE_AHEAD_FACTOR, PAPER_SEED
from trader.config.rows import ConfigRow
from trader.config.settings import Settings
from trader.marketdata.restmeter import MeteredRest
from trader.risk.inputs import OwnedInstruments
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store.audit_db import AuditLog
from trader.store.repos.configuration import NativeConfigurationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.paper_configuration import (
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
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment
from trader_domain.virtual_account import VirtualAccountConfig, copy_virtual_account_config

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


@dataclass(frozen=True, slots=True)
class _ProfileOrigin:
    store: ExecutionStoreRuntime
    compiled: _NativePaperConfiguration
    data: PaperBootstrapProfileData
    seed: VirtualAccountConfig


class NativePaperProfileInputs:
    """Closed original Core load; DATA usable before a PaperRepository exists."""

    def __init__(
        self, settings: Settings, store: ExecutionStoreRuntime, *, deadline_ns: int
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(deadline_ns) is not int
            or store.clock.monotonic_ns() >= deadline_ns
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_LOAD_REQUIRED")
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
            before = store.configuration_generation(writer)
            captured = NativeConfigurationRepository(owner).capture()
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
                store.configuration_generation(writer) != before
                or compiled.settings.values != settings.values
                or compiled.settings.versions != settings.versions
                or store.clock.monotonic_ns() >= deadline_ns
            ):
                raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_LOAD_CHANGED")
            seed = _seed_config(compiled.settings, compiled.rows, RiskBook.PAPER)
            held = compiled.settings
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
            return _ProfileOrigin(store, compiled, data, seed)

        self._origin = store.startup_call(capture)
        if store.clock.monotonic_ns() >= deadline_ns:
            self._closed = True
            raise PaperConfigurationUnavailable("PAPER_PROFILE_LOAD_OBSERVATION_EXPIRED")

    def check_current(self, *, deadline_ns: int) -> None:
        origin = self._origin
        if self._closed:
            raise PaperConfigurationUnavailable("PAPER_PROFILE_LOAD_LIFETIME_CHANGED")
        observed = origin.store.observe_configuration(
            origin.data.generation, deadline_ns=deadline_ns
        )
        if (
            self._closed  # type: ignore[redundant-expr]  # Another observer may close during the wait.
            or observed is None
            or observed != origin.data.generation
            or origin.store.clock.monotonic_ns() >= deadline_ns
        ):
            raise PaperConfigurationUnavailable("PAPER_PROFILE_GENERATION_UNAVAILABLE")

    def fee_selection(self, *, deadline_ns: int) -> PaperFeeSelection:
        self.check_current(deadline_ns=deadline_ns)
        return copy_paper_fee_selection(self._origin.compiled.selection)

    def queue_ahead_factor(self, *, deadline_ns: int) -> Decimal:
        """The original configured queue factor, without any calibration or permission claim."""
        self.check_current(deadline_ns=deadline_ns)
        return self._origin.compiled.settings.get(PAPER_QUEUE_AHEAD_FACTOR)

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
        if type(source) is not NativePaperConfiguration:
            raise PaperConfigurationUnavailable("PAPER_PROFILE_ORIGINAL_RUNTIME_LOAD_REQUIRED")
        data = source.bootstrap_profile_data(deadline_ns=deadline_ns)
        self.check_current(deadline_ns=deadline_ns)
        if data != self._origin.data:
            raise PaperConfigurationUnavailable("PAPER_PROFILE_RUNTIME_LOAD_CHANGED")

    def close(self) -> None:
        """Withdraw this DATA loan only; never close or reopen an owner's Store."""
        self._closed = True


def load_native_paper_profile_inputs(
    settings: Settings, store: ExecutionStoreRuntime, *, deadline_ns: int
) -> NativePaperProfileInputs:
    return NativePaperProfileInputs(settings, store, deadline_ns=deadline_ns)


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
    inputs.check_current(deadline_ns=deadline_ns)
    if type(market) is not BinanceMarketSource or type(key) is not InstrumentKey:
        raise PaperConfigurationUnavailable("PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED")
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
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED")
    hub = market._hub_required()  # noqa: SLF001 -- Bound native public source.
    controller = market._controller  # noqa: SLF001 -- Original fixed source/controller binding, not a supplied InstrumentSource.
    origin = inputs._origin  # noqa: SLF001 -- The loaded profile DATA.
    raw = market._bundle._raw_client  # noqa: SLF001 -- Public reads must stay keyless.
    if raw._signer is not None:  # noqa: SLF001 -- No signed client enters the profile path.
        raise PaperConfigurationUnavailable("PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED")
    rest = hub._rest  # noqa: SLF001 -- The actual metered REST producer.
    if (
        not market._ready  # noqa: SLF001
        or hub._clock is not origin.store.clock  # noqa: SLF001
        or type(rest) is not MeteredRest
        or rest._clock is not origin.store.clock  # noqa: SLF001
    ):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_FOREIGN_MARKET_OWNER")
    spec = OwnedInstruments(controller).instrument(key)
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
    if OwnedInstruments(controller).instrument(key) != spec:
        raise PaperConfigurationUnavailable("PAPER_PROFILE_INSTRUMENT_CHANGED")
    inputs.check_current(deadline_ns=deadline_ns)
    return profile
