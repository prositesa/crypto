# Lane D verification 2026-10-23: UNVERIFIED facts of the MV and KR plans

Plans: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` (2134 lines before the append) and `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` (3173 lines before the append).
Method: every line containing UNVERIFIED (case-insensitive grep, including the appended amendments) was read; each distinct fact was researched
on official sources only (vendor API docs, help centres, official announcements, official vendor repositories, man pages) with WebFetch,
WebSearch and keyless public GETs of documentation pages. No login, no account, no key, no signed request, no router action, no test,
no git write. Country availability was not researched. Quotes are at most 25 words per source.
Scope (stated after the review of 2026-10-23): this pass covered ONLY lines that contain the word UNVERIFIED. Rows of each plan's
section 10 ('UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH') whose own text lacks the word were not checked unless another
UNVERIFIED line carried the same fact; see 'Coverage' below. The totals are therefore NOT a complete check of section 10.

Lines that only define the tag or index the table carry no fact: MV :19, :730, :2040; KR :29, :38, :838, :2907.
REPLACE_UNVERIFIED (KR :514, :2544) is a status name; the fact on those lines is U-KR-30 (KR-03).

Totals (after the review corrections of 2026-10-23): VERIFIED 8, CONTRADICTED 1, STILL UNVERIFIED 5, NOT WEB-VERIFIABLE 4
(18 facts checked from the UNVERIFIED-word lines; not every section-10 row, see Coverage). Before the review: VERIFIED 9, STILL UNVERIFIED 4.

| Id | Plan lines | Fact | Verdict | File |
|---|---|---|---|---|
| MV-01 | MV :86 (K10), :2048 (U-4) | Bybit ISOLATED_MARGIN equity threshold (1000 USDC) | STILL UNVERIFIED (no current official page states or rules out the threshold; A4 settles it); K10's observation (1000 USDC only in the API response example) VERIFIED (review correction 2026-10-23; was VERIFIED) | [MV-01_U-4_bybit-isolated-equity-threshold.md](MV-01_U-4_bybit-isolated-equity-threshold.md) |
| MV-02 | MV :92 (K16), :2058 (U-14) | Router RTT and clock offset to Bybit and OKX | NOT WEB-VERIFIABLE (needs LA-MV3 keyless time GETs from trader-vps on the router) | [MV-02_U-14_router-rtt-bybit-okx.md](MV-02_U-14_router-rtt-bybit-okx.md) |
| MV-03 | MV :95 (K19), :2066 (U-22) | Whether the brain tests iterate ContractVenue | NOT WEB-VERIFIABLE (needs the MERGE-A / main gate run) | [MV-03_U-22_brain-tests-contractvenue.md](MV-03_U-22_brain-tests-contractvenue.md) |
| MV-04 | MV :235 (C24), :1472 (switch CAA_CANCELS_ALGOS), :2051 (U-7) | Does OKX cancel-all-after also cancel algo (stop) orders? | STILL UNVERIFIED | [MV-04_U-7_okx-cancel-all-after-algos.md](MV-04_U-7_okx-cancel-all-after-algos.md) |
| MV-05 | MV :435, :2065 (U-21) | OKX trade-fee sign convention | VERIFIED | [MV-05_U-21_okx-trade-fee-sign.md](MV-05_U-21_okx-trade-fee-sign.md) |
| MV-06 | MV :965, :2047 (U-3); see also the H-FV5 amendment :2128 | Which Bybit permission group a unified account needs for linear trading | VERIFIED by inference from the docs (no page states it outright); A2 and D2 confirm before a FAIL is final (review correction 2026-10-23) | [MV-06_U-3_bybit-permission-group.md](MV-06_U-3_bybit-permission-group.md) |
| MV-07 | MV :1110, :2055 (U-11) | Bybit order-book update id increments by 1; orderLinkId uniqueness scope | STILL UNVERIFIED | [MV-07_U-11_bybit-book-u-and-orderlinkid.md](MV-07_U-11_bybit-book-u-and-orderlinkid.md) |
| MV-08 | MV :1472 (switch CLOSEFRACTION_RULE), :1556, :2052 (U-8) | OKX closeFraction=1 rules (and attachAlgoOrds after a partial IOC fill) | VERIFIED (closeFraction rules); the attachAlgoOrds partial-fill part is NOT WEB-VERIFIABLE (needs DR-9-V D1-D3) | [MV-08_U-8_okx-closefraction-rule.md](MV-08_U-8_okx-closefraction-rule.md) |
| MV-09 | MV :1472 (switch MARKET_REST_AT_BAND), :1559, :2053 (U-9) | OKX market order at the price-limit band: does the unfilled rest stay? | VERIFIED | [MV-09_U-9_okx-market-rest-at-band.md](MV-09_U-9_okx-market-rest-at-band.md) |
| MV-10 | MV :1472 (switch TRIGGER_IN_NET_MODE (51298)), :2054 (U-10) | OKX 51298: trigger orders in net mode | VERIFIED | [MV-10_U-10_okx-51298-trigger-net-mode.md](MV-10_U-10_okx-51298-trigger-net-mode.md) |
| MV-11 | MV :1525, :2062 (U-18); see also the H-FV5 amendment :2128-:2129 | Bybit batch size for linear (20 or 10) | STILL UNVERIFIED | [MV-11_U-18_bybit-batch-size.md](MV-11_U-18_bybit-batch-size.md) |
| MV-12 | MV :1592, :2046 (U-2) | Bybit RSA keys on WebSocket auth; public-key paste format | VERIFIED (RSA on WebSocket, by Bybit's official sample linked from the docs); the paste format is NOT WEB-VERIFIABLE (needs his first connect, A5) | [MV-12_U-2_bybit-rsa-websocket.md](MV-12_U-2_bybit-rsa-websocket.md) |
| MV-13 | MV :2029 (Q15), :2063 (U-19); context :193 (C14) | API-key expiry without a fixed IP (Binance rule; Bybit 90 days; OKX 14 days unused) | CONTRADICTED (the Binance 90-day rule was withdrawn 2023-10-24); corrected fact: Binance deletes a key with no IP whitelist after 30 days of inactivity (security blog 2025-03-24); what counts as activity is NOT WEB-VERIFIABLE; the Bybit and OKX parts are VERIFIED (review correction 2026-10-23) | [MV-13_U-19_key-expiry-binance-bybit-okx.md](MV-13_U-19_key-expiry-binance-bybit-okx.md) |
| KR-01 | KR :494 (conditional_store), :2920 (U-KR-9) | Kraken triggers in /openorders and /api/history/v3/triggers | VERIFIED (document level); 'a reduce-only stp rests while flat' is NOT WEB-VERIFIABLE (needs DR-9-V D1/D3) | [KR-01_U-KR-9_triggers-openorders-history.md](KR-01_U-KR-9_triggers-openorders-history.md) |
| KR-02 | KR :582 (4.7 A4), :1387, :2918 (U-KR-7), :3063 (KR2-EF-03) | Kraken: a documented read that names the account platform; the trading/instruments schema | VERIFIED (no documented read names the account platform; the trading/instruments schema is now published); his platform and margin schedule stay NOT WEB-VERIFIABLE (RC-KR1 change 8, KR24 D2) | [KR-02_U-KR-7_account-platform-read.md](KR-02_U-KR-7_account-platform-read.md) |
| KR-03 | KR :514 and :2544 (REPLACE_UNVERIFIED in RS-KR), :2941 (U-KR-30) | Can two reduce-only stps coexist on one Kraken position? | NOT WEB-VERIFIABLE (needs the KR24 D4 drill) | [KR-03_U-KR-30_two-reduce-only-stops.md](KR-03_U-KR-30_two-reduce-only-stops.md) |
| KR-04 | KR :2627, :2866 (disk row); device naming also at :2413, :3087 | Whether the /data disk carries ext4 root-reserved blocks | NOT WEB-VERIFIABLE (needs `tune2fs -l` on the router, LA-KR7) | [KR-04_U-KR-32_ext4-reserved-blocks.md](KR-04_U-KR-32_ext4-reserved-blocks.md) |
| KR-05 | KR :3171 (H-FV9) | Kraken: an API read that shows whether MAIN is unified or portfolio-margined | STILL UNVERIFIED | [KR-05_U-FV-33_kraken-unified-or-portfolio-read.md](KR-05_U-FV-33_kraken-unified-or-portfolio-read.md) |

## Contradicted facts and plan text to change

- MV-13 (MV :2029 Q15, :2063 U-19): Binance's only official 90-day rule (2021-07-26) is 'no longer applicable as of 2023-10-24';
  an unrestricted-IP HMAC key is read-only. CORRECTED 2026-10-23 (review): Binance does document a deletion: a key that is not IP
  whitelisted and inactive for 30 days is deleted (https://www.binance.com/en/blog/security/how-to-use-an-api-key-securely-5-tips-from-binance-8638066848800196896,
  2025-03-24). Q15 and U-19 name the 30-day inactivity deletion; FN16/MV22 KEEP a Binance inactivity countdown, and the program needs a
  Binance keepalive (a signed REST call well within 30 days) whenever the key has no IP whitelist. What counts as activity is NOT
  WEB-VERIFIABLE (his key's observed behaviour or Binance support). The earlier text 'no expiry is documented today' was wrong.

## Other stale plan text found while verifying (not web contradictions)

- MV :2128-:2129 (H-FV5): 'U-18 answered (batch 20 linear ...)' overlooks the rate-limit page (1-10 per request); the conflict persists (MV-11).
- MV :1556: closeFraction=1 allows only ONE fully-closing TPSL per position, so stops moved by gate.replace_stop keep sz (MV-08).
- MV :965: judge_bybit requires ContractTrade {Order, Position}; Derivatives is auto-set, neither required nor FAIL (MV-06).
  Review correction 2026-10-23: this rests on inference, so a FAIL on a missing ContractTrade becomes final only after the A2
  read-back and D2 (10005 names the missing group) confirm it.
- MV :86 (K10), :2048 (U-4): U-4 stays open; K10's portfolio-margin remark: older Bybit material (Learn guide, modified 2023-02-27)
  tied 1,000 USDC to Portfolio Margin; not confirmed on a current official page (MV-01, review correction 2026-10-23).
- MV :95 (K19): the brain worktree is retired and its code is on main; the check is the main gate (MV-03).
- MV :435 (cost model): read the OKX fee from feeGroup by groupId; makerU/takerU are deprecated (MV-05).
- KR :582, :2918: 'the get-trading-instruments schema is unverified' is out of date; the published schema has no platform field (KR-02).
  Review addition 2026-10-23: RC-KR1 change 8 also records the mtf and restricted values of his authenticated rows as a supporting,
  non-settling indicator; U-KR-7 stays VERIFIED only by KR24 D2.
- WITHDRAWN 2026-10-23 (review): the former item "KR :2413, :2627, :3087 say 'nvme1'; the measurement at :2866 shows /data on
  /dev/nvme0n1" is not an inconsistency. nvme1 is the RouterOS name of the internal M.2 NVMe and /dev/nvme0n1 is the container
  kernel's name of the same disk (https://help.mikrotik.com/docs/spaces/ROS/pages/343244823/Apps; linux-design PLAN :764). (KR-04)

## Backups and append check

Original plan bytes were copied to backup/mv-design.md and backup/kr-design.md before the append; after the append each plan was
checked to equal backup + the appended section byte for byte (see the lane D report).
Review round (2026-10-23): the plan bytes before the review-corrections append were copied to backup-r2/mv-design.md and
backup-r2/kr-design.md; after the append each plan was checked to equal backup-r2 + the appended subsection byte for byte.

## Coverage (added 2026-10-23 after the review)

Section 10 rows NOT covered by this pass (they stay as written in the plans; a follow-up lane D pass is needed):
- MV: U-1 (OKX isolated SWAP in Futures mode), U-6 (liquidation formulas), U-12 (OKX bill subtypes), U-13 (funding on the Bybit
  execution stream), U-15 (API-management URLs), U-23 (daily order caps), which the review calls web-checkable; U-16, U-17, U-20, U-24,
  which the review calls not web-verifiable (classification not re-checked here); U-5 is a country item and excluded.
- KR: of U-KR-1 to U-KR-32 only U-KR-7, U-KR-9, U-KR-30 and U-KR-32 were checked (plus U-FV-33 from H-FV9); U-KR-15 and U-KR-22 are
  already marked SETTLED in the table. Not covered: U-KR-1, 2, 3, 4, 5, 6, 8, 10, 11, 12, 13, 14, 16, 17, 18, 19, 21, 23, 24, 25, 26,
  27, 28, 29, 31; U-KR-20 is a country item and excluded. The review names U-KR-1, 2, 5, 8, 11, 12, 16, 18, 21, 25, 27, 28 and 29 as
  web-checkable. U-KR-8 ('no key expiry or inactivity deletion') deserves priority, given the MV-13 finding.

## Review corrections 2026-10-23

Source: review-findings.json, entry group mv-kr. Each finding was re-checked on the official source on 2026-10-23.
Originals of the changed files: pre-review/ (INDEX.md, MV-01, MV-06, MV-13, KR-02, KR-04). Plan bytes before this round: backup-r2/.

| Finding | Severity | Decision | Change |
|---|---|---|---|
| MV-13 corrected fact wrong (Binance 30-day inactivity deletion) | high | REAL | MV-13 file, INDEX row and contradicted block; MV plan appended correction |
| MV-01 label contradicts its evidence; PM remark too strong | medium | REAL | MV-01 now STILL UNVERIFIED (K10's observation VERIFIED); MV plan appended correction |
| KR-04 'nvme1 vs /dev/nvme0n1' inconsistency not real | medium | REAL | item withdrawn in KR-04 file and INDEX; KR plan appended correction |
| Coverage limited to UNVERIFIED-word lines; 'of 18' reads complete | medium | REAL | scope stated above; Coverage list; follow-up pass recorded as open in both plans |
| MV-06 verdict partly inference | low | REAL | verdict worded as by inference; judge_bybit FAIL conditional on A2/D2 |
| KR-02 mtf flag not assessed | low | REAL | mtf/restricted assessment added; RC-KR1 change 8 records them (non-settling) |

REJECTED findings: none.

## Second-reader addition (Kimi Code, 2026-10-24 ~00:05 local)

- MV-11: the full official Bybit v5 changelog was re-read through its newest entry (2026-10-14):
  the ONLY batch-size change remains 2026-08-25 (category=option reduced to 5); no linear/spot
  batch-size entry exists, so the conflict lane D recorded (batch-place page 20 linear vs
  rate-limit page 1-10) persists as of today. Plan behaviour unchanged (no batch endpoint used).
- MV-04: nothing to add by web reading (CAA docs still silent on algo orders; CAA never wired;
  only a live test settles it).
