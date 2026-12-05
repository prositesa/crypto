"""One virtual-clock PAPER/Shadow session with original stores and real reopen.

Public synthetic inputs carry MANUAL PAPER context. The actual LE4 reader
observes an empty training cut and the native publisher durably retains UNKNOWN.
Genuine calibration-reference, nonempty training/R and P16 mode/archive producers
remain separate; this session issues no calibration ACK or gate PASS.
"""

from __future__ import annotations

import asyncio
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import Faults, Inputs, Intents, Rig, Waiter, order, profile
from tests.unit.shadow import RUN, request, study
from tests.unit.sim import NOW, frame
from trader.adapters.paper.evidence import EvidenceClipPolicy, PaperEvidenceView
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.runtime import PaperGatePublication
from trader.adapters.paper.settings import PaperCapital, PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import PaperWire
from trader.learn.record.observations import PaperObservationReader
from trader.shadow.ledger import ShadowLedger
from trader.shadow.runtime import ShadowCaps, ShadowEngine
from trader.shadow.store import AuditShadowSink
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_reports import paper_gate_publisher
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, ClockOffsetEstimator, ManualClock, OffsetSample
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.learn_records import TrainingOrigin
from trader_domain.market_quality import RestRttWindow
from trader_domain.paper_gate import PaperGateThresholds
from trader_domain.paper_ports import encode_transition
from trader_domain.paper_queue import QueuePolicy
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import (
    PaperGateArtifact,
    PaperReportBindings,
    PaperReportWindow,
)
from trader_domain.paper_results import PaperResultQuality, eligible_paper_results
from trader_domain.risk_intent import IntentKey, OrderKind, RiskBook
from trader_domain.shadow_thinning import ShadowOutcome
from trader_domain.venue_core import CoreTrade, VenueCore
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.shadow.ledger import ShadowResult
    from trader.shadow.runtime import ShadowStudy
    from trader.shadow.store import StoredShadowBatch
    from trader.store.settings import DatabaseSettings
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.paper_queue import QueueProfile
    from trader_domain.paper_report import PaperGateReceipt


@contextmanager
def paper_leg(directory: Path, clock: ManualClock, selected: QueueProfile) -> Iterator[Rig]:
    """Use public fixture inputs and original Paper components on the SAME clock."""
    directory.mkdir()
    original = profile()
    assert original.quantity_step == Decimal("0.001")
    configured = VenueProfile.model_validate(
        {**dict(original), "maker_queue": QueuePolicy(selected, Decimal(1), Decimal("0.001"))},
        strict=True,
    )
    inputs, waiter = Inputs(configured, clock), Waiter(clock)
    inputs.bids = ((Decimal(99), Decimal(1)),)
    exchange = ClockOffsetEstimator(clock)
    exchange.record(OffsetSample(0, 0, 0, NOW, clock.monotonic_ns(), NOW // 1_000_000))
    market = PaperMarket(inputs, clock, exchange, inputs)
    samples = RestRttWindow()
    assert samples.add("fapi", clock.monotonic_ns(), 0.0)  # Original zero-latency parity fixture.
    wire = PaperWire(samples, Faults(()))
    settings = PaperSettings(
        scope=configured.capabilities.scope,
        profiles=(configured,),
        capital=(
            PaperCapital(
                key=configured.key,
                wallet=Decimal(100000),
                isolated_collateral=Decimal(10000),
                leverage=10,
            ),
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        latency_source="MEASURED_REST_RTT",
        rest_host="fapi",
        rtt_max_age_ns=10**12,
        market_max_age_ns=10**12,
        impact_bps=Decimal(0),
        queue_factor=Decimal(1),
        fault_rate=Decimal(0),
        seed=1,
        fill_model_version=2,
        calibration="UNCALIBRATED",
    )
    owner = WriterThread(
        paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    value = None
    try:
        repository = PaperRepository(owner)
        value = Rig(
            owner,
            repository,
            PaperVenue(settings, market, wire, repository, Intents(), waiter),
            clock,
            inputs,
            settings,
            market,
            wire,
            waiter,
        )
        yield value
    finally:
        (owner if value is None else value.owner).close()


@dataclass(frozen=True)
class Session:
    base: Rig
    stress: Rig
    clock: ManualClock
    shadow: ShadowEngine
    study: ShadowStudy
    deadline_ns: int


def saved(rig: Rig) -> PaperSaved:
    result = rig.repo.latest(rig.settings.scope)
    assert result is not None
    return result


async def queue_entries(session: Session) -> None:
    original, shadow, clock = session.study, session.shadow, session.clock
    assert await shadow.start(original, clock, RUN, deadline_ns=session.deadline_ns)
    await shadow.observe(
        original.champion.profile.key,
        frame(now=clock.now_utc_ns(), bids=(("99", "1"),)),
        1,
        clock,
        RUN,
        deadline_ns=session.deadline_ns,
    )
    for rig in (session.base, session.stress):
        payload = order(rig.settings.profiles[0], price="99")
        response = await rig.venue.submit_order(
            DispatchToken(payload.dispatch_key), payload, deadline_ns=session.deadline_ns
        )
        assert response.outcome.data_trustworthy
        rig.inputs.publish()
        await rig.venue.refresh()
    for run in (original.champion, *original.variants):
        identity, template = request(run)
        payload = OrderRequest.model_validate(
            {
                **dict(template),
                "order_type": OrderKind.LIMIT,
                "price": Decimal(99),
                "tif": TimeInForce.GTC,
            },
            strict=True,
        )
        accepted = await shadow.order(
            run.run_ref, identity, payload, clock, RUN, deadline_ns=session.deadline_ns
        )
        assert accepted is not None
        assert accepted.status is OrderStatus.NEW
    at_price = CoreTrade(
        1, clock.now_utc_ns(), Decimal(99), Decimal("1.5"), Side.SELL, "public:session:aggregate:1"
    )
    for rig in (session.base, session.stress):
        await rig.venue.observe_trade(rig.settings.profiles[0].key, at_price)
    await shadow.trade(
        original.champion.profile.key, at_price, clock, RUN, deadline_ns=session.deadline_ns
    )
    assert saved(session.base).transition.state.engines[0].quantity == Decimal("0.5")
    assert saved(session.stress).transition.state.engines[0].quantity == 0
    for rig in (session.base, session.stress):
        before = saved(rig)
        rig.restart()
        assert encode_transition(saved(rig).transition) == encode_transition(before.transition)
    through = CoreTrade(
        2,
        clock.now_utc_ns(),
        Decimal("98.99"),
        Decimal("0.001"),
        Side.SELL,
        "public:session:aggregate:2",
    )
    for rig in (session.base, session.stress):
        await rig.venue.observe_trade(rig.settings.profiles[0].key, through)
        engine = saved(rig).transition.state.engines[0]
        assert engine.quantity == 1
        assert engine.maker_queues == ()
        assert engine.wallet == Decimal("99999.9802")
    await shadow.trade(
        original.champion.profile.key, through, clock, RUN, deadline_ns=session.deadline_ns
    )
    assert len(saved(session.base).transition.state.engines[0].fill_audits) == 2
    assert len(saved(session.stress).transition.state.engines[0].fill_audits) == 1


async def funding_and_shadow_close(session: Session) -> tuple[ShadowResult, ...]:
    key = session.study.champion.profile.key
    income = await session.stress.venue.funding(
        key, "public:session:funding:1", Decimal("0.001"), utc_ns=session.clock.now_utc_ns()
    )
    assert income.amount == Decimal("-0.1")
    await session.shadow.funding(
        key,
        "public:session:funding:1",
        Decimal("0.001"),
        session.clock,
        RUN,
        deadline_ns=session.deadline_ns,
    )
    assert saved(session.stress).transition.state.engines[0].wallet == Decimal("99999.8802")
    for run in (session.study.champion, *session.study.variants):
        snapshot = session.shadow.snapshot(run.run_ref)
        assert len(snapshot.income) == 1
        assert snapshot.income[0].amount == Decimal("-0.1")
        identity, payload = request(run, close=True)
        await session.shadow.order(
            run.run_ref, identity, payload, session.clock, RUN, deadline_ns=session.deadline_ns
        )
    results = await session.shadow.finish(
        session.study.study_ref, session.clock, RUN, deadline_ns=session.deadline_ns
    )
    assert len(results) == 2
    for result in results:
        assert result.quality is PaperResultQuality.COMPLETE
        assert result.outcome is ShadowOutcome.HYPOTHETICAL
        assert result.snapshot.quantity == 0
        assert result.observation is not None
        # Original queue entry99, close99: maker .0198+taker .0495+funding .1;
        # explicit1bp haircut on198 is .0198; supplied risk10 => -.01891R.
        assert Fraction(result.observation.net_r) == Fraction(-1891, 100000)
    return results


async def restart_gap_and_close(session: Session) -> tuple[ShadowResult, ...]:
    originals: list[tuple[Rig, PaperSaved]] = []
    for rig in (session.base, session.stress):
        before = saved(rig)
        rig.restart()
        assert saved(rig) == before
        assert rig.repo.result_baseline() == (before,)
        originals.append((rig, before))
    session.clock.advance_ns(NS_PER_S)
    for rig, before in originals:
        await asyncio.to_thread(
            rig.repo.record_restart_results,
            session.clock.now_utc_ns(),
            deadline_ns=session.deadline_ns,
        )
        batches = rig.repo.result_batches(rig.settings.scope, after=0, limit=64)
        affected = next(row for row in batches if row.saved.event_id == before.event_id)
        assert affected.quality is PaperResultQuality.INCOMPLETE
        assert len(affected.unreplayed_gaps) == 1
        assert eligible_paper_results((affected,)) == ()
        rig.inputs.publish(new_book=True)
        payload = order(rig.settings.profiles[0], serial=2, side=Side.SELL, reduce_only=True)
        response = await rig.venue.submit_order(
            DispatchToken(payload.dispatch_key), payload, deadline_ns=session.deadline_ns
        )
        assert response.outcome.data_trustworthy
        assert saved(rig).transition.state.engines[0].quantity == 0
        rig.restart()
        retained = rig.repo.result_batches(rig.settings.scope, after=0, limit=64)
        assert next(row for row in retained if row.saved.event_id == before.event_id) == affected
        assert affected not in rig.repo.learning_batches(rig.settings.scope, after=0, limit=64)
    gap_runs = tuple(
        replace(
            run,
            run_ref="gap:" + run.run_ref,
            intent_key=IntentKey.model_validate(
                {**dict(run.intent_key), "trigger_ref": "opp_01JC0000000000000000000001"},
                strict=True,
            ),
        )
        for run in (session.study.champion, *session.study.variants)
    )
    gapped = replace(
        session.study,
        study_ref="session:gap-study",
        window_ref="session:gap-window",
        trigger_utc_ns=session.clock.now_utc_ns(),
        trigger_exchange_ms=session.clock.now_utc_ns() // NS_PER_MS,
        champion=gap_runs[0],
        variants=gap_runs[1:],
    )
    assert await session.shadow.start(gapped, session.clock, RUN, deadline_ns=session.deadline_ns)
    await session.shadow.mark_gap(
        gapped.champion.profile.key,
        "public:session:disconnect:1",
        session.clock,
        deadline_ns=session.deadline_ns,
    )
    results = await session.shadow.finish(
        gapped.study_ref, session.clock, RUN, deadline_ns=session.deadline_ns
    )
    assert len(results) == 2
    assert all(row.quality is PaperResultQuality.INCOMPLETE for row in results)
    assert all(row.observation is None for row in results)
    return results


def empty_paper_request(session: Session) -> PaperGatePublication:
    """Explicit query inputs; absent policy/model/evidence authority stays absent."""
    return PaperGatePublication(
        artifact_id="session:empty-paper-evidence",
        lineage_ref=session.study.champion.lineage_ref,
        window=PaperReportWindow(
            window_ref="session:original-core-cut",
            from_utc_ns=NOW,
            through_utc_ns=session.clock.now_utc_ns(),
            as_of_ns=session.clock.now_utc_ns(),
            available_ns=session.clock.now_utc_ns(),
            matured_ns=None,
            complete_history=None,
            coverage_reason=None,
        ),
        bindings=PaperReportBindings(
            policy_ref=None,
            policy_sha256=None,
            model_ref=None,
            model_version=None,
            spec_ref=None,
            spec_sha256=None,
            version_id=session.study.champion.intent_key.strategy_version_id,
            niche_ref=None,
            champion_state=None,
            champion_ref=None,
            source_origin=TrainingOrigin.MANUAL,
            book=RiskBook.PAPER,
            cost_model_version=session.study.model.cost_model_version,
            fill_model_version=None,
            calibration_version=None,
            stress_2x=None,
            sampling_convention=None,
            calendar_convention=None,
            unit_convention=None,
            multiple_testing=None,
            multiple_testing_source_ref=None,
            family=None,
        ),
        measurements=None,
        thresholds=PaperGateThresholds(
            min_trades=100,
            min_n_eff=Decimal(80),
            min_days=14,
            min_regimes=2,
            eprocess_alpha=Decimal("0.05"),
            elond=True,
            slip_ratio_max=Decimal("1.5"),
        ),
        after_id="",
        limit=4,
    )


def assert_unknown_cut(artifact: PaperGateArtifact) -> None:
    assert artifact.status is ReadinessStatus.UNKNOWN
    assert artifact.bindings.source_origin is TrainingOrigin.MANUAL
    assert artifact.sources == ()
    assert artifact.evidence is None
    assert artifact.facts is None
    assert artifact.verdict is None
    assert artifact.returned_rows == 0
    assert artifact.window.complete_history is None
    assert artifact.coverage is not None
    assert artifact.coverage.coverage_scope == "TRAINING_OBSERVATION_CUT"
    assert artifact.coverage.scan_complete
    assert artifact.coverage.training_audit_highwater == 0
    assert artifact.coverage.pages == 1
    assert artifact.coverage.scanned_rows == 0
    assert not artifact.coverage.has_more


async def publish_empty_paper_cut(session: Session, owner: WriterThread) -> PaperGateReceipt:
    reader = PaperObservationReader(LearnTrainingRepository(owner), session.stress.repo)
    view = PaperEvidenceView(
        reader, EvidenceClipPolicy(Decimal(-3), Decimal(3), None), max_pages=2, max_rows=16
    )
    publisher = paper_gate_publisher(view, owner, actor="SYSTEM")
    receipt = await publisher.publish(empty_paper_request(session), deadline_ns=session.deadline_ns)
    assert publisher.receipt == receipt
    assert not publisher.pending
    payload = owner.call(
        lambda writer: AuditLog(writer, session.clock).payload(receipt.audit_sequence),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert_unknown_cut(PaperGateArtifact.from_bytes(canonical_bytes(payload)))
    return receipt


async def reopened_shadow(
    settings: DatabaseSettings,
    clock: ManualClock,
    original: tuple[StoredShadowBatch, ...],
    deadline_ns: int,
    paper_receipt: PaperGateReceipt,
) -> None:
    owner = WriterThread(settings, clock)
    try:
        sink = AuditShadowSink(owner, actor="SYSTEM", max_payload_bytes=1_000_000)
        loaded = await sink.read(after_sequence=0, limit=32, deadline_ns=deadline_ns)
        assert loaded == original
        results = tuple(row for stored in loaded for row in stored.batch.results)
        projection = ShadowLedger.project(results)
        assert len(projection.raw) == len(projection.kept) == 2
        assert projection.thinned_out == 0
        assert sum(len(row.batch.gaps) for row in loaded) == 1
        assert all(row.outcome is ShadowOutcome.HYPOTHETICAL for row in results)
        payload = owner.call(
            lambda writer: AuditLog(writer, clock).payload(paper_receipt.audit_sequence),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        artifact = PaperGateArtifact.from_bytes(canonical_bytes(payload))
        assert artifact.artifact_id == paper_receipt.artifact_id
        assert_unknown_cut(artifact)
        snapshot = next(row.snapshot for row in results if row.observation is not None)
        restored = VenueCore.restore_snapshot(
            snapshot,
            clock,
            initial_wallet=Decimal(100000),
            initial_collateral=Decimal(10000),
            initial_leverage=10,
        )
        assert restored.export_state() == snapshot
        before = owner.call(
            lambda writer: AuditLog(writer, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        await sink.append(loaded[0].batch, deadline_ns=deadline_ns)
        assert (
            owner.call(
                lambda writer: AuditLog(writer, clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == before
        )
    finally:
        owner.close()


def test_one_clock_paper_queue_funding_shadow_and_durable_gap_session(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(NOW)
        deadline_ns = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        with ExitStack() as stack:
            base = stack.enter_context(paper_leg(tmp_path / "base", clock, "BASE"))
            stress = stack.enter_context(paper_leg(tmp_path / "stress", clock, "STRESS"))
            settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            owner = WriterThread(settings, clock)
            shadow = None
            try:
                sink = AuditShadowSink(owner, actor="SYSTEM", max_payload_bytes=1_000_000)
                shadow = ShadowEngine(
                    ShadowLedger("phase13-session", sink),
                    ShadowCaps(1, 1, "public-synthetic-session-bound"),
                    lifetime_clock=clock,
                )
                session = Session(base, stress, clock, shadow, study(), deadline_ns)
                await queue_entries(session)
                complete = await funding_and_shadow_close(session)
                incomplete = await restart_gap_and_close(session)
                assert len(ShadowLedger.project((*complete, *incomplete)).raw) == 2
                paper_receipt = await publish_empty_paper_cut(session, owner)
                stored = await sink.read(after_sequence=0, limit=32, deadline_ns=deadline_ns)
                assert stored
                assert all(row.batch.batch_id.startswith("phase13-session:") for row in stored)
                assert clock.monotonic_ns() == 1_000_000_000
            finally:
                try:
                    if shadow is not None:
                        await shadow.close(clock, deadline_ns=deadline_ns)
                finally:
                    owner.close()
            await reopened_shadow(settings, clock, stored, deadline_ns, paper_receipt)

    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await scenario()

    asyncio.run(bounded())
