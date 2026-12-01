"""Actual financial GR-1 projections, negative debt and native input boundaries."""

import asyncio
import json
from dataclasses import replace
from decimal import Context, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import (
    FinancialRig,
    bind_original_reservation,
    counts,
    expected_up8,
    financial_rig,
    open_position,
)
from tests.unit.risk.test_ceilings import _ceiling, _paper, _steps
from trader.store.audit_db import AuditLog
from trader.store.repos.events import Outbox
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.paper_cash import (
    USD,
    PaperCashAmount,
    PaperCashError,
    PaperCashPart,
    asset_dimensions,
    nav_dimensions,
)
from trader_domain.paper_financial import (
    FinancialError,
    PaperCashScalarUnavailableError,
    PaperFinancialCut,
    PaperIntentFinancial,
    PaperPoolPrice,
    decode_financial,
    encode_financial,
)
from trader_domain.risk_ceilings import PaperAccount, paper_guard_facts
from trader_domain.risk_intent import RiskBook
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
            # No close has realized a loss. Daily has its own closed-net basis;
            # marked drawdown still includes the actual current equity decrease.
            assert venue.realized_day_net_usd == 0
            assert Fraction(venue.headroom_daily_usd) == Fraction(20000) - stress
            assert venue.headroom_drawdown_usd == D("24979.88")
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


@pytest.mark.parametrize(
    ("inverse", "side", "entry", "risk"),
    [
        pytest.param(
            False,
            Side.BUY,
            "105",
            Fraction(15) + Fraction(6, 10_000) * 195 + Fraction(2, 1000) * 90,
            id="linear-buy",
        ),
        pytest.param(
            False,
            Side.SELL,
            "95",
            Fraction(15) + Fraction(6, 10_000) * 205 + Fraction(2, 1000) * 110,
            id="linear-sell",
        ),
        pytest.param(
            True,
            Side.BUY,
            "21000",
            19 * 100 * (Fraction(3000, 18_000) + 2 * Fraction(6, 10_000) + Fraction(2, 1000))
            + (20_000 - 18_000) * (1 + Fraction(2, 1000)),
            id="inverse-buy",
        ),
        pytest.param(
            True,
            Side.SELL,
            "19000",
            19 * 100 * (Fraction(3000, 19_000) + 2 * Fraction(6, 10_000) + Fraction(2, 1000)),
            id="inverse-sell",
        ),
    ],
)
def test_synthetic_market_pending_uses_native_adverse_band_and_max_cash_endpoint(
    tmp_path: Path, inverse: bool, side: Side, entry: str, risk: Fraction
) -> None:
    async def scenario() -> None:
        with financial_rig(
            tmp_path / "native-pending",
            inverse=inverse,
            wallet="1" if inverse else "100000",
            collateral="0.1" if inverse else "20",
        ) as f:
            req = order(f.r.settings.profiles[0], side=side, quantity="19" if inverse else "1")
            f.source.declare(req)
            if inverse:
                f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                    dispatch_key=req.dispatch_key,
                    is_fast=False,
                    declared_stop=D(18000) if side is Side.BUY else D(22000),
                )
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            cut = f.account().capture()
            assert cut.fill_ids == ()
            pending = cut.account.venues[0].pending_entries[0]
            assert pending.leg.entry_price == D(entry)
            assert pending.mark_price == (D(20000) if inverse else D(100))
            assert pending.leg.entry_price != pending.mark_price
            assert cut.pools[0].pending_margin == (D("0.01") if inverse else D("10.5"))
            assert cut.pools[0].available_cash == (D("0.99") if inverse else D("99989.5"))
            facts = f.account().guard(None).venues[VenueId.BINANCE]
            assert f.policy.ceilings.f_v[VenueId.BINANCE] == D("0.0006")
            assert f.policy.ceilings.slippage_allowance == D("0.002")
            assert Fraction(facts.open_at_risk_usd) == expected_up8(risk)
            assert facts.pending_entries == 1
            if not inverse and side is Side.BUY:
                baseline = Fraction(10) + Fraction(6, 10_000) * 190 + Fraction(2, 1000) * 90
                assert Fraction(facts.open_at_risk_usd) - expected_up8(baseline) == Fraction(
                    "5.003"
                )
            assert cut.inputs.reservation_ledger.items == ()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("market", "PAPER_RESERVATION_PRICED_LIMIT_REQUIRED"),
        ("cap", "PAPER_RESERVATION_ORIGINAL_PRICE_CAP_EXCEEDED"),
        ("stop", "PAPER_RESERVATION_ORIGINAL_STOP_CHANGED"),
        ("quantity", "PAPER_RESERVATION_APPROVED_UNITS_EXCEEDED"),
    ],
)
def test_h1_original_bounded_entry_cannot_become_market_or_change_cap_stop_units(
    tmp_path: Path, fault: str, reason: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / fault) as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            before, rows = encode_financial(f.account().capture()), counts(f)
            req = order(
                f.r.settings.profiles[0],
                price=None if fault == "market" else "101",
                quantity="2" if fault == "quantity" else "1",
            )
            bind_original_reservation(f, req, entry_price=D(100) if fault == "cap" else D(101))
            f.source.declare(req)
            if fault == "stop":
                f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                    dispatch_key=req.dispatch_key,
                    is_fast=False,
                    declared_stop=D(89),
                )
            with pytest.raises(FinancialError, match=reason):
                await f.r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before
            assert len(f.source.ledger.items[0].events) == 1
            assert f.source.ledger.items[0].events[0].kind.value == "DISPATCH"

    asyncio.run(scenario())


def assert_cash_metadata_refusals(encoded: bytes) -> None:
    for field, value in (
        ("root_sha256", "f" * 64),
        ("unit", "USDT"),
        ("utc_ns", json.loads(encoded)["inputs"]["utc_ns"] + 1),
    ):
        body = json.loads(encoded)
        body["pools"][0]["available_cash_terms"][field] = value
        with pytest.raises((FinancialError, ValidationError)):
            decode_financial(canonical_bytes(body))


def test_one_inverse_contract_cash_parts_keep_exact403_sum_without_scalar_or_rounding(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(
            tmp_path / "exact-cash-parts", inverse=True, wallet="1", collateral="0.01"
        ) as f:
            req = order(f.r.settings.profiles[0])
            f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                dispatch_key=req.dispatch_key,
                is_fast=False,
                declared_stop=D(18000),
            )
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            cut = f.account().capture()
            pool = cut.pools[0]
            # Independent algebra: q*CS/(low*L) = 1/1900 under original Core400 math.
            original_pending = Context(prec=400).divide(D(1), D(1900))
            expected = Fraction(1) - Fraction(original_pending)
            terms = pool.available_cash_terms
            assert terms.fraction() == expected
            assert pool.pending_margin == original_pending
            assert terms.root_sha256 == cut.transition_sha256
            assert terms.utc_ns == cut.inputs.utc_ns
            assert {p.unit for p in terms.parts} == {"BTC"}
            assert len(terms.parts) == 4
            assert sum(p.component_id.startswith("SEED:") for p in terms.parts) == 1
            assert all(len(p.native_amount.as_tuple().digits) <= 400 for p in terms.parts)
            assert len(str(expected.numerator)) == 403
            with pytest.raises(
                PaperCashScalarUnavailableError, match="PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED"
            ):
                _ = pool.available_cash
            facts = f.account().guard(None).venues[VenueId.BINANCE]
            assert facts.equity_guard_usd == 20000
            assert f.policy.ceilings.f_v[VenueId.BINANCE] == D("0.0006")
            assert f.policy.ceilings.slippage_allowance == D("0.002")
            expected_risk = 100 * (
                Fraction(3000, 18_000) + 2 * Fraction(6, 10_000) + Fraction(2, 1000)
            ) + (20_000 - 18_000) * (1 + Fraction(2, 1000))
            assert Fraction(facts.open_at_risk_usd) == expected_up8(expected_risk)
            encoded = encode_financial(cut)
            assert_cash_metadata_refusals(encoded)
            payloads = [
                e.payload
                for e in Outbox(f.r.owner).read(after=0, limit=256)
                if e.kind == "PAPER_FINANCIAL_V1"
            ]
            assert payloads[-1]["cut_json"] == encoded.decode("ascii")
            f.r.owner.call(lambda w: AuditLog(w, f.r.clock).verify())
            body = json.loads(encoded)
            assert "available_cash" not in body["pools"][0]
            assert "available_cash_terms" in body["pools"][0]
            f.restart()
            restored = f.account().capture()
            assert encode_financial(restored) == encoded
            assert restored.pools[0].available_cash_terms.fraction() == expected
            rows = counts(f)
            with pytest.raises(
                PaperCashScalarUnavailableError, match="PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED"
            ):
                await f.r.venue.balances(deadline_ns=DEADLINE)
            assert counts(f) == rows

    asyncio.run(scenario())


def native_cash_component(amount: str, *, unit: str, identity: str) -> PaperCashAmount:
    dimensions = USD if unit == "USD" else nav_dimensions(VenueId.BINANCE.value)
    return PaperCashAmount.original(
        PaperCashPart(
            component_id=identity,
            native_amount=D(amount),
            sign=1,
            unit=unit,
            dimensions=dimensions,
            source_id="PUBLIC-ORIGINAL-" + identity,
            source_utc_ns=1,
            prefix_sha256="a" * 64,
        ),
        root="b" * 64,
        utc=1,
    )


def test_paper_exact_ratio_retains_originals_and_refuses_nonterminating_scalar() -> None:
    numerator = native_cash_component("7", unit="USD", identity="ACTUAL-SEED")
    denominator = native_cash_component("3", unit="NAV", identity="ACTUAL-UNITS")
    ratio = numerator.combine(denominator, "DIV", unit="USD/NAV", root="b" * 64, utc=1)
    assert ratio.fraction() == Fraction(7, 3)
    assert len(ratio.parts) == 2
    assert tuple(p.native_amount for p in ratio.parts) == (D(7), D(3))
    encoded = ratio.model_dump_json().encode("utf-8")
    assert PaperCashAmount.model_validate_json(encoded, strict=True) == ratio
    with pytest.raises(
        PaperCashScalarUnavailableError, match="PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED"
    ):
        ratio.scalar400_exact()
    assert ratio.projection()["paper_cash_domain"] == "PAPER_EXACT_COMPONENTS_V1"


@pytest.mark.parametrize(
    "fault",
    [
        "version_bool",
        "book",
        "operation",
        "forward",
        "unit",
        "orphan",
        "zero",
        "future",
        "sign_bool",
        "coefficient401",
    ],
)
def test_exact_cash_graph_refuses_foreign_operations_units_and_original_metadata(
    fault: str,
) -> None:
    left = native_cash_component("7", unit="USD", identity="NUMERATOR")
    right = native_cash_component("3", unit="NAV", identity="DENOMINATOR")
    ratio = left.combine(right, "DIV", unit="USD/NAV", root="b" * 64, utc=1)
    body = json.loads(ratio.model_dump_json())
    if fault == "version_bool":
        body["version"] = True
    elif fault == "book":
        body["book"] = RiskBook.SIMULATION.value
    elif fault == "operation":
        body["nodes"][-1]["kind"] = "EVAL"
    elif fault == "forward":
        body["nodes"][-1]["right"] = len(body["nodes"]) - 1
    elif fault == "unit":
        body["nodes"][-1]["kind"] = "ADD"
    elif fault == "orphan":
        body["nodes"].append(body["nodes"][0])
        body["dimensions"] = body["nodes"][0]["part"]["dimensions"]
    elif fault == "zero":
        body["nodes"][1]["part"]["native_amount"] = "0"
    elif fault == "future":
        body["nodes"][0]["part"]["source_utc_ns"] = 2
    elif fault == "sign_bool":
        body["nodes"][0]["part"]["sign"] = True
    else:
        body["nodes"][0]["part"]["native_amount"] = "1" * 401
    with pytest.raises((ValidationError, PaperCashError)):
        PaperCashAmount.model_validate_json(canonical_bytes(body), strict=True)


def native_asset_component(amount: str, *, asset: str, identity: str) -> PaperCashAmount:
    return PaperCashAmount.original(
        PaperCashPart(
            component_id=identity,
            native_amount=D(amount),
            sign=1,
            unit=asset,
            dimensions=asset_dimensions(asset),
            source_id="PUBLIC-ORIGINAL-" + identity,
            source_utc_ns=1,
            prefix_sha256="a" * 64,
        ),
        root="b" * 64,
        utc=1,
    )


@pytest.mark.parametrize("kind", ["ADD", "SUB"])
def test_exact_cash_never_adds_or_subtracts_two_different_units(
    kind: Literal["ADD", "SUB"],
) -> None:
    usdt = native_asset_component("7", asset="USDT", identity="USDT-WALLET")
    fee = native_asset_component("3", asset="USDT", identity="USDT-FEE")
    btc = native_asset_component("3", asset="BTC", identity="BTC-WALLET")
    same = usdt.combine(fee, kind, unit="USDT", root="b" * 64, utc=1)
    assert same.fraction() == (10 if kind == "ADD" else 4)
    assert same.dimensions == asset_dimensions("USDT")
    # The exact evaluator itself refuses, before any carrier model is validated.
    with pytest.raises(PaperCashError, match="PAPER_CASH_ADDS_DIFFERENT_UNITS") as refused:
        usdt.combine(btc, kind, unit="USDT", root="b" * 64, utc=1)
    assert type(refused.value) is PaperCashError
    # A stored graph is refused by its structural unit check, not by a later result-unit
    # comparison, even when it declares the right-hand unit as its result.
    body = json.loads(
        usdt.combine(btc, "MUL", unit="USDT*BTC", root="b" * 64, utc=1).model_dump_json()
    )
    body["nodes"][-1]["kind"] = kind
    body["dimensions"] = [list(row) for row in asset_dimensions("BTC")]
    with pytest.raises(ValidationError, match="PAPER_CASH_ADDS_DIFFERENT_UNITS"):
        PaperCashAmount.model_validate_json(canonical_bytes(body), strict=True)


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.LIVE])
def test_exact_paper_components_cannot_cross_native_book_boundary(book: RiskBook) -> None:
    account = _paper()
    venue = account.venues[0]
    amount = native_cash_component("200", unit="USD", identity="PAPER-ONLY-POOL")
    pool = replace(venue.pools[0], wallet_balance=amount, margin_balance=amount)
    with pytest.raises(
        ValueError,
        match=(
            r"exact PAPER cash is refused outside the PAPER book|"
            r"paper guard facts require a BACKTEST, SIMULATION or PAPER account"
        ),
    ):
        PaperAccount(book=book, venues=(replace(venue, pools=(pool,)),), as_of_ns=1, facts_seq=1)
    paper = replace(account, book=RiskBook.PAPER, venues=(replace(venue, pools=(pool,)),))
    actual = paper_guard_facts(paper, _ceiling(), _steps(venue.venue), None)
    legacy = paper_guard_facts(account, _ceiling(), _steps(venue.venue), None)
    assert (
        actual.venues[venue.venue].equity_guard_usd == legacy.venues[venue.venue].equity_guard_usd
    )
    assert actual.headroom_total_usd == legacy.headroom_total_usd
    assert actual.total_latch == legacy.total_latch


@pytest.mark.parametrize("field", ["fast", "stop"])
def test_original_financial_intent_cannot_reclassify_a_committed_dispatch(
    tmp_path: Path, field: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / field) as f:
            req = await open_position(f)
            before = encode_financial(f.account().capture())
            rows = counts(f)
            old = f.source.terms[req.dispatch_key]
            f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                dispatch_key=old.dispatch_key,
                is_fast=not old.is_fast if field == "fast" else old.is_fast,
                declared_stop=D(89) if field == "stop" else old.declared_stop,
            )
            with pytest.raises(FinancialError, match="PAPER_FINANCIAL_ORIGINAL_INTENT_CHANGED"):
                await f.r.venue.refresh()
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before
            f.source.terms[req.dispatch_key] = old
            f.restart()
            assert encode_financial(f.account().capture()) == before

    asyncio.run(scenario())
