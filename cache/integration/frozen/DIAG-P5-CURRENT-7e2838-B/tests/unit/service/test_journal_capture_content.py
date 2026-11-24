"""CONTENT-NOT-POINTER-ON-ORDER-PATH-20261122 at the TX2 journal capture.

Measured (DIAG-PATHNEXT-950865ed-B): the TX2 journal check on the retained worker refused
PAPER_JOURNAL_CAPTURE_OWNER_OR_TASK_CHANGED with only "root_ne": a market publication on the
loop had replaced the Root pointer. The check now compares the Root's financial content and the
machine publication: a volatile replacement proceeds; a risk FULL (new financial content) or a
journal/economic FULL (new machine publication) still refuses. Mutant: pointer identity -> RED.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from trader.sys.service.paper_order_records import _journal_capture_financially_current

if TYPE_CHECKING:
    from trader.risk.native_paper import _NativePaperJournalInput

_BOOKS: dict[str, object] = {}
_RECEIPTS: dict[str, object] = {}
_CONTEXTS: dict[str, object] = {}
_RECORDS: dict[str, object] = {}


def _root(*, books: object = _BOOKS) -> object:
    return SimpleNamespace(
        head="a" * 64, books=books, receipts=_RECEIPTS, contexts=_CONTEXTS, records=_RECORDS
    )


def _captured(current: object, publication: str) -> _NativePaperJournalInput:
    captured_root = _root()
    repository = SimpleNamespace(_root_and_coordinate=lambda: (current, ("d" * 64, publication)))
    return cast(
        "_NativePaperJournalInput",
        SimpleNamespace(
            repository=repository,
            root=captured_root,
            machine=SimpleNamespace(publication_id="p" * 64),
        ),
    )


def test_a_volatile_root_replacement_still_proceeds() -> None:
    assert _journal_capture_financially_current(_captured(_root(), "p" * 64))


def test_a_risk_full_still_refuses() -> None:
    assert not _journal_capture_financially_current(_captured(_root(books={}), "p" * 64))


def test_a_journal_or_economic_full_still_refuses() -> None:
    assert not _journal_capture_financially_current(_captured(_root(), "q" * 64))
