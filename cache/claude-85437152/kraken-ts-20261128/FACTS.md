# Kraken executions history: two pinned properties that do not hold (measured 2026-11-28, laptop, keyless GETs, 1 a second)

Router symptom (venues.log 18:38:48 UTC): 62 kraken/trades/PF_*-trades-2026-10.csv.gz refused "element and execution
timestamps differ", then "10 fresh failures or refusals in a row ... the stage stops for 6 h". Written so far: 4425 day
files of 2026-11 and 19 months of 2026-10 (symbols before PF_COMP); no month before 2026-10 was walked yet.

1. element timestamp != execution timestamp (venues.kraken_execution refuses). The pin came from history-measure
   SUMMARY 3: 3,000 rows of 2026-11-25 only.
   - PF_COMPUSD 2026-10 whole month (measure.py): 18,086 rows, 33 differ, element - execution = +1 ms, all between
     2026-10-01 15:28 and 2026-10-06 03:41.
   - PF_ETHFIUSD 2026-10 whole month: 22,327 rows, 11 differ, +1 ms, 2026-10-01 13:00 .. 2026-10-06 03:57.
   - PF_XBTUSD 2026-09 first 40,000 rows: 489 differ, +1 .. +28 ms.
   - sample.py (3 pages = 3,000 rows each, PF_XBTUSD): 2022-04 0, 2023-06 0, 2024-06 0, 2025-06 8 (+1), 2026-03 36
     (+1..+2), 2026-10-03 132 (+1..+4), 2026-10-06 11 (+1), 2026-10-07 0, 2026-11-02 0. Always element >= execution.
2. Page order is not by timestamp in some eras (TradeOrder requires non-decreasing timestamps). order.py, PF_XBTUSD
   from 2023-06-01: 12 backward steps in 3,000 rows, inside pages, 65 .. 1,614 ms back. The other sampled points
   were sorted. The continuation token is base64 "<ms>/<number>": the sort key is presumably that number (NOT measured).

3. Month-by-month survey (survey.py, PF_XBTUSD, first 3 pages = 3,000 rows of every month 2022-03..2026-11,
   survey-xbt.jsonl): backward steps in 2022-06..2023-10, 2024-02, 2024-03, 2024-05, 2025-01 (largest 3,021 ms in
   2023-08); element > execution timestamp on some rows of every month 2025-03..2026-10 (largest 107 ms, 2026-01),
   element never earlier; no execution uid repeated in any month.
4. Paging consistency (consistency.py, consistency-2023-06.out): PF_XBTUSD 2023-06-01 00:00-03:00 UTC walked exactly
   like venues.kraken_executions ascending (3 pages), descending, and as four sub-windows: the same 2,691 executions
   each way, 0 repeated, 0 outside the window by element or execution timestamp, the same 12 backward steps (largest
   1,614 ms) in every walk. The venue's order is fixed, just not by timestamp.
5. Whole months (fullmonth.py, fullmonth-xbt.jsonl), depth below the highest element timestamp seen so far (what a
   reorder buffer must cover): 2023-08 314,167 rows, 4,449 below, max 30,205 ms, 6 at a page boundary; 2023-05
   579,369 rows, 5,992 below, max 6,877 ms; 2022-10 188,084 rows, 2,130 below, max 4,492 ms. 0 repeats, 0 outside.

Decided and implemented on branch claude/kraken-trades-ts-20261129 (commit e40a0d8bfb): a new last column
execution_timestamp_ms (files of the previous header read with it filled from timestamp_ms), and TradeWriter
holding rows until the highest timestamp seen is KRAKEN_TRADES_REORDER_MS = 10 min (20 x the largest measured
30.2 s) past them; a row below one already written stays a refusal of the unit.
