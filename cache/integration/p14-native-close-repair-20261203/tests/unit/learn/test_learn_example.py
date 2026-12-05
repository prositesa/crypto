"""LE4 raw native normalization; synthetic DATA, no native close/count claim."""

from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from tests.unit.learn.test_records import training_example
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_example import normalize_training_example
from trader_domain.learn_records import (
    CashEvent,
    EntryLeg,
    ExitLeg,
    ShortfallInput,
    TrainingExample,
)
from trader_domain.venues import MarginModel

_REJECTS = ("synthetic:original-reject-a", "synthetic:original-reject-b")
_LATENCIES = ("synthetic:original-latency-a", "synthetic:original-latency-b")
_PROTECTION = ("synthetic:original-protection-observation",)


def raw_partial_fills(*, missing: str | None = None) -> ShortfallInput:
    """Explicit native fills and observed settlement, with independently absent sources."""
    original = training_example()
    first, last = original.timing.first_fill_t, original.timing.last_fill_t
    return ShortfallInput(
        margin_model=MarginModel.BINANCE_USDM,
        side=PositionDirection.LONG,
        settlement_asset="USDT",
        contract_multiplier=Decimal(1),
        planned_entry=Decimal(100),
        planned_stop=Decimal(90),
        decision_mark=Decimal(100),
        entries=(
            EntryLeg(
                quantity=Decimal(1),
                fill_price=Decimal(100),
                arrival_mark=Decimal(100),
                exchange_ns=first,
            ),
            EntryLeg(
                quantity=Decimal(2),
                fill_price=Decimal(101),
                arrival_mark=Decimal(100),
                exchange_ns=first,
            ),
        ),
        exits=(
            ExitLeg(
                quantity=Decimal(1),
                fill_price=Decimal(101),
                decision_mark=Decimal(102),
                exchange_ns=last,
            ),
            ExitLeg(
                quantity=Decimal(2),
                fill_price=Decimal(103),
                decision_mark=Decimal(104),
                exchange_ns=last,
            ),
        ),
        fees=None
        if missing == "fees"
        else (
            CashEvent(
                event_ref="synthetic:original-fee",
                asset="USDT",
                amount=Decimal("0.1"),
                at_ns=last,
                liquidity="TAKER",
            ),
        ),
        funding=None
        if missing == "funding"
        else (
            CashEvent(
                event_ref="synthetic:original-funding",
                asset="USDT",
                amount=Decimal("-0.2"),
                at_ns=last,
                liquidity="FUNDING",
            ),
        ),
        observed_net_pnl=None if missing == "observed" else Decimal("4.69999999"),
        observed_ledger_ref=None
        if missing == "observed"
        else "synthetic:original-settlement-ledger",
    )


def normalized(
    data: ShortfallInput, *, excluded: bool, protection_refs: tuple[str, ...] | None
) -> TrainingExample:
    original = training_example()
    return normalize_training_example(
        example_id=original.example_id,
        release_id=original.release_id,
        identity=original.identity,
        timing=original.timing,
        context=original.context,
        brains=original.brains,
        plan=original.plan,
        shortfall_input=data,
        rejects=_REJECTS,
        latency_segment_refs=_LATENCIES,
        protection_incident_refs=protection_refs,
        path=original.path,
        exit_reason=original.outcome.exit_reason,
        loss_class=original.outcome.loss_class,
        causes=original.outcome.causes,
        quality_flags=original.outcome.quality_flags,
        excluded_from_learning=excluded,
    )


def test_raw_partial_fills_keep_exact_risk_recurring_vwaps_settlement_and_original_refs() -> None:
    data = raw_partial_fills()
    original = training_example()
    result = normalized(data, excluded=False, protection_refs=_PROTECTION)
    assert result.example_id == original.example_id
    assert result.release_id == original.release_id
    assert result.identity == original.identity
    assert result.timing == original.timing
    assert result.context == original.context
    assert result.brains == original.brains
    assert result.plan == original.plan
    assert result.path == original.path
    assert result.execution.shortfall_input == data
    assert result.execution.rejects == _REJECTS
    assert result.execution.latency_segment_refs == _LATENCIES
    assert result.execution.protection_incident_refs == _PROTECTION
    # Independent cash/quantity oracle: entries 302, exits 307, risk (100-90)*3.
    assert result.execution.entry_vwap.fraction() == Fraction(302, 3)
    assert result.execution.exit_vwap.fraction() == Fraction(307, 3)
    shortfall = result.outcome.shortfall
    assert shortfall.risk_unit.fraction() == 30
    assert shortfall.gross_pnl.fraction() == 5
    assert shortfall.fee_r is not None
    assert shortfall.fee_r.fraction() == Fraction(-1, 300)
    assert shortfall.funding_r is not None
    assert shortfall.funding_r.fraction() == Fraction(-1, 150)
    assert shortfall.economic_net_r is not None
    assert shortfall.economic_net_r.fraction() == Fraction(47, 300)
    assert shortfall.observed_net_r is not None
    assert shortfall.observed_net_r.fraction() == Fraction(469_999_999, 3_000_000_000)
    assert shortfall.settlement_difference_r is not None
    assert shortfall.settlement_difference_r.fraction() == Fraction(-1, 3_000_000_000)
    assert result.outcome.observed_pnl == Decimal("4.69999999")
    assert result.outcome.observed_pnl_asset == "USDT"
    assert result.outcome.gross_r == Decimal("0.1666666666666666666666666666666667")
    assert result.outcome.net_r == Decimal("0.1566666663333333333333333333333333")
    assert result.outcome.exit_reason is original.outcome.exit_reason
    assert result.outcome.loss_class is original.outcome.loss_class
    assert result.outcome.causes == original.outcome.causes
    assert not result.outcome.excluded_from_learning
    assert TrainingExample.from_bytes(result.canonical_bytes()) == result


def test_normalization_never_uses_ambient_decimal_precision_for_exact_or_legacy_returns() -> None:
    data = raw_partial_fills()
    expected = normalized(data, excluded=False, protection_refs=_PROTECTION).canonical_bytes()
    with localcontext() as context:
        context.prec = 2
        actual = normalized(data, excluded=False, protection_refs=_PROTECTION)
    assert actual.canonical_bytes() == expected


@pytest.mark.parametrize("missing", ["fees", "funding", "observed", "protection"])
def test_genuinely_missing_sources_are_recorded_only_with_explicit_native_exclusion(
    missing: str,
) -> None:
    data = raw_partial_fills(missing=missing)
    protection = None if missing == "protection" else _PROTECTION
    with pytest.raises(ValueError, match="recorded but excluded"):
        normalized(data, excluded=False, protection_refs=protection)
    recorded = normalized(data, excluded=True, protection_refs=protection)
    assert recorded.execution.shortfall_input == data
    assert recorded.execution.protection_incident_refs == protection
    assert recorded.outcome.excluded_from_learning
    assert recorded.outcome.observed_pnl == data.observed_net_pnl
    shortfall = recorded.outcome.shortfall
    assert shortfall.risk_unit.fraction() == 30
    if missing == "observed":
        assert shortfall.observed_net_r is None
        assert shortfall.economic_net_r is not None
        assert recorded.outcome.observed_pnl_asset is None
        assert recorded.outcome.net_r is None
    else:
        assert shortfall.observed_net_r is not None
        assert shortfall.observed_net_r.fraction() == Fraction(469_999_999, 3_000_000_000)
        assert recorded.outcome.net_r == Decimal("0.1566666663333333333333333333333333")
    if missing in {"fees", "funding"}:
        assert shortfall.economic_net_r is None
        assert shortfall.display_residual is None
        assert shortfall.settlement_difference_r is None
