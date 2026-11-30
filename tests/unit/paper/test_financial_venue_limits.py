"""Actual PAPER FULL/reopen witnesses for closed net results and legacy unknown facts."""

import asyncio
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import FinancialRig, financial_rig, open_position
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.paper_cash import cash_fraction
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperFinancialPolicy,
    decode_financial,
    encode_financial,
    policy_hash,
)
from trader_domain.risk_ceilings import native_paper_guard_facts
from trader_domain.risk_inputs import NativePaperSource
from trader_domain.venue_models import OrderRequest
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
