"""E3 native read boundaries and per-object comparisons; no runtime or gate claims."""

from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.execution import test_algo_table as algos
from tests.unit.execution import test_order_table as orders
from tests.unit.execution import test_user_events as event_cases
from tests.unit.execution import test_venue_models as native
from tests.unit.venues.test_venue_keys import permissions
from trader_domain import exec_machine as machine
from trader_domain import recon_model as recon
from trader_domain import user_events as ue
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    OrderType,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import AccountModes, PoolBalance
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import EventStamp
from trader_domain.venues import InstrumentKey, VenueId, venue_of

D = Decimal
_STREAM_ONE = D(1)
NS = 1_000_000_000
CID = "entL00" + "0" * 26
KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
FAMILY = ContractFamily.CRYPTO_PERPETUAL


class _UntrustedEvidenceList(
    list[tuple[machine.OrderRecord, machine.OrderRecord, machine.OrderEvidence]]
):
    """Explicit negative DATA; an empty list subclass is not the closed sink."""


def capture[T](
    rows: tuple[T, ...], scope: vm.VenueScope | None = None, at: int = 20 * NS
) -> recon.CapturedRead[tuple[T, ...]]:
    return recon.CapturedRead(
        native.scope() if scope is None else scope,
        at,
        vm.VenueResult(
            ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:native-read", 200), rows
        ),
        complete=True,
    )


def packet(
    at: int = 20 * NS, scope: vm.VenueScope | None = None, **changes: object
) -> recon.SegmentReads:
    scope = native.scope() if scope is None else scope
    empty: recon.CapturedRead[tuple[vm.VenueOrder, ...]] = capture((), scope, at)
    fields: dict[str, object] = {
        "scope": scope,
        "orders": empty,
        "algos": empty,
        "positions": empty,
        "fills": empty,
        "all_orders": empty,
        "balances": empty,
        "configs": empty,
        "income": empty,
    }
    fields.update(changes)
    return recon.SegmentReads(**fields)  # type: ignore[arg-type]


def read(at: int = 20 * NS, **changes: object) -> recon.ReadSet:
    fields: dict[str, object] = {
        "book": RiskBook.LIVE,
        "venue_id": VenueId.BINANCE,
        "boot_id": "boot-a",
        "started_mono_ns": at - NS,
        "observed_mono_ns": at,
        "as_of_utc_ns": 1_700_000_000_000_000_000 + at,
        "full": True,
        "segments": (packet(at), packet(at, native.scope(ContractVenue.COIN_M))),
        "sbox_sent_cids": frozenset(),
        "modes": AccountModes(one_way=True, single_asset_ok=True, trading_locked=False),
        "permissions": permissions(venue=VenueId.BINANCE),
    }
    fields.update(changes)
    return recon.ReadSet(**fields)  # type: ignore[arg-type]


def local(**changes: object) -> recon.ReconLocalState:
    fields: dict[str, object] = {"book": RiskBook.LIVE, "venue_id": VenueId.BINANCE}
    fields.update(changes)
    return recon.ReconLocalState(**fields)  # type: ignore[arg-type]


def own_order(**changes: object) -> vm.VenueOrder:
    fields: dict[str, object] = {
        "family": FAMILY,
        "client_id": CID,
        "side": Side.BUY,
        "order_type": vm.AlgoType.LIMIT,
        "status": OrderStatus.NEW,
        "quantity": D(10),
        "executed_quantity": D(0),
        "price": D(100),
        "reduce_only": False,
        "update_time_ms": 1100,
        "ownership": Ownership.OWN,
    }
    fields.update(changes)
    return native.observed_order(**fields)


@pytest.mark.parametrize("selected", ["lookup", "open", "history"])
def test_query_evidence_sink_uses_original_selected_result_without_changing_verdicts(
    selected: str,
) -> None:
    old = orders.order()
    row = own_order(
        status=OrderStatus.PARTIALLY_FILLED, executed_quantity=D(1), average_price=D(101)
    )
    assert row.client_id == CID
    outcome = ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:selected-query", 200)
    lookup = machine.ReadObservation(
        row.scope, row.key, row.family, CID, 20 * NS, vm.VenueResult(outcome, row)
    )
    p = packet(
        orders=capture((row,) if selected == "open" else ()),
        all_orders=capture((row,) if selected == "history" else ()),
        by_id=(lookup,) if selected == "lookup" else (),
    )
    source = local(orders=(old,), journal_clients=frozenset({binding()}))
    current = read(segments=(p, packet(scope=native.scope(ContractVenue.COIN_M))))
    sink: list[tuple[machine.OrderRecord, machine.OrderRecord, machine.OrderEvidence]] = []
    legacy = recon.compare(source, current)
    actual = recon.compare(source, current, order_evidence=sink)
    assert actual == legacy
    assert len(sink) == 1
    before, after, evidence = sink[0]
    assert before == old
    assert actual.order_updates == (after,)
    assert machine.apply_evidence(before, evidence)[0] == after
    assert evidence.source is machine.EvidenceSource.QUERY
    assert evidence.observed_mono_ns == current.observed_mono_ns
    assert evidence.result is not None
    assert evidence.result.snapshot == row
    assert evidence.result.snapshot is not row  # Original compare isolates input DATA.
    assert evidence.result.snapshot.average_price == D(101)
    with pytest.raises(ValueError, match="RECON_EMPTY_ORDER_EVIDENCE_DATA_SINK_REQUIRED"):
        recon.compare(source, current, order_evidence=sink)


def test_same_after_does_not_erase_the_original_query_average_price_evidence() -> None:
    source = local(orders=(orders.order(),), journal_clients=frozenset({binding()}))
    first: list[tuple[machine.OrderRecord, machine.OrderRecord, machine.OrderEvidence]] = []
    second: list[tuple[machine.OrderRecord, machine.OrderRecord, machine.OrderEvidence]] = []
    for average, sink in ((D(101), first), (D(102), second)):
        row = own_order(
            status=OrderStatus.PARTIALLY_FILLED, executed_quantity=D(1), average_price=average
        )
        recon.compare(source, read(segments=(packet(orders=capture((row,))),)), order_evidence=sink)
    assert len(first) == len(second) == 1
    assert first[0][1] == second[0][1]
    assert first[0][2] != second[0][2]
    assert first[0][2].result is not None
    assert second[0][2].result is not None
    assert first[0][2].result.snapshot is not None
    assert second[0][2].result.snapshot is not None
    assert first[0][2].result.snapshot.average_price == D(101)
    assert second[0][2].result.snapshot.average_price == D(102)


@pytest.mark.parametrize("sink", [(), {}, _UntrustedEvidenceList(), lambda: None])
def test_query_evidence_sink_refuses_non_builtin_list_data(sink: object) -> None:
    with pytest.raises(ValueError, match="RECON_EMPTY_ORDER_EVIDENCE_DATA_SINK_REQUIRED"):
        recon.compare(
            local(),
            read(),
            order_evidence=cast(
                "list[tuple[machine.OrderRecord, machine.OrderRecord, machine.OrderEvidence]]", sink
            ),
        )


def test_missing_order_observation_does_not_mint_query_evidence() -> None:
    sink: list[tuple[machine.OrderRecord, machine.OrderRecord, machine.OrderEvidence]] = []
    verdicts = recon.compare(local(orders=(orders.order(),)), read(), order_evidence=sink)
    assert verdicts.order_updates == ()
    assert sink == []


def held(**changes: object) -> vm.VenuePosition:
    fields: dict[str, object] = {
        "family": FAMILY,
        "signed_quantity": D(1),
        "entry_price": D(100),
        "mark_price": D(110),
        "liquidation_price": D(50),
        "leverage": 2,
        "margin_type": MarginType.ISOLATED,
    }
    fields.update(changes)
    return native.position(**fields)


def fill(**changes: object) -> vm.VenueFill:
    fields: dict[str, object] = {
        "scope": native.scope(),
        "key": KEY,
        "trade_id": "fill-1",
        "order_id": "o1",
        "client_id": CID,
        "side": Side.BUY,
        "quantity": D(1),
        "price": D(100),
        "commission": None,
        "commission_asset": None,
        "realized_pnl": None,
        "event_time_ms": 1100,
        "ownership": Ownership.OWN,
    }
    fields.update(changes)
    return vm.VenueFill.model_validate(fields, strict=True)


def binding(cid: str = CID) -> recon.ClientBinding:
    return recon.ClientBinding(native.scope(), KEY, cid)


def without(value: recon.SegmentReads, field: str) -> recon.SegmentReads:
    if field not in {"orders", "algos", "positions", "fills", "all_orders", "balances", "configs"}:
        raise ValueError("unknown query fixture")
    changed = replace(value)
    object.__setattr__(changed, field, None)
    return replace(changed)


def test_consistent_full_reads_plan_zero_repairs() -> None:
    result = recon.compare(local(), read())
    assert result.consistent
    assert recon.repair_plan(result).actions == ()
    assert not result.halted
    assert not result.void_live_authorization


@pytest.mark.parametrize(
    "missing", ["orders", "algos", "positions", "fills", "balances", "configs"]
)
def test_missing_reads_do_not_claim_consistent_or_place_orders(missing: str) -> None:
    p = without(packet(), missing)
    baseline = (
        local(tracked_keys=frozenset({KEY}))
        if missing in {"orders", "algos", "positions"}
        else local()
    )
    result = recon.compare(
        baseline, read(segments=(p, packet(scope=native.scope(ContractVenue.COIN_M))))
    )
    # Missing order stores must remain unknown even while a position happens to be flat.
    assert not result.consistent
    assert RiskCode.RECONCILIATION_PENDING in result.ntc
    assert all(
        a.kind
        not in {
            recon.RepairKind.PROTECT,
            recon.RepairKind.EMERGENCY_CLOSE,
            recon.RepairKind.LIQ_REDUCE,
        }
        for a in result.actions
    )


@pytest.mark.parametrize("missing", ["orders", "algos", "positions"])
def test_missing_required_read_is_unknown_on_an_account_without_tracked_keys(missing: str) -> None:
    """RP-4: no tracked key hides a failed required store read behind an empty loop."""
    p = without(packet(), missing)
    result = recon.compare(
        local(), read(segments=(p, packet(scope=native.scope(ContractVenue.COIN_M))))
    )
    assert not result.consistent
    assert RiskCode.RECONCILIATION_PENDING in result.ntc
    assert result.account_entry_hold
    unknown = [v for v in result.verdicts if v.kind is recon.ReconKind.UNKNOWN]
    assert [v.table_row for v in unknown] == ["RC-02:required-read"]
    assert unknown[0].scope == native.scope()
    assert unknown[0].key is None
    assert result.actions == ()


def test_a_missing_listing_segment_is_unknown_even_on_an_empty_account() -> None:
    result = recon.compare(local(), read(segments=(packet(),)))
    assert not result.consistent
    assert result.account_entry_hold
    assert result.ntc == (RiskCode.RECONCILIATION_PENDING,)
    assert result.actions == ()


def _unresolved(elapsed_ns: int) -> recon.ReconVerdicts:
    policy = recon.ReconPolicy()
    at = 200 * NS
    since = at - elapsed_ns
    # One listing segment is missing, so the account hold is still unresolved.
    return recon.compare(
        local(unresolved_since_mono_ns=since), read(at, segments=(packet(at),)), policy
    )


@pytest.mark.parametrize("extra_ns", [0, 1, 80 * NS])
def test_unresolved_drift_at_or_beyond_max_resolve_halts_and_fails(extra_ns: int) -> None:
    result = _unresolved(recon.ReconPolicy().max_resolve_ns + extra_ns)
    assert result.halted
    assert result.ntc == (RiskCode.RECONCILIATION_PENDING, RiskCode.RECONCILIATION_FAILED)
    assert not result.consistent


@pytest.mark.parametrize("short_ns", [1, 60 * NS])
def test_unresolved_drift_inside_max_resolve_is_pending_not_halted(short_ns: int) -> None:
    result = _unresolved(recon.ReconPolicy().max_resolve_ns - short_ns)
    assert not result.halted
    assert result.ntc == (RiskCode.RECONCILIATION_PENDING,)
    assert result.account_entry_hold


def test_resolved_account_never_halts_however_old_the_unresolved_mark() -> None:
    at = 200 * NS
    result = recon.compare(local(unresolved_since_mono_ns=0), read(at))
    assert result.consistent
    assert not result.halted
    assert result.ntc == ()
    with pytest.raises(ValueError, match="RECON_RESOLVE_WINDOW"):
        recon.compare(local(unresolved_since_mono_ns=at + 1), read(at, segments=(packet(at),)))


def account_update(
    reason: str | None, change: Decimal | None, asset: str = "USDT"
) -> ue.AccountEvent:
    row = ue.AccountBalanceUpdate(
        asset=asset, wallet_balance=None, cross_wallet_balance=None, balance_change=change
    )
    return ue.AccountEvent.model_validate(
        {
            **event_cases.event_values("ACCOUNT_UPDATE"),
            "reason_raw": reason,
            "balances": (row,),
        }
    )


def income(amount: Decimal, income_type: str = "TRANSFER", asset: str = "USDT") -> vm.VenueIncome:
    return vm.VenueIncome.model_validate(
        {
            "scope": native.scope(),
            "key": None,
            "transaction_id": "income-" + income_type,
            "income_type": income_type,
            "asset": asset,
            "amount": amount,
            "event_time_ms": 1100,
        },
        strict=True,
    )


def wallet(
    delta: Decimal,
    *,
    events: tuple[ue.AccountEvent, ...] = (),
    flows: tuple[vm.VenueIncome, ...] = (),
    at: int = 20 * NS,
    **local_changes: object,
) -> recon.ReconVerdicts:
    """Expected USDT 1000 at equity 1000: the D5 tolerance is max(0.5, 0.01) = 0.5."""
    pool = PoolBalance(
        venue=ContractVenue.USD_M,
        asset="USDT",
        wallet_balance=D(1000),
        margin_balance=D(1000),
        available_balance=D(1000),
    )
    balance = vm.VenueBalance(
        scope=native.scope(),
        asset="USDT",
        wallet_balance=D(1000) + delta,
        available_balance=D(1000),
        unrealized_pnl=None,
        update_time_ms=None,
    )
    p = packet(
        at,
        balances=capture((balance,), at=at),
        income=capture(flows, at=at),
        account_events=events,
    )
    return recon.compare(
        local(expected_pools=(pool,), equity=D(1000), **local_changes),
        read(at, segments=(p, packet(at, native.scope(ContractVenue.COIN_M)))),
    )


def _d5(result: recon.ReconVerdicts) -> list[tuple[recon.ReconKind, str]]:
    return [(v.kind, v.table_row) for v in result.verdicts if v.rule is recon.DriftRule.D5]


@pytest.mark.parametrize(
    ("events", "flows"),
    [
        ((account_update("DEPOSIT", D(100)),), ()),
        ((account_update("ASSET_TRANSFER", D(60)), account_update("FUNDING_FEE", D(40))), ()),
        ((), (income(D(100)),)),
        ((account_update("DEPOSIT", D("100.4")),), ()),
    ],
)
def test_d5_balance_change_explained_by_account_reason_or_income_is_adopted(
    events: tuple[ue.AccountEvent, ...], flows: tuple[vm.VenueIncome, ...]
) -> None:
    result = wallet(D(100), events=events, flows=flows)
    assert _d5(result) == [(recon.ReconKind.DRIFT, "RC-O09:explained")]
    assert (
        recon.RepairAction(recon.RepairKind.ADOPT_BALANCE, native.scope(), None, "USDT", None)
        in result.actions
    )
    assert RiskCode.EXCHANGE_INCONSISTENT not in result.ntc
    assert RiskCode.RECONCILIATION_PENDING not in result.ntc
    assert not result.account_entry_hold
    assert not result.halted
    assert not result.void_live_authorization


@pytest.mark.parametrize(
    ("events", "flows"),
    [
        ((), ()),
        ((account_update("DEPOSIT", D(50)),), ()),
        ((account_update("UNDOCUMENTED_REASON", D(100)),), ()),
        ((account_update(None, D(100)),), ()),
        ((account_update("DEPOSIT", None),), ()),
        ((account_update("DEPOSIT", D(100), asset="USDC"),), ()),
        ((), (income(D(100), asset="USDC"),)),
        ((), (income(D(99)),)),
    ],
)
def test_d5_unexplained_balance_drift_holds_and_is_exchange_inconsistent(
    events: tuple[ue.AccountEvent, ...], flows: tuple[vm.VenueIncome, ...]
) -> None:
    result = wallet(D(100), events=events, flows=flows)
    assert _d5(result) == [(recon.ReconKind.MISMATCH, "RC-O09")]
    assert RiskCode.EXCHANGE_INCONSISTENT in result.ntc
    assert RiskCode.RECONCILIATION_PENDING in result.ntc
    assert result.account_entry_hold
    assert not result.consistent
    assert not any(a.kind is recon.RepairKind.ADOPT_BALANCE for a in result.actions)
    assert not result.halted
    late = wallet(D(100), events=events, flows=flows, at=200 * NS, unresolved_since_mono_ns=0)
    assert late.halted
    assert RiskCode.RECONCILIATION_FAILED in late.ntc


@pytest.mark.parametrize("reason", ["WITHDRAW", "ADMIN_WITHDRAW"])
@pytest.mark.parametrize("delta", [D(-100), D(0)])
def test_d5_withdraw_event_halts_and_voids_live_whatever_the_balance(
    reason: str, delta: Decimal
) -> None:
    result = wallet(delta, events=(account_update(reason, delta),))
    assert (recon.ReconKind.MISMATCH, "RC-O09:withdraw") in _d5(result)
    assert any(v.table_row == "RC-O09:withdraw" and v.incident for v in result.verdicts)
    assert result.halted
    assert result.void_live_authorization
    assert RiskCode.WITHDRAWAL_PERMISSION_DETECTED in result.ntc
    assert not result.consistent
    deposit = wallet(delta, events=(account_update("DEPOSIT", delta),))
    assert not deposit.halted
    assert not deposit.void_live_authorization


def test_d5_account_events_are_bound_to_their_segment_and_read_window() -> None:
    coin = account_update("DEPOSIT", D(1)).model_copy(
        update={"stamp": event_cases.stamp(ContractVenue.COIN_M)}
    )
    with pytest.raises(ValueError, match="RECON_SCOPE"):
        packet(account_events=(coin,))
    # The fixture event was received at 9_000_001 ns, after this read was observed.
    early = packet(9_000_000, account_events=(account_update("DEPOSIT", D(1)),))
    with pytest.raises(ValueError, match="RECON_READ_WINDOW"):
        read(at=9_000_000, started_mono_ns=0, segments=(early,))
    assert read(at=9_000_001, started_mono_ns=0, segments=(packet(9_000_001),)).segments


INTENT = "ti_" + "7" * 26
FIRST = "entL00" + "0" * 26
SECOND = "entL01" + "1" * 26


def exposure(approved: Decimal = _STREAM_ONE, **changes: object) -> recon.IntentExposure:
    fields: dict[str, object] = {
        "intent_id": INTENT,
        "scope": native.scope(),
        "key": KEY,
        "side": Side.BUY,
        "approved_quantity": approved,
        "client_ids": frozenset({FIRST, SECOND}),
    }
    fields.update(changes)
    return recon.IntentExposure(**fields)  # type: ignore[arg-type]


def excess_case(
    rows: tuple[vm.VenueOrder, ...],
    position: Decimal | None = None,
    approved: Decimal = _STREAM_ONE,
) -> recon.ReconVerdicts:
    held_rows = () if position is None else (held(signed_quantity=position),)
    p = packet(orders=capture(rows), positions=capture(held_rows))
    return recon.compare(
        local(
            intent_exposures=(exposure(approved),),
            journal_clients=frozenset({binding(FIRST), binding(SECOND)}),
            positions=held_rows,
        ),
        read(segments=(p, packet(scope=native.scope(ContractVenue.COIN_M)))),
    )


def _o11(result: recon.ReconVerdicts) -> list[recon.ReconVerdict]:
    return [v for v in result.verdicts if v.table_row == "RC-O11"]


def test_n12_one_working_order_inside_its_approval_is_not_an_excess() -> None:
    result = excess_case((own_order(order_id="a", client_id=FIRST, quantity=D(1)),))
    assert _o11(result) == []
    assert not result.exchange_fault
    assert not any(
        a.kind in {recon.RepairKind.CANCEL_BY_ID, recon.RepairKind.REDUCE_EXCESS}
        for a in result.actions
    )


def test_n12_two_working_orders_for_one_intent_cancel_the_extra_by_id() -> None:
    rows = (
        own_order(order_id="b", client_id=SECOND, quantity=D(1)),
        own_order(order_id="a", client_id=FIRST, quantity=D(1)),
    )
    result = excess_case(rows)
    assert [(v.rule, v.kind, v.key, v.incident) for v in _o11(result)] == [
        (recon.DriftRule.D2, recon.ReconKind.MISMATCH, KEY, True)
    ]
    cancels = [a for a in result.actions if a.kind is recon.RepairKind.CANCEL_BY_ID]
    assert [(a.target_id, a.target_store) for a in cancels] == [("b", vm.OrderStore.ORDER)]
    assert not any(a.kind is recon.RepairKind.REDUCE_EXCESS for a in result.actions)
    assert KEY in result.blocked_keys
    assert RiskCode.RECONCILIATION_PENDING in result.ntc
    assert result.exchange_fault
    assert not result.consistent


@pytest.mark.parametrize(
    ("position", "reduce"), [(D("1.5"), D("0.5")), (D("0.25"), D("0.25")), (D(3), D("0.5"))]
)
def test_n12_filled_excess_is_closed_for_exactly_the_excess_within_the_position(
    position: Decimal, reduce: Decimal
) -> None:
    rows = (
        own_order(
            order_id="a",
            client_id=FIRST,
            quantity=D(1),
            executed_quantity=D(1),
            status=OrderStatus.FILLED,
        ),
        own_order(
            order_id="b",
            client_id=SECOND,
            quantity=D(1),
            executed_quantity=D("0.5"),
            status=OrderStatus.PARTIALLY_FILLED,
        ),
    )
    result = excess_case(rows, position)
    assert len(_o11(result)) == 1
    assert [
        (a.key, a.quantity) for a in result.actions if a.kind is recon.RepairKind.REDUCE_EXCESS
    ] == [(KEY, reduce)]
    # The still-working order would add more beyond the approval, so it is cancelled too.
    assert [a.target_id for a in result.actions if a.kind is recon.RepairKind.CANCEL_BY_ID] == ["b"]
    assert result.exchange_fault


@pytest.mark.parametrize("position", [None, D(0), D(-1)])
def test_n12_excess_never_flips_or_closes_an_unknown_position(position: Decimal | None) -> None:
    rows = (
        own_order(
            order_id="a",
            client_id=FIRST,
            quantity=D(2),
            executed_quantity=D(2),
            status=OrderStatus.FILLED,
        ),
    )
    result = excess_case(rows, position)
    assert len(_o11(result)) == 1
    assert not any(a.kind is recon.RepairKind.REDUCE_EXCESS for a in result.actions)
    assert RiskCode.UNKNOWN_POSITION_STATE in result.ntc
    assert result.exchange_fault


def test_n12_missing_order_store_proves_no_excess() -> None:
    p = without(packet(), "orders")
    result = recon.compare(
        local(intent_exposures=(exposure(),)),
        read(segments=(p, packet(scope=native.scope(ContractVenue.COIN_M)))),
    )
    assert _o11(result) == []
    assert not any(a.kind is recon.RepairKind.CANCEL_BY_ID for a in result.actions)


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"intent_id": "ti_short"}, "RECON_EXPOSURE_INTENT"),
        ({"side": Side.UNKNOWN}, "RECON_EXPOSURE_SIDE"),
        ({"client_ids": frozenset()}, "RECON_EXPOSURE_CLIENTS"),
        ({"client_ids": frozenset({"stpL00" + "0" * 26})}, "RECON_EXPOSURE_ROLE"),
        ({"client_ids": frozenset({"entP00" + "0" * 26})}, "RECON_CLIENT_BOOK"),
    ],
)
def test_n12_exposure_binding_is_explicit_and_entry_only(
    changes: dict[str, object], error: str
) -> None:
    with pytest.raises(ValueError, match=error):
        exposure(**changes)  # type: ignore[arg-type]


def test_n12_one_client_id_cannot_belong_to_two_intents() -> None:
    other = exposure(intent_id="ti_" + "8" * 26, client_ids=frozenset({SECOND}))
    with pytest.raises(ValueError, match="RECON_DUPLICATE_EXPOSURE"):
        local(intent_exposures=(exposure(), other))


def test_open_order_absence_never_rewrites_e2_as_absent() -> None:
    old = orders.order()
    result = recon.compare(local(orders=(old,)), read())
    assert old.state is orders.S.SENT
    assert result.order_updates == ()
    assert any(
        v.kind is recon.ReconKind.UNKNOWN and v.table_row == "RC-D09" for v in result.verdicts
    )


@pytest.mark.parametrize(
    ("status", "executed", "table"),
    [
        (OrderStatus.FILLED, D(10), "RC-D01"),
        (OrderStatus.PARTIALLY_FILLED, D(1), "RC-D02"),
        (OrderStatus.CANCELED, D(1), "RC-D03"),
        (OrderStatus.CANCELED, D(0), "RC-D04"),
        (OrderStatus.REJECTED, D(0), "RC-D05"),
        (OrderStatus.UNKNOWN, D(0), "RC-D11"),
    ],
)
def test_normal_decisions_reuse_e2_state_transitions(
    status: OrderStatus, executed: Decimal, table: str
) -> None:
    old = orders.order()
    p = packet(orders=capture((own_order(status=status, executed_quantity=executed),)))
    result = recon.compare(
        local(orders=(old,), journal_clients=frozenset({binding()})),
        read(segments=(p, packet(scope=native.scope(ContractVenue.COIN_M)))),
    )
    assert any(v.table_row == table and v.client_id == CID for v in result.verdicts)
    if status is not OrderStatus.UNKNOWN:
        assert result.order_updates[0].cumulative_quantity == executed
    assert old.cumulative_quantity == 0


def test_canonical_order_quantity_and_family_must_match_the_journal() -> None:
    p = packet(orders=capture((own_order(quantity=D(11)),)))
    result = recon.compare(local(orders=(orders.order(),)), read(segments=(p,)))
    assert any(
        v.rule is recon.DriftRule.D1 and v.kind is recon.ReconKind.MISMATCH for v in result.verdicts
    )
    assert result.order_updates == ()


def test_native_rows_are_isolated_at_capture_and_again_at_public_boundary() -> None:
    row = held()
    p = packet(positions=capture((row,)))
    object.__setattr__(row, "signed_quantity", D(999))
    assert p.positions is not None
    assert p.positions.result.snapshot is not None
    assert p.positions.result.snapshot[0].signed_quantity == 1
    object.__setattr__(p.positions.result.snapshot[0], "signed_quantity", "1")
    with pytest.raises(ValueError, match=r"RECON_|validation error|wallet"):
        read(segments=(p,))


@pytest.mark.parametrize("tamper", ["missing", "enum", "nested-scope", "key-kind", "foreign-book"])
def test_constructed_or_mutated_native_instances_are_not_validation_proof(tamper: str) -> None:
    row = own_order()
    if tamper == "missing":
        object.__delattr__(row, "key")
    elif tamper == "enum":
        row = row.model_copy(update={"status": "NEW"})
    elif tamper == "nested-scope":
        object.__setattr__(row.scope, "book", "LIVE")
    elif tamper == "key-kind":
        object.__setattr__(row.key, "segment", "USD_M")
    else:
        row = row.model_copy(update={"scope": native.scope(book=RiskBook.PAPER)})
    result = vm.VenueResult(
        ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:bad-instance", 200), (own_order(),)
    )
    object.__setattr__(result, "snapshot", (row,))
    with pytest.raises(ValueError, match=r"RECON_|scope|book|instance"):
        packet(orders=recon.CapturedRead(native.scope(), 20 * NS, result, complete=True))


def test_wrong_row_type_in_an_empty_or_partial_query_is_rejected() -> None:
    with pytest.raises(ValueError, match="SNAPSHOT_TYPE"):
        packet(orders=capture((held(),)))
    incomplete = replace(capture((own_order(),)), complete=False)
    result = recon.compare(
        local(orders=(orders.order(),)), read(segments=(packet(orders=incomplete),))
    )
    assert not result.consistent
    assert result.order_updates == ()


def test_duplicate_native_fill_ids_are_not_counted_twice() -> None:
    p = packet(fills=capture((fill(), fill())))
    with pytest.raises(ValueError, match="DUPLICATE_NATIVE_ID"):
        recon.compare(local(), read(segments=(p,)))


def test_unexplained_position_is_frozen_and_never_automatically_protected_or_closed() -> None:
    p = packet(positions=capture((held(),)))
    result = recon.compare(local(tracked_keys=frozenset({KEY})), read(segments=(p,)))
    assert RiskCode.UNKNOWN_POSITION_STATE in result.ntc
    assert KEY in result.blocked_keys
    assert all(
        a.kind not in {recon.RepairKind.PROTECT, recon.RepairKind.EMERGENCY_CLOSE}
        for a in result.actions
    )


def test_foreign_order_on_held_instrument_is_never_canceled() -> None:
    p = packet(
        orders=capture((own_order(client_id="external-order", ownership=Ownership.FOREIGN),))
    )
    result = recon.compare(local(held_keys=frozenset({KEY})), read(segments=(p,)))
    assert KEY in result.blocked_keys
    assert all(a.kind is not recon.RepairKind.CANCEL_BY_ID for a in result.actions)


def test_rc12_cross_type_cut_uses_exchange_event_e_and_never_transaction_t() -> None:
    stamp = EventStamp(
        scope=native.scope(),
        received_mono_ns=20 * NS,
        received_utc_ns=3000 * 1_000_000,
        event_time_ms=2001,
        transaction_time_ms=1,
    )
    assert recon.event_after_snapshot(stamp, native.scope(), 2000 * 1_000_000) is True
    earlier = stamp.model_copy(update={"event_time_ms": 1999, "transaction_time_ms": 9999})
    assert recon.event_after_snapshot(earlier, native.scope(), 2000 * 1_000_000) is False
    unknown = stamp.model_copy(update={"event_time_ms": None})
    assert recon.event_after_snapshot(unknown, native.scope(), 2000 * 1_000_000) is None


# RC12 new inputs deliberately use per-query cuts, not read().as_of_utc_ns.
def stream_epoch() -> recon.StreamEpoch:
    return recon.StreamEpoch(native.scope(), "boot-a", 1, 5 * NS)


def stream_cut() -> recon.SnapshotCut:
    return recon.SnapshotCut(
        stream_epoch(), 10 * NS, 20 * NS, 1900_000_000, 2000_000_000, 2000_000_000
    )


def stream_order(
    *,
    event_ms: int | None = 2001,
    transaction_ms: int = 1990,
    trade_ms: int = 1120,
    quantity: Decimal = _STREAM_ONE,
    status: OrderStatus = OrderStatus.PARTIALLY_FILLED,
    received: int = 21 * NS,
) -> ue.OrderEvent:
    values = event_cases.order_values()
    values.update(
        stamp=EventStamp(
            scope=native.scope(),
            received_mono_ns=received,
            received_utc_ns=2100_000_000,
            event_time_ms=event_ms,
            transaction_time_ms=transaction_ms,
        ),
        order_id="000123",
        client_id=CID,
        original_quantity=D(10),
        last_quantity=quantity,
        cumulative_quantity=quantity,
        last_price=D(100),
        order_price=D(100),
        average_price=D(100),
        status=status,
        exchange_status=status.value,
        side=Side.BUY,
        order_type=OrderType.LIMIT,
        order_trade_time_ms=trade_ms,
        execution_type="NEW" if status is OrderStatus.NEW else "TRADE",
        commission=D(1),
    )
    return ue.OrderEvent.model_validate(values, strict=True)


def stream_packet(events: tuple[recon.BufferedEvent, ...] = ()) -> recon.BufferedStreamInput:
    row = own_order()
    observation = machine.ReadObservation(
        native.scope(),
        KEY,
        FAMILY,
        CID,
        20 * NS,
        vm.VenueResult(ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:query", 200), row),
    )
    snapshot = recon.OrderStreamSnapshot(orders.order(), observation, stream_cut())
    return recon.BufferedStreamInput(stream_epoch(), (snapshot,), (), (), events)


def buffered(event: recon.BufferedNativeEvent) -> recon.BufferedEvent:
    return recon.BufferedEvent(stream_epoch(), event)


def joined(packet: recon.BufferedStreamInput) -> recon.BufferedStreamJoin:
    return recon.join_buffered_stream(packet, 22 * NS, recon.BufferJoinLimits(100 * NS, 100 * NS))


def test_rc12_applies_later_order_and_preserves_rest_and_native_effects() -> None:
    event = buffered(stream_order())
    result = joined(stream_packet((event,)))
    assert result.orders[0].state is machine.OrderState.PARTIALLY_FILLED
    assert result.orders[0].cumulative_quantity == D(1)
    assert result.authoritative_orders[0].read.result.snapshot == own_order()
    assert result.events == (event,)
    assert result.unresolved
    assert any(
        effect.kind is machine.EffectKind.PROTECT_FILL
        for row in result.reducer_effects
        for effect in row.order_effects
    )
    assert result.notes[-1].code is recon.StreamJoinCode.NATIVE_UNRESOLVED


@pytest.mark.parametrize("exchange_e", [1999, 2000])
def test_rc12_e_at_or_before_its_read_cut_supersedes_even_later_t(exchange_e: int) -> None:
    event = buffered(stream_order(event_ms=exchange_e, transaction_ms=9000, trade_ms=9000))
    result = joined(stream_packet((event,)))
    assert result.orders[0].cumulative_quantity == D(0)
    assert result.orders[0].state is machine.OrderState.ACKED
    assert result.notes[-1].code is recon.StreamJoinCode.SUPERSEDED
    assert result.events == (event,)
    assert not result.unresolved


def test_rc12_e_inclusion_does_not_rewrite_e2_native_transaction_priority() -> None:
    event = stream_order(event_ms=2001, transaction_ms=1000, trade_ms=1000)
    packet = stream_packet((buffered(event),))
    base = packet.orders[0]
    seeded, _ = machine.apply_evidence(
        base.record,
        machine.OrderEvidence(
            machine.EvidenceSource.QUERY,
            base.read.scope,
            base.read.key,
            base.read.family,
            CID,
            20 * NS,
            result=base.read.result,
        ),
    )
    expected, effects = machine.apply_evidence(
        seeded,
        machine.OrderEvidence(
            machine.EvidenceSource.STREAM, event.stamp.scope, KEY, FAMILY, CID, 21 * NS, event=event
        ),
    )
    result = joined(packet)
    assert result.orders == (expected,)
    assert result.reducer_effects[-1].order_effects == effects
    assert result.notes[-1].code is not recon.StreamJoinCode.SUPERSEDED
    assert result.events[0].event.stamp.event_time_ms == 2001
    assert isinstance(result.events[0].event, ue.OrderEvent)
    assert result.events[0].event.order_trade_time_ms == 1000


@pytest.mark.parametrize("missing", ["epoch", "generation", "buffer-start", "cut", "cut-epoch"])
def test_rc12_missing_owner_context_is_unknown_and_event_is_retained(missing: str) -> None:
    packet = stream_packet((buffered(stream_order()),))
    if missing == "epoch":
        packet = replace(packet, epoch=None)
    elif missing in {"generation", "buffer-start"}:
        epoch = (
            replace(stream_epoch(), generation=None)
            if missing == "generation"
            else replace(stream_epoch(), buffering_started_mono_ns=None)
        )
        packet = replace(packet, epoch=epoch)
    else:
        cut = None if missing == "cut" else replace(stream_cut(), epoch=None)
        packet = replace(packet, orders=(replace(packet.orders[0], cut=cut),))
    result = joined(packet)
    assert result.unresolved
    assert result.orders[0].cumulative_quantity == D(0)
    assert len(result.events) == 1
    assert result.notes[-1].code in {
        recon.StreamJoinCode.UNKNOWN_CONTEXT,
        recon.StreamJoinCode.UNKNOWN_CUT,
    }
    assert not any(note.code is recon.StreamJoinCode.APPLIED for note in result.notes)


@pytest.mark.parametrize("change", ["generation", "boot", "book", "segment"])
def test_rc12_foreign_stream_context_never_crosses_snapshot_binding(change: str) -> None:
    event = stream_order()
    epoch = stream_epoch()
    if change == "generation":
        epoch = replace(epoch, generation=2)
    elif change == "boot":
        epoch = replace(epoch, boot_id="boot-b")
    else:
        scope = (
            native.scope(ContractVenue.COIN_M)
            if change == "segment"
            else native.scope().model_copy(update={"book": RiskBook.PAPER})
        )
        # Native event with a different book is well formed; cross-segment key must also match.
        values = event.model_dump(mode="python")
        values["stamp"] = EventStamp(
            scope=scope,
            received_mono_ns=21 * NS,
            received_utc_ns=2100_000_000,
            event_time_ms=2001,
            transaction_time_ms=1990,
        )
        values["key"] = InstrumentKey(
            scope.segment, "BTCUSD_PERP" if change == "segment" else "BTCUSDT"
        )
        event = ue.OrderEvent.model_validate(values, strict=True)
    wrapped = recon.BufferedEvent(epoch, event)
    result = joined(stream_packet((wrapped,)))
    assert result.unresolved
    assert result.notes[-1].code is recon.StreamJoinCode.UNKNOWN_CONTEXT
    assert result.orders[0].cumulative_quantity == D(0)
    assert result.events == (wrapped,)


def test_rc12_no_query_cut_can_be_replaced_by_later_packet_completion() -> None:
    with pytest.raises(ValueError, match="RECON_QUERY_CUT"):
        replace(stream_cut(), cut_utc_ns=3000_000_000)
    packet = stream_packet((buffered(stream_order()),))
    invalid_receipt = replace(stream_cut(), received_mono_ns=21 * NS)
    result = joined(replace(packet, orders=(replace(packet.orders[0], cut=invalid_receipt),)))
    assert result.unresolved
    assert result.notes[-1].code is recon.StreamJoinCode.UNKNOWN_CUT
    assert result.orders[0].cumulative_quantity == 0


@pytest.mark.parametrize("source", ["read", "event", "future-event", "query-before-buffer"])
def test_rc12_stale_or_incoherent_sources_do_not_apply(source: str) -> None:
    packet = stream_packet((buffered(stream_order()),))
    limits = recon.BufferJoinLimits(
        NS if source == "read" else 100 * NS, NS // 2 if source == "event" else 100 * NS
    )
    if source == "future-event":
        packet = replace(packet, events=(buffered(stream_order(received=23 * NS)),))
    elif source == "query-before-buffer":
        epoch = replace(stream_epoch(), buffering_started_mono_ns=11 * NS)
        packet = replace(
            packet,
            epoch=epoch,
            orders=(replace(packet.orders[0], cut=replace(stream_cut(), epoch=epoch)),),
            events=(recon.BufferedEvent(epoch, stream_order()),),
        )
    result = recon.join_buffered_stream(packet, 22 * NS, limits)
    assert result.unresolved
    assert result.orders[0].cumulative_quantity == 0
    assert len(result.events) == 1
    assert result.notes[-1].code in {
        recon.StreamJoinCode.STALE_SOURCE,
        recon.StreamJoinCode.UNKNOWN_CUT,
    }


def test_rc12_missing_e_never_falls_back_to_t_or_receive_time() -> None:
    result = joined(stream_packet((buffered(stream_order(event_ms=None, transaction_ms=3000)),)))
    assert result.unresolved
    assert result.notes[-1].code is recon.StreamJoinCode.UNKNOWN_TIME
    assert result.orders[0].cumulative_quantity == 0
    assert result.events[0].event.stamp.event_time_ms is None


def test_rc12_duplicate_financial_identity_does_not_credit_quantity_twice() -> None:
    first = buffered(stream_order())
    second = buffered(stream_order(received=22 * NS))
    result = joined(stream_packet((second, first)))
    assert result.orders[0].cumulative_quantity == 1
    assert len(result.events) == 2
    assert [note.code for note in result.notes].count(recon.StreamJoinCode.NATIVE_UNRESOLVED) == 1
    assert result.notes[-1].code is recon.StreamJoinCode.DUPLICATE
    quantities = [
        effect.quantity
        for row in result.reducer_effects
        for effect in row.order_effects
        if effect.kind is machine.EffectKind.PROTECT_FILL
    ]
    assert quantities == [D(1)]


def test_rc12_conflicting_same_identity_is_retained_without_arbitrary_winner() -> None:
    first = stream_order()
    values: dict[str, object] = {name: getattr(first, name) for name in ue.OrderEvent.model_fields}
    values["commission"] = D(2)
    conflict = ue.OrderEvent.model_validate(values, strict=True)
    result = joined(stream_packet((buffered(first), buffered(conflict))))
    assert result.unresolved
    assert result.orders[0].cumulative_quantity == 0
    assert len(result.events) == 2
    assert all(
        note.code is recon.StreamJoinCode.CONFLICTING_DUPLICATE and note.incident
        for note in result.notes[-2:]
    )


def test_rc12_terminal_rest_state_never_regresses_on_later_conflicting_stream() -> None:
    packet = stream_packet((buffered(stream_order(quantity=D(0), status=OrderStatus.NEW)),))
    base = packet.orders[0]
    final = own_order(status=OrderStatus.FILLED, executed_quantity=D(10))
    packet = replace(
        packet,
        orders=(
            replace(
                base, read=replace(base.read, result=replace(base.read.result, snapshot=final))
            ),
        ),
    )
    result = joined(packet)
    assert result.orders[0].state is machine.OrderState.FILLED
    assert result.orders[0].cumulative_quantity == 10
    assert result.unresolved
    assert result.notes[-1].incident
    assert any(
        effect.kind is machine.EffectKind.INCIDENT
        for row in result.reducer_effects
        for effect in row.order_effects
    )


@pytest.mark.parametrize(("tag", "kind"), event_cases.EVENTS[2:])
def test_rc12_partial_and_lifecycle_events_are_preserved_without_full_projection(
    tag: str,
    kind: type[
        ue.AccountEvent
        | ue.ConfigEvent
        | ue.MarginCallEvent
        | ue.TradeLiteHint
        | ue.ListenKeyExpired
        | ue.StreamState
    ],
) -> None:
    values = event_cases.event_values(tag)
    values["stamp"] = EventStamp(
        scope=native.scope(),
        received_mono_ns=21 * NS,
        received_utc_ns=2100_000_000,
        event_time_ms=None if tag == "STREAM_STATE" else 2001,
        transaction_time_ms=None if tag == "STREAM_STATE" else 1990,
    )
    event = buffered(kind.model_validate(values, strict=True))
    result = joined(stream_packet((event,)))
    assert result.events == (event,)
    assert result.unresolved
    assert result.confirmed_fills == ()
    assert result.orders[0].cumulative_quantity == 0
    expected = (
        recon.StreamJoinCode.FULL_RESYNC
        if tag in {"STREAM_STATE", "listenKeyExpired", "MARGIN_CALL"}
        else recon.StreamJoinCode.UNSUPPORTED_PROJECTION
    )
    assert result.notes[-1].code is expected


def test_rc12_fills_rest_commission_remains_authoritative_not_stream_fee() -> None:
    packet = stream_packet((buffered(stream_order()),))
    definitive = fill(commission=D(2), commission_asset="USDT")
    snapshot = recon.FillStreamSnapshot(capture((definitive,)), stream_cut())
    result = joined(replace(packet, fills=(snapshot,)))
    assert result.confirmed_fills == (definitive,)
    assert result.confirmed_fills[0].commission == D(2)
    provisional = result.events[0].event
    assert isinstance(provisional, ue.OrderEvent)
    assert provisional.commission == D(1)
    assert result.authoritative_fills == (snapshot,)


def test_rc12_algo_uses_native_reducer_without_fabricated_exchange_time() -> None:
    own = algos.record()
    query = algos.observation(own, observed=20 * NS)
    assert query.result is not None
    read = machine.ReadObservation(
        own.scope, own.key, own.family, own.client_id, 20 * NS, query.result
    )
    native_stream = algos.observation(
        own, AlgoStatus.TRIGGERING, source=machine.EvidenceSource.STREAM, observed=21 * NS
    )
    assert native_stream.event is not None
    values: dict[str, object] = {
        name: getattr(native_stream.event, name) for name in ue.AlgoEvent.model_fields
    }
    values["stamp"] = EventStamp(
        scope=own.scope,
        received_mono_ns=21 * NS,
        received_utc_ns=2100_000_000,
        event_time_ms=2001,
        transaction_time_ms=1990,
    )
    event = ue.AlgoEvent.model_validate(values, strict=True)
    snapshot = recon.AlgoStreamSnapshot(own, read, stream_cut())
    packet = recon.BufferedStreamInput(stream_epoch(), (), (snapshot,), (), (buffered(event),))
    seeded, _ = machine.apply_algo_evidence(own, query)
    expected, effects = machine.apply_algo_evidence(seeded, replace(native_stream, event=event))
    result = joined(packet)
    assert result.algos == (expected,)
    assert result.reducer_effects[-1].algo_effects == effects
    assert result.events[0].event.stamp.event_time_ms == 2001
    assert result.algos[0].last_exchange_ms == seeded.last_exchange_ms


def test_rc12_failed_native_query_binding_cannot_supply_a_stream_baseline() -> None:
    packet = stream_packet((buffered(stream_order()),))
    base = packet.orders[0]
    alien = replace(base.read, client_id="entL00" + "1" * 26)
    result = joined(replace(packet, orders=(replace(base, read=alien),)))
    assert result.unresolved
    assert result.orders[0] == base.record
    assert not any(note.code is recon.StreamJoinCode.APPLIED for note in result.notes)
    assert result.events == packet.events


def test_rc12_public_boundary_revalidates_mutated_nested_native_models_and_isolates() -> None:
    event = stream_order()
    packet = stream_packet((buffered(event),))
    result = joined(packet)
    object.__setattr__(event, "cumulative_quantity", D(9))
    assert isinstance(result.events[0].event, ue.OrderEvent)
    assert result.events[0].event.cumulative_quantity == 1
    object.__setattr__(packet.events[0].event.stamp, "received_mono_ns", True)
    with pytest.raises(ValueError, match=r"RECON_|validation error"):
        joined(packet)


def test_rc12_unrecognized_native_model_is_rejected_and_empty_unknown_context_is_unknown() -> None:
    with pytest.raises(ValueError, match="RECON_UNRECOGNIZED_EVENT_MODEL"):
        recon.BufferedEvent(stream_epoch(), own_order())  # type: ignore[arg-type]
    empty = recon.BufferedStreamInput(None, (), (), (), ())
    assert joined(empty).unresolved


def test_rc12_cross_type_order_uses_e_even_when_transaction_and_receiver_reverse() -> None:
    first_values = event_cases.event_values("ACCOUNT_UPDATE")
    first_values["stamp"] = EventStamp(
        scope=native.scope(),
        received_mono_ns=22 * NS,
        received_utc_ns=2100_000_000,
        event_time_ms=2001,
        transaction_time_ms=9000,
    )
    second_values = event_cases.event_values("ACCOUNT_CONFIG_UPDATE")
    second_values["stamp"] = EventStamp(
        scope=native.scope(),
        received_mono_ns=21 * NS,
        received_utc_ns=2100_000_000,
        event_time_ms=2002,
        transaction_time_ms=1000,
    )
    first = buffered(ue.AccountEvent.model_validate(first_values, strict=True))
    second = buffered(ue.ConfigEvent.model_validate(second_values, strict=True))
    result = joined(stream_packet((second, first)))
    assert result.events == (first, second)
    assert tuple(note.buffered for note in result.notes[-2:]) == (first, second)
    assert result.unresolved
    assert result.orders[0].cumulative_quantity == 0


def test_rc12_partial_account_fields_are_not_invented_as_complete_position() -> None:
    values = event_cases.event_values("ACCOUNT_UPDATE")
    values.update(
        stamp=EventStamp(
            scope=native.scope(),
            received_mono_ns=21 * NS,
            received_utc_ns=2100_000_000,
            event_time_ms=2001,
            transaction_time_ms=1990,
        ),
        positions=(event_cases.position_update(),),
    )
    partial = buffered(ue.AccountEvent.model_validate(values, strict=True))
    result = joined(stream_packet((partial,)))
    assert result.unresolved
    assert result.events == (partial,)
    assert result.notes[-1].code is recon.StreamJoinCode.UNSUPPORTED_PROJECTION
    assert result.orders[0].cumulative_quantity == 0
    assert result.confirmed_fills == ()


@pytest.mark.parametrize("change", ["unknown-result", "incomplete-fills", "missing-fills-cut"])
def test_rc12_unavailable_rest_facts_are_not_zero_or_authoritative_fees(change: str) -> None:
    packet = stream_packet((buffered(stream_order()),))
    if change == "unknown-result":
        base = packet.orders[0]
        failed: vm.VenueResult[vm.VenueOrder] = vm.VenueResult(
            ClassifiedOutcome(OutcomeClass.INDETERMINATE, "synthetic:unknown", None), None
        )
        packet = replace(packet, orders=(replace(base, read=replace(base.read, result=failed)),))
    else:
        read = capture((fill(commission=D(2), commission_asset="USDT"),))
        if change == "incomplete-fills":
            read = replace(read, complete=False)
        packet = replace(
            packet,
            fills=(
                recon.FillStreamSnapshot(
                    read, None if change == "missing-fills-cut" else stream_cut()
                ),
            ),
        )
    result = joined(packet)
    assert result.unresolved
    assert result.confirmed_fills == ()
    assert result.events == packet.events
    if change == "unknown-result":
        assert result.orders[0].cumulative_quantity == 0


def test_rc12_malformed_epoch_kind_and_forged_cut_are_revalidated_on_entry() -> None:
    with pytest.raises(ValueError, match="RECON_TIME"):
        replace(stream_epoch(), generation=True)
    packet = stream_packet((buffered(stream_order()),))
    assert packet.orders[0].cut is not None
    object.__setattr__(packet.orders[0].cut, "cut_utc_ns", True)
    with pytest.raises(ValueError, match="RECON_TIME"):
        joined(packet)


@pytest.mark.parametrize("conflict", [False, True])
def test_rc12_overlapping_rest_fill_reads_never_double_count_or_choose_conflicting_fees(
    conflict: bool,
) -> None:
    first = fill(commission=D(2), commission_asset="USDT")
    second = fill(commission=D(3) if conflict else D(2), commission_asset="USDT")
    snapshots = (
        recon.FillStreamSnapshot(capture((first,)), stream_cut()),
        recon.FillStreamSnapshot(capture((second,)), stream_cut()),
    )
    result = joined(replace(stream_packet(), fills=snapshots))
    assert result.authoritative_fills == snapshots
    assert result.confirmed_fills == (() if conflict else (first,))
    assert result.unresolved is conflict
    if conflict:
        assert result.notes[-1].code is recon.StreamJoinCode.CONFLICTING_DUPLICATE
        assert result.notes[-1].incident


def test_rc12_rejected_order_baseline_cannot_borrow_algo_store_admission() -> None:
    conditional = algos.record()
    normal = orders.order(client_id=conditional.client_id)
    row = own_order(client_id=conditional.client_id)
    # Native models permit this same own CID in the two separate stores. The
    # ORDER query itself is rejected by E2 because its read binding is different.
    bad_order_read = machine.ReadObservation(
        normal.scope,
        normal.key,
        normal.family,
        CID,
        20 * NS,
        vm.VenueResult(ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:query", 200), row),
    )
    bad_order = recon.OrderStreamSnapshot(normal, bad_order_read, stream_cut())
    algo_query = algos.observation(conditional, observed=20 * NS)
    assert algo_query.result is not None
    good_algo_read = machine.ReadObservation(
        conditional.scope,
        conditional.key,
        conditional.family,
        conditional.client_id,
        20 * NS,
        algo_query.result,
    )
    good_algo = recon.AlgoStreamSnapshot(conditional, good_algo_read, stream_cut())
    normal_event = stream_order()
    event_values: dict[str, object] = {
        name: getattr(normal_event, name) for name in ue.OrderEvent.model_fields
    }
    event_values["client_id"] = conditional.client_id
    event = buffered(ue.OrderEvent.model_validate(event_values, strict=True))
    packet = recon.BufferedStreamInput(stream_epoch(), (bad_order,), (good_algo,), (), (event,))
    result = joined(packet)
    assert result.unresolved
    assert result.orders == (normal,)
    assert all(row.order_effects == () for row in result.reducer_effects)
    expected_algo, _ = machine.apply_algo_evidence(conditional, algo_query)
    assert result.algos == (expected_algo,)
    assert result.events == (event,)


def test_rc12_rejected_algo_baseline_cannot_borrow_order_store_admission() -> None:
    conditional = algos.record()
    normal = orders.order(client_id=conditional.client_id)
    normal_row = own_order(client_id=conditional.client_id)
    good_order_read = machine.ReadObservation(
        normal.scope,
        normal.key,
        normal.family,
        normal.client_id,
        20 * NS,
        vm.VenueResult(
            ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:query", 200), normal_row
        ),
    )
    good_order = recon.OrderStreamSnapshot(normal, good_order_read, stream_cut())
    algo_query = algos.observation(conditional, observed=20 * NS)
    assert algo_query.result is not None
    bad_algo_read = machine.ReadObservation(
        conditional.scope, conditional.key, conditional.family, CID, 20 * NS, algo_query.result
    )
    bad_algo = recon.AlgoStreamSnapshot(conditional, bad_algo_read, stream_cut())
    native_stream = algos.observation(
        conditional,
        AlgoStatus.TRIGGERED,
        source=machine.EvidenceSource.STREAM,
        observed=21 * NS,
        child=algos.CHILD_ID,
    )
    assert native_stream.event is not None
    event_values: dict[str, object] = {
        name: getattr(native_stream.event, name) for name in ue.AlgoEvent.model_fields
    }
    event_values["stamp"] = EventStamp(
        scope=conditional.scope,
        received_mono_ns=21 * NS,
        received_utc_ns=2100_000_000,
        event_time_ms=2001,
        transaction_time_ms=1990,
    )
    event = buffered(ue.AlgoEvent.model_validate(event_values, strict=True))
    packet = recon.BufferedStreamInput(stream_epoch(), (good_order,), (bad_algo,), (), (event,))
    result = joined(packet)
    assert result.unresolved
    assert result.algos == (conditional,)
    assert all(row.algo_effects == () for row in result.reducer_effects)
    normal_query = machine.OrderEvidence(
        machine.EvidenceSource.QUERY,
        normal.scope,
        normal.key,
        normal.family,
        normal.client_id,
        20 * NS,
        result=good_order_read.result,
    )
    expected_order, _ = machine.apply_evidence(normal, normal_query)
    assert result.orders == (expected_order,)
    assert result.events == (event,)


def history_order(segment: ContractVenue = ContractVenue.OKX_SWAP) -> machine.OrderRecord:
    scope = vm.VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)
    return orders.order(
        state=machine.OrderState.UNKNOWN,
        scope=scope,
        key=InstrumentKey(segment, "BTCUSDT"),
        pre_dispatch_position=orders.position(scope),
    )


def history_sample(
    order: machine.OrderRecord, at: int = 20 * NS, exchange_ms: int = 7_300_000
) -> recon.AbsenceHistorySample:
    epoch = recon.StreamEpoch(order.scope, "boot-history", 1, 5 * NS)
    cut = recon.SnapshotCut(
        epoch,
        at - NS,
        at,
        (exchange_ms - 1) * 1_000_000,
        exchange_ms * 1_000_000,
        exchange_ms * 1_000_000,
    )
    history: list[recon.CoveredHistory] = []
    for kind in recon.HistoryKind:
        since = (
            100_000
            if kind is recon.HistoryKind.ORDERS and order.scope.venue_id is VenueId.OKX
            else 1000
        )
        read: recon.CapturedRead[tuple[vm.VenueOrder, ...]] = replace(
            capture((), order.scope, at), since_exchange_ms=1000
        )
        history.append(recon.CoveredHistory(kind, read, cut, since, exchange_ms))
    return recon.AbsenceHistorySample(epoch, tuple(history))


def history_assessment(
    order: machine.OrderRecord, samples: tuple[recon.AbsenceHistorySample, ...]
) -> recon.AbsenceHistoryAssessment:
    return recon.assess_absence_history(
        order, samples, 23 * NS, recon.BufferJoinLimits(100 * NS, 100 * NS)
    )


def history_pair(order: machine.OrderRecord) -> tuple[recon.AbsenceHistorySample, ...]:
    return history_sample(order), history_sample(order, 22 * NS, 7_300_001)


def test_okx_expired_unfilled_cancel_history_needs_both_covered_fill_sources() -> None:
    order = history_order()
    samples = history_pair(order)
    result = history_assessment(order, samples)
    assert result.state is recon.AbsenceHistoryState.HISTORY_CLEAR
    assert order.state is machine.OrderState.UNKNOWN
    assert result.orders == ()
    assert result.fills == ()
    assert "NATIVE_E2_TRANSITION_STILL_REQUIRED" in result.reasons[0]
    for missing in (recon.HistoryKind.FILLS, recon.HistoryKind.FILLS_ARCHIVE):
        weaker = tuple(
            replace(s, histories=tuple(h for h in s.histories if h.kind is not missing))
            for s in samples
        )
        assert history_assessment(order, weaker).state is recon.AbsenceHistoryState.UNKNOWN


@pytest.mark.parametrize(
    "gap", ["partial", "failed", "since", "until", "cut", "scope", "epoch", "stale"]
)
def test_okx_empty_fills_with_unknown_coverage_never_prove_clear_history(gap: str) -> None:
    order = history_order()
    first, second = history_pair(order)
    changed = []
    for original in second.histories:
        history = original
        if history.kind is not recon.HistoryKind.FILLS_ARCHIVE:
            changed.append(history)
            continue
        if gap == "partial":
            history = replace(history, read=replace(history.read, complete=False))
        elif gap == "failed":
            native_read = cast("recon.CapturedRead[tuple[vm.VenueFill, ...]]", history.read)
            failed: vm.VenueResult[tuple[vm.VenueFill, ...]] = vm.VenueResult(
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, "synthetic:failed", None), None
            )
            history = replace(history, read=replace(native_read, result=failed))
        elif gap == "since":
            history = replace(history, coverage_since_ms=1001)
        elif gap == "until":
            history = replace(history, coverage_until_ms=7_300_000)
        elif gap == "cut":
            history = replace(history, cut=None)
        elif gap == "scope":
            scope = vm.VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.OKX, segment=order.key.segment
            )
            history = replace(history, read=replace(history.read, scope=scope))
        elif gap == "epoch":
            assert history.cut is not None
            history = replace(history, cut=replace(history.cut, epoch=None))
        else:
            history = replace(history, read=replace(history.read, received_mono_ns=0))
        changed.append(history)
    second = replace(second, histories=tuple(changed))
    assert history_assessment(order, (first, second)).state is recon.AbsenceHistoryState.UNKNOWN


def test_okx_order_retention_does_not_waive_old_order_query_cut_or_failed_rows() -> None:
    order = history_order()
    first, second = history_pair(order)
    for missing_cut in (True, False):
        histories = []
        for original in second.histories:
            history = original
            if history.kind is recon.HistoryKind.ORDERS:
                history = (
                    replace(history, cut=None)
                    if missing_cut
                    else replace(history, read=replace(history.read, complete=False))
                )
            histories.append(history)
        bad = replace(second, histories=tuple(histories))
        assert history_assessment(order, (first, bad)).state is recon.AbsenceHistoryState.UNKNOWN


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_history_clear_is_venue_scoped_native_evidence_not_oms_absent(
    segment: ContractVenue,
) -> None:
    order = history_order(segment)
    result = history_assessment(order, history_pair(order))
    assert result.state is recon.AbsenceHistoryState.HISTORY_CLEAR
    assert order.state is machine.OrderState.UNKNOWN
    assert order.cumulative_quantity == 0


def test_matching_fill_survives_other_unknown_history_and_prevents_empty_evidence() -> None:
    order = history_order()
    first, second = history_pair(order)
    matched = fill(scope=order.scope, key=order.key, client_id=order.client_id)
    histories = []
    for original in second.histories:
        h = original
        if h.kind is recon.HistoryKind.FILLS_ARCHIVE:
            h = history_with_fills(h, (matched,))
        elif h.kind is recon.HistoryKind.FILLS:
            h = replace(h, read=replace(h.read, complete=False))
        histories.append(h)
    result = history_assessment(order, (first, replace(second, histories=tuple(histories))))
    assert result.state is recon.AbsenceHistoryState.FILL_FOUND
    assert result.fills == (matched,)
    assert order.cumulative_quantity == 0


def test_history_cannot_bind_anonymous_fill_when_native_order_id_is_unknown() -> None:
    order = history_order()
    first, second = history_pair(order)
    anonymous = fill(scope=order.scope, key=order.key, client_id=None)
    histories = tuple(
        history_with_fills(h, (anonymous,)) if h.kind is recon.HistoryKind.FILLS else h
        for h in second.histories
    )
    result = history_assessment(order, (first, replace(second, histories=histories)))
    assert result.state is recon.AbsenceHistoryState.UNKNOWN
    assert "UNKNOWN_FILL_OR_ORDER_BINDING" in result.reasons


def test_history_requires_same_epoch_separate_samples_and_acceptance_cutoff() -> None:
    order = history_order()
    first, second = history_pair(order)
    assert history_assessment(order, (first,)).state is recon.AbsenceHistoryState.UNKNOWN
    assert history_assessment(order, (first, first)).state is recon.AbsenceHistoryState.UNKNOWN
    assert second.epoch is not None
    restarted = replace(second, epoch=replace(second.epoch, generation=2))
    assert history_assessment(order, (first, restarted)).state is recon.AbsenceHistoryState.UNKNOWN
    pending = recon.assess_absence_history(
        order, (first, second), 10 * NS, recon.BufferJoinLimits(100 * NS, 100 * NS)
    )
    assert pending.state is recon.AbsenceHistoryState.PENDING


def test_history_native_boundary_revalidates_mutated_cut_and_keeps_input_isolated() -> None:
    order = history_order()
    first, second = history_pair(order)
    assert second.histories[0].cut is not None
    object.__setattr__(second.histories[0].cut, "cut_utc_ns", True)
    with pytest.raises(ValueError, match="RECON_TIME"):
        history_assessment(order, (first, second))


def stop_fields_row(
    segment: ContractVenue = ContractVenue.USD_M, **changes: object
) -> vm.VenueAlgo:
    scope = vm.VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)
    fields: dict[str, object] = {
        "scope": scope,
        "key": InstrumentKey(segment, "BTCUSDT"),
        "family": FAMILY,
        "client_id": algos.CID,
        "side": Side.SELL,
        "algo_type": vm.AlgoType.STOP_MARKET,
        "status": AlgoStatus.NEW,
        "quantity": D(1),
        "trigger_price": D(90),
        "limit_price": None,
        "working_type": WorkingType.MARK_PRICE,
        "reduce_only": True,
        "close_position": False,
        "tif": TimeInForce.GTC,
        "good_till_date_ms": None,
    }
    fields.update(changes)
    return native.observed_algo(**fields)


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_generic_venue_stop_cannot_invent_missing_valid_stop_native_fields(
    segment: ContractVenue,
) -> None:
    result = recon.qualify_protective_fields(stop_fields_row(segment))
    assert result.state is recon.ProtectiveFieldState.UNKNOWN
    expected = {
        ContractVenue.USD_M: "POSITION_SIDE_BOTH",
        ContractVenue.BYBIT_LINEAR: "CLOSE_ON_TRIGGER_OR_FULL_TPSL",
        ContractVenue.OKX_SWAP: "SL_ORD_PX_MINUS_ONE",
        ContractVenue.KRAKEN_PF: "NO_LIMIT_PRICE_OFFSET_VALUE_UNIT",
    }
    assert expected[segment] in result.reasons


@pytest.mark.parametrize(
    "kind",
    [
        vm.AlgoType.STOP,
        vm.AlgoType.TAKE_PROFIT,
        vm.AlgoType.TAKE_PROFIT_MARKET,
        vm.AlgoType.TRAILING_STOP_MARKET,
    ],
)
def test_known_other_reduce_only_conditionals_never_count_as_valid_stop(kind: vm.AlgoType) -> None:
    result = recon.qualify_protective_fields(stop_fields_row(algo_type=kind))
    assert result.state is recon.ProtectiveFieldState.INVALID
    assert result.reasons == ("NOT_MARKET_STOP_LOSS",)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tif", TimeInForce.IOC),
        ("good_till_date_ms", 999),
        ("limit_price", D(90)),
        ("reduce_only", False),
    ],
)
def test_native_known_unsafe_stop_fields_are_invalid(field: str, value: object) -> None:
    result = recon.qualify_protective_fields(
        stop_fields_row(ContractVenue.OKX_SWAP, **{field: value})
    )
    assert result.state is recon.ProtectiveFieldState.INVALID


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tif", None),
        ("reduce_only", None),
        ("algo_type", vm.AlgoType.UNKNOWN),
        ("status", AlgoStatus.UNKNOWN),
    ],
)
def test_unknown_stop_native_fields_stay_unknown(field: str, value: object) -> None:
    result = recon.qualify_protective_fields(stop_fields_row(ContractVenue.USD_M, **{field: value}))
    assert result.state is recon.ProtectiveFieldState.UNKNOWN


def test_stop_qualification_rejects_mutated_native_fields_without_validator_bypass() -> None:
    row = stop_fields_row()
    object.__setattr__(row, "reduce_only", 1)
    with pytest.raises(ValueError, match=r"RECON_|validation error"):
        recon.qualify_protective_fields(row)


def history_with_fills(
    history: recon.CoveredHistory, rows: tuple[vm.VenueFill, ...]
) -> recon.CoveredHistory:
    assert history.kind is not recon.HistoryKind.ORDERS
    read = cast("recon.CapturedRead[tuple[vm.VenueFill, ...]]", history.read)
    return replace(history, read=replace(read, result=replace(read.result, snapshot=rows)))


def test_matching_native_order_blocks_history_clear_without_mutating_oms() -> None:
    order = history_order()
    first, second = history_pair(order)
    matched = own_order(scope=order.scope, key=order.key, client_id=order.client_id)
    histories = []
    for original in second.histories:
        history = original
        if history.kind is recon.HistoryKind.ORDERS:
            read = cast("recon.CapturedRead[tuple[vm.VenueOrder, ...]]", history.read)
            history = replace(
                history, read=replace(read, result=replace(read.result, snapshot=(matched,)))
            )
        histories.append(history)
    result = history_assessment(order, (first, replace(second, histories=tuple(histories))))
    assert result.state is recon.AbsenceHistoryState.ORDER_FOUND
    assert result.orders == (matched,)
    assert order.state is machine.OrderState.UNKNOWN
    assert order.cumulative_quantity == 0


@pytest.mark.parametrize("state", [machine.OrderState.ACKED, machine.OrderState.PARTIALLY_FILLED])
def test_native_non_absence_candidate_never_becomes_clear_history(
    state: machine.OrderState,
) -> None:
    original = history_order()
    order = replace(
        original,
        state=state,
        cumulative_quantity=D(1) if state is machine.OrderState.PARTIALLY_FILLED else D(0),
    )
    result = history_assessment(order, history_pair(order))
    assert result.state is recon.AbsenceHistoryState.UNKNOWN
    assert result.reasons == ("NATIVE_ORDER_NOT_ABSENCE_CANDIDATE",)
    assert order.state is state


def test_history_order_retention_boundary_is_exact_and_does_not_invent_a_global_read_delay() -> (
    None
):
    order = history_order()
    boundary = 1000 + 2 * 60 * 60 * 1000
    first = history_sample(order, 20 * NS, boundary - 1)
    second = history_sample(order, 20 * NS + 1, boundary)
    # The older order query is still inside retention, so uncovered dispatch is UNKNOWN.
    assert history_assessment(order, (first, second)).state is recon.AbsenceHistoryState.UNKNOWN
    first = history_sample(order, 20 * NS, boundary)
    second = history_sample(order, 20 * NS + 1, boundary + 1)
    # E3 requires two chronological cuts; Binance E2's separate one-second rule is untouched.
    assert (
        history_assessment(order, (first, second)).state is recon.AbsenceHistoryState.HISTORY_CLEAR
    )


def test_non_okx_missing_order_history_coverage_is_never_waived_by_old_dispatch() -> None:
    order = history_order(ContractVenue.BYBIT_LINEAR)
    first, second = history_pair(order)
    histories = tuple(
        replace(h, coverage_since_ms=None) if h.kind is recon.HistoryKind.ORDERS else h
        for h in second.histories
    )
    result = history_assessment(order, (first, replace(second, histories=histories)))
    assert result.state is recon.AbsenceHistoryState.UNKNOWN
    assert "UNKNOWN_HISTORY_COVERAGE" in result.reasons


@pytest.mark.parametrize("discarded", ["superseded", "stale"])
def test_rc12_discarded_order_does_not_shadow_eligible_same_financial_fact(discarded: str) -> None:
    first = buffered(stream_order(event_ms=2000 if discarded == "superseded" else 2001))
    eligible = buffered(stream_order(received=22 * NS))
    duplicate = buffered(stream_order(received=22 * NS))
    packet = stream_packet((duplicate, first, eligible))
    limits = recon.BufferJoinLimits(100 * NS, NS // 2 if discarded == "stale" else 100 * NS)
    result = recon.join_buffered_stream(packet, 22 * NS, limits)
    assert result.orders[0].state is machine.OrderState.PARTIALLY_FILLED
    assert result.orders[0].cumulative_quantity == D(1)
    assert result.events == (first, duplicate, eligible)
    discarded_code = (
        recon.StreamJoinCode.SUPERSEDED
        if discarded == "superseded"
        else recon.StreamJoinCode.STALE_SOURCE
    )
    assert [note.code for note in result.notes[-3:]] == [
        discarded_code,
        recon.StreamJoinCode.NATIVE_UNRESOLVED,
        recon.StreamJoinCode.DUPLICATE,
    ]
    assert result.unresolved
    assert result.authoritative_orders == packet.orders
    contributions = [row for row in result.reducer_effects if row.buffered is not None]
    assert len(contributions) == 1
    assert contributions[0].buffered == duplicate
    quantities = [
        effect.quantity
        for row in contributions
        for effect in row.order_effects
        if effect.kind is machine.EffectKind.PROTECT_FILL
    ]
    assert quantities == [D(1)]


@pytest.mark.parametrize("discarded", ["superseded", "stale"])
def test_rc12_discarded_algo_does_not_shadow_eligible_same_financial_fact(discarded: str) -> None:
    own = algos.record()
    query = algos.observation(own, observed=20 * NS)
    assert query.result is not None
    read = machine.ReadObservation(
        own.scope, own.key, own.family, own.client_id, 20 * NS, query.result
    )
    native_stream = algos.observation(
        own, AlgoStatus.TRIGGERING, source=machine.EvidenceSource.STREAM, observed=22 * NS
    )
    assert native_stream.event is not None
    original = {name: getattr(native_stream.event, name) for name in ue.AlgoEvent.model_fields}
    events = []
    for event_ms, received in [
        (2000 if discarded == "superseded" else 2001, 21 * NS),
        (2001, 22 * NS),
        (2001, 22 * NS),
    ]:
        stamp = EventStamp(
            scope=own.scope,
            received_mono_ns=received,
            received_utc_ns=2100_000_000,
            event_time_ms=event_ms,
            transaction_time_ms=1990,
        )
        event = ue.AlgoEvent.model_validate({**original, "stamp": stamp}, strict=True)
        events.append(buffered(event))
    snapshot = recon.AlgoStreamSnapshot(own, read, stream_cut())
    packet = recon.BufferedStreamInput(stream_epoch(), (), (snapshot,), (), tuple(reversed(events)))
    limits = recon.BufferJoinLimits(100 * NS, NS // 2 if discarded == "stale" else 100 * NS)
    result = recon.join_buffered_stream(packet, 22 * NS, limits)
    seeded, _ = machine.apply_algo_evidence(own, query)
    eligible_event = events[1].event
    assert isinstance(eligible_event, ue.AlgoEvent)
    expected, effects = machine.apply_algo_evidence(
        seeded, replace(native_stream, event=eligible_event)
    )
    assert result.algos == (expected,)
    assert result.authoritative_algos == (snapshot,)
    assert result.events == tuple(events)
    discarded_code = (
        recon.StreamJoinCode.SUPERSEDED
        if discarded == "superseded"
        else recon.StreamJoinCode.STALE_SOURCE
    )
    assert [note.code for note in result.notes[-3:]] == [
        discarded_code,
        recon.StreamJoinCode.NATIVE_UNRESOLVED,
        recon.StreamJoinCode.DUPLICATE,
    ]
    contributions = [row for row in result.reducer_effects if row.buffered is not None]
    assert len(contributions) == 1
    assert contributions[0].buffered == events[1]
    assert contributions[0].algo_effects == effects


@pytest.mark.parametrize(
    "status", [AlgoStatus.NEW, AlgoStatus.TRIGGERING, AlgoStatus.FINISHED, AlgoStatus.UNKNOWN]
)
def test_algo_query_sidecar_retains_original_evidence_effects_and_verdicts(
    status: AlgoStatus,
) -> None:
    old = algos.record()
    observed = algos.observation(old, status, observed=20 * NS)
    assert observed.result is not None
    row = observed.result.snapshot
    assert row is not None
    current = read(segments=(packet(algos=capture((row,))),))
    source = local(algos=(old,))
    sink: list[
        tuple[
            machine.AlgoRecord,
            machine.AlgoRecord,
            machine.AlgoEvidence,
            tuple[machine.AlgoEffect, ...],
        ]
    ] = []
    legacy = recon.compare(source, current)
    actual = recon.compare(source, current, algo_evidence=sink)
    assert actual == legacy
    assert len(sink) == 1
    before, after, evidence, effects = sink[0]
    assert before == old
    assert actual.algo_updates == (after,)
    assert machine.apply_algo_evidence(before, evidence) == (after, effects)
    assert evidence.source is machine.EvidenceSource.QUERY
    assert evidence.observed_mono_ns == current.observed_mono_ns
    assert evidence.result is not None
    assert evidence.result.snapshot == row
    assert evidence.result.snapshot is not row
    with pytest.raises(ValueError, match="RECON_EMPTY_ALGO_EVIDENCE_DATA_SINK_REQUIRED"):
        recon.compare(source, current, algo_evidence=sink)


@pytest.mark.parametrize("sink", [(), {}, _UntrustedEvidenceList(), lambda: None])
def test_algo_query_sidecar_refuses_non_builtin_empty_list(sink: object) -> None:
    with pytest.raises(ValueError, match="RECON_EMPTY_ALGO_EVIDENCE_DATA_SINK_REQUIRED"):
        recon.compare(
            local(),
            read(),
            algo_evidence=cast(
                "list[tuple[machine.AlgoRecord, machine.AlgoRecord, "
                "machine.AlgoEvidence, tuple[machine.AlgoEffect, ...]]]",
                sink,
            ),
        )


def test_algo_query_sidecar_does_not_invent_missing_observation() -> None:
    sink: list[
        tuple[
            machine.AlgoRecord,
            machine.AlgoRecord,
            machine.AlgoEvidence,
            tuple[machine.AlgoEffect, ...],
        ]
    ] = []
    actual = recon.compare(local(algos=(algos.record(),)), read(), algo_evidence=sink)
    assert actual.algo_updates == ()
    assert sink == []
