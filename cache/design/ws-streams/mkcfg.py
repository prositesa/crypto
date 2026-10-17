import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
def w(name, cfg):
    cfg["name"] = name
    json.dump(cfg, open(f"{HERE}/{name}.cfg.json", "w", encoding="utf-8"), indent=1)

UM = ["btcusdt", "ethusdt", "atomusdt", "ongusdt", "xauusdt", "tslausdt", "spyusdt"]
DEL = ["btcusdt_261225", "ethusdt_261225"]
CM = ["btcusd_perp"]
ALL = UM + DEL + CM

# ---- W1: /public combined, control protocol + per-symbol rates ----
a = []
a.append({"at": 0.5, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 1}})
a.append({"at": 1.0, "send": {"method": "SUBSCRIBE", "params": [s + "@bookTicker" for s in ALL if s not in CM], "id": 2}})
a.append({"at": 1.5, "send": {"method": "SUBSCRIBE", "params": ["btcusdt@depth", "btcusdt@depth@100ms", "btcusdt@depth@500ms", "btcusdt@depth5", "btcusdt@depth5@100ms", "btcusdt@depth5@500ms", "btcusdt@depth10@100ms", "btcusdt@depth20", "btcusdt@depth20@100ms", "btcusdt@depth20@500ms"], "id": 3}})
a.append({"at": 2.0, "send": {"method": "SUBSCRIBE", "params": [s + "@depth@100ms" for s in ALL if s != "btcusdt" and s not in CM] + ["atomusdt@depth@500ms", "atomusdt@depth20@500ms"], "id": 4}})
a.append({"at": 3.0, "send": {"method": "SUBSCRIBE", "params": ["btcusd_perp@bookTicker"], "id": 6}})
a.append({"at": 3.5, "send": {"method": "SUBSCRIBE", "params": ["btcusd_perp@depth@100ms"], "id": 7}})
a.append({"at": 4.0, "send": {"method": "SUBSCRIBE", "params": ["btcusd_perp@depth5@100ms"], "id": 8}})
a.append({"at": 4.5, "send": {"method": "SUBSCRIBE", "params": ["!bookTicker"], "id": 9}})
a.append({"at": 6.0, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 5}})
a.append({"at": 20, "ping": True})
a.append({"at": 50, "ping": True})
t = 62
def add(x):
    global t
    x = dict(x); x["at"] = t; a.append(x); t += 1
add({"send": {"method": "SUBSCRIBE", "params": ["foobar"], "id": 100}})
add({"send": {"method": "SUBSCRIBE", "params": ["xxxyyyzzzusdt@bookTicker"], "id": 101}})
add({"send": {"method": "SUBSCRIBE", "params": ["BTCUSDT@bookTicker"], "id": 102}})
add({"send": {"method": "SUBSCRIBE", "params": ["btcusdt@markPrice"], "id": 103}})
add({"send": {"method": "SUBSCRIBE", "params": ["btcusdt@depth@250ms"], "id": 104}})
add({"send": {"method": "SUBSCRIBE", "params": ["btcusdt@bookTicker"], "id": 105}})
add({"send": {"method": "SUBSCRIBE", "params": ["adausdt@bookTicker", "foobar2"], "id": 118}})
add({"send": {"method": "UNSUBSCRIBE", "params": ["ethusdt@depth@500ms"], "id": 106}})
add({"send": {"method": "UNSUBSCRIBE", "params": ["btcusdt@depth10@100ms"], "id": 107}})
add({"send": {"method": "LIST_SUBSCRIPTIONS", "id": 108}})
add({"send": {"method": "SUBSCRIBE", "params": ["btcusdt@depth5@500ms"], "id": "e9d6b4349871b40611412680b3445fac"}})
add({"send": {"method": "SUBSCRIBE", "params": ["btcusdt@aggTrade"]}})
add({"send": {"method": "SUBSCRIBE", "params": [], "id": 109}})
add({"send": {"method": "SUBSCRIBE", "params": "btcusdt@depth", "id": 110}})
add({"raw": '{"method":"SUBSCRIBE","params":["btcusdt@aggTrade"],"id":-1}'})
add({"raw": '{"method":"SUBSCRIBE","params":["btcusdt@aggTrade"],"id":null}'})
add({"send": {"method": "FOO", "id": 111}})
add({"send": {"id": 112}})
add({"send": {"method": "GET_PROPERTY", "params": ["combined"], "id": 113}})
add({"send": {"method": "SET_PROPERTY", "params": ["combined", False], "id": 114}})
add({"send": {"method": "SET_PROPERTY", "params": ["combined", True], "id": 115}})
add({"send": {"method": "SET_PROPERTY", "params": ["foo", True], "id": 116}})
add({"send": {"method": "SET_PROPERTY", "params": ["combined", "x"], "id": 117}})
add({"raw": "{bad json"})
w("w1_public_ctl", {"url": "wss://fstream.binance.com/public/stream", "duration": 90, "actions": a})

# ---- W2: /market combined, per-symbol rates + stream catalogue ----
UMD = [x for x in ALL if x not in CM]
a = []
a.append({"at": 0.5, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 1}})
a.append({"at": 1.0, "send": {"method": "SUBSCRIBE", "params": [s + "@aggTrade" for s in UMD], "id": 2}})
a.append({"at": 1.5, "send": {"method": "SUBSCRIBE", "params": ["btcusdt@markPrice", "atomusdt@markPrice", "xauusdt@markPrice", "btcusdt_261225@markPrice"] + [s + "@markPrice@1s" for s in UMD], "id": 3}})
a.append({"at": 2.0, "send": {"method": "SUBSCRIBE", "params": [s + "@kline_1m" for s in UMD] + ["btcusdt@kline_5m"], "id": 4}})
a.append({"at": 2.5, "send": {"method": "SUBSCRIBE", "params": ["btcusdt@miniTicker", "xauusdt@miniTicker", "btcusdt@ticker", "atomusdt@ticker", "xauusdt@ticker", "btcusdt_261225@ticker"], "id": 5}})
a.append({"at": 3.0, "send": {"method": "SUBSCRIBE", "params": ["btcusdt_perpetual@continuousKline_1m", "btcusdt_current_quarter@continuousKline_1m", "btcusdt_next_quarter@continuousKline_1m", "xauusdt_tradifi_perpetual@continuousKline_1m"], "id": 6}})
a.append({"at": 3.5, "send": {"method": "SUBSCRIBE", "params": ["btcusdt@forceOrder", "ethusdt@forceOrder", "btcdomusdt@compositeIndex"], "id": 7}})
unc = ["btcusd_perp@aggTrade", "btcusd_perp@markPrice@1s", "btcusd_perp@kline_1m", "btcusd_perp@ticker", "btcusdt@kline_1s", "btcusdt@indexPrice", "btcusdt@markPrice@3s", "tradingSession", "!contractInfo", "!assetIndex@arr", "btcusdt@bookTicker", "btcusdt@depth5"]
tt = 5.0
for k, nm in enumerate(unc):
    a.append({"at": tt, "send": {"method": "SUBSCRIBE", "params": [nm], "id": 20 + k}}); tt += 0.5
a.append({"at": 12.0, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 9}})
a.append({"at": 20, "ping": True})
a.append({"at": 50, "ping": True})
w("w2_market_rates", {"url": "wss://fstream.binance.com/market/stream", "duration": 90, "actions": a})

# ---- W3: all-market bookTicker on /public ----
w("w3_allbook", {"url": "wss://fstream.binance.com/public/stream?streams=!bookTicker", "duration": 90,
                 "actions": [{"at": 30, "ping": True}, {"at": 60, "ping": True}]})

# ---- W4: all-market arrays on /market ----
w("w4_allmarket", {"url": "wss://fstream.binance.com/market/stream?streams=!markPrice@arr/!ticker@arr/!miniTicker@arr/!forceOrder@arr",
                   "duration": 90,
                   "actions": [
                       {"at": 1.0, "send": {"method": "SUBSCRIBE", "params": ["!markPrice@arr@1s", "!contractInfo", "!assetIndex@arr", "tradingSession"], "id": 1}},
                       {"at": 2.0, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 2}},
                       {"at": 30, "ping": True}, {"at": 60, "ping": True}]})

# ---- W5/W6: legacy URLs ----
w("w5_legacy_stream", {"url": "wss://fstream.binance.com/stream?streams=btcusdt@depth/btcusdt@markPrice/btcusdt@bookTicker/btcusdt@aggTrade", "duration": 30,
                       "actions": [{"at": 2, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 1}}]})
w("w6_legacy_ws", {"url": "wss://fstream.binance.com/ws/btcusdt@depth", "duration": 20,
                   "actions": [{"at": 2, "send": {"method": "SUBSCRIBE", "params": ["btcusdt@markPrice", "btcusdt@aggTrade"], "id": 1}},
                               {"at": 3, "send": {"method": "LIST_SUBSCRIPTIONS", "id": 2}}]})

# ---- W7: order book (diff depth @100ms, 4 symbols) ----
w("w7_orderbook", {"url": "wss://fstream.binance.com/public/stream?streams=btcusdt@depth@100ms/atomusdt@depth@100ms/xauusdt@depth@100ms/btcusdt_261225@depth@100ms", "duration": 90,
                   "actions": [{"at": 30, "ping": True}]})
print("ok")
