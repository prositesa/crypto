# Independent native router replay review — 2026-10-19

Original run run-0001 remains RED: exit 1, complete=true, no parse errors. The saved OKX failure is an identified harness auditing defect, not evidence of a production book-data drop. No result or receipt was changed, and no router call was made by this reviewer during the benchmark.

## Independently checked actual results

Every process ran on Linux aarch64 for the full 120 s, processed the complete required count through production decode/handler, wrote all 13 expected symbols, kept the terminal lag sample, and had one connection with no task/decode/handler error, unexpected gap or missing symbol. Every timing/CPU figure below is within the unchanged <=120.05 s, <=0.7 core and <=20 ms bounds.

| Venue | Frames | Real seconds | CPU cores | Worst p99 ms | Recorded result |
|---|---:|---:|---:|---:|---|
| binance | 360000 / 360000 | 120.001049 | 0.233498 | 1.365669 | PASS |
| bybit | 360000 / 360000 | 120.000888 | 0.268415 | 1.478855 | PASS |
| okx | 360000 / 360000 | 120.000331 | 0.238916 | 1.390869 | RED (audit control classification) |
| kraken | 720000 / 720000 | 120.000500 | 0.401498 | 1.790079 | PASS |

Binance/Bybit/Kraken have no problems and zero semantic errors. OKX has exactly 3094 semantic errors and its sole problem is "a captured frame was dropped or rejected"; the receipt therefore correctly preserves overall scoped_pipeline_pass=false and exit=1.

## Exact OKX root cause and correction

The genuine 1515-frame OKX cycle begins with 13 successful event=subscribe acknowledgements, each carrying arg.channel=bbo-tbt/instId and no data field. Production OkxFeed correctly publishes no top for these controls. The original harness expected_symbol incorrectly classified each as book data and then demanded a sink.top call. At 360000 frames, 237 complete cycles plus a 945-frame prefix contain all 13 controls 238 times: 13 * 238 = 3094. This independently reproduces the exact saved semantic count without dismissing any data-frame failure.

The historical plain candidate was preserved byte-for-byte with a verification receipt under harness-history/plain-original before editing. Only harness-work/xv_replay.py and its focused test changed. The narrow fix exempts only bbo-tbt event=subscribe with an absent data field. Ordinary data frames with missing/empty data remain semantic failures. Three new controls use the real captured acknowledgements and production path: positive ack+data processing must pass; dropping later real data after one genuine top row must fail; missing and empty data frames must fail. Actual main/--selftest was also rechecked. Four relevant pinned offline Linux checks PASS in 2.618 s (exit 0); exact argv, hashes and output are in okx-audit-fix-focused.json/.log. No broad suite was rerun.

Corrected shadow hashes: xv_replay.py ee83c797690151d12e5d0bfaada9bce883c9b9d80fa4447e679de35e7fffd9be; test_xv_replay.py a676d36aa0d36bb5532e1f747de716a1a6aba8ee5efc751587204ee0b7d1bd8a. The genuine frame SHA remains 00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f. Root may stage the corrected harness through the normal manifest and rerun ONLY the affected OKX 120 s measurement; the original four-venue run is retained as-is.

## Required product fix from PLAN LA-KR7

PLAN.md:986 requires both (a) the router replay at 6000 Kraken / 3000 other frames/s for 120 s with loop p99 <=20 ms and CPU <=0.7 core, and (b) first-24-hour live lag rows <=20 ms outside flagged bursts. It explicitly mandates splitting Kraken into BTC+ETH and the other 11 if either fails, before starting U-KR-23's 60-day evidence clock.

The retained first-ten-minute live proof has Binance 43.499 ms and Kraken 20.541 ms p99. Both exceed 20 ms and remain below the plan's >50 ms p99 flag threshold; no flagged-burst exemption was established. These are unflagged live failures. The good scoped Binance/Kraken replay cannot cancel them, and the OKX audit correction cannot change this conclusion. Required next fix: implement and independently test the mandated Kraken split, preserving all 13 symbols and exactly one PF_USDTUSD index; retain and diagnose Binance live latency too. Distinct worker locks/logs/files/maintenance/summary ownership and legacy overlap prevention are necessary. Every worker-wide gap source must preserve correct symbol/index scope, and downstream readers must union legacy history with both new worker paths. Group performance must be measured under concurrent original aggregate load, reporting per-worker CPU/p99 and aggregate CPU; no symbols or original thresholds may be dropped.

Full RC-KR4 acceptance remains INCOMPLETE even after a corrected OKX scoped pass: in-memory transport excludes live websocket/network work, temporary output does not prove production storage latency, the quiet capture's message/depth mix is limited, and the live requirement remains failed/incomplete. Preserve all observations and collect the required subsequent live verification after the reviewed split; do not start the accepted 60-day evidence clock yet.

## Original immutable receipt fingerprints

| Saved original file | SHA256 |
|---|---|
| binance.json | d1a5e20b103106d86a24411a09871d80a8a80f9f7b91cf513dbeab3bab168fcf |
| bybit.json | ce2ea6ea152e9258f242247b455e7285557dc28073ca84f9d5c7830945d2732c |
| okx.json | e0413257a689748c3ac487e494a28d245d010dee36e2f17f085e59bc47eb553b |
| kraken.json | 9ced0bb6748bc971091c650b2f0ab5dd64cb39fe63f5437d608cdedcdf682d33 |
| receipt.json | d955178ca8205ab7efb951ce7d81ddfe8d54f6c7b2c5170c5e72ed4ed772ff2e |
