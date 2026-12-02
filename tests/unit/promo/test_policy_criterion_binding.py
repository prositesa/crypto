"""Actual registered Core component DATA; no readiness or financial approval is supplied."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.promo.test_core_desk import _bootstrap_component, _counts, owner
from trader.learn.promote.desk import CorePromotionDesk
from trader.learn.promote.models import CorePromotionUnavailable, PolicyEntry

if TYPE_CHECKING:
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]


async def test_criterion_snapshot_excludes_only_runtime_account_bounds_before_zero_order_readiness(
    owner: WriterThread,
) -> None:
    evaluation, registry, family, policy = await _bootstrap_component(owner)
    producer = tuple(
        entry
        for entry in policy.source.producer_values
        if entry.key
        not in (
            "promo.alloc.CONTROLLED_LIVE.cap_fraction",
            "promo.alloc.FULL_LIVE.cap_fraction",
        )
    )
    assert len(producer) == len(policy.source.producer_values) - 2
    source = replace(policy.source, producer_values=producer)
    current = CorePromotionDesk._policy(evaluation, source)
    result = evaluation.operation.desk._qualified(
        replace(
            evaluation,
            policy=current,
            owners=replace(evaluation.owners, policy=source),
        ),
        registry,
        family,
    )
    assert isinstance(result, CorePromotionUnavailable)
    assert result.reason == "OBSERVE_READINESS_UNKNOWN"
    assert _counts(owner) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("key", ["promo.ci_level", "promo.persistence_windows"])
async def test_other_effective_h_criteria_still_require_the_exact_original_projection(
    owner: WriterThread, key: str
) -> None:
    evaluation, registry, family, policy = await _bootstrap_component(owner)
    changed = tuple(
        PolicyEntry.of(key, Decimal("0.9") if key == "promo.ci_level" else Decimal(9))
        if entry.key == key
        else entry
        for entry in policy.source.producer_values
    )
    source = replace(policy.source, producer_values=changed)
    current = CorePromotionDesk._policy(evaluation, source)
    result = evaluation.operation.desk._qualified(
        replace(evaluation, policy=current, owners=replace(evaluation.owners, policy=source)),
        registry,
        family,
    )
    assert isinstance(result, CorePromotionUnavailable)
    assert result.reason == "EFFECTIVE_POLICY_EVIDENCE_REQUIRED"
    assert _counts(owner) == (0, 0, 0, 0, 0)
