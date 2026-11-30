"""Actual PAPER FULL/reopen witnesses for closed net results and legacy unknown facts."""

import asyncio
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import financial_rig, open_position
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.paper_cash import cash_fraction
from trader_domain.paper_financial import decode_financial, encode_financial
from trader_domain.venue_ports import DispatchToken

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
            assert opened.instruments[0].open_cost_terms is not None
            assert cash_fraction(opened.instruments[0].open_cost_terms) == Fraction("-0.1505")
            first = order(
                f.r.settings.profiles[0],
                serial=2,
                quantity="0.4",
                reduce_only=True,
                side=Side.SELL,
            )
            f.source.declare(first)
            await f.r.venue.submit_order(
                DispatchToken(first.dispatch_key), first, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.refresh()
            partial = f.account().capture()
            assert partial.states[0].engines[0].quantity == D("0.6")
            assert partial.account.venues[0].realized_day_pnl_usd == D("-0.88")
            assert partial.realized_closes is not None
            assert len(partial.realized_closes) == 1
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
            f.source.declare(last)
            await f.r.venue.submit_order(
                DispatchToken(last.dispatch_key), last, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.refresh()
            closed = f.account().capture()
            assert closed.realized_closes is not None
            assert len(closed.realized_closes) == 2
            assert cash_fraction(closed.realized_closes[-1].net_usd_terms) == Fraction("-1.38")
            assert closed.account.venues[0].realized_day_pnl_usd == D("-2.26")
            assert closed.instruments[0].open_cost_terms is not None
            assert cash_fraction(closed.instruments[0].open_cost_terms) == 0
            assert closed.pools[0].wallet == D("99997.74")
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
            assert restored.instruments[0].open_cost_terms is None
            assert encode_financial(restored) == old_bytes

    asyncio.run(scenario())
