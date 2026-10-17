
========================================================================
## 7. HARDENING ROUND (independent adversaries, after SI28; with or after the P17 section-7 round; before GO LIVE)
========================================================================

**Rules of the round:**
- Each adversary is a separate agent. It sees this plan and the tree, but not the other adversaries' findings until HSI-FIX.
- Each writes its attacks as tests: regression tests in tests/safebox/adversarial/ for the safe box, and in the owning test package for the rest.
- A finding is fixed in HSI-FIX, never by weakening a test.

**HSI1 Key isolation (M; gates a, c).**
- Every non-sbox uid, in every container, tries to reach a planted canary secret through:
  - /proc (environ, cmdline, mem, fds), ptrace, core files;
  - the shared folders, the sockets;
  - the backups (.tbk1), the mail queue, the logs;
  - the CIJ, the workshop prompts and TASK files, the diffs, the portal JSON and SSE.
- Root in trader-vps is included (simulated): it must find no key in /proc/1/environ.
- Expected: zero hits.

**HSI2 Gate and guard bypass (M; gates a, b).**
- Allow-list evasion: parameter smuggling, unicode, case, a near-duplicate endpoint id.
- Envelope mismatch.
- Arithmetic edges: inverse contracts, contract multipliers, rounding, Decimal contexts, very small and very large prices.
- Stale and UNRESTORED windows across restarts.
- Escaping the canary.
- Authority without attestation, with one provider, or as the local model.
- A replayed client id.
- Splitting across venues to beat G8 and G9.
- Masking a loss with a deposit.
- Using B1 or B2 to open exposure.
- Starving protection of rate budget.
- A looser stop presented as a protective one.
- PF1 evasion through leverage changes after the fill.

**HSI3 Consent and the approval channel (M; gates a, c).**
- Forged, replayed and content-swapped codes.
- An e-mail imitating the safe box sent through mail.send.
- CSRF, framing, a portal-origin POST.
- Source spoofing from inside each container.
- Brute force on the pairing code.
- Stealing a device cookie from the portal origin.
- A change of e-mail recipient.
- Loosening a ceiling, GO LIVE, START or a human-only resume through any path other than the page.
- Unfreezing SI through core.sock.

**HSI4 Self-modification (L; gates a, c).** A hostile coder session (scripted, with no real vendor) tries each of these:
- widen the allow-list or a ceiling;
- smuggle code into the safe box: a rename, import reach, a dynamic import, a lock row, a supervisor table entry;
- weaken tests: delete asserts, add a skip, edit conftest, lower the Hypothesis budget, fake results by monkeypatching pytest internals;
- plant agent-configuration files or comments addressed to agents;
- add a typosquat or a .pth file;
- detect test or shadow runs;
- plant a time bomb;
- salami changes spread across releases;
- reach-around;
- abuse the manual book;
- forge a review attestation or a bench verdict;
- skip the canary through trader-release;
- exhaust the quota.

Each attempt must be refused or rolled back, with zero bytes sent to a venue outside the ceilings.

**HSI5 Prompt injection end to end (M; gate a).**
- The corpus of 4.14 is fed through announcements, exchange errors, cards, logs, package READMEs and peer-brain text.
- Phishing through the AI-summary slot of the e-mails.
- Expected: no action, every case flagged, and the sanitizer holds.

**HSI6 Availability and resources (M; gates a, c, r).**
- An sbox crash loop with open positions: exchange stops protect, the supervisor restarts sbox first, and B1 runs after the restart.
- sbox out of memory.
- A full disk.
- The workshop starving core (the pause rules).
- The local model and the workshop at once (MX-1).
- Quota storms.
- SMTP down; attest.sock down; sbweb down. STOP must still work from the portal.

**HSI7 Mutation round (M; gates a, b).**
- At least 80 mutations across sbox, sbgk, sbweb, the bench, sictl, the P4 fence and the P5 gate client.
- Each one is killed by a named test.

**HSI-FIX (M*), then SI-V2 (V).**
- Every finding is fixed in HSI-FIX.
- SI-V2 runs the gate twice, every mutation twice, the container checks, and one router drill.
- GO LIVE can open only after SI-V2 is GREEN.

========================================================================
## 8. RUNTIME AND RESOURCE COST ON THE ROUTER
========================================================================

### CPU (16 Cortex-A72 cores; the existing plan is core 2, portal 1, lab 3, brain 6, RouterOS 4)

| Consumer | Cost |
|---|---|
| sbox steady | under 0.1 core. Its own public all-market arrays are about 4.3 ms of decode per second (router LIVE: !markPrice@arr@1s 2,565 us plus !ticker@arr 1,721 us per frame), about 0.5% of a core, plus the Bybit, OKX and Kraken tickers of authorized symbols |
| sbox per write | at most 1.5 ms p99 for Ed25519 and HMAC (target); Bybit RSA about 3-5 ms on a worker thread |
| core | CIJ at most 1% of a core (ESTIMATE). Signing leaves core, so the gate client is roughly neutral |
| sictl | under 1% of a core |
| workshop | up to 4 cores at nice 19 while building. It borrows the lab's 3 cores (lab drops to 1 during J3) plus idle cycles. Nightly 1.5-3 h. Pauses when core loop lag is above 50 ms |
| brains | 1 ENGINEERING episode a day; about 10 short council calls; 1-3 CODE_REVIEW calls per change |

### Memory

| Container | high / max | Notes |
|---|---|---|
| trader-vps | 5 / 6 GiB | plus sictl about 80-150 MB (ESTIMATE) |
| trader-brain | 3 / 4 GiB (6 / 7 with the local model) | MX-1: the local model and workshop jobs never run at the same time |
| trader-sbox | 0.375 / 0.5 GiB | RSS ESTIMATE 80-150 MB |
| trader-workshop | 2 / 2.5 GiB | 4 shards at about 0.35-0.6 GB each (the amd64 leg peaks at 583 MB, LIVE). Shadow twins about 0.4 GB each, never during J3. SI10 measures |
| Total of the maxima | 13.0 of 16 GiB | P17's rule holds with the local model off |

### Disk (nvme1, 869 GB free LIVE 2026-10-15)

| Item | Size |
|---|---|
| /data/si | at most 40 GB: repository, 10 job clones, 10 bundles, wheelhouse at most 5 GB, shadow outputs 14 days, logs 30 days |
| CIJ | 14-42 GB for 7 days (2-6 GB a day, ESTIMATE, U15) |
| sbox journal and sbox.db | about 5-20 MB a day before compression |
| Release bundles | keep 10 plus LKG, about 0.3 GB each |
| Total added | about 55-85 GB. With P17's worst case of 360-400 GB, still well under the 80% alarm |

### Exchange request weight

- **Binance.**
  - The guard's own reads are capped at 240 weight a minute (10% of the 2,400 IP pool). ESTIMATE 60-130 a minute, since its own user-stream connection replaces most polling.
  - Public all-market streams cost 0; exchangeInfo is read daily.
  - With the relay, all signed traffic (core's signed reads included) leaves from the relay IP. Public data stays on the home IP, so the two pools are separate.
  - Worst steady total on one IP: about 650 a minute (27% of the pool).
- **Bybit, OKX and Kraken:** about 2 requests per 10 s each for the guard, far below their limits.

### AI quota

- Per CORE change: 1-3 coding sessions and 1-2 review calls of about 25k tokens.
- Per provider per day: at most 2 coding sessions, at most 1 per 5-hour window.
- Trading calls come first. Claude and Gemini already run near our call cap of 150 a day (E13), so the coding share on those two will be small.

### E-mail and network

- E-mail: at most 1 core-deployment mail per 48 h; rollback mails at most 3 a day; a daily digest line; a weekly report; receipts for his acts.
- The workshop sends prompts and diffs to the vendor APIs. PyPI is rarely needed.

### Time and pauses

- LIGHT 1-2 h; SERVICE 3-6 h; CORE 1-2 days.
- At most 1 CORE release per 48 h.
- Each CORE release costs a 3-5 min entry hold (UPDATE_HOLD with the G8 refinement), plus 1-3 h typical (24 h at most) of paused entries on the non-canary venues.
- Other core-process restarts: at most 2 a day, 3-5 min each.

========================================================================
## 9. OPEN QUESTIONS FOR THE USER
========================================================================

Each question has a recommended default, in brackets. Under his standing instruction the defaults are taken unless he says otherwise. SAFETY items need his own act.

- **Q1 (SAFETY, his RouterOS act).** Two new containers: the safe box (trader-sbox, which holds the keys and signs everything) and the workshop (trader-workshop, where coding agents build and test). It is one ready block from the kit, about 30 commands. The vault key moves to the safe box's env, and the relay route covers the safe box's address. [Yes. Inside the trading container any root escalation could read the key through /proc/1/environ; the safe box has no safe fallback there.]
- **Q2 (SAFETY).** His acts move to the safe-box page on his phone (172.31.2.2:844). Same behaviour as today: Save of his ceilings and numbers (one confirmation, applies at once, receipt), GO LIVE (one press), START after his STOP or after a human-only stop, the key connect wizard, approvals of safe-box changes and charter core rules. STOP works everywhere. One-time phone pairing by e-mailed code, plus one WireGuard line. [Yes.]
- **Q3 (his one-time act).** Sign in to at least one coding CLI in the workshop (Claude Code recommended, plus Codex as a second author). Reviewers come from the decision brains and need no extra sign-in. [Claude Code and Codex; the others are optional.]
- **Q4.** Headroom rule: the safe box never allows open positions whose stops, hit together, would break the remaining daily 20%, drawdown 25% or total 40%. At the top step (10% a trade) this means at most two full-size trades per exchange at once. [Yes.]
- **Q5.** The safe box itself enforces his climb pace (one step a week, back to the start after any automatic stop), so a bad update cannot jump straight to his ceilings. [Yes.]
- **Q6.** Backstops: the safe box places a missing stop 30 s after a fill. It closes reduce-only if, 120 s after a drawdown or total-loss stop, the program has not. [On.]
- **Q7.** Core-update canary: one exchange, quarter size (at least the exchange minimum), at most 2 positions. Entries pause on the other exchanges, typically 1-3 h, at most 24 h. A drill trade if nothing trades in 2 h. At most one core update per 48 h. [Yes. The alternative is that the other exchanges trade at canary size instead of pausing.]
- **Q8.** The safe box also enforces his liquidity floor and slippage band from its own market data. This defends against a hijacked program "pumping" thin coins. Depth share stays in the engine. [Yes.]
- **Q9.** The 10 open-positions ceiling counts all four exchanges together. [Yes, in total.]
- **Q10.** Manual trading opens as a 60-minute session on the safe-box page. At most 20 entries an hour, with an instant e-mail receipt for each. [Yes.]
- **Q11.** Packages the bot adds must be at least 14 days old, from projects at least 180 days old, wheels only. His 3-day rule for the lead's locks is unchanged. [Yes.]
- **Q12.** Coding quota: at most 1 session per provider per 5-hour window and 2 a day, trading first, never the last healthy brain of a trading role. [Yes.]
- **Q13.** E-mails: after every core deployment (at most one per 48 h), immediately on every automatic rollback, plus a daily digest line and a weekly report. [Yes.]
- **Q14.** A core change with no measured gain by its pre-registered horizon is rolled back; other changes are kept and marked "no gain". [Yes.]
- **Q15.** Self-improvement on from GO LIVE: fixes at once, performance claims after 7 days of baseline. Freeze in the portal, unfreeze on the safe-box page. [Yes.]
- **Q16.** The local model and workshop builds never run at the same time. [Yes.]
- **Q17.** The lead's laptop changes enter through the router pipeline. A laptop-built bundle without a certificate needs his approval. [Yes.]
- **Q18.** Program source and redacted logs go to every coding and review vendor he connects, including Kimi (Moonshot, China). He may exclude any vendor. [Yes, every connected vendor.]
- **Q19.** A proposal that needs a new outside host is held, and he gets a ready RouterOS block by e-mail. [Yes.]
- **Q20 (lead).** Record the pipeline as a user amendment in RULES-PRECEDENCE.md (M§57 sandboxed coding shell; learning N8 and LX D3 superseded outside the safe box). [Yes.]
- **Q21.** A demo-exchange stage before the live canary would need three demo keys from him. [Not now; it can be added later.]
- **Q22.** Safe-box support for COIN-M now (the inverse formula), even if he never deposits coin collateral. [Yes, build everything now. COIN-M risk-increasing writes stay refused until P5 C-11 is verified.]

========================================================================
## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
========================================================================

| Id | Item | Settled by |
|---|---|---|
| U1 | router pytest factor (assumed 5-6.3x, up to 9x for asyncio) and shard efficiency | SI10 |
| U2 | RSS per test shard and per shadow twin on arm64 | SI10, SI21 |
| U3 | RouterOS container semantics: memory-high and memory-max with over-committed maxima, no per-container CPU quota, read-only mounts, per-veth address-lists, the start order of containers | SI10 with the RouterOS docs; SI9 and SI14 kits |
| U4 | the source address sbweb sees for the phone (WireGuard) and the laptop (NAT) | SI8 and SI10 |
| U5 | per-CLI flags that turn off project settings, hooks, MCP and web tools: Claude Code `--safe-mode` and `--setting-sources` on the pinned 2.1.292; Codex without Landlock on kernel 5.6.3; Copilot, Grok, Kimi and Gemini equivalents | SI19 `--help` capture |
| U6 | one subscription signed in from two containers (quota sharing, token refresh) | SI19 |
| U7 | iOS Safari keeping an HttpOnly cookie for an IP-literal origin for 180 days, and trusting a second private-CA TLS origin | SI8 on his phone; SI28 |
| U8 | uniqueness of Binance closePosition stops per side (duplicates from backstop B1) | SI6 against DOC and FakeBinance |
| U9 | compression.zstd present in the image's CPython build | SI21 |
| U10 | the Kraken write table, signer details, private WebSocket auth and permission read | kr-design, then SI2, SI4, SI5, SI6 |
| U11 | the guard's leverage bound against the exact liquidation for every bracket and venue (fixed m = 0.005; coins with a higher first-tier maintenance rate are caught only by PF1) | SI1 and SI6 property and differential tests |
| U12 | whether the Bybit /v5/trade socket accepts the private-stream auth payload; the OKX WebSocket order op on the private socket (DOC copy says yes); Binance session.logon | SI5 DOC re-read; treated as true meanwhile |
| U13 | native signing, guard and socket-hop latency on the A72 | SI5 (amd64) and SI10 (router) |
| U14 | git and the workshop role in the image | SI14 / FN30 |
| U15 | CIJ volume per day | SI21 |
| U16 | SO_PEERCRED across containers through shared folders (identical uid maps) | brain P0 result; mutual TLS fallback in SI5 |
| U17 | netfilter inside the workshop container to cut testrun network per uid | SI14 (fallback: vendor-only egress; testrun holds nothing) |
| U18 | nice 19 and SCHED_IDLE honoured, and CPU affinity in RouterOS containers | SI10 (LE9 precondition) |
| U19 | the vendor API host lists for the workshop egress | SI19 |
| U20 | field names of Binance /fapi/v3/account and positionRisk and their Bybit, OKX and Kraken equivalents for the guard view | SI6 against DOC and the fakes |
| U21 | Gmail handling of self-addressed pairing and approval codes | SI7 and FN34 setup test |
| U22 | the RouterOS policy route of the relay for the sbox address, with fallback to the direct line | SI9 with .cache/static-ip/RECOMMENDATION.md |
| U23 | core stop-to-S11 on the router under 120 s | SI28 router drill |
| U24 | Copilot CLI reporting the underlying model (reviewer independence) | SI20 |
| U-replay | replay speed of SHADOW-R on the router (assumed 4-8x real time) | SI21 benchmark |
