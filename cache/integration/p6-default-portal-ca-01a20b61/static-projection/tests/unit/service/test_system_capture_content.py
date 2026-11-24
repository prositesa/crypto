"""CONTENT-NOT-POINTER-ON-ORDER-PATH-20261122 at the SYSTEM capture.

Measured (DIAG-CAPCUR3-56dad994-B): the TX2 SYSTEM check on the Writer refused
PAPER_SYSTEM_CURRENT_CAPTURE_CHANGED with only the Root pointer replaced; the financial content,
lease, machine snapshot and deadline were unchanged. The check now compares the Root's financial
content: a volatile replacement proceeds; a risk FULL (new financial content) still refuses.
Mutant: pointer identity -> RED.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from trader.sys.service.paper_order_records import _system_capture_financially_current

if TYPE_CHECKING:
    from trader.risk.native_paper import _NativePaperSystemInput

_BOOKS: dict[str, object] = {}
_RECEIPTS: dict[str, object] = {}
_CONTEXTS: dict[str, object] = {}
_RECORDS: dict[str, object] = {}


def _root(*, books: object = _BOOKS, head: str = "a" * 64) -> object:
    return SimpleNamespace(
        head=head, books=books, receipts=_RECEIPTS, contexts=_CONTEXTS, records=_RECORDS
    )


def _captured(current: object) -> _NativePaperSystemInput:
    repository = SimpleNamespace(_capture_root=lambda: current)
    return cast("_NativePaperSystemInput", SimpleNamespace(repository=repository, root=_root()))


def test_a_volatile_root_replacement_still_proceeds() -> None:
    assert _system_capture_financially_current(_captured(_root()))


def test_a_risk_full_with_new_books_still_refuses() -> None:
    assert not _system_capture_financially_current(_captured(_root(books={})))


def test_a_new_audit_head_still_refuses() -> None:
    assert not _system_capture_financially_current(_captured(_root(head="b" * 64)))
