"""Builders shared by the evidence-pack and output tests (brain plan task B2); not a test module.

Every value is SYNTHETIC and typed in here: a pack of BTCUSDT (mark 67000) and ETHUSDT (mark
2500) at a fixed exchange time, and one valid answer per output schema. Tests change one thing at
a time and look at what the parser says.
"""

import copy
import json
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Final

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, episode_id_of, request_id_of
from trader_domain.brain_pack import (
    PACK_TIMEFRAMES,
    BarSeries,
    BookSection,
    ClassCounts,
    EvidencePack,
    FundingSection,
    MarkSection,
    PackSession,
    QualitySection,
    RegimeBucket,
    SelfReview,
    SeriesStatus,
    SymbolFacts,
    SymbolStats,
    pack_sha256,
)
from trader_domain.brain_wire import BrainCallRequest, CallPurpose
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_quality import VerdictStatus

AS_OF_MS: Final = 1_792_000_800_000
"""A cycle boundary (exchange milliseconds): 2026-10-15 is not needed, only a fixed number."""
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
BAND: Final = Decimal("0.05")
FORECAST: Final = "brain.forecast.v1"
ADVISOR: Final = "brain.advisor.v1"
DECISION: Final = "brain.decision.v1"
CYCLE: Final = cycle_id_of(AS_OF_MS)

JsonObject = dict[str, Any]


def bar_series(timeframe: Timeframe, count: int, price: str = "100") -> BarSeries:
    """``count`` closed flat bars ending at the last bar boundary at or before ``AS_OF_MS``."""
    if count == 0:
        return BarSeries(
            timeframe=timeframe,
            status=SeriesStatus.INSUFFICIENT_DATA,
            first_open_ms=None,
            rows=(),
        )
    length = timeframe.milliseconds
    first = AS_OF_MS - AS_OF_MS % length - count * length
    value = Decimal(price)
    row = (value, value + 1, value - 1, value, Decimal("12.5"))
    return BarSeries(
        timeframe=timeframe, status=SeriesStatus.OK, first_open_ms=first, rows=(row,) * count
    )


def symbol_stats() -> SymbolStats:
    return SymbolStats(
        ret_1h=Decimal("0.001"),
        ret_4h=Decimal("-0.002"),
        ret_24h=Decimal("0.0125"),
        atr14_1h=Decimal("120.5"),
        sigma_1h=Decimal("0.004"),
        z24=Decimal("1.2"),
        vol_ratio=Decimal("1.1"),
        theta_1h=Decimal("0.00172"),
        theta_4h=Decimal("0.00344"),
        clim_1h=ClassCounts(up=200, flat=300, down=220),
        clim_4h=ClassCounts(up=50, flat=80, down=50),
    )


def symbol_facts(
    symbol: str = "BTCUSDT",
    mark: str = "67000",
    *,
    bars: int = 3,
    with_stats: bool = True,
    band: Decimal | None = BAND,
) -> SymbolFacts:
    """Facts of one USD-M perpetual whose book, index and bars sit at ``mark``."""
    value = Decimal(mark)
    tick = Decimal("0.1")
    return SymbolFacts(
        symbol=symbol,
        family=ContractFamily.CRYPTO_PERPETUAL,
        venue=ContractVenue.USD_M,
        session=PackSession.CONTINUOUS,
        book=BookSection(
            bid=value - tick,
            ask=value + tick,
            bid_qty=Decimal(3),
            ask_qty=Decimal("4.25"),
            spread_bps=Decimal("0.029850746"),
        ),
        mark=MarkSection(
            mark=value,
            index=value,
            band_low=None if band is None else value * (1 - band),
            band_high=None if band is None else value * (1 + band),
            tick_size=tick,
        ),
        funding=FundingSection(rate=Decimal("0.0001"), next_funding_ms=AS_OF_MS + 3_600_000),
        quality=QualitySection(verdict=VerdictStatus.PASS, reasons=()),
        bars=tuple(bar_series(timeframe, bars, mark) for timeframe in PACK_TIMEFRAMES),
        stats=symbol_stats() if with_stats else None,
        regime=RegimeBucket.UP_NORMAL if with_stats else None,
    )


def evidence_pack(
    *facts: SymbolFacts, self_review: SelfReview | None = None, as_of_ms: int = AS_OF_MS
) -> EvidencePack:
    """The default pack holds BTCUSDT (67000) and ETHUSDT (2500)."""
    symbols = facts or (symbol_facts(), symbol_facts("ETHUSDT", "2500"))
    return EvidencePack.seal(as_of_exch_ms=as_of_ms, symbols=symbols, self_review=self_review)


_SCHEMA_ROLE: Final = {FORECAST: Role.FORECASTER, ADVISOR: Role.BULL, DECISION: Role.FINAL}


def call_request(
    pack: EvidencePack, schema_id: str = FORECAST, role: Role | None = None
) -> BrainCallRequest:
    """A DECISION call of ``role`` (by default the schema's usual role) on ``pack``."""
    chosen = role if role is not None else _SCHEMA_ROLE[schema_id]
    scope = CYCLE if schema_id == FORECAST else episode_id_of(CYCLE, "BTCUSDT")
    return BrainCallRequest(
        request_id=request_id_of(scope, chosen, ProviderId.CLAUDE_CLI, 0),
        cycle_id=CYCLE,
        role=chosen,
        purpose=CallPurpose.DECISION,
        output_schema_id=schema_id,
        pack_sha256=pack_sha256(pack),
        pack_ref=pack.pack_ref,
        system_text="charter",
        user_text="pack",
        model_id="claude-sonnet-4-5",
        account_id=ACCOUNT,
        deadline_utc_ns=1,
    )


def forecast_row(symbol: str, entry: str, stop: str, take_profit: str) -> JsonObject:
    return {
        "symbol": symbol,
        "status": "FORECAST",
        "abstain_reason": "NONE",
        "h1": {"up_pct": 40, "flat_pct": 35, "down_pct": 25},
        "h4": {"up_pct": 45, "flat_pct": 25, "down_pct": 30},
        "regime_view": "UPTREND",
        "plan": {
            "side": "LONG",
            "order_kind": "LIMIT",
            "entry": entry,
            "stop": stop,
            "take_profit": take_profit,
            "timeframe": "1h",
            "max_hold_min": 240,
            "p_tp_first_pct": 55,
        },
        "confidence_pct": 60,
        "rationale": "Higher lows on 1h; volume above its mean.",
        "invalidation": {"price": stop, "condition": "a 1h close below the stop"},
        "data_used": [f"{symbol}.stats", f"{symbol}.bars1h"],
    }


def forecast_answer(pack: EvidencePack) -> JsonObject:
    """A valid forecast for the default pack: BTCUSDT and ETHUSDT, both LONG."""
    return {
        "schema_id": FORECAST,
        "pack_hash": pack.pack_ref,
        "forecasts": [
            forecast_row("BTCUSDT", "66900", "66000", "68500"),
            forecast_row("ETHUSDT", "2490", "2400", "2600"),
        ],
    }


def advisor_answer(pack: EvidencePack, role: str = "BULL") -> JsonObject:
    """A valid LONG advisor answer about BTCUSDT (mark 67000)."""
    return {
        "schema_id": ADVISOR,
        "pack_hash": pack.pack_ref,
        "role": role,
        "symbol": "BTCUSDT",
        "stance": "LONG",
        "thesis": "Trend and volume agree; the band is wide.",
        "supporting": [{"ref": "BTCUSDT.stats", "claim": "z24 is 1.2"}],
        "contradicting": [{"ref": "BTCUSDT.funding", "claim": "funding is positive"}],
        "invalidation": {"price": "66000", "condition": "a 1h close below 66000"},
        "target": "69000",
        "max_hold_min": 240,
        "p_scenario_pct": 55,
        "objection_level": "MINOR",
        "scenarios": ["VOL_EXPANSION", "FUNDING_FLIP"],
        "portfolio_effect": "NOT_APPLICABLE",
        "data_used": ["BTCUSDT.stats", "BTCUSDT.funding"],
    }


def trigger(kind: str, **fields: object) -> JsonObject:
    """A trigger of ``kind`` with every unused field at its neutral value."""
    neutral: JsonObject = {
        "kind": kind,
        "direction": "NONE",
        "level": "",
        "price_source": "NONE",
        "confirm": "NONE",
        "timeframe": "NONE",
        "ratio_min": "",
        "btc_state": "NONE",
        "funding_min": "",
        "funding_max": "",
        "start_min": 0,
        "end_min": 0,
    }
    neutral.update(fields)
    return neutral


PRICE_CROSS: Final = {
    "direction": "ABOVE",
    "level": "67100",
    "price_source": "LAST",
    "confirm": "CLOSE_5M",
}


def decision_answer(pack: EvidencePack) -> JsonObject:
    """A valid ENTER_LONG conditional plan for BTCUSDT (mark 67000)."""
    return {
        "schema_id": DECISION,
        "pack_hash": pack.pack_ref,
        "symbol": "BTCUSDT",
        "action": "ENTER_LONG",
        "no_trade_reason": "NONE",
        "entry": {
            "order_kind": "LIMIT",
            "price": "66900",
            "price_low": "66800",
            "price_high": "67000",
            "time_in_force": "GTC",
            "ttl_min": 30,
        },
        "stop": {"price": "66000", "working_type": "MARK_PRICE"},
        "take_profits": [
            {"price": "68000", "fraction_pct": 60},
            {"price": "69000", "fraction_pct": 40},
        ],
        "horizon": {"timeframe": "1h", "max_hold_min": 240},
        "probability_pct": 58,
        "h1": {"up_pct": 45, "flat_pct": 30, "down_pct": 25},
        "h4": {"up_pct": 48, "flat_pct": 22, "down_pct": 30},
        "confidence_pct": 55,
        "sizing": {"basis": "RISK_FRACTION", "value": "0.005"},
        "leverage_request": 3,
        "thesis": "A break above 67100 with volume continues the 1h trend.",
        "bull_case": "Trend, volume and a calm BTC.",
        "bear_case": "Funding is positive; a failed break returns to the range.",
        "rationale": "BULL and RISK agree; BEAR's objection is minor.",
        "invalidation": {"price": "66200", "condition": "a 1h close below 66200"},
        "key_risks": ["a news shock"],
        "reasons_not_to_trade": ["positive funding"],
        "decisive_factors": [{"ref": "BTCUSDT.stats", "why": "z24 1.2 with vol ratio 1.1"}],
        "advisors": {
            "followed_bull": True,
            "followed_bear": False,
            "followed_risk": True,
            "deviation_reason": "",
        },
        "self_critique": {
            "assumptions": ["the trend holds"],
            "contradicting_evidence": ["funding"],
            "what_makes_it_wrong": ["a close below 66200"],
            "overconfident": False,
            "reacting_to_recent_losses": False,
            "revenge_trade": False,
            "better_than_nothing": False,
            "why": "",
        },
        "stated_risk_reward": "1.8",
        "stated_ev_r": "0.21",
        "data_used": ["BTCUSDT.stats", "BTCUSDT.bars1h", "BTCUSDT.funding"],
        "triggers": [
            trigger("PRICE_CROSS", **PRICE_CROSS),
            trigger("VOLUME_RATIO", timeframe="5m", ratio_min="1.5"),
            trigger("BTC_STATE", btc_state="CALM"),
        ],
        "valid_for_min": 120,
    }


def no_trade_answer(pack: EvidencePack) -> JsonObject:
    """A valid NO_TRADE decision for BTCUSDT."""
    answer = decision_answer(pack)
    answer.update(
        action="NO_TRADE",
        no_trade_reason="NO_EDGE",
        entry={
            "order_kind": "NONE",
            "price": "",
            "price_low": "",
            "price_high": "",
            "time_in_force": "NONE",
            "ttl_min": 0,
        },
        stop={"price": "", "working_type": "NONE"},
        take_profits=[],
        sizing={"basis": "NONE", "value": ""},
        leverage_request=0,
        triggers=[],
        valid_for_min=0,
        stated_risk_reward="",
        stated_ev_r="",
    )
    return answer


def valid_answer(pack: EvidencePack, schema_id: str) -> JsonObject:
    """The valid answer of ``schema_id`` for ``pack``."""
    builders = {FORECAST: forecast_answer, ADVISOR: advisor_answer, DECISION: decision_answer}
    return builders[schema_id](pack)


def changed(answer: JsonObject, path: str, value: object) -> JsonObject:
    """A deep copy of ``answer`` with the value at ``path`` (``a.0.b``) replaced."""
    result = copy.deepcopy(answer)
    *parents, last = path.split(".")
    node: Any = result
    for part in parents:
        node = node[int(part)] if isinstance(node, list) else node[part]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value
    return result


def removed(answer: JsonObject, path: str) -> JsonObject:
    """A deep copy of ``answer`` without the key at ``path``."""
    result = copy.deepcopy(answer)
    *parents, last = path.split(".")
    node: Any = result
    for part in parents:
        node = node[int(part)] if isinstance(node, list) else node[part]
    del node[last]
    return result


def text(answer: JsonObject) -> str:
    """The answer as a CLI would send it."""
    return json.dumps(answer)


FREE_TEXT_PATHS: Final = {
    FORECAST: [
        "forecasts.0.rationale",
        "forecasts.0.invalidation.condition",
        "forecasts.1.rationale",
        "forecasts.1.invalidation.condition",
    ],
    ADVISOR: ["thesis", "supporting.0.claim", "contradicting.0.claim", "invalidation.condition"],
    DECISION: [
        "thesis",
        "bull_case",
        "bear_case",
        "rationale",
        "invalidation.condition",
        "key_risks",
        "reasons_not_to_trade",
        "decisive_factors.0.why",
        "advisors.deviation_reason",
        "self_critique.assumptions",
        "self_critique.contradicting_evidence",
        "self_critique.what_makes_it_wrong",
        "self_critique.why",
    ],
}
"""Every free-text place of the valid answers (a free-text list as a whole), pinned."""


def with_free_text(answer: JsonObject, schema_id: str, texts: Sequence[str]) -> JsonObject:
    """``answer`` with the free text at each of its ``FREE_TEXT_PATHS`` replaced, in order.

    A list place receives a one-item list (the text), a text place the text itself.
    """
    result = answer
    for path, value in zip(FREE_TEXT_PATHS[schema_id], texts, strict=True):
        current: Any = result
        for part in path.split("."):
            current = current[int(part)] if isinstance(current, list) else current[part]
        replacement: object = [value] if isinstance(current, list) else value
        result = changed(result, path, replacement)
    return result
