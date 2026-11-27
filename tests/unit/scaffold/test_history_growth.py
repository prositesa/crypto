"""The growth counters of the history tools (design change ROLL-GROWTH-COUNTERS, decision
HISTORY-ROLLING-YEARS-20261127): the writer every data tool holds (mirror.py, venues.py,
public_market_history.py) and the reader of history_move.py roll.

Linux legs only. The writer's clock, guard verdict and growth window are injected; no test reads
the host clock. The tests run on mirror's copy; a test keeps the copies AST-identical.
"""

from __future__ import annotations

import ast
import calendar
import json
import os
import threading
from pathlib import Path
from typing import Any

import pytest
from deploy.router import history_move, mirror

PROJECT_ROOT = Path(__file__).resolve().parents[3]
# The shared block (design change ROLL-GROWTH-COUNTERS): the reader part every copy holds, the
# writer part the three data tools hold.
READER = (
    "GROWTH_DIR",
    "GROWTH_SCHEMA",
    "GROWTH_KEYS",
    "GROWTH_TOP",
    "GROWTH_KEEP_DAYS",
    "GROWTH_MAX_BYTES",
    "GROWTH_DAY_MS",
    "GROWTH_DAY_RE",
    "growth_day",
    "growth_row_problem",
    "growth_problem",
    "growth_read",
    "growth_load",
)
WRITER = ("GROWTH_FLUSH_MS", "GROWTH_DATE_RE", "growth_period_end", "growth_kind", "Growth")
WRITERS = (
    "deploy/router/mirror.py",
    "deploy/router/venues.py",
    "scripts/public_market_history.py",
)
READERS = (*WRITERS, "deploy/router/history_move.py")
HOMES = ("deploy/router", "scripts")
DAY_MS = 86_400_000
NOW_MS = calendar.timegm((2026, 11, 27, 9, 30, 0)) * 1000


def ms(year: int, month: int, day: int) -> int:
    return calendar.timegm((year, month, day, 0, 0, 0)) * 1000


class Writer:
    """A Growth of the tool "mirror" under root, with a controlled clock, verdict and window."""

    def __init__(self, root: Path, window: int = 30) -> None:
        self.now = NOW_MS
        self.verdict = ""
        self.window = window
        self.warnings: list[str] = []
        self.growth = mirror.Growth(
            "mirror",
            root,
            lambda: self.verdict,
            lambda: self.window,
            lambda: self.now,
            self.warnings.append,
        )

    @property
    def path(self) -> Path:
        return self.growth.path()

    def days(self) -> dict[str, dict[str, int]]:
        days, problem = mirror.growth_load(self.path, "mirror")
        assert problem == ""
        return days


def row(sl: int = 0, sd: int = 0, bl: int = 0, bd: int = 0) -> dict[str, int]:
    return {
        "steady_landed": sl,
        "steady_deleted": sd,
        "backfill_landed": bl,
        "backfill_deleted": bd,
    }


@pytest.fixture
def root(tmp_path: Path) -> Path:
    made = tmp_path.resolve() / "archive"
    made.mkdir()
    return made


@pytest.mark.parametrize(
    ("name", "end"),
    [
        ("BTCUSDT-1m-2026-10-15.zip", ms(2026, 10, 16)),
        ("BTCUSDT-1m-2026-09.zip", ms(2026, 10, 1)),
        ("BTCUSDT-fundingRate-2025-12.zip", ms(2026, 1, 1)),
        ("BTCUSDT-aggTrades-2024-02-29.zip", ms(2024, 3, 1)),
        ("BTCUSDT-aggTrades-2020-03-unsort.zip", ms(2020, 4, 1)),
        ("BTCUSDT2021-12-31.csv.gz", ms(2022, 1, 1)),  # Bybit: no separator before the date
        ("1000PEPEUSDT2024-01-02.csv.gz", ms(2024, 1, 3)),
        ("BTC-USDT-SWAP-trades-2026-02.zip", ms(2026, 3, 1)),  # OKX: a UTC+8 month read as UTC
        ("allswap-candlesticks-2022-01-01.zip", ms(2022, 1, 2)),
        ("PF_XBTUSD-trades-2026-06-14.csv.gz", ms(2026, 6, 15)),
        ("instruments-live-2026-11-27.json.gz", ms(2026, 11, 28)),
        ("part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip", None),  # Spark: no month
        ("part-00000-12345678-2024-11ab-a6d4-1682c07a5127-c000.zip", None),
        ("BTCUSDT-1m-2026-02-30.zip", None),  # no such day
        ("BTCUSDT-1m-9999-12.zip", None),  # its end is beyond what a date holds
        ("notes-2020.txt", None),
        ("BTCUSDT-1m-2026-10-15.zip.ok", ms(2026, 10, 16)),
    ],
)
def test_the_period_end_is_read_from_the_date_that_ends_the_name(
    name: str, end: int | None
) -> None:
    assert mirror.growth_period_end(name) == end


def test_a_file_is_steady_when_its_period_ended_inside_the_window_before_its_day() -> None:
    day = ms(2026, 11, 27)
    at = day + 9 * 3_600_000  # 09:00 of that day: the window counts from the day, not the hour
    edge = day - 30 * DAY_MS
    assert mirror.growth_kind(edge + 1, at, 30) == "steady"
    assert mirror.growth_kind(edge, at, 30) == "backfill"
    assert mirror.growth_kind(day + DAY_MS, at, 30) == "steady"  # a period still running
    assert mirror.growth_kind(None, at, 30) == "backfill"  # an unknown period is never growth
    assert mirror.growth_kind(edge - 9 * DAY_MS, at, 40) == "steady"  # the window is a parameter
    assert mirror.growth_kind(day, at, 0) == "backfill"  # no window: nothing is growth


def test_counts_go_to_the_day_of_the_event_and_a_flush_adds_todays_row(root: Path) -> None:
    writer = Writer(root)
    writer.now = NOW_MS - DAY_MS
    writer.growth.flushed_ms = NOW_MS  # no count below flushes by itself
    writer.growth.landed(100, ms(2026, 11, 26))  # steady
    writer.growth.deleted(7, ms(2026, 11, 20))  # steady
    writer.now = NOW_MS
    writer.growth.landed(5000, ms(2021, 1, 1))  # backfill
    writer.growth.deleted(9, None)  # backfill
    assert not writer.path.exists()
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-26": row(sl=100, sd=7), "2026-11-27": row(bl=5000, bd=9)}
    assert writer.growth.flush() is True  # nothing pending: the same days again
    assert writer.days() == {"2026-11-26": row(sl=100, sd=7), "2026-11-27": row(bl=5000, bd=9)}
    body = json.loads(writer.path.read_bytes())
    assert set(body) == {"schema", "tool", "updated_ms", "days"}
    assert (body["schema"], body["tool"], body["updated_ms"]) == (1, "mirror", NOW_MS)
    assert writer.path == root / "manifests" / "growth" / "mirror.json"
    assert sorted(path.name for path in writer.path.parent.iterdir()) == ["mirror.json"]


def test_a_count_flushes_by_itself_once_the_last_flush_is_five_minutes_old(root: Path) -> None:
    writer = Writer(root)
    writer.growth.landed(1, ms(2026, 11, 26))  # the first count flushes at once
    assert writer.days() == {"2026-11-27": row(sl=1)}
    writer.now += mirror.GROWTH_FLUSH_MS - 1
    writer.growth.landed(2, ms(2026, 11, 26))
    assert writer.days() == {"2026-11-27": row(sl=1)}  # kept in memory
    writer.now += 1
    writer.growth.landed(4, ms(2026, 11, 26))
    assert writer.days() == {"2026-11-27": row(sl=7)}


def test_a_failing_guard_or_write_keeps_the_counts_for_the_next_flush(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = Writer(root)
    writer.verdict = "marker: gone"
    writer.growth.landed(10, ms(2026, 11, 26))
    assert writer.growth.flush() is False
    assert not (root / "manifests").exists()  # nothing written while the guard fails
    assert writer.warnings[-1] == "growth counters of mirror kept for the next flush: marker: gone"
    writer.verdict = ""
    real = os.fsync

    def failing(_fd: int) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", failing)
    assert writer.growth.flush() is False
    assert "No space left on device" in writer.warnings[-1]
    monkeypatch.setattr(os, "fsync", real)
    writer.growth.landed(1, ms(2026, 11, 26))
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-27": row(sl=11)}


def test_counts_survive_a_restart_and_only_the_last_62_days_are_kept(root: Path) -> None:
    first = Writer(root)
    first.now = NOW_MS - 70 * DAY_MS
    first.growth.flushed_ms = first.now
    first.growth.landed(3, None)
    first.now = NOW_MS - 61 * DAY_MS
    first.growth.landed(4, None)
    first.now = NOW_MS - DAY_MS
    assert first.growth.flush() is True
    assert set(first.days()) == {"2026-09-27", "2026-11-26"}  # 61 days before 11-26: kept
    second = Writer(root)  # a new run reads the file and adds to it
    second.growth.flushed_ms = second.now
    second.growth.landed(5, None)
    assert second.growth.flush() is True
    assert second.days() == {
        "2026-09-27": row(bl=4),  # 61 days before today: the oldest of the 62 kept
        "2026-11-26": row(),
        "2026-11-27": row(bl=5),
    }


def test_the_size_cap_and_the_flush_interval_are_pinned() -> None:
    assert mirror.GROWTH_MAX_BYTES == 1_048_576  # 62 days of counts take about 9 KB
    assert mirror.GROWTH_FLUSH_MS == 300_000  # every 5 minutes while files land
    assert mirror.GROWTH_KEEP_DAYS == 62


MALFORMED: dict[str, Any] = {
    "torn": b'{"schema": 1, "tool": "mirror", "updated_ms": 1, "days": {}',
    "another tool": {"schema": 1, "tool": "venues", "updated_ms": 1, "days": {}},
    "schema 2": {"schema": 2, "tool": "mirror", "updated_ms": 1, "days": {}},
    "extra key": {"schema": 1, "tool": "mirror", "updated_ms": 1, "days": {}, "x": 1},
    "bad day": {"schema": 1, "tool": "mirror", "updated_ms": 1, "days": {"2026-13-01": row()}},
    "negative": {
        "schema": 1,
        "tool": "mirror",
        "updated_ms": 1,
        "days": {"2026-11-26": row(sl=-1)},
    },
    "bool count": {
        "schema": 1,
        "tool": "mirror",
        "updated_ms": 1,
        "days": {"2026-11-26": row() | {"steady_landed": True}},
    },
    "missing key": {"schema": 1, "tool": "mirror", "updated_ms": 1, "days": {"2026-11-26": {}}},
    "too deep": b"[" * 5000 + b"]" * 5000,
    "too big": b" " * (mirror.GROWTH_MAX_BYTES + 1),
    "empty": b"",
}


@pytest.mark.parametrize("case", sorted(MALFORMED))
def test_a_malformed_file_is_logged_and_counted_again_from_now(root: Path, case: str) -> None:
    writer = Writer(root)
    writer.path.parent.mkdir(parents=True)
    body = MALFORMED[case]
    writer.path.write_bytes(body if isinstance(body, bytes) else json.dumps(body).encode())
    assert mirror.growth_load(writer.path, "mirror")[1] != ""
    writer.growth.landed(8, ms(2026, 11, 26))  # flushes: never raises for the file
    assert writer.days() == {"2026-11-27": row(sl=8)}
    assert any(f"growth counters {writer.path} counted again" in line for line in writer.warnings)


def test_a_symlink_or_folder_in_place_of_the_file_is_never_followed(
    root: Path, tmp_path: Path
) -> None:
    writer = Writer(root)
    writer.path.parent.mkdir(parents=True)
    target = tmp_path / "elsewhere.json"
    good = {"schema": 1, "tool": "mirror", "updated_ms": 1, "days": {"2026-11-20": row(sl=99)}}
    target.write_text(json.dumps(good), encoding="utf-8")
    writer.path.symlink_to(target)
    days, problem = mirror.growth_load(writer.path, "mirror")
    assert (days, problem.startswith("unreadable: ")) == ({}, True)  # O_NOFOLLOW: not followed
    writer.growth.landed(1, ms(2026, 11, 26))
    assert not writer.path.is_symlink()  # replaced by the counters file, the target untouched
    assert writer.days() == {"2026-11-27": row(sl=1)}
    assert json.loads(target.read_bytes()) == good
    folder = Writer(root.parent / "other")
    (root.parent / "other").mkdir()
    folder.path.mkdir(parents=True)
    assert folder.growth.flush() is False  # a folder cannot be replaced: logged, kept
    assert mirror.growth_load(folder.path, "mirror")[1] == "not a regular file"


def test_concurrent_counts_are_all_kept(root: Path) -> None:
    writer = Writer(root)
    writer.growth.flushed_ms = writer.now

    def work() -> None:
        for _ in range(500):
            writer.growth.landed(3, ms(2026, 11, 26))
            writer.growth.deleted(1, ms(2020, 1, 1))

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-27": row(sl=8 * 500 * 3, bd=8 * 500)}


def _shared(path: Path) -> dict[str, str]:
    """name -> AST dump of every top-level GROWTH_* assignment, growth_* function and Growth."""
    found: dict[str, str] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            name = target.id if isinstance(target, ast.Name) else ""
        elif isinstance(node, ast.FunctionDef | ast.ClassDef):
            name = node.name
        else:
            continue
        if name.startswith(("GROWTH_", "growth_")) or name == "Growth":
            found[name] = ast.dump(node, include_attributes=False)
    return found


def test_every_copy_of_the_growth_block_is_ast_identical_and_listed() -> None:
    copies = {
        str(path.relative_to(PROJECT_ROOT)).replace("\\", "/"): _shared(path)
        for home in HOMES
        for path in sorted((PROJECT_ROOT / home).glob("*.py"))
        if "GROWTH_" in path.read_text(encoding="utf-8")
    }
    assert sorted(copies) == sorted(READERS)
    for name in READER:
        assert len({copies[home][name] for home in READERS}) == 1, name
    for name in WRITER:
        assert len({copies[home][name] for home in WRITERS}) == 1, name
    assert set(copies["deploy/router/history_move.py"]) == set(READER)  # roll writes no counter
    for home in WRITERS:
        assert set(READER + WRITER) <= set(copies[home]), home


def test_history_move_reads_what_a_tool_writes(root: Path) -> None:
    writer = Writer(root)
    writer.growth.landed(42, ms(2026, 11, 26))
    assert history_move.growth_load(writer.path, "mirror") == ({"2026-11-27": row(sl=42)}, "")
    assert history_move.growth_load(writer.path, "venues")[1] == "tool must be venues"
