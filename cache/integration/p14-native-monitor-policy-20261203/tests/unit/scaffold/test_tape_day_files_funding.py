"""The kept day-file and funding logic of the tape recorder, with no network: the crash-safe day
gzip, the torn-tail cut, the interim disk reserve guard, no deletion by age, and the funding
snapshot schedule. These were the remaining checks of the deleted --selftest."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import tape_recorder as tape

if TYPE_CHECKING:
    from pathlib import Path

WALL = 1_792_100_000_000
SETTLE = 1_792_224_000_000  # an 8-hour funding settlement boundary
DAY_MS = 86_400_000


@dataclass(frozen=True)
class Space:
    f_frsize: int
    f_blocks: int
    f_bavail: int


class Disk:
    """A 1000 GB filesystem whose free space the test sets (decimal GB, as the guard counts)."""

    def __init__(self, free_gb: int) -> None:
        self.free = free_gb * 10**9

    def __call__(self, _path: str) -> Space:
        return Space(f_frsize=4096, f_blocks=10**12 // 4096, f_bavail=self.free // 4096)


@pytest.fixture(autouse=True)
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tape, "ROOT", tmp_path)
    monkeypatch.setattr(tape, "GUARD", tape.ReserveGuard(statvfs=Disk(800)))


def read_rows(folder: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.jsonl*")):
        if path.name.endswith(".jsonl"):
            rows += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        elif path.name.endswith(".jsonl.gz"):
            rows += [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]
    return rows


def test_a_finished_day_is_gzipped_read_back_and_its_torn_last_line_cut(tmp_path: Path) -> None:
    body = b"".join(b'{"rt":%d,"m":"%s"}\n' % (i, b"x" * 50) for i in range(3000))
    plain = tmp_path / "2026-10-14.jsonl"
    plain.write_bytes(body + b'{"rt":9,"m"')
    assert tape.gzip_day(plain)
    assert not plain.exists()
    assert not (tmp_path / "2026-10-14.jsonl.gz.tmp").exists()
    assert gzip.decompress((tmp_path / "2026-10-14.jsonl.gz").read_bytes()) == body


def test_torn_tail_cut_keeps_every_complete_line(tmp_path: Path) -> None:
    day = tmp_path / "day.jsonl"
    day.write_bytes(b'{"rt":1}\n{"rt":2}\n{"rt"')
    assert tape.trim_torn_tail(day) == 5
    assert day.read_bytes() == b'{"rt":1}\n{"rt":2}\n'
    assert tape.trim_torn_tail(day) == 0
    lone = tmp_path / "lone.jsonl"
    lone.write_bytes(b'{"rt":3')
    assert tape.trim_torn_tail(lone) == 7
    assert lone.read_bytes() == b""
    assert tape.trim_torn_tail(tmp_path / "absent.jsonl") == 0


def test_reserve_guard_pauses_below_reserve_plus_20gb_and_writes_one_row_after_resuming(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    disk = Disk(121)  # the reserve is 100 GB: pause below 120 GB free, resume above 130 GB
    mono, wall = [0.0], [WALL]
    monkeypatch.setattr(
        tape, "GUARD", tape.ReserveGuard(statvfs=disk, clock=lambda: mono[0], wall=lambda: wall[0])
    )
    files = tape.DayFiles(tmp_path / "liquidations" / "um")
    try:
        files.write('{"rt":1}', wall[0])
        disk.free, mono[0] = 119 * 10**9, mono[0] + 60
        files.write('{"rt":2}', wall[0] + 1)
        disk.free, mono[0] = 125 * 10**9, mono[0] + 60
        files.write('{"rt":3}', wall[0] + 2)
        disk.free, mono[0], wall[0] = 131 * 10**9, mono[0] + 60, wall[0] + 180_000
        files.write('{"rt":4}', wall[0])
    finally:
        files.close()
    assert [row["rt"] for row in read_rows(tmp_path / "liquidations" / "um")] == [1, 4]
    assert read_rows(tmp_path / "disk-reserve") == [
        {
            "reason": "disk_reserve",
            "from": WALL,
            "to": WALL + 180_000,
            "dropped": {"liquidations/um": 2},
        }
    ]


def test_no_day_file_is_deleted_by_age(tmp_path: Path) -> None:
    folder = tmp_path / "age"
    files = tape.DayFiles(folder)
    try:
        for day in range(40):
            files.write(json.dumps({"rt": day}), WALL + day * DAY_MS)
    finally:
        files.close()
    names = sorted(path.name for path in folder.iterdir())
    assert len(names) == 40
    assert sum(name.endswith(".jsonl.gz") for name in names) == 39
    assert [row["rt"] for row in read_rows(folder)] == list(range(40))


def test_funding_snapshots_on_the_utc_grid_and_around_each_settlement() -> None:
    schedule = tape.FundingSchedule()
    now = SETTLE - 400_000
    rows = [{"nextFundingTime": str(SETTLE)}, {"nextFundingTime": ""}]
    schedule.learn(tape.settlement_times("by", rows, now), now)
    slots: list[tuple[int, list[int], bool]] = []
    for _ in range(6):
        slot, tags, grid = schedule.next_slot(now)
        slots.append(((slot - SETTLE) // 1000, [offset for _, offset in tags], grid))
        now = slot
    assert slots == [
        (-300, [-300], True),
        (-120, [-120], False),
        (0, [], True),
        (30, [30], False),
        (120, [120], False),
        (300, [], True),
    ]


def test_settlement_times_read_each_venue_field_inside_two_days() -> None:
    assert tape.settlement_times("bn", [{"nextFundingTime": 5000}], 0) == {5000}
    okx = [{"fundingTime": "7000", "nextFundingTime": "9000"}]
    assert tape.settlement_times("ok", okx, 0) == {7000}
    refused = [
        {"nextFundingTime": True},
        {"nextFundingTime": "soon"},
        {"nextFundingTime": str(2 * DAY_MS + 1)},
        {"nextFundingTime": "0"},
        "row",
    ]
    assert tape.settlement_times("by", refused, 0) == set()
    assert tape.settlement_times("by", None, 0) == set()
