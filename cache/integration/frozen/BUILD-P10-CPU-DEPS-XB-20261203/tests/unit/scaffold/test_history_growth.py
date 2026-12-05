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
WRITER = (
    "GROWTH_FLUSH_MS",
    "GROWTH_DATE_RE",
    "growth_period_end",
    "growth_month_end",
    "growth_mtime_ms",
    "growth_since",
    "growth_kind",
    "Growth",
)
WRITERS = (
    "deploy/router/mirror.py",
    "deploy/router/venues.py",
    "scripts/public_market_history.py",
)
READERS = (*WRITERS, "deploy/router/history_move.py")
HOMES = ("deploy/router", "scripts")
DAY_MS = 86_400_000
HOUR_MS = 3_600_000
NOW_MS = calendar.timegm((2026, 11, 27, 9, 30, 0)) * 1000


def ms(year: int, month: int, day: int) -> int:
    return calendar.timegm((year, month, day, 0, 0, 0)) * 1000


RECEIPT_MS = ms(2026, 1, 1)  # the move receipt of the root fixture: before every period counted


def write_receipt(root: Path, completed_ms: object) -> Path:
    """<root>/manifests/move/receipt.json, complete (the guard's item 7) with completed_ms."""
    folder = root / "manifests" / "move"
    folder.mkdir(parents=True, exist_ok=True)
    body = {"status": "complete", "root": str(root), "completed_ms": completed_ms}
    path = folder / "receipt.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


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
    write_receipt(made, RECEIPT_MS)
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
    at = day + 9 * HOUR_MS  # 09:00 of that day: the window counts from the day, not the hour
    edge = day - 30 * DAY_MS
    assert mirror.growth_kind(edge + 1, at, 30, 0) == "steady"
    assert mirror.growth_kind(edge, at, 30, 0) == "backfill"
    assert mirror.growth_kind(day + DAY_MS, at, 30, 0) == "steady"  # a period still running
    assert mirror.growth_kind(None, at, 30, 0) == "backfill"  # an unknown period is never growth
    assert mirror.growth_kind(edge - 9 * DAY_MS, at, 40, 0) == "steady"  # the window: a parameter
    assert mirror.growth_kind(day, at, 0, 0) == "backfill"  # no window: nothing is growth


def test_a_file_is_steady_only_when_its_period_also_ended_after_the_receipt() -> None:
    """The move receipt's completed_ms (since_ms) bounds the window from below: a period that
    ended before the counters started is backfill however recent; an unknown start (None) makes
    every file backfill."""
    day = ms(2026, 11, 27)
    at = day + 9 * HOUR_MS
    receipt = day - 2 * DAY_MS + 6 * HOUR_MS  # 2026-11-25 06:00, inside the 30-day window
    assert mirror.growth_kind(receipt + 1, at, 30, receipt) == "steady"
    assert mirror.growth_kind(receipt, at, 30, receipt) == "backfill"
    assert mirror.growth_kind(day - 10 * DAY_MS, at, 30, receipt) == "backfill"  # window: steady
    assert mirror.growth_kind(day + DAY_MS, at, 30, None) == "backfill"
    assert mirror.growth_kind(day - 40 * DAY_MS, at, 30, 0) == "backfill"  # the window still holds


@pytest.mark.parametrize(
    ("body", "since"),
    [
        ({"completed_ms": 1_764_000_000_000}, 1_764_000_000_000),
        ({"completed_ms": 0}, 0),
        ({"completed_ms": -1}, None),
        ({"completed_ms": True}, None),
        ({"completed_ms": 1.5e12}, None),
        ({"completed_ms": "1764000000000"}, None),
        ({"status": "incomplete", "completed_ms": 1_764_000_000_000}, None),
        ({}, None),
    ],
)
def test_the_counters_start_with_the_complete_move_receipt(
    tmp_path: Path, body: dict[str, object], since: int | None
) -> None:
    folder = tmp_path / "manifests" / "move"
    folder.mkdir(parents=True)
    receipt = {"status": "complete"} | body
    (folder / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    assert mirror.growth_since(tmp_path) == since


def test_a_missing_torn_or_linked_receipt_starts_no_counting(tmp_path: Path) -> None:
    assert mirror.growth_since(tmp_path) is None  # no receipt: nothing is growth
    path = write_receipt(tmp_path, 5)
    assert mirror.growth_since(tmp_path) == 5
    path.write_bytes(b'{"status": "complete", "completed_ms": 5')
    assert mirror.growth_since(tmp_path) is None
    path.write_bytes(b"[" * 5000 + b"]" * 5000)
    assert mirror.growth_since(tmp_path) is None
    path.unlink()
    target = write_receipt(tmp_path / "elsewhere", 5)
    path.symlink_to(target)
    assert mirror.growth_since(tmp_path) is None  # never followed (O_NOFOLLOW)


def test_counts_go_to_the_day_of_the_event_and_a_flush_adds_todays_row(root: Path) -> None:
    writer = Writer(root)
    writer.now = NOW_MS - DAY_MS
    writer.growth.flushed_ms = NOW_MS  # no count below flushes by itself
    writer.growth.landed(100, ms(2026, 11, 26))  # steady
    writer.growth.deleted(7, ms(2026, 11, 20), ms(2026, 11, 20) + HOUR_MS)  # landed steady
    writer.now = NOW_MS
    writer.growth.landed(5000, ms(2021, 1, 1))  # backfill
    writer.growth.deleted(9, None, NOW_MS)  # backfill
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
    assert not writer.path.parent.exists()  # nothing written while the guard fails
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


def test_the_first_whole_history_download_never_counts_as_growth(root: Path) -> None:
    """PR2 review finding 1: Bybit, OKX and Kraken trades are new, so their counters start with
    the whole-history download, which fetches the newest periods of every symbol first: the last
    30 days of every symbol land within hours. By the window alone they were steady, a one-off
    burst that a 7-day coverage divided by 7 (a forecast of about 731 GB against about 198 GB of
    real need: 2019, 2020 and 2021 rolled off months early, then never fetched again). A period
    that ended before the move receipt is backfill whenever it lands; the periods after it are
    steady, and only they reach roll's forecast."""
    write_receipt(root, NOW_MS - 3 * HOUR_MS)  # the move completed today at 06:30
    writer = Writer(root)
    writer.growth.flushed_ms = writer.now
    for back in range(30):  # newest first: 2026-11-26, 11-25, ... 10-28, all inside the window
        writer.growth.landed(1000, ms(2026, 11, 27) - back * DAY_MS)
    writer.now = NOW_MS + DAY_MS
    writer.growth.landed(7, ms(2026, 11, 28))  # 2026-11-27, which ended after the receipt
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-27": row(bl=30 * 1000), "2026-11-28": row(sl=7)}
    counters = {"venues": writer.days()}
    assert history_move.steady_growth(counters, NOW_MS + 2 * DAY_MS, 30) == (7 / 2, 2)


def test_a_held_copy_counts_with_its_landing_and_a_dropped_daily_by_its_landing_day(
    root: Path,
) -> None:
    """A re-published file nets its size change: the held copy it replaces counts as deleted
    with the landing's kind (backfill when its period ended before the receipt). A daily file
    deleted after its monthly landed counts by the window from the day it landed (its mtime),
    the receipt applied only to its month, so a steady monthly that covers days before the
    receipt is netted out by all of its dailies."""
    write_receipt(root, NOW_MS - 3 * HOUR_MS)
    writer = Writer(root)
    writer.growth.flushed_ms = writer.now
    before, after = ms(2026, 11, 20), ms(2026, 11, 28)  # periods ending before / after it
    writer.growth.landed(120, before, held=100)
    writer.growth.landed(9, after, held=4)
    writer.growth.landed(3, after)  # nothing held: no deletion
    writer.growth.deleted(50, before, before + HOUR_MS)  # landed the hour its day ended: steady
    writer.growth.deleted(6, ms(2026, 10, 1), NOW_MS - DAY_MS)  # month before the receipt
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-27": row(sl=12, sd=4 + 50, bl=120, bd=100 + 6)}


def test_a_deleted_daily_counts_by_the_day_it_landed_not_the_day_it_goes(root: Path) -> None:
    """PR2 integrated review (contracts 4, data-safety 5): a daily goes when its monthly lands,
    from the 2nd of the next month on. Classified by the deletion day, the dailies of the month's
    first days had left the 30-day window by then and were netted out as backfill although each
    landed as steady, so net steady growth read the monthly plus those dailies (Binance about 3-10
    % high at a 30-day window, about 1.8 times at 7). A deletion is classified by the day the file
    landed (its mtime) with the window, so every daily that landed steady nets out as steady, also
    one that landed before the move receipt (copied by the move, its mtime kept)."""
    write_receipt(root, ms(2026, 10, 20))  # the move completed inside October
    writer = Writer(root, window=7)
    writer.now = ms(2026, 11, 3) + 9 * HOUR_MS  # October's monthly landed: its dailies go now
    writer.growth.flushed_ms = writer.now
    for day in range(1, 32):  # each daily landed the hour after its day ended
        end = ms(2026, 10, day) + DAY_MS
        writer.growth.deleted(10, end, end + HOUR_MS)
    writer.growth.deleted(5, ms(2026, 9, 2), ms(2026, 10, 30))  # September: before the receipt
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-03": row(sd=31 * 10, bd=5)}
    done = root / "done.zip"
    done.write_bytes(b"x")
    os.utime(done, ns=(0, 1_764_000_000_123_456_789))
    assert mirror.growth_mtime_ms(done.stat()) == 1_764_000_000_123


def test_a_deleted_daily_of_a_month_that_ended_by_the_receipt_counts_as_backfill(
    root: Path,
) -> None:
    """PR2 closing review: a monthly of a month that ended at or before the move receipt lands as
    backfill, so the dailies of that month the move brought along, deleted once the monthly lands
    after the move, count as backfill too, however promptly each landed. Counted steady by their
    landing day, they had no steady landing to net against and steady growth read low for up to
    growth_window_days after the move. A daily of a later month keeps the landing-day rule
    (steady when it landed promptly, backfill when late); without a receipt every deletion is
    backfill, as every landing is."""
    writer = Writer(root, window=30)
    writer.now = ms(2026, 11, 3) + 9 * HOUR_MS
    writer.growth.flushed_ms = writer.now

    def drop(nbytes: int, month: int, day: int, late_days: int = 0) -> None:
        """Delete the daily of 2026-month-day, landed the hour after its day (plus late_days)."""
        end = ms(2026, month, day) + DAY_MS
        writer.growth.deleted(nbytes, end, end + HOUR_MS + late_days * DAY_MS)

    write_receipt(root, ms(2026, 10, 1))  # the very end of September: at, not after it
    drop(1, 9, 1)
    drop(2, 9, 30)
    drop(4, 10, 1)  # October ended after the receipt: by its landing day, steady
    drop(8, 10, 2, late_days=31)  # landed 31 days after its day: backfill
    write_receipt(root, ms(2026, 10, 20))
    drop(16, 10, 31)  # October ended 2026-11-01, after the receipt: steady
    drop(32, 9, 15)  # September ended before it: backfill
    (root / "manifests" / "move" / "receipt.json").unlink()
    drop(64, 10, 31)  # no receipt: backfill
    assert writer.growth.flush() is True
    assert writer.days() == {"2026-11-03": row(sd=4 + 16, bd=1 + 2 + 8 + 32 + 64)}


def test_the_month_a_period_end_falls_in() -> None:
    """growth_month_end of growth_period_end: a daily's month (its first and last day too), a
    monthly's own end, December into January; None for a name without a date or a month past
    the calendar."""

    def month(name: str) -> int | None:
        return mirror.growth_month_end(mirror.growth_period_end(name))

    assert month("BTCUSDT-1m-2026-10-01.zip") == ms(2026, 11, 1)
    assert month("BTCUSDT-1m-2026-10-31.zip") == ms(2026, 11, 1)
    assert month("BTCUSDT-1m-2026-10.zip") == ms(2026, 11, 1)
    assert month("BTCUSDT-1m-2024-02-29.zip") == ms(2024, 3, 1)
    assert month("BTCUSDT-1m-2026-12-31.zip") == ms(2027, 1, 1)
    assert month("BTCUSDT-1m-2026-12.zip") == ms(2027, 1, 1)
    assert month("part-00000-c000.zip") is None  # a Spark part export names no date
    assert mirror.growth_month_end(ms(9999, 12, 31)) is None  # the daily of 9999-12-30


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
            writer.growth.deleted(1, ms(2020, 1, 1), NOW_MS)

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
