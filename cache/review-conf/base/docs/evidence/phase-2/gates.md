# Phase 2 - gate list of AR-P-02 (read side), verify result

Date: 2026-10-09 (local clock 2026-10-10 00:xx). Written by the integration and verification pass of Phase 2. Tree: HEAD f1abe98 (Step 1b) plus the uncommitted Phase 2 work; no commit was made. Interpreter: `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe`, CPython 3.14.6. All commands run from `C:/Users/NSDAA/CRYPTO`.

Status words: PASSED (the condition as written was executed and held), PARTIAL, NOT_RUN (with the reason), FAILED, NOT_GIVEN (a human action).

The gates are the Phase 2 row of README section 6 and AR-P-02 (ARCHITECTURE section 9), as DECIDED on 2026-10-09 (RD-Q-53), plus the scope rules of the approval of 2026-10-09 (RD-Q-01: read side only, code only, short report).

## 1. Result at a glance

| # | Gate | Status | Evidence |
|---|---|---|---|
| G1 | `transport_contract_pass` = true (contract suite on both `HttpTransport` implementations, AR-D-06) | PASSED | `tests/contract/transport` 139 tests, each case on httpx2 and on stdlib `http.client`; loopback fault-injecting server; refused connect, drop after connect, drop mid-body, silence, reset after a full write, bad TLS, 4XX, 418, 429, 5XX, 503 (section 2). WRITE phase is covered by injected failures below the seam, not by a real socket (section 6) |
| G2 | `required_sim_contracts` = the SIM cases of AR-DEMO-02 for this phase | PARTIAL | Done: adapter contract suite on the loopback server with unknown enum values mapped to UNKNOWN; `-1021` and `-5028` handling (BX-DC-10: samples dropped, nothing signed again); both order stores or nothing (BX-DC-06, UNKNOWN on a failed query); 418 stops every host; fault phase to outcome class (EX-41). NOT done: the stream-handler cases (disconnect, silence, `listenKeyExpired`, REST resync; AR-FM-02, BX-DC-11) because stream and listenKey code is outside the Phase 2 scope the user approved; the write-side SIM cases (BX-PROBE-02, 03, 09, 10, 11, 13) belong to later phases |
| G3a | `required_live_read_probes`: BX-PROBE-14 (Ed25519 accepted on `fapi` REST) | NOT_RUN | Needs the USER's own read-only key; an agent has none and must not ask for one. The code that answers it is built and tested against the loopback fake (`exchange status` prints the answer). Per AR-P-02, NOT_RUN satisfies the key only with a named `user_approval` row that waives it |
| G3b | BX-PROBE-15 (`apiRestrictions` callable by a futures-only key) | NOT_RUN | Same reason; same waiver rule |
| G3c | BX-PROBE-12 (user-stream filter, listenKey) | NOT_RUN | No listenKey or stream code exists in Phase 2 by scope law; AR-P-02 allows NOT RUN with the reason recorded; the reason is recorded here and printed by `exchange status` |
| G4 | `stream_soak_h` = 48 (public streams of the production host) | NOT_RUN | No `websockets` or stream code is in the approved Phase 2 scope (REST read side only) and the soak takes 48 hours. Needs a decision from the user: build public-stream code in a Phase 2 follow-up, or move this key to Phase 3 (market data) |
| G5a | Deliverable `ExchangeAdapter` | PASSED | `trader.adapters.base.interface`, read-side Protocol with no write method; `ReadOnlyAdapterView` and `prove_read_only` (EXECUTION 10) |
| G5b | Deliverable `BinanceAdapter` read side | PARTIAL | Built and tested (13 GET paths, section 3). Signed answers have NEVER been seen from the real exchange: their parsers rest on binance.md and SYNTHETIC bodies. Real shapes seen only for `time`, `exchangeInfo` (924 symbols parsed, 0 skipped) and one error body |
| G5c | Deliverable `HttpTransport`, both implementations | PASSED | httpx2 (default) and stdlib on a worker thread; same TLS context, same wire rules; a real unauthenticated probe passed through both |
| G5d | Deliverable `Vault` | PASSED | In-memory fake and Windows Credential Manager (`CRED_PERSIST_LOCAL_MACHINE`, DPAPI overflow file); 52 tests on the real Credential Manager under a random `trader-test-<hex>` namespace; end-to-end key commands re-run in this pass (section 4). The hidden prompt at a real console was not exercised (section 6) |
| G5e | Deliverable graded SQLite preflight | PASSED | `exchange status` prints `SQLite 3.50.4: WARN (WAL_RESET_EXPOSURE)` from the real `Store.grade()` (RD-Q-58: stay WARN). The grade is that of the release alone: no database handle exists yet (printed as NV-STORE-HANDLES) |
| G6 | `regression_green` | PASSED | Whole suite twice: 5522 passed, 1 skipped (symlink privilege), 0 failed, with PYTHONUTF8 unset and with PYTHONUTF8=1; ruff, ruff format, mypy --strict, import-linter all clean (section 2) |
| G7 | `docs_updated` | PARTIAL | `ARCHITECTURE.md` AR-R-02 (c) records the placement departures (4 lines). Not updated: README phase table status, GLOSSARY entries for the new names, DEPLOYMENT_DESKTOP run instructions. Per the user's rule (code only, no new large documents) no other document was written |
| G8 | `user_approval` | NOT_GIVEN | It is the user's action. Nothing here is an approval |
| G9 | Scope law: nothing can place, cancel or modify an order or change a setting; no listenKey or stream code; no AI provider code | PASSED | Section 3, scans S1 to S5, plus 13 of 13 independent mutants killed (section 5) |
| G10 | No secret anywhere; agents made no authenticated call | PASSED | Section 3, scans S6 and S7; the only real-network traffic was 20 unauthenticated GETs (`public-probes.md`) |
| G11 | Network: tests talk only to localhost | PASSED | A socket guard around two full runs recorded 2,811 loopback connects and lookups and 0 attempts to any other address (section 3, S8) |
| G12 | One-way import boundaries hold; the HTTP seam is the only HTTP user | PASSED | 11 of 11 import-linter contracts kept (one added for AR-D-06); the 2 scope tripwires are green with exact grants (section 3, S3, S4) |
| G13 | Dependencies: none added; locks unchanged | PASSED | Section 7; `scripts/lock.py verify` prints `lock files: OK` |
| G14 | The user can run something real | PARTIAL | Runs now, verified here: `key generate`, `key list`, `key verify`, `key delete` (on the real Credential Manager, random namespace), `exchange ping` (real, unauthenticated, 3 GETs), `exchange status` (verified against the loopback fake only). `exchange status` against the real exchange needs the user's key and a synchronised clock (section 8) |

Counts of the 20 rows: PASSED 11, PARTIAL 4 (G2, G5b, G7, G14), NOT_RUN 4 (G3a, G3b, G3c, G4), NOT_GIVEN 1 (G8), FAILED 0.

## 2. Toolchain, from the project root

| Check | Command | Result |
|---|---|---|
| Lint | `PY -m ruff check .` | All checks passed |
| Format | `PY -m ruff format --check .` | 269 files already formatted |
| Types | `PY -m mypy --strict --cache-dir .cache/mypy-verify src tests scripts tools` | Success: no issues found in 266 source files |
| Import contracts | `.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-verify2` | Contracts: 11 kept, 0 broken (158 files, 572 dependencies) |
| Locks | `PY scripts/lock.py verify` | lock files: OK; no lock, no manifest, no dependency line of pyproject changed |
| Suite, PYTHONUTF8 unset | `PY -m pytest -p no:cacheprovider -q` | 5522 passed, 1 skipped, 0 failed, 304 s |
| Suite, PYTHONUTF8=1 | same, with `PYTHONUTF8=1` | 5522 passed, 1 skipped, 0 failed, 290 s |

The skip is `tests/unit/store/test_database_aliases.py:385` (this account may not create symbolic links), as in Step 1b. The test that the exchange-core report left skipped (`test_the_real_adapters_of_the_binance_package_are_read_only`, waiting for a `BinanceAdapter`) now runs and passes.

First full run of this pass, before any change: 5489 passed, 1 skipped, 2 failed. The two failures were the Step 1b scope tripwires (`test_step_1b_scope_law_holds_in_src`: 25 findings, `test_packages_that_a_later_phase_owns_are_empty`: 57 findings), all caused by Phase 2 code that the documents allow. A third red test that the exchange-core report mentioned (IMP-3, `winerror` in the Vault) had already been fixed by the Vault area. They were repaired by narrowing, not weakening (section 5).

Tests of Phase 2 by area (collected): transport contract 139, transport unit 382, vault 420, exchange core 1008, clock 67, Binance read adapter 687, ctl and preflight 325; together 3028 of the 5523. Architecture tests 85, boundary rule tests 350.

## 3. Scans

| Id | What was searched | How | Result |
|---|---|---|---|
| S1 | Write-capable exchange method or constant | Read `endpoints.py` (the complete table) and `HttpMethod`; grep of `src` for POST, PUT, DELETE, PATCH, order, cancel, leverage, marginType, positionSide/dual, listenKey, userDataStream, withdraw, transfer, batchOrders, countdownCancel | 13 API paths exist in `src`, all `GET`: `/fapi/v1/time`, `exchangeInfo`, `/fapi/v3/account`, `balance`, `positionRisk`, `/fapi/v1/openOrders`, `openAlgoOrders`, `accountConfig`, `symbolConfig`, `positionSide/dual`, `multiAssetsMargin`, `commissionRate`, `/sapi/v1/account/apiRestrictions`. `HttpMethod` has one member; building a request with POST, PUT, DELETE, PATCH, HEAD or `get` raises a ValidationError (run here). Both transports hard-code `"GET"`. Every other hit is a read name (`open_orders`, `withdrawal_disabled`, `symbolConfig` fields), a docstring or a Vault `delete` of the user's own stored entry |
| S2 | Network clients outside the transport package | grep for `httpx2`, `httpcore2`, `h11`, `http.client`, `socket`, `ssl`, `urllib`, `requests`, `aiohttp`, `websockets`, `open_connection`, `create_connection`, `getaddrinfo`, `urlopen`, subprocess in `src` | Only `trader/adapters/base/transport/*` imports a network or TLS library. `urllib.parse.quote` in `admin/vault/scrub.py` is string handling. `ctypes` in `store/volume.py` is Step 1b. Two URL literals in `src`: the production hosts in `admin/ctl/real_wiring.py` |
| S3 | The same rule as a test | `test_step_1b_scope_law_holds_in_src` with `PHASE_2_GRANTS` (22 grants) | Green. Also proven able to fail here: a planted `import socket` in the adapter, `import subprocess`, `def cancel_order()` and a `fapi` order URL in the transport package each fail it; a new module in the empty `trader.adapters.paper` fails `test_packages_that_a_later_phase_owns_are_empty` (5 of 5 planted breaches caught, files removed) |
| S4 | The HTTP seam as an import contract | New contract `AR-D-06-SEAM`: `trader.adapters.binance` may not import an HTTP or socket library or the two concrete transports | KEPT; broken by a planted `import ssl`, `import http.client` and `from ...transport import stdlib_transport` (3 of 3) |
| S5 | Grants cannot hide a breach | Unit tests `tests/unit/boundary/test_scope_rule.py` | A grant names one file, one rule and one exact finding text; a different file, rule or text, or a second breach in a granted file, is still a finding; a grant that matches nothing fails; no grant for SCOPE-PROC or SCOPE-DYNAMIC; SCOPE-NET grants only inside the transport package; the only SCOPE-TRADE grants are the read of working orders and a flag the exchange reports |
| S6 | Secrets in files git would track | `.cache/verify/scan_secrets.py` over 330 text files (tracked and untracked, not ignored): PEM private blocks, 64-character runs, base64 of 32 and 64 bytes, `sk-`, AKIA, `gh*_`, `xox*`, bearer, `signature=` | No secret. Every hit is a SHA-256 in a lock or an evidence file, an RFC 8032 public test vector, the published Binance documentation HMAC example (`test_signing.py`, labelled), a PEM header without a body in a test, or a test canary labelled synthetic |
| S7 | Leftovers in the user's Credential Manager | `CredEnumerate` for `trader*` | None (winerror 1168 for all three patterns) after the test runs and after the demo of section 4 |
| S8 | Tests leave localhost | Throwaway pytest plugin (`.cache/verify/netguard.py`, patches `socket.connect`, `getaddrinfo` and the Windows IOCP connect; refuses and logs any non-loopback target) around both full runs, nested runs included | unset run: 865 connect, 267 IOCP connect, 273 lookups; UTF8=1 run: 865, 267, 274; every target 127.0.0.1; 0 refused |

## 4. End-to-end runs in this shell

All outputs are kept under `.cache/verify/` (git-ignored); the relevant facts are here.

1. **Real, unauthenticated: `PY -m trader.admin.ctl exchange ping --clock-samples 1`** at 2026-10-09T21:40:58Z. Exit 1. It sent exactly 3 GETs (1 server time, 1 clock probe, 1 exchange info); the count was fixed beforehand on the loopback fake (3 requests on both transports, no key header). Observed: the exchange answered; 924 symbols, 789 TRADING; rate limits REQUEST_WEIGHT 2400 per minute; checks `PING.server_time` PASS, `PING.exchange_info` PASS, `DP-HC05` clock offset FAIL: offset -482 ms (exchange minus this PC), uncertainty +/-229 ms, state NO_TRADE (alarm 300 ms). The exit 1 is the clock check, not a defect: this PC's Windows Time service is not synchronised (known since Step 1b). Public probe budget: rows 18 to 20 of `public-probes.md`; **20 of 20 used, none left.**
2. **Loopback fake: `exchange status --symbols BTCUSDT,ETHUSDT`** through the real `ctl` app, the real `BinanceAdapter` and the real transport, on both transports: exit 0, 16 requests (8 time, then `accountConfig`, `balance`, `account`, `positionRisk`, `openOrders`, `openAlgoOrders`, `symbolConfig`, `apiRestrictions`), all GET, every Ed25519 signature and timestamp verified by the fake, report "PASSED: 11 of 11 checks passed (10 PASS, 1 WARN)". All bodies are SYNTHETIC (`tests/unit/ctl/fake_exchange.py`); its "BX-PROBE-14 ACCEPTED" and "BX-PROBE-15 CALLABLE" describe the fake, not Binance. The real entry point cannot be pointed at a fake server on purpose (the origins are constants, no option), so this run used the test world of `tests/unit/ctl/world.py`.
3. **Real entry, no key: `exchange status`** exits 4 with "no key pair labelled binance_read. Make one with: key generate binance_read"; no request is made. `key list` prints "No key pairs are stored." (reads the user's `trader-desktop` namespace; nothing is written there). A bad command exits 2 with the usage.
4. **Real Windows Credential Manager, random namespace `trader-test-<hex>`** (never `trader-desktop`): `key generate demo_key` printed the label, algorithm, creation time, SHA-256 fingerprint of the DER public key, the Vault entry name of the private key (never its value) and the PUBLIC key PEM; `key list` and `key verify` exit 0; `key delete` exit 0 after the scripted confirmation; `CredEnumerate` showed exactly `key_demo_key_meta` and `key_demo_key_private` before the delete and nothing after. The demo key pair is gone and was never used.

## 5. Changes made by this pass

| File | Change | Why |
|---|---|---|
| `tests/architecture/rules/scope.py` | Added `Grant`, `PHASE_2_GRANTS` (22 exact grants with document id and reason), `PHASE_2_PACKAGES`, `apply_grants`, `unused_grants`, `names_phase(source, n)` (`names_phase_one` kept as a wrapper). The scanner `scan_scope_law` is unchanged | The module's own docstring requires the owning phase to narrow the tables in the same change. Narrowest form: file + rule + exact text |
| `tests/architecture/test_tripwires.py` | The scope test applies the grants; new tests: every grant is used (no stale grant), grants name an existing file and AR-P-02, nothing that trades is granted, Phase 2 packages exist and name Phase 2 in their docstring; `STEP_1B_PACKAGES` kept, `CODE_PACKAGES` added. Test names of Step 1b kept (its report cites one) | Same |
| `tests/unit/boundary/test_scope_rule.py` | 23 tests for the grant mechanism (76 to 99; section 3, S5) | The new tables must be able to fail |
| `pyproject.toml` | Contract `AR-D-06-SEAM` (section 3, S4); marker `windows_credman` added to the `markers` list | AR-D-06 states it; the vault agent asked for the marker |
| `tests/architecture/rules/contracts.py` | The same contract with its violating fixture; `HTTP_LIBRARIES`, `TRANSPORT_IMPLEMENTATIONS` | The contract test requires a fixture per contract |
| `tests/unit/vault/conftest.py` | Removed its local marker registration (now in pyproject) | One place |
| `docs/ARCHITECTURE.md` | AR-R-02 (c): placement departures of Phase 2 | The code and AR-D-06 disagreed on where the seam lives |
| `docs/evidence/phase-2/public-probes.md` | Rows 18 to 20, budget line, verify findings | Record of the last three public GETs |
| `docs/evidence/phase-2/gates.md` | This file | Requested |

No source file under `src/` was changed. No test, lint rule or contract was weakened: the scanner and every earlier table are as they were; the only loosening of a check is the 22 listed exact grants, each with its document id. Independent mutation spot-check on a COPY of the tree (13 mutants, `.cache/verify/mutate_verify.py`): all 13 killed. They were: POST added to `HttpMethod`; `Secret.__str__` showing the value; httpx2 following redirects; `open_orders` skipping the algo store; timestamp before `recvWindow` in the signed payload; an order path added to the endpoint table; the origin allow-list bypassed; the output masker made an identity; the signing timestamp not lowered by the uncertainty; a failed check exiting 0; a withdrawal flag the exchange did not report counted as off; 418 no longer "stop everything"; a 418 not banning the second host. The agents' own mutation checks (about 20, 46, 38, 105 and 55 mutants) were not re-run.

## 6. NOT_RUN, UNPROVEN and limits

* **No signed request has ever reached the real exchange.** Whether `fapi` REST accepts the Ed25519 signature (BX-PROBE-14 / SC-RV-04), whether a futures-only key may call `apiRestrictions` (BX-PROBE-15), the real shapes of `account`, `balance`, `positionRisk`, `openOrders`, `openAlgoOrders`, `accountConfig`, `symbolConfig`, `positionSide/dual`, `multiAssetsMargin`, `commissionRate`, and whether Binance accepts the PEM public key the Vault prints (error -4057 is the sign of a refusal): all unproven until the user's own run. `/fapi/v1/openAlgoOrders` being a plain JSON array, the `commissionRate` keys and the `assets[]` keys are RV in binance.md.
* The hidden prompt (`key set-id`, `secret set`) was not exercised at a real console from here (no interactive console in this session); tests use a scripted console, a not-a-terminal refusal in a real subprocess and a patched `getpass` fallback.
* The WRITE phase of a transport fault cannot be provoked on real sockets with a header-only GET; it is covered by faults injected below the seam. Connect timeout and DNS failure have hand-built mapping rows only, because tests may not leave localhost. The class of an httpx2 `RemoteProtocolError` depends on library wording; a bump of httpx2 must re-run the suite.
* Python 3.13 compatibility is by rule (ruff `target-version = py313`, mypy `python_version = 3.13`), never executed: only 3.14.6 is installed with the project's dependencies.
* The 300 ms clock alarm and the estimator numbers other than 300 ms and 1000 ms are engineering defaults, not calibrated. Two measurements on this PC (-402 ms and -482 ms) both exceed the alarm.
* Per-request connections (no pooling) cost about 0.37 s per request from this PC; adequacy at REST rates is AR-RV-06, unmeasured.
* No scheduled clock re-measurement exists: the owner (Sys, a later phase) must call `server_time_offset()` every `time.resync_interval_s` and after resume.
* Configuration keys (`rate.ip_weight_fraction`, `exec.recv_window_ms`, `exec.http.write_timeout_ms`, `time.*`, `exchange.rest_base`) are not registered yet; the settings objects take the values from the caller and the production hosts are constants in `real_wiring.py`.
* Still deferred in `tests/architecture/rules/contracts.py` (`NOT_YET_ENFORCED`): the AR-D-01 layers contract (no layer map in the documents) and whether an engine may import the `ExchangeAdapter` Protocol (AR-R-01-ENG still forbids all of `trader.adapters`). Both are Phase 5 questions now that the first inter-package imports exist.
* Not built, by scope: any write, listenKey or stream, COIN-M reads, `apiTradingStatus`, leverage brackets, fee rates, `get_order`, fills, the PermissionSnapshot baseline (EX-75, EX-76), RSA signing (the RD-Q-28 fallback; `SigningKey` is a protocol, so it is a small addition if BX-PROBE-14 fails), HMAC keys.
* The live lock (RD-Q-03) is unchanged and untouched: nothing in this tree can send an order.

## 7. Dependencies (needs_dependencies of the four areas)

Four areas (transport, Vault, exchange core, Binance read adapter) asked for none. The ctl area asked for one `pyproject.toml` change, a console script `trader-ctl = "trader.admin.ctl.entry:main"`. **Rejected, with reasons:** it is not a dependency and needs no wheel, but (1) `python -m trader.admin.ctl` already runs the same `main`, so nothing is unreachable without it; (2) it would create a user-visible command name while package, distribution and product names are placeholders until Phase 20 (Q-AR-04), and it would have to be kept or broken when Phase 5 replaces this entry with the satellite `trader_ctl`; (3) it needs a re-install of the project into the user's venv to take effect. The new packages import only `pydantic`, `cryptography`, `httpx2`, `pywin32` and the standard library, all already in the `core` lock (the IMP-3 process-boundary test maps every import to a locked distribution and passes). No lock, manifest or pin changed, so no clean-venv hash-pinned install check was needed or run. The release-age policy was not exercised.

## 8. What the user does next (all steps are yours; an agent has no key)

1. Synchronise the Windows clock (for example start the Windows Time service and run a resync). Until then `exchange ping` and `exchange status` report the clock check as FAIL and exit 1. Nothing was changed on this PC.
2. `PY -m trader.admin.ctl key generate binance_read` (prints the PUBLIC key only; the private key stays in the Credential Manager).
3. In Binance API Management create a self-generated (Ed25519) API key with that public key, "Enable Reading" only. Then `PY -m trader.admin.ctl key set-id binance_read` and type the API key id at the hidden prompt.
4. `PY -m trader.admin.ctl exchange status --symbols BTCUSDT,ETHUSDT` (about 115 of 2400 weight per minute; run it by hand). Its "PROBE ANSWERS" block is the answer to BX-PROBE-14 and BX-PROBE-15; record it, or name a waiver in a `user_approval` row.
5. Decide G4 (the 48-hour public-stream soak) and approve or reject Phase 2 (`user_approval`).

## 9. Repeat

```text
PY -m ruff check . ; PY -m ruff format --check .
PY -m mypy --strict --cache-dir .cache/mypy-verify src tests scripts tools
.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-verify2
PY scripts/lock.py verify
PY -m pytest -p no:cacheprovider -q            (once with PYTHONUTF8 unset, once with PYTHONUTF8=1)
```
