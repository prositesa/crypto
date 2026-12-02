"""Actual paired original-Core fills, admission, gap exclusion and owned-append lifetime."""

import asyncio
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.shadow import (
    DEADLINE,
    RUN,
    Sink,
    bounded,
    clock,
    engine,
    paper_profile,
    request,
    run_scenario,
    study,
)
from tests.unit.sim import NOW, frame
from trader.shadow.ledger import ShadowLedger
from trader.shadow.runtime import ShadowCaps, ShadowChampionAudit, ShadowEngine, ShadowStudy
from trader_domain.clock import ManualClock
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import IntentKey, RiskBook, trade_intent_id
from trader_domain.shadow_admission import ShadowWork
from trader_domain.shadow_thinning import ShadowInstance, ShadowOutcome, governor_decision
from trader_domain.venue_core import MarketFrame, VenueCore


def paper_episode(
    original: ShadowStudy, source_clock: ManualClock, *, funding_rate: Decimal | None = None
) -> tuple[VenueCore, ShadowChampionAudit]:
    """Actual PAPER requests/dispatch IDs, flat original cuts and native economics."""
    capital = original.champion.capital
    reference = VenueCore(
        paper_profile(original.champion.profile),
        source_clock,
        wallet=capital.wallet,
        isolated_collateral=capital.isolated_collateral,
        leverage=capital.leverage,
    )
    reference.observe(frame(now=source_clock.now_utc_ns()), book_sequence=500)
    # Prior strategy history changes the account wallet but is outside this opportunity's cut.
    prior = replace(
        original.champion,
        intent_key=IntentKey.model_validate(
            {**dict(original.champion.intent_key), "trigger_ref": "opp_01JC0000000000000000000001"},
            strict=True,
        ),
    )
    for close in (False, True):
        _, payload = request(prior, close=close, paper=True)
        reference.accept(payload)
        if not close:
            reference.funding(
                "prior-opportunity-funding", Decimal("0.002"), utc_ns=source_clock.now_utc_ns()
            )
    opening = reference.export_state()
    if source_clock.now_utc_ns() < original.trigger_utc_ns:
        source_clock.advance_ns(original.trigger_utc_ns - source_clock.now_utc_ns())
    intents: list[IntentKey] = []
    for close in (False, True):
        source, payload = request(original.champion, close=close, paper=True)
        intents.append(source)
        reference.accept(payload)
        if not close and funding_rate is not None:
            reference.funding(
                "original-opportunity-funding", funding_rate, utc_ns=source_clock.now_utc_ns()
            )
    saved = reference.export_state()
    return reference, ShadowChampionAudit(
        opening,
        saved,
        original.champion.intent_key,
        original.window_ref,
        original.trigger_utc_ns,
        tuple(intents),
        original.champion.risk_budget,
        reference.profile.margin_asset,
        original.model.cost_model_version,
        "actual-paper-twin",
        PaperResultQuality.COMPLETE,
    )


def test_paired_real_original_core_round_trips_share_stress_model_and_supplied_haircut() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        assert await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        for run in (original.champion, *original.variants):
            source_key, payload = request(run)
            await runtime.order(
                run.run_ref, source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
            )
            assert runtime.snapshot(run.run_ref).quantity == 1
            assert runtime.snapshot(run.run_ref).fill_audits[0].profile == "STRESS"
            source_key, payload = request(run, close=True)
            await runtime.order(
                run.run_ref, source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
            )
        results = await runtime.finish("study", source_clock, RUN, deadline_ns=DEADLINE)
        assert len(results) == 2
        for result in results:
            assert result.observation is not None
            # Buy101, sell99: gross-2, fees0.1, supplied1bp haircut0.02; risk budget10.
            assert Fraction(result.observation.net_r) == Fraction(-53, 250)
            assert result.outcome is ShadowOutcome.HYPOTHETICAL
            assert result.quality is PaperResultQuality.COMPLETE
            assert result.snapshot.quantity == 0
        registrations = sink.batches[0].registrations
        for registration in registrations:
            assert registration.twin is not None
            assert registration.simulated_intent_id != registration.twin.live_intent_id
            assert registration.simulated_intent_id != registration.twin.paper_intent_id
            assert registration.twin.live_intent_id == trade_intent_id(registration.original_intent)

    run_scenario(scenario())


def test_refused_forward_only_and_instance_replay_keep_all_raw_triggers() -> None:
    async def scenario() -> None:
        sink, source_clock = Sink(), clock()
        runtime = engine(sink, source_clock)
        forward = replace(study(forward_only=True), work=ShadowWork.TAPE_REPLAY)
        assert not await runtime.start(forward, source_clock, RUN, deadline_ns=DEADLINE)
        paper_stage = study()
        paper_stage = replace(
            paper_stage,
            work=ShadowWork.TAPE_REPLAY,
            variants=(replace(paper_stage.variants[0], instance=ShadowInstance.SH_5),),
        )
        assert not await runtime.start(paper_stage, source_clock, RUN, deadline_ns=DEADLINE)
        assert len(sink.batches) == 2
        assert all(not batch.registrations for batch in sink.batches)
        assert sum(len(batch.raw_triggers) for batch in sink.batches) == 4

    run_scenario(scenario())


def test_inverse_original_settlement_value_drives_supplied_haircut_and_risk_ratio() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(inverse=True), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        for selected in (original.champion, *original.variants):
            for close in (False, True):
                source_key, payload = request(selected, close=close)
                await runtime.order(
                    selected.run_ref, source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
                )
        results = await runtime.finish("study", source_clock, RUN, deadline_ns=DEADLINE)
        for result in results:
            assert result.snapshot.profile.margin_asset == "BTC"
            assert result.observation is not None
            # Contract100: gross -200/9999 BTC, fees10/9999, haircut2/9999;
            # supplied original risk is0.1 BTC, so exact net/R=-2120/9999.
            assert abs(Fraction(result.observation.net_r) - Fraction(-2120, 9999)) < Fraction(
                1, 10**39
            )

    run_scenario(scenario())


def test_actual_request_for_another_opportunity_is_refused_before_any_financial_change() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        other = replace(
            original.champion,
            intent_key=IntentKey.model_validate(
                {
                    **dict(original.champion.intent_key),
                    "trigger_ref": "opp_01JC0000000000000000000001",
                },
                strict=True,
            ),
        )
        source_key, payload = request(other)
        before = runtime.snapshot("champion")
        with pytest.raises(ValueError, match="original simulated request identity/scope"):
            await runtime.order(
                "champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
            )
        assert runtime.snapshot("champion") == before
        assert len(sink.batches) == 1
        with pytest.raises(ValueError, match="share the original causal opportunity"):
            replace(
                original, variants=(replace(original.variants[0], intent_key=other.intent_key),)
            )

    run_scenario(scenario())


def test_actual_cap_counts_new_study_and_governor_unknown_never_starts_it() -> None:
    async def scenario() -> None:
        sink, source_clock, original = Sink(), clock(), study()
        runtime = ShadowEngine(
            ShadowLedger("original-session", sink),
            ShadowCaps(1, 1, "measured"),
            lifetime_clock=source_clock,
        )
        assert not await runtime.start(
            original, source_clock, governor_decision(None, 50), deadline_ns=DEADLINE
        )
        assert await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        another = replace(
            original,
            study_ref="other",
            champion=replace(original.champion, run_ref="other-champion"),
            variants=(replace(original.variants[0], run_ref="other-variant"),),
        )
        assert not await runtime.start(another, source_clock, RUN, deadline_ns=DEADLINE)
        assert not sink.batches[-1].registrations

    run_scenario(scenario())


def test_failed_store_append_leaves_installed_financial_and_queue_state_unchanged() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        before = runtime.snapshot("champion")
        sink.fail = True
        source_key, payload = request(original.champion)
        with pytest.raises(OSError, match="original Store append failed"):
            await runtime.order(
                "champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
            )
        assert runtime.snapshot("champion") == before
        assert len(sink.batches) == 1

    run_scenario(scenario())


def test_cancellation_retains_completed_owned_append_and_actual_original_core_result() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        sink.block = True
        source_key, payload = request(original.champion)
        task = asyncio.create_task(
            runtime.order("champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE)
        )
        await bounded(sink.entered.wait())
        task.cancel()
        sink.release.set()
        with pytest.raises(asyncio.CancelledError):
            await bounded(task)
        assert runtime.snapshot("champion").quantity == 1
        assert len(sink.batches) == 2
        await runtime.close(source_clock, deadline_ns=DEADLINE)
        assert all(
            result.quality is PaperResultQuality.UNKNOWN for result in sink.batches[-1].results
        )

    run_scenario(scenario())


def test_real_source_gap_remains_ineligible_after_later_valid_fills() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        await runtime.mark_gap(
            original.champion.profile.key, "original-disconnect", source_clock, deadline_ns=DEADLINE
        )
        for run in (original.champion, *original.variants):
            for close in (False, True):
                source_key, payload = request(run, close=close)
                await runtime.order(
                    run.run_ref, source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
                )
        results = await runtime.finish("study", source_clock, RUN, deadline_ns=DEADLINE)
        assert all(result.quality is PaperResultQuality.INCOMPLETE for result in results)
        assert all(result.observation is None for result in results)
        assert sink.batches[1].gaps[0].source_ref == "original-disconnect"

    run_scenario(scenario())


def test_open_actual_exposure_cannot_be_reported_as_a_completed_observation() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        source_key, payload = request(original.champion)
        await runtime.order(
            "champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
        )
        with pytest.raises(ValueError, match="actual shadow exposure"):
            await runtime.finish("study", source_clock, RUN, deadline_ns=DEADLINE)
        assert runtime.snapshot("champion").quantity == 1
        assert all(not batch.results for batch in sink.batches)

    run_scenario(scenario())


def test_existing_complete_stress_champion_audit_avoids_a_second_original_core_remark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original, source_clock = study(), clock()
    reference, audit = paper_episode(original, source_clock)
    saved = audit.snapshot
    assert saved.profile.capabilities.scope.book is RiskBook.PAPER
    assert len(audit.opening.fills) == 2
    assert len(audit.opening.income) == 1
    assert len(saved.fills) == 4
    observed: list[VenueCore] = []
    actual_observe = VenueCore.observe

    def observe(core: VenueCore, event: MarketFrame, *, book_sequence: int | None = None) -> None:
        observed.append(core)
        actual_observe(core, event, book_sequence=book_sequence)

    monkeypatch.setattr(VenueCore, "observe", observe)

    async def scenario() -> None:
        sink = Sink()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.use_champion_audit("study", audit, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        assert len(observed) == 1
        source_key, payload = request(original.champion)
        assert (
            await runtime.order(
                "champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
            )
            is None
        )
        assert runtime.snapshot("champion") == saved
        for close in (False, True):
            source_key, payload = request(original.variants[0], close=close)
            await runtime.order(
                "challenger", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
            )
        results = await runtime.finish("study", source_clock, RUN, deadline_ns=DEADLINE)
        assert results[0].source_ref == "actual-paper-twin"
        assert results[0].snapshot == saved
        assert results[0].observation is not None
        assert results[1].observation is not None
        assert Fraction(results[0].observation.net_r) == Fraction(-53, 250)
        assert results[0].observation == replace(
            results[1].observation, lineage_ref="original", instance=ShadowInstance.SH_1
        )
        assert reference.export_state() == saved

    run_scenario(scenario())


def test_paper_episode_uses_only_its_original_funding_cut_and_settlement_risk() -> None:
    async def scenario() -> None:
        original, source_clock = study(), clock()
        reference, audit = paper_episode(original, source_clock, funding_rate=Decimal("0.001"))
        assert len(audit.opening.income) == 1
        assert len(audit.snapshot.income) == 2
        fills, native_net = audit.economics()
        assert len(fills) == 2
        # This episode: gross-2, fees0.1, funding0.1 USDT. Prior native funding is excluded.
        assert native_net == Decimal("-2.2")
        runtime = engine(Sink(), source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.use_champion_audit("study", audit, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        source_key, payload = request(original.variants[0])
        await runtime.order(
            "challenger", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
        )
        await runtime.funding(
            original.champion.profile.key,
            "actual-funding",
            Decimal("0.001"),
            source_clock,
            RUN,
            deadline_ns=DEADLINE,
        )
        source_key, payload = request(original.variants[0], close=True)
        await runtime.order(
            "challenger", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE
        )
        results = await runtime.finish("study", source_clock, RUN, deadline_ns=DEADLINE)
        for result in results:
            assert result.observation is not None
            # Original1bp extra haircut0.02, original risk10USDT.
            assert Fraction(result.observation.net_r) == Fraction(-111, 500)
        assert reference.export_state() == audit.snapshot

    run_scenario(scenario())


@pytest.mark.parametrize("trigger_utc_ns", [NOW, NOW + 1])
def test_original_paper_baseline_preceding_unrounded_source_trigger_is_accepted(
    trigger_utc_ns: int,
) -> None:
    async def scenario() -> None:
        # Source UTC is independent of the exchange-clock label, including sub-ms facts.
        original = replace(
            study(), trigger_utc_ns=trigger_utc_ns, trigger_exchange_ms=NOW // 1_000_000 - 1
        )
        source_clock = ManualClock(trigger_utc_ns - 1)
        _, audit = paper_episode(original, source_clock)
        assert audit.opening.last_time_ns == trigger_utc_ns - 1
        assert audit.snapshot.last_time_ns == trigger_utc_ns
        sink = Sink()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.use_champion_audit("study", audit, source_clock, RUN, deadline_ns=DEADLINE)
        assert runtime.snapshot("champion") == audit.snapshot
        registration = sink.batches[0].registrations[0]
        assert registration.window_ref == original.window_ref
        assert registration.trigger_utc_ns == trigger_utc_ns
        assert registration.trigger_exchange_ms == original.trigger_exchange_ms
        assert sink.batches[0].raw_triggers[0].window_ref == original.window_ref

    run_scenario(scenario())


def test_actual_paper_twin_for_another_opportunity_or_window_cannot_be_reused() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        changed = IntentKey.model_validate(
            {**dict(original.champion.intent_key), "trigger_ref": "opp_01JC0000000000000000000002"},
            strict=True,
        )
        donor = replace(
            original,
            champion=replace(original.champion, intent_key=changed),
            variants=(replace(original.variants[0], intent_key=changed),),
        )
        _, different_opportunity = paper_episode(donor, source_clock)
        _, right_audit = paper_episode(original, source_clock)
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        before = runtime.snapshot("champion")
        for mismatched in (different_opportunity, replace(right_audit, risk_budget=Decimal(20))):
            with pytest.raises(ValueError, match="original champion twin model/profile differs"):
                await runtime.use_champion_audit(
                    "study", mismatched, source_clock, RUN, deadline_ns=DEADLINE
                )
            assert runtime.snapshot("champion") == before
        different_cut = replace(original, window_ref="other-original-window")
        cut_runtime = engine(Sink(), source_clock)
        await cut_runtime.start(different_cut, source_clock, RUN, deadline_ns=DEADLINE)
        with pytest.raises(ValueError, match="original champion twin model/profile differs"):
            await cut_runtime.use_champion_audit(
                "study", right_audit, source_clock, RUN, deadline_ns=DEADLINE
            )

    run_scenario(scenario())


def test_actual_simulation_snapshot_is_not_an_original_paper_twin_audit() -> None:
    original, source_clock = study(), clock()
    _, audit = paper_episode(original, source_clock)
    capital = original.champion.capital
    simulated = VenueCore(
        original.champion.profile,
        source_clock,
        wallet=capital.wallet,
        isolated_collateral=capital.isolated_collateral,
        leverage=capital.leverage,
    )
    simulated.observe(frame(), book_sequence=500)
    opening = simulated.export_state()
    for close in (False, True):
        _, payload = request(original.champion, close=close)
        simulated.accept(payload)
    with pytest.raises(ValueError, match="actual original STRESS FillAudit"):
        replace(audit, opening=opening, snapshot=simulated.export_state())


def test_deadline_recheck_uses_the_fresh_owner_clock_instead_of_captured_event_time() -> None:
    async def scenario() -> None:
        sink, original = Sink(), study()
        event_clock, owner_clock = clock(), clock()
        runtime = ShadowEngine(
            ShadowLedger("source-session", sink),
            ShadowCaps(1, 1, "measured"),
            lifetime_clock=owner_clock,
        )
        await runtime.start(original, event_clock, RUN, deadline_ns=DEADLINE)
        owner_clock.advance_ns(DEADLINE)
        with pytest.raises(TimeoutError, match="original shadow operation deadline expired"):
            await runtime.observe(
                original.champion.profile.key, frame(), 500, event_clock, RUN, deadline_ns=DEADLINE
            )
        assert runtime.snapshot("champion").frame is None
        assert len(sink.batches) == 1

    run_scenario(scenario())


def test_cancelling_close_still_collects_owned_append_and_closes_unfinished_studies() -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        sink.block = True
        source_key, payload = request(original.champion)
        pending = asyncio.create_task(
            runtime.order("champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE)
        )
        await bounded(sink.entered.wait())
        closing = asyncio.create_task(runtime.close(source_clock, deadline_ns=DEADLINE))
        # The callback runs after the newly queued close reaches its original idle wait.
        close_started = asyncio.Event()
        asyncio.get_running_loop().call_soon(close_started.set)
        await bounded(close_started.wait())
        closing.cancel()
        sink.release.set()
        await bounded(pending)
        with pytest.raises(asyncio.CancelledError):
            await bounded(closing)
        assert len(sink.batches) == 3
        assert len(sink.batches[-1].results) == 2
        assert all(
            result.quality is PaperResultQuality.UNKNOWN for result in sink.batches[-1].results
        )
        with pytest.raises(KeyError):
            runtime.snapshot("champion")
        with pytest.raises(RuntimeError, match="closed"):
            await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)

    run_scenario(scenario())


@pytest.mark.parametrize("append_fails", [False, True])
def test_close_own_shorter_deadline_retains_the_pending_append_result_or_error(
    append_fails: bool,
) -> None:
    async def scenario() -> None:
        sink, original, source_clock = Sink(), study(), clock()
        runtime = engine(sink, source_clock)
        await runtime.start(original, source_clock, RUN, deadline_ns=DEADLINE)
        await runtime.observe(
            original.champion.profile.key, frame(), 500, source_clock, RUN, deadline_ns=DEADLINE
        )
        sink.block = True
        source_key, payload = request(original.champion)
        pending = asyncio.create_task(
            runtime.order("champion", source_key, payload, source_clock, RUN, deadline_ns=DEADLINE)
        )
        try:
            await bounded(sink.entered.wait())
            # Adjacent representable caller deadline tests the native boundary;
            # the outstanding append retains its original functional deadline.
            close_deadline = source_clock.monotonic_ns() + 1
            assert close_deadline < DEADLINE
            with pytest.raises(TimeoutError):
                await bounded(runtime.close(source_clock, deadline_ns=close_deadline))
            assert bool(runtime.append_pending)
            assert not pending.done()
            assert runtime.snapshot("champion").quantity == 0
            sink.fail = append_fails
            sink.release.set()
            if append_fails:
                with pytest.raises(OSError, match="original Store append failed") as error:
                    await bounded(pending)
                assert runtime.append_error is error.value
                assert runtime.snapshot("champion").quantity == 0
            else:
                await bounded(pending)
                assert runtime.snapshot("champion").quantity == 1
                assert runtime.append_error is None
            assert not runtime.append_pending
            sink.fail = False
            await runtime.close(source_clock, deadline_ns=DEADLINE)
            assert len(sink.batches[-1].results) == 2
            assert all(
                row.quality is PaperResultQuality.UNKNOWN for row in sink.batches[-1].results
            )
        finally:
            sink.release.set()
            if not pending.done():
                await bounded(pending)

    run_scenario(scenario())
