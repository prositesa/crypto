"""PR #41 review: delta transitions, verified checkpoints and bounded work per call.

Every PAPER transition used to audit the complete PaperState, and every read re-verified
the whole chain and replayed every transition. These tests count the actual work of each
call (audit rows hashed, outbox events read, transitions decoded, payloads and mirror rows
loaded) and prove it does not grow with history, while restart rebuilds exactly the same
state from delta, checkpoint and older complete rows.
"""

import asyncio
import json
from collections import Counter
from collections.abc import Callable
from functools import partial
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

import trader.store.repos.paper as paper_repo
from tests.unit.paper import DEADLINE, Rig, order, rig
from tests.unit.paper.test_financial_root import financial_rig, open_position
from trader.store import audit_db
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos import paper_delta
from trader.store.repos.base import load_row
from trader.store.repos.events import read_events
from trader.store.repos.paper import PaperRepository
from trader_domain.paper_money import PAPER_MONEY_CODEC_FIELD
from trader_domain.paper_ports import (
    PaperSaved,
    PaperTransition,
    decode_transition,
    encode_transition,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import JsonObject, JsonValue
from trader_domain.venue_ports import DispatchToken


class Work:
    """Counts the actual verification and replay work done inside the repository."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.counts: Counter[str] = Counter()
        decode, load, events = decode_transition, load_row, read_events
        body, payload = audit_db._body, audit_db.AuditLog.payload

        def counted_decode(raw: bytes) -> Any:
            self.counts["decoded"] += 1
            return decode(raw)

        def counted_load(*args: Any, **kwargs: Any) -> Any:
            self.counts["mirror_rows"] += 1
            return load(*args, **kwargs)

        def counted_events(*args: Any, **kwargs: Any) -> Any:
            result = events(*args, **kwargs)
            self.counts["events"] += len(result)
            return result

        def counted_body(row: dict[str, object]) -> Any:
            self.counts["audit_rows"] += 1
            return body(row)

        def counted_payload(log: AuditLog, sequence: int) -> Any:
            self.counts["payloads"] += 1
            return payload(log, sequence)

        monkeypatch.setattr(paper_repo, "decode_transition", counted_decode)
        monkeypatch.setattr(paper_repo, "load_row", counted_load)
        monkeypatch.setattr(paper_repo, "read_events", counted_events)
        monkeypatch.setattr(audit_db, "_body", counted_body)
        monkeypatch.setattr(audit_db.AuditLog, "payload", counted_payload)

    def measure(self, call: Callable[[], object]) -> dict[str, int]:
        self.counts.clear()
        call()
        return {name: value for name, value in self.counts.items() if value}


def _rows(r: Rig) -> list[JsonObject]:
    def read(writer: WriterConnection) -> list[JsonObject]:
        return [
            json.loads(str(row[0]))
            for row in writer.query(
                "SELECT payload_json FROM audit_log WHERE action='PAPER_TRANSITION' ORDER BY seq"
            )
        ]

    return r.owner.call(read)


def _sizes(r: Rig) -> tuple[list[int], list[int], list[int]]:
    """Payload lengths of delta and checkpoint rows, and checkpoint revisions."""
    deltas, checkpoints, revisions = [], [], []
    for payload in _rows(r):
        length = len(json.dumps(payload, separators=(",", ":")))
        if payload.get("delta") is not None:
            deltas.append(length)
        else:
            checkpoints.append(length)
            revision = payload["revision"]
            assert type(revision) is int
            revisions.append(revision)
    return deltas, checkpoints, revisions


async def _market(r: Rig) -> PaperSaved:
    r.clock.advance_ns(1_000_000)
    r.inputs.publish()
    return await r.venue.refresh()


async def _history(r: Rig, target: int) -> PaperSaved:
    scope = r.settings.scope
    latest = r.repo.latest(scope)
    while latest is None or latest.revision < target:
        latest = await _market(r)
    return latest


async def _filled(r: Rig) -> None:
    p = r.settings.profiles[0]
    req = order(p)
    await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
    r.inputs.publish()
    await r.venue.refresh()


def test_delta_round_trip_is_exact_and_never_changes_its_base() -> None:
    old: JsonObject = {
        "a": 1,
        "b": [1, 2, {"c": "x"}],
        "d": {"e": None, "f": [True]},
        "g": [1, 2, 3],
        "h": {"k": 1},
    }
    new: JsonObject = {
        "a": True,
        "b": [1, 5, {"c": "y"}, [7]],
        "d": {"e": "z", "f": [True]},
        "g": [1],
        "h": {"other": 1},
    }
    frozen = json.dumps(old, sort_keys=True)
    change = paper_delta.diff(old, new)
    assert paper_delta.apply(old, change) == new
    assert json.dumps(old, sort_keys=True) == frozen
    assert paper_delta.diff(old, old) == []
    # bool and int differ in canonical bytes: the delta must carry the change.
    assert paper_delta.apply({"a": 1}, paper_delta.diff({"a": 1}, {"a": True})) == {"a": True}


@pytest.mark.parametrize(
    "operations",
    [
        [],
        "S",
        [["X", ["a"], 1]],
        [["S", [], 1]],
        [["S", ["missing"], 1]],
        [["S", ["b", 9], 1]],
        [["S", ["b", True], 1]],
        [["S", ["a", 0], 1]],
        [["T", ["b"], 3]],
        [["T", ["a"], 0]],
        [["S", ["b"]]],
    ],
)
def test_malformed_delta_operations_are_refused(operations: JsonValue) -> None:
    with pytest.raises(AuditIntegrityError, match="PAPER_DELTA_OPERATION_REFUSED"):
        paper_delta.apply({"a": 1, "b": [1, 2, 3]}, operations)


def test_work_per_call_stays_bounded_as_history_grows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = Work(monkeypatch)

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            samples: list[dict[str, dict[str, int]]] = []
            for target in (24, 96):
                latest = await _history(r, target)
                _, _, checkpoints = _sizes(r)
                marks = [*checkpoints, latest.revision + 1]
                gap = max(b - a for a, b in pairwise(marks))
                mid = r.repo.batches(scope, after=0, limit=256)[latest.revision - 4]
                sample = {
                    "latest": work.measure(lambda: r.repo.latest(scope)),
                    "genesis": work.measure(lambda: r.repo.operation(scope, "GENESIS")),
                }
                recent = work.measure(partial(r.repo.operation, scope, mid.transition.operation_id))
                batch = work.measure(
                    partial(r.repo.batches, scope, after=mid.sequence - 1, limit=3)
                )
                assert recent.get("decoded") == 1
                assert batch.get("decoded") == 3
                assert recent.get("payloads", 0) <= gap
                assert batch.get("payloads", 0) <= gap + 2
                assert not set(recent) - {"decoded", "payloads"}
                assert not set(batch) - {"decoded", "payloads"}
                work.counts.clear()
                await _market(r)
                sample["commit"] = {k: v for k, v in work.counts.items() if v}
                samples.append(sample)
            # A read with nothing new verifies nothing again and replays nothing.
            assert samples[0]["latest"] == {}
            assert samples[0]["genesis"] == {}
            # One commit: its own audit row and outbox event, verified once. The one decode is
            # commit()'s normalization of its input; replaying the new row would be a second.
            assert samples[0]["commit"] == {"audit_rows": 1, "events": 1, "decoded": 1}
            assert samples[0] == samples[1]

    asyncio.run(scenario())


def test_storage_is_delta_rows_plus_amortized_checkpoints(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            await _filled(r)
            await _history(r, 40)
            early, early_checkpoints, _ = _sizes(r)
            await _history(r, 160)
            deltas, checkpoints, revisions = _sizes(r)
            assert revisions[0] == 1
            assert len(checkpoints) >= 3
            assert len(deltas) > 2 * len(checkpoints)
            # A delta row does not grow with history and is far smaller than a checkpoint.
            assert max(deltas) <= max(early) + 64
            assert sorted(deltas)[len(deltas) // 2] * 4 < sorted(checkpoints)[len(checkpoints) // 2]
            # Each checkpoint is paid for by deltas at least as large as it (less one delta).
            assert sum(deltas) >= sum(checkpoints[:-1]) - (len(checkpoints) - 1) * max(deltas)
            # Linear storage: the bytes per revision do not grow with history.
            early_total = sum(early) + sum(early_checkpoints)
            early_rate = early_total / (len(early) + len(early_checkpoints))
            rate = (sum(deltas) + sum(checkpoints)) / (len(deltas) + len(checkpoints))
            assert rate <= early_rate * 1.25

    asyncio.run(scenario())


def test_restart_replays_delta_and_checkpoint_rows_exactly(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            await _history(r, 70)
            p = r.settings.profiles[0]
            second = order(p, serial=2, price="99")
            await r.venue.submit_order(
                DispatchToken(second.dispatch_key), second, deadline_ns=DEADLINE
            )
            await _history(r, 90)
            latest = r.repo.latest(scope)
            history = r.repo.batches(scope, after=0, limit=256)
            assert latest is not None
            assert history[-1] == latest
            assert [row.revision for row in history] == list(range(1, latest.revision + 1))
            r.restart()
            assert r.repo.latest(scope) == latest
            replayed = r.repo.batches(scope, after=0, limit=256)
            assert replayed == history
            assert [encode_transition(row.transition) for row in replayed] == [
                encode_transition(row.transition) for row in history
            ]
            assert r.venue._state == latest.transition.state
            # The restarted venue continues the same chain.
            assert (await _market(r)).revision == latest.revision + 1

    asyncio.run(scenario())


def test_rows_written_as_complete_transitions_stay_readable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = PaperRepository.__dict__["_storage"]

    def complete(
        chain: object, obj: JsonObject, raw: bytes, digest: str
    ) -> tuple[dict[str, JsonValue], object]:
        del chain
        stored = paper_repo._Stored(obj, raw, digest, checkpoint=True, size=len(raw))
        return {"transition": obj}, stored

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            monkeypatch.setattr(PaperRepository, "_storage", staticmethod(complete))
            await _filled(r)
            await _history(r, 6)
            monkeypatch.setattr(PaperRepository, "_storage", original)
            await _history(r, 30)
            rows = _rows(r)
            legacy = {"scope", "revision", "transition", "effects", PAPER_MONEY_CODEC_FIELD}
            assert all(set(row) == legacy for row in rows[:6])
            assert all(row.get("storage") == "PAPER_TRANSITION_DELTA_V1" for row in rows[6:])
            assert any(row.get("delta") is not None for row in rows[6:])
            latest = r.repo.latest(scope)
            history = r.repo.batches(scope, after=0, limit=256)
            r.restart()
            assert r.repo.latest(scope) == latest
            assert r.repo.batches(scope, after=0, limit=256) == history

    asyncio.run(scenario())


def test_a_delta_that_does_not_reproduce_its_digest_is_refused_on_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = PaperRepository.__dict__["_storage"]

    def forged(
        chain: object, obj: JsonObject, raw: bytes, digest: str
    ) -> tuple[dict[str, JsonValue], object]:
        body, stored = original.__func__(chain, obj, raw, digest)
        return {**body, "transition_sha256": "0" * 64}, stored

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            await _filled(r)
            await _history(r, 8)
            monkeypatch.setattr(PaperRepository, "_storage", staticmethod(forged))
            await _market(r)
            monkeypatch.setattr(PaperRepository, "_storage", original)
            with pytest.raises(AuditIntegrityError, match="PAPER_TRANSITION_DIGEST_CHANGED"):
                r.restart()

    asyncio.run(scenario())


def test_any_foreign_write_returns_to_full_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = Work(monkeypatch)

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            latest = await _history(r, 20)
            assert work.measure(lambda: r.repo.latest(scope)) == {}
            context = AuditContext("SYSTEM", "paper.delta.foreign", RiskBook.PAPER)
            r.owner.call(lambda writer: AuditLog(writer, r.clock).append("FOREIGN", {}, context))
            full = work.measure(lambda: r.repo.latest(scope))
            assert full["decoded"] == latest.revision
            assert full["events"] >= latest.revision
            assert full["audit_rows"] > latest.revision
            assert full["mirror_rows"] >= 2
            assert work.measure(lambda: r.repo.latest(scope)) == {}

    asyncio.run(scenario())


def test_a_refresh_that_changes_nothing_commits_nothing(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            first = await r.venue.refresh()
            rows = len(_rows(r))
            r.clock.advance_ns(1_000_000)
            assert await r.venue.refresh() == first
            assert len(_rows(r)) == rows
            assert r.repo.latest(scope) == first
            later = await _market(r)
            assert later.revision == first.revision + 1
            assert later.transition.state.wire_counter == first.transition.state.wire_counter + 1

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["dropped", "malformed"])
def test_a_delta_that_would_not_reproduce_its_transition_is_written_as_a_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    original = paper_delta.diff
    used: list[int] = []

    def wrong(old: JsonObject, new: JsonObject) -> list[JsonValue]:
        change = original(old, new)
        used.append(len(change))
        if fault == "dropped":
            return change[:-1]
        return [*change[:-1], ["S", ["no_such_transition_field"], 1]]

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            await _history(r, 8)
            # Right after a checkpoint, so the correct change would be written as a delta.
            for _ in range(256):
                if _rows(r)[-1]["checkpoint"] is not None:
                    break
                await _market(r)
            assert _rows(r)[-1]["checkpoint"] is not None
            monkeypatch.setattr(paper_delta, "diff", wrong)
            bad = await _market(r)
            monkeypatch.setattr(paper_delta, "diff", original)
            # The faulty diff really ran, on a change of more than one operation.
            assert len(used) == 1
            assert used[0] >= 2
            row = _rows(r)[bad.revision - 1]
            assert row["revision"] == bad.revision
            assert row["delta"] is None
            assert row["checkpoint"] is not None
            assert r.repo.latest(scope) == bad
            latest = bad
            for _ in range(3):
                latest = await _market(r)
            assert latest.revision == bad.revision + 3
            assert any(later.get("delta") is not None for later in _rows(r)[bad.revision :])
            history = r.repo.batches(scope, after=0, limit=256)
            assert history[bad.revision - 1] == bad
            assert history[-1] == latest
            r.restart()
            assert r.repo.latest(scope) == latest
            assert r.repo.batches(scope, after=0, limit=256) == history

    asyncio.run(scenario())


def test_a_checkpoint_that_would_not_reproduce_its_transition_is_refused() -> None:
    raw = b'{"a": 1}'
    with pytest.raises(AuditIntegrityError, match="PAPER_TRANSITION_NOT_REPRODUCIBLE"):
        PaperRepository._storage(None, {"a": 1}, raw, sha256(raw).hexdigest())


def test_a_commit_whose_bytes_no_reader_can_rebuild_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pending = PaperRepository.__dict__["_commit_pending"]
    encode = encode_transition
    inside: list[bool] = []

    def commit_pending(self: PaperRepository, *args: Any) -> Any:
        inside.append(True)
        try:
            return pending(self, *args)
        finally:
            inside.pop()

    def noncanonical(value: PaperTransition) -> bytes:
        raw = encode(value)
        # Inside the commit only: commit() itself must still normalize its input.
        return raw.replace(b",", b", ", 1) if inside else raw

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            before = await _history(r, 8)
            rows = len(_rows(r))
            monkeypatch.setattr(PaperRepository, "_commit_pending", commit_pending)
            monkeypatch.setattr(paper_repo, "encode_transition", noncanonical)
            with pytest.raises(AuditIntegrityError, match="PAPER_TRANSITION_NOT_REPRODUCIBLE"):
                await _market(r)
            monkeypatch.setattr(paper_repo, "encode_transition", encode)
            monkeypatch.setattr(PaperRepository, "_commit_pending", pending)
            assert len(_rows(r)) == rows
            assert r.repo.latest(scope) == before
            r.restart()
            assert r.repo.latest(scope) == before
            assert (await _market(r)).revision == before.revision + 1

    asyncio.run(scenario())


def test_a_transition_that_loses_a_committed_fill_is_refused(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            latest = await _market(r)
            assert latest.transition.fills
            genesis = r.repo.operation(scope, "GENESIS")
            assert genesis is not None
            assert not genesis.transition.fills
            # A valid transition whose engine state and fills no longer hold the committed fill.
            lost = latest.transition.model_copy(
                update={
                    "format_version": genesis.transition.format_version,
                    "operation_id": "E15-LOST-COMMITTED-FILL",
                    "expected_revision": latest.revision,
                    "utc_ns": latest.transition.utc_ns + 1,
                    "state": genesis.transition.state,
                    "orders": (),
                    "fills": (),
                    "events": (),
                }
            )
            saved = await r.repo.commit(lost)
            assert saved.revision == latest.revision + 1
            assert not saved.transition.fills
            with pytest.raises(AuditIntegrityError, match="PAPER_FILL_MIRROR_SET_CHANGED"):
                r.repo.latest(scope)
            with pytest.raises(AuditIntegrityError, match="PAPER_FILL_MIRROR_SET_CHANGED"):
                r.restart()

    asyncio.run(scenario())


def test_a_financial_scope_transition_without_its_publication_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def suppressed(writer: WriterConnection, saved: PaperSaved, cut: object) -> Any:
        del writer, saved, cut
        return "E15-SUPPRESSED-PUBLICATION", {}

    async def scenario() -> None:
        with financial_rig(tmp_path / "financial") as f:
            scope = f.r.settings.scope
            await open_position(f)
            financial = f.r.repo.financial
            assert financial is not None
            rows = len(_rows(f.r))
            unpublished = "PAPER_FINANCIAL_NATIVE_HISTORY_NOT_FULLY_PUBLISHED"
            with monkeypatch.context() as patch:
                patch.setattr(financial, "publish_pending", suppressed)
                # The venue's own read right after the commit is the first to refuse.
                with pytest.raises(AuditIntegrityError, match=unpublished):
                    await _market(f.r)
            assert len(_rows(f.r)) == rows + 1
            with pytest.raises(AuditIntegrityError, match=unpublished):
                f.r.repo.latest(scope)
            with pytest.raises(AuditIntegrityError, match=unpublished):
                f.restart()

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["unknown", "repeated"])
def test_a_financial_publication_must_name_one_unpublished_native_transition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / fault) as f:
            scope = f.r.settings.scope
            await open_position(f)
            financial = f.r.repo.financial
            assert financial is not None
            original = financial.publish_pending

            def publish(writer: WriterConnection, saved: PaperSaved, cut: Any) -> Any:
                if fault == "unknown":
                    other = saved.model_copy(update={"audit_sequence": saved.audit_sequence + 1000})
                    return original(writer, other, cut)
                first = original(writer, saved, cut)
                original(writer, saved, cut)
                return first

            rows = len(_rows(f.r))
            missing = "PAPER_FINANCIAL_NATIVE_TRANSITION_MISSING"
            with monkeypatch.context() as patch:
                patch.setattr(financial, "publish_pending", publish)
                # The venue's own read right after the commit is the first to refuse.
                with pytest.raises(AuditIntegrityError, match=missing):
                    await _market(f.r)
            assert len(_rows(f.r)) == rows + 1
            with pytest.raises(AuditIntegrityError, match=missing):
                f.r.repo.latest(scope)
            with pytest.raises(AuditIntegrityError, match=missing):
                f.restart()

    asyncio.run(scenario())


def test_an_acknowledge_after_a_foreign_write_keeps_full_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = Work(monkeypatch)

    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            await _filled(r)
            latest = await _history(r, 12)
            assert work.measure(lambda: r.repo.latest(scope)) == {}
            context = AuditContext("SYSTEM", "paper.delta.foreign", RiskBook.PAPER)
            r.owner.call(lambda writer: AuditLog(writer, r.clock).append("FOREIGN", {}, context))
            assert r.repo.cursor(scope) is None
            await r.repo.acknowledge(scope, sequence=1, expected_revision=None)
            assert r.repo.cursor(scope) == (1, 1)
            # Only an already trusted replay stays trusted through an acknowledgement.
            full = work.measure(lambda: r.repo.latest(scope))
            assert full["decoded"] == latest.revision
            assert full["audit_rows"] > latest.revision
            assert work.measure(lambda: r.repo.latest(scope)) == {}
            # An acknowledgement on a trusted replay stays incremental.
            await r.repo.acknowledge(scope, sequence=2, expected_revision=1)
            incremental = work.measure(lambda: r.repo.latest(scope))
            assert not set(incremental) - {"audit_rows"}

    asyncio.run(scenario())
