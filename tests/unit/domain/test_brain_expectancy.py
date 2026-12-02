"""The separate financial target keeps its policy and outcome mode identity."""

from trader_domain.brain_expectancy import NetProfitTargetV1, OutcomeBasis, VoidPolicy
from trader_domain.canonical_json import canonical_bytes


def target(basis: OutcomeBasis) -> NetProfitTargetV1:
    return NetProfitTargetV1(
        protocol_ref="protocol/net-event/1",
        entry_policy_ref="entry/original",
        fill_policy_ref="fill/original",
        exit_policy_ref="exit/original",
        cost_policy_ref="cost/original",
        conversion_policy_ref="conversion/original",
        horizon_ns=100,
        currency="USDT",
        basis=basis,
        not_filled_policy="NET_CASHFLOW_PER_DECLARED_RISK",
        void_policy=VoidPolicy.HOLD,
    )


def test_target_round_trip_preserves_protocol_and_all_policy_references() -> None:
    original = target(OutcomeBasis.BACKTEST)
    encoded = canonical_bytes(original.model_dump(mode="json", by_alias=True))
    restored = NetProfitTargetV1.model_validate_json(encoded)
    assert restored == original
    assert restored.content_sha256() == original.content_sha256()
    assert b'"schema":"brain.net_profit_target.v1"' in encoded


def test_estimated_and_executed_outcomes_have_different_target_identity() -> None:
    estimated = target(OutcomeBasis.BACKTEST)
    executed = target(OutcomeBasis.PAPER)
    assert estimated.content_sha256() != executed.content_sha256()
