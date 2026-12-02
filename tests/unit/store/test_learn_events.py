"""Original FULL adaptation publications read through one bounded audit cut.

GENESIS uses the existing P14 fixture. EFFECT controls use apply_change and the
original publication component; their gate references are synthetic. They do not
prove native caller admission, public activation, or an automatic THROTTLE/ACK path.
An empty page establishes traversal of that captured database range only.
"""

import asyncio
import hashlib
from decimal import Decimal
from pathlib import Path
from threading import Event
from typing import NamedTuple

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import (
    deadline,
    genesis_event,
    owner,
    seed_component,
)
from trader.config.vocab import ActorKind
from trader.learn.adapt.activate import AdaptActivator, gate_reference
from trader.learn.adapt.book import AdaptBook
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.learn_adapt import GateRunRef, LearnAdaptRepository
from trader.store.repos.learn_events import LearnEventCut, LearnEventsRepository
from trader.store.writer_thread import WriterThread
from trader_domain.brain_pack import RegimeBucket
from trader_domain.canonical_json import content_id, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellChange,
    ChangeRecord,
    Proposal,
    apply_change,
)
from trader_domain.learn_admission import AdmissionScope
from trader_domain.learn_vocab import Direction, FreezeMode, LearnLayer, ReasonCode
from trader_domain.risk_records import JsonObject, canonical_json, plain_object

__all__ = ["owner"]


class Publication(NamedTuple):
    manifest: AdaptationSet
    event: JsonObject
    proposal: Proposal
    change: ChangeRecord
    scope: AdmissionScope
    gate: GateRunRef


class OriginalEvent(NamedTuple):
    data: bytes
    audit: AuditHead
    published_utc_ns: int
    allocated_bytes: int


def advance_publication_clock(owner: WriterThread) -> None:
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(50)


def publish_component_effect(owner: WriterThread, new_regime: Decimal) -> Publication:
    """Original component producer with controlled refs, without a public activation claim."""
    repository = LearnAdaptRepository(owner)
    current = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    manifest = current.manifest
    assert manifest is not None
    assert current.event_json is not None
    previous_event = loads_strict(current.event_json)
    assert isinstance(previous_event, dict)
    sequence = current.event_sequence + 1
    changed_cell = CellChange(
        cell=manifest.cells[0].cell,
        field="REGIME",
        old=manifest.cells[0].m_regime,
        new=new_regime,
        old_state=None,
        new_state=None,
    )
    gate = GateRunRef(
        run_id=hashlib.sha256(f"controlled gate run {sequence}".encode("ascii")).hexdigest(),
        revision=1,
        state_hash=hashlib.sha256(f"controlled gate {sequence}".encode("ascii")).hexdigest(),
    )
    now = owner.clock.now_utc_ns()
    proposal = data.proposal(
        changed_cell,
        LearnLayer.REGIME_PREFERENCE,
        Direction.TIGHTEN,
        proposal_id=content_id("prp_", {"before": manifest.digest(), "sequence": sequence}),
        before_hash=manifest.digest(),
        reason_code=ReasonCode.REGIME_DOWN,
        gate_verdict_ref=gate_reference(gate),
        freeze=FreezeMode.HOLD,
        effect_ns=now,
        cooldown_until_ns=now,
        probation_until_ns=now,
    )
    candidate = apply_change(manifest, proposal)
    regime_bucket = changed_cell.cell.regime_bucket
    assert isinstance(regime_bucket, RegimeBucket)
    scope = AdmissionScope(
        lineage_id=changed_cell.cell.lineage_id,
        family=changed_cell.cell.family,
        regime_bucket=regime_bucket,
    )
    event = plain_object(
        {
            "event_id": candidate.record.change_id,
            "sequence": sequence,
            "kind": candidate.record.kind.value,
            "control": previous_event["control"],
            "gate": {
                "run_id": gate.run_id,
                "revision": gate.revision,
                "state_hash": gate.state_hash,
            },
            "proposal": proposal.model_dump(mode="json"),
            "change": candidate.record.model_dump(mode="json"),
            "scope": scope.model_dump(mode="json"),
            "before_set_id": manifest.adapt_set_id,
            "after_set_id": candidate.manifest.adapt_set_id,
            "after_config_version": current.config_version + 1,
        }
    )
    activator = AdaptActivator(repository, AdaptBook(repository))
    # Original publication component; native admission is not claimed.
    original_row = activator._row(
        candidate.manifest,
        current.config_version + 1,
        actor=ActorKind.SYSTEM,
        rationale=candidate.record.reason_code.value,
        evidence_refs=(
            proposal.proposal_id,
            proposal.evidence.snapshot_id,
            candidate.record.change_id,
        ),
    )

    def publish(writer: WriterConnection) -> None:
        with writer.transaction():
            repository._publication_pending(
                writer,
                manifest=candidate.manifest,
                original_row=original_row,
                event=event,
                rule_version_json=None,
            )

    owner.call(publish, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    return Publication(candidate.manifest, event, proposal, candidate.record, scope, gate)


def original_event(owner: WriterThread, event_id: str) -> OriginalEvent:
    def read(writer: WriterConnection) -> OriginalEvent:
        rows = writer.query(
            "SELECT ev.event_json,au.database_name,au.seq,au.row_hash,"
            "au.ts_utc_ns,au.payload_json FROM learn_adapt_event ev "
            "JOIN audit_log au ON au.seq=ev.audit_seq WHERE ev.event_id=?",
            (event_id,),
        )
        assert len(rows) == 1
        raw, database, sequence, digest, published, payload = rows[0]
        assert isinstance(raw, str)
        assert isinstance(payload, str)
        assert isinstance(database, str)
        assert isinstance(digest, str)
        assert type(sequence) is int
        assert type(published) is int
        data_bytes = raw.encode("utf-8")
        return OriginalEvent(
            data_bytes,
            AuditHead(database, sequence, digest),
            published,
            len(data_bytes) + len(payload.encode("utf-8")),
        )

    return owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def capture(reader: LearnEventsRepository) -> LearnEventCut:
    return asyncio.run(reader.capture(deadline_ns=deadline(reader.owner)))


def audit_head(owner: WriterThread) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_empty_cut_traverses_only_its_original_database_range(owner: WriterThread) -> None:
    reader = LearnEventsRepository(owner)
    empty_cut = capture(reader)
    assert empty_cut.through_sequence == 0
    first = asyncio.run(
        reader.read(
            cut=empty_cut,
            after_sequence=0,
            limit=1000,
            max_event_bytes=1,
            max_total_bytes=1,
            deadline_ns=deadline(owner),
        )
    )
    assert first.events == ()
    assert not first.has_more
    assert first.through_sequence == first.after_sequence == 0
    manifest = seed_component(owner)
    still_empty = asyncio.run(
        reader.read(
            cut=empty_cut,
            after_sequence=0,
            limit=1000,
            max_event_bytes=1,
            max_total_bytes=1,
            deadline_ns=deadline(owner),
        )
    )
    assert still_empty == first
    new_cut = capture(reader)
    assert new_cut.through_sequence == 1
    original = original_event(owner, str(genesis_event(manifest)["event_id"]))
    visible = asyncio.run(
        reader.read(
            cut=new_cut,
            after_sequence=0,
            limit=1000,
            max_event_bytes=original.allocated_bytes,
            max_total_bytes=original.allocated_bytes,
            deadline_ns=deadline(owner),
        )
    )
    assert len(visible.events) == 1
    assert visible.through_sequence == 1


# Keep one original cut across both pages and the later publication.
def test_cut_pages_original_full_publications_and_excludes_later_publication(  # noqa: PLR0915
    owner: WriterThread,
) -> None:
    manifest = seed_component(owner)
    advance_publication_clock(owner)
    publication = publish_component_effect(owner, Decimal("0.5"))
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    assert cut.through_sequence == 2
    assert cut.audit == audit_head(owner)
    assert cut.observed_utc_ns == owner.clock.now_utc_ns()
    first_original = original_event(owner, str(genesis_event(manifest)["event_id"]))
    second_original = original_event(owner, str(publication.event["event_id"]))
    allocation = max(first_original.allocated_bytes, second_original.allocated_bytes)
    advance_publication_clock(owner)
    later = publish_component_effect(owner, Decimal(0))
    before_read = audit_head(owner)
    first_page = asyncio.run(
        reader.read(
            cut=cut,
            after_sequence=0,
            limit=1,
            max_event_bytes=allocation,
            max_total_bytes=first_original.allocated_bytes,
            deadline_ns=deadline(owner),
        )
    )
    assert first_page.cut == cut
    assert first_page.after_sequence == 0
    assert first_page.through_sequence == 1
    assert first_page.has_more
    assert len(first_page.events) == 1
    first = first_page.events[0]
    assert first.event_json == first_original.data
    assert first.event_sha256 == hashlib.sha256(first_original.data).hexdigest()
    assert first.audit == first_original.audit
    assert first.published_utc_ns == first_original.published_utc_ns == 100
    assert first.kind == "GENESIS"
    assert first.change is None
    assert first.proposal is None
    assert first.cell_change is None
    assert first.scope is None
    assert first.gate is None
    second_page = asyncio.run(
        reader.read(
            cut=cut,
            after_sequence=first_page.through_sequence,
            limit=1,
            max_event_bytes=allocation,
            max_total_bytes=second_original.allocated_bytes,
            deadline_ns=deadline(owner),
        )
    )
    assert second_page.cut == cut
    assert second_page.after_sequence == 1
    assert second_page.through_sequence == 2
    assert not second_page.has_more
    assert len(second_page.events) == 1
    second = second_page.events[0]
    assert (second.sequence, second.event_id, second.kind) == (
        2,
        publication.change.change_id,
        "EFFECT",
    )
    assert second.event_json == second_original.data
    assert second_original.data == canonical_json(publication.event).encode("utf-8")
    assert second.event_sha256 == hashlib.sha256(second_original.data).hexdigest()
    assert second.audit == second_original.audit
    assert second.published_utc_ns == second_original.published_utc_ns == cut.observed_utc_ns
    assert second.change == publication.change
    assert second.proposal == publication.proposal
    assert second.cell_change == publication.change.scope
    assert second.scope == publication.scope
    assert second.gate == publication.gate
    exhausted = asyncio.run(
        reader.read(
            cut=cut,
            after_sequence=2,
            limit=1000,
            max_event_bytes=1,
            max_total_bytes=1,
            deadline_ns=deadline(owner),
        )
    )
    assert exhausted.events == ()
    assert exhausted.through_sequence == 2
    assert not exhausted.has_more
    assert capture(reader).through_sequence == 3
    assert later.change.change_id not in {
        event.event_id for event in first_page.events + second_page.events
    }
    assert audit_head(owner) == before_read
    assert owner.call(
        lambda writer: writer.query("PRAGMA synchronous"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(2,)]


def test_original_audit_cut_and_event_bytes_survive_closing_the_sole_writer_and_restart(
    owner: WriterThread, tmp_path: Path
) -> None:
    seed_component(owner)
    advance_publication_clock(owner)
    publication = publish_component_effect(owner, Decimal("0.5"))
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    original = original_event(owner, publication.change.change_id)
    owner.close()
    assert owner.closed
    restarted = WriterThread(
        core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        ManualClock(300),
    )
    try:
        recovered_reader = LearnEventsRepository(restarted)
        recovered = asyncio.run(
            recovered_reader.read(
                cut=cut,
                after_sequence=1,
                limit=1,
                max_event_bytes=original.allocated_bytes,
                max_total_bytes=original.allocated_bytes,
                deadline_ns=deadline(restarted),
            )
        )
        assert recovered.cut == cut
        assert recovered.through_sequence == 2
        assert len(recovered.events) == 1
        assert not recovered.has_more
        event = recovered.events[0]
        assert event.event_json == original.data
        assert event.audit == original.audit
        assert event.published_utc_ns == original.published_utc_ns
        assert (event.change, event.proposal, event.scope, event.gate) == (
            publication.change,
            publication.proposal,
            publication.scope,
            publication.gate,
        )
        assert capture(recovered_reader).audit == cut.audit
    finally:
        restarted.close()


@pytest.mark.parametrize(
    ("after", "limit", "event_bytes", "total_bytes"),
    [(-1, 1, 1, 1), (0, 0, 1, 1), (0, 1001, 1, 1), (0, 1, 0, 1), (0, 1, 1, 0)],
)
def test_read_rejects_invalid_explicit_allocations_and_cursor(
    owner: WriterThread, after: int, limit: int, event_bytes: int, total_bytes: int
) -> None:
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    with pytest.raises(RepositoryError, match=r"^LEARN_EVENT_READ_BOUNDS_REFUSED$"):
        asyncio.run(
            reader.read(
                cut=cut,
                after_sequence=after,
                limit=limit,
                max_event_bytes=event_bytes,
                max_total_bytes=total_bytes,
                deadline_ns=deadline(owner),
            )
        )


def test_byte_admission_counts_original_event_and_joined_original_audit_payload(
    owner: WriterThread,
) -> None:
    manifest = seed_component(owner)
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    original = original_event(owner, str(genesis_event(manifest)["event_id"]))
    assert original.allocated_bytes > len(original.data)
    for event_bytes, total_bytes in (
        (len(original.data) - 1, original.allocated_bytes),
        (original.allocated_bytes, original.allocated_bytes - 1),
    ):
        with pytest.raises(RepositoryError, match=r"^LEARN_EVENT_BYTE_LIMIT$"):
            asyncio.run(
                reader.read(
                    cut=cut,
                    after_sequence=0,
                    limit=1,
                    max_event_bytes=event_bytes,
                    max_total_bytes=total_bytes,
                    deadline_ns=deadline(owner),
                )
            )
    page = asyncio.run(
        reader.read(
            cut=cut,
            after_sequence=0,
            limit=1,
            max_event_bytes=original.allocated_bytes,
            max_total_bytes=original.allocated_bytes,
            deadline_ns=deadline(owner),
        )
    )
    assert page.events[0].event_json == original.data


def test_original_deadline_is_not_renewed_when_read_waits_on_the_existing_writer(
    owner: WriterThread,
) -> None:
    manifest = seed_component(owner)
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    original = original_event(owner, str(genesis_event(manifest)["event_id"]))

    async def exercise() -> None:
        started, release = Event(), Event()

        def paused_writer(_writer: WriterConnection) -> None:
            started.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        blocker = asyncio.create_task(owner.run(paused_writer))
        try:
            assert await asyncio.to_thread(started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            original_deadline = deadline(owner)
            reading = asyncio.create_task(
                reader.read(
                    cut=cut,
                    after_sequence=0,
                    limit=1,
                    max_event_bytes=original.allocated_bytes,
                    max_total_bytes=original.allocated_bytes,
                    deadline_ns=original_deadline,
                )
            )
            await asyncio.sleep(0)
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000)
            release.set()
            with pytest.raises(TimeoutError, match=r"^LEARN_EVENT_DEADLINE_EXPIRED$"):
                await reading
        finally:
            release.set()
            await blocker
            await owner.run(lambda _writer: None)

    asyncio.run(exercise())


def test_capture_and_read_keep_expired_original_deadlines(owner: WriterThread) -> None:
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    expired = owner.clock.monotonic_ns()
    with pytest.raises(TimeoutError, match=r"^LEARN_EVENT_DEADLINE_EXPIRED$"):
        asyncio.run(reader.capture(deadline_ns=expired))
    with pytest.raises(TimeoutError, match=r"^LEARN_EVENT_DEADLINE_EXPIRED$"):
        asyncio.run(
            reader.read(
                cut=cut,
                after_sequence=0,
                limit=1,
                max_event_bytes=1,
                max_total_bytes=1,
                deadline_ns=expired,
            )
        )
