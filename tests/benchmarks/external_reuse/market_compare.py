"""Offline, real-package market-book comparison; never a full trading-engine receipt.

Both arms receive identical JSON strings. Bybit/OKX use their actual wire decoders;
Kraken uses the domain frame seam (main has no wired market codec); Binance uses
the snapshot-install/book-update seam, deliberately excluding HTTP scheduling.
The hybrid deliberately retains the native book as a guard: its cost is measured,
and this experiment makes no claim that the hybrid removes that native code.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import logging
import platform
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from trader.adapters.bybit.stream_codec import BybitBookEvent, decode_frame as decode_bybit
from trader.adapters.okx.stream_codec import OkxDataEvent, decode_frame as decode_okx
from trader_domain.order_book import ApplyOutcome, DepthDelta, DepthSnapshot, LocalOrderBook, join_rule
from trader_domain.ws_book import (
    BybitBookSync,
    KrakenBookFrame,
    KrakenBookSync,
    KrakenFrameKind,
    OkxBookChannel,
    OkxBookFrame,
    OkxBookSync,
    Resync,
)

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "unit" / "domain" / "data"
RECEIPT_SECONDS = 1_800_000_000.0
PERPETUAL_SYMBOLS = {
    "binance": ("BTCUSDT", "BTC-USDT-PERP"),
    "bybit": ("BTCUSDT", "BTC-USDT-PERP"),
    "okx": ("BTC-USDT-SWAP", "BTC-USDT-PERP"),
    "kraken": ("PF_SOLUSD", "SOL-USD-PERP"),
}


def _encoded(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _levels(raw: Any) -> tuple[tuple[Decimal, Decimal], ...]:
    return tuple((Decimal(str(row[0])), Decimal(str(row[1]))) for row in raw)


def _top_fingerprint(bids: Any, asks: Any) -> str:
    def normalize(rows: Any, reverse: bool) -> list[list[str]]:
        return [
            [str(Decimal(str(price)).normalize()), str(Decimal(str(size)).normalize())]
            for price, size in sorted(rows, reverse=reverse)[:5]
        ]

    body = [normalize(bids, True), normalize(asks, False)]
    return hashlib.sha256(_encoded(body).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Event:
    kind: str
    raw: str


@dataclass(frozen=True)
class Scenario:
    venue: str
    name: str
    events: tuple[Event, ...]
    probe_index: int
    expect_available: bool
    expected_top: str | None = None
    expected_event_ms: int | None = None
    fixture_note: str = ""
    expected_sequence: int | None = None


def _read_capture(path: Path) -> list[dict[str, Any]]:
    body = json.loads(path.read_text(encoding="utf-8"))
    return [entry["msg"] for entry in body["frames"] if entry.get("dir") != "out"]


def _snapshot_kind(venue: str, row: dict[str, Any]) -> bool:
    if venue == "binance":
        return "lastUpdateId" in row
    if venue == "bybit":
        return row.get("type") == "snapshot"
    if venue == "okx":
        return row.get("action") == "snapshot"
    return row.get("feed") == "book_snapshot"


def _oracle_top(venue: str, rows: list[dict[str, Any]]) -> str:
    """Independent absolute-quantity map, only for the known-valid capture path."""
    bids: dict[Decimal, Decimal] = {}
    asks: dict[Decimal, Decimal] = {}
    for row in rows:
        snapshot = _snapshot_kind(venue, row)
        if snapshot:
            bids.clear()
            asks.clear()
        if venue == "binance":
            updates = (row["bids"], row["asks"]) if snapshot else (row["b"], row["a"])
        elif venue == "bybit":
            updates = (row["data"]["b"], row["data"]["a"])
        elif venue == "okx":
            updates = (row["data"][0]["bids"], row["data"][0]["asks"])
        elif snapshot:
            updates = (
                [[level["price"], level["qty"]] for level in row["bids"]],
                [[level["price"], level["qty"]] for level in row["asks"]],
            )
        else:
            update = [[row["price"], row["qty"]]]
            updates = (update, []) if row["side"] == "buy" else ([], update)
        for side, levels in zip((bids, asks), updates, strict=True):
            for price, size in _levels(levels):
                if size == 0:
                    side.pop(price, None)
                else:
                    side[price] = size
    return _top_fingerprint(bids.items(), asks.items())


def _source_rows() -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    bybit_path = FIXTURES / "ws_book" / "bybit_orderbook50_btcusdt.json"
    okx_path = FIXTURES / "ws_book" / "okx_books_btc.json"
    full_kraken_path = Path(__file__).with_name("market") / "kraken_full_pf_solusd.json"
    kraken_path = full_kraken_path if full_kraken_path.exists() else FIXTURES / "ws_book" / "kraken" / "sol_sample.json"
    binance_path = FIXTURES / "ob_btcusdt_straddle.json"
    bybit = _read_capture(bybit_path)
    okx = _read_capture(okx_path)
    kraken_capture = json.loads(kraken_path.read_text(encoding="utf-8"))
    if kraken_path == full_kraken_path and (kraken_capture.get("status") != "COMPLETE" or kraken_capture.get("trimmed") is not False):
        raise ValueError("full Kraken capture is not marked complete and untrimmed")
    kraken_all = kraken_capture["frames"]
    kraken: list[dict[str, Any]] = []
    for row in kraken_all:
        if row.get("feed") not in {"book_snapshot", "book"}:
            continue
        if kraken and row["feed"] == "book" and row["seq"] != kraken[-1]["seq"] + 1:
            break
        kraken.append(row)
    captured = json.loads(binance_path.read_text(encoding="utf-8"))
    snapshot = captured["snapshot"]
    # This is a book-update seam, not the asynchronous REST/buffer handshake.
    binance = [snapshot] + [
        row for row in captured["events"] if row["u"] >= snapshot["lastUpdateId"]
    ]
    evidence = [
        {
            "path": str(path.relative_to(ROOT)).replace("\\", "/"),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in (bybit_path, okx_path, kraken_path, binance_path)
    ]
    return {"binance": binance, "bybit": bybit, "okx": okx, "kraken": kraken}, evidence


def _mutation_target(venue: str, row: dict[str, Any]) -> dict[str, Any]:
    if venue == "bybit":
        return row["data"]
    if venue == "okx":
        return row["data"][0]
    return row


def _tail_metadata(venue: str, row: dict[str, Any]) -> tuple[int, int]:
    target = _mutation_target(venue, row)
    sequence_key = {"binance": "u", "bybit": "u", "okx": "seqId", "kraken": "seq"}[venue]
    timestamp_key = {"binance": "E", "bybit": "ts", "okx": "ts", "kraken": "timestamp"}[venue]
    timestamp_source = row if venue == "bybit" else target
    return int(target[sequence_key]), int(timestamp_source[timestamp_key])


def build_scenarios() -> tuple[list[Scenario], list[dict[str, Any]]]:
    sources, evidence = _source_rows()
    scenarios: list[Scenario] = []
    for venue, rows in sources.items():
        if len(rows) < 4:
            raise ValueError(f"{venue}: at least a snapshot and three continuous deltas required")
        events = tuple(Event("snapshot" if _snapshot_kind(venue, row) else "delta", _encoded(row)) for row in rows)
        note = "captured prefix"
        if venue == "kraken" and not (Path(__file__).with_name("market") / "kraken_full_pf_solusd.json").exists():
            note = "recorded SOL prices on an explicitly trimmed 25-level subset; no full-book claim"
        last_sequence, last_ms = _tail_metadata(venue, rows[-1])
        scenarios.append(Scenario(venue, "normal_capture", events, len(events) - 1, True, _oracle_top(venue, rows), expected_event_ms=last_ms, fixture_note=note, expected_sequence=last_sequence))
        prefix = list(events[:4])
        for name, payload in (("duplicate", events[3].raw), ("out_of_order", events[2].raw), ("gap", events[5].raw if len(events) > 5 else events[-1].raw)):
            sequence = tuple(prefix + [Event("delta", payload)])
            expected = venue == "binance" and name in {"duplicate", "out_of_order"}
            scenarios.append(Scenario(venue, name, sequence, len(sequence) - 1, expected, fixture_note="deterministic mutation of the same captured prefix"))
        for name in ("missing_sequence", "negative_quantity", "missing_timestamp"):
            mutated = json.loads(events[4].raw if len(events) > 4 else events[3].raw)
            target = _mutation_target(venue, mutated)
            if name == "missing_sequence":
                target.pop({"binance": "pu", "bybit": "u", "okx": "prevSeqId", "kraken": "seq"}[venue], None)
            elif name == "missing_timestamp":
                (mutated if venue == "bybit" else target).pop({"binance": "E", "bybit": "ts", "okx": "ts", "kraken": "timestamp"}[venue], None)
            elif venue == "kraken":
                target["qty"] = "-1"
            else:
                key = "bids" if venue == "okx" else "b"
                target[key] = [["1", "-1"]]
            sequence = tuple(prefix + [Event("delta", _encoded(mutated))])
            scenarios.append(Scenario(venue, name, sequence, len(sequence) - 1, False, fixture_note="synthetic malformed field on recorded bytes"))
        invalid_json = tuple(prefix + [Event("delta", "{")])
        scenarios.append(Scenario(venue, "malformed_json", invalid_json, len(invalid_json) - 1, False))
        # A fresh instance is the explicit offline reconnect/power-loss boundary.
        reset = tuple(prefix + [Event("reset", "{}")])
        scenarios.append(Scenario(venue, "reconnect_drops_old_book", reset, len(reset) - 1, False, fixture_note="cold provider reconstruction, not transport or durable-FULL recovery"))
        recovery = tuple(prefix + [Event("reset", "{}")] + list(events))
        scenarios.append(Scenario(venue, "cold_replay_recovery", recovery, len(recovery) - 1, True, _oracle_top(venue, rows), expected_event_ms=last_ms, fixture_note=note, expected_sequence=last_sequence))
        restored = tuple(prefix + [Event("delta", "{")] + list(events))
        scenarios.append(Scenario(venue, "malformed_then_snapshot_recovery", restored, len(restored) - 1, True, _oracle_top(venue, rows), expected_event_ms=last_ms, fixture_note=note, expected_sequence=last_sequence))
    rows = sources["okx"]
    heartbeat = json.loads(_encoded(rows[-1]))
    heartbeat["action"] = "update"
    data = heartbeat["data"][0]
    data.update({"prevSeqId": data["seqId"], "bids": [], "asks": [], "ts": str(int(data["ts"]) + 1000)})
    sequence = tuple(Event("snapshot" if _snapshot_kind("okx", row) else "delta", _encoded(row)) for row in rows) + (Event("delta", _encoded(heartbeat)),)
    scenarios.append(Scenario("okx", "quiet_heartbeat", sequence, len(sequence) - 1, True, _oracle_top("okx", rows), int(data["ts"]), "synthetic documented empty heartbeat after the recorded prefix"))
    return scenarios, evidence


class NativeBook:
    def __init__(self, venue: str):
        self.venue = venue
        symbol, _ = PERPETUAL_SYMBOLS[venue]
        self.sync: Any = {
            "binance": lambda: LocalOrderBook(symbol, 1000, 1),
            "bybit": lambda: BybitBookSync(symbol, 50),
            "okx": lambda: OkxBookSync(symbol, OkxBookChannel.BOOKS),
            "kraken": lambda: KrakenBookSync(symbol),
        }[venue]()
        self.error: str | None = None
        self.emitted = 0
        self.last_ms: int | None = None
        self.forward_eligible = False

    async def consume(self, event: Event) -> None:
        self.error = None
        self.forward_eligible = False
        previous_ms = self.last_ms
        try:
            if self.venue == "bybit":
                decoded = decode_bybit(event.raw)
                if not isinstance(decoded, BybitBookEvent):
                    raise ValueError("native codec refused the book frame")
                result = self.sync.apply(decoded.frame)
                self.last_ms = decoded.frame.ts_ms
            elif self.venue == "okx":
                decoded = decode_okx(event.raw)
                if not isinstance(decoded, OkxDataEvent) or len(decoded.values) != 1 or not isinstance(decoded.values[0], OkxBookFrame):
                    raise ValueError("native codec refused the book frame")
                result = self.sync.apply(decoded.values[0])
                self.last_ms = decoded.values[0].ts_ms
            elif self.venue == "kraken":
                row = json.loads(event.raw)
                snapshot = event.kind == "snapshot"
                if snapshot:
                    bids = tuple((Decimal(str(x["price"])), Decimal(str(x["qty"]))) for x in row["bids"])
                    asks = tuple((Decimal(str(x["price"])), Decimal(str(x["qty"]))) for x in row["asks"])
                else:
                    level = ((Decimal(str(row["price"])), Decimal(str(row["qty"]))),)
                    bids, asks = (level, ()) if row["side"] == "buy" else ((), level)
                frame = KrakenBookFrame(row["product_id"], KrakenFrameKind.SNAPSHOT if snapshot else KrakenFrameKind.DELTA, row["seq"], row["timestamp"], bids, asks)
                result = self.sync.apply(frame)
                self.last_ms = frame.ts_ms
            else:
                row = json.loads(event.raw)
                if event.kind == "snapshot":
                    result = self.sync.load_snapshot(DepthSnapshot(row["lastUpdateId"], row["E"], row["T"], _levels(row["bids"]), _levels(row["asks"]), 1000))
                else:
                    result = self.sync.apply(DepthDelta(row["s"], row["U"], row["u"], row["pu"], row["E"], row["T"], _levels(row["b"]), _levels(row["a"])))
                self.last_ms = row["E"]
            if isinstance(result, Resync):
                self.error = str(result.reason)
            elif result is ApplyOutcome.IGNORED_OLD:
                # The native guard retained its last valid book. Do not replay the
                # rejected stale delta into the downstream provider in the hybrid.
                self.last_ms = previous_ms
            else:
                self.emitted += 1
                self.forward_eligible = True
        except (ValueError, KeyError, TypeError, ArithmeticError) as error:
            self.error = type(error).__name__
            self.sync.reset()

    def state(self) -> dict[str, Any]:
        view = self.sync.view()
        available = view is not None
        return {
            "available": available,
            "top_sha256": None if view is None else _top_fingerprint(view.bids, view.asks),
            "sequence": None if view is None else view.last_update_id,
            "event_ms": self.last_ms if available else None,
            "error": self.error,
            "emitted": self.emitted,
            "internal_book_retained": available,
        }

    async def close(self) -> None:
        return None


class OfflineConnection:
    """Public subscribe transport boundary: preserve writes, open no socket."""

    address = "wss://fixture.invalid/public/linear"
    uuid = "offline-fixture"

    def __init__(self) -> None:
        self.subscription: dict[str, list[str]] = {}
        self.writes: list[str] = []

    async def write(self, message: str) -> None:
        self.writes.append(message)


class CryptofeedBook:
    def __init__(self, venue: str):
        # Imported real packages, never AST copies or substitute implementations.
        from cryptofeed.defines import L2_BOOK, PERPETUAL
        from cryptofeed.exchanges.binance_futures import BinanceFutures
        from cryptofeed.exchanges.bybit import Bybit
        from cryptofeed.exchanges.kraken_futures import KrakenFutures
        from cryptofeed.exchanges.okx import OKX
        from cryptofeed.symbols import Symbols

        self.venue = venue
        self.wire, self.standard = PERPETUAL_SYMBOLS[venue]
        cls = {"binance": BinanceFutures, "bybit": Bybit, "okx": OKX, "kraken": KrakenFutures}[venue]
        Symbols.set(cls.id, {self.standard: self.wire}, {"instrument_type": {self.standard: PERPETUAL}})
        self.error: str | None = None
        self.emitted = 0
        self.last_ms: int | None = None

        async def capture(book: Any, received: float) -> None:
            self.emitted += 1
            self.last_ms = None if book.timestamp is None else round(book.timestamp * 1000)

        # A nonempty explicit dictionary prevents reading external user config files.
        self.feed = cls(config={"ignore_invalid_instruments": False}, callbacks={L2_BOOK: capture}, max_depth=0, cross_check=True)
        self.connection = OfflineConnection()
        self.initialized = False

    async def consume(self, event: Event) -> None:
        self.error = None
        try:
            if self.venue == "kraken" and not self.initialized:
                # Kraken initializes seq_no in its real public subscribe lifecycle,
                # not in its constructor. The offline transport records writes.
                await self.feed.subscribe(self.connection)
                self.initialized = True
            if self.venue == "binance":
                row = json.loads(event.raw)
                if event.kind == "snapshot":
                    book = self.feed._parse_snapshot(self.standard, event.raw)
                    self.feed._start_book(self.standard, book)
                    self.last_ms = None if book.timestamp is None else round(book.timestamp * 1000)
                else:
                    await self.feed._book(row, self.wire, RECEIPT_SECONDS, self.connection)
            else:
                await self.feed.message_handler(event.raw, self.connection, RECEIPT_SECONDS)
        except Exception as error:  # Retain provider failure as data and continue the other arms.
            self.error = type(error).__name__

    def state(self) -> dict[str, Any]:
        book = self.feed._l2_book.get(self.standard)
        available = book is not None and self.error is None
        top = None if not available else _top_fingerprint(book.book.bids.to_dict().items(), book.book.asks.to_dict().items())
        return {
            "available": available,
            "top_sha256": top,
            "sequence": None if not available else book.sequence_number,
            "event_ms": self.last_ms if available else None,
            "error": self.error,
            "emitted": self.emitted,
            "internal_book_retained": book is not None,
        }

    async def close(self) -> None:
        errors = await self.feed.shutdown()
        if errors:
            raise RuntimeError("upstream feed shutdown reported errors")


class HybridBook:
    def __init__(self, venue: str):
        self.native = NativeBook(venue)
        self.upstream = CryptofeedBook(venue)

    async def consume(self, event: Event) -> None:
        await self.native.consume(event)
        if self.native.state()["available"] and self.native.forward_eligible:
            await self.upstream.consume(event)

    def state(self) -> dict[str, Any]:
        guard = self.native.state()
        state = self.upstream.state()
        if not guard["available"]:
            state.update({"available": False, "top_sha256": None, "sequence": None, "event_ms": None, "error": guard["error"]})
        # The existing native liveness guard remains authoritative in this hybrid.
        elif guard["event_ms"] is not None:
            state["event_ms"] = guard["event_ms"]
        return state

    async def close(self) -> None:
        await self.native.close()
        await self.upstream.close()


class GuardedCryptofeedBook(CryptofeedBook):
    """Binance only: native input contracts/scalar guards, one upstream book store.

    This matched seam uses the same min_levels=1 as NativeBook. It does not own
    a LocalOrderBook, generation manager, trading freshness or durable journal.
    """

    def __init__(self, venue: str):
        if venue != "binance":
            raise NotImplementedError("guarded_cryptofeed is supported only at the Binance book seam")
        super().__init__(venue)
        self.active = False
        self.seeded = False
        self.sequence: int | None = None
        self.bid_frontier: Decimal | None = None
        self.ask_frontier: Decimal | None = None

    def _invalidate(self, reason: str) -> None:
        self.active = False
        self.sequence = None
        self.error = reason
        self.feed._drop_book(self.standard)

    def _integrity_ok(self) -> bool:
        book = self.feed._l2_book.get(self.standard)
        if book is None or len(book.book.bids) < 1 or len(book.book.asks) < 1:
            return False
        return book.book.bids.index(0)[0] < book.book.asks.index(0)[0]

    async def consume(self, event: Event) -> None:
        self.error = None
        try:
            row = json.loads(event.raw)
            if event.kind == "snapshot":
                snapshot = DepthSnapshot(row["lastUpdateId"], row["E"], row["T"], _levels(row["bids"]), _levels(row["asks"]), 1000)
                self.bid_frontier = snapshot.bids[-1][0] if len(snapshot.bids) >= 1000 else None
                self.ask_frontier = snapshot.asks[-1][0] if len(snapshot.asks) >= 1000 else None
                await super().consume(event)
                if self.error is not None or not self._integrity_ok():
                    self._invalidate(self.error or "THIN_OR_CROSSED")
                    return
                self.sequence = snapshot.last_update_id
                self.seeded = self.active = True
                return
            delta = DepthDelta(row["s"], row["U"], row["u"], row["pu"], row["E"], row["T"], _levels(row["b"]), _levels(row["a"]))
            if delta.symbol != self.wire:
                self._invalidate("WRONG_SYMBOL")
                return
            if not self.active or self.sequence is None:
                self._invalidate("AWAITING_SNAPSHOT")
                return
            if (self.seeded and delta.last_id < self.sequence) or (not self.seeded and delta.last_id <= self.sequence):
                return
            if (self.seeded and join_rule(delta, self.sequence) is None) or (not self.seeded and delta.prev_id != self.sequence):
                self._invalidate("SEQUENCE_GAP")
                return
            # Preserve the native snapshot's known-depth frontier. Incoming bytes
            # are identical in all arms; this guard projects their allowed effect.
            forwarded = dict(row)
            forwarded["b"] = [level for level in row["b"] if self.bid_frontier is None or Decimal(str(level[0])) >= self.bid_frontier]
            forwarded["a"] = [level for level in row["a"] if self.ask_frontier is None or Decimal(str(level[0])) <= self.ask_frontier]
            await super().consume(Event("delta", _encoded(forwarded)))
            if self.error is not None or not self._integrity_ok():
                self._invalidate(self.error or "THIN_OR_CROSSED")
                return
            self.sequence = delta.last_id
            self.seeded = False
        except (ValueError, KeyError, TypeError, ArithmeticError) as error:
            self._invalidate(type(error).__name__)

    def state(self) -> dict[str, Any]:
        state = super().state()
        if not self.active:
            state.update({"available": False, "top_sha256": None, "sequence": None, "event_ms": None})
        return state


PROVIDERS = {"native": NativeBook, "cryptofeed": CryptofeedBook, "hybrid": HybridBook, "guarded_cryptofeed": GuardedCryptofeedBook}


async def _replay(provider: str, scenario: Scenario) -> dict[str, Any]:
    engine = PROVIDERS[provider](scenario.venue)
    state: dict[str, Any] = {}
    try:
        for index, event in enumerate(scenario.events):
            if event.kind == "reset":
                await engine.close()
                engine = PROVIDERS[provider](scenario.venue)
            else:
                await engine.consume(event)
            if index == scenario.probe_index:
                state = engine.state()
        return state
    finally:
        await engine.close()


def _check(provider: str, scenario: Scenario) -> dict[str, Any]:
    try:
        state = asyncio.run(_replay(provider, scenario))
    except Exception as error:
        return {"status": "UNSUPPORTED", "reason": f"{type(error).__name__}: {error}"}
    failures = []
    if state["available"] != scenario.expect_available:
        failures.append("availability")
    if scenario.expected_top is not None and state["top_sha256"] != scenario.expected_top:
        failures.append("top_five_absolute_quantity_oracle")
    if scenario.expected_event_ms is not None and state["event_ms"] != scenario.expected_event_ms:
        failures.append("quiet_heartbeat_liveness" if scenario.name == "quiet_heartbeat" else "known_capture_event_timestamp")
    if scenario.expected_sequence is not None and state["sequence"] != scenario.expected_sequence:
        failures.append("known_capture_final_sequence")
    return {"status": "PASS" if not failures else "CONTRACT_MISMATCH", "failures": failures, "expected_available": scenario.expect_available, "actual": state}


def run_comparison(*, samples: int = 9, loops: int = 100, provider: str = "all") -> dict[str, Any]:
    from tests.benchmarks.external_reuse.common import compare, digest_json

    logging.getLogger("cryptofeed").setLevel(logging.CRITICAL)
    scenarios, evidence = build_scenarios()
    selected = list(PROVIDERS) if provider == "all" else [provider]
    correctness: dict[str, Any] = {}
    for scenario in scenarios:
        key = f"{scenario.venue}:{scenario.name}"
        correctness[key] = {name: _check(name, scenario) for name in selected}
    # A permanently failing dependency/adapter must never earn a fault-test PASS.
    for scenario in scenarios:
        if scenario.name == "normal_capture":
            continue
        key = f"{scenario.venue}:{scenario.name}"
        baseline = correctness[f"{scenario.venue}:normal_capture"]
        for name in selected:
            if baseline[name]["status"] != "PASS":
                observed = correctness[key][name]
                correctness[key][name] = {
                    "status": "DEPENDENCY_OR_ADAPTER_ERROR",
                    "reason": "the same venue/provider has not passed its normal captured control",
                    "control_status": baseline[name]["status"],
                    "observed_nonqualifying_result": observed,
                }
    timings = {}
    for scenario in scenarios:
        if scenario.name not in {"normal_capture", "cold_replay_recovery", "malformed_then_snapshot_recovery"}:
            continue
        key = f"{scenario.venue}:{scenario.name}"
        arms = {
            name: (lambda arm=name, case=scenario: asyncio.run(_replay(arm, case)))
            for name in selected
            if correctness[key][name]["status"] == "PASS"
        }
        timings[key] = {
            "unit": "one complete replay packet including fresh constructors, JSON decoding and cleanup",
            "frames_per_packet": len(scenario.events),
            "eligible_for_comparison": {name: correctness[key][name]["status"] == "PASS" for name in selected},
            "excluded_arms": {name: correctness[key][name]["status"] for name in selected if name not in arms},
            "results": compare(arms, samples=samples, loops=loops, warmup=2) if arms else {},
        }
    versions = {}
    for package in ("cryptofeed", "order_book"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "NOT_INSTALLED"
    return {
        "schema": "p5-external-market-comparison-v1",
        "environment": {"python": sys.version, "platform": platform.platform(), "packages": versions},
        "scope": "offline book/codec seams, not exchange transport, full MarketSynchroniser, durable FULL or phase acceptance",
        "oracle_coverage": "TOP5_REPLAY_NOT_FULL_BOOK: top five normalized price/quantity levels plus known final sequence/event timestamp, not an all-level/full-depth equivalence proof",
        "hybrid": "existing native synchroniser and input validation guard plus real upstream producer; no native-code deletion claimed",
        "guarded_cryptofeed": "Binance only: existing DepthDelta/DepthSnapshot validators and join_rule, scalar sequence/frontier/integrity guard; Cryptofeed exclusively owns the level store; no LocalOrderBook instance; same benchmark min_levels=1, not the full 1514-line synchroniser contract",
        "kraken_limit": (
            "fresh untrimmed public SOL snapshot and continuous deltas; book/codec seam only"
            if (Path(__file__).with_name("market") / "kraken_full_pf_solusd.json").exists()
            else "SOL snapshot was already trimmed to 25 levels by its original collector; subset replay only, not full exchange book"
        ),
        "workload": {
            "fixture_hashes": evidence,
            "mutations": str(Path(__file__).with_name("market") / "workload.json"),
            "same_raw_bytes_each_arm": True,
            "no_network_or_real_keys": True,
            "scenario_count": len(scenarios),
            "input_sha256": digest_json([
                {"venue": case.venue, "name": case.name, "events": [(event.kind, event.raw) for event in case.events]}
                for case in scenarios
            ]),
            "cases": {
                f"{case.venue}:{case.name}": {
                    "frames": len(case.events),
                    "probe_index": case.probe_index,
                    "input_sha256": digest_json([(event.kind, event.raw) for event in case.events]),
                    "fixture_note": case.fixture_note,
                }
                for case in scenarios
            },
        },
        "correctness": correctness,
        "timings": timings,
        "limits": ["latencies are replay-packet latency, not network latency or per-frame p99", "tracemalloc in common measures Python allocations only, not C heap", "upstream internal retained state after an exception is reported separately; full connection-handler reconnect is outside this seam", "a contract mismatch is a measured replacement boundary, not a claim about upstream profitability or general superiority"],
    }


async def capture_kraken(target: Path, *, delta_count: int = 16, timeout_seconds: float = 30.0) -> dict[str, Any]:
    """Capture one untrimmed public futures book; no account, key or order API."""
    from websockets.asyncio.client import connect
    from websockets.exceptions import WebSocketException

    if target.exists():
        raise FileExistsError("preserve the existing capture; select a new owned target")
    if delta_count < 3 or timeout_seconds <= 0 or timeout_seconds > 30:
        raise ValueError("at least three deltas and a positive deadline at most 30 seconds required")
    source_url = "wss://futures.kraken.com/ws/v1"
    product = "PF_SOLUSD"
    rows: list[dict[str, Any]] = []
    raw_frames: list[str] = []
    error_name: str | None = None
    deltas = 0
    try:
        async with asyncio.timeout(timeout_seconds):
            async with connect(source_url, open_timeout=min(10.0, timeout_seconds), ping_interval=20, ping_timeout=10, max_size=16 * 1024 * 1024) as connection:
                await connection.send(_encoded({"event": "subscribe", "feed": "book", "product_ids": [product]}))
                while deltas < delta_count:
                    message = await connection.recv()
                    text = message.decode("utf-8") if isinstance(message, bytes) else message
                    row = json.loads(text, parse_float=Decimal)
                    if row.get("feed") not in {"book_snapshot", "book"} or row.get("product_id") != product:
                        continue
                    if row["feed"] == "book_snapshot":
                        if rows:
                            raise ValueError("unexpected replacement snapshot during a single capture")
                        if "_trimmed_to_25_levels_from" in row or not row.get("bids") or not row.get("asks"):
                            raise ValueError("snapshot is empty or marked trimmed")
                    else:
                        if not rows:
                            raise ValueError("delta arrived before the initial full snapshot")
                        if row["seq"] != rows[-1]["seq"] + 1:
                            raise ValueError("sequence gap during public capture")
                        deltas += 1
                    rows.append(row)
                    raw_frames.append(text)
    except (TimeoutError, OSError, ValueError, WebSocketException) as error:
        error_name = type(error).__name__
    document = {
        "schema": "p5-full-public-kraken-book-capture-v1",
        "source_url": source_url,
        "product_id": product,
        "status": "COMPLETE" if error_name is None and deltas == delta_count else "INCOMPLETE",
        "trimmed": False,
        "format_note": "No level was removed. JSON decimal numbers converted directly to strings without a binary-float roundtrip; original wire frames are retained separately.",
        "snapshot_levels": None if not rows else [len(rows[0]["bids"]), len(rows[0]["asks"])],
        "delta_count": deltas,
        "deadline_seconds": timeout_seconds,
        "error": error_name,
        "raw_wire_sha256": hashlib.sha256("\n".join(raw_frames).encode("utf-8")).hexdigest(),
        "raw_wire_frames": raw_frames,
        "frames": rows,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    destination = target if document["status"] == "COMPLETE" else target.with_name(target.name + ".partial.json")
    destination.write_text(json.dumps(document, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return {"status": document["status"], "path": str(destination), "snapshot_levels": document["snapshot_levels"], "delta_count": deltas, "error": error_name}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--capture-kraken", type=Path)
    parser.add_argument("--samples", type=int, default=9)
    parser.add_argument("--loops", type=int, default=100)
    parser.add_argument("--provider", choices=("all", *PROVIDERS), default="all")
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise SystemExit("This product benchmark runs on Linux only")
    if args.capture_kraken is not None:
        result = asyncio.run(capture_kraken(args.capture_kraken))
        print(json.dumps(result))
        return 0 if result["status"] == "COMPLETE" else 2
    if args.output is None:
        parser.error("--output is required for comparison")
    if args.samples < 3 or args.loops < 1:
        raise SystemExit("at least three samples and positive loops are required")
    result = run_comparison(samples=args.samples, loops=args.loops, provider=args.provider)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "cases": len(result["correctness"]), "packages": result["environment"]["packages"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
