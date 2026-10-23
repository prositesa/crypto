# Lane D verification index: P10 and P12 design plans (2026-10-23)

Plans: P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md.
Method: every line containing UNVERIFIED (grep, including the appended amendments; none of the amendments contains one) and
every row of each plan's section 10 table was reduced to distinct facts. Each fact was researched on official sources
(Binance developer docs and change log, Binance support FAQ and Academy, MikroTik product and help pages, RFC 8446, the
Federal Reserve FOMC calendar, the official binance/binance-public-data README); quotes are at most 25 words per source.
No login, no key, no account, router or file-download action. One secondary press article is cited and labelled as such (F16).
F01-F44 are the UNVERIFIED facts; I1-I3 are related findings on lines not tagged UNVERIFIED.

Verdict counts (after the review corrections of 2026-10-23): CONTRADICTED 2 (I1 is CONTRADICTED for P12 only; for P10 it is VERIFIED / resolved), NOT WEB-VERIFIABLE 26, STILL UNVERIFIED 8, UPDATE 1, VERIFIED 10.
Before the review: STILL UNVERIFIED 6, VERIFIED 12 (F18 and F30 moved from VERIFIED to STILL UNVERIFIED).

| ID | Fact | Verdict | Plan line(s) | File |
|---|---|---|---|---|
| F01 | Router CPU factor against the laptop (planning 6-10x) | NOT WEB-VERIFIABLE (needs the router benchmark; already measured in P10 AMENDMENT 1, which settles it) | P10 PLAN:283, 659, 2293, 2415; P12 PLAN:1499 (per-core speed part) | [F01-router-cpu-factor-against-the-laptop-planning-6-10x.md](F01-router-cpu-factor-against-the-laptop-planning-6-10x.md) |
| F02 | Core loop lag under the stream plan; strict mark-array decode time on the router | NOT WEB-VERIFIABLE (needs M0 / OP13 perf and the router probe) | P10 PLAN:2416 | [F02-core-loop-lag-under-the-stream-plan-strict-mark-array-decode.md](F02-core-loop-lag-under-the-stream-plan-strict-mark-array-decode.md) |
| F03 | Arming lookup + trigger + RiskGate below 1 ms p99 on the router; RiskGate.evaluate 1-6 ms per fire | NOT WEB-VERIFIABLE (needs OP13 perf on amd64 and `ctl bench trigger` on the router) | P10 PLAN:2305, 2417 | [F03-arming-lookup-trigger-riskgate-below-1-ms-p99-on-the-router.md](F03-arming-lookup-trigger-riskgate-below-1-ms-p99-on-the-router.md) |
| F04 | Core memory baseline (B12) and router memory for lab work | NOT WEB-VERIFIABLE (needs the brain plan's B12 measurement and the P3 benchmark kit on the router) | P10 PLAN:2317; P12 PLAN:1499 (memory part) | [F04-core-memory-baseline-b12-and-router-memory-for-lab-work.md](F04-core-memory-baseline-b12-and-router-memory-for-lab-work.md) |
| F05 | TCP+TLS handshake time to fapi (TLS about 105 ms) and idle survival of a pre-opened connection | NOT WEB-VERIFIABLE (needs the M0 / BT17 handshake probe and idle-survival test from the router) | P10 PLAN:659, 2418; P12 PLAN:164, 429, 1500 | [F05-tcp-tls-handshake-time-to-fapi-tls-about-105-ms-and-idle-sur.md](F05-tcp-tls-handshake-time-to-fapi-tls-about-105-ms-and-idle-sur.md) |
| F06 | Time from SUBSCRIBE to the first frame on the router | NOT WEB-VERIFIABLE (needs M0) | P10 PLAN:2419 | [F06-time-from-subscribe-to-the-first-frame-on-the-router.md](F06-time-from-subscribe-to-the-first-frame-on-the-router.md) |
| F07 | Futures WebSocket connections-per-IP limit | VERIFIED | P10 PLAN:2420 | [F07-futures-websocket-connections-per-ip-limit.md](F07-futures-websocket-connections-per-ip-limit.md) |
| F08 | Deployed recorder = repo copy; router liquidations/um empty and cm holding merged events | NOT WEB-VERIFIABLE (needs `ls -la /data/tape/liquidations/*` on the router, a labelled user command, P0-2 / Q1) | P10 PLAN:2421; P12 PLAN:88, 1496 | [F08-deployed-recorder-repo-copy-router-liquidations-um-empty-and.md](F08-deployed-recorder-repo-copy-router-liquidations-um-empty-and.md) |
| F09 | forceOrder snapshot: "latest" (stream page) against "largest" (change log 2026-04-10) | STILL UNVERIFIED | P10 PLAN:2422; P12 PLAN:80, 1498 | [F09-forceorder-snapshot-latest-stream-page-against-largest-chang.md](F09-forceorder-snapshot-latest-stream-page-against-largest-chang.md) |
| F10 | COIN-M rows in the merged all-market arrays and in forceOrder | VERIFIED | P10 PLAN:2423, 936, 1000 | [F10-coin-m-rows-in-the-merged-all-market-arrays-and-in-forceorde.md](F10-coin-m-rows-in-the-merged-all-market-arrays-and-in-forceorde.md) |
| F11 | The dstream legacy /ws path may be decommissioned too | CONTRADICTED | P12 PLAN:1497, 846, 849 | [F11-the-dstream-legacy-ws-path-may-be-decommissioned-too.md](F11-the-dstream-legacy-ws-path-may-be-decommissioned-too.md) |
| F12 | aggTrade push cadence (DOC 100 ms) | VERIFIED (documented 100 ms; the live cadence is measured on the OP5 tape) | P10 PLAN:2424 | [F12-aggtrade-push-cadence-doc-100-ms.md](F12-aggtrade-push-cadence-doc-100-ms.md) |
| F13 | Publication lag of openInterestHist and the other 5m statistics | NOT WEB-VERIFIABLE (needs BT4 first_seen_ns / OP5 poll timestamps) | P10 PLAN:2425; P12 PLAN:1501, 206 | [F13-publication-lag-of-openinteresthist-and-the-other-5m-statist.md](F13-publication-lag-of-openinteresthist-and-the-other-5m-statist.md) |
| F14 | COIN-M 5m statistics endpoints (paths, parameters, history depth) and COIN-M open-interest history | VERIFIED | P10 PLAN:1037; P12 PLAN:850, 1519 | [F14-coin-m-5m-statistics-endpoints-paths-parameters-history-dept.md](F14-coin-m-5m-statistics-endpoints-paths-parameters-history-dept.md) |
| F15 | Two stop orders coexisting; new-before-old protective replacement (BX-PROBE-06) | STILL UNVERIFIED | P10 PLAN:2049, 2426 | [F15-two-stop-orders-coexisting-new-before-old-protective-replace.md](F15-two-stop-orders-coexisting-new-before-old-protective-replace.md) |
| F16 | Reduce-only acceptance during TradFi NO_TRADING | STILL UNVERIFIED | P10 PLAN:1958, 2427 | [F16-reduce-only-acceptance-during-tradfi-no-trading.md](F16-reduce-only-acceptance-during-tradfi-no-trading.md) |
| F17 | A reduce-only trailing order whose quantity exceeds the position after partial TPs | STILL UNVERIFIED | P10 PLAN:2428 | [F17-a-reduce-only-trailing-order-whose-quantity-exceeds-the-posi.md](F17-a-reduce-only-trailing-order-whose-quantity-exceeds-the-posi.md) |
| F18 | Is funding on an isolated position taken from its isolated margin? | STILL UNVERIFIED (review 2026-10-23; was VERIFIED: the official user-data-stream page implies the isolated wallet moves) | P10 PLAN:2002, 2429 | [F18-is-funding-on-an-isolated-position-taken-from-its-isolated-m.md](F18-is-funding-on-an-isolated-position-taken-from-its-isolated-m.md) |
| F19 | A regime "posterior" | NOT WEB-VERIFIABLE (needs the M§72 calibration in Phase 14) | P10 PLAN:2430 | [F19-a-regime-posterior.md](F19-a-regime-posterior.md) |
| F20 | Any edge in following pumps or fading cascades | NOT WEB-VERIFIABLE (needs SIMULATION/PAPER records and the Phase 12 Lab with DSR and PBO) | P10 PLAN:2431 | [F20-any-edge-in-following-pumps-or-fading-cascades.md](F20-any-edge-in-following-pumps-or-fading-cascades.md) |
| F21 | The catch rate from home | NOT WEB-VERIFIABLE (needs the OP14 records) | P10 PLAN:2432 | [F21-the-catch-rate-from-home.md](F21-the-catch-rate-from-home.md) |
| F22 | The 5 ms counterfactual | NOT WEB-VERIFIABLE (stays a labelled ESTIMATE) | P10 PLAN:2433 | [F22-the-5-ms-counterfactual.md](F22-the-5-ms-counterfactual.md) |
| F23 | Tape disk use per day | NOT WEB-VERIFIABLE (needs the first week of OP5) | P10 PLAN:2434 | [F23-tape-disk-use-per-day.md](F23-tape-disk-use-per-day.md) |
| F24 | CCR2116 RouterOS cpu-list format and numbering (2-15) for pinning | NOT WEB-VERIFIABLE (needs `/container print detail` and a test value on the router at the OP8 / LX deploy) | P10 PLAN:2435; P12 PLAN:1516 | [F24-ccr2116-routeros-cpu-list-format-and-numbering-2-15-for-pinn.md](F24-ccr2116-routeros-cpu-list-format-and-numbering-2-15-for-pinn.md) |
| F25 | Quota realism with Claude and Gemini only | NOT WEB-VERIFIABLE (needs CallBudget telemetry after OP10; Q1) | P10 PLAN:2436 | [F25-quota-realism-with-claude-and-gemini-only.md](F25-quota-realism-with-claude-and-gemini-only.md) |
| F26 | Home line: metered or not, line speed and data cap | NOT WEB-VERIFIABLE (needs the user's answer, Q6 / Q20) | P10 PLAN:2437; P12 PLAN:1433, 1512 | [F26-home-line-metered-or-not-line-speed-and-data-cap.md](F26-home-line-metered-or-not-line-speed-and-data-cap.md) |
| F27 | nice 19 and SCHED_IDLE honoured inside the RouterOS container | NOT WEB-VERIFIABLE (needs the P3 benchmark kit on the router) | P12 PLAN:1403, 1499 (nice/SCHED_IDLE part) | [F27-nice-19-and-sched-idle-honoured-inside-the-routeros-containe.md](F27-nice-19-and-sched-idle-honoured-inside-the-routeros-containe.md) |
| F28 | Exchange-internal algo trigger latency (50 / 3000 ms) | NOT WEB-VERIFIABLE (needs CONTROLLED LIVE stop fills against their timestamps) | P12 PLAN:429, 1507 | [F28-exchange-internal-algo-trigger-latency-50-3000-ms.md](F28-exchange-internal-algo-trigger-latency-50-3000-ms.md) |
| F29 | bookDepth and metrics archive columns; metrics create_time semantics | STILL UNVERIFIED | P12 PLAN:618, 1502, 208, 593 | [F29-bookdepth-and-metrics-archive-columns-metrics-create-time-se.md](F29-bookdepth-and-metrics-archive-columns-metrics-create-time-se.md) |
| F30 | Do archive aggTrades carry nq? | STILL UNVERIFIED (review 2026-10-23; was VERIFIED: the README column list predates nq and the README says the files equal the REST endpoint, which documents nq) | P12 PLAN:1503, 456, 1050, 1369 | [F30-do-archive-aggtrades-carry-nq.md](F30-do-archive-aggtrades-carry-nq.md) |
| F31 | .CHECKSUM is in sha256sum format | VERIFIED | P12 PLAN:1504, 617 | [F31-checksum-is-in-sha256sum-format.md](F31-checksum-is-in-sha256sum-format.md) |
| F32 | COIN-M liquidation formula | STILL UNVERIFIED | P12 PLAN:1505 | [F32-coin-m-liquidation-formula.md](F32-coin-m-liquidation-formula.md) |
| F33 | His real fee tier | NOT WEB-VERIFIABLE (needs the P5 signed commissionRate read with his key) | P12 PLAN:1506 | [F33-his-real-fee-tier.md](F33-his-real-fee-tier.md) |
| F34 | Impact Y = 1.0 and own-depth tau 10 s for our pairs | NOT WEB-VERIFIABLE (needs BT19 calibration and CONTROLLED LIVE fills) | P12 PLAN:1508 | [F34-impact-y-1-0-and-own-depth-tau-10-s-for-our-pairs.md](F34-impact-y-1-0-and-own-depth-tau-10-s-for-our-pairs.md) |
| F35 | Historical brackets, filters and fee schedules are not published | VERIFIED | P12 PLAN:1509, 854, 484 | [F35-historical-brackets-filters-and-fee-schedules-are-not-publis.md](F35-historical-brackets-filters-and-fee-schedules-are-not-publis.md) |
| F36 | Move sizes of the proposed extra crash days | NOT WEB-VERIFIABLE (needs the BT13 crash selector on the archive) | P12 PLAN:1510, 1477 | [F36-move-sizes-of-the-proposed-extra-crash-days.md](F36-move-sizes-of-the-proposed-extra-crash-days.md) |
| F37 | SL-C3 event count (FOMC part) | VERIFIED (FOMC part; CPI and payrolls still need the TR Q14 probe) | P12 PLAN:1511, 1196 | [F37-sl-c3-event-count-fomc-part.md](F37-sl-c3-event-count-fomc-part.md) |
| F38 | SL-C4 official announcement source with timestamps | VERIFIED (exists; keyed, forward-only, no history): SL-C4 stays FORWARD_ONLY | P10 PLAN:376, 1712; P12 PLAN:1511, 1197, 1478 | [F38-sl-c4-official-announcement-source-with-timestamps.md](F38-sl-c4-official-announcement-source-with-timestamps.md) |
| F39 | Delisted symbols with no archive folder | NOT WEB-VERIFIABLE (residual SURVIVORSHIP_RISK, as the plan says) | P12 PLAN:1513 | [F39-delisted-symbols-with-no-archive-folder.md](F39-delisted-symbols-with-no-archive-folder.md) |
| F40 | numpy SIMD differences under QEMU against the A72 | NOT WEB-VERIFIABLE (needs the BH2 native router run) | P12 PLAN:1514 | [F40-numpy-simd-differences-under-qemu-against-the-a72.md](F40-numpy-simd-differences-under-qemu-against-the-a72.md) |
| F41 | Decimal per-update cost of the LE1 kernel at gate scale | NOT WEB-VERIFIABLE (needs the LE1 measurement) | P12 PLAN:1515 | [F41-decimal-per-update-cost-of-the-le1-kernel-at-gate-scale.md](F41-decimal-per-update-cost-of-the-le1-kernel-at-gate-scale.md) |
| F42 | Router line throughput while the import runs beside live streams | NOT WEB-VERIFIABLE (needs the first Stage 1 night) | P12 PLAN:1517 | [F42-router-line-throughput-while-the-import-runs-beside-live-str.md](F42-router-line-throughput-while-the-import-runs-beside-live-str.md) |
| F43 | The 0.15 s see-latency is one-way, bounded by the 75 ms clock-offset uncertainty | NOT WEB-VERIFIABLE (needs the BT17 stream-lag measurement) | P12 PLAN:1518 | [F43-the-0-15-s-see-latency-is-one-way-bounded-by-the-75-ms-clock.md](F43-the-0-15-s-see-latency-is-one-way-bounded-by-the-75-ms-clock.md) |
| F44 | H-3: the Phases 10-11 design puts the trigger engine, features and regime in L0 | VERIFIED (REPO evidence, not web) | P10 PLAN:448, 458, 545; P12 PLAN:1520, 136, 578, 738 | [F44-h-3-the-phases-10-11-design-puts-the-trigger-engine-features.md](F44-h-3-the-phases-10-11-design-puts-the-trigger-engine-features.md) |
| I1 | COIN-M /futures/data endpoints cost IP weight 1, not 0 | CONTRADICTED for P12 PLAN:850, 1434; VERIFIED / resolved for P10 PLAN:1037 (review 2026-10-23) | P10 PLAN:1037; P12 PLAN:850, 1434 | [I1-coin-m-futures-data-endpoints-cost-ip-weight-1-not-0.md](I1-coin-m-futures-data-endpoints-cost-ip-weight-1-not-0.md) |
| I2 | TRAILING_STOP_MARKET callbackRate maximum raised from 10 to 20 | UPDATE (exchange limit changed; the plan's clamp stays valid) | P10 PLAN:1950, 2262 | [I2-trailing-stop-market-callbackrate-maximum-raised-from-10-to.md](I2-trailing-stop-market-callbackrate-maximum-raised-from-10-to.md) |
| I3 | 200 conditional orders per account | VERIFIED | P10 PLAN:1951 | [I3-200-conditional-orders-per-account.md](I3-200-conditional-orders-per-account.md) |

## UNVERIFIED lines that carry no fact

- P10 PLAN:11: definition of the evidence tag UNVERIFIED; no fact
- P10 PLAN:2410: heading of section 10; its rows are F01-F26
- P12 PLAN:718: rule S13 'An unverified number is labelled UNVERIFIED'; no fact
- P12 PLAN:1492: heading of section 10; its rows are F01, F04, F05, F08, F09, F11, F13, F14, F24, F26-F44

## Backups and append check

- backup/p10-design-PLAN.md and backup/p12-design-PLAN.md hold the original bytes taken immediately before the append;
  each plan was then checked to equal backup + appended section.

## Review corrections (2026-10-23)

The independent review (../review-findings.json, group p10-p12) was re-checked on official sources, accessed
2026-10-23 (no login, key, account, router or download action). All 8 findings are REAL; none is rejected. A byte copy
of every file edited here, taken before the edit, is in pre-review/.

- F18 (HIGH): VERIFIED -> STILL UNVERIFIED. The FAQ never names isolated or cross mode; the official USD-M
  user-data-stream page pushes the isolated position's P message (with iw, the isolated wallet) on a FUNDING FEE in an
  isolated position and none for a crossed one. The 'OP15 golden: drift 0 in the normal case' impact is withdrawn.
- F30 (MEDIUM): VERIFIED -> STILL UNVERIFIED. The README says the archive equals /fapi/v1/aggTrades or
  /dapi/v1/aggTrades, and the USD-M endpoint now documents nq; the README's column list is older than nq. P12 PLAN:1503 stands as written; BT5
  decides.
- I1 (MEDIUM): for P10 PLAN:1037 VERIFIED / resolved (the row says 'as documented', no weight-0 claim); stays
  CONTRADICTED for P12 PLAN:850, 1434. 'only' dropped: the 1000-per-5-min note is on USD-M openInterestHist,
  globalLongShortAccountRatio and (legacy page) takerlongshortRatio, not on basis.
- F14 (LOW): the 2026-08-14 change log fixed symbol to pair on topLongShortAccountRatio only and made openInterestHist
  contractType optional; verdict unchanged.
- I2 (LOW): the label is UPDATE, as the files already say; no file change.
- F44 (LOW): repository note corrected (untracked work in progress; rule_specs.py and intent_of_plan not written yet);
  verdict unchanged.
- F15 (LOW): the joined quotation is split into the 2025-11-06 and 2025-12-29 entries; F09 (LOW): no effective date is
  claimed for the 2026-04-10 liquidation bullet; verdicts unchanged.
- Wording (LOW): F38 is labelled 'VERIFIED (exists; keyed, forward-only, no history): SL-C4 stays FORWARD_ONLY'. In
  the plans' lane D sections, 'Settles PLAN:...' reads 'Concerns PLAN:...' for every NOT WEB-VERIFIABLE or STILL
  UNVERIFIED entry; each plan's appended 'VERIFICATION 2026-10-23 (lane D) — review corrections' says so.
- Plans: the plan bytes before that append are in backup-r2/; each plan was checked to equal backup + appended text.
- The copy of this folder under the worktree project-status-remaining-dd262f (named in the plans' lane D sections)
  still holds the pre-review files; this folder is the corrected one.

## Second-reader addition (Kimi Code, 2026-10-23 ~23:55 local)

F29 and F30 gained ACTUAL archive-file evidence (lane D could not download files; the user's
archive-download approval covers it): three small official data.binance.vision files were
fetched, headers read, files deleted. F30 -> VERIFIED: the UM daily aggTrades file has NO nq
column (header: agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,
is_buyer_maker; BTCUSDT 2026-01-15). F29 -> columns VERIFIED for metrics (create_time,symbol,
sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,
sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio) and
bookDepth (timestamp,percentage,depth,notional); create_time bucket start/end semantics STILL
UNVERIFIED, the +900 s rule stays. Evidence file: KIMI-archive-sample-F29-F30.md. The BT5
per-file header check on ingest stays as the schema-change guard.

## Second-reader additions (Kimi Code, 2026-10-23/24)

- F30 -> VERIFIED: the UM daily aggTrades archive file has NO nq column (actual file header;
  KIMI-archive-sample-F29-F30.md). F29 -> metrics/bookDepth columns VERIFIED from actual files;
  create_time bucket start/end STILL UNVERIFIED (+900 s rule stays).
- F32 -> VERIFIED: the official COIN-M liquidation formula was read from the FAQ's formula IMAGE
  (the evidence type lane D could not use) and is identical to P4 PLAN:694's derived form in
  one-way mode; hedge-mode terms follow the same per-side pattern. The P5 positionRisk comparison
  stays, now as an implementation check, not a formula check (KIMI-f32-formula-image.md).
