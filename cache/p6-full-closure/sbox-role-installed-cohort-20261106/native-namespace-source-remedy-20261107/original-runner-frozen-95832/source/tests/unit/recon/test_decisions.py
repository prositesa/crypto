"""E3 protection, D8/D13/D14 and H5-04 projection witnesses."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_venue_models as native
from tests.unit.execution.test_algo_table import record as algo_record
from tests.unit.execution.test_trade_table import trade
from tests.unit.recon import test_compare as f
from tests.unit.recon.test_quarantine import quarantine
from tests.unit.venues.test_venue_keys import permissions
from trader_domain import recon_model as recon
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType, PositionDirection, Side, WorkingType
from trader_domain.exec_ids import Ownership
from trader_domain.exec_machine import (
    AlgoRecord,
    TradeFillEvidence,
    TradeRecord,
    TradeState,
    trade_step,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import HeldPosition
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import TakeProfitPlan
from trader_domain.venue_keys import FindingScope, KeyReason, KeyVerdict, finding, unreported
from trader_domain.venues import VenueId

D = Decimal


def stop(**changes: object) -> vm.VenueAlgo:
    fields: dict[str, object] = {
        "family": f.FAMILY,
        "client_id": "stpL00" + "0" * 26,
        "algo_type": vm.AlgoType.STOP_MARKET,
        "side": vm.OrderSide.SELL,
        "status": vm.AlgoStatus.NEW,
        "trigger_price": D(90),
        "working_type": WorkingType.MARK_PRICE,
        "quantity": D(1),
        "reduce_only": True,
        "close_position": False,
    }
    fields.update(changes)
    return native.observed_algo(**fields)


def stop_fact(row: vm.VenueAlgo) -> recon.StopFact:
    return recon.StopFact(
        row.scope,
        row.key,
        row.algo_id,
        row.trigger_price,
        "MARK_PRICE",
        price_protect=False,
        reduce_only=row.reduce_only,
        close_position=row.close_position,
    )


def protected_read(*stops: vm.VenueAlgo) -> recon.ReadSet:
    return f.read(
        segments=(
            f.packet(positions=f.capture((f.held(),)), algos=f.capture(stops)),
            f.packet(scope=native.scope(ContractVenue.COIN_M)),
        )
    )


def test_failed_store_never_becomes_missing_protection_or_a_placement() -> None:
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding()}),
        trades=(replace(trade(), filled_quantity=D(1)),),
    )
    read = f.read(segments=(f.packet(positions=f.capture((f.held(),)), algos=None),))
    joined = recon.protection_join(local, read, f.KEY)
    assert joined.kind is recon.ProtectionKind.UNKNOWN
    assert joined.actions == ()


def test_successful_empty_stores_propose_protection_for_attributable_position() -> None:
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding()}),
        trades=(replace(trade(), filled_quantity=D(1)),),
    )
    joined = recon.protection_join(local, protected_read(), f.KEY)
    assert joined.kind is recon.ProtectionKind.MISSING
    assert joined.actions[0].kind is recon.RepairKind.PROTECT
    assert joined.actions[0].quantity == 1


@pytest.mark.parametrize("missing_fact", [True, False])
def test_stop_requires_actual_missing_fields_and_valid_native_cover(missing_fact: bool) -> None:
    row = stop()
    own = frozenset({f.binding(), f.binding(row.client_id or "")})
    local = f.local(
        positions=(f.held(),),
        journal_clients=own,
        stop_facts=() if missing_fact else (stop_fact(row),),
        trades=(replace(trade(), filled_quantity=D(1)),),
    )
    joined = recon.protection_join(local, protected_read(row), f.KEY)
    assert joined.kind is (
        recon.ProtectionKind.UNKNOWN if missing_fact else recon.ProtectionKind.VERIFIED
    )
    assert joined.stop_price is (None if missing_fact else joined.stop_price)
    if not missing_fact:
        assert joined.stop_price == 90


@pytest.mark.parametrize(
    "changes",
    [
        {"side": vm.OrderSide.BUY},
        {"quantity": D("0.5")},
        {"trigger_price": D(120)},
        {"trigger_price": D(40)},
        {"working_type": WorkingType.CONTRACT_PRICE},
    ],
)
def test_wrong_side_undercoverage_profit_side_and_liquidation_are_invalid(
    changes: dict[str, object],
) -> None:
    row = stop(**changes)
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding(), f.binding(row.client_id or "")}),
        stop_facts=(stop_fact(row),),
        trades=(replace(trade(), filled_quantity=D(1)),),
    )
    assert (
        recon.protection_join(local, protected_read(row), f.KEY).kind
        is recon.ProtectionKind.INVALID
    )


def partly_taken_profit() -> TradeRecord:
    """A filled 2 long whose own take-profit level then closed 1 (position 1)."""
    own = trade(TradeState.OPEN_PROTECTED)
    assert own.filled_quantity == 2
    tp_fill = vm.VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id="tp-fill-1",
        order_id="tp-engine-1",
        client_id="tkpL00" + "5" * 26,
        side=Side.SELL,
        quantity=D(1),
        price=D(120),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=3,
        ownership=Ownership.OWN,
    )
    reduced, _ = trade_step(own, TradeFillEvidence((tp_fill,), 1))
    assert (reduced.filled_quantity, reduced.open_quantity) == (D(2), D(1))
    return reduced


@pytest.mark.parametrize("valid_stop", [True, False])
def test_partial_take_profit_position_stays_verifiable_and_repairable(valid_stop: bool) -> None:
    """RC-P01/D9 'protect first' still holds after a multi-level take-profit fill."""
    row = stop()
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding(), f.binding(row.client_id or "")}),
        stop_facts=(stop_fact(row),),
        trades=(partly_taken_profit(),),
    )
    read = protected_read(row) if valid_stop else protected_read()
    joined = recon.protection_join(local, read, f.KEY)
    result = recon.compare(local, read)
    if valid_stop:
        assert joined.kind is recon.ProtectionKind.VERIFIED
        assert joined.keep_id == row.algo_id
        assert not any(a.kind is recon.RepairKind.PROTECT for a in result.actions)
    else:
        assert joined.kind is recon.ProtectionKind.MISSING
        assert [(a.kind, a.quantity) for a in joined.actions] == [(recon.RepairKind.PROTECT, D(1))]
        assert any(
            v.rule is recon.DriftRule.D9 and v.table_row == "RC-P01" for v in result.verdicts
        )
        assert [
            (a.kind, a.quantity) for a in result.actions if a.kind is recon.RepairKind.PROTECT
        ] == [(recon.RepairKind.PROTECT, D(1))]
    # Without our own reduction evidence the same 2-versus-1 size is still unattributed.
    unreduced = replace(local, trades=(trade(TradeState.OPEN_PROTECTED),))
    assert recon.protection_join(unreduced, read, f.KEY).kind is recon.ProtectionKind.UNKNOWN


def _unknown_cover(elapsed_ns: int, *, attributable: bool = True) -> recon.ReconVerdicts:
    at = 200 * f.NS
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding()}),
        trades=(partly_taken_profit() if attributable else trade(TradeState.OPEN_PROTECTED),),
        unresolved_since_mono_ns=at - elapsed_ns,
    )
    # The algo store read failed: the cover is UNKNOWN, never MISSING (RC-P02).
    read = f.read(
        at,
        segments=(
            f.packet(at, positions=f.capture((f.held(),), at=at), algos=None),
            f.packet(at, native.scope(ContractVenue.COIN_M)),
        ),
    )
    return recon.compare(local, read)


def test_p02_unknown_cover_places_nothing_inside_max_resolve() -> None:
    result = _unknown_cover(recon.ReconPolicy().max_resolve_ns - 1)
    assert any(
        v.rule is recon.DriftRule.D9
        and v.kind is recon.ReconKind.UNKNOWN
        and v.table_row == "RC-P02"
        for v in result.verdicts
    )
    assert not any(a.kind is recon.RepairKind.PROTECT for a in result.actions)
    assert not result.halted


@pytest.mark.parametrize("extra_ns", [0, 1])
def test_p02_unknown_cover_at_max_resolve_is_treated_as_p01_missing(extra_ns: int) -> None:
    result = _unknown_cover(recon.ReconPolicy().max_resolve_ns + extra_ns)
    assert any(
        v.rule is recon.DriftRule.D9 and v.table_row == "RC-P02:max-resolve"
        for v in result.verdicts
    )
    assert [
        (a.kind, a.key, a.quantity) for a in result.actions if a.kind is recon.RepairKind.PROTECT
    ] == [(recon.RepairKind.PROTECT, f.KEY, D(1))]
    assert result.halted
    assert RiskCode.RECONCILIATION_FAILED in result.ntc
    unattributed = _unknown_cover(recon.ReconPolicy().max_resolve_ns, attributable=False)
    assert not any(a.kind is recon.RepairKind.PROTECT for a in unattributed.actions)


def test_guard_sent_is_fully_scoped_and_tightest_stop_is_kept() -> None:
    guard = stop(client_id="gpsL00" + "1" * 26, algo_id="guard-stop", trigger_price=D(95))
    core = stop(algo_id="core-stop")
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding(), f.binding(core.client_id or "")}),
        stop_facts=(stop_fact(guard), stop_fact(core)),
        trades=(replace(trade(), filled_quantity=D(1)),),
    )
    read = replace(
        protected_read(core, guard), sbox_sent_cids=frozenset({f.binding(guard.client_id or "")})
    )
    joined = recon.protection_join(local, read, f.KEY)
    assert joined.keep_id == "guard-stop"
    assert joined.stop_price == 95
    assert joined.duplicate_ids == ("core-stop",)
    assert all(a.target_id != "guard-stop" and a.after_protection_verified for a in joined.actions)
    result = recon.compare(local, read)
    assert RiskCode.GUARD_BACKSTOP in result.ntc
    assert not result.halted
    assert not result.void_live_authorization
    assert not any(
        v.rule is recon.DriftRule.D14 and v.kind is not recon.ReconKind.MATCH
        for v in result.verdicts
    )


@pytest.mark.parametrize("guard_trigger", [D(85), D(88), D(89)])
def test_looser_guard_backstop_is_never_a_core_duplicate_cancel(guard_trigger: Decimal) -> None:
    """protection_join: Guard stops never receive a core cancellation, even when looser."""
    guard = stop(client_id="gpsL00" + "1" * 26, algo_id="guard-stop", trigger_price=guard_trigger)
    core = stop(algo_id="core-stop")
    local = f.local(
        positions=(f.held(),),
        journal_clients=frozenset({f.binding(), f.binding(core.client_id or "")}),
        stop_facts=(stop_fact(guard), stop_fact(core)),
        trades=(replace(trade(), filled_quantity=D(1)),),
    )
    read = replace(
        protected_read(core, guard), sbox_sent_cids=frozenset({f.binding(guard.client_id or "")})
    )
    joined = recon.protection_join(local, read, f.KEY)
    assert joined.kind is recon.ProtectionKind.VERIFIED
    assert joined.keep_id == "core-stop"
    assert joined.guard_ids == ("guard-stop",)
    assert "guard-stop" not in joined.duplicate_ids
    assert all(a.target_id != "guard-stop" for a in joined.actions)
    result = recon.compare(local, read)
    assert not any(
        a.kind is recon.RepairKind.CANCEL_BY_ID and a.target_id == "guard-stop"
        for a in result.actions
    )


def test_guard_prefix_without_sent_remains_d14() -> None:
    row = stop(client_id="gpsL00" + "1" * 26)
    result = recon.compare(f.local(), protected_read(row))
    assert RiskCode.GUARD_BACKSTOP not in result.ntc
    assert any(v.rule is recon.DriftRule.D14 and v.incident for v in result.verdicts)


def test_unknown_permissions_do_not_void_live_but_funds_access_does() -> None:
    unknown = replace(
        f.read(),
        permissions=permissions(
            venue=VenueId.BINANCE,
            trade=None,
            verdict=KeyVerdict.UNKNOWN,
            reasons=(unreported(FindingScope.KEY, "trade"),),
        ),
    )
    result = recon.compare(f.local(), unknown)
    assert not result.consistent
    assert not result.void_live_authorization
    dangerous = replace(
        f.read(),
        permissions=permissions(
            venue=VenueId.BINANCE,
            withdraw=True,
            verdict=KeyVerdict.FAIL,
            reasons=(
                finding(
                    KeyReason.WITHDRAW_ENABLED, KeyVerdict.FAIL, FindingScope.FUNDS, "withdraw"
                ),
            ),
        ),
    )
    result = recon.compare(f.local(), dangerous)
    assert result.halted
    assert result.void_live_authorization
    assert RiskCode.WITHDRAWAL_PERMISSION_DETECTED in result.ntc
    # D13/EX-76: a transfer permission moves funds out just as a withdrawal does.
    transfer = replace(
        f.read(),
        permissions=permissions(
            venue=VenueId.BINANCE,
            transfer=True,
            verdict=KeyVerdict.FAIL,
            reasons=(
                finding(
                    KeyReason.TRANSFER_ENABLED, KeyVerdict.FAIL, FindingScope.FUNDS, "transfer"
                ),
            ),
        ),
    )
    result = recon.compare(f.local(), transfer)
    assert result.halted
    assert result.void_live_authorization
    assert RiskCode.WITHDRAWAL_PERMISSION_DETECTED in result.ntc
    assert any(
        v.rule is recon.DriftRule.D13 and v.table_row == "D13:funds-access" and v.incident
        for v in result.verdicts
    )


def projection_fact() -> recon.PositionRiskFact:
    return recon.PositionRiskFact(
        native.scope(),
        HeldPosition(
            symbol="BTCUSDT",
            venue=ContractVenue.USD_M,
            direction=PositionDirection.LONG,
            quantity=D(1),
            entry_price=D(100),
            liquidation_price=D(50),
            margin_type=MarginType.ISOLATED,
            leverage=2,
            isolated_wallet=D(25),
            margin_asset="USDT",
            stop_price=None,
            trade_ref=None,
        ),
    )


def projection(read: recon.ReadSet, **changes: object) -> recon.AccountProjectionFacts:
    fields: dict[str, object] = {
        "book": read.book,
        "venue_id": read.venue_id,
        "observed_mono_ns": read.observed_mono_ns,
        "as_of_utc_ns": read.as_of_utc_ns,
        "lifetime": recon.AccountLifetime.EXCHANGE_ACCOUNT,
        "lifetime_source": "synthetic-exchange-account-owner",
        "pools": (),
        "positions": (),
        "working_entries": (),
    }
    fields.update(changes)
    return recon.AccountProjectionFacts(**fields)  # type: ignore[arg-type]


def test_foreign_position_is_in_account_risk_without_fabricated_wallet_or_trade() -> None:
    read = protected_read()
    local = f.local()
    decisions = recon.compare(local, read)
    missing = recon.build_account_state(local, read, projection(read), decisions)
    assert missing.account is None
    assert missing.missing
    result = recon.build_account_state(
        local, read, projection(read, positions=(projection_fact(),)), decisions
    )
    assert result.account is not None
    assert result.account.positions[0].quantity == 1
    assert result.account.positions[0].isolated_wallet == 25
    assert result.account.positions[0].stop_price is None
    assert result.account.positions[0].trade_ref is None
    # PLAN 7.5 D3 (H4-D5): on a symbol we neither trade nor hold the foreign position is
    # recorded only (D3 MATCH), so the account is reconciled and still counts it; on a symbol
    # we trade it is unexplained (D2) and the account is not reconciled.
    assert result.account.reconciled
    assert any(
        v.rule is recon.DriftRule.D3 and v.kind is recon.ReconKind.MATCH and v.key == f.KEY
        for v in decisions.verdicts
    )
    assert result.account.durable
    traded = f.local(tracked_keys=frozenset({f.KEY}))
    on_ours = recon.build_account_state(
        traded,
        read,
        projection(read, positions=(projection_fact(),)),
        recon.compare(traded, read),
    )
    assert on_ours.account is not None
    assert on_ours.account.positions[0].quantity == 1
    assert on_ours.account.positions[0].trade_ref is None
    assert not on_ours.account.reconciled
    assert on_ours.account.durable


def test_durable_requires_explicit_lifetime_and_same_observation() -> None:
    read = f.read()
    facts = projection(read, lifetime=recon.AccountLifetime.PROCESS_LOCAL)
    built = recon.build_account_state(f.local(), read, facts, recon.compare(f.local(), read))
    assert built.account is not None
    assert not built.account.durable
    with pytest.raises(ValueError, match="PROJECTION_WINDOW"):
        recon.build_account_state(
            f.local(), read, replace(facts, observed_mono_ns=0), recon.compare(f.local(), read)
        )


def test_caller_created_match_verdict_does_not_authorize_reconciled_account() -> None:
    read = protected_read()
    real = recon.compare(f.local(), read)
    fabricated = replace(real, verdicts=(), blocked_keys=frozenset(), account_entry_hold=False)
    with pytest.raises(ValueError, match="PROJECTION_VERDICT"):
        recon.build_account_state(
            f.local(), read, projection(read, positions=(projection_fact(),)), fabricated
        )


def test_projection_revalidates_nested_native_risk_facts() -> None:
    fact = projection_fact()
    object.__setattr__(fact.position, "isolated_wallet", None)
    with pytest.raises(ValueError, match=r"RECON_|validation error|wallet"):
        projection(f.read(), positions=(fact,))


def test_report_keeps_unknown_arrays_null_and_never_labels_proposals_repaired() -> None:
    read = f.read(segments=(f.packet(positions=None),))
    report = recon.recon_report(
        recon.ReportIdentity("recon-report-1", "BOOT", "ACCOUNT"),
        f.local(),
        read,
        recon.compare(f.local(), read),
    )
    assert report.actual_positions is None
    assert report.actual_orders is None
    assert report.balance_change_fractions is None
    assert report.result is recon.ReconResult.FROZEN


def test_a_guard_sent_on_another_instrument_does_not_exempt_this_order() -> None:
    row = stop(client_id="gpsL00" + "1" * 26)
    foreign_key = f.KEY.__class__(f.KEY.segment, "ETHUSDT")
    sent = recon.ClientBinding(native.scope(), foreign_key, row.client_id or "")
    read = replace(protected_read(row), sbox_sent_cids=frozenset({sent}))
    result = recon.compare(f.local(), read)
    assert RiskCode.GUARD_BACKSTOP not in result.ntc
    assert any(v.rule is recon.DriftRule.D14 and v.incident for v in result.verdicts)


def test_d13_known_trade_denial_never_becomes_matching_permissions() -> None:
    read = replace(
        f.read(),
        permissions=permissions(
            venue=VenueId.BINANCE,
            trade=False,
            verdict=KeyVerdict.FAIL,
            reasons=(
                finding(KeyReason.TRADE_NOT_ENABLED, KeyVerdict.FAIL, FindingScope.KEY, "trade"),
            ),
        ),
    )
    result = recon.compare(f.local(), read)
    assert not result.consistent
    assert not result.void_live_authorization


def test_foreign_position_liquidation_drift_never_proposes_reduction() -> None:
    """P1: equal cached/actual quantity is not evidence that Core owns exposure."""
    actual = f.held(signed_quantity=D(1), mark_price=D(100), liquidation_price=D(60))
    liq = recon.LiquidationFact(native.scope(), f.KEY, D(50), D("0.5"), D("0.5"))
    read = f.read(
        segments=(
            f.packet(positions=f.capture((actual,))),
            f.packet(scope=native.scope(ContractVenue.COIN_M)),
        )
    )
    foreign = f.local(
        positions=(actual,), trades=(), journal_clients=frozenset(), liquidation=(liq,)
    )
    result = recon.compare(foreign, read)
    assert any(
        v.rule is recon.DriftRule.D4 and v.kind is recon.ReconKind.DRIFT for v in result.verdicts
    )
    assert not any(a.kind is recon.RepairKind.LIQ_REDUCE for a in result.actions)

    # A real matching active trade remains actionable and its actual stop is verified.
    active = replace(trade(), filled_quantity=D(1))
    protective = stop()
    owned = f.local(
        positions=(actual,),
        trades=(active,),
        liquidation=(liq,),
        journal_clients=frozenset({f.binding(), f.binding(protective.client_id or "")}),
        stop_facts=(stop_fact(protective),),
    )
    owned_read = replace(
        read, segments=(replace(read.segments[0], algos=f.capture((protective,))), read.segments[1])
    )
    owned_result = recon.compare(owned, owned_read)
    assert recon.protection_join(owned, owned_read, f.KEY).kind is recon.ProtectionKind.VERIFIED
    assert any(
        a.kind is recon.RepairKind.LIQ_REDUCE and a.quantity == D("0.5")
        for a in owned_result.actions
    )


def test_account_projection_never_attributes_mismatched_active_trade() -> None:
    """P2: full native scope/key/journal binding still needs family, side and current size."""
    actual = f.held()
    read = protected_read()
    active = replace(trade(), filled_quantity=D(1))
    mismatches = (
        replace(active, entry_side=Side.SELL),
        replace(active, filled_quantity=D(2)),
        replace(active, family=ContractFamily.QUARTERLY_DELIVERY),
        replace(active, filled_quantity=D(0)),
    )
    for unrelated in mismatches:
        local = f.local(
            positions=(actual,), trades=(unrelated,), journal_clients=frozenset({f.binding()})
        )
        result = recon.build_account_state(
            local,
            read,
            projection(read, positions=(projection_fact(),)),
            recon.compare(local, read),
        )
        assert result.account is not None
        assert result.account.positions[0].quantity == D(1)
        assert result.account.positions[0].isolated_wallet == D(25)
        assert result.account.positions[0].trade_ref is None
        assert result.account.positions[0].stop_price is None

    protective = stop()
    owned_read = protected_read(protective)
    owned = f.local(
        positions=(actual,),
        trades=(active,),
        journal_clients=frozenset({f.binding(), f.binding(protective.client_id or "")}),
        stop_facts=(stop_fact(protective),),
    )
    result = recon.build_account_state(
        owned,
        owned_read,
        projection(owned_read, positions=(projection_fact(),)),
        recon.compare(owned, owned_read),
    )
    assert result.account is not None
    assert result.account.positions[0].trade_ref == active.trade_id
    assert result.account.positions[0].stop_price == D(90)


def flat_stop_read(at: int, row: vm.VenueAlgo) -> recon.ReadSet:
    return f.read(
        at,
        segments=(
            f.packet(at, positions=f.capture((), at=at), algos=f.capture((row,), at=at)),
            f.packet(at, native.scope(ContractVenue.COIN_M)),
        ),
    )


def test_p06_two_complete_flat_reads_cancel_only_owned_stop_by_native_id() -> None:
    row = stop(algo_id="orphan-stop")
    first, second = flat_stop_read(18 * f.NS, row), flat_stop_read(20 * f.NS, row)
    local = f.local(journal_clients=frozenset({f.binding(row.client_id or "")}))
    assert (
        recon.orphan_stop_check(local, second, f.KEY, recon.ReconPolicy()).state
        is recon.OrphanStopState.PENDING_FLAT
    )
    local = replace(local, previous_reads=(first,))
    check = recon.orphan_stop_check(local, second, f.KEY, recon.ReconPolicy())
    assert check.state is recon.OrphanStopState.ORPHAN
    assert len(check.actions) == 1
    assert check.actions[0].kind is recon.RepairKind.CANCEL_BY_ID
    assert check.actions[0].target_id == "orphan-stop"
    assert check.actions[0].target_store is vm.OrderStore.ALGO
    result = recon.compare(local, second)
    assert check.actions[0] in result.actions
    assert any(v.table_row == "RC-P06" for v in result.verdicts)


@pytest.mark.parametrize("field", ["positions", "orders", "algos"])
def test_p06_unknown_required_read_never_counts_as_flat(field: str) -> None:
    row = stop()
    first, second = flat_stop_read(18 * f.NS, row), flat_stop_read(20 * f.NS, row)
    local = f.local(
        journal_clients=frozenset({f.binding(row.client_id or "")}), previous_reads=(first,)
    )
    missing = replace(second, segments=(f.without(second.segments[0], field), second.segments[1]))
    assert recon.orphan_stop_check(local, missing, f.KEY, recon.ReconPolicy()).actions == ()
    broken_history = replace(
        first, segments=(f.without(first.segments[0], field), first.segments[1])
    )
    assert (
        recon.orphan_stop_check(
            replace(local, previous_reads=(broken_history,)), second, f.KEY, recon.ReconPolicy()
        ).state
        is recon.OrphanStopState.UNKNOWN
    )


def test_p06_nonflat_sample_resets_consecutive_flat_evidence() -> None:
    row = stop()
    old, first, second = (
        flat_stop_read(16 * f.NS, row),
        flat_stop_read(18 * f.NS, row),
        flat_stop_read(20 * f.NS, row),
    )
    first = replace(
        first,
        segments=(
            replace(first.segments[0], positions=f.capture((f.held(),), at=18 * f.NS)),
            first.segments[1],
        ),
    )
    local = f.local(
        journal_clients=frozenset({f.binding(row.client_id or "")}), previous_reads=(old, first)
    )
    check = recon.orphan_stop_check(local, second, f.KEY, recon.ReconPolicy())
    assert check.state is recon.OrphanStopState.PENDING_FLAT
    assert check.actions == ()


def test_p06_absent_quarantine_native_entry_link_keeps_stop_until_release() -> None:
    row = stop()
    first, second = flat_stop_read(18 * f.NS, row), flat_stop_read(20 * f.NS, row)
    q = quarantine()
    linked = replace(algo_record(), entry_client_id=q.binding.client_id)
    local = f.local(
        algos=(linked,),
        journal_clients=frozenset({f.binding(row.client_id or "")}),
        previous_reads=(first,),
        quarantines=(q,),
    )
    check = recon.orphan_stop_check(local, second, f.KEY, recon.ReconPolicy())
    assert check.state is recon.OrphanStopState.RETAINED
    assert check.retained_ids == (row.algo_id,)
    assert check.actions == ()
    released = replace(local, quarantines=(replace(q, state=recon.QuarantineState.RELEASED),))
    assert (
        recon.orphan_stop_check(released, second, f.KEY, recon.ReconPolicy()).actions[0].target_id
        == row.algo_id
    )


def test_p06_unknown_quarantine_link_keeps_stop_without_claiming_it_is_verified() -> None:
    row = stop()
    first, second = flat_stop_read(18 * f.NS, row), flat_stop_read(20 * f.NS, row)
    local = f.local(
        journal_clients=frozenset({f.binding(row.client_id or "")}),
        previous_reads=(first,),
        quarantines=(quarantine(),),
    )
    check = recon.orphan_stop_check(local, second, f.KEY, recon.ReconPolicy())
    assert check.state is recon.OrphanStopState.UNKNOWN
    assert check.actions == ()
    assert check.retained_ids == (row.algo_id,)
    assert recon.protection_join(local, second, f.KEY).kind is recon.ProtectionKind.FLAT


@pytest.mark.parametrize("guard", [False, True])
def test_p06_foreign_or_guard_stop_is_never_canceled_by_core(guard: bool) -> None:
    row = stop(client_id="gpsL00" + "1" * 26 if guard else "external-stop")
    first, second = flat_stop_read(18 * f.NS, row), flat_stop_read(20 * f.NS, row)
    if guard:
        second = replace(second, sbox_sent_cids=frozenset({f.binding(row.client_id or "")}))
    local = f.local(
        previous_reads=(first,),
        journal_clients=frozenset({f.binding(row.client_id or "")}) if guard else frozenset(),
    )
    check = recon.orphan_stop_check(local, second, f.KEY, recon.ReconPolicy())
    assert check.actions == ()


def tp_context() -> tuple[recon.ReconLocalState, recon.ReadSet, recon.TakeProfitRequirement]:
    active = replace(trade(), filled_quantity=D(1))
    protective = stop()
    level = TakeProfitPlan(order_type="TAKE_PROFIT_MARKET", trigger_price=D(120), quantity=D("0.5"))
    requirement = recon.TakeProfitRequirement(native.scope(), f.KEY, active.trade_id, (level,))
    local = f.local(
        positions=(f.held(),),
        trades=(active,),
        journal_clients=frozenset({f.binding(), f.binding(protective.client_id or "")}),
        stop_facts=(stop_fact(protective),),
    )
    return local, protected_read(protective), requirement


def test_p08_missing_requirement_is_unknown_explicit_empty_plan_is_not_required() -> None:
    local, read, requirement = tp_context()
    assert recon.take_profit_check(local, read, f.KEY).state is recon.TakeProfitState.UNKNOWN
    explicit = replace(local, take_profit_requirements=(replace(requirement, levels=()),))
    assert (
        recon.take_profit_check(explicit, read, f.KEY).state is recon.TakeProfitState.NOT_REQUIRED
    )


def test_p08_required_missing_tp_notifies_without_stop_breach_or_new_entry_gate() -> None:
    local, read, requirement = tp_context()
    local = replace(local, take_profit_requirements=(requirement,))
    check = recon.take_profit_check(local, read, f.KEY)
    assert check.state is recon.TakeProfitState.MISSING
    assert check.missing == requirement.levels
    assert check.actions[0].kind is recon.RepairKind.NOTIFY_AI
    result = recon.compare(local, read)
    assert recon.protection_join(local, read, f.KEY).kind is recon.ProtectionKind.VERIFIED
    assert result.consistent
    assert result.take_profits == (check,)
    assert all(a.kind is recon.RepairKind.NOTIFY_AI for a in result.actions)
    report = recon.recon_report(
        recon.ReportIdentity("report-tp", "POLL", "SYMBOL"), local, read, result
    )
    assert report.take_profits == (check,)


def tp_order() -> tuple[vm.VenueAlgo, AlgoRecord]:
    cid = "tkpL00" + "2" * 26
    row = stop(
        client_id=cid,
        algo_id="tp-level-1",
        algo_type=vm.AlgoType.TAKE_PROFIT_MARKET,
        trigger_price=D(120),
        quantity=D("0.5"),
    )
    request = native.algo(
        client_id=cid,
        algo_type=vm.AlgoType.TAKE_PROFIT_MARKET,
        trigger_price=D(120),
        quantity=D("0.5"),
        close_position=False,
        reduce_only=True,
    )
    record = replace(algo_record(), request=request, entry_client_id=f.CID)
    return row, record


def test_p08_exact_current_native_tp_level_is_observed_once() -> None:
    local, read, requirement = tp_context()
    row, record = tp_order()
    local = replace(
        local,
        algos=(record,),
        journal_clients=local.journal_clients | {f.binding(row.client_id or "")},
        take_profit_requirements=(requirement,),
    )
    read = replace(
        read, segments=(replace(read.segments[0], algos=f.capture((stop(), row))), read.segments[1])
    )
    assert recon.take_profit_check(local, read, f.KEY).state is recon.TakeProfitState.VERIFIED
    duplicate_level = replace(requirement, levels=(*requirement.levels, *requirement.levels))
    check = recon.take_profit_check(
        replace(local, take_profit_requirements=(duplicate_level,)), read, f.KEY
    )
    assert check.state is recon.TakeProfitState.MISSING
    assert len(check.missing) == 1


@pytest.mark.parametrize(
    "variant", ["failed-store", "missing-link", "unknown-status", "wrong-trade"]
)
def test_p08_unknown_evidence_never_becomes_missing_or_verified(variant: str) -> None:
    local, read, requirement = tp_context()
    row, record = tp_order()
    local = replace(
        local,
        algos=(record,),
        journal_clients=local.journal_clients | {f.binding(row.client_id or "")},
        take_profit_requirements=(requirement,),
    )
    if variant == "unknown-status":
        row = row.model_copy(update={"status": vm.AlgoStatus.UNKNOWN})
    read = replace(
        read, segments=(replace(read.segments[0], algos=f.capture((stop(), row))), read.segments[1])
    )
    if variant == "failed-store":
        read = replace(read, segments=(replace(read.segments[0], orders=None), read.segments[1]))
    elif variant == "missing-link":
        local = replace(local, algos=())
    elif variant == "wrong-trade":
        local = replace(
            local, take_profit_requirements=(replace(requirement, trade_id="trd_" + "9" * 26),)
        )
    check = recon.take_profit_check(local, read, f.KEY)
    assert check.state is recon.TakeProfitState.UNKNOWN
    assert check.actions == ()


def test_p06_normal_store_stop_uses_normal_native_id_namespace() -> None:
    cid = "stpL00" + "3" * 26
    row = f.own_order(
        client_id=cid,
        order_id="normal-orphan",
        order_type=vm.AlgoType.STOP_MARKET,
        reduce_only=True,
    )

    def sample(at: int) -> recon.ReadSet:
        return f.read(
            at,
            segments=(
                f.packet(at, orders=f.capture((row,), at=at)),
                f.packet(at, native.scope(ContractVenue.COIN_M)),
            ),
        )

    local = f.local(
        previous_reads=(sample(18 * f.NS),), journal_clients=frozenset({f.binding(cid)})
    )
    check = recon.orphan_stop_check(local, sample(20 * f.NS), f.KEY, recon.ReconPolicy())
    assert check.actions[0].target_id == "normal-orphan"
    assert check.actions[0].target_store is vm.OrderStore.ORDER


def test_p08_foreign_tp_cannot_fulfil_current_owned_native_plan() -> None:
    local, read, requirement = tp_context()
    row, _ = tp_order()
    foreign = row.model_copy(update={"client_id": "external-tp"})
    local = replace(local, take_profit_requirements=(requirement,))
    read = replace(
        read,
        segments=(replace(read.segments[0], algos=f.capture((stop(), foreign))), read.segments[1]),
    )
    check = recon.take_profit_check(local, read, f.KEY)
    assert check.state is recon.TakeProfitState.MISSING
    assert check.actions[0].kind is recon.RepairKind.NOTIFY_AI


def test_p08_requirement_revalidates_native_plan_and_account_scope() -> None:
    local, read, requirement = tp_context()
    bad = replace(requirement, scope=native.scope(book=RiskBook.PAPER))
    with pytest.raises(ValueError, match="RECON_TP_SCOPE"):
        replace(local, take_profit_requirements=(bad,))
    local = replace(local, take_profit_requirements=(requirement,))
    object.__setattr__(local.take_profit_requirements[0].levels[0], "quantity", "0.5")
    with pytest.raises(ValueError, match=r"RECON_|validation error|quantity"):
        recon.take_profit_check(local, read, f.KEY)


def test_p08_normal_tp_needs_actual_missing_conditional_fields() -> None:
    local, read, requirement = tp_context()
    algo, record = tp_order()
    row = f.own_order(
        client_id=algo.client_id,
        order_id="normal-tp",
        quantity=D("0.5"),
        side=vm.OrderSide.SELL,
        order_type=vm.AlgoType.TAKE_PROFIT_MARKET,
        price=None,
        reduce_only=True,
    )
    local = replace(
        local,
        algos=(record,),
        journal_clients=local.journal_clients | {f.binding(row.client_id or "")},
        take_profit_requirements=(requirement,),
    )
    read = replace(
        read, segments=(replace(read.segments[0], orders=f.capture((row,))), read.segments[1])
    )
    assert recon.take_profit_check(local, read, f.KEY).state is recon.TakeProfitState.UNKNOWN
    actual_fields = recon.StopFact(
        native.scope(),
        f.KEY,
        row.order_id,
        D(120),
        "MARK_PRICE",
        price_protect=False,
        reduce_only=True,
        close_position=False,
    )
    supplied = replace(local, stop_facts=(*local.stop_facts, actual_fields))
    assert recon.take_profit_check(supplied, read, f.KEY).state is recon.TakeProfitState.VERIFIED


def test_p06_missing_current_positions_without_history_is_unknown_not_pending() -> None:
    row = stop()
    complete = flat_stop_read(20 * f.NS, row)
    read = replace(
        complete, segments=(replace(complete.segments[0], positions=None), complete.segments[1])
    )
    local = f.local(previous_reads=(), journal_clients=frozenset({f.binding(row.client_id or "")}))
    check = recon.orphan_stop_check(local, read, f.KEY, recon.ReconPolicy())
    assert check.actions == ()
    assert check.state is recon.OrphanStopState.UNKNOWN


@pytest.mark.parametrize(
    "unknown",
    [
        {"reduce_only": None},
        {"close_position": None},
        {"algo_type": vm.AlgoType.UNKNOWN},
    ],
)
def test_p08_bound_unknown_native_conditional_fact_never_becomes_missing(
    unknown: dict[str, object],
) -> None:
    local, read, requirement = tp_context()
    row, record = tp_order()
    row = row.model_copy(update=unknown)
    local = replace(
        local,
        algos=(record,),
        journal_clients=local.journal_clients | {f.binding(row.client_id or "")},
        take_profit_requirements=(requirement,),
    )
    read = replace(
        read, segments=(replace(read.segments[0], algos=f.capture((stop(), row))), read.segments[1])
    )
    check = recon.take_profit_check(local, read, f.KEY)
    assert check.state is recon.TakeProfitState.UNKNOWN
    assert check.actions == ()
