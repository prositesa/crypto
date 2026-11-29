"""DECODE-ONCE-PER-JOB-20261122: one full context decode per exact byte value per job.

Measured DIAG-PATHNEXT-b0096a03-B: one decision job decoded the same context bytes five
times. Inside a job the full decode runs once and every caller (the first included) gets an
independent copy; outside a job every call is the full decode; a failed or shared copy
never exposes the pristine object.
"""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, cast

from trader_domain import risk_replay
from trader_domain.financial_job_scope import financial_job_scope, once_by_bytes_detached

if TYPE_CHECKING:
    import pytest


def _counting_decode(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[bytes, str]]:
    calls: list[tuple[bytes, str]] = []

    def full(data: bytes, *, expected_context_hash: str) -> object:
        calls.append((data, expected_context_hash))
        return {"decoded": [data.decode("ascii")], "hash": expected_context_hash}

    monkeypatch.setattr(risk_replay, "_decode_decision_context_full", full)
    return calls


def test_a_job_decodes_each_context_once_and_returns_independent_copies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _counting_decode(monkeypatch)
    with financial_job_scope():
        first = cast(
            "object", risk_replay.decode_decision_context(b"{}", expected_context_hash="h1")
        )
        second = cast(
            "object", risk_replay.decode_decision_context(b"{}", expected_context_hash="h1")
        )
        assert first == second
        assert first is not second
        cast("dict[str, list[str]]", first)["decoded"].append("changed")
        third = cast(
            "object", risk_replay.decode_decision_context(b"{}", expected_context_hash="h1")
        )
    assert third == {"decoded": ["{}"], "hash": "h1"}
    assert calls == [(b"{}", "h1")]


def test_another_hash_or_bytes_or_no_job_decodes_again(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _counting_decode(monkeypatch)
    with financial_job_scope():
        risk_replay.decode_decision_context(b"{}", expected_context_hash="h1")
        risk_replay.decode_decision_context(b"{}", expected_context_hash="h2")
        risk_replay.decode_decision_context(b"[]", expected_context_hash="h1")
    risk_replay.decode_decision_context(b"{}", expected_context_hash="h1")
    risk_replay.decode_decision_context(b"{}", expected_context_hash="h1")
    assert calls == [(b"{}", "h1"), (b"{}", "h2"), (b"[]", "h1"), (b"{}", "h1"), (b"{}", "h1")]


def test_a_failed_or_shared_copy_never_returns_the_pristine_value() -> None:
    builds: list[int] = []

    def build() -> list[int]:
        builds.append(1)
        return [len(builds)]

    def broken(_value: list[int]) -> list[int]:
        raise RuntimeError("copy failed")

    with financial_job_scope():
        pristine_seed = once_by_bytes_detached("k", b"x", build, deepcopy)
        assert pristine_seed == [1]
        # The failed copy drops the entry and returns a fresh full build.
        assert once_by_bytes_detached("k", b"x", build, broken) == [2]
        # A shared "copy" is refused: the entry is rebuilt (3), then dropped for a fresh build (4).
        assert once_by_bytes_detached("k", b"x", build, lambda value: value) == [4]
    assert builds == [1, 1, 1, 1]
