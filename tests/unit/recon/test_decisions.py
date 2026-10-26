"""E3 protection, D8/D13/D14 and H5-04 projection witnesses."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_venue_models as native
from tests.unit.execution.test_trade_table import trade
from tests.unit.recon import test_compare as f
from tests.unit.venues.test_venue_keys import permissions
from trader_domain import recon_model as recon
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType, PositionDirection, Side, WorkingType
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import HeldPosition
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
    assert not result.account.reconciled
    assert result.account.durable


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
