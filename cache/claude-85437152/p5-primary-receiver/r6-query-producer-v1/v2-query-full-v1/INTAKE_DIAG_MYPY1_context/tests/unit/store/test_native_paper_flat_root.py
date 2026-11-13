"""An actual Writer/FULL home never treats a source-shaped object as genesis."""

from pathlib import Path
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import profile
from tests.unit.paper.test_native_flat_pool import flat_policy
from tests.unit.store.runtime_support import Background, HeldWriter, queued_jobs
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service import paper_financial_source as financial_module
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader_domain.clock import SystemClock
from trader_domain.paper_financial import PaperFinancialInputs
from trader_domain.paper_ports import PaperTransition


class TrapSource:
    """A protocol-compatible counterfeit, solely a negative authority probe."""

    def __init__(self) -> None:
        self.calls = 0

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:  # noqa: ARG002 -- No callback is permitted.
        self.calls += 1
        raise AssertionError("unissued financial callback executed")


@pytest.mark.parametrize("kind", ["protocol", "unconstructed", "donated-tuple", "copied-capsule"])
def test_native_policy_rejects_unissued_source_before_held_writer_callback(
    data_dir: Path,
    kind: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = SystemClock()
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        clock,
    )
    trap = TrapSource()
    offered = (
        trap
        if kind in {"protocol", "donated-tuple"}
        else object.__new__(NativePaperFinancialSource)
    )
    policy = flat_policy((profile(),))
    attempt: Background[PaperRepository] | None = None
    try:
        before = owner.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        with monkeypatch.context() as patch:
            if kind == "donated-tuple":

                def donated(*_args: Any) -> None:
                    trap.calls += 1
                    raise AssertionError("donated capsule callback executed")

                patch.setattr(
                    financial_module,
                    "_NATIVE_FLAT_SOURCE_PORTS",
                    (TrapSource, donated, donated, ()),
                )
            elif kind == "copied-capsule":
                original = financial_module._NATIVE_FLAT_SOURCE_PORTS
                copied = tuple.__new__(type(original), list(original))
                assert copied is not original
                patch.setattr(financial_module, "_NATIVE_FLAT_SOURCE_PORTS", copied)
            try:
                with HeldWriter(owner):
                    held_jobs = queued_jobs(owner)
                    attempt = Background(
                        lambda: PaperRepository(
                            owner,
                            financial_policy=policy,
                            financial_source=offered,
                        )
                    )
                    # The subject is BEFORE first Writer dispatch, not SQL throughput.
                    assert attempt.done.wait(2), "source refusal waited for the held Writer"
                    attempt.join()
                    if kind in {"protocol", "donated-tuple"}:
                        assert type(attempt.error) is RepositoryError
                        assert str(attempt.error) == "PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED"
                    elif kind == "unconstructed":
                        assert type(attempt.error) is NativePaperFinancialUnavailableError
                        assert str(attempt.error) == "PAPER_FINANCIAL_UNISSUED_SOURCE"
                    else:
                        assert type(attempt.error) is RepositoryError
                        assert str(attempt.error) == "PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED"
                    assert attempt.value is None
                    assert queued_jobs(owner) == held_jobs
            finally:
                # Release the real hold before joining even a wrongly queued constructor.
                if attempt is not None:
                    attempt.join()
        assert trap.calls == 0
        assert owner.call(
            lambda writer: (
                AuditLog(writer, clock).verify(),
                writer.query("SELECT COUNT(*) FROM event_outbox"),
                writer.query("SELECT COUNT(*) FROM paper_order"),
                writer.query("SELECT COUNT(*) FROM paper_fill"),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == (before, [(0,)], [(0,)], [(0,)])
    finally:
        owner.close()
