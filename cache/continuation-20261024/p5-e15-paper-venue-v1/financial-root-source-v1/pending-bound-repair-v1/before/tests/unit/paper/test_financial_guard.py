"""Actual financial GR-1 projections, negative debt and native input boundaries."""

import asyncio
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import (
    FinancialRig,
    counts,
    financial_rig,
    open_position,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.paper_financial import (
    FinancialError,
    PaperFinancialCut,
    PaperPoolPrice,
    decode_financial,
    encode_financial,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import VenueId

D = Decimal


def test_guard_equity_and_stress_use_committed_pool_once_without_live_inputs(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "gr1") as f:
            await open_position(f)
            cut = f.account().capture()
            guard = f.account().guard(None)
            venue = guard.venues[VenueId.BINANCE]
            assert cut.pools[0].wallet == D("99999.9495")
            assert venue.equity_guard_usd == D("99998.9495")
            # Independent exact accounting: funding=0; posted=19.9495, close fees=.12.
            # The $1 adverse mark is already in E_v, so it is not charged twice.
            stress = Fraction(199495, 10000) + Fraction(12, 100) - 1
            assert Fraction(venue.open_at_risk_usd) == stress
            assert venue.headroom_daily_usd == D("19979.88")
            assert not guard.live_on
            assert not venue.unrestored
            assert guard.consent_id is None
            assert guard.as_of_ns == cut.inputs.utc_ns
            assert guard.facts_seq == cut.revision

    asyncio.run(scenario())


def assert_healthy_debt(cut: PaperFinancialCut, f: FinancialRig) -> None:
    native = cut.states[0].engines[0]
    assert native.quantity == 1
    assert native.wallet == native.collateral == D("-9.95")
    assert cut.instruments[0].signed_collateral == D("-9.95")
    assert cut.instruments[0].isolated_debt == D("9.95")
    assert cut.instruments[0].posted_collateral == 0
    assert cut.pools[0].wallet == D("-9.95")
    assert f.account().guard(None).venues[VenueId.BINANCE].equity_guard_usd == D("-9.95")


@pytest.mark.parametrize("next_event", ["partial_reduce", "liquidation"])
def test_healthy_negative_collateral_debt_is_preserved_through_core_and_reopen(
    tmp_path: Path, next_event: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / next_event, wallet="10.1", collateral="10.1") as f:
            f.r.inputs.asks = ((D(100), D(100)),)
            await open_position(f)
            f.r.inputs.mark = D(200)
            f.r.inputs.bids, f.r.inputs.asks = ((D(199), D(100)),), ((D(201), D(100)),)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.funding(
                f.r.settings.profiles[0].key,
                "PUBLIC-HEALTHY-DEBT-FUNDING",
                D("0.1"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            cut = f.account().capture()
            native = cut.states[0].engines[0]
            assert_healthy_debt(cut, f)
            if next_event == "partial_reduce":
                req = order(
                    f.r.settings.profiles[0],
                    serial=2,
                    quantity="0.1",
                    reduce_only=True,
                    side=Side.SELL,
                )
                f.source.declare(req)
                await f.r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
                f.r.inputs.publish()
                await f.r.venue.refresh()
                after = f.account().capture()
                native = after.states[0].engines[0]
                assert native.quantity == D("0.9")
                assert native.wallet == D("-0.05995")
                assert after.pools[0].wallet == native.wallet
                assert after.instruments[0].isolated_debt == D("0.05995")
                assert after.account.venues[0].positions[0].isolated_margin_usd == 0
                facts = f.account().guard(None).venues[VenueId.BINANCE]
                assert facts.equity_guard_usd == D("-0.05995")
                assert facts.open_at_risk_usd == D("0.216")
            else:
                f.r.inputs.mark = D(110)
                f.r.inputs.bids, f.r.inputs.asks = ((D(109), D(100)),), ((D(111), D(100)),)
                f.r.inputs.publish(new_book=True)
                await f.r.venue.refresh()
                after = f.account().capture()
                native = after.states[0].engines[0]
                assert native.quantity == 0
                assert native.fills[-1].liquidation
                assert after.pools[0].wallet == native.wallet
                assert after.instruments[0].signed_collateral == native.collateral
                assert after.account.venues[0].positions == ()
                facts = f.account().guard(None).venues[VenueId.BINANCE]
                assert Fraction(facts.equity_guard_usd) <= Fraction(native.wallet)
                assert Fraction(native.wallet) - Fraction(facts.equity_guard_usd) < Fraction(
                    1, 10**8
                )
            saved = encode_financial(after)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            balances = (await f.r.venue.balances(deadline_ns=DEADLINE)).snapshot
            assert balances is not None
            assert balances[0].wallet_balance == native.wallet

    asyncio.run(scenario())


def test_capture_time_refusal_cannot_commit_native_or_financial_prefix(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "cut-time") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            before, rows = encode_financial(f.account().capture()), counts(f)
            f.source.bad_time = True
            req = order(f.r.settings.profiles[0])
            f.source.declare(req)
            with pytest.raises(FinancialError, match="PAPER_FINANCIAL_CAPTURE_TIME_CHANGED"):
                await f.r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before

    asyncio.run(scenario())


def test_derived400_storage_does_not_widen_external_price40_inputs() -> None:
    with pytest.raises(ValidationError):
        PaperPoolPrice(
            venue=VenueId.BINANCE,
            pool_id="USD_M:USDT",
            usd_price=D("1." + "1" * 40),
            utc_ns=1,
            source="PUBLIC-FOREIGN-QUOTE-WITH-41-COEFFICIENT-DIGITS",
        )


@pytest.mark.parametrize("version", [None, True, 2])
def test_current_committed_financial_codec_refuses_absent_bool_or_foreign_version(
    tmp_path: Path, version: object
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "version") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            original = encode_financial(f.account().capture())
            body = json.loads(original)
            body["version"] = version
            with pytest.raises((ValidationError, FinancialError)):
                decode_financial(canonical_bytes(body))
            assert encode_financial(f.account().capture()) == original

    asyncio.run(scenario())


def test_fast_fill_during_funding_preparation_books_both_fee_and_actual_income(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "fast-funding") as f:
            req = order(f.r.settings.profiles[0])
            f.source.declare(req, fast=True)
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            # submit waited the actual 20ms; the next funding preparation executes the pending fill.
            f.r.inputs.publish()
            await f.r.venue.funding(
                req.key,
                "PUBLIC-PENDING-FAST-FUNDING",
                D("0.001"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            cut = f.account().capture()
            native = cut.states[0].engines[0]
            assert native.quantity == 1
            assert native.income[0].amount == D("-0.1")
            assert native.fills[0].commission == D("0.0505")
            assert cut.account.venues[0].fast_realized_pnl_usd == D("-0.1505")
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())
