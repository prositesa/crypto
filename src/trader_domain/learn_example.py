"""Normalize original LE4 observations through the existing learning record kernels.

The caller supplies every capture fact and producer identity. This pure factory
does not establish a native close, capture missing facts or publish an event.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.learn_records import (
    ExactRatio,
    ExecutionRecord,
    TradeOutcome,
    TrainingExample,
    fill_vwap,
    shortfall,
)

if TYPE_CHECKING:
    from trader_domain.learn_records import (
        CauseCode,
        FrozenContext,
        FrozenPlan,
        LossClass,
        RoleBrainRecord,
        ShortfallInput,
        TradeIdentity,
        TradePath,
        TradeTiming,
    )
    from trader_domain.manage_vocab import ExitCategory


def normalize_training_example(  # noqa: PLR0913 -- Original captures, observations and producer references are mandatory distinct inputs.
    *,
    example_id: str,
    release_id: str,
    identity: TradeIdentity,
    timing: TradeTiming,
    context: FrozenContext,
    brains: tuple[RoleBrainRecord, ...],
    plan: FrozenPlan,
    shortfall_input: ShortfallInput,
    rejects: tuple[str, ...],
    latency_segment_refs: tuple[str, ...],
    protection_incident_refs: tuple[str, ...] | None,
    path: TradePath,
    exit_reason: ExitCategory,
    loss_class: LossClass | None,
    causes: tuple[CauseCode, ...],
    quality_flags: tuple[str, ...],
    excluded_from_learning: bool,
) -> TrainingExample:
    """Retain exact economics and use the original constructors for all bindings.

    Only legacy gross/net fields use the existing display conversion. The full
    exact shortfall and its observed ledger return remain in the resulting record.
    Exclusion facts pass unchanged to TrainingExample's original policy.
    """
    computed = shortfall(shortfall_input)
    execution = ExecutionRecord(
        shortfall_input=shortfall_input,
        entry_vwap=ExactRatio.of(fill_vwap(shortfall_input.entries)),
        exit_vwap=ExactRatio.of(fill_vwap(shortfall_input.exits)),
        rejects=rejects,
        latency_segment_refs=latency_segment_refs,
        protection_incident_refs=protection_incident_refs,
    )
    gross_r = ExactRatio.of(computed.gross_pnl.fraction() / computed.risk_unit.fraction()).display()
    net_r = None if computed.observed_net_r is None else computed.observed_net_r.display()
    outcome = TradeOutcome(
        observed_pnl=shortfall_input.observed_net_pnl,
        observed_pnl_asset=None
        if shortfall_input.observed_net_pnl is None
        else shortfall_input.settlement_asset,
        gross_r=gross_r,
        net_r=net_r,
        shortfall=computed,
        exit_reason=exit_reason,
        loss_class=loss_class,
        causes=causes,
        quality_flags=quality_flags,
        excluded_from_learning=excluded_from_learning,
    )
    return TrainingExample(
        example_id=example_id,
        release_id=release_id,
        identity=identity,
        timing=timing,
        context=context,
        brains=brains,
        plan=plan,
        execution=execution,
        path=path,
        outcome=outcome,
    )
