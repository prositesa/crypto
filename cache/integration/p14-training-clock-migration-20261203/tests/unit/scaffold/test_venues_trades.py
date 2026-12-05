"""The trade history of deploy/router/venues.py (HISTORY-DESIGN 2.3-2.6, 3.1-3.4 with the formats
measured on 2026-11-27): Bybit day files, OKX module-1 monthly files and Kraken executions units,
crypto USDT/USDC perpetuals only, on a real history disk of the test filesystem.

Linux legs only. The archive root passes the real guard (history_disk); the network is a scripted
in-process transport that records every request and answers with the measured shapes (Range,
multipart ETags, Content-MD5, continuation tokens). Time is the controlled archive Clock.
"""

from __future__ import annotations

import ast
import base64
import calendar
import datetime
import gzip
import hashlib
import http.client
import io
import json
import logging
import os
import struct
import threading
import urllib.parse
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import history_move, venues

from tests.unit.scaffold.test_venues_okx_funding_patch import (
    Clock,
    HistoryDisk,
    history_disk,
    packed,
    use_disk,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[3]
B1 = (
    "timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,"
    "foreignNotional"
)
B2 = B1 + ",RPI"
O1 = "instrument_name,trade_id,side,price,size,created_time"
O2 = O1 + ",source"
BYBIT_FILES = "https://public.bybit.com/trading/"
OKX_FILES = "https://static.okx.com/cdn/okex/traderecords/trades/monthly/"
OKX_LISTING = "https://www.okx.com/api/v5/public/market-data-history"
KRAKEN_TRADES = "https://futures.kraken.com/api/history/v3/market/"
JAN_2022_UTC8 = 1_640_966_400_000  # 2022-01-01 00:00 UTC+8 (= 2021-12-31 16:00 UTC)


def ms(year: int, month: int, day: int, hour: int = 0) -> int:
    return calendar.timegm((year, month, day, hour, 0, 0)) * 1000


TODAY = ms(2026, 11, 25)  # the controlled Clock starts at 2026-11-25 00:00 UTC


class EndLoop(BaseException):
    """Ends a loop at a chosen wait."""


@dataclass(frozen=True)
class Fs:
    """A statvfs reading (the three fields the reserve guard reads)."""

    f_frsize: int
    f_blocks: int
    f_bavail: int


@dataclass
class Answer:
    status: int
    head: dict[str, str]
    body: bytes = b""
    cut: int | None = None  # deliver this many body bytes, then the connection breaks


@dataclass
class Net:
    """venues.transport replaced: routes by URL prefix, records (method, url, headers)."""

    routes: list[tuple[str, Callable[[str, str, dict[str, str]], Answer]]] = field(
        default_factory=list
    )
    calls: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)

    def route(self, prefix: str, handler: Callable[[str, str, dict[str, str]], Answer]) -> None:
        self.routes.insert(0, (prefix, handler))

    def __call__(
        self,
        method: str,
        url: str,
        headers: dict[str, Any],
        timeout: float,
        sink: Callable[[bytes], None] | None = None,
        on_head: Callable[[int, dict[str, Any]], None] | None = None,
    ) -> tuple[int, dict[str, Any], bytes]:
        assert timeout > 0
        self.calls.append((method, url, dict(headers)))
        handler = next((h for prefix, h in self.routes if url.startswith(prefix)), None)
        assert handler is not None, f"unexpected request {method} {url}"
        answer = handler(method, url, dict(headers))
        if on_head is not None:
            on_head(answer.status, dict(answer.head))
        if method == "HEAD":
            return answer.status, dict(answer.head), b""
        body = answer.body if answer.cut is None else answer.body[: answer.cut]
        if sink is None or answer.status not in (200, 206):
            return answer.status, dict(answer.head), body
        for start in range(0, len(body), 4096):
            sink(body[start : start + 4096])
        if answer.cut is not None:
            raise venues.NetError("ConnectionResetError: scripted break")
        return answer.status, dict(answer.head), b""

    def urls(self, prefix: str = "") -> list[str]:
        return [url for _method, url, _headers in self.calls if url.startswith(prefix)]


def file_answer(body: bytes, headers: dict[str, str], *, etag: str, **extra: str) -> Answer:
    """A CDN file answer that honours Range like public.bybit.com and static.okx.com (measured)."""
    head = {"content-length": str(len(body)), "etag": f'"{etag}"'} | extra
    wanted = headers.get("Range")
    if wanted is None:
        return Answer(200, head, body)
    start = int(wanted.removeprefix("bytes=").removesuffix("-"))
    head |= {
        "content-length": str(len(body) - start),
        "content-range": f"bytes {start}-{len(body) - 1}/{len(body)}",
    }
    return Answer(206, head, body[start:])


def json_answer(data: object) -> Answer:
    return Answer(200, {"content-type": "application/json"}, json.dumps(data).encode())


@pytest.fixture
def disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> HistoryDisk:
    made = history_disk(tmp_path)
    use_disk(monkeypatch, made)
    monkeypatch.setattr(venues, "CLOCK", Clock())
    monkeypatch.setattr(
        venues,
        "RESERVE",
        venues.ReserveGuard(
            statvfs=lambda _path: SimpleNamespace(f_frsize=1, f_blocks=10**12, f_bavail=8 * 10**11)
        ),
    )
    return made


@pytest.fixture
def net(disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch) -> Net:
    del disk
    scripted = Net()
    monkeypatch.setattr(venues, "transport", scripted)
    return scripted


def tree(folder: Path) -> list[tuple[str, int]]:
    return sorted(
        (str(path.relative_to(folder)), path.lstat().st_size) for path in folder.rglob("*")
    )


# ---------------------------------------------------------------- Bybit


def bybit_text(
    symbol: str,
    day: int,
    rows: int,
    *,
    header: str = B2,
    descending: bool = False,
    integer: bool = False,
    noise: bool = False,
) -> str:
    """A trading-archive day in a measured form: fraction or integer seconds, either order."""
    lines = []
    for i in range(rows):
        second = day // 1000 + 3 * i
        stamp = f"{second}" if integer or i == rows // 2 else f"{second}.{i % 9 + 1}"
        match = hashlib.sha256(f"{symbol}{day}{i}".encode()).hexdigest()[:32] if noise else f"m{i}"
        line = f"{stamp},{symbol},{'Buy' if i % 2 else 'Sell'},0.001,60000.50,PlusTick,{match}"
        line += ",6.000050e+01,0.001,60.0005"
        lines.append(line + (",0" if header == B2 else ""))
    if descending:
        lines.reverse()
    return header + "\n" + "".join(line + "\n" for line in lines)


def gz(text: str) -> bytes:
    return gzip.compress(text.encode("ascii"), mtime=0)


def md5(body: bytes) -> str:
    return hashlib.md5(body, usedforsecurity=False).hexdigest()


def write_gz(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "BTCUSDT2026-11-20.csv.gz"
    path.write_bytes(gz(text))
    return path


def test_bybit_plan_is_crypto_usdt_usdc_from_the_probe_to_the_delisting_newest_first() -> None:
    now = ms(2020, 4, 1, 12)
    first = ms(2020, 3, 25, 10)
    usdt = {"settle": "USDT", "quote": "USDT"}
    universe: dict[str, Any] = {
        "BTCUSDT": {"status": "Trading", "first": first, "symbolType": ""} | usdt,
        "OLDUSDT": {"status": "Closed", "first": ms(2020, 3, 20), "symbolType": ""}
        | usdt
        | {"delivery": ms(2020, 3, 28, 13)},
        "NEWUSDT": {"status": "Trading", "first": None, "symbolType": "", "launch": 1514764800000}
        | usdt,
        "NEVERUSDT": {"status": "Closed", "first": -1, "symbolType": ""} | usdt,
        "MEMEUSDT": {"status": "Trading", "first": ms(2020, 3, 30), "symbolType": "innovation"}
        | usdt,
        "AAPLUSDT": {"status": "Trading", "first": first, "symbolType": "stock"} | usdt,
        "BTCPERP": {"status": "Trading", "first": ms(2020, 3, 31), "symbolType": ""}
        | {"settle": "USDC", "quote": "USDC"},
        "XRPUSDT": {"status": "Trading", "first": ms(2020, 3, 31), "symbolType": ""},
    }
    rows, info = venues.bybit_trade_plan(universe, now, venues.Scope("bybit", "", None))
    pairs = [
        ("BTCPERP", 31),
        ("BTCUSDT", 31),
        ("MEMEUSDT", 31),
        ("XRPUSDT", 31),
        ("BTCUSDT", 30),
        ("MEMEUSDT", 30),
        ("BTCUSDT", 29),
        *((symbol, day) for day in (28, 27, 26, 25) for symbol in ("BTCUSDT", "OLDUSDT")),
    ]
    assert [row["key"] for row in rows] == [
        f"bybit/trades/{symbol}/{symbol}2020-03-{day:02d}.csv.gz" for symbol, day in pairs
    ]
    assert info["excluded"] == {"AAPLUSDT": "bybit-symbolType:stock"}
    assert info["unprobed"] == ["NEWUSDT"]
    assert info["class_rules"] == {"bybit-symbolType:empty": 4, "bybit-symbolType:innovation": 1}
    klines = {row["symbol"] for row in venues.bybit_plans(universe, now)["klines_1m"]}
    assert klines == {"BTCUSDT", "OLDUSDT", "MEMEUSDT", "XRPUSDT"}  # USDT scope, crypto only
    narrowed, _ = venues.bybit_trade_plan(universe, now, venues.Scope("bybit", "2020-04", None))
    assert narrowed == []
    rolled, _ = venues.bybit_trade_plan(universe, now, venues.Scope("bybit", "", 2021))
    assert rolled == []


def test_no_folder_is_made_at_or_above_a_root_gone_after_the_guard(
    disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated review (data-safety 6): the writes under the root (write_atomic,
    append_line, Ledger.add, an archive download, a trade unit) ran mkdir(parents=True) after the
    guard, so a disk that detached between the two, leaving the bare mount point, got the root
    and its folders made again on the device below the mount (the NVMe). Only the missing folders
    strictly below the existing root are made; the NVMe run dir keeps its parents=True."""
    monkeypatch.setattr(venues, "require_guard", lambda: None)  # the guard passed just before
    venues.append_line(disk.root / "manifests" / "x.jsonl", {"a": 1})
    assert (disk.root / "manifests" / "x.jsonl").exists()
    detached = disk.root.parent / "detached"
    disk.root.rename(detached)  # the disk went away: the bare mount point is left
    with pytest.raises(venues.GuardError, match="root-missing"):
        venues.append_line(disk.root / "bybit" / "trades" / "x.jsonl", {"a": 1})
    with pytest.raises(venues.GuardError, match="root-missing"):
        venues.write_atomic(disk.root / "manifests" / "y.json", b"{}")
    assert not disk.root.exists()
    detached.rename(disk.root)
    state = disk.run / "deep" / "state.json"
    venues.write_atomic(state, b"{}")  # outside the root: its parents are made as before
    assert state.read_bytes() == b"{}"


def test_the_non_trade_history_of_bybit_and_okx_is_crypto_only_too(disk: HistoryDisk) -> None:
    """PR2 integrated review (data-safety 2), coordinator's ruling: decision 1 of
    DATA-TOOLS-DESIGN-ANSWERS-20261127 (crypto only) covers the non-trade history too, as mirror
    applies it to Binance. Bybit planned 1m klines, funding and 1h open interest for every USDT
    perpetual (stock, ETF, commodity and forex ones, XAUTUSDT and PAXGUSDT too) and OKX open
    interest for every USDT swap whatever its instCategory. They get no new non-trade file (the
    files already held stay, nothing deletes them), and the summaries name each one with its
    rule."""
    del disk
    now = ms(2026, 11, 25, 12)
    usdt = {"settle": "USDT", "quote": "USDT", "status": "Trading", "first": ms(2026, 9, 1)}
    bybit: dict[str, Any] = {
        "BTCUSDT": usdt | {"symbolType": ""},
        "MEMEUSDT": usdt | {"symbolType": "innovation"},
        "OLDUSDT": usdt,  # a kept entry without symbolType: crypto by its rule
        "AAPLUSDT": usdt | {"symbolType": "stock"},
        "EURUSDT": usdt | {"symbolType": "forex"},
        "XAUTUSDT": usdt | {"symbolType": ""},
        "PAXGUSDT": usdt | {"symbolType": ""},
    }
    plans = venues.bybit_plans(bybit, now)
    for ds in venues.BYBIT_DATASETS:
        assert {row["symbol"] for row in plans[ds.name]} == {"BTCUSDT", "MEMEUSDT", "OLDUSDT"}
    assert venues.bybit_data_excluded(bybit) == {
        "AAPLUSDT": "bybit-symbolType:stock",
        "EURUSDT": "bybit-symbolType:forex",
        "PAXGUSDT": "tokenized-gold",
        "XAUTUSDT": "tokenized-gold",
    }
    swap = {"listTime": ms(2026, 9, 1), "oi1h_from": ms(2026, 11, 20)}
    okx: dict[str, Any] = {
        "BTC-USDT-SWAP": swap | {"category": "1"},
        "OLD-USDT-SWAP": swap | {"category": ""},  # no category kept: crypto by its rule
        "AAPL-USDT-SWAP": swap | {"category": "3"},
        "XAUT-USDT-SWAP": swap | {"category": "1"},
    }
    oi = venues.okx_oi_plans(okx, now)
    for ds in venues.OKX_REST_DATASETS:
        assert {row["symbol"] for row in oi[ds.name]} == {"BTC-USDT-SWAP", "OLD-USDT-SWAP"}
    assert venues.okx_oi_excluded(okx) == {
        "AAPL-USDT-SWAP": "okx-instCategory:3",
        "XAUT-USDT-SWAP": "tokenized-gold",
    }


def test_bybit_universe_takes_usdc_and_records_class_settle_and_quote(
    disk: HistoryDisk, net: Net
) -> None:
    del disk

    def instrument(
        symbol: str, settle: str, kind: str = "", contract: str = "LinearPerpetual"
    ) -> dict[str, str]:
        return {
            "symbol": symbol,
            "contractType": contract,
            "status": "Trading",
            "settleCoin": settle,
            "quoteCoin": settle,
            "symbolType": kind,
            "launchTime": "1700000000000",
        }

    live = [
        instrument("BTCUSDT", "USDT"),
        instrument("BTCPERP", "USDC"),
        instrument("AAPLUSDT", "USDT", "stock"),
        instrument("BTCUSD", "BTC", contract="InversePerpetual"),
        instrument("BTC-26DEC26", "USDT", contract="LinearFutures"),
    ]
    closed = [instrument("OLDUSDT", "USDT") | {"status": "Closed", "deliveryTime": "1710000000000"}]

    def api(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if "/v5/market/instruments-info" in url:
            status = query.get("status", [""])[0]
            rows = {"": live, "Closed": closed}.get(status, [])
            return json_answer({"retCode": 0, "result": {"list": rows, "nextPageCursor": ""}})
        assert "/v5/market/kline" in url
        older = "end" in query
        candles = [] if older else [["1700000000000", "1", "1", "1", "1", "1", "1"]]
        return json_answer({"retCode": 0, "result": {"list": candles}})

    net.route("https://api.bybit.com/", api)
    universe = venues.bybit_universe(venues.Ctx())
    assert set(universe) == {"BTCUSDT", "BTCPERP", "AAPLUSDT", "OLDUSDT"}
    assert (universe["BTCPERP"]["settle"], universe["BTCPERP"]["quote"]) == ("USDC", "USDC")
    assert universe["AAPLUSDT"]["symbolType"] == "stock"
    assert all(entry["first"] == 1700000000000 for entry in universe.values())
    plans = venues.bybit_plans(universe, TODAY)
    assert "BTCPERP" not in {row["symbol"] for row in plans["funding"]}
    rows, info = venues.bybit_trade_plan(universe, TODAY, venues.Scope("bybit", "", None))
    assert {row["key"].split("/")[2] for row in rows} == {"BTCUSDT", "BTCPERP", "OLDUSDT"}
    assert info["excluded"] == {"AAPLUSDT": "bybit-symbolType:stock"}


@pytest.mark.parametrize(
    ("day", "header", "descending", "integer"),
    [
        (ms(2021, 6, 15), B1, True, False),  # newest row first, fraction seconds
        (ms(2021, 12, 6), B1, True, False),  # the last descending day
        (ms(2021, 12, 7), B1, False, True),  # ascending integer seconds
        (ms(2022, 12, 20), B1, False, True),
        (ms(2022, 12, 21), B1, False, False),  # ascending fraction seconds
        (ms(2026, 11, 20), B2, False, False),  # RPI column from 2025-04-03
    ],
)
def test_bybit_check_accepts_every_measured_era_and_header_form(
    tmp_path: Path, day: int, header: str, descending: bool, integer: bool
) -> None:
    text = bybit_text("BTCUSDT", day, 50, header=header, descending=descending, integer=integer)
    found = venues.bybit_trades_check(day)(write_gz(tmp_path, text))
    assert found["header"] == ("B2" if header == B2 else "B1")
    assert found["rows"] == 50
    first, last = float(found["first_ts"]), float(found["last_ts"])
    assert first > last if descending else first < last


def test_bybit_check_accepts_a_header_only_day_and_a_last_line_without_newline(
    tmp_path: Path,
) -> None:
    day = ms(2026, 11, 20)
    check = venues.bybit_trades_check(day)
    assert check(write_gz(tmp_path, B2 + "\n")) == {"header": "B2", "rows": 0}
    text = bybit_text("BTCUSDT", day, 3)
    assert check(write_gz(tmp_path, text.removesuffix("\n")))["rows"] == 3


# The first two and the last two data lines of the four Bybit files downloaded whole on 2026-11-27
# (one of each era, B1 and B2 with RPI 0, equal neighbouring timestamps included).
WHOLE_BYBIT_FILES = {
    "XTZUSDT 2020-12-15": (
        ms(2020, 12, 15),
        B1,
        (
            "1608076708.5925,XTZUSDT,Buy,0.1,2.234,PlusTick,7a41ae74-5c85-570e-8d01-8703e3b3ca48,"
            "22340000.0,0.1,0.2234"
        ),
        (
            "1608076511.6997,XTZUSDT,Sell,0.1,2.233,MinusTick,40fd7caf-9ce7-5c53-8758-d3b1dc0ad3fb,"
            "22330000.0,0.1,0.2233"
        ),
        (
            "1607990460.5358,XTZUSDT,Buy,75.6,2.228,PlusTick,c6440f52-837a-5bb7-9687-3835bb05e434,"
            "16843680000.0,75.6,168.4368"
        ),
        (
            "1607990405.4374,XTZUSDT,Buy,1.2,2.226,MinusTick,1c10a16f-ac71-5ae5-b4db-13a64749d878,"
            "267119999.99999997,1.2,2.6712"
        ),
    ),
    "BTCUSDT 2021-06-15": (
        ms(2021, 6, 15),
        B1,
        (
            "1623801599.6006,BTCUSDT,Buy,0.03,40140.5,ZeroMinusTick,60088904-df42-5244-b99e-e06256aa632e,"
            "120421499999.99998,0.03,1204.215"
        ),
        (
            "1623801597.5526,BTCUSDT,Buy,0.03,40140.5,PlusTick,9c577945-bbeb-54a2-b2b0-bc4f55a63886,"
            "120421499999.99998,0.03,1204.215"
        ),
        (
            "1623715201.2674,BTCUSDT,Sell,0.146,40494.0,MinusTick,18e0e59d-cef3-58c6-bb8c-7b2f6bfba85e,"
            "591212400000.0,0.146,5912.124"
        ),
        (
            "1623715201.0913,BTCUSDT,Buy,0.046,40494.5,MinusTick,c8eb9f6e-c96b-53a1-bed9-0391a9804499,"
            "186274700000.0,0.046,1862.747"
        ),
    ),
    "XTZUSDT 2022-06-15": (
        ms(2022, 6, 15),
        B1,
        (
            "1655251207,XTZUSDT,Sell,1,1.446,ZeroMinusTick,3d1ba02a-360b-51c5-9b2a-3414937c5e6e,"
            "1.446e+08,1,1.446"
        ),
        (
            "1655251207,XTZUSDT,Sell,108.2,1.446,ZeroMinusTick,2484ccfc-65ce-53ae-84c6-08d0657a8b4c,"
            "1.564572e+10,108.2,156.4572"
        ),
        (
            "1655337565,XTZUSDT,Buy,26.1,1.527,MinusTick,7183b13e-2b3b-5582-b2d0-21c89e1be87c,"
            "3.98547e+09,26.1,39.8547"
        ),
        (
            "1655337576,XTZUSDT,Buy,69,1.528,PlusTick,0296121d-e35f-5d3f-9572-93ebe00c6c32,"
            "1.05432e+10,69,105.432"
        ),
    ),
    "XTZUSDT 2025-06-15": (
        ms(2025, 6, 15),
        B2,
        (
            "1749945605.3996,XTZUSDT,Buy,52.1,0.5590,MinusTick,ff582028-9fee-5836-a636-372d97b5d9bb,"
            "2.9123900000000005e+09,52.1,29.123900000000003,0"
        ),
        (
            "1749945605.3996,XTZUSDT,Buy,6.5,0.5590,ZeroMinusTick,fe9fe50d-1b16-53ea-99fc-342ad5007db4,"
            "3.6335e+08,6.5,3.6335,0"
        ),
        (
            "1750031955.6684,XTZUSDT,Buy,13.4,0.5604,PlusTick,3569e95f-de36-5a23-83a7-78e35b4c67d7,"
            "7.50936e+08,13.4,7.50936,0"
        ),
        (
            "1750031955.6684,XTZUSDT,Buy,9.9,0.5604,ZeroPlusTick,74895cdd-7489-532d-9513-2e9c3c319759,"
            "5.547960000000001e+08,9.9,5.547960000000001,0"
        ),
    ),
}


@pytest.mark.parametrize("name", sorted(WHOLE_BYBIT_FILES))
def test_bybit_check_accepts_the_lines_of_the_files_measured_whole_in_every_era(
    tmp_path: Path, name: str
) -> None:
    day, header, *lines = WHOLE_BYBIT_FILES[name]
    path = write_gz(tmp_path, header + "\n" + "".join(line + "\n" for line in lines))
    found = venues.bybit_trades_check(day)(path)
    assert found == {
        "header": "B2" if header == B2 else "B1",
        "rows": 4,
        "first_ts": lines[0].split(",", 1)[0],
        "last_ts": lines[-1].split(",", 1)[0],
    }


def _swap_side(text: str) -> str:
    head, first, rest = text.split("\n", 2)
    return "\n".join([head, first.replace(",Sell,", ",sell,"), rest])


def _short_row(text: str) -> str:
    lines = text.split("\n")
    lines[10] = lines[10].rsplit(",", 1)[0]
    return "\n".join(lines)


def _cancelling_rows(text: str) -> str:
    """One line with a column too many and one with a column too few: the total comma count of
    the file stays right, every line's count does not."""
    lines = text.split("\n")
    lines[5] += ",extra"
    lines[10] = lines[10].rsplit(",", 1)[0]
    return "\n".join(lines)


REFUSED_FORMS: dict[str, tuple[int, Callable[[int], str]]] = {
    "unknown header": (
        ms(2026, 11, 20),
        lambda d: bybit_text("BTCUSDT", d, 20).replace(B2, "time,symbol,side", 1),
    ),
    "ascending before 2021-12-07": (ms(2021, 6, 15), lambda d: bybit_text("BTCUSDT", d, 20)),
    "fraction in the integer era": (ms(2022, 6, 15), lambda d: bybit_text("BTCUSDT", d, 20)),
    "fraction on the last integer day": (ms(2022, 12, 20), lambda d: bybit_text("BTCUSDT", d, 20)),
    "descending on the first ascending day": (
        ms(2021, 12, 7),
        lambda d: bybit_text("BTCUSDT", d, 20, descending=True, integer=True),
    ),
    "descending after 2022-12-20": (
        ms(2026, 11, 20),
        lambda d: bybit_text("BTCUSDT", d, 20, descending=True),
    ),
    "a line with another column count": (
        ms(2026, 11, 20),
        lambda d: _short_row(bybit_text("BTCUSDT", d, 20)),
    ),
    "two lines whose column counts cancel out": (
        ms(2026, 11, 20),
        lambda d: _cancelling_rows(bybit_text("BTCUSDT", d, 20)),
    ),
    "a blank last line (a form never measured)": (
        ms(2026, 11, 20),
        lambda d: bybit_text("BTCUSDT", d, 20) + "\n",
    ),
    "a side that is not Buy or Sell": (
        ms(2026, 11, 20),
        lambda d: _swap_side(bybit_text("BTCUSDT", d, 20)),
    ),
}


@pytest.mark.parametrize("case", sorted(REFUSED_FORMS))
def test_bybit_check_refuses_a_form_that_was_not_measured(tmp_path: Path, case: str) -> None:
    day, make = REFUSED_FORMS[case]
    with pytest.raises(venues.Refused):
        venues.bybit_trades_check(day)(write_gz(tmp_path, make(day)))


def test_bybit_check_reports_a_broken_gzip_stream_as_damage_not_as_a_format(
    tmp_path: Path,
) -> None:
    day = ms(2026, 11, 20)
    path = write_gz(tmp_path, bybit_text("BTCUSDT", day, 200, noise=True))
    path.write_bytes(path.read_bytes()[:-20])
    with pytest.raises(venues.DataError) as caught:
        venues.bybit_trades_check(day)(path)
    assert not isinstance(caught.value, venues.Refused)


def bybit_row(day: int, symbol: str = "BTCUSDT") -> dict[str, Any]:
    return {"key": venues.bybit_trade_key(symbol, day)}


def bybit_url(day: int, symbol: str = "BTCUSDT") -> str:
    return f"{BYBIT_FILES}{symbol}/{symbol}{venues.ymd(day)}.csv.gz"


@pytest.mark.parametrize(
    ("etag", "length", "outcome", "checksum"),
    [
        ("single", None, "ok", "etag"),  # a single-part ETag is the file's MD5: checked
        ("wrong", None, "failed", None),  # an MD5 that does not match refuses every try
        ("multipart", None, "ok", "none"),  # '<hex>-N' carries no MD5: length only
        ("multipart", "+5", "failed", None),  # Content-Length that does not match
        ("multipart", "absent", "failed", None),  # Bybit is verified by Content-Length
    ],
)
def test_bybit_file_md5_on_single_part_etag_and_content_length(
    disk: HistoryDisk, net: Net, etag: str, length: str | None, outcome: str, checksum: str | None
) -> None:
    day = ms(2026, 11, 20)
    body = gz(bybit_text("BTCUSDT", day, 30))
    tag = {"single": md5(body), "wrong": md5(b"other"), "multipart": md5(body) + "-3"}[etag]

    def serve(_method: str, _url: str, headers: dict[str, str]) -> Answer:
        answer = file_answer(body, headers, etag=tag)
        if length == "+5":
            answer.head["content-length"] = str(len(body) + 5)
        elif length == "absent":
            del answer.head["content-length"]
        return answer

    net.route(BYBIT_FILES, serve)
    files = venues.TradeFiles.open("bybit")
    assert venues.bybit_trade_unit(venues.Ctx(), files, bybit_row(day)) == outcome
    files.close()
    dest = disk.root / "bybit" / "trades" / "BTCUSDT" / "BTCUSDT2026-11-20.csv.gz"
    assert not list(disk.root.rglob("*.part"))
    if outcome == "ok":
        assert dest.read_bytes() == body
        saved = venues.Ledger("bybit", "trades").get(bybit_row(day)["key"])
        assert saved is not None
        assert (saved["checksum"], saved["md5"], saved["header"], saved["rows"]) == (
            checksum,
            md5(body),
            "B2",
            30,
        )
    else:
        assert not dest.exists()
        assert len(net.calls) == venues.FILE_TRIES


def test_bybit_404_is_recorded_absent_and_asked_again_by_its_age(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    young, old = ms(2026, 11, 20), ms(2026, 10, 1)
    present: set[int] = set()

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        day = young if url == bybit_url(young) else old
        if day not in present:
            return Answer(404, {"content-length": "0"})
        body = gz(bybit_text("BTCUSDT", day, 5))
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    files = venues.TradeFiles.open("bybit")
    ctx = venues.Ctx()
    for day in (young, old):
        assert venues.bybit_trade_unit(ctx, files, bybit_row(day)) == "absent"
    assert net.urls() == [bybit_url(young), bybit_url(old)]
    for day in (young, old):  # younger than 10 days: asked every pass; older: once a month
        assert venues.bybit_trade_unit(ctx, files, bybit_row(day)) == "absent"
    assert net.urls() == [bybit_url(young), bybit_url(old), bybit_url(young)]
    venues.CLOCK.sleep(31 * 86_400)
    assert venues.bybit_trade_unit(ctx, files, bybit_row(old)) == "absent"
    assert net.urls()[-1] == bybit_url(old)
    present.add(young)
    assert venues.bybit_trade_unit(ctx, files, bybit_row(young)) == "ok"
    files.close()
    kept = venues.KeyLog("bybit", "trades", "absent")
    assert set(kept.rows) == {bybit_row(old)["key"]}  # the day that arrived left the register
    assert kept.path.read_bytes().count(b"\n") == 1  # one row per key after the pass


def test_bybit_unknown_form_is_refused_per_file_while_the_next_file_is_fetched(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    newer, older = ms(2026, 11, 20), ms(2026, 11, 19)
    bodies = {
        bybit_url(newer): gz(bybit_text("BTCUSDT", newer, 9).replace(B2, "time,symbol,side,x")),
        bybit_url(older): gz(bybit_text("BTCUSDT", older, 9)),
    }
    net.route(BYBIT_FILES, lambda _m, url, h: file_answer(bodies[url], h, etag=md5(bodies[url])))
    rows = [bybit_row(older), bybit_row(newer)]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"refused": 1, "ok": 1}
    assert net.urls() == [bybit_url(newer), bybit_url(older)]  # newest first
    refused = venues.KeyLog("bybit", "trades", "refused").get(bybit_row(newer)["key"])
    assert refused is not None
    assert "unknown header form" in refused["reason"]
    assert refused["count"] == 1
    assert not (disk.root / "bybit" / "trades" / "BTCUSDT" / "BTCUSDT2026-11-20.csv.gz").exists()
    assert growth_totals() == growth_row(sl=len(bodies[bybit_url(older)]))  # a refusal: nothing
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"refused": 1, "skip": 1}
    assert len(net.calls) == 2  # not asked again by the same program within 30 days
    monkeypatch.setattr(venues, "PROGRAM", "another-version")
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"refused": 1, "skip": 1}
    assert len(net.calls) == 3


def test_bybit_large_file_resumes_by_range_and_keeps_its_md5(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(venues, "RESUME_MIN_BYTES", 1000)
    day = ms(2026, 11, 20)
    body = gz(bybit_text("BTCUSDT", day, 400, noise=True))
    assert len(body) > 6000

    def broken(h: dict[str, str]) -> Answer:
        answer = file_answer(body, h, etag=md5(body))
        answer.cut = 3000  # the connection breaks after 3000 bytes
        return answer

    answers: list[Callable[[dict[str, str]], Answer]] = [
        broken,
        lambda h: file_answer(body, h, etag=md5(body)),
    ]
    net.route(BYBIT_FILES, lambda _m, _u, h: answers.pop(0)(h))
    files = venues.TradeFiles.open("bybit")
    assert venues.bybit_trade_unit(venues.Ctx(), files, bybit_row(day)) == "ok"
    files.close()
    assert [headers.get("Range") for _m, _u, headers in net.calls] == [None, "bytes=3000-"]
    dest = disk.root / "bybit" / "trades" / "BTCUSDT" / "BTCUSDT2026-11-20.csv.gz"
    assert dest.read_bytes() == body
    saved = venues.Ledger("bybit", "trades").get(bybit_row(day)["key"])
    assert saved is not None
    assert saved["md5"] == md5(body)
    assert not list(disk.root.rglob("*.part"))
    assert venues.load_json(venues.mfile("bybit", "trades", ".partial.json")) == {}


def test_bybit_resume_with_another_etag_starts_the_file_again(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(venues, "RESUME_MIN_BYTES", 1000)
    day = ms(2026, 11, 20)
    body = gz(bybit_text("BTCUSDT", day, 400, noise=True))
    tag = md5(body)

    def first(h: dict[str, str]) -> Answer:
        answer = file_answer(body, h, etag=tag)
        answer.cut = 3000
        return answer

    def republished(h: dict[str, str]) -> Answer:
        answer = file_answer(body, h, etag=tag)
        answer.head["etag"] = '"' + md5(b"new version") + '"'
        return answer

    def again(h: dict[str, str]) -> Answer:
        return file_answer(body, h, etag=tag)

    answers = [first, republished, again]
    net.route(BYBIT_FILES, lambda _m, _u, h: answers.pop(0)(h))
    files = venues.TradeFiles.open("bybit")
    assert venues.bybit_trade_unit(venues.Ctx(), files, bybit_row(day)) == "ok"
    files.close()
    assert [headers.get("Range") for _m, _u, headers in net.calls] == [
        None,
        "bytes=3000-",
        None,
    ]
    assert (disk.root / "bybit/trades/BTCUSDT/BTCUSDT2026-11-20.csv.gz").read_bytes() == body


def growth_row(sl: int = 0, sd: int = 0, bl: int = 0, bd: int = 0) -> dict[str, int]:
    return {
        "steady_landed": sl,
        "steady_deleted": sd,
        "backfill_landed": bl,
        "backfill_deleted": bd,
    }


def growth_totals() -> dict[str, int]:
    """venues' growth counters after a flush, read as history_move.py roll reads them, summed
    over the days (the controlled clock may cross a day)."""
    assert venues.growth().flush() is True
    days, problem = venues.growth_load(
        venues.ROOT / "manifests" / "growth" / "venues.json", "venues"
    )
    assert problem == ""
    return {key: sum(row[key] for row in days.values()) for key in venues.GROWTH_KEYS}


def test_trade_files_count_steady_or_backfill_and_a_failed_download_counts_nothing(
    disk: HistoryDisk, net: Net
) -> None:
    """ROLL-GROWTH-COUNTERS: a trade file is steady when its day ended within the 30-day growth
    window before the day it lands, else backfill (a backfill file stays backfill however many
    failures it met before it landed); a failed download lands nothing and counts nothing."""
    del disk
    good, late = ms(2026, 11, 20), ms(2025, 3, 3)
    bodies = {day: gz(bybit_text("BTCUSDT", day, 5)) for day in (good, late)}
    broken = [True]

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        if url == bybit_url(late) and broken[0]:
            return Answer(500, {"content-length": "0"})
        body = bodies[good if url == bybit_url(good) else late]
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(good), bybit_row(late)]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1, "failed": 1}
    assert growth_totals() == growth_row(sl=len(bodies[good]))
    broken[0] = False
    venues.CLOCK.sleep(venues.FAILED_RETRY_DAYS * 86_400)  # a failed file waits a day
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"skip": 1, "ok": 1}
    assert growth_totals() == growth_row(sl=len(bodies[good]), bl=len(bodies[late]))


def test_the_growth_window_is_the_configs_read_at_each_count(disk: HistoryDisk, net: Net) -> None:
    first, second = ms(2026, 10, 20), ms(2026, 10, 19)  # ended 35 and 36 days before TODAY
    bodies = {day: gz(bybit_text("BTCUSDT", day, 3)) for day in (first, second)}

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        body = bodies[first if url == bybit_url(first) else second]
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    assert disk.cfg["rolling"]["growth_window_days"] == 30
    files = venues.TradeFiles.open("bybit")
    assert venues.bybit_trade_unit(venues.Ctx(), files, bybit_row(first)) == "ok"  # backfill
    disk.cfg["rolling"]["growth_window_days"] = 40  # the window is the config's, read each time
    assert venues.bybit_trade_unit(venues.Ctx(), files, bybit_row(second)) == "ok"  # steady
    files.close()
    assert growth_totals() == growth_row(sl=len(bodies[second]), bl=len(bodies[first]))


def test_the_first_whole_history_download_counts_as_backfill_however_recent(
    disk: HistoryDisk, net: Net
) -> None:
    """PR2 review finding 1: the trade stage fetches the newest days of every symbol first, so
    the last 30 days land within hours of the move. Counted by the window alone they were
    steady growth roll divided by a 7-day coverage (years rolled off months early). A day that
    ended before the move receipt's completed_ms is backfill whenever it lands; the day that
    ended after it stays steady."""
    receipt = disk.root / "manifests" / "move" / "receipt.json"
    body = json.loads(receipt.read_bytes())
    since = TODAY - 6 * 3_600_000  # 2026-11-24 18:00
    receipt.write_text(json.dumps(body | {"completed_ms": since}), encoding="utf-8")
    days = [ms(2026, 11, 24), ms(2026, 11, 23), ms(2026, 11, 20), ms(2026, 10, 27)]
    bodies = {bybit_url(day): gz(bybit_text("BTCUSDT", day, 3 + n)) for n, day in enumerate(days)}
    net.route(BYBIT_FILES, lambda _m, url, h: file_answer(bodies[url], h, etag=md5(bodies[url])))
    rows = [bybit_row(day) for day in reversed(days)]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 4}
    assert net.urls() == [bybit_url(day) for day in days]  # newest first
    steady = len(bodies[bybit_url(days[0])])  # 2026-11-24 ended 2026-11-25 00:00, after it
    backfill = sum(len(bodies[bybit_url(day)]) for day in days[1:])  # ended before the receipt
    assert growth_totals() == growth_row(sl=steady, bl=backfill)


def test_a_file_fetched_again_over_a_held_copy_counts_that_copy_deleted(
    disk: HistoryDisk, net: Net
) -> None:
    day = ms(2026, 11, 20)
    body = gz(bybit_text("BTCUSDT", day, 5))
    net.route(BYBIT_FILES, lambda _m, _u, headers: file_answer(body, headers, etag=md5(body)))
    rows = [bybit_row(day)]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1}
    (disk.root / rows[0]["key"]).write_bytes(body[:-1])  # no longer the size its ledger row names
    venues.CLOCK.sleep(60)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1}
    assert (disk.root / rows[0]["key"]).read_bytes() == body
    assert growth_totals() == growth_row(sl=2 * len(body), sd=len(body) - 1)


def test_every_pass_flushes_the_counters_with_its_day_even_when_nothing_landed(
    disk: HistoryDisk,
) -> None:
    """history_move.py roll divides by the days the counters cover: a pass covers its day."""
    assert venues.run_venues([], "sync") == {}
    path = disk.root / "manifests" / "growth" / "venues.json"
    assert venues.growth_load(path, "venues") == ({"2026-11-25": growth_row()}, "")


def test_trade_scope_follows_from_and_the_rolled_floor_year(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    days = [ms(2026, 11, 20), ms(2026, 10, 5), ms(2025, 12, 31)]

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        body = gz(bybit_text("BTCUSDT", ms(2026, 11, 20), 3))
        del url
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(day) for day in days]
    rolling = disk.root / "manifests" / "rolling"
    rolling.mkdir(parents=True)
    floor = {"schema": 1, "earliest_trade_year": 2026, "rolled_year": 2025, "at_ms": 1}
    (rolling / "floor-year.json").write_text(json.dumps(floor), encoding="utf-8")
    monkeypatch.setitem(disk.cfg["trades"], "bybit", {"from": "2026-11"})
    venues.run_bybit_trades(venues.Ctx(), rows)
    assert net.urls() == [bybit_url(days[0])]
    monkeypatch.setitem(disk.cfg["trades"], "bybit", {"from": "earliest"})
    venues.run_bybit_trades(venues.Ctx(), rows)
    assert bybit_url(days[2]) not in net.urls()  # 2025 was rolled off: never fetched again
    (rolling / "floor-year.json").write_text("{", encoding="utf-8")
    calls = len(net.calls)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"scope_refused": 1}
    assert len(net.calls) == calls


# ---------------------------------------------------------------- OKX


def seed_candles(families: list[str], day: str = "2022-01-01") -> list[dict[str, Any]]:
    """One verified all-swap candle file naming the given instruments; returns its manifest."""
    key = f"okx/candles_1m/ALLSWAP/allswap-candlesticks-{day}.zip"
    url = (
        "https://static.okx.com/cdn/okex/traderecords/candlesticks/daily/"
        f"{day.replace('-', '')}/allswap-candlesticks-{day}.zip"
    )
    rows = "".join(f"{name},1,1,1,1,1,1,1,{JAN_2022_UTC8},1\n" for name in families)
    body = packed(
        f"allswap-candlesticks-{day}.csv",
        "instrument_name,open,high,low,close,vol,vol_ccy,vol_quote,open_time,confirm\n" + rows,
    )
    target = venues.safe_path(key)
    assert target is not None
    venues.write_atomic(target, body)
    ledger = venues.Ledger("okx", "candles_1m")
    ledger.add({"key": key, "url": url, "bytes": len(body)})
    ledger.close()
    return [{"key": key, "url": url, "size_mib": 0.001, "period": day}]


def test_okx_trade_families_come_from_candles_without_coin_margined_swaps(
    disk: HistoryDisk,
) -> None:
    del disk
    rows = seed_candles(
        [
            "BTC-USDT-SWAP",
            "ETH-USDC-SWAP",
            "BTC-USD-SWAP",
            "ENJ-USDT-SWAP#OLD#1716451253696",
            "1INCH-USDT-SWAP",
            "BTC-USDT-260327",
        ]
    )
    trades = venues.okx_families(rows, venues.OKX_TRADE_FAMILY_RE)
    assert trades == {"BTC-USDT", "ETH-USDC", "ENJ-USDT", "1INCH-USDT"}
    assert venues.okx_families(rows) == {"BTC-USDT", "ENJ-USDT", "1INCH-USDT"}  # funding: USDT


def okx_name(family: str, month: str) -> str:
    return f"{family}-SWAP-trades-{month}.zip"


def okx_url(family: str, month: str) -> str:
    return f"{OKX_FILES}{month.replace('-', '')}/{okx_name(family, month)}?v=1001"


def okx_listing(
    asked: list[str], skip: set[tuple[str, str]] | None = None
) -> Callable[[str, str, dict[str, str]], Answer]:
    """The module-1 monthly listing: one file for every family asked, in the UTC+8 month that
    `begin` starts, except the (family, month) pairs in skip; `asked` records each month asked."""

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        month = venues.ym(int(query["begin"][0]) + venues.UTC8)
        asked.append(month)
        details = [
            {
                "instFamily": family,
                "groupDetails": [
                    {"filename": okx_name(family, month), "url": okx_url(family, month)}
                ],
            }
            for family in query["instFamilyList"][0].split(",")
            if (family, month) not in (skip or set())
        ]
        return json_answer({"code": "0", "msg": "", "data": [{"details": details}]})

    return serve


def test_okx_trade_listing_is_monthly_5_families_a_call_crypto_only_with_the_rule_recorded(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    extra = [f"C{n}-USDT-SWAP" for n in range(6)]
    candle_rows = seed_candles(
        [
            "BTC-USDT-SWAP",
            "ETH-USDC-SWAP",
            "BTC-USD-SWAP",
            "AAPL-USDT-SWAP",
            "ANC-USDT-SWAP",
            "OLD1-USDT-SWAP#OLD#1716451253696",
            *extra,
        ]
    )
    universe = {
        "BTC-USDT-SWAP": {"category": "1"},
        "ETH-USDC-SWAP": {"category": "1"},
        "AAPL-USDT-SWAP": {"category": "3"},
        "ANC-USDT-SWAP": {"category": "1", "gone": 1},
    }
    asked: list[dict[str, list[str]]] = []

    def listing(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        asked.append(query)
        details = []
        for family in query["instFamilyList"][0].split(","):
            group = [{"filename": okx_name(family, "2022-01"), "url": okx_url(family, "2022-01")}]
            if family == "C0-USDT":
                group = [{"filename": okx_name(family, "2022-01"), "url": "https://example.com/x"}]
            if family == "BTC-USDT":
                group.append(
                    {"filename": okx_name(family, "2021-12"), "url": okx_url(family, "2021-12")}
                )
            details.append({"instFamily": family, "groupDetails": group})
        return json_answer({"code": "0", "msg": "", "data": [{"details": details}]})

    net.route(OKX_LISTING, listing)
    scope = venues.Scope("okx", "", None)
    rows = venues.okx_trade_manifest(venues.Ctx(), universe, candle_rows, scope, [])
    families = sorted(
        ["ANC-USDT", "BTC-USDT", "ETH-USDC", "OLD1-USDT", *(f"C{n}-USDT" for n in range(1, 6))]
    )
    assert [row["key"] for row in rows] == sorted(
        f"okx/trades/{family}-SWAP/{okx_name(family, '2022-01')}" for family in families
    )
    assert all(row["period"] == "2022-01" for row in rows)
    assert [len(query["instFamilyList"][0].split(",")) for query in asked] == [5, 5]
    assert all(
        (query["module"], query["dateAggrType"], query["begin"], query["end"])
        == (["1"], ["monthly"], [str(JAN_2022_UTC8)], [str(JAN_2022_UTC8)])
        for query in asked
    )
    assert "AAPL-USDT" not in ",".join(query["instFamilyList"][0] for query in asked)
    listed = venues.load_json(venues.mfile("okx", "trades-listed", ".json"))
    assert isinstance(listed, dict)
    assert listed["2022-01"]["excluded"] == {"AAPL-USDT": "okx-instCategory:3"}
    assert listed["2022-01"]["unrecorded"] == [
        "C0-USDT",
        "C1-USDT",
        "C2-USDT",
        "C3-USDT",
        "C4-USDT",
        "C5-USDT",
        "OLD1-USDT",
    ]
    summary = venues.load_json(venues.mfile("okx", "trades", ".summary.json"))
    assert isinstance(summary, dict)
    assert summary["plan"]["unrecorded"] == listed["2022-01"]["unrecorded"]
    calls = len(net.calls)
    venues.okx_trade_manifest(venues.Ctx(), universe, candle_rows, scope, rows)
    assert len(net.calls) == calls  # a month is listed once


def test_okx_family_class_tells_an_unrecorded_family_from_a_kept_record_without_category() -> None:
    universe: dict[str, Any] = {
        "BTC-USDT-SWAP": {"category": "1"},
        "AAPL-USDT-SWAP": {"category": "3"},
        "OLD-USDT-SWAP": {"category": ""},
        "ANC-USDT-SWAP": {"gone": 1},
    }
    assert venues.okx_family_class("BTC-USDT", universe) == (True, "okx-instCategory:1")
    assert venues.okx_family_class("AAPL-USDT", universe) == (False, "okx-instCategory:3")
    assert venues.okx_family_class("OLD-USDT", universe) == (True, "okx-instCategory:empty")
    assert venues.okx_family_class("ANC-USDT", universe) == (True, "okx-instCategory:empty")
    assert venues.okx_family_class("GONE-USDT", universe) == (True, "okx-unrecorded")
    month = {"unrecorded": ["GONE-USDT"], "uncategorized": ["OLD-USDT", "ANC-USDT"]}
    info = venues.okx_trade_info(venues.Scope("okx", "", None), {"2022-01": month}, [])
    assert (info["unrecorded"], info["uncategorized"]) == (["GONE-USDT"], ["ANC-USDT", "OLD-USDT"])


def test_an_okx_trades_manifest_that_cannot_be_read_lists_every_month_again(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    candle_rows = seed_candles(["BTC-USDT-SWAP", "ETH-USDT-SWAP"])
    universe = {"BTC-USDT-SWAP": {"category": "1"}, "ETH-USDT-SWAP": {"category": "1"}}
    asked: list[str] = []
    net.route(OKX_LISTING, okx_listing(asked))
    ctx = venues.Ctx()
    assert venues.okx_trades_stage(ctx, "list", universe, candle_rows) == {}
    rows = venues.read_manifest("okx", "trades")
    assert rows is not None
    assert [row["key"].split("/")[2] for row in rows] == ["BTC-USDT-SWAP", "ETH-USDT-SWAP"]
    assert asked == ["2022-01"]
    venues.okx_trades_stage(ctx, "list", universe, candle_rows)
    assert asked == ["2022-01"]  # listed once while the manifest holds it
    path = venues.mfile("okx", "trades", ".jsonl")
    path.write_bytes(b"{}\n")  # cut by a power loss: no longer what its summary names
    venues.okx_trades_stage(ctx, "list", universe, candle_rows)
    assert asked == ["2022-01", "2022-01"]  # every month listed again
    assert venues.read_manifest("okx", "trades") == rows
    path.unlink()  # a missing manifest is the same
    venues.okx_trades_stage(ctx, "list", universe, candle_rows)
    assert len(asked) == 3
    assert venues.read_manifest("okx", "trades") == rows


def test_an_okx_month_listed_short_is_listed_again_and_every_month_each_recheck_cycle(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    names = ["BTC-USDT", "ETH-USDT", "SOL-USDT"]
    candle_rows = seed_candles([f"{name}-SWAP" for name in names])
    universe = {f"{name}-SWAP": {"category": "1"} for name in names}
    asked: list[str] = []
    late = {("ETH-USDT", "2022-01"), ("SOL-USDT", "2022-01")}  # SOL's never comes
    net.route(OKX_LISTING, okx_listing(asked, late))
    scope = venues.Scope("okx", "", None)
    ctx = venues.Ctx()

    def listed(found: list[dict[str, Any]]) -> list[str]:
        return [row["key"].split("/")[2] for row in found]

    rows = venues.okx_trade_manifest(ctx, universe, candle_rows, scope, [])
    assert listed(rows) == ["BTC-USDT-SWAP"]
    rows = venues.okx_trade_manifest(ctx, universe, candle_rows, scope, rows)
    assert asked == ["2022-01"]  # short, but not asked again within a day
    late.discard(("ETH-USDT", "2022-01"))  # OKX publishes ETH's file late
    venues.CLOCK.sleep(86_400)
    rows = venues.okx_trade_manifest(ctx, universe, candle_rows, scope, rows)
    assert listed(rows) == ["BTC-USDT-SWAP", "ETH-USDT-SWAP"]
    assert len(asked) == 2
    for _day in range(2):  # still short: listed a third time, then no more
        venues.CLOCK.sleep(86_400)
        rows = venues.okx_trade_manifest(ctx, universe, candle_rows, scope, rows)
    assert len(asked) == venues.OKX_SHORT_TRIES
    state = venues.load_json(venues.mfile("okx", "trades-listed", ".json"))
    assert isinstance(state, dict)
    assert (state["2022-01"]["families"], state["2022-01"]["files"]) == (3, 2)
    assert state["2022-01"]["tries"] == venues.OKX_SHORT_TRIES
    venues.CLOCK.sleep(venues.RECHECK_DAYS * 86_400)  # every month again each cycle
    assert venues.okx_trade_manifest(ctx, universe, candle_rows, scope, rows) == rows
    assert len(asked) == venues.OKX_SHORT_TRIES + 1


def test_okx_utc8_months_map_the_last_utc_day_to_both_files() -> None:
    assert venues.okx_trade_months_of_day(ms(2026, 1, 15)) == ["2026-01"]
    assert venues.okx_trade_months_of_day(ms(2026, 1, 31)) == ["2026-01", "2026-02"]
    assert venues.okx_trade_months_of_day(ms(2025, 12, 31)) == ["2025-12", "2026-01"]
    months = venues.okx_trade_months(datetime.date(2026, 12, 3))
    assert (months[0], months[-1], len(months)) == ("2026-10", "2021-10", 61)
    assert venues.okx_trade_months(datetime.date(2026, 12, 4))[0] == "2026-11"


def okx_zip(name: str, header: str, rows: list[str], *, zip64: bool = False) -> bytes:
    text = (header + "\r\n" + "".join(row + "\r\n" for row in rows)).encode()
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
        if zip64:
            with archive.open(name, "w", force_zip64=True) as member:
                member.write(text)
        else:
            archive.writestr(name, text)
    return result.getvalue()


def zip64_central(name: str, text: bytes) -> bytes:
    """One deflated member in the measured shape of a large OKX trades zip (BTC-USDT 2025-10,
    history-measure results-okx2 zip64_tail: central directory of 98 bytes, flags 0, method 8,
    local header at 0; SUMMARY 2: version 45, a ZIP64 extra 0x0001 in the local and the central
    header, no ZIP64 end records): both sizes 0xFFFFFFFF in the headers and in the 16-byte extra
    (uncompressed, then compressed size), which zipfile reads from the central record."""
    packer = zlib.compressobj(6, zlib.DEFLATED, -15)
    data = packer.compress(text) + packer.flush()
    crc, encoded = zlib.crc32(text), name.encode()
    extra = struct.pack("<HHQQ", 1, 16, len(text), len(data))
    sizes = (crc, 0xFFFFFFFF, 0xFFFFFFFF, len(encoded), len(extra))
    local = struct.pack("<IHHHHHIIIHH", 0x04034B50, 45, 0, 8, 0, 0x21, *sizes) + encoded + extra
    central = (
        struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 45, 45, 0, 8, 0, 0x21, *sizes, 0, 0, 0, 0, 0)
        + encoded
        + extra
    )
    end = struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, 1, 1, len(central), len(local) + len(data), 0)
    return local + data + central + end


def okx_rows(layout: str, count: int, *, upper: bool) -> list[str]:
    side = ("BUY", "SELL") if upper else ("buy", "sell")
    rows = []
    for i in range(count):
        row = f"BTC-USDT-SWAP,{1000 + i},{side[i % 2]},60000.1,0.01,{JAN_2022_UTC8 + i}"
        rows.append(row + (",0" if layout == "O2" else ""))
    return rows


def test_okx_trades_check_reads_both_layouts_crlf_and_zip64_members(tmp_path: Path) -> None:
    path = tmp_path / "BTC-USDT-SWAP-trades-2022-01.zip"
    member = "BTC-USDT-SWAP-trades-2022-01.csv"
    duplicated = [row for row in okx_rows("O1", 5, upper=True) for _twice in (1, 2)]  # 2021-10
    path.write_bytes(okx_zip(member, O1, duplicated))
    assert venues.okx_trades_check(path) == {
        "layout": "O1",
        "rows": 10,
        "first_ms": JAN_2022_UTC8,
        "last_ms": JAN_2022_UTC8 + 4,
    }
    path.write_bytes(okx_zip(member, O2, okx_rows("O2", 7, upper=False), zip64=True))
    assert venues.okx_trades_check(path)["layout"] == "O2"
    part = tmp_path / "BTC-USDT-SWAP-trades-2022-01.zip.part"  # checked before its rename
    part.write_bytes(path.read_bytes())
    assert venues.okx_trades_check(part)["rows"] == 7
    rows = okx_rows("O2", 9, upper=False)
    text = O2 + "\r\n" + "".join(row + "\r\n" for row in rows)
    path.write_bytes(zip64_central(member, text.encode()))
    with zipfile.ZipFile(path) as archive:
        assert archive.infolist()[0].extra[:4] == b"\x01\x00\x10\x00"  # the central ZIP64 extra
    assert venues.okx_trades_check(path) == {
        "layout": "O2",
        "rows": 9,
        "first_ms": JAN_2022_UTC8,
        "last_ms": JAN_2022_UTC8 + 8,
    }


@pytest.mark.parametrize(
    "case", ["member name", "five columns", "row columns", "cancelling columns", "side"]
)
def test_okx_trades_check_refuses_a_layout_that_was_not_measured(tmp_path: Path, case: str) -> None:
    path = tmp_path / "BTC-USDT-SWAP-trades-2022-01.zip"
    member, header, rows = "BTC-USDT-SWAP-trades-2022-01.csv", O1, okx_rows("O1", 6, upper=True)
    if case == "member name":
        member = "other.csv"
    elif case == "five columns":
        header, rows = O1.rsplit(",", 1)[0], [row.rsplit(",", 1)[0] for row in rows]
    elif case == "row columns":
        rows[2] += ",extra"
    elif case == "cancelling columns":
        rows[2] += ",extra"
        rows[3] = rows[3].rsplit(",", 1)[0]
    else:
        rows[0] = rows[0].replace("BUY", "HOLD")
    path.write_bytes(okx_zip(member, header, rows))
    with pytest.raises(venues.Refused):
        venues.okx_trades_check(path)


def zip_patched(
    data: bytes, *, flags: int = 0, method: int | None = None, version: int | None = None
) -> bytes:
    """The zip with its member's general-purpose flags ORed with flags, its compression method set
    to method, or its version needed to extract set to version, in both the local and the central
    header."""
    raw = bytearray(data)
    local, central = raw.index(b"PK\x03\x04"), raw.index(b"PK\x01\x02")
    for at in (local + 6, central + 8):
        bits = int.from_bytes(raw[at : at + 2], "little") | flags
        raw[at : at + 2] = bits.to_bytes(2, "little")
    if method is not None:
        for at in (local + 8, central + 10):
            raw[at : at + 2] = method.to_bytes(2, "little")
    if version is not None:
        for at in (local + 4, central + 6):
            raw[at : at + 2] = version.to_bytes(2, "little")
    return bytes(raw)


@pytest.mark.parametrize(
    ("flags", "method", "version"),
    [
        (0x1, None, None),  # encrypted (raised by ZipFile.open)
        (0x40, None, None),  # strong encryption (ZipFile.open)
        (0, 9, None),  # Deflate64 (ZipFile.open)
        (0, None, 70),  # version 7.0 needed, above zipfile's 6.3 (ZipFile())
    ],
)
def test_a_zip_member_zipfile_cannot_read_is_refused_or_damage_never_a_crash(
    tmp_path: Path, flags: int, method: int | None, version: int | None
) -> None:
    path = tmp_path / "BTC-USDT-SWAP-trades-2022-01.zip"
    data = okx_zip("BTC-USDT-SWAP-trades-2022-01.csv", O1, okx_rows("O1", 4, upper=True))
    path.write_bytes(zip_patched(data, flags=flags, method=method, version=version))
    with pytest.raises(venues.Refused, match="a member zipfile cannot read"):
        venues.okx_trades_check(path)  # a per-file refusal of a trade file
    with pytest.raises(venues.Refused, match="unreadable member"):
        venues.zip_check(6, 5)(path)  # refused: not downloaded FILE_TRIES times in a pass


def test_a_runtime_error_while_a_zip_member_is_read_is_a_program_fault_never_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "BTC-USDT-SWAP-trades-2022-01.zip"
    path.write_bytes(okx_zip("BTC-USDT-SWAP-trades-2022-01.csv", O1, okx_rows("O1", 4, upper=True)))

    def scan_fault(_chunks: object) -> venues.LineScan:
        raise RuntimeError("generator raised StopIteration")

    monkeypatch.setattr(venues, "scan_lines", scan_fault)
    with pytest.raises(RuntimeError, match="generator raised StopIteration"):
        venues.okx_trades_check(path)

    def deep(_self: object, *_args: object) -> bytes:
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(zipfile.ZipExtFile, "read1", deep)
    monkeypatch.setattr(zipfile.ZipExtFile, "read", deep)
    with pytest.raises(RecursionError):
        venues.zip_check(6, 5)(path)


def test_okx_trades_check_reports_a_bad_crc_as_damage(tmp_path: Path) -> None:
    path = tmp_path / "BTC-USDT-SWAP-trades-2022-01.zip"
    text = (O1 + "\r\n" + "".join(r + "\r\n" for r in okx_rows("O1", 4, upper=True))).encode()
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("BTC-USDT-SWAP-trades-2022-01.csv", text)
    data = result.getvalue()
    at = data.index(b"60000.1")
    path.write_bytes(data[:at] + b"70000.1" + data[at + 7 :])
    with pytest.raises(venues.DataError) as caught:
        venues.okx_trades_check(path)
    assert not isinstance(caught.value, venues.Refused)


def test_okx_trade_file_is_md5_verified_and_rechecked_by_etag(disk: HistoryDisk, net: Net) -> None:
    member = "BTC-USDT-SWAP-trades-2022-01.csv"
    bodies = [okx_zip(member, O1, okx_rows("O1", 4, upper=True))]

    def serve(method: str, _url: str, headers: dict[str, str]) -> Answer:
        body = bodies[-1]
        digest = hashlib.md5(body, usedforsecurity=False)
        answer = file_answer(
            body,
            headers,
            etag=digest.hexdigest().upper(),
            **{"content-md5": base64.b64encode(digest.digest()).decode()},
        )
        if method == "HEAD":
            answer.body = b""
        return answer

    net.route(OKX_FILES, serve)
    row = {
        "key": f"okx/trades/BTC-USDT-SWAP/{okx_name('BTC-USDT', '2022-01')}",
        "url": okx_url("BTC-USDT", "2022-01"),
        "period": "2022-01",
    }
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("okx")
    assert venues.okx_trade_unit(ctx, files, row) == "ok"
    saved = files.ledger.get(row["key"])
    assert saved is not None
    assert (saved["checksum"], saved["layout"]) == ("content-md5", "O1")
    files.close()
    kept = (disk.root / row["key"]).read_bytes()

    def recheck() -> int:
        return venues.okx_recheck(ctx, "trades", [row], venues.okx_trades_check, trades=True)

    assert recheck() == 0  # the first call only starts the 30-day clock
    bodies.append(okx_zip(member, O2, okx_rows("O2", 5, upper=False)))  # re-published
    venues.CLOCK.sleep(31 * 86_400)
    assert recheck() == 1
    assert (disk.root / row["key"]).read_bytes() == bodies[-1]
    bodies.append(okx_zip(member, "a,b,c,d,e", ["1,2,3,4,5"]))  # a layout never measured
    venues.CLOCK.sleep(31 * 86_400)
    assert recheck() == 0
    assert (disk.root / row["key"]).read_bytes() == bodies[1]  # the held file stays
    assert ctx.held_refused == {"okx": 1}
    assert kept == bodies[0]


def seed_okx_trades(families: list[str], month: str) -> tuple[list[dict[str, Any]], bytes]:
    """Kept OKX trade files (on disk with their ledger rows, as a pass leaves them): their plan
    rows and the bytes each one holds."""
    rows: list[dict[str, Any]] = []
    body = okx_zip("x.csv", O1, okx_rows("O1", 3, upper=True))
    ledger = venues.Ledger("okx", "trades")
    for family in families:
        key = f"okx/trades/{family}-SWAP/{okx_name(family, month)}"
        path = venues.safe_path(key)
        assert path is not None
        venues.write_atomic(path, body)
        rows.append({"key": key, "url": okx_url(family, month), "period": month})
        saved = {"key": key, "url": okx_url(family, month), "bytes": len(body), "etag": md5(body)}
        ledger.add(saved | {"at": venues.utc_now()})
    ledger.close()
    return rows, body


def test_the_okx_etag_recheck_stops_at_unanswered_heads_and_is_due_again_after_a_pause(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    rows, body = seed_okx_trades([f"C{n:02d}-USDT" for n in range(12)], "2022-01")
    refusing = [True]

    def serve(method: str, _url: str, _headers: dict[str, str]) -> Answer:
        assert method == "HEAD"
        if refusing[0]:
            return Answer(403, {"content-length": "0"})
        return Answer(200, {"etag": f'"{md5(body)}"'})  # unchanged

    net.route(OKX_FILES, serve)
    ctx = venues.Ctx()

    def recheck() -> int:
        return venues.okx_recheck(ctx, "trades", rows, venues.okx_trades_check, trades=True)

    assert recheck() == 0  # the first call only starts the 30-day clock
    venues.CLOCK.sleep(31 * 86_400)
    assert recheck() == 0
    assert len(net.calls) == venues.TRADE_STREAK_STOP  # an unanswered HEAD is never "unchanged"
    assert recheck() == 0
    assert len(net.calls) == venues.TRADE_STREAK_STOP  # not recorded done: due after the pause
    refusing[0] = False
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    assert recheck() == 0
    assert len(net.calls) == venues.TRADE_STREAK_STOP + len(rows)  # every kept file HEADed
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    assert recheck() == 0
    assert len(net.calls) == venues.TRADE_STREAK_STOP + len(rows)  # done: due in RECHECK_DAYS


@pytest.mark.parametrize("cause", ["refused", "failed"])
def test_the_okx_etag_recheck_registers_its_failures_and_refusals_and_stops_at_a_streak(
    disk: HistoryDisk, net: Net, cause: str
) -> None:
    rows, body = seed_okx_trades([f"C{n:02d}-USDT" for n in range(12)], "2022-01")
    new = okx_zip("other.csv", O1, okx_rows("O1", 2, upper=True))  # a member never measured

    def serve(method: str, _url: str, headers: dict[str, str]) -> Answer:
        if method == "HEAD":
            return Answer(200, {"etag": f'"{md5(new)}"'})  # every file re-published
        if cause == "failed":
            return Answer(500, {"content-length": "0"})
        return file_answer(new, headers, etag=md5(new))

    net.route(OKX_FILES, serve)
    ctx = venues.Ctx()

    def recheck() -> int:
        return venues.okx_recheck(ctx, "trades", rows, venues.okx_trades_check, trades=True)

    def gets() -> int:
        return sum(method == "GET" for method, _url, _headers in net.calls)

    tries = 1 if cause == "refused" else venues.FILE_TRIES
    assert recheck() == 0
    venues.CLOCK.sleep(31 * 86_400)
    assert recheck() == 0
    assert gets() == venues.TRADE_STREAK_STOP * tries  # the streak stops the re-check
    kept = venues.KeyLog("okx", "trades", cause).rows
    assert len(kept) == venues.TRADE_STREAK_STOP  # registered, and kept after the close
    assert {row["count"] for row in kept.values()} == {1}
    assert recheck() == 0
    assert gets() == venues.TRADE_STREAK_STOP * tries  # due again only after the pause
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    assert recheck() == 0
    assert gets() == len(rows) * tries  # past the registered files: the other two fetched
    assert len(venues.KeyLog("okx", "trades", cause).rows) == len(rows)
    assert all((disk.root / row["key"]).read_bytes() == body for row in rows)  # kept files stay


def recheck_state() -> dict[str, Any]:
    state = venues.load_json(venues.mfile("okx", "recheck", ".json"))
    assert isinstance(state, dict)
    return state


def test_the_okx_etag_recheck_goes_past_files_answering_404_and_never_stops_at_them(
    disk: HistoryDisk, net: Net
) -> None:
    rows, body = seed_okx_trades([f"C{n:02d}-USDT" for n in range(12)], "2022-01")
    removed = {row["url"] for row in rows[: venues.TRADE_STREAK_STOP]}  # OKX removed them

    def serve(method: str, url: str, _headers: dict[str, str]) -> Answer:
        assert method == "HEAD"
        if url in removed:  # measured: 404 NoSuchKey, with the ETag of its error body
            return Answer(404, {"content-type": "application/xml", "etag": '"503EFE67"'})
        return Answer(200, {"etag": f'"{md5(body)}"'})  # unchanged

    net.route(OKX_FILES, serve)
    ctx = venues.Ctx()

    def recheck() -> int:
        return venues.okx_recheck(ctx, "trades", rows, venues.okx_trades_check, trades=True)

    assert recheck() == 0  # the first call only starts the 30-day clock
    venues.CLOCK.sleep(31 * 86_400)
    assert recheck() == 0
    assert net.urls() == [row["url"] for row in rows]  # a 404 is no unanswered HEAD: no stop
    assert "trades.gone" not in recheck_state()  # the walk ended: nothing kept for a pause
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    assert recheck() == 0
    assert len(net.calls) == len(rows)  # done: due again in RECHECK_DAYS, not after a pause
    assert all((disk.root / row["key"]).read_bytes() == body for row in rows)  # kept files stay


def test_keys_answering_404_are_kept_across_the_pause_of_a_stopped_okx_recheck(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    rows, body = seed_okx_trades([f"C{n:02d}-USDT" for n in range(20)], "2022-01")
    removed = {row["url"] for row in rows[:5]}
    refusing = [True]

    def serve(method: str, url: str, _headers: dict[str, str]) -> Answer:
        assert method == "HEAD"
        if url in removed:
            return Answer(404, {"content-type": "application/xml"})
        if refusing[0]:
            return Answer(403, {"content-length": "0"})
        return Answer(200, {"etag": f'"{md5(body)}"'})

    net.route(OKX_FILES, serve)
    ctx = venues.Ctx()

    def recheck() -> int:
        return venues.okx_recheck(ctx, "trades", rows, venues.okx_trades_check, trades=True)

    assert recheck() == 0
    venues.CLOCK.sleep(31 * 86_400)
    assert recheck() == 0
    stop = 5 + venues.TRADE_STREAK_STOP  # the five 404s, then the streak of refused HEADs
    assert net.urls() == [row["url"] for row in rows[:stop]]
    assert set(recheck_state()["trades.gone"]) == {row["key"] for row in rows[:5]}
    refusing[0] = False
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    assert recheck() == 0
    assert net.urls()[stop:] == [row["url"] for row in rows[5:]]  # the 404 keys gone past
    assert "trades.gone" not in recheck_state()  # the walk ended: the next re-check HEADs them


@pytest.mark.parametrize("content", ["same", "changed"])
def test_a_kept_okx_file_listed_at_a_new_url_is_headed_and_downloaded_only_if_it_changed(
    disk: HistoryDisk, net: Net, content: str
) -> None:
    rows, body = seed_okx_trades(["BTC-USDT"], "2022-01")
    member = okx_name("BTC-USDT", "2022-01").removesuffix(".zip") + ".csv"
    served = body if content == "same" else okx_zip(member, O1, okx_rows("O1", 4, upper=True))
    moved = rows[0] | {"url": rows[0]["url"].replace("?v=1001", "?v=1002")}
    assert moved["url"] != rows[0]["url"]

    def serve(method: str, _url: str, headers: dict[str, str]) -> Answer:
        answer = file_answer(served, headers, etag=md5(served).upper())  # OKX: upper-case hex
        if method == "HEAD":
            answer.body = b""
        return answer

    net.route(OKX_FILES, serve)
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("okx")
    result = venues.okx_trade_unit(ctx, files, moved)
    files.close()
    methods = [method for method, _url, _headers in net.calls]
    assert {url for _method, url, _headers in net.calls} == {moved["url"]}
    saved = venues.Ledger("okx", "trades").get(moved["key"])
    assert saved is not None
    assert saved["url"] == moved["url"]
    assert (disk.root / moved["key"]).read_bytes() == served
    if content == "same":  # a new ?v= alone: the kept file stays, its new URL is recorded
        assert (result, methods) == ("skip", ["HEAD"])
        assert saved["etag"] == md5(body)
        files = venues.TradeFiles.open("okx")
        assert venues.okx_trade_unit(ctx, files, moved) == "skip"
        files.close()
        assert len(net.calls) == 1  # recorded: no HEAD again for the same URL
    else:
        assert (result, methods) == ("ok", ["HEAD", "GET"])


def okx_body(family: str, month: str, rows: int = 3, *, noise: bool = False) -> bytes:
    """A module-1 monthly zip of the family and month in layout O1 (noise: trade ids that do not
    compress, so the zip grows with its rows)."""
    lines = okx_rows("O1", rows, upper=True)
    if noise:
        lines = [
            line.replace(",", f",{hashlib.sha256(line.encode()).hexdigest()}", 1) for line in lines
        ]
    return okx_zip(okx_name(family, month).removesuffix(".zip") + ".csv", O1, lines)


def test_the_okx_trade_stage_keeps_from_on_the_utc8_label_and_runs_newest_month_first(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = ["BTC-USDT", "ETH-USDT"]
    swaps = [f"{name}-SWAP" for name in names]
    candle_rows = seed_candles(swaps, "2022-01-01") + seed_candles(swaps, "2022-02-01")
    universe = {swap: {"category": "1"} for swap in swaps}
    asked: list[str] = []
    net.route(OKX_LISTING, okx_listing(asked))
    months = ("2022-01", "2022-02")
    bodies = {okx_url(name, month): okx_body(name, month) for name in names for month in months}
    gone = okx_url("ETH-USDT", "2022-02")  # listed but 404

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        if url == gone:
            return Answer(404, {"content-length": "0"})
        return file_answer(bodies[url], headers, etag=md5(bodies[url]))

    net.route(OKX_FILES, serve)
    ctx = venues.Ctx()

    def stage(first: str, mode: str) -> dict[str, int]:
        monkeypatch.setitem(disk.cfg["trades"], "okx", {"from": first})
        return venues.okx_trades_stage(ctx, mode, universe, candle_rows)

    assert stage("2022-02", "list") == {}
    assert asked == ["2022-02"]  # trades.okx.from scopes the listing by its UTC+8 month label
    stage("earliest", "list")
    assert asked == ["2022-02", "2022-01"]
    assert stage("2022-03", "sync") == {}
    assert net.urls(OKX_FILES) == []  # and the files: none of the manifest in scope, none fetched
    assert stage("earliest", "sync") == {"ok": 3, "missing": 1}
    assert net.urls(OKX_FILES) == [  # newest month first across the families
        okx_url("BTC-USDT", "2022-02"),
        gone,
        okx_url("BTC-USDT", "2022-01"),
        okx_url("ETH-USDT", "2022-01"),
    ]
    key = f"okx/trades/ETH-USDT-SWAP/{okx_name('ETH-USDT', '2022-02')}"
    failed = venues.KeyLog("okx", "trades", "failed").get(key)
    assert failed is not None
    assert failed["reason"] == "listed but HTTP 404"
    assert stage("earliest", "sync") == {"skip": 3, "failing": 1}
    assert len(net.urls(OKX_FILES)) == 4  # the 404 waits for its retry


def test_the_okx_trade_stage_stops_at_a_streak_and_its_recheck_waits_for_the_pause(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    del disk
    names = [f"C{n:02d}-USDT" for n in range(12)]
    candle_rows = seed_candles([f"{name}-SWAP" for name in names])
    universe = {f"{name}-SWAP": {"category": "1"} for name in names}
    net.route(OKX_LISTING, okx_listing([]))
    net.route(OKX_FILES, lambda _m, _u, _h: Answer(503, {"content-length": "0"}))
    rechecks: list[str] = []

    def recheck(*_args: object, **_kwargs: object) -> int:
        rechecks.append("run")
        return 0

    monkeypatch.setattr(venues, "okx_recheck", recheck)
    ctx = venues.Ctx()
    stopped = venues.okx_trades_stage(ctx, "sync", universe, candle_rows)
    assert stopped == {"failed": venues.TRADE_STREAK_STOP, "stopped": 1}
    files = len(net.urls(OKX_FILES))
    assert files == venues.TRADE_STREAK_STOP * venues.FILE_TRIES  # the other files not walked
    assert venues.pause_suspects("okx") == {
        f"okx/trades/{name}-SWAP/{okx_name(name, '2022-01')}"
        for name in names[: venues.TRADE_STREAK_STOP]
    }
    assert venues.okx_trades_stage(ctx, "sync", universe, candle_rows) == {"paused": 1}
    assert len(net.urls(OKX_FILES)) == files
    assert rechecks == []  # the outage would meet the re-check too


def test_an_okx_trade_file_above_the_resume_size_continues_by_range(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(venues, "RESUME_MIN_BYTES", 1000)
    body = okx_body("BTC-USDT", "2022-01", 400, noise=True)
    assert len(body) > 6000
    digest = hashlib.md5(body, usedforsecurity=False)
    sums = {"content-md5": base64.b64encode(digest.digest()).decode()}
    cut = [True]

    def serve(_method: str, _url: str, headers: dict[str, str]) -> Answer:
        answer = file_answer(body, headers, etag=digest.hexdigest().upper(), **sums)
        if cut[0]:
            cut[0], answer.cut = False, 3000  # the connection breaks after 3000 bytes
        return answer

    net.route(OKX_FILES, serve)
    row = {
        "key": f"okx/trades/BTC-USDT-SWAP/{okx_name('BTC-USDT', '2022-01')}",
        "url": okx_url("BTC-USDT", "2022-01"),
        "period": "2022-01",
    }
    files = venues.TradeFiles.open("okx")
    assert venues.okx_trade_unit(venues.Ctx(), files, row) == "ok"
    files.close()
    assert [headers.get("Range") for _m, _u, headers in net.calls] == [None, "bytes=3000-"]
    assert (disk.root / row["key"]).read_bytes() == body
    saved = venues.Ledger("okx", "trades").get(row["key"])
    assert saved is not None
    assert (saved["md5"], saved["checksum"], saved["rows"]) == (
        digest.hexdigest(),
        "content-md5",
        400,
    )
    assert venues.load_json(venues.mfile("okx", "trades", ".partial.json")) == {}
    assert not list(disk.root.rglob("*.part"))


# ---------------------------------------------------------------- Kraken


def order(uid: str, direction: str, kind: str, ts: int) -> dict[str, Any]:
    return {
        "uid": uid,
        "tradeable": "PF_XBTUSD",
        "direction": direction,
        "quantity": "0.0037",
        "timestamp": ts - 5,
        "limitPrice": "60348.00",
        "orderType": kind,
        "reduceOnly": kind == "PartialLiquidation",
        "lastUpdateTimestamp": ts - 5,
    }


def element(
    uid: str, ts: int, *, taker: str = "Market", old: bool = False, executed: int | None = None
) -> dict[str, Any]:
    execution: dict[str, Any] = {
        "uid": uid,
        "makerOrder": order(f"m-{uid}", "Sell", "Post", ts),
        "takerOrder": order(f"t-{uid}", "Buy", taker, ts),
        "timestamp": ts if executed is None else executed,
        "quantity": "0.0037",
        "price": "59751",
        "markPrice": "59747.21224564051",
        "limitFilled": False,
        "usdValue": "221.08",
    }
    if old:
        execution["oldTakerOrder"] = order(f"o-{uid}", "Buy", "Limit", ts)
    return {
        "uid": f"e-{uid}",
        "timestamp": ts,
        "event": {"Execution": {"execution": execution, "takerReducedQuantity": ""}},
    }


def pages(*chunks: list[dict[str, Any]]) -> Callable[[str, str, dict[str, str]], Answer]:
    """Executions pages chained by continuation tokens P1, P2, ... (none on the last page)."""

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        index = int(query.get("continuation_token", ["P0"])[0][1:])
        token = f"P{index + 1}" if index + 1 < len(chunks) else None
        body = {"len": len(chunks[index]), "elements": chunks[index], "continuationToken": token}
        return json_answer(body)

    return serve


def kraken_day(day: int) -> dict[str, Any]:
    key = venues.unit_key(venues.KRAKEN_TRADES, "PF_XBTUSD", day, monthly=False)
    return {"key": key, "symbol": "PF_XBTUSD", "start": day, "end": day + venues.DAY, "kind": "d"}


def unit_lines(path: Path) -> list[list[str]]:
    lines = gzip.decompress(path.read_bytes()).decode("ascii").splitlines()
    assert lines[0] == venues.KRAKEN_TRADES_HEADER
    return [line.split(",") for line in lines[1:]]


def test_kraken_plan_takes_every_crypto_category_while_klines_keep_the_allow_list() -> None:
    """NFT is a measured crypto category (delisted PF_ of Kraken's expired list, PR2 integrated
    review): planned for trades, not in the klines allow-list. A category never measured is not
    planned."""
    now = ms(2026, 11, 25) + 30 * 60_000  # 00:30 UTC
    live = {"status": "live", "top": False}
    universe: dict[str, Any] = {
        "PF_XBTUSD": live | {"opening": ms(2026, 10, 15), "category": "Layer 1"},
        "PF_NFTUSD": live | {"opening": ms(2026, 11, 22), "category": "NFT"},
        "PF_PREDUSD": live | {"opening": ms(2026, 11, 22), "category": "Prediction markets"},
        "PF_USDTUSD": live | {"opening": ms(2026, 11, 23), "category": "Stablecoin"},
        "PF_AAPLXUSD": live | {"opening": ms(2026, 11, 1), "category": "xStocks"},
        "PF_TSLAUSD": live | {"opening": ms(2026, 11, 1), "category": "Equities"},
        "PF_DEADUSD": {"status": "delisted", "opening": ms(2026, 9, 28), "category": "DeFi"}
        | {"cut": ms(2026, 10, 20, 12), "top": False},
        "PF_NOCUTUSD": {"status": "delisted", "opening": ms(2026, 9, 28), "category": "Meme"}
        | {"cut": None, "top": False},
    }
    rows, info = venues.kraken_trade_plan(universe, now, venues.Scope("kraken", "", None))
    keys = [row["key"] for row in rows]
    assert keys[:3] == [  # 2026-11-24 ended only 30 min ago: its unit waits for the settle margin
        "kraken/trades/PF_NFTUSD/PF_NFTUSD-trades-2026-11-23.csv.gz",
        "kraken/trades/PF_USDTUSD/PF_USDTUSD-trades-2026-11-23.csv.gz",
        "kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-2026-11-23.csv.gz",
    ]
    assert max(row["end"] for row in rows) <= now - venues.KRAKEN_TRADES_SETTLE
    assert set(keys) >= {
        "kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-2026-10.csv.gz",
        "kraken/trades/PF_DEADUSD/PF_DEADUSD-trades-2026-09.csv.gz",
        "kraken/trades/PF_DEADUSD/PF_DEADUSD-trades-2026-10.csv.gz",
    }
    assert {key.split("/")[2] for key in keys} == {
        "PF_XBTUSD",
        "PF_NFTUSD",
        "PF_USDTUSD",
        "PF_DEADUSD",
    }
    assert info["excluded"] == {
        "PF_AAPLXUSD": "kraken-category:xStocks",
        "PF_TSLAUSD": "kraken-category:Equities",
    }
    assert info["unknown_category"] == {"PF_PREDUSD": "kraken-category:Prediction markets"}
    assert info["class_rules"]["kraken-category:NFT"] == 1
    dead = next(row for row in rows if row["key"].endswith("PF_DEADUSD-trades-2026-10.csv.gz"))
    assert dead["end"] == ms(2026, 10, 20, 12)
    plans = venues.kraken_plans(universe, now, TODAY)
    assert {row["symbol"] for row in plans["klines_1m"]} == {"PF_XBTUSD", "PF_DEADUSD"}
    # funding is crypto only too (decision 1 covers the non-trade history): the trade scope's
    # classes, so the TradFi and the unmeasured categories get no funding file
    funding = {row["symbol"] for row in plans["funding_1h"]}
    assert funding == {"PF_XBTUSD", "PF_NFTUSD", "PF_USDTUSD", "PF_DEADUSD"}
    assert venues.kraken_funding_excluded(universe) == {
        "PF_AAPLXUSD": "kraken-category:xStocks",
        "PF_PREDUSD": "kraken-category:Prediction markets",
        "PF_TSLAUSD": "kraken-category:Equities",
    }


def test_tokenized_gold_is_tradfi_on_every_venue_whatever_class_the_venue_gives_it() -> None:
    now = ms(2026, 11, 25, 12)
    usdt: dict[str, Any] = {"settle": "USDT", "quote": "USDT", "status": "Trading"}
    usdt |= {"symbolType": "", "first": ms(2026, 11, 1)}
    bybit = {"XAUTUSDT": usdt, "PAXGPERP": usdt | {"settle": "USDC"}, "BTCUSDT": usdt}
    rows, info = venues.bybit_trade_plan(bybit, now, venues.Scope("bybit", "", None))
    assert {row["key"].split("/")[2] for row in rows} == {"BTCUSDT"}
    assert info["excluded"] == {"PAXGPERP": "tokenized-gold", "XAUTUSDT": "tokenized-gold"}
    okx = {"XAUT-USDT-SWAP": {"category": "1"}}
    assert venues.okx_family_class("XAUT-USDT", okx) == (False, "tokenized-gold")
    assert venues.okx_family_class("PAXG-USDT", {}) == (False, "tokenized-gold")
    live = {"status": "live", "opening": ms(2026, 11, 1), "category": "Stablecoin"}  # as listed
    kraken = {"PF_PAXGUSD": live, "PF_XAUTUSD": live, "PF_USDTUSD": live}
    rows, info = venues.kraken_trade_plan(kraken, now, venues.Scope("kraken", "", None))
    assert {row["key"].split("/")[2] for row in rows} == {"PF_USDTUSD"}
    assert info["excluded"] == {"PF_PAXGUSD": "tokenized-gold", "PF_XAUTUSD": "tokenized-gold"}
    funding = venues.kraken_plans(kraken, now, TODAY)["funding_1h"]
    assert {row["symbol"] for row in funding} == {"PF_USDTUSD"}


def test_a_kraken_category_never_measured_is_not_planned_and_is_warned(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """PR2 integrated review (data-safety 7): a category outside both the TradFi list and the
    measured crypto set was planned as crypto with a warning, so a new Kraken TradFi category was
    downloaded until someone listed it; Bybit and OKX refuse an unknown class. It is not planned
    now, and the warning and the plan name it."""
    live = {"status": "live", "opening": ms(2026, 11, 1)}
    universe = {
        "PF_XBTUSD": live | {"category": "Layer 1"},
        "PF_USDCUSD": live | {"category": "Stablecoin"},
        "PF_CFGUSD": live | {"category": "Real-world assets"},
        "PF_NEWUSD": live | {"category": "Prediction markets"},
        "PF_BLANKUSD": live | {"category": ""},
    }
    caplog.set_level(logging.WARNING, logger="venues")
    now, scope = ms(2026, 11, 25, 12), venues.Scope("kraken", "", None)
    rows, info = venues.kraken_trade_plan(universe, now, scope)
    assert {row["symbol"] for row in rows} == {"PF_XBTUSD", "PF_USDCUSD", "PF_CFGUSD"}
    assert info["unknown_category"] == {
        "PF_BLANKUSD": "kraken-category:empty",
        "PF_NEWUSD": "kraken-category:Prediction markets",
    }
    assert info["unknown_category_rule"] == venues.KRAKEN_UNKNOWN_NOTE
    warned = [r.getMessage() for r in caplog.records if "never measured" in r.getMessage()]
    assert len(warned) == 1
    assert "not planned" in warned[0]


def test_a_kraken_month_is_sealed_and_a_day_planned_only_a_settle_margin_after_it_ended() -> None:
    """KRAKEN_TRADES_SETTLE from the measurement of 2026-11-27 (TIME-CALIBRATION-ALL-PHASES, PR2
    integrated review data-safety 3): the executions history held every execution within seconds
    of its time, so a unit is planned one hour (the documented safety margin) after it ended,
    instead of the unmeasured day."""
    assert venues.KRAKEN_TRADES_SETTLE == 3_600_000
    universe = {"PF_XBTUSD": {"status": "live", "opening": ms(2026, 10, 15), "category": "Layer 1"}}
    scope = venues.Scope("kraken", "", None)

    def keys(now: int) -> set[str]:
        return {row["key"] for row in venues.kraken_trade_plan(universe, now, scope)[0]}

    unit = "kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-{}.csv.gz"
    early = keys(ms(2026, 12, 1, 1) - 1)  # November ended 59:59.999 min ago
    assert unit.format("2026-11") not in early
    assert unit.format("2026-11-29") in early
    assert unit.format("2026-11-30") not in early
    late = keys(ms(2026, 12, 1, 1))  # an hour after: November is sealed into its month
    assert unit.format("2026-11") in late
    assert not any(
        key.startswith("kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-2026-11-") for key in late
    )
    assert unit.format("2026-12-01") not in late


def test_kraken_unit_follows_the_token_keeps_equal_timestamps_and_every_order_type(
    disk: HistoryDisk, net: Net
) -> None:
    day = ms(2026, 11, 20)
    net.route(
        KRAKEN_TRADES,
        pages(
            [
                element("a0", day - 1),  # before the unit (since is start - 1): dropped
                element("a1", day + 10),
                element("a2", day + 10, taker="PartialLiquidation"),
                element("a3", day + 20, old=True),
            ],
            [element("a4", day + 20), element("a5", day + venues.DAY)],  # a5 is the next unit's
        ),
    )
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "ok"
    files.close()
    queries = [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in net.urls()]
    assert [url.split("?")[0] for url in net.urls()] == [KRAKEN_TRADES + "PF_XBTUSD/executions"] * 2
    assert queries[0] == {
        "since": [str(day - 1)],
        "before": [str(day + venues.DAY)],
        "sort": ["asc"],
        "count": ["1000"],
    }
    assert queries[1]["continuation_token"] == ["P1"]
    columns = venues.KRAKEN_TRADES_HEADER.split(",")
    rows = unit_lines(disk.root / kraken_day(day)["key"])
    assert [row[columns.index("execution_uid")] for row in rows] == ["a1", "a2", "a3", "a4"]
    taker = columns.index("taker_order_type")
    assert [row[taker] for row in rows] == ["Market", "PartialLiquidation", "Market", "Market"]
    assert rows[2][columns.index("old_taker_order_type")] == "Limit"
    assert rows[0][columns.index("old_taker_order_type")] == ""
    executed = columns.index("execution_timestamp_ms")
    assert [row[executed] for row in rows] == [row[0] for row in rows]
    saved = venues.Ledger("kraken", "trades").get(kraken_day(day)["key"])
    assert saved is not None
    assert (saved["rows"], saved["first"], saved["last"]) == (4, day + 10, day + 20)


def test_kraken_unit_keeps_both_timestamps_when_they_differ(disk: HistoryDisk, net: Net) -> None:
    """Measured 2026-11-28: on some rows of 2025-03..2026-10-06 the element timestamp is 1 to 107
    ms after the execution timestamp (claude-85437152 kraken-ts-20261128/FACTS.md). Such a unit is
    written, not refused: timestamp_ms is the element timestamp the venue pages and orders by, the
    execution timestamp is the last column."""
    day = ms(2026, 10, 3)
    net.route(
        KRAKEN_TRADES,
        pages(
            [element("d1", day + 10, executed=day + 9), element("d2", day + 50, executed=day - 3)]
        ),
    )
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "ok"
    files.close()
    columns = venues.KRAKEN_TRADES_HEADER.split(",")
    rows = unit_lines(disk.root / kraken_day(day)["key"])
    stamps = [(row[0], row[columns.index("execution_timestamp_ms")]) for row in rows]
    assert stamps == [(str(day + 10), str(day + 9)), (str(day + 50), str(day - 3))]


def test_kraken_unit_puts_rows_up_to_the_reorder_window_in_timestamp_order(
    disk: HistoryDisk, net: Net
) -> None:
    """Measured 2026-11-28: in 2022-06..2025-01 the venue's page order is not by timestamp (rows up
    to seconds below an earlier one; the same order ascending, descending and in split windows).
    Rows up to KRAKEN_TRADES_REORDER_MS below the highest timestamp seen land in their place,
    across a page boundary too; rows of one timestamp keep the order they came in."""
    day = ms(2023, 6, 1)
    window = venues.KRAKEN_TRADES_REORDER_MS
    net.route(
        KRAKEN_TRADES,
        pages(
            [element("c1", day + 30), element("c2", day + 10)],
            [
                element("c3", day + 20),
                element("c4", day + 10),
                element("c5", day + 30 + window),  # c1..c4 stay held until here
                element("c6", day + 11 + window),  # 19 ms below c5, above the written c1
            ],
        ),
    )
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "ok"
    files.close()
    rows = unit_lines(disk.root / kraken_day(day)["key"])
    assert [row[1] for row in rows] == ["c2", "c4", "c3", "c1", "c6", "c5"]
    assert [int(row[0]) for row in rows] == sorted(int(row[0]) for row in rows)
    saved = venues.Ledger("kraken", "trades").get(kraken_day(day)["key"])
    assert saved is not None
    assert (saved["rows"], saved["first"], saved["last"]) == (6, day + 10, day + 30 + window)


def test_kraken_unit_accepts_a_row_the_measured_depth_below_the_highest_timestamp(
    disk: HistoryDisk, net: Net
) -> None:
    """The deepest step measured (PF_XBTUSD 2023-08, whole month, 2026-11-28): a row 30,205 ms
    below the highest element timestamp seen so far, and below a row that came before it. The
    window must hold that earlier row until the deep one arrives; any window under 30,205 ms
    writes r1 first and then refuses r3."""
    day = ms(2023, 8, 1)
    measured_depth = 30_205  # written out: the venue's measured value, never the code's constant
    net.route(
        KRAKEN_TRADES,
        pages(
            [element("r1", day + 11), element("r2", day + 10 + measured_depth)],
            [element("r3", day + 10)],  # measured_depth below r2, 1 ms below r1
        ),
    )
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "ok"
    files.close()
    rows = unit_lines(disk.root / kraken_day(day)["key"])
    assert [row[1] for row in rows] == ["r3", "r1", "r2"]


def test_kraken_rows_of_one_timestamp_keep_their_order_and_held_rows_flush_in_order(
    disk: HistoryDisk, net: Net
) -> None:
    """Rows of one element timestamp are written in the order the venue sent them, not by uid
    (z1 came before a1); every row still held when the walk ends is written in timestamp order
    (they came in falling order, all inside one window)."""
    day = ms(2023, 6, 1)
    net.route(
        KRAKEN_TRADES,
        pages(
            [element("f50", day + 50), element("z1", day + 40), element("a1", day + 40)],
            [element("f30", day + 30), element("f20", day + 20), element("f10", day + 10)],
        ),
    )
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "ok"
    files.close()
    rows = unit_lines(disk.root / kraken_day(day)["key"])
    assert [row[1] for row in rows] == ["f10", "f20", "f30", "z1", "a1", "f50"]


@pytest.mark.parametrize(
    "case",
    ["duplicate", "duplicate out of order", "unknown key", "below the reorder window"],
)
def test_kraken_unit_refuses_a_duplicate_an_unknown_shape_or_an_order_break(
    disk: HistoryDisk, net: Net, case: str
) -> None:
    day = ms(2026, 11, 20)
    chunk = [element("b1", day + 10), element("b2", day + 11)]
    if case == "duplicate":
        chunk.append(element("b2", day + 11))
    elif case == "duplicate out of order":  # sorted next to its twin before it is written
        chunk.append(element("b1", day + 10))
    elif case == "unknown key":
        chunk[1]["event"]["Execution"]["execution"]["executionType"] = "liquidation"
    else:  # b1 is written once b9 is a whole window past it; b3 then comes below b1
        chunk.append(element("b9", day + 10 + venues.KRAKEN_TRADES_REORDER_MS))
        chunk.append(element("b3", day + 9))
    net.route(KRAKEN_TRADES, pages(chunk))
    files = venues.TradeFiles.open("kraken", seals=True)
    ctx = venues.Ctx()
    assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "refused"
    assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "refused"
    files.close()
    assert len(net.calls) == 1  # recorded: not asked again by the same program within 30 days
    assert not (disk.root / kraken_day(day)["key"]).exists()
    assert not list(disk.root.rglob("*.part"))
    assert venues.KeyLog("kraken", "trades", "refused").get(kraken_day(day)["key"]) is not None


@pytest.mark.parametrize("outage", ["short", "long"])
def test_a_kraken_walk_asks_the_same_page_again_after_an_outage_of_a_few_rounds(
    disk: HistoryDisk, net: Net, outage: str
) -> None:
    day = ms(2026, 11, 20)
    walk = pages([element("o1", day + 10)], [element("o2", day + 20)])
    rounds = 1 if outage == "short" else venues.KRAKEN_PAGE_ROUNDS
    failures = [rounds * venues.API_TRIES]  # every try of that many rounds fails

    def serve(method: str, url: str, headers: dict[str, str]) -> Answer:
        if "continuation_token" in url and failures[0]:
            failures[0] -= 1
            return Answer(503, {"content-length": "0"})
        return walk(method, url, headers)

    net.route(KRAKEN_TRADES, serve)
    files = venues.TradeFiles.open("kraken", seals=True)
    result = venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day))
    files.close()
    tokens = [
        urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("continuation_token")
        for url in net.urls()
    ]
    if outage == "short":  # the walk goes on with the same token: nothing thrown away
        assert result == "ok"
        assert tokens == [None, *[["P1"]] * (venues.API_TRIES + 1)]
        uid = venues.KRAKEN_TRADES_HEADER.split(",").index("execution_uid")
        assert [row[uid] for row in unit_lines(disk.root / kraken_day(day)["key"])] == ["o1", "o2"]
    else:  # a longer one fails the unit as before, after KRAKEN_PAGE_ROUNDS rounds
        assert result == "failed"
        assert tokens == [None, *[["P1"]] * (venues.KRAKEN_PAGE_ROUNDS * venues.API_TRIES)]
        assert not (disk.root / kraken_day(day)["key"]).exists()


def test_after_a_page_used_up_its_rounds_later_units_get_one_round_until_a_page_answers(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    day = ms(2026, 11, 20)
    down = [True]

    def serve(method: str, url: str, headers: dict[str, str]) -> Answer:
        if down[0]:
            return Answer(503, {"content-length": "0"})
        return empty_page(method, url, headers)

    net.route(KRAKEN_TRADES, serve)
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("kraken", seals=True)

    def unit(days_back: int) -> tuple[str, int]:
        before = len(net.calls)
        result = venues.kraken_trade_unit(ctx, files, kraken_day(day - days_back * venues.DAY))
        return result, len(net.calls) - before

    every_round = venues.KRAKEN_PAGE_ROUNDS * venues.API_TRIES
    assert unit(0) == ("failed", every_round)
    assert unit(1) == ("failed", venues.API_TRIES)  # the outage goes on: one round only
    assert unit(2) == ("failed", venues.API_TRIES)
    down[0] = False
    assert unit(3) == ("ok", 1)
    down[0] = True
    assert unit(4) == ("failed", every_round)  # a page answered since: every round again
    files.close()


@pytest.mark.parametrize("token", ["header", "nowhere"])
def test_the_kraken_walk_reads_the_measured_continuation_and_truncation_headers(
    disk: HistoryDisk, net: Net, token: str
) -> None:
    day = ms(2026, 11, 20)
    full = [element(f"h{n:04d}", day + 10 + n) for n in range(venues.KRAKEN_TRADES_PAGE)]

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        head = {"content-type": "application/json"}
        if "continuation_token" in query:
            assert query["continuation_token"] == ["P1"]
            chunk = [element("last", day + 5000)]
        else:  # a full truncated page whose body carries no token (header names lower-cased)
            chunk = full
            head |= {"is-truncated": "true"}
            if token == "header":
                head |= {"next-continuation-token": "P1"}
        body = {"len": len(chunk), "elements": chunk, "continuationToken": None}
        return Answer(200, head, json.dumps(body).encode())

    net.route(KRAKEN_TRADES, serve)
    files = venues.TradeFiles.open("kraken", seals=True)
    result = venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day))
    files.close()
    if token == "header":  # the header's token continues the walk
        assert result == "ok"
        uid = venues.KRAKEN_TRADES_HEADER.split(",").index("execution_uid")
        rows = unit_lines(disk.root / kraken_day(day)["key"])
        assert (len(rows), rows[0][uid], rows[-1][uid]) == (1001, "h0000", "last")
    else:  # more follow but no token says where: never landed short
        assert result == "failed"
        assert len(net.calls) == 1
        assert not (disk.root / kraken_day(day)["key"]).exists()


def wide(digits: str) -> str:
    """The digits in full-width form (U+FF10..U+FF19): digits to a str pattern, but not ASCII."""
    return "".join(chr(0xFF10 + int(digit)) for digit in digits)


def test_a_number_in_other_digits_is_a_refusal_never_a_crash(disk: HistoryDisk, net: Net) -> None:
    day = ms(2026, 11, 20)
    chunk = [element("w1", day + 10)]
    chunk[0]["event"]["Execution"]["execution"]["price"] = wide("59751")
    net.route(KRAKEN_TRADES, pages(chunk))
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "refused"
    files.close()
    assert not (disk.root / kraken_day(day)["key"]).exists()
    with pytest.raises(venues.DataError):
        venues.num(wide("5"))  # the windowed REST datasets: a failed unit, not a crash
    line = f"BTC-USDT-SWAP,1,buy,1,1,{wide('1')}640966400000".encode()
    with pytest.raises(venues.Refused):
        venues.okx_trade_line(line, 6, "x")


def test_kraken_month_is_sealed_from_its_verified_days(disk: HistoryDisk, net: Net) -> None:
    month = ms(2026, 10, 1)
    held = {ms(2026, 10, 3): ["c1", "c2"], ms(2026, 10, 4): ["c3"]}

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        start = int(query["since"][0]) + 1
        chunk = [element(uid, start + 100 * n) for n, uid in enumerate(held.get(start, []))]
        return json_answer({"len": len(chunk), "elements": chunk, "continuationToken": None})

    net.route(KRAKEN_TRADES, serve)
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("kraken", seals=True)
    for day in held:
        assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "ok"
    days_fetched = len(net.calls)
    daily_bytes = sum((disk.root / kraken_day(day)["key"]).stat().st_size for day in held)
    for day in held:  # they landed at the controlled clock's TODAY (their mtime says so)
        os.utime(disk.root / kraken_day(day)["key"], ns=(TODAY * 10**6, TODAY * 10**6))
    row = {
        "key": venues.unit_key(venues.KRAKEN_TRADES, "PF_XBTUSD", month, monthly=True),
        "symbol": "PF_XBTUSD",
        "start": month,
        "end": venues.next_month(month),
        "kind": "m",
    }
    held.clear()  # a sealed day must come from its file, never from the venue again
    assert venues.kraken_trade_unit(ctx, files, row) == "sealed"
    files.close()
    starts = {
        int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["since"][0]) + 1
        for url in net.urls()[days_fetched:]
    }
    assert ms(2026, 10, 3) not in starts
    assert ms(2026, 10, 4) not in starts
    assert len(starts) == 29
    rows = unit_lines(disk.root / str(row["key"]))
    assert [r[1] for r in rows] == ["c1", "c2", "c3"]
    assert not list((disk.root / "kraken" / "trades" / "PF_XBTUSD").glob("*-2026-10-0?.csv.gz"))
    ledger = venues.Ledger("kraken", "trades")
    assert set(ledger.rows) == {row["key"]}
    # October's days ended more than 30 days before TODAY: backfill, landed and deleted alike;
    # the month ended 2026-11-01, inside the window: steady.
    month_bytes = (disk.root / str(row["key"])).stat().st_size
    assert growth_totals() == growth_row(sl=month_bytes, bl=daily_bytes, bd=daily_bytes)


def v1_unit(path: Path) -> None:
    """Rewrite a written trade unit as the program up to 2026-11-28 wrote it: the V1 header and no
    execution timestamp column (that program refused rows whose two timestamps differed)."""
    lines = gzip.decompress(path.read_bytes()).decode("ascii").splitlines()
    assert lines[0] == venues.KRAKEN_TRADES_HEADER
    body = [line.rpartition(",")[0] for line in lines[1:]]
    assert all(
        line.split(",")[0] == old.rpartition(",")[2]
        for line, old in zip(body, lines[1:], strict=True)
    )
    text = "".join(line + "\n" for line in [venues.KRAKEN_TRADES_HEADER_V1, *body])
    path.write_bytes(gzip.compress(text.encode("ascii"), 6, mtime=0))


def test_a_kraken_month_is_sealed_from_daily_files_of_the_previous_format(
    disk: HistoryDisk, net: Net
) -> None:
    """Daily files written before the execution timestamp column (KRAKEN_TRADES_HEADER_V1) pass
    every check and seal into a month in the current format, the column filled from timestamp_ms;
    no sealed day is asked from the venue again."""
    month = ms(2026, 10, 1)
    held = {ms(2026, 10, 3): ["v1", "v2"], ms(2026, 10, 4): ["v3"]}

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        start = int(query["since"][0]) + 1
        chunk = [element(uid, start + 100 * n) for n, uid in enumerate(held.get(start, []))]
        return json_answer({"len": len(chunk), "elements": chunk, "continuationToken": None})

    net.route(KRAKEN_TRADES, serve)
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("kraken", seals=True)
    for day in held:
        assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "ok"
        path = disk.root / kraken_day(day)["key"]
        v1_unit(path)
        venues.record_trade_unit(files.ledger, kraken_day(day), path)
    days_fetched = len(net.calls)
    row = {
        "key": venues.unit_key(venues.KRAKEN_TRADES, "PF_XBTUSD", month, monthly=True),
        "symbol": "PF_XBTUSD",
        "start": month,
        "end": venues.next_month(month),
        "kind": "m",
    }
    held.clear()
    assert venues.kraken_trade_unit(ctx, files, row) == "sealed"
    files.close()
    assert set(since_days(net.urls()[days_fetched:])).isdisjoint({ms(2026, 10, 3), ms(2026, 10, 4)})
    columns = venues.KRAKEN_TRADES_HEADER.split(",")
    rows = unit_lines(disk.root / str(row["key"]))  # asserts the current header
    assert [r[1] for r in rows] == ["v1", "v2", "v3"]
    assert all(len(r) == venues.KRAKEN_TRADES_NCOL for r in rows)
    assert [r[columns.index("execution_timestamp_ms")] for r in rows] == [r[0] for r in rows]


@pytest.mark.parametrize(
    "damage",
    [
        "execution timestamp",
        "missing middle cell",
        "extra middle cell",
        "current-width line under the V1 header",
        "header",
    ],
)
def test_reading_a_trade_unit_refuses_a_damaged_execution_column_or_header(
    tmp_path: Path, damage: str
) -> None:
    """Each damage keeps the first and last cells digits where it can, so the column count (not
    the digit checks) is what refuses the middle-cell and V1-header cases."""
    day = ms(2026, 11, 20)
    line = venues.kraken_execution(element("e1", day + 10, executed=day + 9), "PF_XBTUSD")[2]
    cells = line.split(",")
    header = venues.KRAKEN_TRADES_HEADER
    if damage == "execution timestamp":
        line = line.rpartition(",")[0] + ",9x"
    elif damage == "missing middle cell":
        line = ",".join(cells[:2] + cells[3:])
    elif damage == "extra middle cell":
        line = ",".join([*cells[:2], "1", *cells[2:]])
    elif damage == "current-width line under the V1 header":
        header = venues.KRAKEN_TRADES_HEADER_V1
    else:
        header = venues.KRAKEN_TRADES_HEADER_V1 + ",extra"
    assert cells[0].isdigit()
    assert line.rpartition(",")[2].isdigit() or damage == "execution timestamp"
    path = tmp_path / "unit.csv.gz"
    path.write_bytes(gzip.compress(f"{header}\n{line}\n".encode("ascii"), 6, mtime=0))
    with pytest.raises(venues.DataError):
        list(venues.read_trade_lines(path, day, day + venues.DAY))


@pytest.mark.parametrize(
    "receipt_ms",
    [
        pytest.param(0, id="month-after-the-receipt"),
        pytest.param(ms(2026, 11, 2), id="month-before-the-receipt"),
    ],
)
def test_a_dropped_daily_counts_by_its_landing_day_and_its_month_against_the_receipt(
    disk: HistoryDisk, net: Net, receipt_ms: int
) -> None:
    """delete_data counts a dropped daily by the day it landed (its mtime), not the day it goes
    (PR2 closing review): October's days landed the hour after each ended and go ~51 days later,
    when the month is sealed, as steady, netting out what they added; by the deletion day they
    were backfill. When October ended at or before the move receipt (the move brought those
    dailies along), its month file lands as backfill and its dailies net out as backfill too, so
    steady growth is not pulled low after the move."""
    receipt = disk.root / "manifests" / "move" / "receipt.json"
    body = json.loads(receipt.read_bytes())
    receipt.write_text(json.dumps(body | {"completed_ms": receipt_ms}), encoding="utf-8")
    month = ms(2026, 10, 1)
    held = {ms(2026, 10, 3): ["c1", "c2"], ms(2026, 10, 4): ["c3"]}

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        start = int(query["since"][0]) + 1
        chunk = [element(uid, start + 100 * n) for n, uid in enumerate(held.get(start, []))]
        return json_answer({"len": len(chunk), "elements": chunk, "continuationToken": None})

    net.route(KRAKEN_TRADES, serve)
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("kraken", seals=True)
    for day in held:
        assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "ok"
    daily_bytes = 0
    for day in held:  # each landed the hour after its day ended (its mtime says so)
        path = disk.root / kraken_day(day)["key"]
        daily_bytes += path.stat().st_size
        landed_ns = (day + venues.DAY + 3_600_000) * 10**6
        os.utime(path, ns=(landed_ns, landed_ns))
    before = growth_totals()  # the dailies' own landings at TODAY: backfill
    row = {
        "key": venues.unit_key(venues.KRAKEN_TRADES, "PF_XBTUSD", month, monthly=True),
        "symbol": "PF_XBTUSD",
        "start": month,
        "end": venues.next_month(month),
        "kind": "m",
    }
    held.clear()
    assert venues.kraken_trade_unit(ctx, files, row) == "sealed"
    files.close()
    assert not list((disk.root / "kraken" / "trades" / "PF_XBTUSD").glob("*-2026-10-0?.csv.gz"))
    month_bytes = (disk.root / str(row["key"])).stat().st_size
    after = growth_totals()
    sealed = {key: after[key] - before[key] for key in venues.GROWTH_KEYS}
    if receipt_ms < venues.next_month(month):
        assert sealed == growth_row(sl=month_bytes, sd=daily_bytes)
    else:
        assert sealed == growth_row(bl=month_bytes, bd=daily_bytes)


def since_days(urls: list[str]) -> list[int]:
    """The unit start (since + 1) of each executions request."""
    return [
        int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["since"][0]) + 1 for url in urls
    ]


def empty_page(_method: str, _url: str, _headers: dict[str, str]) -> Answer:
    return json_answer({"len": 0, "elements": [], "continuationToken": None})


def test_the_kraken_trade_stage_and_plan_follow_from_and_the_floor_year(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    days = [ms(2026, 11, 20), ms(2026, 10, 5), ms(2025, 12, 31)]
    net.route(KRAKEN_TRADES, empty_page)
    rows = [kraken_day(day) for day in reversed(days)]
    write_floor(disk, 2026)  # 2025 was rolled off
    monkeypatch.setitem(disk.cfg["trades"], "kraken", {"from": "2026-11"})
    assert venues.run_kraken_trades(venues.Ctx(), rows) == {"ok": 1}
    assert since_days(net.urls()) == [days[0]]
    monkeypatch.setitem(disk.cfg["trades"], "kraken", {"from": "earliest"})
    assert venues.run_kraken_trades(venues.Ctx(), rows) == {"skip": 1, "ok": 1}
    assert since_days(net.urls()) == [days[0], days[1]]  # the rolled year never asked
    universe = {"PF_XBTUSD": {"status": "live", "opening": ms(2026, 10, 15), "category": "DeFi"}}
    now = ms(2026, 11, 25, 12)
    plan, info = venues.kraken_trade_plan(universe, now, venues.Scope("kraken", "2026-11", None))
    assert {venues.ym(row["start"]) for row in plan} == {"2026-11"}
    assert info["scope"] == {"from": "2026-11", "earliest_trade_year": None}
    assert venues.kraken_trade_plan(universe, now, venues.Scope("kraken", "", 2027))[0] == []


def test_a_failing_kraken_unit_is_registered_and_waits_for_its_retry(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    net.route(KRAKEN_TRADES, lambda _m, _u, _h: Answer(503, {"content-length": "0"}))
    rows = [kraken_day(ms(2026, 9, 1))]
    assert venues.run_kraken_trades(venues.Ctx(), rows) == {"failed": 1}
    assert len(net.calls) == venues.KRAKEN_PAGE_ROUNDS * venues.API_TRIES
    failed = venues.KeyLog("kraken", "trades", "failed").get(rows[0]["key"])
    assert failed is not None
    assert failed["count"] == 1
    assert failed["reason"].startswith("ApiError: gave up after")
    calls = len(net.calls)
    assert venues.run_kraken_trades(venues.Ctx(), rows) == {"failing": 1}
    assert len(net.calls) == calls
    assert not list((venues.ROOT / "kraken").rglob("*.part"))


def test_a_kraken_unit_blocked_in_the_middle_of_its_walk_lands_and_counts_nothing(
    disk: HistoryDisk, net: Net
) -> None:
    day, older = ms(2026, 9, 2), ms(2026, 9, 1)

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        if "continuation_token" in url:
            return Answer(429, {"content-length": "0"})  # two strikes in a row block Kraken
        return json_answer(
            {"len": 1, "elements": [element("b1", day + 10)], "continuationToken": "P1"}
        )

    net.route(KRAKEN_TRADES, serve)
    assert venues.KRAKEN_STOP_AFTER == 2  # the second refusal in a row blocks Kraken, pinned
    rows = [kraken_day(older), kraken_day(day)]
    assert venues.run_kraken_trades(venues.Ctx(), rows) == {"blocked": 2}
    assert len(net.calls) == 1 + venues.KRAKEN_STOP_AFTER  # the older unit asks nothing
    assert not list((disk.root / "kraken" / "trades").rglob("*.csv.gz*"))
    files = venues.TradeFiles.open("kraken", seals=True)
    assert (files.failed.rows, files.refused.rows) == ({}, {})
    assert growth_totals() == growth_row()  # a blocked stage adds no bytes


def test_a_landed_kraken_unit_left_unrecorded_is_adopted_and_a_damaged_one_fetched_again(
    disk: HistoryDisk, net: Net
) -> None:
    day, other = ms(2026, 11, 20), ms(2026, 11, 19)
    net.route(KRAKEN_TRADES, pages([element("a1", day + 10)]))
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "ok"
    files.close()
    venues.mfile("kraken", "trades", ".done.jsonl").unlink()  # a crash before its ledger row
    damaged = disk.root / kraken_day(other)["key"]
    damaged.write_bytes(b"\x1f\x8b torn")  # landed, but not a whole gzip stream
    calls = len(net.calls)
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "adopted"
    assert len(net.calls) == calls  # read back, recorded, never asked again
    assert venues.kraken_trade_unit(ctx, files, kraken_day(other)) == "ok"
    assert len(net.calls) == calls + 1  # not adopted: fetched again
    files.close()
    saved = venues.Ledger("kraken", "trades").get(kraken_day(day)["key"])
    assert saved is not None
    assert (saved["note"], saved["rows"]) == ("adopted", 1)
    assert unit_lines(damaged) == []  # the whole (empty) day replaced the torn file


def test_a_damaged_daily_file_is_fetched_again_when_its_month_is_sealed(
    disk: HistoryDisk, net: Net
) -> None:
    month = ms(2026, 10, 1)
    held = {ms(2026, 10, 3): ["c1", "c2"], ms(2026, 10, 4): ["c3"]}

    def serve(_method: str, url: str, _headers: dict[str, str]) -> Answer:
        start = since_days([url])[0]
        chunk = [element(uid, start + 100 * n) for n, uid in enumerate(held.get(start, []))]
        return json_answer({"len": len(chunk), "elements": chunk, "continuationToken": None})

    net.route(KRAKEN_TRADES, serve)
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("kraken", seals=True)
    for day in held:
        assert venues.kraken_trade_unit(ctx, files, kraken_day(day)) == "ok"
    daily = disk.root / kraken_day(ms(2026, 10, 4))["key"]
    data = bytearray(daily.read_bytes())
    data[-6] ^= 0xFF  # its gzip CRC no longer matches; the size its ledger row names stays
    daily.write_bytes(bytes(data))
    asked = len(net.calls)
    row = {
        "key": venues.unit_key(venues.KRAKEN_TRADES, "PF_XBTUSD", month, monthly=True),
        "symbol": "PF_XBTUSD",
        "start": month,
        "end": venues.next_month(month),
        "kind": "m",
    }
    assert venues.kraken_trade_unit(ctx, files, row) == "sealed"
    files.close()
    starts = since_days(net.urls()[asked:])
    assert ms(2026, 10, 3) not in starts  # the good daily file is used
    assert ms(2026, 10, 4) in starts  # the damaged one is asked again
    assert len(starts) == 30
    assert [r[1] for r in unit_lines(disk.root / str(row["key"]))] == ["c1", "c2", "c3"]
    assert set(venues.Ledger("kraken", "trades").rows) == {row["key"]}


# ---------------------------------------------------------------- passes, config, guard


def test_trades_run_last_in_every_venue_pass(
    disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch
) -> None:
    del disk
    order_seen: list[str] = []

    def rest(_ctx: object, ds: venues.RestDs, _rows: object, _workers: int) -> dict[str, int]:
        order_seen.append(f"{ds.venue}:{ds.name}")
        return {}

    def stage(name: str) -> Callable[..., dict[str, int]]:
        def run(*_args: object, **_kwargs: object) -> dict[str, int]:
            order_seen.append(name)
            return {}

        return run

    monkeypatch.setattr(venues, "run_rest", rest)
    monkeypatch.setattr(venues, "run_bybit_trades", stage("bybit:trades"))
    monkeypatch.setattr(venues, "run_kraken_trades", stage("kraken:trades"))
    monkeypatch.setattr(venues, "okx_trades_stage", stage("okx:trades"))
    monkeypatch.setattr(venues, "run_archive", stage("okx:archive"))
    monkeypatch.setattr(venues, "okx_recheck", stage("okx:recheck"))
    monkeypatch.setattr(venues, "okx_funding_patch", lambda *_a: ([], {}))
    for venue, names in (
        ("bybit", [ds.name for ds in venues.BYBIT_DATASETS]),
        ("kraken", [ds.name for ds in venues.KRAKEN_DATASETS]),
        ("okx", ["candles_1m", "funding"]),
    ):
        for name in [*names, "trades"]:
            venues.write_manifest(venue, name, [])
    venues.write_atomic(venues.mfile("okx", "universe", ".json"), b"{}")
    ctx = venues.Ctx()
    for run in (venues.bybit_run, venues.okx_run, venues.kraken_run):
        order_seen.clear()
        run(ctx, "fetch")
        assert order_seen[-1].endswith(":trades"), order_seen
        assert sum(name.endswith(":trades") for name in order_seen) == 1


def test_a_clean_sync_pass_writes_the_pass_proof_and_an_unclean_one_does_not(
    disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch
) -> None:
    proof = disk.run / "venues.pass.json"
    held = [False]

    def bybit(ctx: venues.Ctx, mode: str) -> dict[str, Any]:
        assert mode == "sync"
        result = ctx.outcome("bybit", held[0], "failed" if held[0] else "skip")
        return {"trades": {result: 1}}

    monkeypatch.setitem(venues.VENUE_RUNS, "bybit", bybit)
    assert venues.run_venues(["bybit"], "sync") == {"bybit": True}
    written = json.loads(proof.read_bytes())
    assert written["tool"] == "venues"
    assert written["root"] == str(disk.root)
    assert written["held_refused"] == 0
    assert history_move.missing_passes(disk.cfg, written["finished_ms"] - 1) == ["mirror"]
    proof.unlink()
    held[0] = True  # a file the venue held is refused: no proof
    assert venues.run_venues(["bybit"], "sync") == {"bybit": False}
    assert not proof.exists()

    def broken(_ctx: venues.Ctx, _mode: str) -> dict[str, Any]:
        raise venues.GuardError("history guard: marker: gone")

    monkeypatch.setitem(venues.VENUE_RUNS, "bybit", broken)
    assert venues.run_venues(["bybit"], "sync") == {"bybit": False}
    assert not proof.exists()


def test_trade_files_waiting_in_their_registers_keep_the_hourly_cadence_without_complete_mark(
    disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch
) -> None:
    del disk
    counts: list[dict[str, int]] = []

    def bybit(_ctx: venues.Ctx, _mode: str) -> dict[str, Any]:
        return {"klines_1m": {"skip": 3}, "trades": counts[0]}

    monkeypatch.setitem(venues.VENUE_RUNS, "bybit", bybit)
    for waiting in ({"skip": 5, "refused": 2, "failing": 1}, {"paused": 1}, {"stopped": 1}):
        counts[:] = [waiting]
        assert venues.run_venue(venues.Ctx(), "bybit", "sync")  # a pass sooner changes nothing
        assert not venues.complete_mark("bybit").exists()  # but the venue is not complete
    counts[:] = [{"skip": 5, "failed": 1}]  # a new failure: tried again after SYNC_RETRY_S
    assert not venues.run_venue(venues.Ctx(), "bybit", "sync")
    counts[:] = [{"skip": 5, "absent": 1}]
    assert venues.run_venue(venues.Ctx(), "bybit", "sync")
    assert venues.complete_mark("bybit").exists()


def test_config_replaces_venues_enabled_and_locks_live_in_the_run_dir(disk: HistoryDisk) -> None:
    assert venues.enabled_venues() == ["bybit", "okx", "kraken"]
    for venue in ("bybit", "okx", "kraken"):
        disk.cfg["venues"][venue]["enabled"] = False
    disk.write_config()
    assert venues.main(disk.argv("sync")) == 0  # nothing enabled: an empty, clean pass
    assert (disk.run / ".venues.lock").exists()
    assert (disk.run / "venues.pass.json").exists()
    assert not (disk.root / ".venues.lock").exists()
    assert not (disk.root / "venues.enabled").exists()
    assert not (disk.root / "venues.log").exists()
    assert venues.main([*disk.argv("sync"), "--run-dir", str(disk.run.parent / "other")]) == 2


def test_check_and_help_are_read_only_and_a_failing_guard_refuses_every_write(
    disk: HistoryDisk, capsys: pytest.CaptureFixture[str]
) -> None:
    (disk.root / "manifests" / "move" / "receipt.json").unlink()
    before = tree(disk.mount.parent)
    assert venues.main(disk.argv("check")) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report["guard"].startswith("receipt:")
    with pytest.raises(SystemExit) as stopped:
        venues.main(["--help"])
    assert stopped.value.code == 0
    assert tree(disk.mount.parent) == before
    mount = tree(disk.mount)
    assert venues.main(disk.argv("fetch", "bybit")) == 1
    assert "WAITING_HISTORY_DISK" in capsys.readouterr().out
    assert tree(disk.mount) == mount
    with pytest.raises(venues.GuardError):
        venues.write_atomic(disk.root / "manifests" / "x.json", b"{}")
    with pytest.raises(venues.GuardError):
        venues.Ledger("bybit", "trades").add({"key": "bybit/trades/A/A2026-01-01.csv.gz"})
    assert not (disk.root / "manifests" / "x.json").exists()
    assert not venues.mfile("bybit", "trades", ".done.jsonl").exists()


@pytest.mark.parametrize("venue", ["bybit", "okx", "kraken"])
def test_a_guard_that_fails_during_a_trade_download_lands_nothing_and_registers_nothing(
    disk: HistoryDisk, net: Net, venue: str
) -> None:
    receipt = disk.root / "manifests" / "move" / "receipt.json"
    saved = receipt.read_bytes()
    day = ms(2026, 11, 20)
    pulled = [False]

    def answer(method: str, url: str, headers: dict[str, str]) -> Answer:
        if pulled[0]:
            receipt.unlink()  # the move receipt goes while the file downloads
        if venue == "kraken":
            return pages([element("g1", day + 10)])(method, url, headers)
        body = (
            gz(bybit_text("BTCUSDT", day, 5))
            if venue == "bybit"
            else okx_body("BTC-USDT", "2026-10")
        )
        return file_answer(body, headers, etag=md5(body))

    net.route({"bybit": BYBIT_FILES, "okx": OKX_FILES, "kraken": KRAKEN_TRADES}[venue], answer)
    row: dict[str, Any] = {
        "bybit": bybit_row(day),
        "okx": {
            "key": f"okx/trades/BTC-USDT-SWAP/{okx_name('BTC-USDT', '2026-10')}",
            "url": okx_url("BTC-USDT", "2026-10"),
            "period": "2026-10",
        },
        "kraken": kraken_day(day),
    }[venue]
    unit = {
        "bybit": venues.bybit_trade_unit,
        "okx": venues.okx_trade_unit,
        "kraken": venues.kraken_trade_unit,
    }[venue]
    files = venues.TradeFiles.open(venue, seals=venue == "kraken")
    dest = disk.root / row["key"]
    part = dest.with_name(dest.name + ".part")
    receipt.unlink()
    with pytest.raises(venues.GuardError):
        unit(venues.Ctx(), files, row)
    assert net.calls == []  # no request for a file that cannot be written
    receipt.write_bytes(saved)
    pulled[0] = True
    with pytest.raises(venues.GuardError):
        unit(venues.Ctx(), files, row)
    assert len(net.calls) == 1
    assert not dest.exists()  # not renamed into place
    assert part.exists()  # nor deleted while the guard fails
    assert not files.ledger.has(row["key"])
    assert (files.absent.rows, files.refused.rows, files.failed.rows) == ({}, {}, {})
    assert files.noted == []
    assert not venues.mfile(venue, "trades", ".done.jsonl").exists()


def test_the_loop_waits_for_the_guard_logging_once_per_verdict_change(
    disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    receipt = disk.root / "manifests" / "move" / "receipt.json"
    saved = receipt.read_bytes()
    receipt.unlink()
    for venue in ("bybit", "okx", "kraken"):
        disk.cfg["venues"][venue]["enabled"] = False
    disk.write_config()
    before = tree(disk.mount)
    waits: list[float] = []

    class Waits(Clock):
        def sleep(self, seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == 2:
                assert tree(disk.mount) == before  # nothing written while it waits
                receipt.write_bytes(saved)
            if len(waits) == 3:
                raise EndLoop
            super().sleep(seconds)

    monkeypatch.setattr(venues, "CLOCK", Waits())
    caplog.set_level(logging.INFO, logger="venues")
    with pytest.raises(EndLoop):
        venues.main(disk.argv("loop"))
    assert waits == [venues.SYNC_RETRY_S, venues.SYNC_RETRY_S, venues.SYNC_POLL_S]
    messages = [record.getMessage() for record in caplog.records]
    assert sum("WAITING_HISTORY_DISK" in message for message in messages) == 1
    assert sum("ready (guard ok)" in message for message in messages) == 1
    assert (disk.run / "venues.pass.json").exists()


def test_reserve_guard_refuses_when_statvfs_fails_and_uses_the_config_floor(
    disk: HistoryDisk,
) -> None:
    def broken(_path: Path) -> venues.StatVFS:
        raise OSError(5, "Input/output error")

    assert venues.ReserveGuard(statvfs=broken).ok() is False
    assert not (disk.root / "venues-gaps.jsonl").exists()
    free = [999]

    def reading(_path: Path) -> venues.StatVFS:
        return Fs(f_frsize=1, f_blocks=10**12, f_bavail=free[0])

    guard = venues.ReserveGuard(statvfs=reading)
    assert guard.ok() is False  # below the config floor of 1000 bytes
    assert json.loads((disk.root / "venues-gaps.jsonl").read_bytes())["pause_below"] == 1000
    free[0] = 1000 + 10 * 10**9  # the floor + the 10 GB resume margin: still paused
    assert guard.ok() is False
    free[0] += 1
    assert guard.ok() is True


def _guards() -> Iterator[str]:
    for name in ("deploy/router/history_move.py", "deploy/router/venues.py"):
        source = (PROJECT_ROOT / name).read_text(encoding="utf-8")
        node = next(
            n
            for n in ast.parse(source).body
            if isinstance(n, ast.FunctionDef) and n.name == "history_guard"
        )
        yield ast.dump(node, include_attributes=False)


def test_the_guard_is_the_verbatim_copy_of_history_move() -> None:
    assert len(set(_guards())) == 1


# ---------------------------------------------------------------- ledger and manifest writes


def test_the_ledger_file_is_rewritten_only_for_a_dropped_superseded_or_unreadable_line(
    disk: HistoryDisk,
) -> None:
    del disk
    keys = [f"bybit/trades/BTCUSDT/BTCUSDT2026-11-{day}.csv.gz" for day in (20, 21)]
    for key in keys:
        path = venues.safe_path(key)
        assert path is not None
        venues.write_atomic(path, b"x" * 7)
    ledger = venues.Ledger("bybit", "trades")
    for key in keys:
        ledger.add({"key": key, "bytes": 7})
    ledger.compact()
    first = ledger.path.stat().st_ino
    again = venues.Ledger("bybit", "trades")
    assert again.get(keys[0]) == {"key": keys[0], "bytes": 7}
    assert again.has(keys[1])
    assert not again.has("bybit/trades/BTCUSDT/BTCUSDT2026-11-22.csv.gz")
    again.compact()
    assert ledger.path.stat().st_ino == first  # nothing dropped or superseded: not rewritten
    again.add({"key": keys[0], "bytes": 7, "note": "again"})
    again.compact()
    assert ledger.path.stat().st_ino != first
    assert ledger.path.read_bytes().count(b"\n") == 2  # the superseded line is gone
    with ledger.path.open("ab") as handle:
        handle.write(b"{not json\n")
    second = ledger.path.stat().st_ino
    venues.Ledger("bybit", "trades").compact()
    assert ledger.path.stat().st_ino != second
    assert b"not json" not in ledger.path.read_bytes()
    gone = venues.safe_path(keys[1])
    assert gone is not None
    gone.unlink()
    third = venues.Ledger("bybit", "trades")
    third.compact()
    assert set(third.rows) == {keys[0]}
    assert venues.Ledger("bybit", "trades").get(keys[0]) == {
        "key": keys[0],
        "bytes": 7,
        "note": "again",
    }


def test_a_manifest_whose_rows_did_not_change_is_not_written_again(disk: HistoryDisk) -> None:
    del disk
    rows = [{"key": "bybit/trades/BTCUSDT/BTCUSDT2026-11-20.csv.gz"}]
    path = venues.mfile("bybit", "trades", ".jsonl")
    venues.write_manifest("bybit", "trades", rows, {"plan": {"unprobed": []}})
    first = path.stat().st_ino
    venues.write_manifest("bybit", "trades", rows, {"plan": {"unprobed": ["NEWUSDT"]}})
    assert path.stat().st_ino == first
    summary = venues.load_json(venues.mfile("bybit", "trades", ".summary.json"))
    assert isinstance(summary, dict)
    assert summary["plan"] == {"unprobed": ["NEWUSDT"]}  # the summary is always new
    assert venues.read_manifest("bybit", "trades") == rows
    more = [*rows, {"key": "bybit/trades/BTCUSDT/BTCUSDT2026-11-21.csv.gz"}]
    venues.write_manifest("bybit", "trades", more)
    assert path.stat().st_ino != first
    assert venues.read_manifest("bybit", "trades") == more
    path.write_bytes(b"{}\n")  # damaged: no longer what the summary names
    venues.write_manifest("bybit", "trades", more)
    assert venues.read_manifest("bybit", "trades") == more


def test_the_kraken_walk_stops_at_the_unit_end_even_if_before_were_not_honoured(
    disk: HistoryDisk, net: Net
) -> None:
    """Measured 2026-11-28: before is honoured (exclusive, on the element timestamp). Were it not,
    the walk goes on past a page that reaches end, past a page lying wholly within a window after
    end, and past a page that starts a window after end, because in an unsorted era a later page
    can still hold a row before end (d7); it stops at the first page whose every row lies a whole
    KRAKEN_TRADES_REORDER_MS past end, and the page after it is never asked."""
    day = ms(2026, 11, 20)
    end = day + venues.DAY
    window = venues.KRAKEN_TRADES_REORDER_MS
    net.route(
        KRAKEN_TRADES,
        pages(
            [element("d1", day + 10)],
            [element("d2", day + 20), element("d3", end + 5)],  # reaches the next unit
            [element("d4", end + 5), element("d5", end + 20_000)],  # wholly in [end, end + window)
            [element("d6", end + window + 5), element("d7", end - 100)],  # starts past the window
            [element("d8", end + 2 * window)],  # every row a window past end: the walk stops
            [element("d9", end + 3 * window)],  # what a venue ignoring before would send next
        ),
    )
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "ok"
    files.close()
    assert len(net.calls) == 5
    uid = venues.KRAKEN_TRADES_HEADER.split(",").index("execution_uid")
    rows = unit_lines(disk.root / kraken_day(day)["key"])
    assert [row[uid] for row in rows] == ["d1", "d2", "d7"]


# ---------------------------------------------------------------- roll-off, failures and holds


def write_floor(disk: HistoryDisk, year: int) -> None:
    """floor-year.json as history_move.py roll writes it right before deleting year - 1."""
    rolling = disk.root / "manifests" / "rolling"
    rolling.mkdir(parents=True, exist_ok=True)
    body = {"schema": 1, "earliest_trade_year": year, "rolled_year": year - 1, "at_ms": 1}
    (rolling / "floor-year.json").write_text(json.dumps(body), encoding="utf-8")


def test_a_year_rolled_off_during_the_stage_is_neither_fetched_nor_landed(
    disk: HistoryDisk, net: Net
) -> None:
    newer, older, oldest = ms(2026, 11, 20), ms(2025, 6, 1), ms(2024, 6, 1)
    days = {bybit_url(day): day for day in (newer, older, oldest)}

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        day = days[url]
        if day == newer:
            write_floor(disk, 2025)  # the roll-off of 2024 lands while the stage runs
        if day == older:
            write_floor(disk, 2026)  # and the one of 2025 while 2025's file downloads
        body = gz(bybit_text("BTCUSDT", day, 5))
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(oldest), bybit_row(older), bybit_row(newer)]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1, "rolled": 2}
    assert net.urls() == [bybit_url(newer), bybit_url(older)]  # 2024 never asked
    trades = disk.root / "bybit" / "trades" / "BTCUSDT"
    assert sorted(path.name for path in trades.iterdir()) == ["BTCUSDT2026-11-20.csv.gz"]
    assert set(venues.Ledger("bybit", "trades").rows) == {bybit_row(newer)["key"]}
    assert growth_totals() == growth_row(sl=len(gz(bybit_text("BTCUSDT", newer, 5))))


@pytest.mark.parametrize("venue", ["bybit", "okx"])
def test_a_retry_reads_the_floor_year_again_before_it_downloads(
    disk: HistoryDisk, net: Net, venue: str
) -> None:
    def serve(_method: str, _url: str, _headers: dict[str, str]) -> Answer:
        write_floor(disk, 2026)  # the roll-off of 2025 lands while the first try fails
        return Answer(500, {"content-length": "0"})

    net.route(BYBIT_FILES if venue == "bybit" else OKX_FILES, serve)
    files = venues.TradeFiles.open(venue)
    if venue == "bybit":
        assert venues.bybit_trade_unit(venues.Ctx(), files, bybit_row(ms(2025, 6, 1))) == "rolled"
    else:
        row = {
            "key": f"okx/trades/BTC-USDT-SWAP/{okx_name('BTC-USDT', '2025-06')}",
            "url": okx_url("BTC-USDT", "2025-06"),
            "period": "2025-06",
        }
        assert venues.okx_trade_unit(venues.Ctx(), files, row) == "rolled"
    files.close()
    assert len(net.calls) == 1  # no second try of a rolled year
    assert venues.KeyLog(venue, "trades", "failed").rows == {}


def test_a_kraken_unit_whose_year_rolls_off_during_its_walk_is_not_landed(
    disk: HistoryDisk, net: Net
) -> None:
    day = ms(2025, 6, 1)
    walk = pages([element("r1", day + 10)])

    def serve(method: str, url: str, headers: dict[str, str]) -> Answer:
        write_floor(disk, 2026)
        return walk(method, url, headers)

    net.route(KRAKEN_TRADES, serve)
    files = venues.TradeFiles.open("kraken", seals=True)
    assert venues.kraken_trade_unit(venues.Ctx(), files, kraken_day(day)) == "rolled"
    files.close()
    assert not (disk.root / kraken_day(day)["key"]).exists()
    assert not list(disk.root.rglob("*.part"))


def test_the_okx_etag_recheck_skips_a_kept_file_of_a_rolled_year(
    disk: HistoryDisk, net: Net
) -> None:
    member = "BTC-USDT-SWAP-trades-2022-01.csv"
    body = okx_zip(member, O1, okx_rows("O1", 4, upper=True))
    tag = md5(body)
    net.route(OKX_FILES, lambda _m, _u, headers: file_answer(body, headers, etag=tag))
    row = {
        "key": f"okx/trades/BTC-USDT-SWAP/{okx_name('BTC-USDT', '2022-01')}",
        "url": okx_url("BTC-USDT", "2022-01"),
        "period": "2022-01",
    }
    ctx = venues.Ctx()
    files = venues.TradeFiles.open("okx")
    assert venues.okx_trade_unit(ctx, files, row) == "ok"
    files.close()
    assert venues.okx_recheck(ctx, "trades", [row], venues.okx_trades_check, trades=True) == 0
    write_floor(disk, 2023)
    venues.CLOCK.sleep(31 * 86_400)
    calls = len(net.calls)
    assert venues.okx_recheck(ctx, "trades", [row], venues.okx_trades_check, trades=True) == 0
    assert len(net.calls) == calls  # no HEAD, no fetch for a rolled year


def test_a_failing_file_waits_for_its_retries_and_lands_after_its_last_failure(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    good, late = ms(2026, 11, 20), ms(2025, 3, 3)
    broken = [True]

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        if url == bybit_url(late) and broken[0]:
            return Answer(500, {"content-length": "0"})
        day = good if url == bybit_url(good) else late
        body = gz(bybit_text("BTCUSDT", day, 5))
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(good), bybit_row(late)]
    key = bybit_row(late)["key"]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1, "failed": 1}
    failed = venues.KeyLog("bybit", "trades", "failed").get(key)
    assert failed is not None
    assert (failed["count"], failed["reason"]) == (1, "HTTP 500")
    calls = len(net.calls)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"skip": 1, "failing": 1}
    assert len(net.calls) == calls  # not asked again before FAILED_RETRY_DAYS
    for count in range(2, venues.FAILED_STUCK + 1):
        venues.CLOCK.sleep(venues.FAILED_RETRY_DAYS * 86_400)
        assert venues.run_bybit_trades(venues.Ctx(), rows) == {"skip": 1, "failed": 1}
        failed = venues.KeyLog("bybit", "trades", "failed").get(key)
        assert failed is not None
        assert failed["count"] == count
    venues.CLOCK.sleep(venues.FAILED_RETRY_DAYS * 86_400)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"skip": 1, "failing": 1}
    broken[0] = False
    venues.CLOCK.sleep(venues.FAILED_STUCK_RETRY_DAYS * 86_400)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"skip": 1, "ok": 1}
    assert venues.KeyLog("bybit", "trades", "failed").rows == {}


def test_a_held_file_fetched_again_without_success_keeps_its_failure_and_every_pass_unclean(
    disk: HistoryDisk, net: Net
) -> None:
    day = ms(2026, 11, 20)
    body = gz(bybit_text("BTCUSDT", day, 5))
    broken = [False]

    def serve(_method: str, _url: str, headers: dict[str, str]) -> Answer:
        if broken[0]:
            return Answer(500, {"content-length": "0"})
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(day)]
    key = rows[0]["key"]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1}
    (disk.root / key).write_bytes(body[:-1])  # no longer the size its ledger row names
    broken[0] = True
    venues.CLOCK.sleep(60)
    ctx = venues.Ctx()
    assert venues.run_bybit_trades(ctx, rows) == {"failed": 1}
    assert ctx.held_refused == {"bybit": 1}
    failed = venues.KeyLog("bybit", "trades", "failed").get(key)
    assert failed is not None  # written after its file landed: kept by the pass's close
    assert failed["count"] == 1
    calls = len(net.calls)
    ctx = venues.Ctx()
    assert venues.run_bybit_trades(ctx, rows) == {"failing": 1}
    assert len(net.calls) == calls  # it waits for its retry: no three GETs at every pass
    assert ctx.held_refused == {"bybit": 1}  # and every such pass stays unclean
    broken[0] = False
    venues.CLOCK.sleep(venues.FAILED_RETRY_DAYS * 86_400)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"ok": 1}
    assert (disk.root / key).read_bytes() == body
    assert venues.KeyLog("bybit", "trades", "failed").rows == {}  # landed after its failure


@pytest.mark.parametrize("cause", ["outage", "unmeasured form"])
def test_a_streak_of_fresh_failures_or_refusals_stops_and_pauses_the_stage(
    disk: HistoryDisk, net: Net, cause: str
) -> None:
    del disk
    assert venues.TRADE_STREAK_STOP == 10  # the hard limit of a streak, pinned
    stop = 10
    days = [ms(2026, 9, day) for day in range(1, 16)]
    refused = [cause == "unmeasured form"]

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        if not refused[0] and cause == "outage" and len(net.calls) <= stop * venues.FILE_TRIES:
            return Answer(503, {"content-length": "0"})
        day = next(day for day in days if bybit_url(day) == url)
        text = bybit_text("BTCUSDT", day, 5)
        body = gz(text + "\n" if refused[0] else text)  # a blank last line: never measured
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(day) for day in days]
    result = "refused" if refused[0] else "failed"
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {result: stop, "stopped": 1}
    tries = 1 if refused[0] else venues.FILE_TRIES
    assert len(net.calls) == stop * tries  # the other files are not walked
    assert venues.KeyLog("bybit", "trades", "failed").rows == {}  # none of the streak registered
    calls = len(net.calls)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"paused": 1}
    assert len(net.calls) == calls
    refused[0] = False
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    counts = venues.run_bybit_trades(venues.Ctx(), rows)
    assert counts.get("ok") == (len(days) if cause == "outage" else len(days) - stop)


def test_a_streak_stop_never_comes_back_at_the_same_rows_and_its_failures_are_registered_later(
    disk: HistoryDisk, net: Net
) -> None:
    del disk
    assert venues.TRADE_STREAK_STOP == 10  # the hard limit of a streak, pinned
    stop = 10
    bad = [ms(2026, 9, day) for day in range(1, 13)]  # 12 bad days of one symbol, side by side
    good = ms(2025, 3, 3)

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        if url != bybit_url(good):
            return Answer(500, {"content-length": "0"})
        body = gz(bybit_text("BTCUSDT", good, 5))
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    rows = [bybit_row(day) for day in [*bad, good]]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"failed": stop, "stopped": 1}
    assert venues.KeyLog("bybit", "trades", "failed").rows == {}  # none registered at the stop
    streak = {bybit_row(day)["key"] for day in bad[-stop:]}  # newest first: Sep 12 back to Sep 3
    assert venues.pause_suspects("bybit") == streak
    venues.CLOCK.sleep(venues.TRADE_PAUSE_S)
    # The suspects fail again: registered at once, not a new streak; the walk goes past them.
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"failed": len(bad), "ok": 1}
    assert len(net.calls) == (stop + len(bad)) * venues.FILE_TRIES + 1
    failed = venues.KeyLog("bybit", "trades", "failed").rows
    assert set(failed) == {bybit_row(day)["key"] for day in bad}
    assert {row["count"] for row in failed.values()} == {1}
    assert venues.pause_suspects("bybit") == set()  # every suspect settled
    calls = len(net.calls)
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"failing": len(bad), "skip": 1}
    assert len(net.calls) == calls  # registered: each waits for its retry, no stop at all


@pytest.mark.parametrize(
    ("kind", "case"),
    [("failed", "due again"), ("failed", "new program"), ("refused", "new program")],
)
def test_known_failures_or_refusals_met_side_by_side_are_registered_and_never_stop_the_stage(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch, kind: str, case: str
) -> None:
    del disk
    bad = [ms(2026, 9, day) for day in range(1, 13)]  # more than a streak, side by side
    good = ms(2025, 3, 3)

    def serve(_method: str, url: str, headers: dict[str, str]) -> Answer:
        if url != bybit_url(good) and kind == "failed":
            return Answer(500, {"content-length": "0"})
        day = next(day for day in [*bad, good] if bybit_url(day) == url)
        text = bybit_text("BTCUSDT", day, 5)
        body = gz(text if day == good else text + "\n")  # a blank last line is refused
        return file_answer(body, headers, etag=md5(body))

    net.route(BYBIT_FILES, serve)
    files = venues.TradeFiles.open("bybit")
    register = files.failed if kind == "failed" else files.refused
    times = venues.FAILED_STUCK if kind == "failed" and case == "new program" else 1
    for day in bad:
        for _ in range(times):
            venues.refuse(register, bybit_row(day)["key"], "known")
    files.close()
    if case == "new program":  # every known row is asked again at once
        monkeypatch.setattr(venues, "PROGRAM", "another-version")
    else:
        venues.CLOCK.sleep(venues.FAILED_RETRY_DAYS * 86_400)
    rows = [bybit_row(day) for day in [*bad, good]]
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {kind: len(bad), "ok": 1}
    tries = venues.FILE_TRIES if kind == "failed" else 1
    assert len(net.calls) == len(bad) * tries + 1  # each known row asked once, then the good file
    kept = venues.KeyLog("bybit", "trades", kind).rows
    assert set(kept) == {bybit_row(day)["key"] for day in bad}
    assert {(row["count"], row["program"]) for row in kept.values()} == {
        (times + 1, venues.PROGRAM)
    }
    assert not venues.pause_path("bybit").exists()
    calls = len(net.calls)
    waiting = "failing" if kind == "failed" else "refused"
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {waiting: len(bad), "skip": 1}
    assert len(net.calls) == calls


def test_a_trade_stage_that_cannot_download_asks_nothing(
    disk: HistoryDisk, net: Net, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [bybit_row(ms(2025, 3, 3))]
    rolling = disk.root / "manifests" / "rolling"
    rolling.mkdir(parents=True)
    (rolling / "floor-year.json").write_text("{", encoding="utf-8")
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"scope_refused": 1}
    (rolling / "floor-year.json").unlink()
    full = Fs(f_frsize=1, f_blocks=10**12, f_bavail=999)  # below the config floor of 1000 bytes
    monkeypatch.setattr(venues, "RESERVE", venues.ReserveGuard(statvfs=lambda _path: full))
    assert venues.run_bybit_trades(venues.Ctx(), rows) == {"disk_reserve": 1}
    assert net.calls == []
    assert not (disk.root / "manifests" / "holds").exists()  # no tool writes a backfill hold


@pytest.mark.parametrize("failure", ["blocked", "error"])
def test_a_venue_pass_that_fails_before_its_trade_stage_is_logged_and_returns_false(
    disk: HistoryDisk, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    del disk

    def failing(_ctx: venues.Ctx, _mode: str) -> dict[str, Any]:
        if failure == "blocked":  # run_rest: a small-dataset row was blocked
            raise venues.Blocked("bybit klines_1m: 1 files not fetched")
        raise venues.DataError("answer has no result.list")  # a universe failure

    monkeypatch.setitem(venues.VENUE_RUNS, "bybit", failing)
    for mode in ("list", "sync", "fetch"):
        ctx = venues.Ctx()
        assert not venues.run_venue(ctx, "bybit", mode)
        assert "bybit" not in ctx.finished


# ---------------------------------------------------------------- the shared transport


@dataclass
class FakeResponse:
    """An http.client response: its body chunks, then the end of the body or a reset."""

    status: int
    chunks: list[bytes]
    reset: bool = False
    will_close: bool = False

    def getheaders(self) -> list[tuple[str, str]]:
        return [("Content-Length", str(sum(len(chunk) for chunk in self.chunks)))]

    def read(self, amt: int | None = None) -> bytes:
        if amt is None:
            data, self.chunks = b"".join(self.chunks), []
            return data
        if self.chunks:
            return self.chunks.pop(0)
        if self.reset:
            raise ConnectionResetError(104, "Connection reset by peer")
        return b""


@dataclass
class FakeConnections:
    """http.client.HTTPSConnection replaced: each request takes the next scripted answer (a
    response, or the exception getresponse raises); `used` records the connection of each one."""

    answers: list[FakeResponse | Exception]
    opened: int = 0
    used: list[int] = field(default_factory=list)

    def connect(self, host: str, *, timeout: float) -> FakeConnection:
        assert host == "static.okx.com"
        assert timeout > 0
        self.opened += 1
        return FakeConnection(self, self.opened)


@dataclass
class FakeConnection:
    script: FakeConnections
    number: int
    sock: None = None

    def request(self, method: str, target: str, headers: dict[str, Any]) -> None:
        assert (method, target, headers) == ("GET", OKX_TARGET, {})
        self.script.used.append(self.number)

    def getresponse(self) -> FakeResponse:
        answer = self.script.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def close(self) -> None:
        pass


OKX_TARGET = "/cdn/okex/traderecords/trades/monthly/202602/ETH-USDT-SWAP-trades-2026-02.zip?v=1001"


def fake_connections(
    monkeypatch: pytest.MonkeyPatch, answers: list[FakeResponse | Exception]
) -> FakeConnections:
    script = FakeConnections(answers)
    client = SimpleNamespace(**vars(http.client))
    client.HTTPSConnection = script.connect
    monkeypatch.setattr(venues, "http", SimpleNamespace(client=client))
    monkeypatch.setattr(venues, "_LOCAL", threading.local())  # no connection kept from elsewhere
    return script


def test_a_reset_inside_a_body_on_a_kept_connection_is_a_net_error_never_a_second_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://static.okx.com" + OKX_TARGET
    script = fake_connections(
        monkeypatch,
        [
            FakeResponse(200, [b"k" * 10]),  # the first file: the connection is kept alive
            FakeResponse(200, [b"a" * 100, b"b" * 100], reset=True),  # reset inside the body
            FakeResponse(200, [b"w" * 300]),  # what a request sent again would hand over
        ],
    )
    assert venues.transport("GET", url, {}, 30.0)[2] == b"k" * 10
    heads: list[int] = []
    written: list[bytes] = []
    with pytest.raises(venues.NetError):
        venues.transport(
            "GET", url, {}, 30.0, written.append, lambda status, _head: heads.append(status)
        )
    assert b"".join(written) == b"a" * 100 + b"b" * 100  # the body is never written twice
    assert heads == [200]
    assert script.used == [1, 1]  # not sent again


def test_a_kept_connection_closed_before_any_answer_is_opened_again_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://static.okx.com" + OKX_TARGET
    script = fake_connections(
        monkeypatch,
        [
            FakeResponse(200, [b"k" * 10]),
            http.client.RemoteDisconnected("Remote end closed connection without response"),
            FakeResponse(200, [b"a" * 50]),
        ],
    )
    venues.transport("GET", url, {}, 30.0)
    written: list[bytes] = []
    status, _head, body = venues.transport(
        "GET", url, {}, 30.0, written.append, lambda _status, _head: None
    )
    assert (status, body, b"".join(written)) == (200, b"", b"a" * 50)
    assert script.used == [1, 1, 2]  # the stale kept connection, then one fresh one
