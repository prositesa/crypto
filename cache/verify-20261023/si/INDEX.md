# Lane D verification index: si-design PLAN.md (2026-10-23)

Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md (lines with UNVERIFIED: 302, 410, 2106, 3087, 3369 section 10 table U1-U32, 3584; none in the appended amendments).
Backup of the original bytes: backup/PLAN.md (sha256 482a5b3593403f166a799f7ceff81ef8abefc0aec45f3bb3d61a2959280f7af6).
Totals (after the review corrections of 2026-10-23): 11 VERIFIED, 2 CONTRADICTED, 6 STILL UNVERIFIED, 31 NOT WEB-VERIFIABLE (first pass: 12 / 2 / 5 / 31; V08 downgraded).

| Id | Plan line(s) | Item | Fact | Verdict | File |
|---|---|---|---|---|---|
| V01 | 302 (also 3376, 2184) | U3 | RouterOS over-committed memory maxima | NOT WEB-VERIFIABLE (needs the SI10 router measurement on his CCR2116 (set the maxima, read /container print and memory-current)) | V01-U3-overcommit.md |
| V02 | 2106, 3584 (PC2-10), 3376 | U3 | /container/envs set list= on an existing entry | NOT WEB-VERIFIABLE (needs /console/inspect on his router in SI9 V0) | V02-U3-envs-set-list.md |
| V03 | 2106 (PC2-16), 3293, 311, 3376 | U3 | global vs per-container limit: the lower value applies; memory-max kills (swap off) | VERIFIED | V03-U3-lower-value-and-memory-max.md |
| V04 | 308, 309, 3376, 2184 | U3 | memory files visibility, per-veth address-lists, root-dir, mounts across re-create | NOT WEB-VERIFIABLE (needs SI10 and the SI9/SI14 kits on his router (C-SB27)) | V04-U3-router-only-items.md |
| V05 | 341, 342, 3376 (C-SB14) | U3 | container root remounting a mode=ro mount rw | NOT WEB-VERIFIABLE (needs C-SB14 on the router) | V05-U3-ro-mount-remount.md |
| V06 | 314, 3399 | U26 | healthcheck by exit code; status shows probe output | VERIFIED | V06-U26-healthcheck-exit-code.md |
| V07 | 3399, 2169 | U26 | healthcheck-cmd and /container/shell PID namespace and uid | NOT WEB-VERIFIABLE (needs the SI9 acceptance check (readlink /proc/self/ns/pid against /proc/1/ns/pid) and SI10) | V07-U26-pid-namespace.md |
| V08 | 410 | - | no hardware key store on the CCR2116 | STILL UNVERIFIED (consistent with the official spec page; settled by the SI9/SI10 kits) | V08-L410-hardware-key-store.md |
| V09 | 3087 (RS-KR) | U8 / U-KR-30 | Kraken documents no stop uniqueness error (REPLACE_UNVERIFIED is an answer code) | VERIFIED | V09-L3087-kraken-no-uniqueness-error.md |
| V10 | 3374 | U1 | router pytest factor | NOT WEB-VERIFIABLE (needs the SI10 benchmark on the router) | V10-U1-router-pytest-factor.md |
| V11 | 3375 | U2 | RSS per shard and twin | NOT WEB-VERIFIABLE (needs SI10 and SI21 measurements) | V11-U2-rss-per-shard.md |
| V12 | 3377, 2167 | U4 | source address sbweb sees | NOT WEB-VERIFIABLE (needs the SI9 phone check (WireGuard on, Wi-Fi off) and SI10) | V12-U4-source-address.md |
| V13 | 3378, 1344 | U5 | Claude Code lockdown flags exist | VERIFIED | V13-U5-claude-code-flags.md |
| V14 | 3378, 159 | U5 | Codex confinement is Landlock | CONTRADICTED | V14-U5-codex-landlock.md |
| V15 | 3378 | U5 | Copilot, Grok, Kimi, Gemini lockdown flags | STILL UNVERIFIED | V15-U5-other-cli-equivalents.md |
| V16 | 3378, 1347, 2392 | U5 | live confinement probe | NOT WEB-VERIFIABLE (needs the SI19 live probe per CLI and version) | V16-U5-live-confinement-probe.md |
| V17 | 3379 | U6 | one subscription from two containers | NOT WEB-VERIFIABLE (needs SI19 with his sign-ins) | V17-U6-one-subscription-two-containers.md |
| V18 | 529 | U7 | WebKit 7-day cap on script-writable storage | VERIFIED | V18-L529-webkit-7-day-storage-cap.md |
| V19 | 3380, 831, 818 | U7 | iOS HttpOnly cookie 180 days on an IP origin; second private-CA origin | NOT WEB-VERIFIABLE (needs SI8 on his phone and SI28) | V19-U7-iphone-cookie-and-second-ca.md |
| V20 | 3381 | U8 | Binance closePosition stops coexisting per side; -4130 | NOT WEB-VERIFIABLE (needs a Binance futures testnet or live probe with his key (a drill), since the official docs are silent) | V20-U8-binance-closeposition-stops.md |
| V21 | 3382, 1179 | U9 | compression.zstd in the image | NOT WEB-VERIFIABLE (needs SI21: `import compression.zstd` in the image) | V21-U9-compression-zstd.md |
| V22 | 3383 | U10 | Kraken collateralValue and marginEquity | VERIFIED | V22-U10-kraken-ekr-fields.md |
| V23 | 3384 | U11 | c_v and tier basis | NOT WEB-VERIFIABLE (needs SI6 differential tests and the P5 per-fill comparison) | V23-U11-cv-tier-basis.md |
| V24 | 3385, 245, 2809 | U12 | Bybit /v5/trade auth, OKX WS order op, Binance session.logon | VERIFIED | V24-U12-trade-websockets.md |
| V25 | 3386, 551 | U13 | signing and hop latency | NOT WEB-VERIFIABLE (needs SI5 (amd64) and SI10 (router)) | V25-U13-signing-latency.md |
| V26 | 3387 | U14 | git and workshop role | NOT WEB-VERIFIABLE (needs SI14 / FN30) | V26-U14-git-workshop-role.md |
| V27 | 3388, 1182 | U15 | CIJ volume | NOT WEB-VERIFIABLE (needs SI21) | V27-U15-cij-volume.md |
| V28 | 3389 | U16 | SO_PEERCRED across containers | NOT WEB-VERIFIABLE (needs the brain P0 probe (BR-O1) before SI9 and SI14) | V28-U16-so-peercred.md |
| V29 | 3390 | U17 | network namespaces in the workshop | NOT WEB-VERIFIABLE (needs SI14 check C-W9 on the router) | V29-U17-netns-in-workshop.md |
| V30 | 3391, 1432 | U18 | SCHED_IDLE/nice across containers; cpu-list format | NOT WEB-VERIFIABLE (needs SI10 and C-W13 on the router) | V30-U18-sched-idle-cpu-list.md |
| V31 | 3392 | U19 | vendor host lists | NOT WEB-VERIFIABLE (needs the SI19 capture with the pinned CLIs) | V31-U19-vendor-host-lists.md |
| V32 | 3393, 609 | U20 | Binance v3 account/positionRisk fields incl. leverage | CONTRADICTED | V32-U20-binance-v3-leverage.md |
| V33 | 3393 | U20 | Bybit position fields and margin mode | VERIFIED | V33-U20-bybit-position-fields.md |
| V34 | 3393 | U20 | OKX and Kraken guard-view fields, funding | STILL UNVERIFIED | V34-U20-okx-kraken-equivalents.md |
| V35 | 3394, 1478, 3015 | U21 | Gmail about 500 a day, 1-24 h block | VERIFIED | V35-U21-gmail-500-limit.md |
| V36 | 3394 | U21 | Gmail self-addressed receipts | NOT WEB-VERIFIABLE (needs SI7 and the FN34 setup test with his mailbox) | V36-U21-self-addressed-receipts.md |
| V37 | 3395, 321 | U22 | routing rule lookup falls back to main | VERIFIED | V37-U22-lookup-falls-back-to-main.md |
| V38 | 3395 | U22 | relay rule order and via-exit time after boot | NOT WEB-VERIFIABLE (needs SI9 with .cache/static-ip/RECOMMENDATION.md and C-SB20) | V38-U22-relay-rule-and-boot-time.md |
| V39 | 3396 | U23 | stop-to-S11 under 120 s | NOT WEB-VERIFIABLE (needs the SI28 router drill) | V39-U23-stop-to-s11.md |
| V40 | 3397 | U24 | Copilot reports the underlying model | NOT WEB-VERIFIABLE (needs the SI20 probe on the pinned version) | V40-U24-copilot-model-reporting.md |
| V41 | 3398, 1421 | U25 | /usage through claude -p stream-json | VERIFIED | V41-U25-usage-through-print-mode.md |
| V42 | 3398, 1426 | U25 | /usage quota cost; resetsAt unit | STILL UNVERIFIED | V42-U25-quota-cost-and-resetsat-unit.md |
| V43 | 3398, 1422 | U25 | Codex exec --json rate-limit fields | STILL UNVERIFIED | V43-U25-codex-rate-limit-fields.md |
| V44 | 3400, 1992 | U27 | Yama ptrace_scope | NOT WEB-VERIFIABLE (needs SI6A (C-AT1)) | V44-U27-yama-ptrace-scope.md |
| V45 | 3401 | U-replay | SHADOW-R replay speed | NOT WEB-VERIFIABLE (needs the SI21 benchmark) | V45-U-replay-speed.md |
| V46 | 3402 | U28 | Bybit leverage decrease draws on available balance | STILL UNVERIFIED | V46-U28-bybit-leverage-decrease.md |
| V47 | 3403 | U29 | decoder GIL hold | NOT WEB-VERIFIABLE (needs SI5 perf and SI10) | V47-U29-gil-hold.md |
| V48 | 3404 | U30 | sbweb/sbgk VmData peaks | NOT WEB-VERIFIABLE (needs the SI8 load test and SI10) | V48-U30-vmdata-peaks.md |
| V49 | 3405, 791 | U31 | argv CLIs taking the prompt from stdin or a file | NOT WEB-VERIFIABLE (needs the SI19 --help capture and probe on the pinned versions) | V49-U31-argv-cli-stdin-or-file.md |
| V50 | 3406 | U32 | Kraken fee schedule above F_V | NOT WEB-VERIFIABLE (needs his account's fee tier: DR-9-V D6 and G6K's first DRILL fill) | V50-U32-kraken-fee-schedule.md |

## Review corrections (2026-10-23)
Reviewer findings for group si (review-findings.json), each re-checked against the official source on 2026-10-23: 7 REAL, 0 REJECTED. Files as they were before this review: pre-review/. Plan bytes before the appended corrections: backup-r2/PLAN.md. Text appended to the plan: appended-lane-D-review.txt.

- V03: line 312 corrected to 311 (verdict VERIFIED unchanged).
- V08: VERIFIED downgraded to STILL UNVERIFIED (consistent with the official spec page); the '(UNVERIFIED)' tag at line 410 stays until SI9/SI10.
- V13: the joined cli-reference quote split into two flag-labelled quotes (verdict unchanged).
- V14: second official source learn.chatgpt.com/docs/agent-approvals-security added (CONTRADICTED unchanged).
- V20: -4137 and -4138 added; FakeBinance and the drill probe cover them (verdict unchanged).
- V24: OKX evidence note for the 2026-10-23 re-check and the saved official copy (VERIFIED unchanged).
- V31: plan-impact wording corrected (verdict unchanged).
