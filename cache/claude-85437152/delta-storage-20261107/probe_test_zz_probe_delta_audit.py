"""TEMPORARY PROBE, never committed: every audit_log statement and every _body of one PAPER
commit, by origin, at several history sizes, native prefix on and off (and before be0d82ef9).

Output: one line per sample, prefixed PROBE_JSON, on stdout (run with -s).
"""

import asyncio
import json
import re
import sys
import threading
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from tests.unit.paper import rig
from tests.unit.paper.test_delta_storage import Work, _filled, _history, _market, _sizes
from trader.store import audit_db
from trader.store.connection import ReaderConnection, WriterConnection

MARK = "PROBE_JSON "
HAS_PREFIX = hasattr(audit_db, "NativeAuditPrefix")
TARGETS = (8, 24, 48, 96, 160)


def _origin(depth: int) -> list[str]:
    out: list[str] = []
    frame = sys._getframe(depth)
    while frame is not None and len(out) < 5:
        name = frame.f_code.co_filename.replace("\\", "/")
        if "/src/trader/" in name and not name.endswith("/store/connection.py"):
            out.append(name.split("/src/trader/")[1] + ":" + frame.f_code.co_qualname)
        frame = frame.f_back
    return out


def _shape(sql: str) -> str:
    text = re.sub(r"\s+", " ", sql).strip()
    return text.replace(audit_db._FIELDS, "<ALL21>")


class Probe:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.on = False
        self.statements: list[dict[str, Any]] = []
        self.bodies: list[dict[str, Any]] = []
        self.native: list[dict[str, Any]] = []
        self.readers_opened = 0
        self.all_writer = 0
        self.all_reader = 0
        wq, we, wm = WriterConnection.query, WriterConnection.execute, WriterConnection.executemany
        rq, ro = ReaderConnection.query, ReaderConnection.__dict__["open"]
        body = audit_db._body
        probe = self

        def record(kind: str, sql: str, params: Any, rows: Any) -> None:
            if not probe.on:
                return
            if kind == "W":
                probe.all_writer += 1
            else:
                probe.all_reader += 1
            if "audit_log" not in sql.lower():
                return
            entry: dict[str, Any] = {
                "conn": kind,
                "sql": _shape(sql),
                "params": list(params) if isinstance(params, (list, tuple)) else repr(params),
                "thread": threading.current_thread().name,
                "origin": _origin(3),
            }
            if isinstance(rows, list):
                entry["rows"] = len(rows)
                if rows and "<ALL21>" in entry["sql"]:
                    entry["seqs"] = [row[0] for row in rows]
            probe.statements.append(entry)

        def query(self: WriterConnection, sql: str, params: Any = ()) -> Any:
            result = wq(self, sql, params)
            record("W", sql, params, result)
            return result

        def execute(self: WriterConnection, sql: str, params: Any = ()) -> Any:
            result = we(self, sql, params)
            record("W", sql, params, None)
            return result

        def executemany(self: WriterConnection, sql: str, seq: Any) -> Any:
            result = wm(self, sql, seq)
            record("W", sql, "many", None)
            return result

        def rquery(self: ReaderConnection, sql: str, params: Any = ()) -> Any:
            result = rq(self, sql, params)
            record("R", sql, params, result)
            return result

        def ropen(cls: type[ReaderConnection], *args: Any, **kwargs: Any) -> Any:
            if probe.on:
                probe.readers_opened += 1
            return ro.__func__(cls, *args, **kwargs)

        def counted_body(row: dict[str, object]) -> Any:
            if probe.on:
                caller = sys._getframe(2)
                probe.bodies.append(
                    {
                        "seq": row.get("seq"),
                        "action": row.get("action"),
                        "caller": caller.f_code.co_qualname,
                        "origin": _origin(2),
                    }
                )
            return body(row)

        monkeypatch.setattr(WriterConnection, "query", query)
        monkeypatch.setattr(WriterConnection, "execute", execute)
        monkeypatch.setattr(WriterConnection, "executemany", executemany)
        monkeypatch.setattr(ReaderConnection, "query", rquery)
        monkeypatch.setattr(ReaderConnection, "open", classmethod(ropen))
        monkeypatch.setattr(audit_db, "_body", counted_body)

    def trace(self, sql: str) -> None:
        if self.on and "audit_log" in sql.lower():
            self.native.append(
                {"sql": _shape(sql), "thread": threading.current_thread().name}
            )

    def reset(self) -> None:
        self.statements, self.bodies, self.native = [], [], []
        self.readers_opened = self.all_writer = self.all_reader = 0


def _prefix_state(r: Any) -> dict[str, Any] | None:
    if not HAS_PREFIX:
        return None
    prefix = r.owner._audit_prefix

    def read(writer: WriterConnection) -> dict[str, Any]:
        verified = audit_db._VERIFIED_HEADS.get(writer)
        return {
            "available": prefix._available,
            "committed_seq": prefix._committed.sequence,
            "authored_seq": prefix._authored.sequence,
            "verified_head_seq": None if verified is None else verified.sequence,
            "owns_writer": prefix.owns_writer(writer),
            "observer_owned": writer.audit_observer_owned,
            "schema_epoch": writer.audit_schema_epoch,
        }

    return r.owner.call(read)


@pytest.mark.parametrize("mode", ["on", "off"] if HAS_PREFIX else ["before"])
def test_probe_audit_reads_per_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    work = Work(monkeypatch)  # the test's own counters, wrapping the probe's _body
    probe = Probe(monkeypatch)
    # Work patched _body first; re-wrap so both count: probe outermost.
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            scope = r.settings.scope
            r.owner.call(lambda w: w._connection().set_trace_callback(probe.trace))
            if mode == "off":
                r.owner._audit_prefix.invalidate()
            await _filled(r)
            for target in TARGETS:
                latest = await _history(r, target)
                _, _, checkpoints = _sizes(r)
                mid = r.repo.batches(scope, after=0, limit=256)[latest.revision - 4]
                pre = {
                    "latest": work.measure(lambda: r.repo.latest(scope)),
                    "genesis": work.measure(lambda: r.repo.operation(scope, "GENESIS")),
                    "recent": work.measure(
                        partial(r.repo.operation, scope, mid.transition.operation_id)
                    ),
                    "batch": work.measure(
                        partial(r.repo.batches, scope, after=mid.sequence - 1, limit=3)
                    ),
                }
                before_state = _prefix_state(r)
                head_before = r.owner.call(
                    lambda w: w.query("SELECT max(seq) FROM audit_log")[0][0]
                )
                work.counts.clear()
                probe.reset()
                probe.on = True
                saved = await _market(r)
                probe.on = False
                commit = {k: v for k, v in work.counts.items() if v}
                after_state = _prefix_state(r)
                head_after = r.owner.call(
                    lambda w: w.query("SELECT max(seq) FROM audit_log")[0][0]
                )
                print(
                    MARK
                    + json.dumps(
                        {
                            "mode": mode,
                            "target": target,
                            "revision": saved.revision,
                            "audit_rows_total_before": head_before,
                            "audit_rows_total_after": head_after,
                            "new_audit_seq": saved.audit_sequence,
                            "checkpoints": len(checkpoints),
                            "pre": pre,
                            "commit_work": commit,
                            "bodies": probe.bodies,
                            "audit_statements": probe.statements,
                            "native_trace_audit": probe.native,
                            "writer_statements_all": probe.all_writer,
                            "reader_statements_all": probe.all_reader,
                            "readers_opened": probe.readers_opened,
                            "prefix_before": before_state,
                            "prefix_after": after_state,
                        },
                        default=str,
                    ),
                    flush=True,
                )
            r.owner.call(lambda w: w._connection().set_trace_callback(None))

    asyncio.run(scenario())
