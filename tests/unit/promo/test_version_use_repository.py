"""Original Core assignment publication controls; no Risk/financial admission proof."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_original_bootstrap import desk, effects
from tests.unit.promo.test_original_owners import WAIT_NS, adapter, case, runtime
from tests.unit.risk.support import make_intent
from trader.store import core_database_settings
from trader.store.repos.promotion_version_use import (
    PromotionVersionUseRepository,
    StoredVersionUse,
    VersionUseStoreError,
    VersionUseUnavailable,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.promotion_mode import StageUseSnapshot
from trader_domain.promotion_version_use import VersionUseRequest

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection

__all__ = ["runtime"]


def repository(store: ExecutionStoreRuntime, *, max_bytes: int = 262_144) -> PromotionVersionUseRepository:
    native = adapter(store)
    return PromotionVersionUseRepository(
        desk(store).repository,
        native.strategies,
        max_record_bytes=max_bytes,
        max_audit_rows=4096,
        max_audit_bytes=16_777_216,
    )


async def assigned_request(store: ExecutionStoreRuntime) -> VersionUseRequest:
    original = await case(store)
    await desk(store).start_observe(
        original.request,
        operation_id="operation:version-use-bootstrap",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=store.clock.monotonic_ns() + WAIT_NS,
    )
    return VersionUseRequest(
        intent=make_intent(strategy_version_id=original.request.version_id),
        niche_id=original.request.niche_id,
    )


async def _case_original_assignment_retains_native_request_and_replays_after_reopen(
    store: ExecutionStoreRuntime,
) -> None:
    value = await assigned_request(store)
    repo = repository(store)
    before = effects(store)
    first = await repo.register(value, deadline_ns=store.clock.monotonic_ns() + WAIT_NS)
    assert isinstance(first, StoredVersionUse)
    assert first.registration.request == value
    assert first.reference.key == value.key
    assert first.audit.database_name == "core.db"
    assert first.reference.audit_sequence == first.audit.sequence
    assert first.reference.payload_sha256 == first.payload_sha256
    # A later actual request on the same native scope reuses the original assignment.
    later = VersionUseRequest(
        intent=make_intent(strategy_version_id=value.intent.strategy_version_id, leg=1),
        niche_id=value.niche_id,
    )
    assert later.intent.intent_id != value.intent.intent_id
    assert await repo.register(later, deadline_ns=store.clock.monotonic_ns() + WAIT_NS) == first
    assert effects(store) == before
    path = store.core_writer.settings.path.parent
    clock = store.clock
    store.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(core_database_settings(path), wait_for_dead_holder=True)
        original = await repository(reopened).read_at(
            audit_sequence=first.audit.sequence,
            deadline_ns=clock.monotonic_ns() + WAIT_NS,
        )
        assert original == first  # Specific original audit metadata, not the startup-grade head.
        assert effects(reopened) == before
    finally:
        reopened.close()


def test_original_assignment_retains_native_request_and_replays_after_reopen(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_original_assignment_retains_native_request_and_replays_after_reopen(runtime))


async def _case_missing_original_stage_is_explicit_without_publishing_an_assignment(
    store: ExecutionStoreRuntime,
) -> None:
    original = await case(store)
    value = VersionUseRequest(
        intent=make_intent(strategy_version_id=original.request.version_id),
        niche_id=original.request.niche_id,
    )
    before = effects(store)
    result = await repository(store).register(value, deadline_ns=store.clock.monotonic_ns() + WAIT_NS)
    assert isinstance(result, VersionUseUnavailable)
    assert result.reason == "ORIGINAL_STAGE_ASSIGNMENT_MISSING"
    assert effects(store) == before


def test_missing_original_stage_is_explicit_without_publishing_an_assignment(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_missing_original_stage_is_explicit_without_publishing_an_assignment(runtime))


async def _case_pending_assignment_preserves_caller_full_and_read_only_lease(
    store: ExecutionStoreRuntime,
) -> None:
    value = await assigned_request(store)
    repo = repository(store)
    deadline = store.clock.monotonic_ns() + WAIT_NS
    original = await repo.promotions.stage_assignment(
        value.key.version_id, value.key.niche_id, deadline_ns=deadline
    )
    assert original is not None
    source = StageUseSnapshot.model_validate(original.model_dump(mode="python"), strict=True)

    def operation(writer: WriterConnection) -> None:
        with writer.transaction():
            with writer.read_budget(lambda: None):
                parent = writer._active_read_budget()
                with pytest.raises(VersionUseStoreError, match="RETIRED_READ_LEASE"):
                    repo.register_pending(writer, value, stage_source=source, deadline_ns=deadline)
                assert writer._active_read_budget() is parent
                assert writer.transaction_active
                assert writer.query("SELECT 1") == [(1,)]
            # The SAME caller FULL may now publish; there is no nested writer job or TX.
            saved = repo.register_pending(writer, value, stage_source=source, deadline_ns=deadline)
            assert saved.registration.request.key == value.key

    await store.core_writer.run(operation)


def test_pending_assignment_preserves_caller_full_and_read_only_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_pending_assignment_preserves_caller_full_and_read_only_lease(runtime))


async def _case_source_byte_allocation_and_original_stage_cas_do_not_publish_partial_rows(
    store: ExecutionStoreRuntime,
) -> None:
    value = await assigned_request(store)
    repo = repository(store)
    deadline = store.clock.monotonic_ns() + WAIT_NS
    original = await repo.promotions.stage_assignment(
        value.key.version_id, value.key.niche_id, deadline_ns=deadline
    )
    assert original is not None
    source = StageUseSnapshot.model_validate(original.model_dump(mode="python"), strict=True)
    wrong = source.model_copy(update={"revision": source.revision + 1})

    def operation(writer: WriterConnection) -> None:
        with writer.transaction():
            with pytest.raises(VersionUseStoreError, match="CURRENT_STAGE_CHANGED"):
                repo.register_pending(writer, value, stage_source=wrong, deadline_ns=deadline)

    before = effects(store)
    await store.core_writer.run(operation)
    with pytest.raises(VersionUseStoreError, match="ASSIGNMENT_ALLOCATION_LIMIT"):
        await repository(store, max_bytes=1).register(value, deadline_ns=deadline)
    assert effects(store) == before
    saved = await repo.register(value, deadline_ns=deadline)
    assert isinstance(saved, StoredVersionUse)
    with pytest.raises(TimeoutError):
        await repo.read_at(audit_sequence=saved.audit.sequence, deadline_ns=store.clock.monotonic_ns())
    assert effects(store) == before


def test_source_byte_allocation_and_original_stage_cas_do_not_publish_partial_rows(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_source_byte_allocation_and_original_stage_cas_do_not_publish_partial_rows(runtime))
