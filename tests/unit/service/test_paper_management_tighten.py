"""Actual factory TIGHTEN consumer boundary; review signal alone is scripted DATA."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.unit.service import test_paper_management_origin as origin_cases
from trader.risk.memory_store import InvalidCommit
from trader_domain.manage_vocab import (
    ExitCategory,
    ManageAction,
    ManageReason,
    ReviewDirective,
)
from trader_domain.risk_records import RiskCheckRecord, canonical_json
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service import native_paper_market_peer as market_peer
    from trader.positions.manager import ManagementRecord
    from trader.risk.memory_store import DecisionReceipt
    from trader_domain.manage_vocab import ManageFacts
    from trader_domain.management_command import ManagementRequest
    from trader_domain.risk_ports import GateAnswer

crossing_peer = origin_cases.crossing_peer
__all__ = ["crossing_peer"]


def _declared_review(record: ManagementRecord, facts: ManageFacts) -> ReviewDirective:
    """Explicit domain DATA chosen from this actual opened trade's stop/tick.

    No model call, P9 delivery or review-intake authority is claimed. The same
    actual PositionManager still decides whether this directive is admissible.
    """
    stop = record.state.stop + record.trade.filters.tick
    assert record.state.stop < stop < facts.mark
    return ReviewDirective(
        action=ManageAction.TIGHTEN_STOP,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=record.state.state_ver,
        stop=stop,
        reduce_fraction=None,
    )


def test_actual_factory_tighten_reaches_unsupported_native_action_with_old_stop_kept(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """One genuine entry/fill/profile/Core Pending/Risk; no supplied command/answer."""
    observed: list[tuple[ManagementRequest, DecisionReceipt]] = []

    def observe(command: ManagementRequest, answer: GateAnswer, receipt: DecisionReceipt) -> None:
        assert command.step.action is ManageAction.TIGHTEN_STOP
        assert command.step.reason is ManageReason.REVIEW_TIGHTEN
        assert command.step.stop is not None
        assert command.operation_horizon is not None
        assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict
        assert receipt.answer == answer
        check = receipt.records[-1]
        assert isinstance(check, RiskCheckRecord)
        check.verify()
        assert canonical_json(check.intent) == canonical_json(command.intent)
        observed.append((command, receipt))

    with pytest.raises(InvalidCommit, match=r"^PAPER_MANAGEMENT_NATIVE_ACTION_FACTS_UNAVAILABLE$"):
        origin_cases._run_original_ai_management(
            tmp_path,
            monkeypatch,
            crossing_peer,
            capfd,
            declared_review_signal=_declared_review,
            tighten_submit_probe=observe,
        )
    assert len(observed) == 1
