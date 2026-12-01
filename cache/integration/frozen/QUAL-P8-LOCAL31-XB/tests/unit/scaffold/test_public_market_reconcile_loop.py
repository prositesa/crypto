"""Real Linux files and durable SQLite scheduler transitions, no provider traffic.

HISTORY-DESIGN 5 and 6.2, LIVE-DESIGN 9.1: any number of live symbols with coverage from plan
format 2 (the plan symbols it does not block), unplanned and blocked groups counted per day and
never jobs, an owner-v1 mark accepted, an unsealed source RETRY without a write under the root,
WAITING_HISTORY_DISK publishes nothing, and the installed file runs alone from its config.
"""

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
from scripts import public_market_history as history
from scripts import public_market_reconcile as reconcile

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.scaffold.test_history_guard import make_disk
from tests.unit.scaffold.test_public_market_history import _plan, _seal_receipt

STAMP = 1_704_067_200_000
DAY = "2024-01-01"
# The measured width of Binance live 'measure' (LIVE-DESIGN 9.1): 563 symbols, not the pinned 50.
LIVE_SYMBOLS = ("BTCUSDT", "ETHUSDT", *(f"T{index:03d}USDT" for index in range(561)))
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
    config = reconcile.LoopConfig(tmp_path / "live", tmp_path / "archive", tmp_path / "out")
    return config, [], [NIGHT]


def _daily_key(symbol: str) -> str:
    return f"data/futures/um/daily/aggTrades/{symbol}/{symbol}-aggTrades-{DAY}.zip"


def _awaiting(config: reconcile.LoopConfig, symbol: str) -> reconcile.Archive:
    """A downloaded daily archive whose sealed mark names its previous version: its job is
    RETRY_PENDING "awaiting owner verification", decodes nothing and takes no job slot."""
    row = reconcile.Archive(_daily_key(symbol), 3, "2024-02-01T00:00:00Z", '"v2"')
    path = config.archive_root / row.key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"zip")
    previous = dataclasses.replace(row, etag='"v1"')
    path.with_name(path.name + ".public-history.ok.json").write_bytes(
        reconcile.canonical(
            {"owner": reconcile.HISTORY_OWNER, "archive": previous.identity(), "sha256": "0" * 64}
        )
    )
    return row


def _counted(days: dict[str, int], *, older_days: int = 0, older: int = 0) -> dict[str, Any]:
    """The report of one uncovered reason: total groups, newest days, older days folded."""
    return {"total": sum(days.values()) + older, "days": days, "older_days": older_days}


def _verified(config: reconcile.LoopConfig, symbol: str) -> reconcile.Archive:
    """A downloaded daily archive whose owner mark names its exact version (the reconcile of
    these jobs is stubbed: the bytes are never read)."""
    row = reconcile.Archive(_daily_key(symbol), 3, "2024-02-01T00:00:00Z", '"v1"')
    path = config.archive_root / row.key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"zip")
    path.with_name(path.name + ".public-history.ok.json").write_bytes(
        reconcile.canonical(
            {"owner": reconcile.HISTORY_OWNER, "archive": row.identity(), "sha256": "0" * 64}
        )
    )
    return row


def _write_plan(
    config: reconcile.LoopConfig, rows: list[reconcile.Archive], blocked: set[str]
) -> Path:
    """The format-2 plan of these rows, assembled by public_market_history, at its real path."""
    path = config.archive_root.joinpath(*reconcile.PLAN_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    reason = "unresolved ZIP coverage: 1 noncanonical ZIP(s)"
    plan = _plan(
        [history.Archive(**row.identity()) for row in rows],
        blocked=dict.fromkeys(blocked, reason),
    )
    path.write_bytes(history.canonical(plan))
    return path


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


def test_archive_version_change_rechecks_and_a_foreign_change_awaits_owner_verification(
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
        path.write_bytes(original.replace(b"100.2500", b"100.2600"))
        hashed: list[Path] = []
        file_sha = reconcile.file_sha

        def observed(source: Path, check: Any = reconcile.continue_job) -> str:
            hashed.append(source)
            return file_sha(source, check)

        monkeypatch.setattr(reconcile, "file_sha", observed)
        before = sorted(item.name for item in path.parent.iterdir())
        changed = worker.poll()
        assert changed["status"] == "ATTENTION"
        assert changed["job_counts"] == {"RETRY_PENDING": 1}
        assert "awaiting owner verification" in changed["attention"][0]["error"]
        assert worker.poll()["attention"] == changed["attention"]
        assert path not in hashed
        assert sorted(item.name for item in path.parent.iterdir()) == before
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
        unplanned = worker.poll()
        # No plan row for ETHUSDT: counted for its day, no job and no WAITING_ARCHIVE.
        assert (unplanned["job_counts"], unplanned["unplanned"]) == ({}, _counted({DAY: 1}))
        assert unplanned["status"] == "OK"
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


BOOTSTRAP = """import importlib.util,sys
spec=importlib.util.spec_from_file_location('installed_reconcile',sys.argv[1])
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
module.capacity=lambda *args: None
code=module.main(sys.argv[2:])
assert not any(name.startswith(('trader','pydantic','public_market')) for name in sys.modules)
raise SystemExit(code)
"""


def _installed_run(tmp_path: Path, *arguments: str) -> tuple[int, list[dict[str, Any]], str]:
    installed = tmp_path / "installed"
    installed.mkdir(exist_ok=True)
    script = Path(reconcile.__file__)
    shutil.copyfile(script, installed / script.name)  # alone: no adjacent history tool
    result = run_owned(
        [sys.executable, "-I", "-c", BOOTSTRAP, str(installed / script.name), *arguments],
        encoding="utf-8",
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    lines = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    return result.returncode, lines, result.stderr


def test_standalone_installed_loop_runs_alone_from_its_config_and_waits_for_the_disk(
    tmp_path: Path,
) -> None:
    disk = make_disk(tmp_path)
    _seal_receipt(disk)
    plan = disk.root.joinpath(*reconcile.PLAN_PATH)
    plan.parent.mkdir(parents=True)
    plan.write_bytes(history.canonical(_plan([])))
    live = tmp_path / "live"
    arguments = (
        "loop",
        "--poll-once",
        "--config",
        str(disk.config),
        "--run-dir",
        str(disk.run),
        "--live-root",
        str(live),
    )
    code, reports, stderr = _installed_run(tmp_path, *arguments)
    assert code == 0, stderr
    assert reports[-1]["status"] in {"OK", "PAUSED"}
    assert reports[-1]["scope"] == "observed_live_business_days"
    assert reports[-1]["job_counts"] == {}
    assert (disk.run / reconcile.WORKER_LOCK).exists()
    progress = live / "progress" / "reconciliation.json"
    assert progress.exists()
    progress.unlink()
    (disk.mount / ".trader-history-disk").unlink()
    before = sorted(str(item.relative_to(disk.mount)) for item in disk.mount.rglob("*"))
    code, reports, stderr = _installed_run(tmp_path, *arguments)
    assert code == 0, stderr
    assert [report["status"] for report in reports] == ["WAITING_HISTORY_DISK"]
    assert reports[0]["error"].startswith("marker:")
    assert not progress.exists()
    assert sorted(str(item.relative_to(disk.mount)) for item in disk.mount.rglob("*")) == before


def test_check_is_read_only_and_loop_refuses_a_live_root_on_the_history_disk(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    disk = make_disk(tmp_path)
    assert reconcile.main(["check", "--config", str(disk.config)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["guard"].startswith("receipt:")
    assert report["root"] == str(disk.root)
    assert not disk.run.exists()
    inside = ["loop", "--config", str(disk.config), "--live-root", str(disk.root / "live")]
    assert reconcile.main(inside) == 2
    assert not (disk.root / "live").exists()
    disk.config.write_text("{}", encoding="utf-8")
    assert reconcile.main(["check", "--config", str(disk.config)]) == 2


def test_a_run_dir_other_than_the_configs_is_refused_for_check_and_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    disk = make_disk(tmp_path)
    started: list[Path] = []

    def loop(_args: object, _cfg: object, run_dir: Path) -> int:
        started.append(run_dir)
        return 0

    monkeypatch.setattr(reconcile, "loop_cli", loop)
    other, live = tmp_path / "elsewhere", tmp_path / "live"
    config = ["--config", str(disk.config)]
    # history_move reads only the config's run_dir: another one would hide this worker.
    assert reconcile.main(["check", *config, "--run-dir", str(other)]) == 2
    assert reconcile.main(["loop", *config, "--run-dir", str(other), "--live-root", str(live)]) == 2
    assert started == []
    assert capsys.readouterr().err.count("REFUSED: --run-dir") == 2
    assert not other.exists()
    assert not disk.run.exists()
    assert reconcile.main(["check", *config, "--run-dir", disk.cfg["run_dir"]]) == 0
    assert json.loads(capsys.readouterr().out)["run_dir"] == disk.cfg["run_dir"]
    assert reconcile.main(["loop", *config, "--live-root", str(live)]) == 0  # default: the config's
    assert started == [disk.run]


def test_waiting_history_disk_publishes_nothing_and_records_no_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    _chunk(config, [_live()])
    verdict = ["marker: /history/.trader-history-disk: missing"]
    with contextlib.closing(
        reconcile.Scheduler(
            config, archives=lambda: archives, clock=lambda: clock[0], disk=lambda: verdict[0]
        )
    ) as worker:
        waiting = worker.poll()
        assert waiting["status"] == "WAITING_HISTORY_DISK"
        assert waiting["error"] == verdict[0]
        assert not (config.output_root / "progress").exists()
        assert worker.db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
        assert worker.db.execute("SELECT count(*) FROM files").fetchone()[0] == 0
        verdict[0] = ""
        assert worker.poll()["job_counts"] == {"MATCHED": 1}


def test_a_missing_archive_counts_as_absent_only_while_the_guard_passes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    row = _archive(config)
    archives.append(row)
    _chunk(config, [_live()])
    (config.archive_root / row.key).unlink()  # the disk went away under the poll
    answers = ["", "root-missing: archive"]
    with contextlib.closing(
        reconcile.Scheduler(
            config,
            archives=lambda: archives,
            clock=lambda: clock[0],
            disk=lambda: answers.pop(0) if answers else "",
        )
    ) as worker:
        lost = worker.poll()
        assert lost["status"] == "WAITING_HISTORY_DISK"
        assert worker.db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
        assert not (config.output_root / "progress").exists()
        assert worker.poll()["job_counts"] == {"WAITING_ARCHIVE": 1}


def test_a_mark_of_another_archive_version_retries_that_job_and_the_others_still_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.extend([_archive(config), _archive(config, symbol="ETHUSDT")])
    _chunk(config, [_live(), _live("ETHUSDT")])
    archives[0] = dataclasses.replace(archives[0], etag='"v2"')  # re-published; its mark names v1
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        assert first["status"] == "ATTENTION"
        assert first["job_counts"] == {"MATCHED": 1, "RETRY_PENDING": 1}
        assert [row["symbol"] for row in first["attention"]] == ["BTCUSDT"]
        assert "awaiting owner verification" in first["attention"][0]["error"]
        _mark(config.archive_root / archives[0].key, archives[0])  # the owner re-seals v2
        assert worker.poll()["job_counts"] == {"MATCHED": 2}


def test_a_job_awaiting_owner_verification_decodes_nothing_and_takes_no_job_slot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    config = dataclasses.replace(config, max_jobs=1)
    archives.extend([_archive(config), _archive(config, symbol="ETHUSDT")])
    btc = _chunk(config, [_live()])
    _chunk(config, [_live("ETHUSDT")])
    archives[0] = dataclasses.replace(archives[0], etag='"v2"')  # re-published; its mark names v1
    decoded: list[Path] = []
    calls: list[str] = []
    decode, original = reconcile.Scheduler._decode, reconcile.reconcile_day

    def counted_decode(
        worker: reconcile.Scheduler, path: Path, before: list[int], scratch: sqlite3.Connection
    ) -> tuple[str, dict[tuple[str, str], int], int]:
        decoded.append(path)
        return decode(worker, path, before, scratch)

    def counted(request: reconcile.Request) -> dict[str, Any]:
        calls.append(request.symbol)
        return original(request)

    monkeypatch.setattr(reconcile.Scheduler, "_decode", counted_decode)
    monkeypatch.setattr(reconcile, "reconcile_day", counted)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        # BTCUSDT sorts first: its RETRY takes no slot of max_jobs=1, so ETHUSDT runs this poll.
        assert first["job_counts"] == {"MATCHED": 1, "RETRY_PENDING": 1}
        assert [row["symbol"] for row in first["processed"]] == ["ETHUSDT"]
        assert calls == ["ETHUSDT"]
        assert "awaiting owner verification" in first["attention"][0]["error"]
        assert btc in decoded  # a changed live file is decoded once, by the refresh
        decoded.clear()
        again = worker.poll()
        # Unchanged files: the waiting job decodes nothing and never reaches reconcile_day.
        assert decoded == []
        assert calls == ["ETHUSDT"]
        assert again["processed"] == []
        assert again["attention"] == first["attention"]
        assert again["job_counts"] == first["job_counts"]


def test_an_os_error_of_a_failing_disk_waits_and_with_the_guard_passing_is_reported(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    archives.append(_archive(config))
    _chunk(config, [_live()])

    def failing() -> list[reconcile.Archive]:
        raise OSError(5, "Input/output error")

    answers = ["", "fsid: /history is not the filesystem of the disk"]
    with contextlib.closing(
        reconcile.Scheduler(
            config,
            archives=failing,
            clock=lambda: clock[0],
            disk=lambda: answers.pop(0) if answers else "",
        )
    ) as worker:
        lost = worker.poll()
        assert lost["status"] == "WAITING_HISTORY_DISK"
        assert lost["error"].startswith("fsid:")
        assert not (config.output_root / "progress").exists()
        refused = worker.poll()
        assert refused["status"] == "REFUSED"
        assert "Input/output error" in refused["error"]
        assert (config.output_root / "progress" / "reconciliation.json").exists()


def test_an_unresolved_key_of_another_depth_never_refuses_the_catalogue() -> None:
    btc = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2024-01.zip",
        3,
        "2024-02-01T00:00:00Z",
        '"v1"',
    )
    deeper = {
        "key": "data/futures/um/monthly/aggTrades/SOLUSDT/export/part.zip",
        "size": 5,
        "modified": "date",
        "etag": '"x"',
        "classification": "unknown-zip",
        "disposition": "unresolved-coverage",
        "reason": "invalid USD-M archive key",
    }
    plan = _plan([btc], unresolved=[deeper], blocked={"SOLUSDT": "unresolved"})
    catalogue, blocked = reconcile.plan_catalogue(plan)
    assert [row.key for row in catalogue] == [btc.key]
    assert blocked == {"SOLUSDT"}


def test_the_plan_catalogue_is_format_2_and_holds_the_plan_symbols_it_does_not_block() -> None:
    body = b"zip"
    btc, eth, sol = (
        history.Archive(
            f"data/futures/um/monthly/aggTrades/{symbol}/{symbol}-aggTrades-2024-01.zip",
            len(body),
            "2024-02-01T00:00:00Z",
            '"v1"',
        )
        for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    )
    blocked_row = {
        "key": "data/futures/um/monthly/aggTrades/SOLUSDT/unexplained.zip",
        "size": 5,
        "modified": "date",
        "etag": '"x"',
        "classification": "unknown-zip",
        "disposition": "unresolved-coverage",
        "reason": "invalid archive date",
    }
    plan = _plan([btc, eth, sol], unresolved=[blocked_row], blocked={"SOLUSDT": "unresolved"})
    catalogue, blocked = reconcile.plan_catalogue(plan)
    # Every plan symbol the plan does not block, with no list of live symbols to filter by.
    assert {row.key for row in catalogue} == {btc.key, eth.key}
    assert next(row for row in catalogue if row.key == eth.key).identity() == eth.identity()
    assert blocked == {"SOLUSDT"}
    # A row of a symbol the plan does not name supplies no coverage.
    narrowed, _blocked = reconcile.plan_catalogue({**plan, "symbols": ["BTCUSDT", "SOLUSDT"]})
    assert [row.key for row in narrowed] == [btc.key]
    for symbols in (["BTCUSDT", "BTCUSDT"], ["btcusdt"], "BTCUSDT"):
        with pytest.raises(reconcile.RefusedError, match="unique valid names"):
            reconcile.plan_catalogue({**plan, "symbols": symbols})
    tampered = {**plan, "selected_bytes": plan["selected_bytes"] + 1}
    with pytest.raises(reconcile.RefusedError, match="totals differ"):
        reconcile.plan_catalogue(tampered)
    digest = {**plan, "rows_sha256": "0" * 64}
    with pytest.raises(reconcile.RefusedError, match="durable digest"):
        reconcile.plan_catalogue(digest)
    with pytest.raises(reconcile.PausedError, match="format-2"):
        reconcile.plan_catalogue({**plan, "owner": reconcile.HISTORY_OWNER})


def test_the_catalogue_reader_follows_the_plan_file_alone_and_names_its_blocked_symbols(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, _archives, _clock = _setup(tmp_path, monkeypatch)
    btc, eth = (_awaiting(config, symbol) for symbol in ("BTCUSDT", "ETHUSDT"))
    path = _write_plan(config, [btc, eth], {"ETHUSDT"})
    reads: list[Path] = []
    original = reconcile.read_plan

    def counted(source: Path) -> dict[str, Any]:
        reads.append(source)
        return original(source)

    monkeypatch.setattr(reconcile, "read_plan", counted)
    catalogue, blocked = reconcile.catalogue_reader(path)
    assert blocked() == frozenset()  # nothing read yet: blocked() itself reads no file
    assert catalogue() == [btc]
    assert blocked() == {"ETHUSDT"}
    assert catalogue() == [btc]
    assert reads == [path]  # an unchanged plan fingerprint is not read again
    _write_plan(config, [btc, eth], set())
    assert sorted(row.key for row in catalogue()) == sorted([btc.key, eth.key])
    assert blocked() == frozenset()
    assert reads == [path, path]


def test_the_job_budget_defaults_to_1000_whatever_the_symbols_and_stays_within_max_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    assert config.max_jobs == reconcile.DEFAULT_MAX_JOBS == 1000
    assert reconcile.MAX_FILES == 100_000  # the hard cap of one poll's jobs and live files
    for bad in (0, -1, reconcile.MAX_FILES + 1):
        with pytest.raises(reconcile.RefusedError, match="bounded scheduler"):
            reconcile.Scheduler(
                dataclasses.replace(config, max_jobs=bad), archives=list, clock=lambda: clock[0]
            )
    assert not config.output_root.exists()  # refused before any file is created
    symbols = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    archives.extend(_archive(config, symbol=symbol) for symbol in symbols)
    _chunk(config, [_live(symbol) for symbol in symbols])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.config.max_jobs == 1000
        assert worker.poll()["job_counts"] == {"MATCHED": 3}


def test_563_live_symbols_are_counted_unplanned_or_blocked_never_refused_and_planned_later(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, _archives, clock = _setup(tmp_path, monkeypatch)
    matched = ["BTCUSDT", "ETHUSDT"]
    awaiting = [f"T{index:03d}USDT" for index in range(60)]
    absent = "T060USDT"  # a plan row whose archive is not downloaded yet
    blocked = {f"T{index:03d}USDT" for index in range(61, 71)}
    rows = [
        *(_archive(config, symbol=symbol) for symbol in matched),
        *(_awaiting(config, symbol) for symbol in awaiting),
        reconcile.Archive(_daily_key(absent), 3, "2024-02-01T00:00:00Z", '"v1"'),
        # A blocked symbol's own plan row supplies no coverage either.
        reconcile.Archive(_daily_key("T061USDT"), 3, "2024-02-01T00:00:00Z", '"v1"'),
    ]
    catalogue, barred = reconcile.catalogue_reader(_write_plan(config, rows, blocked))
    _chunk(config, [_live(symbol) for symbol in LIVE_SYMBOLS])
    assert len(set(LIVE_SYMBOLS)) == 563
    with contextlib.closing(
        reconcile.Scheduler(config, archives=catalogue, blocked=barred, clock=lambda: clock[0])
    ) as worker:
        assert worker.config.max_jobs == 1000
        first = worker.poll()
        assert first["status"] == "ATTENTION", first["error"]
        # Jobs only for plan rows: unplanned and blocked groups are never WAITING_ARCHIVE.
        assert first["job_counts"] == {"MATCHED": 2, "RETRY_PENDING": 60, "WAITING_ARCHIVE": 1}
        assert first["unplanned"] == _counted({DAY: 563 - 2 - 60 - 1 - 10})
        assert first["blocked"] == _counted({DAY: 10})
        assert sorted(row["symbol"] for row in first["processed"]) == matched
        # The attention list keeps its own bound and names no uncovered group.
        assert [row["symbol"] for row in first["attention"]] == awaiting[: reconcile.REPORT_ROWS]
        progress = config.output_root / "progress" / "reconciliation.json"
        published = json.loads(progress.read_bytes())
        assert published["unplanned"] == _counted({DAY: 490})
        assert published["blocked"] == _counted({DAY: 10})
        # The plan lists three unplanned symbols, unblocks one and drops the absent row.
        listed = ["T061USDT", "T100USDT", "T101USDT", "T102USDT"]
        rows = [row for row in rows if row.key.split("/")[5] not in {absent, "T061USDT"}]
        rows.extend(_archive(config, symbol=symbol) for symbol in listed)
        blocked.discard("T061USDT")
        _write_plan(config, rows, blocked)
        second = worker.poll()
        assert sorted(row["symbol"] for row in second["processed"]) == listed
        # The absent row's WAITING_ARCHIVE job does not outlive its plan row.
        assert second["job_counts"] == {"MATCHED": 6, "RETRY_PENDING": 60}
        assert (second["unplanned"], second["blocked"]) == (
            _counted({DAY: 488}),
            _counted({DAY: 9}),
        )
        assert second["status"] == "ATTENTION"
        assert worker.poll()["processed"] == []
    clock[0] = NIGHT + 12 * 3_600_000  # 09:00 UTC: the restarted worker pauses at once
    with contextlib.closing(
        reconcile.Scheduler(config, archives=catalogue, blocked=barred, clock=lambda: clock[0])
    ) as worker:
        paused = worker.poll()
        assert paused["status"] == "PAUSED"
        # The counts are durable: a paused poll and a restart still publish them.
        assert (paused["unplanned"], paused["blocked"]) == (
            _counted({DAY: 488}),
            _counted({DAY: 9}),
        )
        assert paused["job_counts"] == second["job_counts"]
        assert json.loads(progress.read_bytes())["unplanned"] == _counted({DAY: 488})


def test_a_live_day_covered_only_by_its_monthly_row_is_a_job_reconciled_from_that_row(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, _archives, clock = _setup(tmp_path, monkeypatch)
    monthly = _archive(config, count=2, monthly=True)
    assert monthly.key.endswith("/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2024-01.zip")
    catalogue, blocked = reconcile.catalogue_reader(_write_plan(config, [monthly], set()))
    _chunk(config, [_live(), _live(aggregate=2)])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=catalogue, blocked=blocked, clock=lambda: clock[0])
    ) as worker:
        result = worker.poll()
        assert result["job_counts"] == {"MATCHED": 1}
        assert result["unplanned"] == _counted({})
        receipt = json.loads(Path(result["processed"][0]["receipt"]).read_bytes())
        assert receipt["archive"] == monthly.identity()
        assert receipt["matched_day_rows"] == 2


def test_the_monthly_row_replacing_a_months_daily_rows_rekeys_and_reconciles_the_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, _archives, clock = _setup(tmp_path, monkeypatch)
    daily = _archive(config)
    catalogue, blocked = reconcile.catalogue_reader(_write_plan(config, [daily], set()))
    _chunk(config, [_live()])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=catalogue, blocked=blocked, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        assert first["job_counts"] == {"MATCHED": 1}
        receipt = json.loads(Path(first["processed"][0]["receipt"]).read_bytes())
        assert receipt["archive"] == daily.identity()
        # Binance publishes the month: public_market_history selects the monthly ZIP, drops the
        # month's daily rows from the plan and deletes the verified daily ZIP and its mark.
        monthly = _archive(config, monthly=True)
        listed = [history.Archive(**row.identity()) for row in (daily, monthly)]
        selected = [reconcile.Archive(**row.identity()) for row in history.select_rows(listed)]
        assert selected == [monthly]
        path = config.archive_root / daily.key
        path.unlink()
        path.with_name(path.name + ".public-history.ok.json").unlink()
        _write_plan(config, selected, set())
        swapped = worker.poll()
        # The same job is re-keyed by its archive and reconciled again, never dropped as
        # unplanned.
        assert [(row["symbol"], row["day"]) for row in swapped["processed"]] == [("BTCUSDT", DAY)]
        assert swapped["job_counts"] == {"MATCHED": 1}
        assert swapped["unplanned"] == _counted({})
        receipt = json.loads(Path(swapped["processed"][0]["receipt"]).read_bytes())
        assert receipt["archive"] == monthly.identity()
        assert worker.poll()["processed"] == []


def test_a_job_row_left_beside_an_uncovered_group_by_an_older_release_is_deleted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    _chunk(config, [_live("ETHUSDT")])
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        assert worker.poll()["unplanned"] == _counted({DAY: 1})
    # A rollback to the previous release and a re-deploy over the same index: that release
    # wrote a WAITING_ARCHIVE job for the group and knows no uncovered table.
    index = config.output_root / "reconciliation" / f"index-{reconcile.CACHE_POLICY}.sqlite"
    with contextlib.closing(sqlite3.connect(index)) as old:
        old.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?)",
            ("ETHUSDT", DAY, "0" * 64, "WAITING_ARCHIVE", "", ""),
        )
        old.commit()
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        result = worker.poll()
        assert result["status"] == "OK"
        assert result["job_counts"] == {}
        assert result["unplanned"] == _counted({DAY: 1})
        assert worker.db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0


def test_a_multi_day_uncovered_backlog_reports_its_newest_days_and_totals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, _archives, clock = _setup(tmp_path, monkeypatch)
    width = reconcile.REPORT_ROWS + 2
    days = [reconcile.utc_day(STAMP + index * reconcile.DAY_MS) for index in range(width)]
    trades = [STAMP + index * reconcile.DAY_MS for index in range(width)]
    rows = [_live("AAAUSDT", trade=trade) for trade in trades]  # unplanned on every day
    rows += [_live("CCCUSDT", trade=trade) for trade in trades[-3:]]  # unplanned, newest 3
    rows += [_live("BBBUSDT", trade=trade) for trade in trades[:2]]  # blocked, oldest 2
    catalogue, blocked = reconcile.catalogue_reader(_write_plan(config, [], {"BBBUSDT"}))
    _chunk(config, rows)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=catalogue, blocked=blocked, clock=lambda: clock[0])
    ) as worker:
        report = worker.poll()
        assert (report["status"], report["job_counts"]) == ("OK", {})
        newest = {day: 2 if day in days[-3:] else 1 for day in days[2:]}
        assert len(newest) == reconcile.REPORT_ROWS == 50
        # Per day for the newest 50 days; the 2 older days stay in the total only.
        assert report["unplanned"] == _counted(newest, older_days=2, older=2)
        assert report["unplanned"]["total"] == width + 3
        assert report["blocked"] == _counted({days[0]: 1, days[1]: 1})
        # The index keeps every group.
        assert worker.db.execute("SELECT count(*) FROM uncovered").fetchone()[0] == width + 5


def test_a_group_moving_between_unplanned_and_blocked_counts_under_its_current_reason(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, _archives, clock = _setup(tmp_path, monkeypatch)
    catalogue, blocked = reconcile.catalogue_reader(_write_plan(config, [], set()))
    _chunk(config, [_live("ETHUSDT")])
    one, none = _counted({DAY: 1}), _counted({})
    with contextlib.closing(
        reconcile.Scheduler(config, archives=catalogue, blocked=blocked, clock=lambda: clock[0])
    ) as worker:
        first = worker.poll()
        assert (first["unplanned"], first["blocked"]) == (one, none)
        _write_plan(config, [], {"ETHUSDT"})  # the plan blocks it
        second = worker.poll()
        assert (second["unplanned"], second["blocked"]) == (none, one)
        _write_plan(config, [], set())  # and lists no row for it again
        third = worker.poll()
        assert (third["unplanned"], third["blocked"]) == (one, none)
        assert third["job_counts"] == {}


def test_the_report_lists_report_rows_processed_jobs_and_counts_the_rest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    symbols = [f"P{index:02d}USDT" for index in range(reconcile.REPORT_ROWS + 1)]
    archives.extend(_verified(config, symbol) for symbol in symbols)
    _chunk(config, [_live(symbol) for symbol in symbols])

    def reconciled(request: reconcile.Request) -> dict[str, Any]:
        return {"status": "MATCHED", "receipt": f"receipt-{request.symbol}"}

    monkeypatch.setattr(reconcile, "reconcile_day", reconciled)
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        report = worker.poll()
        assert report["job_counts"] == {"MATCHED": 51}
        assert [row["symbol"] for row in report["processed"]] == symbols[:50]
        assert report["processed_more"] == 1
        assert worker.poll()["processed_more"] == 0


def test_a_refused_poll_names_at_most_report_rows_live_file_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, archives, clock = _setup(tmp_path, monkeypatch)
    folder = config.live_root / "trades" / "binance" / DAY
    folder.mkdir(parents=True)
    corrupt = [folder / f"{index:064x}.jsonl.gz" for index in range(reconcile.REPORT_ROWS + 1)]
    for path in corrupt:
        path.write_bytes(b"not a gzip member")
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        refused = worker.poll()
        assert refused["status"] == "REFUSED"
        assert refused["error"].startswith("live input index refused")
        # Every error is cached; the refusal names the first REPORT_ROWS, not max_jobs (1000).
        errors = worker.db.execute("SELECT count(*) FROM files WHERE error!=''").fetchone()[0]
        assert errors == len(corrupt)
        named = [path for path in corrupt if str(path) in refused["error"]]
        assert named == corrupt[: reconcile.REPORT_ROWS]
    assert all(path.exists() for path in corrupt)


def test_the_loop_cli_refuses_an_inventory_and_runs_1000_jobs_a_poll_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    disk = make_disk(tmp_path)
    budgets: list[int] = []

    def loop(args: Any, _cfg: object, _run_dir: Path) -> int:
        budgets.append(args.max_jobs)
        return 0

    monkeypatch.setattr(reconcile, "loop_cli", loop)
    pinned = tmp_path / "market-symbols.json"
    pinned.write_bytes(reconcile.canonical({"symbols": ["BTCUSDT"]}))
    base = ["loop", "--config", str(disk.config), "--live-root", str(tmp_path / "live")]
    # The old start-script argv: refused by argparse (exit 2) before anything runs.
    with pytest.raises(SystemExit) as refused:
        reconcile.main([*base, "--inventory", str(pinned)])
    assert refused.value.code == 2
    assert "unrecognized arguments: --inventory" in capsys.readouterr().err
    for bad in ("0", str(reconcile.MAX_FILES + 1)):
        with pytest.raises(SystemExit) as bounded:
            reconcile.main([*base, "--max-jobs", bad])
        assert bounded.value.code == 2
    assert budgets == []
    assert not disk.run.exists()
    assert reconcile.main(base) == 0
    assert reconcile.main([*base, "--max-jobs", str(reconcile.MAX_FILES)]) == 0
    assert budgets == [1000, reconcile.MAX_FILES]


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


def test_legacy_unsealed_marks_wait_for_the_owner_and_old_bytes_stay_preserved(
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
        old.commit()
    preserved = {item: item.read_bytes() for item in (legacy_mark, legacy_index, history_mark)}
    source_mark = reconcile.source_mark_path(config.output_root, row, reconcile.fingerprint(path))
    with contextlib.closing(
        reconcile.Scheduler(config, archives=lambda: archives, clock=lambda: clock[0])
    ) as worker:
        waiting = worker.poll()
        assert waiting["job_counts"] == {"RETRY_PENDING": 1}
        assert "awaiting owner verification" in waiting["attention"][0]["error"]
        assert not source_mark.exists()
        assert {item: item.read_bytes() for item in preserved} == preserved
        _mark(path, row)  # public-history re-seals the moved file
        assert worker.poll()["job_counts"] == {"MATCHED": 1}
        assert worker.poll()["processed"] == []
        proof = json.loads(source_mark.read_bytes())
        assert proof["verified_after_ctime_ns"] > proof["stat"][-1]
    assert legacy_mark.read_bytes() == preserved[legacy_mark]
    assert legacy_index.read_bytes() == preserved[legacy_index]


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
