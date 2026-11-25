"""Wire-shaped responses and physical archive/checkpoint recovery controls."""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import gzip
import hashlib
import io
import json
import os
import shutil
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import public_market_history as history

if TYPE_CHECKING:
    from typing import Self


def _zip_bytes(payload: bytes = b"1,100.25,0.01,1,1,1704067200000,true\n") -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("BTCUSDT-aggTrades-2024-01.csv", payload)
    return stream.getvalue()


class Response(io.BytesIO):
    def __init__(
        self, body: bytes, *, status: int = 200, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value

    def __enter__(self) -> Self:
        return self

    def geturl(self) -> str:
        return history.DVOL_URL


class Peer:
    def __init__(
        self, *, small: list[bytes] | None = None, responses: list[Response] | None = None
    ) -> None:
        self.metadata = list(small or [])
        self.responses = list(responses or [])
        self.urls: list[str] = []
        self.requests: list[tuple[str, dict[str, str] | None]] = []

    def small(self, url: str) -> bytes:
        self.urls.append(url)
        return self.metadata.pop(0)

    def open(self, url: str, headers: dict[str, str] | None = None) -> Response:
        self.requests.append((url, headers))
        return self.responses.pop(0)


def _row(body: bytes, *, date: str = "2024-01", etag: str = '"object-version"') -> history.Archive:
    period = "monthly" if len(date) == 7 else "daily"
    return history.Archive(
        f"data/futures/um/{period}/aggTrades/BTCUSDT/BTCUSDT-aggTrades-{date}.zip",
        len(body),
        "2024-02-05T00:00:00.000Z",
        etag,
    )


def _checksum(body: bytes, row: history.Archive) -> bytes:
    return f"{hashlib.sha256(body).hexdigest()}  {row.key.rsplit('/', 1)[1]}\n".encode("ascii")


def _response(body: bytes, row: history.Archive, *, offset: int = 0) -> Response:
    headers = {"Content-Length": str(len(body)), "ETag": row.etag}
    if offset:
        headers["Content-Range"] = f"bytes {offset}-{row.size - 1}/{row.size}"
    return Response(body, status=206 if offset else 200, headers=headers)


def _ready(monkeypatch: pytest.MonkeyPatch) -> None:
    def abundant(_path: object) -> Any:
        return shutil._ntuple_diskusage(1000 * 10**9, 200 * 10**9, 800 * 10**9)

    monkeypatch.setattr(shutil, "disk_usage", abundant)
    monkeypatch.setattr(history, "utc_ms", lambda: 21 * 3_600_000)
    monkeypatch.setattr(history, "wait", lambda _seconds: None)
    monkeypatch.setattr(history, "STOP", threading.Event())


def test_public_pacing_joins_shutdown_through_its_stop_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float | None] = []

    class Interrupt(threading.Event):
        def wait(self, timeout: float | None = None) -> bool:
            waits.append(timeout)
            self.set()
            return super().wait(0)

    def blocking_sleep(_seconds: float) -> None:
        raise AssertionError("pacing must join the shutdown event")

    monkeypatch.setattr(history, "STOP", Interrupt())
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history, "time", SimpleNamespace(sleep=blocking_sleep))
    with pytest.raises(history.PausedError, match="shutdown requested"):
        history.wait(600)
    assert waits == [1.0]


def _xml(rows: list[history.Archive], *, truncated: bool = False, marker: str = "") -> bytes:
    entries = "".join(
        f"<Contents><Key>{row.key}</Key><Size>{row.size}</Size>"
        f"<LastModified>{row.modified}</LastModified><ETag>{row.etag}</ETag></Contents>"
        for row in rows
    )
    next_marker = f"<NextMarker>{marker}</NextMarker>" if marker else ""
    return (
        f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        f"{entries}<IsTruncated>{str(truncated).lower()}</IsTruncated>{next_marker}"
        "</ListBucketResult>"
    ).encode()


def test_inventory_uses_exact_existing_fifty_and_raw_inventory_digest(tmp_path: Path) -> None:
    symbols = [f"COIN{i}USDT" for i in range(50)]
    body = json.dumps({"symbols": symbols, "quote_volumes": {"COIN0USDT": "1.25"}}).encode()
    path = tmp_path / "market-symbols.json"
    path.write_bytes(body)
    assert history.inventory(path) == (symbols, hashlib.sha256(body).hexdigest())
    symbols[-1] = symbols[0]
    path.write_bytes(history.canonical({"symbols": symbols}))
    with pytest.raises(history.RefusedError, match="duplicate pinned symbol"):
        history.inventory(path)


def test_s3_pagination_uses_actual_marker_and_keeps_actual_sizes() -> None:
    first, second = _row(b"123", date="2024-01"), _row(b"45678", date="2024-02")
    peer = Peer(small=[_xml([first], truncated=True, marker=first.key), _xml([second])])
    prefix = "data/futures/um/monthly/aggTrades/BTCUSDT/"
    assert history.list_prefix(peer, prefix) == [first.identity(), second.identity()]
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(peer.urls[1]).query)["marker"] == [first.key]


def test_s3_repeated_or_outside_prefix_key_refuses_instead_of_looping() -> None:
    row = _row(b"123")
    peer = Peer(small=[_xml([row], truncated=True, marker=row.key), _xml([row])])
    with pytest.raises(history.RefusedError, match="repeated or rolled back"):
        history.list_prefix(peer, "data/futures/um/monthly/aggTrades/BTCUSDT/")
    assert len(peer.urls) == 2
    with pytest.raises(history.RefusedError, match="escaped prefix"):
        history.list_prefix(Peer(small=[_xml([row])]), "data/futures/um/monthly/aggTrades/ETHUSDT/")


def test_complete_actual_monthly_and_daily_listing_precedes_selection() -> None:
    monthly = _row(b"monthly")
    covered = _row(b"covered-day", date="2024-01-01")
    uncovered = _row(b"new-day", date="2024-02-01")
    peer = Peer(small=[_xml([monthly]), _xml([covered, uncovered])])
    plan = history.build_plan(peer, ["BTCUSDT"], "inventory-digest")
    assert plan["listed_files"] == 3
    assert plan["listed_bytes"] == monthly.size + covered.size + uncovered.size
    assert plan["selected_bytes"] == monthly.size + uncovered.size
    assert {row.key for row in history.plan_rows(plan, ["BTCUSDT"], "inventory-digest")} == {
        monthly.key,
        uncovered.key,
    }
    assert not peer.requests
    with pytest.raises(history.RefusedError, match="SAME pinned inventory"):
        history.plan_rows(plan, ["BTCUSDT"], "other-inventory")
    plan["rows"][0]["size"] += 1
    with pytest.raises(history.RefusedError, match="durable digest"):
        history.plan_rows(plan, ["BTCUSDT"], "inventory-digest")


def test_measured_spark_part_is_preserved_without_claiming_dated_coverage() -> None:
    monthly, daily = _row(b"month"), _row(b"new-day", date="2024-02-01")
    # Exact official listing/HEAD facts captured by DIAG-PUBLIC-S3PARTS-08e1.
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        417496454,
        "2023-12-14T17:44:11.000Z",
        '"f26920d143bf588878fba53f7a2dcc7d-50"',
    )
    peer = Peer(small=[_xml([monthly, part]), _xml([daily])])
    plan = history.build_plan(peer, ["BTCUSDT"], "inventory-digest")
    rows = history.plan_rows(plan, ["BTCUSDT"], "inventory-digest")
    assert {row.key for row in rows} == {monthly.key, daily.key, part.key}
    assert plan["selected_bytes"] == monthly.size + daily.size + part.size
    assert plan["artifact_bytes"] == part.size
    assert plan["artifacts"] == [
        {**part.identity(), "classification": "unpartitioned-spark-part", "dated_coverage": False}
    ]
    assert plan["unresolved"] == []
    assert part.kind == "spark-part"
    assert part.month is None
    assert monthly.kind == "monthly"
    assert monthly.month == "2024-01"
    assert daily.kind == "daily"
    assert daily.month == "2024-02"
    assert len(peer.urls) == 2
    assert not peer.requests
    plan["artifacts"][0]["dated_coverage"] = True
    with pytest.raises(history.RefusedError, match="artifact classification differs"):
        history.plan_rows(plan, ["BTCUSDT"], "inventory-digest")


def test_spark_artifact_alone_cannot_suppress_daily_history() -> None:
    # The folder says monthly; only a dated canonical monthly object covers a month.
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        417496454,
        "2023-12-14T17:44:11.000Z",
        '"f26920d143bf588878fba53f7a2dcc7d-50"',
    )
    daily = _row(b"data", date="2024-01-01")
    plan = history.build_plan(Peer(small=[_xml([part]), _xml([daily])]), ["BTCUSDT"], "pin")
    assert {row.key for row in history.plan_rows(plan, ["BTCUSDT"], "pin")} == {part.key, daily.key}


def test_spark_artifact_uses_same_official_checksum_size_crc_and_immutable_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    part = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/"
        "part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip",
        len(body),
        "2023-12-14T17:44:11.000Z",
        '"fixture-object"',
    )
    peer = Peer(small=[_checksum(body, part)], responses=[_response(body, part)])
    assert history.Downloader(peer, tmp_path).fetch(part) == "downloaded"
    assert history.destination(tmp_path, part).read_bytes() == body
    assert history.unchanged(history.destination(tmp_path, part), part)
    assert history.Downloader(Peer(), tmp_path).fetch(part) == "unchanged"


def _measured_unsorted_month() -> history.Archive:
    return history.Archive(
        "data/futures/um/daily/aggTrades/SOLUSDT/SOLUSDT-aggTrades-2021-03-unsort.zip",
        76383247,
        "2021-04-09T13:46:05.000Z",
        '"25a5bb4c1a0aea8452248fa6d4cadd52-10"',
    )


def _sol_calendar_archive(date: str) -> history.Archive:
    period = "monthly" if len(date) == 7 else "daily"
    return history.Archive(
        f"data/futures/um/{period}/aggTrades/SOLUSDT/SOLUSDT-aggTrades-{date}.zip",
        19,
        "2021-04-09T13:46:05.000Z",
        '"fixture-calendar-version"',
    )


def test_measured_unsorted_month_is_preserved_without_suppressing_dated_daily_coverage() -> None:
    unsorted = _measured_unsorted_month()
    monthly, daily = _sol_calendar_archive("2021-02"), _sol_calendar_archive("2021-03-01")
    assert history.archive(unsorted.identity(), ["SOLUSDT"]) == unsorted
    assert unsorted.kind == "unsorted-month"
    assert unsorted.month is None
    peer = Peer(small=[_xml([monthly]), _xml([daily, unsorted])])
    plan = history.build_plan(peer, ["SOLUSDT"], "same-inventory")
    assert {row.key for row in history.plan_rows(plan, ["SOLUSDT"], "same-inventory")} == {
        monthly.key,
        daily.key,
        unsorted.key,
    }
    assert plan["listed_files"] == plan["selected_files"] == 3
    assert (
        plan["listed_bytes"] == plan["selected_bytes"] == monthly.size + daily.size + unsorted.size
    )
    assert plan["per_symbol_bytes"] == {"SOLUSDT": monthly.size + daily.size + unsorted.size}
    assert plan["artifact_bytes"] == unsorted.size
    assert plan["artifacts"] == [
        {
            **unsorted.identity(),
            "classification": "unpartitioned-unsorted-month",
            "dated_coverage": False,
        }
    ]
    assert plan["unresolved"] == []
    assert not peer.requests


@pytest.mark.parametrize("invalid", ["month13", "monthly-folder", "different-symbol-name"])
def test_unsorted_month_recognition_requires_actual_daily_folder_symbol_and_valid_month(
    invalid: str,
) -> None:
    good = _measured_unsorted_month()
    key = {
        "month13": good.key.replace("2021-03-unsort", "2021-13-unsort"),
        "monthly-folder": good.key.replace("/daily/", "/monthly/"),
        "different-symbol-name": good.key.replace("/SOLUSDT-aggTrades-", "/BTCUSDT-aggTrades-"),
    }[invalid]
    bad = history.Archive(key, good.size, good.modified, good.etag)
    with pytest.raises(history.RefusedError):
        history.archive(bad.identity(), ["SOLUSDT", "BTCUSDT"])
    peer = (
        Peer(small=[_xml([bad]), _xml([])])
        if invalid == "monthly-folder"
        else Peer(small=[_xml([]), _xml([bad])])
    )
    plan = history.build_plan(peer, ["SOLUSDT"], "same-inventory")
    assert plan["listed_bytes"] == plan["unresolved_bytes"] == bad.size
    assert plan["selected_files"] == 0
    assert plan["unresolved"][0]["key"] == bad.key
    assert plan["unresolved"][0]["disposition"] == "unresolved-coverage"
    with pytest.raises(history.RefusedError, match="coverage unresolved"):
        history.plan_rows(plan, ["SOLUSDT"], "same-inventory")


@pytest.mark.parametrize("invalid", ["none", "sha", "crc"])
def test_unsorted_month_uses_normal_checksum_crc_publication_and_reuse(
    invalid: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    original = _zip_bytes()
    body = original if invalid == "none" else original.replace(b"100.25", b"100.26", 1)
    measured = _measured_unsorted_month()
    # Physical transfer uses a tiny synthetic ZIP; measured listing bytes are tested separately.
    row = history.archive(
        {
            "key": measured.key,
            "size": len(body),
            "modified": measured.modified,
            "etag": '"fixture-unsorted-zip"',
        },
        ["SOLUSDT"],
    )
    checksum = _checksum(original if invalid == "sha" else body, row)
    peer = Peer(small=[checksum], responses=[_response(body, row)])
    downloader = history.Downloader(peer, tmp_path)
    if invalid != "none":
        with pytest.raises(history.RefusedError, match="SHA256" if invalid == "sha" else "ZIP CRC"):
            downloader.fetch(row)
        assert not history.destination(tmp_path, row).exists()
        assert next(tmp_path.rglob("*.public-history.part")).read_bytes() == body
    else:
        assert downloader.fetch(row) == "downloaded"
        path = history.destination(tmp_path, row)
        assert path.read_bytes() == body
        assert history.unchanged(path, row)
        assert history.Downloader(Peer(), tmp_path).fetch(row) == "unchanged"


def _legacy_unsorted_plan(*, unknown: bool = False) -> dict[str, Any]:
    """971 classified this actual official unsorted-month key as an unresolved ZIP."""
    unsorted = _measured_unsorted_month()
    monthly, daily = _sol_calendar_archive("2021-02"), _sol_calendar_archive("2021-03-01")
    daily_rows = [daily, unsorted]
    if unknown:
        daily_rows.append(
            history.Archive(
                "data/futures/um/daily/aggTrades/SOLUSDT/unexplained-export.zip",
                31,
                "2021-04-09T13:46:05.000Z",
                '"fixture-unknown-version"',
            )
        )
    plan = history.build_plan(Peer(small=[_xml([monthly]), _xml(daily_rows)]), ["SOLUSDT"], "pin")
    plan["rows"] = [row for row in plan["rows"] if row["key"] != unsorted.key]
    plan["rows_sha256"] = hashlib.sha256(history.canonical(plan["rows"])).hexdigest()
    plan["selected_files"] -= 1
    plan["selected_bytes"] -= unsorted.size
    plan["per_symbol_bytes"]["SOLUSDT"] -= unsorted.size
    plan["artifacts"] = []
    plan["artifact_bytes"] = 0
    plan["unresolved"].insert(
        0,
        {
            **unsorted.identity(),
            "classification": "unknown-zip",
            "disposition": "unresolved-coverage",
            "reason": "invalid archive date",
        },
    )
    plan["unresolved_bytes"] += unsorted.size
    plan["unresolved_sha256"] = hashlib.sha256(history.canonical(plan["unresolved"])).hexdigest()
    return plan


@pytest.mark.parametrize("unknown", [False, True])
def test_offline_reclassification_promotes_only_recognized_unsorted_history_preserving_listing(
    unknown: bool,
) -> None:
    plan = _legacy_unsorted_plan(unknown=unknown)
    unsorted = _measured_unsorted_month()
    listed = {key: plan[key] for key in ("listed_files", "listed_bytes", "listed_at_ms")}
    selected_files, selected_bytes = plan["selected_files"], plan["selected_bytes"]
    unresolved_bytes = plan["unresolved_bytes"]
    updated = history.reclassify_plan(plan, ["SOLUSDT"], "pin")
    assert all(updated[key] == value for key, value in listed.items())
    assert updated["selected_files"] == selected_files + 1
    assert updated["selected_bytes"] == selected_bytes + unsorted.size
    assert updated["per_symbol_bytes"] == {"SOLUSDT": selected_bytes + unsorted.size}
    assert updated["artifact_bytes"] == unsorted.size
    assert updated["artifacts"] == [
        {
            **unsorted.identity(),
            "classification": "unpartitioned-unsorted-month",
            "dated_coverage": False,
        }
    ]
    assert updated["unresolved_bytes"] == unresolved_bytes - unsorted.size
    parsed = history.plan_rows(updated, ["SOLUSDT"], "pin", allow_unresolved=True)
    assert unsorted in parsed
    if unknown:
        assert len(updated["unresolved"]) == 1
        assert updated["unresolved"][0]["key"].endswith("/unexplained-export.zip")
        with pytest.raises(history.RefusedError, match="coverage unresolved"):
            history.plan_rows(updated, ["SOLUSDT"], "pin")
    else:
        assert updated["unresolved"] == []
        assert history.plan_rows(updated, ["SOLUSDT"], "pin") == parsed


@pytest.mark.parametrize("changed", ["rows-digest", "inventory", "unresolved-digest"])
def test_reclassification_validates_original_plan_before_promoting_any_row(changed: str) -> None:
    plan = _legacy_unsorted_plan()
    if changed == "rows-digest":
        plan["rows"][0]["size"] += 1
    elif changed == "inventory":
        plan["inventory_sha256"] = "other-inventory"
    else:
        plan["unresolved"][0]["size"] += 1
    with pytest.raises(history.RefusedError):
        history.reclassify_plan(plan, ["SOLUSDT"], "pin")


def test_cached_legacy_plan_reclassifies_offline_preserving_exact_original_and_reuses_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    previous = _legacy_unsorted_plan()
    # Whitespace is legal JSON; the physical backup must preserve these exact bytes.
    raw = json.dumps(previous, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    state = tmp_path / "state"
    plan_path = state / "aggTrades-plan.json"
    history.publish(plan_path, raw)
    peer = Peer()
    loaded, rows, digest = history.load_plan(
        argparse.Namespace(command="fetch"), peer, state, ["SOLUSDT"], "pin"
    )
    snapshot = (
        state / f"aggTrades-plan-before-classification-{hashlib.sha256(raw).hexdigest()}.json"
    )
    assert snapshot.read_bytes() == raw
    assert all(
        loaded[key] == previous[key] for key in ("listed_at_ms", "listed_files", "listed_bytes")
    )
    assert _measured_unsorted_month() in rows
    assert loaded["unresolved"] == []
    assert plan_path.read_bytes() == history.canonical(loaded)
    assert digest == hashlib.sha256(history.canonical(loaded)).hexdigest()
    assert not peer.urls
    assert not peer.requests
    settled_stat = history.fingerprint(plan_path)
    again, same_rows, same_digest = history.load_plan(
        argparse.Namespace(command="fetch"), peer, state, ["SOLUSDT"], "pin"
    )
    assert again == loaded
    assert same_rows == rows
    assert same_digest == digest
    assert history.fingerprint(plan_path) == settled_stat
    assert list(state.glob("aggTrades-plan-before-classification-*.json")) == [snapshot]


def test_immutable_seed_bootstraps_once_without_relisting_or_changing_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    seed = tmp_path / "seed.json"
    raw = json.dumps(_legacy_unsorted_plan(), indent=2).encode() + b"\n"
    seed.write_bytes(raw)
    state = tmp_path / "state"
    peer = Peer()
    args = argparse.Namespace(command="loop", initial_plan=seed)
    loaded, rows, digest = history.load_plan(args, peer, state, ["SOLUSDT"], "pin")
    assert _measured_unsorted_month() in rows
    assert loaded["unresolved"] == []
    assert seed.read_bytes() == raw
    working = state / "aggTrades-plan.json"
    before = history.fingerprint(working)
    args.initial_plan = tmp_path / "not-present.json"
    assert history.load_plan(args, peer, state, ["SOLUSDT"], "pin") == (loaded, rows, digest)
    assert history.fingerprint(working) == before
    assert not peer.urls
    assert not peer.requests


@pytest.mark.parametrize("invalid", ["inventory", "rows-digest"])
def test_invalid_seed_cannot_publish_a_working_plan_or_trigger_relisting(
    tmp_path: Path, invalid: str
) -> None:
    plan = _legacy_unsorted_plan()
    plan["inventory_sha256" if invalid == "inventory" else "rows_sha256"] = "0" * 64
    seed = tmp_path / "invalid.json"
    seed.write_bytes(history.canonical(plan))
    state = tmp_path / "not-created"
    peer = Peer()
    with pytest.raises(history.RefusedError):
        history.load_plan(
            argparse.Namespace(command="loop", initial_plan=seed),
            peer,
            state,
            ["SOLUSDT"],
            "pin",
        )
    assert not state.exists()
    assert not peer.urls


def test_check_plan_is_metadata_only_outside_night_and_does_not_create_archive_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(history, "utc_ms", lambda: 12 * 3_600_000)
    symbols = ["BTCUSDT", *(f"COIN{i}USDT" for i in range(49))]
    inventory = tmp_path / "inventory.json"
    inventory.write_bytes(history.canonical({"schema": 1, "symbols": symbols}))
    inventory_sha = hashlib.sha256(inventory.read_bytes()).hexdigest()
    listing = Peer(small=[_xml([_row(b"zip")]), *[_xml([])] * 99])
    plan = history.build_plan(listing, symbols, inventory_sha)
    seed = tmp_path / "seed.json"
    seed.write_bytes(history.canonical(plan))
    root = tmp_path / "not-created-archive"
    peer = Peer()
    history.execute(
        argparse.Namespace(command="check-plan", root=root, inventory=inventory, initial_plan=seed),
        peer,
    )
    report = json.loads(capfd.readouterr().out)
    assert report == {"status": "validated-plan", "files": 1, "bytes": 3}
    assert not root.exists()
    assert not peer.urls
    assert not peer.requests


def test_noncanonical_zip_is_retained_sized_and_blocks_fetch_until_coverage_resolved() -> None:
    monthly, daily = _row(b"month"), _row(b"new-day", date="2024-02-01")
    # An unrecognized name remains accounted for, with explicit fixture size/version.
    noncanonical = history.Archive(
        "data/futures/um/monthly/aggTrades/BTCUSDT/" + "unexplained-export.zip",
        41,
        "2024-02-05T00:00:00.000Z",
        '"fixture-export-version"',
    )
    peer = Peer(small=[_xml([monthly, noncanonical]), _xml([daily])])
    plan = history.build_plan(peer, ["BTCUSDT"], "inventory-digest")
    assert len(peer.urls) == 2
    assert not peer.requests
    assert plan["listed_files"] == 3
    assert plan["listed_bytes"] == monthly.size + noncanonical.size + daily.size
    assert plan["selected_bytes"] == monthly.size + daily.size
    assert plan["unresolved_bytes"] == noncanonical.size
    unresolved = plan["unresolved"]
    assert len(unresolved) == 1
    assert all(unresolved[0][key] == value for key, value in noncanonical.identity().items())
    assert unresolved[0]["classification"] == "unknown-zip"
    assert unresolved[0]["disposition"] == "unresolved-coverage"
    assert unresolved[0]["reason"]
    with pytest.raises(history.RefusedError, match="noncanonical ZIP coverage unresolved"):
        history.plan_rows(plan, ["BTCUSDT"], "inventory-digest")
    assert {
        row.key
        for row in history.plan_rows(plan, ["BTCUSDT"], "inventory-digest", allow_unresolved=True)
    } == {monthly.key, daily.key}
    unresolved[0]["size"] += 1
    with pytest.raises(history.RefusedError, match="classification digest differs"):
        history.plan_rows(plan, ["BTCUSDT"], "inventory-digest", allow_unresolved=True)


@pytest.mark.parametrize(
    ("status", "headers", "message"),
    [
        (200, {"Content-Length": "7", "Content-Range": "bytes 3-9/10"}, "Range/status"),
        (206, {"Content-Length": "7", "Content-Range": "bytes 2-8/10"}, "Content-Range"),
        (206, {"Content-Length": "6", "Content-Range": "bytes 3-9/10"}, "Content-Length"),
        (
            206,
            {"Content-Length": "7", "Content-Range": "bytes 3-9/10", "ETag": '"changed"'},
            "ETag",
        ),
        (
            206,
            {"Content-Length": "7", "Content-Range": "bytes 3-9/10", "Content-Encoding": "gzip"},
            "encoded ZIP",
        ),
    ],
)
def test_resume_requires_exact_http_range_status_length_version(
    status: int, headers: dict[str, str], message: str
) -> None:
    row = _row(b"0123456789", etag="")
    if message == "ETag":
        row = _row(b"0123456789")
    with pytest.raises(history.RefusedError, match=message):
        history.check_response(Response(b"3456789", status=status, headers=headers), row, 3)
    history.check_response(_response(b"3456789", row, offset=3), row, 3)


def test_download_verifies_real_zip_sha_and_reuses_unchanged_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    downloader = history.Downloader(peer, tmp_path)
    assert downloader.fetch(row) == "downloaded"
    path = history.destination(tmp_path, row)
    assert path.read_bytes() == body
    assert history.unchanged(path, row)
    assert downloader.fetch(row) == "unchanged"
    assert len(peer.urls) == len(peer.requests) == 1
    assert not list(tmp_path.rglob("*.public-history.part*"))


@pytest.mark.parametrize("invalid", ["sha", "crc", "filename"])
def test_official_checksum_and_actual_zip_crc_both_guard_publication(
    invalid: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    original = _zip_bytes()
    body = original
    if invalid in {"sha", "crc"}:
        body = original.replace(b"100.25", b"100.26", 1)
    row = _row(body)
    checksum = _checksum(original if invalid == "sha" else body, row)
    if invalid == "filename":
        checksum = checksum.replace(b"BTCUSDT-aggTrades-2024-01.zip", b"other.zip")
    peer = Peer(small=[checksum], responses=[_response(body, row)])
    with pytest.raises(
        history.RefusedError,
        match={"sha": "SHA256", "crc": "ZIP CRC", "filename": "CHECKSUM"}[invalid],
    ):
        history.Downloader(peer, tmp_path).fetch(row)
    assert not history.destination(tmp_path, row).exists()
    if invalid != "filename":
        assert next(tmp_path.rglob("*.public-history.part")).read_bytes() == body
    else:
        assert not peer.requests


def test_interrupted_transfer_resumes_actual_durable_prefix_with_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)

    class Interrupted(Response):
        def read(self, size: int | None = -1) -> bytes:
            if self.tell():
                raise OSError("controlled interrupted transport")
            amount = 17 if size is None or size < 0 else min(size, 17)
            return super().read(amount)

    interrupted = Interrupted(body, headers={"Content-Length": str(len(body)), "ETag": row.etag})
    peer = Peer(small=[_checksum(body, row)], responses=[interrupted])
    with pytest.raises(OSError, match="interrupted transport"):
        history.Downloader(peer, tmp_path).fetch(row)
    part = next(tmp_path.rglob("*.public-history.part"))
    assert part.read_bytes() == body[:17]
    assert history.read_json(history.partial_state(part))["offset"] == 17
    resumed = Peer(small=[_checksum(body, row)], responses=[_response(body[17:], row, offset=17)])
    assert history.Downloader(resumed, tmp_path).fetch(row) == "downloaded"
    assert resumed.requests[0][1] == {
        "Accept-Encoding": "identity",
        "Range": "bytes=17-",
        "If-Match": row.etag,
    }
    assert history.destination(tmp_path, row).read_bytes() == body


def test_resume_server_ignored_range_preserves_partial_without_appending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    part = path.with_name(path.name + ".public-history.part")
    prefix = body[:19]
    part.write_bytes(prefix)
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(prefix), len(prefix))
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    with pytest.raises(history.RefusedError, match="Range/status"):
        history.Downloader(peer, tmp_path).fetch(row)
    assert part.read_bytes() == prefix
    assert not path.exists()


@pytest.mark.parametrize("extra", [False, True])
def test_actual_response_body_must_have_exact_listed_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra: bool
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    wire = body + b"unexpected" if extra else body[:-7]
    response = Response(wire, headers={"Content-Length": str(row.size), "ETag": row.etag})
    peer = Peer(small=[_checksum(body, row)], responses=[response])
    with pytest.raises(history.RefusedError, match=r"body (exceeds|ended before)"):
        history.Downloader(peer, tmp_path).fetch(row)
    assert not history.destination(tmp_path, row).exists()
    part = next(tmp_path.rglob("*.public-history.part"))
    assert part.read_bytes() == (body if extra else wire)


def test_owned_uncheckpointed_tail_after_file_sync_is_hashed_once_and_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    part = path.with_name(path.name + ".public-history.part")
    part.write_bytes(body[:11])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:11]), 11)
    with part.open("ab") as handle:
        handle.write(body[11:29])
        handle.flush()
        os.fsync(handle.fileno())
    resumed = Peer(small=[_checksum(body, row)], responses=[_response(body[29:], row, offset=29)])
    assert history.Downloader(resumed, tmp_path).fetch(row) == "downloaded"
    headers = resumed.requests[0][1]
    assert headers is not None
    assert headers["Range"] == "bytes=29-"
    assert path.read_bytes() == body


def test_final_link_before_receipt_recovers_and_cleans_only_its_owned_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    part = path.with_name(path.name + ".public-history.part")
    real_sync = history.fsync_dir

    def interrupted(folder: Path) -> None:
        if folder == path.parent and path.exists() and part.exists():
            raise OSError("controlled final publication directory-sync failure")
        real_sync(folder)

    monkeypatch.setattr(history, "fsync_dir", interrupted)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    with pytest.raises(OSError, match="publication directory-sync"):
        history.Downloader(peer, tmp_path).fetch(row)
    assert path.read_bytes() == part.read_bytes() == body
    assert not history.mark_path(path).exists()
    monkeypatch.setattr(history, "fsync_dir", real_sync)
    recovered = Peer(small=[_checksum(body, row)])
    assert history.Downloader(recovered, tmp_path).fetch(row) == "rechecked"
    assert path.read_bytes() == body
    assert not part.exists()
    assert not history.partial_state(part).exists()
    assert history.unchanged(path, row)
    assert not recovered.requests


@pytest.mark.parametrize("change", ["changed-prefix", "rollback"])
def test_changed_or_rolled_back_partial_cannot_supply_a_durable_prefix(
    change: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    part = tmp_path / "owned.public-history.part"
    part.write_bytes(body[:20])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:20]), 20)
    changed = b"x" + body[1:20] if change == "changed-prefix" else body[:10]
    part.write_bytes(changed)
    with pytest.raises(history.RefusedError, match=r"changed|rollback"):
        history.resume(part, row, sha)
    assert part.read_bytes() == changed


def test_partial_truncation_between_stat_and_read_refuses_at_first_eof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    part = tmp_path / "owned.public-history.part"
    part.write_bytes(body[:20])
    sha = hashlib.sha256(body).hexdigest()
    history.checkpoint(part, row, sha, hashlib.sha256(body[:20]), 20)
    real_open = Path.open

    def truncation_at_open(
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> Any:
        if path == part and mode == "rb":
            part.write_bytes(body[:5])
        return real_open(path, mode, buffering, encoding, errors, newline)

    monkeypatch.setattr(Path, "open", truncation_at_open)
    with pytest.raises(history.RefusedError, match="truncated during durable-prefix read"):
        history.resume(part, row, sha)
    assert part.read_bytes() == body[:5]


def test_shared_mirror_lock_is_respected_and_released_without_history_deletion(
    tmp_path: Path,
) -> None:
    preserved = tmp_path / "older-history.zip"
    preserved.write_bytes(b"preserved")
    with (tmp_path / ".lock").open("a", encoding="utf-8") as mirror:
        fcntl.flock(mirror, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(history.PausedError, match="mirror"), history.mirror_lease(tmp_path):
            pytest.fail("a busy existing mirror cannot admit a history ZIP writer")
    with (
        history.mirror_lease(tmp_path),
        (tmp_path / ".lock").open("a", encoding="utf-8") as contender,
        pytest.raises(BlockingIOError),
    ):
        fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with (tmp_path / ".lock").open("a", encoding="utf-8") as released:
        fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert preserved.read_bytes() == b"preserved"


def test_receipt_stat_change_or_provider_version_change_requires_full_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    history.Downloader(Peer(), tmp_path).verify(path, row, hashlib.sha256(body).hexdigest())
    previous = path.stat()
    path.write_bytes(body.replace(b"100.25", b"100.26", 1))
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    assert not history.unchanged(path, row)
    peer = Peer(small=[_checksum(body, row)])
    with pytest.raises(history.RefusedError, match="SHA256"):
        history.Downloader(peer, tmp_path).fetch(row)
    path.write_bytes(body)
    changed_version = _row(body, etag='"republished-version"')
    peer = Peer(small=[_checksum(body, changed_version)])
    assert history.Downloader(peer, tmp_path).fetch(changed_version) == "rechecked"
    assert history.unchanged(path, changed_version)
    assert not peer.requests


def test_same_size_foreign_write_after_verification_never_reuses_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The physical kernel's coarse timestamp window must not hide changed bytes."""
    _ready(monkeypatch)
    body = _zip_bytes()
    changed = body.replace(b"100.25", b"100.26", 1)
    assert changed != body
    assert len(changed) == len(body)
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    observations = []
    for _ in range(32):
        path.write_bytes(body)
        history.Downloader(Peer(), tmp_path).verify(path, row, hashlib.sha256(body).hexdigest())
        before = path.stat()
        path.write_bytes(changed)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = path.stat()
        actual = path.read_bytes()
        observations.append(
            {
                "before": [
                    before.st_dev,
                    before.st_ino,
                    before.st_size,
                    before.st_mtime_ns,
                    before.st_ctime_ns,
                ],
                "after": [
                    after.st_dev,
                    after.st_ino,
                    after.st_size,
                    after.st_mtime_ns,
                    after.st_ctime_ns,
                ],
                "bytes_changed": actual == changed and actual != body,
                "original_sha256": hashlib.sha256(body).hexdigest(),
                "current_sha256": hashlib.sha256(actual).hexdigest(),
                "cache_accepted": history.unchanged(path, row),
            }
        )
    assert not any(item["cache_accepted"] for item in observations), json.dumps(observations)


def test_legacy_unsealed_receipt_requires_one_full_recheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)
    path = history.destination(tmp_path, row)
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    history.Downloader(Peer(), tmp_path).verify(path, row, hashlib.sha256(body).hexdigest())
    receipt = history.read_json(history.mark_path(path))
    receipt.pop("verified_after_ctime_ns")
    history.publish(history.mark_path(path), history.canonical(receipt), replace=True)
    assert not history.unchanged(path, row)
    peer = Peer(small=[_checksum(body, row)])
    assert history.Downloader(peer, tmp_path).fetch(row) == "rechecked"
    assert history.unchanged(path, row)
    assert history.Downloader(Peer(), tmp_path).fetch(row) == "unchanged"


def test_filesystem_barrier_is_bounded_and_joins_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    path = tmp_path / "archive.zip"
    path.write_bytes(b"retained")
    before = history.fingerprint(path)
    real_fstat = os.fstat

    def stalled(fd: int) -> SimpleNamespace:
        actual = real_fstat(fd)
        return SimpleNamespace(st_dev=actual.st_dev, st_ctime_ns=before[-1])

    monkeypatch.setattr(os, "fstat", stalled)
    ticks = iter([0.0, 0.0, 1.0])
    monkeypatch.setattr(history, "monotonic_s", lambda: next(ticks))
    with pytest.raises(history.RefusedError, match="ctime did not advance"):
        history.verification_barrier(path, before)
    assert path.read_bytes() == b"retained"
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history.STOP, "wait", lambda _seconds: True)
    with pytest.raises(history.PausedError, match="shutdown requested"):
        history.verification_barrier(path, before)


def test_capacity_floor_accounts_for_same_filesystem_reserve_without_deleting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = tmp_path / "older-history.zip"
    original.write_bytes(b"preserved")
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _path: shutil._ntuple_diskusage(1000 * 10**9, 880 * 10**9, 120 * 10**9),
    )
    assert history.capacity(tmp_path, 0)["reserve"] == 120 * 10**9
    with pytest.raises(history.RefusedError, match="capacity refusal"):
        history.capacity(tmp_path, 1)
    assert original.read_bytes() == b"preserved"
    assert list(tmp_path.iterdir()) == [original]


@pytest.mark.parametrize(("hour", "minute"), [(20, 59), (21, 0), (0, 0), (2, 59), (3, 0), (12, 0)])
def test_history_downloads_verified_archive_at_all_hours_without_bandwidth_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hour: int, minute: int
) -> None:
    _ready(monkeypatch)
    stamp = int(dt.datetime(2024, 1, 1, hour, minute, tzinfo=dt.UTC).timestamp() * 1000)
    monkeypatch.setattr(history, "utc_ms", lambda: stamp)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    assert history.Downloader(peer, tmp_path).fetch(row) == "downloaded"
    assert history.destination(tmp_path, row).read_bytes() == body
    assert history.read_json(history.mark_path(history.destination(tmp_path, row)))["sha256"] == (
        hashlib.sha256(body).hexdigest()
    )
    assert waits == []


def test_full_speed_shutdown_keeps_durable_prefix_and_resumes_without_a_time_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    row = _row(body)

    class Shutdown(Response):
        def read(self, size: int | None = -1) -> bytes:
            amount = 23 if size is None or size < 0 else min(size, 23)
            result = super().read(amount)
            history.STOP.set()
            return result

    peer = Peer(
        small=[_checksum(body, row)],
        responses=[Shutdown(body, headers={"Content-Length": str(len(body)), "ETag": row.etag})],
    )
    with pytest.raises(history.PausedError, match="shutdown"):
        history.Downloader(peer, tmp_path).fetch(row)
    part = next(tmp_path.rglob("*.public-history.part"))
    assert history.read_json(history.partial_state(part))["offset"] == 23
    history.STOP.clear()
    monkeypatch.setattr(history, "utc_ms", lambda: 12 * 3_600_000)
    resumed = Peer(small=[_checksum(body, row)], responses=[_response(body[23:], row, offset=23)])
    assert history.Downloader(resumed, tmp_path).fetch(row) == "downloaded"


def test_explicit_download_rate_still_paces_and_negative_rate_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    waits: list[float] = []
    monkeypatch.setattr(history, "wait", waits.append)
    body = _zip_bytes()
    row = _row(body)
    peer = Peer(small=[_checksum(body, row)], responses=[_response(body, row)])
    with pytest.raises(ValueError, match="nonnegative"):
        history.Downloader(peer, tmp_path, bytes_per_second=-1)
    assert peer.requests == []
    assert history.Downloader(peer, tmp_path, bytes_per_second=100).fetch(row) == "downloaded"
    assert waits == [len(body) / 100]


def test_uncapped_history_continues_across_files_and_yields_the_shared_mirror_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    rows = [_row(body, date=f"2023-0{month}") for month in range(1, 5)]
    state = tmp_path / "manifests/public-history"
    state.mkdir(parents=True)
    for row in rows[:2]:
        path = history.destination(tmp_path, row)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    peer = Peer(
        small=[_checksum(body, row) for row in rows],
        responses=[_response(body, row) for row in rows[2:]],
    )
    free_between_files: list[bool] = []
    original_report = history.report

    def report(path: Path, **fields: object) -> None:
        with (tmp_path / ".lock").open("rb") as contender:
            try:
                fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                free_between_files.append(False)
            else:
                free_between_files.append(True)
        original_report(path, **fields)

    monkeypatch.setattr(history, "report", report)
    complete = history.fetch_batch(
        argparse.Namespace(command="loop", bytes_per_second=0),
        peer,
        tmp_path,
        state,
        rows,
        "a" * 64,
    )
    assert {
        "complete": complete,
        "free_between_files": free_between_files,
        "archives_present": [history.destination(tmp_path, row).exists() for row in rows],
    } == {
        "complete": True,
        "free_between_files": [True, True, True, True],
        "archives_present": [True, True, True, True],
    }
    assert all(history.destination(tmp_path, row).read_bytes() == body for row in rows)
    assert history.read_json(state / "aggTrades-complete.json")["plan_sha256"] == "a" * 64
    assert len(peer.requests) == 2


def test_uncapped_history_download_batch_is_bounded_and_resumes_remaining_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    rows = [_row(body, date=f"{2018 + i // 12}-{i % 12 + 1:02d}") for i in range(65)]
    state = tmp_path / "manifests/public-history"
    state.mkdir(parents=True)
    peer = Peer(
        small=[_checksum(body, row) for row in rows],
        responses=[_response(body, row) for row in rows],
    )
    args = argparse.Namespace(command="loop", bytes_per_second=0)
    assert not history.fetch_batch(args, peer, tmp_path, state, rows, "b" * 64)
    assert len(peer.requests) == 64
    assert len(list(tmp_path.rglob("*.zip"))) == 64
    assert not (state / "aggTrades-complete.json").exists()
    assert history.fetch_batch(args, peer, tmp_path, state, rows, "b" * 64)
    assert len(peer.requests) == 65
    assert all(history.destination(tmp_path, row).read_bytes() == body for row in rows)


def test_rechecking_existing_archives_does_not_consume_the_uncapped_download_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    body = _zip_bytes()
    rows = [_row(body, date=f"{2018 + i // 12}-{i % 12 + 1:02d}") for i in range(65)]
    state = tmp_path / "manifests/public-history"
    state.mkdir(parents=True)
    for row in rows[:32]:
        path = history.destination(tmp_path, row)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    peer = Peer(
        small=[_checksum(body, row) for row in rows],
        responses=[_response(body, row) for row in rows[32:]],
    )
    assert history.fetch_batch(
        argparse.Namespace(command="loop", bytes_per_second=0),
        peer,
        tmp_path,
        state,
        rows,
        "c" * 64,
    )
    assert len(peer.requests) == 33
    assert all(history.destination(tmp_path, row).read_bytes() == body for row in rows)


def _dvol(rows: list[list[float | int]], cursor: int | None) -> bytes:
    return history.canonical({"jsonrpc": "2.0", "result": {"data": rows, "continuation": cursor}})


def _legacy_failed_dvol_catchup(
    root: Path, old_start: int
) -> tuple[dict[str, Any], Path, dict[Path, bytes]]:
    """Exact 5d writer: finish old pages, publish next interval, fail before its first page."""
    old_target, next_target, old_cursor = 1795482259114, 1795482272408, 1795482240000
    area = root / "public-dvol" / "BTC" / "1"
    requests = [
        {
            "currency": "BTC",
            "resolution": "1",
            "start_timestamp": old_start,
            "end_timestamp": old_target,
        },
        {
            "currency": "BTC",
            "resolution": "1",
            "start_timestamp": old_start,
            "end_timestamp": old_cursor,
        },
    ]
    responses = [
        json.loads(
            _dvol(
                [
                    [1795482250000, 51.89, 51.89, 51.89, 51.89],
                    [1795482251000, 51.89, 51.89, 51.89, 51.89],
                ],
                old_cursor,
            )
        ),
        json.loads(_dvol([[1795482139000, 51.91, 51.91, 51.91, 51.91]], None)),
    ]
    previous: dict[Path, bytes] = {}
    for request, response in zip(requests, responses, strict=True):
        path = area / f"{old_start}-{request['end_timestamp']}.json.gz"
        body = gzip.compress(
            history.canonical({"request": request, "response": response}), compresslevel=1, mtime=0
        )
        history.publish(path, body)
        previous[path] = body
    last = area / f"{old_start}-{old_cursor}.json.gz"
    state = {
        "owner": history.OWNER,
        "currency": "BTC",
        "resolution": "1",
        "start": old_start,
        "target": old_target,
        "next_end": None,
        "complete": True,
        "last_page": str(last),
        "last_page_sha256": hashlib.sha256(previous[last]).hexdigest(),
        "last_page_stat": history.fingerprint(last),
        "last_rows": 1,
        "updated_at_ms": old_target,
    }
    # 5d sync published this exact transition before HTTP/rounded-start validation.
    state.update(start=old_target + 1, target=next_target, next_end=next_target, complete=False)
    checkpoint = root / "state" / "dvol-BTC-1.json"
    history.publish(checkpoint, history.canonical(state))
    return state, checkpoint, previous


@pytest.mark.parametrize("old_start", [0, 1795482139000])
def test_legacy_failed_first_catchup_migrates_prior_latest_and_resumes_bounded_capture(
    old_start: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state, checkpoint, previous = _legacy_failed_dvol_catchup(tmp_path, old_start)
    original = checkpoint.read_bytes()
    peer = Peer()
    dvol = history.DVOL(peer, tmp_path, checkpoint.parent)
    current_first = tmp_path / "public-dvol" / "BTC" / "1" / "1795482259115-1795482272408.json.gz"
    assert not current_first.exists()
    assert not dvol.tail_path("BTC").exists()
    dvol.ensure_tail("BTC", state)
    tail = history.read_json(dvol.tail_path("BTC"))
    assert tail["target"] == 1795482259114
    assert tail["anchor"] == tail["observed_through"] == 1795482251000
    assert tail["pending_after"] == 1795482252000
    assert tail["final"] is False
    assert checkpoint.read_bytes() == original
    backup = checkpoint.parent / f"dvol-BTC-1-legacy-{hashlib.sha256(original).hexdigest()}.json"
    assert backup.read_bytes() == original
    assert all(path.read_bytes() == body for path, body in previous.items())
    assert not peer.urls
    late: list[list[float | int]] = [
        [1795482251000, 51.89, 51.89, 51.89, 51.89],
        [1795482252000, 51.89, 51.89, 51.89, 51.89],
        [1795482253000, 51.89, 51.89, 51.89, 51.89],
        *[
            [stamp, 51.88, 51.88, 51.88, 51.88]
            for stamp in range(1795482254000, 1795482270000, 1000)
        ],
    ]
    rounded: list[list[float | int]] = [
        [stamp, 51.88, 51.88, 51.88, 51.88] for stamp in range(1795482259000, 1795482270000, 1000)
    ]
    resumed = Peer(small=[_dvol(late, None), _dvol(rounded, None)])
    assert (
        history.DVOL(resumed, tmp_path, checkpoint.parent).sync("BTC", 1795482272408, max_pages=2)
        == 2
    )
    params = [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in resumed.urls]
    assert [item["start_timestamp"] for item in params] == [["1795482251000"], ["1795482259115"]]
    assert all(item["end_timestamp"] == ["1795482272408"] for item in params)
    advanced = history.read_json(checkpoint)
    assert advanced["start"] == 1795482259115
    assert advanced["target"] == 1795482272408
    assert advanced["complete"] is True
    assert advanced["next_end"] is None
    assert current_first.exists()
    assert checkpoint.parent.joinpath(backup.name).read_bytes() == original
    assert all(path.read_bytes() == body for path, body in previous.items())
    observed_tail = [
        json.loads(gzip.decompress(path.read_bytes()))["response"]["result"]["data"]
        for path in tmp_path.rglob("tail/*.json.gz")
    ]
    assert late in observed_tail


@pytest.mark.parametrize("denied_page", ["current-first", "prior-first"])
def test_legacy_migration_does_not_treat_permission_refusal_as_missing_history(
    denied_page: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state, checkpoint, previous = _legacy_failed_dvol_catchup(tmp_path, 0)
    current = tmp_path / "public-dvol" / "BTC" / "1" / "1795482259115-1795482272408.json.gz"
    if denied_page == "current-first":
        body = gzip.compress(
            history.canonical(
                {
                    "request": {
                        "currency": "BTC",
                        "resolution": "1",
                        "start_timestamp": 1795482259115,
                        "end_timestamp": 1795482272408,
                    },
                    "response": json.loads(
                        _dvol([[1795482259000, 51.88, 51.88, 51.88, 51.88]], None)
                    ),
                }
            ),
            compresslevel=1,
            mtime=0,
        )
        history.publish(current, body)
        previous[current] = body
    denied = (
        current if denied_page == "current-first" else current.with_name("0-1795482259114.json.gz")
    )
    original = checkpoint.read_bytes()
    real_read = Path.read_bytes

    def permission_refused(path: Path) -> bytes:
        if path == denied:
            raise PermissionError("controlled history page read denied")
        return real_read(path)

    monkeypatch.setattr(Path, "read_bytes", permission_refused)
    peer = Peer()
    dvol = history.DVOL(peer, tmp_path, checkpoint.parent)
    with pytest.raises(PermissionError, match="history page read denied"):
        dvol.ensure_tail("BTC", state)
    assert not dvol.tail_path("BTC").exists()
    assert not list(checkpoint.parent.glob("dvol-BTC-1-legacy-*.json"))
    assert real_read(checkpoint) == original
    assert all(real_read(path) == body for path, body in previous.items())
    assert not peer.urls


@pytest.mark.parametrize(
    ("currency", "resolution", "row"),
    [
        ("BTC", "1", [1795482259000, 51.88, 51.88, 51.88, 51.88]),
        ("BTC", "60", [1795482240000, 51.89, 51.89, 51.88, 51.88]),
        ("BTC", "1D", [1795478400000, 52.32, 52.34, 51.88, 51.88]),
        ("ETH", "1", [1795482259000, 65.5, 65.5, 65.5, 65.5]),
        ("ETH", "60", [1795482240000, 65.5, 65.5, 65.49, 65.49]),
        ("ETH", "1D", [1795478400000, 65.74, 65.74, 65.48, 65.49]),
    ],
)
def test_actual_deribit_narrow_requests_include_the_start_resolution_bucket(
    currency: str, resolution: str, row: list[float | int]
) -> None:
    # Actual keyless Linux responses: DIAG-PUBLIC-DVOL-5d4e, all six narrow requests.
    request: dict[str, Any] = {
        "currency": currency,
        "resolution": resolution,
        "start_timestamp": 1795482259115,
        "end_timestamp": 1795482272408,
    }
    payload = json.loads(_dvol([row], None))
    assert history.validate_dvol(
        payload, request["start_timestamp"], request["end_timestamp"], resolution=resolution
    ) == ([row], None)
    bucket_ms = 86_400_000 if resolution == "1D" else int(resolution) * 1000
    before_bucket = (1795482259115 // bucket_ms) * bucket_ms - 1
    with pytest.raises(history.RefusedError, match="outside requested interval"):
        history.validate_dvol(
            json.loads(_dvol([[before_bucket, *row[1:]]], None)),
            1795482259115,
            1795482272408,
            resolution=resolution,
        )


@pytest.mark.parametrize(
    ("currency", "resolution", "before", "after"),
    [
        (
            "BTC",
            "60",
            [1795482240000, 51.89, 51.89, 51.89, 51.89],
            [1795482240000, 51.89, 51.89, 51.88, 51.88],
        ),
        (
            "ETH",
            "60",
            [1795482240000, 65.5, 65.5, 65.5, 65.5],
            [1795482240000, 65.5, 65.5, 65.49, 65.49],
        ),
        (
            "ETH",
            "1D",
            [1795478400000, 65.74, 65.74, 65.48, 65.5],
            [1795478400000, 65.74, 65.74, 65.48, 65.49],
        ),
    ],
)
def test_actual_deribit_current_period_revisions_keep_both_asof_observations(
    currency: str,
    resolution: str,
    before: list[float | int],
    after: list[float | int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    initial = Peer(small=[_dvol([before], None)])
    assert (
        history.DVOL(initial, tmp_path, state, resolution=resolution).sync(currency, 1795482259114)
        == 1
    )
    original = {path: path.read_bytes() for path in tmp_path.rglob("*.json.gz")}
    revised = Peer(small=[_dvol([after], None)])
    assert (
        history.DVOL(revised, tmp_path, state, resolution=resolution).sync(currency, 1795482272408)
        == 1
    )
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(revised.urls[0]).query)
    assert params["start_timestamp"] == [str(before[0])]
    assert len(revised.urls) == 1
    assert all(path.read_bytes() == body for path, body in original.items())
    pages = [json.loads(gzip.decompress(path.read_bytes())) for path in tmp_path.rglob("*.json.gz")]
    observations = [page["response"]["result"]["data"] for page in pages]
    assert [before] in observations
    assert [after] in observations
    assert len(list(tmp_path.rglob("tail/*.json.gz"))) == 1
    tail = history.read_json(
        history.DVOL(revised, tmp_path, state, resolution=resolution).tail_path(currency)
    )
    assert tail["observed_through"] == before[0]
    assert tail["final"] is False


def test_actual_btc_late_seconds_are_revisited_from_observed_bar_not_request_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    before = [
        [1795482250000, 51.89, 51.89, 51.89, 51.89],
        [1795482251000, 51.89, 51.89, 51.89, 51.89],
    ]
    initial = Peer(small=[_dvol(before, None)])
    dvol = history.DVOL(initial, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    seeded = history.read_json(dvol.tail_path("BTC"))
    assert seeded["observed_through"] == seeded["anchor"] == 1795482251000
    assert seeded["pending_after"] == 1795482252000
    assert seeded["pending_after"] < seeded["target"]
    assert seeded["final"] is False
    late = [
        [1795482251000, 51.89, 51.89, 51.89, 51.89],
        [1795482252000, 51.89, 51.89, 51.89, 51.89],
        [1795482253000, 51.89, 51.89, 51.89, 51.89],
        *[
            [stamp, 51.88, 51.88, 51.88, 51.88]
            for stamp in range(1795482254000, 1795482270000, 1000)
        ],
    ]
    revisited = Peer(small=[_dvol(late, None)])
    assert history.DVOL(revisited, tmp_path, state).sync("BTC", 1795482272408) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(revisited.urls[0]).query)
    assert params["start_timestamp"] == ["1795482251000"]
    assert params["end_timestamp"] == ["1795482272408"]
    saved = [
        json.loads(gzip.decompress(path.read_bytes())) for path in tmp_path.rglob("tail/*.json.gz")
    ]
    assert saved[0]["response"]["result"]["data"] == late
    assert {row[0] for row in late if 1795482252000 <= row[0] <= 1795482258000} == set(
        range(1795482252000, 1795482259000, 1000)
    )
    tail = history.read_json(dvol.tail_path("BTC"))
    assert tail["observed_through"] == tail["anchor"] == 1795482269000
    assert tail["pending_after"] == 1795482270000
    assert tail["pending_after"] < tail["target"]
    assert tail["known_missing"] == []
    assert tail["final"] is False


def test_dvol_tail_keeps_anchor_until_cursor_exhaustion_and_revisits_known_holes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    initial = Peer(small=[_dvol([[1795482251000, 51.89, 51.89, 51.89, 51.89]], None)])
    dvol = history.DVOL(initial, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    latest_page = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], 1795482260000)])
    assert history.DVOL(latest_page, tmp_path, state).sync("BTC", 1795482272408, max_pages=1) == 1
    pending = history.read_json(dvol.tail_path("BTC"))
    assert pending["complete"] is False
    assert pending["next_end"] == 1795482260000
    assert pending["anchor"] == pending["observed_through"] == 1795482251000
    older_rows: list[list[float | int]] = [
        [stamp, 51.88, 51.88, 51.88, 51.88] for stamp in range(1795482251000, 1795482261000, 1000)
    ]
    older = Peer(small=[_dvol(older_rows, None)])
    assert history.DVOL(older, tmp_path, state).sync("BTC", 1795482272408, max_pages=1) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(older.urls[0]).query)
    assert params["end_timestamp"] == ["1795482260000"]
    exhausted = history.read_json(dvol.tail_path("BTC"))
    assert exhausted["complete"] is True
    assert exhausted["observed_through"] == 1795482269000
    assert exhausted["known_missing"] == [[1795482261000, 1795482268000]]
    assert exhausted["anchor"] == 1795482261000
    filled: list[list[float | int]] = [
        [stamp, 51.88, 51.88, 51.88, 51.88] for stamp in range(1795482261000, 1795482270000, 1000)
    ]
    refill = Peer(small=[_dvol(filled, None)])
    assert history.DVOL(refill, tmp_path, state).sync("BTC", 1795482280000, max_pages=1) == 1
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(refill.urls[0]).query)[
        "start_timestamp"
    ] == ["1795482261000"]
    repaired = history.read_json(dvol.tail_path("BTC"))
    assert repaired["known_missing"] == []
    assert repaired["anchor"] == 1795482269000
    assert repaired["final"] is False


def test_dvol_one_page_budget_alternates_pending_tail_and_historical_backfill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    first = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], 1795482260000)])
    assert history.DVOL(first, tmp_path, state).sync("BTC", 1795482272408, max_pages=1) == 1
    tail = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], None)])
    assert history.DVOL(tail, tmp_path, state).sync("BTC", 1795482280000, max_pages=1) == 1
    tail_params = urllib.parse.parse_qs(urllib.parse.urlsplit(tail.urls[0]).query)
    assert tail_params["start_timestamp"] == ["1795482269000"]
    old = Peer(small=[_dvol([[1795482259000, 51.88, 51.88, 51.88, 51.88]], 1795482250000)])
    assert history.DVOL(old, tmp_path, state).sync("BTC", 1795482280000, max_pages=1) == 1
    old_params = urllib.parse.parse_qs(urllib.parse.urlsplit(old.urls[0]).query)
    assert old_params["start_timestamp"] == ["0"]
    assert old_params["end_timestamp"] == ["1795482260000"]
    assert len(first.urls) == len(tail.urls) == len(old.urls) == 1
    main = history.read_json(state / "dvol-BTC-1.json")
    assert main["target"] == 1795482272408
    assert main["next_end"] == 1795482250000
    assert main["complete"] is False


def test_dvol_first_page_interior_hole_is_retained_without_inventing_earlier_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    first = Peer(
        small=[
            _dvol(
                [
                    [1795482251000, 51.89, 51.89, 51.89, 51.89],
                    [1795482253000, 51.89, 51.89, 51.89, 51.89],
                ],
                None,
            )
        ]
    )
    dvol = history.DVOL(first, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    seed = history.read_json(dvol.tail_path("BTC"))
    assert seed["start"] == 1795482251000
    assert seed["anchor"] == 1795482252000
    assert seed["known_missing"] == [[1795482252000, 1795482252000]]
    assert seed["observed_through"] == 1795482253000
    # A later partial answer may fill an older hole while omitting the known latest bar.
    partial = Peer(small=[_dvol([[1795482252000, 51.89, 51.89, 51.89, 51.89]], None)])
    assert history.DVOL(partial, tmp_path, state).sync("BTC", 1795482272408) == 1
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(partial.urls[0]).query)
    assert params["start_timestamp"] == ["1795482252000"]
    tail = history.read_json(dvol.tail_path("BTC"))
    assert tail["observed_through"] == 1795482253000
    assert tail["known_missing"] == [[1795482253000, 1795482253000]]
    assert tail["anchor"] == 1795482253000
    assert tail["final"] is False


def test_dvol_tail_page_before_cursor_commit_recovers_same_immutable_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    state = tmp_path / "state"
    initial = Peer(small=[_dvol([[1795482251000, 51.89, 51.89, 51.89, 51.89]], None)])
    dvol = history.DVOL(initial, tmp_path, state)
    assert dvol.sync("BTC", 1795482259114) == 1
    real_publish = history.publish

    def refused(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path == dvol.tail_path("BTC"):
            value = json.loads(body)
            if value["complete"] and value["target"] == 1795482272408:
                raise OSError("controlled tail cursor publication failure")
        real_publish(path, body, replace=replace)

    monkeypatch.setattr(history, "publish", refused)
    late = Peer(small=[_dvol([[1795482269000, 51.88, 51.88, 51.88, 51.88]], None)])
    with pytest.raises(OSError, match="tail cursor publication"):
        history.DVOL(late, tmp_path, state).sync("BTC", 1795482272408)
    pending = history.read_json(dvol.tail_path("BTC"))
    assert pending["complete"] is False
    assert pending["anchor"] == 1795482251000
    pages = {path: path.read_bytes() for path in tmp_path.rglob("tail/*.json.gz")}
    assert len(pages) == 1
    monkeypatch.setattr(history, "publish", real_publish)
    recovered = Peer()
    assert history.DVOL(recovered, tmp_path, state).sync("BTC", 1795482272408) == 1
    assert not recovered.urls
    assert all(path.read_bytes() == body for path, body in pages.items())
    assert history.read_json(dvol.tail_path("BTC"))["complete"] is True


def test_dvol_uses_actual_backwards_end_timestamp_cursor_and_compressed_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    peer = Peer(small=[_dvol([[1500, 50, 52, 49, 51]], 1000), _dvol([[500, 45, 47, 44, 46]], None)])
    state = tmp_path / "state"
    assert history.DVOL(peer, tmp_path, state).sync("BTC", 2000) == 2
    params = [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in peer.urls]
    assert [value["end_timestamp"] for value in params] == [["2000"], ["1000"]]
    assert all(
        value["start_timestamp"] == ["0"] and value["resolution"] == ["1"] for value in params
    )
    saved = [
        json.loads(gzip.decompress(path.read_bytes()))
        for path in sorted(tmp_path.rglob("*.json.gz"))
    ]
    assert {page["request"]["end_timestamp"] for page in saved} == {1000, 2000}
    assert history.read_json(state / "dvol-BTC-1.json")["complete"] is True
    assert history.DVOL(Peer(), tmp_path, state).sync("BTC", 2000) == 0
    incremental = Peer(small=[_dvol([[2500, 50, 52, 49, 51]], None)])
    assert history.DVOL(incremental, tmp_path, state).sync("BTC", 3000) == 1
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(incremental.urls[0]).query)[
        "start_timestamp"
    ] == ["1000"]


def test_dvol_page_publication_recovers_before_missing_cursor_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(monkeypatch)
    real_publish = history.publish
    state = tmp_path / "state"
    checkpoint = state / "dvol-ETH-1.json"

    def refused(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path == checkpoint and json.loads(body).get("complete"):
            raise OSError("controlled cursor publication failure")
        real_publish(path, body, replace=replace)

    monkeypatch.setattr(history, "publish", refused)
    peer = Peer(small=[_dvol([[500, 45, 47, 44, 46]], None)])
    with pytest.raises(OSError, match="cursor publication"):
        history.DVOL(peer, tmp_path, state).sync("ETH", 1000)
    assert history.read_json(checkpoint)["complete"] is False
    assert len(list(tmp_path.rglob("*.json.gz"))) == 1
    monkeypatch.setattr(history, "publish", real_publish)
    recovered = Peer()
    assert history.DVOL(recovered, tmp_path, state).sync("ETH", 1000) == 1
    assert not recovered.urls
    assert history.read_json(checkpoint)["complete"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"result": {"data": [[500, 45, 47, 44, 46]], "continuation": 1000}},
        {"result": {"data": [[500, 45, 47, 44, 46], [500, 45, 47, 44, 46]], "continuation": None}},
        {"result": {"data": [[500, 45, 44, 47, 46]], "continuation": None}},
        {"result": {"data": [[500, 45, float("nan"), 44, 46]], "continuation": None}},
        {"result": {"data": [], "continuation": 500}},
    ],
)
def test_dvol_rejects_nonprogress_duplicate_nonfinite_or_invalid_wire_candles(
    payload: object,
) -> None:
    with pytest.raises(history.RefusedError):
        history.validate_dvol(payload, 0, 1000)


def test_public_http_honors_429_retry_after_before_next_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = Message()
    headers["Retry-After"] = "720"
    refused = urllib.error.HTTPError(history.DVOL_URL, 429, "rate limited", headers, None)
    response = Response(b"{}")
    replies: list[Response | urllib.error.HTTPError] = [refused, response]
    delays: list[float] = []

    def open_peer(_request: object, *, timeout: int) -> Response:
        assert timeout == 30
        value = replies.pop(0)
        if isinstance(value, urllib.error.HTTPError):
            raise value
        return value

    monkeypatch.setattr(history, "wait", delays.append)
    monkeypatch.setattr(history, "monotonic_s", lambda: 0.0)
    monkeypatch.setattr(history, "utc_ms", lambda: 0)
    monkeypatch.setattr(urllib.request, "urlopen", open_peer)
    assert history.PublicHTTP().small(history.DVOL_URL) == b"{}"
    assert delays == [0.0, 720.0]
