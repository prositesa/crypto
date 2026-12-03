"""Compose original CRP3 closed-bar setup into the existing P1 crossing plan.

PLAN1706: channel/margin, V1 and raw CLV establish the setup. The resulting
native plan waits for CROSS_UP of that setup's high plus one actual price tick.
Nothing publishes a manufactured TRUE fact/guard, mints a registry identity,
constructs TradeIntent or replaces the original P4/plan evaluator.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from fractions import Fraction
from typing import Protocol

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    PositionDirection,
)
from trader_domain.learn_adapt import CellKey, ParamSpec, RuleVersion
from trader_domain.plan_eval import ClosedBar, Tri, TriggerParams, closed_bar_condition
from trader_domain.plan_records import RuleRequest
from trader_domain.plan_vocab import (
    NONE,
    RULE_PLAN_MAX_LIFE_MS,
    STATE_IS,
    STATE_IS_NOT,
    BarFrame,
    PlanAction,
    PlanOrigin,
    PlanSpec,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
)
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.rule_specs import (
    ARM_BARS,
    CLV_MIN,
    CRP3_LINEAGE,
    CRP3_LOOKBACKS,
    CRP3_TIMEFRAMES,
    K_F,
    M_V,
    Crp3RuleSpec,
    crp3_arm_bars_spec,
)
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venues import InstrumentKey

_TEMPLATE_MATH = Context(prec=2 * (DECIMAL_MAX_DIGITS + DECIMAL_MAX_EXPONENT))
"""Both bounded price operands fit exactly, including opposite exponent extremes."""


class StampedCandleReader(Protocol):
    """Read the actual original candle and its original availability, without cloning a DTO."""

    @property
    def candle(self) -> Candle: ...

    @property
    def available_ns(self) -> int: ...


class FilterSpecReader(Protocol):
    @property
    def tick_size(self) -> Decimal: ...


class FilterSnapshotReader(Protocol):
    @property
    def filters(self) -> FilterSpecReader: ...

    @property
    def available_ns(self) -> int: ...


class FilterLookupReader(Protocol):
    @property
    def snapshot(self) -> FilterSnapshotReader: ...


class Crp3Facts(Protocol):
    """Synchronous original point-in-time reads; no replay engine or Core state dependency."""

    def stamped_candles(
        self, key: InstrumentKey, kind: CandleKind, timeframe: Timeframe, count: int, until_ns: int
    ) -> Sequence[StampedCandleReader]: ...

    def filters(self, key: InstrumentKey) -> FilterLookupReader | None: ...


class Crp3Clock(Protocol):
    def now_utc_ns(self) -> int: ...


@dataclass(frozen=True, slots=True)
class Crp3Setup:
    definition_sha256: str
    key: InstrumentKey
    candle: Candle | None
    available_ns: int | None
    channel: Tri
    volume: Tri
    clv: Tri
    request: RuleRequest | None


def _definition(definition: CodeRuleDefinition, version: RuleVersion) -> dict[str, ParamSpec]:
    refs = (
        "objective_ref",
        "setup_ref",
        "universe_ref",
        "hypothesis_ref",
        "risk_plan_ref",
        "invalidation_ref",
    )
    if (
        definition.rule_version_id != version.rule_version_id
        or definition.lineage_id != version.lineage_id
        or definition.lineage_id != CRP3_LINEAGE
        or definition.side is not PositionDirection.LONG
        or definition.timeframe not in CRP3_TIMEFRAMES
        or definition.n_choices != CRP3_LOOKBACKS
        or definition.param_values != version.params
        or version.spec_hash
        != canonical_sha256(tuple(spec.model_dump() for spec in definition.param_specs))
        or any(getattr(definition, name) != getattr(version, name) for name in refs)
    ):
        raise ValueError("original CODE_RULE definition and selected version retain exact bindings")
    registrations = {spec.name: spec for spec in definition.param_specs}
    if not {K_F, M_V, CLV_MIN, ARM_BARS} <= registrations.keys():
        raise ValueError("CRP3 needs its actual registered k_f, m_v, clv_min and arm_bars")
    return registrations


def _regime(token: str) -> Predicate:
    return Predicate(
        kind=PredicateKind.REGIME_IS,
        symbol=NONE,
        source=PriceSource.NONE,
        tf=BarFrame.NONE,
        window_s=0,
        op=PredicateOp.IS,
        value=STATE_IS,
        unit=PredicateUnit.STATE,
        ref=token,
    )


def _cross(level: Decimal) -> Predicate:
    return Predicate(
        kind=PredicateKind.PRICE_CROSS,
        symbol=NONE,
        source=PriceSource.LAST,
        tf=BarFrame.NONE,
        window_s=0,
        op=PredicateOp.CROSS_UP,
        value=level,
        unit=PredicateUnit.PRICE,
        ref=NONE,
    )


def _btc_against() -> Predicate:
    return Predicate(
        kind=PredicateKind.BTC_SHOCK,
        symbol=NONE,
        source=PriceSource.NONE,
        tf=BarFrame.NONE,
        window_s=0,
        op=PredicateOp.IS,
        value=STATE_IS_NOT,
        unit=PredicateUnit.STATE,
        ref="SHOCK_DOWN",
    )


def compose_crp3_plan(  # noqa: PLR0913 -- Original registration, replay and Core identities are independent.
    definition: CodeRuleDefinition,
    version: RuleVersion,
    *,
    key: InstrumentKey,
    facts: Crp3Facts,
    clock: Crp3Clock,
    origin_id: str,
    cell: CellKey,
    family: str,
    cluster: str,
    valid_until_ms: int,
    params: TriggerParams,
    book: RiskBook = RiskBook.BACKTEST,
) -> Crp3Setup:
    """Return an actual setup's native request, or its incomplete/false observations.

    ``origin_id`` and the original exclusive authority/deadline are Core inputs.
    ``arm_bars`` must exist in the actual owner registration/version: no duration
    or parameter is supplied when that registration is still missing. Creation
    and activation use the original instant when setup operands became available.
    G1-G10 and the original regime publications still judge the later crossing;
    no eligible tier, quality, BTC state, authority or financial context is invented.
    """
    registrations = _definition(definition, version)
    values = {item.name: item.value for item in version.params}
    arm_bars = values[ARM_BARS]
    arm_spec = registrations[ARM_BARS]
    if (
        arm_spec != crp3_arm_bars_spec(frequency_proxy=arm_spec.frequency_proxy)
        or not arm_spec.contains(arm_bars)
        or arm_bars != int(arm_bars)
    ):
        raise ValueError("arm_bars retains its original registered integral value")
    if type(valid_until_ms) is not int or valid_until_ms < 0:
        raise ValueError("original expiry is a nonnegative exchange millisecond")
    now_ns = clock.now_utc_ns()
    stamped = facts.stamped_candles(
        key, CandleKind.TRADE, definition.timeframe, ATR_WINDOW_BARS + 1, now_ns
    )
    filters = facts.filters(key)
    if not stamped or filters is None or filters.snapshot.filters.tick_size is None:
        return Crp3Setup(
            definition.content_sha256(),
            key,
            None,
            None,
            Tri.UNKNOWN,
            Tri.UNKNOWN,
            Tri.UNKNOWN,
            None,
        )
    candle = stamped[-1].candle
    available_ns = max(filters.snapshot.available_ns, *(row.available_ns for row in stamped))
    created_ms = available_ns // NS_PER_MS
    until = min(
        valid_until_ms,
        created_ms + int(arm_bars) * definition.timeframe.milliseconds,
        created_ms + RULE_PLAN_MAX_LIFE_MS,
    )
    if candle.symbol != key.symbol or available_ns > now_ns or until <= now_ns // NS_PER_MS:
        return Crp3Setup(
            definition.content_sha256(),
            key,
            candle,
            available_ns,
            Tri.UNKNOWN,
            Tri.UNKNOWN,
            Tri.UNKNOWN,
            None,
        )
    tick = Decimal(filters.snapshot.filters.tick_size)
    # This is the original P1 template arithmetic, not an entry-fill or risk calculation.
    plan = PlanSpec(
        origin=PlanOrigin.RULE,
        lineage_id=definition.lineage_id,
        symbol=key.symbol,
        side=definition.side,
        action=PlanAction.ENTRY,
        authority=AuthorityKind.ARMING,
        created_at_ms=created_ms,
        activated_at_ms=created_ms,
        valid_until_ms=until,
        max_entries=1,
        arm=(),
        arm_window_s=0,
        trigger_all=(_cross(_TEMPLATE_MATH.add(candle.high, tick)), _btc_against()),
        trigger_any=(_regime("EXPANSION"), _regime("TREND_UP")),
        invalidation=(),
        rv=version.rule_version_id,
    )
    rule = Crp3RuleSpec(
        plan=plan,
        version=version,
        registration=registrations[K_F],
        timeframe=definition.timeframe,
        tick=tick,
    )
    bars = tuple(row.candle for row in stamped)
    channel = rule.evaluate_closed_bar(bars, candle.open_time_ms)
    clv = rule.evaluate_clv(bars, candle.open_time_ms, registration=registrations[CLV_MIN])
    volume = closed_bar_condition(
        rule.volume_predicate(registrations[M_V]),
        tuple(
            ClosedBar(
                bar.open_time_ms,
                bar.close_time_ms,
                Fraction(bar.quote_volume),
                Fraction(bar.taker_buy_quote_volume),
            )
            for bar in bars
        ),
        now_ns // NS_PER_MS,
        bar_grace_ms=params.bar_grace_ms,
    )
    request = (
        RuleRequest(
            origin_id=origin_id,
            book=book,
            plan=plan,
            version=version,
            registrations=definition.param_specs,
            cell=cell,
            family=family,
            cluster=cluster,
        )
        if channel is volume is clv is Tri.TRUE
        else None
    )
    return Crp3Setup(
        definition.content_sha256(), key, candle, available_ns, channel, volume, clv, request
    )
