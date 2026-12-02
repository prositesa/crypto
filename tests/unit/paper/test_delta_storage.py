"""PR #41 review: delta transitions, verified checkpoints and bounded work per call.

Every PAPER transition used to audit the complete PaperState, and every read re-verified
the whole chain and replayed every transition. These tests count the actual work of each
call (audit rows hashed, outbox events read, transitions decoded, payloads and mirror rows
loaded) and prove it does not grow with history, while restart rebuilds exactly the same
state from delta, checkpoint and older complete rows.
"""

import asyncio
import json
import threading
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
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
from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog
from trader.store.connection import (
    Params,
    ReaderConnection,
    Row,
    WriterConnection,
    WriteResult,
)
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

Statement = tuple[str, str, tuple[object, ...], int]
"""(native prefix step or "", whitespace-normalized SQL, bound values or (), rows or -1)."""


class Work:
    """Counts the actual verification and replay work done inside the repository.

    Besides ``counts`` it keeps a causal account, kept apart so every exact work set below
    is unchanged: which verifier hashed each audit row (``authored``, the native audit
    prefix's next-row authentication inside ``append_pending``, or ``replay``, the
    repository's own chain verification) and which row; how often each native prefix step
    ran; every statement issued on the writer, on any table, labelled with the prefix step
    that issued it ("" outside the prefix; a query keeps its bound values and the rows it
    returned, a write keeps neither); and how many statements ran on a reader connection.
    The wrappers never raise: the product swallows an error inside a prefix step and would
    silently disable it.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.counts: Counter[str] = Counter()
        self.verified: list[tuple[str, int]] = []
        self.prefix_calls: Counter[str] = Counter()
        self.statements: list[Statement] = []
        self.reader_statements = 0
        self._prefix_step: dict[int, str] = {}
        decode, load, events = decode_transition, load_row, read_events
        body, payload = audit_db._body, audit_db.AuditLog.payload

        def prefix_step(
            name: str, step: Callable[[audit_db.NativeAuditPrefix], object]
        ) -> Callable[[audit_db.NativeAuditPrefix], object]:
            def counted_step(prefix: audit_db.NativeAuditPrefix) -> object:
                ident = threading.get_ident()
                self.prefix_calls[name] += 1
                self._prefix_step[ident] = name
                try:
                    return step(prefix)
                finally:
                    self._prefix_step.pop(ident, None)

            return counted_step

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
            origin = self._prefix_step.get(threading.get_ident(), "replay")
            seq = row.get("seq")
            self.verified.append((origin, seq if type(seq) is int else -1))
            return body(row)

        def counted_payload(log: AuditLog, sequence: int) -> Any:
            self.counts["payloads"] += 1
            return payload(log, sequence)

        monkeypatch.setattr(paper_repo, "decode_transition", counted_decode)
        monkeypatch.setattr(paper_repo, "load_row", counted_load)
        monkeypatch.setattr(paper_repo, "read_events", counted_events)
        monkeypatch.setattr(audit_db, "_body", counted_body)
        monkeypatch.setattr(audit_db.AuditLog, "payload", counted_payload)
        for name in ("authored", "publish", "observe"):
            step = getattr(audit_db.NativeAuditPrefix, name)
            monkeypatch.setattr(audit_db.NativeAuditPrefix, name, prefix_step(name, step))
        self._count_statements(monkeypatch)

    def _record(self, sql: str, values: tuple[object, ...], rows: int) -> None:
        step = self._prefix_step.get(threading.get_ident(), "")
        self.statements.append((step, " ".join(sql.split()), values, rows))

    def _count_statements(self, monkeypatch: pytest.MonkeyPatch) -> None:
        query, execute = WriterConnection.query, WriterConnection.execute
        executemany, reader_query = WriterConnection.executemany, ReaderConnection.query

        def counted_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
            rows = query(writer, sql, params)
            values = tuple(params.values()) if isinstance(params, Mapping) else tuple(params)
            self._record(sql, values, len(rows))
            return rows

        def counted_execute(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
            result = execute(writer, sql, params)
            self._record(sql, (), -1)
            return result

        def counted_executemany(
            writer: WriterConnection, sql: str, seq_of_params: Sequence[Params]
        ) -> int:
            result = executemany(writer, sql, seq_of_params)
            self._record(sql, (), -1)
            return result

        def counted_reader_query(
            reader: ReaderConnection, sql: str, params: Params = ()
        ) -> list[Row]:
            self.reader_statements += 1
            return reader_query(reader, sql, params)

        monkeypatch.setattr(WriterConnection, "query", counted_query)
        monkeypatch.setattr(WriterConnection, "execute", counted_execute)
        monkeypatch.setattr(WriterConnection, "executemany", counted_executemany)
        monkeypatch.setattr(ReaderConnection, "query", counted_reader_query)

    def clear(self) -> None:
        self.counts.clear()
        self.verified.clear()
        self.prefix_calls.clear()
        self.statements.clear()
        self.reader_statements = 0

    def measure(self, call: Callable[[], object]) -> dict[str, int]:
        self.clear()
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


Sample = dict[str, dict[str, int]]


def _prefix_controls(r: Rig) -> dict[str, object]:
    """The native prefix's owned controls and published head, read on its own writer thread."""
    prefix = r.owner._audit_prefix

    def read(writer: WriterConnection) -> dict[str, object]:
        version = writer.query("PRAGMA data_version")
        return {
            "owns_writer": prefix.owns_writer(writer),
            "observer_owned": writer.audit_observer_owned,
            "schema_epoch_unchanged": writer.audit_schema_epoch == prefix._epoch,
            "data_version_unchanged": version == [(prefix._version,)],
            "available": prefix._available,
            "published": prefix._committed,
            "head": AuditLog(writer, r.clock).head(),
        }

    return r.owner.call(read)


def _commit_causes(r: Rig, work: Work, new: int, *, native_prefix: bool) -> int:
    """Causal account of one commit's audit work, whatever the history size.

    One append, so authored() runs once; the commit is three owned writer jobs (the venue's
    read, the commit, its install read), so publish() runs three times. With the prefix on,
    authored() rechecks data_version and authenticates exactly the commit's own new row (one
    point read of all its columns, chained to the prior head); each publish() rechecks
    data_version and reads only the hash columns of its candidate head, so a rolled-back
    row is never published. The replay then verifies the new row once, as it always did.
    With the prefix off, no step issues a statement and only the replay hashes. The owned
    controls hold in both arms, so the arms differ only in the prefix's availability; with
    it on, the authenticated row is the head it published for reader snapshots.

    Every writer statement on audit_log is pinned too, with its bound values relative to
    the new row and the rows it returned, so no other audit read (a scan, an aggregate, an
    extra point read) hides in the commit: the product's own ten are the same in both arms
    and the prefix adds only its four, each in its place. No reader connection runs a
    statement. Returns how many writer statements, on any table, ran outside the prefix.
    """
    statements, readers = list(work.statements), work.reader_statements
    fields, old, batch = audit_db._FIELDS, new - 1, audit_db.BATCH
    one_row = "SELECT " + fields + " FROM audit_log WHERE seq=?"  # noqa: S608 - the prefix's fixed statement
    after = "SELECT " + fields + " FROM audit_log WHERE seq>? ORDER BY seq LIMIT ?"  # noqa: S608 - the replay's fixed statement
    marks = ",".join("?" * (fields.count(",") + 1))
    insert = "INSERT INTO audit_log(" + fields + ") VALUES(" + marks + ")"
    cached = "SELECT row_hash FROM audit_log WHERE seq=?"
    tip = "SELECT seq,row_hash FROM audit_log ORDER BY seq DESC LIMIT 1"
    event = "SELECT payload_json FROM audit_log WHERE seq=?"
    anchor = "SELECT row_hash,prev_hash FROM audit_log WHERE seq=?"
    version = "PRAGMA data_version"
    # A job's sync: the cached verified head is unchanged and nothing follows it yet.
    sync: list[Statement] = [("", cached, (old,), 1), ("", after, (old, batch), 0)]
    audit: list[Statement] = [
        *sync,  # job 1, the venue's read
        ("publish", anchor, (old,), 1),
        *sync,  # job 2, the commit
        ("", tip, (), 1),
        ("", insert, (), -1),
        ("authored", one_row, (new,), 1),
        ("publish", anchor, (new,), 1),
        ("", cached, (old,), 1),  # job 3, the install read: the replay of the new row
        ("", after, (old, batch), 1),
        ("", after, (new, batch), 0),
        ("", event, (new,), 1),  # its outbox event's binding to that row
        ("publish", anchor, (new,), 1),
    ]
    assert [s for s in statements if "audit_log" in s[1].lower()] == [
        s for s in audit if native_prefix or not s[0]
    ]
    assert readers == 0
    prefix = [s for s in statements if s[0]]
    assert work.prefix_calls == {"authored": 1, "publish": 3}
    if native_prefix:
        assert work.verified == [("authored", new), ("replay", new)]
        assert prefix == [
            ("publish", version, (), 1),
            ("publish", anchor, (new - 1,), 1),
            ("authored", version, (), 1),
            ("authored", one_row, (new,), 1),
            ("publish", version, (), 1),
            ("publish", anchor, (new,), 1),
            ("publish", version, (), 1),
            ("publish", anchor, (new,), 1),
        ]
    else:
        assert work.verified == [("replay", new)]
        assert prefix == []
    controls = _prefix_controls(r)
    head = controls.pop("head")
    assert isinstance(head, AuditHead)
    assert head.sequence == new
    published = controls.pop("published")
    assert controls == {
        "owns_writer": True,
        "observer_owned": True,
        "schema_epoch_unchanged": True,
        "data_version_unchanged": True,
        "available": native_prefix,
    }
    if native_prefix:
        assert published == head
    return len(statements) - len(prefix)


def test_work_per_call_stays_bounded_as_history_grows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = Work(monkeypatch)

    async def scenario(*, native_prefix: bool) -> tuple[list[Sample], list[Sample], list[int]]:
        with rig(tmp_path / ("prefix-on" if native_prefix else "prefix-off")) as r:
            scope = r.settings.scope
            if not native_prefix:
                # The product's own off switch: what every failed owned control calls.
                r.owner._audit_prefix.invalidate()
            await _filled(r)

            def read_twice(writer: WriterConnection, target: PaperSaved) -> None:
                r.repo._sync(writer, r.repo._scopes(scope))
                chain = r.repo._chains[paper_repo._scope(scope)]
                first = r.repo._saved_at(writer, chain, target.revision - 1)
                again = r.repo._saved_at(writer, chain, target.revision - 1)
                assert first == again == target

            samples: list[Sample] = []
            reads: list[Sample] = []
            writes: list[int] = []
            for target in (24, 96):
                latest = await _history(r, target)
                _, _, checkpoints = _sizes(r)
                marks = [*checkpoints, latest.revision + 1]
                gap = max(b - a for a, b in pairwise(marks))
                mid = r.repo.batches(scope, after=0, limit=256)[latest.revision - 4]
                # One owned job still reads/proves both physical prefixes, but
                # decodes the same immutable historical target only once.
                repeated = work.measure(
                    partial(
                        r.owner.call,
                        paper_repo._in_job_scope(partial(read_twice, target=mid)),
                    )
                )
                assert repeated["decoded"] == 1
                assert repeated["payloads"] >= 2
                sample = {
                    "latest": work.measure(lambda: r.repo.latest(scope)),
                    "genesis": work.measure(lambda: r.repo.operation(scope, "GENESIS")),
                }
                recent = work.measure(partial(r.repo.operation, scope, mid.transition.operation_id))
                batch = work.measure(
                    partial(r.repo.batches, scope, after=mid.sequence - 1, limit=3)
                )
                reads.append({"recent": recent, "batch": batch})
                assert recent.get("decoded") == 1
                assert batch.get("decoded") == 3
                assert recent.get("payloads", 0) <= gap
                assert batch.get("payloads", 0) <= gap + 2
                assert not set(recent) - {"decoded", "payloads"}
                assert not set(batch) - {"decoded", "payloads"}
                work.clear()
                saved = await _market(r)
                sample["commit"] = {k: v for k, v in work.counts.items() if v}
                writes.append(
                    _commit_causes(r, work, saved.audit_sequence, native_prefix=native_prefix)
                )
                samples.append(sample)
            return samples, reads, writes

    on, on_reads, on_writes = asyncio.run(scenario(native_prefix=True))
    off, off_reads, off_writes = asyncio.run(scenario(native_prefix=False))
    # Writer statements on any table outside the prefix steps: as many at 96 revisions as
    # at 24, and the same number with the prefix on or off.
    assert on_writes[0] == on_writes[1]
    assert on_writes == off_writes
    for samples in (on, off):
        # A read with nothing new verifies nothing again and replays nothing.
        assert samples[0]["latest"] == {}
        assert samples[0]["genesis"] == {}
        # The work per call does not grow with history.
        assert samples[0] == samples[1]
    # One commit: its own audit row and outbox event, verified once by the replay.
    # Its typed transition is encoded at the Writer boundary, not decoded into an own copy.
    assert off[0]["commit"] == {"audit_rows": 1, "events": 1}
    # The native prefix adds exactly one hash of that same new row, its next-row
    # authentication (accounted above), and changes no other counted work of any call.
    assert on[0]["commit"] == {"audit_rows": 2, "events": 1}
    assert {k: v for k, v in on[0].items() if k != "commit"} == {
        k: v for k, v in off[0].items() if k != "commit"
    }
    assert on_reads == off_reads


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
        # Break only the actual Writer encoding: its stored bytes must remain reproducible.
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
