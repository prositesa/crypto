"""PREPARE-ONCE-PER-JOB-20261121 and ADAPTER-ONCE-20261121: the decision commit's repeated work.

Measured (x86 cProfile of the native decision commit Writer job, DIAG-X86-PROF3-46bf1b39-B):
PaperRiskGraph.prepare checked the same step on the same head 7 times in one job, and the
ReservationLedger and PreparedDecision adapters were constructed again at every read (each
construction regenerates a dataclass schema). Inside one job the second prepare of the same
step on the same head reuses the first checked result (RED if every call prepares again); a
moved head (commit changes its digest) refuses the old step and prepares the new one; outside a
job, and after a failed preparation, every call is the full preparation. The adapters are
built once and every read still goes through the one cached adapter.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from types import SimpleNamespace

import pytest

from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit, PreparedDecision
from trader_domain import risk_inputs
from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.risk_reservations import ReservationLedger

_PARENTS = {b"step-1": "head-1", b"step-2": "head-2", b"bad-2": "head-2"}


def _graph(monkeypatch: pytest.MonkeyPatch) -> tuple[native_paper.PaperRiskGraph, list[object]]:
    prepared: list[object] = []

    def decoded(data: bytes) -> object:
        return SimpleNamespace(parent=_PARENTS[data], data=data)

    def full(base: object, step: SimpleNamespace) -> object:
        prepared.append((base, step.data))
        if step.data == b"bad-2":
            raise InvalidCommit("financial step audit head changed")
        return ("prepared", base, step.data)

    monkeypatch.setattr(native_paper, "decode_paper_step", decoded)
    monkeypatch.setattr(native_paper, "_prepare_book_step", full)
    graph = object.__new__(native_paper.PaperRiskGraph)
    head = SimpleNamespace(digest="head-1")
    head.base = lambda: f"base-of-{head.digest}"
    graph._head = head  # type: ignore[assignment]
    return graph, prepared


def test_one_job_prepares_each_step_once_per_head(monkeypatch: pytest.MonkeyPatch) -> None:
    graph, prepared = _graph(monkeypatch)
    with financial_job_scope():
        first = graph.prepare(b"step-1")
        assert graph.prepare(b"step-1") is first
        assert prepared == [("base-of-head-1", b"step-1")]
        graph._head.digest = "head-2"  # what commit does to the head
        with pytest.raises(InvalidCommit, match="parent changed"):
            graph.prepare(b"step-1")
        second: object = graph.prepare(b"step-2")
        assert second == ("prepared", "base-of-head-2", b"step-2")
        for _attempt in range(2):
            with pytest.raises(InvalidCommit):
                graph.prepare(b"bad-2")
    assert prepared[1:] == [
        ("base-of-head-2", b"step-2"),
        ("base-of-head-2", b"bad-2"),
        ("base-of-head-2", b"bad-2"),
    ]


def test_outside_a_job_every_prepare_is_the_full_check(monkeypatch: pytest.MonkeyPatch) -> None:
    graph, prepared = _graph(monkeypatch)
    graph.prepare(b"step-1")
    graph.prepare(b"step-1")
    assert prepared == [("base-of-head-1", b"step-1")] * 2


def test_each_schema_has_one_adapter_and_every_read_uses_it() -> None:
    """Mutant: construct TypeAdapter(...) again in a read -> RED."""
    assert risk_inputs._reservation_ledger_adapter() is risk_inputs._reservation_ledger_adapter()
    assert native_paper._prepared_decision_adapter() is native_paper._prepared_decision_adapter()
    assert risk_inputs._reservation_ledger_adapter()._type is ReservationLedger
    assert native_paper._prepared_decision_adapter()._type is PreparedDecision

    def calls(function: object) -> list[str]:
        tree = ast.parse(textwrap.dedent(inspect.getsource(function)))  # type: ignore[arg-type]
        return [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]

    ledger_read = vars(risk_inputs.NativePaperSourceV2)["reservation_ledger"].fget
    assert "_reservation_ledger_adapter" in calls(ledger_read)
    assert "TypeAdapter" not in calls(ledger_read)
    for function in (native_paper.NativePaperWork.unit, native_paper.NativePaperWork.__init__):
        assert "_prepared_decision_adapter" in calls(function)
        assert "TypeAdapter" not in calls(function)
