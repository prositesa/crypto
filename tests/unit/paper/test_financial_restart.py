"""Real file restart, exact derived money, original policy and UTC opening cut."""

import asyncio
import hashlib
import sqlite3
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, Faults, Intents, order
from tests.unit.paper.test_financial_root import FinancialRig, counts, financial_rig, open_position
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import PaperWire
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.events import Outbox
from trader.store.repos.paper import PaperRepository
from trader_domain.clock import ClockOffsetEstimator, OffsetSample
from trader_domain.market_quality import RestRttWindow
from trader_domain.paper_cash import PaperCashAmount, PaperCashScalarUnavailableError, cash_fraction
from trader_domain.paper_financial import (
    FinancialError,
    PaperCashFlow,
    PaperDayOpening,
    PaperFinancialCut,
    PaperFinancialPolicy,
    PaperIntentFinancial,
    PaperPoolPrice,
    encode_financial,
)
from trader_domain.paper_ports import PaperEngineRecord, PaperState, encode_state
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import VenueId

D = Decimal
DAY = 86_400_000_000_000


def test_exact_current400_native_liquidation_financial_cut_survives_actual_reopen(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "exact") as f:
            await open_position(f)
            f.r.inputs.mark = D(80)
            f.r.inputs.bids, f.r.inputs.asks = ((D(79), D(100)),), ((D(81), D(100)),)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            cut = f.account().capture()
            engine = cut.states[0].engines[0]
            assert engine.quantity == 0
            assert engine.fills[-1].liquidation
            assert len(engine.fills[-1].price.as_tuple().digits) == 400
            assert cut.pools[0].wallet == engine.wallet
            before = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == before
            with localcontext() as ctx:
                ctx.prec = 5
                result = (await f.r.venue.balances(deadline_ns=DEADLINE)).snapshot
            assert result is not None
            assert result[0].wallet_balance == cut.pools[0].wallet
            assert result[0].unrealized_pnl == 0

    asyncio.run(scenario())


def test_persisted_original_policy_cannot_be_replaced_by_a_new_seed_description(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "policy") as f:
            await open_position(f)
            before = encode_financial(f.account().capture())
            changed = PaperFinancialPolicy.model_validate_json(
                encode_financial(f.policy).replace(
                    b"PUBLIC-E15-FINANCIAL-POLICY", b"PUBLIC-E15-DIFFERENT-POLICY"
                ),
                strict=True,
            )
            other = PaperRepository(f.r.owner, financial_policy=changed, financial_source=f.source)
            with pytest.raises(
                AuditIntegrityError, match="PAPER_FINANCIAL_AUDITED_BINDINGS_CHANGED"
            ):
                other.financial_cut()
            assert encode_financial(f.account().capture()) == before
            f.restart()
            assert encode_financial(f.account().capture()) == before

    asyncio.run(scenario())


def test_explicit_virtual_flow_changes_units_and_day_basis_once_without_profit_credit(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "flow") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            f.source.flows = (
                PaperCashFlow(
                    flow_id="PUBLIC-FLOW-1",
                    venue=f.r.settings.scope.venue_id,
                    pool_id=f.policy.pools[0].pool_id,
                    amount=D(100),
                    usd_price=D(1),
                    utc_ns=f.r.clock.now_utc_ns(),
                    source="PUBLIC-EXPLICIT-VIRTUAL-CAPITAL",
                ),
            )
            await f.r.venue.refresh()
            first = f.account().capture()
            venue = first.account.venues[0]
            assert first.pools[0].wallet == 100100
            assert (
                venue.reference_capital_usd
                == venue.nav_units
                == venue.day_start_equity_usd
                == 100100
            )
            assert venue.hwm_nav == 1
            await f.r.venue.refresh()
            after = f.account().capture()
            assert after.pools[0].wallet == 100100
            assert after.account.venues[0].nav_units == 100100
            assert after.pools[0].external_flows == 100
            f.restart()
            assert encode_financial(f.account().capture()) == encode_financial(after)

    asyncio.run(scenario())


def test_midnight_uses_actual_opening_prefix_and_prices_not_current_profit(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "midnight") as f:
            await open_position(f)
            old = f.account().capture()
            day = (f.r.clock.now_utc_ns() // DAY + 1) * DAY
            f.r.clock.advance_ns(day - f.r.clock.now_utc_ns())
            f.r.inputs.publish()
            # Fresh actual injected clock probe/RTT sample, not a staleness waiver.
            clock = f.r.clock
            exchange = ClockOffsetEstimator(clock)
            exchange.record(
                OffsetSample(
                    0,
                    0,
                    0,
                    clock.now_utc_ns(),
                    clock.monotonic_ns(),
                    clock.now_utc_ns() // 1_000_000,
                )
            )
            f.r.market = PaperMarket(f.r.inputs, clock, exchange, f.r.inputs)
            samples = RestRttWindow()
            assert samples.add("fapi", clock.monotonic_ns(), 20.0)
            f.r.wire = PaperWire(samples, Faults(()))
            f.r.venue = PaperVenue(
                f.r.settings,
                f.r.market,
                f.r.wire,
                f.r.repo,
                Intents(),
                f.r.waiter,
                financial_store=f.r.repo,
            )
            with pytest.raises(
                FinancialError, match="PAPER_MIDNIGHT_ACTUAL_OPENING_PREFIX_REQUIRED"
            ):
                await f.r.venue.refresh()
            assert encode_financial(f.account().capture()) == encode_financial(old)
            prefix = b"".join(encode_state(s) for s in old.states)
            f.source.openings = (
                PaperDayOpening(
                    venue=f.r.settings.scope.venue_id,
                    day_start_utc_ns=day,
                    pools=(
                        PaperPoolPrice(
                            venue=f.r.settings.scope.venue_id,
                            pool_id=f.policy.pools[0].pool_id,
                            usd_price=D(1),
                            utc_ns=day,
                            source="PUBLIC-MIDNIGHT-USD-INDEX",
                        ),
                    ),
                    marks=((f.r.settings.profiles[0].key, D(95)),),
                    source="PUBLIC-RECORDED-NO-INTERVENING-CASH-OPENING",
                    window_start_utc_ns=old.inputs.utc_ns,
                    window_end_utc_ns=clock.now_utc_ns(),
                    window_sha256=hashlib.sha256(prefix + b":MIDNIGHT:95").hexdigest(),
                    state_prefix=old.states,
                ),
            )
            await f.r.venue.refresh()
            current = f.account().capture()
            assert current.account.venues[0].day_start_equity_usd == D("99993.9495")
            assert current.pools[0].wallet == old.pools[0].wallet
            assert current.inputs.utc_ns > old.inputs.utc_ns
            await f.r.venue.funding(
                f.r.settings.profiles[0].key,
                "PUBLIC-MIDNIGHT-FUNDING",
                D("0.001"),
                utc_ns=clock.now_utc_ns(),
            )
            funded = f.account().capture()
            assert funded.pools[0].funding == D("-0.1")
            assert funded.account.venues[0].day_start_equity_usd == D("99993.9495")
            assert funded.pools[0].wallet == current.pools[0].wallet - D("0.1")
            f.restart()
            assert encode_financial(f.account().capture()) == encode_financial(funded)

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["PAPER_TRANSITION_V1", "PAPER_FINANCIAL_V1"])
def test_actual_native_or_financial_outbox_corruption_refuses_reader_and_reopen(
    tmp_path: Path, kind: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / kind) as f:
            await open_position(f)
            assert f.account().capture().fill_ids

            def corrupt(writer: WriterConnection) -> None:
                schema = writer.execute(
                    "SELECT sql FROM sqlite_master WHERE type='trigger' "
                    "AND name='event_outbox_no_update'"
                ).fetchone()
                assert schema is not None
                definition = schema[0]
                assert type(definition) is str
                with writer.transaction():
                    with pytest.raises(sqlite3.IntegrityError, match="append-only row"):
                        writer.execute(
                            "UPDATE event_outbox SET payload_json='{}' WHERE kind=?", (kind,)
                        )
                    # Existing E4 test-only media-fault pattern; production stays append-only.
                    writer.execute("DROP TRIGGER event_outbox_no_update")
                    try:
                        writer.execute(
                            "UPDATE event_outbox SET payload_json='{}' WHERE kind=?", (kind,)
                        )
                    finally:
                        writer.execute(definition)
                restored = writer.execute(
                    "SELECT sql FROM sqlite_master WHERE type='trigger' "
                    "AND name='event_outbox_no_update'"
                ).fetchone()
                assert restored is not None
                assert restored[0] == definition

            f.r.owner.call(corrupt)
            with pytest.raises(AuditIntegrityError):
                f.account().capture()
            with pytest.raises(AuditIntegrityError):
                f.restart()

    asyncio.run(scenario())


def test_nonterminating_flow_nav_is_durable_exact_truth_with_explicit_scalar_refusal(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "exact-nav") as f:
            await open_position(f)
            before = f.account().capture()
            equity_before = Fraction("99998.9495")
            f.source.flows = (
                PaperCashFlow(
                    flow_id="PUBLIC-NONTERMINATING-NAV-FLOW",
                    venue=VenueId.BINANCE,
                    pool_id=f.policy.pools[0].pool_id,
                    amount=D(100),
                    usd_price=D(1),
                    utc_ns=f.r.clock.now_utc_ns(),
                    source="PUBLIC-ORIGINAL-EXACT-FLOW",
                ),
            )
            await f.r.venue.refresh()
            cut = f.account().capture()
            venue = cut.account_graph.venues[0]
            expected = Fraction(100000) + Fraction(100) / (equity_before / Fraction(100000))
            assert cash_fraction(venue.nav_units) == expected
            assert type(venue.nav_units) is PaperCashAmount
            assert cash_fraction(venue.reference_capital_usd) == 100100
            assert cash_fraction(venue.day_start_equity_usd) == 100100
            assert cut.pools[0].wallet == D("100099.9495")
            assert not venue.daily_latch
            assert not cut.account_graph.total_latch
            assert before.revision + 1 == cut.revision
            with pytest.raises(
                PaperCashScalarUnavailableError, match="PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED"
            ):
                f.account().guard(None)
            saved = encode_financial(cut)
            assert Outbox(f.r.owner).read(after=0, limit=256)[-1].payload[
                "cut_json"
            ] == saved.decode("ascii")
            f.r.owner.call(lambda w: AuditLog(w, f.r.clock).verify())
            f.restart()
            restored = f.account().capture()
            assert encode_financial(restored) == saved
            assert cash_fraction(restored.account_graph.venues[0].nav_units) == expected
            assert not restored.account_graph.venues[0].daily_latch

    asyncio.run(scenario())


def assert_inverse_funding_bankruptcy(cut: PaperFinancialCut) -> None:
    engine = cut.states[0].engines[0]
    assert engine.quantity == 0
    assert engine.income[-1].amount == D("-0.11")
    assert engine.wallet == D("-0.010065")
    assert engine.fills[-1].liquidation_reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
    assert engine.fills[-1].liquidation_price_source == "INJECTED_OBSERVED_MARK"
    assert engine.fills[-1].price == 20000
    assert engine.fills[-1].commission == D("0.0000625")
    assert cut.instruments[0].signed_collateral == D("-0.010065")
    assert cut.instruments[0].isolated_debt == D("0.010065")
    assert cut.instruments[0].posted_collateral == 0
    assert cut.pools[0].wallet_terms.fraction() == Fraction("-0.010065")
    assert cut.pools[0].funding_terms.fraction() == Fraction("-0.11")
    assert cut.pools[0].commissions_terms.fraction() == Fraction("0.000065")
    assert cut.account_graph.total_latch
    assert cut.account_graph.venues[0].daily_latch


def test_actual_funding_bankruptcy_and_negative_midnight_opening_reopen_without_clamping(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(
            tmp_path / "bankrupt-midnight", wallet="0.1", collateral="0.1", inverse=True
        ) as f:
            req = order(f.r.settings.profiles[0])
            f.source.terms[req.dispatch_key] = PaperIntentFinancial(
                dispatch_key=req.dispatch_key, is_fast=False, declared_stop=D(18000)
            )
            await f.r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            f.r.inputs.publish()
            await f.r.venue.refresh()
            await f.r.venue.funding(
                f.r.settings.profiles[0].key,
                "PUBLIC-FUNDING-BANKRUPTCY",
                D(22),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            old = f.account().capture()
            assert_inverse_funding_bankruptcy(old)
            saved = encode_financial(old)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            day = (f.r.clock.now_utc_ns() // DAY + 1) * DAY
            f.r.clock.advance_ns(day - f.r.clock.now_utc_ns())
            f.r.inputs.publish()
            clock = f.r.clock
            exchange = ClockOffsetEstimator(clock)
            exchange.record(
                OffsetSample(
                    0,
                    0,
                    0,
                    clock.now_utc_ns(),
                    clock.monotonic_ns(),
                    clock.now_utc_ns() // 1_000_000,
                )
            )
            f.r.market = PaperMarket(f.r.inputs, clock, exchange, f.r.inputs)
            samples = RestRttWindow()
            assert samples.add("dapi", clock.monotonic_ns(), 20.0)
            f.r.wire = PaperWire(samples, Faults(()))
            f.r.venue = PaperVenue(
                f.r.settings,
                f.r.market,
                f.r.wire,
                f.r.repo,
                Intents(),
                f.r.waiter,
                financial_store=f.r.repo,
            )
            prefix = b"".join(encode_state(state) for state in old.states)
            f.source.openings = (
                PaperDayOpening(
                    venue=VenueId.BINANCE,
                    day_start_utc_ns=day,
                    pools=(
                        PaperPoolPrice(
                            venue=VenueId.BINANCE,
                            pool_id=f.policy.pools[0].pool_id,
                            usd_price=D(20000),
                            utc_ns=day,
                            source="PUBLIC-BANKRUPT-OPENING-USD",
                        ),
                    ),
                    marks=(),
                    source="PUBLIC-EXACT-BANKRUPT-NATIVE-PREFIX",
                    window_start_utc_ns=old.inputs.utc_ns,
                    window_end_utc_ns=day,
                    window_sha256=hashlib.sha256(prefix + b":BANKRUPT-MIDNIGHT").hexdigest(),
                    state_prefix=old.states,
                ),
            )
            await f.r.venue.refresh()
            cut = f.account().capture()
            venue = cut.account_graph.venues[0]
            assert cash_fraction(venue.day_start_equity_usd) == Fraction("-201.3")
            assert cut.pools[0].wallet_terms.fraction() == Fraction("-0.010065")
            assert cut.account_graph.total_latch
            assert venue.daily_latch
            assert venue.fast_latch
            assert venue.drawdown_rest_until_ns is not None
            assert cut.income_ids == old.income_ids
            assert cut.fill_ids == old.fill_ids
            f.r.owner.call(lambda w: AuditLog(w, clock).verify())
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved
            assert cash_fraction(f.account().account().venues[0].day_start_equity_usd) == Fraction(
                "-201.3"
            )

    asyncio.run(scenario())


def advance_to_current_midnight(f: FinancialRig) -> int:
    clock = f.r.clock
    day = (clock.now_utc_ns() // DAY + 1) * DAY
    clock.advance_ns(day - clock.now_utc_ns())
    f.r.inputs.publish()
    exchange = ClockOffsetEstimator(clock)
    exchange.record(
        OffsetSample(
            0, 0, 0, clock.now_utc_ns(), clock.monotonic_ns(), clock.now_utc_ns() // 1_000_000
        )
    )
    f.r.market = PaperMarket(f.r.inputs, clock, exchange, f.r.inputs)
    samples = RestRttWindow()
    assert samples.add("fapi", clock.monotonic_ns(), 20.0)
    f.r.wire = PaperWire(samples, Faults(()))
    f.r.venue = PaperVenue(
        f.r.settings,
        f.r.market,
        f.r.wire,
        f.r.repo,
        Intents(),
        f.r.waiter,
        financial_store=f.r.repo,
    )
    return day


def audited_midnight_opening(f: FinancialRig, old: PaperFinancialCut, day: int) -> PaperDayOpening:
    prefix = b"".join(encode_state(state) for state in old.states)
    return PaperDayOpening(
        venue=VenueId.BINANCE,
        day_start_utc_ns=day,
        pools=(
            PaperPoolPrice(
                venue=VenueId.BINANCE,
                pool_id=f.policy.pools[0].pool_id,
                usd_price=D(1),
                utc_ns=day,
                source="PUBLIC-EXACT-AUDITED-MIDNIGHT-INDEX",
            ),
        ),
        marks=((f.r.settings.profiles[0].key, D(95)),),
        source="PUBLIC-AUDITED-PRE-DAY-NATIVE-PREFIX",
        window_start_utc_ns=old.inputs.utc_ns,
        window_end_utc_ns=day,
        window_sha256=hashlib.sha256(prefix + b":EXACT-AUDITED-MIDNIGHT").hexdigest(),
        state_prefix=old.states,
    )


@pytest.mark.parametrize("fault", ["wallet", "window"])
def test_midnight_opening_requires_the_complete_actual_audited_preday_prefix(
    tmp_path: Path, fault: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / fault) as f:
            await open_position(f)
            old = f.account().capture()
            before, rows = encode_financial(old), counts(f)
            day = advance_to_current_midnight(f)
            opening = audited_midnight_opening(f, old, day)
            values = {name: getattr(opening, name) for name in type(opening).model_fields}
            if fault == "wallet":
                state = opening.state_prefix[0]
                engine = state.engines[0]
                engine_values = {name: getattr(engine, name) for name in type(engine).model_fields}
                engine_values["wallet"] = engine.wallet + D(1000)
                changed = PaperEngineRecord.model_validate(engine_values, strict=True)
                assert changed.fills == engine.fills
                assert changed.income == engine.income
                assert changed.wallet != engine.wallet
                state_values = {name: getattr(state, name) for name in type(state).model_fields}
                state_values["engines"] = (changed,)
                values["state_prefix"] = (PaperState.model_validate(state_values, strict=True),)
            else:
                values["window_start_utc_ns"] = old.inputs.utc_ns + 1
            f.source.openings = (PaperDayOpening.model_validate(values, strict=True),)
            reason = (
                "PAPER_MIDNIGHT_AUDITED_NATIVE_PREFIX_CHANGED"
                if fault == "wallet"
                else "PAPER_MIDNIGHT_AUDITED_PREFIX_WINDOW_CHANGED"
            )
            with pytest.raises(FinancialError, match=reason):
                await f.r.venue.refresh()
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before
            f.source.openings = (opening,)
            await f.r.venue.refresh()
            current = f.account().capture()
            assert cash_fraction(current.account_graph.venues[0].day_start_equity_usd) == Fraction(
                "99993.9495"
            )
            saved = encode_financial(current)
            f.restart()
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_same_day_cuts_cannot_rewrite_the_original_opening_quote(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "same-day-opening") as f:
            await open_position(f)
            old = f.account().capture()
            day = advance_to_current_midnight(f)
            opening = audited_midnight_opening(f, old, day)
            f.source.openings = (opening,)
            await f.r.venue.refresh()
            before, rows = encode_financial(f.account().capture()), counts(f)
            price = opening.pools[0]
            price_values = {name: getattr(price, name) for name in type(price).model_fields}
            price_values["usd_price"] = D(2)
            values = {name: getattr(opening, name) for name in type(opening).model_fields}
            values["pools"] = (PaperPoolPrice.model_validate(price_values, strict=True),)
            f.source.openings = (PaperDayOpening.model_validate(values, strict=True),)
            with pytest.raises(
                FinancialError, match="PAPER_FINANCIAL_ORIGINAL_DAY_OPENING_CHANGED"
            ):
                await f.r.venue.refresh()
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before
            f.source.openings = (opening,)
            await f.r.venue.refresh()
            cut = f.account().capture()
            assert cash_fraction(cut.account_graph.venues[0].day_start_equity_usd) == Fraction(
                "99993.9495"
            )
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved

    asyncio.run(scenario())


def test_cut_created_at_midnight_cannot_supply_a_counterfeit_preday_opening(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "missing-preday") as f:
            day = advance_to_current_midnight(f)
            await f.r.venue.balances(deadline_ns=DEADLINE)
            old = f.account().capture()
            assert old.inputs.utc_ns == day
            before, rows = encode_financial(old), counts(f)
            f.source.openings = (audited_midnight_opening(f, old, day),)
            with pytest.raises(FinancialError, match="PAPER_MIDNIGHT_NO_PRE_DAY_AUDITED_PREFIX"):
                await f.r.venue.refresh()
            assert counts(f) == rows
            assert encode_financial(f.account().capture()) == before
            f.source.openings = ()
            f.restart()
            assert encode_financial(f.account().capture()) == before

    asyncio.run(scenario())
