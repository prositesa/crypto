# Recorded market sessions (Phase 3, task T18)

These files are CAPTURED public Binance Futures data, not SYNTHETIC. They were recorded on Saturday
2026-10-10 between 07:59 and 08:11 UTC from the user's PC by the Phase 3 design investigators (public
WebSocket streams of `fstream` and `dstream`, combined form `/public/stream` and `/market/stream`;
public REST `GET` of `fapi` and `dapi`; no key, nothing signed, nothing sent but SUBSCRIBE,
UNSUBSCRIBE and LIST_SUBSCRIPTIONS). The unedited captures live in the git-ignored scratch directory
`.cache/design/` (plan Appendix E); tests never read that path, only these trimmed copies, and no
test connects to anything: the replay is virtual time and a fake stream transport.

## What a replay is made of

The hub of Phase 3 keeps four connections (`fstream/public`, `fstream/market`, `dstream/public`,
`dstream/market`). A real session is one capture per connection and they were not recorded at the
same moment, so the recording is a composition: each capture is a TRACK that keeps its own order, its
own spacing and its own lag, and is moved on a common time axis by a WHOLE NUMBER OF SECONDS. The
arrival time and the event times inside the frames (`E` and `T` of `bookTicker` and `depthUpdate`, `E`
of a mark price row and of a `tradingSession`, the bar times of a kline) are moved by the same amount,
so the lag of every frame is the captured one. Prices, quantities, update ids and every other value are
exactly as the exchange sent them.

| track | capture (scratch file under `.cache/design/`) | span (UTC) | link | moved by |
|---|---|---|---|---|
| `!bookTicker` of the universe | `ws-streams/w3_allbook` (`/public/stream?streams=!bookTicker`, 9,253 frames, 781 symbols) | 08:07:35 to 08:09:05 | `fstream/public` | 0 s (the origin of the axis: 08:07:35.659) |
| `!markPrice@arr@1s` and `tradingSession` | `ws-streams/w4_allmarket` (`/market/stream`, 178 arrays of 745 and 217 rows, 534 sessions) | 08:09:38 to 08:11:07 | `fstream/market` | -124 s |
| `bookTicker` and `depth@100ms` of NVDAUSDT, NAVERUSDT (and BTCUSDT for the short recording) | `live-shapes/captures/c2.log` (9,036 frames) | 08:08:01 to 08:09:21 | `fstream/public` | -25 s |
| `bookTicker`, `depth@100ms` and `markPrice@1s` of BTCUSD_PERP | `live-shapes/captures/c3.log` (1,627 frames, `dstream`) | 08:09:37 to 08:10:57 | `dstream/public`, `dstream/market` | -122 s |
| `btcusdt@kline_1m` | `live-shapes/captures/c1.log` (124 messages) | 08:05:56 to 08:07:15 | (store only) | -300 s |

The REST side that answers beside the streams is captured as well: the REST depth snapshots of the
two live-shapes captures (`c2-snap-*.json`, `c3-snap-BTCUSD_PERP.json`, 1000 levels, with the moment
their answer arrived), the REST `bookTicker` rows of the last read before the window
(`usdm-rest/out/31_bookTicker_all.json`, 08:05:00, and `coinm/out/08_bookTicker_all.json`), the
`exchangeInfo` bodies (`usdm-rest/out/02_exchangeInfo.json`), and, from the fixtures of task T8 in
`tests/unit/binance_market/rest_data`, the `tradingSchedule` body and the expired delivery contracts
of the bulk `bookTicker`. What the exchange would answer LATER in a replay (the next `bookTicker` read,
a depth snapshot after a resync) is derived from the recording itself by `truth.py`; the derivation is
proved against a captured snapshot (`test_recordings.py`).

## Files

| file | content |
|---|---|
| `weekend.json.gz` | one JSON object: `meta` (the origin `origin_utc_ms`, the shifts, the 8 ghost symbols), `frames` (`[arrival ms after the origin, link, stream, data, group]`, 4,482 frames: the universe stream, the per-symbol streams, the sessions and the two `dstream` links; `group` is `universe` or `usdm`), `marks` (the mark price arrays BY COLUMN: the arrival and event time of each array, and per symbol the series of `p`, `P`, `i`, `r`; `ap` equals `p` in every row and `e`, `T`, `st` are constant, so they are stored once), `snapshots` (REST depth bodies with the moment their answer arrived), `pre_rest` (the REST `bookTicker` rows before the window) |
| `exchange_info_fapi.json.gz` | the real `exchangeInfo` body of USD-M with 72 of its 924 symbols (every key and filter of a row as sent), see below |
| `exchange_info_dapi.json.gz` | the real `exchangeInfo` body of COIN-M with 25 of its 30 symbols (`tests/unit/binance_market/rest_data/exchange_info_dapi.json` is the whole answer) |
| `klines_btcusdt.json.gz` | the 124 `btcusdt@kline_1m` messages (two of them closing a minute), moved back by five minutes so that the first bar, 08:00, follows the last CLOSED bar of the REST page `tests/unit/domain/data/klines_btcusdt_1m.json` (fetched 08:00:31; its forming row is left out) |
| `throttled_w1.json.gz` | CAPTURED, not SYNTHETIC: of `ws-streams/w1_public_ctl` (08:02:59 to 08:04:13 UTC 2026-10-10, the one connection that carried both the `!bookTicker` of the universe and the real-time `bookTicker` of nine symbols), the 609 `!bookTicker` rows of the 76 symbols that are TRADING in the two listings above and the 929 real-time rows of TSLAUSDT, XAUUSDT and BTCUSD_PERP, unedited, each with its arrival in ms after the first frame of the capture; `tests/integration/marketdata/throttled.py` lays it on the weekend axis for the throttled-grace replays of the hardening fix H1-01 (the exchange answers those three symbols from their real-time rows, which the hub never receives) |

## The universe and the trimming

The recording `weekend` (78 s) lists 97 symbols, 93 of them TRADING: the reference and watch
symbols (BTCUSDT, ETHUSDT, BTCUSDC, XAUUSDT, NVDAUSDT, NAVERUSDT, TSLAUSDT, the four quarterlies,
LGELECTRONICSUSDT, three Chinese-named symbols), 14 crypto perpetuals spread over the number of rows
they sent, 8 TradFi symbols that sent a few rows and fell silent at different times, all 32 TradFi
symbols that sent NO row on `!bookTicker` in the 90 s of the capture (the plan counted 19 in a window of
78 s of another capture), three
SETTLING perpetuals and the PENDING_TRADING one (their mark price rows only, they have no book rows),
and 25 COIN-M contracts. The mark price arrays keep their 8 ghost symbols (AERGOUSDT, BDXNUSDT,
BNBBTC, BTCSTUSDT, EOSUSDT, FRONTUSDT, MATICUSDT, SXPUSDT: the real arrays carry them all the time).
Rows of other symbols are dropped from the arrays and from `!bookTicker`; a frame left without a row
is kept empty so that the heartbeat of the arrays goes on. The symbols of the per-symbol tracks
(NVDAUSDT, BTCUSD_PERP, and BTCUSDT in `usdm`) lose their rows on `!bookTicker`, which in the
composition would carry the ids of another minute.

Two captures made two minutes apart disagree about prices. So that the composition does not invent a
price deviation the hub would report (rule MD-24), a symbol is left out when its mid price (from a
row, or the REST row before the first row) differs from the mark price of the same moment by more than
25 bps anywhere in the span it would be compared (5 COIN-M contracts and a number of crypto
perpetuals, listed in the build notes of the report). The remaining deviations are under 50 bps.

The recording `usdm` is the first 20 s of `weekend` plus the BTCUSDT tracks of `c2` (50 `bookTicker`
messages a second and the 1000-level book), for the book faults on the busiest symbol.

Limits that the tests rest on and state: the REST read of a symbol before its first stream row returns
the REST row of 08:05:00 (older than the window); a symbol that sends nothing in the window has that
row for the whole window (its id is below every id of the window); the first captured snapshot of a
symbol is served at the moment its answer arrived in the capture, later snapshots are the exchange's
book at that moment as derived by `truth.py`.

## Facts the tests rest on (LIVE 2026-10-10, plan decisions D2, D10 to D13, D18, D23)

The `lastUpdateId` of a REST `bookTicker` row is the update id `u` of the stream; the all-symbol
`bookTicker` sends one row per symbol at most every 5 s and 32 of 217 TradFi perpetuals sent nothing in
90 s; a snapshot id equals the final id of an event or falls inside one (U <= L <= u) and in one case
no event covers it (`pu == L`); the update id is one global counter, `U == previous u + 1` held for
about one event in two thousand; the mark price arrays come twice a second (745 rows and 217 TradFi
rows) with the event times `...000`/`...002` and `...639`; the tradingSession of every group was
NO_TRADING; the lag of the stream from the user's PC (arrival minus event time) is about 150 to 250 ms.

## What the suite cannot find (a limit of the design, asserted and not hidden)

The hub compares the TOP of its book with the exchange (the cross-check against the `bookTicker`, the
REST proof) and checks the `pu` chain of the events. A quantity that is wrong at a DEEP level (beyond
the 30th best price of its side) while the chain is intact is therefore not found; it stays in the
book until the next rebuild. The matrix applies exactly that fault (`corrupt_deep/NVDAUSDT`), shows
that the hub says nothing and that the touch is right (`test_replay_faults.py`), and counts it
apart: the count of undetected faults of the other fifteen cases must be zero.
