"""Builders shared by the risk engine tests (Phase 4): limits, method, intents, verdicts, market.

Every threshold comes from the registry defaults (``trader.config.keys.PHASE_4_KEYS``), the
instrument filters from the BTCUSDT record of ``tests/unit/domain/market_support.py`` and the market
data verdicts from ``tests/unit/domain/quality_support.py``: ``trader_domain`` holds no default,
so a test obtains them the way the composition root does, and no number of a limit is typed here.
The prices of the example intent (a BTCUSDT long at 82,760.00 with its stop at 81,518.60) are the
G15 case of the Phase 4 plan, inputs and not limits. Ids are fixed, well-formed ULIDs.
"""

import json
from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Final

from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import NOW, make_global, symbol_verdict
from trader.config.keys import PHASE_4_KEYS
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    decimal_text,
)
from trader_domain.exchange_models import MarginType, Side
from trader_domain.market_quality import GlobalVerdict, SymbolVerdict
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    IntentEffect,
    OrderKind,
    RiskBook,
    TimeInForce,
    TradeIntent,
    WorkingType,
)
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet, RiskMethod
from trader_domain.risk_records import content_hash
from trader_domain.risk_verdict import (
    ApprovedOrderIntent,
    LimitUse,
    RiskVerdict,
    SettingPrecondition,
    StopPlan,
    VerdictDecision,
)

REGISTRY_VALUES: Final = MappingProxyType(
    {key.name: key.default.value for key in PHASE_4_KEYS if key.default.kind.value == "VALUE"}
)
"""Every Phase 4 key with its registry default (what the composition root would hand in)."""
LIMIT_VALUES: Final = MappingProxyType(
    {name: value for name, value in REGISTRY_VALUES.items() if name.startswith("risk.limits.")}
)
METHOD_VALUES: Final = MappingProxyType(
    {name: value for name, value in REGISTRY_VALUES.items() if name.startswith("risk.inv.")}
)
PER_TRADE_KEY: Final = "risk.limits.max_risk_per_trade_fraction"

ULID_A: Final = "01JA0000000000000000000000"
ULID_B: Final = "01JB0000000000000000000000"
ULID_C: Final = "01JC0000000000000000000000"
STRATEGY_VERSION: Final = "brk_vol@v1.2#9f3a1c22"
"""The example strategy version id of GLOSSARY 2.13."""
DECISION_ID: Final = f"dec_{ULID_A}"
ARMING_ID: Final = f"arm_{ULID_B}"
OPPORTUNITY_ID: Final = f"opp_{ULID_C}"
TRADE_ID: Final = f"trd_{ULID_A}"
CLIENT_ORDER_ID: Final = f"ent-{ULID_B}"
CREATED_UTC_NS: Final = 1_791_619_200 * NS_PER_S
"""2026-10-10 08:00:00 UTC in nanoseconds."""
HASH_A: Final = content_hash("support a")
HASH_B: Final = content_hash("support b")
HASH_C: Final = content_hash("support c")
ENGINE_VERSION: Final = "0.4.0"
ENTRY_PRICE: Final = "82760.00"
STOP_PRICE: Final = "81518.60"


def make_limits(
    overrides: Mapping[str, object] | None = None,
    status: LimitSetStatus = LimitSetStatus.REGISTRY_DEFAULT,
) -> RiskLimitSet:
    """The limit set of the registry defaults, with values replaced by key name."""
    return RiskLimitSet.from_values({**LIMIT_VALUES, **(overrides or {})}, status=status)


def make_method(overrides: Mapping[str, object] | None = None) -> RiskMethod:
    """The method constants of the registry defaults, with values replaced by key name."""
    return RiskMethod.from_values({**METHOD_VALUES, **(overrides or {})})


def intent_document(**overrides: Any) -> dict[str, Any]:
    """A valid ENTER_LONG intent as a JSON object (decimal strings): a LIMIT long on the USD-M
    BTCUSDT (its own reference symbol) in PAPER under a brain plan, asking for the per-trade risk
    fraction of the registry."""
    document: dict[str, Any] = {
        "book": "PAPER",
        "origin": "AI",
        "strategy_version_id": STRATEGY_VERSION,
        "decision_id": DECISION_ID,
        "opportunity_id": OPPORTUNITY_ID,
        "venue": "USD_M",
        "symbol": "BTCUSDT",
        "reference_symbol": "BTCUSDT",
        "action": "ENTER_LONG",
        "trade_ref": "NEW",
        "target_ref": "NONE",
        "trigger_ref": OPPORTUNITY_ID,
        "leg": 0,
        "order_kind": "LIMIT",
        "entry_price": ENTRY_PRICE,
        "time_in_force": "GTC",
        "sizing": {"basis": "RISK_FRACTION", "value": decimal_text(_per_trade())},
        "reduce_fraction": None,
        "leverage_request": None,
        "margin_type_pref": None,
        "protection": {
            "stop": {"trigger_price": STOP_PRICE, "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
        "invalidation_price": "81000.00",
        "timeframe": "1h",
        "raw_confidence": "0.6",
        "risk_reward": "2.0",
        "expected_value_r": "0.3",
        "evidence_refs": [f"snp_{ULID_C}"],
        "authority_ref": DECISION_ID,
        "authority_kind": "PLAN",
        "authority_valid_until_utc_ns": CREATED_UTC_NS + 3600 * NS_PER_S,
        "authority_scope": {
            "symbols": ["BTCUSDT"],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": ["LONG"],
        },
        "created_utc_ns": CREATED_UTC_NS,
    }
    document.update(overrides)
    return document


def intent_json(**overrides: Any) -> str:
    """``intent_document`` as JSON text."""
    return json.dumps(intent_document(**overrides))


def make_intent(**overrides: Any) -> TradeIntent:
    """``intent_document`` validated as a ``TradeIntent``."""
    return TradeIntent.model_validate(intent_document(**overrides))


def _per_trade() -> Decimal:
    value = LIMIT_VALUES[PER_TRADE_KEY]
    assert isinstance(value, Decimal)
    return value


def verdict_fields(**overrides: Any) -> dict[str, Any]:
    """The fields of an APPROVED verdict on ``make_intent()`` in PAPER (Decimals, not text).

    The amounts are those of the plan's G15 case at the paper equity of 10,000 USD after the
    position notional cap (an illustration of the shape; task R9 computes the real ones)."""
    limits = make_limits()
    fields: dict[str, Any] = {
        "intent_id": make_intent().intent_id,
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
            LimitUse(
                code=RiskCode.LIMIT_RISK_PER_TRADE,
                used=Decimal("0.0038"),
                limit=_per_trade(),
                headroom_after=_per_trade() - Decimal("0.0038"),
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
    fields.update(overrides)
    return fields


def make_verdict(**overrides: Any) -> RiskVerdict:
    """``verdict_fields`` validated as a ``RiskVerdict``."""
    return RiskVerdict(**verdict_fields(**overrides))


def approval_fields(**overrides: Any) -> dict[str, Any]:
    """The fields of the approved order of ``make_verdict()``, on the filters of the BTCUSDT record
    of the market tests (tick 0.10, step 0.001), unsealed."""
    record: ContractRecord = make_record()
    verdict = make_verdict()
    fields: dict[str, Any] = {
        "intent_id": verdict.intent_id,
        "verdict_hash": verdict.verdict_hash,
        "book": verdict.book,
        "symbol": record.symbol,
        "venue": record.venue,
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "side": Side.BUY,
        "quantity": verdict.approved_quantity,
        "quantity_step": record.step_size,
        "order_kind": OrderKind.LIMIT,
        "entry_price": Decimal(ENTRY_PRICE),
        "price_tick": record.tick_size,
        "time_in_force": TimeInForce.GTC,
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
        "margin_asset": record.margin_asset,
        "preconditions": (SettingPrecondition.FLAT_FOR_MARGIN_TYPE_CHANGE,),
        "limit_set_hash": verdict.limit_set_hash,
        "inputs_hash": verdict.inputs_hash,
        "reservation_id": verdict.reservation_id,
        "valid_until_utc_ns": verdict.valid_until_utc_ns,
    }
    fields.update(overrides)
    return fields


def make_approval(**overrides: Any) -> ApprovedOrderIntent:
    """``approval_fields`` validated and sealed."""
    return ApprovedOrderIntent(**approval_fields(**overrides)).sealed()


def fresh_market(record: ContractRecord | None = None) -> tuple[GlobalVerdict, SymbolVerdict]:
    """A FRESH global verdict and a FRESH symbol verdict at ``NOW`` of the data-quality tests
    (the inputs a risk-increasing intent needs to see open; later tasks degrade them)."""
    global_verdict = make_global(now=NOW)
    return global_verdict, symbol_verdict(record, global_verdict=global_verdict, now=NOW)
