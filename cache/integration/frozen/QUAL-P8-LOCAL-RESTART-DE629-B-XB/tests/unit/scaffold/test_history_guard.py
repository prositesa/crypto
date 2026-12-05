"""The history-disk guard of deploy/router/history_move.py (HISTORY-DESIGN 3.1, 6.2).

Linux legs only. The positive control is real: the test builds a disk UUID whose ext4 fsid rule
(low 8 bytes XOR high 8 bytes, little-endian) equals statvfs(tmp).f_fsid of the test filesystem,
so the production check runs unchanged. Every other check is made to fail alone, and a refused
command writes nothing under the mount.
"""

from __future__ import annotations

import ast
import builtins
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import history_move, mirror, venues
from scripts import public_market_history, public_market_reconcile

if TYPE_CHECKING:
    from collections.abc import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[3]
GUARD = "history_guard"
# Every file that holds a copy of the guard.
GUARD_COPIES = (
    "deploy/router/history_move.py",
    "deploy/router/mirror.py",
    "deploy/router/venues.py",
    "scripts/public_market_history.py",
    "scripts/public_market_reconcile.py",
)
GUARD_HOMES = ("deploy/router", "scripts")
CLOCK_WORDS = frozenset(
    {"time", "datetime", "monotonic", "monotonic_ns", "time_ns", "perf_counter", "sleep", "now"}
)
# Any is the config annotation: every copy imports typing.Any.
GUARD_GLOBALS = frozenset({"os", "stat", "re", "json", "Path", "Any"})
HIGH = 0x0123456789ABCDEF


def uuid_for(fsid: int) -> str:
    """A UUID whose ext4 fsid (low 8 bytes XOR high 8 bytes, little-endian) is fsid."""
    raw = (fsid ^ HIGH).to_bytes(8, "little") + HIGH.to_bytes(8, "little")
    text = raw.hex()
    return f"{text[:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"


@dataclass
class Disk:
    """A history disk on the test filesystem: mount, root, run dir, source and config file."""

    mount: Path
    root: Path
    run: Path
    src: Path
    config: Path
    cfg: dict[str, Any]

    def write_config(self) -> None:
        self.config.write_text(json.dumps(self.cfg), encoding="utf-8")


def make_disk(tmp_path: Path) -> Disk:
    base = tmp_path.resolve()
    mount = base / "history"
    mount.mkdir()
    mount.chmod(0o755)
    root = mount / "archive"
    root.mkdir()
    root.chmod(0o755)
    uuid = uuid_for(os.statvfs(mount).f_fsid)
    (mount / ".trader-history-disk").write_text(uuid + "\n", encoding="utf-8")
    src = base / "archive-src"
    src.mkdir()
    cfg: dict[str, Any] = {
        "schema": 1,
        "root": str(root),
        "run_dir": str(base / "run"),
        "disk": {
            "mount": str(mount),
            "marker": ".trader-history-disk",
            "uuid": uuid,
            "min_bytes": 1,
            "separate_from": ["/proc"],
        },
        "floor": {"share": 0, "extra_bytes": 1000},
        "trades": {venue: {"from": "earliest"} for venue in ("binance", "bybit", "okx", "kraken")},
        "venues": {venue: {"enabled": True} for venue in ("bybit", "okx", "kraken")},
        "mbit": {"archive": 0, "venues": 0, "mirror": 0},
        "rolling": {"forecast_days": 60, "growth_window_days": 30, "full_margin_bytes": 20 * 10**9},
    }
    disk = Disk(mount, root, base / "run", src, base / "history.json", cfg)
    disk.write_config()
    return disk


def separate_history_device(monkeypatch: pytest.MonkeyPatch, disk: Disk) -> None:
    """The source checks of history_move (device_of, SRC_HOME) on the one test filesystem.

    On the router /history is its own filesystem (guard item 5) and /data/archive lives on /data.
    The test has one filesystem, so device_of reports a shifted st_dev for every path that resolves
    at or below the mount: what lives on the history disk reads as another device, exactly as on
    the router. SRC_HOME (the /data of the router) is the test folder holding the source.
    """
    real = history_move.device_of
    mount = disk.mount

    def device(path: Path) -> int:
        resolved = Path(os.path.realpath(path))
        return real(path) + (1 if resolved == mount or resolved.is_relative_to(mount) else 0)

    monkeypatch.setattr(history_move, "device_of", device)
    monkeypatch.setattr(history_move, "SRC_HOME", str(disk.src.parent))


def tree(folder: Path) -> list[tuple[str, int, int]]:
    """(relative path, mode, size) of everything below folder, symlinks not followed."""
    return sorted(
        (str(path.relative_to(folder)), path.lstat().st_mode, path.lstat().st_size)
        for path in folder.rglob("*")
    )


@pytest.fixture
def disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Disk:
    made = make_disk(tmp_path)
    monkeypatch.setattr(history_move, "SRC", str(made.src))
    separate_history_device(monkeypatch, made)
    return made


def test_the_real_positive_control_passes_on_the_test_filesystem(disk: Disk) -> None:
    assert history_move.history_guard(disk.cfg, need_receipt=False) == ""
    assert history_move.config_problem(disk.cfg) == ""
    raw = bytes.fromhex(disk.cfg["disk"]["uuid"].replace("-", ""))
    fsid = int.from_bytes(raw[:8], "little") ^ int.from_bytes(raw[8:], "little")
    assert fsid == os.statvfs(disk.mount).f_fsid


def test_the_fsid_rule_matches_the_measured_router_disk() -> None:
    """HISTORY-DESIGN 0.2: the router's /history f_fsid 0xec8464ce308f6131 for its marker UUID."""
    raw = bytes.fromhex("adcca55041ca47599cad2a608faec3b5")
    assert int.from_bytes(raw[:8], "little") ^ int.from_bytes(raw[8:], "little") == (
        0xEC8464CE308F6131
    )


def _root_symlink(disk: Disk) -> None:
    real = disk.mount / "real"
    real.mkdir(mode=0o755)
    disk.root.rmdir()
    disk.root.symlink_to(real)


def _marker_missing(disk: Disk) -> None:
    (disk.mount / ".trader-history-disk").unlink()


def _marker_other(disk: Disk) -> None:
    (disk.mount / ".trader-history-disk").write_text(uuid_for(1) + "\n", encoding="utf-8")


def _marker_symlink(disk: Disk) -> None:
    marker = disk.mount / ".trader-history-disk"
    target = disk.mount / "elsewhere"
    target.write_text(disk.cfg["disk"]["uuid"] + "\n", encoding="utf-8")
    marker.unlink()
    marker.symlink_to(target)


def _marker_fifo(disk: Disk) -> None:
    """A FIFO marker: the guard must refuse it from lstat, never block in open() on it."""
    marker = disk.mount / ".trader-history-disk"
    marker.unlink()
    os.mkfifo(marker)


def _fsid_other(disk: Disk) -> None:
    other = uuid_for(os.statvfs(disk.mount).f_fsid ^ 1)
    disk.cfg["disk"]["uuid"] = other
    (disk.mount / ".trader-history-disk").write_text(other + "\n", encoding="utf-8")


def _too_small(disk: Disk) -> None:
    disk.cfg["disk"]["min_bytes"] = 2**62


def _same_device(disk: Disk) -> None:
    disk.cfg["disk"]["separate_from"] = ["/proc", str(disk.mount.parent)]


def _mount_writable(disk: Disk) -> None:
    disk.mount.chmod(0o777)


def _root_missing(disk: Disk) -> None:
    disk.root.rmdir()


def _root_writable(disk: Disk) -> None:
    disk.root.chmod(0o777)


FAILURES: dict[str, tuple[Callable[[Disk], None], str]] = {
    "root through a symlink": (_root_symlink, "path:"),
    "marker missing": (_marker_missing, "marker:"),
    "marker names another disk": (_marker_other, "marker:"),
    "marker is a symlink": (_marker_symlink, "marker:"),
    "marker is a FIFO": (_marker_fifo, "marker:"),
    "fsid of another filesystem": (_fsid_other, "fsid:"),
    "filesystem not above min_bytes": (_too_small, "size:"),
    "mount on the device of a separate path": (_same_device, "device:"),
    "mount group or world writable": (_mount_writable, "mount-mode:"),
    "root missing": (_root_missing, "root-missing:"),
    "root group or world writable": (_root_writable, "root-mode:"),
}


@pytest.mark.parametrize("case", sorted(FAILURES))
def test_each_check_failing_alone_refuses_and_writes_nothing(case: str, disk: Disk) -> None:
    (disk.src / "public-dvol").mkdir()
    (disk.src / "public-dvol" / "page.json.gz").write_bytes(b"dvol page")
    breaker, code = FAILURES[case]
    breaker(disk)
    disk.write_config()
    assert history_move.history_guard(disk.cfg, need_receipt=False).startswith(code)
    before = tree(disk.mount)
    commands = ["copy", "verify", "final", "roll"]
    if code not in {"mount-mode:", "root-missing:"}:
        commands.append("init")  # init repairs exactly those two (its own test)
    for command in commands:
        expected = 0 if command == "roll" else 1  # roll waits for the disk with exit 0
        assert history_move.main(["--config", str(disk.config), command]) == expected, command
        assert tree(disk.mount) == before, command
    assert not (disk.run / "history-move.log").read_text(encoding="utf-8").count("FAILED")


def test_statvfs_that_raises_refuses(disk: Disk, monkeypatch: pytest.MonkeyPatch) -> None:
    (disk.src / "public-dvol").mkdir()
    (disk.src / "public-dvol" / "page.json.gz").write_bytes(b"dvol page")
    before = tree(disk.mount)

    def refuse(_path: object) -> os.statvfs_result:
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(os, "statvfs", refuse)
    assert history_move.history_guard(disk.cfg, need_receipt=False).startswith("fsid: statvfs")
    assert history_move.main(["--config", str(disk.config), "copy"]) == 1
    assert tree(disk.mount) == before


def test_a_mount_owned_by_another_uid_refuses_and_init_does_not_chmod_it(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    disk.mount.chmod(0o777)
    real = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: real + 1)
    assert history_move.history_guard(disk.cfg, need_receipt=False).startswith("mount-owner:")
    assert history_move.main(["--config", str(disk.config), "init"]) == 1
    assert stat.S_IMODE(disk.mount.stat().st_mode) == 0o777
    assert not (disk.root / "manifests").exists()


def test_a_0777_mount_refuses_until_init_sets_0755(disk: Disk) -> None:
    disk.mount.chmod(0o777)
    assert history_move.history_guard(disk.cfg, need_receipt=False).startswith("mount-mode:")
    assert history_move.main(["--config", str(disk.config), "copy"]) == 1
    assert history_move.main(["--config", str(disk.config), "init"]) == 0
    assert stat.S_IMODE(disk.mount.stat().st_mode) == 0o755
    assert history_move.history_guard(disk.cfg, need_receipt=False) == ""


def test_the_guard_refuses_a_root_outside_the_mount(disk: Disk) -> None:
    outside = disk.mount.parent / "other-archive"
    outside.mkdir(mode=0o755)
    disk.cfg["root"] = str(outside)
    assert history_move.history_guard(disk.cfg, need_receipt=False).startswith("path:")
    assert history_move.config_problem(disk.cfg) == "root must be absolute and inside disk.mount"


def _receipt(disk: Disk, **fields: object) -> None:
    folder = disk.root / "manifests" / "move"
    folder.mkdir(parents=True, exist_ok=True)
    body = {"status": "complete", "root": str(disk.root), "disk_uuid": disk.cfg["disk"]["uuid"]}
    (folder / "receipt.json").write_text(json.dumps(body | fields), encoding="utf-8")


def test_item_7_keeps_the_data_tools_inert_until_the_move_receipt_is_complete(disk: Disk) -> None:
    assert history_move.history_guard(disk.cfg, need_receipt=True).startswith("receipt:")
    _receipt(disk, status="incomplete")
    assert history_move.history_guard(disk.cfg, need_receipt=True).startswith("receipt:")
    _receipt(disk, root="/history/other")
    assert history_move.history_guard(disk.cfg, need_receipt=True).startswith("receipt:")
    _receipt(disk, disk_uuid=uuid_for(7))
    assert history_move.history_guard(disk.cfg, need_receipt=True).startswith("receipt:")
    _receipt(disk)
    assert history_move.history_guard(disk.cfg, need_receipt=True) == ""
    assert history_move.history_guard(disk.cfg, need_receipt=False) == ""


def test_a_waiting_roll_writes_nothing_while_the_receipt_is_missing(disk: Disk) -> None:
    before = tree(disk.mount)
    assert history_move.main(["--config", str(disk.config), "roll"]) == 0
    assert tree(disk.mount) == before


def test_check_is_read_only_and_reports_the_verdict(
    disk: Disk, capsys: pytest.CaptureFixture[str]
) -> None:
    _marker_missing(disk)
    before = tree(disk.mount.parent)
    assert history_move.main(["--config", str(disk.config), "check"]) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report["guard"].startswith("marker:")
    assert tree(disk.mount.parent) == before


def test_check_refuses_a_malformed_config_with_exit_2(
    disk: Disk, capsys: pytest.CaptureFixture[str]
) -> None:
    disk.cfg["floor"] = {"share": 0.1}
    disk.write_config()
    assert history_move.main(["--config", str(disk.config), "check"]) == 2
    assert "floor keys" in capsys.readouterr().out


def test_the_deployed_config_follows_schema_1_with_the_rolling_years_values() -> None:
    cfg = json.loads((PROJECT_ROOT / "deploy/router/history.json").read_bytes())
    assert history_move.config_problem(cfg) == ""
    assert cfg["root"] == "/history/archive"
    assert cfg["run_dir"] == "/data/recorder/public-market-run"
    assert cfg["disk"] == {
        "mount": "/history",
        "marker": ".trader-history-disk",
        "uuid": "adcca550-41ca-4759-9cad-2a608faec3b5",
        "min_bytes": 10**12,
        "separate_from": ["/", "/data"],
    }
    assert history_move.floor_bytes(cfg, 4_960_386_199_552) == 50 * 10**9
    assert {venue: row["from"] for venue, row in cfg["trades"].items()} == dict.fromkeys(
        ("binance", "bybit", "okx", "kraken"), "earliest"
    )
    assert cfg["venues"] == {venue: {"enabled": True} for venue in ("bybit", "okx", "kraken")}
    assert set(cfg["mbit"].values()) == {0}
    assert cfg["rolling"] == {
        "forecast_days": 60,
        "growth_window_days": 30,
        "full_margin_bytes": 20 * 10**9,
    }


def _config_checkers() -> dict[str, Callable[[object], str]]:
    """config_problem of every history tool that reads history.json (one closed schema)."""
    return {
        "history_move": history_move.config_problem,
        "mirror": mirror.config_problem,
        "venues": venues.config_problem,
        "public_market_history": public_market_history.config_problem,
        "public_market_reconcile": public_market_reconcile.config_problem,
    }


@pytest.mark.parametrize(
    ("margin", "accepted"),
    [
        (20 * 10**9, True),
        (10**9, True),
        (10**9 - 1, False),
        (0, False),
        (-1, False),
        (True, False),
        ("20e9", False),
        (2.0e10, False),
    ],
)
def test_every_tool_reads_rolling_full_margin_bytes_as_an_integer_of_at_least_1_gb(
    disk: Disk, margin: object, accepted: bool
) -> None:
    """ROLL-GROWTH-COUNTERS: rolling.full_margin_bytes (history_move roll frees a year whenever
    the free space above the floor is below it) is part of the one closed schema, so every tool
    accepts the deployed config and refuses a malformed value alike; a config without it refuses
    too. PR2 review finding 3: 0 was accepted and switched the full-disk trigger off (the tools
    stop at or just above the floor, so the free space above it is never below 0: the floor
    deadlock came back); at least 1 GB, above the gap any tool stops within."""
    disk.cfg["rolling"]["full_margin_bytes"] = margin
    for tool, problem in _config_checkers().items():
        found = problem(disk.cfg)
        assert (found == "") is accepted, (tool, found)
        if not accepted:
            assert found == "rolling.full_margin_bytes must be an integer >= 1000000000", tool
    del disk.cfg["rolling"]["full_margin_bytes"]
    for tool, problem in _config_checkers().items():
        assert problem(disk.cfg).startswith("rolling keys must be exactly"), tool
    deployed = json.loads((PROJECT_ROOT / "deploy/router/history.json").read_bytes())
    assert {
        tool: problem(deployed) for tool, problem in _config_checkers().items()
    } == dict.fromkeys(_config_checkers(), "")


@pytest.mark.parametrize(
    ("window", "accepted"),
    [(7, True), (30, True), (61, True), (6, False), (62, False), (365, False)],
)
def test_every_tool_caps_rolling_growth_window_days_at_the_days_the_counters_keep(
    disk: Disk, window: int, accepted: bool
) -> None:
    """PR2 review finding 2: the growth counters keep 62 UTC days (today and 61 complete ones),
    but the schema allowed up to 3650. A longer window silently shortened the average, and as
    the same window classes steady against backfill, 365 would have counted a year of backfill
    as steady and rolled off one year a day. Every tool refuses it alike."""
    disk.cfg["rolling"]["growth_window_days"] = window
    for tool, problem in _config_checkers().items():
        found = problem(disk.cfg)
        assert (found == "") is accepted, (tool, found)
        if not accepted:
            assert found == "rolling.growth_window_days must be 7..61", tool


def test_the_window_cap_and_the_margin_minimum_are_pinned_in_every_copy() -> None:
    """The window cap is the last complete day the growth counters keep (62 days: today and 61
    complete ones); the margin minimum (1 GB) lies far above the 1 MiB chunk the archive tool
    stops within."""
    assert history_move.GROWTH_KEEP_DAYS == 62
    assert history_move.MAX_WINDOW_DAYS == 61
    assert mirror.MAX_WINDOW_DAYS == 61
    assert venues.MAX_WINDOW_DAYS == 61
    assert public_market_history.MAX_WINDOW_DAYS == 61
    assert public_market_reconcile.MAX_WINDOW_DAYS == 61
    assert history_move.MIN_FULL_MARGIN_BYTES == 1_000_000_000
    assert mirror.MIN_FULL_MARGIN_BYTES == 1_000_000_000
    assert venues.MIN_FULL_MARGIN_BYTES == 1_000_000_000
    assert public_market_history.MIN_FULL_MARGIN_BYTES == 1_000_000_000
    assert public_market_reconcile.MIN_FULL_MARGIN_BYTES == 1_000_000_000
    assert public_market_history.CHUNK == 1_048_576
    assert {mirror.GROWTH_KEEP_DAYS, venues.GROWTH_KEEP_DAYS} == {history_move.GROWTH_KEEP_DAYS}
    assert public_market_history.GROWTH_KEEP_DAYS == history_move.GROWTH_KEEP_DAYS


def _guard_defs() -> dict[str, ast.FunctionDef]:
    found: dict[str, ast.FunctionDef] = {}
    for home in GUARD_HOMES:
        for path in sorted((PROJECT_ROOT / home).glob("*.py")):
            source = path.read_text(encoding="utf-8")
            if f"def {GUARD}(" not in source:
                continue
            for node in ast.parse(source).body:
                if isinstance(node, ast.FunctionDef) and node.name == GUARD:
                    found[str(path.relative_to(PROJECT_ROOT)).replace("\\", "/")] = node
    return found


def test_every_guard_copy_is_ast_identical_and_listed() -> None:
    found = _guard_defs()
    assert sorted(found) == sorted(GUARD_COPIES)
    dumps = {ast.dump(node, include_attributes=False) for node in found.values()}
    assert len(dumps) == 1


def test_the_guard_reads_no_clock_and_uses_only_copyable_names() -> None:
    node = _guard_defs()["deploy/router/history_move.py"]
    bound = {arg.arg for arg in (*node.args.args, *node.args.kwonlyargs)}
    names: set[str] = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name):
            names.add(item.id)
            if isinstance(item.ctx, ast.Store):
                bound.add(item.id)
        elif isinstance(item, ast.Attribute):
            assert item.attr not in CLOCK_WORDS, item.attr
        elif isinstance(item, ast.ExceptHandler) and item.name:
            bound.add(item.name)
    assert not names & CLOCK_WORDS
    free = names - bound - set(dir(builtins))
    assert free <= GUARD_GLOBALS, sorted(free)
