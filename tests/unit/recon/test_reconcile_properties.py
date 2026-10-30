"""RP-1 over the real Recon with SimExchange; RP2..RP5: plain-set/Fraction oracles independent
of implementation decisions."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.unit.execution import test_venue_models as native
from tests.unit.recon import test_compare as f
from tests.unit.recon.e13_support import not_match, own_resting, recon_rig
from trader_domain import recon_model as recon
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import Ownership
from trader_domain.exec_machine import OrderState
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import PoolBalance


@given(st.integers(min_value=2, max_value=10_000))
def test_rp2_consistent_empty_account_produces_no_requests(seconds: int) -> None:
    result = recon.compare(f.local(), f.read(seconds * f.NS))
    assert result.consistent
    assert result.actions == ()
    assert recon.repair_plan(result).actions == ()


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


@given(st.integers(min_value=1800, max_value=2200), st.integers(min_value=1, max_value=9000))
def test_rc12_cut_matches_integer_e_oracle_independent_of_t(
    exchange_e: int, transaction: int
) -> None:
    event = f.buffered(f.stream_order(event_ms=exchange_e, transaction_ms=transaction))
    result = f.joined(f.stream_packet((event,)))
    after = exchange_e * 1_000_000 > 2_000_000_000
    assert (result.orders[0].cumulative_quantity == Decimal(1)) == after
    assert (result.notes[-1].code is recon.StreamJoinCode.SUPERSEDED) == (not after)
    assert result.events == (event,)


@given(st.permutations((0, 1, 2)))
def test_rc12_permutation_is_deterministic_with_out_of_order_receiver_and_t(
    indices: tuple[int, ...],
) -> None:
    events = tuple(
        f.buffered(
            f.stream_order(
                event_ms=2001 + index,
                transaction_ms=9000 - index,
                trade_ms=1120 + index,
                quantity=Decimal(index + 1),
                received=(22 - index) * f.NS,
            )
        )
        for index in range(3)
    )
    shuffled = tuple(events[index] for index in indices)
    result = f.joined(f.stream_packet(shuffled))
    reference = f.joined(f.stream_packet(events))
    assert result == reference
    assert tuple(row.event.stamp.event_time_ms for row in result.events) == (2001, 2002, 2003)
    assert result.orders[0].cumulative_quantity == 3


@given(st.integers(min_value=1, max_value=20))
def test_rc12_repeated_delivery_has_one_financial_credit(deliveries: int) -> None:
    event = f.buffered(f.stream_order())
    result = f.joined(f.stream_packet((event,) * deliveries))
    assert result.orders[0].cumulative_quantity == 1
    assert len(result.events) == deliveries
    assert sum(note.code is recon.StreamJoinCode.NATIVE_UNRESOLVED for note in result.notes) == 1
    assert (
        sum(note.code is recon.StreamJoinCode.DUPLICATE for note in result.notes) == deliveries - 1
    )


@given(st.sampled_from(("epoch", "cut", "generation")))
def test_rc12_information_loss_cannot_apply_stream_or_claim_resolution(missing: str) -> None:
    packet = f.stream_packet((f.buffered(f.stream_order()),))
    before = f.joined(packet)
    if missing == "epoch":
        weaker = replace(packet, epoch=None)
    elif missing == "cut":
        weaker = replace(packet, orders=(replace(packet.orders[0], cut=None),))
    else:
        weaker = replace(packet, epoch=replace(f.stream_epoch(), generation=None))
    after = f.joined(weaker)
    assert before.orders[0].cumulative_quantity == 1
    assert after.unresolved
    assert after.orders[0].cumulative_quantity == 0
    assert after.events == before.events
    assert all(note.code is not recon.StreamJoinCode.APPLIED for note in after.notes)


@given(st.integers(min_value=1, max_value=7_299_000))
def test_history_coverage_cannot_be_strengthened_by_request_since_only(offset: int) -> None:
    order = f.history_order()
    first, second = f.history_pair(order)
    weaker = tuple(
        replace(h, coverage_since_ms=1000 + offset)
        if h.kind is recon.HistoryKind.FILLS_ARCHIVE
        else h
        for h in second.histories
    )
    result = f.history_assessment(order, (first, replace(second, histories=weaker)))
    assert result.state is recon.AbsenceHistoryState.UNKNOWN
    assert order.state is OrderState.UNKNOWN


@given(st.integers(min_value=1, max_value=100))
def test_matching_native_fill_never_becomes_empty_history(quantity: int) -> None:
    order = f.history_order()
    first, second = f.history_pair(order)
    matched = f.fill(
        scope=order.scope, key=order.key, client_id=order.client_id, quantity=Decimal(quantity)
    )
    histories = tuple(
        f.history_with_fills(h, (matched,)) if h.kind is recon.HistoryKind.FILLS_ARCHIVE else h
        for h in second.histories
    )
    result = f.history_assessment(order, (first, replace(second, histories=histories)))
    assert result.state is recon.AbsenceHistoryState.FILL_FOUND
    assert result.fills == (matched,)
    assert order.cumulative_quantity == 0


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    scenario=st.sampled_from(("quiet", "stop_hit_in_gap", "own_resting_entry")),
    gap_s=st.integers(min_value=1, max_value=30),
)
def test_rp1_the_real_recon_converges_within_three_passes(scenario: str, gap_s: int) -> None:
    """RP-1 (P-file 3): over the real Recon and SimExchange, after an explainable change the
    read is consistent again within three FULL passes, whatever the spacing of the passes."""
    rig = recon_rig()
    rig.full(boot=True)
    rig.advance_s(1)
    rig.full()
    if scenario == "stop_hit_in_gap":
        rig.rig.mark("81000.00")
    elif scenario == "own_resting_entry":
        own_resting(rig)
    passes = []
    for _ in range(3):
        rig.advance_s(gap_s)
        passes.append(rig.full())
    assert passes[-1].consistent, (scenario, gap_s, not_match(passes[-1]))
