"""Actual compressed publication, source schemas and capture/recovery boundaries."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
from typing import TYPE_CHECKING, Any

import pytest
from scripts import public_market_recorder as recorder

if TYPE_CHECKING:
    from pathlib import Path


def _room(monkeypatch: pytest.MonkeyPatch) -> None:
    class Space:
        f_bavail = 800 * 10**9
        f_blocks = 1000 * 10**9
        f_frsize = 1

    monkeypatch.setattr(os, "statvfs", lambda _root: Space())


def _rows(root: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(root.rglob("*.jsonl.gz"))
        for line in gzip.decompress(path.read_bytes()).splitlines()
    ]


def test_compressed_batches_preserve_payload_split_days_and_reuse_exact_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    journal = recorder.Journal(tmp_path)
    rows = [
        {"ts": 0, "data": {"buyRatio": "0.5000000001"}},
        {"ts": 86_400_000, "data": {"buyRatio": "0.4999999999"}},
    ]
    assert journal.publish("ratios/bybit/long_short/BTCUSDT/5min", rows) == 2
    journal.publish("ratios/bybit/long_short/BTCUSDT/5min", rows)
    assert len(list(tmp_path.rglob("*.jsonl.gz"))) == 2
    assert _rows(tmp_path) == rows
    assert not list(tmp_path.rglob(".publish-*"))


def test_existing_publication_conflict_preserves_original_and_cleans_own_temporary(
    tmp_path: Path,
) -> None:
    target = tmp_path / "saved"
    target.write_bytes(b"original")
    with pytest.raises(OSError, match="existing publication differs"):
        recorder.publish_bytes(target, b"other")
    assert target.read_bytes() == b"original"
    assert not list(tmp_path.glob(".publish-*"))


def test_publish_fsync_failure_cannot_issue_final_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(_fd: int) -> None:
        raise OSError("controlled fsync failure")

    monkeypatch.setattr(os, "fsync", refused)
    with pytest.raises(OSError, match="controlled fsync failure"):
        recorder.publish_bytes(tmp_path / "saved", b"new bytes")
    assert not list(tmp_path.iterdir())


def test_reserve_refusal_preserves_existing_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Full:
        f_bavail = 110 * 10**9
        f_blocks = 1000 * 10**9
        f_frsize = 1

    original = tmp_path / "earlier.gz"
    original.write_bytes(b"preserved")
    monkeypatch.setattr(os, "statvfs", lambda _root: Full())
    with pytest.raises(OSError, match="free-space floor"):
        recorder.Journal(tmp_path).publish("trades/binance", [{"ts": 0, "data": {}}])
    assert original.read_bytes() == b"preserved"
    assert list(tmp_path.iterdir()) == [original]


class PublicPeer:
    def __init__(self, replies: list[object]) -> None:
        self.replies = replies
        self.calls: list[tuple[str, str, dict[str, str] | None]] = []

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        self.calls.append((venue, path, params))
        return self.replies.pop(0)


def test_ratio_wire_contracts_keep_exact_values_and_page_before_boundary() -> None:
    bybit = PublicPeer(
        [
            {
                "result": {
                    "list": [
                        {
                            "symbol": "BTCUSDT",
                            "buyRatio": "0.5027",
                            "sellRatio": "0.4973",
                            "timestamp": "1696089600000",
                        }
                    ]
                }
            }
        ]
    )
    okx = PublicPeer([{"data": [["1630425600000", "7596.2651", "7149.4855"]]}])

    async def run() -> None:
        by_rows = await recorder.Ratio("bybit", "BTCUSDT", "long_short", "5min").page(
            bybit, before=1696262400000
        )
        ok_rows = await recorder.Ratio("okx", "BTC", "taker", "5m").page(okx, before=1630502400000)
        assert by_rows[0]["data"]["buyRatio"] == "0.5027"
        assert by_rows[0]["ts"] == 1696089600000
        assert ok_rows == [
            {"ts": 1630425600000, "data": ["1630425600000", "7596.2651", "7149.4855"]}
        ]

    asyncio.run(run())
    assert bybit.calls[0][1] == "/v5/market/account-ratio"
    assert bybit.calls[0][2] == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "period": "5min",
        "limit": "500",
        "endTime": "1696262400000",
    }
    assert okx.calls[0][1] == "/api/v5/rubik/stat/taker-volume"
    assert okx.calls[0][2] == {
        "ccy": "BTC",
        "period": "5m",
        "instType": "CONTRACTS",
        "end": "1630502400000",
    }


@pytest.mark.parametrize("symbol", ["../outside", "/absolute", "BTC/../../outside", "BTC\\other"])
def test_external_ratio_symbols_cannot_escape_journal(symbol: str) -> None:
    with pytest.raises(ValueError, match="unsupported"):
        recorder.Ratio("okx", symbol, "taker", "5m")


def test_top_fifty_are_current_usdt_perpetuals_ranked_by_actual_quote_volume(
    tmp_path: Path,
) -> None:
    instruments = [
        {
            "symbol": f"C{i}USDT",
            "status": "TRADING",
            "contractType": "PERPETUAL",
            "quoteAsset": "USDT",
        }
        for i in range(60)
    ]
    instruments.append(
        {
            "symbol": "EXPIRYUSDT",
            "status": "TRADING",
            "contractType": "CURRENT_QUARTER",
            "quoteAsset": "USDT",
        }
    )
    tickers = [{"symbol": f"C{i}USDT", "quoteVolume": str(i + 1)} for i in range(60)]
    tickers.append({"symbol": "EXPIRYUSDT", "quoteVolume": "9999999999999"})
    peer = PublicPeer([{"symbols": instruments}, tickers])
    selected = asyncio.run(recorder.select_symbols(peer))
    assert selected["symbols"] == [f"C{i}USDT" for i in range(59, 9, -1)]
    path = tmp_path / "symbols.json"
    recorder.publish_bytes(path, recorder.canonical(selected))
    assert recorder.inventory(path) == selected["symbols"]
    selected["symbols"][1] = selected["symbols"][0]
    path.write_bytes(recorder.canonical(selected))
    with pytest.raises(ValueError, match="fifty-symbol"):
        recorder.inventory(path)


def test_bybit_repeated_catalogue_cursor_refuses_instead_of_looping() -> None:
    peer = PublicPeer([{"result": {"list": [], "nextPageCursor": "same"}}] * 2)
    with pytest.raises(ValueError, match="cursor did not advance"):
        asyncio.run(recorder.bybit_symbols(peer))
    assert len(peer.calls) == 2


def test_taker_amounts_use_taker_side_and_trade_identity_without_inventing_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    buckets = recorder.TakerBuckets()
    buy = {"T": 1000, "s": "BTCUSDT", "S": "Buy", "v": "0.003", "p": "100.01", "i": "first"}
    sell = {"T": 1001, "s": "BTCUSDT", "S": "Sell", "v": "0.001", "p": "100.02", "i": "second"}
    buckets.observe({"data": [buy, sell, buy]})
    buckets.flush(recorder.Journal(tmp_path), all_rows=True)
    assert not buckets.buckets
    row = _rows(tmp_path)[0]
    assert row["buy_base"] == "0.003"
    assert row["sell_base"] == "0.001"
    assert row["buy_quote"] == "0.30003"
    assert row["sell_quote"] == "0.10002"
    assert row["buy_sell_base_ratio"] == "3"
    assert row["observed_trades"] == 2
    assert row["coverage"] == "observed_live_stream"


def test_actual_process_lock_prevents_second_recorder_and_releases_on_close(tmp_path: Path) -> None:
    with recorder.take_lock(tmp_path, "live"), pytest.raises(BlockingIOError):
        recorder.take_lock(tmp_path, "live")
    with recorder.take_lock(tmp_path, "live") as acquired:
        assert not acquired.closed


def test_cursor_never_advances_when_actual_data_publication_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    peer = PublicPeer([{"data": [["1630425600000", "1.25"]]}])

    async def catalogue(_http: object, *, history: bool) -> list[recorder.Ratio]:
        assert history is False
        return [recorder.Ratio("okx", "BTC", "long_short", "5m")]

    def refused(*_args: object) -> int:
        raise OSError("controlled data publication failure")

    monkeypatch.setattr(recorder, "PublicHTTP", lambda: peer)
    monkeypatch.setattr(recorder, "ratio_catalogue", catalogue)
    monkeypatch.setattr(recorder.Journal, "publish", refused)
    with pytest.raises(RuntimeError, match="1 public ratio jobs failed"):
        asyncio.run(recorder.ratios(tmp_path, once=True, history=False))
    assert not list(tmp_path.rglob("*.json"))


def test_gzip_serialization_failure_keeps_buffer_for_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    buffer = recorder.StreamBatch(recorder.Journal(tmp_path), "trades/binance")
    buffer.append({"e": "aggTrade", "s": "BTCUSDT", "a": 123})
    real = gzip.compress

    def refused(*_args: object, **_kwargs: object) -> bytes:
        raise OSError("controlled compressor failure")

    monkeypatch.setattr(gzip, "compress", refused)
    with pytest.raises(OSError, match="controlled compressor failure"):
        buffer.flush()
    assert len(buffer.rows) == 1
    assert not list(tmp_path.rglob("*.gz"))
    monkeypatch.setattr(gzip, "compress", real)
    buffer.flush()
    assert not buffer.rows
    assert _rows(tmp_path)[0]["data"]["a"] == 123
