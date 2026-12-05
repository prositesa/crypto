"""Real ZIP/gzip/SQLite/filesystem causal reconciliation controls (Linux only).

HISTORY-DESIGN 5 and 6.2: reconcile is standalone (no import of public_market_history), uses an
archive only with a sealed owner-v1 public-history mark or its own sealed source mark, and never
hashes, writes or creates anything under the history root (RETRY "awaiting owner verification").
"""

from __future__ import annotations

import ast
import dataclasses
import fcntl
import gzip
import hashlib
import json
import os
import shutil
import sys
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import public_market_history as history
from scripts import public_market_reconcile as reconcile

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

DAY = "2024-01-01"
STAMP = 1_704_067_200_000
SYMBOL = "BTCUSDT"


def _csv(aggregate: int = 1, stamp: int = STAMP, price: str = "100.2500") -> str:
    return f"{aggregate},{price},0.0100,{aggregate},{aggregate},{stamp},true\n"


def _live(aggregate: int = 1, stamp: int = STAMP, **fields: object) -> dict[str, Any]:
    payload = {
        "e": "aggTrade",
        "E": stamp + 1,
        "s": SYMBOL,
        "a": aggregate,
        "p": "100.25",
        "q": "0.01",
        "f": aggregate,
        "l": aggregate,
        "T": stamp,
        "m": True,
        **fields,
    }
    return {"ts": stamp + 2, "data": {"stream": "btcusdt@aggTrade", "data": payload}}


def _journal(path: Path, rows: list[dict[str, Any]], *, members: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if members:
        path.write_bytes(
            b"".join(gzip.compress(reconcile.canonical(row) + b"\n", mtime=0) for row in rows)
        )
    else:
        path.write_bytes(
            gzip.compress(b"".join(reconcile.canonical(row) + b"\n" for row in rows), mtime=0)
        )
    return path


def _indexed(paths: tuple[Path, ...]) -> reconcile.IndexedLive:
    """Explicit indexed input: sealed snapshots plus every decoded row of these files."""
    snapshots: list[dict[str, Any]] = []
    records: list[reconcile.LiveRecord] = []
    for path in paths:
        before = reconcile.fingerprint(path)
        snapshots.append(
            {
                "path": str(path),
                "stat": before,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "verified_after_ctime_ns": reconcile.verification_barrier(
                    path, before, reconcile.continue_job
                ),
            }
        )
        with gzip.open(path, "rb") as source:
            for body in reconcile.lines(source):
                symbol, trade, receive = reconcile.live_record(body)
                records.append(reconcile.LiveRecord(path, symbol, trade, receive, body))
    return reconcile.IndexedLive(snapshots, lambda: iter(records))


def _seal(path: Path, row: reconcile.Archive) -> Path:
    """The history owner's sealed mark (owner public-market-history-v1) for these exact bytes."""
    before = reconcile.fingerprint(path)
    barrier = reconcile.verification_barrier(path, before, reconcile.continue_job)
    mark = path.with_name(path.name + ".public-history.ok.json")
    mark.write_bytes(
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
    return mark


def _files(folder: Path) -> list[tuple[str, int, int]]:
    return sorted(
        (str(item.relative_to(folder)), item.lstat().st_size, item.lstat().st_mtime_ns)
        for item in folder.rglob("*")
    )


def _with_live(r: reconcile.Request, *paths: Path) -> reconcile.Request:
    return dataclasses.replace(r, live_paths=paths, indexed_live=_indexed(paths))


def _request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    csv: str | None = None,
    rows: list[dict[str, Any]] | None = None,
    monthly: bool = False,
) -> reconcile.Request:
    period = "monthly" if monthly else "daily"
    date = DAY[:7] if monthly else DAY
    name = f"{SYMBOL}-aggTrades-{date}.zip"
    source = tmp_path / "history" / name
    source.parent.mkdir()
    with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_STORED) as packed:
        packed.writestr(name.removesuffix(".zip") + ".csv", _csv() if csv is None else csv)
    row = reconcile.Archive(
        f"data/futures/um/{period}/aggTrades/{SYMBOL}/{name}",
        source.stat().st_size,
        "2024-02-01T00:00:00Z",
        '"version"',
    )
    monkeypatch.setattr(reconcile, "capacity", lambda *_args: None)
    _seal(source, row)
    live = _journal(
        tmp_path / "live" / DAY / "sealed.jsonl.gz", [_live()] if rows is None else rows
    )
    return reconcile.Request(
        source,
        row,
        (live,),
        SYMBOL,
        DAY,
        tmp_path / "out",
        STAMP + reconcile.DAY_MS,
        _indexed((live,)),
    )


def _artifact(result: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    path = Path(result["receipt"]).parent / result["artifacts"][kind]["path"]
    body = gzip.decompress(path.read_bytes())
    assert hashlib.sha256(body).hexdigest() == result["artifacts"][kind]["plain_sha256"]
    return [json.loads(line) for line in body.splitlines()]


def test_actual_fields_match_without_decimal_rounding_and_preserve_originals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    originals = {path: path.read_bytes() for path in (r.archive_path, *r.live_paths)}
    result = reconcile.reconcile_day(r)
    assert result["status"] == "MATCHED"
    assert result["scope"] == "explicit_input_snapshot"
    assert result["official_day_rows"] == result["matched_day_rows"] == 1
    assert result["counts"]["matched"] == 1
    for kind in ("missing", "issues"):
        artifact = Path(result["receipt"]).parent / result["artifacts"][kind]["path"]
        assert artifact.read_bytes()[3] & 0x08 == 0  # No random temporary filename in gzip FNAME.
    assert _artifact(result, "missing") == _artifact(result, "issues") == []
    assert {path: path.read_bytes() for path in originals} == originals
    assert reconcile.same_business(
        [1, "1.0000000000000000000000000000000001", "1", 1, 1, STAMP, True],
        [1, "1.0000000000000000000000000000000001", "1.0", 1, 1, STAMP, True],
    )
    assert not reconcile.same_business(
        [1, "1.0000000000000000000000000000000001", "1", 1, 1, STAMP, True],
        [1, "1.0000000000000000000000000000000002", "1", 1, 1, STAMP, True],
    )


def test_missing_rows_have_exact_archive_fields_and_no_invented_live_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch, csv=_csv() + _csv(3), rows=[])
    result = reconcile.reconcile_day(r)
    assert result["status"] == "FILLED"
    assert result["matched_day_rows"] == 0
    additions = _artifact(result, "missing")
    assert [row["csv_fields"][0] for row in additions] == ["1", "3"]
    assert additions[0]["csv_fields"][1:3] == ["100.2500", "0.0100"]
    assert all("ts" not in row and "E" not in row and "received_ms" not in row for row in additions)
    assert all(row["archive_sha256"] == result["archive_sha256"] for row in additions)


@pytest.mark.parametrize(
    "fields", [{"p": "100.26"}, {"q": "0.02"}, {"f": 0}, {"l": 2}, {"m": False}, {"T": STAMP - 1}]
)
def test_same_id_different_business_field_is_visible_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fields: dict[str, Any],
) -> None:
    r = _request(tmp_path, monkeypatch, rows=[_live(**fields)])
    result = reconcile.reconcile_day(r)
    assert result["status"] == "MISMATCH"
    assert result["counts"]["conflicting"] == 1
    assert result["matched_day_rows"] == 0
    issue = _artifact(result, "issues")[0]
    assert issue["kind"] == "conflicting"
    assert issue["recorded"] == _live(**fields)
    assert _artifact(result, "missing")[0]["csv_fields"][0] == "1"


def test_extra_and_outside_day_are_never_silently_discarded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch, rows=[_live(), _live(2), _live(3, STAMP - 1)])
    result = reconcile.reconcile_day(r)
    assert result["status"] == "MISMATCH"
    assert result["counts"]["extra"] == result["counts"]["outside_day"] == 1
    assert [row["kind"] for row in _artifact(result, "issues")] == ["extra", "outside_day"]
    _journal(r.live_paths[0], [_live(), _live(3, STAMP - 1)])
    outside = reconcile.reconcile_day(_with_live(r, *r.live_paths))
    assert outside["status"] == "REVIEW_REQUIRED"
    assert len(_artifact(outside, "issues")) == 1


def test_unbounded_receive_day_crossover_and_multiple_gzip_members(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch, csv=_csv() + _csv(2))
    late = _live(2)
    late["ts"] = STAMP + 90 * reconcile.DAY_MS
    path = _journal(
        tmp_path / "live" / "2024-03-31" / "sealed.jsonl.gz", [_live(), late, _live()], members=True
    )
    result = reconcile.reconcile_day(_with_live(r, path))
    assert result["status"] == "MATCHED"
    assert result["counts"]["receive_day_crossover"] == 1
    assert result["counts"]["duplicates"] == 1
    assert result["matched_day_rows"] == 2


def test_monthly_archive_counts_other_days_and_matches_their_fields(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = STAMP + reconcile.DAY_MS
    r = _request(
        tmp_path,
        monkeypatch,
        monthly=True,
        csv=_csv() + _csv(2, other),
        rows=[_live(), _live(2, other)],
    )
    result = reconcile.reconcile_day(r)
    assert result["archive_other_day_rows"] == 1
    assert result["official_day_rows"] == 1
    assert result["counts"]["matched"] == 2
    assert result["status"] == "MATCHED"


def test_verified_unchanged_history_receipt_avoids_large_archive_rehash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    mark = r.archive_path.with_name(r.archive_path.name + ".public-history.ok.json")
    original_sha = reconcile.file_sha

    def observed_sha(path: Path, check: Any = None) -> str:
        assert path != r.archive_path
        return original_sha(path) if check is None else original_sha(path, check)

    monkeypatch.setattr(reconcile, "file_sha", observed_sha)
    result = reconcile.reconcile_day(r)
    assert result["status"] == "MATCHED"
    mark.unlink()
    assert reconcile.reconcile_day(r)["receipt"] == result["receipt"]


def test_changed_archive_stat_waits_for_owner_verification_and_is_never_hashed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    reconcile.reconcile_day(r)
    old = r.archive_path.read_bytes()
    changed = old.replace(b"100.2500", b"100.2600")
    r.archive_path.write_bytes(changed)
    hashed: list[Path] = []
    original = reconcile.file_sha

    def observed(path: Path, check: Any = reconcile.continue_job) -> str:
        hashed.append(path)
        return original(path, check)

    monkeypatch.setattr(reconcile, "file_sha", observed)
    before = _files(r.archive_path.parent)
    with pytest.raises(reconcile.RetryableError, match="awaiting owner verification"):
        reconcile.reconcile_day(r)
    assert r.archive_path not in hashed
    assert _files(r.archive_path.parent) == before
    assert r.archive_path.read_bytes() == changed


def test_an_unsealed_source_retries_and_creates_nothing_under_a_read_only_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    r.archive_path.with_name(r.archive_path.name + ".public-history.ok.json").unlink()
    folder = r.archive_path.parent
    before = _files(folder)
    folder.chmod(0o555)
    try:
        with pytest.raises(reconcile.RetryableError, match="awaiting owner verification"):
            reconcile.reconcile_day(r)
    finally:
        folder.chmod(0o755)
    assert _files(folder) == before
    assert not list(r.output_root.rglob("receipt-*.json"))


def test_the_owner_v1_mark_and_the_plan_v2_owner_match_the_history_tool() -> None:
    assert reconcile.HISTORY_OWNER == history.OWNER == "public-market-history-v1"
    assert reconcile.PLAN_OWNER == history.PLAN_OWNER
    assert reconcile.PLAN_FORMAT == history.PLAN_FORMAT


def test_crc_failure_never_publishes_a_receipt_or_fills(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A corrupt live gzip is refused when the scheduler indexes it (reconcile loop tests).
    r = _request(tmp_path, monkeypatch)
    path = r.archive_path
    body = bytearray(path.read_bytes())
    body[body.index(b"100.2500")] ^= 1
    path.write_bytes(body)
    _seal(path, r.archive)  # a seal never makes a CRC-failing ZIP acceptable
    with pytest.raises(reconcile.RefusedError, match=r"CRC|CRC/CSV"):
        reconcile.reconcile_day(r)
    assert not list(r.output_root.rglob("receipt-*.json"))
    assert not list(r.output_root.rglob("missing-*.jsonl.gz"))
    assert path.read_bytes() == body


@pytest.mark.parametrize("csv", [_csv(stamp=STAMP - 1), _csv() + _csv(price="100.26"), ""])
def test_out_of_period_conflicting_or_empty_official_source_refuses_coverage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    csv: str,
) -> None:
    r = _request(tmp_path, monkeypatch, csv=csv)
    with pytest.raises(reconcile.RefusedError):
        reconcile.reconcile_day(r)
    assert not list(r.output_root.rglob("receipt-*.json"))


def test_restart_after_artifact_publication_before_receipt_is_idempotent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch, rows=[])
    original = reconcile.publish

    def power_cut(path: Path, body: bytes, **kwargs: Any) -> None:
        if path.name.startswith("receipt-"):
            raise OSError("power loss before receipt")
        original(path, body, **kwargs)

    monkeypatch.setattr(reconcile, "publish", power_cut)
    with pytest.raises(OSError, match="power loss"):
        reconcile.reconcile_day(r)
    additions = list(r.output_root.rglob("missing-*.jsonl.gz"))
    assert len(additions) == 1
    before = additions[0].read_bytes()
    assert not list(r.output_root.rglob("receipt-*.json"))
    monkeypatch.setattr(reconcile, "publish", original)
    result = reconcile.reconcile_day(r)
    assert result["status"] == "FILLED"
    assert reconcile.reconcile_day(r)["receipt"] == result["receipt"]
    assert additions[0].read_bytes() == before
    assert not list(r.output_root.rglob(".rows-*"))
    assert not list(r.output_root.rglob(".join-*"))


def test_changed_live_snapshot_is_rechecked_before_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    load_indexed_live = reconcile.load_indexed_live

    def changing(*args: Any) -> Any:
        result = load_indexed_live(*args)
        _journal(r.live_paths[0], [_live(), _live(2)])
        return result

    monkeypatch.setattr(reconcile, "load_indexed_live", changing)
    with pytest.raises(reconcile.RefusedError, match="snapshot changed"):
        reconcile.reconcile_day(r)
    assert not list(r.output_root.rglob("receipt-*.json"))


def test_actual_day_ownership_lock_refuses_concurrent_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    folder = r.output_root / "reconciliation" / "binance" / SYMBOL / DAY
    folder.mkdir(parents=True)
    with (folder / ".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(reconcile.RefusedError, match="already owned"):
            reconcile.reconcile_day(r)


def test_standalone_installed_file_runs_with_python_isolated_help(
    tmp_path: Path,
) -> None:
    installed = tmp_path / "public_market_reconcile.py"
    shutil.copyfile(Path(reconcile.__file__), installed)
    result = run_owned(
        [sys.executable, "-I", str(installed), "--help"],
        encoding="utf-8",
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert "--live-root" in result.stdout
    assert "--poll-once" in result.stdout
    assert "--config" in result.stdout
    assert "--archive-root" not in result.stdout  # The root comes from the config.
    assert "--observed-ms" not in result.stdout  # The manual single-day mode is gone.
    assert "--inventory" not in result.stdout  # No symbol list: coverage is the plan's (R1).


def test_input_symlink_is_a_real_source_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The chunk content digest is checked where the scheduler decodes (reconcile loop tests).
    r = _request(tmp_path, monkeypatch)
    symlink = r.live_paths[0].with_name("linked.jsonl.gz")
    symlink.symlink_to(r.live_paths[0])
    snapshot = {**r.indexed_live.snapshots[0], "path": str(symlink)}
    linked = dataclasses.replace(
        r,
        live_paths=(symlink,),
        indexed_live=reconcile.IndexedLive([snapshot], r.indexed_live.rows),
    )
    with pytest.raises(reconcile.RefusedError, match="regular source"):
        reconcile.reconcile_day(linked)


def test_directory_fsync_failure_after_link_restarts_without_losing_the_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch, rows=[])
    original = reconcile.fsync_dir
    failed = False

    def failing(folder: Path) -> None:
        nonlocal failed
        if not failed and folder.name == DAY and list(folder.glob("missing-*.jsonl.gz")):
            failed = True
            raise OSError("directory sync interrupted")
        original(folder)

    monkeypatch.setattr(reconcile, "fsync_dir", failing)
    with pytest.raises(OSError, match="directory sync interrupted"):
        reconcile.reconcile_day(r)
    assert len(list(r.output_root.rglob("missing-*.jsonl.gz"))) == 1
    assert not list(r.output_root.rglob("receipt-*.json"))
    result = reconcile.reconcile_day(r)
    assert result["status"] == "FILLED"
    assert len(_artifact(result, "missing")) == 1


def test_resource_checkpoint_cancels_the_join_and_cleans_only_owned_temporary_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    calls = 0

    def checkpoint() -> None:
        nonlocal calls
        calls += 1
        if calls == 4:
            raise InterruptedError("worker stopped")

    with pytest.raises(InterruptedError, match="worker stopped"):
        reconcile.reconcile_day(dataclasses.replace(r, check=checkpoint))
    assert not list(r.output_root.rglob("receipt-*.json"))
    assert not list(r.output_root.rglob(".join-*"))
    assert not list(r.output_root.rglob(".rows-*"))
    assert r.archive_path.exists()
    assert r.live_paths[0].exists()


def test_changed_published_artifact_is_preserved_and_refused_on_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch, rows=[])
    first = reconcile.reconcile_day(r)
    path = Path(first["receipt"]).parent / first["artifacts"]["missing"]["path"]
    foreign = b"foreign change"
    path.write_bytes(foreign)
    with pytest.raises(reconcile.RefusedError, match="immutable reconciliation differs"):
        reconcile.reconcile_day(dataclasses.replace(r, observed_ms=r.observed_ms + 1))
    assert path.read_bytes() == foreign
    assert len(list(r.output_root.rglob("receipt-*.json"))) == 1


def test_final_artifact_sha_observes_the_actual_job_checkpoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reconcile, "capacity", lambda *_args: None)
    hashing = False
    original = reconcile.file_sha

    def observed(path: Path, check: Any = reconcile.continue_job) -> str:
        nonlocal hashing
        hashing = True
        return original(path, check)

    def checkpoint() -> None:
        if hashing:
            raise reconcile.PausedError("stop during final artifact SHA")

    monkeypatch.setattr(reconcile, "file_sha", observed)
    writer = reconcile.PackedRows(tmp_path, "missing", checkpoint)
    try:
        writer.append({"row": "actual file bytes"})
        with pytest.raises(reconcile.PausedError, match="final artifact SHA"):
            writer.finish()
        assert len(list(tmp_path.glob("missing-*.jsonl.gz"))) == 1
    finally:
        writer.close()


def test_collision_reuse_checks_both_full_hashes_with_the_job_callback(tmp_path: Path) -> None:
    body = b"a" * (reconcile.BLOCK + 1)
    published, temporary = tmp_path / "published", tmp_path / "temporary"
    published.write_bytes(body)
    temporary.write_bytes(body)
    calls = 0

    def checkpoint() -> None:
        nonlocal calls
        calls += 1
        if calls == 4:  # Link admission, two existing-file blocks, first temporary-file block.
            raise reconcile.PausedError("stop during collision temporary SHA")

    with pytest.raises(reconcile.PausedError, match="collision temporary SHA"):
        reconcile.link(temporary, published, checkpoint)
    assert calls == 4
    assert published.read_bytes() == body
    assert temporary.read_bytes() == body


def test_the_live_read_barrier_is_clock_free_bounded_and_joins_shutdown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "source"
    path.write_bytes(b"retained")
    before = reconcile.fingerprint(path)
    calls = 0

    def checkpoint() -> None:
        nonlocal calls
        calls += 1
        raise reconcile.PausedError("injected barrier stop")

    with pytest.raises(reconcile.PausedError, match="injected barrier stop"):
        reconcile.verification_barrier(path, before, checkpoint)
    assert calls == 1
    real_fstat = os.fstat

    def stalled(fd: int) -> SimpleNamespace:
        return SimpleNamespace(st_dev=real_fstat(fd).st_dev, st_ctime_ns=before[-1])

    ticks: list[float | None] = []

    class Ticks(threading.Event):
        def wait(self, timeout: float | None = None) -> bool:
            ticks.append(timeout)
            return False

    monkeypatch.setattr(os, "fstat", stalled)
    monkeypatch.setattr(reconcile, "STOP", Ticks())
    with pytest.raises(reconcile.RetryableError, match="ctime did not advance"):
        reconcile.verification_barrier(path, before, reconcile.continue_job)
    assert ticks == [reconcile.BARRIER_TICK_S] * reconcile.BARRIER_TICKS
    stop = threading.Event()
    stop.set()
    monkeypatch.setattr(reconcile, "STOP", stop)
    with pytest.raises(reconcile.PausedError, match="shutdown requested"):
        reconcile.verification_barrier(path, before, reconcile.continue_job)
    assert path.read_bytes() == b"retained"


def test_reconcile_is_standalone_and_loads_no_other_router_script() -> None:
    tree = ast.parse(Path(reconcile.__file__).read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    assert not {name for name in names if "public_market" in name or name.startswith("importlib")}
    assert not hasattr(reconcile, "history_helpers")
    assert not hasattr(reconcile, "official_checksum")


def test_sealed_source_consumer_rejects_physical_same_size_restored_mtime_writes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _request(tmp_path, monkeypatch)
    original = r.archive_path.read_bytes()
    changed = original.replace(b"100.2500", b"100.2600")
    assert len(changed) == len(original)
    observations: list[dict[str, Any]] = []
    for _ in range(32):
        r.archive_path.write_bytes(original)
        _seal(r.archive_path, r.archive)
        result = reconcile.reconcile_day(r)
        before = r.archive_path.stat()
        assert result["archive_verified_after_ctime_ns"] > before.st_ctime_ns
        r.archive_path.write_bytes(changed)
        os.utime(r.archive_path, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = reconcile.fingerprint(r.archive_path)
        observations.append({"before_ctime": before.st_ctime_ns, "after_stat": after})
        with pytest.raises(reconcile.RetryableError, match="awaiting owner verification"):
            reconcile.reconcile_day(r)
    assert all(item["after_stat"][-1] > item["before_ctime"] for item in observations), observations
    assert r.archive_path.read_bytes() == changed
