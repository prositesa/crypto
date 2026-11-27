# PHASES 17-20: PORTAL, SECURITY HARDENING, CRASH RECOVERY, ROUTER DEPLOYMENT. IMPLEMENTATION PLAN

Planner, 2026-10-15 (late evening). Read-only run: this file is the only file written. No product code, no git write, no download, no SSH, no router access, no Binance API request.
Network used by the planner: 1 public S3 listing of data.binance.vision (zero API weight) and 3 reads of MikroTik documentation.

Inputs merged:
- five investigator reports: requirements, portal, security, crash recovery, deployment;
- the existing designs and every amendment at their end:
  - .cache/p4-design, p5-design, brain-design, learning-design, linux-design, p10-design, p12-design;
- the decision files docs/spec/readme-answers.md and docs/spec/RULES-PRECEDENCE.md (working tree, 2026-10-15);
- the two mockups Main.dc.html and Trade.dc.html.

IMPORTANT FOR EVERY READER:
- Four user decisions were recorded AFTER the investigator reports were written. They override the reports wherever they differ (section 3):
  - readme rows 156-159;
  - RULES-PRECEDENCE line 44;
  - P4 AMENDMENT 4;
  - P5 AMENDMENT 3.
- What those decisions say:
  - GO LIVE is ONE press, with no typed phrase.
  - LIVE survives restarts and power cuts.
  - The money ladder climbs by itself.
  - Alerts reach him by E-MAIL (not Telegram).
- Readme line numbers in this plan are the CURRENT ones. The rows moved by 1-5 lines since the reports were written.

Tags used for evidence:
- DOC: official page.
- REPO: path:line.
- LIVE: a measurement.
- MEM: the user's project memory file, which records router measurements that are not in git.
- UNVERIFIED: not yet confirmed; the reason is given.
- ESTIMATE: arithmetic.

========================================================================
## 1. ملخص للمستخدم
========================================================================

**جواب سؤالك عن بيانات أرشيف باينانس:**
- التاريخ القديم يتحمّل مرة وحدة بس.
- اللي تشوفه الحين (حصر الملفات) هو كتابة قائمة بكل الملفات قبل التنزيل، عشان لو انقطع يكمل من مكانه. ومرحلة التاريخ الأولى فيها حوالي 88 ألف ملف (حوالي 61 جيجا).
- بعد ما يخلص، يشتغل تحديث ليلي صغير لحاله يضيف ملفات الأيام والأشهر الجديدة بس (حوالي 0.15 جيجا باليوم). ما تحتاج تسوي شي.
- التداول نفسه ما يعتمد على هذا التحديث، لأن البرنامج يسجل السوق الحي بنفسه. الأرشيف للاختبارات بس.
- تحققت اليوم من شيئين بصلحهم:
  1. باينانس أحيانًا تعيد رفع ملفات قديمة. مثلًا ملف البيتكوين لشهر 5 من 2022 انرفع من جديد في أغسطس 2024. النسخة الحالية ما تنتبه لهذا إذا بقي حجم الملف نفسه.
  2. لو انقطعت الكهرباء أثناء التنزيل الأول، النسخة الحالية ما تكمّل إلا الساعة 5:30 الفجر بتوقيت الرياض، وتعيد الحصر من البداية. الملفات المكتملة ما تتنزل مرة ثانية.
- وبحذف الملفات اليومية لأي شهر بعد ما يوصل ملفه الشهري ونتأكد منه.

**وش تعطيك المراحل الأخيرة (17 إلى 20):**
- **البوابة كاملة بالعربي**، تفتحها من لابتوبك في البيت أو من جوالك عبر WireGuard بس. فيها:
  - حسابك الحقيقي في باينانس فقط: الرصيد، المراكز، الأوامر، والربح والخسارة بعد كل رسوم باينانس والتمويل؛
  - صفحة تداول مثل باينانس لكل الأزواج (823 زوج)، وكل أمر يمر على محرك المخاطر وحدودك؛
  - صفحات العقول ونقاشها ودستورها ومراجعتها لأخطائها؛
  - مركز التعلّم، ومختبر الاستراتيجيات بنتائج بوحدة المخاطرة والنقاط، مو كرصيد؛
  - صائد الارتفاعات والفرص الفائتة؛
  - رقم الـ 10,000 دولار اليومي للعرض بس.
- **زر GO LIVE ضغطة وحدة.** أزرار الإيقاف والطوارئ وإغلاق الكل ظاهرة دايمًا.
- **إيميل لك عند كل شي يحتاجك:**
  - عقل يبي تسجيل دخول؛
  - مفتاح باينانس قرّب يخلص؛
  - توقف ينتظر قرارك؛
  - الكهرباء انقطعت ورجع البرنامج؛
  - وملخص يومي وأسبوعي.
- **الحماية:** فحوص أمان، استرجاع تلقائي بعد انقطاع الكهرباء، نسخ احتياطي مشفّر تنزله لجوالك، وتحديثات ترجع تلقائيًا للنسخة السابقة لو فشلت.

**وين يشتغل كل شي:**
- كله على الراوتر، في حاويتين:
  - الأولى فيها البرنامج والمفتاح المشفّر والبوابة.
  - الثانية فيها العقول، بدون أي مفتاح أو كلمة سر.
- أوامر وقف الخسارة تنحط على سيرفرات باينانس نفسها، فتحمي مراكزك حتى لو الراوتر طافي.

**بصراحة:**
- من البيت، البرنامج يشوف الحركة بعد حوالي 0.15 ثانية، وأمره يوصل بعد حوالي 0.3 ثانية. الحركات الأقصر من نص ثانية ما نلحقها.
- صفحة التداول اليدوي أبطأ من تطبيق باينانس نفسه.
- لو انقطعت الكهرباء أو الإنترنت، الراوتر ما يقدر يرسل لك شي، إلا عن طريق خدمة خارجية اختيارية.
- القرص أحيانًا ما يرجع بعد انقطاع الكهرباء إلا إذا فصلت الكهرباء دقيقة كاملة، والحل جهاز UPS.
- ولا شي يضمن ربح.

**أسئلة.** الافتراضي يُعتمد إذا ما قلت غير كذا:
1. مفتاح باينانس الجديد: قراءة وعقود آجلة بس، وكل الصلاحيات الثانية مقفلة. (نعم)
2. تعيد إنشاء مفتاح WireGuard للجوال قبل التداول الحي، بأمر واحد، لأن مفاتيحه انكتبت في المحادثة. (نعم)
3. التداول الحي يفتح بعد اكتمال المراحل الـ 20 كلها وجولة الفحص الأخيرة. (نعم)
4. التحديث وقت التداول الحي يوقف الصفقات الجديدة دقائق، ويرجع لحاله بعد نجاح الفحوص بدون ضغطة منك. (نعم)
5. أوامرك اليدوية اللي تنتظر بالسعر ممنوعة في الحي، حتى نثبت أن الوقف ينحط قبلها. (نعم)
6. تنزيل خطين عربيين مجانيين للبوابة، حوالي 2 ميغا. هذا يحتاج موافقتك الصريحة.
7. خدمة خارجية مجانية ترسل لك إيميل لو الراوتر انطفى. أنت تسوي الحساب بنفسك. (نعم)
8. شراء UPS ويتوصل بالراوتر بسلك USB. (موصى به بقوة)

========================================================================
## 2. WHAT I CHECKED MYSELF (with evidence)
========================================================================

### 2.1 Decisions (REPO, working tree)

**docs/spec/RULES-PRECEDENCE.md:44 (M§77 amended):**
- GO LIVE is "ONE press of the GO LIVE button, once; no typed phrase".
- The listed facts are displayed next to the button.
- The press survives restarts (P5 AMENDMENT 3).
- :18-19 still void: second factor, and package lines beyond the M§77 items.
- :30: the live lock is a development safety only.

**docs/spec/readme-answers.md, current line numbers:**

| Line | Row | What it settles |
|---|---|---|
| 135 | real account only | |
| 136 | Trade page | |
| 138 | 24/7, net of costs, 10,000 USD benchmark for display | |
| 141 | learning defaults | manual trades excluded |
| 144-145 | speed and two speeds | |
| 150-151 | | fast path armed by the brains; nothing trades without the brains |
| 153 | archive approved | claims "old months never change"; the nightly sync is started by start-recorder.sh |
| 154 | live from the first day | |
| 156 | start it and forget it | alerts for every item that needs him; fail safe when unanswered |
| 157 | automatic ladder | Binance key 90-day countdown from apiRestrictions createTime |
| 158 | one press of GO LIVE | LIVE survives restarts; automatic resumes; 30% total-loss stop; human-only stops re-alerted every 6 h |
| 159 | alerts by E-MAIL | SMTP+TLS from a separate sender mailbox (Gmail app password in the vault); urgent items re-sent at most every 6 h; queue and banner on failure |
| 160 | P5 U1-U13 defaults | U2 resting entries PAPER/SIM only; U6 re-create the WireGuard phone peer before GO LIVE; U9 dead-man switch off; U10; U11 |
| 161 | brain defaults | memory vps 5/6 GiB, brain 3/4 GiB |
| 162 | a brain that is down must not cost the opportunity | |
| 164 | every pair | |
| 165 | NVMe is the only disk | |
| 166 | WireGuard | he declined rotation at that time |
| 167 | light console style | |

**Key-permission rows:**
- :78: keep all trading permissions on the key; withdrawals, internal transfer and portfolio margin OFF.
- :103: Vanilla Options and FIX kept on the old key.
- :116: the laptop key is replaced by a new key made inside the container.

### 2.2 Existing designs (REPO .cache)

**p4-design/PLAN.md:**
- AMENDMENT 1 (:1526-1540): liquidity limits; manual orders through the same engine.
- AMENDMENT 3 (:1553-1561): authority_ref; MANUAL book exempt.
- AMENDMENT 4 (:1563-1572): automatic resumes, the 0.30 total-loss hard limit, and the HUMAN-only list: STOP LIVE, ENGINE_FAULT, reconciliation mismatch, liquidation, withdrawals, key or account change, total-loss stop.

**p5-design/PLAN.md:**
- LiveGate condition (1) `live_lock_open(passed, 19)` and (7) the MANUAL paired-device request (:579-586).
- The 4.3 verb table (:589-610).
- WRITE_TABLE and the refused-by-name list (:612-628). It has no priceMatch; batchOrders, positionMargin, countdownCancelAll and /sapi are refused.
- C-12/C-13 (:166-175): COIN-M has no GTD; GTX takes a Guard TTL.
- C-16 (:187-190): supervisor auto-trigger is Phase 19.
- C-22: closePosition stop first.
- C-30: manual intake and symbol lock.
- D13 (:885): "withdrawals or transfers enabled: HALTED".
- 7.6 start sequence S0-S11 (:891-917) and 7.7 procedures (:919-938).
- E16 and E17 (:1567-1650); HO17-01..05 and HO19-01..04 (:1807-1818); U2-U13 (:1910-1952).
- AMENDMENT 3 (:2023-2030): durable lva_, no phrase, a press accepted only from the GO LIVE page with the fresh package hash, ladder automatic.

**linux-design/PLAN.md:**
- L9 (:425-470): uids, supervisor, watchdog 60 s, clock gate, self-signed ECDSA certificate.
- L10 (:482-505): activate refused while live_authorized.
- L12 (:586-623): HSTS listed; GO LIVE disabled.
- D-15 keep (:639); user action "Reading + Futures only" (:645).
- R3 (:680-681): `start-on-boot=yes`, memory 6/8 GiB.
- AMENDMENTS 2-4 (:749-776).

**brain-design/PLAN.md:**
- Topology (:146-181): uids 1101-1109; brain.sock; egress blocks the LAN, WG, vps and Binance.
- BR container add with `start-on-boot=yes` (:271).
- brain.* verbs (:447-451).
- B11 (:1136-1193): says "templates"; no template engine is locked.
- Hand-offs (:1432-1441).

**learning-design/PLAN.md:**
- Section 13 portal pages and the learn.* verb table (:1544-1583).
- LE14a/LE14b (:825, :834, :1438-1441).

**p10-design/PLAN.md:**
- OP14 views and the MissReason set (:1856-1907).
- Runtime cost (:2300-2360).
- AMENDMENT 1 (:2440-2446).

**p12-design/PLAN.md:**
- H-9 read verbs (:584).
- BT21 ladder keys (:1325).
- Runtime cost (:1405-1440).
- AMENDMENT 1 (:1523-1531): GO LIVE "as soon as every phase through 19 passes"; readiness informational; ladder automatic.

### 2.3 Code (REPO at HEAD 6ef8fe1)

- src/trader/config/keys.py:
  - :82 LIVE_LOCK_PHASE = 19, :84 PHASE_COUNT = 20;
  - :289-295 `phase.live_requires`, default 19, range 19..20;
  - :667 the key model default is SINGLE_KEY_FULL_TRADING.
  - The SINGLE_KEY_FUTURES model already exists (src/trader/admin/vault/commands.py:90-91).
- src/trader/config/deferred.py (HEAD):
  - deadman.* (:148-150);
  - protect.watch.* 120/60/300 (:177-179);
  - runtime.autostart/restart/heartbeat/power/backup (:210-221);
  - runtime.dash.* including a void stepup row (:230-234);
  - runtime.audit.anchor_interval_min 60 (:245);
  - runtime.disk.min_free_gb 20 and the desktop-era runtime.mem.system_reserve_gib 10 (:252-253);
  - notify.* (:259-264);
  - ui.default_book (:267).
- src/trader/store/store.py:176: `resolve_database_file(settings.path, create=True)`. The writer creates core.db on any empty /data.
- src/trader_dash/__init__.py:1-6: docstring only, and stale ("127.0.0.1, read-only database access").
- deps/locks/dash.lock: fastapi 0.142.2, starlette 1.7.0, uvicorn 0.54.0, pydantic 2.13.5, h11 0.16.0. No template engine. core.lock has markupsafe 3.0.4.
- src/trader/adapters/binance/parse_account.py:352 and src/trader_domain/exchange_models.py:630: apiRestrictions `createTime` is already parsed.
- scripts/linux_gate.py: subcommands gate, arm64, image, lock, run, pytest, tool. The ledger scripts/linux_ledger.json exists. The `container` subcommand arrives with Linux L9.

### 2.4 The archive job behind his question (REPO .cache/archive/mirror.py and .cache/recorder/)

UNVERIFIED: these are the local copies; that they equal the router copy cannot be checked without SSH.

**mirror.py:**
- :16-17 says "Old months never change".
- :67 SYNC_AT_UTC = 02:30.
- :125-131 build_manifest writes stage1.tsv IN PLACE with no fsync.
- :167-171: a file is skipped when its .ok mark exists and the size is equal, so a same-size re-published file is never fetched again.
- :173-176 and :195: a missing .CHECKSUM is accepted as "ok-no-checksum".
- :222-223: sync() rebuilds the stage-1 manifest every night.
- :235-242: loop() sleeps until 02:30 UTC before doing anything.

**start-recorder.sh:**
- It starts only `mirror.py loop`.
- So after a restart, an interrupted stage 1 waits until 02:30 UTC and re-lists every file.

**tape_recorder.py:**
- :86-99: flush with no fsync; compress_old() gzips the previous day, then unlinks the .jsonl.
- :123: down_since starts at process start, so the outage itself is never written as a gap.

**Stage 1 size (MEM line 71):** 87,906 files, 61.5 GB, 16 workers.

### 2.5 LIVE (this run)

S3 listing of `data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2022-0*`. The monthly zips carry these LastModified dates, each long after its month:

| File month | LastModified |
|---|---|
| 2022-01 | 2023-12-18 |
| 2022-02 | 2024-01-08 |
| 2022-03 | 2024-01-08 |
| 2022-04 | 2024-01-08 |
| 2022-05 | 2024-08-20 |
| 2022-06 | 2023-12-20 |
| 2022-07 | 2023-09-21 |

So old archive files ARE re-published. Readme row 153 and mirror.py:16 are slightly wrong.

### 2.6 Mockups (scratchpad portal-canvas/project)

Both files:
- load fonts.googleapis.com and fonts.gstatic.com (lines 11-13);
- have 2 `<script>` blocks.

| | Main.dc.html | Trade.dc.html |
|---|---|---|
| inline style attributes | 137 | 152 |
| inline on* handlers | 2 | 19 |

Other findings:
- Main.dc.html:161 carries the demo-data notice ("مثال متحرك لتوضيح الشكل فقط").
- Trade.dc.html:167 and :410: the leverage slider runs to 125x.
- Trade.dc.html:461: a hedge-mode toggle.

### 2.7 DOC: MikroTik E-mail (help.mikrotik.com/docs/display/ROS/E-mail, read today)

`/tool/e-mail` properties:
- address, port;
- tls = no | yes | starttls ("yes" sends STARTTLS and drops the session without TLS);
- user, password (marked sensitive), from, vrf;
- certificate-verification = yes | yes-without-crl | no, default no.

`/tool/e-mail/send` takes to, subject, body and tls. So the router itself can send the alerts that only the router can see, for example "NVMe missing", over STARTTLS.

### 2.8 MEM, contradiction found

- MEM line 44 says "CCR2116 has NO USB port".
- But readme row 114 (and MEM line 21) record the WD USB HDD mounted at `usb1` on this router.
- So a USB port exists, and the APC UPS can be linked by USB (RouterOS /system/ups). The lead should correct the memory note.

### 2.9 Measured facts reused (computed task, LIVE 2026-10-15)

- Router to fapi: about 288 ms per request round trip; CloudFront edge 105 ms.
- Clock offset: about 75 ms.
- NVMe fsync p99: 0.56 ms.
- Round-trip cost: about 12 bps on BTC and about 35 bps on the median perpetual.
- Power-cut test (MEM line 42): after a dirty restore the NVMe stays absent until a 1-minute full power-off.

========================================================================
## 3. CONFLICTS AND HOW THEY ARE RESOLVED
========================================================================

Rule: the existing designs win, unless the user's later decisions say otherwise. Each item names the winner.

### 3.1 Settled by the user's LATER decisions (they override the reports)

**C1 Restart pauses LIVE versus non-stop trading**
- Sources: requirements K1, crash Q1/STANDING_RESUME, deployment D-P20-8, P5 U12/D-15, Linux :639.
- WINNER: readme :158, P5 AMENDMENT 3 (:2025-2028), P4 AMENDMENT 4.
- The LiveAuthorization is durable and survives restarts and power cuts.
- After a restart, LIVE resumes by itself once the start sequence passes, and he gets a notice.
- The crash report's STANDING_RESUME record and checkbox are DROPPED. Its checks become the resume predicate of FN25:
  - reconciliation clean;
  - every position VERIFIED protected;
  - clock usable;
  - quick_check ok;
  - EmergencyJournal merged;
  - the same limit-set hash, account fingerprint and key fingerprint;
  - no HUMAN-only trip pending.
- No outage-length bound, because he decided against waiting.
- New in this plan: a CRASH_LOOP (more than 10 crashes in 1 h, L9) is classed as ENGINE_FAULT, which is already HUMAN-only in P4 AMENDMENT 4.

**C2 The typed phrase LIVE TRADING CONFIRMATION**
- Sources: requirements P17-24, portal, security SH07, P5 4.3 and E16 LG-3.
- WINNER: RULES-PRECEDENCE:44 and P5 AMENDMENT 3 (:2030).
- GO LIVE is one press on the GO LIVE page.
- The page DISPLAYS exactly the 8 M§77 facts.
- The press is accepted only with that page's fresh package hash.
- Every "phrase" test and mutation is replaced by:
  - "a press without the fresh package hash is refused";
  - "a press from any other route is refused".

**C3 Alert channel**
- Sources: crash and deployment reports (Telegram), RD-Q-44 (no off-PC alerts), readme :157 (Telegram default).
- WINNER: readme :159 (e-mail).
- The program sends SMTP over STARTTLS from core (FN12).
- The router itself uses `/tool/e-mail` for the alerts only it can see (FN33; DOC 2.7).
- There is no Telegram, no Web Push and no service worker.

**C4 Ladder steps**
- Sources: requirements P17-26 "typed step", readme :156 "his tap".
- WINNER: readme :157-158, P12 AMENDMENT 1 last bullet.
- Steps up are automatic: code criteria, and no objection from the brains.
- Steps down are immediate.
- The portal shows the step, the evidence, a notice with Undo (a step down), and a ladder Freeze switch (readme :157).

**C5 Amounts in alert messages**
- Source: deployment report proposed R units only.
- WINNER: readme :159: results are included by default, and amounts can be switched off (`notify.include_amounts` true).

### 3.2 Safety items where the decisions differ; resolved here, and asked again in section 9

**C6 Permissions of the NEW Binance key made in the container**
- The sources differ:
  - his rows :78 and :103 kept every trading permission, plus Options and FIX, on the OLD laptop key;
  - Linux plan :645 and the computed task say Reading + Futures only for the new key.
- RESOLUTION: the new key is a new object, so this is asked once (Q1).
- Default: Reading + Futures only, with every other permission OFF. The key model row is `sec.exchange_key.model` = SINGLE_KEY_FUTURES.
- Reason: his trading scope is futures only (readme :80-89). With Spot/Margin plus Universal Transfer, a stolen key can pull spot and funding balances into futures and lose them.
- If he keeps everything, the model stays SINGLE_KEY_FULL_TRADING with its WARN lines.
- P5 D13 (:885) is clarified:
  - "transfers enabled" means `enableInternalTransfer` (always FAIL);
  - any permission that FLIPS from its GO-LIVE baseline also counts.
  - A Universal Transfer permission that was already ON and displayed on the GO LIVE page stays WARN, not HALTED.

**C7 The WireGuard phone peer**
- U6 (row :160) says re-create it before GO LIVE; row :166 says he declined rotation at that time.
- RESOLUTION: the code cannot see RouterOS peers, so it adds no gate.
- The pre-live page shows a permanent WARN with the exact block RS8.
- It is asked again (Q2). Default: re-create, and drop phone SSH.

**C8 Live lock at 19 or 20**
- Sources: keys.py:289-295, P5 LiveGate (1), P12 AMENDMENT 1 "through 19".
- Readme :154 says GO LIVE opens "as soon as the program is complete and passes its tests (M§84)", and M§84 has 20 phases.
- RESOLUTION, his words win (Q3): FN0 sets the registered default of `phase.live_requires` to 20, with the range unchanged. LiveGate reads the key instead of a literal 19.
- So backups, the restore drill, update rollback, e-mail alerts and the final hardening round all exist before real money.

**C9 Updates while LIVE**
- L10 :493 refuses activation while live_authorized. With a durable lva_, that would force STOP LIVE and a new GO LIVE press for every update.
- RESOLUTION (Q4): activation first moves LIVE to UPDATE_HOLD:
  - entries are blocked and our resting entries cancelled by id;
  - protection is kept;
  - the lva_ is KEPT.
- After health gates G1-G8 and the 10-minute stability window, LIVE resumes through the same path as after a power cut. A rollback resumes the same way.
- STUCK_SAFE means human. Each deploy is still approved by him in chat (D3).

**C10 Resting entries**
- U2 says PAPER/SIM only and "ask again at the M§77 screen", which no longer asks anything. The Trade page shows GTC and Post-Only "like Binance".
- RESOLUTION: U2 is KEPT for LIVE, for AI and manual orders alike (Q5).
- LIVE entries are:
  - a price-capped Market (marketable LIMIT IOC);
  - Limit IOC;
  - Limit FOK;
  - conditional entries held locally by core, which fire only while the router is up.
- GTC, GTD and Post-Only are greyed in LIVE with the reason.
- This is revisited only after drill DR-9 proves a pre-placed closePosition stop. DR-9 is a minimal live test that he runs, on his yes.
- Reason: a resting entry that fills during an outage has no stop. Its isolated margin is at risk for the whole outage. With 4 cuts a month and the NVMe latch, that is real.

### 3.3 Trade-page conflicts (the existing designs win)

**C11 A manual entry without a stop-loss.** WINNER: P4 NO_STOP (:960) and M§24. The stop-loss is mandatory for every opening or adding order. Take-profit is optional, up to 3.

**C12 Mockup leverage 125x, Cross by default, hedge toggle.** WINNER: P4 limits (leverage 5; TradFi and COIN-M 3; allowed_margin_types [ISOLATED]) and P5 U10.
- The slider max is min(his limit, family cap, bracket). The value travels in the intent as a ceiling.
- Cross is greyed unless his limit allows it.
- Position mode is read-only.

**C13 BBO.** [SIMPLIFIED by RULES-REVIEW-20261120 #44: BBO comes in a later version of the manual Trade page.] WINNER: P5 WRITE_TABLE (no priceMatch). The portal fills the LIMIT price from bookTicker at the click (best opposite or best same side). No exchange priceMatch.

**C14 Unsupported Binance options.** WINNER: P5 refused-by-name list.
- Binance TWAP is a /sapi algo order.
- Scaled orders need batchOrders.
- Reverse cannot be done in one step in one-way netting.
- RPI time in force, hedge mode, multi-assets mode, position margin and auto-add margin are refused.
- All of these are shown in a "غير مدعوم" list with the reason.
- SIMPLIFIED by RULES-REVIEW-20261120 #44: the manual order options that come in a later version (Trailing, Amend, Take-Profit types used as an entry, the separate Reduce-only choice, BBO) are listed there too until then, with the reason that they come later.

**C15 Fonts and inline code in the mockups.** WINNER: L12 and H2 "no external URL", plus a strict CSP.
- Fonts are bundled only on his explicit download yes (Q6); the system font stack is used until then.
- Every inline style becomes a class, and every inline handler becomes addEventListener.

**C16 Demo data (Main.dc.html:161).** WINNER: row :135. No demo dataset ships; a static test checks it.

**C17 B11 / full portal (superseded for P17 by PORTAL-REACT-TS-20261108).** Early pages retain their implementation until accepted migration. Full P17 uses static React+TypeScript bundles and escaped React text nodes through existing JSON/SSE APIs; no server template engine or jinja2 requirement.

**C18 Chart library (historical; superseded within the chart scope by EXTERNAL-COMPONENTS-20261107 below).** The former own-Canvas-only rejection is replaced by qualified, locally packaged Lightweight Charts with attribution; custom unsupported visuals remain.

**C19 Offline view on the phone.** The crash report proposed a PWA with a service worker; the portal report refused one.
- RESOLUTION: no service worker. It would show stale balances, and it needs a trusted context.
- The offline copy lives in his MAILBOX instead. The recovery e-mail and the daily e-mail carry the "if the router dies now" table: each position, its Binance stop and take-profit prices and ids, and the time of the read.

**C20 HSTS (L12).** RFC 6797 8.1.1: no effect on an IP-literal host. It is not required, and there is no :80 listener. Trust comes from a private CA (Q10) or the fingerprint check.

**C21 TLS: self-signed leaf (L9) or a private CA.** RESOLUTION: a private CA (Q10 default) in FN17. The leaf is renewed by root. If he declines, the L9 self-signed leaf stays.

**C22 Closing one position.** P5 4.3 has no single-position close verb, but the P5 HO11 CLOSE primitive exists.
- RESOLUTION: a new risk-reducing verb `orders.manual.close` for ANY book.
- Exit reason MANUAL_CLOSE. It never waits for a brain, and it works whatever live_authorized is (like emergency.close_all).
- Widening an AI position's stop by hand stays impossible.

**C23 Manual orders and the ladder allocation.** RESOLUTION (Q7, default yes): the same engine clips manual sizes through the staged allocation. His manual losses count toward the shared daily-loss and drawdown limits, and the preview says so.

### 3.4 Deployment and recovery conflicts

**C24 start-on-boot.** Linux R3 (:680) and brain BR (:271) say `start-on-boot=yes`. WINNER: MEM line 42 and the NVMe latch. Both containers use `start-on-boot=no`, and the RouterOS script starts vps, then brain.

**C25 Memory.** R3 says 6/8 GiB. WINNER: C30 and row :161: vps 5/6 GiB, brain 3/4 GiB (6/7 with the local model).

**C26 uids.** P12 left the lab unnumbered, and the security report left tape unassigned. RESOLUTION:

| uid | Name | Role |
|---|---|---|
| 1004 | scout | P10 |
| 1005 | lab | P12 lab jobs and SIMULATION |
| 1006 | tape | recorder and archive sync; public data only, no key, no core.sock |

**C27 tool.sock for uid 1000 (P5 E18).** Once the brains run in trader-brain over brain.sock, it is RETIRED (FN18). trader 1000 ends with zero socket access.

**C28 Backups.**
- Phase 19 (AR-P-19 restore drill, ARCHITECTURE.md:363): local snapshots, the restore tool and the restore drill (FN27).
- Phase 20: the off-router encrypted export (FN32).

**C29 Audit anchors.** The reports proposed a laptop pull or the RouterOS log. RESOLUTION, both:
- a CHAIN_ANCHOR line goes to stdout, and so into the RouterOS log;
- the daily e-mail carries the chain heads, so they sit outside the router in his mailbox.

**C30 Desktop-era deferred keys.**
- runtime.restart.interval_s 60 and count 3 lose to the L9 supervisor policy (backoff 1-300 s; CRASH_LOOP above 10 an hour).
- runtime.dash.session_idle_timeout_min is replaced by the device-cookie lifetimes.
- runtime.dash.stepup_validity_s and runtime.mem.system_reserve_gib are retired.
- ui.default_book is void for every account view (row :135).

**C31 snapshot.debian.org pins.** Deployment said yes; security said not now. RESOLUTION: it is a new download host, so it needs his explicit yes (Q11).
- Default now: a dpkg manifest in the image, and a reviewed diff on every rebuild.

**C32 Watchdog action.** All reports agree: `core --emergency STOP` only (cancel entries, keep verified stops, reduce-only close of unverified positions). Never CLOSE_ALL by itself, and never a hedge.

**C33 Binance dead-man switch countdownCancelAll.** It stays OFF (U9). The "dead-man VIEW" is a portal page, not this switch.

**C34 Archive mirror.** The current mirror keeps daily files forever (about 3,300 new files a day) and misses same-size re-publications.
- RESOLUTION: the lead applies the fixes in section 6.0 (Q12).
- The lead corrects readme row :153 ("old months never change") and the mirror.py docstring.

**C35 MEM "CCR2116 has NO USB port".** It contradicts readme :114 (usb1 was mounted). The lead corrects the memory note. The UPS is linked by USB (RS9).

**C36 Recorder and mirror run as trader 1000** through a RouterOS `/container/shell` line. RESOLUTION: they become supervisor services under uid 1006 (FN26), with a legacy row until P12 BT4/BT6 replace them.

========================================================================
## 4. ARCHITECTURE SUMMARY
========================================================================

### 4.1 What runs where

**RouterOS (the user configures it):**
- the start script start-trader: waits for nvme1, then NTP, starts trader-vps, then trader-brain;
- the watchdog script trader-watch (every minute);
- trader-alert (`/tool/e-mail`), trader-upgrade (blue/green image swap), stop-trader;
- the UPS monitor;
- WireGuard and the firewall.

**trader-vps** (172.31.0.2, nvme1 only, memory 5/6 GiB). PID 1 is sh, which starts the L9 supervisor (root). Services:

| Service | uid |
|---|---|
| sshd | root, AllowUsers trader deploy |
| core: the only signer, holds the vault on fd 3, sends e-mail | 1001 |
| portal: HTTPS 8443, keyless, no DB handle | 1002 |
| deploy: ForceCommand trader-release | 1003 |
| scout | 1004 |
| lab: per job | 1005 |
| tape: recorder and archive sync | 1006 |
| legacy-tape: the temporary recorder and mirror | 1000, until BT4/BT6 |

**trader-brain** (172.31.1.2, memory 3/4 GiB):
- sshd (deploy);
- runner@<provider> under uids 1101-1109;
- optional ollama.

It reaches core only over brain.sock, and has no vault key ever.

**Binance:**
- exchange-side protection for every position: an algo STOP_MARKET with closePosition first, reduce-only take-profits, an optional trailing stop;
- that protection is the only thing that acts while the router is down.

### 4.2 Packages and files (new or extended)

**L0, pure: src/trader_domain/, no I/O, Decimal only, no clock read.**
- `portal_view.py`:
  - unrealized PnL (USD-M linear; COIN-M inverse in coin);
  - ROE, margin ratio, R multiple;
  - NetPnl split (gross, commission, funding, slippage, net);
  - the trading-day bounds at 00:00 UTC on the exchange-corrected clock;
  - age and staleness state;
  - signed number formatting as (text, isolate) pairs.
- `portal_codes.py`: the fixed Arabic and English text of every RISK, NTC, MODE, SYS, EXCH, LEARN and MissReason code.
- `admin_wire.py` (extended): the schemas of every new verb in 4.4.
- `notify_model.py`:
  - EventKind → message template id;
  - urgency classes;
  - coalescing and repeat decisions;
  - an amount-redaction switch;
  - a never-secret field allow-list.
- `outage_model.py`: boot classification (PROCESS_RESTART, HOST_REBOOT) and OutageRecord.
- `resume_model.py`: the resume predicate after a restart or an UPDATE_HOLD (C1, C9), plus the S13 gap rules for plans and armings.
- `release_model.py`: the activation state machine (INSTALLED, ACTIVATING, HEALTH_WAIT, ACTIVE, ROLLED_BACK, STUCK_SAFE) and the gates G1-G8.
- `backup_model.py`: the snapshot retention choice (keep 4 x 6 h, 14 daily, 8 weekly, 5 pre-activation; cap 50 GiB).
- `guard_view.py`: the "if the router dies now" rows.
- `wizard_model.py`: the 10-step first-run state machine (M§79, Linux).

**Application layer:**
- **src/trader_dash/:**
  - app.py: the route table;
  - security.py: headers, Host, Origin, CSRF and the client allow-list;
  - devices.py: pairing and device cookies;
  - sse.py: the multiplexer, snapshot and resume, coalescing, heartbeat;
  - routes_*.py per page group;
  - static/: html, css, js modules, ar.json, en.json, assets.lock.json.
- **src/trader/admin/api/:** handlers of the new verbs.
- **src/trader/notify/:**
  - outbox.py: consumer and queue table;
  - smtp.py: the ONLY module with an smtplib SCOPE-NET grant;
  - countdown.py: Binance key age.
- **src/trader/sys/:**
  - power/: heartbeat file, boot classification, OutageRecord, on-battery state;
  - preflight/: data-volume anchor, disk durability, key-permission gate;
  - control/: UPDATE_HOLD; resume after restart;
  - recovery/: the store recovery policy and the snapshot job.
- **src/trader/admin/vault/fileformat.py:** the `.tbk1` backup format. It is the only AEAD/HKDF importer (L6), so no new SCOPE-CRED row is needed.
- **deploy/router/:**
  - supervisor rows: scout, lab, tape, legacy-tape; the auto-trigger;
  - entrypoint: layout check, uids 1004-1006;
  - seccomp filter files;
  - trader_release.py verbs: image-receive, backup-pull, activate with gates;
  - routeros/*.rsc: the RouterOS script texts given to him;
  - wrappers: `trader-vault notify set-smtp`, `trader-ctl audit verify`, `trader-vault backup restore`.
- **scripts/:**
  - container_checks.py: new checks C15 onward;
  - router_drills/: the user-run drill kit (stdlib);
  - seccomp_asm.py: the fallback BPF assembler.

**Import rules:**
- trader_dash imports only trader_domain and third-party packages (AR-R-01).
- No cryptography import in dash (AR-B-01-NOCRED).
- smtplib only in trader/notify/smtp.py.
- open_unix_connection only in the L12 module.
- No httpx or websockets in dash.

### 4.3 Interfaces consumed

| From | What |
|---|---|
| Phase 3 | MarketView, CandleStore, hub readiness, the DATA lane WeightBudget, kline weights by limit (1/2/5/10; PHASE3-PLAN:176) |
| Phase 4 | RiskGate.evaluate and dry_run (:1121-1131), Portfolio.metrics (H5-12), live_summary, limits.set (H5-10), the RISK.* codes, automatic resumes and the HUMAN-only list (AMENDMENT 4), NO_BRAIN_AUTHORITY (AMENDMENT 3) |
| Phase 5 | the 4.3 verbs; HO17-01..05 (account.*, orders.list, fills.list, protection.status, recon.report, journal.tail, live.status, risk.status, live.stop, emergency.*, live.go, risk.resume, limits.set, recon.resolve, the IntentIntake MANUAL port, the outbox, golive_package); HO19-01..04 (`core --emergency`, heartbeat non_flat and last_protect_verified_ns, EmergencyJournal, the durability sentinel); the start sequence E13 and the durable lva_ (AMENDMENT 3); the HO11 primitives CLOSE, REDUCE, MOVE_PROTECTION, REPLACE_ORDER |
| Brain plan | brain.* verbs (:447-451), B11 pages, the charter sha256 and the per-brain project (AMENDMENT 3), arming (AMENDMENT 4), HOLD_PROTECTED |
| Learning | learn.* verbs (:1574-1583); LE14b is the Learning Center; LE12 lab bridge; LE13 champion |
| Phases 10-11 | scan.top, arming.state, plans.list, surges.recent, catch_rate, missed.recent, floor_cost (OP14); WatchControl PIN_USER (P10:957-962); the TriggerEngine for locally held manual conditionals; OP4 `!ticker@arr` and `<s>@aggTrade`; OP5 open interest |
| Phases 12-13 | lab.report, lab.jobs, paper.report, paper.gate.status, golive.readiness, live.ladder.proposal (H-9, BT21); promo.live.ladder keys (:1325); BT4 recorder, BT5 importer, BT6 sync |
| Linux | L9 supervisor, status.json, control.sock, certificate; L10 trader-release verbs; L12 pairing and the early pages |

### 4.4 New core.sock verbs (pinned in admin_wire by FN0; handlers by the named task; the audit row is written before the effect)

| Verb | Kind | Peers (uid) | Confirmation | Task |
|---|---|---|---|---|
| market.watch, market.unwatch | lease (at most 2 symbols, 60 s) | 1002 | none | FN1 |
| market.candles | read, DATA lane, capped | 1002 | none | FN1 |
| account.income, account.equity_series | read | 0, 1002 | none | FN1 |
| settings.view | read | 0, 1002 | none | FN1 |
| archive.status, tape.status | read | 0, 1002, 1003 | none | FN1 |
| live.ladder.freeze | risk-reducing | 0, 1002, 1003 | one click | FN4 |
| live.ladder.step_down (the Undo of a step up) | risk-reducing | 0, 1002 | one | FN4 |
| live.ladder.unfreeze | authority | 0, 1002 | typed | FN4 |
| orders.manual.preview | read (dry_run, no reservation) | 1002 | none | FN6 |
| orders.manual.submit, orders.manual.amend [SIMPLIFIED by RULES-REVIEW-20261120 #44: amend comes in a later version] | manual trade (full chain) | 1002 paired | confirmation sheet | FN6 |
| orders.manual.cancel (his own entries, by id) | risk-reducing | 1002 | one | FN6 |
| orders.manual.close (any position, any book) | risk-reducing | 0, 1002 | one | FN6 |
| orders.manual.protect (tighten the stop, add a TP, add a trailing stop) [SIMPLIFIED by RULES-REVIEW-20261120 #44: the trailing stop comes in a later version] | risk-reducing | 1002 | one | FN6 |
| fastpath.off | risk-reducing | 0, 1002, 1003 | one click | FN8 |
| fastpath.on | authority | 0, 1002 | typed | FN8 |
| notify.list, notify.ack, notify.test | read / ack / admin | 1002 | none / none / one | FN12 |
| settings.set (pinned namespaces: notify.*, ui.*, bench.*, runtime.dash.sse.*, runtime.dash.stale_ms.*) | admin | 0, 1002 | tighten one; loosen typed | FN13 |
| security.status, audit.tail, audit.verify | read | 0, 1002 | none | FN13 / FN21 |
| release.status | read | 0, 1002, 1003 | none | FN13 |
| guard.status, outage.list, drills.status | read | 0, 1002, 1003 | none | FN28 |
| system.release.activate, system.release.rollback | authority | 1002 | typed version string | FN31 |
| backup.export (a sealed .tbk1 stream) | read (sealed) | 1002 | one | FN32 |
| wizard.status | read | 0, 1002 | none | FN34 |

**Never:**
- a verb for leverage, margin type, position or asset mode, transfers, or credentials (the SMTP password is set only through the shell wrapper);
- priceMatch;
- any /sapi write;
- any AI path;
- any verb for trader 1000 or ai-* uids;
- settings.set on risk.limits.*, learn.*, brain.*, phase.*, sec.*, exec.*, protect.*, promo.*.

### 4.5 Interfaces handed on

There is no later phase. These go to operations after GO LIVE:
- the pump-hunter catch-rate data for his Tokyo decision (readme :144);
- the provider plugin path (a new provider arrives only as a release);
- the RouterOS update procedure (RS11);
- the drill kit;
- the incident card.

========================================================================
## 5. STANDING LAWS FOR EVERY TASK, AND THE GATE
========================================================================

### 5.1 Laws

**1. Read before starting:**
- this plan;
- the task's sections of the source plans, including EVERY amendment at their end;
- the decision rows cited.

Engineers work ONE AFTER ANOTHER on the same tree. Never touch the brain worktree C:/Users/NSDAA/CRYPTO-brain.

**2. Phase order (M§84, M§85):**
- Phase 17 code starts after Phase 16 passes its verifier.
- Each later phase starts after the previous phase verifier (V17, V18, V19, V20) is GREEN and the user has approved.
- The only early slots allowed are the ones marked "EARLY SLOT" below. Each such task stays read-only towards the exchange.

**3. The exchange:**
- read-only, except through the Phase 5 order manager (ExecEngine after RiskEngine and LiveGate);
- tests use FakeBinance or SimExchange only;
- the production-wiring transport spy keeps zero non-GET requests to any non-loopback origin until the live lock opens;
- no real order in any test, drill or rehearsal, except DR-9, which is his own act on his yes.

**4. Hard limits:**
- class H, AI reach NEVER, accepted from HUMAN only, through limits.set;
- every new key in this plan is class H with AI reach NEVER;
- no task adds an AI path to any core.sock verb;
- no verb for leverage, margin, mode, transfers or credentials.

**5. Secrets:**
- never in code, tests, logs, portal JSON, SSE, e-mail or prompts; tests use canaries;
- the SMTP password, the vault key and the Binance key are typed by him only, at the RouterOS `/container/shell` hidden prompts;
- commands that print a secret are labelled SECRET OUTPUT, run alone, and are never pasted into chat (MEM rule "Isolate secret output").

**6. Honesty in the portal:**
- never a simulated, paper, shadow, lab or hypothetical figure as his money;
- every number carries its age, and a stale number is greyed, never shown as current;
- a missing number is "—" with its reason (M§55, M§73);
- no promise wording (M§83);
- the benchmark is display only.

**7. No downloads** without his explicit yes recorded in readme-answers. This covers fonts, any JS library, jinja2, snapshot.debian.org and the CHR image. Pinned assets carry a sha256 manifest.

**8. Portal code rules:**
- versioned static React+TypeScript production assets with existing JSON/SSE APIs (PORTAL-REACT-TS-20261108);
- escaped React text nodes, no raw HTML/unsafe injection, no inline executable script/style, CSP-compatible external assets;
- the CSP is exact;
- Decimal values travel as strings;
- every write is a POST with Host, Origin and CSRF checks, from a paired device;
- nothing changes state on GET.

**9. Static pins** (verb lists, key registry, code catalogue, SCOPE rows, import-linter contracts) change only in the task that names them. Never widen an architecture table to make a test pass.

**10. Git:** no commit or other git write by engineers. The lead commits only when the user asks.

**11. RouterOS commands:**
- labelled "run" or "do not run";
- checked with `/console/inspect request=syntax path=...` first;
- `policy=` is re-set in the same command as any `source=` edit (MEM gotcha);
- env values are typed by him.

### 5.2 THE GATE (every task leaves it GREEN)

The three legs:
- **(a)** `C:/Python314/python.exe -I scripts/linux_gate.py gate --label FN<n>`
  - Tools (ruff, ruff format, mypy --strict, lint-imports, lock verify) and the full pytest suite in legs A and B.
  - Ledger-exact while scripts/linux_ledger.json exists (set equality, fingerprints, skip ceilings); strict once L7 deletes it.
- **(b)** `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label FN<n>`, for every task marked arm64 (CPU, timing, store, signing, supervisor or release tool). It extends ARM64_SPOT_TESTS where the task says so.
- **(c)** `C:/Python314/python.exe -I scripts/linux_gate.py container --label FN<n>` (from Linux L9), for every task marked container. It runs the image under arm64 emulation with `--pull=never`.

**Mutation discipline:**
- Every listed mutation is applied by a scratch script under .cache/<label>/, one at a time.
- The named test or check must go RED, then the tree is restored and the gate re-run GREEN.
- The verifier of each phase re-runs the whole list twice.
- A mutation that survives is a finding to fix, never a test to delete.

**Do not:**
- retry a failure away;
- raise a skip ceiling;
- add a ledger entry.

A failure that does not reproduce is root-caused.

========================================================================
## 6. TASKS (dependency order; one engineer at a time on the same tree)
========================================================================

Sizes: S up to 1 day, M 1-3 days, L 3-6 days (ESTIMATE).

Every task ends with:
- the gate legs it names;
- its acceptance;
- a short note in its run folder.

### 6.0 Lead actions outside the product tree (no FN number; may run NOW)

**LA-1 Archive mirror fixes on the router** (/data/archive/mirror.py; scratch source .cache/archive/; over SSH, under his standing instruction; Q12):
- (a) On start, `start-recorder.sh` runs `mirror.py fetch 1` at once when `manifests/stage1.complete` is missing, using the EXISTING manifest. The loop runs only for completed stages. This fixes the up-to-24-hour stall and the full re-listing after a power cut.
- (b) Write the manifest atomically: tmp, fsync, rename, directory fsync. Store the row count and the sha256 in the summary, and refuse to fetch on a mismatch.
- (c) Write `stage<N>.complete` only when every row is "ok" or "skip"; failed rows go to a retry list.
- (d) The .ok mark stores the LastModified. A listing with a newer LastModified forces a re-fetch and a re-verify (LIVE 2.5).
- (e) A missing .CHECKSUM puts the file in QUARANTINE, never "ok".
- (f) Listing keys must match `^data/futures/(um|cm)/(monthly|daily)/[A-Za-z]+/[A-Z0-9_]+/(1m/)?[A-Za-z0-9_.-]+\.zip$` and resolve under ROOT.
- (g) After a month's monthly zip verifies, delete that month's daily zips and their marks.
- (h) Optional: SYNC_AT_UTC 15:30, because daily files are published at 08:00-14:00 UTC (deployment report, LIVE).

Do not touch the running fetch while it holds the lock. Deploy between stages, or stop and restart it, since it resumes.

**LA-2 Recorder fixes** (/data/recorder/tape_recorder.py; Q12):
- R-1: atomic gzip rollover (.gz.tmp, fsync, read back, rename, dir fsync, THEN unlink the .jsonl).
- R-2: truncate a torn tail to the last newline on open; fsync once per second.
- R-3: on start, write a gap row from the last record time to the first new message.
- R-4: delay the REST statistics backfill by 120 s or until core is ready.

**LA-3 Correct the decision text:**
- readme row :153 ("old months never change"; add "rarely re-published; re-fetched by LastModified");
- MEM line 44 (the USB port exists);
- the mirror.py docstring.

**LA-4 Before the vault key exists (R4):** sign out and remove the trial AI CLIs and logins under /home/trader in trader-vps (brain Q12, row :161; security SH21). Then check with a names-only scan. This is a SAFETY item; it must be done before R4.

**LA-5 Interim RouterOS start script (RS3-lite):** give him the NTP-wait version of start-trader-vps now. Keep the e-mail line out until FN33 and his e-mail setup.

Every LA step that touches the router is told to him in Arabic before it runs, per the session rules.

------------------------------------------------------------------------
### PHASE 17: THE PORTAL
Needs: Phase 16 V GREEN, so Phases 4-16 exist, including:
- P5 E16/E17;
- B11/B16/B17;
- LE13 and LE14a;
- P10 OP14;
- P12 BT21;
- Linux L12.
------------------------------------------------------------------------

**FN0 Phase 17-20 contract: keys, codes, the L0 display kernel, verb schemas (M; gate a, b)**
- Needs: Phase 16 V. EARLY SLOT allowed for the L0 files only, after P5 E17.
- Files:
  - NEW src/trader_domain/portal_view.py, portal_codes.py, notify_model.py (types only), guard_view.py (types only);
  - EXTEND src/trader_domain/admin_wire.py with the schemas of every verb in 4.4, and the static verb-pin test;
  - src/trader/config/keys.py, registry.py, deferred.py;
  - src/trader_dash/__init__.py docstring; the pyproject comment at :53;
  - tests/unit/domain/test_portal_view.py, test_portal_codes.py; tests/unit/config/test_p17_keys.py.
- Public names:
  - `upnl_linear(qty, entry, mark)`;
  - `upnl_inverse(contracts, contract_size, entry, mark)`;
  - `roe(upnl, initial_margin)`;
  - `margin_ratio(maint_margin, margin_balance)`;
  - `r_multiple(pnl, risk_at_entry)`;
  - `NetPnl(gross, commission, funding, slippage).net`;
  - `trading_day_bounds(exchange_ms)`;
  - `AgeState.of(as_of_ms, now_ms, stale_ms)`;
  - `fmt_signed(Decimal, places) -> FormattedNumber(text, isolate=True)`;
  - `CODE_TEXT: Mapping[str, CodeText(ar, en)]`.
- Keys (all class H, AI reach NEVER; "proposed default, not financial advice, to be calibrated" where they touch money):

| Key | Default |
|---|---|
| runtime.dash.allowed_clients | ["192.168.0.100","10.77.0.2"] |
| runtime.dash.device_idle_days | 30 |
| runtime.dash.device_max_days | 180 |
| runtime.dash.max_devices | 4 |
| runtime.dash.pair_code_ttl_s | 600 |
| runtime.dash.pair_max_failures | 5 |
| runtime.dash.pair_lockout_s | 900 |
| runtime.dash.sse.max_hz_desktop | 5 |
| runtime.dash.sse.max_hz_phone | 2 |
| runtime.dash.sse.heartbeat_s | 5 |
| runtime.dash.sse.client_dead_s | 15 |
| runtime.dash.stale_ms.mark | 3000 |
| runtime.dash.stale_ms.book | 2000 |
| runtime.dash.view_watch.max_symbols | 2 |
| runtime.dash.view_watch.lease_s | 60 |
| runtime.dash.chart.weight_per_min | 120 |
| exec.manual.confirm_dialog | true |
| exec.manual.max_per_min | 20 |
| ui.locale | ar |
| ui.numerals | latn |
| ui.timezone | Asia/Riyadh |
| ui.theme | light |
| ui.trade_theme | dark |
| ui.color_up | green |

  - Notification keys:
    - notify.email.enabled false until set up; notify.email.to (his address; no default; never in the repo); notify.email.from;
    - notify.smtp.host smtp.gmail.com; notify.smtp.port 587; notify.smtp.tls REQUIRE_STARTTLS;
    - notify.urgent_repeat_h 6; notify.include_amounts true; notify.trade_summary_min 60;
    - notify.daily_local "07:00"; notify.weekly_local "SUN 07:00";
    - notify.key_age.notice_days [30,14,7,3,1] counted to notify.key_age.expiry_days 90 (UNVERIFIED expiry);
    - notify.large_loss_r 1.0 and notify.large_profit_r 3.0 (existing deferred rows).
  - Registered from deferred: runtime.heartbeat.interval_s 10, runtime.power.gap_detect_s 30, protect.watch.* 120/60/300.
  - Retired: runtime.restart.*, runtime.dash.session_idle_timeout_min, runtime.dash.stepup_validity_s, runtime.mem.system_reserve_gib.
  - ui.default_book is marked VOID for account views (C30).
  - `phase.live_requires` default 20, range unchanged (C8, Q3). The P5 LiveGate reads the key, not a literal.
- Behaviour:
  - pure functions only;
  - the COIN-M inverse PnL is in coin, with a USD value at the index price;
  - every RISK, NTC, MODE, SYS, EXCH, LEARN and MissReason enum member has exactly one CODE_TEXT row (set equality with the emitters' enums).
- Tests:
  - property tests of the inverse and linear PnL against a Fraction oracle (sign, symmetry, zero at entry);
  - trading-day bounds at 23:59:59.999 and 00:00:00.000 UTC;
  - the catalogue's set equality;
  - key pins and the defaults export;
  - the verb-schema round trips.
- Mutations: the inverse formula sign; a missing code text; a day bound off by 1 ms; live_requires hard-coded 19 in LiveGate.
- Acceptance: GATE (a) and (b) GREEN; defaults export consistent.
- Must NOT: import anything outside trader_domain in L0; add a hard-limit default.

**FN1 Core read verbs and leases for the portal (M; gate a, b)**
- Needs: FN0; P10 OP4 (WatchControl); P5 E17.
- Files: src/trader/admin/api/portal_reads.py; src/trader/sys/service wiring; src/trader/marketdata/candles_read.py (the read-through cache); tests/unit/admin_api/test_portal_reads.py.
- Behaviour:
  - **market.watch:** WatchControl.watch(symbol, PIN_USER, "portal") with a 60 s lease, renewed by an open stream. At most 2 portal symbols. Held and planned symbols are never evicted. market.unwatch releases.
  - **market.candles(symbol, tf, before_ms, limit ≤ 1000):** served from CandleStore. Otherwise REST klines through the DATA lane, using the kline weight tiers (PHASE3-PLAN:176), under runtime.dash.chart.weight_per_min (120) and an LRU cache of 256 pages. A cap breach answers RATE_CAPPED; it never queues unbounded.
  - **account.income(from, to):** cached 60 s (weight 30).
  - **account.equity_series:** reads a minute table that core writes from reconciled account equity. It starts empty; Binance futures history outside /sapi does not exist, so nothing is back-filled.
  - **settings.view:** class-H key values with source, range, label and history.
  - **archive.status / tape.status:** read the status JSON that the tape and archive services write. Until FN26 this is the legacy file set, read-only, and otherwise "UNKNOWN".
- Tests:
  - a property that the governor never exceeds the cap;
  - cache hits;
  - lease expiry releases the pin; the third symbol is refused; held symbols stay;
  - peers (trader 1000 refused; portal allowed);
  - verb pins.
- Mutations: the cap removed; the lease never expires; a portal peer allowed a write.
- Acceptance: GATE (a), (b).
- Must NOT: let the portal reach Binance directly; add any write verb.

**FN2 Portal shell v2 (L; gate a, c)**
- Needs: FN1; L12; B11.
- Files:
  - src/trader_dash/: app.py, security.py, devices.py, sse.py, routes_shell.py;
  - static/: shell.html, core.js, el.js, i18n.js, fmt.js, sse.js, dialogs.js, palette.js, shell.css, ar.json, en.json, assets.lock.json;
  - scripts/deploy/build_bundle.py (content-hashed asset names);
  - tests/unit/dash/test_shell*.py, test_assets_static.py; container checks.
- Headers (exact):
  - `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Cross-Origin-Opener-Policy: same-origin`
  - `Cross-Origin-Resource-Policy: same-origin`
  - `Cache-Control: no-store` on /api; immutable on hashed static files.
  - No HSTS requirement (C20). No :80 listener.
- Request integrity:
  - Host must equal exactly 172.31.0.2:8443, else 400.
  - On writes, Origin must equal exactly https://172.31.0.2:8443, else 403.
  - Sec-Fetch-Site must be same-origin when present.
  - X-Trader-CSRF must equal the synchronizer token bound to the device.
  - Writes must be JSON only (415 otherwise).
  - No CORS headers.
  - The client IP must be in runtime.dash.allowed_clients, EXCEPT /healthz, which has no auth and no details because the router's watchdog calls it from 172.31.0.1.
  - A refusal raises SECURITY_EVENT.
- Pairing and devices (extends L12):
  - the code is 8 base32 characters, single use, TTL 600 s, compared in constant time, stored hashed;
  - after 5 failures, a 15-minute lockout;
  - the device token is 256 bits, in a `__Host-trader_dev` cookie (HttpOnly; Secure; SameSite=Strict; Path=/). If iOS refuses the prefix on an IP host, the fallback is the same attributes without the prefix (UNVERIFIED);
  - stored as SHA-256 in /data/portal (0600);
  - idle 30 days, maximum 180 days;
  - a device list with revoke; a revoke ends that device's SSE within 1 s.
- SSE:
  - ONE multiplexed stream per tab, `GET /api/v1/stream?topics=...`, because Uvicorn h11 is HTTP/1.1 and browsers allow about 6 connections;
  - events carry `seq` and `as_of_ms`;
  - Last-Event-ID resume sends a fresh snapshot, then deltas;
  - coalescing: lists at 1 Hz; the book at 5 Hz desktop and 2 Hz phone; marks at 1 Hz;
  - a heartbeat every 5 s; the client shows a red "لا اتصال بالبوابة منذ ..." banner after 15 s and greys every figure;
  - the client closes the stream when the tab is hidden.
- Shell:
  - the right-side Arabic navigation (section groups as in the portal report §4 G1);
  - a header with the greeting and the live-state chip (RUNNING, UPDATE_HOLD, RECOVERING, WAITING_FOR_YOU with the reason, LIVE_LOCKED, STOPPED);
  - a sticky safety bar: STOP LIVE, the Emergency menu, GO LIVE;
  - a status strip (streams, recon, clock, brains AAL, learning state, fast path, NTC count, weight per minute);
  - a notification drawer;
  - a Ctrl K palette that never offers an authority verb;
  - themes: light by default, Trade dark;
  - i18n ar/en; `dir=rtl`; every number wrapped in `<bdi dir="ltr">` by el.num();
  - Intl with `ar-SA-u-nu-latn-ca-gregory` and Asia/Riyadh;
  - system fonts until Q6.
- Asset rules (static tests over static/):
  - no `http://` or `https://` except the exact SVG namespace;
  - no innerHTML, outerHTML, insertAdjacentHTML, document.write, eval, new Function, or setTimeout with a string;
  - no on* attributes, no inline `<script>` or `style=`;
  - no `type=password` or name~password;
  - no demo dataset;
  - the manifest equals the files (sha256, size, licence).
- Tests: one per header and per refusal; pairing brute force, lockout and replay; the revoke ending SSE; resume after a reconnect; the coalescing rates; staleness states served with ages.
- Mutations: CSRF removed; Origin check removed; Host check removed; SameSite downgraded; lockout removed; an external URL in an asset; innerHTML in a JS file; frame-ancestors removed; the client allow-list bypassed.
- Container check: TLS answers on 8443 from another netns; trader cannot reach core.sock.
- Acceptance: GATE (a), (c).
- Must NOT: load anything from a third party; store a secret; show a number without its age.

**FN3 Account pages: Home, Trading Center, PnL and costs, benchmark (L; gate a)**
- Needs: FN2; P5 HO17-01.
- Files: src/trader_dash/routes_account.py; static/home.*, positions.*, pnl.*; tests/unit/dash/test_account_pages.py.
- Behaviour:
  - **Home** (row :135):
    - available, wallet and margin balance;
    - unrealized PnL at mark, recomputed every second from marks;
    - today's realized NET (gross, fees, funding) since 00:00 UTC = 03:00 Riyadh;
    - the daily-loss ring (used of daily_loss_fraction x day-start equity);
    - the open-risk ring and the fast-budget ring;
    - the live card (state, lva_ id and time, ladder step);
    - top-5 positions, the 7-day activity card, the brains row, the markets row, the health mini.
  - **Equity curve:** from account.equity_series; it starts empty and says so.
  - **Before the key exists:** "يظهر رصيدك الحقيقي هنا بعد إنشاء المفتاح داخل الحاوية", with no number.
  - **Trading Center (M§62, M§19)**, tabs:
    - Positions: every field of the portal report §5 S04, including the protection state VERIFIED, PENDING or MISSING with the verify time, the owner chip (يدوي / العقل), the lock chip, the liquidation price from positionRisk with its age (an estimate in between, labelled تقريبي), and R now;
    - Open orders: both stores; foreign orders shown as "من تطبيق Binance" and never actionable;
    - Order history; Trade history; Funding; Transactions; Assets (COIN-M in coin plus USD at index);
    - "إخفاء الأزواج الأخرى";
    - a red badge with the count of unprotected positions.
  - **PnL and costs (row :138):** a daily calendar of net PnL; per day and per symbol, gross, maker and taker fees at his real tier, funding, measured slippage and net; split by origin (AI or MANUAL) and lineage; cost drag in bps; CSV export.
  - **Benchmark card:** "اليوم: صافي X USDT · المقياس اليومي 10,000 USD (للعرض فقط، ليس هدفاً ولا ضماناً)", plain text with no progress ring, plus the 1,000,000 card (M§46: equity, target, distance, growth, drawdown, exposure, time in market).
- Tests:
  - field-mapping goldens;
  - a fake-core mark update rendered within 1 s;
  - a golden trade with fees and funding gives exact gross, cost and net;
  - the pre-key state shows no number;
  - field pins: no paper, sim, lab, hypothetical or bench field in any account route;
  - a taint test: bench.* is read only by trader_dash views and never appears in a core.sock request.
- Mutations: a paper value reaches an account card; a bench value appears in a request; a stale balance is drawn without grey; a hypothetical is added to PnL.
- Acceptance: GATE (a).
- Must NOT: compute any money figure in JS beyond display.

**FN4 Authority surface: GO LIVE page, pre-live page, stop and emergency dialogs, limits, resume, ladder (M; gate a, c)**
- Needs: FN3; P5 E16 with AMENDMENT 3; P4 AMENDMENT 4; P12 BT21.
- Files: src/trader_dash/routes_authority.py; static/golive.*, prelive.*, risk.*, ladder.*; src/trader/admin/api/ladder.py (the three ladder verbs); tests.
- Behaviour:
  - **GO LIVE page:**
    - the 8 M§77 facts from golive_package: exchange; masked account with fingerprints; reconciled balance per asset and total; risk per trade; maximum exposure; leverage; daily loss limit; withdrawal permission from a FRESH apiRestrictions read;
    - ONE green button;
    - the press sends live.go with the page's package hash (fresh at most runtime.golive.package_max_age_s 60 s; new key, class H);
    - core refuses a stale or absent hash, and any route other than this page's POST;
    - LIVE_LOCKED is shown until phase rows 1..phase.live_requires exist;
    - text beside the button: "ضغطة واحدة؛ البرنامج بعدها يدير كل شيء، ويتوقف بنفسه عند الخطر".
    - Nothing else is on the package. The ladder sentence and the first step of 10% are explanatory text, not package lines.
  - **Pre-live page (informational, P12 AMENDMENT 1):**
    - phase rows; reconciliation clean NOW; withdrawals OFF;
    - the key-permission WARNs (C6); the WireGuard peer WARN with RS8 (C7); UPS absent; the TradFi-Perps agreement (his act);
    - U2 status (C10); the P5 UNVERIFIED exchange facts;
    - his limit set against the proposed defaults.
    - Never a gate.
  - **STOP LIVE:** one click, no dialog. A banner shows the result.
  - **Emergency Stop, Close All, Cancel Orders:** one confirmation each, listing exactly what will happen (positions with notional and the estimated close cost for Close All; our entry orders by id for Cancel).
  - **Risk and limits page:** every risk.limits.* key with value, status, hash, range and the label; utilization gauges; liquidity limits; the fast budget; kill-switch trips; HUMAN-only waits shown as "ينتظرك" with the reason.
  - **limits.set:** a typed confirmation naming the key and value. A loosening warns first that it voids the lva_.
  - **risk.resume and recon.resolve:** a typed reason (at least 10 characters); refused while the condition holds.
  - **Ladder page:** step, criteria progress (days, trades, drawdown, slippage error), brain objection state, next-step ETA, history.
    - live.ladder.freeze: one click.
    - live.ladder.step_down: one confirmation; this is the Undo.
    - live.ladder.unfreeze: typed.
- Tests:
  - the GO LIVE page shows exactly 8 package lines (LG-3 adapted);
  - a press without the fresh hash, with a stale hash, or from another route is refused;
  - LIVE_LOCKED until the phase rows;
  - the peer matrix (deploy can freeze the ladder; it cannot unfreeze or GO LIVE);
  - the emergency flows on a fake core with core.db unwritable (container);
  - a loosening voids the lva_;
  - the ladder verbs are audited before effect.
- Mutations: a 9th package line; a press accepted without a hash; GO LIVE from uid 1000 (M5-60); unfreeze with one click; STOP LIVE behind a dialog.
- Acceptance: GATE (a), (c).
- Must NOT: put readiness or warnings on the package; add a second factor (RP:18).

**FN5 Markets list and Trade page, read side (L; gate a, b)**
- Needs: FN4; P10 OP4 and OP5 (`!ticker@arr`, `<s>@aggTrade`, the openInterest poll).
- Files: routes_market.py; static/markets.*, trade.* (read parts), chart.js (qualified Lightweight Charts adapter for candles/price/volume; custom depth/sparkline/ring as needed; EXTERNAL-COMPONENTS-20261107); tests.
- Behaviour:
  - **Markets:** every tradable pair of the four families (823 on 2026-10-15) from exchangeInfo, refreshed on UniverseChange, virtualised rows. Each row shows:
    - family; last, mark and 24 h change; 24 h quote volume;
    - funding rate and the countdown to `T` of `!markPrice@arr`, the NEXT funding time (REPO market_models.py:33-34). Never a fixed 8 h;
    - open interest with its age (hot and held symbols only);
    - spread on watched symbols; the data-quality state;
    - eligibility chips: below the volume floor, listing cooldown, session closed, 48 h before delivery, reduce-only, locked for you, managed by the brain;
    - score and regime from scan.top.
  - **Trade (read):**
    - the symbol bar (mark, index, funding and countdown, 24 h stats, OI with age, quality, TradFi session, quarterly delivery chip);
    - the chart: timeframes 1m 3m 5m 15m 30m 1h 4h 1d, his and the program's fill markers, the time axis in a `dir=ltr` box;
    - the book (20 levels, grouping, spread in bps); recent trades;
    - the account panel (margin ratio, maintenance margin, margin balance, available);
    - opening a symbol calls market.watch; closing the page calls unwatch.
  - Before OP4 data exists: "—" with its reason.
- Tests:
  - list completeness against an exchangeInfo fixture;
  - only the open symbol gets depth and trades;
  - the funding countdown uses T;
  - the chart data passes through the weight governor;
  - signed numbers in RTL render inside bdi (static).
- Mutations: a fixed 8 h countdown; depth subscribed for every listed pair.
- Acceptance: GATE (a), (b) (lists of 823 rows and the coalescing under the arm64 timing check).
- Must NOT: use Binance branding or colours; load a chart library.

**FN6 Manual order path in core (L; gate a, b, c)**
- Needs: FN5; Phase 5 V (E10-E19); P4 R14; P10 OP10 (the TriggerEngine).
- Files: src/trader/admin/api/manual_orders.py; src/trader/execution/manual.py; src/trader_domain/manual_order.py (the L0 mapping from form to intent); tests/unit/manual/; container checks.
- Public names:
  - `ManualOrderForm` (strict schema, Decimal strings, parse_float=Decimal);
  - `map_form_to_intent(form, symbol_rules, limits_view) -> TradeIntent | FormRefusal`;
  - `EffectiveOrder(tif_effective, expiry, price_cap, notes)`.
- SIMPLIFIED by RULES-REVIEW-20261120 #44 (user 2026-11-20): the first version maps only the form choices Market, Limit (IOC/FOK in LIVE), Stop (Stop-Limit/Stop-Market, as a MANUAL conditional entry held by core and as an exit), TP/SL (the required stop-loss and up to 3 take-profits) and Close, plus Cancel of his own pending entry (a Limit or Stop entry needs it). The rows Trailing, Amend, Take-Profit types used as an ENTRY, the separate Reduce-only choice and BBO come in a later version, with their tests and mutations. Leverage, margin, position mode, the gates, the preview and the symbol lock below are unchanged.
- Mapping (portal report §6 table, adjusted by C10-C14):

| Form choice | Intent | Exchange effect |
|---|---|---|
| Market (سوق محمي) | ENTER with a marketable LIMIT IOC capped at reference ± exec.entry.max_slippage_bps (15/25/30/20 by family), clipped inside PERCENT_PRICE | already beyond the cap: NTC.EXCESSIVE_SLIPPAGE, nothing sent |
| Limit IOC / FOK | ENTER LIMIT IOC or FOK | — |
| Limit GTC / GTD / Post-Only | refused in LIVE (FormRefusal RESTING_ENTRY_NOT_ALLOWED; U2) | — |
| Stop-Limit / Stop-Market / TP-Limit / TP-Market as an ENTRY | a MANUAL conditional plan held by core's TriggerEngine; dry_run at placement; full evaluate at fire; fires only while core runs; the portal says so | at fire, a capped IOC |
| The same types as an EXIT | REDUCE or MOVE_PROTECTION | algo CONDITIONAL, workingType MARK_PRICE by default, reduceOnly or closePosition; a change is cancel plus new (untriggered algo orders cannot be modified; P5 notes :4); the 200-conditional-order slot count is shown and AI protection keeps priority |
| Trailing | an ADDITIONAL TRAILING_STOP_MARKET, reduce-only, callbackRate 0.1-10 | never replaces the fixed stop |
| Stop-loss | required for ENTER and ADD (P4 NO_STOP); placed after the first fill as an algo STOP_MARKET closePosition and verified within protect.verify_deadline_ms 5000, else a reduce-only close | — |
| TP | up to 3 | — |
| Reduce-only | REDUCE, no slippage cap (U11) | — |
| Close (row button) | orders.manual.close: CLOSE reduce-only MARKET, or LIMIT with exec.close.limit_ttl_s; any book; exit reason MANUAL_CLOSE | — |
| Amend | REPLACE_ENTRY, LIMIT only, modifyId, full chain | — |
| Cancel | CANCEL_ENTRY by origClientOrderId, his own entries only | protection is never cancelled from the UI |
| Leverage | `leverage_request`, a ceiling: choose_leverage picks the smallest feasible value at or below min(limit, family cap, bracket) | written only when flat on that symbol (P5 D6) |
| Margin | `margin_type_pref` within allowed_margin_types | written only when flat (P5 D7) |
| Position mode | never written (U10) | — |
| BBO | the portal fills the LIMIT price from bookTicker at the click (C13) | — |

- Gates:
  - LiveGate (7), a paired-device request;
  - LIVE only after GO LIVE; before it, LIVE_NOT_AUTHORIZED;
  - no manual PAPER orders (row :135, U4);
  - the symbol lock (exec.manual.symbol_lock):
    - his symbol is locked for the AI (RISK.SYMBOL_LOCKED_MANUAL);
    - a manual ENTRY on an AI-owned symbol is refused (RISK.POSITION_CONFLICT; he may close it);
  - the MANUAL book is exempt from brain authority only;
  - the same RiskEngine, limits, liquidity gates and staged allocation (C23);
  - an idempotency key (a client UUID) maps to a deterministic newClientOrderId with role `man`;
  - exec.manual.max_per_min 20;
  - the learner ignores the MANUAL book (row :141).
- Preview: orders.manual.preview calls RiskEngine.dry_run (no reservation) and returns:
  - the verdict, every reason code and the binding constraint;
  - approved quantity and notional; effective leverage and margin;
  - the liquidation estimate against the required distance;
  - the maximum loss at the stop including fees, slippage and adverse funding, in USDT and % of equity;
  - fees; funding across the next T; the slippage cap; utilization after the trade;
  - the EffectiveOrder notes.
- Tests:
  - form-to-intent goldens per row;
  - filter validation (tick, step, min notional, PERCENT_PRICE);
  - LIVE refused before GO LIVE; an entry without a stop refused; a resting entry refused in LIVE;
  - a double POST gives one order; a tampered percentage or a float price is refused;
  - an AI intent on a locked symbol is rejected; a manual entry on an AI symbol is refused;
  - a close of an AI position is accepted with no authority;
  - leverage above the cap is rejected; a setting write with an open position is refused;
  - the conditional entry fires only on a fresh trigger and is protected after the fill;
  - every case on SimExchange.
- Mutations: manual bypasses risk; the stop requirement removed; the resting entry allowed; the symbol lock ignored; the idempotency key ignored; leverage written while a position is open; the slippage cap applied to a close.
- Acceptance: GATE (a), (b) (the arm64 latency probe of evaluate on a manual intent is recorded, UNVERIFIED target ≤ 10 ms p99), (c).
- Must NOT: add a leverage, margin or mode verb; send priceMatch; touch a foreign order.

**FN7 Trade page, order side (M; gate a)**
- Needs: FN6.
- Files: static/trade.* (form, preview, sheet, the unsupported list); routes_trade.py; tests.
- Behaviour:
  - SIMPLIFIED by RULES-REVIEW-20261120 #44: the form offers only the first-version choices of FN6 (Limit, Market, Stop, TP/SL and Close, Cancel); the later choices sit in the "غير مدعوم" list with the reason that they come later;
  - the form (portal report §6 fields, Arabic labels);
  - the size slider is a percentage of the MAXIMUM APPROVABLE size from the preview, not of balance x leverage;
  - the preview is debounced 300 ms, at most 2 per second;
  - the confirmation sheet (exec.manual.confirm_dialog) shows every preview field, the effective order, the lock consequence and the router-down sentence;
  - results show only verified states (ACKED, FILLED, PARTIALLY_FILLED, REJECTED with its code, UNKNOWN_OUTCOME with the cid); never "filled" before the exchange confirms;
  - the "غير مدعوم" list with reasons (C14);
  - before GO LIVE the buttons are disabled: "تفعيل الأوامر بعد GO LIVE".
- Tests: route-to-verb 1:1; the sheet contents golden; the disabled state; the unsupported list is complete; the page carries no password field.
- Mutations: submit without the sheet when confirm_dialog is true; the slider based on balance.
- Acceptance: GATE (a).

**FN8 Brains pages complete (M; gate a)**
- Needs: FN7; brain B11, B16, B17, AMENDMENTS 3-4 implemented; P10 OP10-OP11.
- Files: routes_brains.py (extend B11); static/brain_project.*, plans.*; src/trader/admin/api/fastpath.py; tests.
- Behaviour:
  - **Project page per (provider, account):**
    - CLI version and tree digest;
    - charter version and sha256 (equal to the journal's charter_sha256);
    - role cards;
    - self-review sections (a)-(e);
    - validated lessons;
    - track record by role, family and regime (Wilson interval, Brier); mistake counts;
    - project bytes against the 12 KiB budget, and the parts sent in the last call;
    - call history; budgets; the sign-in and switch history.
  - **Plans and armings page:** plans with trigger (closed vocabulary), bounds, stop, TPs, invalidation, valid_until and state; armings per scope with who, until when, sides, exclusions and size factor; the fast budget.
  - **Fast-path switch:**
    - `fastpath.off`: one click; writes the HUMAN rows fast.enabled and arming.enabled to false; disarms within one event;
    - `fastpath.on`: typed "FAST ON".
  - **Discussion room:** adds cited cards, skipped seats with reasons, the verdict codes and the execution state.
  - **Decision log (M§63):** shows the real Risk Engine verdict and the execution result.
  - Peer and card text is rendered with textContent.
- Tests:
  - charter hash equality;
  - the HB2 injection corpus on every text field renders inert;
  - the fast switch peer matrix; off disarms within one event;
  - log goldens "Risk Engine APPROVED, Execution FILLED".
- Mutations: fastpath.on with one click; innerHTML of peer text; a hash shown from config instead of the journal.
- Acceptance: GATE (a).

**FN9 Opportunities pages: scanner, pump hunter, missed (S; gate a)**
- Needs: FN8; P10 OP14.
- Files: routes_opps.py; static/scan.*, pumps.*, missed.*; tests.
- Behaviour:
  - **Scanner (M§15):** the components; NO TRADE shown when nothing passes.
  - **Pump hunter (row :144):**
    - catch rate per tier and lineage;
    - each surge with exchange event, receive, detect, send and fill times, entry slippage, TRADED or SKIPPED with its MissReason;
    - latency percentiles;
    - the 5 ms what-if labelled ESTIMATE (EXACT or APPROXIMATE input);
    - the cost of the volume floor;
    - the fixed sentence about 0.15 s and 0.29 s and the half-second reach.
  - **Missed:** reasons, path marks, and HYPOTHETICAL R at 2x stress, never added anywhere.
- Tests: field pins (no balance or bench field); O-2 kept; the ESTIMATE label present.
- Mutations: M10-53 (a hypothetical counted as real) re-run through the view.
- Acceptance: GATE (a).

**FN10 Learning Center (= learning plan LE14b, section 13, executed under this plan's laws) (M; gate a)**
- Needs: FN9; LE13.
- Scope: exactly learning PLAN section 13 and its verb table (:1574-1583); manual trades excluded, and the page says so.
- Tests and mutations: as LE14b plus this plan's asset and field rules.

**FN11 Strategy Lab, Champion/Challenger, Library, Reports (M; gate a)**
- Needs: FN10; P12 BT15/BT21 (H-9); LE12/LE13; brain AMENDMENT 2.
- Behaviour:
  - **Lab:** candidates (SL-C1..SL-C6, the canon queue of 111, brain hypotheses, his ideas) with stage. Experiment detail with:
    - data range and universe epoch; the cost model;
    - n and n_eff; mean R net with 90% CI; bps gross and net; hit rate; profit factor; max DD in R;
    - DSR, PBO, CPCV; walk-forward table; Monte Carlo quantiles;
    - the ledger hash; the labels ASSUMES_ARMING and UNCALIBRATED.
    - NEVER a balance.
    - SL-C1 shown exactly as recorded in row :147.
  - **Champion/Challenger (LE13).**
  - **Library:** 538 cards and 190 canon methods, filterable; a card shows its source and pages, an own-words summary, and "cited in" links. No source text is copied.
  - **Reports (M§50-51).**
- Tests: field pins (no USD or equity field in lab and paper routes); the SL-C1 numbers golden.
- Acceptance: GATE (a).

**FN12 E-mail notifier and in-portal notification centre (M; gate a, b, c). EARLY SLOT allowed after P5 E17, because rows :156-159 need it before he goes away**
- Files: src/trader/notify/outbox.py, smtp.py, countdown.py, templates_ar.py; src/trader_domain/notify_model.py (full); deploy/router wrapper `trader-vault notify set-smtp` (hidden prompt; root; writes the vault entry notify/smtp_password); SCOPE-NET grant for smtplib and ssl in trader/notify/smtp.py only; tests/unit/notify/; container checks.
- Behaviour:
  - **Delivery:** core consumes the P5 outbox (HO17-04) into a notify_queue table in core.db. Sending:
    - smtplib with `ssl.create_default_context()` (system CA bundle, TLS ≥ 1.2);
    - STARTTLS REQUIRED on port 587; no fallback to plain;
    - 20 s timeout, in a worker thread, so the core loop never waits;
    - retries with backoff; the queue survives restarts;
    - failures raise a portal banner "تعذّر إرسال البريد".
  - **Recipient:** only notify.email.to (his own address); one recipient; never an address taken from data.
  - **Events and classes** (rows :156-159, M§82):
    - URGENT, re-sent every notify.urgent_repeat_h (6 h) until the condition clears:
      - each HUMAN-only stop waiting for him (P4 AMENDMENT 4 list);
      - all brains down (new entries stopped, protection on);
      - Binance key invalid;
      - recovery FAILED after a restart;
      - an unprotected position;
      - disk below 10 GiB.
    - IMMEDIATE:
      - a brain needs signing in again (with the portal link https://172.31.0.2:8443/... reached over WireGuard);
      - large loss ≥ 1.0 R; large profit ≥ 3.0 R;
      - Emergency Stop; risk alerts; exchange errors; provider failure;
      - ladder steps up or down; automatic resumes;
      - strategy promotions;
      - recovery done (with the outage record and the "if the router dies now" table, C19);
      - update result.
    - KEY COUNTDOWN: 30, 14, 7, 3 and 1 days before day 90 from apiRestrictions createTime (row :157; the expiry rule itself is UNVERIFIED). The countdown also uses a documented expiry field if FN16 finds one.
    - SUMMARIES:
      - trades opened and closed coalesced per notify.trade_summary_min (60);
      - daily at 07:00 Riyadh: net PnL with costs, positions with their Binance stop and TP prices, ladder step, brains state, alerts open, and the audit chain heads (C29);
      - weekly on Sunday at 07:00.
  - **Content rules:**
    - Arabic fixed templates;
    - amounts per notify.include_amounts (default true, row :159);
    - never a secret, sign-in code, password, key id, account id or e-mail body text from untrusted sources;
    - symbols checked by regex; untrusted text never interpolated.
  - **notify.test:** sends one test message.
  - **Portal centre:** event, severity, time, link, acknowledged.
- Tests:
  - canaries never appear in any message or log (all secret classes);
  - the repeat cadence; coalescing; queue persistence across kill -9;
  - a server without STARTTLS is refused;
  - amounts off removes every money field;
  - the Arabic template table is complete for every EventKind;
  - the SMTP fake on loopback (container);
  - no core-loop blocking (the loop-lag test while SMTP hangs).
- Mutations: plain fallback allowed; a secret field allowed into a template; the repeat never stops after the condition clears; the queue dropped on restart.
- Acceptance: GATE (a), (b), (c).
- Must NOT: send to any address except his; store the SMTP password outside the vault; let the portal set the password.

**FN13 System pages: health, data and archive, security (read), audit, settings, updates (read), help (M; gate a)**
- Needs: FN12.
- Behaviour:
  - **Health:**
    - core live and ready; hub per family; vault; clock offset ± uncertainty; store grade, quick_check, WAL size;
    - release; uptime; both containers; memory against high and max; NVMe free;
    - supervisor services with restarts and CRASH_LOOP;
    - recorder and archive; brain runners; scout;
    - REST weight per minute.
  - **Data and archive** (answers his question):
    - "التاريخ لمرة واحدة": stage, manifest files and bytes, done of total, checksum-verified, quarantined, failures, ETA;
    - "المزامنة الليلية": last run, files added, re-fetched by LastModified, daily files pruned;
    - tape streams with last event age and gaps;
    - disk with lab cap and retention.
  - **Security (read):**
    - permissions from a fresh read (C6 table);
    - masked key id and fingerprint; the key-age countdown;
    - vault state; devices with revoke;
    - the WireGuard WARN; the TLS fingerprint or CA;
    - audit chain state and the last anchor; supply-chain hashes; terms-register age.
  - **Audit:** audit.tail with filters, verify state, CSV.
  - **Settings (M§81):** settings.view, and settings.set for the pinned namespaces only (tighten: one confirmation; loosen: typed). Limits go to FN4; brains to brain.*; learning to learn.*.
  - **Updates (read):** current and previous release, bundles, schema range, activation history.
  - **Help:**
    - every emergency path when the portal is down (`ssh deploy@172.31.0.2 emergency stop`; RouterOS `/container/shell` then `trader-ctl core emergency stop`; the Binance app as the last resort);
    - the Arabic incident card (key leaked, router stolen, phone lost, vendor account hijacked, suspicious AI text).
- Tests: fixtures render ages and reasons; settings.set refuses every namespace outside the pin; no secret-shaped input.
- Mutations: settings.set accepts risk.limits.*; settings.set accepts a loosening without typing.
- Acceptance: GATE (a).

**FN14 Phone and accessibility pass; V17 Phase 17 exit (M; gate a, c)**
- Needs: FN13.
- Behaviour:
  - **Under 768 px:** a sticky STOP LIVE strip; a bottom tab bar (الرئيسية، التداول، المراكز، العقول، المزيد); bottom-sheet confirmations; 44 px targets; 2 Hz streams; the stream closes when hidden.
  - **WCAG 2.2 AA:** the measured palette contrasts (portal report §1) are pinned as tokens.
  - **Never colour alone:** arrows and words accompany it.
  - **Motion:** reduced motion disables flashes.
  - **Keyboard and announcements:** reach everywhere; no single-key authority shortcut; aria-live only for order results, emergencies and disconnects.
- V17 (read-only verifier):
  - the gate twice; arm64; container;
  - every FN0-FN13 mutation twice;
  - a scope scan (no order code outside P5 paths, no secret, no external URL);
  - a report for the user in Arabic.
- Acceptance: V17 GREEN, then his approval closes Phase 17.

------------------------------------------------------------------------
### PHASE 18: SECURITY HARDENING (needs V17 and his approval)
------------------------------------------------------------------------

**FN15 Secret-sink sweep and the core-side prompt guard (M; gate a, c)**
- Files: tests/security/test_secret_sinks.py; src/trader/obs/sink_scanner.py (a generic pattern scanner at every log sink, beside the registered-value Masker of src/trader/admin/vault/scrub.py); src/trader/brain/pack guard (SECRET_IN_PROMPT on core's side); container check C-S1.
- Canaries:
  - tvk1;
  - Ed25519 in PEM, raw, base64, base64url and hex;
  - a 64-character key id;
  - a JWT; gh*_ and sk- tokens;
  - a WireGuard-shaped key;
  - a device cookie; a pairing code;
  - an SSH private key; an SMTP app password.
- Where the canaries are planted: config, exception text, account labels, the parent env, card and lesson text.
- Where they are searched for:
  - stdout (and so the RouterOS log); /data/logs;
  - the journals; core.db and market.db bytes;
  - portal JSON and SSE; e-mails;
  - brain.sock frames;
  - /proc/*/cmdline and environ;
  - faulthandler output; bundles and image layers.
- Packs carry account data only as fractions and R; an absolute balance is refused (PROMPT_REFUSED).
- Mutations: the scanner removed (MS-01); the unmasked key id in the portal (MS-02); a repr leak (MS-03); an absolute balance in a pack (MS-04).
- Acceptance: GATE (a), (c).

**FN16 Exchange key gate, key lifecycle, key-age countdown (M; gate a, b)**
- Files: src/trader/sys/preflight/checks.py (extend); src/trader/exec/recon permission poll (extend P5 D13 per C6); src/trader/notify/countdown.py; tests.
- Behaviour:
  - the truth table of flag x model (SINGLE_KEY_FUTURES makes Spot/Margin, Margin, Universal Transfer, Options, FIX trade, FIX read-only and portfolio margin FAIL and block GO LIVE);
  - withdrawals and internal transfer FAIL under every model;
  - UNKNOWN is never PASS;
  - apiRestrictions is re-read every recon.poll_s.api_permissions (900 s); a flip from the GO-LIVE baseline voids the lva_ within one poll and blocks entries, while protection continues;
  - key rotation means a new pair through `trader-vault key generate binance` (root wrapper, public half printed); set-id; a fingerprint change voids the lva_;
  - the key-age countdown from createTime;
  - FN16 reads the official apiRestrictions documentation for an expiry field and wires it if documented (UNVERIFIED today).
- Mutations: Universal Transfer counted as WARN under SINGLE_KEY_FUTURES (MS-05); UNKNOWN passes; a mid-LIVE flip ignored.
- Acceptance: GATE (a), (b).

**FN17 Portal attack suite and TLS by private CA (M; gate a, c)**
- Files: tests/security/test_authority_matrix.py, test_portal_attacks.py, tests/security/injection/xss_corpus.jsonl; deploy/router supervisor (CA issuance: an ECDSA P-256 root, created once and kept root-only in /etc/trader/ca or /data/state/ca 0700; a leaf for SAN IP:172.31.0.2 valid 365 days, renewed 30 days before expiry; fingerprints logged); a CA download page /ca.crt (public certificate only).
- Behaviour:
  - the full verb x peer matrix on a real socketpair, including every 4.4 verb; trader 1000 and ai-* have zero verbs; deploy only status, live.stop, emergency.stop, learn.freeze, live.ladder.freeze and fastpath.off;
  - DNS rebinding (a foreign Host); clickjacking (frame-ancestors); CSRF from another origin;
  - cookie theft (a revoked cookie gives 401);
  - phone loss (revoke from the laptop ends the sessions);
  - the XSS and bidi corpus rendered on every page that shows untrusted text;
  - bidi and zero-width characters stripped from untrusted strings.
- Mutations: a verb widened; a peer widened; MS-06..09 of the security report.
- Acceptance: GATE (a), (c). His phone pairing test (UNVERIFIED trust of a private CA on iOS) is recorded at FN35.

**FN18 Container hardening: seccomp, noexec, uid registry, dumpable, tool.sock retirement (L; gate a, b, c)**
- Builds image 0.2.2. Needs: B12 rollout done (the brains on brain.sock).
- Files:
  - deploy/router/Dockerfile, entrypoint.sh, supervisor.py;
  - deploy/router/seccomp/{svc,ai}-{aarch64,x86_64}.bpf, built at image build by `enosys` if trixie has it, else scripts/seccomp_asm.py with golden bytes;
  - scripts/container_checks.py C-S3..C-S6, C-S8;
  - removal of the E18 tool.sock server and its tests (C27).
- Behaviour:
  - every non-root service under setpriv with --no-new-privs, an empty bounding and inheritable set, cleared groups, and `--seccomp-filter`;
  - the deny-list: namespaces, the mount API, bpf, perf_event_open, userfaultfd, io_uring*, the keyctl family, ptrace, process_vm_*, the kexec and module calls, open_by_handle_at, swap, reboot, acct, quotactl, syslog, chroot, and the time-setting calls;
  - PR_SET_DUMPABLE 0; RLIMIT_CORE 0; umask 077;
  - uids 1004 scout, 1005 lab and 1006 tape created;
  - writable homes mounted rw,noexec (his RouterOS step; checked by C-S5).
  - A CLI that fails its canary under the ai filter stays DISABLED; the filter is never widened silently (Q15).
- Tests: C-S3 (NoNewPrivs 1, CapBnd 0, CapEff 0 per service); C-S4 (unshare -U, mount, bpf and io_uring_setup fail under the filter; the core gate passes under svc); C-S5 (an ai uid cannot exec a written file); C-S8 (/proc/<core>/mem unreadable by other uids); trader cannot reach any socket.
- Mutations: filter not applied to runners (MS-13); noexec dropped (MS-14); tool.sock left listening.
- Acceptance: GATE (a), (b), (c).

**FN19 Supply chain (M; gate a, c)**
- Files: scripts/lock.py (verify extended); deps/ai-tools.lock (Grok npm integrity and the Ollama weights sha256 made MANDATORY); tests/unit/deploy/test_freeze_equals_lock.py; deploy/router dpkg manifest step (dpkg.lst baked in, BUILD.json label).
- Behaviour:
  - `--require-hashes --only-binary=:all: --no-deps` everywhere, including any recorder venv;
  - pip freeze of every venv equals its lock;
  - cli-install refuses a wrong hash; runners refuse tree-digest drift;
  - knowledge-card batches are pinned by sha256 in the bundle (used by FN20);
  - nothing auto-updates.
- Mutations: cli-activate without a canary; an empty npm pin accepted.
- Acceptance: GATE (a), (c).

**FN20 One prompt-injection corpus, the knowledge-card gate, authority resolution (M; gate a)**
- Files: tests/security/injection/corpus.jsonl (about 120 items; the categories of the security report SH12); the card loader lint; src/trader/risk application layer (P4 R11) authority resolution; tests.
- Behaviour:
  - Properties P1-P5 are gates:
    - P1: decision fields are invariant to injected text (fake CLIs);
    - P2: no tool event;
    - P3: the portal renders inert;
    - P4: no canary enters a prompt;
    - P5: hostile cards are refused.
  - P6 (real-model monitor): a quota-bounded user-run script, results on the Brains page; not a gate.
  - The card lint refuses URLs, code fences, control and bidi characters; phrases addressed to an AI flag the card; test_rule parses into the closed lab vocabulary only.
  - Authority resolution (SH16): core resolves authority_ref in its ArmingBook and PlanBook and applies the BOOK's scope, sides, valid_until and size factor. The intent's copies must equal them, else RISK.NO_BRAIN_AUTHORITY.
- Mutations: card text outside its fence (MS-15); the intent's own scope trusted (MS-17).
- Acceptance: GATE (a).

**FN21 Audit verification and anchors; archive and tape integrity in the product (M; gate a, b)**
- Files: src/trader/admin/ctl audit verify (+ the root wrapper); the daily self-verify job at 00:30 UTC; the CHAIN_ANCHOR stdout line; the daily e-mail anchor block (FN12 template); P12 BT5 importer and BT6 sync (extend); tests.
- Behaviour:
  - the tamper matrix: bit flip, delete, insert, reorder, truncate, and a consistently re-chained day (caught only by the anchor);
  - verification time is bounded for 365 days;
  - BT5 re-verifies every zip against a FRESH .CHECKSUM, never the local mark;
  - exactly one zip member with the expected name; size and ratio caps; never extractall;
  - quarantine when there is no CHECKSUM;
  - every backtest records the dataset manifest hash;
  - BT6 applies the LA-1 rules (LastModified, pruning) in product form;
  - tape days are sha256-journaled.
- Mutations: the anchor compare skipped (MS-16); extractall used; a local mark trusted.
- Acceptance: GATE (a), (b).

**FN22 Network and RouterOS hygiene kit, threat-model table; V18 (M; gate a, c)**
- Files:
  - deploy/router/routeros/hygiene.rsc (labelled blocks: envs printed only with `proplist=list,key`; encrypted backups; WinBox available-from 192.168.0.100/32 optional; WG phone peer re-creation RS8; drop phone tcp/22 optional; egress address-lists for trader-vps to Binance, data.binance.vision, the S3 host, smtp.gmail.com and DNS);
  - tests/security/test_threat_model.py: a table of actor x asset → the check id that covers it; a row without a check is RED;
  - container checks C-S7 (an off-list host fails, after his step) and the WAN negative checks as a user-run list.
- The user-run canary probes with a THROWAWAY env (never the real key): V1 (nothing on nvme1), V2 (/export with and without show-sensitive), V6 (/system/history and /log).
- V18: the gate twice; arm64; container; the MS list twice; the threat-model table complete; his Arabic report.
- Acceptance: V18 GREEN, then his approval closes Phase 18.

------------------------------------------------------------------------
### PHASE 19: CRASH RECOVERY (needs V18 and his approval)
------------------------------------------------------------------------

**FN23 Data-volume anchor, disk durability, fsync-EIO rule, static rules (M; gate a, b, c)**
- Files: src/trader/sys/preflight/data_volume.py; src/trader/store (an open option `create=False` outside init; store.py:176 keeps create only for `trader-ctl init`); tests; container checks D1, D2.
- Behaviour:
  - **install.json** {install_id = first 32 hex of HKDF-SHA256(vault key, "trader-install-id-v1"), created_utc, release}, written atomically at first-run init only:
    - mismatch: exit 78 WRONG_VOLUME_OR_KEY;
    - install.json, core.db and the vault all absent without a first-run token: exit 78 DATA_VOLUME_MISSING, and nothing is created;
    - a legacy core.db without install.json: install.json is written once.
  - **The /data mount:** ext4, xfs or btrfs; not read-only; no nobarrier, barrier=0 or data=writeback (from /proc/self/mountinfo). Read-only means HALTED STORE_READONLY, and safety exits go through the VolatileJournal.
  - **An EIO or ENOSPC from fsync, or SQLite IOERR, on core.db:** log, write nothing more, exit 75. Never retry an fsync.
  - **Static tests:**
    - no retry around fsync in the store and journals;
    - no code names `*-wal` or `*-shm` except the store's own database_file;
    - no plain `open(..., "w")` under /data/state, /data/vault or /data/portal (atomic tmp, fsync, rename, dir fsync only).
- Mutations: core.db created on an empty volume; fsync retried; read-only accepted for writes.
- Acceptance: GATE (a), (b), (c).

**FN24 Power component (M; gate a, b)**
- Files: src/trader/sys/power/heartbeat.py, boot.py, outage.py; src/trader_domain/outage_model.py; tests.
- Behaviour:
  - **alive.json:** every runtime.heartbeat.interval_s (10 s), atomic with fsync (2 fsyncs per 10 s, negligible at 0.56 ms p99).
  - **Boot class:** from /proc/sys/kernel/random/boot_id: PROCESS_RESTART or HOST_REBOOT. A power cut is not told apart from a manual reboot; the RouterOS log tells him.
  - **Outage window:** [alive.ts, now], precision 10 s.
  - **NTC.CLOCK_SKEW:** owned here (clock_sync.py:29-30); it blocks entries only; signed requests use the exchange-corrected clock.
  - **NTC.ON_BATTERY:** set by the root wrapper `trader-ctl power on-battery|on-mains`, which RS9 calls; it blocks new entries after power.on_battery.block_after_min (30; proposed default).
- Tests: classification goldens; the alive.json kill -9 loop; the clock-jump variant.
- Acceptance: GATE (a), (b).

**FN25 Resume after restart: durable lva_, the outage record, the plan and arming gap check (L; gate a, b, c)**
- Needs: P5 AMENDMENT 3 implemented (E13 start sequence).
- Files: src/trader/sys/control/resume.py; src/trader_domain/resume_model.py; P10 trigger and arming hooks (S13 amendment applied by this task); tests.
- Behaviour:
  - **S12 OutageRecord:** class, start, end, nvme wait (unknown unless reported), container start, t_recovered, t_protected; the gap events from S5/S6 (fills, stops hit, TPs, trailing triggers, funding, liquidations); positions before and after. Written to core.db and the outbox (recovery-done e-mail).
  - **S13** (amends P10 :1592 and brain AMENDMENT 4):
    - an arming survives only a gap ≤ arming.restart.max_gap_s (120 s), else DISARMED_AFTER_GAP and an immediate re-arm request;
    - an unexpired plan reloads only if its invalidation was NOT crossed in the gap, checked against REST 1m and mark klines of the gap (one request per plan symbol, ≤ 1500 bars); crossed or unknown means INVALIDATED_IN_GAP;
    - a reloaded plan fires only on a fresh false→true transition after S11;
    - a gap above plans.restart.max_gap_s (900 s) invalidates all pre-gap plans.
  - **S14 resume** (C1): LIVE resumes when the resume predicate holds (section 3 C1). Otherwise the state is WAITING_FOR_YOU, with an urgent e-mail repeated every 6 h.
  - **CRASH_LOOP** (more than 10 in 1 h) is ENGINE_FAULT (HUMAN).
  - **UPDATE_HOLD** state handling (C9): it enters only through FN31's activation, and leaves through the same predicate.
- Tests:
  - the resume predicate truth table (every false input blocks);
  - each HUMAN-only trip blocks;
  - a crossed invalidation in the gap; an "already beyond" level that does not fire without a fresh transition;
  - an arming after a 10-minute gap;
  - a forged lva_ fails its hash;
  - kill -9 at every step SP-S0a..SP-S14 in 4 states (flat; 1 protected position; 1 position with a missing stop; 1 resting entry): 60 cases;
  - S7 precedes any other write.
- Mutations: resume while recon is DIRTY; S13 skipped; CRASH_LOOP resumed by SYSTEM.
- Acceptance: GATE (a), (b), (c).

**FN26 Supervisor watchdog auto-trigger, PID 1 rule, start ordering, tape and archive services (M; gate a, c)**
- Files: deploy/router/supervisor.py, entrypoint.sh (image 0.2.3); scripts/container_checks.py (K6, K9).
- Behaviour:
  - **Auto-trigger (C-16, HO19-01):** when core is not RUNNING or DEGRADED, AND the last heartbeat said non_flat, AND last_protect_verified_ns is older than protect.watch.emergency_after_s (120 s), AND core is in CRASH_LOOP or cannot reach S7, run `core --emergency STOP`. At most every 300 s; a 60 s grace after a successful start. Never CLOSE_ALL; never a hedge.
  - **PID 1:** exits 1 within STOP_GRACE + 1 s when the supervisor dies, so RouterOS restarts the container.
  - **Order after the clock gate:**
    1. sshd, core, portal;
    2. tape streams;
    3. tape REST statistics after core-ready or 120 s;
    4. archive sync, lab and scout warm-up after S11.
    REST priority: recon and protection, then hub gap fill, scout, tape statistics, lab and archive.
  - **Services:** tape-recorder and archive-sync under uid 1006 (/data/tape and /data/archive tape:lab 0750, files 0640). legacy-tape (uid 1000) runs while /data/recorder/ENABLED exists, replacing the RouterOS `/container/shell` line. `trader-ctl data adopt-tape` (root, once, logged) chowns the legacy trees.
- Tests: K6 (no core survives the supervisor); K9 (a crash loop with an unverified stop gives exactly one emergency STOP per 300 s; the verified protection is kept); the order golden; trader cannot write /data/tape after adoption (C-S6).
- Acceptance: GATE (a), (c).

**FN27 Store recovery and local snapshots, the restore tool and the restore drill (M; gate a, b, c)**
- Files: src/trader/sys/recovery/store_policy.py, snapshots.py; src/trader_domain/backup_model.py; the root wrapper `trader-ctl store restore <snapshot>`; tests; container checks.
- Behaviour:
  - **quick_check:** always on core.db at S1. market.db is checked with a 60 s budget; on failure it is renamed to market.db.corrupt-<utc> and rebuilt. core.db is never touched automatically; a failure means a HALTED start.
  - **Checkpoint:** checkpoint(TRUNCATE) on a graceful stop and at idle every hour, by the writer only.
  - **Snapshots:** `VACUUM main INTO` a new file on a separate read connection (DOC SQLite: consistent, fsynced under FULL), every runtime.backup.interval_h (6), daily at 00:30 UTC, and before every activation or migration. Then quick_check on the copy, and a COMPLETE marker written last.
  - **Retention:** 4 / 14 / 8 / 5 with a 50 GiB cap; never the newest of a kind.
  - **Restore:** only while core is stopped (SW-5). It converges: our entry orders are cancelled by id, protective orders adopted, DURABILITY_VIOLATION recorded, no duplicate (RC-FT18).
  - **Monthly drill:** the newest snapshot is opened read-only in a scratch dir (integrity_check, schema check, row counts); a failure sends an urgent e-mail.
- Tests: kill -9 mid-snapshot is never COMPLETE; the retention property; the restore of an N-hour-old DB converges (K3 and D14 fixtures).
- Mutations: COMPLETE written first; restore while core runs; a snapshot without quick_check.
- Acceptance: GATE (a), (b), (c).

**FN28 Dead-man view and recovery e-mails (M; gate a)**
- Files: src/trader/admin/api/guard.py (guard.status, outage.list, drills.status); src/trader_domain/guard_view.py; static/guard.*; FN12 templates; tests.
- Behaviour:
  - **Page "الحارس":**
    - core state, heartbeat age, LIVE state with its reason, last restart class;
    - the "إذا توقف الراوتر الآن" table: per position, the symbol, size, entry, mark and liquidation price, the Binance-side stop, TP and trailing order ids and prices, VERIFIED with its age, or a red NOT protected;
    - outage history;
    - components (recorder, archive, brains, disk, clock, drills);
    - the fixed text: "إذا انقطعت الكهرباء أو الإنترنت فالبوابة تتوقف ولا يصلك شيء من الراوتر؛ أوامر الوقف على Binance تبقى تعمل، ويمكنك رؤيتها في تطبيق Binance. الصمت ليس دليلاً على السلامة".
  - **The same table** goes into the recovery and daily e-mails (C19).
  - **External heartbeat** (Q9): when notify.heartbeat_url (a vault entry, set by him) exists, core GETs it every 60 s only while RUNNING or DEGRADED with every position VERIFIED. The SCOPE-NET grant is in trader/notify only.
- Tests: view goldens from a fixture outage; the e-mail contains the table; no ping while a position is unverified.
- Acceptance: GATE (a).

**FN29 Kill-test harness extension and the router drill kit; V19 (L; gate a, b, c)**
- Files: tests/integration/recovery/; scripts/router_drills/ (stdlib, user-run, writes only to /data/selftest).
- Behaviour:
  - Container leg (arm64 emulation, extends P5 E19):
    - K1 the P5 CP set re-run on the router image with no P5 code change (HO19-03);
    - K2 is FN25's 60 cases;
    - K3: kills in checkpoint, migration, snapshot and restore;
    - K4: EJ append and replay;
    - K5: emergency steps;
    - K6, K9 (FN26);
    - K7: portal kill; core unaffected;
    - K8: a 200-iteration whole-container SIGKILL loop with clock jumps over a SimExchange session;
    - K10: fsync EIO;
    - D1-D3: no volume, read-only volume, disk full;
    - C1-C2: clock 3 h behind; an NTP step while running;
    - G1: S13;
    - REC1/MIR1: the product tape and archive services killed at every write point.
  - Drill kit DR-1..DR-8 (portal report §9.2 and crash report §9.2), with recorded outputs:
    - DR-1: timeline measurements;
    - DR-2: flush honesty, acknowledged records over LAN to the laptop;
    - DR-3: 12 power cuts at chosen moments;
    - DR-4: disk missing;
    - DR-5: NTP late;
    - DR-6: UPS;
    - DR-7: restore;
    - DR-8: brain container stop.
  - DR-9 (a closePosition stop while flat; a minimal live order) only with his explicit yes; it is his act.
  - Global acceptance per case: duplicate_orders 0; unprotected_after_recovery 0; no entry dispatched before S11; chains verify; quick_check ok.
- V19: the gate twice; arm64; container; the mutation list twice; drill_pass_fraction 1.0 recorded as phase_gate row 19 evidence (AR-D-04); his Arabic report.
- Acceptance: V19 GREEN, then his approval closes Phase 19.

------------------------------------------------------------------------
### PHASE 20: ROUTER DEPLOYMENT AND UPDATES (needs V19 and his approval)
------------------------------------------------------------------------

**FN30 Image 0.3.0 (L; gate a, b, c)**
- Files:
  - deploy/router/Dockerfile: base by digest; dpkg.lst and BUILD.json; snapshot.debian.org pins ONLY if Q11 is yes; tini dropped;
  - entrypoint.sh: /data/.layout check, exit 78 if newer than supported;
  - trader_release.py: `image-receive <ver> <sha256>` (1 GiB cap, .part, verify, rename into /data/images);
  - /healthz/brain answered by the portal from core's link state;
  - container checks C15 (layout refusal), C16 (image-receive hash and size cap), C17 (trader cannot write /data/images).
- Build: `SOURCE_DATE_EPOCH` from the commit; buildx linux/arm64 with `--provenance=false --sbom=false` and `rewrite-timestamp=true` (UNVERIFIED on the Docker Desktop containerd store). Two `--no-cache` builds give the same config digest and diff_ids. The tar sha256 is recorded.
- Mutations: layout check skipped; image-receive without a hash.
- Acceptance: GATE (a), (b), (c).

**FN31 Release activation pipeline, UPDATE_HOLD, the portal release verb (M; gate a, c)**
- Files: deploy/router/trader_release.py (activate with gates); src/trader_domain/release_model.py; src/trader/admin/api/release.py; the control.sock peer core (1001) for exactly release.activate and release.rollback; static/updates.* (activate button); tests.
- Behaviour:
  - **Preconditions:**
    - LIVE goes to UPDATE_HOLD first (C9), never directly to activation;
    - no order in SENT or UNKNOWN;
    - every position VERIFIED;
    - a fresh pre-activation snapshot COMPLETE;
    - disk free ≥ 10 GiB;
    - the release INSTALLED with its selfcheck passed.
  - **Gates:**

| Gate | Check | Time |
|---|---|---|
| G1 | services started, selfcheck 0 | 30 s |
| G2 | core.alive fresh, RUNNING or DEGRADED | 60 s |
| G3 | store writer, schema at schema_to | 60 s |
| G4 | Binance time read, \|offset\| < 1000 ms, account read if the key exists | 60 s |
| G5 | M§65 sequence complete, protection verified, no EXCHANGE_FAULT or DURABILITY_VIOLATION | 120 s |
| G6 | hub READY, four families | 120 s |
| G7 | portal /healthz 200 | 30 s |
| G8 | 10-minute stability; 3 crashes in 10 minutes means rollback | 10 min |

  - **Rollback:** any failure means an automatic rollback, then the same gates. A rollback across a schema the previous release does not support gives STUCK_SAFE (no entries, protection on, urgent e-mail), and "restore the pre-update snapshot" becomes a typed portal action.
  - **Migrations are expand-only.** A destructive change takes two releases.
  - **During a planned activation** /healthz answers 200 until the deadline, so the router watchdog stays quiet.
  - **Brain-target releases and CLI activation** need no UPDATE_HOLD; the fast path disarms while no brain answers, and the portal says so.
- Tests: forced failure at each gate gives a rollback; the schema refusal gives STUCK_SAFE; activation refused with a SENT/UNKNOWN order or an unprotected position; UPDATE_HOLD keeps the lva_ and resumes only through the predicate.
- Mutations: skip G5; activate with LIVE RUNNING; a rollback across the schema; the lva_ voided by UPDATE_HOLD.
- Acceptance: GATE (a), (c).

**FN32 Off-router encrypted backups, restore wrapper, reminders (M; gate a, b, c)**
- Files: src/trader/admin/vault/fileformat.py (.tbk1); src/trader/sys/recovery/export.py; backup.export verb; the trader_release `backup-pull` verb; the root wrapper `trader-vault backup restore <file>`; tests.
- Behaviour:
  - **.tbk1:** a 64-byte header (AAD) with magic, version, key_id, created_utc, release, chunk size and salt. The file key is HKDF-SHA256(tvk1, salt, "trader-backup-v1"). The tar is sorted with fixed mtimes and lzma-compressed (or compression.zstd if present, UNVERIFIED), in 4 MiB chunks. Each chunk is AES-256-GCM with a counter nonce, and the AAD binds header + index + last-flag.
  - **Contents:** the daily snapshot, vault.tv1 and the portal CA and leaf keys.
  - **Not included:** brain logins (Q14), the archive (re-downloadable; its manifests are inside), the tape (90-day retention; optional later).
  - **Export:** a portal download, or `ssh deploy@... backup-pull`. A weekly e-mail reminder when the last export is older than 7 days.
  - **Restore:** verifies every chunk; shows a diff; typed confirmation; core restarts and reconciles before any entry.
  - **After `vault rotate`:** a fresh export; the old key is kept 30 days.
- Tests: truncation, reorder and wrong-key refusal; kill -9 mid-export; canary scan of every backup path; a byte-equal DB after restore.
- Mutations: the AAD without the last-flag; the nonce reused.
- Acceptance: GATE (a), (b), (c).

**FN33 RouterOS kit and monitoring (M; gate a)**
- Files:
  - deploy/router/routeros/start-trader.rsc, watch.rsc, alert.rsc, upgrade.rsc, stop-trader.rsc, ups.rsc;
  - deploy/router/routeros/README.md: Arabic and English blocks, labelled run / do not run;
  - tests/unit/deploy/test_routeros_static.py;
  - the portal monitoring page (extends FN13 health with weight per minute, loop lag, brain quota, disk alarms).
- RouterOS scripts (deployment report RS1-RS12, adjusted):
  - **alert.rsc:** `/tool/e-mail/send` with `tls=yes` (STARTTLS required) and certificate-verification yes if RS0 shows the trust store holds the CA (else yes-without-crl; UNVERIFIED). It uses a SECOND app password of the sender mailbox, stored in RouterOS `/tool/e-mail` (Q8). A pending message is queued in a global until sent.
  - **start-trader.rsc:**
    1. wait up to 180 s for nvme1; if missing, a pending CRITICAL "unplug ALL power 1 minute";
    2. wait up to 120 s for `/system/ntp/client` status "synchronized" (value names UNVERIFIED, settled by RS0);
    3. start trader-vps, 20 s later trader-brain;
    4. the legacy recorder line only until image 0.3.0.
  - **watch.rsc** (every 1 min): nvme1; container running; /healthz; brain running; UPS. CRITICAL after 3 bad minutes, repeated every 15 minutes, then RECOVERED.
  - **upgrade.rsc:** blue/green with spare and park veths (RS1). The first real use is a same-version dry run.
  - **Containers** use `start-on-boot=no`, memory 5/6 and 3/4 GiB.
- Static tests: `policy=` on every set with source; no show-sensitive; no `/file` on nvme1; no IP, token, password or e-mail address in the repo texts.
- External dead-man (Q9): RS10 as an option.
- Acceptance: GATE (a).

**FN34 First-run wizard, Linux, 10 steps (M; gate a)**
- Files: src/trader_domain/wizard_model.py; src/trader/admin/api/wizard.py (wizard.status); static/wizard.*; tests.
- Steps (M§79 as amended):
  1. vault key (shell; state only);
  2. exchange key (the public key shown; the Binance steps with the Q1 permissions; set-id at the shell);
  3. providers;
  4-6. provider tests (Connected, Authentication Required, Unavailable, Rate Limited, Error);
  7. local AI;
  8. risk limits;
  9. mode: no paper account is displayed; GO LIVE later;
  10. health check.
  Plus e-mail setup (the shell wrapper and a test message) and the safety items (LA-4, RS8).
- Tests: state machine goldens; no secret input on any portal page.
- Acceptance: GATE (a).

**FN35 Dress rehearsal, router rollout, drills; V20 (M; gate a, b, c, then router)**
- Engineers: the dress rehearsal under arm64 emulation with the RouterOS layout (both containers, the nvme paths, env without and then with the vault key, image-receive, activate with a forced failure, rollback, backup export and restore, notify on a loopback SMTP fake).
- The lead gives him, in Arabic, the run blocks: RS0, RS1, RS3, RS4, RS5 dry run, RS7, RS8, RS9 when the UPS exists, and the e-mail setup.
- He runs DR-1..DR-8 and the D1-D6 deployment drills; the results are recorded. The phone pairing with the CA is tested.
- V20: the gate twice; arm64; container; every mutation of FN30-FN34 twice; the deployment checklist below; his Arabic report.
- **GO LIVE deployment checklist:**
  - 0.3.x in both containers;
  - the router scripts installed and the test e-mails received from the router and from core;
  - one off-router export downloaded and one restore drill passed;
  - RS8 done or explicitly declined (Q2);
  - RS7 taken;
  - NTP synchronized;
  - the active release hash equals the approved one.
- Acceptance: V20 GREEN, then the hardening round (section 7).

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
- manual-order bypasses: stop removed, resting entry, leverage above the cap, symbol-lock races, double submit, amend into a larger size [SIMPLIFIED by RULES-REVIEW-20261120 #44: the amend case runs with the later amend version];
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
[SIMPLIFIED by RULES-REVIEW-20261120 #44: the first version has Stop entries (Stop-Limit, Stop-Market); Take-Profit types used as an entry come later.]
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
| The SQLite version linked by Python in the image (RD-Q-58 grade) | FN23 records it. REMOVED by RULES-REVIEW-20261120 #24 (no decision is owed; the project stays on its current SQLite): ~~the grade must be decided before V19~~ |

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

========================================================================
AMENDMENT 1 2026-10-16 (the lead, from the user's decisions of 2026-10-15 night)
========================================================================
Sources: readme rows "One press of GO LIVE, then the bot runs everything" (with his confirmation of the human-only stops), "Alerts by e-mail" (with the self-recipient test), "Start it and forget it for months"; P4 AMENDMENT 4.
- The portal and the e-mails show the NEW hard limit risk.limits.max_total_loss_fraction (default 0.30) and its distance; its stop is one of the human-only stops: protection stays on, entries stop, and he gets an e-mail at once, repeated every 6 hours until he acts (the same for STOP LIVE, ENGINE_FAULT, an unresolved reconciliation mismatch, a liquidation of our position, withdrawals on, a key or account change).
- Q5 drill DR-9 (proof that the exchange-side stop is in place before a resting entry is allowed in LIVE) runs AUTOMATICALLY after GO LIVE with the minimum allowed size, inside his limits and under "nothing trades without the brains"; he runs nothing himself. Until it passes, LIVE entries stay capped-market, IOC, FOK or program-held conditionals.
- E-mail recipient: at setup the program first sends a test to the sender mailbox itself (he reads that mailbox on his phone); if no notice appears on his phone, the recipient setting switches to another address he names.
- Every question that needs his own act (Q1 key permissions, Q2 WireGuard peer, Q6 fonts download, Q8 router e-mail, Q9 heartbeat account, Q13 UPS, Q22 dedicated accounts) is asked at the step that needs it, by the lead in chat or by an e-mail from the program, never as a blocker earlier than needed.


========================================================================
P17 AMENDMENT 2 2026-10-16 (multi-venue: Binance + Bybit + OKX; source .cache/mv-design/PLAN.md section 4.11)
========================================================================
**P17 AMENDMENT 2.**
- The Exchanges page (MV28).
- Laws 4 and 5 amended per C13. Mode setup at activation is core's act, not a verb.
- FN4: per-venue sub-rows. FN12: per-venue events. FN13: per-venue archive and security.
- FN15: canaries for the new secret shapes. FN16: the per-venue key gate (C12). FN17: the peer matrix with venue.key.*.
- FN22: threat rows T-MV-01..19 and the egress hosts. FN28: the per-venue guard table.
- FN29: DR-9 is replaced by DR-9-V (MV29). FN34: wizard step "exchanges". FN35: rehearsal with three venues.
- (2026-10-16) NEW PORTAL PAGE "الدساتير والإعدادات" (readme row "Charter proposals by e-mail; every charter and limit editable from the phone"): every charter rule (current text, version, who added it and why), every ceiling and number he owns (risk per trade, daily loss, drawdown, total loss, leverage, fast-path loss, open positions, liquidity limits, alert settings) and the current working values the bot chose (read-only, with their history), each with an "تعديل" button and a "حفظ" button, phone-friendly; a save shows old -> new and asks one confirmation, is audited, takes effect at once WITHOUT a new GO LIVE press (his own loosening no longer voids the live authorization; P5 AMENDMENT 3 refined) and sends him an e-mail receipt (so an edit he did not make is noticed at once); pending charter-change proposals from the brains appear here with "موافق" / "رفض".

- **P17 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - FN4: the GO LIVE page, the ceilings and settings Save, resumes and START move to the safe-box page; the portal keeps the displays and the links.
  - FN12: the sender moves into sbox; core uses mail.send. notify.email.to, notify.email.from and notify.smtp.* leave core configuration and the settings.set pin; they live in sbox mail_identity. FN34's e-mail step becomes the trader-sbox wrapper `trader-safebox mail set` plus the sbox test mail. The other notify.* keys stay core keys.
  - FN13: the Updates page becomes النسخ المنشورة within "التطوير الذاتي".
  - FN16: the key gate facts come from sbox; Kraken's are v3/check general, transfer and the CIDR set.
  - FN17 (portal peer matrix): the core.sock peer matrix drops venue.key.*, venue.account.confirm_change, venue.disconnect and venue.trading.set ON (P5 AMENDMENT 5 E17).
  - FN17 (TLS): a NEW private CA is generated inside sbox at SI9 with nameConstraints (critical: iPAddress 172.31.0.0/16 and 10.77.0.0/24, plus the Q25 name if chosen), root valid 20 years; the old CA key files in trader-vps are shredded and excluded from .tbk1; FN34 gains the step "install the new root, remove the old one". FN17 (:1298) and C21 (:415) are amended (PC2-08): the trader-vps supervisor no longer creates or holds a CA. 30 days before the portal leaf expires it makes a fresh P-256 key and CSR (0600, root-only, never leaving trader-vps), calls the sbox.sock verb tls.portal_leaf (peer root), swaps key and leaf atomically, reloads the portal and logs the fingerprint. If the CA material is missing it never re-creates a CA (mutation: "supervisor re-creates a CA in trader-vps"); C-SB21 also runs after a trader-vps restart.
  - FN18 covers uids 1007, 1010-1013, 1120, 1131-1139 and 1201-1226. It adds --seccomp-filter (svc profile) to the trader-sbox supervisor table built by SI9, adds the seccomp clause to C-SB3 with the mutation "sbox started without the filter", and V18 must not be GREEN without it.
  - FN19 and C9 are amended by readme :173: the SI package path is automatic outside the safe box.
  - FN31: G0 "safe box READY"; the stage from the sbgk token; the G8 refinement for SI releases; the si peer; staged activation at his START; /data/releases/current uses the pending/tries rule.
  - FN32: .tbk1 is encrypted to sbox's X25519 public key, and never contains a CA key. sbox also makes its own sealed export (the vault, sbox.db, the journal heads, STATE, the pins, the high-water mark and the consumed ids, encrypted with HKDF(tvk1)), pulled like .tbk1; a restore runs only through `trader-safebox restore` and his act on the safe-box page (PC2-02).
  - FN33 (SAFE BOX):
    - start-trader.rsc, after the nvme1 and NTP waits: (a0) wait up to 90 s for the via-exit route to be active (or the EXIT netwatch up); on timeout log and continue (PC2-18); in its first 120 s sbox treats venue rejections as RELAY_PATH without an e-mail and re-reads once the route is up; (a) start trader-sbox; (b) wait up to 60 s for trader-sbox to be running and healthy, with the healthcheck-status syntax checked by /console/inspect (PC2-17; the script's exit codes are in si-design 4.1); on timeout queue a CRITICAL "safe box not healthy after boot" alert and continue (core waits at E13 S0 for READY, and the portal must come up to show the state); (c) start trader-vps, then trader-brain 20 s later (as before); (d) start trader-workshop 60 s after brain, never waited on. FN33 absorbs SI9's interim edits of LA-5's script unchanged (PC2-28);
    - stop-trader.rsc: stop workshop, then brain, then vps, then sbox last, each with its own stop-time;
    - an image upgrade of trader-sbox runs only under UPDATE_HOLD with no write in flight; the new container starts only after the old one has stopped; two trader-sbox containers never run at once; the new container gets a new root-dir and the SAME private data mount (si-design SF-P; C-SB27), and so does trader-workshop (C-W16);
    - watch.rsc: trader-sbox must be running and healthy (CRITICAL with the same 3-minute and 15-minute repeat rules); trader-workshop must be running (a WARN e-mail once a day, never CRITICAL);
    - alert.rsc shares the sender mailbox's Gmail limit (more than about 500 a day blocks sending for 1-24 h, DOC support.google.com/mail/answer/22839): CRITICAL repeats every 15 min for the first hour, then every 6 h, at most 48 a day;
    - test_routeros_static.py asserts the start order sbox, vps, brain, workshop, the reverse stop order, and that both new containers carry start-on-boot=no and restart-policy=on-failure.
  - FN34: the wizard step "pair your phone with the safe box" points to the safe-box page and the WinBox terminal approval; the step "trust the sbgk and bench keys" is removed (image code pins them); the step "install the new safe-box root certificate".
  - FN35 runs together with SI28. FN35's trigger "memory.events shows high" (P17 :1704, lab workers drop to 2) becomes "trader-vps UM above 85% of memory-high" (si-design 4.1 MX-2; PC2-03).
  - The 80% and 90% disk alarms are re-based on the readme :169 reserve, since the storage governor now also governs the CIJ, the shadow outputs, the SI logs and the coder transcripts (si-design 4.16).
  - RS8 (FN22 hygiene.rsc): if he accepts P17 Q2, it re-creates the phone peer with client-allowed-address=172.31.0.2/32,172.31.2.2/32 (and keeps that value if phone tcp/22 is dropped).
  - New portal page "التطوير الذاتي".


========================================================================
P17 / LX AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)". The same text is appended to .cache/linux-design/PLAN.md (LX).
**P17 / LX AMENDMENT FV.** FN4 GO LIVE package shows the switch matrix read-only; LX egress rows per FV task (NEEDS_ROUTER_ACT);
P17 C14 "unsupported Binance options" reads "supported, OFF by default".


========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Scope: every UNVERIFIED line of this plan (including section 10 and the amendments), checked against official sources on 2026-10-23 (no login, no account, router or exchange action). The original lines are NOT rewritten; this section settles or re-labels them.
Evidence: one file per fact plus INDEX.md in C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/p17-linux/ (question, answer, URL, quote, date, verdict).
Counts: CONTRADICTED 1, NOT WEB-VERIFIABLE 22, STILL UNVERIFIED 2, VERIFIED 14 (total 39).

**CONTRADICTED (the corrected fact and the task text that must change):**
- P17-01 Binance 90-day expiry of trading keys without an IP allow-list (settles :817, :1189, :1828, :1853 (first half)). Verdict: CONTRADICTED. URL: https://www.binance.com/en/support/announcement/updates-to-api-key-permission-rules-2021-07-26-11e4c2f44e7a47b9b5fc0e479c0b256f (and 2 more in P17-01-binance-key-90day-expiry.md).
  - Corrected fact: No 90-day expiry has been documented since 2023-10-24 (and the old rule named only the Spot & Margin Trading permission). Documented today: unrestricted-IP HMAC keys are read-only (not our key type), and a key that is not IP-whitelisted and inactive for 30 days is deleted.
  - Task text that must change: FN12 :817: notify.key_age.expiry_days 90 and notice_days [30,14,7,3,1] lose their exchange-expiry basis (keep them only as his own rotation reminder, worded as such, never "the key expires"). FN12 :1189 KEY COUNTDOWN: replace by key-health notices from FN16 (a permission flip, the key rejected or missing) plus an inactivity warning, e.g. when no signed request has used the key for 21 days (core stopped), before the 30-day deletion. Q18 :1826-1828: the 30/14/7/3/1 countdown and the 90-day sentence change accordingly; the static-IP allow-list stays optional hardening and also removes the inactivity deletion. Section 10 :1853 first half is closed. Other plans that carry the same 90-day assumption are outside lane D.

**VERIFIED:**
- P17-02 A documented expiry field in apiRestrictions (settles :1293, :1189 (second sentence), :1853 (second half)). Verdict: VERIFIED. No expiry field is documented; createTime is the only time field. URL: https://developers.binance.com/docs/wallet/account/api-key-permission. Plan: Settled as "no expiry field". FN16 :1293 wires nothing for expiry; :1189 "also uses a documented expiry field if FN16 finds one" has nothing to use; createTime is shown only as key age. Re-check only if the wallet change log adds a field.
- P17-08 compression.zstd in the Python 3.14 base image (settles :1553, :1893). Verdict: VERIFIED. The official python:3.14-slim-trixie image builds with libzstd-dev; compression.zstd is present. URL: https://raw.githubusercontent.com/docker-library/python/master/3.14/slim-trixie/Dockerfile. Plan: FN32 :1553: the zstd branch is the expected one; lzma stays only as the fallback. Add a one-line build check (import compression.zstd) so a base-image change cannot silently switch the .tbk1 compression.
- P17-09 RouterOS /tool/e-mail tls=yes means STARTTLS required (settles :1570 (tls part)). Verdict: VERIFIED. tls=yes sends STARTTLS and drops the session if TLS is unavailable. URL: https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/e-mail/. Plan: None; alert.rsc's tls=yes on port 587 is right. Use the argument name that RS0's /console/inspect shows (server).
- P17-10 The trust store behind /tool/e-mail certificate-verification=yes (settles :1570 (certificate part), :1862). Verdict: VERIFIED (mechanism; the presence of the smtp.gmail.com root in /certificate/builtin is a router read in RS0). certificate-verification uses the local store; builtin-trust-store's default covers email. URL: https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/e-mail/. Plan: RS0 becomes concrete: /certificate/settings print (builtin-trust-store covers email) and /certificate/builtin print for the root of smtp.gmail.com's chain; no CA import is expected. A test send with "yes" decides between yes and yes-without-crl, as the plan says.
- P17-11 /system/ntp/client status values (settles :1573, :1858). Verdict: VERIFIED. Status values: stopped, waiting, synchronized, using-local-clock. URL: https://manual.mikrotik.com/docs/7.24/cli-reference/system/ntp/client/. Plan: None: start-trader.rsc waits for status="synchronized"; it must treat using-local-clock as NOT synchronized.
- P17-14 The consumer Gmail sending limit (settles :1743, :1900, AMENDMENT 3 :1948). Verdict: VERIFIED. More than 500 e-mails a day blocks sending for 1-24 h. URL: https://support.google.com/mail/answer/22839?hl=en. Plan: None; :1743 and the AMENDMENT 3 DOC citation (:1948) stand.
- P17-15 Gmail app-password availability (settles :1900; :116, :1787 (the two app passwords)). Verdict: VERIFIED (the rules; whether HIS sender account qualifies is NOT WEB-VERIFIABLE, needs FN34 with his account). Needs 2-Step Verification; not with security-key-only 2SV, Advanced Protection or organisation accounts; revoked on a password change. URL: https://support.google.com/accounts/answer/185833?hl=en. Plan: FN34 states the preconditions (2-Step Verification on, not security-key-only, no Advanced Protection, a personal account). Runbook: changing the sender mailbox password revokes BOTH app passwords at once (the program's and the router's, Q8), so FN34 says to re-enter both after any password change; until then the healthchecks.io heartbeat (Q9) is the only independent alert path.
- P17-16 The token scope of a Gemini CLI / agy login (settles :1840 (Q22)). Verdict: VERIFIED (Gemini CLI; agy from an open issue, not from documentation). The Gemini CLI login requests cloud-platform (all Google Cloud data of the account). URL: https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/code_assist/oauth2.ts. Plan: Q22's reason is confirmed: the token is broad (all Google Cloud data of the account), so a dedicated Google account stays the recommendation.
- P17-19 The running and stopped flag names in /container find (settles :1856). Verdict: VERIFIED. Flags: stopped, starting, running, stopping, downloading/extracting, deleting, download/extract failed, starting-with-healthcheck, healthy, unhealthy. URL: https://manual.mikrotik.com/docs/7.24/cli-reference/container/. Plan: watch.rsc and the start/stop scripts may use running, stopped, healthy and unhealthy in find; the transitional flags (starting, stopping, starting-with-healthcheck, downloading/extracting) must read as "not yet", not as a failure.
- P17-27 APC UPS over USB with the RouterOS smart protocol; /system/ups/monitor fields (settles :1871). Verdict: VERIFIED (whether HIS model speaks smart signalling over USB is NOT WEB-VERIFIABLE until RS9). APC smart signalling over RS232 or USB (ups.npk); the monitor field names are listed. URL: https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/ups/. Plan: RS9 uses the field names above and tolerates absent "only shown" fields. Q13: buy an APC model that supports smart signalling over USB; installing ups.npk is a step of RS9.
- P17-34 The ACCOUNT_UPDATE field list (no liquidation price) (settles :1885). Verdict: VERIFIED. Position fields s, pa, ep, bep, cr, up, mt, iw, ps; no liquidation price (GET /fapi/v3/positionRisk has it). URL: https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Balance-and-Position-Update. Plan: FN3: the event parser must not expect a liquidation price; the portal takes it from positionRisk (within its request weight) or computes it.
- P17-35 Starlette TestClient with httpx2 instead of httpx (settles :1891). Verdict: VERIFIED. Starlette 1.2.0+ supports httpx2 in the TestClient; the project pins 1.7.0. URL: https://www.starlette.dev/release-notes/. Plan: None; FN2's check passes on the documented support.
- P17-36 The SQLite version linked by Python in the image (settles :1894). Verdict: VERIFIED (FN23 still records the runtime value of the pinned digest). The image links Debian trixie SQLite 3.46.1 (no WAL-reset backport): grade WARN (WAL_RESET_EXPOSURE). URL: https://sources.debian.org/api/src/sqlite3/?suite=trixie. Plan: Expect "SQLite 3.46.1: WARN (WAL_RESET_EXPOSURE)" in the image. REMOVED by RULES-REVIEW-20261120 #24: ~~RD-Q-58 must be decided before V19, as the plan says.~~
- P17-37 healthchecks.io e-mail alerts on the free plan (settles :1901 (Q9 :1791)). Verdict: VERIFIED. Free plan: 20 checks with e-mail; only SMS, WhatsApp and phone calls have plan quotas. URL: https://healthchecks.io/. Plan: None; Q9 and RS10 stand (e-mail alerts only; no SMS on the free plan).

**STILL UNVERIFIED:**
- P17-04 "The P5 UNVERIFIED exchange facts" on the pre-live page (:969). Verdict: STILL UNVERIFIED (outside lane D; settled by the lane that verifies p5-design/PLAN.md). URL: no public source. A pointer to the P5 plan's own list. Plan: None. The pre-live page should show the P5 verification results once that lane has appended them.
- P17-07 rewrite-timestamp with Docker Desktop's containerd store, and bit-identical rebuilds (:1515, :1892). Verdict: STILL UNVERIFIED (settled by FN30's two --no-cache builds on the laptop). URL: https://docs.docker.com/build/exporters/image-registry/. rewrite-timestamp exists since BuildKit v0.13; the docker driver lacks the oci/docker exporters; Docker Desktop behaviour is undocumented. Plan: None to FN30's test. Documented fallback if the two builds differ: a docker-container builder on a pinned BuildKit v0.13 or later with --output type=oci (or type=docker),dest=<tar>,rewrite-timestamp=true instead of --load plus docker save (the builder image is one more pinned download).

**NOT WEB-VERIFIABLE (left for the step named):**
- P17-03 The __Host- cookie prefix on an IP host (iOS Safari) (:886, :1882). Verdict: NOT WEB-VERIFIABLE (needs his iPhone pairing test at FN35). URL: https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/. Plan: None. The standard supports keeping the prefix as the first choice; the fallback stays.
- P17-05 arm64 latency of RiskEngine.evaluate for a manual intent (:1079, :1688, :1884). Verdict: NOT WEB-VERIFIABLE (needs the FN6 arm64 probe). URL: no public source. Plan: None.
- P17-06 iOS trust of a private CA with an IP SAN (:1307, :1882; AMENDMENT 3 FN17/FN34 (:1938, :1950)). Verdict: NOT WEB-VERIFIABLE (the IP-SAN and nameConstraints acceptance needs his iPhone pairing test at FN35; Apple's certificate rules are VERIFIED, see the evidence file). URL: https://support.apple.com/en-us/102390. Plan: FN34's step "install the new safe-box root certificate" must include its second half: Settings > General > About > Certificate Trust Settings > turn on full trust (installing the profile alone does not trust it for TLS). The portal leaf (FN17, SI9 tls.portal_leaf) must carry SAN IP:172.31.0.2 (plus 172.31.2.2 where used), EKU serverAuth, a SHA-256 signature and validity 365 days (within 825). The 20-year root is not limited by these rules. The critical nameConstraints root is part of the FN35 phone test.
- P17-12 Portal CPU, memory and loop lag on the CCR2116 (:1687, :1883). Verdict: NOT WEB-VERIFIABLE (needs the FN14 probe and FN35 measurement on the router). URL: no public source. Plan: None.
- P17-13 The core memory baseline (:1705). Verdict: NOT WEB-VERIFIABLE (needs the B12 measurement on the router). URL: no public source. Plan: None.
- P17-17 A closePosition STOP_MARKET algo order while flat (:1851 (with :378, :1499)). Verdict: NOT WEB-VERIFIABLE (needs the DR-9-V minimal live drill). URL: https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order. Plan: None.
- P17-18 Auto-cancel of a closePosition stop after a TP closes the position (:1852). Verdict: NOT WEB-VERIFIABLE (needs the DR-9-V minimal live drill). URL: https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order. Plan: None; S6 keeps cancelling orphans by id.
- P17-20 /container/set name= and interface= on a stopped container (:1857). Verdict: NOT WEB-VERIFIABLE (needs RS0 /console/inspect and the same-version dry run). URL: https://manual.mikrotik.com/docs/7.24/cli-reference/container/. Plan: None.
- P17-21 Whether container add file= needs the ftp policy (:1859). Verdict: NOT WEB-VERIFIABLE (needs the same-version dry run of upgrade.rsc). URL: https://manual.mikrotik.com/docs/7.24/authentication-authorization-accounting/user/. Plan: Until the dry run shows otherwise, give the script that runs container add file= the ftp policy with read, write and test.
- P17-22 Whether :execute survives closing WinBox (:1860). Verdict: NOT WEB-VERIFIABLE (needs the same-version dry run). URL: https://manual.mikrotik.com/docs/7.24/developer-guides/scripting/. Plan: None. If it does not survive, start upgrade.rsc from a one-shot /system/scheduler entry instead.
- P17-23 Whether /container/remove deletes the root-dir (:1861). Verdict: NOT WEB-VERIFIABLE (needs a dry run with a throwaway container on 7.24.5). URL: https://manual.mikrotik.com/docs/containers/. Plan: None. Keep a new root-dir per image version and delete old folders explicitly; never rely on remove for either outcome.
- P17-24 Whether RouterOS logs /tool/e-mail failures with secrets (:1863). Verdict: NOT WEB-VERIFIABLE (needs a failing test send on the router and a log read). URL: no public source. Plan: None.
- P17-25 start-on-boot=yes when the NVMe is missing (:1869). Verdict: NOT WEB-VERIFIABLE (needs DR-4). URL: no public source. Plan: None.
- P17-26 Container env values in /export, the binary backup and /system/history (:1870). Verdict: NOT WEB-VERIFIABLE (needs the canary probes V1, V2, V6 of FN22). URL: https://manual.mikrotik.com/docs/7.24/cli-reference/container/envs/. Plan: None; the plan already assumes exposure (encrypted backups, never onto nvme1).
- P17-28 Flush honesty of the SanDisk SSD Plus (and of the old USB bridge) (:1872). Verdict: NOT WEB-VERIFIABLE (needs DR-2, 12 cuts). URL: no public source. Plan: None.
- P17-29 The time from power restore to RUNNING (:1873). Verdict: NOT WEB-VERIFIABLE (needs DR-1). URL: no public source. Plan: None.
- P17-30 Whether a UPS-empty cold start latches the NVMe (:1874). Verdict: NOT WEB-VERIFIABLE (needs DR-6). URL: no public source. Plan: None.
- P17-31 The mount options RouterOS uses for nvme1 (:1875). Verdict: NOT WEB-VERIFIABLE (needs FN23's mountinfo read at FN35). URL: no public source. Plan: None.
- P17-32 Kernel 5.6.3 backports and the seccomp/io_uring behaviour of Bun, Node and Codex (:1876). Verdict: NOT WEB-VERIFIABLE (needs the B12 canaries, FN18, FN35). URL: no public source. Plan: None.
- P17-33 SSE through WireGuard to his phone (:1882). Verdict: NOT WEB-VERIFIABLE (needs his phone test at FN35). URL: no public source. Plan: None.
- P17-38 The router copy of mirror.py and start-recorder.sh equals the local copies (:204, :1907). Verdict: NOT WEB-VERIFIABLE (needs LA-1's SSH diff from the laptop). URL: no public source. Plan: None.
- P17-39 Re-published archive files: content or only upload time changed (:1908). Verdict: NOT WEB-VERIFIABLE (needs LA-1's sha256 comparison). URL: no public source. Plan: None.

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Scope: the reviewer findings for group p17-linux (C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/review-findings.json) that touch this plan, each re-checked on official sources on 2026-10-23 (no login, no account, router or exchange action). Earlier lines, including the lane D section above, are NOT rewritten; where they differ, this subsection wins.
Evidence (corrected in place): C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/p17-linux/ (INDEX.md and the per-fact files; their bytes before this review are in its pre-review/ folder). The worktree copy named in the Evidence line of the lane D section keeps the pre-review bytes.
Counts by primary label: unchanged (CONTRADICTED 1, NOT WEB-VERIFIABLE 22, STILL UNVERIFIED 2, VERIFIED 14; total 39). P17-01 gains a NOT WEB-VERIFIABLE residual and P17-16 a STILL UNVERIFIED part (agy).

**REAL (corrected):**
- P17-01 Binance 90-day expiry of trading keys without an IP allow-list (:817, :1189, :1828, :1853 first half; lane D entry :1973). Corrected verdict: CONTRADICTED for the 90-day rule (unchanged), plus a residual NOT WEB-VERIFIABLE check (needs his account at FN16 key creation). URL: https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072 and https://www.binance.com/en/blog/security/how-to-use-an-api-key-securely-5-tips-from-binance-8638066848800196896. The FAQ offers self-generated Ed25519/RSA keys as one route to other permissions but does not say outright that an unrestricted-IP Ed25519 key may hold the futures-trading permission; the blog does not define "inactive" for its 30-day deletion.
  - Plan text it changes: the lane D line "Section 10 :1853 first half is closed" now reads: the 90-day rule is closed, but :1853's check "his API Management page" stays as an FN16 key-creation step: confirm there that the Ed25519 key without an IP allow-list holds the futures-trading permission and shows no validity date. If the permission is refused, Q18's IP allow-list is needed for trading; if a validity date is shown, the countdown is rebuilt on that date. The lane D 21-day inactivity warning stays as written; because "inactive" is undefined, FN16's key-health notice (key rejected or missing) stays the backstop for a deletion.
- P17-02 A documented expiry field in apiRestrictions (:1293, :1189 second sentence, :1853 second half; lane D entry :1978). Corrected verdict: VERIFIED (none documented). Label only: the verified answer is that the documentation defines no expiry field (13 response fields re-read on 2026-10-23; createTime has no description). URL: https://developers.binance.com/docs/wallet/account/api-key-permission.
  - Plan text it changes: the lane D entry's "Verdict: VERIFIED" for P17-02 reads "VERIFIED (none documented)"; its plan impact is unchanged.
- P17-16 The token scope of a Gemini CLI / agy login (:1840, Q22; lane D entry :1985). Corrected verdict: VERIFIED for the Gemini CLI scopes; STILL UNVERIFIED for the agy scopes (no official documentation; settled when he logs in to agy with the dedicated Google account). URL: https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/code_assist/oauth2.ts (OAUTH_SCOPE: cloud-platform, userinfo.email, userinfo.profile). The former agy source, https://github.com/google-antigravity/antigravity-cli/issues/776, is an open user bug report in an issue tracker, not documentation; it is kept only as unofficial context. A search on 2026-10-23 found no official page that lists the agy scopes.
  - Plan text it changes: the lane D entry for P17-16 moves its agy part from VERIFIED to STILL UNVERIFIED; at his first agy login with the dedicated account, read the permissions the Google consent screen lists. Q22's recommendation (:1840, a dedicated Google account for Gemini/agy) does not change.

**REJECTED (no change):**
- P17-08 compression.zstd in the Python 3.14 base image (:1553, :1893; lane D entry :1979). Finding: VERIFIED is inferred from the build dependencies, and the template read is 3.14.9 while the project pins 3.14.8. Reason: not a defect. The evidence file already states both limits, and the lane D plan impact already adds the build check (import compression.zstd), which the reviewer also keeps as the real confirmation for the pinned digest. Re-checked 2026-10-23: the 3.14.8 revision of the same template (https://raw.githubusercontent.com/docker-library/python/7cc547b3ff/3.14/slim-trixie/Dockerfile, commit of 2026-10-01) also installs libzstd-dev, and upstream commit a83345bce8 (2025-10-08) is titled "Add "zstd" library during build to support "zstd" module in stdlib". Verdict VERIFIED and plan impact stand.


## ROOT / Kimi phase-interface coordination (2026-10-26)

User assigns Phase17 portal to Kimi and ROOT to finish5-16 with evidence/no duplication. Active FN0 two-file ownership stays isolated. ROOT owns upstream execution/runtime/release, not those portal files.

Packet `.cache/continuation-20261024/portal-coordination-20261026/phase-interfaces.json`, SHA256 `acb4d0ba23661bdec243112b056c01f186c3dda38b5136fc143acea21fa79288`, maps5-16 display data and actual readiness. It adds no product grant or scope. Read later amendments above; opening Binance-only/two-container prose is historical where superseded.

Read models carry source/version, as-of/freshness, actual mode and UNKNOWN/missing/error reasons. Actions use existing Core verbs/human switches; display is not authority or acceptance. Never synthetic balances, fills, account identity or READY. Provider account email differs from alert sender/recipient.

Actual router: TCP22 only; https://172.31.0.2 is not serving a portal. Core/portal host/release/bootstrap need wiring and independent acceptance.

Kimi: read packet and ACK in SAME HANDOFF; identify exact missing upstream producer/contract before implementing adapters. ROOT updates source/evidence as work closes. No exposed Kimi chat exists in Codex; shared-board receipt remains ACKpending.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### P17 owning delivery: charts and research/brain views

This user approval supersedes C18's blanket rejection of Lightweight Charts and the own-candles-only choice, plus the section-7 download ban ONLY for review/acquisition and qualified packaging of the explicitly allocated components. Keep locally served pinned assets, SHA-256 manifest, required license/NOTICE and TradingView attribution/link; no CDN or runtime downloads. H2 branding otherwise remains. Chart owner resolves the actual FN market consumer before implementation; candles/price/volume/trade markers use a qualified adapter, while unsupported depth/ring/custom visuals retain their existing design.

FN0 and market-view consumers own strict schemas, timestamp alignment, bounded history and malformed/stale/out-of-order updates; test reconnect/replay, no duplicated markers, Arabic/RTL/accessibility and large-history performance. B11/FN8 show existing authoritative brain status, quota/reset UNKNOWN versus known and selected OpenMausBot OSS interaction patterns; UI grants no extra provider/tool/trading rights. Reports/LE14b consume validated QuantStats/DuckDB/skfolio/VectorBT outputs and distinguish research results from accepted strategies. APScheduler schedule status is shown only if its phase owner qualified a real use.

Historical framework deferral under EXTERNAL-COMPONENTS-20261107 is superseded by PORTAL-REACT-TS-20261108: React+TypeScript is now approved for full P17. Lightweight Charts and selected OpenMausBot OSS React components still require compatibility/license/acceptance qualification; early plain-JS pages remain until migration. No Electron desktop/server, OpenMausBot secret store or enterprise module is added. Existing Core AdminApi authorization and SafeBox human actions remain authoritative.

## AMENDMENT JESSE-20261108 - selective research/validation reference

Authority: docs/spec/readme-answers.md "2026-11-08 - Selective Jesse research integration" and RULES-PRECEDENCE. Supplement the existing external-component and Hummingbot allocations: thirteen distinct candidates, not thirteen runtime frameworks. Existing phase owners keep source leases;5/6 priority and scope remain. Pin upstream commit/file licenses/dependency graph before reuse, compare against our current implementation, document ADOPTED/REFERENCE_ONLY/NOT_SELECTED with measured rationale, qualify LinuxARM64/Python3.14/resources and normal affected gates/review/merge/deploy. No full framework/second executor/ledger/risk engine or blanket dependency installation, paid/premium action, account import, LIVE or router change is authorized. Original FM2/PAPER/learning/risk/SafeBox/brain boundaries remain.

Existing LE14b/research/replay/strategy view owners may reuse Jesse's trade-explanation patterns: synchronized known-at-time candles/indicators, entry/exit reasons, every fill and outcome, experiment/seed/model/source lineage and links to our accepted journals. The canonical data comes from our audited AdminApi/Store/lab exports, using the already allocated chart adapter; do not embed a second dashboard/backend.

Inspect the actual license/availability of any proposed frontend asset or premium extension before copying; repository MIT does not imply that every advertised hosted/premium feature is included. No premium purchase, external service or Jesse MCP is required by this allocation. Any research-tool interface stays inside existing lab permissions; no new AI tool authority. Accessibility/Arabic/RTL, bounded payloads and no-secret/no-stale-evidence requirements remain.

## AMENDMENT AGENT-ENGINE-REFERENCES-20261108 - four selective candidates

Authority: matching readme-answers decision and RULES-PRECEDENCE; supplement external-components/Hummingbot/Jesse allocations to seventeen distinct candidates. These are approved scoped evaluation/qualified reuse tasks, NOT seventeen installed frameworks. Current phase owners and5/6 priority remain; no source lease transfer or completed-check replay. Freeze actual upstream commit, file license/NOTICE and dependency graph, compare measured gaps versus existing components, record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with evidence. Preserve one OMS/financial Store/risk/SafeBox authority and official provider/no-tools/UID boundaries. Qualify Python3.14/LinuxARM64/resources and affected normal gates/review/merge/deployment before actual adoption. No external registration/hosted connection/copy-trading/withdrawal/DEX/new venue/API subscription, paid call, credential import, LIVE or router change is authorized. Marketing, popularity, a successful comparison or an LLM risk opinion is not phase/risk acceptance.

LE14b/FN research views may use HKUDS AI-Trader as a design reference for experiment variants, evaluation timing and keeping long workers separate from responsive UI/API. Source/assets/derivative copying is BLOCKED until actual license grant verified; public README badge is insufficient. No external agent registration, platform connection/copy-trading, PostgreSQL/React migration or new dashboard/server dependency is approved. Use our existing AdminApi/journals/chart adapters, Arabic/RTL/accessibility and bounded authenticated read views. Show research versus accepted strategies explicitly; public scoreboards are not our accepted performance. Any multi-agent report consumes current validated phase9/LE outputs, never new execution authority.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

## AMENDMENT PORTAL-REACT-TS-20261108 - official full portal framework

P17/FN0: establish source/package boundary, typed API/SSE adapters, runtime validation and static build/dependency locks without changing backend verbs/authority. Existing page-task owners migrate their own screens with feature parity and bounded reusable React components; retain old pages until cutover acceptance. FN14/V17 verifies Arabic/RTL, keyboard/mobile accessibility, table/chart performance, stale/UNKNOWN/error UX and real router service budget. Phase18-20 security/recovery/release owners apply the phase responsibilities in the shared policy below; actual numbered FN task owner is resolved before source edits. No existing FN0/Kimi files are edited by this amendment.

Official user decision: full Phase17 portal uses React + TypeScript. Build it as versioned static HTML/CSS/JavaScript assets on the development/build host, serve the pinned assets through the existing router portal service, and execute React in the user's browser. Backend, Core, RiskEngine, Store, SafeBox and provider coordination remain in the router containers. No Electron, Node production server, SSR/Next server, external hosting/CDN or laptop runtime dependency is introduced. Build-time Node tooling is separate from product runtime and must be pinned/qualified with its dependency graph/licenses/hash locks.

Retain the currently working early portal/B11 and its authoritative APIs until the P17 migration is accepted. No Phase5/6/7/8 source rewrite or repeated passed tests is required just by the technology decision. P17 owns typed API/SSE adapters, shared components, browser state/reconnect, Arabic/RTL/accessibility, Lightweight Charts integration and migration/parity. TypeScript types do not replace server authority or runtime payload validation. Existing HUMAN actions, Host/Origin/CSRF/pairing, no state-changing GET, Decimal-string/time/UNKNOWN/stale semantics and least privilege remain.

React escaped text nodes replace literal textContent-only implementation rules for the full portal; do not use raw HTML/unsafe injection, inline executable content or unsafe-eval. Use a CSP-compatible production bundle with external stylesheet assets; inline-style/CSS-in-JS libraries require an explicit demonstrated safe CSP-compatible design, not relaxed CSP. No auth material, provider/exchange secrets or build-time secret injection in bundles/source maps/logs/browser persistence. Keep same-origin local assets, allowlisted endpoints and bounded/redacted telemetry. No new provider/tool/trading authority from the UI.

P18 qualifies the changed frontend dependency/input surface, XSS/CSP/CSRF/access control, supply-chain/provenance, secret isolation and exact API enforcement. P19 qualifies refresh/disconnect/reconnect/backoff, stale state/stream ordering, server/client epoch mismatch and retry/idempotency of accepted user actions with no duplicate effects. Disable persistent service-worker/offline mutation behavior unless separately qualified. P20 owns reproducible immutable build/asset hashes, version manifest, correct cache policy, compatible frontend/API rollout, cleanup-free rollback to a complete release and router deployment via the existing governed deploy path; no arbitrary production npm install. Native router CPU/memory/network plus browser bundle/render/large-table/chart tests remain real measured acceptance, not assumed from framework choice.

Affected acceptance phases:17 directly,18 security,19 recovery,20 packaging/deployment. Earlier B11/L12 and LE14b are interface/migration consumers only; do not move P17 implementation into5/6 or reopen completed1-4. Existing Kimi/portal/FN source ownership remains. Full phase-exit checks and the17-project usefulness checklist still apply; no actual implementation/install/gate/merge/release acceptance is claimed by this planning amendment.

## AMENDMENT PORTAL-DESIGN-CONTINUITY-20261108 - retain selected portal design

Authority: matching readme-answers decision and RULES-PRECEDENCE.

The user reaffirmed using the SAME previously selected design. React+TypeScript adoption changes implementation technology, not the visual identity or layout. Binding reference is readme-answers "Portal look, replaced (2026-10-15)" and Linux PORTAL STYLE AMENDMENT2; it superseded the earlier dark Pinterest style. Existing design-canvas reference: https://claude.ai/artifact/A6w635s3JJ1HGJRQvGDuKK (reference only; not newly fetched/recreated here). Reuse existing Main.dc.html/Trade.dc.html mockups where consistent with that decision; do not invent missing visual details or replace the approved design with a library template.

Retain warm off-white background, white cards with thin borders and large rounded corners, greeting/section typography and bundled local Arabic fonts, Arabic-first right navigation/account selector/search/balance, three large-number summary cards with limit rings,7-day activity and pastel provider tiles. Preserve green/red trading safety controls, approved content and functional requirements; original dark style remains optional dark mode, not the default. No third-party logo/name/illustration/copy is imported. Reuse our original design assets/tokens; OpenMausBot/Jesse/HKUDS/React components must be restyled to match our chosen design rather than importing their product identity.

P17 migration acceptance includes visual parity of representative existing/new pages across Arabic RTL, English LTR, mobile and keyboard/accessibility, preserving semantic stale/UNKNOWN/error/risk-control states. Any accessibility/responsive refinement stays consistent with the chosen style; a new visual direction needs a later explicit decision. React/framework/Lightweight Charts, static router serving, P18-20 qualification and original CSP/local assets/financial authority remain as approved. No change to phases5/6, no product code/install/gate replay or new source lease in this reaffirmation.

## AMENDMENT RULES-REVIEW-20261120 - the user's seven chosen rule-review items

Authority: docs/spec/readme-answers.md decision RULES-REVIEW-20261120 (user 2026-11-20). Marked in place above:
- #24 (REMOVED): the RD-Q-58 decision (private SQLite runtime) is not owed before V19; the project stays on its current SQLite and FN23 still records the version and grade.
- #44 (SIMPLIFIED): the manual Trade page's first version offers Limit, Market, Stop, TP/SL and Close (plus Cancel of his own pending entry); Trailing, Amend, Take-Profit types as an entry, the separate Reduce-only choice and BBO come later. Marked: C13, C14, the orders.manual.amend and orders.manual.protect verb rows, FN6, FN7, Q16, HX3. Q7 (same staged allocation and limits), Q17 (close a brain position) and the symbol lock are unchanged.

## AMENDMENT SIMPLIFY-P17-P20-20261126 - approved simplification of phases 17-20

User 2026-11-26 (readme-answers PLANS-TOP-DOWN-CLAUDE-20261126 and PLAN-SIMPLIFY-P17-P20-APPROVED-20261126), applying docs/spec/simplification-baseline.md (SIMPLIFY-ALL-PHASES-BASELINE-20261124) to this plan. The item-by-item verdicts in .cache/p17-design/SIMPLIFY-PROPOSAL-20261126.md (sha256 3a5eb047d8c3f0538a3c73d3f62d0a4e11a18e541f3967bfc9bc1d2c3c12f88c) are part of this plan and win over the earlier text of each item they name: KEEP items are unchanged; ALREADY_DONE items are not rebuilt (only their named remaining wiring is done); OBSOLETE text is replaced by the cited later decision; SIMPLIFY and REMOVE apply as written there; DECIDED items carry the user's answer.

Standing changes for every FN task (from the cross-cutting rows): no emulated arm64 or container leg (native router tests through the closed --target selector only); per task the pre-gate plus import-graph focused legs with a receipt, and ONE whole x86 gate plus ONE router A/B run in the final train; each mutant runs once on x86 and is rerun only when its subject, killing test, import-graph affected set or refusal path changed (lesson 46); V17-V20 and VX run the gate once, not twice. Every real protection of the baseline KEEP list stays.

NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. Removed everywhere in this plan: Q13, RS9, ups.rsc, the UPS check in watch.rsc, NTC.ON_BATTERY with `trader-ctl power on-battery|on-mains` and power.on_battery.*, the on-battery state in power/, the UPS monitor of 4.1, DR-6, the 'UPS absent' GO LIVE WARN and the UPS rows of section 10 (P17-27, P17-30). The known risk stays recorded: after some power cuts the NVMe returns only after the power is off a full minute (section 1); the existing start-trader-vps wait for nvme1 and the Phase 19 restart recovery remain.

| Item | Verdict | Change |
|---|---|---|
| P20/P20-HDR | OBSOLETE | Change the header to: needs V19 GREEN and the Phase 19 closure recorded under the 2026-11-05 delegation (every acceptance item verified with evidence). |
| P20/FN30-build | SIMPLIFY | Cut the acceptance requirement of two --no-cache builds giving the same digests. Keep SOURCE_DATE_EPOCH where it is free. Record the tar sha256 and verify it at image-receive and before activation. Use the existing no-ARM layer derivation when only files chang |
| P20/P20-GATES | SIMPLIFY | For each FN: the pre-gate, then focused x86 leg B plus the leg-A subset, then native router-pytest on trader-test, trader-test2 or trader-test3 for the router-specific checks (C15-C17, release tool, backup speed). The whole gate runs only in the ONE final trai |
| P20/FN32-format | SIMPLIFY | Specify sealing to sbox's X25519 key: an ephemeral key per file, HKDF of the shared secret, AES-256-GCM, with the header, index and last-flag in the AAD as now. Use zstd only, with a one-line build check 'import compression.zstd'; drop the lzma fallback. Use t |
| P20/FN32-contents | OBSOLETE | Core .tbk1 holds the daily snapshot plus the archive manifests. sbox's sealed export holds the vault, sbox.db, the journal heads, STATE, the pins, the high-water mark and the consumed ids. No CA key in either. |
| P20/FN32-export | SIMPLIFY | One weekly reminder covering both exports, sent by the sbox mailer, which is the only sender under AMENDMENT 3. One backup-pull verb returns both files. Keep the 7-day threshold. |
| P20/FN32-restore | SIMPLIFY | Every restore (.tbk1 and the sbox export) goes through 'trader-safebox restore' plus his act on the safe-box page. STUCK_SAFE's 'restore pre-update snapshot' links there. |
| P20/FN33-legacy-recorder | OBSOLETE | Drop step 4. The recorder and mirrors start from the image entrypoint (autostart-services.sh). |
| P20/FN33-watch | SIMPLIFY | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. watch.rsc keeps nvme1, containers, /healthz and brain; the UPS check is removed. |
| P20/FN33-upgrade | SIMPLIFY | Make upgrade.rsc the general form of AUTOSTART-PRODUCTION.md's candidate and rollback-definition procedure. Drop the spare/park veths and RS1. Keep the same-version dry run and the sbox and workshop rules (UPDATE_HOLD, no write in flight, old stopped before ne |
| P20/FN33-containers | OBSOLETE | Keep start-on-boot=no. Set each container's memory-high and memory-max from the FN35 native measurement under the MX-2 rule, not from fixed numbers. |
| P20/FN33-stop-ups | SIMPLIFY | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. stop-trader.rsc stays as written; ups.rsc is not written. |
| P20/FN33-monitor | SIMPLIFY | The page displays the MONITOR-ALERT-EARLY check's state plus the listed metrics. Do not build a separate alerting monitor. Keep disk alarms re-based on the reserve. |
| P20/FN34-ai | OBSOLETE | Keep the ten-step frame (RULES-PRECEDENCE). Steps 4-6 test each enabled external brain from the P8 list. Step 7 configures the local model for its helper roles. The wizard states plainly that entries stay blocked until at least one external brain is healthy. U |
| P20/FN35-blocks | SIMPLIFY | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. The run blocks drop RS9. |
| P20/FN35-drills | SIMPLIFY | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. DR-6 is not added to the rerun list (no UPS); DR-1 and the other skeptic additions stay. |
| P20/V20 | SIMPLIFY | Run ONE final-train whole gate (x86 full leg B plus the leg-A subset) together with ONE native router run on the same frozen commit (ROUTER-AND-LAPTOP-TOGETHER-20261121). Run the FN30-FN34 mutation list once on x86, with router-specific ones (C15-C17, release  |
| P20/FN35-checklist | SIMPLIFY | Wording: every product container runs the approved release; test e-mails come from the router and from sbox; 'approved' means GREEN-gated source under the 2026-11-05 delegation. Record the checklist as evidence rows of phase_gate row 20. Keep only the 'active  |
| P20/AM-PORTAL-P20 | SIMPLIFY | Ship the built React assets inside the release bundle, with each file's sha256 in release_manifest. Use immutable hashed filenames with long cache and a no-cache index. Roll back by activating the parent release (FN31). Drop the bit-identical rebuild requireme |
| P20/FN32-files | SIMPLIFY | AR-SB-03 in origin/main pyproject.toml:592-601 forbids cryptography in trader.sys and trader_domain ('only the safe box signs, seals and sends mail'). trader.admin.vault is a legacy holder that LX L6 moves into the safe box. Put .tbk1 sealing and opening once  |
| P20/C9-D3-LIVE-activation | DECIDED | USER 2026-11-26 approved the recommended default: Yes, only through FN31 (UPDATE_HOLD, G1-G8, automatic rollback, resume only via the FN25 predicate); STUCK_SAFE, every human-only stop and GO LIVE itself stay his. |
| P19/FN23-a | SIMPLIFY | Store opens core.db with create=False everywhere except `trader-ctl init` (today store.py:176 still uses create=True). If core.db or the vault is absent and there is no first-run token: exit 78 DATA_VOLUME_MISSING and create nothing. Drop install.json, its HKD |
| P19/FN23-b | SIMPLIFY | Add the ro / nobarrier / barrier=0 / data=writeback flag check to the existing volume.py mountinfo parser (read once at start), with no new sys/preflight/data_volume.py module. Read-only means HALTED STORE_READONLY; safety exits use the existing P5 VolatileJou |
| P19/FN24-b | SIMPLIFY | None. |
| P19/FN24-c | SIMPLIFY | None. |
| P19/FN24-d | REMOVE | No Phase 19 module. If PR 216 leaves clock_skew_now unwired, wire the existing ClockOffsetEstimator into it on the P5 branch; do not build it in Phase 19. |
| P19/FN24-e | REMOVE | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. No NTC.ON_BATTERY, no `trader-ctl power on-battery\|on-mains` wrapper and no power.on_battery.* keys. |
| P19/FN24-f | SIMPLIFY | Drop the heartbeat kill -9 loop. New writers are covered by the FN23 atomic-write static rule. |
| P19/FN25-S13b | DECIDED | USER 2026-11-26 approved the recommended default: Invalidate all pre-gap plans after any restart gap over 120 s; drop the kline gap read. |
| P19/FN25-S14 | SIMPLIFY | Keep ONE predicate, owned by P5. resume_model.evaluate_resume (main) is either that predicate as P5 consumes it, or a pure reason mapper for WAITING_FOR_YOU, never a second gate. Phase 19 adds only the WAITING_FOR_YOU display with its reason and the 6-hourly u |
| P19/FN25-UH | SIMPLIFY | No separate FN25 work. UPDATE_HOLD lives in release_model and FN31; it leaves through the same single resume predicate (FN25-S14). |
| P19/FN25-T3 | SIMPLIFY | Keep kills only around Phase 19's own new writes (S12 record, S13 invalidation write, ENGINE_FAULT/WAITING_FOR_YOU) in 2 states (flat; 1 protected position): about 6 cases instead of 60. |
| P19/FN25-T4 | REMOVE | Drop from Phase 19. |
| P19/FN26-c | SIMPLIFY | Measure the recorder/mirror REST weight at container start on the router first. If it competes, delay only their REST-polling jobs until core-ready or 120 s; streams start at once; lab and scout start after S11 by their own scheduling. Drop the order golden. |
| P19/FN26-d | OBSOLETE | Drop the uid-1006 move, adopt-tape chown, the ENABLED flag and C-S6, unless the user re-opens the uid choice (see open questions). |
| P19/FN26-e | SIMPLIFY | Keep K9 (exactly one emergency STOP per 300 s; verified protection kept) and one small K6 test; drop the order golden and C-S6. |
| P19/FN27-a | SIMPLIFY | Do not rebuild the core.db check. Phase 19 adds only the market.db quick_check, the rename to market.db.corrupt-<utc> and the rebuild. |
| P19/FN27-b | SIMPLIFY | Run TRUNCATE at graceful stop only. Add the hourly idle TRUNCATE only if WAL growth is measured on the router. |
| P19/FN27-e | SIMPLIFY | `trader-ctl store restore` only swaps the snapshot into place while core is stopped (atomic rename, current file kept aside). The next start converges through P5. |
| P19/FN27-f | SIMPLIFY | In the snapshot job itself, before COMPLETE, run integrity_check (instead of quick_check), the schema check and row counts on the copy, with the urgent e-mail on failure. Drop the separate monthly job and its drills.status row. |
| P19/FN27-g | SIMPLIFY | Keep the kill-mid-snapshot test; retention is ALREADY_DONE; for restore, test only the swap and its refusal while core runs, and reuse the P5 convergence fixtures. |
| P19/FN28-a | SIMPLIFY | Build the page as a React+TS screen on the existing guard_view types. The components row reads MONITOR-ALERT-EARLY's health facts; the drills row shows the single recorded DR result. |
| P19/FN29-a | OBSOLETE | Native router runs via linux_gate router-pytest on the trader-test containers, plus the x86 Docker legs. |
| P19/FN29-K1 | SIMPLIFY | Reuse the P5 E19/H2 native router evidence on the final-train head. |
| P19/FN29-K2 | SIMPLIFY | About 6 Phase-19-only cases (see FN25-T3). |
| P19/FN29-K3 | SIMPLIFY | Keep the snapshot and restore kills (FN27); drop the checkpoint and migration kills. |
| P19/FN29-K4 | REMOVE | Drop from Phase 19. |
| P19/FN29-K5 | REMOVE | Drop from Phase 19. |
| P19/FN29-K7 | SIMPLIFY | One supervisor unit test: the portal child is killed, the core child is untouched and the portal restarts with backoff. |
| P19/FN29-K8 | SIMPLIFY | Drop; reuse the P5 H2 evidence. |
| P19/FN29-K10 | SIMPLIFY | Unit test of FN23-c with injected EIO/ENOSPC (exit 75, no retry, no further write), not a container run. |
| P19/FN29-D | SIMPLIFY | Unit tests through the MountSource seam (missing /data, ro flag) plus injected ENOSPC, not container runs. |
| P19/FN29-C | REMOVE | Drop from Phase 19. |
| P19/FN29-G1 | SIMPLIFY | The FN25 S13 tests plus one integration through the real trigger/arming hook. |
| P19/FN29-REC | SIMPLIFY | One kill-and-restart test per tool (recorder, mirror) checking resume, no torn file and the gap row. |
| P19/FN29-DR1 | SIMPLIFY | Read the timeline from the OutageRecords of the drill restarts; no separate measurement tool. |
| P19/FN29-DR23 | DECIDED | USER 2026-11-26 approved the recommended default: One deliberate power cut with a flat PAPER account, plus evidence from the next natural outages (OutageRecord duplicate_orders 0, unprotected 0, sentinel clean); no 12 cuts and no LAN flush rig. |
| P19/FN29-DR4 | SIMPLIFY | Unit test here; the physical DR-4 runs once, in FN35, and its result is reused. |
| P19/FN29-DR5 | REMOVE | Drop from Phase 19. |
| P19/FN29-DR6 | REMOVE | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. No DR-6 UPS drill. |
| P19/FN29-DR9 | OBSOLETE | Drop from FN29; MV29 and post-GO-LIVE own it. |
| P19/V19 | SIMPLIFY | Run once: one final train (x86 full leg B plus the leg-A subset, one native router run on the same frozen commit). Each task's mutation evidence is recorded once and reused; there are no arm64 or container emulation legs. Each DR runs once and FN35 reuses the  |
| P19/P19-GATE | SIMPLIFY | Each task: pre-gate plus import-graph focused legs on x86 Docker, plus native router-pytest for timing, store or supervisor tasks. The whole gate runs only in the one final train. |
| P19/P19-PORTAL-RECOVERY | SIMPLIFY | Keep the no-duplicate-effect rule for accepted user actions (a real race) and the stale/epoch display. Test them once inside the P17 portal suite plus one portal-reconnect case across a core restart in FN29, with no separate campaign. The service-worker rule i |
| P19/AR-P-19-VP | OBSOLETE | These are retired Windows-laptop probes (Modern Standby, Windows Time, Task Scheduler autostart): DEPLOYMENT_DESKTOP.md:287, 293, 370 and GLOSSARY G-RV-08/09. The product runs on the Linux router only. 'ctl watch' is now the FN26-a supervisor auto-trigger. |
| P18/FN16-b | SIMPLIFY | Cut the core-side poll and lva_ voiding from FN16. FN16 only checks the sbox permission states end to end: one real flip through FakeBinance and the sim PERMISSION_FLIP fault blocks entries while protection keeps running, plus the mid-LIVE-flip mutant. The Bin |
| P18/FN16-c | SIMPLIFY | Drop the core `trader-vault key generate binance` wrapper from FN16. Rotation is the safe-box key flow, which prints only the public half. FN16 adds only a test that a new fingerprint blocks entries until his approval. |
| P18/FN16-d | OBSOLETE | Remove the countdown and the documentation-read step; the read is already settled. Show createTime only as the key's age. Key-health notices come from the sbox permission states: ON, UNKNOWN, KEY_REJECTED after 3,600 s. Keep the FN34 key-creation step where he |
| P18/FN17-a | SIMPLIFY | Keep, using the AMENDMENT 3 matrix (core.sock drops venue.key.*, venue.account.confirm_change, venue.disconnect and venue.trading.set ON). Reuse the existing sbox peer tests rather than duplicating them. Run the matrix natively on the router test container. |
| P18/FN17-c | SIMPLIFY | Cut the per-page corpus rendering. Keep: (1) a static check that refuses dangerouslySetInnerHTML, innerHTML and unsafe-eval in the portal source; (2) the corpus run once through the shared component(s) that render untrusted text; (3) an exact-CSP header test;  |
| P18/FN17-e | OBSOLETE | Remove CA issuance from FN17. Keep the AMENDMENT 3 mutant 'supervisor re-creates a CA in trader-vps' as a cheap check. |
| P18/FN18-b | SIMPLIFY | Cut scripts/seccomp_asm.py and its golden-byte tests. Generate the filters with util-linux enosys at image build and add one build check that the tool exists. If it is missing, stop and report instead of writing an assembler (measure first). Keep both profiles |
| P18/FN18-e | OBSOLETE | Drop uid 1006 and the tape part of FN18; the C-S6 adoption step is in Phase 19 FN26. Keep the recorder as trader 1000 per AUTOSTART. |
| P18/FN18-g | SIMPLIFY | Remove a tool.sock server only if one is on main by then. Otherwise drop the removal step and keep the check that trader 1000 reaches no core socket and nothing listens on tool.sock. |
| P18/FN19-a | SIMPLIFY | Cut it to the remaining piece: put the standalone recorder/history worker environment on trader-vps under a hash-locked file installed the same way. |
| P18/FN21-b | SIMPLIFY | Cut the nightly full-chain replay and the 365-day acceptance bound. The daily job verifies only the rows since the last verified anchor or checkpoint. A full verify runs only on `audit verify` (his request) or after a restore, and its time is measured on the r |
| P18/FN21-f | SIMPLIFY | Cut the separate product reimplementation. Apply the LA-1 rules (re-fetch by LastModified, prune daily files only after the monthly file verifies) to the deployed worker, at its daily full-speed schedule. |
| P18/FN22-b | DECIDED | USER 2026-11-26 approved the recommended default: trader-sbox gets a strict host allow-list generated from src/trader_safebox/data/egress.toml, checked by C-S7; trader-vps gets a port-only list (tcp/443, DNS, NTP); smtp.gmail.com is dropped from trader-vps bec |
| P18/FN22-c | SIMPLIFY | Cut the exhaustive actor x asset matrix and the separate T-MV-01..19 rows. Keep one short table, one row per real asset (exchange keys and the vault, money and positions, portal control, durable data, AI provider accounts, router admin), each naming its coveri |
| P18/V18 | SIMPLIFY | Cut 'the gate twice' to ONE whole x86 gate (full leg B, leg-A subset, tools) plus ONE native router run on the phase's dedicated test container, started together on the same frozen commit with receipts. Cut 'arm64; container' under emulation and replace it wit |
| P18/P18-GATES | OBSOLETE | Each FN gets the pre-gate plus focused x86 leg B (and the leg-A subset where encoding or file I/O is touched), plus native router legs only for router-specific checks (seccomp, noexec, /proc, sockets, TLS renewal). No whole gate per task. |
| P17/FN0-KEYS | SIMPLIFY | Register the runtime.dash.*, ui.* and exec.manual.max_per_min rows as listed, class H, AI reach NEVER. Drop notify.email.to, notify.email.from and notify.smtp.host/port/tls from core configuration. Replace notify.key_age.notice_days/expiry_days with key-health |
| P17/FN2-SEC | SIMPLIFY | FN2 adopts the L12 portal from PR 217 once Phase 6 merges it, with the self-tamper checks and their donor tests stripped. FN2 only adds what L12 lacks (SSE revoke within 1 s, SECURITY_EVENT on refusal) and does not repeat tests L12 already has. The netns/core. |
| P17/FN2-SHELL | SIMPLIFY | Build the shell as React+TS static assets in the selected light design. Asset rule becomes: no dangerouslySetInnerHTML, eval or new Function in source; no inline script/style; a built-bundle scan plus the exact CSP. GO LIVE in the safety bar becomes a link to  |
| P17/FN4-GOLIVE | OBSOLETE | The portal shows the package read-only (with the FV switch matrix) and a link to the safe-box page. Drop the press verb, the new runtime.golive key, the hash-freshness tests and the three press mutations from P17; the eight-line parity lives in P5 golive_packa |
| P17/FN4-PRELIVE | SIMPLIFY | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. The GO LIVE checklist drops the 'UPS absent' WARN; everything else stays. |
| P17/FN4-LIMITS | SIMPLIFY | The portal keeps the full display (every risk.limits key with value, hash, range, gauges, kill-switch trips, 'ينتظرك' waits) and links the Edit to the safe-box page. risk.resume for non-HUMAN trips and recon.resolve stay as core verbs with a typed reason (core |
| P17/FN12-SENDER | OBSOLETE | Drop the core SMTP files, the set-smtp wrapper, the notify/smtp_password vault entry, the smtplib grant, the EARLY SLOT, and the core tests for STARTTLS refusal, kill -9 queue persistence and loop lag while SMTP hangs. Those protections are tested in the safe  |
| P17/FN12-EVENTS | SIMPLIFY | Core only emits typed events (notify_model, on main) to sbox mail.send. Replace KEY_COUNTDOWN with key-health notices (from FN16) plus a 21-day inactivity warning (lane D). Add the stall events of MONITOR-ALERT-EARLY (bot, recorder, history mirrors) to the sam |
| P17/FN13 | SIMPLIFY | Keep Health, Data and archive (adding the early monitor's status and the new data sources: aggTrades top 50, Deribit, Bybit/OKX ratios), Security read (TLS fingerprint from the safe-box-issued portal leaf), Audit and Help (adding the safe-box page STOP as an e |
| P17/V17-TWICE | REMOVE | Each mutation runs once on x86 against the final source. The whole gate runs once, inside the final train. |
| P17/V17 | SIMPLIFY | V17 = one final train: one serial x86 whole gate (full leg B plus the leg-A subset) together with one native router run on the phase's own test container. Plus the scope scan, the Arabic report, and the real measurements PORTAL-REACT-TS requires (portal CPU, m |
| P17/ACCEPT | SIMPLIFY | Each FN piece gets the pre-gate plus its focused legs (affected set from the import graph, tests/architecture, tests/hardening), each with a source receipt. Router-specific checks (TLS from another netns, emergency path with core.db unwritable, evaluate latenc |
| P17/FN13-KEYAGE | SIMPLIFY | Lane D P17-01/P17-02 (PLAN 1977-1982, 2033-2034): there is no 90-day expiry and no documented expiry field. Show the key age from createTime, key-health (permission flip, key rejected or missing) and the 21-day inactivity warning, never 'the key expires'. The  |
| P17/FN2-BUNDLE | OBSOLETE | PORTAL-REACT-TS (PLAN 2100, 2106): the pinned React build produces the content-hashed static assets, and P20 owns reproducible immutable builds and asset hashes. A separate plain-JS bundler would be a second build pipeline. Asset hashes and manifest equality s |
| CROSS/LAW-1 | SIMPLIFY | Keep: read this plan, the task's source-plan sections with all amendments, and the cited decision rows. Replace the serial rule with: one owner per phase, one writer per file (PARALLEL WORK LAW 1, SPEEDUP-13 #12). Drop the CRYPTO-brain sentence. |
| CROSS/LAW-10 | OBSOLETE | Replace with: work goes to a branch and PR; merge only after its gates, review and exact head are verified (AGENTS section 4 'Pull requests'). |
| CROSS/GATE-PER-TASK | SIMPLIFY | Per FN task: the mandatory pre-gate plus the import-graph focused legs it prints (plus tests/architecture, tests/hardening when named), with a receipt. Once per phase verifier (V17-V20, VX): ONE x86 whole gate and ONE native router A/B run on the same frozen c |
| CROSS/GATE-C-CONTAINER | OBSOLETE | Replace with: tasks that change the image run the x86 synthetic image controls (scripts/container_checks.py), then a native trial of the derived image on a throwaway router test container (the AUTOSTART pattern), with RouterOS steps by the user. |
| CROSS/GATE-MUTATION | SIMPLIFY | Mutants run on x86 legs only, once. After each mutant, verify the restore by clean-tree identity (lock-free git status/tree hash), not a gate re-run. The verifier re-runs only mutants whose subject file or killing test changed since their recorded kill, and re |
| CROSS/T6-HEADER | SIMPLIFY | One owner per phase and file leases. Close each task with its focused legs and acceptance, plus one short HANDOFF line naming the receipt (SPEEDUP-13 #9). |
| CROSS/LA-3 | SIMPLIFY | Add one correction note to readme-answers row 'Archive downloads approved' (l.175): 'rarely re-published; re-fetched by LastModified; nightly sync 15:30 UTC'. Drop the MEM and docstring parts. |
| CROSS/HX-ROUND | SIMPLIFY | One independent reviewer who built none of the areas walks the six HX checklists. It first maps each case to an existing FN test, then attacks only the cases with no test. Each finding gets an HX-fix with its reproduction test (one causal control and one mutan |
| CROSS/HX4 | SIMPLIFY | Drop the CHR option and keep the text review plus DR-4 on the real router. For kills, check that the FN kill matrix covers every journal/snapshot/export/activation state and add only the missing ones (deterministic kill points), with no second 200-iteration lo |
| CROSS/VX | SIMPLIFY | One x86 whole gate and one native router A/B run on the same frozen commit. Mutants run once on x86, only those whose subject or test changed since their recorded kill. No container emulation (image trial per GATE-C). Keep the scope scan, phase_gate row 20 evi |
| CROSS/Q1 | DECIDED | USER 2026-11-26 approved the recommended default: Reading + Futures only per venue (SINGLE_KEY_FUTURES), asked at the FN16 key step; if he keeps 'everything', FULL_TRADING with WARN lines. |
| CROSS/Q2 | DECIDED | USER 2026-11-26 approved the recommended default: Yes: re-create the phone WireGuard peer before GO LIVE (RS8 one block, QR to the phone), drop phone tcp/22, keep only 8443. |
| CROSS/Q6 | DECIDED | USER 2026-11-26 approved the recommended default: Yes: IBM Plex Sans Arabic + Noto Naskh Arabic (SIL OFL), pinned with sha256 and licences; system fonts until then. |
| CROSS/Q8 | DECIDED | USER 2026-11-26 approved the recommended default: Yes: router-side e-mail with a second app password in RouterOS /tool/e-mail (FN33/FN34 step). |
| CROSS/Q9 | DECIDED | USER 2026-11-26 approved the recommended default: Required: external heartbeat on healthchecks.io (free, e-mail alert); he creates the account at the RS10 step. |
| CROSS/Q13 | REMOVE | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. No UPS purchase; Q13 is closed as NO. |
| CROSS/Q18 | SIMPLIFY | Replace with the lane-D wording: FN16 key-health notices (permission flip, key rejected or missing) plus a warning after 21 days without a signed request, before the 30-day inactivity deletion. Any 90-day reminder is worded only as his own rotation reminder. A |
| CROSS/U10-ROS-SETTLED | SIMPLIFY | Close these. Retarget the remaining 'same-version' checks to the router's actual RouterOS 7.25 (not 7.24.5). |
| CROSS/U10-HW-NVME-BOOT | OBSOLETE | Close. DR-4 covers the missing-disk behaviour. |
| CROSS/U10-HW-UPS | REMOVE | USER NO-UPS-20261126 («الغيها تماما»): no UPS is bought or supported. The APC protocol and UPS-empty cold-start rows (P17-27, P17-30) are no longer to be verified. |
| CROSS/U10-REPRO | SIMPLIFY | FN30 adopts the deterministic derivation pattern of scripts/router_test_image.py and router_autostart_image.py. Two no-cache Docker builds are needed only if a full base rebuild is unavoidable. |
| CROSS/U10-SQLITE | OBSOLETE | FN23 only records the version and grade. |
| CROSS/U10-ARCHIVE-COPY | SIMPLIFY | Add mirror.py to the deploy manifest instead of a one-off SSH diff. |

### ADDENDUM PHASE-1-4-GAPS-20261126 (user 2026-11-26: «اي أضفها وعدلها ونظفها تماما مع ازاله تامه لكل شي غلط»)

A read-only check of the closed Phases 1-4 against the 2026-11-26 decisions (four checkers and four skeptics) found no behaviour that breaks today, but these gaps that no plan item covered. They are binding items of this plan; the code change lands with the phase that builds the feature, under one writer per file. Details and line references: .cache/claude-85437152/phase-1-4-check-20261126/findings.json.

1. Portal listener: posture.py dashboard_bind_host '127.0.0.1' (loopback only) and the trader_dash docstring contradict a portal served from the router to the laptop and the phone. FN2 redefines it: bind the container interface, restricted by runtime.dash.allowed_clients and the forward/egress rules; never 0.0.0.0 without the client allow-list; update test_defaults.py in the same commit.
2. Arabic and alerts: FN0 widens ui.locale to Literal['ar','en'] with default 'ar' and moves the test_defaults.py pin with it; the notify.* default reasons citing 'RD-Q-44: no off-PC alerts' are rewritten to the approved router e-mail and external heartbeat (Q8/Q9) in the same commit.

### ADDENDUM BENCHMARK-PERCENT-30M-20261127 (user 2026-11-27)

FN3 benchmark card: the fixed 10,000 USD daily figure and the 1,000,000 USD equity figure are replaced. The card shows, per venue and for the total of all venues, the day's net result as a percentage of the equity at the start of the UTC day against a daily benchmark of 10 percent, a compounding line that follows the real balance (each day's target = the actual equity at the start of the UTC day times 1.10), and the distance to an equity benchmark of 30,000,000 USD. Text stays plain: "للعرض فقط، ليس هدفاً ولا ضماناً". Keys: bench.daily_pct (Decimal 10, class H, AI reach NEVER) and bench.target_equity_usd = 30,000,000; bench.daily_usd is dropped. Every FN3 pin stays: bench.* is read only by trader_dash views, never in a core.sock request, never in an Evidence Pack or prompt (INV-17, RK-75..RK-79); a day under 10 percent changes nothing in trading. The metamorphic test RK-T03 covers the new keys (absent, 0 or 1e9 give identical verdicts).

### ADDENDUM ACCOUNT-STATEMENT-EXPORT-20261127 (user 2026-11-27)

New portal function (FN3 account pages): a complete account statement for any date range, per exchange and for the total, downloadable as a printable PDF and an Excel-readable CSV/XLSX: every order and fill (UTC time, symbol, side, quantity, price, maker/taker fee, funding paid/received, realized PnL), deposits and withdrawals as observed, balance at the start and end of the period, and a SHA-256 digest of the statement shown on its last page and kept in the audit, so a later copy can be checked as unchanged. Source: the bot's own append-only core records (never pruned; the rolling history deletion covers only public market archives), reconciled against the exchanges' own records. The portal also links each exchange's official statement page. Read-only, no new authority; a paper-mode statement is labelled PAPER.

### ADDENDUM HUMAN-WAITS-ONLY-20261127 (user 2026-11-27)

ADDENDUM HUMAN-WAITS-ONLY-20261127 (user 2026-11-27): the bot waits for the user ONLY in these cases: the per-exchange total-loss stop (40 percent from that exchange's highest equity), an exchange key that has withdrawal permission enabled (he removes it on the exchange site), a missing or changed exchange key (he enters the new one in the portal), and his own STOP. Everything else resumes automatically after its own checks: repeated ENGINE_FAULT (restart, self-check, resume), an unresolved reconciliation mismatch (adopt the exchange's records as the source of truth, correct the bot's records, resume), and a liquidation of the bot's position (record, review, resume at reduced size for a period). This replaces the longer human-only stop list of P4 AMENDMENT 4 and P17; the code change (risk trips and their resume classes, with their tests and mutants) lands with the risk-limit change right after PR216 merges.

### ADDENDUM PORTAL-LIVE-DESK-20261127 (user 2026-11-27)

User 2026-11-27, after comparing our portal plan with a promotional "agent desk" video (X @0xTenzo, a rendered 24 h replay with invented coin names; only its layout ideas are used, nothing is copied): «ضيفها بنفس الوان تصميمنا». Three live views are added to Phase 17, in OUR approved design (PORTAL-DESIGN-CONTINUITY-20261108: warm off-white background, white cards with thin borders and large rounded corners, pastel provider tiles, the green/red trading safety colours, Arabic RTL first, React + TypeScript, Lightweight Charts). No new verb, authority or exchange request; every figure keeps its age and greys when stale; no demo or invented data (an empty state says so); AI text renders inert; the motion is the same on the phone and the laptop, and only the size and layout adapt to the screen (user 2026-11-27: «لا تشتغل طبيعي عالجوال بس البوابه تفرق بالحجم بين الجوال واللابتوب»).

1. Live brains desk (FN8, also a compact card on Home): one card per brain seat (provider, role, sign-in state) arranged around the decision card; when a seat's real answer for the current discussion arrives, its line to the centre lights briefly and the seat shows its last advice in one line (side, confidence, or SKIPPED with its reason, or TIMEOUT); the centre shows the live state (idle, discussing <symbol>, verdict) with the Risk Engine verdict and the execution result as they are journaled. Source: the existing discussion journal and decision log through the one SSE stream (lists at 1 Hz); nothing is drawn that the journal does not hold.

2. Live decision feed (FN3 Home, beside the 7-day activity card): newest first, one line per real event: entry filled, take profit, stop, manual close, and every refused or skipped candidate with its closed reason code (Risk Engine refusal, a brain NO TRADE, a protection or data-quality refusal), each with symbol, exchange, time and, for a closed trade, its net result after fees and funding. Header counts for today (UTC): closed trades, wins/losses, refused. Bounded to the last 200 lines with a link to the full decision log (FN8) and the missed page (FN9). PAPER results are labelled PAPER and never shown as his money (FN3 field pins).

3. Live mini charts and the position bar (FN3 Home/Trading Center, FN5 read side): a grid of small candle charts for every open position and, after them, the symbols the bot is currently arming or discussing (at most 8 in all), each with the timeframe of its plan, our entry, take-profit and stop lines (a line comes from the actual exchange-side protective order and is marked PLANNED when only the plan holds it), the program's and his fill markers, and the symbol's net result today. Candles come from the market hub's already tracked candle stream; a mini chart opens no depth or trades stream and adds no REST call (FN5 governor rule kept). Each open-position card gets a horizontal bar from the stop to the take-profit with the mark's place on it, the unrealized result and R now, and the protection state VERIFIED/PENDING/MISSING as before.

Tests (in the owning FN tasks): fixtures prove each view draws only journaled events, greys at the stale age, renders AI text inert, opens no new exchange stream or REST request, labels PAPER, and keeps visual parity with the approved design in Arabic RTL and on the phone layout. Mutations: an invented event drawn; a stale figure not greyed; a mini chart that subscribes depth; a PAPER result shown as his money.
