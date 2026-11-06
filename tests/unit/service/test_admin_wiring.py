"""P5 E17 audit ports over a real core.db: audit first, control rows back, actor tokens."""

from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.support import STEP_1B_NS
from trader.admin.api.api import actor_of
from trader.admin.audit.audit import Audit
from trader.store import core_database_settings
from trader.store.migrate import paper_database_settings
from trader.store.writer_thread import WriterThread
from trader.sys.control.authority import AuthorityState, ControlAction, VoidReason
from trader.sys.service.admin_wiring import StoreControlAudit
from trader_domain.clock import ManualClock


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    data = tmp_path / "data"
    data.mkdir()
    writer = WriterThread(
        core_database_settings(data, busy_timeout_ms=500), ManualClock(STEP_1B_NS)
    )
    try:
        yield writer
    finally:
        writer.close()


class NoFallback:
    def __init__(self) -> None:
        self.notes: list[tuple[str, dict[str, object], str]] = []

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        self.notes.append((action, dict(payload), actor))

    def control_rows(self) -> tuple[tuple[str, Mapping[str, object]], ...]:
        return ()


def test_append_first_commits_one_row_and_names_it(owner: WriterThread) -> None:
    audit = StoreControlAudit(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    before = owner.call(lambda w: Audit(w, owner.clock).head().sequence)
    row = audit.append_first("recon.resolve", {"venue": "OKX", "reason": "venue answered"}, "uid-0")
    database, sequence = row.split(":")
    assert int(sequence) == before + 1
    payload = owner.call(lambda w: Audit(w, owner.clock).payload(int(sequence)))
    assert payload == {"venue": "OKX", "reason": "venue answered"}
    assert owner.call(lambda w: Audit(w, owner.clock).verify().sequence) == before + 1
    assert database


def test_control_rows_come_back_in_order_and_only_control_rows(owner: WriterThread) -> None:
    audit = StoreControlAudit(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    audit.append(ControlAction.STOP_LIVE.value, {"reason": "STOP_LIVE"}, "uid-1002")
    audit.append_first("limits.set", {"key": "risk.limits.x"}, "uid-1002")
    audit.append(ControlAction.EMERGENCY_STOP.value, {"run_id": "r1"}, "uid-0")
    assert list(audit.control_rows()) == [
        ("control.stop_live", {"reason": "STOP_LIVE"}),
        ("control.emergency_stop", {"run_id": "r1"}),
    ]


def test_the_admin_actor_passes_the_authority_token_rule(owner: WriterThread) -> None:
    """AdminApi's actor reaches AuthorityState.void and record_reducing unchanged (E16)."""
    audit = StoreControlAudit(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    fallback = NoFallback()
    authority = AuthorityState(audit=audit, fallback=fallback, clock=owner.clock)
    for uid in (0, 1002, 1003):
        actor = actor_of(uid)
        receipt = authority.void(VoidReason.STOP_LIVE, actor=actor)
        assert receipt is not None
        outcome = authority.record_reducing(ControlAction.STOP_LIVE, {"by": actor}, actor)
        assert outcome.audited
    assert fallback.notes == []
    actions = [action for action, _ in audit.control_rows()]
    assert actions.count("control.stop_live") == 3


def test_bad_owner_or_wait_is_refused(owner: WriterThread) -> None:
    with pytest.raises(ValueError, match="WriterThread"):
        StoreControlAudit(object(), timeout_ms=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="writer wait"):
        StoreControlAudit(owner, timeout_ms=0)


def test_control_audit_refuses_the_paper_database(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    paper = WriterThread(
        paper_database_settings(data, busy_timeout_ms=500), ManualClock(STEP_1B_NS)
    )
    try:
        before = paper.call(lambda writer: Audit(writer, paper.clock).head())
        with pytest.raises(ValueError, match=r"core\.db"):
            StoreControlAudit(paper, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert paper.call(lambda writer: Audit(writer, paper.clock).head()) == before
    finally:
        paper.close()
