COMMON_FORMAT = """\
## File format

Every file is one JSON object. `header` holds `source_url`, `params`, `captured_utc`, `http_status`,
`response_headers_subset`, `trimmed` and `note`, plus `local_send_ms`, `local_recv_ms`, `rtt_ms`,
`original_body_bytes` and, for an untrimmed body, `body_vs_wire` (checked: `byte-identical`, or
`identical except insignificant JSON whitespace on the wire`). REST files then hold `body`: the parsed answer as
compact JSON, key order kept, no value edited. WebSocket files hold `frames`, one per line, as
`{"t": local ms, "msg": frame}` (`"dir": "out"` marks a frame we sent). `params` of a WS file is the subscribe
message we sent. Cookies are never kept.

A trimmed list keeps the real envelope and a SUBSET of the rows (rows unedited). `selection_reasons` says why each
row was kept, and `summary` holds counts over ALL rows taken before the trim. The `*_rules.json` files are
PROJECTIONS: every row, but only the listed `columns`. A trimmed WS file keeps a contiguous PREFIX of the frames;
`stats` in its header is computed over every frame of the window.

All times named `t`, `local_*` and `captured_utc` are the PC clock, which ran about 1.1 s AHEAD of the venue
(see `time.json`, `server_minus_local_mid_ms`).
"""

BYBIT_INTRO = """\
# Bybit V5 public fixtures (LA-MV1)

LIVE captures for MV7 (Bybit public read adapter), MV6 (WS book sync) and MV11 (FakeBybit, read side).
Taken on 2026-10-15 between 23:06:49 and 23:12:21 UTC (2026-10-16 02:06-02:12 local) from the user's Windows
PC, NOT from the router: the task forbade SSH, so the plan's "preferably from the router" was not possible.

How: keyless, unsigned public `GET`s with Python stdlib `urllib` to `https://api.bybit.com` (one to the alternative
origin `https://api.bytick.com`), 29 requests at least 1.1 s apart, then one public WebSocket to
`wss://stream.bybit.com/v5/public/linear` for 58 s with `websockets` 17.2 (already in `.venv`; nothing was
installed), every send at least 1.1 s apart. No account, no key, no signature, no private route.
"""

BYBIT_FACTS = """\
## Facts the files show (LIVE, this capture only)

1. Admission count: 798 rows are LinearPerpetual + USDT + Trading of the 906 that the default
   `instruments-info` answer returns (also 68 USDC perpetuals and 40 USDT LinearFutures). Of the 798,
   symbolType "" 393, innovation 128, stock 213, ETF 57, commodity 4, forex 3, and 52 carry `tags ["ST"]`:
   the plan's 798 still holds 277 non-crypto rows that MV2 maps to family UNKNOWN.
2. The default answer (no `status`) returns Trading rows only and fits one page at `limit=1000`
   (`nextPageCursor` ""). The 6 PreLaunch contracts (`status=PreLaunch`, `isPreListing` true) are missing from it
   but present in bulk tickers (912 rows, `curPreListingPhase` ContinuousTrading). ANTHROPICUSDT is a PreLaunch
   `stock`.
3. Delisted: `status=Closed` returns 1019 rows over 2 cursor pages (1000 + 19): 1014 Closed and 5 PendingOpen
   (stale contracts such as BTC-24MAR23). Every row has a non-zero `deliveryTime`; a delisted perpetual keeps its
   symbol, and its `deliveryTime` is the delisting time (STGUSDT 1791622800000 = 2026-10-10 09:00 UTC). None
   overlaps the Trading list. `status=Delivering` was empty, with `result.category` "" on that empty answer.
4. `fundingInterval` (minutes) is per symbol: 480 x445, 240 x419, 60 x2 (PUFFERUSDT, RSRUSDT), 0 x40 (futures).
   The PUFFERUSDT funding history is 1 h apart and BTCUSDT 8 h apart. Tickers give `fundingIntervalHour`
   "8"/"4"/"1", and "" for futures.
5. Non-ASCII: no `symbol` is non-ASCII, but 3 `displayName`s are CJK: HAJIMIUSDT 哈基米USDT, LONGXIAUSDT 龙虾USDT,
   NIULAIUSDT 牛来USDT (2026-10-16 non-ASCII addendum: on Bybit the symbol stays ASCII, the display name does not).
6. U-11 evidence: `orderbook.50.BTCUSDT` gave 1 snapshot and 2102 deltas in 58 s. `u` rose by exactly 1 on every
   frame, `seq` strictly increased, and 1552 deltas carried a size "0" (delete). `orderbook.1` (1371 frames, ALL
   type snapshot) also stepped `u` by +1. This is one sample of one symbol, not a proof.
7. Ticker WS deltas carry only the changed fields: 45 distinct key sets in 496 deltas, the most common
   `{ask1Price, ask1Size, symbol}`. A REST tickers row always has the same 32 keys, with "" (never null) for absent
   values.
8. Errors: an unknown symbol gives HTTP 200, retCode 10001 "params error: symbol invalid" and `result {}`. A bad
   category gives 10001 "Illegal category". Kline `interval=7` gives retCode 0 with an EMPTY list (no error). An
   unknown path gives HTTP 404 with an EMPTY body from CloudFront. A bad WS topic gives `success false`,
   "error:handler not found,topic:...".
9. Headers: every JSON answer has `Ret_code`, `Timenow` and `Traceid`. NO `X-Bapi-Limit*` rate headers came back
   on these public endpoints. The path is CloudFront POP JED50-P4 (`x-cld-src: Loc-A`).
10. risk-limit: BTCUSDT has 35 tiers and RLUSDUSDT 30. Tier 1 `mmDeduction` is "" (empty string), and
    `isLowestRisk` is a JSON number.
11. WS: each ack came about 220 ms after its send. `{"op":"ping"}` is answered with `ret_msg "pong"`. The
    handshake went through CloudFront with permessage-deflate (no context takeover). The kline frame that closes a
    minute (`confirm` true) also carries the new minute's candle.
"""

BYBIT_GAPS = """\
## Gaps and what failed

- Nothing failed: all 29 REST requests answered (28 HTTP 200, plus the deliberate 404), and the WS stayed up for
  the whole 58 s window.
- Not from the router (no SSH allowed), so the router's egress and RTT to Bybit are unproven.
- No rate-limit (10006), 403/IP-ban, region (10009/10024), timestamp (10002) or server (10016) answers.
  Provoking them would break the pacing rule or need a key, so the FakeBybit rows for them must cite the docs.
- `allLiquidation`: only 3 frames (all ETHUSDT) in 58 s; BTC, SOL, XRP and DOGE had none.
- No book reset (a new snapshot mid-stream, or u=1) happened, so MV6's reset path has no live frame.
- The 10-minute WS idle cut was not exercised.
- `status=Delivering` had no rows.
- Bybit has no mark-price REST endpoint in the MV7 table: the mark comes from tickers `markPrice` and from
  `mark-price-kline` (both captured).
- risk-limit for all symbols (no `symbol`, cursor-paginated) was not captured, for size.
- The untrimmed raw bodies (about 3.4 MB) stayed in the session scratch directory outside the repo; they are not
  part of these fixtures.
"""

OKX_INTRO = """\
# OKX V5 public fixtures (LA-MV1)

LIVE captures for MV8 (OKX public read adapter), MV6 (WS book sync) and MV11 (FakeOKX, read side).
Taken on 2026-10-15 between 23:08:20 and 23:10:04 UTC (2026-10-16 02:08-02:10 local) from the user's Windows
PC, NOT from the router: the task forbade SSH.

How: keyless, unsigned public `GET`s with Python stdlib `urllib` to `https://openapi.okx.com` (one to the older
`https://www.okx.com`), 28 requests at least 1.1 s apart. Then two public WebSockets with `websockets` 17.2
(already in `.venv`), both on port 443, never 8443: `wss://ws.okx.com:443/ws/v5/public` for 58 s, and
`wss://ws.okx.com:443/ws/v5/business` for 58 s, starting 14 s later. Sends on each connection were at least
1.1 s apart. No account, no key, no signature, no login.
"""

OKX_FACTS = """\
## Facts the files show (LIVE, this capture only)

1. `instruments instType=SWAP` has no pagination: one answer of about 543 KB with 505 rows. Admission
   (settleCcy USDT, ctType linear, state live, ruleType normal) gives 485: instCategory 1 x286, 3 (stocks) x190,
   4 (commodities) x9. The other rows are 4 `pre_market` (ANTHROPIC, MOONSHOT, OPENAI, OURA), 15 inverse
   coin-margined, and 1 `preopen` (DNA-USDT-SWAP: almost every field "", `instIdCode` null, listTime in the
   future).
2. No delisted state exists in the SWAP list: only live and preopen appear, and a delisted swap simply vanishes.
   Delistings are visible only through `support/announcements` (captured: page 1 of 7, 20 items).
3. `ctMult` is "1" everywhere ("" on the preopen row). `ctVal` runs from 0.0001 (YFI) to 10000000 (PEPE), so
   contract_value = ctVal x ctMult is needed. 13 rows carry a non-empty `upcChg` (pending tickSz or maxMktSz
   changes with effTime).
4. `funding-rate instId=ANY` returns 747 rows: 504 SWAP plus 243 FUTURES (`*-USD_UM_XPERP-*`). The SWAP
   intervals (nextFundingTime - fundingTime) are 8 h x290, 4 h x212 and 2 h x2 (H100-USDT-SWAP's history is 2 h
   apart). `nextFundingRate` is always "", method is always `current_period`, and formulaType is always `withRate`.
5. Types: `instIdCode` is a JSON number, price-limit `enabled` is a JSON boolean, and REST books carry `seqId`.
   Everything else is a string.
6. Errors: a bad instType gives HTTP 400, code "51000". A bad bar gives HTTP 200 (not 400), code "51000". An
   unknown instId gives HTTP 200, code "51001" with NO `data` key. An unknown path gives HTTP 404 with JSON
   `{"code":"404","data":[],"msg":"Not Found"}`.
7. WS `books`: a 400 x 400 snapshot with `prevSeqId` -1, then 521 updates, each with `prevSeqId` equal to the
   previous `seqId`. `seqId` steps by more than 1, `checksum` was 0 on every frame (deprecated), and there was no
   empty heartbeat update in 58 s.
8. `bbo-tbt`, `books5` and `trades` carry `seqId` but no `prevSeqId`. The `tickers` WS pushes full 16-field rows
   (no deltas, unlike Bybit). `funding-rate` pushed right after subscribe and again about 30 s later.
9. WS errors: an unknown channel, and `candle1m` on `/public`, both give `{"event":"error","code":"60018"}`.
   `candle1m` works on `/business`, where the first candle DATA frame arrived BEFORE the subscribe event.
10. The text `ping` is answered with the text `pong`. The handshake carries `Ok-Push-Connection-Id` on
    `/business` only.
11. Both `openapi.okx.com` and `www.okx.com` answered, via Cloudflare POP JED and routed to `x-routed-to: TKY`.
    No rate-limit headers came back.
"""

OKX_GAPS = """\
## Gaps and what failed

- Nothing failed: all 28 REST requests answered (the three error captures were deliberate), and both WS stayed up
  for their whole windows.
- Not from the router (no SSH allowed).
- No 50011 (rate), 50102 (timestamp), 50101/50105/50110/50111/50113/50119 or 60xxx login answers: they need a
  key or abuse. The FakeOKX rows for them must cite the docs.
- Delisted SWAP instruments cannot be read from the public instruments endpoint at all, only from announcements.
- No `books` reset (seqId < prevSeqId) and no empty 60 s heartbeat were seen; `liquidation-orders` gave only 3
  frames (STRK, PEPE, AAVE) and `funding-rate` 2.
- The 30 s idle cut, the limit of 480 subscribes an hour and the limit of 3 connects a second were not exercised.
- The `/business` connect came about 0.5 s after an app-level `ping` on the `/public` connection. These were two
  WS frames within 1 s at OKX; the REST pacing was unaffected.
- The thinnest crypto USDT swap by 24 h USD volume was USDC-USDT-SWAP, a stablecoin pair. Its cross tiers are
  trimmed to the first 8 and the last 2 of 93.
- The untrimmed raw bodies (about 2.9 MB) stayed in the session scratch directory outside the repo.
"""


def write_readme(b, intro, facts, gaps):
    rows = []
    total = 0
    for fname, source, proves, trimmed in sorted(b.index):
        size = (b.out / fname).stat().st_size
        total += size
        src = source.replace("https://", "").replace("wss://", "wss ")
        rows.append(f"| `{fname}` | {size} | {'yes' if trimmed else 'no'} | `{src}` | {proves} |")
    table = ("## Files\n\n| file | bytes | trimmed | source | what it proves |\n|---|---|---|---|---|\n"
             + "\n".join(rows) + f"\n\nJSON total: {total} bytes in {len(rows)} files (budget about 300 KB per venue).\n")
    text = "\n".join([intro, table, facts, COMMON_FORMAT, gaps])
    (b.out / "README.md").write_text(text, encoding="utf-8", newline="\n")
    return total


def main():
    raw_root, out_root = Path(sys.argv[1]), Path(sys.argv[2])
    for venue, fn, texts in (("bybit", build_bybit, (BYBIT_INTRO, BYBIT_FACTS, BYBIT_GAPS)),
                             ("okx", build_okx, (OKX_INTRO, OKX_FACTS, OKX_GAPS))):
        b = fn(raw_root / venue, out_root / venue)
        total = write_readme(b, *texts)
        readme = (out_root / venue / "README.md").stat().st_size
        print(venue, "json", total, "readme", readme, "all", total + readme, "files", len(b.index))


if __name__ == "__main__":
    main()
