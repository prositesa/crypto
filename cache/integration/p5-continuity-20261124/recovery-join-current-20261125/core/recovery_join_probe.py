"""Temporary diagnostic overlay; never merge and never infer a product PASS."""

from __future__ import annotations

import json
import sys
from threading import Lock
from typing import TYPE_CHECKING

import pytest

from trader.sys.service import paper_recovery
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

_CASES = {
    "tests/unit/service/test_default_paper_execution.py::"
    "test_original_service_recovers_same_file_created_and_holds_sent_before_s9[SENT]": "sent",
    "tests/unit/service/test_default_paper_full_path.py::"
    "test_default_paper_ioc_expiry_restores_same_physical_terminal_state": "ioc",
}
_JOIN_RAISE_LINE = 153


class _JoinProbe:
    def __init__(self) -> None:
        self.code = paper_recovery._joined_flat_census.__code__
        self.name = f"p5-recovery-join-{id(self):x}"
        self.tool: int | None = None
        self.row: dict[str, object] | None = None
        self.errors = 0
        self.status = "NOT_STARTED"
        self._closed = False
        self._lock = Lock()

    def start(self) -> None:
        for slot in (3, 4, 0, 1, 2, 5):
            try:
                sys.monitoring.use_tool_id(slot, self.name)
            except ValueError:
                continue  # Atomic busy-slot refusal; no foreign callback is replaced.
            self.tool = slot
            break
        if self.tool is None:
            self.status = "BUSY"
            return
        try:
            sys.monitoring.register_callback(self.tool, sys.monitoring.events.LINE, self._line)
            sys.monitoring.set_local_events(self.tool, self.code, sys.monitoring.events.LINE)
        except BaseException:  # noqa: BLE001 -- Diagnostic setup only; no product call here.
            self.errors += 1
            self.close()
            self.status = "SETUP_UNKNOWN"
            return
        self.status = "OBSERVING_LOCAL_RAISE_LINE"

    def _line(self, code: CodeType, line: int) -> None:
        if code is not self.code or line != _JOIN_RAISE_LINE:
            return
        with self._lock:
            if self._closed or self.row is not None:
                return
            frame = sys._getframe(1)
            values = frame.f_locals
            try:
                # All five locals were already computed by the original refused call.
                # No projection, clock, Writer, source or progress method is invoked here.
                observed = values["observed"]
                history = values["history"]
                machine = values["machine"]
                source = values["source"]
                cut = values["cut"]
                failed = {
                    "financial_cut": bool(cut != history.financial),
                    "risk_publication": bool(source.risk_publication_id != machine.publication_id),
                    "risk_revision": bool(source.risk_revision != observed.expected.revision),
                    "risk_audit_head": bool(source.risk_audit_head != observed.expected.audit_head),
                    "book": observed.expected.book is not RiskBook("PAPER"),
                    "now_type": type(observed.corrected_now_ns) is not int,
                    "now_before_cut": type(observed.corrected_now_ns) is int
                    and bool(observed.corrected_now_ns < cut.inputs.utc_ns),
                    "unpublished_scopes": bool(cut.unpublished_scopes),
                    "pending_effects": bool(observed.pending_effects),
                    "unresolved_dispatches": bool(observed.unresolved_dispatches),
                    "cash_holds": bool(observed.cash_holds),
                }
                first = next((key for key, value in failed.items() if value), None)
                self.row = {
                    "failed": failed,
                    "first_true": first,
                    "counts": {
                        "unpublished_scopes": len(cut.unpublished_scopes),
                        "pending_effects": len(observed.pending_effects),
                        "unresolved_dispatches": len(observed.unresolved_dispatches),
                        "cash_holds": len(observed.cash_holds),
                    },
                    "corrected_delta_ns": observed.corrected_now_ns - cut.inputs.utc_ns
                    if type(observed.corrected_now_ns) is int
                    else None,
                }
                if first is None:
                    self.errors += 1
            except Exception:  # noqa: BLE001 -- Record callback failure; original product raise is untouched.
                self.errors += 1
            finally:
                del values
                del frame

    def close(self) -> None:
        with self._lock:
            self._closed = True
        tool = self.tool
        try:
            if tool is not None and sys.monitoring.get_tool(tool) == self.name:
                sys.monitoring.set_local_events(tool, self.code, 0)
        finally:
            if tool is not None and sys.monitoring.get_tool(tool) == self.name:
                sys.monitoring.free_tool_id(tool)  # Python3.14 clears only this owned tool.
            self.tool = None


@pytest.fixture(autouse=True)
def p5_recovery_join_probe(
    request: pytest.FixtureRequest, capfd: pytest.CaptureFixture[str]
) -> Iterator[None]:
    case = _CASES.get(request.node.nodeid)
    if case is None:
        yield
        return
    probe = _JoinProbe()
    probe.start()
    try:
        yield  # The original test and original exception are not intercepted.
    finally:
        probe.close()
        with capfd.disabled():
            print(  # noqa: T201 -- Single bounded metadata row, not DATA or argument output.
                "P5_RECOVERY_JOIN_PREDICATE "
                + json.dumps(
                    {
                        "case": case,
                        "status": probe.status,
                        "observer_errors": probe.errors,
                        "rows": [] if probe.row is None else [probe.row],
                        "owned_tool_released": probe.tool is None,
                    },
                    sort_keys=True,
                )
            )
