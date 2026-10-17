# FX-3: pump-shape DSL tables (lane P0-5 draft of `tests/unit/trigger/support/streams.py`)

Label: **SYNTHETIC**. The shapes are scripted; only their sizes are anchored on captured data.

Plan reference: OP6 file list ("support/streams.py (the FX-3 DSL)"), OP13 tests ("golden pump replays on the FX-3
shapes (step, ramp, spike-and-revert inside 2 s, thin-book pump, BTC shock): the fire, skip and late decisions match
the oracle"), L10 (expected values from an independent oracle).

## Files

| file | content |
|---|---|
| `pump_shapes.py` | the tables (`SHAPES`), the deterministic expander (`expand`), two reference plans, the self-test, and `--dump` |
| `expected_decisions.json` | DRAFT goldens: the oracle's decisions per shape, with the hand-written class beside them and the decision hash |
| `calibrate_fx3.py`, `calibration.json` | statistics of the seven CAPTURED pump minutes of the sibling capture (`rest/agg2`) |

## The DSL

One segment row: `(t0_ms, t1_ms, bps0, bps1, trades_per_s, quote_usd_per_trade, taker_buy_pct, spread_bps)`. The mid
moves linearly in basis points of the base price between t0 and t1 (a jump is a short segment, a hold has
bps0 == bps1). The expander emits, in the event schema of `oracles/fraction_eval.py`: evenly spaced trades at the tick
(half-even), quantities on the step, a Bresenham taker-side pattern (no random numbers), the strict top every 100 ms
(bid rounded down, ask up, at least one tick apart), the mark every 1000 ms, timed states (`SURGE_ALARM` from scout,
`BTC_STATE` as OP7 would latch it), the guard facts, and BTCUSDT trades from the shape's BTC segments. `hot_from_ms`
models a cold symbol: before it the trigger sees no strict trade and no strict top. Receipt = E + `lag_ms`.

## Shapes and the decisions (hand-written class = oracle result, all 8 shapes x 2 plans)

| shape | what | PUMP_LONG | PUMP_REDUCE |
|---|---|---|---|
| STEP | +700 bps in 800 ms at 40 s, then holds | FIRE at 40,176 ms | FIRE at 40,176 ms |
| RAMP | +800 bps over 40 s (20 bps/s); only the 30 s branch reaches its bar | FIRE at 55,241 ms | FIRE at 55,241 ms |
| SPIKE_REVERT_2S | +300 bps in 200 ms, back by 1.5 s, symbol cold until 41.6 s | LATE (no decision) | LATE |
| SPIKE_REVERT_2S_HOT | the same spike on a hot symbol | FIRE at 40,101 ms | FIRE at 40,101 ms |
| THIN_BOOK_PUMP | STEP on a thin book, spread 8 bps, liquidity pre-check FALSE | SKIP G7_LIQUIDITY at 40,175 ms | FIRE |
| THIN_BOOK_WIDE | STEP with a 30 bps spread | NO_FIRE | NO_FIRE |
| BTC_SHOCK | BTC -250 bps over 60 s (SHOCK_DOWN from 30 s), alt STEP at 40 s | SKIP G6_BTC_SHOCK at 40,176 ms | FIRE (a reduce passes) |
| STEP_IN_WARMUP | STEP with the move at 20 s, inside the 30 s warm-up (named counter-example) | NO_FIRE | NO_FIRE |

Reference plans (DRAFT; the real FAST specs are OP12's RULE_CATALOGUE): ARM `SURGE_ALARM IS 1` (60 s window);
TRIGGER all `RETURN(LAST,1 s) GE 0 bps`, `SPREAD LE 10 bps`; any `RETURN(LAST,5 s) GE 150 bps`,
`RETURN(LAST,30 s) GE 300 bps`; authority ARMING (`lin_pump_ref`, GLOBAL, 60 min, factor 0.5). PUMP_REDUCE is the
same trigger with action REDUCE.

Calibration (CAPTURED inputs, ESTIMATE statistics, 7 events, not a sample): moves of 555-1626 bps; the largest 1 s
move per event 223-1021 bps and 5 s move 332-1663 bps; t50 from 5.4 s to 57.8 s after the window anchor; busiest
seconds 255-1255 trades and 80-365 k USD. Six of the seven windows were cut at 4,000 trades, so "given back" is a
floor. STEP follows AGTUSDT 16:50 (555 bps, 450 bps in 1 s); RAMP follows NXPCUSDT 16:45 in size (790 bps), at a
slower rate on purpose so that only the 30 s branch fires.

## Self-test (C:/Python314/python.exe -I pump_shapes.py)

Final run: **31 checks, ALL PASS** (validation of both plans against TV v1, determinism, ordering, bid < ask, the tick
peak, the cold symbol, 8 shapes x 2 plans against the oracle, and a stable decision hash per shape).
`expected_decisions.json` was produced three times in separate interpreters (random hash seeds under `-I`) with the
same sha256 (24c811e3...).

Honest record: the FIRST run had **6 FAILs** (STEP, SPIKE_REVERT_2S_HOT and THIN_BOOK_PUMP, both plans): the moves
started at 20 s, inside the 30 s warm-up of the second ANY branch, and the oracle gave no decision at all. That is
observation O-2 below, not an oracle bug. The moves were moved to 40 s and the 20 s version was kept as the named
counter-example STEP_IN_WARMUP.

## Observations for the lead

- **O-1 (cold start of RETURN on a promoted symbol).** A RETURN window needs a strict observation at E <= t - w. A
  symbol that enters the hot lane at hot_from has none until hot_from + w, so every RETURN predicate of a freshly
  promoted symbol is UNKNOWN for its window length; scan-grade prices may not fill it (TRIGGER needs STRICT data).
  The FastLane must either seed the window (for example from strict REST aggTrades or the hot kline's open) or the
  FAST rules on promoted symbols must use PRICE_CROSS on a level fixed at arming or alarm time.
- **O-2 (warm-up blocks edges).** With Kleene logic, a branch still warming up makes an ANY group UNKNOWN when its
  other branches are FALSE, and the FALSE-to-TRUE edge rule then never fires while it warms. Every fixture needs calm
  history of at least the longest window before the move, and a rule with a 30 s branch cannot fire in the first 30 s
  after (re)subscription. OP6 should pin STEP_IN_WARMUP as a golden so the behaviour is chosen, not accidental.
