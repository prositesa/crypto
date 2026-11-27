# Two whole Bybit trading-archive files: measured facts (2026-11-27 12:44 UTC)

This closes the two Bybit properties left unmeasured in the venues verify (finding 3), for the descending
era only.

## How the files were fetched

- **Access:** laptop, keyless public GET, User-Agent `history-check/1.0`, no cookies or credentials.
- **Requests:** 2 in total, 1.2 s apart (2026-11-27 12:44:04 and 12:44:05 UTC per the Date headers).
- **Script:** `../bybit-tools/fetch_whole.py`. Response headers are in `requests.json`, with Set-Cookie
  dropped.
- **Analysis:** `../bybit-tools/analyse_whole.py`, output in `../bybit-tools/analyse.out.json`.
- **venues.py check:** `../bybit-tools/run_pure_check.py`, with negative controls in
  `../bybit-tools/control_check.py`.

## Answers

Both files: status 200, `server: AmazonS3`, served through CloudFront (`x-cache: RefreshHit from
cloudfront`, POP JED50-P6). `content-type: text/csv`, gzip body, no Content-Encoding, no Accept-Ranges.
The answers also carried `connection: close`. That header is most likely caused by the client: urllib
sends `Connection: close` itself, so it says nothing about the server.

| | XTZUSDT 2020-12-15 | BTCUSDT 2021-06-15 |
|---|---|---|
| URL | public.bybit.com/trading/XTZUSDT/XTZUSDT2020-12-15.csv.gz | public.bybit.com/trading/BTCUSDT/BTCUSDT2021-06-15.csv.gz |
| Content-Length = body bytes | 217,390 = 217,390 | 9,858,717 = 9,858,717 |
| ETag | `"3e674d8c2b8ac74294a94bf1558ca851"` (single part) | `"deddffe6931015ce83585ecd4457b1c5-2"` (multipart) |
| MD5 of the whole file | 3e674d8c2b8ac74294a94bf1558ca851 | f35e3cb82ac90b9daf4b42b0172cd718 |
| MD5 equals a single-part ETag | **YES** | n/a (multipart; the MD5 differs, as expected) |
| Multipart ETag recomputed with 8 MiB parts | n/a (1 part) | **deddffe6931015ce83585ecd4457b1c5-2: equal** (parts of 8,388,608 + 1,470,109 B) |
| Last-Modified | Wed, 16 Dec 2020 01:45:18 GMT (D+1) | Wed, 16 Jun 2021 01:45:58 GMT (D+1) |
| gzip | 1 member, FNAME `XTZUSDT2020-12-15.csv`, mtime 2020-12-16T01:45:07Z, decodes whole, CRC ok | 1 member, FNAME `BTCUSDT2021-06-15.csv`, mtime 2021-06-16T01:45:43Z, decodes whole, CRC ok |
| Decompressed | 641,397 B, ASCII, no CR, no BOM | 29,354,060 B, ASCII, no CR, no BOM |
| Header | B1 (10 columns) | B1 (10 columns) |
| Data lines | 5,664; every line has 10 columns | 243,669; every line has 10 columns |
| Line ends | LF; the file ends with one LF; no blank line anywhere | LF; the file ends with one LF; no blank line anywhere |
| Row order (whole file) | non-increasing (descending) over every row | non-increasing (descending) over every row |
| Timestamp form (every row) | `\d{10}\.\d{1,4}`; fraction digits 1/2/3/4: 9/76/465/5114; no integer-only row | `\d{10}\.\d{1,4}`; fraction digits 1/2/3/4: 225/2264/22160/219020; no integer-only row |
| Sides | Buy 2,283, Sell 3,381 (nothing else) | Buy 120,875, Sell 122,794 (nothing else) |

First and last data lines:

- **XTZUSDT 2020-12-15**
  - First: `1608076708.5925,XTZUSDT,Buy,0.1,2.234,PlusTick,7a41ae74-5c85-570e-8d01-8703e3b3ca48,22340000.0,0.1,0.2234`
    (2020-12-15T23:58:28.5925Z)
  - Last: `1607990405.4374,XTZUSDT,Buy,1.2,2.226,MinusTick,1c10a16f-ac71-5ae5-b4db-13a64749d878,267119999.99999997,1.2,2.6712`
    (2020-12-15T00:00:05.4374Z)
- **BTCUSDT 2021-06-15**
  - First: `1623801599.6006,BTCUSDT,Buy,0.03,40140.5,ZeroMinusTick,60088904-df42-5244-b99e-e06256aa632e,120421499999.99998,0.03,1204.215`
    (2021-06-15T23:59:59.6006Z)
  - Last: `1623715201.0913,BTCUSDT,Buy,0.046,40494.5,MinusTick,c8eb9f6e-c96b-53a1-bed9-0391a9804499,186274700000.0,0.046,1862.747`
    (2021-06-15T00:00:01.0913Z)

Every row of both files lies inside its UTC day.

## venues.py's Bybit verification on these files (worktree head d10430506a)

venues.py cannot be imported on Windows: it imports `fcntl` at the top. So the exact source of the pure
definitions was taken by AST and run in a throwaway `python -I` process. Those definitions are the
Bybit format constants, DataError/Refused/HttpStatus, LineScan, scan_lines, file_chunks, bybit_era,
bybit_line, bybit_trades_check, md5_wanted and checked_transfer. No other module code ran, and the only
I/O was reading the two files.

| function | XTZUSDT 2020-12-15 | BTCUSDT 2021-06-15 |
|---|---|---|
| md5_wanted(headers) | ("3e674d8c...a851", "etag") | ("", "none") |
| checked_transfer(status 200, need_length=True) | (217390, 3e674d8c...a851, "etag"): accepted | (9858717, f35e3cb8...d718, "none"): accepted |
| bybit_trades_check(day) | {header B1, rows 5664, first_ts 1608076708.5925, last_ts 1607990405.4374}: accepted | {header B1, rows 243669, first_ts 1623801599.6006, last_ts 1623715201.0913}: accepted |

Negative controls with the same extracted check:
- The XTZUSDT file checked as a 2023-06-15 day (ascending era) is Refused with "rows not in the era's
  order".
- The same file with one data line cut short by a column is Refused with "a data line without 10
  columns".

## What is still not measured

- The whole-file last-line form of the integer-seconds era (2021-12-07..2022-12-20) and of the fraction
  era after 2022-12-21, B2 files included.
- Whether single-part ETags of recent files (2023 onwards) are still the MD5. Both whole single-part
  samples so far are from 2020: 2020-03-25 in bybit-research.md, and 2020-12-15 here.
- Whether symbols other than BTCUSDT switch era on the same days (2021-12-07 and 2022-12-21).

# Two more whole files: the integer era and the RPI era (2026-11-27 14:17 UTC, round 3)

This closes Bybit finding 1: one whole file of the integer-seconds era (2021-12-07..2022-12-20)
and one of the current era with the RPI column (from 2025-04-03), both XTZUSDT.

## How the files were fetched

- **Access:** laptop, keyless public GET, User-Agent `history-check/1.0`, no cookies or credentials.
- **Requests:** 2 in total, 1.2 s apart (Date headers 2026-11-27 14:17:09 and 14:17:10 UTC).
- **Script:** `../bybit-tools/fetch_whole2.py`. Response headers are in `requests2.json`, with
  Set-Cookie dropped.
- **Analysis:** `../bybit-tools/analyse_whole2.py`, output in `../bybit-tools/analyse2.out.json`.
- **venues.py check:** `../bybit-tools/run_pure_check2.py` (all four whole files plus four era
  controls), output in `../bybit-tools/pure_check2.head45d8.json` (worktree head 45d8aa04fd) and
  `../bybit-tools/pure_check2.new.json` (the round-3 working tree; identical results).

## Answers

Both files: status 200, `server: AmazonS3`, CloudFront (`x-cache: RefreshHit from cloudfront`, POP
JED50-P6), `content-type: text/csv`, gzip body, no Content-Encoding, no Accept-Ranges.

| | XTZUSDT 2022-06-15 | XTZUSDT 2025-06-15 |
|---|---|---|
| URL | public.bybit.com/trading/XTZUSDT/XTZUSDT2022-06-15.csv.gz | public.bybit.com/trading/XTZUSDT/XTZUSDT2025-06-15.csv.gz |
| Content-Length = body bytes | 1,008,504 = 1,008,504 | 620,700 = 620,700 |
| ETag | `"08ceb073976b7e21460a5b3228cf5a37"` (single part) | `"17155e447bfd3ab44fded093007cb36e"` (single part) |
| MD5 of the whole file | 08ceb073976b7e21460a5b3228cf5a37 | 17155e447bfd3ab44fded093007cb36e |
| MD5 equals the single-part ETag | **YES** | **YES** (so recent single-part ETags are still the MD5) |
| Last-Modified | Thu, 16 Jun 2022 01:03:14 GMT (D+1) | Mon, 16 Jun 2025 01:08:29 GMT (D+1) |
| gzip | 1 member, FNAME `XTZUSDT2022-06-15.csv`, mtime 1655337576 (= the last row's second), decodes whole, CRC ok | 1 member, FNAME `XTZUSDT2025-06-15.csv`, mtime 1750031955 (= the last row's second), decodes whole, CRC ok |
| Decompressed | 2,895,875 B, ASCII, no CR, no BOM | 1,896,498 B, ASCII, no CR, no BOM |
| Header | B1 (10 columns) | B2 (11 columns, `...,foreignNotional,RPI`) |
| Data lines | 25,078; every line has 10 columns | 15,444; every line has 11 columns; RPI is `0` on every row |
| Line ends | LF; the file ends with one LF; no blank line anywhere | same |
| Row order (whole file) | non-decreasing (ascending) over every row; 16,284 equal neighbours | non-decreasing (ascending) over every row; 8,012 equal neighbours |
| Timestamp form (every row) | `\d{10}` on all 25,078 rows (integer seconds only, no fraction) | `\d{10}(\.\d{1,4})?`; fraction digits 0/1/2/3/4: 8/14/141/1,515/13,766 (8 integer-only rows) |
| Sides | Sell 12,271, Buy 12,807 (nothing else) | Buy 8,253, Sell 7,191 (nothing else) |
| Every row inside its UTC day | yes (00:00:07 .. 23:59:36) | yes (00:00:05.3996 .. 23:59:15.6684) |

First and last data lines:

- **XTZUSDT 2022-06-15**
  - First: `1655251207,XTZUSDT,Sell,1,1.446,ZeroMinusTick,3d1ba02a-360b-51c5-9b2a-3414937c5e6e,1.446e+08,1,1.446`
    (2022-06-15T00:00:07Z)
  - Last: `1655337576,XTZUSDT,Buy,69,1.528,PlusTick,0296121d-e35f-5d3f-9572-93ebe00c6c32,1.05432e+10,69,105.432`
    (2022-06-15T23:59:36Z)
- **XTZUSDT 2025-06-15**
  - First: `1749945605.3996,XTZUSDT,Buy,52.1,0.5590,MinusTick,ff582028-9fee-5836-a636-372d97b5d9bb,2.9123900000000005e+09,52.1,29.123900000000003,0`
    (2025-06-15T00:00:05.3996Z)
  - Last: `1750031955.6684,XTZUSDT,Buy,9.9,0.5604,ZeroPlusTick,74895cdd-7489-532d-9513-2e9c3c319759,5.547960000000001e+08,9.9,5.547960000000001,0`
    (2025-06-15T23:59:15.6684Z)

## venues.py's Bybit verification on all four whole files

venues.py itself cannot be imported on Windows (top-level `import fcntl`, line 166; its other
module-level statements build constants, a Clock and dataset descriptions and write nothing). So,
as in round 2, the exact source of the pure definitions (the Bybit format constants,
DataError/Refused/HttpStatus, LineScan, scan_lines, file_chunks, bybit_era, bybit_line,
bybit_trades_check, md5_wanted, checked_transfer) was taken by AST and run alone in a throwaway
`python -I` process. No other module code ran; the only I/O was reading the four files.

| file | md5_wanted | checked_transfer(200, need_length=True) | bybit_trades_check(day) |
|---|---|---|---|
| XTZUSDT 2020-12-15 | ETag (etag) | accepted, 217,390 B | B1, 5,664 rows, 1608076708.5925 .. 1607990405.4374 |
| BTCUSDT 2021-06-15 | none (multipart) | accepted, 9,858,717 B | B1, 243,669 rows, 1623801599.6006 .. 1623715201.0913 |
| XTZUSDT 2022-06-15 | ETag (etag) | accepted, 1,008,504 B | B1, 25,078 rows, 1655251207 .. 1655337576 |
| XTZUSDT 2025-06-15 | ETag (etag) | accepted, 620,700 B | B2, 15,444 rows, 1749945605.3996 .. 1750031955.6684 |

All four are accepted exactly as the router would check them, so the check needs no change.

Negative controls with the same extracted check (each must be refused):
- XTZUSDT 2022-06-15 checked as 2021-06-15 (descending era): Refused, "rows not in the era's order".
- XTZUSDT 2025-06-15 checked as 2022-06-15 (integer era): Refused, the first line is not of the
  measured form for its day (fraction seconds).
- XTZUSDT 2025-06-15 checked as 2021-06-15: Refused, "rows not in the era's order".
- XTZUSDT 2020-12-15 checked as 2022-06-15: Refused, fraction seconds in the integer era.

The first two and last two lines of all four files are now pinned in the venues tests
(`test_bybit_check_accepts_the_lines_of_the_files_measured_whole_in_every_era`).

## What is still not measured

- Whether symbols other than BTCUSDT switch era on the same days (2021-12-07 and 2022-12-21);
  XTZUSDT agrees at yearly resolution (Bybit nit 6, unchanged).
