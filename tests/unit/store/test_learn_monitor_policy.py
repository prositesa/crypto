"""Original Core/P16 policy custody controls, not HUMAN or financial acceptance.

Original config fixtures are audited component DATA. The native registrar and
policy repository execute their actual code; no policy-owner callback or passed
boolean substitutes for their current source joins. Linux execution is required.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.test_promotion_policy import (
    _config,
    _counts,
    _deadline,
    _members,
    runtime,
)
from tests.unit.promo.test_promotion_policy import (
    _repo as promotion_repository,
)
from tests.unit.promo.test_promotion_repository import _source as storage_source
from trader.learn.promote.models import (
    PolicyEntry,
    PolicyPin,
    PromotionDecision,
    PromotionEvaluation,
    PromotionInput,
    PromotionNiche,
    PromotionResult,
    PromotionState,
)
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.learn_monitor_policy import (
    LearnMonitorPolicyRepository,
    MonitorPolicyLimits,
    MonitorPolicyStoreError,
    major_policy_from_native_entries,
)
from trader.store.repos.promotion import PromotionRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_pin import demotion_pin
from trader_domain.promo_stage import Stage

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.learn.promote.models import PromotionSnapshot, SourceDocument
    from trader.learn.promote.policy_source import PolicyMember, StoredPromotionPolicy
    from trader.store.audit_db import AuditContext, AuditHead
    from trader.store.repos.learn_monitor_policy import StoredMonitorPolicy

__all__ = ["runtime"]


def repository(store: ExecutionStoreRuntime) -> LearnMonitorPolicyRepository:
    return LearnMonitorPolicyRepository(
        store.core_writer,
        promotion_repository(store),
        limits=MonitorPolicyLimits(
            max_value_bytes=4096,
            max_document_bytes=262_144,
            max_selected_bytes=262_144,
            max_audit_rows=4096,
            max_audit_bytes=16_777_216,
        ),
    )


async def world(
    store: ExecutionStoreRuntime,
) -> tuple[LearnMonitorPolicyRepository, StoredPromotionPolicy, PolicyMember]:
    members = await _members(store)
    policy = await promotion_repository(store).publish(
        members=members, deadline_ns=_deadline(store)
    )
    return repository(store), policy, members[0]


async def publish(
    store: ExecutionStoreRuntime,
    repo: LearnMonitorPolicyRepository,
    policy: StoredPromotionPolicy,
    member: PolicyMember,
    ref: str = "source:monitor-policy:1",
) -> StoredMonitorPolicy:
    return await repo.publish(
        request_ref=ref,
        promotion_reference=policy.reference,
        member=member,
        deadline_ns=_deadline(store),
    )


def test_actual_default_sources_publish_in_same_core_full_and_replay(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        before = _counts(runtime)
        saved = await publish(runtime, repo, policy, member)
        assert _counts(runtime) == (before[0] + 2, before[1], before[2])
        packet = saved.publication.packet
        assert packet.rollback.cost_ratio_max == Decimal("1.5")
        assert packet.rollback.cost_min_fills == 30
        assert packet.rollback.freq_throttle == Decimal(2)
        assert packet.rollback.freq_rollback == Decimal(3)
        assert packet.major.execution_window_days == Decimal(30)
        assert packet.major.quorum_max_hours == Decimal(72)
        assert packet.major.dq_max_hours == Decimal(12)
        assert packet.rollback.policy_hash == packet.major.policy_hash == packet.content_sha256
        assert len(packet.sources) == 2
        assert policy.audit.sequence in {source.audit_sequence for source in packet.sources}
        source = saved.publication.rollback_snapshot
        ((text, row_hash, payload_sha),) = runtime.core_writer.call(
            lambda writer: writer.query(
                "SELECT payload_json,row_hash,payload_hash FROM audit_log WHERE seq=?",
                (source.audit_sequence,),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert row_hash == source.audit_record_hash
        assert payload_sha == source.source_sha256
        assert type(text) is str
        snapshot = loads_strict(text.encode("ascii"))
        assert type(snapshot) is dict
        selection_text = snapshot["selected_values_json"]
        assert type(selection_text) is str
        selection = loads_strict(selection_text.encode("ascii"))
        assert type(selection) is list
        assert len(selection) == 8
        assert all(
            type(item) is dict
            and item["version"] == 0
            and item["audit"] is None
            and item["original_row_json"] is None
            for item in selection
        )
        committed = _counts(runtime)
        assert await publish(runtime, repo, policy, member) == saved
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) == saved
        assert _counts(runtime) == committed

    asyncio.run(case())


def test_actual_h8_change_requires_new_publication_preserving_old_receipt(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        original = await publish(runtime, repo, policy, member)
        _config(runtime, "learn.rb.cost_ratio", '"1.6"')
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) is None
        updated = await publish(runtime, repo, policy, member, "source:monitor-policy:2")
        assert updated.publication.packet.rollback.cost_ratio_max == Decimal("1.6")
        assert (
            updated.publication.packet.content_sha256 != original.publication.packet.content_sha256
        )
        assert (
            updated.publication.rollback_snapshot.audit_sequence
            != original.publication.rollback_snapshot.audit_sequence
        )
        assert await publish(runtime, repo, policy, member) == original
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) == updated

    asyncio.run(case())


async def _storage_shadow_to_paper(
    runtime: ExecutionStoreRuntime, member: PolicyMember
) -> PromotionResult:
    """Synthetic native metadata only; no gate, economic or HUMAN admission."""
    # Controlled storage DATA: persist an actual SHADOW before demoting it.
    # This callback proves only native CAS/audit storage, never gate/HUMAN
    # readiness or an economic stage effect.
    _config(runtime, "promo.demote.aal.max_hours", '"48"', version=2)
    old_policy = await promotion_repository(runtime).publish(
        members=(member,), deadline_ns=_deadline(runtime)
    )
    storage = PromotionRepository(runtime.core_writer)
    before_shadow = await storage.capture(
        member.version_id, member.niche_id, deadline_ns=_deadline(runtime)
    )
    assert before_shadow.state is None
    original_source = storage_source(runtime)
    shadow_request = PromotionInput(
        version_id=member.version_id,
        niche_id=member.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.PAPER_TO_SHADOW,
        policy_ref=old_policy.reference.artifact_id,
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id=original_source.family_id,
        candidate_ids=(member.version_id,),
        sources=(*original_source.sources, old_policy.reference),
    )

    def seed_shadow(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        command: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        assert snapshot.state is None
        state = PromotionState(
            version_id=command.version_id,
            niche_id=command.niche_id,
            stage=Stage.SHADOW,
            stage_entered_ns=command.recorded_ns,
            policy_ref=command.policy_ref,
            allocation_applied=None,
            alloc_policy_in_force=None,
        )
        return PromotionDecision(
            state=state,
            niche=snapshot.niche or PromotionNiche(niche_id=command.niche_id),
            record=PromotionEvaluation(
                version_id=command.version_id,
                from_stage=Stage.SHADOW,
                requested_stage=Stage.SHADOW,
                stage_after=Stage.SHADOW,
                trigger=command.trigger,
                policy_ref=command.policy_ref,
                evidence_snapshot_id=command.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.HOLD,
                reason="SYNTHETIC_STORAGE_DATA",
            ),
        )

    seeded = await storage.evaluate(
        shadow_request,
        operation_id="storage:monitor-major:shadow",
        expected_revision=before_shadow.revision,
        expected_niche_revision=before_shadow.niche_revision,
        evaluator=seed_shadow,
        deadline_ns=_deadline(runtime),
    )
    assert isinstance(seeded, PromotionResult)
    shadow = await storage.capture(
        member.version_id, member.niche_id, deadline_ns=_deadline(runtime)
    )
    assert shadow.state == seeded.decision.state
    assert shadow.state is not None
    assert shadow.state.stage is Stage.SHADOW
    old_current = await promotion_repository(runtime).current(
        reference=old_policy.reference, member=member, deadline_ns=_deadline(runtime)
    )
    assert old_current is not None
    old_values = {entry.key: entry.native() for entry in old_current.producer_values}
    assert old_values["promo.demote.aal.max_hours"] == Decimal(48)
    # Change the raw active policy only after the whole original 48-policy
    # and durable SHADOW exist; the pin keeps those original criteria.
    _config(runtime, "promo.demote.aal.max_hours", '"96"', version=3)
    raw_policy = await promotion_repository(runtime).publish(
        members=(member,), deadline_ns=_deadline(runtime)
    )
    demotion_request = PromotionInput(
        version_id=member.version_id,
        niche_id=member.niche_id,
        trigger=shadow_request.trigger,
        gate=shadow_request.gate,
        policy_ref=raw_policy.reference.artifact_id,
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id=original_source.family_id,
        candidate_ids=shadow_request.candidate_ids,
        sources=(*original_source.sources, raw_policy.reference),
    )

    def demote_paper(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        command: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        assert snapshot.state is not None
        assert snapshot.state.stage is Stage.SHADOW
        assert snapshot.niche is not None
        pin = PolicyPin.of(
            demotion_pin(
                old_current.stored.reference.artifact_id,
                old_values,
                command.recorded_ns,
                "PAPER",
            )
        )
        return PromotionDecision(
            state=snapshot.state.model_copy(
                update={
                    "stage": Stage.PAPER,
                    "stage_entered_ns": command.recorded_ns,
                    "policy_ref": command.policy_ref,
                    "last_demotion_ns": command.recorded_ns,
                    "persistence_count": 0,
                    "previous_counted_ns": None,
                    "pins": (*snapshot.state.pins, pin),
                }
            ),
            niche=snapshot.niche,
            record=PromotionEvaluation(
                version_id=command.version_id,
                from_stage=Stage.SHADOW,
                requested_stage=Stage.PAPER,
                stage_after=Stage.PAPER,
                trigger=command.trigger,
                policy_ref=command.policy_ref,
                evidence_snapshot_id=command.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.DEMOTE,
                reason="SYNTHETIC_STORAGE_DATA",
            ),
        )

    demoted = await storage.evaluate(
        demotion_request,
        operation_id="storage:monitor-major:paper-demotion",
        expected_revision=shadow.revision,
        expected_niche_revision=shadow.niche_revision,
        evaluator=demote_paper,
        deadline_ns=_deadline(runtime),
    )
    assert isinstance(demoted, PromotionResult)
    assert demoted.decision.record.verdict is DeskVerdict.DEMOTE
    assert demoted.decision.record.from_stage is Stage.SHADOW
    assert demoted.decision.state.stage is Stage.PAPER
    assert demoted.decision.state.last_demotion_ns == demotion_request.recorded_ns
    assert demoted.decision.state.stage_entered_ns == demotion_request.recorded_ns
    assert demoted.decision.state.persistence_count == 0
    assert demoted.decision.state.pins[-1].native().values == old_values
    return demoted


def test_actual_p16_policy_change_is_not_replaced_with_old_registered_hash(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        original = await publish(runtime, repo, policy, member)
        _config(runtime, "promo.demote.aal.max_hours", '"96"')
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) is None
        with pytest.raises(MonitorPolicyStoreError, match="CURRENT_PROMOTION_SOURCE_REQUIRED"):
            await publish(runtime, repo, policy, member, "source:monitor-policy:stale")
        current_policy = await promotion_repository(runtime).publish(
            members=(member,), deadline_ns=_deadline(runtime)
        )
        updated = await publish(
            runtime, repo, current_policy, member, "source:monitor-policy:changed"
        )
        assert updated.publication.packet.major.quorum_max_hours == Decimal(96)
        assert original.publication.packet.major.quorum_max_hours == Decimal(72)
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) == updated
        demoted = await _storage_shadow_to_paper(runtime, member)
        assert demoted.decision.state.stage is Stage.PAPER
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) is None
        pinned_policy = await promotion_repository(runtime).publish(
            members=(member,), deadline_ns=_deadline(runtime)
        )
        current = await promotion_repository(runtime).current(
            reference=pinned_policy.reference, member=member, deadline_ns=_deadline(runtime)
        )
        assert current is not None
        active = {entry.key: entry.native() for entry in current.active_values}
        producer = {entry.key: entry.native() for entry in current.producer_values}
        assert active["promo.demote.aal.max_hours"] == Decimal(96)
        assert type(producer["promo.demote.aal.max_hours"]) is Decimal
        assert producer["promo.demote.aal.max_hours"] == 48
        pinned = await publish(runtime, repo, pinned_policy, member, "source:monitor-policy:pinned")
        assert pinned.publication.packet.major.quorum_max_hours == Decimal(48)
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) == pinned

    asyncio.run(case())


def test_original_full_receipt_reopens_and_same_request_replays_after_expiry(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        saved = await publish(runtime, repo, policy, member)
        settings, clock = runtime.core_writer.settings, runtime.clock
        assert isinstance(clock, ManualClock)
        runtime.close()
        reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            reopened.open_writer(settings, wait_for_dead_holder=True)
            restored = repository(reopened)
            before = _counts(reopened)
            replay = await restored.publish(
                request_ref=saved.publication.request_ref,
                promotion_reference=policy.reference,
                member=member,
                deadline_ns=clock.monotonic_ns(),
            )
            assert replay == saved
            assert await restored.current(member=member, deadline_ns=_deadline(reopened)) == saved
            assert _counts(reopened) == before
        finally:
            reopened.close()

    asyncio.run(case())


def test_changed_same_request_is_refused_before_expired_admission(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        saved = await publish(runtime, repo, policy, member)
        changed = policy.reference.model_copy(update={"payload_sha256": "a" * 64})
        with pytest.raises(MonitorPolicyStoreError, match="REQUEST_CONFLICT"):
            await repo.publish(
                request_ref=saved.publication.request_ref,
                promotion_reference=changed,
                member=member,
                deadline_ns=runtime.clock.monotonic_ns(),
            )

    asyncio.run(case())


def test_publication_never_retires_caller_read_permission_to_write(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        before = _counts(runtime)

        def operation(writer: WriterConnection) -> None:
            with writer.transaction(), writer.read_budget(lambda: None):
                token = writer._active_read_budget()
                with pytest.raises(MonitorPolicyStoreError, match="RETIRED_READ_LEASE"):
                    repo.publish_pending(
                        writer,
                        request_ref="source:monitor-policy:leased",
                        promotion_reference=policy.reference,
                        member=member,
                        deadline_ns=_deadline(runtime),
                    )
                assert writer._active_read_budget() is token
                assert writer.query("SELECT 1") == [(1,)]

        runtime.core_writer.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert _counts(runtime) == before

    asyncio.run(case())


def test_cancelled_observer_retains_actual_commit_and_completed_replay(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        entered, release = Event(), Event()
        original_transaction = WriterConnection.transaction

        @contextmanager
        def delayed(writer: WriterConnection) -> Iterator[None]:
            with original_transaction(writer):
                yield
                if (
                    writer.query(
                        "SELECT seq FROM audit_log WHERE action='LEARN_MONITOR_POLICY_V1' LIMIT 1"
                    )
                    and not entered.is_set()
                ):
                    entered.set()
                    if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        raise TimeoutError("controlled native COMMIT release missing")

        with monkeypatch.context() as patch:
            patch.setattr(WriterConnection, "transaction", delayed)
            task = asyncio.create_task(publish(runtime, repo, policy, member))
            try:
                assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                task.cancel()
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        before = _counts(runtime)
        saved = await repo.publish(
            request_ref="source:monitor-policy:1",
            promotion_reference=policy.reference,
            member=member,
            deadline_ns=runtime.clock.monotonic_ns(),
        )
        assert saved.audit.sequence > policy.audit.sequence
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) == saved
        assert _counts(runtime) == before

    asyncio.run(case())


def test_monitor_policy_child_horizon_interrupts_real_sql_preserving_parent(
    runtime: ExecutionStoreRuntime,
) -> None:
    repo = repository(runtime)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    child = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 500_000
    parent = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    reading, completed, physical_checks = False, False, 0

    def check() -> None:
        nonlocal physical_checks
        if reading:
            physical_checks += 1
            if physical_checks == 2:
                clock.advance_ns(child - clock.monotonic_ns())
        if clock.monotonic_ns() >= parent:
            raise TimeoutError("original parent")

    def operation(writer: WriterConnection) -> None:
        def physical_read() -> None:
            nonlocal reading, completed
            with repo._budget(writer, child):
                reading = True
                try:
                    writer.query(
                        "WITH RECURSIVE original_monitor_reader(n) AS (VALUES(1) UNION ALL "
                        "SELECT n+1 FROM original_monitor_reader WHERE n<1000000) "
                        "SELECT sum(n) FROM original_monitor_reader"
                    )
                    completed = True
                finally:
                    reading = False

        with writer.transaction(), writer.read_budget(check):
            token = writer._active_read_budget()
            with pytest.raises(TimeoutError, match="MONITOR_POLICY_DEADLINE_ENDED"):
                physical_read()
            assert not completed
            assert physical_checks == 2
            assert writer._active_read_budget() is token
            assert writer.query("SELECT 1") == [(1,)]

    runtime.core_writer.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_expiry_after_actual_packet_insert_rolls_back_both_publications(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        before = _counts(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        deadline = _deadline(runtime)
        original_append = AuditLog.append_pending

        def append(
            log: AuditLog,
            action: str,
            payload: object,
            context: AuditContext,
            *,
            input_ref: str | None = None,
        ) -> AuditHead:
            result = original_append(log, action, payload, context, input_ref=input_ref)
            if action == "LEARN_MONITOR_POLICY_V1":
                clock.advance_ns(deadline - clock.monotonic_ns())
            return result

        with monkeypatch.context() as patch:
            patch.setattr(AuditLog, "append_pending", append)
            with pytest.raises(TimeoutError, match="MONITOR_POLICY_DEADLINE_ENDED"):
                await repo.publish(
                    request_ref="source:monitor-policy:expires",
                    promotion_reference=policy.reference,
                    member=member,
                    deadline_ns=deadline,
                )
        assert _counts(runtime) == before
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) is None

    asyncio.run(case())


def test_explicit_snapshot_resource_bound_refuses_without_native_publication(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        _, policy, member = await world(runtime)
        repo = LearnMonitorPolicyRepository(
            runtime.core_writer,
            promotion_repository(runtime),
            limits=MonitorPolicyLimits(
                max_value_bytes=4096,
                max_document_bytes=128,
                max_selected_bytes=262_144,
                max_audit_rows=4096,
                max_audit_bytes=16_777_216,
            ),
        )
        before = _counts(runtime)
        with pytest.raises(MonitorPolicyStoreError, match="SNAPSHOT_BYTE_BOUND"):
            await publish(runtime, repo, policy, member, "source:monitor-policy:bounded")
        assert _counts(runtime) == before

    asyncio.run(case())


def test_new_request_lookup_sql_uses_original_child_horizon_and_restores_parent(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        child = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 500_000
        parent = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        reading, completed, physical_checks = False, False, 0
        original_lookup = repo._completed_pending

        def parent_check() -> None:
            nonlocal physical_checks
            if reading:
                physical_checks += 1
                if physical_checks == 2:
                    clock.advance_ns(child - clock.monotonic_ns())
            if clock.monotonic_ns() >= parent:
                raise TimeoutError("original lookup parent")

        def lookup(writer: WriterConnection, request_ref: str) -> StoredMonitorPolicy | None:
            nonlocal reading, completed
            reading = True
            try:
                writer.query(
                    "WITH RECURSIVE original_monitor_lookup(n) AS (VALUES(1) UNION ALL "
                    "SELECT n+1 FROM original_monitor_lookup WHERE n<1000000) "
                    "SELECT sum(n) FROM original_monitor_lookup"
                )
                completed = True
            finally:
                reading = False
            return original_lookup(writer, request_ref)

        def operation(writer: WriterConnection) -> None:
            with writer.transaction(), writer.read_budget(parent_check):
                token = writer._active_read_budget()
                with pytest.raises(TimeoutError, match="MONITOR_POLICY_DEADLINE_ENDED"):
                    repo.publish_pending(
                        writer,
                        request_ref="source:monitor-policy:lookup-horizon",
                        promotion_reference=policy.reference,
                        member=member,
                        deadline_ns=child,
                    )
                assert not completed
                assert physical_checks == 2
                assert writer._active_read_budget() is token
                assert clock.monotonic_ns() == child < parent
                assert writer.query("SELECT 1") == [(1,)]

        with monkeypatch.context() as patch:
            patch.setattr(repo, "_completed_pending", lookup)
            runtime.core_writer.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(case())


def test_current_checks_original_horizon_after_actual_full_commit_cleanup(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        saved = await publish(runtime, repo, policy, member)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        deadline = _deadline(runtime)
        original_transaction = WriterConnection.transaction
        committed_reads = 0

        @contextmanager
        def delayed(writer: WriterConnection) -> Iterator[None]:
            nonlocal committed_reads
            with original_transaction(writer):
                yield
            # Original transaction exit has physically COMMITted. This is its
            # cleanup delay, not a future-state or callback success certificate.
            assert not writer.transaction_active
            committed_reads += 1
            clock.advance_ns(deadline - clock.monotonic_ns())

        before = _counts(runtime)
        with monkeypatch.context() as patch:
            patch.setattr(WriterConnection, "transaction", delayed)
            with pytest.raises(TimeoutError, match="MONITOR_POLICY_DEADLINE_ENDED"):
                await repo.current(member=member, deadline_ns=deadline)
        assert committed_reads == 1
        assert clock.monotonic_ns() == deadline
        assert _counts(runtime) == before
        assert await repo.current(member=member, deadline_ns=_deadline(runtime)) == saved

    asyncio.run(case())


def test_expired_completed_replay_preserves_parent_callback_and_native_resource_bound(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        repo, policy, member = await world(runtime)
        saved = await publish(runtime, repo, policy, member)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        deadline = clock.monotonic_ns()
        parent_deadline = deadline + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        parent_checks = 0
        limited = LearnMonitorPolicyRepository(
            runtime.core_writer,
            promotion_repository(runtime),
            limits=MonitorPolicyLimits(
                max_value_bytes=4096,
                max_document_bytes=262_144,
                max_selected_bytes=262_144,
                max_audit_rows=1,
                max_audit_bytes=16_777_216,
            ),
        )

        def parent_check() -> None:
            nonlocal parent_checks
            parent_checks += 1
            if clock.monotonic_ns() >= parent_deadline:
                raise TimeoutError("original expired-replay parent")

        def operation(writer: WriterConnection) -> None:
            with writer.transaction(), writer.read_budget(parent_check):
                token = writer._active_read_budget()
                before_checks = parent_checks
                replay = repo.publish_pending(
                    writer,
                    request_ref=saved.publication.request_ref,
                    promotion_reference=policy.reference,
                    member=member,
                    deadline_ns=deadline,
                )
                assert replay == saved
                assert parent_checks > before_checks
                assert writer._active_read_budget() is token
                with pytest.raises(MonitorPolicyStoreError, match="AUDIT_ALLOCATION_EXHAUSTED"):
                    limited.publish_pending(
                        writer,
                        request_ref=saved.publication.request_ref,
                        promotion_reference=policy.reference,
                        member=member,
                        deadline_ns=deadline,
                    )
                assert writer._active_read_budget() is token
                assert writer.query("SELECT 1") == [(1,)]

        before = _counts(runtime)
        runtime.core_writer.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert _counts(runtime) == before

    asyncio.run(case())


@pytest.mark.parametrize(
    ("execution", "quorum", "quality", "exponents"),
    [
        (30, 72, 12, (0, 0, 0)),
        (Decimal("30.000"), Decimal("72.00"), Decimal("12.0000"), (0, 0, 0)),
    ],
)
def test_explicit_native_major_duration_data_retains_exact_values_and_quantum(
    execution: int | Decimal,
    quorum: int | Decimal,
    quality: int | Decimal,
    exponents: tuple[int, int, int],
) -> None:
    """UNITDATA; the original PolicyEntry canonicalizes presentation quantum first."""
    entries = (
        PolicyEntry.of("promo.demote.exec_incidents.window_days", execution),
        PolicyEntry.of("promo.demote.aal.max_hours", quorum),
        PolicyEntry.of("promo.demote.dq.max_hours", quality),
    )
    if type(execution) is Decimal:
        # This is the original canonical JSON boundary, before the adapter.
        assert tuple(entry.value for entry in entries) == ("30", "72", "12")
        assert tuple(entry.native() for entry in entries) == (Decimal(30), Decimal(72), Decimal(12))
    policy = major_policy_from_native_entries(entries, policy_hash="a" * 64)
    assert policy.execution_window_days == Decimal(30)
    assert policy.quorum_max_hours == Decimal(72)
    assert policy.dq_max_hours == Decimal(12)
    assert (
        tuple(
            value.as_tuple().exponent
            for value in (
                policy.execution_window_days,
                policy.quorum_max_hours,
                policy.dq_max_hours,
            )
        )
        == exponents
    )


@pytest.mark.parametrize("value", [True, "30", None])
def test_explicit_native_major_duration_data_never_guesses_missing_or_other_types(
    value: bool | str | None,
) -> None:
    """UNITDATA has no source authority; absent/int-like text never becomes a duration."""
    entries: tuple[PolicyEntry, ...] = (
        PolicyEntry.of("promo.demote.aal.max_hours", 72),
        PolicyEntry.of("promo.demote.dq.max_hours", 12),
    )
    if value is not None:
        entries = (PolicyEntry.of("promo.demote.exec_incidents.window_days", value), *entries)
    with pytest.raises(ValueError, match=r"SYS\.POLICY_INCOMPLETE"):
        major_policy_from_native_entries(entries, policy_hash="a" * 64)
