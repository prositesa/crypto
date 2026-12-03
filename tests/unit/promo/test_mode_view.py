"""Original Stage DATA publications; no prospective FIRE/PAPER/financial acceptance.

Bootstrap uses actual existing Core composition. The terminal-stage storage
callback below is controlled DATA only, not the native retirement machine.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_monitor_registration import gate_input, promoted
from tests.unit.promo.test_original_bootstrap import counts, effects
from tests.unit.promo.test_original_owners import WAIT_NS, case, runtime
from tests.unit.promo.test_promotion_runtime import composition
from trader.learn.promote.mode_view import CoreOriginalStageUseView, StageUseViewClosedError
from trader.learn.promote.models import PromotionDecision, PromotionEvaluation, PromotionResult
from trader.store.audit_db import AuditIntegrityError
from trader.store.connection import WriterConnection
from trader.store.repos.promotion import PromotionRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_stage import Stage
from trader_domain.promotion_mode import (
    MAX_STAGE_USE_BYTES,
    MissingStageUseView,
    StageUseSnapshot,
    StageUseView,
)

if TYPE_CHECKING:
    from trader.learn.promote.models import (
        PromotionInput,
        PromotionSnapshot,
        PromotionStageAssignment,
        SourceDocument,
    )
    from trader.store.runtime import ExecutionStoreRuntime

__all__ = ["runtime"]


async def _wait(event: asyncio.Event) -> None:
    await asyncio.wait_for(event.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)


async def _case_test_original_publication_capture_has_no_io_clock_or_default_mode(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _original, result, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    missing: StageUseView = MissingStageUseView()
    assert missing.capture(result.decision.state.version_id) is None
    assert view.capture(result.decision.state.version_id) is None
    before, financial = counts(runtime), effects(runtime)
    source = await repository.stage_assignment(
        result.decision.state.version_id, result.decision.state.niche_id, deadline_ns=WAIT_NS
    )
    assert source is not None
    frozen = await view.refresh(source.version_id, source.niche_id, deadline_ns=WAIT_NS)
    assert frozen is not None
    assert frozen.model_dump(mode="python") == source.model_dump(mode="python")
    assert frozen.stage is Stage.OBSERVE
    assert frozen.revision == result.revision
    assert frozen.original_audit_sequence == result.audit_sequence
    assert StageUseSnapshot.from_bytes(frozen.canonical_bytes()) == frozen

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("synchronous stage capture performed I/O, a clock read or scheduling")

    with monkeypatch.context() as patch:
        patch.setattr(WriterThread, "call", forbidden)
        patch.setattr(WriterThread, "run", forbidden)
        patch.setattr(WriterThread, "read_snapshot", forbidden)
        patch.setattr(WriterConnection, "query", forbidden)
        patch.setattr(PromotionRepository, "stage_assignment", forbidden)
        patch.setattr(ManualClock, "now_utc_ns", forbidden)
        patch.setattr(ManualClock, "monotonic_ns", forbidden)
        assert view.capture(source.version_id) is frozen
        assert view.capture("missing@v1.0#01234567") is None
    assert counts(runtime) == before
    assert effects(runtime) == financial


def test_original_publication_capture_has_no_io_clock_or_default_mode(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_original_publication_capture_has_no_io_clock_or_default_mode(
            runtime, monkeypatch
        )
    )


async def _case_test_actual_missing_stage_remains_missing_without_a_default(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    view = CoreOriginalStageUseView(PromotionRepository(runtime.core_writer))
    before = counts(runtime)
    assert (
        await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        is None
    )
    assert view.capture(original.request.version_id) is None
    assert counts(runtime) == before


def test_actual_missing_stage_remains_missing_without_a_default(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_actual_missing_stage_remains_missing_without_a_default(runtime))


async def _case_test_an_older_original_read_cannot_replace_a_newer_native_revision(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original, source, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    read = repository.stage_assignment
    captured, release = asyncio.Event(), asyncio.Event()
    first = True

    async def delayed(
        version_id: str, niche_id: str, *, deadline_ns: int
    ) -> PromotionStageAssignment | None:
        nonlocal first
        result = await read(version_id, niche_id, deadline_ns=deadline_ns)
        if first:
            first = False
            captured.set()
            await _wait(release)
        return result

    monkeypatch.setattr(repository, "stage_assignment", delayed)
    old = asyncio.create_task(
        view.refresh(
            source.decision.state.version_id, source.decision.state.niche_id, deadline_ns=WAIT_NS
        )
    )
    try:
        await _wait(captured)
        held = await composition(runtime).desk.evaluate(
            gate_input(runtime, original),
            operation_id="mode:later-hold",
            expected_revision=source.revision,
            expected_niche_revision=source.niche_revision,
            deadline_ns=WAIT_NS,
        )
        assert isinstance(held, PromotionResult)
        newer = await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        assert newer is not None
        assert newer.revision == held.revision > source.revision
        release.set()
        assert await old == newer
        assert view.capture(original.request.version_id) is newer
    finally:
        release.set()
        await asyncio.gather(old, return_exceptions=True)


def test_an_older_original_read_cannot_replace_a_newer_native_revision(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_an_older_original_read_cannot_replace_a_newer_native_revision(
            runtime, monkeypatch
        )
    )


async def _case_test_late_original_missing_read_does_not_erase_a_new_publication(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = await case(runtime)
    repository = PromotionRepository(runtime.core_writer)
    view = CoreOriginalStageUseView(repository)
    read = repository.stage_assignment
    captured, release = asyncio.Event(), asyncio.Event()
    first = True

    async def delayed(
        version_id: str, niche_id: str, *, deadline_ns: int
    ) -> PromotionStageAssignment | None:
        nonlocal first
        result = await read(version_id, niche_id, deadline_ns=deadline_ns)
        if first:
            first = False
            assert result is None
            captured.set()
            await _wait(release)
        return result

    monkeypatch.setattr(repository, "stage_assignment", delayed)
    missing = asyncio.create_task(
        view.refresh(original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS)
    )
    try:
        await _wait(captured)
        published = await composition(runtime).desk.start_observe(
            original.request,
            operation_id="mode:first-stage",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=WAIT_NS,
        )
        assert isinstance(published, PromotionResult)
        current = await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        assert current is not None
        release.set()
        assert await missing == current
        assert view.capture(original.request.version_id) is current
    finally:
        release.set()
        await asyncio.gather(missing, return_exceptions=True)


def test_late_original_missing_read_does_not_erase_a_new_publication(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_late_original_missing_read_does_not_erase_a_new_publication(runtime, monkeypatch)
    )


async def _case_test_new_niche_revision_is_retained_without_relabeling_original_state_source(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, source, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    first = await view.refresh(
        original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
    )
    assert first is not None
    peer = next(
        version
        for version in original.request.candidate_ids
        if version != original.request.version_id
    )
    peer_request = original.request.model_copy(
        update={"version_id": peer, "registration_ref": peer}
    )
    published = await composition(runtime).desk.start_observe(
        peer_request,
        operation_id="mode:actual-peer-bootstrap",
        expected_revision=0,
        expected_niche_revision=source.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(published, PromotionResult)
    latest = await view.refresh(
        original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
    )
    assert latest is not None
    assert latest.revision == first.revision
    assert latest.original_audit_sequence == first.original_audit_sequence
    assert latest.payload_sha256 == first.payload_sha256
    assert latest.current_niche_revision == published.niche_revision > first.current_niche_revision
    assert view.capture(original.request.version_id) is latest


def test_new_niche_revision_is_retained_without_relabeling_original_state_source(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_new_niche_revision_is_retained_without_relabeling_original_state_source(runtime)
    )


async def _case_test_same_native_source_preserves_actual_utc_backstep_without_new_mode(
    runtime: ExecutionStoreRuntime,
) -> None:
    _original, result, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    first = await view.refresh(
        result.decision.state.version_id, result.decision.state.niche_id, deadline_ns=WAIT_NS
    )
    assert first is not None
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    monotonic = clock.monotonic_ns()
    clock.step_utc_ns(-1)
    second = await view.refresh(first.version_id, first.niche_id, deadline_ns=WAIT_NS)
    assert second is not None
    assert second.observed_utc_ns < first.observed_utc_ns
    assert second.stage_entered_ns == first.stage_entered_ns > second.observed_utc_ns
    assert second.revision == first.revision
    assert second.original_audit_sequence == first.original_audit_sequence
    assert second.payload_sha256 == first.payload_sha256
    assert clock.monotonic_ns() == monotonic
    assert view.capture(first.version_id) is second


def test_same_native_source_preserves_actual_utc_backstep_without_new_mode(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_same_native_source_preserves_actual_utc_backstep_without_new_mode(runtime))


async def _case_test_explicit_retirement_close_and_owner_close_invalidate_capture(
    runtime: ExecutionStoreRuntime,
) -> None:
    _original, result, repository = await promoted(runtime)
    version, niche = result.decision.state.version_id, result.decision.state.niche_id
    view = CoreOriginalStageUseView(repository)
    assert await view.refresh(version, niche, deadline_ns=WAIT_NS) is not None
    view.retire(version)
    assert view.capture(version) is None
    assert await view.refresh(version, niche, deadline_ns=WAIT_NS) is None
    view.close()
    assert not runtime.core_writer.closed
    with pytest.raises(StageUseViewClosedError, match="VIEW_CLOSED"):
        await view.refresh(version, niche, deadline_ns=WAIT_NS)
    other = CoreOriginalStageUseView(repository)
    assert await other.refresh(version, niche, deadline_ns=WAIT_NS) is not None
    runtime.close()
    assert other.capture(version) is None
    with pytest.raises(StageUseViewClosedError, match="VIEW_CLOSED"):
        await other.refresh(version, niche, deadline_ns=WAIT_NS)


def test_explicit_retirement_close_and_owner_close_invalidate_capture(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_explicit_retirement_close_and_owner_close_invalidate_capture(runtime))


async def _case_test_close_during_original_refresh_cannot_publish_after_lifetime_end(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _original, source, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    captured, release = asyncio.Event(), asyncio.Event()
    read = repository.stage_assignment

    async def delayed(
        version_id: str, niche_id: str, *, deadline_ns: int
    ) -> PromotionStageAssignment | None:
        result = await read(version_id, niche_id, deadline_ns=deadline_ns)
        captured.set()
        await _wait(release)
        return result

    monkeypatch.setattr(repository, "stage_assignment", delayed)
    task = asyncio.create_task(
        view.refresh(
            source.decision.state.version_id, source.decision.state.niche_id, deadline_ns=WAIT_NS
        )
    )
    try:
        await _wait(captured)
        view.close()
        release.set()
        assert await task is None
        assert view.capture(source.decision.state.version_id) is None
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)


def test_close_during_original_refresh_cannot_publish_after_lifetime_end(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_close_during_original_refresh_cannot_publish_after_lifetime_end(
            runtime, monkeypatch
        )
    )


async def _case_test_actual_terminal_stage_data_invalidates_the_view(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, source, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    assert (
        await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        is not None
    )

    def terminal_data(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        # Unit storage DATA only; no original retirement-history acceptance is asserted.
        assert snapshot.state is not None
        assert snapshot.niche is not None
        return PromotionDecision(
            state=snapshot.state.model_copy(update={"stage": Stage.RETIRED}),
            niche=snapshot.niche,
            record=PromotionEvaluation(
                version_id=request.version_id,
                from_stage=snapshot.state.stage,
                requested_stage=Stage.RETIRED,
                stage_after=Stage.RETIRED,
                trigger=request.trigger,
                policy_ref=request.policy_ref,
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.DEMOTE,
                reason="UNIT_TERMINAL_STORAGE_DATA",
            ),
        )

    terminal = await repository.evaluate(
        gate_input(runtime, original),
        operation_id="mode:terminal-data",
        expected_revision=source.revision,
        expected_niche_revision=source.niche_revision,
        evaluator=terminal_data,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(terminal, PromotionResult)
    assert terminal.decision.state.stage is Stage.RETIRED
    assert (
        await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        is None
    )
    assert view.capture(original.request.version_id) is None
    assert effects(runtime) == ((0,) * 9,)


def test_actual_terminal_stage_data_invalidates_the_view(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_actual_terminal_stage_data_invalidates_the_view(runtime))


async def _case_test_wrong_actual_niche_and_original_deadline_refuse_without_aliasing(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, _source, repository = await promoted(runtime)
    view = CoreOriginalStageUseView(repository)
    assert (
        await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        is not None
    )
    with pytest.raises(AuditIntegrityError, match="STATE_ORIGINAL_MISMATCH"):
        await view.refresh(original.request.version_id, "niche:other", deadline_ns=WAIT_NS)
    assert view.capture(original.request.version_id) is None
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(max(0, WAIT_NS - clock.monotonic_ns()))
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await view.refresh(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
    assert view.capture(original.request.version_id) is None


def test_wrong_actual_niche_and_original_deadline_refuse_without_aliasing(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_wrong_actual_niche_and_original_deadline_refuse_without_aliasing(runtime))


async def _case_test_original_ten_fields_use_exact_native_coordinates_and_bounds(
    runtime: ExecutionStoreRuntime,
) -> None:
    _original, result, repository = await promoted(runtime)
    original = await repository.stage_assignment(
        result.decision.state.version_id, result.decision.state.niche_id, deadline_ns=WAIT_NS
    )
    assert original is not None
    values = original.model_dump(mode="python")
    snapshot = StageUseSnapshot.model_validate(values, strict=True)
    assert snapshot.canonical_bytes() == original.canonical_bytes()
    full_niche = "n" * 200
    accepted = StageUseSnapshot.model_validate(values | {"niche_id": full_niche}, strict=True)
    assert accepted.niche_id == full_niche
    for changes in (
        {"version_id": "rv_not_a_strategy"},
        {"niche_id": "n" * 201},
        {"revision": 0},
        {"original_audit_sequence": True},
        {"current_niche_revision": 1 << 63},
        {"payload_sha256": "g" * 64},
        {"prm_record_id": "plain_prm"},
        {"observed_utc_ns": -1},
        {"current": True},
    ):
        with pytest.raises(ValidationError):
            StageUseSnapshot.model_validate(values | changes, strict=True)
    legacy = StageUseSnapshot.model_validate(values | {"stage": Stage.FULL_LIVE}, strict=True)
    assert StageUseSnapshot.from_bytes(legacy.canonical_bytes()).stage is Stage.FULL_LIVE
    parsed = loads_strict(snapshot.canonical_bytes())
    assert isinstance(parsed, dict)
    with pytest.raises(ValueError, match="CANONICAL"):
        StageUseSnapshot.from_bytes(b" " + canonical_bytes(parsed))
    with pytest.raises(ValueError, match="SIZE_REFUSED"):
        StageUseSnapshot.from_bytes(b"x" * (MAX_STAGE_USE_BYTES + 1))


def test_original_ten_fields_use_exact_native_coordinates_and_bounds(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_original_ten_fields_use_exact_native_coordinates_and_bounds(runtime))
