"""Actual Source publication and parsed Hub REST over declared synthetic market DATA.

The real existing Hub/CandleStore/clock/source graph owns all publication facts.
Other pack fields are explicit DATA; this grants no Hub readiness, native phase
acceptance or trading authority. No UnitSource or donated publication is used.
"""

from pathlib import Path

from tests.unit.binance_read.scripted import query_of, response
from tests.unit.brain import pack_builders, score_builders
from tests.unit.ctl.market_source_support import BTC, native_world
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.support import run_async
from trader.adapters.base.transport import HttpRequest, HttpResponse
from trader.agent.brain.baselines import BaselineBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_baselines import HubBaselineSource
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_baseline_state import BaselinePolicyV1
from trader_domain.brain_pack import EvidencePack, PackSession, SymbolFacts
from trader_domain.brain_records import (
    BaselineCohortRecord,
    BaselineOutcomeRecord,
    ExchangeTimingV1,
)
from trader_domain.brain_targets import (
    CLIMATOLOGY_HORIZONS_S,
    HOUR_MS,
    MINUTE_MS,
    SECOND_MS,
    TARGET_HISTORY_HOURS,
    LabelPolicy,
    LabelStatus,
    frozen_targets_of,
    reference_open_ms,
)
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractFamily


def test_actual_source_publication_joins_same_pack_and_parsed_hub_label_read(  # noqa: PLR0915 - one scoped actual Source/journal lifetime
    tmp_path: Path,
) -> None:
    world = native_world(history=make_history_settings())
    world.load()
    paths = [tmp_path / name for name in ("journal", "packs")]
    for path in paths:
        path.mkdir(mode=0o700)

    async def scenario() -> None:  # noqa: PLR0915 - keep actual owner values in this one scope
        try:
            report = await world.bundle.service.refresh_round()
            assert report.installed == report.attempted == world.bundle.service.policy.sample_count
            world.hub.watch((BTC,))
            store = world.hub.candles
            assert store is not None
            exchange = world.bundle.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            captured_clock = ExchangeTimingV1.from_owned(exchange.observe())
            assert captured_clock.exchange_ms is not None
            hour_end = captured_clock.exchange_ms // HOUR_MS * HOUR_MS
            incoming = tuple(
                score_builders.hours(
                    score_builders.alternating_closes(TARGET_HISTORY_HOURS + 1), end_ms=hour_end
                )
            )
            # add_history is the existing successful producer boundary; its
            # actual bound writer, not this test, creates the publication.
            merged = store.add_history(BTC, Timeframe.H1, incoming)
            assert merged.added == len(incoming)
            publication = store.series_observation_publication(BTC, Timeframe.H1)
            assert publication is not None
            assert publication[3].closed == store.closed(BTC, Timeframe.H1) == incoming
            assert publication[0].monotonic_after_ns == publication[3].original_observed_mono_ns
            assert captured_clock.observation is not None
            assert captured_clock.observation.estimate.offset_ns is not None
            assert publication[2] <= (
                captured_clock.observation.host_utc_ns
                + captured_clock.observation.estimate.offset_ns
            )
            labels = LabelPolicy()
            policy = BaselinePolicyV1(
                cadence_s=900,
                horizons_s=CLIMATOLOGY_HORIZONS_S,
                embargo_s=labels.embargo_s,
                void_after_s=labels.void_after_s,
                max_record_lag_s=labels.max_record_lag_s,
                half_life_days=30,
            )
            with (
                BrainJournal.open(
                    paths[0], world.clock, state_digest=provider_state_digest
                ) as journal,
                PackStore(paths[1]) as packs,
            ):
                source = HubBaselineSource(world.hub, packs, exchange)
                book = BaselineBook(
                    journal,
                    world.clock,
                    load_pack=packs.get,
                    observe=lambda: ExchangeTimingV1.from_owned(exchange.observe()),
                    source=source,
                )
                builds: list[int] = []

                def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                    assert symbols == (BTC,)
                    builds.append(cut)
                    original_bars = tuple(
                        bar
                        for bar in publication[3].closed
                        if bar.closed and bar.open_time_ms + HOUR_MS <= cut
                    )[-(TARGET_HISTORY_HOURS + 1) :]
                    targets = frozen_targets_of(original_bars, cut)
                    assert targets is not None
                    snapshot = world.hub.view.symbol(BTC)
                    assert snapshot is not None
                    assert snapshot.record.family is ContractFamily.CRYPTO_PERPETUAL
                    data = pack_builders.symbol_facts(BTC, bars=0)
                    # Price/quality fields are declared pack DATA. Family and
                    # B3 statistics come from this actual original Source cut.
                    facts = SymbolFacts.model_validate(
                        {
                            **data.model_dump(mode="python"),
                            "family": snapshot.record.family,
                            "venue": snapshot.record.venue,
                            "session": PackSession.CONTINUOUS,
                            "stats": targets.stats,
                            "regime": targets.regime,
                        },
                        strict=True,
                    )
                    pack = EvidencePack.seal(as_of_exch_ms=cut, symbols=(facts,))
                    packs.put(pack)
                    return PackBuild(pack, ())

                captured = book.capture(
                    captured_clock.exchange_ms,
                    (BTC,),
                    policy,
                    build_pack=build,
                    exchange_ms=lambda: exchange.corrected_utc_ns() // NS_PER_MS,
                )
                assert builds == [captured.as_of_exch_ms]
                assert captured.build.pack is not None
                assert captured.witnesses[BTC].bar_count == len(incoming)
                assert captured.witnesses[BTC].source_corrected_utc_ns == publication[2]
                assert captured.witnesses[BTC].confirmed == captured.captured
                cohort_entry = next(
                    entry
                    for entry in journal.replay()
                    if isinstance(entry.record, BaselineCohortRecord)
                )
                cohort = cohort_entry.record
                assert isinstance(cohort, BaselineCohortRecord)
                original_line = cohort_entry.line()
                expected_pages: dict[int, tuple[int, int]] = {}
                for subject in cohort.subjects:
                    assert subject.target is not None
                    start = reference_open_ms(subject.target.receipt_ms)
                    end = start + subject.horizon_s * SECOND_MS
                    expected_pages[end - 1] = start, subject.horizon_s // 60
                ready = max(expected_pages) + 1 + cohort.policy.embargo_s * SECOND_MS
                world.clock.advance_ns(ready * NS_PER_MS - world.clock.now_utc_ns())
                await world.bundle.service.refresh_round()

                def answer(request: HttpRequest) -> HttpResponse:
                    query = query_of(request)
                    assert query["symbol"] == BTC
                    assert query["interval"] == "1m"
                    end = int(query["endTime"])
                    start, count = expected_pages[end]
                    assert int(query["limit"]) == count
                    bars = tuple(
                        score_builders.flat_minute(at) for at in range(start, end, MINUTE_MS)
                    )
                    assert len(bars) == count
                    return response(
                        [
                            [
                                bar.open_time_ms,
                                str(bar.open),
                                str(bar.high),
                                str(bar.low),
                                str(bar.close),
                                str(bar.volume),
                                bar.close_time_ms,
                                str(bar.quote_volume),
                                bar.trades,
                                str(bar.taker_buy_volume),
                                str(bar.taker_buy_quote_volume),
                                "0",
                            ]
                            for bar in bars
                        ]
                    )

                world.http.on("/fapi/v1/klines", answer)
                before = world.http.paths().count("/fapi/v1/klines")
                result = await book.advance()
                assert len(result.outcomes) == len(cohort.subjects)
                assert world.http.paths().count("/fapi/v1/klines") - before == len(cohort.subjects)
                outcomes = [
                    entry.record
                    for entry in journal.replay()
                    if isinstance(entry.record, BaselineOutcomeRecord)
                ]
                assert {row.cohort_record_hash for row in outcomes} == {cohort_entry.record_hash}
                for row in outcomes:
                    assert row.label.status is LabelStatus.RESOLVED
                    assert row.evidence.page.end_ms in expected_pages
                    assert row.source_sha256 == row.evidence.sha256()
                    assert row.available.observation is not None
                    assert row.evidence.completion_mono_ns <= row.available.observation.monotonic_ns
                assert (
                    next(
                        entry.line()
                        for entry in journal.replay()
                        if isinstance(entry.record, BaselineCohortRecord)
                    )
                    == original_line
                )
                assert packs.get(cohort.pack_sha256) == captured.build.pack
        finally:
            await world.hub.stop()
            await world.streams.aclose()
            await world.http.aclose()
            assert world.hub.live_tasks == world.hub.leaked_tasks == 0
            assert world.streams.live_sessions == ()

    run_async(scenario())
