# Independent saved-ledger review — source 99d986

READ-ONLY local review by `venues_review`; no router execution, source edit or repeated producer test. Reviewed `diagnostics/full-new-process-ledger.json` (13:44:14 UTC) and `diagnostics/exact-after-split.json` (13:44:09 UTC), anchored to `split-work/runtime/after-split.json` (13:32:36 UTC), all on 2026-10-19. Local Python assertions passed for the checks below.

Both receipts are complete within their declared byte/validation scope. Every full scan starts at byte zero and reaches its frozen EOF; bytes read, final offset and stat endpoint agree. All five files retain the same inode and are not truncated, with no partial final row, missing timestamp or selected-row parse error. Total scanned: 208,640,131 bytes / 1,266,143 lines. The exact and full receipts agree on their anchored byte fingerprints, symbol witnesses and index ownership. Each process PID agrees with the anchor and remains alive with the same `/proc` start ticks as of receipt collection; timestamp-based row attribution explicitly uses the approximate process-start threshold.

| Worker | PID | Current-process lag rows | Maximum loop p99 ms | Retained p99 >20 ms |
| --- | ---: | ---: | ---: | ---: |
| Binance | 12395 | 75 | 26.707 | 10 |
| Bybit | 12409 | 75 | 3.261 | 0 |
| OKX | 12416 | 75 | 8.190 | 0 |
| Kraken BTC/ETH | 12423 | 76 | 8.142 | 0 |
| Kraken other | 12431 | 75 | 5.376 | 0 |

Every retained current-process lag row has nonzero frames. Recomputing exceptions directly from these rows matches the ledger exactly: all ten Binance failures are unflagged `20 < p99 <= 50`; none may be excused by deployment/replay overlap. No current-process window exceeds 50 ms, so the Lab's separate >50-ms flag rule does not turn these ten failures into acceptable windows. Earlier-process exceptions remain historical context, not mixed into the new-process verdict.

All five saved log ranges are complete. New-process 600-second traffic lines at 13:41 UTC show nonzero top rows: Binance 68,409; Bybit 62,988; OKX 66,548; Kraken BTC/ETH 9,331 and other 11 products 38,470. This establishes the observed nonzero traffic window for all four venues, while the longer live acceptance requirement remains pending.

Compared independently to the literal set BTC, ETH, ZEC, SOL, XRP, NEAR, HYPE, DOGE, STRK, LINK, BNB, TAO, ADA: Binance/Bybit have all 13 `*USDT` products; OKX has all 13 `*-USDT-SWAP`; Kraken has exactly BTC/ETH (`PF_XBTUSD`, `PF_ETHUSD`) plus the disjoint other 11 PF products. All symbol witnesses follow their process-start threshold. PF_USDTUSD appears only under BTC/ETH with its correct worker metadata; no unexpected current-process index or selected-row worker mismatch was reported. The saved anchor includes scoped start gaps for Kraken's 2 books + FX and the other 11 books. Current-process anchored gaps have ordered wall-time bounds and `to == rt_ns // 1e6`; Binance's three reconnect gaps are preserved. The full ledger collects all current-process lag rows but gap evidence is limited to the saved anchor range.

Source alignment is exact in both receipts: `xv_tops.py` SHA256 `99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a`; start helper `10c11650d449c2c45570f05c20aa7766dd6ada3d33fbd0ab317e98024e4cf12a`; restart helper `22ac23259f3775fbe209c556aeeee58bd922402068c717f2009f3ecdbce267ee`.

PLAN 6.4/RC-KR4 semantics remain correct in that source: venue-native bid/ask/size strings are stored without FX conversion (Kraken JSON numbers are stringified; OKX sizes remain contracts); receive `rt_ns` is `time.time_ns()` from shared CLOCK_REALTIME, taken immediately after receive. Exchange timestamps remain separate. Loop lag uses monotonic `perf_counter`, not exchange/network age; gap dates and UTC day partitioning use wall time. Pending conflated rows retain their own receive timestamp. The ledger's `rt_ns` values are epoch wall times consistent with the process/window dates. These receipts preserve coverage metadata, not raw bid/ask values, so price-value equality is supported by source review rather than independently revalidated for every tape row.

Scope limits: `complete` establishes the declared byte-range/lag scan, not exhaustive JSON/schema validation. The collector parses every candidate lag, anchored gap and current-process index, and book rows only until coverage; subsequent book rows receive timestamp checks. Worker ownership is checked on those parsed rows, with production `WorkerSink` enforcing the live partition. `saved_range_sha256` hashes the anchored last <=4 MiB, not the entire day file. This approximately 12.5-minute ledger does not establish the required clean first 24 hours or overall RC-KR4 acceptance. Binance remains RED on the ten retained failures.

Receipt SHA256: full `720101501ca9df0a7bc79f2a324e4eefe16445d7b17ff8866fe7793673f6d604`; exact `2a07becdb4ff370ccef6a7fc497d4df97d116ec9069d158b18d28324ac428151`; anchor `b4139f9e34a35204137454609650e2bed0768b6c6bc05480fdfc082a5d1c57d9`.
