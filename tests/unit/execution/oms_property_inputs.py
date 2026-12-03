"""Source-bound fixed OP2 preconditions, with no runtime registry import.

Only ORIGINAL test fixture data are snapshotted here; no program default or
expected transition is defined. Hashes use the original native L0 functions.
The unchanged independent factory equality witness must pass before acceptance.
Only immutable input JSON strings are cached. Each example passes strict native
validators and the real IntentRecord constructor; no producer outcome is cached.
"""

from decimal import Decimal
from functools import lru_cache
from types import MappingProxyType

from tests.unit.execution import oms_algo_inputs as algo
from tests.unit.execution import oms_normal_inputs as normal
from trader_domain import exec_machine as m
from trader_domain import exec_machine as machine
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.guard_wire import AuthorityKind, GateEffect, GateEnvelope, GateOrigin, MarginMode
from trader_domain.outcomes import classify_read_outcome
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    IntentAction,
    IntentEffect,
    IntentKey,
    IntentOrigin,
    OrderKind,
    RiskBook,
    TimeInForce,
    WorkingType,
    trade_intent_id,
)
from trader_domain.risk_limits import DrawdownAction, LimitSetStatus, RiskLimitSet
from trader_domain.risk_records import content_hash
from trader_domain.risk_verdict import (
    ApprovalProvenance,
    ApprovedOrderIntent,
    LimitUse,
    RiskVerdict,
    SettingPrecondition,
    StopPlan,
    VerdictDecision,
)
from trader_domain.venue_models import OrderRequest, RespType, StpMode, Tif, VenueResult, VenueScope
from trader_domain.venues import venue_of

CREATED_UTC_NS = 1_791_619_200 * NS_PER_S
ENGINE_VERSION = "0.4.0"
ENTRY_PRICE = "82760.00"
STOP_PRICE = "81518.60"
HASH_A = content_hash("support a")
HASH_B = content_hash("support b")
# Fixed fixture data, not a second runtime source of defaults. It follows the registry's exact
# default texts (the limit-set content hash depends on them): P4 AMENDMENT 7 and
# RISK-LIMITS-USER-20261127 (PR239) set per-trade 0.10, ten open positions, leverage 50 globally
# and per family, daily 0.20, drawdown 0.25 with BLOCK_ONLY.
_P4_FIXTURE_LIMIT_VALUES = MappingProxyType(
    {
        "risk.limits.max_risk_per_trade_fraction": Decimal("0.10"),
        "risk.limits.initial_risk_fraction": Decimal("0.0025"),
        "risk.limits.probe_risk_fraction": Decimal("0.001"),
        "risk.limits.kelly_fraction": Decimal("0.25"),
        "risk.limits.vol_multiplier_floor": Decimal("0.25"),
        "risk.limits.max_position_notional_fraction": Decimal("0.25"),
        "risk.limits.max_underlying_notional_fraction": Decimal("0.25"),
        "risk.limits.max_gross_exposure_fraction": Decimal("1.5"),
        "risk.limits.max_net_exposure_fraction": Decimal("1.0"),
        "risk.limits.max_coin_collateral_fraction": Decimal("1.0"),
        "risk.limits.max_open_risk_fraction": Decimal("0.015"),
        "risk.limits.max_cluster_risk_fraction": Decimal("0.010"),
        "risk.limits.max_sector_risk_fraction": Decimal("0.0075"),
        "risk.limits.allowed_families": (
            ContractFamily.CRYPTO_PERPETUAL,
            ContractFamily.QUARTERLY_DELIVERY,
            ContractFamily.TRADIFI_PERPETUAL,
            ContractFamily.COIN_M_PERPETUAL,
            ContractFamily.COIN_M_DELIVERY,
        ),
        "risk.limits.max_open_positions": 10,
        "risk.limits.max_portfolio_cvar_fraction": Decimal("0.04"),
        "risk.limits.max_stress_loss_fraction": Decimal("0.12"),
        "risk.limits.max_position_stress_fraction": Decimal("0.03"),
        "risk.limits.max_margin_fraction": Decimal("0.60"),
        "risk.limits.family.crypto_perpetual.max_risk_fraction": Decimal("0.015"),
        "risk.limits.family.quarterly_delivery.max_risk_fraction": Decimal("0.005"),
        "risk.limits.family.tradifi_perpetual.max_risk_fraction": Decimal("0.0075"),
        "risk.limits.family.coin_m_perpetual.max_risk_fraction": Decimal("0.0075"),
        "risk.limits.family.coin_m_delivery.max_risk_fraction": Decimal("0.005"),
        "risk.limits.family.crypto_perpetual.max_leverage": 50,
        "risk.limits.family.quarterly_delivery.max_leverage": 50,
        "risk.limits.family.tradifi_perpetual.max_leverage": 50,
        "risk.limits.family.coin_m_perpetual.max_leverage": 50,
        "risk.limits.family.coin_m_delivery.max_leverage": 50,
        "risk.limits.family.crypto_perpetual.max_spread_bps": Decimal(15),
        "risk.limits.family.quarterly_delivery.max_spread_bps": Decimal(25),
        "risk.limits.family.tradifi_perpetual.max_spread_bps": Decimal(30),
        "risk.limits.family.coin_m_perpetual.max_spread_bps": Decimal(20),
        "risk.limits.family.coin_m_delivery.max_spread_bps": Decimal(20),
        "risk.limits.max_leverage": 50,
        "risk.limits.min_liq_buffer_ratio": Decimal("3.0"),
        "risk.limits.min_liq_sigma_multiple": Decimal("4.0"),
        "risk.limits.min_liq_distance_fraction": Decimal("0.08"),
        "risk.limits.allowed_margin_types": (MarginType.ISOLATED,),
        "risk.limits.daily_loss_fraction": Decimal("0.20"),
        "risk.limits.max_drawdown_fraction": Decimal("0.25"),
        "risk.limits.drawdown_breach_action": DrawdownAction.BLOCK_ONLY,
        "risk.limits.loss_velocity_fraction": Decimal("0.015"),
        "risk.limits.loss_velocity_window_s": 3600,
        "risk.limits.max_consecutive_losses": 10,
        "risk.limits.data_outage_trip_s": 1800,
        "risk.limits.data_outage_trip_episodes": 6,
        "risk.limits.ai_invalid_trip_count": 5,
        "risk.limits.ai_malformed_trip_count": 3,
        "risk.limits.engine_fault_trip_count": 20,
        "risk.limits.min_time_to_delivery_s": 172800,
        "risk.limits.tradfi_closed_session_entries": False,
        "risk.limits.tradfi_pre_close_cutoff_s": 1800,
        "risk.limits.controlled_live_capital_fraction": Decimal("0.10"),
        "risk.limits.min_quote_volume_24h": Decimal(5000000),
        "risk.limits.max_notional_share_of_volume_24h": Decimal("0.001"),
        "risk.limits.max_notional_share_of_depth": Decimal("0.10"),
        "risk.limits.new_listing_cooldown_hours": 72,
    }
)


def _intent_id() -> str:
    return trade_intent_id(
        IntentKey(
            strategy_version_id="brk_vol@v1.2#9f3a1c22",
            book=RiskBook.PAPER,
            venue=ContractVenue.USD_M,
            symbol="BTCUSDT",
            action=IntentAction.ENTER_LONG,
            trade_ref="NEW",
            target_ref="NONE",
            trigger_ref="opp_01JC0000000000000000000000",
            leg=0,
        )
    )


def _verdict() -> RiskVerdict:
    limits = RiskLimitSet.from_values(
        _P4_FIXTURE_LIMIT_VALUES, status=LimitSetStatus.REGISTRY_DEFAULT
    )
    fields = {
        "intent_id": _intent_id(),
        "book": RiskBook.PAPER,
        "venue": ContractVenue.USD_M,
        "effect": IntentEffect.RISK_INCREASING,
        "decision": VerdictDecision.APPROVED,
        "reason_codes": (),
        "binding_constraint": None,
        "approved_quantity": Decimal("0.030"),
        "approved_notional_usd": Decimal("2482.8"),
        "approved_notional_fraction": Decimal("0.24828"),
        "effective_leverage": 2,
        "margin_type": MarginType.ISOLATED,
        "margin_asset": "USDT",
        "max_loss_fraction": Decimal("0.0038"),
        "worst_case_loss_r": Decimal("1.02"),
        "risk_reward_net": None,
        "liq_price_estimate": Decimal("41793.8"),
        "liq_distance_fraction": Decimal("0.495"),
        "liq_required_fraction": Decimal("0.08"),
        "cvar_contribution_fraction": Decimal("0.004"),
        "utilization": (
            LimitUse.model_validate(
                {
                    "code": RiskCode.LIMIT_RISK_PER_TRADE,
                    "used": Decimal("0.0038"),
                    "limit": limits.max_risk_per_trade_fraction,
                    "headroom_after": limits.max_risk_per_trade_fraction - Decimal("0.0038"),
                },
                strict=True,
            ),
        ),
        "limit_set_hash": limits.content_hash,
        "limit_set_status": limits.status,
        "valid_until_utc_ns": CREATED_UTC_NS + 5 * NS_PER_S,
        "inputs_hash": HASH_A,
        "derived_hash": HASH_B,
        "engine_version": ENGINE_VERSION,
        "dry_run": False,
        "reservation_id": "rsv-1",
    }
    return RiskVerdict.model_validate(fields, strict=True)


def _approval_base() -> ApprovedOrderIntent:
    verdict = _verdict()
    fields = {
        "intent_id": verdict.intent_id,
        "verdict_hash": verdict.verdict_hash,
        "book": verdict.book,
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "side": Side.BUY,
        "quantity": verdict.approved_quantity,
        "quantity_step": Decimal("0.001"),
        "order_kind": OrderKind.LIMIT,
        "entry_price": Decimal(ENTRY_PRICE),
        "price_tick": Decimal("0.10"),
        "time_in_force": TimeInForce.IOC,
        "stop": StopPlan(
            order_type="STOP_MARKET",
            trigger_price=Decimal(STOP_PRICE),
            working_type=WorkingType.MARK_PRICE,
            close_position=True,
            quantity=None,
        ),
        "take_profits": (),
        "reduce_only": False,
        "target_leverage": verdict.effective_leverage,
        "target_margin_type": MarginType.ISOLATED,
        "margin_asset": "USDT",
        "preconditions": (SettingPrecondition.FLAT_FOR_MARGIN_TYPE_CHANGE,),
        "limit_set_hash": verdict.limit_set_hash,
        "inputs_hash": verdict.inputs_hash,
        "reservation_id": verdict.reservation_id,
        "valid_until_utc_ns": verdict.valid_until_utc_ns,
    }
    return ApprovedOrderIntent.model_validate(fields, strict=True).sealed()


def _approval() -> ApprovedOrderIntent:
    native = _approval_base()
    assert native.entry_price is not None
    provenance = ApprovalProvenance(
        origin=IntentOrigin.MANUAL,
        reference_symbol="BTC",
        authority_ref=None,
        authority_kind=None,
        declared_stop=native.stop.trigger_price,
        worst_entry_price=native.entry_price,
        ceiling_set_sha256="a" * 64,
        guard_snapshot_sha256="b" * 64,
        guard_facts_seq=7,
        mark_event_ms=123,
        bracket_sha256="c" * 64,
    )
    return ApprovedOrderIntent.model_validate(
        native.model_copy(update={"provenance": provenance}), strict=True
    ).sealed()


def _templates() -> tuple[machine.IntentRecord, machine.IntentDispatchEvidence]:
    native = _approval()
    verdict = _verdict()
    scope = VenueScope(book=native.book, venue_id=venue_of(native.venue), segment=native.venue)
    created = native.valid_until_utc_ns - 5000000000
    record = machine.IntentRecord(
        intent_id=native.intent_id,
        scope=scope,
        key=native.key,
        family=native.family,
        origin=GateOrigin.MANUAL,
        created_utc_ns=created,
        ttl_ns=60000000000,
        state=machine.IntentState.APPROVED,
        verdict=verdict,
        approval=native,
        dispatch_keys=(),
        request=None,
        protected_quantity=Decimal(0),
    )
    provenance = native.provenance
    assert provenance is not None
    envelope = GateEnvelope(
        origin=GateOrigin(provenance.origin.value),
        effect=GateEffect.RISK_INCREASING,
        reference_symbol=provenance.reference_symbol,
        authority_ref=provenance.authority_ref,
        authority_kind=None
        if provenance.authority_kind is None
        else AuthorityKind(provenance.authority_kind.value),
        declared_stop=provenance.declared_stop,
        worst_entry_price=provenance.worst_entry_price,
        target_leverage=native.target_leverage,
        margin_type=MarginMode(native.target_margin_type.value),
        ceiling_set_sha256=provenance.ceiling_set_sha256,
        guard_facts_sha256=provenance.guard_snapshot_sha256,
        facts_seq=provenance.guard_facts_seq,
        mark_event_ms=provenance.mark_event_ms,
        bracket_sha256=provenance.bracket_sha256,
    )
    dispatch_key = DispatchKey(native.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    request = OrderRequest(
        scope=scope,
        key=native.key,
        dispatch_key=dispatch_key,
        envelope=envelope,
        client_id=client_id(dispatch_key, ClientIdRole.MAN, BookLetter.PAPER, native.venue, 0),
        side=native.side,
        stp=StpMode.EXPIRE_TAKER,
        resp_type=RespType.RESULT,
        order_type=native.order_kind,
        quantity=native.quantity,
        price=native.entry_price,
        tif=Tif.IOC,
        good_till_date_ms=None,
        reduce_only=False,
    )
    evidence = machine.IntentDispatchEvidence(
        created + 1, created + 1, 5000000000, verdict, request
    )
    return (record, evidence)


@lru_cache(maxsize=1)
def _payloads() -> tuple[str, str, str]:
    record, evidence = _templates()
    assert record.approval is not None
    assert record.verdict is not None
    return (
        record.approval.model_dump_json(),
        record.verdict.model_dump_json(),
        evidence.request.model_dump_json(),
    )


def approved() -> machine.IntentRecord:
    approval_json, verdict_json, _ = _payloads()
    native = ApprovedOrderIntent.model_validate_json(approval_json, strict=True)
    verdict = RiskVerdict.model_validate_json(verdict_json, strict=True)
    return machine.IntentRecord(
        intent_id=native.intent_id,
        scope=VenueScope(book=native.book, venue_id=venue_of(native.venue), segment=native.venue),
        key=native.key,
        family=native.family,
        origin=GateOrigin.MANUAL,
        created_utc_ns=native.valid_until_utc_ns - 5_000_000_000,
        ttl_ns=60_000_000_000,
        state=machine.IntentState.APPROVED,
        verdict=verdict,
        approval=native,
        dispatch_keys=(),
        request=None,
        protected_quantity=Decimal(0),
    )


def tx(own: machine.IntentRecord, *, elapsed_ns: int = 1) -> machine.IntentDispatchEvidence:
    _, verdict_json, request_json = _payloads()
    return machine.IntentDispatchEvidence(
        own.created_utc_ns + elapsed_ns,
        own.created_utc_ns + elapsed_ns,
        5_000_000_000,
        RiskVerdict.model_validate_json(verdict_json, strict=True),
        OrderRequest.model_validate_json(request_json, strict=True),
    )


D = Decimal
NOW = 10_000
DEADLINE = 20_000


def trade(state: m.TradeState = m.TradeState.OPENING) -> m.TradeRecord:
    own = normal.order()
    return m.TradeRecord(
        trade_id="trd_" + "0" * 26,
        scope=own.scope,
        key=own.key,
        family=own.family,
        state=state,
        entry_client_id=own.client_id,
        entry_client_ids=(own.client_id,),
        entry_side=Side.BUY,
        reference_price=D(100),
        stop=StopPlan(
            order_type="STOP_MARKET",
            trigger_price=D(90),
            working_type=WorkingType.MARK_PRICE,
            close_position=True,
            quantity=None,
        ),
        filled_quantity=D(2),
        fill_ids=(),
        first_fill_mono_ns=NOW,
        protection_deadline_mono_ns=DEADLINE,
        protection_verified_mono_ns=None,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=None,
        slippage_bps=None,
        verification_latency_ns=None,
    )


def proof(
    own: m.TradeRecord, *, protected: bool = True, flat: bool = False, now: int = NOW + 1
) -> m.ProtectionEvidence:
    position = normal.position(
        own.scope,
        key=own.key,
        family=own.family,
        signed_quantity=D(0) if flat else D(2),
        mark_price=D(100),
        liquidation_price=D(80),
    )
    native = algo.observation(algo.record(), observed=now)
    assert native.result is not None
    assert native.result.snapshot is not None
    stop = native.result.snapshot
    rows = (stop,) if protected and not flat else ()
    accepted = classify_read_outcome(http_status=200)
    return m.ProtectionEvidence(
        m.ReadObservation(
            own.scope,
            own.key,
            own.family,
            own.entry_client_id,
            now,
            VenueResult(accepted, position),
        ),
        m.ReadObservation(
            own.scope, own.key, own.family, own.entry_client_id, now, VenueResult(accepted, ())
        ),
        m.ReadObservation(
            own.scope, own.key, own.family, own.entry_client_id, now, VenueResult(accepted, rows)
        ),
        position.signed_quantity,
        now - 1,
        now,
    )


def close_request(own: m.TradeRecord) -> OrderRequest:
    return OrderRequest(
        scope=own.scope,
        key=own.key,
        dispatch_key=DispatchKey("ti_" + "0" * 26, DispatchPurpose.EMERGENCY, 0, 0),
        envelope=None,
        client_id="clsL00" + "2" * 26,
        side=Side.SELL,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        order_type=OrderKind.MARKET,
        quantity=D(2),
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )
