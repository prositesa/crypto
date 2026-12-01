# Trigger goldens and fixtures (Phase 10 task OP6, lane E)

Plan: `.cache/p10-design/PLAN.md` section 6.6 (tests G-T01..G-T09, T-SEQ-05..11), L10 (goldens come
from an independent oracle, never from product output) and L11 (fixtures trimmed and gzipped, with
their source; CAPTURED or SYNTHETIC; tests never read `.cache`).

## `gt01_btc_w1.json.gz` (CAPTURED, 5,507 bytes)

TRIMMED, unedited copies of lane P0-5's FX-1 (`.cache/p10-design/fixtures/fx1/`), itself cut from the
sibling market-data capture of 2026-10-15 on the user's PC (public Binance endpoints, no key,
nothing signed):

- `kline_rows`: the 74 BTCUSDT one-minute kline rows of window W1 from the look-back start
  (17:40 UTC) through the 18:53 bar, as `GET /fapi/v1/klines` returned them (fetched 19:07-19:22
  UTC; FX-1 `fx1_k40.json.gz`);
- `closed_kline`: the one closed `btcusdt@kline_1m` frame of the 20 s WebSocket window (E
  18:54:00.124, the 18:53 bar; `wss://fstream.binance.com/market/stream`, FX-1
  `fx1_u20_f_market.jsonl.gz`);
- `trades`: all 112 `btcusdt@aggTrade` frames of that window (18:53:47-18:54:07 UTC) as
  `[E, T, p, q, rt]`, `rt` being the local receive time of the capture (the PC clock, not corrected;
  no decision of G-T01 depends on it).

Built by `.cache/claude-85437152/ope6/build_gt01.py` (gzip mtime 0; two builds gave the same sha256
`5cb4a27c56746c4cb427a68cfb2e6bac25b9e0ef8acf2537c4121ddd41df5a36`).

## `kind_table_lane_e.json` and `kind_table_op6r1.json` (previous kind tables, test data)

The rows of `plan_vocab.KIND_RULES` as `test_plan_vocab._kind_table()` renders them (one row per
kind, 17 columns), each file the table of an earlier pin, kept so that a re-pin of
`KIND_TABLE_SHA256` cannot absorb an unintended row (PLAN amendment LR-10 item 8 (a)). Each file's
own digest (compact JSON, `separators=(",", ":")`) is pinned beside it in `test_plan_vocab.py`.

- `kind_table_lane_e.json`: lane E's table (PR24, digest `53a73559...`). Against it the current
  table differs in exactly C6, S5 and V6.
- `kind_table_op6r1.json`: OP6-R part 1's table (V6 GE only and never in an INVALIDATION; digest
  `d3719796...`), written from `src/trader_domain/plan_vocab.py` at the lane head `8ec06a86a`.
  Against it the current table (OP6-R part 2a, LR-2) differs in exactly C6's refs and S5's tf, ref
  and refs.

## `goldens.json` (expected decisions of the oracle only)

Written by `tests/unit/trigger/support/goldens.py`, which runs ONLY `tests/unit/trigger/oracles/
fraction_eval.py` (the typed copy of lane P0-5's Fraction re-evaluator). A test rebuilds it and
compares it byte for byte. It holds:

- `fx3`: the eight FX-3 pump shapes (SYNTHETIC; tables from `.cache/p10-design/fixtures/fx3/
  pump_shapes.py`, in `tests/unit/trigger/support/streams.py`) with the two reference plans, their
  `pln_` ids, every decision row, its time from the shape's epoch and the decision hash;
- `gt09`: the calm window (SYNTHETIC, the oracle self-test's seeded walk: 20,000 trades of 10
  symbols, 50 cross plans): 43 decisions, 23 fires, and the hash;
- `gt01`: the two G-T01 plans on the captured stream above: VR_GE fires at the pre-close cross
  (-12,372 ms from the bar close), VR_LE at the first cross after it (+1,567 ms).

Rebuilt on 2026-10-23 after the review of OP6 lane E (round 2): the oracle's readings R-1 (the edge
at the start of a judged stretch), R-2 (a gap before the first evaluation), R-6 (the ARM read at
every event), R-7 (reduces past G1, G2, G5; the fire margin as the key `plans.fire_margin_ms`,
500) and the closed state vocabularies changed. Every FX-3, G-T09 and G-T01 decision stayed the
same; only the `pln_` ids changed, because the plan record no longer carries `fire_margin_ms`.

OP6-R part 2b (PLAN amendment LR-5: a cross side does not age; LR-7 item 4 (a): V7 read between
BPS and FRACTION) is expected to leave the file unchanged, by reading the streams (the byte-for-byte
test decides it on Linux): no FX-3 reference plan holds a PRICE_CROSS and no shape publishes a
fact; G-T09's plans are evaluated only at trades of their own symbol (the cross's own stream is 0
ms old there) and at the GLOBAL guards at its start (no side known yet), and no plan's side at
activation is older than 5 s (the seeded walk trades only the five odd-numbered symbols, at most
147 ms apart); G-T01's two trades before the activation are 168 ms and less old at it, its
largest gap between trades is 1,391 ms and the 18:53 bar close comes inside that cadence.
