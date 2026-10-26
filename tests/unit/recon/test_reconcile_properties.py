"""RP2..RP5: plain-set/Fraction oracles independent of implementation decisions."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.recon import test_compare as f
from tests.unit.execution import test_venue_models as native
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import VenueId
from tests.unit.venues.test_venue_keys import permissions
from trader_domain.exec_ids import Ownership
from trader_domain import recon_model as recon
from trader_domain import venue_models as vm
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import PoolBalance


@given(st.integers(min_value=2, max_value=10_000))
def test_rp2_consistent_empty_account_produces_no_requests(seconds: int) -> None:
    result = recon.compare(f.local(), f.read(seconds * f.NS))
    assert result.consistent
    assert result.actions == () and recon.repair_plan(result).actions == ()


@given(st.permutations(("order-a", "order-b", "order-c")))
def test_rp3_native_row_permutation_does_not_change_decisions(ids: tuple[str, ...]) -> None:
    rows = tuple(
        f.own_order(
            order_id=identifier, client_id="foreign-" + identifier, ownership=Ownership.FOREIGN
        )
        for identifier in ids
    )
    first = f.read(
        segments=(
            f.packet(orders=f.capture(rows)),
            f.packet(scope=native.scope(ContractVenue.COIN_M)),
        )
    )
    second = replace(
        first,
        segments=(
            replace(first.segments[0], orders=f.capture(tuple(reversed(rows)))),
            first.segments[1],
        ),
    )
    local = f.local(tracked_keys=frozenset({f.KEY}))
    assert recon.compare(local, first) == recon.compare(local, second)


@given(st.sampled_from(("orders", "algos", "positions", "fills", "balances", "configs")))
def test_rp4_failed_required_read_is_unknown_with_zero_placements(field: str) -> None:
    read = f.read()
    failed = replace(read, segments=(f.without(read.segments[0], field), read.segments[1]))
    result = recon.compare(f.local(tracked_keys=frozenset({f.KEY})), failed)
    assert not result.consistent
    assert any(v.kind is recon.ReconKind.UNKNOWN for v in result.verdicts)
    assert not any(
        a.kind
        in {recon.RepairKind.PROTECT, recon.RepairKind.EMERGENCY_CLOSE, recon.RepairKind.LIQ_REDUCE}
        for a in result.actions
    )


@given(
    st.sets(
        st.sampled_from(
            (
                RiskCode.EXCHANGE_DEGRADED,
                RiskCode.UNKNOWN_POSITION_STATE,
                RiskCode.RECONCILIATION_FAILED,
            )
        ),
        max_size=3,
    )
)
def test_rp5_information_loss_never_relaxes_explicit_ntc_partial_order(
    codes: set[RiskCode],
) -> None:
    local = f.local(ntc=tuple(codes))
    complete = f.read()
    weaker = replace(
        complete, segments=(replace(complete.segments[0], positions=None), complete.segments[1])
    )
    before, after = recon.compare(local, complete), recon.compare(local, weaker)
    # Product order: account hold false <= true, blocked-key subset, NTC set subset.
    assert (not before.account_entry_hold) or after.account_entry_hold
    assert before.blocked_keys <= after.blocked_keys
    assert set(before.ntc) <= set(after.ntc)
    assert codes <= set(after.ntc)


@given(st.integers(min_value=1, max_value=100_000), st.integers(min_value=-100, max_value=100))
def test_balance_tolerance_matches_fraction_oracle(equity_units: int, cents: int) -> None:
    equity = Decimal(equity_units)
    delta = Decimal(cents) / Decimal(100)

    pool = PoolBalance(
        venue=ContractVenue.USD_M,
        asset="USDT",
        wallet_balance=Decimal(1000),
        margin_balance=Decimal(1000),
        available_balance=Decimal(1000),
    )
    balance = vm.VenueBalance(
        scope=native.scope(),
        asset="USDT",
        wallet_balance=Decimal(1000) + delta,
        available_balance=Decimal(1000),
        unrealized_pnl=None,
        update_time_ms=None,
    )
    read = f.read(
        segments=(
            f.packet(balances=f.capture((balance,))),
            f.packet(scope=native.scope(ContractVenue.COIN_M)),
        )
    )
    result = recon.compare(f.local(expected_pools=(pool,), equity=equity), read)
    tolerance = max(Fraction(equity_units, 2000), Fraction(1, 100))
    expected = abs(Fraction(cents, 100)) <= tolerance
    row = next(v for v in result.verdicts if v.rule is recon.DriftRule.D5)
    assert (row.kind is recon.ReconKind.MATCH) == expected
