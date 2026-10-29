"""Real file restart, exact derived money, original policy and UTC opening cut."""

import asyncio
import hashlib
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, Faults, Intents
from tests.unit.paper.test_financial_root import financial_rig, open_position
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import PaperWire
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.events import Outbox
from trader.store.repos.paper import PaperRepository
from trader_domain.clock import ClockOffsetEstimator, OffsetSample
from trader_domain.market_quality import RestRttWindow
from trader_domain.paper_cash import PaperCashAmount, PaperCashScalarUnavailableError, cash_fraction
from trader_domain.paper_financial import (
    FinancialError,
    PaperCashFlow,
    PaperDayOpening,
    PaperFinancialPolicy,
    PaperPoolPrice,
    encode_financial,
)
from trader_domain.paper_ports import encode_state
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
            f.r.owner.call(
                lambda w: w.execute(
                    "UPDATE event_outbox SET payload_json='{}' WHERE kind=?", (kind,)
                )
            )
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


def test_actual_funding_bankruptcy_and_negative_midnight_opening_reopen_without_clamping(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "bankrupt-midnight", wallet="10.1", collateral="10.1") as f:
            f.r.inputs.asks = ((D(100), D(100)),)
            await open_position(f)
            await f.r.venue.funding(
                f.r.settings.profiles[0].key,
                "PUBLIC-FUNDING-BANKRUPTCY",
                D(1),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            old = f.account().capture()
            engine = old.states[0].engines[0]
            assert engine.quantity == 0
            assert engine.income[-1].amount == -100
            assert engine.wallet == D("-91.2")
            assert engine.fills[-1].liquidation_reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
            assert engine.fills[-1].liquidation_price_source == "INJECTED_OBSERVED_MARK"
            assert old.pools[0].wallet_terms.fraction() == Fraction("-91.2")
            assert old.pools[0].funding_terms.fraction() == -100
            assert old.pools[0].commissions_terms.fraction() == Fraction("1.3")
            assert old.account_graph.total_latch
            assert old.account_graph.venues[0].daily_latch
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
            prefix = b"".join(encode_state(state) for state in old.states)
            f.source.openings = (
                PaperDayOpening(
                    venue=VenueId.BINANCE,
                    day_start_utc_ns=day,
                    pools=(
                        PaperPoolPrice(
                            venue=VenueId.BINANCE,
                            pool_id=f.policy.pools[0].pool_id,
                            usd_price=D(1),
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
            assert cash_fraction(venue.day_start_equity_usd) == Fraction("-91.2")
            assert cut.pools[0].wallet_terms.fraction() == Fraction("-91.2")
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
                "-91.2"
            )

    asyncio.run(scenario())
