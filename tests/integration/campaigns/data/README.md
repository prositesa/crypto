# OP18 crash-day replay data (Phase 11, task OP18; plan law L11)

Tests never read `.cache`; this is a trimmed copy of the lane P0-5 FX-4 capture, built
byte-reproducibly (sorted compact JSON, gzip mtime 0, no file name in the header) by a scratch
data transform that is not kept in the tree. Nothing was downloaded to build it (OP18: "Must NOT
use data.binance.vision files; download anything").

| file | label | content | bytes |
|---|---|---|---|
| `fx4_crash_paths.json.gz` | CAPTURED | BTCUSDT USD-M 1m bars of the three OP18 crash days: per bar `[open_ms, trade o, h, l, c, mark o, h, l, c]` (the `klines` and `markPriceKlines` fields as fetched, unedited strings); per day only the union of the bar ranges the replays of `../test_crash_days.py` use | 27,372 |

| day | replay | bars kept | first bar (UTC) | last bar (UTC) | README LAST low, minute |
|---|---|---|---|---|---|
| 2020-03-12 | X-M1 | 153 | 2020-03-13 01:27 | 2020-03-13 03:59 | 3621.81, 2020-03-13 02:16 |
| 2021-05-19 | X-M2 | 250 | 2021-05-19 10:51 | 2021-05-19 15:00 | 28688.00, 2021-05-19 13:10 |
| 2025-10-10 | X-M3 | 225 | 2025-10-10 19:36 | 2025-10-10 23:20 | 101516.50, 2025-10-10 21:20 |

The lows are the BTCUSDT rows of the table in `.cache/p10-design/fixtures/fx4/README.md`; the
transform refuses a window whose lowest trade low is not that value at that minute.

## Sources (read only; sha256 of the files as read)

All in `.cache/p10-design/fixtures/fx4/` (lane P0-5, label CAPTURED: public
`GET https://fapi.binance.com/fapi/v1/klines` and `/fapi/v1/markPriceKlines`, interval 1m, no key,
sent 2026-10-15 20:33-20:37 UTC).

| file | role | sha256 |
|---|---|---|
| `fx4_2020-03-12.lean.json.gz` | the values | `234890a4a753f7b346a8c5e14ea41af66a35ad9139d89a67f69770fc562ee257` |
| `fx4_2021-05-19.lean.json.gz` | the values | `ea98b4484e605d159a8dab1e488f695e510b545da9aef73a70c7bd51fe469724` |
| `fx4_2025-10-10.lean.json.gz` | the values | `2d045d5d015cc96e3130bb79ed36687adaea0eb1e28eb3ab897b67213ff48b54` |
| `fx4_2020-03-12.rows.json.gz` | cross-check of the decode | `a189e77a412a70c78269233ddc90437886d49f0265b74001a8d49b3c10324821` |
| `fx4_2021-05-19.rows.json.gz` | cross-check of the decode | `71be44320a42745f6a23b7aeeff6b058dc6c26ad35563127cdcef44e21d0ca8e` |
| `fx4_2025-10-10.rows.json.gz` | cross-check of the decode | `5a6bf7bfedaed617a476778ebe56c1360d542ef7c0f3f38ae20b0f057b423d3f` |
| `README.md` | field order, windows, the low table | `176df15512bd3cbf6a028c6a3a21fe041f1f7a6a6c5a7ca93b63c3cd56dba9f0` |
| `manifest.json` | the LEAN hashes (equal to the three above), NOT_LISTED symbols | `17fb13f5331f31e08147ca0e52148bb7e9315bd9c593b1e5901bda5eb2cc1d26` |

## Transform

`build_crash_paths.py`, sha256 `0bb8d3ea9179436754346b0ca1267912ba01c8b7f8acf90ad501e55612466acf`:
stdlib only (`gzip`, `hashlib`, `io`, `json`, `sys`, `datetime`, `decimal`), imports nothing from
`trader` or `trader_domain`, writes only its output file. Run with CPython 3.14.6 (zlib
1.3.1.zlib-ng):

    python -I build_crash_paths.py .cache/p10-design/fixtures/fx4 tests/integration/campaigns/data/fx4_crash_paths.json.gz

Recipe, exactly:

1. For each day, read `fx4_<day>.lean.json.gz` and decode the BTCUSDT `klines` and
   `markPriceKlines` series with the fx4_codec v1 layout (`first_open_ms`, `bars`, `step_ms`;
   a `dec` column is `first` plus the cumulative deltas, written back with exactly `scale`
   digits after the point; an `int` column the same without a point; a `str` column as is).
   Trade and mark open times must be equal.
2. Keep the bars from the first bar of the table above, for the bar count of the table. Per bar
   write `[open_ms, trade o, trade h, trade l, trade c, mark o, mark h, mark l, mark c]`.
3. Refuse (exit without output) when: a kept value differs from the same open time's row of
   `fx4_<day>.rows.json.gz` (an independent check of the decode); a bar's low is above its open
   or close or its high below them (trade and mark); two open times are not 60,000 ms apart; the
   lowest trade low (earliest on a tie) is not the README value at its minute.
4. Write `{"days": {day: rows}, "fields": [...], "label": "CAPTURED", "source": "...",
   "symbol": "BTCUSDT"}` as `json.dumps(sort_keys=True, separators=(",", ":"))`, ASCII.
5. Compress with `gzip.GzipFile(filename="", mode="wb", mtime=0, compresslevel=9)`.

Two builds gave the same bytes. Output:

| | sha256 | bytes |
|---|---|---|
| uncompressed JSON | `70e105e62c26931435317fe1fc866a4174285843ff29b3306501f637605a6a94` | 80,702 |
| `fx4_crash_paths.json.gz` | `34026e1220d1b88a5575477b91e041a2416f7995fdab8ec22505d30a52e2191e` | 27,372 |

`test_crash_days.py` pins both hashes (`FIXTURE_SHA256`, `FIXTURE_JSON_SHA256`). A different
deflate implementation can give other gz bytes for the same JSON; the JSON hash is the one every
rebuild reproduces.

## Budget (L11: 3.5 MB gz for Phases 10-11)

The tracked Phase 10-11 gz fixtures use 523,190 bytes of the 3.5 MB:

| file | phase, task | bytes |
|---|---|---|
| `tests/unit/scanner/data/fx1_scan.json.gz` and `fx4_crash.json.gz` (`tests/unit/scanner/data/README.md`) | Phase 10 OP7 scanner | 490,311 |
| `tests/unit/trigger/data/gt01_btc_w1.json.gz` (`tests/unit/trigger/data/README.md`) | Phase 10 OP6 trigger | 5,507 |
| `fx4_crash_paths.json.gz` (this file) | Phase 11 OP18 | 27,372 |

The OP18 replays added after the first build (the two X-M2 long protection-first subjects) reuse
the X-M2 long window, so the file was not rebuilt and its hashes are unchanged.
