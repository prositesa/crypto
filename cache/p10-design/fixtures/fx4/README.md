# FX-4: crash-day 1m klines and 1m mark-price klines (lane P0-5, scratch)

Label: **CAPTURED**. Public USD-M REST, GET only, no key, nothing signed.

Plan reference: section 6.0 lane P0-5, OP18 crash-day replays X-M1 (2020-03-12), X-M2 (2021-05-19), X-M3
(2025-10-10), G-S03 (2025-10-10 BTC shock vetoes alt longs), L11 budget.

## What was fetched (tools/fetch_fx4.py; full log in data/fetch_log.jsonl and manifest.json)

- Endpoints: `GET https://fapi.binance.com/fapi/v1/klines` and `/fapi/v1/markPriceKlines`, interval 1m.
- Symbols: the eight of the P4 plan's 2025-10-10 crash constant table (`.cache/p4-design/PLAN.md:754`): BTCUSDT,
  ETHUSDT, BNBUSDT, SOLUSDT, XRPUSDT, LINKUSDT, DOGEUSDT, AVAXUSDT. The P10 plan names the days but not the
  symbols; 8 symbols x 3 days x 2 kinds = 48 matches its "about 48 GET requests".
- NOT_LISTED (not requested): SOLUSDT, DOGEUSDT and AVAXUSDT on 2020-03-12 (listed 2020-09-14, 2020-07-10,
  2020-09-23 per the saved exchangeInfo).
- Each request starts at 00:00 UTC with limit 1500 (weight 10), so it runs to 01:00 UTC of the next day.
- 2020-03-12 has one more request per symbol and kind (limit 180, weight 2) to 04:00 UTC of 03-13, because that
  cascade bottomed at 02:15-02:22 UTC on 03-13 (confirmed by the data: every one of the five lows is in it).
- BTCUSDT also has the 1440 trade bars of the previous UTC day (`*_klines_1m_warmup.json`, weight 10 each): BtcState
  needs sigma_1m over at least 1440 closed bars (OP7), and the lows of 2021-05-19 and 2025-10-10 fall 790 and 1280
  bars into their day, so a replay from 00:00 would still be warming up at the crash and could never show the
  BTC-shock veto (the 2020 decline was already under way in the first hours of 03-12).

Budget kept (task: at most 25 requests a minute, at most 480 weight; another job shares the IP):

| item | value |
|---|---|
| requests | 55 (52 in the first run, 3 warm-up in the second) |
| documented weight | 470 of 480 |
| largest number of requests in any 60 s | 24 |
| largest X-MBX-USED-WEIGHT-1M seen (whole IP) | 276 |
| HTTP statuses | 200 only |
| sent | 2026-10-15 20:33:15 to 20:37:45 UTC |

## Checks (tools/build_fx4.py): no problem on any symbol or day

Every body is a list of 12-field rows; open times are contiguous at 60,000 ms; the first bar is 00:00 of the day;
parts a and b join without gap or overlap; mark and trade klines have identical open times; the warm-up ends exactly
at the day start with 1440 bars; the column codec round-trips every series exactly.

| day | symbol | low (LAST) | at UTC | peak-to-low | largest 1m range | LAST below MARK low, worst minute |
|---|---|---|---|---|---|---|
| 2020-03-12 | BTCUSDT | 3621.81 | 03-13 02:16 | -54.55% | 17.78% | 7.50% |
| 2020-03-12 | ETHUSDT | 84.23 | 03-13 02:16 | -56.98% | 196.51% (a 323.00 trade high at 03-13 02:39, mark high 118.28) | 6.59% |
| 2020-03-12 | BNBUSDT / XRPUSDT / LINKUSDT | 6.236 / 0.1016 / 1.364 | 02:15 / 02:16 / 02:22 | -62.5% / -51.6% / -64.6% | | up to 25.43% (LINK) |
| 2021-05-19 | BTCUSDT | 28688.00 | 13:10 | -34.23% | 13.93% | 6.11% |
| 2021-05-19 | ETHUSDT | 1400.73 | 13:10 | -59.35% | 46.68% | 20.61% |
| 2021-05-19 | DOGEUSDT | 0.195800 | 12:54 | -59.18% | 29.56% | 25.51% |
| 2025-10-10 | BTCUSDT | 101516.50 | 21:20 | -17.13% | 6.77% | 1.33% |
| 2025-10-10 | AVAXUSDT | 8.4330 | 21:21 | -70.53% | 55.09% | 7.58% |
| 2025-10-10 | DOGEUSDT | 0.083850 | 21:20 | -66.99% | 40.31% | 7.05% |

(All 21 symbol-days are in manifest.json. The 2025-10-10 peak-to-low drawdowns, measured here from the day's 00:00,
agree with the P4 constant table to within 1.3 points: BTC -17.13% / -16.5%, ETH -22.59 / -22.1, BNB -35.61 /
-34.4, SOL -37.03 / -36.0, XRP -58.42 / -57.9, LINK -64.16 / -62.9, DOGE -66.99 / -66.2, AVAX -70.53 / -70.3; the
P4 table does not state its reference point.) The last column is why OP18 must replay
MARK for liquidation (LIQUIDATION_PATH on the mark path) and LAST for stops: trade wicks went 1-25% below the mark.

## Files and sizes (gz bytes; budget 3.5 MB for both phases)

| tier | files | content | total |
|---|---|---|---|
| ROWS | `fx4_<day>.rows.json.gz` | full fetched range; trade rows keep open, o, h, l, c, v, q, n, V, Q; mark rows open, o, h, l, c (the dropped fields are the derived close time and constant zeros); BTC warm-up | 2,199,613 |
| COLS | `fx4_<day>.cols.json.gz` | the same values by column (`tools/fx4_codec.py`, lossless, every round trip checked) | 1,589,169 |
| LEAN | `fx4_<day>.lean.json.gz` | the crash window only, by a fixed rule on BTC: from 60 bars before BTC first trades 3% under its running high to 240 bars after BTC's low; trade o h l c q, mark o h l c; BTC keeps the 1440 bars before the window | 720,774 |

LEAN windows: 2020-03-12 00:57 to 03-13 04:00 (1623 bars), 2021-05-19 00:11 to 17:10 (1019 bars), 2025-10-10 14:31 to
10-11 01:00 (629 bars). The raw bodies (8.2 MB on disk) stay in `data/` as the source of record.

Rebuild (byte-reproducible, checked by a second build): `C:/Python314/python.exe -I tools/build_fx4.py <this dir>`.
Codec self-test: `C:/Python314/python.exe -I tools/fx4_codec.py` (8 checks, ALL PASS).

## Gaps, stated

- Regime warm-up: OP18 asserts "the regime reaches STRESS with hysteresis", and regime v1 runs on 1h closes with
  inputs such as ADX14 and z24. One day of 1m bars gives at most 25 hourly closes. That warm-up must come from FX-6
  (the P4 1h/1d klines) or a later fetch through `linux_gate.py run` (L13); the 10 weight left did not cover 1h bars
  for 8 symbols x 3 days.
- No COIN-M (dapi) crash data: the task named fapi only. COIN-M did not exist on 2020-03-12.
- The mark kline of 2020 is what Binance serves today for that date; whether it equals the mark the engine used in
  2020 cannot be checked from here.
