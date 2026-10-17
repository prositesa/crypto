"""Replay of every capture through the stream decoder (review scratch, not product code).

Run: python -I -X utf8 replay.py
"""

from __future__ import annotations

import collections
import json
import re
import sys
import time
import traceback
from decimal import Decimal

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import Raw, all_frames  # noqa: E402

from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402
from trader.adapters.binance.stream_names import (  # noqa: E402
    BinanceStreamCatalog,
    kind_of,
)
from trader_domain.market_models import StreamHost, StreamKind  # noqa: E402
from trader_domain.market_ports import (  # noqa: E402
    BookTopEvent,
    ControlReply,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    SessionEvent,
    UnknownEvent,
)

CAT = BinanceStreamCatalog()
DEC = BinanceStreamDecoder()


def pattern_of(stream: str | None) -> str:
    """Stream name with the symbol part replaced by <sym> (so one pattern per stream template)."""
    if stream is None:
        return "<none>"
    if stream.startswith("!"):
        return stream
    head, sep, tail = stream.partition("@")
    if not sep:
        return "<bare:" + stream + ">"
    return "<sym>@" + tail


def json_type(value: object) -> str:
    return type(value).__name__


def jparse(text: str):
    return json.loads(text, parse_float=Decimal)


# --- expectations (independent of the decoder's code) ------------------------------------------

BOOK_KEYS = {"e", "u", "s", "ps", "b", "B", "a", "A", "T", "E", "st"}
DEPTH_KEYS = {"e", "E", "T", "s", "ps", "U", "u", "pu", "b", "a", "st"}
MARK_KEYS = {"e", "E", "s", "p", "ap", "P", "i", "r", "T", "st"}
KLINE_KEYS = {"e", "E", "s", "k"}
KLINE_K_KEYS = {"t", "T", "s", "i", "f", "L", "o", "c", "h", "l", "v", "n", "x", "q", "V", "Q", "B"}
SESSION_KEYS = {"e", "E", "t", "T", "S"}

# keys that the typed event carries (verified field-by-field below)
CARRIED = {
    "bookTicker": {"s", "ps", "b", "B", "a", "A", "u", "E", "T", "st"},
    "depthUpdate": {"s", "ps", "U", "u", "pu", "E", "T", "b", "a", "st"},
    "markPriceUpdate": {"s", "p", "i", "P", "r", "T", "E", "st"},
    "kline": {"s", "E", "k"},
    "kline.k": {"t", "T", "s", "i", "o", "h", "l", "c", "v", "q", "n", "V", "Q", "x"},
    "session": {"E", "t", "T", "S"},
}


class Tally:
    def __init__(self) -> None:
        self.cls = collections.Counter()  # (src, class)
        self.by_class = collections.Counter()
        self.malformed = collections.Counter()  # (src, reason)
        self.malformed_examples: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
        self.unknown = collections.Counter()  # (pattern, event_type)
        self.unknown_by_src = collections.Counter()
        self.exceptions: list[str] = []
        self.mismatch = collections.Counter()  # field -> count
        self.mismatch_examples: dict[str, list[str]] = collections.defaultdict(list)
        self.dropped_keys = collections.Counter()  # (event kind, key) present in raw, not carried
        self.unexpected_keys = collections.Counter()  # keys beyond the plan's Appendix C
        self.types = collections.defaultdict(collections.Counter)  # (event, path) -> type counts
        self.stream_pattern = collections.Counter()  # (pattern, result class)
        self.name_check = collections.Counter()  # ok / mismatch
        self.name_mismatch_examples: list[str] = []
        self.deliver = collections.Counter()  # (host, route, pattern) -> frames decoded typed
        self.array_rows = collections.Counter()
        self.array_sizes: collections.Counter[int] = collections.Counter()
        self.array_ghost = collections.Counter()
        self.ctl = collections.Counter()
        self.ctl_examples: dict[str, list[str]] = collections.defaultdict(list)
        self.event_matrix = collections.Counter()  # (raw event type, result class)
        self.total = 0
        self.synth = 0
        self.seconds = 0.0

    def note_mismatch(self, field: str, detail: str) -> None:
        self.mismatch[field] += 1
        if len(self.mismatch_examples[field]) < 3:
            self.mismatch_examples[field].append(detail)


T = Tally()


def record_types(kind: str, obj: dict, prefix: str = "") -> None:
    for key, value in obj.items():
        T.types[(kind, prefix + key)][json_type(value)] += 1


def dec_eq(value: Decimal, raw: str) -> bool:
    """Exact equality incl. representation: same digits and exponent as Decimal(raw)."""
    return isinstance(value, Decimal) and value.as_tuple() == Decimal(raw).as_tuple()


def check_book(ev: BookTopEvent, data: dict) -> None:
    top = ev.top
    pairs = (
        ("book.symbol", top.symbol == data["s"]),
        ("book.bid", dec_eq(top.bid, data["b"])),
        ("book.bid_qty", dec_eq(top.bid_qty, data["B"])),
        ("book.ask", dec_eq(top.ask, data["a"])),
        ("book.ask_qty", dec_eq(top.ask_qty, data["A"])),
        ("book.update_id", top.update_id == data["u"] and type(top.update_id) is int),
        ("book.event_ms", top.event_ms == data["E"]),
        ("book.tx_ms", top.tx_ms == data["T"]),
        ("book.venue_tag", top.venue_tag == data.get("st")),
        ("book.pair", ev.pair == data.get("ps")),
        ("book.source", top.source.value == "STREAM"),
    )
    for field, ok in pairs:
        if not ok:
            T.note_mismatch(field, repr(data)[:200])


def check_depth(ev: DepthEvent, data: dict) -> None:
    delta = ev.delta
    pairs = (
        ("depth.symbol", delta.symbol == data["s"]),
        ("depth.first", delta.first_id == data["U"]),
        ("depth.last", delta.last_id == data["u"]),
        ("depth.prev", delta.prev_id == data["pu"]),
        ("depth.event_ms", delta.event_ms == data["E"]),
        ("depth.tx_ms", delta.tx_ms == data["T"]),
        ("depth.venue_tag", ev.venue_tag == data.get("st")),
        ("depth.pair", ev.pair == data.get("ps")),
        ("depth.nbids", len(delta.bids) == len(data["b"])),
        ("depth.nasks", len(delta.asks) == len(data["a"])),
    )
    for field, ok in pairs:
        if not ok:
            T.note_mismatch(field, repr(data)[:200])
    for side, raw_levels, got in (("bids", data["b"], delta.bids), ("asks", data["a"], delta.asks)):
        for (rp, rq), (gp, gq) in zip(raw_levels, got, strict=False):
            if not (dec_eq(gp, rp) and dec_eq(gq, rq)):
                T.note_mismatch(f"depth.{side}.level", f"{rp},{rq} -> {gp},{gq}")
                break


def check_mark_tick(tick, row: dict, where: str) -> None:
    pairs = (
        (f"{where}.symbol", tick.symbol == row["s"]),
        (f"{where}.mark", dec_eq(tick.mark, row["p"])),
        (f"{where}.index", dec_eq(tick.index, row["i"])),
        (f"{where}.estimated_settle", tick.estimated_settle is None if "P" not in row else dec_eq(tick.estimated_settle, row["P"])),
        (f"{where}.funding_rate", tick.funding_rate is None if "r" not in row else dec_eq(tick.funding_rate, row["r"])),
        (f"{where}.next_funding_ms", tick.next_funding_ms == row["T"]),
        (f"{where}.event_ms", tick.event_ms == row["E"]),
        (f"{where}.venue_tag", tick.venue_tag == row.get("st")),
    )
    for field, ok in pairs:
        if not ok:
            T.note_mismatch(field, repr(row)[:200])


def check_kline(ev: KlineEvent, data: dict) -> None:
    k = data["k"]
    bar = ev.bar
    pairs = (
        ("kline.symbol", ev.symbol == data["s"]),
        ("kline.interval", ev.interval == k["i"]),
        ("kline.closed", ev.closed is k["x"]),
        ("kline.event_ms", ev.event_ms == data["E"]),
        ("kline.open_time", bar.open_time_ms == k["t"]),
        ("kline.close_time", bar.close_time_ms == k["T"]),
        ("kline.open", dec_eq(bar.open, k["o"])),
        ("kline.high", dec_eq(bar.high, k["h"])),
        ("kline.low", dec_eq(bar.low, k["l"])),
        ("kline.close", dec_eq(bar.close, k["c"])),
        ("kline.volume", dec_eq(bar.volume, k["v"])),
        ("kline.quote_volume", dec_eq(bar.quote_volume, k["q"])),
        ("kline.trades", bar.trades == k["n"]),
        ("kline.taker_buy_volume", dec_eq(bar.taker_buy_volume, k["V"])),
        ("kline.taker_buy_quote_volume", dec_eq(bar.taker_buy_quote_volume, k["Q"])),
    )
    for field, ok in pairs:
        if not ok:
            T.note_mismatch(field, repr(data)[:200])


SESSION_GROUP = {
    "EquityUpdate": "EQUITY",
    "CommodityUpdate": "COMMODITY",
    "KR_EquityUpdate": "KR_EQUITY",
    "HK_EquityUpdate": "HK_EQUITY",
    "CN_EquityUpdate": "CN_EQUITY",
    "FXUpdate": "FX",
}


def check_session(ev: SessionEvent, data: dict) -> None:
    state = ev.state
    pairs = (
        ("session.group", state.group.value == SESSION_GROUP[data["e"]]),
        ("session.type", state.session_type.value == data["S"]),
        ("session.start", state.start_ms == data["t"]),
        ("session.end", state.end_ms == data["T"]),
        ("session.event_ms", state.event_ms == data["E"]),
    )
    for field, ok in pairs:
        if not ok:
            T.note_mismatch(field, repr(data)[:200])


DEPTH_SPEED = {"@100ms": 100, "": 250, "@500ms": 500}
MARK_SPEED = {"@1s": 1, "": 3}


def check_name(stream: str, data: dict) -> None:
    """The envelope stream name must equal what the catalog builds from the payload's own symbol."""
    kind = kind_of(stream)
    if kind is None:
        return
    symbol = data.get("s") if isinstance(data, dict) else None
    try:
        if kind is StreamKind.BOOK_TICKER:
            built = CAT.build_book_ticker(symbol)
        elif kind is StreamKind.ALL_BOOK_TICKERS:
            built = CAT.build_all_book_tickers()
        elif kind is StreamKind.DEPTH:
            tail = stream.partition("@")[2][len("depth"):]
            built = CAT.build_depth(symbol, DEPTH_SPEED[tail])
        elif kind is StreamKind.MARK_PRICE:
            tail = stream.partition("@")[2][len("markPrice"):]
            built = CAT.build_mark_price(symbol, MARK_SPEED[tail])
        elif kind is StreamKind.ALL_MARK_PRICES:
            tail = stream[len("!markPrice@arr"):]
            built = CAT.build_all_mark_prices(MARK_SPEED[tail])
        elif kind is StreamKind.KLINE:
            built = CAT.build_kline(symbol, data["k"]["i"])
        elif kind is StreamKind.TRADING_SESSION:
            built = CAT.build_trading_session()
        else:
            return
    except Exception as exc:  # noqa: BLE001 - review scratch
        T.name_check["builder-raised"] += 1
        if len(T.name_mismatch_examples) < 10:
            T.name_mismatch_examples.append(f"{stream!r} symbol={symbol!r}: {exc!r}")
        return
    if built == stream:
        T.name_check["equal"] += 1
    else:
        T.name_check["MISMATCH"] += 1
        if len(T.name_mismatch_examples) < 10:
            T.name_mismatch_examples.append(f"wire {stream!r} != built {built!r}")


def handle(frame: Raw, text: str, synth: bool) -> None:
    src = frame.src
    T.total += 1
    if synth:
        T.synth += 1
    try:
        result = DEC.decode(text)
    except Exception:  # noqa: BLE001 - this is exactly what we hunt
        T.exceptions.append(f"{src}:{frame.idx}: {traceback.format_exc(limit=3)}")
        return
    cname = type(result).__name__
    T.cls[(src, cname)] += 1
    T.by_class[cname] += 1
    try:
        doc = jparse(text)
    except ValueError:
        doc = None
    raw_event = None
    stream = None
    data = None
    if isinstance(doc, dict):
        stream = doc.get("stream")
        data = doc.get("data")
        if isinstance(data, dict):
            raw_event = data.get("e")
        elif isinstance(data, list) and data and isinstance(data[0], dict):
            raw_event = "array:" + str(data[0].get("e"))
        elif "result" in doc or "error" in doc:
            raw_event = "<control>"
    T.event_matrix[(raw_event, cname)] += 1
    if isinstance(stream, str):
        T.stream_pattern[(pattern_of(stream), cname)] += 1

    if isinstance(result, MalformedFrame):
        T.malformed[(src, result.reason)] += 1
        if len(T.malformed_examples[(src, result.reason)]) < 2:
            T.malformed_examples[(src, result.reason)].append(text[:160])
    elif isinstance(result, UnknownEvent):
        T.unknown[(pattern_of(result.stream), result.event_type)] += 1
        T.unknown_by_src[(src, pattern_of(result.stream), result.event_type)] += 1
    elif isinstance(result, ControlReply):
        kind = result.kind.value
        shape = json.dumps({k: json_type(v) for k, v in doc.items()}, sort_keys=True) if isinstance(doc, dict) else "?"
        T.ctl[(kind, shape, result.request_id is None)] += 1
        if len(T.ctl_examples[(kind, shape)]) < 2:
            T.ctl_examples[(kind, shape)].append(text[:200])
    # typed events: oracle comparison
    if isinstance(result, BookTopEvent):
        record_types("bookTicker", data)
        check_book(result, data)
        check_name(result.stream, data)
        T.deliver[(frame.host, frame.route, pattern_of(result.stream))] += 1
        T.dropped_keys.update(("bookTicker", k) for k in data if k not in CARRIED["bookTicker"] and k != "e")
        T.unexpected_keys.update(("bookTicker", k) for k in data if k not in BOOK_KEYS)
    elif isinstance(result, DepthEvent):
        record_types("depthUpdate", data)
        check_depth(result, data)
        check_name(result.stream, data)
        T.deliver[(frame.host, frame.route, pattern_of(result.stream))] += 1
        T.dropped_keys.update(("depthUpdate", k) for k in data if k not in CARRIED["depthUpdate"] and k != "e")
        T.unexpected_keys.update(("depthUpdate", k) for k in data if k not in DEPTH_KEYS)
    elif isinstance(result, MarkPriceEvents):
        T.deliver[(frame.host, frame.route, pattern_of(result.stream))] += 1
        rows = data if isinstance(data, list) else [data]
        if isinstance(data, list):
            T.array_rows["rows"] += len(rows)
            T.array_rows["frames"] += 1
            T.array_sizes[len(rows)] += 1
            if len(result.ticks) + result.rejected != len(rows):
                T.note_mismatch("mark.array.count", f"{len(result.ticks)}+{result.rejected} != {len(rows)}")
            if result.rejected:
                T.note_mismatch("mark.array.rejected", repr(result.samples))
            symbols = [row.get("s") for row in rows]
            if len(set(symbols)) != len(symbols):
                T.note_mismatch("mark.array.duplicate-symbol", str(len(symbols) - len(set(symbols))))
            for row, tick in zip(rows, result.ticks, strict=False):
                check_mark_tick(tick, row, "mark")
            for row in rows:
                record_types("markPriceUpdate", row)
                T.dropped_keys.update(("markPriceUpdate", k) for k in row if k not in CARRIED["markPriceUpdate"] and k != "e")
                T.unexpected_keys.update(("markPriceUpdate", k) for k in row if k not in MARK_KEYS)
                T.array_ghost[("st", row.get("st"))] += 1
        else:
            record_types("markPriceUpdate", data)
            check_mark_tick(result.ticks[0], data, "mark")
            check_name(result.stream, data)
            T.dropped_keys.update(("markPriceUpdate", k) for k in data if k not in CARRIED["markPriceUpdate"] and k != "e")
            T.unexpected_keys.update(("markPriceUpdate", k) for k in data if k not in MARK_KEYS)
    elif isinstance(result, KlineEvent):
        record_types("kline", data)
        record_types("kline.k", data["k"])
        check_kline(result, data)
        check_name(result.stream, data)
        T.deliver[(frame.host, frame.route, pattern_of(result.stream))] += 1
        T.dropped_keys.update(("kline", k) for k in data if k not in CARRIED["kline"] and k != "e")
        T.dropped_keys.update(("kline.k", k) for k in data["k"] if k not in CARRIED["kline.k"])
        T.unexpected_keys.update(("kline", k) for k in data if k not in KLINE_KEYS)
        T.unexpected_keys.update(("kline.k", k) for k in data["k"] if k not in KLINE_K_KEYS)
    elif isinstance(result, SessionEvent):
        record_types("session", data)
        check_session(result, data)
        check_name(result.stream, data)
        T.deliver[(frame.host, frame.route, pattern_of(result.stream))] += 1
        T.dropped_keys.update(("session", k) for k in data if k not in CARRIED["session"] and k != "e")
        T.unexpected_keys.update(("session", k) for k in data if k not in SESSION_KEYS)


def synthesize(text: str) -> str | None:
    """Wrap a raw-mode payload in an envelope with the stream name the catalog would use."""
    try:
        doc = jparse(text)
    except ValueError:
        return None
    if isinstance(doc, list):
        return None
    if not isinstance(doc, dict) or "stream" in doc or "result" in doc or "error" in doc:
        return None
    e = doc.get("e")
    s = doc.get("s")
    if not isinstance(s, str):
        return None
    lower = "".join(ch.lower() if "A" <= ch <= "Z" else ch for ch in s)
    if e == "bookTicker":
        name = f"{lower}@bookTicker"
    elif e == "depthUpdate":
        name = f"{lower}@depth@100ms"
    elif e == "markPriceUpdate":
        name = f"{lower}@markPrice@1s"
    elif e == "kline":
        name = f"{lower}@kline_{doc['k']['i']}"
    else:
        return None
    # json.dumps of a Decimal-parsed doc is not possible; splice the original text instead
    return '{"stream":' + json.dumps(name) + ',"data":' + text + "}"


def main() -> None:
    started = time.perf_counter()
    for frame in all_frames():
        handle(frame, frame.text, synth=False)
        if frame.mode in ("raw", "unknown") and not frame.src.endswith("#ctl"):
            wrapped = synthesize(frame.text)
            if wrapped is not None:
                handle(
                    Raw(frame.src + "~synth", frame.idx, wrapped, frame.host, frame.route, "combined"),
                    wrapped,
                    synth=True,
                )
    T.seconds = time.perf_counter() - started

    def dump(title: str, rows) -> None:
        print(f"\n=== {title}")
        for row in rows:
            print("  ", row)

    print(f"frames replayed: {T.total} (of which synthesised envelopes: {T.synth}) in {T.seconds:.1f}s")
    dump("result class totals", sorted(T.by_class.items()))
    print(f"\nEXCEPTIONS from decode(): {len(T.exceptions)}")
    for line in T.exceptions[:5]:
        print(line)
    dump("class by source", sorted(T.cls.items()))
    dump("malformed by (source, reason)", sorted(T.malformed.items()))
    for key, examples in sorted(T.malformed_examples.items()):
        print("   EX", key, examples[0][:150])
    dump("unknown by (pattern, event type)", sorted(T.unknown.items(), key=lambda kv: -kv[1]))
    dump("stream pattern x class", sorted(T.stream_pattern.items()))
    dump("raw event type x class", sorted(T.event_matrix.items(), key=lambda kv: str(kv[0])))
    dump("MISMATCHES (decoded value != raw)", sorted(T.mismatch.items()))
    for key, examples in T.mismatch_examples.items():
        print("   EX", key, examples)
    dump("keys present in raw but not carried by typed event", sorted(T.dropped_keys.items()))
    dump("keys beyond plan Appendix C", sorted(T.unexpected_keys.items()))
    dump("name check", sorted(T.name_check.items()))
    for line in T.name_mismatch_examples:
        print("   EX", line)
    dump("JSON types per path", sorted((k, dict(v)) for k, v in T.types.items()))
    dump("array rows", sorted(T.array_rows.items()))
    dump("array sizes", sorted(T.array_sizes.items()))
    dump("array st tags", sorted(T.array_ghost.items(), key=str))
    dump("control reply shapes (kind, shape, request_id None)", sorted(T.ctl.items(), key=str))
    for key, examples in sorted(T.ctl_examples.items(), key=str):
        print("   EX", key, examples)
    dump("typed deliveries (host, url route, pattern)", sorted(T.deliver.items()))
    json.dump(
        {
            "by_class": dict(T.by_class),
            "unknown": {f"{k[0]}|{k[1]}": v for k, v in T.unknown.items()},
            "deliver": {"|".join(k): v for k, v in T.deliver.items()},
        },
        open("C:/Users/NSDAA/CRYPTO/.cache/review/wire/replay_out.json", "w", encoding="utf-8"),
        indent=1,
    )


if __name__ == "__main__":
    main()
