"""The original metric projection and its same-call CSCV evidence stay equivalent."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.lab.test_lab_ledger import BLOCKS_B, delivery, entries, jobs, policy
from trader_domain import lab_ledger
from trader_domain.lab_ledger import (
    FailedTrial,
    StatisticalPolicy,
    core_metrics,
    core_metrics_with_pbo,
)
from trader_domain.lab_stats import pbo_cscv

if TYPE_CHECKING:
    from typing import Never

    from trader_domain.lab_stats import CandidateBlocks, PboEstimate

D = Decimal


@pytest.mark.parametrize("status", ["ESTIMATE", "NO_EDGE", "INSUFFICIENT_CANDIDATES"])
def test_same_original_cscv_result_retains_status_and_legacy_metric_projection(
    monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    first, second = jobs()
    negative = (D(-1), D(-2), D(-3), D(-4))
    terminal = (
        (delivery(first, blocks=negative), delivery(second, blocks=negative))
        if status == "NO_EDGE"
        else (delivery(first), delivery(second, returns=BLOCKS_B, blocks=BLOCKS_B))
    )
    selected = (
        StatisticalPolicy(minimum_candidates=3, cash_dominance_max=D("0.5"))
        if status == "INSUFFICIENT_CANDIDATES"
        else policy()
    )
    legacy = core_metrics(terminal, entries(terminal), (), selected)
    original = pbo_cscv
    observed: list[PboEstimate] = []

    def cscv(
        candidates: tuple[CandidateBlocks, ...],
        *,
        minimum_candidates: int,
        cash_dominance_max: Decimal,
    ) -> PboEstimate:
        value = original(
            candidates,
            minimum_candidates=minimum_candidates,
            cash_dominance_max=cash_dominance_max,
        )
        observed.append(value)
        return value

    monkeypatch.setattr(lab_ledger, "pbo_cscv", cscv)
    metrics, estimate = core_metrics_with_pbo(terminal, entries(terminal), (), selected)
    assert metrics == legacy
    assert len(observed) == 1
    assert estimate is not None
    assert estimate is observed[0]
    assert estimate.status == status
    assert estimate.candidate_count == 2
    if status == "ESTIMATE":
        # Independent original BT7 CSCV/CASH golden, preserved by the extraction.
        assert estimate.probability == D("0.666666666667")
        assert all(row.pbo == estimate.probability for row in metrics)
    else:
        assert all(row.pbo is None for row in metrics)


@pytest.mark.parametrize("missing", ["failed", "blocks"])
def test_missing_original_candidate_coverage_does_not_construct_a_cscv_estimate(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    first, second = jobs()
    terminal = (
        (
            delivery(first),
            FailedTrial(job=second, outcome="ABORTED", reason="original worker abort"),
        )
        if missing == "failed"
        else (delivery(first, blocks=()), delivery(second))
    )

    def no_cscv(*_args: object, **_kwargs: object) -> Never:
        pytest.fail("incomplete sealed coverage cannot run CSCV")

    monkeypatch.setattr(lab_ledger, "pbo_cscv", no_cscv)
    metrics, estimate = core_metrics_with_pbo(terminal, entries(terminal), (), policy())
    assert estimate is None
    assert len(metrics) == 2
    assert all(row.global_trials == 2 for row in metrics)
    assert all(row.pbo is None for row in metrics)
