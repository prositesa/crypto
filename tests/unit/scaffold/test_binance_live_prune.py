"""Binance live receive-day prune: one failed section-10 check deletes nothing.

The sealed day is removed only after a verified archive covers every symbol-day.
A crash between the ledger and the unlink finishes on the next pass.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import NamedTuple

from scripts import public_market_reconcile as reconcile

DAY = "2024-01-01"
WHEN = int(dt.datetime(2024, 2, 15, 21, tzinfo=dt.UTC).timestamp() * 1000)
DIGEST = "ab" * 32


def _no_archives() -> list[reconcile.Archive]:
    return []


class World(NamedTuple):
    scheduler: reconcile.Scheduler
    sealed: Path
    catalogue: dict[tuple[str, str, str], reconcile.Archive]
    output: Path


def _world(tmp_path: Path, *, enabled: bool = True, day: str = DAY) -> World:
    live_root = tmp_path / "live"
    archive_root = tmp_path / "history"
    output = tmp_path / "out"
    sealed = live_root / "trades" / "binance" / day / "sealed.jsonl.gz"
    sealed.parent.mkdir(parents=True)
    sealed.write_bytes(b"sealed-day")
    key = f"data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-{day}.zip"
    archive = archive_root / key
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"official-zip")
    archive_stat = reconcile.fingerprint(archive)
    row = reconcile.Archive(key, archive_stat[2], "Wed, 01 Jan 2024 00:00:00 GMT", "etag")
    mark = {
        "owner": reconcile.HISTORY_OWNER,
        "archive": row.identity(),
        "sha256": DIGEST,
        "stat": archive_stat,
        "verified_after_ctime_ns": archive_stat[-1] + 1,
    }
    archive.with_name(archive.name + ".public-history.ok.json").write_bytes(
        json.dumps(mark).encode()
    )
    live_stat = reconcile.fingerprint(sealed)
    receipt = output / "reconciliation" / "binance" / "BTCUSDT" / day / "receipt-day.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_bytes(
        json.dumps(
            {"status": "MATCHED", "live_files": [{"path": str(sealed), "stat": live_stat}]}
        ).encode()
    )
    config = reconcile.LoopConfig(
        live_root,
        archive_root,
        output,
        prune=reconcile.PrunePolicy(enabled=enabled, min_age_days=7),
    )
    scheduler = reconcile.Scheduler(
        config, archives=_no_archives, clock=lambda: WHEN, disk=lambda: ""
    )
    scheduler.db.execute(
        "INSERT INTO files VALUES(?,?,?,?,?)",
        (str(sealed), reconcile.canonical(live_stat).decode(), DIGEST, "", live_stat[-1] + 1),
    )
    scheduler.db.execute("INSERT INTO members VALUES(?,?,?,?)", (str(sealed), "BTCUSDT", day, 1))
    scheduler.db.execute(
        "INSERT INTO jobs VALUES(?,?,?,?,?,?)",
        ("BTCUSDT", day, "job", "MATCHED", str(receipt), ""),
    )
    scheduler.db.commit()
    return World(scheduler, sealed, {("BTCUSDT", "daily", day): row}, output)


def test_each_failed_condition_keeps_the_live_day(tmp_path: Path) -> None:
    held = _world(tmp_path / "off", enabled=False)
    scheduler = held.scheduler
    assert scheduler._prune(held.catalogue) == 0
    assert held.sealed.is_file()
    scheduler.close()

    blocked = _world(tmp_path / "disk")
    scheduler = blocked.scheduler
    scheduler.disk = lambda: "root-missing"
    assert scheduler._prune(blocked.catalogue) == 0
    assert blocked.sealed.is_file()
    scheduler.close()

    young = _world(tmp_path / "young", day="2024-02-14")
    scheduler = young.scheduler
    assert scheduler._prune(young.catalogue) == 0
    assert young.sealed.is_file()
    scheduler.close()

    changed = _world(tmp_path / "stat")
    scheduler = changed.scheduler
    changed.sealed.write_bytes(b"changed-after-index")
    assert scheduler._prune(changed.catalogue) == 0
    assert changed.sealed.is_file()
    scheduler.close()

    mismatch = _world(tmp_path / "mismatch")
    scheduler = mismatch.scheduler
    scheduler.db.execute("UPDATE jobs SET status='MISMATCH'")
    scheduler.db.commit()
    assert scheduler._prune(mismatch.catalogue) == 0
    assert mismatch.sealed.is_file()
    scheduler.close()

    unmarked = _world(tmp_path / "mark")
    scheduler = unmarked.scheduler
    for mark in (tmp_path / "mark" / "history").rglob("*.public-history.ok.json"):
        mark.unlink()
    assert scheduler._prune(unmarked.catalogue) == 0
    assert unmarked.sealed.is_file()
    scheduler.close()


def test_verified_archive_prunes_one_day_and_a_crash_finishes(tmp_path: Path) -> None:
    ready = _world(tmp_path / "ready")
    scheduler = ready.scheduler
    raised = False

    def stop_before_unlink(_path: Path) -> None:
        raise OSError("crash between ledger and unlink")

    scheduler._unlink_live = stop_before_unlink  # type: ignore[method-assign,assignment]
    try:
        scheduler._prune(ready.catalogue)
    except OSError:
        raised = True
    assert raised
    assert isinstance(ready.sealed, Path)
    assert ready.sealed.is_file()
    ledger = ready.output / "reconciliation" / "pruned" / "binance" / f"{DAY}.json"
    assert ledger.is_file()
    assert scheduler.db.execute("SELECT status FROM jobs").fetchone()[0] == "PRUNED"

    bound = reconcile.Scheduler._unlink_live.__get__(scheduler)
    scheduler._unlink_live = bound  # type: ignore[method-assign]
    assert scheduler._prune(ready.catalogue) == 1
    assert not ready.sealed.exists()
    assert scheduler._prune(ready.catalogue) == 0
    bybit = scheduler.config.live_root / "trades" / "bybit" / DAY / "sealed.jsonl.gz"
    bybit.parent.mkdir(parents=True)
    bybit.write_bytes(b"bybit-stays")
    assert scheduler._prune(ready.catalogue) == 0
    assert bybit.is_file()
    scheduler.close()
