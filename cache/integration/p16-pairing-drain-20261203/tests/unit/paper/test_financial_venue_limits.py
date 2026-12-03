"""Actual PAPER FULL/reopen witnesses for closed net results and legacy unknown facts."""

import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import FinancialRig, financial_rig, open_position
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.paper_cash import cash_fraction
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperFinancialPolicy,
    PaperIntentFinancial,
    _completed_roundtrips,
    _engines,
    decode_financial,
    encode_financial,
    policy_hash,
)
from trader_domain.risk_ceilings import native_paper_guard_facts
from trader_domain.risk_inputs import NativePaperSource
from trader_domain.venue_models import CancelRequest, OrderRequest, OrderStore
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import VenueId

D = Decimal


def test_actual_partial_exits_realize_only_own_costs_once_across_full_and_reopen(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "partial-realized") as f:
            await open_position(f)
            await f.r.venue.funding(
                f.r.settings.profiles[0].key,
                "PUBLIC-OPEN-FUNDING-1",
                D("0.001"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            opened = f.account().capture()
            assert opened.account.venues[0].realized_day_pnl_usd == 0
            assert opened.realized_closes == ()
            assert opened.completed_roundtrips == ()
            assert opened.instruments[0].open_cost_terms is not None
            assert cash_fraction(opened.instruments[0].open_cost_terms) == Fraction("-0.1505")
            first = order(
                f.r.settings.profiles[0],
                serial=2,
                quantity="0.4",
                reduce_only=True,
                side=Side.SELL,
            )
            await execute_financial_order(f, first)
            partial = f.account().capture()
            assert partial.states[0].engines[0].quantity == D("0.6")
            assert partial.account.venues[0].realized_day_pnl_usd == D("-0.88")
            assert partial.realized_closes is not None
            assert len(partial.realized_closes) == 1
            assert partial.completed_roundtrips == ()
            assert partial.realized_closes[0].quantity == D("0.4")
            assert cash_fraction(partial.realized_closes[0].net_usd_terms) == Fraction("-0.88")
            assert partial.instruments[0].open_cost_terms is not None
            assert cash_fraction(partial.instruments[0].open_cost_terms) == Fraction("-0.0903")
            saved = encode_financial(partial)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            f.r.inputs.publish()
            await f.r.venue.refresh()
            repeated = f.account().capture()
            assert tuple(row.event_id for row in repeated.realized_closes or ()) == tuple(
                row.event_id for row in partial.realized_closes
            )
            assert repeated.account.venues[0].realized_day_pnl_usd == D("-0.88")
            await f.r.venue.funding(
                f.r.settings.profiles[0].key,
                "PUBLIC-OPEN-FUNDING-2",
                D("0.001"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            assert f.account().capture().account.venues[0].realized_day_pnl_usd == D("-0.88")
            last = order(
                f.r.settings.profiles[0],
                serial=3,
                quantity="0.6",
                reduce_only=True,
                side=Side.SELL,
            )
            await execute_financial_order(f, last)
            closed = f.account().capture()
            assert closed.realized_closes is not None
            assert len(closed.realized_closes) == 2
            assert cash_fraction(closed.realized_closes[-1].net_usd_terms) == Fraction("-1.38")
            assert closed.account.venues[0].realized_day_pnl_usd == D("-2.26")
            assert closed.instruments[0].open_cost_terms is not None
            assert cash_fraction(closed.instruments[0].open_cost_terms) == 0
            assert closed.pools[0].wallet == D("99997.74")
            assert closed.completed_roundtrips is not None
            terminal = closed.completed_roundtrips[0]
            assert cash_fraction(terminal.net_usd_terms) == Fraction("-2.26")
            assert terminal.realized_event_ids == tuple(
                row.event_id for row in closed.realized_closes
            )
            saved = encode_financial(closed)
            f.restart()
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_old_canonical_cut_bytes_keep_absent_realized_and_total_high_water_unknown(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "legacy-unknown") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            body = json.loads(encode_financial(f.account().capture()))
            body.pop("realized_closes")
            body.pop("completed_roundtrips")
            for venue in body["account_graph"]["venues"]:
                for name in ("realized_day_pnl_usd", "total_hwm_nav", "total_latch"):
                    venue.pop(name)
            for instrument in body["instruments"]:
                instrument.pop("open_cost_terms")
            old_bytes = canonical_bytes(body)
            restored = decode_financial(old_bytes)
            assert restored.account.venues[0].realized_day_pnl_usd is None
            assert restored.account.venues[0].total_hwm_nav is None
            assert restored.realized_closes is None
            assert restored.completed_roundtrips is None
            assert restored.instruments[0].open_cost_terms is None
            assert encode_financial(restored) == old_bytes

    asyncio.run(scenario())


async def execute_financial_order(f: FinancialRig, request: OrderRequest) -> None:
    f.source.declare(request)
    await f.r.venue.submit_order(DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE)
    f.r.inputs.publish()
    await f.r.venue.refresh()


async def partial_entry_then_flat(f: FinancialRig) -> tuple[OrderRequest, PaperFinancialCut]:
    f.r.inputs.asks = ((D(101), D("0.5")),)
    entry = order(f.r.settings.profiles[0], quantity="1", price="101")
    await execute_financial_order(f, entry)
    opened = f.account().capture()
    assert opened.states[0].engines[0].quantity == D("0.5")
    partial = order(
        f.r.settings.profiles[0], serial=2, quantity="0.5", reduce_only=True, side=Side.SELL
    )
    await execute_financial_order(f, partial)
    flat = f.account().capture()
    core = flat.states[0].engines[0]
    original = next(row for row in core.orders if row.request.client_id == entry.client_id)
    assert core.quantity == 0
    assert original.status is OrderStatus.PARTIALLY_FILLED
    assert original.request.quantity - original.executed_quantity == D("0.5")
    assert flat.completed_roundtrips == ()
    assert flat.realized_closes is not None
    assert len(flat.realized_closes) == 1
    assert cash_fraction(flat.realized_closes[0].net_usd_terms) == Fraction("-1.05")
    assert flat.account.venues[0].realized_day_pnl_usd == D("-1.05")
    return entry, flat


def test_resting_entry_retains_one_parent_across_flat_restart_and_late_remainder_fill(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "completed-resting-remainder") as f:
            entry, flat = await partial_entry_then_flat(f)
            saved = encode_financial(flat)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            f.r.inputs.asks = ((D(100), D("0.5")),)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            late = f.account().capture()
            assert late.states[0].engines[0].quantity == D("0.5")
            assert late.completed_roundtrips == ()
            assert late.account.venues[0].realized_day_pnl_usd == D("-1.05")
            final = order(
                f.r.settings.profiles[0], serial=3, quantity="0.5", reduce_only=True, side=Side.SELL
            )
            await execute_financial_order(f, final)
            closed = f.account().capture()
            assert closed.completed_roundtrips is not None
            assert len(closed.completed_roundtrips) == 1
            terminal = closed.completed_roundtrips[0]
            assert terminal.trade_ref == "trd_" + entry.dispatch_key.intent_id.removeprefix("ti_")
            assert terminal.quantity == 1
            assert terminal.peak_quantity == D("0.5")
            assert tuple(row.dispatch_key for row in terminal.opening_legs) == (
                entry.dispatch_key,
                entry.dispatch_key,
            )
            assert closed.realized_closes is not None
            assert len(closed.realized_closes) == 2
            assert flat.realized_closes is not None
            assert closed.realized_closes[0].utc_ns == flat.realized_closes[0].utc_ns
            assert terminal.closed_utc_ns == closed.realized_closes[-1].utc_ns
            assert cash_fraction(terminal.net_usd_terms) == sum(
                (cash_fraction(row.net_usd_terms) for row in closed.realized_closes), Fraction(0)
            )
            assert (
                cash_fraction(terminal.net_usd_terms) == Fraction(closed.pools[0].wallet) - 100000
            )
            saved = encode_financial(closed)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            await f.r.venue.submit_order(
                DispatchToken(final.dispatch_key), final, deadline_ns=DEADLINE
            )
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_canceling_original_remainder_while_flat_finishes_at_actual_terminal_time(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "completed-canceled-remainder") as f:
            entry, flat = await partial_entry_then_flat(f)
            f.r.clock.advance_ns(1_000_000)
            dispatch = DispatchKey(entry.dispatch_key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
            request = CancelRequest(
                scope=entry.scope,
                key=entry.key,
                dispatch_key=dispatch,
                client_id=entry.client_id,
                venue_order_id=None,
                store=OrderStore.ORDER,
            )
            f.source.terms[dispatch] = PaperIntentFinancial(
                dispatch_key=dispatch, is_fast=False, declared_stop=None
            )
            canceled = await f.r.venue.cancel_order(
                DispatchToken(dispatch), request, deadline_ns=DEADLINE
            )
            assert canceled.snapshot is not None
            assert canceled.snapshot.status is OrderStatus.CANCELED
            cut = f.account().capture()
            original = next(
                row
                for row in cut.states[0].engines[0].orders
                if row.request.client_id == entry.client_id
            )
            assert cut.completed_roundtrips is not None
            assert len(cut.completed_roundtrips) == 1
            terminal = cut.completed_roundtrips[0]
            assert terminal.quantity == terminal.peak_quantity == D("0.5")
            assert terminal.closed_utc_ns == original.updated_ns
            assert flat.realized_closes is not None
            assert terminal.closed_utc_ns > flat.realized_closes[0].utc_ns
            assert cut.realized_closes is not None
            assert cut.realized_closes[0].utc_ns == flat.realized_closes[0].utc_ns
            assert cash_fraction(terminal.net_usd_terms) == Fraction("-1.05")
            assert cut.account.venues[0].realized_day_pnl_usd == D("-1.05")
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            await f.r.venue.cancel_order(DispatchToken(dispatch), request, deadline_ns=DEADLINE)
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_unknown_original_entry_terminal_evidence_never_becomes_a_completed_trade(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "completed-unknown-remainder") as f:
            entry, flat = await partial_entry_then_flat(f)
            observed = _engines(f.policy, flat.states, flat.inputs.utc_ns)
            core = observed[entry.key]
            original = next(
                row for row in core.orders.values() if row.request.client_id == entry.client_id
            )
            core.orders[original.order_id] = replace(original, status=OrderStatus.UNKNOWN)
            assert (
                _completed_roundtrips(
                    observed, flat.realized_closes, flat.inputs, flat.transition_sha256
                )
                is None
            )
            assert encode_financial(f.account().capture()) == encode_financial(flat)

    asyncio.run(scenario())


def assert_legacy_completed_peak_bytes(cut: PaperFinancialCut) -> None:
    body = json.loads(encode_financial(cut))
    body["completed_roundtrips"][0].pop("peak_quantity")
    original = canonical_bytes(body)
    legacy = decode_financial(original)
    assert legacy.completed_roundtrips is not None
    assert legacy.completed_roundtrips[0].peak_quantity is None
    assert legacy.completed_roundtrips[0].quantity == D("1.75")
    assert encode_financial(legacy) == original


def test_completed_peak_holding_is_independent_of_cumulative_reopening_quantity(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "completed-peak") as f:
            first = await open_position(f)
            partial = order(
                f.r.settings.profiles[0],
                serial=2,
                quantity="0.75",
                reduce_only=True,
                side=Side.SELL,
            )
            await execute_financial_order(f, partial)
            assert f.account().capture().states[0].engines[0].quantity == D("0.25")
            assert f.account().capture().completed_roundtrips == ()
            f.restart()
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            added = order(f.r.settings.profiles[0], serial=3, quantity="0.75")
            await execute_financial_order(f, added)
            assert f.account().capture().states[0].engines[0].quantity == 1
            assert f.account().capture().completed_roundtrips == ()
            final = order(
                f.r.settings.profiles[0], serial=4, quantity="1", reduce_only=True, side=Side.SELL
            )
            await execute_financial_order(f, final)
            cut = f.account().capture()
            assert cut.completed_roundtrips is not None
            assert len(cut.completed_roundtrips) == 1
            terminal = cut.completed_roundtrips[0]
            assert terminal.quantity == D("1.75")
            assert terminal.peak_quantity == 1
            assert tuple(row.quantity for row in terminal.opening_legs) == (D(1), D("0.75"))
            assert terminal.opening_legs[0].dispatch_key == first.dispatch_key
            assert terminal.opening_legs[1].dispatch_key == added.dispatch_key
            assert cash_fraction(terminal.net_usd_terms) == Fraction("-3.675")
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            await f.r.venue.submit_order(
                DispatchToken(final.dispatch_key), final, deadline_ns=DEADLINE
            )
            assert encode_financial(f.account().capture()) == saved
            assert_legacy_completed_peak_bytes(cut)

    asyncio.run(scenario())


def test_completed_actual_added_roundtrip_retains_all_opening_receipt_joins_after_restart(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "completed-adds") as f:
            first = await open_position(f)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            added = order(f.r.settings.profiles[0], serial=2, quantity="0.5")
            await execute_financial_order(f, added)
            assert f.account().capture().states[0].engines[0].quantity == D("1.5")
            await f.r.venue.funding(
                first.key,
                "PUBLIC-ADDED-ROUNDTRIP-FUNDING",
                D("0.001"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            partial = order(
                f.r.settings.profiles[0], serial=3, quantity="0.5", reduce_only=True, side=Side.SELL
            )
            await execute_financial_order(f, partial)
            assert f.account().capture().completed_roundtrips == ()
            f.restart()
            final = order(
                f.r.settings.profiles[0], serial=4, quantity="1", reduce_only=True, side=Side.SELL
            )
            await execute_financial_order(f, final)
            cut = f.account().capture()
            assert cut.completed_roundtrips is not None
            assert len(cut.completed_roundtrips) == 1
            completed = cut.completed_roundtrips[0]
            assert completed.trade_ref == "trd_" + first.dispatch_key.intent_id.removeprefix("ti_")
            assert completed.key == first.key
            assert completed.direction is Side.BUY
            assert completed.quantity == D("1.5")
            assert completed.peak_quantity == D("1.5")
            assert tuple(row.dispatch_key for row in completed.opening_legs) == (
                first.dispatch_key,
                added.dispatch_key,
            )
            assert tuple(row.client_order_id for row in completed.opening_legs) == (
                first.client_id,
                added.client_id,
            )
            assert tuple(row.quantity for row in completed.opening_legs) == (D(1), D("0.5"))
            assert completed.event_id == "PAPER-ROUNDTRIP:" + cut.fill_ids[0]
            assert completed.closing_fill_id == cut.fill_ids[-1]
            assert cash_fraction(completed.net_usd_terms) == Fraction("-3.3")
            assert cash_fraction(completed.net_usd_terms) == sum(
                (cash_fraction(row.net_usd_terms) for row in cut.realized_closes or ()), Fraction(0)
            )
            assert cut.pools[0].wallet == D("99996.7")
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            await f.r.venue.submit_order(
                DispatchToken(final.dispatch_key), final, deadline_ns=DEADLINE
            )
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_actual_flip_completes_old_roundtrip_and_opens_only_exact_residual_lineage(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "completed-flip") as f:
            first = await open_position(f)
            await f.r.venue.funding(
                first.key, "PUBLIC-PRE-FLIP-FUNDING", D("0.001"), utc_ns=f.r.clock.now_utc_ns()
            )
            flipped = order(f.r.settings.profiles[0], serial=2, quantity="1.4", side=Side.SELL)
            await execute_financial_order(f, flipped)
            cut = f.account().capture()
            assert cut.completed_roundtrips is not None
            assert len(cut.completed_roundtrips) == 1
            old = cut.completed_roundtrips[0]
            assert old.direction is Side.BUY
            assert old.quantity == 1
            assert old.peak_quantity == 1
            assert cash_fraction(old.net_usd_terms) == Fraction("-2.2")
            assert cut.states[0].engines[0].quantity == D("-0.4")
            assert cut.instruments[0].open_cost_terms is not None
            assert cash_fraction(cut.instruments[0].open_cost_terms) == Fraction("-0.0198")
            f.restart()
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            final = order(f.r.settings.profiles[0], serial=3, quantity="0.4", reduce_only=True)
            await execute_financial_order(f, final)
            closed = f.account().capture()
            assert closed.completed_roundtrips is not None
            assert len(closed.completed_roundtrips) == 2
            new = closed.completed_roundtrips[-1]
            assert new.direction is Side.SELL
            assert new.quantity == D("0.4")
            assert new.peak_quantity == D("0.4")
            assert len(new.opening_legs) == 1
            assert new.opening_legs[0].dispatch_key == flipped.dispatch_key
            assert new.opening_legs[0].client_order_id == flipped.client_id
            assert new.opening_legs[0].fill_id == old.closing_fill_id
            assert new.trade_ref != old.trade_ref
            assert cash_fraction(new.net_usd_terms) == Fraction("-0.84")
            assert closed.pools[0].wallet == D("99996.96")
            assert (
                sum(
                    (cash_fraction(row.net_usd_terms) for row in closed.completed_roundtrips),
                    Fraction(0),
                )
                == Fraction(closed.pools[0].wallet) - 100000
            )
            assert closed.instruments[0].open_cost_terms is not None
            assert cash_fraction(closed.instruments[0].open_cost_terms) == 0
            saved = encode_financial(closed)
            f.restart()
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_original_policy_bytes_keep_legacy_fast_and_native_facts_publish_owned_step(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "owned-fast-policy") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            legacy = encode_financial(f.policy)
            body = json.loads(legacy)
            assert "fast_by_venue" not in body["steps"]
            body["steps"]["fast_by_venue"] = {}
            compatible = PaperFinancialPolicy.model_validate_json(
                canonical_bytes(body), strict=True
            )
            assert encode_financial(compatible) == legacy
            assert policy_hash(compatible) == policy_hash(f.policy)
            body["steps"]["fast_by_venue"] = {
                "BINANCE": {"fast": "0.012345678901", "last_up_ns": None}
            }
            policy = PaperFinancialPolicy.model_validate_json(canonical_bytes(body), strict=True)
            current = encode_financial(policy)
            assert (
                json.loads(current)["steps"]["fast_by_venue"]["BINANCE"]["fast"] == "0.012345678901"
            )
            assert policy_hash(policy) != policy_hash(f.policy)
            cut = f.account().capture().model_copy(update={"policy_sha256": policy_hash(policy)})
            source = NativePaperSource(
                version=1,
                cut_json=encode_financial(cut).decode("utf-8"),
                policy_json=current.decode("utf-8"),
            )
            venue = native_paper_guard_facts(source, None).venues[VenueId.BINANCE]
            assert venue.fast_step == D(".012345678901")
            assert venue.headroom_fast_usd == D("1234.5678901")

    asyncio.run(scenario())
