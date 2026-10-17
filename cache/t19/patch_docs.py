from pathlib import Path

ROOT = Path(".")


def patch(path: str, old: str, new: str, *, crlf: bool = False) -> None:
    p = ROOT / path
    raw = p.read_bytes().decode("utf-8")
    if crlf:
        old = old.replace("\n", "\r\n")
        new = new.replace("\n", "\r\n")
    assert raw.count(old) == 1, (path, raw.count(old), old[:80])
    p.write_bytes(raw.replace(old, new, 1).encode("utf-8"))


# ---- ARCHITECTURE.md ------------------------------------------------------------------------------
AR_R_02_C_END = "(4) The Step 1b scope tripwires were narrowed by exact, documented grants (`tests/architecture/rules/scope.py`, `PHASE_2_GRANTS`), not by widening a table.\n"
AR_R_02_D = (
    "\nAR-R-02 (d) (Phase 3 market data, read side only, 2026-10-11; placement departures, entered here so that the document and the tree agree). "
    "(1) The vocabulary and the ports of the market data layer are pure L0 modules of `src/trader_domain/` (`stream_seam.py` with the stream types, the `StreamTransport` and `StreamSession` Protocols and the control-frame encoder, `market_ports.py`, `market_models.py`, `contract_family.py`, `order_book.py`, `candles.py`, `market_quality.py`): no I/O, no clock read, so an engine can consume them without importing `trader.adapters` (AR-R-01-ENG). "
    "(2) `src/trader/marketdata/` (the hub: subscriptions, connection supervisor, local books, reconciler, candle keeper, `MarketSession`) imports `trader_domain` and itself only, never `trader.adapters`, `trader.admin`, `trader.config` or any other core package (contract AR-D-08-MD, indirect imports checked); it holds no default value: `MarketSettings` and `QualityPolicy` are filled by the composition root from the registry. "
    "(3) The Binance side is `src/trader/adapters/binance/` (`stream_names.py`, `parse_stream.py`, `market_endpoints.py`, `parse_market_rest.py`, `market_client.py`, all pure or over the existing read pipeline), the WebSocket implementation is `src/trader/adapters/base/transport/ws_transport.py`, the only module that imports `websockets` (contract AR-D-06-WS, one exact scope grant), and `src/trader/sys/marketcheck/` turns the facts of the hub into the PASS, WARN, FAIL, UNKNOWN report of Phase 2. "
    "(4) The ctl `market` group (`src/trader/admin/ctl/market*.py`) holds diagnostic clients that compose the same hub and print; the composition root `market_real_wiring.py` holds the two production stream host literals and imports the REST hosts from `real_wiring.py`. "
    "(5) The hub is a long-lived component with an idempotent async start and stop that the application supervisor owns; GO LIVE and STOP LIVE never start or stop it (user amendment of 2026-10-10, M§53, M§54). "
    "(6) The Phase 3 scope grants are three exact rows (`PHASE_3_GRANTS`): the `websockets` import and the two `wss` literals; the rule SCOPE-STREAM refuses the private side of the exchange in all of `src/` and has no grant.\n"
)
patch("docs/ARCHITECTURE.md", AR_R_02_C_END, AR_R_02_C_END + AR_R_02_D)

AR_D_06_END = "WebSocket streams are outside the seam: their close and error classes only trigger the REST resync of AR-FM-02, which re-derives state.\n"
AR_D_06_NEW = (
    AR_D_06_END
    + "\nAmendment 2026-10-11 (Phase 3, AR-P-03): the PUBLIC market streams are now inside a seam of their own, `StreamTransport` / `StreamSession` in `trader_domain.stream_seam`: a target is an allow-listed origin plus a `StreamRoute` member (`PUBLIC` or `MARKET`; there is no free path, so `/private`, the order WebSocket API and the legacy `/ws` cannot be written), the only control messages are SUBSCRIBE, UNSUBSCRIBE and LIST_SUBSCRIPTIONS (at most 4 a second, 50 names a frame), and a failure is a `StreamFault` with a phase, a class and a reason. `websockets` is imported by `ws_transport.py` alone (contract AR-D-06-WS; a bump of the library is human-approved maintenance as for `httpx2`). The sentence above stays true for the PRIVATE stream (Phase 5): it will be a second access (`StreamAccess.PRIVATE`) with its own settings, scope grant and contract case, and its close and error classes then trigger the REST resync of AR-FM-02.\n"
)
patch("docs/ARCHITECTURE.md", AR_D_06_END, AR_D_06_NEW)

AR_P_03_OLD = "| `undetected_book_desync` = 0; `soak_h` = 24 |"
AR_P_03_NEW = "| `undetected_book_desync` = 0; `soak_h` = 24 (void as a product rule since 2026-10-10: RULES-PRECEDENCE voids the soak requirements; `pu` breaks = 0 and the recorded-diff replay stay as the test of the property) |"
patch("docs/ARCHITECTURE.md", AR_P_03_OLD, AR_P_03_NEW)

# ---- research/binance.md --------------------------------------------------------------------------
BINANCE_TAIL = "| BX-CFG-01 (\"demo: set by BX-PROBE-01\"), assumption A-05, question Q2 | Void; Q2 is answered NO (RD-Q-29) |\n"
BINANCE_NEW = (
    BINANCE_TAIL
    + "\n## Amendments 2026-10-11 (Phase 3, market data: LIVE readings of 2026-10-10 and 2026-10-11, public GET and read-only streams only)\n\n"
    + "- Local order book, first event (BX-DC-19): the Futures rule is `U <= lastUpdateId <= u` OR `pu == lastUpdateId`, never the Spot form `U <= lastUpdateId + 1 <= u` (update ids are one global, non-contiguous counter: `U` equalled the previous `u` plus 1 in about 1 of 2000 events; the snapshot id equalled an event's `u` in 5 of 8 snapshots); the `pu == lastUpdateId` branch is for a quiet symbol with no covering event (LIVE: one case, LGELECTRONICSUSDT). After the join every event needs `pu` equal to the previous `u`.\n"
    + "- `GET /fapi/v1/ticker/bookTicker` and the `dapi` twin: every row carries `lastUpdateId`, the same counter as the `u` of the `bookTicker` stream (equal in every case where the stream had emitted before the REST read: 28 of 28 in one capture); the all-symbol answer keeps expired delivery contracts (zero bid) and its used-weight header is unreliable, so the budget charges its own estimate (5 without a symbol, 2 with one).\n"
    + "- `klines` weight: DOC limit below 100 costs 1, below 500 costs 2, up to 1000 costs 5, above costs 10; LIVE clean first-call readings 99 = 1, 100 = 1, 101 = 2, 500 = 2, 501 = 5, so the two tables differ at 100 and 500. The governor charges the DOC table and every Phase 3 page asks for `limit=499` (2 under both tables); `endTime = firstOpenTime - 1` pages backwards without overlap (LIVE 2026-10-11, 1m, both hosts).\n"
    + "- On every `bookTicker` stream `E` is `T` or `T` plus 1 ms (a maximum of 23 ms in 19,378 rows of the aggregate stream); for `depth` `E - T` is at least 1 ms (median a few ms, maximum 300 ms), so a lag measured from `E` leaves out the matching engine delay.\n"
)
patch("docs/research/binance.md", BINANCE_TAIL, BINANCE_NEW)

# ---- GLOSSARY.md 2.14 (LF) -------------------------------------------------------------------------
GL_MARKER = "Candle history keys (Phase 3, task T14, 2026-10-11;"
GL_LINE = (
    "Phase 3 close-out (task T19, 2026-10-11): no key was added or removed and no default changed after the lines above; the loader gained two rules between keys, `data.verify_interval_s` plus `data.verify_grace_throttled_ms`, `data.rest_rtt_fail_ms` and one second of verdict period must stay below `data.verify_max_age_s` (a proof stays usable between two proofs), and `book.verify_max_age_s` must be longer than `data.verify_interval_s` plus `data.rest_rtt_fail_ms` and one second (a quiet book is verified only by the REST proof); the defaults of 2026-10-10 satisfy both (65 s and 73 s against 180 s).\n\n"
)
patch("docs/GLOSSARY.md", GL_MARKER, GL_LINE + GL_MARKER)

# ---- MARKET_INTELLIGENCE.md (CRLF) ----------------------------------------------------------------
MI_MARKER = "Amendment 2026-10-11 (Phase 3, task T15: `trader.sys.marketcheck`, no new keys):"
MI_LINE = (
    "Amendment 2026-10-11 (Phase 3 close-out, task T19, no new keys): two rules between keys protect the REST proof of MI-Q01, `data.verify_interval_s` + `data.verify_grace_throttled_ms` + `data.rest_rtt_fail_ms` + 1 s must stay below `data.verify_max_age_s`, and `book.verify_max_age_s` must be longer than `data.verify_interval_s` + `data.rest_rtt_fail_ms` + 1 s (both hold at the defaults). A REST proof whose top does not match is a mismatch whatever the update ids; a symbol that keeps no local book is not judged on depth (`book_judged` False in its verdict), so an open gate is necessary for an entry and not sufficient. MI-F09: `depth_within` of Phase 3 measures the band from the touch of the side, not from the mid price, and a band beyond the known range of the book is reported incomplete; Phase 4 decides the reference point and amends MI-F09.\n\n"
)
patch("docs/MARKET_INTELLIGENCE.md", MI_MARKER, MI_LINE + MI_MARKER, crlf=True)
