"""E3 native read boundaries and per-object comparisons; no runtime or gate claims."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_order_table as orders
from tests.unit.execution import test_venue_models as native
from tests.unit.venues.test_venue_keys import permissions
from trader_domain import recon_model as recon
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import MarginType, OrderStatus, Side
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import AccountModes
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import EventStamp
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
NS = 1_000_000_000
CID = "entL00" + "0" * 26
KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
FAMILY = ContractFamily.CRYPTO_PERPETUAL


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
    assert all(
        a.kind
        not in {
            recon.RepairKind.PROTECT,
            recon.RepairKind.EMERGENCY_CLOSE,
            recon.RepairKind.LIQ_REDUCE,
        }
        for a in result.actions
    )


def test_a_missing_listing_segment_is_unknown_even_on_an_empty_account() -> None:
    result = recon.compare(local(), read(segments=(packet(),)))
    assert not result.consistent
    assert result.account_entry_hold
    assert result.actions == ()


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
