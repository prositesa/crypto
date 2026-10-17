# Phase 3 report: public market data, four Binance futures families (read side only)

<!-- Written by the lead from the text returned by the T19 engineer (agents may not write report files). Counts and commands are theirs; the hardening round and the live runs follow in section 7. -->

PHASE 3 REPORT, 2026-10-11.

0. VERDICT. Phase 3 (public market data for the four Binance futures families, read side only) is built and the gate is green: 15,602 tests passed, 0 failed, 1 skipped, with PYTHONUTF8 unset and with PYTHONUTF8=1. It is NOT proven against the live exchange. That needs the user-run commands of section 2, and the list of section 4 stays UNVERIFIED until then.

1. WHAT WAS BUILT (line counts include docstrings).
- L0 `trader_domain`, 7,466 lines: `stream_seam` (stream types, the `StreamTransport` and `StreamSession` Protocols, control-frame encoder and limiter), `market_ports`, `market_models`, `contract_family`, `order_book` (Futures sync rule U<=L<=u or pu==L; `fault()` as second line of defence), `candles`, `market_quality` (ten data states, policy, hysteresis, REST-proof QUIET).
- Transport, 928 lines: `stream_model`, `stream_policy`, `ws_logger`, `ws_transport.py`, the only module that imports `websockets` (contract AR-D-06-WS, one exact scope grant). One reader per session; in-flight connects are cancelled by aclose; frames are capped at 1 MiB (ceiling 8 MiB); the library logger is pinned to INFO.
- Binance, 2,497 lines: `stream_names`, `parse_stream`, `market_endpoints`, `parse_market_rest`, `market_client` (same budget objects as the Phase 2 read client).
- Hub `trader.marketdata`, 13,580 lines, imports L0 only (contract AR-D-08-MD). It has an idempotent async start and stop owned by a future application supervisor; GO LIVE and STOP LIVE never start or stop it (user amendment of 2026-10-10).
- `trader.sys.marketcheck`, 2,938 lines: the PASS/WARN/FAIL/UNKNOWN report.
- `ctl market` group, 4,587 lines: universe, check, watch, book, candles, bootstrap; all thin diagnostic clients.
- Configuration: 57 Phase 3 keys (36 data.*, 18 hub/stream/book, 3 intel.history.*), each read by a module outside the configuration package (new grep-based test). T19 added one rule between keys: book.verify_max_age_s must exceed data.verify_interval_s + data.rest_rtt_fail_ms + 1 s. With the existing rule (interval + throttled grace + rtt limit + 1 s below data.verify_max_age_s), the defaults give 65 s and 95 s against 180 s (95 s since the hardening fixes of 2026-10-15 raised data.verify_grace_throttled_ms from 8000 to 30000).
- Tests: about 69,000 lines in the new and modified test files; 3 exact Phase 3 scope grants (PHASE_3_GRANTS); 13 import contracts.
- Documents, one-line amendments only: ARCHITECTURE.md AR-R-02 (d), AR-D-06, AR-P-03 (soak_h void); GLOSSARY.md 2.14 (every registered name, the changed defaults, the T19 close-out line); MARKET_INTELLIGENCE.md (CRLF kept); research/binance.md (Futures first-event rule and the pu == L branch, bookTicker lastUpdateId, klines weight tables, E versus T on bookTicker; the plan's Appendix C amendment is recorded here because the plan file is outside the task's file list).

2. COMMANDS AND EXPECTED OUTCOMES.
Gate (from C:\Users\NSDAA\CRYPTO):
- .venv\Scripts\python.exe -m ruff check . -> All checks passed
- -m ruff format --check . -> 521 files already formatted
- -m mypy --strict src tests scripts tools -> Success, 514 files
- .venv\Scripts\lint-imports --cache-dir .cache/import-linter-<label> -> 13 kept, 0 broken
- .venv\Scripts\python.exe scripts\lock.py verify -> lock files: OK
- .venv\Scripts\python.exe -m pytest -q -> 15602 passed, 1 skipped, about 25 minutes on a loaded machine
- Warning: `python -m trader.config.export` takes an OUTPUT PATH as its first argument, so `--help` creates a file named `--help`.

User-run commands (NOT run by the engineers; run from C:\Users\NSDAA\CRYPTO):
- `.venv\Scripts\python.exe -m trader.admin.ctl market universe` -> 5 GET requests, weight 13, no WebSocket; prints the per-family counts and the MD.listing.* checks.
- `... market check` (add `--seconds 90 --symbols BTCUSDT,XAUUSDT,BTCUSD_PERP` for a smaller set) -> prints the plan first (the default set of six symbols is about 106 requests, weight 324), then the clock, the four links, the per-symbol states and every check.
- `... market watch --seconds 900 --interval-s 10` -> a block of lines every 10 s, then the verdict; the first Ctrl+C ends the window and still prints the verdict.
- `... market book BTCUSDT --seconds 30 --levels 5` and `... market book BTCUSD_PERP --seconds 30 --host fstream` -> how the book joined (rule matched), touch, bands, pu chain, bookTicker cross-check.
- `... market candles BTCUSDT --tf 1h --limit 100 --verify` -> closed bars by REST (the forming bar is left out and said so); with --verify the 1m stream is compared with REST.
- `... market bootstrap` (add `--run --scope watch`) -> the history plan; with --run it executes into memory and checks one series.
- Exit codes: 0 PASS or WARN; 1 a check FAILED; 2 usage; 3 something UNKNOWN (a down network is UNKNOWN, never PASS); 4 could not run.
- A good result: exit 0 (or 3 on a weekend with only closed-session UNKNOWNs explained); every route under 1 s last-frame age; QUIET only with a REST proof; no STALE/GAP/DESYNC/CROSSED/INVALID/DISCONNECTED; every watched book synced with zero pu breaks; latency p95 under about 400 ms on this link; REST weight under 1 percent of the pool; the five Chinese-named symbols print without a crash.

3. MUTATION TABLE OF T19 (30 of 30 killed, run twice, the second time by the continuation engineer). Mutations of tasks T1 to T18 are in those tasks' own handoffs and are not repeated; the 30 lines are in the `mutations` array of the structured output.

4. UNVERIFIED (nothing here was checked against the live exchange by the engineers).
(a) The whole user-run command set of section 2 against the real fstream, dstream, fapi and dapi hosts with the real CA chain and permessage-deflate negotiation; everything was tested on loopback and fakes.
(b) Candle timeframes other than 1m and 1h live (W8): the governor charges the DOC klines weight table and every page asks limit=499, which is 2 under both the DOC and the LIVE tables; they differ at limit 100 and 500.
(c) The 23 h connection rotation runs only on ManualClock; there was no multi-hour soak (the soak requirement is void as a product rule, AR-P-03); the server's 3-minute ping period and its 24 h cut are unobserved.
(d) A ping flood can stall the event loop for seconds (review F6). It is an accepted limit of a peer already authenticated by TLS and is documented in ws_transport.py. The loop-lag monitor is meant to report it as a feed fault, but this was not measured against a real flood.
(e) Weekend and TradFi session behaviour, weekday and volatile-hour rates (all LIVE figures are a quiet Saturday baseline), and delivery-contract rows beyond the captured ones.
(f) Premium-index klines are not read in Phase 3 (documented W4).
(g) The real console Ctrl+C with open sockets during `market watch` (the user tries it once).
(h) The pairing of a dstream COIN-M stream with fstream (`market book BTCUSD_PERP --host fstream`).

5. WHAT LATER PHASES NEED.
- The application supervisor must own MarketHub start and stop (idempotent async); GO LIVE and STOP LIVE must not call them.
- Phase 4 must decide the MI-F09 reference point (depth_within measures the band from the touch of the side, not the mid, and reports a band beyond the known range as incomplete).
- Phase 4 must read SymbolVerdict.book_judged (an open gate is necessary and not sufficient for an entry; about 800 symbols have no required local book).
- Phase 4 must decide whether TradFi entries are blocked while their session is NO_TRADING, and whether to ask for new NTC codes. Any new Phase 4 key must keep the two cadence rules between keys true.
- The Phase 5 private stream needs a second StreamAccess.PRIVATE with its own settings, scope grant and contract case; SCOPE-STREAM refuses the private side everywhere until then, with no grant.
- Phase 12 and 13 need to_record(), MarketEventSink, and deep history from data.binance.vision (a download: needs the user's permission).
- Phase 17 consumes HubHealth, GlobalVerdict, SymbolVerdict. Phase 19 calls invalidate_all and owns NTC.CLOCK_SKEW.

6. MINOR FINDINGS OF THE CHUNK A AND B REVIEWS. Closed with a test or a documented decision, except the consciously deferred ones:
- request-id reuse refusal in the session (the hub issues unique ids from one counter per connection, tested);
- a maximum number of levels per book side (O(n) insertion noted, no change needed for Phase 3 books);
- the MI-F09 reference amendment (Phase 4);
- per-family REST round-trip judgement (the global RTT couples all families on purpose, fail closed; RestRttWindow.forget exists);
- the hold rule MD-54, which needs a continuous raw FAIL (documented in VerdictHysteresis);
- the lane word RECON of the shared time row (documented in the market table docstring).
