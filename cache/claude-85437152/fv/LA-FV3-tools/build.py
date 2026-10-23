"""LA-FV3 (FV PLAN 9.3): trim the raw keyless captures into the FV test fixtures.

Usage: python -I build.py <out dir .cache/fv-fixtures> <raw run dir> [<raw run dir> ...]

No network. Reads <raw>/index.json and the raw bodies, checks every body against the sha256 recorded at
capture time, parses with the numeric text preserved (a JSON number keeps its exact spelling, so a test that
parses with Decimal sees what the venue sent), keeps a small representative subset of each list (whole records,
every field kept), and writes <out>/<venue>/<product>.json, <out>/<venue>/provenance.json and
<out>/provenance.json. A body is shortened only at the cuts its capture declares in "cuts" (list cuts, and the one
dict-map cut of Kraken AssetPairs tokenized_asset). Every product file must stay at or below 300,000 bytes
(FV PLAN 9.3 "at most 300 KB per venue and product": the cap of one (venue, product) file).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import sys
import urllib.parse
from collections.abc import Callable
from decimal import Decimal
from typing import Any

TOOLS = pathlib.Path(__file__).resolve().parent
AS_RUN = TOOLS / "as-run"  # byte copies of the capture scripts of runs that predate capture-time hashing
MAX_FILE_BYTES = 300_000  # per (venue, product) file; a venue's files together may exceed it
# Option chains of the one expiry: None keeps the whole chain (FV PLAN 9.3 "for one expiry"); a number keeps that
# many strikes nearest the ATM reference, call and put. OKX keeps a window: its two whole chains (instruments and
# opt-summary of BTC-USD and BTC-USD_UM) put okx/options.json at 407,186 bytes, over MAX_FILE_BYTES.
OPTION_WINDOW: dict[str, int | None] = {"binance": None, "bybit": None, "okx": 15, "kraken": None}
ALLOWED_REQUEST_HEADERS = {"Accept", "Accept-encoding", "User-agent"}
FORBIDDEN_QUERY_NAMES = {"signature", "sign", "apikey", "api_key", "timestamp", "recvwindow", "nonce", "token", "passphrase", "otp"}
DUPLICATE_KEYS: list[str] = []


class RawNum:
    """A JSON number kept as its exact source text."""

    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        self.text = text

    def dec(self) -> Decimal:
        return Decimal(self.text)


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            DUPLICATE_KEYS.append(k)
        out[k] = v
    return out


def parse(data: bytes) -> Any:
    return json.loads(data.decode("utf-8"), parse_float=RawNum, parse_int=RawNum, parse_constant=RawNum, object_pairs_hook=_pairs)


def compact(o: Any) -> str:
    if isinstance(o, RawNum):
        return o.text
    if isinstance(o, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + compact(v) for k, v in o.items()) + "}"
    if isinstance(o, list):
        return "[" + ",".join(compact(v) for v in o) + "]"
    return json.dumps(o, ensure_ascii=False)


def pretty(o: Any, ind: int = 0, depth_limit: int = 99) -> str:
    """Indented down to depth_limit levels (and only containers longer than 160 chars); compact below."""
    c = compact(o)
    if depth_limit <= 0 or not isinstance(o, (dict, list)) or len(c) <= 160 or not o:
        return c
    pad = " " * (ind + 1)
    if isinstance(o, dict):
        parts = [pad + json.dumps(k, ensure_ascii=False) + ": " + pretty(v, ind + 1, depth_limit - 1) for k, v in o.items()]
        return "{\n" + ",\n".join(parts) + "\n" + " " * ind + "}"
    parts = [pad + pretty(v, ind + 1, depth_limit - 1) for v in o]
    return "[\n" + ",\n".join(parts) + "\n" + " " * ind + "]"


def num(x: Any) -> Decimal:
    return x.dec() if isinstance(x, RawNum) else Decimal(str(x))


def text(x: Any) -> str:
    return x.text if isinstance(x, RawNum) else str(x)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- trimming helpers


def at(body: Any, path: list[Any]) -> Any:
    for k in path:
        body = body[k]
    return body


Cut = dict[str, Any]  # {"path": [key or index, ...], "kind": "list" | "dict", "kept": k, "of": n}


def cut_text(cuts: list[Cut]) -> str:
    """The human form of the cuts, written as "kept" ("a.b: k of n", and "... keys" for a dict cut)."""
    return "; ".join(f"{'.'.join(str(p) for p in c['path'])}: {c['kept']} of {c['of']}{' keys' if c['kind'] == 'dict' else ''}" for c in cuts)


def filt(body: Any, path: list[Any], keep: Callable[[Any], bool]) -> tuple[Any, list[Cut]]:
    """Copy body with the list at path reduced to the elements keep() accepts (original order, whole elements)."""

    def rec(node: Any, i: int) -> tuple[Any, int, int]:
        if i == len(path):
            kept = [e for e in node if keep(e)]
            return kept, len(kept), len(node)
        new = dict(node) if isinstance(node, dict) else list(node)
        new[path[i]], k, n = rec(node[path[i]], i + 1)
        return new, k, n

    new, k, n = rec(body, 0)
    return new, [{"path": list(path), "kind": "list", "kept": k, "of": n}]


def head(body: Any, path: list[Any], n: int) -> tuple[Any, list[Cut]]:
    """Copy body with the list at path cut to its first n elements."""
    ids = {id(e) for e in at(body, path)[:n]}
    return filt(body, path, lambda e: id(e) in ids)


def filt_dict(body: Any, path: list[Any], keep: Callable[[str, Any], bool]) -> tuple[Any, list[Cut]]:
    """Copy body with the dict map at path reduced to the entries keep() accepts (original order, whole values)."""

    def rec(node: Any, i: int) -> tuple[Any, int, int]:
        if i == len(path):
            kept = {k: v for k, v in node.items() if keep(k, v)}
            return kept, len(kept), len(node)
        new = dict(node) if isinstance(node, dict) else list(node)
        new[path[i]], k, n = rec(node[path[i]], i + 1)
        return new, k, n

    new, k, n = rec(body, 0)
    return new, [{"path": list(path), "kind": "dict", "kept": k, "of": n}]


def first(rows: list[Any], pred: Callable[[Any], bool]) -> Any:
    return next((r for r in rows if pred(r)), None)


def chosen(rows: list[Any], key: str, picks: list[Any]) -> set[str]:
    """Names of the rows picked: each pick is a name (kept when listed) or a predicate (its first match)."""
    out: set[str] = set()
    names = {text(r[key]) for r in rows}
    for p in picks:
        if callable(p):
            pred: Callable[[Any], bool] = p
            r = next((row for row in rows if text(row[key]) not in out and pred(row)), None)
            if r is not None:
                out.add(text(r[key]))
        elif p in names:
            out.add(p)
    return out


def strike_window(strikes: list[Decimal], ref: Decimal, n: int | None) -> set[Decimal]:
    """The n strikes nearest ref, or every strike when n is None (the whole chain)."""
    if n is None:
        return set(strikes)
    return set(sorted(strikes, key=lambda s: (abs(s - ref), s))[:n])


def chain_text(window: int | None, ref_name: str, ref: Any, n_strikes: int) -> str:
    if window is None:
        return f"the whole chain of that expiry ({n_strikes} strikes), call and put"
    return f"the {window} strikes nearest {ref_name} {ref} (of {n_strikes} listed), call and put"


# ---------------------------------------------------------------- the product files


def capture_scripts(run: pathlib.Path, idx: dict[str, Any]) -> dict[str, Any]:
    """The sha256 of the scripts that made a run: from its index.json (hashed by Capturer when the run started) or,
    for a run that predates that field, from the byte copies kept in as-run/<run> with their evidence."""
    if "scripts_sha256" in idx:
        return {
            "capture_scripts_sha256": idx["scripts_sha256"],
            "capture_scripts_source": f"index.json scripts_sha256, hashed by Capturer at {idx.get('scripts_hashed_utc')} when the run started",
        }
    kept = sorted((AS_RUN / run.name).glob("*.py"))
    if not kept:
        raise SystemExit(f"{run.name}: no record of the scripts that made this run (index.json scripts_sha256 or as-run/{run.name})")
    evidence = json.loads((AS_RUN / "evidence.json").read_text(encoding="utf-8")).get(run.name, {})
    hashes = {p.name: sha(p.read_bytes()) for p in kept}
    for name, digest in hashes.items():
        if evidence.get(name, {}).get("sha256") != digest:
            raise SystemExit(f"{run.name}: as-run/{run.name}/{name} does not match as-run/evidence.json")
    return {
        "capture_scripts_sha256": hashes,
        "capture_scripts_source": f"byte copies in LA-FV3-tools/as-run/{run.name}; the run predates capture-time hashing",
        "capture_scripts_evidence": {name: evidence[name]["evidence"] for name in hashes},
    }


class Ctx:
    def __init__(self, runs: list[pathlib.Path]) -> None:
        self.recs: dict[str, dict[str, Any]] = {}
        self.run_of: dict[str, pathlib.Path] = {}
        self.selection: dict[str, Any] = {}
        self.indexes: list[dict[str, Any]] = []
        for run in runs:
            idx = json.loads((run / "index.json").read_text(encoding="utf-8"))
            self.indexes.append(
                {
                    "run": run.name,
                    "finished_utc": idx["finished_utc"],
                    "blocked_venues": idx["blocked_venues"],
                    "final_url_recorded": all("final_url" in r for r in idx["requests"] if r.get("http_status") is not None),
                    **capture_scripts(run, idx),
                }
            )
            for k, v in idx["selection"].items():
                self.selection[f"{run.name}.{k}"] = v
            for r in idx["requests"]:
                if r["id"] in self.recs:
                    raise SystemExit(f"duplicate request id {r['id']}")
                self.recs[r["id"]] = r
                self.run_of[r["id"]] = run
        self.check_keyless()
        self.check_final_url()

    def check_keyless(self) -> None:
        for rid, r in self.recs.items():
            hdrs = set(r.get("request_headers", {}))
            if not hdrs <= ALLOWED_REQUEST_HEADERS:
                raise SystemExit(f"{rid}: unexpected request headers {hdrs}")
            if r["method"] != "GET" or not r["url"].startswith("https://"):
                raise SystemExit(f"{rid}: not an https GET")
            names = {k.lower() for k, _ in urllib.parse.parse_qsl(urllib.parse.urlsplit(r["url"]).query)}
            if names & FORBIDDEN_QUERY_NAMES:
                raise SystemExit(f"{rid}: credential-like query parameter {names & FORBIDDEN_QUERY_NAMES}")

    def check_final_url(self) -> None:
        """A body answered after a redirect to another scheme or host is refused (its provenance URL would be wrong)."""
        for rid, r in self.recs.items():
            final = r.get("final_url")
            if final is None:
                continue
            asked, got = urllib.parse.urlsplit(r["url"]), urllib.parse.urlsplit(final)
            if (got.scheme, got.hostname) != (asked.scheme, asked.hostname):
                raise SystemExit(f"{rid}: answered from {final}, not from the requested host {asked.scheme}://{asked.hostname}")

    def body(self, rid: str) -> Any:
        r = self.recs[rid]
        data = (self.run_of[rid] / r["raw_file"]).read_bytes()
        if sha(data) != r["full_body_sha256"] or len(data) != r["full_body_bytes"]:
            raise SystemExit(f"{rid}: raw body does not match its recorded sha256")
        return parse(data)


Trim = Callable[[Any], tuple[Any, list[Cut]]]


def cap(name: str, rid: str, rule: str = "", trim: Trim | None = None) -> tuple[str, str, str, Trim | None]:
    return (name, rid, rule, trim)


def binance(c: Ctx) -> dict[str, dict[str, Any]]:
    spot = c.body("B01_spot_exchangeInfo")["symbols"]

    def trading(s: Any) -> bool:
        return bool(s["status"] == "TRADING")

    spot_pick = chosen(
        spot,
        "symbol",
        [
            *(["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "BTCUSDC", "ETHBTC", "BTCFDUSD", "BTCTRY", "BTCEUR", "USDCUSDT", "PAXGUSDT"]),
            lambda s: trading(s) and s["quoteAsset"] == "U",
            lambda s: trading(s) and s["quoteAsset"] == "USD1",
            lambda s: trading(s) and not s["symbol"].isascii(),
            lambda s: trading(s) and not s["isMarginTradingAllowed"],
            lambda s: s["status"] == "BREAK",
            lambda s: any(f["filterType"] == "MAX_POSITION" for f in s["filters"]),
            lambda s: not any(f["filterType"] == "MARKET_LOT_SIZE" for f in s["filters"]),
            lambda s: not s["isSpotTradingAllowed"],
        ],
    )
    for s in spot:
        if len(spot_pick) >= 20:
            break
        if trading(s) and s["quoteAsset"] == "USDT":
            spot_pick.add(text(s["symbol"]))
    spot_rule = (
        "symbols (20): BTCUSDT ETHUSDT BNBUSDT SOLUSDT XRPUSDT BTCUSDC ETHBTC BTCFDUSD BTCTRY BTCEUR USDCUSDT PAXGUSDT, then the first match of: "
        "TRADING quote U; TRADING quote USD1; TRADING non-ASCII symbol; TRADING with isMarginTradingAllowed false; status BREAK; "
        "a MAX_POSITION filter; no MARKET_LOT_SIZE filter; isSpotTradingAllowed false; then TRADING USDT pairs in response order up to 20. "
        "Response order kept; every other key whole."
    )
    margin_pick = chosen(
        spot,
        "symbol",
        [
            *["BTCUSDT", "ETHUSDT", "ETHBTC", "BTCUSDC", "BTCFDUSD"],
            lambda s: trading(s) and not s["isMarginTradingAllowed"],
        ],
    )
    margin_rule = "symbols: BTCUSDT ETHUSDT ETHBTC BTCUSDC BTCFDUSD (isMarginTradingAllowed true) and the first TRADING pair with isMarginTradingAllowed false"
    opt_info = c.body("B07_options_exchangeInfo")
    sel = c.selection["run1.binance_options"]
    exp = Decimal(sel["expiry_ms"])
    xau = [s for s in opt_info["optionSymbols"] if s["underlying"] == "XAUUSDT"]
    xau_exp = min(num(s["expiryDate"]) for s in xau)
    xau_strikes = sorted({num(s["strikePrice"]) for s in xau if num(s["expiryDate"]) == xau_exp})
    xau_mid = xau_strikes[len(xau_strikes) // 2]
    btc_chain = [s for s in opt_info["optionSymbols"] if s["underlying"] == "BTCUSDT" and num(s["expiryDate"]) == exp]
    btc_strikes = sorted({num(s["strikePrice"]) for s in btc_chain})
    btc_win = strike_window(btc_strikes, Decimal(sel["index"]), OPTION_WINDOW["binance"])
    opt_keep = {text(s["symbol"]) for s in btc_chain if num(s["strikePrice"]) in btc_win} | {text(s["symbol"]) for s in xau if num(s["expiryDate"]) == xau_exp and num(s["strikePrice"]) == xau_mid}
    exp_txt = dt.datetime.fromtimestamp(int(exp) / 1000, dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    opt_rule = (
        f"optionSymbols: BTCUSDT expiry {exp_txt} (the target expiry: next Friday at least 5 days after the capture), "
        f"{chain_text(OPTION_WINDOW['binance'], 'the index', sel['index'], len(btc_strikes))}; "
        f"and the XAUUSDT call and put of its earliest expiry at the middle strike {xau_mid} (TRADFI_OPTIONS)"
    )
    usdm = c.body("B12_usdm_exchangeInfo")["symbols"]
    usdm_pick = {text(s["symbol"]) for s in usdm if s["contractType"] in ("CURRENT_QUARTER", "NEXT_QUARTER") and s["pair"] in ("BTCUSDT", "ETHUSDT")} | chosen(
        usdm,
        "symbol",
        [
            "BTCUSDT",
            lambda s: s["contractType"] == "TRADIFI_PERPETUAL",
            lambda s: s["status"] == "SETTLING",
            lambda s: s["status"] == "PENDING_TRADING",
        ],
    )
    usdm_rule = (
        "symbols: every CURRENT_QUARTER and NEXT_QUARTER row of BTCUSDT and ETHUSDT, the BTCUSDT perpetual for contrast, "
        "the first TRADIFI_PERPETUAL row, the first SETTLING row and the first PENDING_TRADING row"
    )
    coinm_pick = {"BTCUSD_PERP", "ETHUSD_PERP"} | {s["symbol"] for s in c.body("B14_coinm_exchangeInfo")["symbols"] if s["pair"] in ("BTCUSD", "ETHUSD") and s["contractType"] != "PERPETUAL"}
    coinm_rule = "symbols: BTCUSD_PERP, ETHUSD_PERP and every BTCUSD and ETHUSD quarterly (CURRENT_QUARTER, NEXT_QUARTER)"
    return {
        "spot": {
            "families": ["SPOT", "SPOT_TOKENIZED"],
            "note": "Binance api.binance.com spot instruments (exchangeInfo for 20 pairs, FV PLAN 9.3), one book and one book ticker.",
            "captures": [
                cap("exchangeInfo", "B01_spot_exchangeInfo", spot_rule, lambda b: filt(b, ["symbols"], lambda s: s["symbol"] in spot_pick)),
                cap("depth_BTCUSDT", "B02_spot_depth_BTCUSDT"),
                cap("bookTicker_BTCUSDT", "B03_spot_bookTicker_BTCUSDT"),
            ],
        },
        "margin": {
            "families": ["MARGIN"],
            "note": (
                "Binance margin: the margin reference reads under /sapi/v1/margin answer HTTP 400 code -2014 'API-key format invalid.' "
                "without a key (keyless access is refused, settling the UNVERIFIED keyless note of FV PLAN 8.1); "
                "margin eligibility per pair is public only as exchangeInfo isMarginTradingAllowed and permissionSets."
            ),
            "captures": [
                cap("exchangeInfo_margin_pairs", "B01_spot_exchangeInfo", margin_rule, lambda b: filt(b, ["symbols"], lambda s: s["symbol"] in margin_pick)),
                cap("allPairs_keyless_refused", "B04_margin_allPairs_keyless_probe"),
                cap("isolated_allPairs_keyless_refused", "B05_margin_isolated_allPairs_keyless_probe"),
                cap("next_hourly_interest_rate_keyless_refused", "B06_margin_next_hourly_interest_rate_keyless_probe"),
            ],
        },
        "options": {
            "families": ["OPTION", "OPTION_TRADFI"],
            "note": "Binance eapi.binance.com European options: exchangeInfo, mark (IV, Greeks) and ticker for one expiry, the index and one ATM book.",
            "captures": [
                cap("exchangeInfo", "B07_options_exchangeInfo", opt_rule, lambda b: filt(b, ["optionSymbols"], lambda s: s["symbol"] in opt_keep)),
                cap("index_BTCUSDT", "B08_options_index_BTCUSDT"),
                cap("mark", "B09_options_mark_all", "rows of the symbols kept in exchangeInfo", lambda b: filt(b, [], lambda s: s["symbol"] in opt_keep)),
                cap("ticker", "B10_options_ticker_all", "rows of the symbols kept in exchangeInfo", lambda b: filt(b, [], lambda s: s["symbol"] in opt_keep)),
                cap("depth_ATM_call", "B11_options_depth_ATM_call"),
            ],
        },
        "dated_futures": {
            "families": ["QUARTERLY_DELIVERY", "TRADIFI_PERPETUAL", "CRYPTO_PERPETUAL"],
            "note": "Binance fapi USD-M quarterly delivery contracts (FV6 generalises their expiry rule) with contrast rows, and the BTCUSDT delivery prices.",
            "captures": [
                cap("exchangeInfo", "B12_usdm_exchangeInfo", usdm_rule, lambda b: filt(b, ["symbols"], lambda s: s["symbol"] in usdm_pick)),
                cap("delivery_price_BTCUSDT", "B13_usdm_delivery_price_BTCUSDT"),
            ],
        },
        "inverse": {
            "families": ["COIN_M_PERPETUAL", "COIN_M_DELIVERY"],
            "note": "Binance dapi COIN-M (inverse, coin-margined) perpetual and quarterly rows.",
            "captures": [
                cap("exchangeInfo", "B14_coinm_exchangeInfo", coinm_rule, lambda b: filt(b, ["symbols"], lambda s: s["symbol"] in coinm_pick)),
            ],
        },
    }


def bybit(c: Ctx) -> dict[str, dict[str, Any]]:
    spot = c.body("Y01_spot_instruments")["result"]["list"]
    spot_pick = chosen(
        spot,
        "symbol",
        [
            *["BTCUSDT", "ETHUSDT", "BTCUSDC", "ETHBTC", "XAUTUSDT", "BTCEUR"],
            lambda r: r["symbolType"] == "xstocks",
            lambda r: r["symbolType"] == "adventure",
            lambda r: r["marginTrading"] == "none",
            lambda r: r["stTag"] != "0",
            lambda r: r["quoteCoin"] == "USD1",
        ],
    )
    spot_rule = "list: BTCUSDT ETHUSDT BTCUSDC ETHBTC XAUTUSDT BTCEUR, then the first row with symbolType xstocks, symbolType adventure, marginTrading none, stTag not 0, quoteCoin USD1"
    vip_keep = {"USDT", "BYUSDT", "BTC", "ETH", "USDC", "SOL", "XAUT"}
    inv = c.body("Y07_inverse_instruments")["result"]["list"]
    inv_pick = chosen(inv, "symbol", ["BTCUSD", "ETHUSD", lambda r: r["contractType"] == "InverseFutures" and r["baseCoin"] in ("BTC", "ETH")])
    inv_pick |= {text(r["symbol"]) for r in inv if r["contractType"] == "InverseFutures" and r["baseCoin"] in ("BTC", "ETH")}
    inv_pick |= {text(r["symbol"]) for r in inv if r["status"] != "Trading"}
    sel = c.selection["run1.bybit"]
    exp = Decimal(sel["option_expiry_ms"])
    opt_rows = c.body("Y14_option_instruments_BTC")["result"]["list"]
    pre = first(opt_rows, lambda r: r["status"] != "Trading")
    by_chain = [r for r in opt_rows if num(r["deliveryTime"]) == exp]
    by_strikes = sorted({Decimal(text(r["symbol"]).split("-")[2]) for r in by_chain})
    by_win = strike_window(by_strikes, Decimal(sel["option_underlying"]), OPTION_WINDOW["bybit"])
    opt_chain_keep = {text(r["symbol"]) for r in by_chain if Decimal(text(r["symbol"]).split("-")[2]) in by_win}
    opt_keep = opt_chain_keep | ({text(pre["symbol"])} if pre else set())
    by_rule = f"expiry {sel['option_expDate']}: {chain_text(OPTION_WINDOW['bybit'], 'the underlying price', sel['option_underlying'], len(by_strikes))}"
    # The tickers request already names the one expiry: with the whole chain kept it stays untrimmed.
    by_tick_trim: Trim | None = None
    if OPTION_WINDOW["bybit"] is not None:
        by_tick_trim = lambda b: filt(b, ["result", "list"], lambda r: r["symbol"] in opt_chain_keep)
    spr = c.body("Y19_spread_instruments")["result"]["list"]
    per_type: dict[str, int] = {}
    spr_keep = {sel["spread_symbol"], "BTCUSDT-30OCT26_BTCUSDT"}
    for r in spr:
        t = r["contractType"]
        if per_type.get(t, 0) < 2:
            spr_keep.add(r["symbol"])
            per_type[t] = per_type.get(t, 0) + 1
        if r["status"] != "Trading":
            spr_keep.add(r["symbol"])
    return {
        "spot": {
            "families": ["SPOT", "SPOT_TOKENIZED"],
            "note": "Bybit category=spot instruments (one page, no cursor), one book and one ticker.",
            "captures": [
                cap("instruments", "Y01_spot_instruments", spot_rule, lambda b: filt(b, ["result", "list"], lambda r: r["symbol"] in spot_pick)),
                cap("orderbook_BTCUSDT", "Y02_spot_orderbook_BTCUSDT"),
                cap("tickers_BTCUSDT", "Y03_spot_tickers_BTCUSDT"),
            ],
        },
        "margin": {
            "families": ["MARGIN"],
            "note": (
                "Bybit UTA spot margin: the keyless VIP margin data (hourly borrow rate, collateral ratio, max borrowing) and the keyless "
                "tiered collateral ratio; position-tiers answers retCode 10001 'apiKey is missing' without a key."
            ),
            "captures": [
                cap(
                    "vip_margin_data_no_vip",
                    "Y04_margin_vip_data_novip",
                    "result.vipCoinList[0].list: currencies USDT BYUSDT BTC ETH USDC SOL XAUT",
                    lambda b: filt(b, ["result", "vipCoinList", 0, "list"], lambda r: r["currency"] in vip_keep),
                ),
                cap("collateral_BTC", "Y05_margin_collateral_keyless_probe"),
                cap("position_tiers_keyless_refused", "Y06_margin_position_tiers_keyless_probe"),
            ],
        },
        "inverse": {
            "families": ["INVERSE_PERPETUAL", "DATED_INVERSE"],
            "note": "Bybit category=inverse instruments (InversePerpetual and InverseFutures), the ticker of the nearest BTC InverseFutures, recent inverse delivery prices.",
            "captures": [
                cap(
                    "instruments",
                    "Y07_inverse_instruments",
                    "list: BTCUSD, ETHUSD, every BTC and ETH InverseFutures row, every row whose status is not Trading",
                    lambda b: filt(b, ["result", "list"], lambda r: r["symbol"] in inv_pick),
                ),
                cap("tickers_" + sel["inverse_future"], "Y08_inverse_tickers_future"),
                cap("delivery_price", "Y09_inverse_delivery_price"),
            ],
        },
        "dated_futures": {
            "families": ["DATED_LINEAR", "CRYPTO_PERPETUAL"],
            "note": (
                "Bybit category=linear&baseCoin=BTC instruments, untrimmed: LinearFutures (USDT dated) beside BTCUSDT and the USDC "
                "perpetual BTCPERP; the answer ALSO lists the inverse BTCUSD and BTCUSD* rows although category=linear was asked."
            ),
            "captures": [
                cap("instruments_linear_BTC", "Y10_linear_instruments_BTC"),
                cap("tickers_" + sel["linear_future"], "Y11_linear_tickers_future"),
                cap("tickers_BTCUSDT-30OCT26", "Y26_linear_tickers_future_target"),
                cap("delivery_price", "Y12_linear_delivery_price"),
            ],
        },
        "options": {
            "families": ["OPTION", "OPTION_TRADFI"],
            "note": (
                "Bybit category=option, baseCoin BTC (USDT-settled): option-base-coins (crypto underlyingType 0 and PerpOptions "
                "underlyingType 2), instruments and tickers (mark, IV, Greeks) of one expiry, one ATM book, delivery prices "
                "(empty for both settleCoin defaults) and historical volatility (empty with period=7, one row with quoteCoin=USDT)."
            ),
            "captures": [
                cap("option_base_coins", "Y13_option_base_coins"),
                cap(
                    "instruments_BTC",
                    "Y14_option_instruments_BTC",
                    f"list: {by_rule}, and the first row whose status is not Trading",
                    lambda b: filt(b, ["result", "list"], lambda r: r["symbol"] in opt_keep),
                ),
                cap(
                    "tickers_BTC_" + sel["option_expDate"],
                    "Y15_option_tickers_expiry",
                    f"list: {by_rule} (the symbols kept in instruments_BTC)",
                    by_tick_trim,
                ),
                cap("orderbook_ATM_call", "Y16_option_orderbook_ATM_call"),
                cap("delivery_price_BTC_default", "Y17_option_delivery_price_BTC"),
                cap("delivery_price_BTC_settleCoin_USDT", "Y22_option_delivery_price_BTC_USDT"),
                cap("historical_volatility_BTC_period7", "Y18_option_historical_volatility_BTC"),
                cap("historical_volatility_BTC_quoteCoin_USDT", "Y23_option_historical_volatility_BTC_USDT"),
            ],
        },
        "spread": {
            "families": ["EXCHANGE_SPREAD"],
            "note": "Bybit /v5/spread combos: instruments, an empty-book FundingRateArb combo and a quoted PerpBasis combo (book and ticker each).",
            "captures": [
                cap(
                    "instrument",
                    "Y19_spread_instruments",
                    "list: the first two rows of each contractType, every row not Trading, and both combos whose book is captured",
                    lambda b: filt(b, ["result", "list"], lambda r: r["symbol"] in spr_keep),
                ),
                cap("orderbook_" + sel["spread_symbol"], "Y20_spread_orderbook"),
                cap("tickers_" + sel["spread_symbol"], "Y21_spread_tickers"),
                cap("orderbook_BTCUSDT-30OCT26_BTCUSDT", "Y24_spread_orderbook_perpbasis"),
                cap("tickers_BTCUSDT-30OCT26_BTCUSDT", "Y25_spread_tickers_perpbasis"),
            ],
        },
    }


def okx(c: Ctx) -> dict[str, dict[str, Any]]:
    sel = c.selection["run1.okx"]
    spot = c.body("O01_spot_instruments")["data"]
    spot_pick = chosen(
        spot,
        "instId",
        [
            *["BTC-USDT", "ETH-USDT", "BTC-USDC", "ETH-BTC", "BTC-EUR", "BTC-USD"],
            lambda r: r["instCategory"] == "3" and r["state"] == "live",
            lambda r: r["instCategory"] == "3" and r["state"] == "preopen",
            lambda r: r["instCategory"] == "4",
        ],
    )
    margin = c.body("O04_margin_instruments")["data"]
    margin_pick = chosen(margin, "instId", ["BTC-USDT", "ETH-USDT", "SOL-USDT", lambda r: r["quoteCcy"] == "BTC", lambda r: r["lever"] != "10"])
    loan_keep = {"USDT", "BTC", "ETH", "USDC", "SOL"}

    def loan_trim(b: Any) -> tuple[Any, list[Cut]]:
        b, c1 = filt(b, ["data", 0, "basic"], lambda r: r["ccy"] in loan_keep)
        b, c2 = filt(b, ["data", 0, "config"], lambda r: r["ccy"] in loan_keep)
        return b, c1 + c2

    fut = c.body("O06_futures_instruments")["data"]
    fut_pick = chosen(
        fut,
        "instId",
        [
            "BTC-USD-261030",
            "BTC-USD-261225",
            "BTC-USD_UM-261030",
            "BTC-USD_UM-261225",
            "BTC-USD_UM_XPERP-310404",
            lambda r: r["ruleType"] == "xperp" and r["instCategory"] == "3",
            lambda r: r["ruleType"] == "xperp" and r["instCategory"] == "4",
            lambda r: r["ruleType"] == "normal" and r["instCategory"] == "4",
            lambda r: r["ruleType"] == "pre_market",
            lambda r: r["state"] != "live",
        ],
    )
    keep_opt: dict[str, set[str]] = {}
    opt_rules: dict[str, str] = {}
    fwd = Decimal(sel["option_fwdPx"])
    for fam, rid in (("BTC-USD", "O11_option_instruments_BTC-USD"), ("BTC-USD_UM", "O12_option_instruments_BTC-USD_UM")):
        code = sel[f"option_expTime_{fam}"]
        chain = [r for r in c.body(rid)["data"] if text(r["instId"]).split("-")[2] == code]
        strikes = sorted({num(r["stk"]) for r in chain})
        win = strike_window(strikes, fwd, OPTION_WINDOW["okx"])
        keep_opt[fam] = {text(r["instId"]) for r in chain if num(r["stk"]) in win}
        opt_rules[fam] = f"data: expiry {code}, " + chain_text(OPTION_WINDOW["okx"], "the forward price (fwdPx of the BTC-USD_UM opt-summary)", fwd, len(strikes))
    eid = sel["events_eventId"]
    spr_keep = {"BTC-USDT_BTC-USDT-SWAP", "ETH-USDT_ETH-USDT-SWAP", "BTC-USD-SWAP_BTC-USD-261225", "BTC-USD-261030_BTC-USD-261225", sel["sprd_id"]}
    um = keep_opt["BTC-USD_UM"]
    coin = keep_opt["BTC-USD"]
    return {
        "spot": {
            "families": ["SPOT", "SPOT_TOKENIZED"],
            "note": "OKX instType=SPOT instruments (instCategory 3 = tokenized stocks, 4 = commodities), one book and one ticker.",
            "captures": [
                cap(
                    "instruments",
                    "O01_spot_instruments",
                    "data: BTC-USDT ETH-USDT BTC-USDC ETH-BTC BTC-EUR BTC-USD (when listed), the first live and the first preopen instCategory 3 row, the first instCategory 4 row",
                    lambda b: filt(b, ["data"], lambda r: r["instId"] in spot_pick),
                ),
                cap("books_BTC-USDT", "O02_spot_books_BTC-USDT"),
                cap("ticker_BTC-USDT", "O03_spot_ticker_BTC-USDT"),
            ],
        },
        "margin": {
            "families": ["MARGIN"],
            "note": "OKX instType=MARGIN instruments and the keyless borrow table /public/interest-rate-loan-quota (hourly rate and quota per currency).",
            "captures": [
                cap(
                    "instruments",
                    "O04_margin_instruments",
                    "data: BTC-USDT ETH-USDT SOL-USDT, the first BTC-quoted pair, the first pair whose lever is not 10",
                    lambda b: filt(b, ["data"], lambda r: r["instId"] in margin_pick),
                ),
                cap("interest_rate_loan_quota", "O05_margin_interest_rate_loan_quota", "data[0].basic and data[0].config: ccy USDT BTC ETH USDC SOL; vip, regular, configCcyList whole", loan_trim),
            ],
        },
        "dated_futures": {
            "families": ["DATED_INVERSE", "DATED_LINEAR", "XPERP", "TRADIFI_PERPETUAL", "PREMARKET_PERPETUAL"],
            "note": "OKX instType=FUTURES: coin-margined dated, USD_UM dated, X-Perps (ruleType xperp) and pre_market rows; settlement and delivery history of BTC-USD.",
            "captures": [
                cap(
                    "instruments",
                    "O06_futures_instruments",
                    "data: BTC-USD-261030 BTC-USD-261225 BTC-USD_UM-261030 BTC-USD_UM-261225 BTC-USD_UM_XPERP-310404, the first xperp row of instCategory 3 and 4, "
                    "the first normal instCategory 4 row, the first pre_market row, the first row not live",
                    lambda b: filt(b, ["data"], lambda r: r["instId"] in fut_pick),
                ),
                cap("settlement_history_BTC-USD", "O07_futures_settlement_history_BTC-USD", "data: the first 3 entries (newest first)", lambda b: head(b, ["data"], 3)),
                cap("delivery_exercise_history_BTC-USD", "O08_futures_delivery_history_BTC-USD"),
            ],
        },
        "inverse": {
            "families": ["INVERSE_PERPETUAL"],
            "note": "OKX instType=SWAP instFamily=BTC-USD (coin-margined inverse perpetual) and its ticker.",
            "captures": [
                cap("instruments_SWAP_BTC-USD", "O09_inverse_swap_instruments_BTC-USD"),
                cap("ticker_BTC-USD-SWAP", "O10_inverse_swap_ticker_BTC-USD-SWAP"),
            ],
        },
        "options": {
            "families": ["OPTION"],
            "note": "OKX OPTION, coin-margined BTC-USD (refused by default) and USD-margined BTC-USD_UM: instruments and opt-summary (IV, Greeks PA and BS) of one expiry, one ATM book and ticker.",
            "captures": [
                cap("instruments_BTC-USD", "O11_option_instruments_BTC-USD", opt_rules["BTC-USD"], lambda b: filt(b, ["data"], lambda r: r["instId"] in coin)),
                cap("opt_summary_BTC-USD", "O13_option_opt_summary_BTC-USD", "data: the instIds kept in instruments_BTC-USD", lambda b: filt(b, ["data"], lambda r: r["instId"] in coin)),
                cap(
                    "instruments_BTC-USD_UM",
                    "O12_option_instruments_BTC-USD_UM",
                    opt_rules["BTC-USD_UM"],
                    lambda b: filt(b, ["data"], lambda r: r["instId"] in um),
                ),
                cap("opt_summary_BTC-USD_UM", "O14_option_opt_summary_BTC-USD_UM", "data: the instIds kept in instruments_BTC-USD_UM", lambda b: filt(b, ["data"], lambda r: r["instId"] in um)),
                cap("books_ATM_call", "O15_option_books_ATM_call"),
                cap("ticker_ATM_call", "O16_option_ticker_ATM_call"),
            ],
        },
        "events": {
            "families": ["EVENT"],
            "note": "OKX event contracts (prediction markets): every series, the newest events and the markets of one live event of BTC-ABOVE-DAILY, and the EVENTS instruments of that event.",
            "captures": [
                cap("series", "O17_events_series"),
                cap("events_" + sel["events_seriesId"], "O18_events_events"),
                cap("markets_" + eid, "O19_events_markets"),
                cap("instruments_EVENTS", "O20_events_instruments", f"data: the instruments of event {eid}", lambda b: filt(b, ["data"], lambda r: r["instId"].startswith(eid + "-"))),
            ],
        },
        "spread": {
            "families": ["EXCHANGE_SPREAD"],
            "note": "OKX Nitro spreads (/api/v5/sprd): live spreads (linear spot vs swap, inverse swap vs dated, inverse calendar), one book and its ticker.",
            "captures": [
                cap(
                    "spreads_live",
                    "O21_sprd_spreads_live",
                    "data: BTC-USDT_BTC-USDT-SWAP ETH-USDT_ETH-USDT-SWAP BTC-USD-SWAP_BTC-USD-261225 BTC-USD-261030_BTC-USD-261225",
                    lambda b: filt(b, ["data"], lambda r: r["sprdId"] in spr_keep),
                ),
                cap("books_" + sel["sprd_id"], "O22_sprd_books"),
                cap("sprd_ticker_" + sel["sprd_id"], "O23_sprd_ticker"),
            ],
        },
    }


def kraken(c: Ctx) -> dict[str, dict[str, Any]]:
    sel = c.selection["run1.kraken"]
    ff = sel["ff_symbol"]
    code = sel["option_expiry_code"]
    allx = {"FF_XBTUSD_261030", "FF_XBTUSD_261225", "FF_ETHUSD_261030", "FF_SOLUSD_261030", "PF_XBTUSD", "PI_XBTUSD", "FI_XBTUSD_261030", ff}
    expired = c.body("K04_futures_instruments_expired")["instruments"]
    exp_ff = [text(r["symbol"]) for r in expired if text(r["symbol"]).startswith("FF_")][-2:]
    exp_pick = set(exp_ff) | chosen(expired, "symbol", [lambda r: r["type"] == "futures_vanilla", lambda r: text(r["symbol"]).startswith("PF_")])
    opt = c.body("K05_options_instruments")["instruments"]
    eth_first = first(opt, lambda r: text(r["symbol"]).startswith(f"OF_ETHUSD_{code}_"))
    kr_chain = [r for r in opt if text(r["symbol"]).startswith(f"OF_XBTUSD_{code}_")]
    kr_strikes = sorted({num(r["strikePrice"]) for r in kr_chain})
    kr_win = strike_window(kr_strikes, Decimal(sel["ff_markPrice"]), OPTION_WINDOW["kraken"])
    opt_keep = {text(r["symbol"]) for r in kr_chain if num(r["strikePrice"]) in kr_win} | ({text(eth_first["symbol"])} if eth_first else set())
    kr_rule = f"instruments: OF_XBTUSD_{code}, {chain_text(OPTION_WINDOW['kraken'], 'the FF_ mark price', sel['ff_markPrice'], len(kr_strikes))}; and the first OF_ETHUSD_{code} row"
    atm = sel["option_atm_symbols"]
    tok_keep = {"AAPLxUSD", "AAPLSPVUSD", "NVDAxUSD"}
    return {
        "spot": {
            "families": ["SPOT", "SPOT_TOKENIZED"],
            "note": "Kraken api.kraken.com public: AssetPairs for the six pairs of FV PLAN 9.3 (with leverage_buy/sell, margin_call, margin_stop), xStocks pairs, one book and one ticker.",
            "captures": [
                cap("AssetPairs_6", "K10_spot_AssetPairs_6"),
                cap(
                    "AssetPairs_tokenized_asset",
                    "K11_spot_AssetPairs_tokenized",
                    "result: AAPLxUSD AAPLSPVUSD NVDAxUSD",
                    lambda b: filt_dict(b, ["result"], lambda k, v: k in tok_keep),
                ),
                cap("Depth_XBTUSD", "K12_spot_Depth_XBTUSD"),
                cap("Ticker_XBTUSD", "K13_spot_Ticker_XBTUSD"),
            ],
        },
        "margin": {
            "families": ["MARGIN"],
            "note": "Kraken spot margin: AssetPairs info=margin for the six pairs (margin_call and margin_level; spot.json AssetPairs_6 carries leverage_buy/sell and margin_stop).",
            "captures": [cap("AssetPairs_6_info_margin", "K14_margin_AssetPairs_6_info_margin")],
        },
        "dated_futures": {
            "families": ["DATED_LINEAR", "CRYPTO_PERPETUAL"],
            "note": (
                "Kraken futures.kraken.com: FF_ fixed-maturity rows (type flexible_futures) with contrast rows PF_XBTUSD (perpetual), "
                "PI_XBTUSD and FI_XBTUSD (inverse, delisting 2026-10-30, never mapped); the FF_ ticker and book; expired listings."
            ),
            "captures": [
                cap(
                    "instruments",
                    "K01_futures_instruments_all",
                    "instruments: FF_XBTUSD_261030 FF_XBTUSD_261225 FF_ETHUSD_261030 FF_SOLUSD_261030 PF_XBTUSD PI_XBTUSD FI_XBTUSD_261030",
                    lambda b: filt(b, ["instruments"], lambda r: r["symbol"] in allx),
                ),
                cap("ticker_" + ff, "K02_futures_ticker_FF"),
                cap("orderbook_" + ff, "K03_futures_orderbook_FF"),
                cap(
                    "instruments_expired",
                    "K04_futures_instruments_expired",
                    "instruments: the last two FF_ rows in response order, the first futures_vanilla row and the first PF_ row",
                    lambda b: filt(b, ["instruments"], lambda r: r["symbol"] in exp_pick),
                ),
            ],
        },
        "options": {
            "families": ["OPTION"],
            "note": "Kraken OF_ options (RFQ only): instruments?contractType=options for one expiry, the ATM call and put tickers (mark, markIv, Greeks; no bid/ask), the empty ATM book, the public RFQ board.",
            "captures": [
                cap(
                    "instruments_options",
                    "K05_options_instruments",
                    kr_rule,
                    lambda b: filt(b, ["instruments"], lambda r: r["symbol"] in opt_keep),
                ),
                cap("ticker_" + atm[0], "K06_options_ticker_C"),
                cap("ticker_" + atm[1], "K07_options_ticker_P"),
                cap("orderbook_" + atm[0], "K08_options_orderbook_ATM"),
                cap("rfqs_public", "K09_options_rfqs_public"),
            ],
        },
    }


def option_chain_rule() -> str:
    whole = [v for v, w in OPTION_WINDOW.items() if w is None]
    windowed = [f"{v} the {w} strikes nearest the ATM reference" for v, w in OPTION_WINDOW.items() if w is not None]
    return (
        "one expiry per venue (the next Friday at least 5 days after the capture); the whole chain of that expiry for "
        + ", ".join(whole)
        + "; "
        + "; ".join(windowed)
        + ", call and put (its whole chains exceed max_file_bytes)"
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    out = pathlib.Path(args[0])
    runs = [pathlib.Path(p) for p in args[1:]]
    DUPLICATE_KEYS.clear()
    c = Ctx(runs)
    top: dict[str, Any] = {
        "task": "LA-FV3 (FV PLAN 9.3): keyless public REST fixtures for the FV tests",
        "built_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "rules": {
            "keyless": "unauthenticated public GETs only; request headers Accept, Accept-Encoding, User-Agent; no key, signature, login, cookie or WebSocket",
            "pacing": "one request at a time, at least 1.2 s after the previous one ended (under 1 request per second per venue)",
            "trim": (
                "whole records kept with every field; a body is shortened only at the cuts its capture declares in 'cuts': list cuts keep "
                "whole elements in response order, and dict-map cuts (listed in dict_cuts) keep whole named entries in response order; "
                "every other list and dict is whole; numbers keep their exact source text"
            ),
            "dict_cuts": [],
            "max_file_bytes": MAX_FILE_BYTES,
            "cap_reading": "FV PLAN 9.3 'at most 300 KB per venue and product': at most 300,000 bytes per (venue, product) file; a venue's files together may exceed it",
            "option_chain": option_chain_rule(),
        },
        "full_body_sha256": "sha256 of the response body bytes as received (after gzip decoding)",
        "runs": c.indexes,
        "build_scripts_sha256": {name: sha((TOOLS / name).read_bytes()) for name in ("build.py", "verify.py")},
        "build_scripts_note": "build.py and verify.py hashed when this build ran; the capture scripts of each run are under runs",
        "venues": {},
    }
    used: set[str] = set()
    for venue, fn in (("binance", binance), ("bybit", bybit), ("okx", okx), ("kraken", kraken)):
        products = fn(c)
        vdir = out / venue
        vdir.mkdir(parents=True, exist_ok=True)
        prov_files: dict[str, Any] = {}
        prov_reqs: dict[str, Any] = {}
        for product, spec in products.items():
            captures: dict[str, Any] = {}
            cap_prov: dict[str, Any] = {}
            for name, rid, rule, trim in spec["captures"]:
                rec = c.recs[rid]
                if rec.get("http_status") is None:
                    cap_prov[name] = {"request_id": rid, "failed": rec.get("error") or rec.get("skipped")}
                    continue
                body = c.body(rid)
                cuts: list[Cut] = []
                if trim is not None:
                    body, cuts = trim(body)
                    top["rules"]["dict_cuts"] += [f"{venue}/{product}.json:{name} at {'.'.join(str(p) for p in ct['path'])}" for ct in cuts if ct["kind"] == "dict"]
                captures[name] = {
                    "request": {"method": "GET", "url": rec["url"], "requested_utc": rec["requested_utc"], "http_status": rec["http_status"]},
                    "trimmed": trim is not None,
                    **({"trim": rule, "kept": cut_text(cuts), "cuts": cuts} if trim is not None else {}),
                    "body": body,
                }
                cap_prov[name] = {
                    "request_id": rid,
                    "trimmed": trim is not None,
                    **({"cuts": cuts} if trim is not None else {}),
                    "trimmed_body_sha256": sha(compact(body).encode("utf-8")),
                    "trimmed_body_sha256_of": "the compact JSON text of 'body' (UTF-8, numbers as sent)",
                }
                used.add(rid)
            doc = {
                "fixture": "LA-FV3",
                "venue": venue,
                "product": product,
                "families": spec["families"],
                "keyless": True,
                "note": spec["note"],
                "captures": captures,
            }
            data = (pretty(doc, 0, 6) + "\n").encode("utf-8")
            if len(data) > MAX_FILE_BYTES:
                raise SystemExit(f"{venue}/{product}.json is {len(data)} bytes, over the cap")
            (vdir / f"{product}.json").write_bytes(data)
            prov_files[f"{product}.json"] = {"bytes": len(data), "sha256": sha(data), "captures": cap_prov}
        for rid, rec in c.recs.items():
            if rec["venue"] != venue:
                continue
            prov_reqs[rid] = {
                k: rec.get(k)
                for k in (
                    "url",
                    "final_url",
                    "method",
                    "requested_utc",
                    "received_utc",
                    "elapsed_ms",
                    "http_status",
                    "reason",
                    "content_encoding",
                    "wire_bytes",
                    "full_body_bytes",
                    "full_body_sha256",
                    "response_headers_subset",
                    "request_headers",
                    "error",
                    "skipped",
                )
                if rec.get(k) is not None
            }
            prov_reqs[rid]["raw_run"] = c.run_of[rid].name
        prov = {
            "task": "LA-FV3",
            "venue": venue,
            "full_body_sha256": top["full_body_sha256"],
            "file_sha256": "sha256 of the fixture file bytes as written",
            "selection": {k: v for k, v in c.selection.items() if venue in k.lower() or k.endswith(("started_utc", "target_expiry_utc"))},
            "files": prov_files,
            "requests": prov_reqs,
            "failed_requests": {rid: r for rid, r in prov_reqs.items() if r.get("http_status") is None},
            "non_2xx_requests": {rid: r["http_status"] for rid, r in prov_reqs.items() if r.get("http_status") and not 200 <= r["http_status"] < 300},
        }
        pdata = (json.dumps(prov, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
        (vdir / "provenance.json").write_bytes(pdata)
        top["venues"][venue] = {
            "provenance.json": {"bytes": len(pdata), "sha256": sha(pdata)},
            "files": {k: {"bytes": v["bytes"], "sha256": v["sha256"]} for k, v in prov_files.items()},
            "files_bytes_total": sum(v["bytes"] for v in prov_files.values()),
        }
    unused = sorted(set(c.recs) - used)
    top["requests_total"] = len(c.recs)
    top["requests_unused_in_fixtures"] = unused
    top["duplicate_json_keys_seen"] = DUPLICATE_KEYS
    (out / "provenance.json").write_text(json.dumps(top, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for v, info in top["venues"].items():
        for f, meta in info["files"].items():
            print(f"{v}/{f} {meta['bytes']} {meta['sha256'][:16]}")
    print("unused", unused, "dupkeys", DUPLICATE_KEYS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
