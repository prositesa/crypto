"""Effect identifiers are DATA; none of these controls constructs HUMAN admission."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_approval_assessment import _counts, _pending_hold, runtime
from trader.learn.promote.approval_effect import approved_effect_operation_id
from trader.learn.promote.models import PromotionResult
from trader.store.repos.promotion import PromotionRepository
from trader_domain.promotion_approval import ApprovalReceipt

if TYPE_CHECKING:
    from trader.store.runtime import ExecutionStoreRuntime

__all__ = ["runtime"]


def receipt_data() -> ApprovalReceipt:
    # Valid codec DATA only. There is deliberately no native approval publication.
    return ApprovalReceipt(artifact_id="1" * 64, audit_sequence=37, payload_sha256="2" * 64)


@pytest.mark.parametrize("field", ["artifact_id", "audit_sequence", "payload_sha256"])
def test_effect_identity_is_stable_and_binds_every_original_receipt_coordinate(field: str) -> None:
    original = receipt_data()
    altered = original.model_dump(mode="python")
    altered[field] = 38 if field == "audit_sequence" else "3" * 64
    changed = ApprovalReceipt.model_validate(altered, strict=True)
    first = approved_effect_operation_id(original)
    assert first.startswith("pae_")
    assert first == approved_effect_operation_id(
        ApprovalReceipt.from_bytes(original.canonical_bytes())
    )
    assert first != approved_effect_operation_id(changed)


async def _case_test_derived_identifier_never_rewrites_or_replays_a_completed_hold_as_an_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, original, digest = await _pending_hold(runtime)
    repository = PromotionRepository(runtime.core_writer)
    deadline_ns = runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    before = _counts(runtime)
    effect_id = approved_effect_operation_id(receipt_data())
    assert effect_id != original.operation_id
    saved = await repository.operation(original.operation_id, deadline_ns=deadline_ns)
    assert isinstance(saved, PromotionResult)
    assert saved.canonical_bytes() == original.canonical_bytes()
    assert saved.decision.record.reason == "APPROVAL_PENDING"
    assert await repository.operation(effect_id, deadline_ns=deadline_ns) is None
    assessment = await repository.approval_assessment(
        audit_sequence=original.audit_sequence,
        payload_sha256=digest,
        deadline_ns=deadline_ns,
    )
    assert assessment is not None
    assert assessment.result.operation_id == "assessment:original"
    assert _counts(runtime) == before
    assert (
        runtime.core_writer.call(
            lambda writer: writer.query("SELECT seq FROM audit_log WHERE actor='HUMAN'")
        )
        == []
    )


def test_derived_identifier_never_rewrites_or_replays_a_completed_hold_as_an_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_derived_identifier_never_rewrites_or_replays_a_completed_hold_as_an_effect(
            runtime
        )
    )
