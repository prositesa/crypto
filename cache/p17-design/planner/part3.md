========================================================================
## 7. HARDENING ROUND (independent adversaries, after FN35 and V20, before GO LIVE can open)
========================================================================

How the round runs:
- Six adversaries.
- Each is a separate engineer agent that did not build the area it attacks.
- Each first works read-only and writes findings with a reproduction. Each finding is then fixed in an HX-fix task that leaves the gate GREEN and adds the reproduction as a test, or a mutation that must turn RED.
- No finding is closed by weakening a test or widening a table.

**HX1 Secrets and exfiltration:**
- every canary class through every sink, including e-mail bodies and subjects, the RouterOS log lines, backups, image layers and crash paths;
- the SMTP password and the heartbeat URL never leave the vault except to their one socket;
- a compromised AI CLI (a fake runner) tries brain.sock framing, oversize frames, unsolicited results and attribution spoofing.

**HX2 Web adversary on the portal:**
- XSS through AI, peer, card, news and exchange text; bidi and homoglyph spoofing of signs and symbols in RTL;
- CSRF, DNS rebinding, clickjacking of GO LIVE and Close All;
- cookie theft and replay; pairing brute force;
- a lost unlocked phone, then revoke from the laptop;
- a downgrade to http; a non-allowed client IP;
- SSE resource exhaustion (many tabs) against the 1-core budget.

**HX3 Order path and authority:**
- manual-order bypasses: stop removed, resting entry, leverage above the cap, symbol-lock races, double submit, amend into a larger size;
- authority forgery: a forged arm_ or dec_, a widened scope, an expired authority (SH16);
- a GO LIVE press without the fresh package hash, or replayed;
- UPDATE_HOLD abused to resume after a HUMAN-only stop;
- ladder unfreeze with one click;
- settings.set reaching a hard limit.

**HX4 Crash and power:**
- random kills during every journal state, snapshot, export and activation;
- a host clock 3 h wrong;
- the disk read-only or full;
- the NVMe missing (the RouterOS kit is exercised on a MikroTik CHR test image only if he approves that download; otherwise a text review, plus DR-4 on the router);
- a power cut inside the entry-to-stop window (SimExchange);
- a restore of an old snapshot;
- recovery with a liquidation in the gap.

**HX5 Deployment and supply chain:**
- a tampered bundle or image tar;
- a rollback across a schema;
- an old image on a newer /data layout;
- a CLI bundle without a canary;
- the RouterOS scripts: a policy lost after an edit, a reboot mid-upgrade, the watchdog during a planned activation;
- the e-mail sender mailbox locked or its app password revoked: queue, banner and the router path.

**HX6 Honesty:**
- no simulated, paper, lab or hypothetical figure as his money anywhere (pages, e-mails, CSV);
- the benchmark never reaches a request;
- no promise wording in ar.json or en.json or the templates;
- every number has an age;
- the "cannot work from home" sentences are present (pump-hunter page, guard page, Help).

**VX final verifier:**
- the gate twice, arm64, container;
- every mutation of FN0-FN35 and HX twice;
- the scope scan;
- phase_gate row 20 evidence;
- his Arabic report (about 2 pages).

After VX the live lock opens (phase.live_requires 20). GO LIVE then waits only for his ONE press.

========================================================================
## 8. RUNTIME AND RESOURCE COST ON THE ROUTER
========================================================================

### CPU (CCR2116, 16 Cortex-A72 cores)

The CPU plan from the earlier designs: core 2, portal 1, lab 3, brain 6, and the rest for RouterOS (P12 LP14, P10:2300-2310).

| Consumer | Cost |
|---|---|
| Portal (1 core budget) | SSE coalescing: lists 1 Hz, book 5 Hz desktop and 2 Hz phone; the 823-row list virtualised; JSON relays only. UNVERIFIED until FN14 and FN35 measure loop lag and CPU on the router |
| Core additions | the manual preview (dry_run, at most 2/s; P4 bench about 2.5 ms per example, arm64 UNVERIFIED); notifier and countdown (negligible, a worker thread); alive.json (2 fsyncs per 10 s, about 1 ms at p99 0.56 ms LIVE); snapshots (VACUUM INTO every 6 h, I/O bound, ESTIMATE 10-60 s for a 1-7 GB core.db; lab workers paused during it) |
| Supervisor auto-trigger and RouterOS watchdog | negligible (once a minute) |

### Memory (trader-vps 5 GiB high / 6 GiB max; trader-brain 3/4 GiB, or 6/7 with the local model; total at most 13 of 16 GiB)

| Item | Size |
|---|---|
| Portal process | ESTIMATE 150-250 MB (Python 3.14, FastAPI, Starlette, Uvicorn, pydantic) |
| Notify queue | under 10 MB |
| scout (P10) | 250-350 MB |
| core additions (P10) | under 150 MB |
| lab | 3 x RLIMIT_AS 1 GiB caps |
| SIMULATION | at most 1 GiB |
| recorder | under 100 MB |

- This is TIGHT against 5 GiB when all lab workers run.
- Rule for FN35: measure. If memory.events shows `high` while LIVE, lab workers drop to 2 while LIVE.
- The core baseline itself is UNVERIFIED (brain B12 measures it).

### Disk (nvme1, 869 GB free LIVE 2026-10-15)

| Item | Size |
|---|---|
| Archive stage 1 | 61.5 GB, 87,906 files (MEM) |
| Archive stage 2 | about 83 GB raw |
| P12 kept and normalised total incl. lab | about 175-185 GiB at the end of Stage 2 (P12:1405-1427) |
| Nightly sync | about 0.15 GB/day; daily files pruned after the month's monthly file verifies (LA-1), which removes about 3,300 files a day of growth |
| Tape | 0.7-1.3 GB/day x 90 days = 63-117 GB (P10) |
| core.db | 5-20 MB/day, so 2-7 GB a year |
| Local snapshots | cap 50 GiB |
| Releases | keep 3, ESTIMATE about 0.3 GB each |
| Image tars | 2 x 0.15-0.5 GB |
| Extracted root-dirs | about 0.5 GB per image version, current and previous (476.5 MiB for 0.1.1, MEM) |
| Logs | 16 MiB x 8 per service |
| Brain | CLIs about 731 MB plus the local model about 3.5 GB (row :163) |
| WORST CASE TOTAL | about 360-400 GB of 869 GB |

Alarms: 80% pauses lab and archive; 90% pauses tape; runtime.disk.min_free_gb 20.

### Binance request weight (one IP pool of 2,400 a minute for fapi and dapi; the core governor share is 0.5 = 1,200)

| Source | Weight |
|---|---|
| Steady, other phases | P5 about 75/min (P5:1849); P12 about 60/min (P12:1429-1440); P10 OI at most 45/min plus diff-book at most 80/min (P10:2339-2350) |
| Portal chart | at most 120/min by cap (klines weight 2 per 499-bar page) |
| account.income | at most 30/min (cached 60 s) |
| Viewed symbol | OI 1/min; streams 0 |
| WORST STEADY TOTAL | about 410/min, 17% of the IP pool, 34% of the governor share |
| One-off: recovery S5 | 200-450 |
| One-off: S13 gap klines | at most 10 weight per plan symbol, at most 40 symbols |
| One-off: scout cold warm-up | about 8,230 at 300/min (P10) |
| Key-permission poll | apiRestrictions on the spot host every 900 s (weight 1, separate pool) |

### E-mail and network

- E-mail: a few dozen messages a day plus repeats. The consumer Gmail sending limit (about 500 a day) is UNVERIFIED but far above this.
- Phone over WireGuard: SSE at 2 Hz, closed when the tab is hidden.
- The .tbk1 export: the size of core.db plus small files, downloaded over the LAN or WireGuard.

### Gate time

- Baseline legs: about 890 s each (learning plan L5-fix run).
- Phases 17-20 add, as an ESTIMATE, +120-200 s per leg (about 2,500-3,500 new tests).
- Container checks add +15-25 min per container run under emulation. The K8 200-iteration loop is the largest; it runs as its own container step.

========================================================================
## 9. OPEN QUESTIONS FOR THE USER (recommended default in brackets)
========================================================================

Under his standing instruction, the defaults are taken unless he says otherwise. Items marked SAFETY or DOWNLOAD need his own act or explicit yes.

**Q1 (SAFETY) Permissions of the NEW Binance key made inside the container.**
[Reading + Futures only. Everything else OFF: Spot and Margin trading, Margin, Universal Transfer, Vanilla Options, FIX API, portfolio margin, withdrawals, internal transfer. Key model SINGLE_KEY_FUTURES.]
- If he keeps his 2026-10-10 "everything" choice, the model stays FULL_TRADING with WARN lines.
- He sets the permissions at Binance himself.

**Q2 (SAFETY) Re-create the phone WireGuard peer before GO LIVE**, with one block (RS8), because its keys were pasted in chat.
[Yes. Also remove phone SSH (tcp 22) and keep only the portal 8443.]
- The QR goes straight to the phone and is never pasted.

**Q3 Live lock.** Real money only after all 20 phases and the hardening round (`phase.live_requires` 20).
[Yes. Readme :154 "when the program is complete".]

**Q4 Updates while LIVE.**
[UPDATE_HOLD: new entries pause for the 2-5 minutes plus a 10-minute check, protection stays, and LIVE resumes by itself after the health gates. No GO LIVE press.]
- The alternative: STOP LIVE before every update, then one press.

**Q5 (SAFETY) Resting entries in LIVE** (Limit GTC/GTD, Post-Only), for the AI and for his manual orders.
[No, until a pre-placed exchange-side stop is proven.]
- Proving it is drill DR-9: one minimal live test that he runs himself, on his yes.
- Until then, LIVE entries are capped-market, IOC, FOK, or conditional entries held by the program.

**Q6 (DOWNLOAD) Two Arabic fonts for the portal** (IBM Plex Sans Arabic and Noto Naskh Arabic, SIL OFL, about 1-2 MB with their licences, from their official repositories).
[Recommended, but waits for his explicit yes. System fonts until then.]

**Q7 His manual orders follow the same staged allocation** (the ladder step) and the same limits as the bot's.
[Yes.]

**Q8 Router-side e-mail.**
[Yes. A SECOND app password of the same sender mailbox, stored in RouterOS `/tool/e-mail`, so the router can e-mail "NVMe missing: unplug all power 1 minute", "router restarted" and "container unhealthy".]
- That password is visible to RouterOS admins and in exports, like the vault key env.
- It can be revoked alone.

**Q9 An external heartbeat** (healthchecks.io free plan, alert by e-mail; the only way to learn that power or the internet is down).
[Yes. He creates the account and types the ping URL at the shell. Off until then.]

**Q10 Portal TLS by a small private CA** made once in the container, with its root installed on the laptop and the iPhone.
[Yes.]
- The alternative: keep the self-signed leaf and check the fingerprint once.

**Q11 (DOWNLOAD) Pin the Debian packages of image builds to snapshot.debian.org** (a new download host).
[Not now. A recorded package list and a reviewed diff on every rebuild. Snapshot pins on his yes.]

**Q12 Apply the archive-mirror and recorder fixes on the router now** (LA-1, LA-2):
- resume at start;
- atomic manifest;
- re-fetch by LastModified;
- quarantine files without a checksum;
- prune daily files after the monthly file verifies;
- the recorder's atomic day rollover and gap row.
[Yes. The lead does it over SSH between fetch runs.]

**Q13 (SAFETY, purchase) A UPS** (an APC line-interactive unit; PSU1 on the UPS, PSU2 on the wall), linked to the router by USB, so the containers stop cleanly at 15 minutes of runtime left.
[Strongly recommended.]
- A PLP NVMe (for example a Kingston DC2000B) is optional later.

**Q14 Do not back up the AI login folders.** He signs in again from the portal after a disk loss, a few minutes per brain.
[Yes.]

**Q15 A brain CLI that breaks under the new system-call filter stays DISABLED,** rather than the filter being widened.
[Yes.]

**Q16 His conditional manual entries** (stop-limit and similar, used to open a position) are held by the program and fire only while the router is up. They are protected right after the fill.
[Yes.]

**Q17 He may close a brain-managed position from the portal.** Widening its stop stays impossible.
[Yes.]

**Q18 The Binance key and its 90-day expiry.**
[E-mail countdown at 30, 14, 7, 3 and 1 days. Ask his ISP for a static IP and allow-list it on the key as the permanent fix (optional).]
- The 90-day rule comes from user reports and is UNVERIFIED.

**Q19 Paired-device cookies.**
[30 days idle, 180 days maximum, then re-pair with a code from the laptop.]

**Q20 Display.**
[Riyadh time, with the UTC trading-day reset shown as 03:00 Riyadh. Latin digits 0-9. Trade page dark, other pages light.]

**Q21 Off-router backups.**
[A daily encrypted file he downloads from the portal to his phone or laptop, with a weekly e-mail reminder.]
- Option later: automatic upload to a storage bucket with a write-only key.

**Q22 Dedicated vendor accounts for the brains** (at least a separate Google account for Gemini/agy, because its token scope is UNVERIFIED).
[Recommended. His current accounts stay until he chooses.]

========================================================================
## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
========================================================================

**Binance:**

| Item | Settled by |
|---|---|
| Whether Binance accepts a closePosition STOP_MARKET algo order while flat | DR-9, his own minimal live test, on his yes (FN29) |
| Whether a closePosition stop is auto-cancelled after a TP closes the position | the same drill; S6 cancels orphans by id meanwhile |
| The 90-day expiry of trading keys without an IP allow-list, and a documented expiry field in apiRestrictions | FN16 reads the official apiRestrictions page; his API Management page |

**RouterOS 7.24.5 syntax and behaviour** (all settled by RS0 `/console/inspect` and a same-version dry run of upgrade.rsc, FN33/FN35):
- the `running` and `stopped` flag names in find;
- `/container/set name=` and `interface=` on a stopped container;
- `/system/ntp/client` status values;
- whether container add with `file=` needs the ftp policy;
- whether `:execute` survives closing WinBox;
- whether `/container/remove` deletes the root-dir;
- the trust store for `/tool/e-mail certificate-verification=yes`;
- whether RouterOS logs `/tool/e-mail` failures with secrets.

**Other RouterOS and hardware items:**

| Item | Settled by |
|---|---|
| What RouterOS does with `start-on-boot=yes` when the NVMe is missing (errors, or folders created on NAND) | moot under C24; checked once in DR-4 |
| Whether env values appear in /export, the binary backup or /system/history | throwaway canary probes V1, V2, V6 (FN22) |
| APC UPS over USB with the RouterOS APC smart protocol, and the field names of `/system/ups/monitor` | RS9 when the UPS arrives (DR-6) |
| Flush honesty of the SanDisk SSD Plus | DR-2 (12 cuts) |
| The time from power restore to RUNNING | DR-1 |
| Whether a UPS-empty cold start latches the NVMe | DR-6 |
| The mount options RouterOS uses for nvme1 (barrier, data mode) | FN23 reads /proc/self/mountinfo on the router at FN35 |
| Kernel 5.6.3 backports, and the seccomp and io_uring behaviour of Bun, Node and Codex under ENOSYS | B12 canaries under the ai filter (FN18, FN35); `enosys` in trixie at image build (fallback assembler) |

**Phone and portal:**

| Item | Settled by |
|---|---|
| iOS Safari trust of a private CA with an IP SAN; the `__Host-` cookie prefix on an IP host; SSE through WireGuard | his phone pairing test at FN35 |
| Portal CPU, memory and loop lag on the CCR2116 | FN14 probe, FN35 measurement |
| The arm64 latency of RiskEngine.evaluate for a manual intent | FN6 arm64 probe |
| The ACCOUNT_UPDATE field list (no liquidation price as recalled) | FN3 reads a real event after the key exists |

**Build and runtime:**

| Item | Settled by |
|---|---|
| Starlette TestClient with httpx2 instead of httpx | FN2 |
| `rewrite-timestamp` with Docker Desktop's containerd store, and bit-identical rebuilds | FN30 two no-cache builds |
| `compression.zstd` in the Python 3.14 base | FN32; lzma otherwise |
| The SQLite version linked by Python in the image (RD-Q-58 grade) | FN23 records it; the grade must be decided before V19 |

**E-mail:**

| Item | Settled by |
|---|---|
| Gmail app-password availability and the consumer sending limit | FN34 e-mail setup step with his account |
| Whether healthchecks.io can alert by e-mail on the free plan | RS10 setup (Q9) |

**Archive:**

| Item | Settled by |
|---|---|
| That the router copy of mirror.py and start-recorder.sh equals .cache/archive and .cache/recorder | LA-1 diffs them over SSH before changing anything |
| Whether re-published archive files changed in content or only in upload time | LA-1 keeps the old file until the new one verifies, and logs both sha256 values |
