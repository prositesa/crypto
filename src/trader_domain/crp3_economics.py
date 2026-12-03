"""Original LONG CRP3 protection and exit DATA from selected native rule inputs.

The caller supplies its actual entry-anchor policy, sizing and protection terms.
ATR uses the setup's original available prefix; management conditions use their
own current closed bars and original first-fill coordinate. No authority, intent,
FIRE, CLOSE dispatcher or financial admission is produced here.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader_domain.candles import CandleKind
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_vocab import Nanoseconds, Ref
from trader_domain.plan_eval import Tri
from trader_domain.risk_intent import ProtectionSpec, StopSpec
from trader_domain.risk_money import stop_fraction_toward_entry
from trader_domain.rule_specs import (
    ARM_BARS,
    EXIT_LOOKBACK,
    HOLD_MAX_BARS,
    K_F,
    STOP_ATR,
    Crp3RuleSpec,
    crp3_arm_bars_spec,
    crp3_hold_max_bars_spec,
    crp3_n_x_spec,
    crp3_s_atr_spec,
)
from trader_domain.scan_features import ATR_WINDOW_BARS, bar_primitives
from trader_domain.scan_vocab import BarState
from trader_domain.venues import InstrumentKey  # noqa: TC001 -- Runtime TypeAdapter resolves Crp3ExitObservation.key.

if TYPE_CHECKING:
    from trader_domain.crp3_plan import Crp3Setup
    from trader_domain.learn_adapt import ParamSpec
    from trader_domain.plan_records import RuleRequest
    from trader_domain.replay_facts import ReplayMarketFacts
    from trader_domain.replay_merge import ReplayClock
    from trader_domain.risk_intent import SizingSpec, TakeProfitSpec, TrailingSpec, WorkingType

_REFERENCE: TypeAdapter[str] = TypeAdapter(Ref)
_NANOSECONDS: TypeAdapter[int] = TypeAdapter(Nanoseconds)


class Crp3EconomicsUnavailableError(ValueError):
    """The original setup prefix cannot supply this economic or management operand."""


@dataclass(frozen=True, slots=True)
class Crp3ExitObservation:
    key: InstrumentKey
    policy_source_ref: str
    initial_fill_ref: str
    initial_fill_ns: int
    evaluated_at_ns: int
    evaluated_open_ms: int | None
    bar_available_ns: int | None
    channel: Tri
    time_reached: bool
    time_exit_ns: int


@dataclass(frozen=True, slots=True)
class Crp3ExitCondition:
    key: InstrumentKey
    policy_source_ref: str
    rule: Crp3RuleSpec
    n_x_registration: ParamSpec
    n_x: int
    hold_max_bars: int

    def observe(
        self,
        *,
        facts: ReplayMarketFacts,
        clock: ReplayClock,
        initial_fill_ref: str,
        initial_fill_ns: int,
    ) -> Crp3ExitObservation:
        """Project original channel DATA and the caller's fill-anchored time condition.

        The fill reference and time are original caller DATA, never inferred from
        a setup, job, first bar or clock origin. They anchor only timed expiry.
        The original management owner consumes the unchanged channel DATA and
        these lifecycle coordinates; no close is dispatched.
        """
        fill_ref = _REFERENCE.validate_python(initial_fill_ref)
        fill_ns = _NANOSECONDS.validate_python(initial_fill_ns)
        now_ns = clock.now_utc_ns()
        if fill_ns > now_ns:
            raise ValueError("the original initial fill is available at the replay clock")
        expiry_ns = _NANOSECONDS.validate_python(
            fill_ns + self.hold_max_bars * self.rule.timeframe.milliseconds * NS_PER_MS
        )
        rows = facts.stamped_candles(
            self.key, CandleKind.TRADE, self.rule.timeframe, self.n_x + 1, now_ns
        )
        evaluated_open_ms: int | None = None
        available_ns: int | None = None
        channel = Tri.UNKNOWN
        if rows:
            latest = rows[-1]
            evaluated_open_ms, available_ns = latest.candle.open_time_ms, latest.available_ns
            channel = self.rule.evaluate_channel_exit(
                tuple(row.candle for row in rows),
                evaluated_open_ms,
                registration=self.n_x_registration,
            )
        return Crp3ExitObservation(
            key=self.key,
            policy_source_ref=self.policy_source_ref,
            initial_fill_ref=fill_ref,
            initial_fill_ns=fill_ns,
            evaluated_at_ns=now_ns,
            evaluated_open_ms=evaluated_open_ms,
            bar_available_ns=available_ns,
            channel=channel,
            time_reached=now_ns >= expiry_ns,
            time_exit_ns=expiry_ns,
        )


@dataclass(frozen=True, slots=True)
class Crp3Economics:
    definition_sha256: str
    key: InstrumentKey
    setup_open_ms: int
    setup_available_ns: int
    policy_source_ref: str
    entry_anchor: Decimal
    tick: Decimal
    atr_ref: Fraction
    sizing: SizingSpec
    protection: ProtectionSpec
    arm_bars: int
    arm_until_ns: int
    exit_condition: Crp3ExitCondition

    def economic_fields(self) -> dict[str, object]:
        """Detached original economic operands; all other entry policy remains with Core."""
        return {
            "sizing": self.sizing.model_dump(mode="json"),
            "protection": self.protection.model_dump(mode="json"),
        }


def _selected(request: RuleRequest) -> tuple[dict[str, ParamSpec], dict[str, Decimal]]:
    registrations = {spec.name: spec for spec in request.registrations}
    values = {item.name: item.value for item in request.version.params}
    for name, factory in (
        (ARM_BARS, crp3_arm_bars_spec),
        (STOP_ATR, crp3_s_atr_spec),
        (EXIT_LOOKBACK, crp3_n_x_spec),
        (HOLD_MAX_BARS, crp3_hold_max_bars_spec),
    ):
        registration, value = registrations.get(name), values.get(name)
        if registration is None or value is None:
            raise ValueError("CRP3 economics needs every original selected economic parameter")
        if registration != factory(frequency_proxy=registration.frequency_proxy) or not (
            registration.contains(value)
        ):
            raise ValueError("CRP3 economics retains approved registrations and selected values")
    if K_F not in registrations:
        raise ValueError("CRP3 economics retains the original channel registration")
    return registrations, values


def build_crp3_economics(  # noqa: PLR0913 -- Original setup, as-of source and financial policy inputs are independent.
    setup: Crp3Setup,
    *,
    facts: ReplayMarketFacts,
    clock: ReplayClock,
    entry_anchor: Decimal,
    tick: Decimal,
    sizing: SizingSpec,
    stop_working_type: WorkingType,
    take_profits: tuple[TakeProfitSpec, ...],
    trailing: TrailingSpec | None,
    policy_source_ref: str,
) -> Crp3Economics:
    """Use the original setup ATR and Core's actual chosen initial entry-anchor policy.

    The anchor may come from a Core policy at FIRE; this function does not choose
    a FIRE, setup, historical entry or fill price for that policy. TP/trailing,
    working type and sizing are mandatory original caller inputs without defaults.
    """
    source_ref = _REFERENCE.validate_python(policy_source_ref)
    request, candle, available_ns = setup.request, setup.candle, setup.available_ns
    if request is None or candle is None or available_ns is None:
        raise Crp3EconomicsUnavailableError("CRP3 economics needs its original complete setup")
    if available_ns > clock.now_utc_ns():
        raise Crp3EconomicsUnavailableError("CRP3 original setup is not yet available")
    anchor = cast("object", entry_anchor)
    if not isinstance(anchor, Decimal) or not anchor.is_finite() or anchor <= 0:
        raise ValueError("CRP3 entry anchor is an explicit positive finite Decimal")
    registrations, values = _selected(request)
    rule = Crp3RuleSpec(
        plan=request.plan,
        version=request.version,
        registration=registrations[K_F],
        timeframe=candle.timeframe,
        tick=tick,
    )
    if setup.key.symbol != request.plan.symbol or candle.symbol != setup.key.symbol:
        raise ValueError("CRP3 setup and economic source retain the same original instrument")
    rows = facts.stamped_candles(
        setup.key, CandleKind.TRADE, rule.timeframe, ATR_WINDOW_BARS + 1, available_ns
    )
    if not rows or rows[-1].candle != candle:
        raise Crp3EconomicsUnavailableError(
            "CRP3 original setup bar is unavailable at its source cut"
        )
    primitives = bar_primitives(
        tuple(row.candle for row in rows), rule.timeframe, candle.open_time_ms, tick=tick
    )
    if (
        primitives.state is not BarState.OK
        or primitives.classes is None
        or primitives.classes.atr_ref <= 0
    ):
        raise Crp3EconomicsUnavailableError("CRP3 setup has no positive original ATR14 reference")
    atr = primitives.classes.atr_ref
    stop = stop_fraction_toward_entry(
        Fraction(entry_anchor) - Fraction(values[STOP_ATR]) * atr,
        side=PositionDirection.LONG,
        tick=tick,
    )
    if stop >= entry_anchor:
        raise ValueError("CRP3 LONG stop remains strictly below its original entry anchor")
    protection = ProtectionSpec(
        stop=StopSpec.model_validate(
            {"trigger_price": decimal_text(stop), "working_type": stop_working_type}
        ),
        take_profits=take_profits,
        trailing=trailing,
    )
    return Crp3Economics(
        definition_sha256=setup.definition_sha256,
        key=setup.key,
        setup_open_ms=candle.open_time_ms,
        setup_available_ns=available_ns,
        policy_source_ref=source_ref,
        entry_anchor=entry_anchor,
        tick=tick,
        atr_ref=atr,
        sizing=sizing,
        protection=protection,
        arm_bars=int(values[ARM_BARS]),
        arm_until_ns=_NANOSECONDS.validate_python(request.plan.valid_until_ms * NS_PER_MS),
        exit_condition=Crp3ExitCondition(
            key=setup.key,
            policy_source_ref=source_ref,
            rule=rule,
            n_x_registration=registrations[EXIT_LOOKBACK],
            n_x=int(values[EXIT_LOOKBACK]),
            hold_max_bars=int(values[HOLD_MAX_BARS]),
        ),
    )
