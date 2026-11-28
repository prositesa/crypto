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

Not decided yet (design needed before code): keep the execution timestamp next to the element timestamp (a new
column; the 4,444 written files hold equal stamps by construction), and an order rule for the unsorted eras
(the unit stop at page[-1] >= end and the per-timestamp uid uniqueness both assume sorted pages).
