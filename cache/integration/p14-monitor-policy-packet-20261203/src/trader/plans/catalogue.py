"""Register the implemented CRP3 LONG clauses using original learning records.

This factory covers CRP3's numeric registrations and shared kappa plus
its existing discrete n choices. It is not the missing complete execution
catalogue. It creates no execution strategy ID, evidence, activation or financial
authority. Caller refs and regime/execution policies remain explicit originals.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from trader_domain.canonical_json import canonical_sha256
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import (
    STATE_FACTOR,
    AdaptationSet,
    CellBinding,
    ChampionBinding,
    ParamSpec,
    ParamValue,
    RuleState,
    RuleVersion,
)
from trader_domain.plan_params import KAPPA, kappa_spec
from trader_domain.rule_specs import (
    ARM_BARS,
    CLV_MIN,
    CRP3_LINEAGE,
    CRP3_LOOKBACKS,
    CRP3_TIMEFRAMES,
    EXIT_LOOKBACK,
    HOLD_MAX_BARS,
    K_F,
    LOOKBACK,
    M_V,
    STOP_ATR,
    crp3_arm_bars_spec,
    crp3_clv_min_spec,
    crp3_hold_max_bars_spec,
    crp3_k_f_spec,
    crp3_m_v_spec,
    crp3_n_x_spec,
    crp3_s_atr_spec,
)
from trader_domain.strategy_definition import CodeRuleDefinition, CodeSourcePin

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_domain.brain_pack import RegimeBucket
    from trader_domain.candles import Timeframe
    from trader_domain.learn_adapt import (
        CellKey,
        ExecBinding,
        SymbolThrottle,
        VersionResults,
    )
    from trader_domain.learn_vocab import ReasonCode


def crp3_registrations(*, frequency_proxy: Mapping[str, bool]) -> tuple[ParamSpec, ...]:
    """Each currently implemented numeric registration, in canonical name order.

    n is discrete and intentionally has no fabricated ParamSpec grid.
    """
    frequency_proxy = dict(frequency_proxy)
    names = {K_F, M_V, CLV_MIN, EXIT_LOOKBACK, ARM_BARS, STOP_ATR, HOLD_MAX_BARS, KAPPA}
    if set(frequency_proxy) != names:
        raise ValueError(
            "frequency facts must name exactly the eight approved numeric registrations"
        )
    result = (
        crp3_k_f_spec(frequency_proxy=frequency_proxy[K_F]),
        crp3_m_v_spec(frequency_proxy=frequency_proxy[M_V]),
        crp3_clv_min_spec(frequency_proxy=frequency_proxy[CLV_MIN]),
        crp3_n_x_spec(frequency_proxy=frequency_proxy[EXIT_LOOKBACK]),
        crp3_arm_bars_spec(frequency_proxy=frequency_proxy[ARM_BARS]),
        crp3_s_atr_spec(frequency_proxy=frequency_proxy[STOP_ATR]),
        crp3_hold_max_bars_spec(frequency_proxy=frequency_proxy[HOLD_MAX_BARS]),
        kappa_spec(frequency_proxy=frequency_proxy[KAPPA]),
    )
    return tuple(sorted(result, key=lambda item: item.name))


def crp3_catalogue_genesis(  # noqa: PLR0913 -- Original record provenance is explicit; no parallel metadata DTO.
    *,
    rule_version_id: str,
    version_label: str,
    release_id: str,
    parent_rule_version_id: str | None,
    change_class: Literal["MAJOR", "MINOR"],
    lookback: int,
    frequency_proxy: Mapping[str, bool],
    objective_ref: str,
    setup_ref: str,
    universe_ref: str,
    hypothesis_ref: str,
    risk_plan_ref: str,
    invalidation_ref: str,
    created_utc_ns: int,
    evidence_refs: tuple[str, ...],
    change_reason: ReasonCode,
    change_refs: tuple[str, ...],
    created_by_ref: str,
    results: VersionResults,
    risk_characteristics_ref: str | None,
    supported_regimes: tuple[RegimeBucket, ...],
    known_weakness_refs: tuple[str, ...],
    stage_record_refs: tuple[str, ...],
    adapt_set_id: str,
    parent_ads_id: str | None,
    regime_policy: Mapping[CellKey, Decimal],
    m_exec: tuple[ExecBinding, ...],
    symbol_throttles: tuple[SymbolThrottle, ...],
    brain_weights_ref: str,
    brain_calibration_ref: str,
    routing_ref: str,
    cost_model_version: str,
    change_ids: tuple[str, ...],
) -> tuple[tuple[RuleVersion, ...], tuple[ParamSpec, ...], AdaptationSet]:
    """Build registerable originals; the actual single Store writer publishes them.

    spec_hash is the canonical content hash of the returned numeric registrations.
    It is not a source-file checksum or an assertion that the complete strategy
    exists. n is an explicit approved code choice rather than a numeric grid.
    Every genesis cell is PROBATION by the approved P10 policy. Its m_regime is
    mandatory caller-supplied approved policy, never invented to satisfy a gate.
    """
    if type(lookback) is not int or lookback not in CRP3_LOOKBACKS:
        raise ValueError("n must be one of the original CRP3 discrete choices")
    policy = tuple(regime_policy.items())
    if not policy:
        raise ValueError("genesis needs actual explicit cell/regime policy")
    if any(key.lineage_id != CRP3_LINEAGE for key, _factor in policy):
        raise ValueError("this factory registers only the implemented CRP3 LONG lineage")
    specs = crp3_registrations(frequency_proxy=frequency_proxy)
    params = [ParamValue(name=spec.name, value=spec.default) for spec in specs]
    params.append(ParamValue(name=LOOKBACK, value=Decimal(lookback)))
    version = RuleVersion(
        rule_version_id=rule_version_id,
        version_label=version_label,
        release_id=release_id,
        lineage_id=CRP3_LINEAGE,
        parent_rule_version_id=parent_rule_version_id,
        change_class=change_class,
        params=tuple(sorted(params, key=lambda item: item.name)),
        spec_hash=canonical_sha256(tuple(spec.model_dump() for spec in specs)),
        objective_ref=objective_ref,
        setup_ref=setup_ref,
        universe_ref=universe_ref,
        hypothesis_ref=hypothesis_ref,
        risk_plan_ref=risk_plan_ref,
        invalidation_ref=invalidation_ref,
        created_utc_ns=created_utc_ns,
        evidence_refs=evidence_refs,
        change_reason=change_reason,
        change_refs=change_refs,
        created_by_ref=created_by_ref,
        results=results,
        risk_characteristics_ref=risk_characteristics_ref,
        supported_regimes=supported_regimes,
        known_weakness_refs=known_weakness_refs,
        stage_record_refs=stage_record_refs,
    )
    cells = tuple(
        CellBinding(
            cell=key,
            state=RuleState.PROBATION,
            m_state=STATE_FACTOR[RuleState.PROBATION],
            m_regime=factor,
        )
        for key, factor in sorted(policy, key=lambda item: item[0].ordering_key())
    )
    manifest = AdaptationSet(
        adapt_set_id=adapt_set_id,
        release_id=release_id,
        parent_ads_id=parent_ads_id,
        champions=(ChampionBinding(lineage_id=CRP3_LINEAGE, rule_version_id=rule_version_id),),
        challengers=(),
        cells=cells,
        m_exec=tuple(sorted(m_exec, key=lambda item: (item.family.value, item.tercile))),
        symbol_throttles=tuple(sorted(symbol_throttles, key=lambda item: item.symbol)),
        brain_weights_ref=brain_weights_ref,
        brain_calibration_ref=brain_calibration_ref,
        routing_ref=routing_ref,
        cost_model_version=cost_model_version,
        created_utc_ns=created_utc_ns,
        change_ids=change_ids,
    )
    return (version,), specs, manifest


def rule_definition(  # noqa: PLR0913 -- Registry metadata and original semantic coordinates are explicit.
    version: RuleVersion,
    registrations: tuple[ParamSpec, ...],
    *,
    strategy_id: str,
    major: int,
    minor: int,
    source_pins: tuple[CodeSourcePin, ...],
    n: int,
    timeframe: Timeframe,
    side: PositionDirection,
) -> CodeRuleDefinition:
    """Bind the actual implemented CRP3 LONG semantics; never mint an execution ID.

    The operation refs identify existing code suppliers, not a DSL or an execution
    template. Source pins come from the caller's real qualified source registry.
    The six policy refs are copied from this actual RuleVersion. Temporal plans,
    rv/release/created/results and version metadata do not enter content_bytes.
    """
    if strategy_id == version.rule_version_id:
        raise ValueError("a learning rule-version ID is not an execution strategy ID")
    if version.lineage_id != CRP3_LINEAGE or side is not PositionDirection.LONG:
        raise ValueError("only implemented CRP3 LONG has a code definition")
    if timeframe not in CRP3_TIMEFRAMES:
        raise ValueError("CRP3 code names only its actual 15m/1h/4h timeframes")
    if type(n) is not int or n not in CRP3_LOOKBACKS:
        raise ValueError("n must be an actual discrete CRP3 choice")
    ordered = tuple(sorted(registrations, key=lambda spec: spec.name))
    facts = {spec.name: spec.frequency_proxy for spec in ordered}
    if ordered != crp3_registrations(frequency_proxy=facts):
        raise ValueError("definition requires the approved actual numeric registrations")
    if version.spec_hash != canonical_sha256(tuple(spec.model_dump() for spec in ordered)):
        raise ValueError("actual rule version must bind these same registration records")
    values = {value.name: value.value for value in version.params}
    if values.get(LOOKBACK) != n:
        raise ValueError("categorical n must equal the actual rule version selection")
    operations = (
        "trader_domain.plan_params.bind_plan_params",
        "trader_domain.rule_specs.Crp3RuleSpec.evaluate_channel_exit",
        "trader_domain.rule_specs.Crp3RuleSpec.evaluate_closed_bar",
        "trader_domain.rule_specs.Crp3RuleSpec.evaluate_clv",
        "trader_domain.rule_specs.Crp3RuleSpec.volume_predicate",
    )
    return CodeRuleDefinition(
        strategy_id=strategy_id,
        major=major,
        minor=minor,
        rule_version_id=version.rule_version_id,
        change_class=version.change_class,
        kind="CODE_RULE",
        llm_agent=None,
        source_pins=tuple(sorted(source_pins, key=lambda pin: pin.path)),
        lineage_id=CRP3_LINEAGE,
        side=side,
        timeframe=timeframe,
        param_specs=ordered,
        param_values=version.params,
        n_choices=CRP3_LOOKBACKS,
        operation_refs=operations,
        objective_ref=version.objective_ref,
        setup_ref=version.setup_ref,
        universe_ref=version.universe_ref,
        hypothesis_ref=version.hypothesis_ref,
        risk_plan_ref=version.risk_plan_ref,
        invalidation_ref=version.invalidation_ref,
    )
