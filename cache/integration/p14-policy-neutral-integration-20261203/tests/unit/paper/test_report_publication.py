"""Fresh evidence -> original Core FULL audit ACK -> exact native artifact after reopen."""

from __future__ import annotations

import asyncio
import hashlib
import threading
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_paper_report import (
    report_bindings,
    report_facts,
    report_measurements,
    report_thresholds,
    report_window,
)
from trader.adapters.paper import runtime as publication
from trader.adapters.paper.evidence import EvidenceClipPolicy, PaperEvidenceView
from trader.adapters.paper.runtime import PaperGatePublication, PaperGatePublisher
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.learn_observations import PaperObservation, PaperObservationCut
from trader_domain.learn_records import TrainingOrigin
from trader_domain.paper_gate import evaluate_paper_gate
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import (
    PAPER_GATE_EVALUATED_V1,
    PaperGateArtifact,
    PaperGateReceipt,
    PaperReportBindings,
    PaperReportSource,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import ContractVenue, InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from trader_domain.paper_evidence import PaperEvidence
    from trader_domain.paper_gate import PaperGateFacts, PaperGateThresholds, PaperGateVerdict

DEADLINE = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def observation(identity: str, *, second: bool = False, unknown: bool = False) -> PaperObservation:
    return PaperObservation(
        example_id=identity,
        trade_id=f"trade:{identity}",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        origin=TrainingOrigin.RULE,
        lineage_id="lineage:one",
        plan_id=None,
        plan_family_id=None,
        rule_version="rule:v1",
        cluster_id="cluster:b" if second else "cluster:a",
        cost_model_version="cost:one",
        trigger_event_t=(1_800_086_400_000 if second else 1_800_000_000_000) * NS_PER_MS,
        net_r=Decimal("-1.25") if second else Decimal("1.25"),
        source_event_id=f"source:{identity}",
        source_sha256="4" * 64,
        recorded_ns=2_000,
        closed_utc_ns=1_000,
        paper_cut=PaperObservationCut(event_id=f"source:{identity}", sequence=1, revision=1),
        quality=PaperResultQuality.UNKNOWN if unknown else PaperResultQuality.COMPLETE,
        quality_flags=(),
        exclusions=(),
    )


class Reader:
    def __init__(self) -> None:
        self.rows: tuple[PaperObservation, ...] = (
            observation("unknown", unknown=True),
            observation("first"),
            observation("second", second=True),
        )
        self.calls: list[tuple[RiskBook, int, str, int]] = []

    def paper_observations_as_of(
        self, *, book: RiskBook, as_of_ns: int, after_id: str = "", limit: int = 100
    ) -> tuple[PaperObservation, ...]:
        self.calls.append((book, as_of_ns, after_id, limit))
        return self.rows


def request() -> PaperGatePublication:
    return PaperGatePublication(
        "artifact:paper:one",
        "lineage:one",
        report_window(),
        report_bindings(),
        None,
        report_thresholds(),
        "",
        100,
    )


def publisher(reader: Reader, owner: WriterThread) -> PaperGatePublisher:
    view = PaperEvidenceView(reader, EvidenceClipPolicy(Decimal(-3), Decimal(3), 0))
    return PaperGatePublisher(view, owner, actor="SYSTEM")


def current_receipt(runtime: PaperGatePublisher) -> PaperGateReceipt | None:
    """Fresh public result read after the asynchronous original ACK boundary."""
    return runtime.receipt


def current_pending(runtime: PaperGatePublisher) -> bool:
    """Read current ownership after the awaited native append may have finished."""
    return runtime.pending


def test_actual_core_full_payload_hash_and_receipt_survive_writer_reopen(tmp_path: Path) -> None:
    async def scenario() -> None:
        source_clock = ManualClock(3_000)
        settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        owner = WriterThread(settings, source_clock)
        try:
            before = owner.call(
                lambda writer: AuditLog(writer, source_clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            reader = Reader()
            runtime = publisher(reader, owner)
            receipt = await runtime.publish(request(), deadline_ns=DEADLINE)
            assert receipt.audit_sequence == before.sequence + 1
            assert runtime.receipt == receipt
            assert not runtime.pending
            assert reader.calls == [(RiskBook.PAPER, 3_000, "", 100)]
            rows = owner.call(
                lambda writer: writer.query(
                    "SELECT action,actor,payload_json,payload_hash FROM audit_log WHERE seq=?",
                    (receipt.audit_sequence,),
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            action, actor, payload_json, payload_hash = rows[0]
            assert action == PAPER_GATE_EVALUATED_V1
            assert actor == "SYSTEM"
            assert type(payload_json) is str
            assert payload_hash == receipt.payload_sha256
            assert (
                hashlib.sha256(payload_json.encode("ascii")).hexdigest() == receipt.payload_sha256
            )
            artifact = PaperGateArtifact.from_bytes(payload_json.encode("ascii"))
            assert artifact.artifact_id == receipt.artifact_id
            assert artifact.status is ReadinessStatus.UNKNOWN
            assert artifact.window.complete_history is None
            assert artifact.bindings.family is None
            assert [item.observation.example_id for item in artifact.sources] == [
                "first",
                "second",
                "unknown",
            ]
            assert artifact.sources[-1].reason == "UNKNOWN"
            assert artifact.sources[-1].disposition == "EXCLUDED"
            assert artifact.sources[-1].observation.quality is PaperResultQuality.UNKNOWN
        finally:
            owner.close()
        reopened = WriterThread(settings, source_clock)
        try:
            assert (
                reopened.call(
                    lambda writer: AuditLog(writer, source_clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                ).sequence
                == receipt.audit_sequence
            )
            payload = reopened.call(
                lambda writer: AuditLog(writer, source_clock).payload(receipt.audit_sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert payload["artifact_id"] == receipt.artifact_id
            assert (
                PaperGateArtifact.from_bytes(canonical_bytes(payload)).canonical_bytes()
                == artifact.canonical_bytes()
            )
        finally:
            reopened.close()

    asyncio.run(bounded(scenario()))


def test_each_publication_rechecks_the_real_reader_and_evaluates_original_gate_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actual = evaluate_paper_gate
    calls: list[str] = []

    def evaluate(
        evidence: PaperEvidence,
        lineage_ref: str,
        facts: PaperGateFacts,
        thresholds: PaperGateThresholds,
    ) -> PaperGateVerdict:
        calls.append(lineage_ref)
        return actual(evidence, lineage_ref, facts, thresholds)

    monkeypatch.setattr(publication, "evaluate_paper_gate", evaluate)

    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            ManualClock(3_000),
        )
        try:
            reader = Reader()
            runtime = publisher(reader, owner)
            await runtime.publish(request(), deadline_ns=DEADLINE)
            reader.rows = (observation("now-unknown", unknown=True),)
            second = await runtime.publish(
                replace(request(), artifact_id="artifact:paper:two"), deadline_ns=DEADLINE
            )
            assert len(reader.calls) == 2
            assert calls == ["lineage:one"]
            payload = owner.call(
                lambda writer: AuditLog(writer, owner.clock).payload(second.audit_sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert payload["evidence"] is None
            assert payload["verdict"] is None
            assert payload["status"] == "UNKNOWN"
        finally:
            owner.close()

    asyncio.run(bounded(scenario()))


def test_actual_expired_before_commit_rolls_back_without_a_producer_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actual = AuditLog.append_pending
    source_clock = ManualClock(3_000)

    def expire(
        audit: AuditLog, action: str, payload: object, context: AuditContext, **metadata: str | None
    ) -> AuditHead:
        head = actual(audit, action, payload, context, **metadata)
        if action == PAPER_GATE_EVALUATED_V1:
            source_clock.advance_ns(DEADLINE)
        return head

    monkeypatch.setattr(AuditLog, "append_pending", expire)

    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            source_clock,
        )
        try:
            before = owner.call(
                lambda writer: AuditLog(writer, source_clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            runtime = publisher(Reader(), owner)
            with pytest.raises(
                TimeoutError, match="original PAPER report publication deadline expired"
            ):
                await runtime.publish(request(), deadline_ns=DEADLINE)
            assert current_receipt(runtime) is None
            assert not runtime.pending
            assert isinstance(runtime.error, TimeoutError)
            assert (
                owner.call(
                    lambda writer: AuditLog(writer, source_clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                == before
            )
        finally:
            owner.close()

    asyncio.run(bounded(scenario()))


def test_original_measurements_bind_the_window_sample_and_never_replace_fresh_n_eff(
    tmp_path: Path,
) -> None:
    owner = WriterThread(
        core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        ManualClock(3_000),
    )
    try:
        reader = Reader()
        runtime = publisher(reader, owner)
        original = request()
        unmeasured = runtime.build(original)
        assert unmeasured.facts is not None
        assert unmeasured.facts.n_eff == Decimal(2)
        assert unmeasured.facts.e_value is None
        assert unmeasured.facts.protection_incidents is None
        sources = (
            PaperReportSource(
                observation=reader.rows[1],
                outcome_ref="trade:first",
                disposition="INCLUDED",
                reason=None,
            ),
            PaperReportSource(
                observation=reader.rows[2],
                outcome_ref="trade:second",
                disposition="INCLUDED",
                reason=None,
            ),
            PaperReportSource(
                observation=reader.rows[0],
                outcome_ref="trade:unknown",
                disposition="EXCLUDED",
                reason="UNKNOWN",
            ),
        )
        measured = report_measurements(
            replace(report_facts(), n_eff=Decimal(999)), original.bindings, sources
        )
        supplied = replace(original, measurements=measured)
        fresh = runtime.build(supplied)
        assert fresh.facts is not None
        assert fresh.facts.n_eff == Decimal(2)
        assert fresh.facts.e_value == Decimal(20)
        assert fresh.measurements is not None
        assert fresh.measurements.facts.n_eff == Decimal(999)
        assert (
            fresh.status is ReadinessStatus.UNKNOWN
        )  # Reader history remains explicitly unproved.
        for changes in ({"as_of_ns": measured.as_of_ns + 1}, {"sources": tuple(reversed(sources))}):
            changed = type(measured).model_validate({**dict(measured), **changes}, strict=True)
            with pytest.raises(ValueError, match="another source/window/sample"):
                runtime.build(replace(original, measurements=changed))
        without_stress = PaperReportBindings.model_validate(
            {**dict(original.bindings), "stress_2x": None}, strict=True
        )
        no_stress_measurements = type(measured).model_validate(
            {**dict(measured), "bindings": without_stress}, strict=True
        )
        unavailable = runtime.build(
            replace(original, bindings=without_stress, measurements=no_stress_measurements)
        )
        assert unavailable.facts is not None
        assert unavailable.facts.e_value is None
        assert unavailable.status is ReadinessStatus.UNKNOWN
    finally:
        owner.close()


def test_cancellation_collects_the_actual_full_commit_and_retains_its_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actual = AuditLog.append_pending
    entered, release = threading.Event(), threading.Event()

    def blocked(
        audit: AuditLog, action: str, payload: object, context: AuditContext, **metadata: str | None
    ) -> AuditHead:
        head = actual(audit, action, payload, context, **metadata)
        if action == PAPER_GATE_EVALUATED_V1:
            entered.set()
            assert release.wait(WAIT_SECONDS)
        return head

    monkeypatch.setattr(AuditLog, "append_pending", blocked)

    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            ManualClock(3_000),
        )
        task: asyncio.Task[PaperGateReceipt] | None = None
        try:
            runtime = publisher(Reader(), owner)
            pending = asyncio.create_task(runtime.publish(request(), deadline_ns=DEADLINE))
            task = pending
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            assert current_receipt(runtime) is None
            assert current_pending(runtime)
            pending.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await bounded(pending)
            receipt = current_receipt(runtime)
            assert receipt is not None
            assert not current_pending(runtime)
            payload = owner.call(
                lambda writer: AuditLog(writer, owner.clock).payload(receipt.audit_sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert payload["artifact_id"] == receipt.artifact_id
            assert runtime.error is None
        finally:
            release.set()
            if task is not None and not task.done():
                await bounded(task)
            owner.close()

    asyncio.run(bounded(scenario()))
