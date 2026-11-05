# Phase 2 report - exchange connectivity, read side

NOTE: the Write tool refused to create docs/evidence/phase-2/report.md ("Subagents should return findings as text, not write report files"). I used no other route, so the file does NOT exist. This is the full text.

Date 2026-10-10. Tree: HEAD f1abe98 plus the uncommitted Phase 2 work (no commit). Fingerprint of 350 files (SHA-256 over path and content, .cache excluded) `3d8f27e0e32cc7d2`, identical before the first and after the last command. Every number below was produced in this pass. This pass sent no request to any non-local address.

## 0. Verdict
**Phase 2 is NOT complete.** No gate FAILED and no critical review item is open (review: 0 critical, 3 major, 17 minor). It cannot close because: (1) no signed request has ever reached Binance, so BX-PROBE-14 and BX-PROBE-15 have no recorded answer and no named waiver; only you can run them (section 5); (2) the 48 h stream soak (G4) was not run and needs your decision; (3) user_approval is not given. The read-side code is built and tested.

## 1. Built (about 13,000 lines of source, 23,000 of tests)
- HttpTransport (`adapters/base/transport`): GET-only seam, httpx2 plus stdlib fallback, one TLS policy, one response-head gate, scrubber, rate-limit header parser, Ed25519 (and RSA) signing.
- ExchangeAdapter (`adapters/base`): read-only Protocol, `ReadOnlyAdapterView`.
- BinanceAdapter read side (`adapters/binance`): 13 GET endpoints (time, exchange info, account, balance, positions, open orders in BOTH stores normal and algo, account and symbol config, position and asset mode, commission rate, API-key restrictions), weight budget, error classes, tolerant parsers.
- Domain (`trader_domain`): exchange models, outcome classes, clock-offset estimator.
- Vault (`admin/vault`): in-memory and Windows Credential Manager back ends, key pairs, secrets, output masker, hidden prompt, console gate.
- ctl and preflight (`admin/ctl`, `sys/preflight`): `key`, `secret`, `exchange ping`, `exchange status`; 14 checks; probe answers. Exit codes: 0 pass, 1 fail, 2 usage, 3 not verified, 4 could not run.
- Config: five keys registered (recv window, two weight fractions, clock alarm, resync interval).

## 2. Verification, run fresh
| Check | Result |
|---|---|
| ruff check; ruff format --check | clean; 279 files formatted |
| mypy --strict src tests scripts tools | no issues, 276 files |
| import-linter | 11 contracts kept, 0 broken |
| scripts/lock.py verify | OK; no lock, manifest or dependency line changed |
| pytest, PYTHONUTF8 unset | 6222 passed, 1 skipped (no symlink privilege), 0 failed |
| pytest, PYTHONUTF8=1 | 6222 passed, 1 skipped, 0 failed |
| Real Credential Manager | 52 tests ran (RUN_REQUIRE_CREDMAN=1 makes a skip a failure); `cmdkey /list` shows no trader entry afterwards |
| Network guard (unset run) | 1,897 connect and lookup events, all 127.0.0.1, 0 refused |

Phase 2 areas hold 3,710 of 6,223 tests (transport contract 256, transport 543, vault 579, exchange core 1008, Binance read 755, clock 94, ctl and preflight 475). Honest note: my first unset run had 1 failure (`tests/unit/scaffold/test_layout.py`), caused by a stray `.import_linter_cache/` that another agent's `lint-imports` run left in the project root, not by product code. I moved it to `.cache/reporter/stray/` and re-ran both modes: clean.

Scans. Write-capable code: `src` holds no POST/PUT/DELETE/PATCH, no order, leverage, listenKey, userDataStream, withdraw or transfer path, no place/cancel/modify function; all 13 endpoints are GET and both transports hard-code GET. I planted 11 breaches in memory into the src-wide scope scanner: it caught 6 (imports, trade-named functions, an order URL) but MISSED a bare "POST" and the leverage, listenKey and withdraw paths (5). Those are covered by the Binance-package scan (`tests/unit/binance_read/test_scope_law.py`), the single-method `HttpMethod` and my grep, not by a standing src-wide test. Follow-up: widen that tripwire. Secrets: 317 pattern hits in 341 files, all explained (SHA-256 hashes, RFC 8032 and Binance-documentation test vectors, header-only PEM lines, two 64-character canaries labelled synthetic); no PEM private-key body; no hit in `src/`.

## 3. Gates (AR-P-02, RD-Q-53)
| Gate | Status | Reason |
|---|---|---|
| G1 transport_contract_pass | PARTIAL | Passes on both implementations. Write phase, connect timeout, DNS failure not run on real sockets; 4 parser-level differences between the implementations remain, pinned |
| G2 required_sim_contracts | PARTIAL | Adapter suite, -1021/-5028, both order stores, 418 done; stream cases not built (out of scope) |
| G3a BX-PROBE-14, G3b BX-PROBE-15 | NOT_RUN | Need your key; NOT_RUN passes only with a named user_approval waiver |
| G3c BX-PROBE-12 | NOT_RUN | No listenKey code by scope law; reason printed by `exchange status` |
| G4 stream_soak_h = 48 | NOT_RUN | No stream code in scope; your decision (follow-up or Phase 3) |
| G5 deliverables | PARTIAL | Adapter interface, transport, SQLite grade PASSED. Signed-answer parsers never seen against the real exchange (documents and SYNTHETIC bodies only); hidden prompt never run at a real console |
| G6 regression_green | PASSED | Section 2, both encodings |
| G7 docs_updated | PARTIAL | Only AR-R-02 (c); README table, GLOSSARY, run instructions not (code only) |
| G8 user_approval | NOT_RUN | Not given; yours |
| G9 scope law | PASSED | Scans; scope tripwire green; scanner limit above |
| G10 no secret, no agent authenticated call | PASSED | Scans; none made |
| G11 tests on localhost only | PASSED | Network guard |
| G12 import boundaries | PASSED | 11 of 11, including AR-D-06 |
| G13 dependencies | PASSED | None added, locks unchanged |
| G14 you can run something real | PARTIAL | Section 5; `status` seen only on the loopback fake (SYNTHETIC). On the real entry without a console it exits 4 and sends nothing (run here) |

## 4. Review (20 findings, all accepted)
The relayed counts do not name the 3 major ones. All 20 are fixed in the verified tree except part 1 of F1; I did not repeat the fix agents' mutation checks.
- Command line: `exchange status`, `key delete`, `secret delete` refuse a pipe (Windows reports NUL as a terminal, so the console is also asked; a guard against accidents, not a security boundary); masker ignores values under 8 bytes; private key read only to sign or verify.
- Exchange answers: hostile numbers and headers cannot escape the client as exceptions; 418/429 print Retry-After and "do not run before <time>"; `openAlgoOrders` is read before `openOrders` (an order is seen twice, never zero times); lag, skipped symbols and unknown values reach a READ NOTES section.
- Honest verdicts: an unverified item is UNKNOWN (exit 3); a read key with the Futures permission on is a FAIL.
- Transport: one head gate for both implementations (17 of 46 hostile cases differed before, 4 now); RSA fallback (not reachable from ctl). Clock: blind zone closed (|offset| + uncertainty at or over 300 ms blocks entries). Tests: 10 mutation survivors killed.

## 5. Deviations and what is NOT done
- Open: F1 part 1 (shrink the clock uncertainty by timing only the request; a transport change). After the clock is synchronised, DP-HC05 may still read UNKNOWN on this PC (inference, not measured). [Amended 2026-10-10: the connection set-up is out of every sample now (clock probes share one kept connection after a warm-up; live: round trip 341 to 294 ms, uncertainty +/-171 to +/-147 ms). Still open: the sample is timed around the whole adapter call, not at the wire (under 1 ms on loopback); what limits the bound is the 291 ms distance to the exchange.]
- Needs your word: I read "offset above the alarm" (BX-CFG-03) as |offset| + uncertainty, so at the default 300 ms DEGRADED is unreachable; G4; whether to commit. [Amended 2026-10-10: the default alarm is 500 ms now, so DEGRADED is reachable; every 300 ms alarm figure in this file is the old default (BX-CFG-03).]
- Contracts changed on purpose: `exchange status` cannot exit 0 in Phase 2 (COIN-M flat, apiTradingStatus, leverage cap are UNKNOWN; `--max-leverage N` clears the last) [Amended 2026-10-10: apiTradingStatus is read and judged now (`BX-DC-13.api_trading_status`); only COIN-M flat and the leverage cap stay UNKNOWN] [Amended 2026-10-10: the COIN-M side is read and judged now (`BX-DC-13.coinm_flat`, two signed reads on the COIN-M host); only the leverage cap stays UNKNOWN, so `--max-leverage N` can give exit 0]; `key set-id` no longer needs the private entry.
- Edited outside the new files: pyproject.toml (one pytest marker, one import-linter contract, no dependency), Step 1b keys.py, deferred.py, defaults export and its evidence table, clock.py (+663 lines), tests/architecture (22 exact scope grants), ARCHITECTURE.md AR-R-02 (c), readme-answers.md. A `trader-ctl` console script was requested and rejected.
- Evidence: all 20 public probes used; rows 10 and 18-20 of public-probes.md are weak (seconds missing, status inferred). gates.md predates the fixes and is stale (5522 tests, 266 mypy files, status exit 0 with 11 checks, "RSA not built"); this report replaces those numbers. I did not edit it.
- Not built, by scope: orders and any write, listenKey, streams, COIN-M trading (the COIN-M READ is built 2026-10-10), apiTradingStatus (built 2026-10-10, read side), fees, get_order, fills, PermissionSnapshot, HMAC keys, scheduled clock re-measurement.
- Not run: Python 3.13 (only 3.14.6 installed); the real exchange with a key; the hidden prompt at a real console; the reviewer's 12,643-mutation fuzz.

## 6. What you run now (PowerShell, your own window; an agent has no key and never asks for one)
```powershell
cd C:\Users\NSDAA\CRYPTO
$PY = "C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"

# 0. Clock first (Administrator PowerShell). This PC read 400-480 ms behind Binance; 300 ms or more is a FAIL.
Start-Service w32time; w32tm /resync; w32tm /query /status

# 1. Make the key pair. The private half stays in Windows Credential Manager and is never shown.
& $PY -m trader.admin.ctl key generate binance_read
& $PY -m trader.admin.ctl key public binance_read | clip     # PUBLIC key to the clipboard; do not save with ">"

# 2. Binance > API Management > Create API > self-generated (Ed25519). Paste the public key.
#    Tick "Enable Reading" ONLY: no Futures, no spot/margin trading, no withdrawals, no transfers.
#    No IP list is needed to read (BX-SEC-04); one is optional, but a changed home IP then gives -2015.
#    Binance shows an API key id. Type it at the hidden prompt (twice, nothing is echoed):
& $PY -m trader.admin.ctl key set-id binance_read
& $PY -m trader.admin.ctl key list          # expect STATUS OK, API KEY ID set

# 3. Public ping: no key, nothing signed, about 12 GETs (11 before the live book read, 10 until 2026-10-10: the clock round now starts with a warm-up).
& $PY -m trader.admin.ctl exchange ping

# 4. Authenticated read-only status: about 132 of 2400 weight (125 plus the public listing check, 7; apiTradingStatus adds 10), once, by hand, in a normal window (it refuses pipes, exit 4).
& $PY -m trader.admin.ctl exchange status --symbols BTCUSDT,ETHUSDT
```
- Good `ping`: PING.server_time PASS, PING.exchange_info PASS (about 924 symbols), DP-HC05 PASS, exit 0. FAIL means the clock is still off; UNKNOWN is possible (section 5).
- Good `status` (the best Phase 2 can give): no [FAIL]; exit code 3 with exactly two UNKNOWN (coinm_flat, leverage_cap; add `--max-leverage N` to judge the last; api_trading_status is a PASS since 2026-10-10) [Amended 2026-10-10: coinm_flat is read and judged now, so exactly ONE UNKNOWN (leverage_cap) when the COIN-M side is flat, and BX-PROBE-23 reports whether the COIN-M host accepted your key; if it refuses the key, coinm_flat is the second UNKNOWN] [Amended 2026-10-22, Phase 4 R13: leverage_cap is judged without a flag now, against the limit set's caps (an OPEN position above the cap of its family is a FAIL; a flat symbol's leverage is information), so a clean account gives exit 0; `--max-leverage N` still replaces the caps]; SQLite WARN (WAL_RESET_EXPOSURE) is expected; PROBE ANSWERS shows BX-PROBE-14 ACCEPTED, BX-PROBE-15 CALLABLE, BX-PROBE-12 NOT_RUN. On the SYNTHETIC fake this reads 12 PASS, 1 WARN, 2 UNKNOWN (the listing check BX-FLT-01.listing_live and api_trading_status are among the PASS). It prints no key id or secret but does show balances and positions, so paste it only if you are comfortable.
- Bad results: -2015 (wrong id, IP, or a permission Binance wants for futures reads), -1022, -2014 or -4057 (key or signature refused) are the real answer to BX-PROBE-14 and 15: keep the report and do NOT tick any trading box to make it work (whether Binance needs the Futures permission even for reads is unproven). -1021 or -5028: fix the clock. HTTP 418 or 429: the report prints the time before which you must run nothing again.

<!-- Written by the main assistant from the phase reporter's returned text. -->

## 7. Close-out of 2026-10-10 (read side only; supersedes the stale lines of sections 5 and 6)
**Built, in this order:** (A) clock alarm default 300 -> 500 ms; (B) clock probes on one warm connection (new opt-in `HttpSession`, GET-only, one origin, no retry; the warm-up is never a sample); (C) `PING.exchange_info` is judged by a cross-check of the listing against the live `bookTicker` (the body field `exchangeInfo.serverTime` is a frozen stamp, 24 h behind on 2026-10-10 although the content is current; it is only an observation now, and a book older than 60 s or empty gives UNKNOWN); (D) `BX-DC-13.margin_type` is information (the ISOLATED requirement is void); (E) `apiTradingStatus` read and a real verdict; (F) COIN-M read side (`BX-DC-13.coinm_flat`, probe BX-PROBE-23; two signed GETs on dapi, 45 weight, shared pool); (G) key-model polish (new check `BX-DC-14.other_trading_permissions`, futures OFF under FULL_TRADING is a WARN).
**Gates:** ruff, format, mypy --strict (294 files), import-linter (11 kept), lock verify all clean; full suite 7498 tests, 7497 passed + 1 skipped (symlink privilege), with PYTHONUTF8 unset and =1. Independent reviews (scope law, verdicts, clock) found no critical defect; 258 mutants, 226 killed, every survivor that protects a verdict or a bound was fixed or killed by a stronger test. Keyless `exchange ping` on the user's PC: 3 of 3 PASS, clock OK at about -90 ms +/-149 ms.
**Honest corrections:** the first argument for 500 ms ("300 can never be reached on a 291 ms link") was wrong: at 300 the state is OK only for |offset| < about 150 ms, at 500 for |offset| < about 250 ms (DEGRADED up to about 350, NO_TRADE above). 500 is kept as margin (Binance rejects only timestamps more than 1000 ms AHEAD, and signing is offset-corrected); the choice can be revisited with data. The PC clock is not disciplined: successive offsets were +317 ms (02:39 UTC), +42 (05:30), -17 (06:05), -92 (07:17), about 90 ms per hour, with Windows Time syncing only every few hours; all four NTP servers tried (windows, cloudflare, google, pool) agreed the PC was 100 ms ahead at 07:20 UTC. This does not stop Phase 2; before real orders (Phase 5) the program must keep its own corrected clock and treat a raw offset as information (the alarm should then judge uncertainty and steps, not the raw offset).
**Not verified until the user runs `exchange status`:** the real answer shape of apiTradingStatus (UNKNOWN with a reason if it differs), whether the key may read COIN-M (BX-PROBE-23 prints ACCEPTED, REFUSED with the code, or NOT_RUN), the meaning of the apiRestrictions flags. `leverage_cap` stays UNKNOWN until Phase 4 (exit code 3 is therefore the best result; do not pass an arbitrary --max-leverage). [Amended 2026-10-22, Phase 4 R13: `exchange status` judges the open positions against the limit set's leverage caps now, so exit 0 is reachable without the flag.]
**Open minor findings (not fixed, none critical):** duplicate JSON keys: the last wins (parsing.py); an empty COIN-M positionRisk passes as flat; gather reads USD-M positions before orders (COIN-M reads orders first); a wholesale listing mismatch is only a WARN; strict parsing of unused apiTradingStatus value fields can turn a lock into UNKNOWN (exit 3, not 1); `entry.main` builds the vault outside the guard (a traceback would exit 1, not 4); `other_trading_permissions` is a PASS when both flags are unsent; the wall/monotonic allowance (20 ms) is not added to the uncertainty; the best sample ignores age; a repeated server stamp inside one round is not flagged; time.offset_alarm_ms has no upper bound; redirects on an `HttpSession` and the TLS `pending()` path have no live test; stale wording in `httpx2_transport.py` lines 12-14 and `signing.py` line 33; `posture.py` still pins `margin_type = ISOLATED` (void, unused).

### 7.1 The user's real `exchange status` of 2026-10-10 07:49 UTC (after the close-out)
Exit code 3: 17 checks, 10 PASS, 6 WARN, 1 UNKNOWN, 0 FAIL. Clock OK (-122 ms +/-148 ms). Account: one-way, single-asset, canTrade yes, balance 0, no position, no working order in either store. COIN-M: 30 position rows, none with a quantity, no working order; BX-PROBE-23 ACCEPTED (the key may read COIN-M). apiTradingStatus: no indicator (PASS, first real answer). Listing cross-check PASS (791 live book rows). margin_type CROSSED on BTCUSDT and ETHUSDT is information. The only UNKNOWN is `leverage_cap` (no hard cap until Phase 4), as expected. WARNs: the four permission checks and the key-model check, plus the SQLite grade (3.50.4). NEW FACT: the key also has `enableVanillaOptions` true and `enableFixApiTrade` true, which no decision of the user names; they are a WARN "to be seen and decided". `ipRestrict` false, withdrawals / internal transfer / portfolio margin off.
