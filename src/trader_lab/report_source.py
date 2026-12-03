"""Original closed fills and shortfall operands, retained before report assembly.

The financial engine has already posted settlement cash and its net R. This
producer calls the original shortfall kernel once for its separate economic
decomposition, retaining exact results and the original native cash result.
It creates no report, gate, LP5.2 labels, mark publication or trade authority.
Supplied arrival/decision marks still need their actual capture producer; a
consistent input record cannot authenticate those observations.
"""

from collections.abc import Callable
from fractions import Fraction
from typing import Literal

from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.lab_financial_document import FinancialEpisodeFill, LabFinancialEpisodeDocument
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_records import (
    CashEvent,
    ExactRatio,
    Shortfall,
    ShortfallInput,
    shortfall,
)
from trader_domain.venues import margin_model_of
from trader_lab.episode_source import EpisodeAcceptedSource


class ReportShortfallSource(LabModel):
    """Economic DATA alongside the unchanged original observed financial source."""

    format: Literal["P12_REPORT_SHORTFALL_SOURCE_V1"] = "P12_REPORT_SHORTFALL_SOURCE_V1"
    financial: LabFinancialEpisodeDocument
    decision: EpisodeAcceptedSource | None
    execution: ShortfallInput
    decomposition: Shortfall
    gross_r: ExactRatio
    observed_cost_r: ExactRatio | None


def native_fee_ref(fill: FinancialEpisodeFill) -> str:
    """Reference one native occurrence in the original snapshot, not an exchange fee ID.

    Equal clips may have identical fill content. Their original snapshot indices
    still identify distinct postings and must not collapse into one fee event.
    """
    return f"{fill.source_fill_index}:{fill.fill_sha256}"


def _cash_events(document: LabFinancialEpisodeDocument, execution: ShortfallInput) -> None:
    if execution.fees is not None:
        expected = tuple(
            CashEvent(
                event_ref=native_fee_ref(row),
                asset=document.commission_asset,
                amount=row.commission,
                at_ns=row.exchange_ns,
                liquidity="MAKER" if row.maker else "TAKER",
            )
            for row in document.fills
        )
        if execution.fees != expected:
            raise ValueError("REPORT_SOURCE_ORIGINAL_NATIVE_FEES_REQUIRED")
    if execution.funding is not None:
        if any(row.income_type != "FUNDING_FEE" for row in document.funding):
            raise ValueError("REPORT_SOURCE_NATIVE_FUNDING_KIND_REQUIRED")
        expected = tuple(
            CashEvent(
                event_ref=row.transaction_id,
                asset=document.cash_settlement_currency,
                amount=row.amount,
                at_ns=row.exchange_ns,
                liquidity="FUNDING",
            )
            for row in document.funding
        )
        if execution.funding != expected:
            raise ValueError("REPORT_SOURCE_ORIGINAL_NATIVE_FUNDING_REQUIRED")


def _execution_source(document: LabFinancialEpisodeDocument, execution: ShortfallInput) -> None:
    original = document.original_risk.original
    direction = PositionDirection.LONG if original.side is Side.BUY else PositionDirection.SHORT
    if (
        execution.margin_model is not margin_model_of(original.key.segment)
        or execution.side is not direction
        or execution.settlement_asset != original.settlement_asset
        or execution.contract_multiplier != original.contract_multiplier
        or execution.planned_entry != original.planned_entry
        or execution.planned_stop != original.initial_stop
    ):
        raise ValueError("REPORT_SOURCE_ORIGINAL_PLANNED_RISK_REQUIRED")
    fills = {row.source_fill_index: row for row in document.fills}
    entries = tuple(fills[index] for index in document.entry_fill_indices)
    exits = tuple(fills[index] for index in document.exit_fill_indices)
    for supplied, native in ((execution.entries, entries), (execution.exits, exits)):
        actual = tuple((row.quantity, row.fill_price, row.exchange_ns) for row in supplied)
        expected = tuple((row.quantity, row.price, row.exchange_ns) for row in native)
        if actual != expected:
            raise ValueError("REPORT_SOURCE_ORIGINAL_NATIVE_FILL_LEGS_REQUIRED")
    if (
        execution.observed_net_pnl is not None
        and Fraction(execution.observed_net_pnl) != document.native_cash_change.fraction()
    ):
        raise ValueError("REPORT_SOURCE_ORIGINAL_NATIVE_CASH_REQUIRED")
    _cash_events(document, execution)


def _decision_source(
    document: LabFinancialEpisodeDocument, decision: EpisodeAcceptedSource | None
) -> None:
    if decision is None:
        return
    registered = decision.decision.registration
    original = document.original_risk.original
    if (
        registered.job != document.job
        or registered.batch_id != document.batch_id
        or decision.decision.profile is not document.profile
        or decision.decision.intent.intent_id != original.intent_id
        or decision.native_order_id != document.original_risk.order_id
        or decision.approval.approval_hash != original.approval_hash
        or decision.verdict.verdict_hash != original.verdict_hash
    ):
        raise ValueError("REPORT_SOURCE_ORIGINAL_ACCEPTED_DECISION_REQUIRED")


def report_shortfall_source(
    document: LabFinancialEpisodeDocument,
    execution: ShortfallInput,
    *,
    decision: EpisodeAcceptedSource | None,
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> ReportShortfallSource:
    """Bind original operands and compute one economic decomposition in LAB.

    Fee event references are the actual native fill content references, never
    invented exchange fee IDs. Funding retains native transaction IDs. Missing
    cash facts remain unknown in the original kernel. Observed cost includes
    its separately recorded settlement difference, so it conserves the native
    financial net without rounding or substituting an idealized net result.
    """
    checkpoint()
    if type(max_source_bytes) is not int or max_source_bytes <= 0:
        raise ValueError("REPORT_SOURCE_POSITIVE_BYTE_ALLOCATION_REQUIRED")
    _execution_source(document, execution)
    _decision_source(document, decision)
    checkpoint()
    computed = shortfall(execution)
    if computed.risk_unit != document.original_risk.risk_unit:
        raise ValueError("REPORT_SOURCE_ORIGINAL_FILLED_RISK_UNIT_REQUIRED")
    if computed.observed_net_r is not None and computed.observed_net_r != document.net_r:
        raise ValueError("REPORT_SOURCE_ORIGINAL_OBSERVED_NET_REQUIRED")
    gross = ExactRatio.of(computed.gross_pnl.fraction() / computed.risk_unit.fraction())
    cost = None
    if (
        computed.fee_r is not None
        and computed.funding_r is not None
        and computed.settlement_difference_r is not None
    ):
        cost = ExactRatio.of(
            -computed.fee_r.fraction()
            - computed.funding_r.fraction()
            - computed.settlement_difference_r.fraction()
        )
    source = ReportShortfallSource(
        financial=document,
        decision=decision,
        execution=execution,
        decomposition=computed,
        gross_r=gross,
        observed_cost_r=cost,
    )
    if len(source.canonical_bytes()) > max_source_bytes:
        raise ValueError("REPORT_SOURCE_BYTE_ALLOCATION_EXHAUSTED")
    # Retain this completed source before the caller's next checkpoint.
    return source
