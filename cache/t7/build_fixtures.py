import datetime
import json
import os
import pickle
import sys

sys.path.insert(0, ".")
from inventory_lib import iter_texts

frames = []  # (src, t_ns, text, obj)
for src, t, text in iter_texts():
    try:
        obj = json.loads(text)
    except Exception:
        obj = None
    frames.append((src, t, text, obj))
print("loaded", len(frames))


def iso(ns):
    return datetime.datetime.fromtimestamp(ns / 1e9, datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def env(obj):
    return obj if isinstance(obj, dict) and "stream" in obj else None


def find(src, pred, n=1):
    out = []
    for s, t, text, obj in frames:
        if s == src and env(obj) is not None and pred(obj):
            out.append((s, t, text, obj))
            if len(out) >= n:
                break
    assert len(out) == n, (src, "not found")
    return out


chosen = []


def add(id_, family, src, pred, note="", pick=0):
    s, t, text, obj = find(src, pred, n=pick + 1)[pick]
    chosen.append(
        {
            "id": id_,
            "family": family,
            "source": s,
            "captured_utc": iso(t),
            "stream": obj["stream"],
            "note": note,
            "text": text,
        }
    )


def size(o):
    return len(json.dumps(o))


def ev(o):
    d = o["data"]
    return d.get("e") if isinstance(d, dict) else None


def kd(o):
    d = o["data"]
    return d.get("k") if isinstance(d, dict) and isinstance(d.get("k"), dict) else {}


# ---- USD-M crypto perpetual: BTCUSDT
add("usdm_perp_book_ticker", "usdm_perpetual", "c2.log", lambda o: o["stream"] == "btcusdt@bookTicker")
add("usdm_perp_depth", "usdm_perpetual", "c2.log", lambda o: o["stream"] == "btcusdt@depth@100ms" and 700 < size(o) < 1600)
add("usdm_perp_mark_price", "usdm_perpetual", "c1.log", lambda o: o["stream"] == "btcusdt@markPrice@1s")
add("usdm_perp_kline_open", "usdm_perpetual", "c1.log", lambda o: o["stream"] == "btcusdt@kline_1m" and kd(o).get("x") is False)
add("usdm_perp_kline_closed", "usdm_perpetual", "c1.log", lambda o: o["stream"] == "btcusdt@kline_1m" and kd(o).get("x") is True)
# ---- TradFi
add("tradfi_xau_book_ticker", "tradfi", "c2.log", lambda o: o["stream"] == "xauusdt@bookTicker")
add("tradfi_nvda_depth", "tradfi", "c2.log", lambda o: o["stream"] == "nvdausdt@depth@100ms" and size(o) < 1500)
add("tradfi_xau_mark_price", "tradfi", "c1.log", lambda o: o["stream"] == "xauusdt@markPrice@1s")
add("tradfi_xau_kline_closed", "tradfi", "c1.log", lambda o: o["stream"] == "xauusdt@kline_1m" and kd(o).get("x") is True)
add("tradfi_naver_kline_empty", "tradfi", "c1.log", lambda o: o["stream"] == "naverusdt@kline_1m" and kd(o).get("f") == -1 and kd(o).get("x") is True, "empty candle: f -1, L -1, n 0")
# ---- Quarterly delivery
add("quarterly_book_ticker", "quarterly", "c2.log", lambda o: o["stream"] == "btcusdt_261225@bookTicker")
add("quarterly_depth", "quarterly", "c2.log", lambda o: o["stream"] == "btcusdt_261225@depth@100ms" and size(o) < 1500)
add("quarterly_mark_price", "quarterly", "c1.log", lambda o: o["stream"] == "btcusdt_261225@markPrice@1s", "delivery contract: T 0, r 0.00000000")
add("quarterly_kline_closed", "quarterly", "c1.log", lambda o: o["stream"] == "btcusdt_261225@kline_1m" and kd(o).get("x") is True)
# ---- COIN-M via dstream
add("coinm_dstream_book_ticker", "coinm_dstream", "c3.log", lambda o: o["stream"] == "btcusd_perp@bookTicker")
add("coinm_dstream_depth", "coinm_dstream", "c3.log", lambda o: o["stream"] == "btcusd_perp@depth@100ms" and size(o) < 1200, "quantities are integer contracts")
add("coinm_dstream_mark_price", "coinm_dstream", "c3.log", lambda o: o["stream"] == "btcusd_perp@markPrice@1s")
add("coinm_dstream_kline", "coinm_dstream", "c3.log", lambda o: o["stream"] == "btcusd_perp@kline_1m", "volume in contracts, quote volume in coin")


# ---- COIN-M via fstream
def coinm_f(o, e):
    d = o["data"]
    return isinstance(d, dict) and d.get("e") == e and d.get("st") == 2 and not o["stream"].startswith("!")


add("coinm_fstream_book_ticker", "coinm_fstream", "w1_public_ctl.jsonl.gz", lambda o: coinm_f(o, "bookTicker"))
add("coinm_fstream_depth", "coinm_fstream", "w1_public_ctl.jsonl.gz", lambda o: coinm_f(o, "depthUpdate") and size(o) < 1200)
add("coinm_fstream_mark_price", "coinm_fstream", "w2_market_rates.jsonl.gz", lambda o: coinm_f(o, "markPriceUpdate"))
# ---- all-symbol book ticker rows
add("all_book_ticker_usdm", "all_book_tickers", "w3_allbook.jsonl.gz", lambda o: o["stream"] == "!bookTicker" and o["data"].get("st") == 1)
add("all_book_ticker_coinm", "all_book_tickers", "w3_allbook.jsonl.gz", lambda o: o["stream"] == "!bookTicker" and o["data"].get("st") == 2)
# ---- Chinese-named symbols
add("chinese_book_ticker", "chinese", "w8_many_streams.jsonl.gz", lambda o: o["stream"] == "币安人生usdt@bookTicker")
add("chinese_all_book_ticker", "chinese", "w1_public_ctl.jsonl.gz", lambda o: o["stream"] == "!bookTicker" and o["data"].get("s") == "龙虾USDT")
add("chinese_partial_depth_unknown_stream", "chinese", "w8_many_streams.jsonl.gz", lambda o: o["stream"] == "币安人生usdt@depth5@500ms", "partial depth stream: the catalog never builds it")
# ---- trading sessions (six groups)
for et in ["EquityUpdate", "CommodityUpdate", "KR_EquityUpdate", "HK_EquityUpdate", "CN_EquityUpdate", "FXUpdate"]:
    add("session_" + et, "trading_session", "c1.log", lambda o, et=et: o["stream"] == "tradingSession" and ev(o) == et)
# ---- unread event kinds
add("unknown_agg_trade_usdm", "unread", "c1.log", lambda o: ev(o) == "aggTrade" and (o["data"].get("st") if isinstance(o["data"], dict) else None) == 1)
add("unknown_agg_trade_coinm", "unread", "c3.log", lambda o: ev(o) == "aggTrade")
add("unknown_force_order", "unread", "c1.log", lambda o: o["stream"] == "!forceOrder@arr")
add("unknown_ticker_24h", "unread", "w2_market_rates.jsonl.gz", lambda o: ev(o) == "24hrTicker" and (o["data"].get("st") if isinstance(o["data"], dict) else None) == 1)
add("unknown_mini_ticker", "unread", "w2_market_rates.jsonl.gz", lambda o: ev(o) == "24hrMiniTicker")
add("unknown_continuous_kline", "unread", "w2_market_rates.jsonl.gz", lambda o: ev(o) == "continuous_kline")
add("unknown_index_price", "unread", "w2_market_rates.jsonl.gz", lambda o: ev(o) == "IndexUpdate")
add("unknown_asset_index_array", "unread", "w2_market_rates.jsonl.gz", lambda o: o["stream"] == "!assetIndex@arr", "array of another event kind")
add("unknown_mini_ticker_array", "unread", "w4_allmarket.jsonl.gz", lambda o: o["stream"] == "!miniTicker@arr" and size(o) < 40000)


# ---- control replies (bare; real)
def ctl(src, pred, id_, note=""):
    for s, t, text, obj in frames:
        if s == src and isinstance(obj, dict) and ("result" in obj or "error" in obj) and pred(obj):
            chosen.append({"id": id_, "family": "control", "source": s, "captured_utc": iso(t), "stream": None, "note": note, "text": text})
            return
    raise AssertionError(id_)


ctl("c2.log", lambda o: o == {"result": None, "id": 1}, "ctl_ack")
ctl("c4.log", lambda o: isinstance(o.get("result"), list) and "btcusdt@bogus" in o["result"] and o["id"] == 8, "ctl_list_with_invalid_names", "LIST echoes names the exchange never delivers")
ctl("c6.log", lambda o: o == {"result": [], "id": 1}, "ctl_list_empty")
ctl("c6.log", lambda o: o.get("error", {}).get("code") == 2, "ctl_error_code_2", "SUBSCRIBE with no params; the server then closed with 1008")
ctl("c7.log", lambda o: o.get("error", {}).get("code") == 4, "ctl_error_code_4", "1050 streams; the server also closed the connection")
ctl("c6.log", lambda o: isinstance(o.get("id"), str), "ctl_ack_string_id", "the id comes back as the string that was sent")
ctl("w1_public_ctl.jsonl.gz", lambda o: "id" in o and o["id"] is None, "ctl_ack_null_id", "SUBSCRIBE sent with id null: the id comes back as null")
ctl("w8_many_streams.jsonl.gz", lambda o: o == {"result": False, "id": 1}, "ctl_get_property_false", "reply to a method this program never sends")
ctl("w8_many_streams.jsonl.gz", lambda o: o == {"result": True, "id": 3}, "ctl_get_property_true", "reply to a method this program never sends")
nullid = [(s, text) for s, t, text, obj in frames if isinstance(obj, dict) and "id" in obj and obj["id"] is None]
print("frames with a null id:", len(nullid), nullid[:2])

for c in chosen:
    print(c["id"], c["source"], c["captured_utc"], len(c["text"]))
print("total", sum(len(c["text"]) for c in chosen))
with open("chosen.pkl", "wb") as fh:
    pickle.dump(chosen, fh)
