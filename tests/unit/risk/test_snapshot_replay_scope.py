"""Owned snapshot scope DATA adversaries; original replay/cash checks stay authoritative."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.test_native_oms_outcome import native_created_rig
from tests.unit.risk.test_fresh_replay_derivation import evidence
from trader.risk import replay_scope as scope
from trader.risk.durable_state import decode_state
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_replay import _decode_replayed_context as full_decode

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.risk_replay import DecisionContextV2, DecisionContextV3, ReplayedDecision

    type Pair = tuple[DecisionContextV2 | DecisionContextV3, ReplayedDecision]


@dataclass
class Seen:
    calls: int = 0
    pairs: list[Pair] = field(default_factory=list)


def observe(monkeypatch: pytest.MonkeyPatch) -> Seen:
    seen = Seen()
    original = full_decode

    def trace(
        data: bytes,
        *,
        expected_context_hash: str,
        expected_release_sha256: str,
        expected_record_bytes: bytes,
    ) -> Pair:
        seen.calls += 1
        pair = original(
            data,
            expected_context_hash=expected_context_hash,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
        )
        seen.pairs.append(pair)
        return pair

    monkeypatch.setattr(scope, "_full_decode", trace)
    return seen


@pytest.mark.parametrize("version", [2, 3])
def test_first_and_every_hit_are_detached_and_mutated_returns_never_become_proofs(
    monkeypatch: pytest.MonkeyPatch, version: int
) -> None:
    _context, data, refs = evidence(version)
    seen = observe(monkeypatch)
    with scope._snapshot_replay_scope():
        first = scope._decode_replayed_context(data, **refs)
        second = scope._decode_replayed_context(data, **refs)
        assert seen.calls == 1
        assert first[0] is not second[0]
        assert first[1] is not second[1]
        for pair in (first, second):
            assert pair[0] is not seen.pairs[0][0]
            assert pair[1] is not seen.pairs[0][1]
            assert pair[0].payload.decision.inputs is not seen.pairs[0][0].payload.decision.inputs
        inputs = first[0].payload.decision.inputs
        object.__setattr__(inputs, "now_utc_ns", inputs.now_utc_ns + 1)
        with pytest.raises(ValueError, match="context hash"):
            first[0].replay(**refs)
        third = scope._decode_replayed_context(data, **refs)
        assert third[0].to_bytes() == data
        assert third[1] == second[1]
        assert seen.calls == 1
    scope._decode_replayed_context(data, **refs)
    scope._decode_replayed_context(data, **refs)
    assert seen.calls == 3  # Independent calls cannot inherit a closed frame's result.


@pytest.mark.parametrize("anchor", ["context", "release", "record"])
def test_new_anchor_clears_the_one_entry_before_full_validation(
    monkeypatch: pytest.MonkeyPatch, anchor: str
) -> None:
    _context, data, refs = evidence(2)
    seen = observe(monkeypatch)
    with scope._snapshot_replay_scope():
        scope._decode_replayed_context(data, **refs)
        wrong = refs.copy()
        if anchor == "context":
            wrong["expected_context_hash"] = "f" * 64
        elif anchor == "release":
            wrong["expected_release_sha256"] = "f" * 64
        else:
            wrong["expected_record_bytes"] += b" "
        with pytest.raises(ValueError, match=r"external|canonical"):
            scope._decode_replayed_context(data, **wrong)
        scope._decode_replayed_context(data, **refs)
        assert seen.calls == 3  # The invalid new original evicted the earlier entry.


class NativeTextData(str):
    __slots__ = ()

    def __hash__(self) -> int:
        raise AssertionError("subclass must never be used as a cache key")


class NativeBytesData(bytes):
    pass


@pytest.mark.parametrize("kind", ["data", "context", "release", "record"])
def test_nonexact_key_primitives_always_take_original_validation(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    _context, data, refs = evidence(2)
    seen = observe(monkeypatch)
    good_data, good_refs = data, refs.copy()
    with scope._snapshot_replay_scope():
        scope._decode_replayed_context(data, **refs)
        if kind in {"data", "record"}:
            if kind == "data":
                data = NativeBytesData(data)
            else:
                refs["expected_record_bytes"] = NativeBytesData(refs["expected_record_bytes"])
            with pytest.raises(ValueError, match="canonical bytes"):
                scope._decode_replayed_context(data, **refs)
        else:
            if kind == "context":
                refs["expected_context_hash"] = NativeTextData(refs["expected_context_hash"])
            else:
                refs["expected_release_sha256"] = NativeTextData(refs["expected_release_sha256"])
            scope._decode_replayed_context(data, **refs)
        assert seen.calls == 2
        scope._decode_replayed_context(good_data, **good_refs)
        assert seen.calls == 3


def test_copied_context_thread_nested_and_closed_frames_never_borrow_a_private_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _context, data, refs = evidence(2)
    _other, other_data, other_refs = evidence(3)
    seen = observe(monkeypatch)
    with scope._snapshot_replay_scope():
        scope._decode_replayed_context(data, **refs)
        copied = copy_context()
        copied.run(scope._decode_replayed_context, data, **refs)
        assert seen.calls == 2
        scope._decode_replayed_context(data, **refs)
        assert seen.calls == 2  # Foreign Context token failure did not evict its owner's proof.

        def on_thread() -> Pair:
            return copied.run(scope._decode_replayed_context, data, **refs)

        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(on_thread).result(timeout=10)
        assert seen.calls == 3
        with scope._snapshot_replay_scope():
            scope._decode_replayed_context(data, **refs)
            scope._decode_replayed_context(data, **refs)
            assert seen.calls == 4
        scope._decode_replayed_context(data, **refs)
        assert seen.calls == 4
        scope._decode_replayed_context(other_data, **other_refs)
        scope._decode_replayed_context(data, **refs)
        assert seen.calls == 6  # Exactly one entry, not a history-sized collection.
    copied.run(scope._decode_replayed_context, data, **refs)
    assert seen.calls == 7


@pytest.mark.parametrize("failure", ["raise", "alias"])
def test_failed_deepcopy_never_exposes_the_private_pair_or_reuses_its_proof(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    _context, data, refs = evidence(2)
    seen = observe(monkeypatch)

    def bad_copy(pair: Pair) -> Pair:
        if failure == "raise":
            raise RecursionError("test-only copy failure")
        return pair

    monkeypatch.setattr(scope, "deepcopy", bad_copy)
    with scope._snapshot_replay_scope():
        result = scope._decode_replayed_context(data, **refs)
        assert seen.calls == 2
        assert result is not seen.pairs[0]
        assert result is seen.pairs[1]  # Fresh FULL legacy fallback, never the stored pair.
        scope._decode_replayed_context(data, **refs)
        assert seen.calls == 4


def test_full_native_snapshot_rechecks_provided_cash_fields_even_after_same_proof_hit(
    tmp_path: Path,
) -> None:
    with native_created_rig(tmp_path) as current:
        data = current.risk.durable.repository.financial_snapshot()
        document = loads_strict(data)
        assert type(document) is dict
        receipt = document["receipts"][0][1]
        assert receipt["cash"]["requirement"]["native_amount"] != "0"
        receipt["cash"]["requirement"]["native_amount"] = "0"
        with pytest.raises(ValueError, match="opening cash"):
            decode_state(canonical_bytes(document))
        assert current.risk.durable.repository.financial_snapshot() == data


def test_publish_job_scope_runs_each_receipt_replay_once_and_never_after_the_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REPLAY-ONCE-PER-PUBLISH-20261120: inside one publish job each exact receipt's original
    replay runs once (the check is never skipped) and later decodes in the same job, nested
    snapshot scopes included, reuse a detached copy. Nothing survives the job."""
    _context, data, refs = evidence(2)
    _other, other_data, other_refs = evidence(3)
    seen = observe(monkeypatch)
    with scope._publish_job_replay_scope():
        first = scope._decode_replayed_context(data, **refs)
        assert seen.calls == 1  # The original full replay ran for the first decode.
        assert first[1] == seen.pairs[0][1]
        assert first[0] is not seen.pairs[0][0]
        scope._decode_replayed_context(other_data, **other_refs)
        assert seen.calls == 2  # A distinct receipt is replayed on its own.
        again = scope._decode_replayed_context(data, **refs)
        with scope._snapshot_replay_scope():
            nested = scope._decode_replayed_context(data, **refs)
        scope._decode_replayed_context(other_data, **other_refs)
        assert seen.calls == 2  # One replay per distinct receipt, not one per decode.
        for pair in (again, nested):
            assert pair[0] is not first[0]
            assert pair[0] is not seen.pairs[0][0]
            assert pair[0].to_bytes() == data
    scope._decode_replayed_context(data, **refs)
    assert seen.calls == 3  # A closed job's proofs are never reused.


@pytest.mark.parametrize("anchor", ["context", "release", "record"])
def test_publish_job_scope_reverifies_a_changed_receipt_key(
    monkeypatch: pytest.MonkeyPatch, anchor: str
) -> None:
    """A receipt whose bytes or anchors changed inside the job is replayed again (and here
    refused); the job never answers it from another key's proof."""
    _context, data, refs = evidence(2)
    seen = observe(monkeypatch)
    with scope._publish_job_replay_scope():
        scope._decode_replayed_context(data, **refs)
        wrong = refs.copy()
        if anchor == "context":
            wrong["expected_context_hash"] = "f" * 64
        elif anchor == "release":
            wrong["expected_release_sha256"] = "f" * 64
        else:
            wrong["expected_record_bytes"] += b" "
        with pytest.raises(ValueError, match=r"external|canonical"):
            scope._decode_replayed_context(data, **wrong)
        assert seen.calls == 2  # The changed key took the original full replay.
        scope._decode_replayed_context(data, **refs)
        assert seen.calls == 2  # The unchanged exact key keeps its own verified proof.
