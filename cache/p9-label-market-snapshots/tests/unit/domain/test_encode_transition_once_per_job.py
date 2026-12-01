"""VALIDATE-SOURCE-ONCE-PER-JOB-20261120 applied to the PAPER observation commit.

Measured DIAG-LAT-c01b6c46-B: one MARKET observation commit job encoded the same immutable
transition seven times (and the financial cut/policy 21 times, the commit job had no job
scope). Inside a job the full canonical encode of one transition object runs once; outside a
job, or for another object, every call is the full encode.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.unit.paper import profile
from tests.unit.paper.test_native_flat_pool import flat_genesis, flat_policy
from trader_domain import paper_ports
from trader_domain.financial_job_scope import financial_job_scope

if TYPE_CHECKING:
    import pytest

    from trader_domain.paper_ports import PaperTransition


def _counting_encode(monkeypatch: pytest.MonkeyPatch) -> list[PaperTransition]:
    calls: list[PaperTransition] = []
    full = paper_ports._encode_transition_full

    def counted(value: PaperTransition) -> bytes:
        calls.append(value)
        return full(value)

    monkeypatch.setattr(paper_ports, "_encode_transition_full", counted)
    return calls


def test_a_job_encodes_each_transition_object_once(monkeypatch: pytest.MonkeyPatch) -> None:
    transition = flat_genesis(flat_policy((profile(),)))
    calls = _counting_encode(monkeypatch)
    with financial_job_scope():
        first = paper_ports.encode_transition(transition)
        second = paper_ports.encode_transition(transition)
    assert first == second
    assert calls == [transition]


def test_another_object_or_no_job_encodes_again(monkeypatch: pytest.MonkeyPatch) -> None:
    transition = flat_genesis(flat_policy((profile(),)))
    other = paper_ports.decode_transition(paper_ports.encode_transition(transition))
    calls = _counting_encode(monkeypatch)
    with financial_job_scope():
        paper_ports.encode_transition(transition)
        paper_ports.encode_transition(other)
    paper_ports.encode_transition(transition)
    paper_ports.encode_transition(transition)
    assert len(calls) == 4
