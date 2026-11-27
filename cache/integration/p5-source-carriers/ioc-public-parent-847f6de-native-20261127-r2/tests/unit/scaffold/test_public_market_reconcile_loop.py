"""Real Linux files and durable SQLite scheduler transitions, no provider traffic."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import fcntl
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
from scripts import public_market_reconcile as reconcile

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

STAMP = 1_704_067_200_000
DAY = "2024-01-01"
SYMBOLS = ("BTCUSDT", "ETHUSDT", *(f"TEST{i}USDT" for i in range(48)))
NIGHT = STAMP + 100 * reconcile.DAY_MS + 21 * 3_600_000


def _live(
    symbol: str = "BTCUSDT",
    aggregate: int = 1,
    trade: int = STAMP,
    receive: int | None = None,
    **fields: object,
) -> dict[str, Any]:
    return {
        "ts": trade + 1 if receive is None else receive,
        "data": {
            "stream": symbol.lower() + "@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": symbol,
                "a": aggregate,
                "p": "100.25",
                "q": "0.01",
                "f": aggregate,
                "l": aggregate,
                "T": trade,
                "E": trade + 1,
                "m": True,
                **fields,
            },
        },
    }


def _chunk(
    config: reconcile.LoopConfig,
    rows: list[dict[str, Any]],
    *,
    receive_day: str = DAY,
    sealed: bool = False,
    members: bool = False,
) -> Path:
    plain = b"".join(reconcile.canonical(row) + b"\n" for row in rows)
    folder = config.live_root / "trades" / "binance" / receive_day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (
        "sealed.jsonl.gz" if sealed else hashlib.sha256(plain).hexdigest() + ".jsonl.gz"
    )
    packed = (
        b"".join(gzip.compress(reconcile.canonical(row) + b"\n", mtime=0) for row in rows)
        if members
        else gzip.compress(plain, mtime=0)
    )
    path.write_bytes(packed)
    return path


def _archive(
    config: reconcile.LoopConfig,
    *,
    symbol: str = "BTCUSDT",
    day: str = DAY,
    count: int = 1,
    etag: str = '"v1"',
    monthly: bool = False,
) -> reconcile.Archive:
    period = "monthly" if monthly else "daily"
    date = day[:7] if monthly else day
    name = f"{symbol}-aggTrades-{date}.zip"
    key = f"data/futures/um/{period}/aggTrades/{symbol}/{name}"
    path = config.archive_root / key
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = (dt.date.fromisoformat(day) - dt.date(1970, 1, 1)).days * reconcile.DAY_MS
    body = "".join(f"{a},100.2500,0.0100,{a},{a},{stamp},true\n" for a in range(1, count + 1))
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr(name.removesuffix(".zip") + ".csv", body)
    row = reconcile.Archive(key, path.stat().st_size, "2024-02-01T00:00:00Z", etag)
    _mark(path, row)
    return row


def _mark(path: Path, row: reconcile.Archive) -> None:
    before = reconcile.fingerprint(path)
    barrier = reconcile.verification_barrier(path, before, reconcile.continue_job)
    path.with_name(path.name + ".public-history.ok.json").write_bytes(
        reconcile.canonical(
            {
                "owner": reconcile.HISTORY_OWNER,
                "archive": row.identity(),
                "stat": before,
                "verified_after_ctime_ns": barrier,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    )


def _setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[reconcile.LoopConfig, list[reconcile.Archive], list[int]]:
    monkeypatch.setattr(reconcile, "capacity", lambda *_args: None)
    config = reconcile.LoopConfig(
        tmp_path / "live", tmp_path / "archive", tmp_path / "out", SYMBOLS
    )
    return config, [], [NIGHT]


def test_one_live_decode_serves_all_symbols_and_unchanged_restart_reads_no_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.extend([_archive(config), _archive(config, symbol="ETHUSDT")])
    path = _chunk(config, [_live(), _live("ETHUSDT")])
    decoded: list[Path] = []
    parsed: list[bytes] = []
    original_decode, original_record = reconcile.Scheduler._decode, reconcile.live_record

    def decode(
        self: reconcile.Scheduler, source: Path, before: list[int], scratch: sqlite3.Connection
    ) -> Any:
        decoded.append(source)
        return original_decode(self, source, before, scratch)

    def record(body: bytes) -> Any:
        parsed.append(body)
        return original_record(body)

    monkeypatch.setattr(reconcile.Scheduler, "_decode", decode)
    monkeypatch.setattr(reconcile, "live_record", record)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        assert first["status"] == "OK"
        assert first["job_counts"] == {"MATCHED": 2}
        assert len(first["processed"]) == 2
        assert decoded == [path]
        assert len(parsed) == 2
        assert worker.poll()["processed"] == []
        assert decoded == [path]
        assert len(parsed) == 2
        tables = {
            row[0] for row in worker.db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "records" not in tables  # No permanent per-trade duplicate store.
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["job_counts"] == {"MATCHED": 2}
        assert decoded == [path]
        assert len(parsed) == 2
    assert not list(config.output_root.rglob(".poll-*"))


def test_late_input_arbitrary_receive_day_and_new_business_day_requeue_actual_groups(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.extend([_archive(config, count=2), _archive(config, day="2024-01-02")])
    original = _chunk(config, [_live()])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        assert first["job_counts"] == {"FILLED": 1}
        late = _chunk(
            config,
            [
                _live(aggregate=2, receive=STAMP + 90 * reconcile.DAY_MS),
                _live(trade=STAMP + reconcile.DAY_MS, receive=STAMP + 90 * reconcile.DAY_MS),
            ],
            receive_day="2024-03-31",
        )
        second = worker.poll()
        assert second["changed_files"] == 1
        assert second["job_counts"] == {"MATCHED": 2}
        assert {(row["symbol"], row["day"]) for row in second["processed"]} == {
            ("BTCUSDT", DAY),
            ("BTCUSDT", "2024-01-02"),
        }
        assert worker.poll()["processed"] == []
        assert late.exists()
        assert original.exists()
        receipt = json.loads(Path(second["processed"][0]["receipt"]).read_bytes())
        assert receipt["live_scope"] == "symbol_business_day_projection"
        assert receipt["scope"] == "explicit_input_snapshot"
        assert receipt["counts"]["receive_day_crossover"] == 1


def test_recorder_compaction_replaces_file_snapshot_without_duplicate_or_lost_trades(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config, count=2))
    rows = [_live(), _live(aggregate=2)]
    chunks = [_chunk(config, [row]) for row in rows]
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
        sealed = _chunk(config, rows, sealed=True, members=True)
        for path in chunks:
            path.unlink()  # Simulates the existing recorder's approved verified retirement.
        compacted = worker.poll()
        assert compacted["job_counts"] == {"MATCHED": 1}
        assert compacted["indexed_files"] == 1
        assert compacted["changed_files"] == 1
        receipt = json.loads(Path(compacted["processed"][0]["receipt"]).read_bytes())
        assert [row["path"] for row in receipt["live_files"]] == [str(sealed)]
        assert receipt["counts"]["matched"] == 2
        assert worker.poll()["processed"] == []


def test_archive_version_and_foreign_change_recheck_then_cache_visible_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    _chunk(config, [_live()])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
        archives[0] = dataclasses.replace(archives[0], etag='"v2"')
        path = config.archive_root / archives[0].key
        _mark(path, archives[0])
        revised = worker.poll()
        assert len(revised["processed"]) == 1
        assert revised["job_counts"] == {"MATCHED": 1}
        original = path.read_bytes()
        expected = hashlib.sha256(original).hexdigest()
        path.write_bytes(original.replace(b"100.2500", b"100.2600"))
        calls: list[str] = []

        def checksum(row: reconcile.Archive) -> str:
            calls.append(row.key)
            return expected

        monkeypatch.setattr(reconcile, "official_checksum", checksum)
        changed = worker.poll()
        assert changed["status"] == "ATTENTION"
        assert changed["job_counts"] == {"REFUSED": 1}
        assert "official archive SHA" in changed["attention"][0]["error"]
        assert worker.poll()["attention"] == changed["attention"]
        assert calls == [archives[0].key]
        assert path.read_bytes() != original


def test_mismatch_remains_visible_and_cached_until_actual_live_inputs_change(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    _chunk(config, [_live(p="100.26")])
    calls: list[reconcile.Request] = []
    original = reconcile.reconcile_day

    def counted(request: reconcile.Request) -> dict[str, Any]:
        calls.append(request)
        return original(request)

    monkeypatch.setattr(reconcile, "reconcile_day", counted)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        result = worker.poll()
        assert result["status"] == "ATTENTION"
        assert result["job_counts"] == {"MISMATCH": 1}
        cached = worker.poll()
        assert cached["attention"] == result["attention"]
        assert len(calls) == 1
        _chunk(config, [_live()], receive_day="2024-04-01")
        assert worker.poll()["job_counts"] == {"MISMATCH": 1}
        assert len(calls) == 2


def test_unobserved_history_and_undated_artifacts_never_create_historical_fills(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    archives.append(
        reconcile.Archive(
            "data/futures/um/monthly/aggTrades/BTCUSDT/part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
            500,
            "date",
            '"export"',
        )
    )
    archives.append(
        reconcile.Archive(
            "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2024-01-unsort.zip",
            500,
            "date",
            '"export"',
        )
    )
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        result = worker.poll()
        assert result["job_counts"] == {}
        assert result["unpartitioned_archives"] == 2
        assert not list(config.output_root.rglob("missing-*.jsonl.gz"))
        _chunk(config, [_live("ETHUSDT")])
        assert worker.poll()["job_counts"] == {"WAITING_ARCHIVE": 1}
        assert not list(config.output_root.rglob("missing-*.jsonl.gz"))
        archives.append(
            reconcile.Archive(
                "data/futures/um/monthly/aggTrades/BTCUSDT/mystery.zip", 500, "date", '"unknown"'
            )
        )
        refused = worker.poll()
        assert refused["status"] == "REFUSED"
        assert "cannot supply coverage" in refused["error"]


def test_night_pause_checkpoint_interrupt_and_restart_preserve_incremental_progress(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    path = _chunk(config, [_live()])
    clock[0] -= 12 * 3_600_000
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["status"] == "PAUSED"
        assert worker.db.execute("SELECT count(*) FROM files").fetchone()[0] == 0
    clock[0] = NIGHT
    calls = 0

    def stop_after_index() -> None:
        nonlocal calls
        calls += 1
        if calls == 6:
            raise reconcile.PausedError("bounded shutdown checkpoint")

    with contextlib.closing(
        reconcile.Scheduler(
            config, archives=lambda: archives, clock=lambda: clock[0], check=stop_after_index
        )
    ) as worker:
        assert worker.poll()["status"] == "PAUSED"
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
        assert worker.poll()["processed"] == []
    assert path.exists()
    assert not list(config.output_root.rglob(".poll-*"))


def test_corrupt_live_source_is_cached_refused_and_repaired_on_actual_stat_change(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    path = _chunk(config, [_live()], sealed=True)
    good = path.read_bytes()
    bad = bytearray(good)
    bad[-8] ^= 1
    path.write_bytes(bad)
    parsed: list[Path] = []
    original = reconcile.Scheduler._decode

    def counted(
        self: reconcile.Scheduler, source: Path, before: list[int], scratch: sqlite3.Connection
    ) -> Any:
        parsed.append(source)
        return original(self, source, before, scratch)

    monkeypatch.setattr(reconcile.Scheduler, "_decode", counted)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["status"] == "REFUSED"
        assert worker.poll()["status"] == "REFUSED"
        assert parsed == [path]
        assert not list(config.output_root.rglob("receipt-*.json"))
        assert not list(config.output_root.rglob("missing-*.jsonl.gz"))
        path.write_bytes(good)
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
        assert parsed == [path, path]


def test_live_chunk_whose_content_differs_from_its_digest_name_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    path = _chunk(config, [_live()])
    path.rename(path.with_name("0" * 64 + ".jsonl.gz"))
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        refused = worker.poll()
        assert refused["status"] == "REFUSED"
        assert "chunk digest differs" in refused["error"]
    assert not list(config.output_root.rglob("receipt-*.json"))


def test_open_and_unsealed_receive_days_are_not_indexed_and_day_waits_for_next_receive_day(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    day, today = "2024-04-08", reconcile.utc_day(NIGHT)
    trade = STAMP + 98 * reconcile.DAY_MS
    assert (reconcile.utc_day(trade), today) == (day, "2024-04-10")
    archives.append(_archive(config, day=day, count=2))
    closed = _chunk(config, [_live(trade=trade)], receive_day=day)
    late = [_live(aggregate=2, trade=trade, receive=trade + reconcile.DAY_MS)]
    unsealed = _chunk(config, late, receive_day="2024-04-09")
    current = _chunk(config, [_live(aggregate=3, trade=NIGHT)], receive_day=today)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        waiting = worker.poll()
        assert waiting["status"] == "OK"
        assert (waiting["indexed_files"], waiting["changed_files"]) == (1, 1)
        assert waiting["processed"] == []
        assert waiting["job_counts"] == {}
        unsealed.unlink()  # The recorder's seal replaces the closed day's chunks.
        sealed = _chunk(config, late, receive_day="2024-04-09", sealed=True, members=True)
        reconciled = worker.poll()
        assert (reconciled["indexed_files"], reconciled["changed_files"]) == (2, 1)
        assert reconciled["job_counts"] == {"MATCHED": 1}
        receipt = json.loads(Path(reconciled["processed"][0]["receipt"]).read_bytes())
        assert [row["path"] for row in receipt["live_files"]] == [str(closed), str(sealed)]
        assert receipt["counts"]["matched"] == 2
        indexed = worker.db.execute("SELECT count(*) FROM files WHERE path=?", (str(current),))
        assert indexed.fetchone()[0] == 0
        assert worker.poll()["processed"] == []


def test_standalone_isolated_loop_loads_actual_adjacent_history_without_core_imports(
    tmp_path: Path,
) -> None:
    installed = tmp_path / "installed"
    installed.mkdir()
    script = Path(reconcile.__file__)
    shutil.copyfile(script, installed / script.name)
    shutil.copyfile(
        script.with_name("public_market_history.py"), installed / "public_market_history.py"
    )
    inventory = tmp_path / "inventory.json"
    inventory.write_bytes(reconcile.canonical({"schema": 1, "symbols": SYMBOLS}))
    rows: list[object] = []
    plan = tmp_path / "plan.json"
    plan.write_bytes(
        reconcile.canonical(
            {
                "owner": reconcile.HISTORY_OWNER,
                "inventory_sha256": hashlib.sha256(inventory.read_bytes()).hexdigest(),
                "rows": rows,
                "rows_sha256": hashlib.sha256(reconcile.canonical(rows)).hexdigest(),
                "selected_files": 0,
                "selected_bytes": 0,
            }
        )
    )
    bootstrap = """import importlib.util,sys
spec=importlib.util.spec_from_file_location('installed_reconcile',sys.argv[1])
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
module.capacity=lambda *args: None
code=module.main(sys.argv[2:])
assert not any(name.startswith(('trader','pydantic')) for name in sys.modules)
raise SystemExit(code)
"""
    result = run_owned(
        [
            sys.executable,
            "-I",
            "-c",
            bootstrap,
            str(installed / script.name),
            "loop",
            "--poll-once",
            "--live-root",
            str(tmp_path / "live"),
            "--archive-root",
            str(tmp_path / "archive"),
            "--output-root",
            str(tmp_path / "out"),
            "--inventory",
            str(inventory),
            "--history-plan",
            str(plan),
        ],
        encoding="utf-8",
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] in {"OK", "PAUSED"}
    assert report["scope"] == "observed_live_business_days"
    assert report["job_counts"] == {}


def test_actual_scheduler_writer_lock_and_capacity_pause_preserve_the_first_owner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    path = _chunk(config, [_live()])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        with pytest.raises(BlockingIOError):
            reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])

        def floor(*_args: object) -> None:
            raise reconcile.RefusedError("disk free-space floor reached")

        monkeypatch.setattr(reconcile, "capacity", floor)
        paused = worker.poll()
        assert paused["status"] == "PAUSED"
        assert "floor" in paused["status_publication_error"]
        assert worker.db.execute("SELECT count(*) FROM files").fetchone()[0] == 0
        monkeypatch.setattr(reconcile, "capacity", lambda *_args: None)
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
    assert path.exists()


def test_bounded_job_budget_resumes_remaining_groups_without_repeating_done_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    config = dataclasses.replace(config, max_jobs=1)
    archives.extend([_archive(config), _archive(config, symbol="ETHUSDT")])
    _chunk(config, [_live(), _live("ETHUSDT")])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        assert len(first["processed"]) == 1
        assert first["job_counts"] == {"MATCHED": 1}
        second = worker.poll()
        assert len(second["processed"]) == 1
        assert second["job_counts"] == {"MATCHED": 2}
        assert first["processed"][0]["symbol"] != second["processed"][0]["symbol"]
        assert worker.poll()["processed"] == []


def test_held_day_lock_retries_identical_inputs_after_the_real_owner_releases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    _chunk(config, [_live()])
    folder = config.output_root / "reconciliation" / "binance" / "BTCUSDT" / DAY
    folder.mkdir(parents=True)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        with (folder / ".lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            held = worker.poll()
            assert held["job_counts"] == {"RETRY_PENDING": 1}
            assert "already owned" in held["attention"][0]["error"]
        recovered = worker.poll()
        assert recovered["job_counts"] == {"MATCHED": 1}
        assert len(recovered["processed"]) == 1
        assert worker.poll()["processed"] == []


def test_late_publication_floor_pause_recovers_without_input_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual_capacity = reconcile.capacity
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    _chunk(config, [_live()])
    low = False
    triggered = False

    def usage(_path: object) -> Any:
        return shutil._ntuple_diskusage(1000 * 10**9, 200 * 10**9, 1 if low else 800 * 10**9)

    monkeypatch.setattr(shutil, "disk_usage", usage)
    monkeypatch.setattr(reconcile, "capacity", actual_capacity)
    original = reconcile.publish

    def publication(path: Path, body: bytes, **kwargs: Any) -> None:
        nonlocal low, triggered
        if path.parent.name == reconcile.CACHE_POLICY and not triggered:
            low, triggered = True, True
        original(path, body, **kwargs)

    monkeypatch.setattr(reconcile, "publish", publication)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        paused = worker.poll()
        assert triggered
        assert paused["job_counts"] == {"RETRY_PENDING": 1}
        assert "floor" in paused["attention"][0]["error"]
        low = False
        recovered = worker.poll()
        assert recovered["job_counts"] == {"MATCHED": 1}
        assert worker.poll()["processed"] == []


def test_legacy_index_jobs_and_source_marks_upgrade_once_with_old_bytes_preserved(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    row = _archive(config)
    archives.append(row)
    path = config.archive_root / row.key
    live = _chunk(config, [_live()])
    history_mark = path.with_name(path.name + ".public-history.ok.json")
    value = json.loads(history_mark.read_bytes())
    value.pop("verified_after_ctime_ns")
    history_mark.write_bytes(reconcile.canonical(value))
    key = hashlib.sha256(
        reconcile.canonical({"archive": row.identity(), "stat": reconcile.fingerprint(path)})
    ).hexdigest()
    legacy_mark = config.output_root / "reconciliation" / "sources" / f"{key}.json"
    legacy_mark.parent.mkdir(parents=True)
    legacy_mark.write_bytes(reconcile.canonical({**value, "owner": reconcile.OWNER}))
    legacy_index = legacy_mark.parent.parent / "index.sqlite"
    with contextlib.closing(sqlite3.connect(legacy_index)) as old:
        old.execute("CREATE TABLE meta(owner TEXT NOT NULL)")
        old.execute("INSERT INTO meta VALUES(?)", (reconcile.OWNER,))
        old.execute("CREATE TABLE files(path TEXT PRIMARY KEY,stat TEXT,sha TEXT,error TEXT)")
        old.execute(
            "INSERT INTO files VALUES(?,?,?,?)",
            (
                str(live),
                reconcile.canonical(reconcile.fingerprint(live)).decode(),
                hashlib.sha256(live.read_bytes()).hexdigest(),
                "",
            ),
        )
        old.execute(
            "CREATE TABLE jobs(symbol TEXT,day TEXT,input TEXT,status TEXT,receipt TEXT,"
            "error TEXT,PRIMARY KEY(symbol,day))"
        )
        old.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?)",
            ("BTCUSDT", DAY, "legacy-input", "MATCHED", "legacy-receipt", ""),
        )
        old.commit()
    preserved = {item: item.read_bytes() for item in (legacy_mark, legacy_index, history_mark)}
    calls = []

    def checksum(archive: reconcile.Archive) -> str:
        calls.append(archive.key)
        digest: str = value["sha256"]
        return digest

    monkeypatch.setattr(reconcile, "official_checksum", checksum)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
        assert calls == [row.key]
        assert worker.poll()["processed"] == []
        assert calls == [row.key]
        proof = json.loads(
            reconcile.source_mark_path(
                config.output_root, row, reconcile.fingerprint(path)
            ).read_bytes()
        )
        assert proof["verified_after_ctime_ns"] > proof["stat"][-1]
    assert {item: item.read_bytes() for item in preserved} == preserved


def test_live_index_seal_rechecks_same_size_restored_mtime_physical_rewrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    path = _chunk(config, [_live()], sealed=True)
    good = gzip.compress(reconcile.canonical(_live()) + b"\n", compresslevel=0, mtime=0)
    changed = gzip.compress(
        reconcile.canonical(_live(p="100.26")) + b"\n", compresslevel=0, mtime=0
    )
    assert len(good) == len(changed)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        for _ in range(8):
            path.write_bytes(good)
            assert worker.poll()["job_counts"] == {"MATCHED": 1}
            before = path.stat()
            path.write_bytes(changed)
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
            result = worker.poll()
            assert result["changed_files"] == 1
            assert result["job_counts"] == {"MISMATCH": 1}
            assert path.stat().st_ctime_ns > before.st_ctime_ns
