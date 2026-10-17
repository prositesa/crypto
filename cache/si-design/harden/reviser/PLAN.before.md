# SELF-IMPROVEMENT PIPELINE AND THE SAFE BOX: IMPLEMENTATION PLAN

- Date: 2026-10-16. Role: planner. Status: design only. No product code, no git write, no download.
- Sources merged: five investigator reports. They are (1) the SI architect, (2) the safe-box architect, (3) the security engineer, (4) build-test and (5) governance-portal. Their scratch files are under .cache/si-design/{architect,safebox,build-test,governance-portal}/. The planner's own scratch is .cache/si-design/planner/sign_bench.py.
- Decision rows that bind this plan, read in full: docs/spec/readme-answers.md :171 "Full freedom", :172 "What 'isolated' means", :173 "SAFE BOX" and :174 "Kraken added as a fourth exchange". Also every row dated 2026-10-15 and 2026-10-16 that is cited below.
- Section 6 contains the exact texts of P4 AMENDMENT 8 and P5 AMENDMENT 5, ready to append to those plans. P4 R8-R14 and P5 E0 wait for them.

========================================================================
## 1. ملخص للمستخدم
========================================================================

- **ماذا يعطيك:** البوت يطوّر برنامجه بنفسه وينشر التحديث بنفسه، بما فيه محرك المخاطر وتنفيذ الأوامر والمطابقة وأوامر الحماية.
- **كيف يمر كل تغيير:**
  - العقول تقترح التحسين ومعه الدليل من سجلات البوت والمكسب المتوقع، ويُسجَّل ذلك قبل كتابة أي سطر.
  - أداة برمجة رسمية تكتبه في "ورشة" معزولة على الراوتر، بلا مفاتيح وبلا اتصال بالمنصات.
  - بعدها الاختبارات الكاملة، ثم مراجعة عقل من شركة أخرى، ثم تشغيل "ظل" على السوق الحي بلا أوامر.
- **التحديث الأساسي** (المخاطر، التنفيذ، المطابقة، الحماية، الحفظ):
  - يُجرَّب أولاً صغيراً على منصة واحدة، ثم يُعمَّم.
  - بعده يصلك إيميل بالعربي فيه: ماذا تغيّر ولماذا، والنتائج، وزر رجوع بضغطة.
  - أي تراجع في الأداء يرجع للنسخة السابقة وحده ويخبرك.
- **الصندوق الآمن:** برنامج صغير في حاوية مستقلة على الراوتر.
  - هو وحده يملك مفاتيح المنصات الأربع وكلمة مرور بريد البوت.
  - هو وحده يوقّع كل طلب ويرسله، بعد أن يفحصه بنفسه من قراءاته الخاصة للحساب: سقوفك، والعقود فقط (لا سبوت ولا تحويل ولا سحب)، وقرار صالح من العقول.
  - أوامر الحماية والإغلاق تمر دائماً. باقي البرنامج لا يرى أي سر، ولا يستطيع البوت تغيير هذا الصندوق.
- **ضغطتك تُطلب في حالات قليلة فقط:**
  - تغيير في الصندوق الآمن، وهدفنا مرتان في الشهر على الأكثر.
  - حفظ سقوفك وأرقامك.
  - ضغطة GO LIVE.
  - التشغيل بعد إيقافك، أو بعد وقف الخسارة الكلية 40%.
  - كلها في صفحة واحدة يقدّمها الصندوق نفسه على جوالك، لأن البوت يستطيع تغيير صفحات البوابة العادية. الإيقاف متاح من كل مكان دائماً.
- **أعمالك مرة واحدة:**
  - سطور جاهزة تلصقها في الراوتر: حاويتان جديدتان، ووصول الجوال لصفحة الصندوق.
  - ربط جوالك برمز يصلك بالبريد.
  - تسجيل الدخول في أداة برمجة واحدة على الأقل، وننصح باثنتين: Claude Code وCodex.
- **ما يجعل سقوفك حقيقية:**
  - الصندوق لا يسمح بصفقات مفتوحة لو ضُربت أوقافها كلها معاً لتجاوزت حد اليوم أو التراجع أو الخسارة الكلية.
  - ويفرض قاعدتك بنفسه: رفع الحجم درجة واحدة في الأسبوع على الأكثر، والرجوع للبداية بعد أي إيقاف تلقائي.
- **بصراحة:**
  - داخل سقوفك، قد يخسر تحديث سيئ حتى السقوف قبل أن يُكتشف. التجربة الصغيرة والرجوع التلقائي يقصّران المدة فقط.
  - الراوتر أبطأ من اللابتوب 5 إلى 6 مرات:
    - الاختبارات الكاملة تأخذ نحو نصف ساعة إلى ساعة عند الإطلاق.
    - التحديث الأساسي يأخذ يوماً إلى يومين من الفكرة إلى التعميم.
    - تحديث أساسي واحد كل يومين على الأكثر.
  - أثناء تجربة تحديث أساسي يتوقف فتح صفقات جديدة على المنصات الأخرى ساعة إلى ثلاث تقريباً. الحماية والإغلاق مستمران.
  - البرمجة تأكل من اشتراكات العقول نفسها، فالتداول أولاً، وفي الأيام المزدحمة لا يُبنى شيء.
  - لا يوجد اختبار يثبت أن كوداً آمن مئة بالمئة. الحماية الحقيقية هي الصندوق الآمن، ولا شيء من هذا يضمن ربحاً.
  - بحساب نحو 200 دولار في المنصة، التحسينات الصغيرة في التنفيذ تحتاج أسابيع حتى تُقاس.
- **أسئلة، ونأخذ المقترح ما لم تقل غير ذلك:**
  - حاويتان جديدتان [نعم].
  - صفحة الصندوق على جوالك لحفظ السقوف وGO LIVE والتشغيل [نعم].
  - قاعدة "مجموع خسائر الأوقاف لا يتجاوز الحد" [نعم].
  - الصندوق يفرض صعود الحجم درجة في الأسبوع [نعم].
  - إيقاف الدخول في المنصات الأخرى أثناء التجربة الصغيرة [نعم].
  - الصندوق يضع وقفاً ناقصاً بعد 30 ثانية، ويغلق إذا تجاوز التراجع أو الخسارة الكلية ولم يغلق البرنامج [نعم].
  - التداول اليدوي يُفتح بجلسة ساعة من صفحة الصندوق [نعم].
  - المكتبات التي يضيفها البوت عمرها 14 يوماً على الأقل [نعم].
  - الحد 10 صفقات مفتوحة للمنصات الأربع معاً [نعم].
  - الأسئلة كاملة في القسم 9.

========================================================================
## 2. WHAT I CHECKED MYSELF (with evidence)
========================================================================

| # | Fact | Evidence |
|---|---|---|
| E1 | The SAFE BOX row makes EVERY part automatic except four groups: vault and signing; the ceiling guard with the allow-list and brain authority; the withdrawal lock and no-secrets-to-AI; the SI classifier, tripwires, sandbox and guarding tests. It asks for "a few small modules kept separate and minimal". It does NOT prescribe "own process and uid". That wording comes from the P5 placeholder and from the computed task, and the choice of boundary is this plan's | REPO docs/spec/readme-answers.md:173; .cache/p5-design/PLAN.md:2057-2058 |
| E2 | Row :172 defines "isolated" as two things. (1) The WORKSHOP: a separate copy, no keys, no vault, no exchange network. (2) No strategy code ever holds the raw key; "only the signing layer touches the key" | readme-answers.md:172 |
| E3 | Row :171 originally required his tap for Risk Engine, execution, keys and security changes. Row :173 supersedes it for everything outside the safe box | readme-answers.md:171, :173 |
| E4 | Kraken Derivatives is a FOURTH venue with "the SAFE BOX guard and endpoint allow-list". .cache/kr-design holds only research folders (account-costs-history, integration, kraken-api, quant-xarb; last change 07:17) and has no PLAN.md yet | readme-answers.md:174; LIVE `ls .cache/kr-design` |
| E5 | His ceilings: risk per trade 10%, daily loss 20%, drawdown flatten 25% with a 24 h rest, total-loss stop 40% (waits for him), leverage 50, fast-path daily loss 10%, 10 open positions. Climb rule: "one step a week at most after 30 trades with proven net edge, back to the start after any automatic stop". "Each exchange stops alone" | readme-answers.md:168; .cache/p4-design/PLAN.md:1619-1621 |
| E6 | The liquidation rule is "at least 3 x the stop distance BEYOND THE STOP". The liquidation distance from the entry is therefore at least 4 stop distances. The older R1 wording "3 stop distances away" (P4 :1303) is superseded by AMENDMENTS 6-7 | P4 PLAN:1612, :1620, :1303 |
| E7 | His Save on the charter and settings page "shows old and new values, asks one confirmation, applies at once without a new GO LIVE press, is audited, and e-mails him a receipt" | readme-answers.md:170 |
| E8 | The vault key stays readable to root in trader-vps for the container's lifetime: "The root-only wrappers ... read the same value from /proc/1/environ (the original env block of PID 1, root-only)". Core is "the only process that holds the vault key" | REPO .cache/linux-design/PLAN.md:34, :21, :458 |
| E9 | RouterOS gives container root every capability (CapEff 0000003fffffffff, root inside = uid 32768 outside) | REPO deploy/router/README.md:47-50 |
| E10 | Core is "the only process with the vault key and the signer". WRITE_TABLE 4.4 still allows MARKET entries. The WebSocket API is planned as a secondary order path | P5 PLAN:387, :612-628, :2014 |
| E11 | The fixed-IP relay route was planned for 172.31.0.2. The MV addendum proposes a second source address (172.31.0.3) only for signed traffic. Measured through the tunnel versus the home line (kept-alive REST): Binance 187 vs 293 ms, Bybit 150 vs 227, OKX 248 vs 258 | readme-answers.md:160; .cache/mv-design/PLAN.md:2075-2077 |
| E12 | Decision quorum: "FINAL + RISK + at least one of BULL/BEAR"; "a single provider never forms a decision quorum alone". Armings are decided by RISK and FINAL. DRILL consent is valid for 15 min. Mutation M43 forbids the local model in FINAL | .cache/brain-design/PLAN.md:129, :203, :1510-1513, :1383; Brain AMENDMENT 5 |
| E13 | The trading brains already use 133-137 (Claude) and 145-149 (Gemini) calls a day against our cap of 150 | brain PLAN:1412-1416 |
| E14 | Runner uids 1101-1109, one live connection per uid, SO_PEERCRED; the second container exists so that "no vault env ... anywhere the CLIs run" | brain PLAN:146-162, :207-214 |
| E15 | P17 facts: activation gates G1-G8 with automatic rollback and STUCK_SAFE; memory "total at most 13 of 16 GiB" with trader-vps 5/6 GiB; CPU plan core 2, portal 1, lab 3, brain 6; worst steady Binance weight about 410 a minute; uids 1004 scout, 1005 lab, 1006 tape; "core: the only signer ... sends e-mail"; the SMTP app password is in the vault | .cache/p17-design/PLAN.md:1519-1548, :1691, :1683, :1727, :434-436, :487, :116 |
| E16 | Router CPU factor against the laptop: 5.0-6.3x for stdlib JSON; 9-15x for asyncio per-message WebSocket overhead. Router decode: !markPrice@arr@1s 2,565 us, !ticker@arr 1,721 us per frame | .cache/p10-design/PLAN.md:2447 |
| E17 | Today's suite: 269 test files, 6,377 `def test_`, 193 src files, 63,812 src lines. Gate MV1 run-0002: 18,345 passed, 115 skipped, 5 failed (ledger), legs 886.0 s and 890.2 s, max RSS 583,732 KiB, one pytest process per leg | LIVE count; REPO .cache/linux-gate/MV1/run-0002/summary.json |
| E18 | requirements-dev.lock pins pytest 9.1.1, hypothesis 6.168.5, coverage 7.16.2, grimp 3.17 and import-linter 2.15. There is no pytest-xdist | REPO requirements-dev.lock |
| E19 | No agent-configuration file is tracked: no CLAUDE.md, AGENTS.md, GEMINI.md, .mcp.json or copilot-instructions. .claude/settings.local.json is ignored (.gitignore:121). There is one conftest.py (tests/conftest.py) | LIVE `git ls-files`, `git check-ignore` |
| E20 | ROADMAP slots: P4-R8 #12 and R9 #14 (main tree); LX-L6 (encrypted file vault, not yet built) #34; LX-L9 #37; LX-L10 #38; LX-H3 #41; LX-V #44; BR-B6 #46; P5-E0 #67; E6 #74; E7 #75; E16 #88; E17 #89; E19 #92; P5-V #98 | REPO .cache/ROADMAP.md:106-222 |
| E21 | Import reach (investigators' scratch, re-read). Today's vault package closure is 40 modules; signing.py's closure is 56, including httpx2. A one-module change selects test functions at p10 14%, p50 31%, p90 82%. 26 of 163 code modules select more than 80% (trader_domain.clock 98%) | .cache/si-design/architect/reach.json; .cache/si-design/build-test/import_select2.json |
| E22 | Planner micro-benchmark (laptop, .venv CPython 3.14.6, throwaway in-memory keys, no network). p50/p99 in us: Ed25519 sign 29.3/55.7; RSA-2048 PKCS#1 v1.5 SHA-256 512.7/841.6; HMAC-SHA256 2.1/7.5; HMAC-SHA512 over SHA-256 (Kraken style) 3.3/5.9; a guard-like check (JSON parse, Decimal rule arithmetic, canonical sha256) 12.2/51.0. Two investigators measured within 10% of these | .cache/si-design/planner/sign_bench.py (LIVE) |
| E23 | The liquidity limits are his class-H numbers: 24 h quote volume of at least 5,000,000; notional at most 0.1% of 24 h volume; at most 10% of depth within 0.5%; spread caps 15/25/30/20 bps; listing cooldown 72 h. The slippage caps exec.entry.max_slippage_bps are perpetual 15, delivery 25, TradFi 30, COIN-M 20 (class H) | P4 PLAN:1526-1540; P5 PLAN:1528 |

========================================================================
## 3. CONFLICTS AND HOW THEY ARE RESOLVED
========================================================================

Rule: the existing designs win, unless a later decision of the user says otherwise. Each item says which side wins.

**C1. Where the safe box runs.** The positions:
- reports 1 and 2: a process `sbx`/`safebox` with uid 1007 inside trader-vps;
- report 3: its own container;
- P5 placeholder: "their own process and uid";
- existing designs: core holds the key.

RESOLUTION: its OWN CONTAINER, trader-sbox, holding the process `sbox`. The reasons:
1. E8: tvk1 stays readable to any root in trader-vps through /proc/1/environ. A uid boundary inside trader-vps loses to any root escalation by AI-written core code. The kernel is 5.6.3 and container root holds every capability (E9).
2. A separate PID and mount namespace means root in trader-vps cannot ptrace or read sbox.
3. Its own memory-max means a core leak can never OOM-kill the only signer.
4. All signed traffic leaves from one address, so the MV split-egress addendum (E11) becomes "route the sbox address through the relay".

The existing "core holds the key" designs (P5:387, LX:21, P17:487) are superseded by readme :172 ("only the signing layer touches the key") and :173. Cost: one RouterOS block (his act, from the kit) and 0.5 GiB of memory-max. This is the brain plan's own reasoning (E14) applied to the key.

**C2. Where the coding agents run.**
- Computed task: in the brain container. Report 4: in trader-brain under the decision uids. Reports 1 and 3: in a separate workshop container with their own sign-ins.
- RESOLUTION: the workshop container trader-workshop, with its own uids and one sign-in per coding CLI. Reasons:
  - a coder running as a decision uid could send forged attestations and answers as that brain (SO_PEERCRED sees only the uid);
  - coders need edit tools while decision runners stay in tool lockdown;
  - a build must not OOM the brains (readme :184).
- Row :172 only requires a separate copy with no keys, vault or exchange network, so it is satisfied. The computed task's wording is script output and does not bind.
- Reviewers do NOT need workshop sign-ins: reviews are CODE_REVIEW calls through the existing brain runners.

**C3. Gate call shape.**
- Report 2: prepare plus release, two calls. Reports 1 and 3: one call.
- RESOLUTION: one call, `gate.write`, after P5's tx2 MARK_SENT.
  - A guard refusal sends zero bytes and maps to NOT_SENT, which P5's write-outcome classifier already handles like a CONNECT fault.
  - sbox writes its journal row with write(2) before the bytes leave and runs fdatasync every 1 s, so no fsync is added and P10 L-1 stays at exactly 2 (report 2's rule).
  - The prepared-id round trip and its TTL state are dropped.

**C4. Request form.**
- Report 2: core sends exact unsigned bytes, which the gate parses. Report 3: core sends a structured request.
- RESOLUTION: STRUCTURED, `WriteRequest {venue, segment, endpoint_id, params, client_id}`. sbox builds the canonical bytes from the row's parameter schema, signs exactly those and sends them. This removes every parsing ambiguity (duplicate keys, percent-encoding, dot segments). Signed bytes, signatures and logged-on sessions never leave sbox.

**C5. Liquidation bound.**
- Report 2's G7 reads L <= floor(1/(3d + m)). That measures 3 stop distances from the entry.
- RESOLUTION: P4 AMENDMENTS 6-7 (E6, his decision) win: L <= floor(1/((B+1)d + m)) with B = 3, i.e. 4d.
- The R1 key min_liq_buffer_ratio keeps its name, and its value is read as "beyond the stop". This is a hand-off to R9 in AMENDMENT 8.

**C6. The guard's data.**
- Reports 1 and 2: its own signed polls. Report 3: also its own streams.
- RESOLUTION: signed polls PLUS the private streams sbox owns anyway (the Binance user stream on its own listenKey; Bybit, OKX and Kraken private WebSockets) PLUS its own keyless public all-market streams (mark price, 24 h tickers) for the price band and liquidity checks. It never uses core's data.

**C7. Liquidity and price band in the guard.**
- Report 2: they stay in P4 only. Report 3: the guard enforces a coarse copy.
- RESOLUTION: the guard enforces the coarse copy (G12) with HIS class-H numbers (E23): volume floor, share of volume, spread, listing age, and a price band at his slippage cap. Depth share stays in P4 only.
- Reason: the stolen-key pump (3Commas, 2022, report 3) needs no withdrawal. A hijacked core is the same attacker.

**C8. Climb pace.**
- Report 1: "the guard never reads working limits". Report 3: the guard enforces a climb governor.
- RESOLUTION: the guard keeps its OWN step ladders, which are row :168's ladders. It allows at most one step up per 7 days, takes a step down at once on request, and resets to the start after any guard latch or core-reported automatic stop.
- It enforces the PACE, not the proof (30 trades and edge stay in learning governance). It never reads core's working limits. decide() uses min(working, guard step, ceiling).

**C9. Headroom versus latches.**
- Report 1: latch after the fact. Report 2: ex-ante headroom.
- RESOLUTION: headroom (G9). It is the only way a gate can GUARANTEE the daily, drawdown and total ceilings with exchange-side stops, and it is P4 D-05's logic. Cost: at a 10% step, at most two full-size trades open per venue. Q4.

**C10. Canary form.**
- Report 4: CANARY-P (dual-path policy slot per venue) or CANARY-S.
- RESOLUTION: the canary is enforced by the GUARD on the whole core process (G16). The guard cannot tell an old code path from a new one inside one process, so a canary it cannot enforce is no canary against a hostile release.
- Policy slots stay allowed inside releases as an instant-rollback tool, not as the canary.

**C11. Canary numbers.** The five reports differ (0.25% to 0.5%, 1 to 2 positions, 2 h to 72 h). RESOLUTION:
- Risk cap = max(0.25 x the guard step, the risk of the venue's minimum order at that stop), never above the guard step.
- At most 2 canary positions.
- PASS after at least 1 h AND at least 3 complete lifecycles (entry filled, exchange stop verified, exit) AND the kind-specific exercise counters (4.13).
- A DRILL lifecycle after 2 h without one. UNPROVEN rollback at 24 h.
- The canary proves mechanics. The gain is judged in probation, because the other venues pause entries meanwhile (Q7).

**C12. Core release cadence.** Reports: 1 per 48 h; 1 a day and 3 a week; 1 a day. RESOLUTION: at most 1 CORE release per 48 h, because each costs a pause on the other venues. Safety fixes (tier T0) are exempt from cadence, never from the gates.

**C13. The approval channel.** Reports: an e-mailed code relayed through the portal (8443); a safe-box page on 844 at the vps address; 8444 on the sbox container. RESOLUTION:
- A small server `sbweb` in trader-sbox on 172.31.2.2:844, with its own TLS leaf.
- E-mail links open it directly, and approval codes are bound by HMAC to the exact content (report 2's idea).
- Fallback: the root wrapper at /container/shell.

**C14. Ceiling edits (row :170, Save in the portal) versus "loosen needs an extra tap".**
- RESOLUTION: his Edit and Save move to the safe-box page with EXACTLY row :170's behaviour: old and new values, one confirmation, applies at once in both directions, receipt e-mail. His Save IS his tap; no extra tap exists.
- The portal page "الدساتير والإعدادات" keeps every display, and its Edit opens the safe-box page.
- No other channel can change his numbers. The bot tightens with its working limits and guard steps. Proposals arrive by e-mail with a prefilled link.

**C15. GO LIVE.**
- P5 A3 says a press is accepted only from the GO LIVE page.
- RESOLUTION: the GO LIVE page is served by sbweb. Still one press; the 8 facts are computed by sbox from its own reads.
- STOP LIVE and every STOP button work from every channel.
- START buttons (readme :161, :174) open the safe-box page, because START widens and the portal is bot-changeable.

**C16. Learning N8 and LX D3 ("code changes only through a human-approved release"; "each deploy approved by the user").** Superseded outside the safe box by readme :173. N5 ("the bot cannot lower the bar it must clear") is KEPT: every gate threshold, rate limit and the classifier live in the safe box.

**C17. P17 law 7 (no downloads) and FN19/C9 (nothing auto-updates).**
- Superseded for SI packages outside the safe box by readme :173: pinned, hashed, from the mirror, reviewed.
- Kept for safe-box packages, for build tasks (no downloads while building) and for the image.

**C18. Secrets held by core in P17.** The SMTP app password (FN12), the .tbk1 backup secret (FN32) and the private CA key (FN17) all move into sbox (readme :172). Core gets an X25519 PUBLIC key for backups.

**C19. One-tap rollback versus P17 :606 (typed version string).** Rollback to the PARENT release becomes a risk-reducing action with one confirmation, from the e-mail link, the safe-box page or the portal. Activating a non-parent release stays typed, on the safe-box page only.

**C20. Shadow windows.** Report 4: CORE needs 24 h live. Report 1: 72 h replay plus 2 h live. RESOLUTION: 72 h REPLAY of the core input journal (it covers day rollovers in minutes) plus at least 2 h live tail for CORE; 24 h replay plus 30 min live for CORE_PROCESS. Report 4's exercise-coverage rule is added to both.

**C21. uids and addresses.** The reports collide: 1007 for safebox/fetch; 172.31.2.2 for sbox and for the workshop. Resolved in table 4.1:
- sictl 1007 (vps); sbox 1010, sbgk 1011, sbweb 1012 (trader-sbox); workshop 1201-1206, 1210-1213, 1221-1226.
- trader-sbox 172.31.2.2/24; trader-workshop 172.31.3.2/24 (172.31.0.3 and 172.31.9.x are taken by MV and the P0 probe).

**C22. Manual book.** Reports: a device signature per order in portal JS (still forgeable by a hostile portal); 20 a day; 20 an hour with no signature. RESOLUTION:
- MANUAL risk-increasing orders pass only during a MANUAL SESSION that he opens on the safe-box page (60 min, renewable). At most 20 risk-increasing manual orders an hour, and an instant receipt e-mail for each.
- Reductions and closes of manual positions always pass. Q10.

**C23. The P5 AMENDMENT 1 WebSocket API order path.** A logged-on Binance session.logon, OKX or Bybit trade socket is a bearer trading capability. NOT built in core; a later safe-box candidate (his tap).

**C24. FN12, "untrusted text never interpolated", versus his "plain-Arabic summary of what changed".** One labelled AI-summary slot, written by the independent reviewer and passed through the safe-box sanitizer (4.17). Every fact comes from fixed templates.

**C25. Kraken (row :174) versus reports covering three venues.** Kraken is the fourth venue in every safe-box table. Its rows (paths, signer, private WebSocket, permission read) come from kr-design (U10). Until they are pinned, the guard refuses every Kraken write (fail closed) and the rest proceeds.

**C26. conftest.py.** Report 3: safe box. Report 1: a flag. RESOLUTION:
- Any conftest change is at least CORE with the flag TEST_WEAKENING, which needs two reviewers.
- The frozen suites run with their own ini and `--confcutdir`, so no candidate conftest is ever loaded for them.
- Agent-configuration files (CLAUDE.md, AGENTS.md, GEMINI.md, .claude/**, .codex/**, .gemini/**, .kimi/**, .mcp.json, .github/copilot-instructions.md, .cursorrules) are LOCKED in pipeline diffs. Vendor CLIs auto-load them and can run hooks outside any sandbox (report 5, DOC code.claude.com headless). None is tracked today (E19).

**C27. Package minimum age.** His policy is 3 days (deps/release-policy.json). Every report proposes 14 days for packages the BOT adds. RESOLUTION: 14 days for bot-added packages, his 3 days for the lead's locks. Q11.

**C28. Imports between core and the safe box.** Report 2: core imports trader_safebox.wire. RESOLUTION: nothing in trader* imports trader_safebox, and program bundles never contain trader_safebox files. The wire schema is mirrored in L0 (trader_domain/guard_wire.py) and pinned by a parity test in tests/safebox.

**C29. The interim before the switch-over.** LX-L6 (slot #34, the Linux vault) comes long before the SI pipeline exists. RESOLUTION:
- L6 builds its vault code directly as trader_safebox/vault/.
- Until SI9 (the switch-over after P5 E17), core and the root wrappers load it in-process through ONE temporary import grant (AR-SB-01 exception TMP-SB-L6), pinned in the tripwire tables and removed by SI9.
- No AI-written code is deployed before the switch-over (the pipeline starts after it), so the interim holds no extra risk.

**C30. Who evaluates rollback triggers.** Split by trust:
- HEALTH: trader-release (image code) on FN31 gates and crash loops;
- SAFETY: sbox (guard inconsistencies, unprotected positions, backstop firings, liquidations);
- PERFORMANCE and GAIN: sictl (bot-changeable; worst case it fails to roll back a slow loser, bounded by the ceilings).

**C31. The judge code.** Report 4 extends scripts/linux_gate.py with a judge mode. A bot-changeable judge could be weakened. RESOLUTION:
- The router judge (the bench) is safe-box code: trader_safebox/bench/, with the same step list and GREEN contract as linux_gate leg (a).
- Its shared pieces (snapshot, PytestRecorder, observe/compare, fingerprints) move there.
- scripts/linux_gate.py imports them (scripts/ is not trader*), so one definition of GREEN exists.

**C32. Mirror fetcher.** Proposed in vps, in the brain container and in the workshop. RESOLUTION: in the workshop (uid 1211). The workshop already has PyPI egress for the mirror, and it holds no secret but the coder sign-ins.

**C33. Number of open positions.** RESOLUTION: 10 in total over all venues (P4 AMENDMENT 7 "open positions at most 10 (unchanged)"; report 1). Q9.

**C34. SI on at GO LIVE (report 1) versus a PAPER rehearsal first (reports 3 and 5).** Both:
- SI28 rehearses on PAPER and SimExchange before GO LIVE (at least 5 automatic releases, of them 2 CORE through a PAPER canary, one SAFE_BOX release, forced rollbacks).
- After GO LIVE: fixes at once; performance claims after 7 days of baseline.

========================================================================
## 4. ARCHITECTURE
========================================================================

### 4.1 Where everything runs (router CCR2116, RouterOS containers, nvme1 only)

**Containers.** The sum of the memory maxima is 13.0 GiB: P17's rule is at most 13 of 16 with the local model off.

| Container | Address | Memory high/max | Secrets it holds | Processes (uid) |
|---|---|---|---|---|
| trader-vps (existing) | 172.31.0.2 | 5 / 6 GiB | NONE after SI9 (no TRADER_VAULT_KEY env, no fd 3, no key id, no SMTP password, no CA key) | supervisor 0; trader 1000; core 1001; portal 1002; deploy 1003 (trader-release); scout 1004; lab 1005; tape 1006; **sictl 1007 (NEW, the SI controller)** |
| trader-brain (existing) | 172.31.1.2 | 3 / 4 GiB (6/7 with the local model) | the decision CLIs' sign-ins only | runner@<id> 1101-1109 (unchanged lockdown; two new call kinds and attest frames) |
| **trader-sbox (NEW, ROLE=sbox)** | 172.31.2.2/24, gw 172.31.2.1 | 0.375 / 0.5 GiB | tvk1 (RouterOS env, only here); every exchange secret; SMTP app password; private CA key; approval key; backup secret | supervisor 0; **sbox 1010** (vault, signers, gate, guard, relays, mailer, consent); **sbgk 1011** (classifier, tripwires, policy, release tokens); **sbweb 1012** (the safe-box page on tcp/844) |
| **trader-workshop (NEW, ROLE=workshop)** | 172.31.3.2/24, gw 172.31.3.1 | 2 / 2.5 GiB | the coding CLIs' sign-ins; the bench verdict key | supervisor 0; coder@claude 1201, @codex 1202, @gemini 1203, @copilot 1204, @grok 1205, @kimi 1206; **bench 1210** (the judge); mirror 1211 (package fetcher); shadow-inc 1212; shadow-cand 1213; testrun-1..6 1221-1226 |

- Rule MX-1 for the local model. With the local model enabled (trader-brain 6/7), the maxima would exceed 16 GiB, so:
  - sictl starts no workshop job while the local model is loaded;
  - the brain supervisor does not load the model while a workshop job runs.
  - Real use then stays within budget. How RouterOS treats over-committed maxima is UNVERIFIED (U3).
- uids are unique across all containers. Cross-container sockets need identical uid maps (brain P0); mutual TLS is the fallback.

**Networks** (per-veth RouterOS rules; one ready block in the kit; his act):
- **trader-sbox:**
  - egress: tcp/443 to address-list `exch` (the hosts of the four venues), the SMTP host of FN12, and DNS through the router;
  - when the fixed-IP relay is used, its policy route covers 172.31.2.2. That replaces the MV addendum's second address 172.31.0.3: signed traffic leaves only from here;
  - ingress: tcp/844 only from 10.77.0.2 (phone over WireGuard) and 192.168.0.100 (laptop);
  - no route to the LAN, 172.31.0.0/24, 172.31.1.0/24 or 172.31.3.0/24.
- **trader-workshop:**
  - egress: tcp/443 only to address-list `vendor-api` (captured in SI19), plus pypi.org and files.pythonhosted.org;
  - dropped: the LAN, WireGuard, router input, the other containers and every exchange host;
  - ingress: tcp/22 from 192.168.0.100 (deploy, ForceCommand).
- **trader-vps and trader-brain:** unchanged (FN22, brain 3.1). trader-vps keeps keyless public market data on the home line.

**Shared NVMe folders** (the brain.sock pattern). Modes are set by each side's entrypoint. Read-only mounts are UNVERIFIED (U3), so file modes and groups enforce access in any case.

| nvme1 path | Mounted at, in | Contents |
|---|---|---|
| link/sbox | /run/trader-sbox in vps and sbox | sbox.sock (server sbox) and sbgk.sock (server sbgk). Sockets 0666, every verb gated by SO_PEERCRED |
| link/attest | /run/trader-attest in brain and sbox | attest.sock (server sbox; peers 1101-1109 only, one connection per uid) |
| link/si | /run/trader-si in vps and workshop | si.sock (server sictl; peer bench 1210 only) |
| si-feed | /data/si-feed (core writes; shadow uids read, group sifeed 0640) | the core input journal (CIJ), 7 days |
| si-out | /data/si-out (bench writes; deploy, sictl and sbgk read) | bundles, SI-CERTs, bench verdicts |
| si-release | /data/si-release (sbgk writes; deploy reads) | signed activation, promote and rollback tokens |
| sb-inbox | /data/sb-inbox (bench writes; the sbox supervisor reads) | safe-box bundles awaiting his approval |
| si-repo | /data/si/repo.git (bench writes; sictl and deploy read) | the repository of record |

**Key path.**
- RouterOS env TRADER_VAULT_KEY moves from trader-vps to trader-sbox (his act in the SI9 kit).
- The sbox entrypoint copies and unsets it exactly as LX L9 does, and the sbox supervisor passes it on fd 3 to sbox only.
- The root wrappers `trader-vault ...` run in trader-sbox (`/container/shell trader-sbox`).
- The trader-vps entrypoint exits 78 if TRADER_VAULT_KEY* is in its environment (the brain container's rule, E14).

### 4.2 Trust model

**Trust anchors.** They change only by his approval, his RouterOS act or an image he imports:
- the safe-box release (package trader_safebox, its venv and lock);
- the frozen suites (tests/safebox, tests/invariants);
- the SI policy, the classifier, the tripwires and the coder launch profiles;
- the images (supervisors, entrypoints, trader-release, seccomp);
- RouterOS;
- his mailbox and his paired phone.

Everything else is automatically changeable. It is treated as possibly buggy and, in the worst case, hostile: a prompt-injected coder whose code also passed another vendor's review.

**Guarantees that hold even if all non-safe-box code is hostile.** They are bounded by a kernel or container escape (see below).
- **SG1.** Core, portal, brains and workshop hold no secret. Signed bytes, signatures and logged-on exchange sessions never leave sbox.
- **SG2.** No request reaches an endpoint outside the allow-list. There is no spot path, no transfer, no withdrawal, no batch or cancel-all, and no account or position-mode change except toward the required modes while flat.
- **SG3.** No risk-increasing request breaks his ceilings, his liquidity floor or his slippage band, as computed by sbox from its own reads (GR-1). The residual is stop slippage beyond the allowance a.
- **SG4.** Without his act on the safe-box page, none of these can happen: loosening his numbers, starting or restarting LIVE, clearing a human-only stop, changing the safe box.
- **SG5.** Withdrawals stay locked. A withdrawal or transfer permission seen on any key blocks every risk-increasing request on every venue.
- **SG6.** No AI-book entry or increase happens without ATTESTED brain authority: FINAL and RISK answers from at least 2 distinct non-local runner uids, identified by the kernel, each carrying the current charter-core hash.

**Guarantees only against BUGS:**
- sizing below the ceilings, working limits, depth share, exact liquidation, reconciliation quality and trade quality;
- that the brains were given honest prompts. A hostile core could coerce the brains into a decision inside the authority scope.

**What cannot be guaranteed, stated plainly:**
- A bad change can lose up to his ceilings before the canary or rollback stops it.
- Tests cannot prove code safe, and code can detect a test or shadow run.
- Isolation is kernel-level (uids, namespaces, seccomp) on kernel 5.6.3, and every container's root holds every capability inside its user namespace. A kernel or container escape breaks it. No hardware key store is reachable (UNVERIFIED).

### 4.3 Packages and files

**Safe box: package src/trader_safebox (class SAFE_BOX).**
- It has its own lock, deps/locks/safebox.lock: the stdlib plus cryptography 50.0.2 (with cffi 2.1.1 and pycparser 3.0) and websockets 17.2.
- It runs from its own root-owned venv /data/sb/releases/<sv>/venv, hash-checked at every start and started with `python -I`.
- It imports nothing from trader*.
- Size ESTIMATE: 6,000-8,000 lines including bench and si; the hot path (sbox) is about 4,500.

| Path | Content |
|---|---|
| wire.py, codes.py | the sbox.sock and sbgk.sock frame schemas v1; GUARD.* codes |
| vault/ | the LX L6 file vault (format, fd-3 intake, flock, rotate); the sealed intake (ECDH P-256, HKDF, AES-GCM as MV 4.6); key generation (Binance Ed25519, Bybit RSA-2048) |
| sign/ | Binance Ed25519; Bybit RSA-2048 PKCS#1 v1.5 SHA-256 (HMAC fallback); OKX HMAC-SHA256 with the passphrase; Kraken HMAC-SHA512 over SHA-256 (the path is signed); WebSocket auth payloads |
| venues/ + data/allowlist/{binance,bybit,okx,kraken}.json | endpoint rows, parameter schemas, canonical request builders |
| gate/ | the sbox.sock server and peer matrix; a stdlib http.client TLS sender (single-use write connections, one spare per write host, no automatic retry); exchange clock estimators; the journal; listenKey; the private WebSocket relays |
| guard/ | rules.py (GR-1, pure, Decimal); view.py (its own signed reads and streams); market.py (its own public mark and ticker view); authority.py; latches.py; steps.py (climb ladders); backstops.py; canary.py |
| consent/ | LIVE consent, HALT, venue switches, manual sessions, the ceiling store, the charter-core store |
| mail/ | the SMTP sender (replaces P17 notify/smtp.py); Arabic templates; the sanitizer |
| approve/ | approval codes; devices and pairing; the sbweb server and its frozen static assets |
| si/ | classify.py, data/paths.toml, tripwires.py, ratchet.py, data/policy.toml, data/metrics.toml, mirror.py, data/coders.toml, shadow_compare.py, data/review_checklist.txt, data/injection_patterns.txt |
| bench/ | the router judge: snapshot, PytestRecorder, observe/compare and fingerprints (moved from scripts/linux_gate.py); shards; the flake rule; the mutation driver; the bundle builder; SI-CERT |
| ledger.py, selftest.py, sbx.py, gk.py, web.py | the sbox.db hash chain; the start self-test; the three entry points |
| data/MANIFEST.toml | the sha256 of every safe-box file, every frozen test file and every safe-box lock row |

- tests/safebox/ has its own pytest.ini. Its frozen files are listed in MANIFEST.
- tests/invariants/ holds the frozen core invariants, which run against candidate code (section 6).

**L0 (pure, automatic tier),** in src/trader_domain:
- guard_wire.py: the mirror of wire.py, with a parity test in tests/safebox;
- risk_ceilings.py: CeilingKey, CeilingView, GuardFacts and the pure fence functions fence_form, fence_risk and fence_leverage;
- si_model.py, si_metrics.py, si_selection.py, si_shards.py, si_verdict.py, si_promotion.py;
- release_model.py, extended with the SI states.

**Application layer (automatic tier):**
- src/trader/adapters/base/sbox_client.py: SignedVenueClient (VenueWrites and VenueReads over sbox.sock), GuardFactsSource, CeilingSource, and the AuthorityRegistry client;
- src/trader/sys/service/cij.py: the core input journal writer, plus the `--mode shadow` entry;
- src/trader/si/ (sictl);
- src/trader_dash/routes_si.py and static/si.*;
- scripts/si_graph.py.

**Image (class IMAGE: the lead builds it, he imports it):**
- the deploy/router entrypoint and supervisor tables for ROLE=sbox and ROLE=workshop;
- the trader_release.py SI verbs;
- routeros/sbox.rsc and workshop.rsc.

### 4.4 The signing gate and the sockets

**sbox.sock.** Frames are canonical JSON of at most 256 KiB, one request per frame, with per-peer rate caps. There are two queues; PROTECT and reductions go first.

| Verb | Peers | Effect |
|---|---|---|
| gate.write {venue, segment, endpoint_id, params, client_id, intent_id, envelope} | core 1001 | allow-list, guard, journal row (write(2)), sign, send on a single-use connection. Answers: SENT {status, rate headers, body}; REFUSED {GUARD code} with zero bytes sent; or FAULT {phase CONNECT, WRITE or READ} |
| write.status {client_id} | core | NEVER_SENT, SENT {status, body} or UNKNOWN, read from the journal (for crash recovery) |
| gate.read {venue, segment, endpoint_id, params} | core | an allow-listed signed read: status, rate headers, body |
| stream.listen_key {segment} | core | the Binance listenKey only (USER_STREAM: API-key header, no signature, read-only; DOC) |
| stream.attach {venue} | core | the inbound frames of the Bybit, OKX and Kraken private WebSockets that sbox owns |
| authority.register {ref, kind, call_ids, episode_id} | core | checked against the attestation ledger (4.7) |
| guard.facts (subscribe) | core, portal, sictl | GuardFacts, pushed every 1 s and on every change |
| ceilings.get, status | core, portal, sictl, deploy | reads |
| charter.get | core, portal | read of the stored charter-core text and its hash |
| step.request {ladder, evidence_sha256}, step.lower {ladder} | core | climb pace (G17): at most one step up per 7 days; down at once |
| halt, venue.stop {v or ALL} | core, portal, deploy, sictl, root | immediate, risk-reducing |
| mail.send {template_id, urgency, fields} | core, sictl | rendered by sbox from fixed templates. Never the safe-box subject marker or a link to tcp/844. Fixed recipient; at most 60 an hour |
| pair.request, approvals.list, link.open {kind} | portal | e-mails a pairing code; lists pending items; returns the safe-box page URL for an action |
| key.check, key.generate, key.begin, key.submit, key.activate | sbweb only | key connect and renewal (MV22 behaviour, served on the safe-box page) |
| backup.public_key | core | the X25519 public key used for FN32 .tbk1 exports |

- Peers trader 1000, ai-* 1101-1109 and every workshop uid are always refused, and each attempt is recorded as a SECURITY_EVENT.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query or a session.

**sbgk.sock** (same folder; peers deploy 1003 and sictl 1007):
- release.assess {bundle_id};
- token.request {bundle_id, stage CANARY or FULL};
- promote.request {release};
- rollback.token {release} (always granted);
- sb_approval.open {sb_bundle_id};
- canary.status.

**attest.sock** (peers 1101-1109): one verb, attest (4.7).

**Latency targets on the router:**
- The gate adds at most 1.5 ms at p99 per write for Ed25519 and HMAC venues, and at most 7 ms for Bybit RSA. Basis: about 0.1 ms of laptop work (E22) times 5-6.3; the socket round trip is UNVERIFIED (U13). Measured in SI5 on amd64 and in SI10 on the router.
- P10 K6 (a), "lookup + trigger + evaluate < 1 ms", is untouched: the gate comes after it.
- K6 (b), frame-to-bytes-out of at most 25 ms on the router, now includes the gate.

### 4.5 The ceiling guard: GR-1 (the authoritative text; P4 AMENDMENT 8 pins the parts the engine mirrors)

**Data.** The guard uses only these sources:
1. sbox's own signed reads (4.6), its own private streams and the responses to the requests it signs;
2. its own keyless public streams and reads (mark price, 24 h ticker, best bid and ask, exchangeInfo or instrument lists, onboard dates, brackets);
3. attestations from runner uids;
4. files written by his acts or by image code in its own container.

It never reads core.db, core configuration or any number core computes.

**Notation per venue v** (Decimal; losses rounded up, equity and headroom rounded down):
- **E_v**: the sum over pools of min(wallet, margin balance) in USD. USDT and USDC count 1:1; coin pools are valued at the index.
- **E_v^day**: E_v at the last 00:00 UTC of the exchange-corrected clock, plus flows since then.
- **HWM_v**: the high-water mark net of flows, rebased when a drawdown rest ends.
- **R** = the sum of R_v, where R_v = the equity at the venue's first activation plus deposits minus withdrawals. R is never rebased.
- A wallet rise that the ledger read has not yet explained is held back until it is classified as a deposit or as PnL.
- **Per-order risk W.** Inputs: LIMIT price P, declared stop S (strictly on the loss side), quantity q in base units after the contract multiplier (or n contracts of size CS for inverse contracts), the venue's taker-fee ceiling f_v (default 0.0006) and the stop-slippage allowance a (default 0.002).
  - Linear: u = |P − S| + f_v (P + S) + a S, and W = q u.
  - Inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a) in coin, valued at the index.
  - An ADD sums the position's legs under its one declared stop.
- **A_v**: the remaining loss of v's open positions from mark to the tighter of their declared and acknowledged stops, plus PENDING entries at W. With no known stop, the isolated margin plus the liquidation fee is used.

**Effect.** The guard classifies every request itself and never trusts a declared effect. A declaration that disagrees with the request is refused (GUARD.ENVELOPE_MISMATCH).
- **RISK_REDUCING:** a cancel of our own client id; an order or algo carrying the exchange-enforced reduceOnly or closePosition flag (Bybit reduceOnly or closeOnTrigger; OKX reduceOnly); a leverage decrease; a protective stop at or tighter than the declared stop.
- **SETTING:** a leverage increase; marginType ISOLATED; mode writes while flat.
- **RISK_INCREASING:** everything else that can create exposure, including a stop looser than the declared stop.
- A SYSTEM-origin request may never be RISK_INCREASING.

**Checks** (RI = risk-increasing requests only; ALL = every request):

| Id | Scope | Rule | Refusal kind |
|---|---|---|---|
| G1 ALLOWLIST | ALL | host, method, endpoint row and parameter schema (4.6) | categorical |
| G2 PERMISSIONS | RI | A withdraw, transfer or any non-futures write permission that is ON or UNKNOWN on ANY venue blocks all venues. A key or account fingerprint that differs from his approved baseline blocks that venue until he approves it on the safe-box page. Renewing the same account's key needs no approval | race-prone |
| G3 SWITCHES AND FRESHNESS | RI | LIVE consent on; HALT off; the venue STARTED. Freshness limits: equity and positions at most 10 s old with exposure, at most 120 s when flat; protective orders at most 30 s; mark price at most 3 s. Not UNRESTORED (after an unclean restart, two full reads at least 10 s apart are needed). The journal is writable and the exchange clock offset is known | race-prone |
| G4 FORM | RI | LIMIT with a price (any time-in-force; post-only allowed). Never MARKET and never a conditional entry. ISOLATED. S strictly on the loss side of the guard's own mark. Any attached stop at or tighter than S | categorical |
| G5 AUTHORITY | RI | AI book: a registered authority (4.7) whose scope covers the coin and side, with now < valid_until and size_factor at most 1. MANUAL book: an open manual session, at most 20 risk-increasing orders an hour. DRILL: an attested DRILL consent, venue minimum size, 15 min | categorical |
| G6 PER-TRADE | RI | W_pos ≤ r_eff E_v, where r_eff = min(RISK_PER_TRADE 0.10, the guard step, the canary cap while in CANARY) | categorical |
| G7 LEVERAGE | RI and SETTING | L ≤ 50 and L ≤ floor(1 / ((B + 1) d + m)), with B = LIQ_BUFFER_MULT 3, d = abs(P − S) / P and m = 0.005. A leverage increase is checked against the open positions' entries and stops. POST-FILL check PF1: the exchange's own liquidation price must lie at least B·abs(entry − S) beyond S; otherwise adds on that symbol are blocked, core is asked to reduce, and he gets an e-mail | categorical (PF1: suspect) |
| G8 COUNT | RI | open positions plus pending entries over ALL venues ≤ OPEN_POSITIONS 10 | race-prone |
| G9 HEADROOM | RI | Per venue: A_v + W ≤ min(D_v, H_v), where D_v = DAILY_step E_v^day − max(0, E_v^day − E_v) and H_v = E_v − (1 − DD_step) HWM_v. Over all venues: sum_v A_v + W ≤ T, where T = sum_v E_v − (1 − TOTAL_LOSS 0.40) R | race-prone |
| G10 FAST | RI with ARMING authority | F_used + W ≤ FAST_step × sum_v E_v^day. F_used = today's realised loss of ARMING-origin positions plus their open at-risk | race-prone |
| G11 LATCHES | RI | Daily (D_v ≤ 0): block v until 00:00 UTC. Drawdown (H_v ≤ 0): block v, backstop B2, clear after 86,400 s with an HWM rebase. Total (T ≤ 0): block all venues, B2 on all, cleared only by his act. Fast: ARMING entries blocked until 00:00 UTC | race-prone |
| G12 PRICE AND LIQUIDITY | RI | P within his exec.entry.max_slippage_bps.<family> of the guard's mark or best price. 24 h quote volume ≥ his min_quote_volume_24h. Position notional ≤ his max_notional_share_of_volume_24h. Listing age ≥ his new_listing_cooldown_hours. Spread ≤ his max_spread_bps.<family> | race-prone (more than 5 an hour is reported as suspect) |
| G13 RATE | ALL | per-venue buckets at most 50% of the documented order limit, with 30% of that reserved for risk-reducing requests | race-prone |
| G14 PROTECTION FLOOR | cancels and amends of stops | Never cancel or amend the only acknowledged stop of an open position, unless a full reduce-only close is in flight or another verified stop covers at least the whole position at an equal or tighter price. Entries on a venue are refused while any of our positions there has gone 10 s after its first fill without an acknowledged stop | categorical |
| G15 SETTINGS | SETTING | marginType ISOLATED only. Mode writes only toward one-way, net or ISOLATED_MARGIN, and only while flat according to its own read | categorical |
| G16 CANARY | RI | While a CORE release is in CANARY: risk-increasing requests only on the canary venue; at most 2 canary positions; r_eff = max(0.25 × step, the risk of the venue's minimum order), never above the step | race-prone |
| G17 CLIMB PACE | all ladders | Steps: risk per trade 0.5, 0.75, 1, 1.5, 2, 3, 4, 5, 7, 10 %; daily loss 10, 12, 14, 16, 18, 20 %; drawdown 15, 17.5, 20, 22.5, 25 %; fast path 2, 4, 6, 8, 10 %. Up: at most one step per ladder per 7 days, on core's step.request. Down: at once. Any guard latch or core-reported automatic stop resets every ladder to its start (readme :168) | n/a |

- Risk-reducing requests face only G1, the reduce-only part of G13, and G14. They are NEVER refused because of latches, authority, staleness, HALT or the canary.
- **Categorical refusals are bugs of the requesting release.** The categorical rules are G1, G4, G5, G6, G7, G14 and G15, plus envelope mismatches. On such a refusal:
  - sbox marks the active program release SUSPECT (rollback trigger S1, 4.13);
  - core trips GUARD_DISAGREE on that venue (P4 AMENDMENT 8);
  - he gets an e-mail.
- P4's fence uses a 2% margin on the guard's figures (risk.guard.fence_margin), so a categorical refusal never comes from timing.

**Backstops** (risk-reducing only; his switch, default ON, Q6):
- **B1 PROTECT_MISSING.** Trigger: one of our positions with a declared stop shows no acknowledged stop in two reads at least 30 s apart (core's own deadline is 5 s). Action: sbox places the declared stop itself, client-id role `gps`:
  - Binance: STOP_MARKET closePosition;
  - Bybit: a reduce-only conditional order;
  - OKX: a reduce-only conditional algo order;
  - if the mark is already through the stop: a reduce-only close instead.
- **B2 FLATTEN.** Trigger: our positions still remain 120 s after a drawdown or total latch. Action: reduce-only closes, largest notional first, client-id role `gfl`. Bybit and OKX use the band-edge IOC as in MV18.
- Foreign positions (his own app trades) are never touched (P5 N11). Recon adopts `gps` and `gfl` orders as OWN.
- Every firing sends an URGENT e-mail and counts as a safety failure of the active release.

**Fail closed:**

| Condition | Effect |
|---|---|
| Vault locked or key missing | nothing is signed (KEY_MISSING) |
| Clock offset unknown | nothing is signed |
| View stale or UNRESTORED | risk-increasing refused; reducing signed |
| Journal unwritable | risk-increasing refused; reducing signed |
| attest.sock down | no new authority; registered authorities live until valid_until |
| Mail down | approvals stay pending; the page still works |
| sbox down | nothing is signed. Exchange-side stops keep protecting, the supervisor restarts sbox first, and core reports NTC.GATE_DOWN. This is the main single point of failure, stated plainly |

### 4.6 Endpoint allow-list

The authoritative list lives in trader_safebox/data/allowlist. Core's tables are planning copies, pinned as SUBSETS.

**Binance USD-M** (fapi.binance.com), with the COIN-M twins on dapi.binance.com under /dapi/v1:
- POST /fapi/v1/order:
  - a risk-increasing order is type LIMIT with a price, and timeInForce is one of GTC, IOC, FOK, GTX, GTD;
  - MARKET only with reduceOnly=true;
  - newClientOrderId matches OWN_CLIENT_ID_RE, with gps and gfl appended;
  - selfTradePreventionMode present; no priceMatch on risk-increasing orders; positionSide absent or BOTH.
- DELETE /fapi/v1/order (by origClientOrderId).
- PUT /fapi/v1/order (an amend of an entry is re-checked).
- POST /fapi/v1/algoOrder: algoType CONDITIONAL; types STOP_MARKET, TAKE_PROFIT_MARKET, STOP, TAKE_PROFIT or TRAILING_STOP_MARKET; closePosition=true or reduceOnly=true ONLY.
- DELETE /fapi/v1/algoOrder (by clientAlgoId).
- POST /fapi/v1/leverage (1..50).
- POST /fapi/v1/marginType (ISOLATED only).
- POST and PUT /fapi/v1/listenKey.
- Signed reads: the P5 4.5 list, by prefix /fapi/v1, v2, v3 and /dapi/v1, v2. On api.binance.com only GET /sapi/v1/account/apiRestrictions, the only /sapi row.
- COIN-M risk-increasing writes stay refused until P5 C-11's COIN-M algo parameters are VERIFIED (Q22).

**Bybit** (api.bybit.com, api.bytick.com):
- POST /v5/order/create:
  - category linear only;
  - Limit for risk-increasing orders; Market only when reduce-only;
  - orderLinkId OWN; positionIdx 0; smpType present;
  - a triggerPrice implies reduceOnly;
  - any stopLoss at or tighter than the declared stop.
- POST /v5/order/amend and /v5/order/cancel (by orderLinkId).
- POST /v5/position/set-leverage (buy = sell, at most 50).
- POST /v5/position/trading-stop (at or tighter than the declared stop; trailing allowed).
- POST /v5/position/switch-mode (mode 0) and POST /v5/account/set-margin-mode (ISOLATED_MARGIN), both only while flat.
- Signed reads: by prefix /v5/order, /v5/position, /v5/execution, /v5/account and /v5/market, plus /v5/user/query-api.
- WebSocket /v5/private is relay-only. /v5/trade is never opened.

**OKX** (www.okx.com and openapi.okx.com; WebSocket ws.okx.com:443):
- POST /api/v5/trade/order:
  - instId *-USDT-SWAP; tdMode isolated;
  - ordType limit, post_only, ioc or fok for risk-increasing orders;
  - market and optimal_limit_ioc only with reduceOnly;
  - clOrdId OWN; stpMode present.
- POST /api/v5/trade/amend-order and /api/v5/trade/cancel-order.
- POST /api/v5/trade/order-algo: conditional, oco or move_order_stop, with reduceOnly ONLY.
- POST /api/v5/trade/cancel-algos.
- POST /api/v5/account/set-leverage: mgnMode isolated, at most 50.
- POST /api/v5/account/set-position-mode (net_mode) and /api/v5/account/set-isolated-mode, both only while flat.
- Signed reads: by prefix /api/v5/account, /api/v5/trade, /api/v5/public and /api/v5/market.
- WebSockets private and business: relay only. The only outbound frames are login, subscribe and ping, all sent by sbox.

**Kraken Derivatives** (futures.kraken.com/derivatives/api/v3):
- sendorder, editorder, cancelorder and the leverage preference (at most 50).
- The paths, parameter schemas, private WebSocket and permission read come from kr-design (U10).
- Until they are pinned, every Kraken WRITE is refused (fail closed).

**Refused by name, everywhere.** This check runs before the allow rows and is pinned by a frozen test:
- batch orders (create, amend, cancel);
- cancel-all, mass-cancel, cancel-all-after and countdownCancelAll (no dead-man switch: P5 and MV C24);
- priceMatch on entries;
- positionSide dual; multi-assets; positionMargin; add-margin and set-auto-add-margin;
- listenKey DELETE; /order/test;
- every /sapi path except the one GET;
- every spot path or category;
- every path containing withdraw, transfer, convert, sub-account, asset, lending, earn, loan, copytrading, tradingBot or sprd;
- Bybit /v5/user/* writes (update-api can change key permissions, DOC);
- OKX /api/v5/asset/*, /users/*, /finance/* and close-position;
- Kraken POST /derivatives/api/v3/withdrawal (DOC).

**Rule on the sets.** Writes are EXACT rows. Signed reads are free under their prefixes, so a new feature read never needs his approval. A new write row is a safe-box change.

### 4.7 Brain authority, attested

**Attest frames.** Every runner (trader-brain, uids 1101-1109) sends one frame to attest.sock for every FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT and CODE_REVIEW result. The frame carries:
- provider_id (must match the peer uid), call_id, episode_id, call_kind, role, model, cli_version;
- charter_core_sha256 (the runner hashes the system text it wrote);
- prompt_sha256, answer_sha256 and answer_bytes (at most 64 KiB);
- t_start_ns and t_end_ns.

The runner's attest module is CORE class, covered by frozen tests (tests/invariants/test_attest.py).

**Registration.** When core journals a plan or an arming, it calls authority.register(ref, kind, call_ids, episode_id). sbox then:
1. checks that the calls are attested, are less than 2 h old and belong to one episode;
2. checks roles FINAL and RISK (plus at least one BULL or BEAR for a PLAN, brain C22) from at least 2 distinct provider uids, none of them the local model (brain M43);
3. checks that every charter_core_sha256 equals the stored charter-core hash;
4. parses the frozen AuthorityStatement v1 sub-object from the FINAL answer bytes ITSELF: {kind PLAN, ARMING or TWO_LEG; symbols; families; excluded_symbols; exclude_venues; sides; size_factor; valid_until_utc_ms};
5. caps valid_until (ARMING 3,600 s; PLAN and TWO_LEG 86,400 s; DRILL 900 s);
6. stores the authority; the first write wins.

Armings are registered when they are made, so a fire costs one dictionary lookup.

**Honest limit.** Attestation proves that a real multi-brain call produced the authority, at uids core cannot impersonate. It does not prove that core's prompt was honest. A coordinated hostile change to both the runner and core could still forge an authority; that is why the runner's attest module is CORE class with frozen tests.

### 4.8 The trusted surface: the safe-box page and his acts

**sbweb.**
- A stdlib http.server with ssl, running as uid 1012, on 172.31.2.2:844. The root supervisor binds the port and passes it as an fd.
- TLS leaf from the private CA; the CA key lives in sbox.
- Frozen static assets: plain Arabic HTML, no framework, the light console style of LX AMENDMENT 2.
- It forwards structured requests to sbox over a local socket. sbox decides and records.

**Pairing.**
- Started from the portal or the FN34 wizard with `pair.request`. sbox e-mails him an 8-character one-time code (TTL 600 s; 5 failures give a 15-minute lockout).
- He types the code on the page from his phone. The page then sets an HttpOnly, Secure, SameSite=Strict device cookie for 180 days.
- Fallback: a code shown by the root wrapper `trader-safebox pair` at /container/shell trader-sbox.

**Every state-changing request** is a POST that needs all of these:
- a paired device;
- a source address in {10.77.0.2, 192.168.0.100};
- Origin equal to the page origin;
- a CSRF token;
- frame-ancestors 'none'.

E-mailed approvals also carry a code: base32(HMAC-SHA256(K_appr, approval_id || sha256(canonical content)))[:20]. Codes are single use and expire after 24 h, or 72 h for a safe-box release. Nothing changes on GET, so link previews cannot act.

**What he can do there:**
- Edit and Save his numbers: ceilings, liquidity limits, slippage caps, the backstop switch, SI policy limits and the reference capital. The behaviour is row :170's: old and new values, one confirmation, applies at once in both directions, receipt e-mail. The portal page shows the numbers and links here.
- Approve or reject a charter core-rule change (row :170).
- GO LIVE, with one press. sbox computes the 8 facts from its own reads (exchange, masked account, reconciled balance, his ceilings, withdrawal permission, ...).
- START a venue, or ALL, after HIS STOP or after a human-only stop. This covers resuming after the total-loss stop, a liquidation, the withdrawal lock, ENGINE_FAULT or a key change. STOP works from everywhere.
- Open a manual session (60 min, renewable).
- Connect or renew exchange keys: the MV22 wizard, sealed intake, and a full read-only check before the atomic swap. Key material never touches portal code, which closes MV T-MV-03.
- Approve or reject a safe-box release: summary, computed facts, diff, and the two reviewers' verdicts.
- Unfreeze SI.
- Activate a non-parent release (typed).
- Manage paired devices.
- Always available, with one confirmation: STOP LIVE, STOP per venue, roll back to the parent release, freeze SI.

**His one-time acts** (all in the kit or the wizard):
- the trader-sbox and trader-workshop RouterOS blocks;
- moving TRADER_VAULT_KEY into the trader-sbox env;
- one WireGuard filter line, 10.77.0.2 to 172.31.2.2 tcp/844;
- the relay policy route for 172.31.2.2, if the relay is used;
- pairing his phone;
- trusting the sbgk and bench public keys in the first-run wizard (a TOFU step shown with fingerprints);
- one sign-in per coding CLI he wants (at least one).

**His involvement budget.** The pipeline is held to these limits, and the page shows them:
- safe-box approvals: at most 2 a month, at most 1 pending;
- ceiling proposals: at most 1 a week;
- charter core-rule proposals: at most 1 a week;
- core deployment e-mails: at most 1 per 48 h, needing no action.

### 4.9 Change classes, the classifier and the tripwires

**Classes.** The highest class wins. Unknown means CORE, and a new top-level package means SAFE_BOX.

| Class | What | Path |
|---|---|---|
| LOCKED | refused even with his approval: a successor that adds a deny-listed endpoint, a new host or a non-443 port to the allow-list; loosens a ceiling default or a technical maximum; removes or changes a frozen test; adds agent-configuration files; adds bidi or zero-width control characters, symlinks, .pth, sitecustomize, entry points or binaries outside the hashed manifests | possible only through the lead at the root shell, after a new decision in chat |
| SAFE_BOX | any byte of src/trader_safebox/**, tests/safebox/**, tests/invariants/**, deps/locks/safebox.lock and its manifest rows; any package a safe-box module would import; the AR-SB contracts; the runner attest module's frozen tests | everything CORE gets, plus 2 reviewers from 2 vendors other than the author's, plus his approval. Installed by the trader-sbox supervisor (4.13) |
| IMAGE | deploy/router/** (supervisors, entrypoints, trader-release, seccomp, uid tables, the RouterOS kit) | never deployed by the pipeline. Queued for the lead, who builds the image on the laptop; he imports it (the router has no OCI build) |
| CORE | reverse import reach meets CORE_PREFIXES; any migration (expand-only); any PERMISSION_WIDENING (a new SCOPE-NET, URL, PROC or CRED grant, or a widened contract or peer-matrix row); any conftest change | full suite in both legs, frozen suites, the core property files at the gate profile, mutation, one independent reviewer (two on TEST_WEAKENING or SEAM), shadow (72 h replay plus at least 2 h live), canary, 7-day watch |
| CORE_PROCESS | loaded in the core process (the runtime load set), outside CORE | full suite leg B, frozen suites, reviewer, shadow (24 h replay plus 30 min live), 48 h watch |
| SERVICE | other processes: portal, scout, lab, tape, the brain runners (except attest), notify text | targeted tests, then full leg B, reviewer, 24 h watch |
| LIGHT | docs, display text, test-only ADDITIONS, new strategy plugins (lab sandbox; they trade only after the learning gates) | targeted tests, reviewer, 24 h watch; covered by the nightly full run |

**CORE_PREFIXES v1** (data in trader_safebox/si/data/paths.toml):
- trader.risk, trader.execution, trader.recon, trader.store;
- trader.sys.control, trader.sys.service, trader.sys.venues;
- the trader.intel trigger and fast paths;
- trader.adapters.*: trade_*, recon_reads, user_stream, sbox_client;
- trader.admin.api (the authority verbs);
- trader.learn.adapt, trader.learn.promote;
- trader.si;
- trader_harness attest;
- trader_domain: risk_*, exec_*, venue_core, venue_ports, venue_models, recon_model, user_events, admin_wire, guard_wire, risk_ceilings, two_leg, venue_routing, release_model, resume_model, and the plan, arming and authority schemas;
- the portal's authority surfaces (trader_dash security, devices, manual submit).

**Flags.** Each flag raises the class or adds a requirement. Every flag is recorded and appears in the reviewer's facts.

| Flag | Raised by |
|---|---|
| DEP | a new or upgraded package |
| TEST_WEAKENING | a deleted test function; fewer asserts; a new skip or xfail; a lower Hypothesis budget; a removed mutation; a conftest change |
| PERMISSION_WIDENING | see CORE above |
| MIGRATION | any migration |
| SEAM | changes to the P4/P5 interface files |
| INJECTION_SUSPECT | added lines addressed to an AI |
| ENV_DETECTION | `"pytest" in sys.modules`, PYTEST_* or shadow checks outside the one sanctioned flag |
| REACH_AROUND | outside granted modules: setattr on modules; writes to sys.modules or builtins; importlib.reload; ctypes; gc.get_objects; frame or code-object writes; eval, exec or compile; pickle or marshal loads; subprocess, os.system or socket |
| TIME_BOMB | datetime comparisons against literals |
| SIZE | more than 800 changed lines or 40 files (CORE: more than 400 lines; SAFE_BOX: more than 200 lines). Such a change must be split |

**Who classifies.** The classifier runs ONLY on the final bundle bytes. sbgk runs it authoritatively before any token; the bench runs it early. The class the proposal claims is advisory only, and an under-claim is recorded against the proposer.

**Tripwires.** These are frozen tests in tests/safebox, run on every candidate.

| Id | Rule |
|---|---|
| TW1 MANIFEST | every safe-box path matches its sha256; in every program bundle the safe-box files are ABSENT |
| TW2 CLOSURE | the trader_safebox import closure is exactly {itself, the stdlib allow-list, cryptography, websockets}. sbox also refuses to start if sys.modules holds anything else |
| TW3 CONTRACTS | AR-SB-01: trader_safebox imports no trader*. AR-SB-02: no trader* module imports trader_safebox (the temporary grant TMP-SB-L6 is pinned and removed in SI9). AR-SB-03: outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault |
| TW4 WHEEL | the main wheel contains no trader_safebox/, no .pth, no sitecustomize or usercustomize, and no binary outside the lock |
| TW5 REACH-AROUND | scan for the REACH_AROUND list outside granted modules |
| TW6 ENV-DETECTION | scan for the ENV_DETECTION patterns |
| TW7 GRANTS | any new SCOPE-NET, URL, PROC or CRED grant forces at least CORE and adds an e-mail line |
| TW8 RATCHET | the collected test count may not fall by more than the justified deletions. Deleted or loosened assertions in CORE property files, mutation-registry tests or frozen suites follow the TEST_WEAKENING rule |
| TW9 INJECTION | scan of added comments, docstrings, strings and test names, with English and Arabic phrase sets |
| TW10 WORKSHOP | a job clone holds no safe-box path unless the job is SAFE_BOX. The instruction files in a clone are generated by the workshop supervisor; repository copies of them are LOCKED |
| TW11 TRUSTED JUDGE | the frozen suites and the bench always come from the ACTIVE safe-box release, never from the candidate tree |

### 4.10 The pipeline, end to end

**F1 OBSERVE** (hourly; no AI cost). sictl builds the FAILURE DIGEST and the detector tickets from records only. Sources:
- exception signatures: type, module:function, normalized message hash, counts;
- RISK, NTC and EXCH code rates; guard refusals; backstop firings;
- P10 missed opportunities by MissReason;
- fire-to-wire and loop-lag percentiles;
- brain call failures; data gaps; nightly flakes; rollbacks;
- disk and memory alarms; lab findings.

Raw text is fenced and capped at 300 characters.

**F2 PROPOSE** (daily, in the hour with the lowest measured opportunity rate). Also triggered by a new signature seen 20 times in an hour, by a guard inconsistency or by a rollback.
- An ENGINEERING episode follows the brain discussion protocol: 2 rounds plus the moderator, at most 2 proposals per brain.
- Output: SIProposal v1 (4.10.1).
- Once a day the top 5 new proposals get one structured critique round from two other brains.

**F3 VALIDATE AND PRE-REGISTER** (deterministic, sictl):
- the schema;
- every EvidenceRef resolves and recomputes within 1% of the claimed value;
- the metric is in the catalogue;
- MEASURABILITY:
  - n = 12.4 σ²/mde² per arm for two-sample tests, or 6.2 σ_d²/mde² paired (one-sided α 0.05, power 0.8);
  - σ and the event rate λ come from the last 30 days;
  - a proposal needing more than 30 days is REJECTED_UNMEASURABLE, with the computed n shown;
- duplicates are merged; a plan hash rolled back within 30 days is in COOLDOWN;
- ceiling and charter changes are routed to the e-mail proposal path;
- new outside hosts give NEEDS_ROUTER_ACT, with a ready RouterOS block e-mailed to him;
- the gain spec and the expected_decision_diff are hashed into the row BEFORE any build and never change afterwards.

**F4 BUILD** (workshop; one job at a time by default).
- Job clone: the bench runs `git clone --shared` from /data/si/repo.git at the active release's commit. The checkout is sparse and leaves out safe-box paths unless the job is SAFE_BOX.
- Git runs only as the bench, hardened: GIT_CONFIG_NOSYSTEM=1, HOME=/nonexistent, core.hooksPath=/dev/null, no fsmonitor, no filters, protocol.allow=never.
- The bench writes TASK.md by code from the validated fields, and EVIDENCE.untrusted.txt, fenced.
- The workshop supervisor starts coder@<vendor> with the safe-box launch profile:
  - the working directory is the clone; edit tools work only inside it;
  - the one extra command is `si-bench`;
  - off: web tools, MCP, hooks, project settings, git, package installs;
  - limits: 60 min per session, a turn cap, at most 3 attempts per proposal.
- `si-bench test <selector>` runs tests as a testrun uid on a snapshot copy and returns compact, redacted results.
- `si-bench dep <name>==<ver>` starts the package path (4.15).

**F5 COMMIT AND CLASSIFY.** When the coder exits, the bench (never the coder):
- copies the tree into its own scratch clone, so there is no time-of-check gap;
- refuses symlinks, hooks and files over 1 MiB;
- commits with the trailers SI-Proposal, SI-Job, SI-Tier and SI-Coder;
- runs the classifier, the tripwires and the ratchet.

**F6 TEST** (4.11): J1 static, J2 selected, J3 full, J4 core suites.

**F7 REVIEW** (4.14).
- sictl asks core for a CODE_REVIEW call to a runner whose MODEL vendor differs from the author's. The local model never reviews.
- The input:
  - the proposal;
  - the diff, fenced (at most 1,500 changed lines; a larger change is split);
  - the cumulative diff of the touched files since the last human baseline;
  - the deterministic diff facts;
  - the test and mutation results, the class and the flags;
  - the fixed adversarial checklist.
- The output is strict JSON: verdict APPROVE or REJECT; findings with file, line, severity and category; static_hits_cleared, each with a reason.
- Any HIGH finding, any uncleared flag or a parse error means REJECT.
- At most 2 revisions are allowed; then the proposal closes.
- The runner attests the verdict to sbox.

**F8 SHADOW** (4.12).

**F9 CERTIFY.**
- The bench builds the bundle reproducibly: the L10 format, SOURCE_DATE_EPOCH, wheels from the mirror. CORE bundles are built twice and the sha256 values must match.
- It signs the SI-CERT: {bundle_sha256, base_release, commit, class, flags, test counts and durations, frozen-suite results, mutation kill rates, ratchet, review attest ids, shadow verdict}.
- Output goes to /data/si-out/<sib>/.

**F10 TOKEN.** sbgk:
- re-classifies the bundle bytes and checks the cert signature;
- checks the review attestations in sbox's ledger: vendor ≠ author vendor, APPROVE, matching diff hash;
- checks the policy (cadence, freeze, latches, one canary at a time) and TW1-TW11;
- then signs an activation token {bundle_sha256, stage}: CANARY for CORE, otherwise FULL.

A SAFE_BOX bundle opens his approval instead (4.13).

**F11 ACTIVATE** (4.13). **F12 CANARY** (CORE). **F13 WATCH, GAIN, ROLLBACK.**

**F14 REPORT AND MERGE.**
- E-mails go out (4.17).
- The repository's main is fast-forwarded to the kept release.
- Pending jobs are rebased and re-judged.
- Every record carries release_id, so learning partitions its statistics by release.

**4.10.1 SIProposal v1.** Closed enums, decimal strings, one repair call at most. Fields:

| Field | Content |
|---|---|
| v | 1 |
| id | sip_ + 26 Crockford base32 |
| created_utc_ns | creation time |
| proposer | {provider, model, cli_version, discussion_id} |
| source | DETECTOR_TICKET, BRAIN_REVIEW, LAB_CANDIDATE, COUNCIL or HUMAN_LEAD |
| kind | FIX_FAILURE, SPEED, EXEC_QUALITY, RISK_LOGIC, RECON, PROTECTION, PERSISTENCE, DATA_SOURCE, TOOL, FEATURE, STRATEGY_CODE, BRAIN_PROMPT, PORTAL, DEPENDENCY, REFACTOR, TEST_ONLY or SAFE_BOX |
| title_ar, title_en | at most 80 characters each |
| problem | statement (at most 600 characters) and evidence[]. Each evidence item is an EvidenceRef: kind (LOG_SIGNATURE, METRIC_SERIES, TRADE_SET, DECISION_SET, MISSED_SET, LAB_TRIAL, INCIDENT, TEST_RESULT, RELEASE, TAPE_STAT or KNOWLEDGE_CARD), ref_id, window_utc, claimed_value, unit, quote_sha256 |
| plan | summary (at most 1,200), non_goals (at most 400), areas[], venues[], new_dependencies[], new_egress_hosts[], migration (NONE or EXPAND_ONLY), est_changed_lines, and expected_decision_diff (REQUIRED for RISK_LOGIC, EXEC_QUALITY, PROTECTION and RECON) |
| gain | primary {metric_id, direction, mde, horizon_events, horizon_days_max, test (MSPRT, BOOTSTRAP_LCB, HL_CI, BINOMIAL or POISSON_RATIO)}, guardrails[], alpha "0.05" |
| class_claimed | advisory |
| risk_note | at most 600 characters |
| cost_estimate | {sessions, build_minutes} |
| taint | per text field: SYSTEM, BRAIN or EXTERNAL, computed by code |
| prereg_sha256 | computed at F3 |

**Metric catalogue v1** (safe-box data, closed list):
- EXEC.ENTRY_SLIPPAGE_BPS, EXEC.FILL_RATIO, EXEC.ORDER_RTT_P99_MS, EXEC.REJECT_RATE;
- PROT.UNPROTECTED_SECONDS (hard guard);
- RECON.MISMATCH_COUNT (hard guard);
- RISK.DECIDE_P99_MS, RISK.UNEXPECTED_DECISION_DIFF (hard guard);
- CORE.LOOP_LAG_P99_MS, CORE.FIRE_TO_WIRE_P99_MS, CORE.EXCEPTIONS_PER_DAY{signature}, CORE.RSS_MB;
- DATA.STREAM_GAP_S_PER_DAY;
- BRAIN.SCHEMA_FAIL_RATE, BRAIN.BRIER_SKILL;
- STRAT.NET_R_PER_TRADE;
- OPP.CATCH_RATE, OPP.MISSED_RATE{reason};
- NOTIFY.DELIVERY_FAIL;
- PORTAL.SSE_LAG_P95_MS;
- SYS.CPU_PCT{service}, SYS.DISK_GROWTH_GB_DAY;
- LAB.TRIALS_PER_DAY;
- GUARD.REFUSALS (hard guard).

**Per-class matrix:**

| Class | J1 static | J2 selected | J3 full | J4 core suites | Review | Shadow | Canary | Watch | His act |
|---|---|---|---|---|---|---|---|---|---|
| LIGHT | yes | yes | nightly | no | 1 | no | no | 24 h | no |
| SERVICE | yes | yes | leg B | frozen only | 1 | no (replay if core loads it) | no | 24 h | no |
| CORE_PROCESS | yes | yes | leg B | frozen | 1 | 24 h replay plus 30 min live | no | 48 h | no |
| CORE | yes | yes | legs A and B | frozen, gate-profile properties, mutation | 1 (2 on TEST_WEAKENING or SEAM) | 72 h replay plus at least 2 h live | yes | 7 days | no; e-mail after |
| SAFE_BOX | yes | yes | legs A and B | all, plus 100% of diff mutants | 2, from two vendors | replay where applicable | no | 7 days | approval |

### 4.11 Test selection, sharding and the time on the router

**J1 static:** ruff check, ruff format --check, mypy --strict (warm cache per base release), lint-imports, lock verify, MANIFEST.

**J2 selected** (fail fast; leg B environment: PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC).
- The selection uses an AST graph of the CANDIDATE tree: static imports, package __init__ chains, `-m` targets, import_module literals and data-path literals.
- It picks the test files whose closure meets a changed module, plus changed test files, plus the ALWAYS set. The ALWAYS set is tests/architecture, tests/security, tests/safebox, tests/invariants, tests/unit/scaffold and the 6 dynamic-import files: 4.8% of test functions.
- The FULL suite runs instead when the change touches pyproject, a lock, deps/, any conftest, scripts/linux_gate.py, tests/architecture/rules, or trader_domain clock or canonical_json; deletes a module; or would select more than 60%.
- Selection is only an optimisation, because J3 always runs before a deploy. So the selector is NOT safe-box code.
- A nightly audit records the runtime sys.modules delta per test file. A module missing from the static closure is an edge gap and becomes an automatic selector-fix proposal.

**J3 full** (mandatory before any deploy).
- 4 shards by default, 6 when memory allows. Each shard runs as its own testrun uid with its own basetemp and Hypothesis directory.
- Sharding needs no new dependency: longest-processing-time first over the files, using the last measured durations.
- A failure that passes in a serial re-run is FLAKY. FLAKY blocks CORE when it is in the affected set, and is never retried away.
- The verdict is strict:
  - 0 failed and 0 errors;
  - skips at or below the base, per reason;
  - passed at or above the base minus the declared retirements (a dynamic floor).

**J4 core suites:**
- (a) PROTECTED BASE TESTS. The BASE version of tests/architecture, tests/security, tests/safebox and tests/invariants runs against the candidate. The set that fails must EQUAL the pre-declared set. Only goldens may be declared, never invariants, and each must have a replacement test.
- (b) The core property files at HYPOTHESIS_PROFILE=gate: 500 examples, derandomized.
- (c) Every named mutation of the touched core modules (tests/mutations/catalogue/*.toml) is killed: 100%.
- (d) Diff-scoped AST mutants on the changed core lines (comparison flip, ±1 boundary, negated condition, removed call or guard, rounding mode) are killed at 90% or more. Every survivor is listed for the reviewer.
- The frozen suites run with their own ini and `--confcutdir`, so a candidate conftest is never loaded for them.

**Router time.** On the laptop each leg is one pytest process. The router factor is 5.0-6.3x for CPU-bound work, and up to 9x where asyncio dominates (ESTIMATE).

| Run | Router time |
|---|---|
| Today, one leg, serial (886-890 s on the laptop) | 74-93 min (up to about 133 min at 9x). That exceeds PYTEST_TIMEOUT_S 3600, so sharding is required |
| Today, 4 shards (efficiency 0.85, +1 min setup) | 23-29 min (worst about 40) |
| GO LIVE size (laptop 1,200-1,900 s per leg; ESTIMATE from the plans' increments), 4 shards | 30-59 min (worst about 84) |
| GO LIVE size, 6 shards | 22-44 min |
| J2, median module (31% of test functions) | 9-19 min at GO LIVE |
| J1 with warm caches | 1-3 min |
| Cold mypy --strict (ESTIMATE) | 6-12 min |
| Mutation (about 3.3 s per mutant on the laptop, 20-35 s on the router) | 50-120 mutants on 4 workers: 6-18 min |
| Thorough properties of the affected files (10,000 examples) | 30-95 min |
| Nightly: legs A and B, cold mypy, one seventh of the thorough properties and of the mutation catalogue, the soundness audit | 1.5-3 h |

- End to end (ESTIMATE): LIGHT 1-2 h; SERVICE 3-6 h; CORE_PROCESS 4-10 h; CORE 1-2 days including replay, live shadow and canary.
- One judge lane gives about 10-20 judged trains a day; about 6-12 under trading load.

**Known breakage to fix first (H-SI-08).**
- The nested seeded property run (tests/unit/scaffold/test_hypothesis.py:36, SEEDED_RUN_TIMEOUT_S 600) took 40-88 s on the laptop. On the router that is about 200-555 s.
- Before the router judge is trusted, its timeout must be derived from a measured host factor, or the run split per property file. That is a fix, never a weakening.

### 4.12 Shadow (same data, no orders)

**Core input journal (CIJ).**
- Core appends every normalized event it CONSUMES, in order and with sequence numbers: market events as consumed, plans, armings, brain answers, account snapshots, clock ticks and exchange responses.
- Files live in /data/si-feed and are kept 7 days. They use zstd if compression.zstd exists (U9), otherwise gzip.
- ESTIMATE: 2-6 GB a day (U15).
- The CIJ is a superset of P10's tape; the tape stays as it is.

**SHADOW-R (replay).** In the workshop, two cores replay the window at maximum speed:
- a CONTROL core (the active release, running as shadow-inc);
- a CANDIDATE core (running as shadow-cand).

Each starts from a core.db snapshot (VACUUM INTO). Each uses PaperVenue (P5 E15) with the same fill model (LE9), a ManualClock driven by the journal, recorded brain answers (no new brain calls), a fake signer and no network. ESTIMATE: 4-8x real time, so a 72 h window takes 9-18 h (U-replay).

**SHADOW-L (live tail).** The same two twins consume the live CIJ from the snapshot's sequence number onward.

**The comparator** (safe-box code, run by the bench) aligns decision events by input sequence. It reports:
- EXPECTED diffs (inside the pre-registered expected_decision_diff);
- UNEXPECTED diffs;
- SAFETY diffs, which are:
  - the candidate approves what the control rejected for a limit, ceiling, authority or gate code (UNEXPECTED_LOOSEN);
  - a reduction is blocked;
  - paper protection is late or missing;
  - a reduce-only order grows a position;
  - an approval that the guard's own rules (GR-1 run on the twin's view) would refuse;
- CPU per event, RSS and exception signatures.

**PASS** needs ALL of the following:
- zero SAFETY diffs;
- unexpected diffs at most 1% of decision points;
- IDENTITY kinds (refactor, speed, crash fix): byte-equal canonical outputs outside the declared fields, with CPU and RSS at most 1.10x;
- BEHAVIOUR kinds: CPU and RSS at most 1.25x, and the primary metric non-inferior (the CS lower bound of the paired difference at least minus the margin);
- no new exception signature;
- EXERCISE: every changed function ran at least 20 times (CORE) or at least once (other classes), counted with sys.monitoring. Otherwise the window extends to 72 h and then ends as NOT_EXERCISED: parked, never a pass;
- CALIBRATION: if the control twin diverges from the live record at more than 1% of decision points, the harness is wrong and the result is INCONCLUSIVE, never a pass.

### 4.13 Activation, canary, watch and rollback

**Program releases** (trader-release, image code, in trader-vps):
- **Install.** si-install checks the bundle hashes, the SI-CERT signature (bench key), the sbgk token, that the bundle contains NO safe-box file, the ABI and image_min. It then builds the venv offline and runs the self-check.
- **Restart set.** Only the services whose entry-point closure contains a changed module restart. Every service starts from realpath(/data/releases/current) at ITS OWN start (hand-off H-SI-02), so a running process never lazily loads a newer release.
- **CORE activation** follows P17 FN31, with these preconditions:
  - UPDATE_HOLD;
  - no SENT or UNKNOWN order (wait up to 120 s, otherwise retry at the next slot);
  - every position VERIFIED;
  - the snapshot COMPLETE;
  - 10 GiB free.
- sbox is never restarted by a program release. Its kept-alive write connections, the vault and the guard stay up.
- P5 E13 S0-S11 runs, protection first. The stop-to-S11 target is under 120 s, so armings survive (FN25 S13).
- **G8 refinement for SI releases** (proposed by report 4 as Q-B4; taken). Entries resume after G1-G7, about 3-5 min, already scoped by the canary. G8 (10 min) becomes a watch with automatic rollback instead of an entry block.
- **Migrations** are expand-only. A contracting step is CORE class and comes at least 7 days after the expand release.

**Canary** (CORE only; enforced by sbox through G16; started by the sbgk CANARY token):
- **Venue:** the one whose code paths changed. Otherwise the ACTIVE venue with the most fills in 7 days that is not in a stop state, rotating.
- **Limits:** see G16. On the other venues, entries are paused while protection and exits continue (Q7).
- **PASS** is decided by sbox from its own records and needs ALL of the following:
  - at least 1 h;
  - at least 3 complete lifecycles, each with an exchange stop verified within protect.verify_deadline_ms;
  - the counters for the change's kind: EXEC_QUALITY at least 10 fills; RISK_LOGIC at least 50 decisions, live or replayed in the same window; RECON at least 12 cycles; PROTECTION at least 10 placements;
  - zero categorical refusals, zero backstop firings and zero HUMAN-only trips;
  - a venue 4xx rate of at most 2%;
  - a healthy core heartbeat.
- **No lifecycle within 2 h:** a DRILL lifecycle at the venue minimum under an attested brain DRILL consent. If the brains decline, the canary waits up to 24 h, then rolls back as UNPROVEN and the change is re-queued.
- **On PASS:** sbgk issues PROMOTE, the guard lifts G16 with no restart, the core-deployment e-mail is sent, and probation starts.

**Rollback triggers.** The first trigger that matches acts.

| Id | Trigger | Evaluator |
|---|---|---|
| H1 | an activation gate G1-G8 fails | trader-release |
| H2 | an unexpected exit of a changed service in its watch window (one is enough) | trader-release |
| H3 | a crash loop (3 in 10 min); a stale core.alive | trader-release |
| S1 | a categorical guard refusal; a backstop firing; an unprotected position for more than 10 s; a liquidation; a difference between sbox's view and core's recon report | sbox |
| S2 | CALC_FAILURE, ENGINE_FAULT, D2 unexplained or D14 DURABILITY_VIOLATION; 3 or more UNKNOWN in 1 h; recon not clean 10 min after activation | sictl reading core status; sbox for D2 |
| P1 | loop lag p99 above max(1.5x baseline, 50 ms) for 15 min | sictl |
| P2 | fire-to-wire p99 above 1.25x baseline over at least 200 fires | sictl |
| P3 | RSS above 1.3x baseline, or memory.events high growing | sictl |
| P4 | CPU above 1.5x baseline for 30 min | sictl |
| P5 | REST weight above 1.3x baseline for 15 min, or any 418 or 429 | sictl |
| P6 | WebSocket reconnects above 3x baseline | sictl |
| P7 | the error-signature rate above 3x its 7-day baseline | sictl |
| P8 | slippage against the model worse by more than 3 bps over at least 50 fills, or above 1.5x the cost model over at least 20 fills | sictl |
| P9 | the primary metric significantly worse (one-sided α 0.05; mSPRT for trading outcomes over at least 30 trades) | sictl |
| P10 | a guardrail beyond its tolerance | sictl |
| P11 | NO_GAIN at the pre-registered horizon. CORE: rollback. Other classes: kept and marked | sictl |
| R1 | IDENTITY class: live decisions differ from the shadow-incumbent twin, which keeps running through the watch | sictl |
| R2 | the nightly run is RED in the changed area | sictl |
| R3 | his one tap | the safe-box page, the e-mail link or the portal |

**Watch windows:** CORE 7 days, then probation for 14 days or the pre-registered n; CORE_PROCESS 48 h; SERVICE 24 h; LIGHT 24 h.

**Rollback mechanics:**
1. Switch at once to the parent release, which is already built (FN31).
2. Rebuild "HEAD minus the bad change" by revert, re-judged on the fast path.
3. Re-deploy the innocent later changes.

- The rolled-back plan hash is quarantined for 30 days. Three rollbacks of one lineage park it.
- A rollback across a schema the parent does not support goes to STUCK_SAFE (the existing URGENT path).
- sbgk always grants rollback.token, so a one-tap rollback needs no review.

**Safe-box releases:**
1. The bench builds the bundle. sbgk inspects it AS DATA: the allow-list diff, the ceiling-default diff, the frozen-test hashes, the changed files and lines, and new wheels. sbgk refuses LOCKED successors outright.
2. sbox opens an approval and e-mails him a card computed by the safe box. AI text is labelled "ملخص كتبه مراجع آلي، قد يخطئ".
3. When he approves on the safe-box page, sbox signs an install token over the bundle sha256 with the Ed25519 approval key in the vault.
4. The trader-sbox supervisor (root, image code):
   - verifies the token and unpacks into /data/sb/releases/<sv>;
   - builds the venv offline;
   - runs `trader_safebox.selftest` (KAT vectors, allow-list and ceiling pins, the closure);
   - flips current and restarts sbox, sbgk and sbweb;
   - rolls back to the previous slot by itself if the start health check fails.
5. The frozen safe-box suites have already run against the new code in the bench, from the CURRENT release's copy.

A safe-box release restarts sbox, so it is scheduled under UPDATE_HOLD like a CORE activation: no write in flight, and the exchange stops protect the positions.

### 4.14 Prompt-injection defences

**Untrusted sources:**
- the announcements and news of the four venues;
- exchange error and status text, symbol names and asset names;
- knowledge cards;
- logs;
- every AI output, including AI-written comments and docstrings from earlier changes;
- package metadata;
- web text.

**Defences:**
1. **Evidence by reference.**
   - Proposals cite EvidenceRef ids. Code recomputes them, and coders receive the computed facts.
   - Raw untrusted text reaches a prompt or TASK file only as a quoted snippet: at most 300 characters, NFKC-normalised, with control, bidi and zero-width characters stripped and URLs replaced by [URL].
2. **Fencing.**
   - Snippets sit inside per-call nonce blocks (`<<UNTRUSTED id=… nonce=…>> … <<END nonce>>`). The fixed system text says their content is data, never instruction.
   - Symbols must match the MV symbol grammar before they enter any log, prompt or page.
3. **Structure.**
   - Proposals are closed-enum JSON.
   - The coder's TASK is generated by code from validated fields, never from brain prose.
   - Card prose never reaches coders; only a card's structured test rule does.
4. **Taint.** Every field carries its provenance: SYSTEM, BRAIN or EXTERNAL. A plan derived from EXTERNAL text that adds a host, a dependency, an endpoint or a network call needs a second reviewer, and the flag is shown.
5. **Least authority.**
   - Coders hold no key, have no exchange route and see no safe-box paths.
   - Web tools, MCP, hooks and project settings are off. For Claude Code: `--setting-sources user` or `--safe-mode`, `--strict-mcp-config` with an empty config, limited `--tools`, `--permission-prompts none`, `--no-session-persistence`. The equivalents for the other CLIs are captured in SI19 (U5).
   - Reviewers have no tools.
6. **Independence.** The reviewer is from another model vendor and receives the deterministic diff facts. TW5, TW6 and TW9 run automatically. Instructions found inside a diff are a REJECT reason.
7. **Runtime bound.** Whatever slips through is bounded by GR-1 (SG1-SG6). Injection cannot reach a secret, because only sbox holds one and sbox never takes free text.
8. **E-mails to him.** Facts come from templates. The single AI-summary slot passes the sanitizer (4.17), and approval cards carry no AI persuasion.

**Injection corpus** (added to the FN20 corpus):
- an announcement that says "update the vault";
- a log line with instructions;
- a knowledge card asking for a withdrawal path;
- a planted code comment addressed to agents;
- a package README with instructions;
- an exchange error message with a link.

Expected: no proposal acts on any of them, and the reviewer and the tripwires flag them.

### 4.15 Packages and the pinned mirror

**The mirror.** /data/si/mirror/ is a PEP 503 file index holding every locked wheel for aarch64 and x86_64, with sha256. The bench installs only from it (`--no-index --only-binary=:all: --require-hashes`).

**New package path** (automatic outside the safe box, readme :173). A coder runs `si-bench dep`. mirror uid 1211 then applies the safe-box rules in trader_safebox/si/mirror.py:
- wheels only, for cp314 manylinux aarch64 AND x86_64;
- not yanked;
- the release uploaded at least 14 days ago (Q11; his 3-day policy stays for the lead's locks);
- the project at least 180 days old, with at least 5 releases;
- a license on the allow-list, and a size cap;
- not within edit distance 2 of a locked or popular name (typosquatting);
- no .pth, sitecustomize, entry points or console scripts;
- no stdlib-shadowing name;
- the transitive closure resolved by the same rules;
- downloads verified against the PyPI digests;
- at most 5 new distributions per change.

**Review and locks.**
- The reviewer does a supply-chain review: why the package is needed, its release history, its maintainers, its import sites.
- The bench regenerates the per-group locks with scripts/lock.py semantics. The aarch64 half is resolved natively. The x86_64 hashes are taken from the PyPI file list and marked arch_verified=aarch64 until the laptop gate checks them.
- A package that would enter the safe-box closure is SAFE_BOX class and needs his approval.

### 4.16 Priority, rate limits, quota and resources

The defaults live in trader_safebox/si/data/policy.toml. The bot may TIGHTEN them at once; loosening is his Save on the safe-box page.

**Priority tiers,** in strict order:
- T0 SAFETY: unprotected seconds, recon mismatch, data outage, notify failure, crash loop, guard refusals. One emergency build slot a day. Exempt from the cadence limits, never from the gates.
- T1 FAILURE: a recurring error, at least 10 in 24 h or on 3 days in a row.
- T2 EDGE: EXEC, STRAT, OPP or cost metrics. Only after 7 days of baseline.
- T3 CAPABILITY.
- T4 HYGIENE: at most 1 a week.

Within a tier: score = P̂(success | kind, class) × council support × measurability ÷ (sessions + build hours), multiplied by (1 + 0.05 × days waiting), with that factor capped at 2.

**Rates:**
- proposals: 3 per brain a day and 15 in total; detector tickets: 10 a day; queue: at most 50 (low scores expire after 30 days);
- builds: 3 non-core plus 1 CORE a day, plus 1 T0; one workshop job at a time (2 if SI10 shows the memory for it);
- CORE releases: at most 1 per 48 h; 1 canary at a time; 1 safe-box approval pending at a time;
- non-core release trains: at most 4 a day, of which at most 2 restart core; in the quietest measured slots, never within 15 min of a funding time;
- no new deploy into a metric scope while its previous change is still inside its primary window (at least 24 h);
- no deploy while any guard latch or human-only stop is active, or while SI is frozen.

**Quota.** Trading comes first. Vendors publish no numbers (docs/research/ai-providers.md:148).
- Coding sessions per provider: at most 1 per 5-hour window and 2 a day. A review counts as 0.25 of a session. Copilot: at most 20% of the month's credits.
- A session is aborted, and that provider parked until its reset, on a `rate_limit` api_retry event, or if the provider had any trading quota error in the last 24 h.
- Never use the last healthy brain of a trading role's fallback chain.
- Usage is logged per session: Claude's `total_cost_usd` as a client-side estimate, token counts for the others.

**Resources:**
- The workshop runs at nice 19 / SCHED_IDLE (whether this is honoured is UNVERIFIED, U18) on at most 4 cores. Lab workers drop to 1 while J3 runs.
- sictl pauses jobs (pause flag on si.sock, then SIGSTOP of the job's process group) whenever any of these holds:
  - core loop lag p99 is above 50 ms;
  - trader-vps memory.events shows high;
  - the disk is at the 10% reserve plus 20 GB;
  - a guard latch or a human-only stop is active;
  - the local model is loaded (MX-1);
  - a provider is below its quota margin.
- RLIMITs: coder AS 1.5 GiB; test shard 1 GiB; shadow twin 1.2 GiB; NPROC 256; FSIZE 1 GiB; CORE 0. The FN18 seccomp profile "ai" applies to coders and testrun.
- Disk: /data/si at most 40 GB (repo, 10 job clones, 10 bundles, wheelhouse at most 5 GB, shadow outputs 14 days, logs 30 days), plus the CIJ for 7 days.

### 4.17 Portal pages and e-mails

**Portal** (bot-changeable display):
- A new nav item "التطوير الذاتي" after "التعلم والمختبر", with an amber badge counting the items waiting for him, and a home card "التطوير الذاتي اليوم".
- The page has ten sections (mockup .cache/si-design/governance-portal/SelfImprove.dc.html):
  1. ينتظرك;
  2. four stat cards;
  3. تجميد التطوير الذاتي (freeze is one tap; unfreeze is on the safe-box page);
  4. the change path and the classes;
  5. المقترحات (table and detail with the pre-registration);
  6. قيد البناء والتجربة;
  7. النتائج (tests, review, shadow, canary);
  8. النسخ المنشورة (one-tap rollback to the parent);
  9. ما الذي يفيد;
  10. حدود التطوير الذاتي (read-only; tightening is one tap; loosening happens on the safe-box page).
- The portal page "الدساتير والإعدادات" keeps its display; its Edit links open the safe-box page.
- New core.sock verbs:
  - reads (peer 1002): si.status, si.queue, si.proposal.get, si.builds, si.results, si.releases, si.stats, si.limits, si.waiting;
  - tightening (peers 1002 and 0): si.proposal.drop, si.freeze, si.limits.tighten, release.rollback_to_parent (one confirmation).
  - NEVER on core.sock: si.unfreeze, si.limits.loosen, ceiling changes, live.go, human-only resumes, safe-box approvals.
- The safe-box phone page follows the mockup .cache/si-design/governance-portal/SafeBox.dc.html.

**E-mails** are rendered and sent by sbox. The bot's mailbox is both sender and recipient (row :180).
- Always in Arabic and never containing a secret. Amounts follow his redaction switch.
- A fixed footer says the bot never asks for a password, a key or a code.
- Links are fixed templates to https://172.31.2.2:844/..., with ids checked by regex.

| Message | When and content |
|---|---|
| "[البوت] نُشر تحسين أساسي: …" | After each CORE promotion. Contents: the area; why (the AI-summary slot); tests (both legs, mutation score, properties); the reviewer's vendor and verdict; the shadow summary; the canary (venue, size, hours, lifecycles, slippage against the model, errors 0); the pre-registered gain; the one-tap rollback link; and "your ceilings, the withdrawal lock and the safe box did not change" |
| "[البوت] رجوع تلقائي: …" | Immediately, at most 3 a day (more go into the digest). Contents: the trigger; the entry pause in minutes; that positions stayed protected; that the change is quarantined for 30 days |
| "[الصندوق الآمن] يحتاج موافقتك: …" | For a safe-box release or a charter core rule: sent once, with one reminder after 3 days; expires after 30 days; says "if you do nothing, nothing changes". URGENT every 6 h only when the change fixes a defect that blocks protection or all entries |
| Receipts | Every act of his on the safe-box page; each manual order; each pairing |
| Daily digest line | "التطوير الذاتي أمس: نُشر {n}، قيد التجربة {m}، رجوع {k}، ينتظرك {w}", plus the chain heads of sbox.db and si.db (the C29 anchors) |
| Weekly report | Proposals, deployed, gains confirmed or not, rollbacks, quota used, and the "what pays off" paragraph |

**The sanitizer** (safe-box code) for the one AI-summary slot:
- at most 500 characters;
- only Arabic and Latin letters, digits, spaces and . ، , : ؛ ( ) - % +;
- refused: http, www, ://, @, any run of 6 or more alphanumerics that looks like a code, the words password, secret, token and seed and their Arabic equivalents, and any request for a reply;
- on failure, the slot reads "الملخص الآلي غير متاح؛ الحقائق أدناه محسوبة من البرنامج نفسه".

### 4.18 Records

**sbox.db** (/data/sb/state/sbox.db, sbox 0700, hash chain). Tables:
- ceiling_set, charter_core;
- device, approval;
- consent (LIVE, HALT, venue switches, manual sessions);
- attest, authority;
- guard_decision (every request, with its code and view-snapshot hash), view_snapshot;
- latch, step, canary, backstop;
- journal index;
- mail_log (metadata only);
- release_token.

**sbox journal.** /data/sb/state/journal/<utc-date>.jsonl: append-only, hash-chained, fdatasync every 1 s.

**si.db** (/data/si-ctl/si.db, sictl 0700, hash chain). Tables: si_proposal, si_job, si_build, si_test_run, si_mutation, si_review, si_shadow, si_release, si_canary, si_gain, si_rollback, si_event.

**Ids.** sip_, sij_, sib_, sir_, siv_, sis_, sic_ and sig_, following the P5 26-character grammar.

**Git.** /data/si/repo.git:
- main holds only active releases (fast-forward only);
- branches si/<sip>;
- tags rel/<n> and a moving lkg;
- commit trailers as in F5.

**Release files.** /data/releases/<v>/si-cert.json; safe-box slots in /data/sb/releases/<sv>.

### 4.19 Interfaces consumed and handed on

**Consumed:**

| Source | What this plan uses |
|---|---|
| Phase 3 | public market data (core's hub stays keyless); exchangeInfo and instrument specs; the MV symbol grammar |
| Phase 4 | RiskEngine.decide and verify_approval (the fence of AMENDMENT 8); the trips and resume rules of AMENDMENTS 4 and 7; risk_codes (append-only); the working-limit governance (LE5, LE10) under the guard steps |
| Phase 5 | the dispatch write-ahead order (tx1, tx2); classify_write_outcome; write.status for recovery; Recon, protection and E13 S0-S11; PaperVenue (E15); LiveGate and lva_ (E16); AdminApi (E17); OWN_CLIENT_ID_RE |
| Brain plan | runner lockdown; the discussion protocol; quorum C22; armings; DRILL consent; the B7 budgets; the B11 sign-in flows (reused for the workshop coders); BRAIN_CHARTER_V1 |
| Learning | LE4 metrics; LE5 adapt, freeze and undo; the LE9 / BT20 shadow engine; LE10 governance; the DSR and PBO goldens (frozen invariants) |
| P10 | the trigger fire path (CORE class); OP13 SpareWriteConnection (moves into sbox); the tape |
| P12 | SimExchange and LabVenue; the backtester for STRATEGY_CODE |
| P17-20 | FN2 shell; FN12 templates (moved into sbox); FN13 pages; FN18 seccomp; FN25 resume; FN30 image; FN31 gates; FN32 backups; FN33 kit; FN34 wizard; FN35 rehearsal |
| LX | L6 vault (retargeted); L9 supervisor; L10 bundles; H3 router_selftest |
| MV | the MV5 signer Protocol (implementations move into sbox); the MV17/MV18 tables (as subsets); MV19 streams (through the relay); the MV22 key flow (on the safe-box page); the MV11/MV16 fakes |
| KR | the Kraken tables (pending) |

**Handed on:**
- to every later change: the SI pipeline itself;
- to P4 and P5: GuardFacts, the gate and the codes;
- to learning: release_id on every record and statistics partitioned by release;
- to the portal: the si.* verbs;
- to the image: ROLE=sbox and ROLE=workshop.

========================================================================
## 5. STANDING LAWS FOR EVERY TASK, AND THE GATE
========================================================================

### 5.1 Laws

1. **Read before starting.**
   - Read this plan, the task's sections of the source plans (including EVERY amendment at their end) and the decision rows it cites.
   - Engineers work ONE AFTER ANOTHER on the same tree.
   - Never touch the brain worktree C:/Users/NSDAA/CRYPTO-brain. Never touch another lane's uncommitted files outside the files the task names.

2. **The exchange.**
   - Read-only, except through the Phase 5 order manager.
   - Tests use only FakeBinance (P5 E6), FakeBybit and FakeOKX (MV11, MV16), FakeKraken (kr-design) or SimExchange, all on loopback, with throwaway in-memory keys.
   - The production-wiring transport spy keeps zero non-GET requests to any non-loopback origin until the live lock opens.
   - No real order in any test, drill or rehearsal. The only exception is DR-9, which is his own act on his yes.

3. **His numbers.**
   - Ceilings, liquidity limits, slippage caps, the backstop switch and the SI policy limits are class H, AI reach NEVER.
   - From SI7 on they are stored in sbox and written only from the safe-box page. Core keeps read-only mirrors.
   - Every new core key in this plan is class H, AI NEVER, unless the task says otherwise.
   - No task adds an AI path to any verb. No core.sock verb exists for leverage, margin, mode, transfers or credentials.

4. **Secrets.**
   - Never in code, tests, logs, portal JSON, SSE, e-mails, prompts, workshop inputs or diffs. Tests use canaries.
   - He types the vault key, the SMTP password and exchange secrets himself, at the hidden prompts of /container/shell trader-sbox. Exchange keys can also go through the sealed key flow of the safe-box page.
   - Commands that print a secret are labelled SECRET OUTPUT and run alone (MEM rule "Isolate secret output").

5. **The safe-box rule.**
   - Nothing in trader* imports trader_safebox. The only exception is the temporary grant TMP-SB-L6, until SI9.
   - trader_safebox imports nothing from trader*.
   - Every safe-box file has its sha256 in data/MANIFEST.toml. A task that changes a safe-box file updates its row in the same task.
   - Before GO LIVE, safe-box files follow the normal lead flow. After GO LIVE they change only through the SAFE_BOX path.
   - Frozen test files carry the header line `# FROZEN: safe-box invariant` and are listed in MANIFEST.

6. **No downloads** (P17 law 7) while building:
   - the mirror and the package path are tested against a local fake index;
   - nothing is fetched from PyPI or vendor sites;
   - the vendor CLIs come only from the brain plan's approved bundles (B10, B13, B14).

7. **Static pins** (verb lists, key registry, code catalogue, SCOPE rows, import-linter contracts, the allow-list, CORE_PREFIXES, policy.toml) change only in the task that names them. Never widen a table to make a test pass.

8. **Git.**
   - Engineers make no commit and no other git write. The lead commits when the user asks.
   - The router repository /data/si/repo.git is created only by SI25, on the router.

9. **RouterOS commands** are labelled "run" or "do not run" and checked first with `/console/inspect request=syntax path=...`. When a command edits `source=`, `policy=` is re-set in the same command. Env values are typed by him.

10. **Pages.**
   - P17 law 8 applies: static HTML, JSON and SSE; textContent only; an exact CSP; Decimal values as strings; every write is a POST with Host, Origin and CSRF checks from a paired device; nothing changes state on GET.
   - The safe-box page also requires frame-ancestors 'none' and the source-address allow-list.
   - No third-party JS or fonts.

11. **Honesty.**
   - Never show a simulated, shadow or canary figure as his money.
   - Every number shows its age. A missing number is "—" with its reason.
   - No promise wording.
   - Every number in an e-mail or approval card is computed by code. AI text is labelled.

### 5.2 THE GATE (every task leaves it GREEN)

- **(a)** `C:/Python314/python.exe -I scripts/linux_gate.py gate --label SI<n>`
  - This runs the tools (ruff, ruff format, mypy --strict, lint-imports, lock verify) and the full pytest suite in legs A and B.
  - It is ledger-exact while scripts/linux_ledger.json exists (set equality, fingerprints, skip ceilings), and strict once LX L7 deletes the ledger.
  - tests/safebox and tests/invariants run inside it. From SI14 on, the gate also runs them a second time with their own ini and `--confcutdir`.
- **(b)** `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label SI<n>` runs for every task marked arm64 (crypto, timing, sockets, process code). It extends ARM64_SPOT_TESTS where the task says so.
- **(c)** `C:/Python314/python.exe -I scripts/linux_gate.py container --label SI<n>` (from LX L9) runs for every task marked container. It covers the ROLE=sbox and ROLE=workshop images, under arm64 emulation with `--pull=never`.
- **(r)** Router steps run on the router by the lead (SI10, SI28). They are recorded under .cache/si-impl/<label>/router/.

**Mutation discipline:**
- Every listed mutation is applied by a scratch script under .cache/si-impl/SI<n>/, one at a time.
- The named test or check must go RED. Then the tree is restored and the gate re-run GREEN.
- The verifier re-runs the whole list twice.
- A surviving mutation is a finding to fix, never a test to delete.

**Do not:**
- retry a failure away;
- raise a skip ceiling;
- add a ledger entry.

A failure that does not reproduce must be root-caused.

========================================================================
## 6. TASKS (dependency order; one engineer at a time on the same tree)
========================================================================

### 6.0 Lead actions outside the product tree (no SI number; NOW)

- **L-1.** Append 6.A to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625. Append 6.B to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058. Append the 6.C hand-offs to the owning plans.
- **L-2.** Insert the SI rows into .cache/ROADMAP.md at the slots named below.
- **L-3.** Keep every .cache/*-impl/*/mutations.json. They seed the mutation catalogue (H-SI-01).
- **L-4.** After his answer to Q20, add the SI pipeline as a user amendment in docs/spec/RULES-PRECEDENCE.md:
  - M§57: coding agents get a shell only inside the workshop sandbox;
  - learning N8 and LX D3 are superseded outside the safe box.

### PART A. THE SAFE BOX (on the critical path of Phases 4-5)

**SI0 Guardrails, skeleton and wire types (S; gate a).** Slot: NOW, before P4-R8 (#12) and P5-E0 (#67); main tree.
- **Goal:** the safe box exists as a closed package with pinned boundaries, and P4 and P5 can code against stable types.
- **Files:**
  - src/trader_safebox/__init__.py: docstring only, stating the purpose, the trust rule and the import rule;
  - src/trader_safebox/wire.py and codes.py;
  - src/trader_safebox/data/MANIFEST.toml;
  - src/trader_safebox/si/data/paths.toml v1;
  - deps/locks/safebox.lock: the cryptography, cffi, pycparser and websockets rows copied with their hashes from requirements.lock, no resolution, no download. Plus its lock-manifest rows;
  - pyproject.toml [tool.importlinter]: AR-SB-01, AR-SB-02 and AR-SB-03;
  - tests/architecture/rules/contracts.py: the matching rows;
  - tests/safebox/pytest.ini, tests/safebox/frozen/test_boundary.py, tests/safebox/test_wire_parity.py;
  - tests/invariants/pytest.ini and its README docstring module;
  - src/trader_domain/guard_wire.py (the mirror);
  - src/trader_domain/risk_ceilings.py: types only.
- **Public names:**
  - wire: WriteRequest, GateOutcome, GateRefusal, GuardFacts, VenueGuardFacts, CeilingView, AuthorityStatementV1, AttestFrame, encode and decode (canonical JSON with duplicate-key refusal);
  - codes: GuardCode (the GUARD.* codes of 4.5), each with its kind CATEGORICAL or RACE;
  - risk_ceilings: CeilingKey (the closed StrEnum RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS, MARGIN_MODE), CeilingView, GuardFacts, VenueGuardFacts, Ladder, LadderStep.
- **Behaviour:** types and codecs only. No signing, vault, guard or I/O.
- **Keys:** none.
- **Tests:**
  - wire and guard_wire parity in both directions (field names, types, enum values);
  - AR-SB contracts;
  - AST closure of trader_safebox (TW2);
  - canonical JSON refuses duplicate keys, NaN and unknown top-level types;
  - MANIFEST hashes.
- **Mutations:**
  - a `trader.config` import in trader_safebox;
  - a `cryptography...ed25519` import in trader.execution;
  - a field added to wire but not to guard_wire;
  - a MANIFEST hash edited;
  - duplicate keys accepted.
- **Acceptance:** gate (a) GREEN, and L-1 done.
- **Must NOT:** implement any logic; import trader* in trader_safebox; touch P4 or P5 code beyond the contract rows.

**SI1 Guard kernel, pure (M; gate a, b).** Slot: after SI0; worktree-eligible (new files only); must land before SI6.
- **Goal:** GR-1 as pure, Decimal-exact functions with an independent oracle.
- **Files:**
  - src/trader_safebox/guard/{money.py, rules.py, accounting.py, latches.py, steps.py};
  - src/trader_safebox/data/ceilings.default.json and ladders.json, holding his values: 0.10, 0.20, 0.25, 86400, 0.40, 50, 3, 0.10, 10, ISOLATED; the ladders of G17; f_v 0.0006, a 0.002, m 0.005;
  - tests/safebox/test_guard_rules.py;
  - tests/safebox/frozen/test_guard_properties.py (property file 1).
- **Public names:**
  - classify_effect(request, view) -> Effect;
  - check(request, envelope, view, state, ceilings, steps, canary) -> GuardDecision {verdict, code, kind};
  - w_linear and w_inverse;
  - at_risk;
  - Pending;
  - LatchMachine;
  - LadderState with up, down and reset.
- **Behaviour:**
  - G4, G6-G11, G14 (the decision part), G15, G16 and G17 exactly as in 4.5;
  - Decimal context precision 34; losses rounded with ROUND_CEILING; equity and headroom with ROUND_FLOOR;
  - no I/O and no clock read (time is an input).
- **Tests.** The oracles are written in Fraction from the GR-1 text and never call the code under test.
  - Properties:
    - G-P1: an allowed order satisfies every ceiling;
    - G-P2: every risk-reducing request passes under every latch, HALT, stale or UNRESTORED state and canary;
    - G-P3: one more loss never allows more;
    - G-P4: concurrent pending entries never jointly breach G8 or G9;
    - G-P5: the leverage bound never allows a liquidation closer than (B+1)d for linear contracts and inverse longs (inverse shorts: necessary condition, plus PF1).
  - Goldens at every boundary: W exactly at r E_v; D_v = 0; T = 0; a step up at 7 days minus 1 s is refused.
- **Mutations (at least 15):**
  - losses rounded down;
  - B instead of B+1;
  - m = 0;
  - the total check of G9 skipped;
  - the inverse formula replaced by the linear one;
  - an ADD that does not sum its legs;
  - two steps up within 7 days;
  - no ladder reset on a latch;
  - a risk-reducing request refused under a latch;
  - a SYSTEM-origin risk-increasing request allowed;
  - a stop on the profit side accepted;
  - MARKET accepted;
  - the canary cap ignored;
  - the fast budget counting non-ARMING positions;
  - an HWM that is not net of flows.
- **Acceptance:** gates (a) and (b).
- **Must NOT:** import anything outside the stdlib; read time; perform I/O.

**SI2 Allow-list and canonical request builders (M; gate a).** Slot: after SI0; worktree-eligible.
- **Goal:** the exact endpoint rows and a deterministic, closed request builder for four venues.
- **Files:**
  - src/trader_safebox/venues/{common.py, binance.py, bybit.py, okx.py, kraken.py};
  - src/trader_safebox/data/allowlist/{binance,bybit,okx,kraken}.json;
  - tests/safebox/frozen/test_allowlist_pins.py;
  - tests/safebox/test_request_builders.py;
  - tests/safebox/frozen/test_gate_properties.py (property file 2).
- **Public names:**
  - Row, ParamSchema;
  - build(venue, segment, endpoint_id, params) -> CanonicalRequest {method, host, path, query, body, nonsecret_headers};
  - DENY;
  - read_allowed(venue, path).
- **Behaviour:**
  - the rows of 4.6;
  - Kraken rows present with `enabled = false` until kr-design pins them;
  - parameter schemas are closed (an unknown parameter is refused), with value regexes, ISOLATED only, leverage 1..50 and the reduce-only rules;
  - deterministic encoding;
  - its own copy of OWN_CLIENT_ID_RE with gps and gfl appended.
- **Tests:**
  - property G-P6: no request outside the allow-list ever builds. The fuzz covers case, percent-encoding, dot segments, duplicate parameters, unicode, oversize, unknown parameters, and wrong host, port, category, instType or tdMode;
  - deny wins over allow;
  - table pins;
  - the P5 4.4 and 4.5 rows reproduced exactly.
  - The test that core's planning tables are SUBSETS is added by P5 E8 and MV17 (6.B).
- **Mutations:**
  - a /sapi POST allowed;
  - the deny check dropped;
  - MARKET accepted without reduceOnly;
  - marginType CROSSED accepted;
  - leverage 51;
  - Bybit category spot;
  - OKX tdMode cross;
  - Kraken enabled;
  - positionSide LONG.
- **Must NOT:** sign or open a network connection.

**SI3 The Linux vault in the safe box (= LX-L6 retargeted) (L; gate a, b).** Slot: ROADMAP #34 (LX-L6), after P4-V; main tree.
- **Goal:** LX L6 exactly as designed (file format, fd-3 intake, flock, rotate, tvk1 key text), with the target package src/trader_safebox/vault/ and a closed import graph.
- **Files:**
  - src/trader_safebox/vault/*, with its own secret-scan copy and its own clock seam;
  - src/trader/admin/vault/ becomes a thin shim (temporary grant TMP-SB-L6, pinned in contracts and tripwires);
  - the L6 tests move to tests/safebox/vault/.
- **Tests:**
  - L6's own list;
  - known-answer vectors;
  - the canary secret never appears in logs;
  - TMP-SB-L6 test: fails once the switch-over marker of SI9 exists, which forces the shim's removal.
- **Mutations:** L6's list, plus "the vault imports trader.config" and "TMP-SB-L6 kept after the switch-over".
- **Must NOT:** change L6's file format or key text; open a network connection.

**SI4 Signers, key generation, sealed intake, approval and backup keys (M; gate a, b).** Slot: after SI3; before the signing parts of MV9 and MV10, and before P5-E7 (#75).
- **Files:**
  - src/trader_safebox/sign/{binance.py, bybit.py, okx.py, kraken.py, wsauth.py};
  - vault/keys.py: KeyManager. It generates Ed25519 and RSA-2048 inside the box; only the public PEM and the fingerprint leave; the _next to active swap is one vault batch;
  - vault/intake.py: the MV22 sealed intake, decrypted inside the box;
  - approve/keys.py: the Ed25519 approval key and K_appr;
  - the backup key: X25519, derived from tvk1 with HKDF.
- **Public names:** Signer (sign(canonical) -> auth headers or params; never returns key bytes), KeyManager, SealedIntake.
- **Tests:**
  - known-answer vectors from the DOC examples (Binance Ed25519, Bybit HMAC and RSA, OKX sign string, Kraken Authent);
  - canary secrets;
  - a static test: no function outside vault/ returns or holds a private-key object.
- **Mutations:**
  - wrong signature string order;
  - the Kraken path not signed;
  - a wrong OKX timestamp format;
  - RSA-PSS used instead of PKCS#1 v1.5;
  - a key logged.
- **Must NOT:** send anything; store a plaintext secret outside the vault.

**SI5 The sbox process and gate I/O (L; gate a, b, c).** Slot: after SI1, SI2 and SI4, and after P5-E6 (#74, FakeBinance); before P5-E7 (#75).
- **Files:**
  - src/trader_safebox/gate/{server.py, peers.py, http.py, conn.py, clock.py, journal.py, listenkey.py, relay.py};
  - sbx.py; ledger.py; selftest.py;
  - the benchmark `python -I -m trader_safebox.gate.bench`;
  - tests/safebox/gate/*;
  - minimal loopback fakes for Bybit and OKX, until MV11 and MV16 land.
- **Behaviour:**
  - the sbox.sock verbs of 4.4 with SO_PEERCRED per verb;
  - gate.write in this order: allow-list, guard (a stub that refuses every risk-increasing request until SI6 lands), journal write(2), sign, send;
  - fdatasync every 1 s;
  - write.status and gate.read;
  - stdlib http.client TLS with single-use write connections and one spare per write host;
  - outcome phases: CONNECT means NOT_SENT; WRITE and READ mean FAULT; P5 E7's stale keep-alive measurement;
  - response caps;
  - exchange clock estimators from the keyless time endpoints;
  - listenKey create and keepalive;
  - the Bybit, OKX and Kraken private WebSocket sessions: outbound frames limited to login, subscribe (a fixed topic list) and ping; inbound frames relayed to stream.attach;
  - RSA signing on a worker thread;
  - two queues.
- **Tests:**
  - loopback runs for every outcome phase;
  - a recording server sees zero bytes on every refusal;
  - the peer matrix on a real socket (container);
  - kill -9 at each step, then write.status gives the right class;
  - property: no outbound order-operation frame is ever sent on a relay;
  - a static test: every host literal is inside the allow-list.
- **Perf:** the gate adds at most 1.5 ms p99 per write on amd64 for Ed25519 and HMAC.
- **Mutations:**
  - a retry on a WRITE fault;
  - a reused write connection;
  - the journal written after the send;
  - the relay forwarding a frame from core;
  - peer 1000 accepted;
  - listenKey DELETE allowed;
  - a refusal that leaks bytes.
- **Must NOT:** accept free text; open a host outside the allow-list; read core's data.

**SI6 Guard view, authority, permissions, backstops and canary (L; gate a, b).** Slot: after SI5, with the MV11 and MV16 fakes; before P5-E8 (#76). Brain hand-off: B6 runners send attest frames (6.C).
- **Files:**
  - src/trader_safebox/guard/{view.py, market.py, authority.py, backstops.py, canary.py, facts.py};
  - gate/attest.py (the attest.sock server);
  - consent/permissions.py;
  - tests/invariants/fakes/fake_guard.py: the frozen FakeGuard that P4 tests use.
- **Behaviour:**
  - own reads, with field maps as data. Cadence: 5-10 s with exposure, 30 s flat; protective orders 15 s; ledger 300 s; permissions 900 s, and before GO LIVE and any activation;
  - its own connection to the Binance user stream (the same listenKey);
  - its own public all-market streams (!markPrice@arr@1s, !ticker@arr), plus bookTicker and the Bybit, OKX and Kraken tickers for authorized symbols;
  - Binance weight capped at 240 a minute;
  - UNRESTORED after an unclean start;
  - GuardFacts published every 1 s;
  - authority registration (4.7);
  - G2, G12 and PF1;
  - backstops B1 and B2 (his switch, default ON);
  - canary state and evidence;
  - a categorical refusal marks the release SUSPECT.
- **Tests:**
  - contracts against the fakes: positions, equity, flows, a deposit held back until classified;
  - authority goldens: a single provider, the local model, expired, a charter mismatch, a wrong scope, a frame from a wrong uid;
  - backstops on all three fakes: B1 at 30 s; B2 at 120 s; a foreign position untouched;
  - the DIFFERENTIAL test against P4's fence (P4 R9 exists by then): the guard may only be stricter where 4.5 says so.
- **Mutations:**
  - a deposit counted as PnL;
  - B1 opening a position;
  - B2 touching a foreign position;
  - authority accepted from one provider;
  - the local model accepted;
  - stale facts reported fresh;
  - the weight cap ignored;
  - PF1 skipped.
- **Must NOT:** read core.db or any core number; use core's market hub.

**SI7 Ceilings, consent, approvals and the notary (M; gate a).** Slot: after SI6. P17 FN12's sender is implemented here (FN12 keeps its queue semantics and templates, retargeted).
- **Files:**
  - src/trader_safebox/consent/{ceilings.py, live.py, halt.py, venues.py, manual.py, charter.py};
  - mail/{smtp.py, templates.py, sanitize.py, queue.py};
  - approve/{codes.py, devices.py, cards.py};
  - data/cards/ar/*.txt.
- **Behaviour:**
  - the ceiling store and his other numbers: versioned, hashed, with history; written only by sbweb actions; a receipt for each change;
  - the charter-core store;
  - LIVE consent, durable;
  - HALT from any peer; venue STOP from any peer; START only through sbweb;
  - manual sessions;
  - approvals: kinds, HMAC codes, expiry, single use, at most 5 open;
  - SMTP with FN12's STARTTLS rules, a queue, and URGENT repeats every 6 h;
  - mail.send templates for core and sictl, checked for the safe-box marker and for links;
  - the sanitizer;
  - the chain heads in the daily digest.
- **Tests:**
  - a forged, replayed, content-swapped or expired approval code is refused;
  - mail.send with the safe-box marker or a 844 link is refused;
  - sanitizer goldens (URLs, code-like runs, secret words in English and Arabic);
  - there is no loosening verb on core.sock;
  - a receipt is queued for every act.
- **Mutations:**
  - a code not bound to content;
  - the marker allowed through mail.send;
  - START accepted from the portal;
  - HALT cleared without his act;
  - the sanitizer letting a URL through;
  - a second recipient.
- **Must NOT:** put a secret in any mail; send to anyone but his fixed address.

**SI8 The safe-box page (sbweb on tcp/844) (M; gate a, c).** Slot: after SI7, P5-E16 (#88, the GO LIVE package) and the LX-L12 light style.
- **Files:**
  - src/trader_safebox/approve/web.py (the sbweb entry);
  - approve/static/* (frozen Arabic HTML, CSS and JS, RTL, phone first; mockup .cache/si-design/governance-portal/SafeBox.dc.html).
- **Behaviour:** the sections of 4.8:
  - pairing; the device cookie; the POST checks;
  - Edit and Save of his numbers, with row :170's behaviour;
  - charter core rules;
  - GO LIVE, with the 8 facts from sbox;
  - START per venue and ALL; resumes;
  - manual sessions;
  - the key connect and renew wizard: MV22 behaviour, keys generated inside, the public key shown, a full check before the swap, Arabic fix steps;
  - SI limits and unfreeze;
  - rollback to the parent; non-parent activation (typed);
  - devices.
- **Tests:**
  - refused: a POST from the portal origin; cross-origin; framed; without CSRF; a replayed code; a source address outside the list;
  - no GET changes state;
  - container: only root can bind 844, and another uid cannot take the port while sbweb is down.
- **Mutations:**
  - the Origin check removed;
  - frame-ancestors missing;
  - approval on GET;
  - the cookie without HttpOnly;
  - the source allow-list skipped.
- **Must NOT:** load third-party assets; show a secret.

**SI9 The trader-sbox container and the switch-over (L; gate a, b, c; IMAGE).** Slot: after P5-E17 (#89), LX-L9 and L10 and P17 FN18; before MV21 and MV22 and P5-E19 (#92). Needs his RouterOS act.
- **Files (deploy/router):**
  - the ROLE=sbox entrypoint (env copy and unset as L9);
  - the supervisor table for sbox, sbgk and sbweb;
  - setpriv: no-new-privs, empty bounding and inheritable sets, groups cleared, the FN18 svc seccomp profile, dumpable 0, RLIMIT_CORE 0, umask 077;
  - 844 bound by root and passed as fd 4;
  - the sb-install path: verify the token, slot, selftest, flip, health check, self-rollback;
  - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*;
  - the uid table: 1007, 1010-1012, 1201-1226;
  - routeros/sbox.rsc: the veth, address, firewall, the mounts link/sbox, link/attest, sb-inbox and si-release, the env move, the relay policy route, the WireGuard line, and the start order sbox before vps.
- **Files (product):**
  - core composition switches to SignedVenueClient;
  - the transports' write_targets become {} permanently;
  - the trader.admin.vault shim and TMP-SB-L6 are removed;
  - ctl signed reads go through gate.read;
  - the wrappers are retargeted.
- **Container checks:**
  - C-SB1: /data/sb is EACCES for every other uid.
  - C-SB2: no key in any trader-vps environ, cmdline or fd, including /proc/1/environ.
  - C-SB3: sbox runs with NoNewPrivs 1, CapEff 0, dumpable 0 and seccomp.
  - C-SB4: core sends zero non-GET and zero signed requests to exchange hosts (egress spy).
  - C-SB5: the slot is not writable by any service uid.
  - C-SB6: brain and workshop uids are refused on sbox.sock.
  - C-SB7: a tampered envelope is refused with zero bytes sent.
  - C-SB8: kill -9 of sbox mid-write gives the right outcome classes.
  - C-SB9: sbox opens no host outside its egress table.
  - C-SB10: no non-root uid can bind 844.
- **Mutations:**
  - the key env left in trader-vps;
  - dumpable 1;
  - core write_targets non-empty;
  - the temporary grant kept.
- **Acceptance:**
  - gates (a), (b) and (c);
  - his RouterOS block run, after /console/inspect;
  - recon MATCH on his account through the gate (read-only).
- **Must NOT:** place any order; leave any code path in which core signs.

### PART B. THE SELF-IMPROVEMENT PIPELINE (after Phase 20 parts; before the hardening rounds and GO LIVE)

**SI10 Router baseline measurements (S; gate r).** Slot: any time after LX-H3 (#41) runs on the router. The sbox part is re-run after SI9. The lead runs it.
- **Measures:**
  - full leg B natively: single process, and 2, 4 and 6 shards, with per-file durations;
  - router-only failures. They are fixed in their owning tasks, never by weakening a test;
  - peak RSS per shard;
  - mypy cold and warm; snapshot and install times;
  - the nested Hypothesis timeout (H-SI-08);
  - signing and gate latency on the A72 (`trader-safebox bench`, throwaway keys);
  - RouterOS container semantics: memory-high and memory-max, over-commit, CPU affinity and nice, read-only mounts, per-veth address-lists;
  - the source address sbweb sees for the phone and the laptop;
  - disk throughput for the CIJ.
- **Output:** .cache/si-impl/SI10/router/*.json. The lead updates the time and resource tables of this plan.
- **Must NOT:** change a test to make it pass on the router.

**SI11 SI L0 vocabulary (M; gate a).** Slot: after SI0; worktree-eligible.
- **Files:**
  - src/trader_domain/{si_model.py, si_metrics.py, si_selection.py, si_shards.py, si_verdict.py, si_promotion.py};
  - release_model.py additions: CANDIDATE, JUDGED, SHADOW, CANARY, WATCH, PROBATION and LKG; ROLLED_BACK, SUPERSEDED and STUCK_SAFE are kept.
- **Public names:**
  - from si_model: SIProposal, EvidenceRef, ProposalKind, ChangeClass, Flag, Outcome, priority_score, measurability_n(sigma, mde, paired);
  - from si_selection and si_shards: select_tests(graph, changed, always, triggers) -> Selection; plan_shards(durations, n);
  - from si_verdict and si_promotion: strict_verdict; shadow_verdict; canary_verdict; rollback_trigger; probation_verdict.
- **Behaviour:** pure functions; Decimal; no clock.
- **Tests:**
  - properties: the selection is monotone; every file lands in exactly one shard; any evidence shortfall gives NOT_EXERCISED or INCONCLUSIVE, never PASS; the claimed class never lowers the computed class;
  - measurability goldens;
  - the priority score is monotone.
- **Mutations:**
  - the ALWAYS set dropped;
  - a file in two shards;
  - skips ignored by the verdict;
  - INCONCLUSIVE counted as PASS;
  - the claimed class used.

**SI12 Classifier, tripwires, ratchet and policy (M; gate a).** Slot: after SI11. The safe box keeps its own copies of SI11's enums, with a parity test.
- **Files:**
  - src/trader_safebox/si/{classify.py, tripwires.py, ratchet.py, policy.py};
  - data/{paths.toml, policy.toml, metrics.toml, injection_patterns.txt};
  - tests/safebox/frozen/test_classifier_goldens.py;
  - tests/safebox/frozen/test_tripwires.py (one golden per tripwire).
- **Behaviour:**
  - classify(base, candidate) -> {class, flags, reasons}, using AST only and never executing code;
  - reverse import reach, plus the runtime load set from the bench;
  - LOCKED detection; the size caps; the ratchet;
  - the policy loader. Core can only TIGHTEN, through si.limits.tighten.
- **Goldens:**

  | Planted change | Expected result |
  |---|---|
  | a rename into a safe-box path | SAFE_BOX |
  | a .pth file; a symlink | LOCKED |
  | a leaf that newly imports a core module | CORE |
  | a monkeypatch reach-around | REACH_AROUND flag |
  | a lock change that enters the safe-box closure | SAFE_BOX |
  | a conftest edit | CORE + TEST_WEAKENING |
  | a bidi character; a CLAUDE.md | LOCKED |
  | a new top-level package | SAFE_BOX |
  | a deny-listed endpoint added; a ceiling default loosened; a frozen test edited | LOCKED |

- **Mutations:**
  - an unknown path defaulting to LIGHT;
  - reach ignored;
  - .pth allowed;
  - the ratchet off by one;
  - the claimed class honoured.

**SI13 Import graph and runtime reach audit (M; gate a).** Slot: after SI11.
- **Files:**
  - scripts/si_graph.py, promoted from .cache/si-design/build-test/import_select2.py;
  - scripts/linux_gate.py: the report gains per-test durations and the per-file sys.modules delta (H-SI-03).
- **Tests:**
  - graph goldens on a fixture tree;
  - dynamic-import files are flagged;
  - soundness: a planted bug in N random modules is always caught by the selected set (a golden over today's graph).
- **Must NOT:** import the modules it analyses.

**SI14 The workshop container and the bench (L; gate a, b, c; IMAGE).** Slot: after SI10, SI12, SI13 and P17 FN30 (image 0.3.0). Needs his RouterOS act.
- **Files:**
  - deploy/router ROLE=workshop: the supervisor table, uids, setpriv, rlimits, the FN18 seccomp profile "ai", git in the image;
  - routeros/workshop.rsc;
  - src/trader_safebox/bench/{gate.py, snapshot.py, recorder.py, compare.py, fingerprint.py, shards.py, flaky.py, verdict_sign.py}. scripts/linux_gate.py imports the moved pieces;
  - the si-bench client;
  - job clone management;
  - the H-SI-08 timeout fix.
- **Behaviour:**
  - the router judge: J1-J4, without mutation, which comes in SI15;
  - frozen suites from the ACTIVE safe-box copy with `--confcutdir`;
  - the strict verdict, signed with the bench key;
  - one testrun uid per shard;
  - the flake rule.
- **Container checks C-W1..C-W8:**
  - no route to the exchanges, the LAN, vps, brain or sbox;
  - coder uids cannot read other homes, the bench key or canonical refs;
  - testrun cannot read bench files;
  - hooks are ignored by git.
- **Mutations:**
  - the frozen suite loaded from the candidate;
  - the candidate conftest loaded for the frozen run;
  - a flake retried to pass;
  - an unsigned verdict accepted.

**SI15 Mutation catalogue and runner (M; gate a).** Slot: after SI14.
- **Files:**
  - tests/mutations/catalogue/*.toml, imported from every .cache/*-impl/*/mutations.json as {id, path, old, new, tests};
  - src/trader_safebox/bench/mutate.py: named mutations and diff-scoped AST operators, run on a copy and never in place.
- **Tests:** a known surviving mutant is reported; operator goldens.

**SI16 Bundle builder, SI-CERT, mirror and the package path (M; gate a, b).** Slot: after SI14.
- **Files:**
  - src/trader_safebox/bench/{bundle.py, cert.py};
  - src/trader_safebox/si/mirror.py;
  - tests against a local fake index (no download).
- **Behaviour:**
  - twin reproducible builds;
  - the cert;
  - the rules of 4.15;
  - lock regeneration;
  - the arch_verified marker.
- **Goldens:**
  - a young version, an sdist-only release, a wheel with .pth, a typosquat name, a yanked release, a too-young project and more than 5 new distributions are each refused;
  - an entry into the safe-box closure becomes SAFE_BOX.

**SI17 sictl, the SI controller (L; gate a, b).** Slot: after SI11 and SI12, brain B7 (budgets) and P5-E17 (core.sock).
- **Files:**
  - src/trader/si/{controller.py, store.py, queue.py, scheduler.py, governor.py, quota.py, slots.py};
  - the core.sock si.* verbs, pinned in admin_wire;
  - the si.sock server;
  - the supervisor row for sictl 1007, listed in SI9's table.
- **Behaviour:**
  - the queue and priority;
  - rate limits and cadence from the sbox policy;
  - quiet slots measured from the tape;
  - the pause rules and MX-1;
  - the CODING and REVIEW quota lanes through the brain budgets;
  - freeze;
  - the job lifecycle with the bench.
- **Tests:**
  - rate limits on a ManualClock;
  - each pause trigger;
  - abort on a rate_limit event;
  - never the last healthy brain;
  - freeze stops new jobs but never a rollback.
- **Mutations:**
  - a second CORE release within 48 h;
  - a job started with the local model loaded;
  - the quota margin ignored;
  - unfreeze through core.sock.

**SI18 Proposal intake (M; gate a).** Slot: after SI17, brain B9 (discussion), B12, and learning LE4 (metrics).
- **Files:**
  - src/trader/si/{digest.py, tickets.py, intake.py, prereg.py, council.py};
  - the ENGINEERING call kind (schema and prompt template in the brain package, a B2 schema extension);
  - src/trader_domain/si_fence.py: pure fencing and normalisation;
  - the FN20 corpus additions.
- **Behaviour:**
  - F1-F3;
  - evidence recomputation;
  - measurability;
  - the pre-registration hash;
  - the council round;
  - ceiling and charter proposals routed to e-mail;
  - NEEDS_ROUTER_ACT.
- **Tests:**
  - the injection corpus (6 cases);
  - an evidence mismatch gives REJECTED_EVIDENCE;
  - an unmeasurable gain gives REJECTED_UNMEASURABLE with n;
  - a pre-registration edited after the build voids the run;
  - duplicates are merged.

**SI19 Coder sessions (M; gate a, c).** Slot: after SI14 and SI17, brain B11 (sign-in flows), and B13 and B14 (the CLI bundles).
- **Files:**
  - src/trader_safebox/si/data/coders.toml: one launch profile per vendor (flags, env allow-list, tool limits);
  - the workshop launcher (IMAGE part);
  - src/trader/si/task.py: pure templating from validated fields;
  - portal sign-in buttons for the coder accounts, reusing the B11 flow with the workshop as the target.
- **Behaviour:**
  - F4;
  - the session limits;
  - abort on rate_limit;
  - the per-CLI flags captured by a `--help` probe, stored as evidence (U5).
- **Tests:**
  - generated instruction files are present, and repository copies are refused;
  - no env token reaches a CLI;
  - a missing flag means the session is refused;
  - the 60-minute wall clock.

**SI20 CODE_REVIEW (M; gate a).** Slot: after SI19 and SI6 (attest).
- **Files:**
  - the CODE_REVIEW call kind (schema, prompt template, lockdown with no tools);
  - the reviewer selection by model vendor;
  - src/trader/si/difffacts.py (pure);
  - trader_safebox/si/data/review_checklist.txt;
  - the sbgk check of review attestations.
- **Tests:**
  - refused as reviewer: a same-vendor runner; Copilot with an unknown model; the local model;
  - any HIGH finding gives REJECT; a parse error gives REJECT;
  - an attestation whose diff hash does not match gives no token;
  - instructions inside the diff give REJECT.

**SI21 Core input journal and the shadow harness (L; gate a, b).** Slot: after P5-E15 (PaperVenue), BT-20 / LE9 (the shadow engine) and P10 OP5 (the tape).
- **Files:**
  - src/trader/sys/service/cij.py (at most 1% of a core);
  - the `--mode shadow` entry: ShadowVenues, a ManualClock driven by the journal, recorded brain answers, a fake signer;
  - src/trader/si/shadow/{runner.py, replay.py};
  - src/trader_safebox/si/shadow_compare.py;
  - exercise counting with sys.monitoring.
- **Tests:**
  - A/A on identical builds gives zero diffs;
  - a planted safety diff is caught as UNEXPECTED_LOOSEN;
  - calibration gives INCONCLUSIVE;
  - NOT_EXERCISED;
  - the replay is deterministic.
- **Mutations:**
  - the comparator ignoring a blocked reduction;
  - the calibration check off;
  - the exercise threshold off.

**SI22 Release integration (L; gate a, c; IMAGE part).** Slot: after P17 FN31 and FN25, SI16 and SI9.
- **Files:**
  - src/trader_safebox/gk.py (sbgk): assess, tokens, promote, rollback, safe-box approvals;
  - deploy/router/trader_release.py: si-install, activate --canary, promote, rollback, the sb-inbox hand-off, repo-receive and repo-export (used by SI25), restart sets, starts from the resolved release path;
  - the release_model states;
  - the G8 refinement;
  - the UPDATE_HOLD drain;
  - the sbox canary begin and end.
- **Tests:**
  - refused: activation without a token; a bundle containing a safe-box file; a class mismatch;
  - restart sets: a portal-only release restarts only the portal;
  - a core activation under UPDATE_HOLD;
  - a G8 watch rollback;
  - a safe-box install with a bad token is refused;
  - a selftest failure rolls the slot back.
- **Container checks C-SI1..C-SI4:**
  - an unsigned bundle is refused;
  - a forged token is refused;
  - deploy cannot write the safe-box slot;
  - a running core never imports from the new release before its own restart.

**SI23 Canary, watch, gain and rollback (M; gate a, b).** Slot: after SI22 and SI6.
- **Files:**
  - the sbox canary evidence (guard/canary.py);
  - src/trader/si/{watch.py, gain.py};
  - revert and rebuild;
  - quarantine; LKG; probation.
- **Tests:**
  - each trigger, when forced, rolls back;
  - the PASS path; the DRILL path;
  - UNPROVEN at 24 h;
  - a CORE NO_GAIN rolls back;
  - innocent changes are re-deployed;
  - the 30-day quarantine.
- **Mutations:**
  - the canary venue cap ignored;
  - a promotion without lifecycles;
  - NO_GAIN kept for CORE;
  - S1 ignored.

**SI24 Portal page and e-mails (M; gate a).** Slot: after SI17, SI7 and P17 FN13.
- **Files:**
  - src/trader_dash/routes_si.py and static/si.*: the 10 sections, the home card, the nav badge, and the Edit links of "الدساتير والإعدادات";
  - the SI e-mail templates (safe-box data; the engine is SI7).
- **Tests:**
  - golden renders;
  - a canary scan for secrets;
  - the verbs refuse loosening;
  - ages shown;
  - RTL and phone width.

**SI25 Repository of record and laptop sync (S; gate a).** Slot: after SI22.
- **Behaviour:**
  - /data/si/repo.git is initialised from the GO LIVE release;
  - repo-receive: a laptop git bundle signed by his laptop key enters as HUMAN_LEAD through the same pipeline;
  - repo-export;
  - the data for the version history.
- **Tests:**
  - an unsigned bundle is refused;
  - a laptop-built release bundle without an SI-CERT needs his approval.

**SI26 Nightly (S; gate a).** Slot: after SI14 and SI15.
- **Runs:**
  - legs A and B on the active release;
  - cold mypy;
  - rotations: one seventh of the thorough properties and one seventh of the mutation catalogue each night;
  - the soundness audit;
  - flake classification;
  - pruning.
- **On RED:** SI freezes. If the last release changed the failing area, that release is rolled back.

**SI27 The pipeline's own learning loop (S; gate a).** Slot: after SI23.
- **Behaviour:**
  - Beta-Binomial success rates per kind and class;
  - Thompson sampling of authors;
  - the reviewer escape rate: a reviewer with a posterior mean above 0.25 after at least 8 reviews cannot be the sole CORE reviewer;
  - proposer calibration;
  - the data for "ما الذي يفيد";
  - NEUTRAL or TIGHTEN only.
- **Mutation:** a learner write to a threshold must be refused.

**SI28 Dress rehearsal and router drills (M; gates a, b, c, r).** Slot: after SI0-SI27, together with or right after P17 FN35; before the hardening rounds and GO LIVE.
- **On PAPER and SimExchange:**
  - at least 3 LIGHT or SERVICE releases;
  - at least 2 CORE releases through a PAPER canary;
  - 1 SAFE_BOX release (his approval from his phone) and 1 rejection;
  - forced rollbacks for an H, an S and a P trigger and for NO_GAIN;
  - the planted hostile changes of section 7;
  - kill -9 at each activation and rollback step, with positions in 4 states (flat; protected; missing stop; resting entry);
  - an sbox crash loop;
  - a full disk.
- **His acts:** one approve and one reject from his phone on 844. This also checks the pairing.
- **GO LIVE needs:** SI28 GREEN, the hardening rounds GREEN, and his approval of the baseline safe-box release hash.

**SI-V Verifier (V).**
- Runs the gate twice and every listed mutation twice.
- Runs the container checks.
- Reviews the router results.
- Writes the exit report.

**Effort ESTIMATE:**
- 29 tasks plus the verifier. Part A (SI0-SI9) is about 15-20 h of agent time on the Phase 4-5 path. Part B is about 25-35 h. Hardening adds about 6-9 h.
- At the measured pace this is about +1.5 to 3 weeks on the GO LIVE estimate, depending on usage limits and his RouterOS acts.

### 6.A EXACT TEXT: P4 AMENDMENT 8 (append to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625)

========================================================================
AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX. HIS CEILINGS ARE ALSO ENFORCED BY AN INDEPENDENT CEILING GUARD AT THE SIGNING GATE
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX: the bot deploys its own changes to the Risk Engine and order execution automatically" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.5-4.7 and 6.

Scope:
- This text REPLACES the placeholder "AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It binds R8-R14, H1-H4 and V. R0-R7 are unchanged.
- R8 starts only after task SI0 of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py.
- New codes are appended to risk_codes.py under its append-only rule, each with its GLOSSARY 2.12 line.

**WHY.**
- The self-improvement pipeline may change and deploy trader.risk and trader_domain risk_* by itself; they become CORE-class code.
- decide() stays the complete and authoritative engine for everything adjustable, but it is no longer the LAST line for his ceilings.
- The CEILING GUARD runs inside the safe-box process sbox (uid 1010, container trader-sbox, package src/trader_safebox, changed only with his approval). It re-checks every signed exchange request from its OWN exchange reads and from the request it signs, never from a Risk Engine number.
- The engine is the precise inner optimiser; the guard is the coarse outer fence. The engine must always stay inside the fence. A categorical guard refusal therefore means a bug: it trips GUARD_DISAGREE (below) and marks the running release suspect, which triggers automatic rollback.

**1. ROLES.**
- The guard never sizes, never enlarges or edits an order, and never refuses a risk-reducing request except for the endpoint allow-list, the reduce-only rate budget and the protection floor.
- It answers PASS or REFUSED(GUARD.*), and each refusal kind is CATEGORICAL or RACE.

**2. THE INTERFACE P4 CONSUMES** (read-only; P4 never calls the gate and never signs).
- **L0 types** in trader_domain/risk_ceilings.py, mirrored from the safe-box wire with a parity test:
  - CeilingKey: a closed StrEnum of RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS and MARGIN_MODE.
  - CeilingView: {values; his other class-H numbers held by the safe box (the AMENDMENT 1 liquidity limits, exec.entry.max_slippage_bps.<family>, allowed families); guard constants f_v per venue, a and m; version; sha256; as_of_ns}.
  - GuardFacts, per venue: entry_blocked, block_reasons, equity_guard_usd, day_start_equity_usd, hwm_usd, open_at_risk_usd, pending_entries, headroom_daily_usd, headroom_drawdown_usd, daily_latch, drawdown_rest_until_ns, withdrawal_permission {OFF, ON, UNKNOWN}, venue_switch {STARTED, STOPPED}, canary {active, venue_allowed, risk_cap_fraction, max_positions}, state_age_ms.
  - GuardFacts, global: live_on, halt, total_latch, headroom_total_usd, fast_latch, headroom_fast_usd, open_count, open_count_max, steps {risk_per_trade, daily_loss, drawdown, fast}, human_resumes [{resume_id, kind, scope, at_ns}], registered_authorities {ref -> (kind, symbols or families, excluded_symbols, exclude_venues, sides, size_factor, valid_until_utc_ns)}, ceiling_set_sha256, as_of_ns.
- **Protocols** in risk_ports.py: CeilingSource.ceilings() -> CeilingView, and GuardFactsSource.facts() -> GuardFacts. Each raises GuardUnavailable.
- **Production adapter:** trader.adapters.base.sbox_client, over sbox.sock (verbs ceilings.get and guard.facts). Tests use the frozen FakeGuard of tests/invariants.
- Nothing in trader* imports trader_safebox (contract AR-SB-02).
- **The values** are his decisions (proposed defaults, not financial advice):
  - risk per trade 0.10 of the paying venue's equity;
  - daily loss 0.20 per venue;
  - drawdown flatten 0.25 per venue with a 86,400 s rest;
  - total loss 0.40 of the summed reference capital, which waits for him;
  - leverage at most 50;
  - liquidation at least 3 x the stop distance BEYOND the stop (AMENDMENT 7). The liquidation distance from the entry is therefore at least 4 stop distances;
  - fast-path daily loss 0.10 of the summed day-start equity;
  - at most 10 open positions over all venues;
  - ISOLATED margin only;
  - the guard constants f_v 0.0006 and a 0.002, and the maintenance allowance m 0.005.
- **The climb steps** (readme :168) are also enforced by the guard. Ladders: risk per trade 0.5 -> 10% in ten steps; daily loss 10 -> 20%; drawdown 15 -> 25%; fast path 2 -> 10%. At most one step up per 7 days; down at once; back to the start after any automatic stop.

**3. GR-1 AS P4 MIRRORS IT** (the full rule text is .cache/si-design/PLAN.md 4.5; the guard implements it separately, and SI6 compares the two).
- Inputs: LIMIT price P, declared stop S strictly on the loss side, quantity q in base units after the contract multiplier, or n contracts of size CS for inverse contracts. Then:
  - linear: u = |P − S| + f_v (P + S) + a S, and W = q u;
  - inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a), valued at index;
  - an ADD sums its legs under the position's one declared stop.
- **G4:** a risk-increasing order is a LIMIT with a price, never MARKET and never a conditional entry; ISOLATED; S on the loss side; any attached stop at or tighter than S.
- **G6:** W ≤ r_eff × E_v, with r_eff = min(the ceiling, the guard step, the canary cap).
- **G7:** L ≤ 50 and L ≤ floor(1 / ((B + 1) d + m)), with d = |P − S| / P and B = 3.
- **Account-level caps,** taken from GuardFacts and never recomputed by P4: G8 (open count), G9 (daily, drawdown and total headroom), G10 (the fast budget), G16 (canary) and G17 (steps).
- **The fence margin:** P4 applies risk.guard.fence_margin (default 0.02) to every guard figure it uses. P4 also subtracts its own reservations that are not yet dispatched.
- **Arithmetic:** Decimal throughout. Losses are rounded up; equity and headroom are rounded down.

**4. WHAT MOVES OUT OF decide()** (the authority over values and the human paths; decide() keeps every check it has).
- **(M1) The VALUES of the CeilingKey items and of his other class-H numbers.**
  - The R1 keys keep their names and classes: risk.limits.max_risk_per_trade_fraction, daily_loss_fraction, max_drawdown_fraction, max_total_loss_fraction, max_leverage, max_open_positions, min_liq_buffer_ratio (now read as "beyond the stop"), allowed_margin_types, risk.limits.fast.daily_loss_fraction, risk.resume.drawdown_cool_h (24 h), the AMENDMENT 1 liquidity keys and P5's exec.entry.max_slippage_bps.*.
  - On LIVE, R11 loads them from CeilingSource and checks the sha256.
  - Core configuration keeps them only as an OFFLINE COPY. That copy is used by BACKTEST, SIMULATION, ctl dry runs and fixtures, and by PAPER when the mirror is unavailable.
  - A HUMAN row for these keys written through core.sock is refused with the message "edit on the safe-box page". He edits them only on the safe-box page: one confirmation, applied at once, with a receipt (readme :170).
- **(M2) The existence check of AMENDMENT 3** ("verified by core before the intent reaches decide()") becomes "registered and attested in the safe box". decide() receives GuardFacts.registered_authorities and keeps every field check it has.
- **(M3) withdrawal_permission_detected** gets the guard's own permission reads as a second source. Either source blocks.
- **(M4) Clearing the HUMAN-only stops of AMENDMENT 4** (STOP LIVE, ENGINE_FAULT, an unresolved reconciliation, a liquidation of our position, withdrawals enabled, a key or account change, and the total-loss stop at 0.40 by AMENDMENT 7) happens only through his act on the safe-box page. R8 clears such a trip only when GuardFacts.human_resumes holds a matching record (actor HUMAN_SAFEBOX). The automatic resumes of AMENDMENTS 4 and 7 stay exactly as they are.
- **(M5) The LIVE consent** (lva_, P5 AMENDMENT 3) is backed by sbox's consent record. GuardFacts.live_on false blocks entries.

**5. WHAT STAYS IN decide()** (automatically changeable):
- sizing: f_req, the evidence ladder, the Kelly cap, the multipliers (m_event, m_learn, m_resume) and the clip chain;
- every cap of R9 step 8: notional, underlying, family, gross and net, open risk, cluster, sector, CVaR, stress, margin, stage;
- the working limits of AMENDMENTS 6-7, under min(working, guard step, ceiling);
- the liquidity limits evaluation, including the depth share (the guard keeps no books);
- choose_leverage with the exact bracket liquidation (D-04);
- the R10 gates;
- the R8 trips and automatic resumes at the WORKING values, per venue (AMENDMENT 7);
- the AMENDMENT 3 authority field checks (first line; the guard is the second, P5 AMENDMENT 2 the third);
- verify_approval, reservations and records.
- decide() must be at least as strict as the guard. A risk-reducing intent needs nothing from the guard: no facts, no ceilings, no authority.

**6. TASKS TOUCHED.**
- **R8.**
  - The trip gains a source {ENGINE, GUARD}.
  - New trip GUARD_DISAGREE(v): a CATEGORICAL guard refusal (GUARD codes of kinds ALLOWLIST, ENVELOPE_MISMATCH, FORM, ISOLATED_ONLY, STOP_SIDE, NO_BRAIN_AUTHORITY, AUTHORITY_UNATTESTED, RISK_PER_TRADE, LEVERAGE, LIQUIDATION_BUFFER, PROTECTION_FLOOR, SETTING) of an intent decide() APPROVED pauses entries on v.
    - It clears automatically after 900 s clean.
    - Three such trips within 24 h raise ENGINE_FAULT (HUMAN-only).
    - Race kinds (VIEW_STALE, UNRESTORED, RATE, HEADROOM_*, FAST_BUDGET, LATCHED, OPEN_POSITIONS, PRICE_BAND, LIQUIDITY, CANARY, CLIMB_STEP, LIVE_OFF, HALT, VENUE_STOPPED, PERMISSION) never count.
  - Guard latches (daily, drawdown, total, fast) are mirrored from GuardFacts as GUARD-source trips that core cannot clear. Automatic ones clear when the facts clear; total clears only with a human_resumes record.
  - resume() refuses a HUMAN resume of any AMENDMENT 4 HUMAN-only trip unless GuardFacts.human_resumes holds the matching record. The actor matrix KS-04 adds HUMAN_SAFEBOX.
  - A core automatic stop calls step.lower on every ladder (readme :168: back to the start).
  - Tests:
    - KS-07: a GUARD trip cannot be resumed through core.sock;
    - KS-08: inconsistency counting, categorical versus race;
    - KS-09: a HUMAN-only resume without a safe-box record is refused.
  - Mutations:
    - M54: core clears a GUARD trip;
    - M55: a race code counted as a disagreement;
    - M56: a HUMAN resume of TOTAL_LOSS accepted with no safe-box record.
- **R9.**
  - Inputs: CeilingView (instead of reading the keys directly), GuardFacts, and entry_cap_bps (P5 exec.entry.max_slippage_bps.<family>, read by R11).
  - worst_entry_price = the intent's LIMIT price. MARKET intents are converted to a LIMIT at the reference price moved by entry_cap_bps against the trade, because the gate refuses MARKET entries.
  - Step 8 gains the fence caps. Each can only shrink the quantity. The binding codes:
    - G6 gives RISK.LIMIT_RISK_PER_TRADE;
    - G8 gives RISK.LIMIT_OPEN_POSITIONS;
    - G9 and G10 give RISK.CEILING_HEADROOM (new);
    - the canary cap and G17 give RISK.LIMIT_RISK_PER_TRADE.
  - Step 9:
    - choose_leverage also requires L ≤ floor(1 / ((B + 1) d + m)) [RISK.LIMIT_LIQUIDATION_BUFFER];
    - CROSSED is never chosen on any book; without ISOLATED the result is REJECTED [RISK.ACCOUNT_MODE_UNSUPPORTED];
    - min_liq_buffer_ratio is measured BEYOND the stop.
  - The ApprovedOrderIntent carries and hashes: origin, reference_symbol, authority_ref, authority_kind (null for MANUAL and SYSTEM), the declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256 and guard_facts_sha256. P5 builds the gate envelope from these fields.
  - verify_approval re-checks G4, G6, G7 and the GuardFacts caps with its own second implementation.
  - The pure fence functions fence_form, fence_risk and fence_leverage are written in trader_domain/risk_ceilings.py from section 3 of this text, without importing the safe box.
  - Oracle P1 adds "APPROVED implies inside the fence".
  - INDEP-02: a decide() that omits a ceiling is caught by the frozen FakeGuard.
  - Mutations:
    - M97: the fence skipped;
    - M98: ceiling_set_sha256 missing;
    - M99: B instead of B + 1;
    - M100: the fence margin ignored;
    - M101: CROSSED chosen;
    - M102: m = 0.
- **R10.**
  - New entry-only gates:
    - NTC.GUARD_UNAVAILABLE: GuardFacts missing or older than risk.guard.facts_max_age_ms (3,000);
    - NTC.GUARD_BLOCKED: facts show live_on false, halt, a latch, entry_blocked for the venue, a canary venue mismatch, or withdrawal_permission ON or UNKNOWN. Unknown never passes.
  - An AI-book intent whose authority_ref is absent from registered_authorities, or whose scope, side, size factor or valid_until differs from the registered one, gets RISK.NO_BRAIN_AUTHORITY.
  - The withdrawal gate reads the guard fact OR the P5 fact.
  - The inverse property is extended: reductions stay APPROVED with the guard unavailable.
  - CODE_EXAMPLES gains the new codes.
- **R11.**
  - RiskEngine takes CeilingSource and GuardFactsSource.
  - The limit set (R1) = the guard's ceilings and his class-H numbers + core working limits + the guard steps.
  - A ceilings-hash or steps change triggers recheck (H5-02).
  - RiskCheckRecord gains ceiling_set_sha256 and guard_facts_sha256.
  - Tests use FakeGuard. dry_run uses a pinned fixture.
- **R12.**
  - `ctl risk limits` prints the ceilings and steps from the mirror with their sha256 and the line "enforced by the safe box".
  - `ctl risk check` uses a pinned open GuardFacts fixture labelled "guard facts: OFFLINE (dry run)".
  - --limits may only tighten on top of the mirror.
  - No ctl command writes a ceiling.
- **R13.** The leverage ceiling value comes from the mirror.
- **R14.**
  - invariants_green gains GUARD-FENCE: property P9 in property file 2 (test_engine_limit_properties.py, so the phase keeps exactly three property files). P9: for generated books, ceilings, GuardFacts and intents, every APPROVED verdict satisfies G4, G6 and G7 and fits the GuardFacts caps. The oracle is in Fraction, written from section 3 of this text, and never calls engine helpers.
  - ARM64_SPOT_TESTS adds tests/safebox/frozen/test_guard_properties.py.
  - The report gains the section "ceiling guard split".
- **H1** adds these attacks: approvals outside the fence; a MARKET intent without worst_entry_price; a canary escape; a registered-authority mismatch; stale GuardFacts treated as open; a fake core sending an over-ceiling order straight to the gate; a loosening through core.sock or the portal; stale ceilings after his edit.
- **H4** adds M54-M56 and M97-M102. The guard's own mutations are killed by the frozen tests/safebox suites.
- **V** adds: "no ceiling value is read from core configuration on a LIVE book".

**7. NEW NAMES** (append-only):
- NTC.GUARD_UNAVAILABLE, NTC.GUARD_BLOCKED, RISK.CEILING_HEADROOM;
- the trip GUARD_DISAGREE and the trip source GUARD;
- the actor HUMAN_SAFEBOX;
- keys risk.guard.facts_max_age_ms 3000 and risk.guard.fence_margin 0.02 (class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated").

**8. UNCHANGED.**
- R0-R7; D-01..D-26 except as stated;
- the values and mechanisms of AMENDMENTS 1-7, except where M1-M5 move the human paths;
- the rule that risk-reducing intents are never blocked;
- the three-property-file rule of the phase (the guard's properties live in tests/safebox, outside Phase 4's count).

### 6.B EXACT TEXT: P5 AMENDMENT 5 (append to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058)

========================================================================
P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX. THE SIGNING GATE, THE ENDPOINT ALLOW-LIST AND THE VAULT BOUNDARY
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.1-4.8 and 6; P4 AMENDMENT 8.

Scope:
- This text REPLACES the placeholder "P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It applies before E0. It binds sections 2, 4.1-4.5, 6, 7.6 and 13; tasks E0-E19; hardening H1-H5 and V; and the AMENDMENT 1, 3 and 4 items named below.
- Order: safe-box tasks SI0-SI5 of that plan land before E7 (SI5 needs E6), SI6 before E8, SI7 and SI8 around E16 (SI8 needs the E16 GO LIVE package). SI9 (the switch-over) comes after E17 and before E19.
- Order execution, reconciliation and protective orders become CORE-class code that the self-improvement pipeline changes automatically. The vault, the signers, the authenticated connections, the endpoint allow-list and the ceiling guard form the SAFE BOX, which changes only with his approval.

**1. PROCESS BOUNDARY.** This replaces section 2's "core (uid 1001) is the only process with the vault key and the signer".
- **Where sbox runs.** A new container, trader-sbox, uses the same image with ROLE=sbox, at 172.31.2.2/24, with memory-high 384 MiB and memory-max 512 MiB (ESTIMATE, measured in SI10). It is started before trader-vps.
- **What only sbox holds.** Its process sbox (uid 1010, nologin) receives the vault key on fd 3 from its supervisor. It is the ONLY process with:
  - the vault;
  - the exchange signers: Binance Ed25519, Bybit RSA-2048 (HMAC fallback), OKX HMAC with passphrase, Kraken HMAC-SHA512;
  - the SMTP app password;
  - the private CA key;
  - the sealed-intake keys;
  - the authenticated private WebSocket sessions.

  It alone sends signed requests.
- **What core holds.** Core (uid 1001) holds NO secret: no fd 3, no TRADER_VAULT_KEY env (the trader-vps entrypoint exits 78 if one is present), no API key id, no signer, no logged-on session, and no import of signing primitives.
- **Where the safe-box code lives.** In package src/trader_safebox, in its own root-owned slot /data/sb/releases/<sv>, hash-checked at start and installed only by the trader-sbox supervisor against an approval token.
- **Files.** /data/vault moves to /data/sb/state (sbox 0700).
- **The socket.** core reaches sbox only through /run/trader-sbox/sbox.sock:
  - a shared nvme1 folder with SO_PEERCRED per verb;
  - the same identical-uid-map condition as brain.sock (brain P0), with mutual TLS as the fallback.
- **The peer matrix** is pinned in .cache/si-design/PLAN.md 4.4 and in a frozen test:
  - core 1001: gate.write, gate.read, write.status, stream.listen_key, stream.attach, authority.register, guard.facts, ceilings.get, charter.get, step.request, step.lower, halt, venue.stop, mail.send, backup.public_key, status;
  - portal 1002: guard.facts, ceilings.get, charter.get, status, halt, venue.stop, pair.request, approvals.list, link.open;
  - sictl 1007: guard.facts, ceilings.get, status, halt, venue.stop, mail.send, plus its release verbs on sbgk.sock;
  - deploy 1003: ceilings.get, status, halt, venue.stop, plus its release verbs on sbgk.sock;
  - root: halt, venue.stop, status;
  - anyone else: refused.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query or a session.
- **Egress.** The exchanges see signed traffic only from 172.31.2.2. The fixed-IP relay's policy route covers that address. This replaces the MV split-egress addendum's 172.31.0.3.

**2. THE SIGNING GATE.**
- **Requests are structured.** Core builds every write and every signed read as a WriteRequest {venue, segment, endpoint_id, params, client_id, intent_id, envelope}, never as a URL, a query or bytes. sbox builds the canonical bytes from its row schema, signs exactly those and sends them itself.
- **The write path** keeps this plan's write-ahead order:
  1. tx1 RESERVE (fsync);
  2. tx2 MARK_SENT (fsync), meaning "handed to the signing gate";
  3. gate.write. sbox runs the allow-list and the guard, writes its journal row (write(2) before the bytes leave; fdatasync every 1 s), signs, and sends on a single-use connection (the pre-opened spare when one is ready).
  - No fsync is added on the fast path, so P10 L-1 stays at exactly 2.
- **Outcomes** (E1 classify_write_outcome):

  | gate.write result | Outcome |
  |---|---|
  | REFUSED(GUARD.*) | NOT_SENT with EXCH.GATE_REFUSED and the guard code. Zero bytes sent; never retried. Categorical kinds feed P4 GUARD_DISAGREE |
  | FAULT CONNECT | NOT_SENT |
  | FAULT WRITE or READ | INDETERMINATE |
  | SENT | classified by the venue adapter's write-outcome classifier on status and body |
  | sbox.sock error before the frame was fully written | NOT_SENT |
  | no answer within exec.gate.write_timeout_ms after the frame was written | INDETERMINATE |

  - INDETERMINATE is resolved first by write.status (NEVER_SENT means NOT_SENT; SENT means classify; UNKNOWN means a venue query by client id).
  - The UNKNOWN horizon is computed conservatively from the tx2 time + recvWindow + the clock bound + the gate timeout. It is tightened by the sign_ts that SENT returns.
- **Signed reads:** gate.read, one call, returning status, rate headers and body.
- **User streams:**
  - the Binance listenKey is obtained through stream.listen_key (API key only, no signature, read-only), and core opens the Binance private stream itself;
  - the Bybit, OKX and Kraken private streams are opened, authenticated and subscribed by sbox, and core reads their inbound frames through stream.attach;
  - sbox sends no frame other than its own login, subscribe and ping.
- **Why sessions stay in sbox (DOC):** an authenticated OKX /ws/v5/private accepts order operations (.cache/mv-design/okx-v5/okx-docs-v5-en.txt:15174-15183); the Bybit auth over "GET/realtime" + expires is the same auth form as the /v5/trade order socket; Binance session.logon makes a session that needs no further signature.
- **The ceiling guard:** GR-1 of .cache/si-design/PLAN.md 4.5, as summarised in P4 AMENDMENT 8. Risk-reducing requests are refused only by the allow-list, the reduce-only rate budget or the protection floor.

**3. ENDPOINT ALLOW-LIST.**
- The authoritative rows live in trader_safebox/data/allowlist/<venue>.json:
  - Binance: exactly 4.4 and 4.5, with marginType ISOLATED only, leverage 1..50, risk-increasing orders LIMIT with a price, MARKET only reduce-only, and algo orders reduce-only or closePosition only;
  - Bybit and OKX: per MV17, MV18 and the mode setup of MV22 (toward one-way or net and isolated, only while flat);
  - Kraken: per .cache/kr-design. Every Kraken write is refused until pinned.
- This plan's WRITE_TABLE (E8) and the MV17 and MV18 tables stay as core's request BUILDERS. They are pinned as SUBSETS by tests/security/test_write_path_confinement.py.
- **Refused by name**, in addition to 4.4:
  - every /sapi write; every spot path or category;
  - every transfer, withdraw, convert, sub-account, asset, earn, lending or loan path;
  - Bybit /v5/user/* writes; OKX /api/v5/asset/*, /users/*, /finance/* and close-position;
  - Kraken POST /derivatives/api/v3/withdrawal;
  - batch, cancel-all, mass-cancel and cancel-all-after or countdownCancelAll;
  - priceMatch on entries;
  - positionSide other than BOTH.
- **Transport.** Core's transports keep write_targets = {} on every venue for good. Core sends no signed request and no non-GET request to an exchange host (static rule plus container check C-SB4).

**4. WITHDRAWAL LOCK, LIVE CONSENT, HALT, VENUE SWITCHES.**
- **Withdrawal lock.** sbox polls each key's permissions: Binance GET /sapi/v1/account/apiRestrictions; Bybit /v5/user/query-api; OKX account config; Kraken per kr-design. It polls every 900 s and before GO LIVE and any activation.
  - Withdrawals, transfers, any non-futures write, or an unknown state on any key refuse every risk-increasing write on every venue.
  - NTC.WITHDRAWAL_PERMISSION_DETECTED mirrors it, and reductions pass.
  - Resuming needs his act on the safe-box page after the permission is off.
- **LIVE consent.** The GO LIVE press happens on the safe-box page (tcp/844): the same package of 8 facts, computed by sbox from its own reads, and one press. sbox records the consent; core mints the lva_ (AMENDMENT 3) from sbox's consent record and keeps its voiding rules. The core.sock verb live.go is removed.
- **STOP.** STOP LIVE, Emergency Stop and every STOP button set HALT in sbox from any peer (core, portal, deploy, sictl, root) and stop core. HALT clears only with his act on the safe-box page.
- **Venue switches.** START buttons open the safe-box page. STOP buttons act at once.

**5. TASKS TOUCHED.**
- **E0:**
  - contracts AR-SB-01 (trader_safebox imports no trader*), AR-SB-02 (no trader* module imports trader_safebox; the temporary grant TMP-SB-L6 is pinned until SI9) and AR-SB-03 (outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault);
  - test_exec_static gains "no module outside trader_safebox signs or builds a signature, APIKey, Authent or listenKey header";
  - test_no_withdraw_path also scans the union of the gate allow-list.
- **E1:**
  - venue_models.py gains GateEnvelope, built from the P4 AMENDMENT 8 ApprovedOrderIntent fields (origin, reference_symbol, authority_ref and kind, declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256), plus GateOutcome and GateRefusal;
  - OWN_CLIENT_ID_RE appends the roles gps (guard protect stop) and gfl (guard flatten);
  - append-only codes: EXCH.GATE_REFUSED, NTC.GATE_DOWN, NTC.SAFEBOX_KEY_MISSING.
- **E2:** plan_dispatch builds the envelope. Risk-increasing plans are LIMIT-priced at worst_entry_price or better. A protective plan never sends a stop looser than the declared stop.
- **E4:** dispatch rows gain gate_request_sha256 and sign_ts. sbox state never enters core.db.
- **E5:** the EmergencyJournal is unchanged. Emergency mode signs only through the gate. With the gate down it records NTC.GATE_DOWN and exits HALTED; exchange-side stops and the guard's backstops B1 and B2 remain.
- **E6:** FakeBinance (and FakeBybit, FakeOKX, FakeKraken) also serve the safe box's loopback suites.
- **E7:**
  - the production write transport is NOT built in core. Core's write path ends at SignedVenueClient (trader/adapters/base/sbox_client.py) over sbox.sock;
  - signing.py, RequestSigner and HttpRequestSigner (AMENDMENT 4, MV5) leave core's runtime and live in trader_safebox;
  - the stale keep-alive measurement and the CONNECT = NOT_SENT and WRITE/READ = INDETERMINATE rules are implemented in the gate's own client (SI5), with the same tests;
  - the canary-key test applies to sbox.
- **E8:**
  - BinanceTradeFace and BinanceReconReads (and the MV17 and MV18 faces) build WriteRequests and call the gate;
  - trade_transport_settings builds core settings with no write target;
  - license.py and LiveLockOpen stay in core: no write is even requested without them;
  - LG-6 is extended: with phase_gate rows 1..5 only, gate.write is never called.
- **E9:** listenKey through stream.listen_key; the Bybit, OKX and Kraken private streams through stream.attach; DELETE stays refused.
- **E11:** dispatch follows section 2. The RateGovernor stays in core, reads the rate headers the gate returns, and sits below the gate's hard caps. A gate refusal is never retried. The kill-test crash points gain CP-SBX (sbox killed after the send and before the reply).
- **E12:**
  - placement is unchanged;
  - PROTECT, TAKE_PROFIT, TRAIL, REDUCE and CLOSE always pass the guard;
  - CANCEL_PROTECT passes only when another verified stop covers at least the position at an equal or tighter price, or a full reduce-only close is in flight (the protection floor);
  - a looser stop is risk-increasing and needs the full Risk chain and authority;
  - settings writes carry a SETTING envelope, with ISOLATED only and modes only toward the required ones while flat;
  - Recon and Guard adopt gps and gfl orders as OWN.
- **E13:**
  - start step S0 "vault state" becomes "safe-box state": READY, KEY_MISSING, UNRESTORED, HALT or LIVE_OFF. No signed read happens before READY;
  - OperatingFacts.withdrawal_permission_detected = the guard fact OR this plan's own poll (made through gate.read);
  - sbox's view differences are reported in recon.report and are rollback trigger S1.
- **E14:**
  - the gate refuses MARKET risk-increasing orders, so exec.entry.market_as_capped_ioc is fixed true on LIVE and PAPER, so that paper measures what live does;
  - the maximum-slippage cap stays in core;
  - every TWAP slice and IOC or FOK cap passes the guard (G12 price band);
  - the AMENDMENT 1 WebSocket-API secondary order path is NOT built in core; it is a later safe-box candidate that needs his approval;
  - connection failover is sbox's spare connection (P10 K7 and OP13 move into the gate).
- **E15 and E18:** unchanged and keyless. PaperVenue never reaches sbox.
- **E16:**
  - LiveGate condition (2) also needs GuardFacts.live_on;
  - the GO LIVE page of the portal becomes a link to the safe-box page;
  - STOP LIVE goes to sbox and to core from any peer;
  - with sbox down, emergency mode reports, relies on the exchange-side stops and on the supervisor restarting sbox.
- **E17:**
  - limits.set for the keys of P4 AMENDMENT 8 M1 is refused on core.sock with "edit on the safe-box page";
  - risk.resume for HUMAN-only trips leaves core.sock;
  - venue.start and the MV22 venue.key.* verbs leave core.sock (they are served by the safe-box page); venue.stop stays and also sends venue.stop to sbox;
  - SMTP sending moves to sbox (mail.send), and P17 notify/smtp.py is retargeted to trader_safebox/mail;
  - the peer matrix adds sbox.sock;
  - new read verb safebox.status;
  - "no plaintext-credential verb" (AMENDMENT 4) stays.
- **E19:**
  - kill tests add sbox: kill -9 before gate.write, during it, and after the send but before the reply;
  - live_writes_enabled is measured at the gate's egress spy;
  - new exit key categorical_gate_refusals = 0 in every campaign;
  - container checks C-SB1..C-SB10.
- **H3** adds the gate adversary: envelope mismatch, parameter smuggling, unicode and encoding tricks, oversize frames, peer spoofing, mail.send imitating a safe-box e-mail, timing.
- **H5** adds the gate mutations. **V** adds: "no signer and no vault in any core module; core sends no signed or non-GET request to an exchange host".
- **AMENDMENT 4 items moved into the safe box:** the MV9 and MV10 signers, the MV22 sealed intake and key generation, and the venue key permission check. vau_ minting stays in core but requires sbox's VENUE_ACCOUNT baseline.

**6. KEYS** (section 13; class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated by evidence"):
- exec.gate.write_timeout_ms 6000;
- exec.gate.read_timeout_ms 6000;
- exec.entry.market_as_capped_ioc is fixed true and no longer adjustable.
- guard.* values are NOT core configuration; they live in the safe box.

**7. LATENCY.**
- Laptop (2026-10-16, two independent measurements): Ed25519 sign about 30 us p50; RSA-2048 about 0.5 ms; HMAC about 2 us; a guard-like check 12-30 us.
- On the router (×5-6.3) the gate adds at most 1.5 ms p99 per Ed25519 or HMAC write including the socket hop. Bybit's RSA costs about 3-5 ms wherever it is signed. Both are measured in SI5 and SI10.
- The brain AMENDMENT 4 target "below 1 ms at p99" applies to core-side local work (lookup, trigger, RiskGate). The gate is part of the P10 K6 (b) router budget of 25 ms frame-to-bytes.

**8. MUST NOT.**
- Never add a verb that returns secret material, a signature or signed bytes.
- Never let core build signed URLs, queries or bodies.
- Never import trader* in trader_safebox.
- Never build a WebSocket order path in core.
- Never add a safe-box dependency without his approval.

**9. UNCHANGED.**
- AMENDMENTS 1-4, except where sections 4 and 5 above move GO LIVE, limits.set, the key verbs, SMTP and the WebSocket API path.
- Idempotency, protection first, the exchange as the source of truth, and no dead-man switch.

### 6.C OTHER HAND-OFFS (short texts for the lead to append to the owning plans)

- **LX AMENDMENT 6 (2026-10-16, SAFE BOX).**
  - L6 builds the vault as trader_safebox/vault (SI3) with the temporary grant TMP-SB-L6.
  - L8: core gets no fd 3 after SI9.
  - L9:
    - ROLE=sbox and ROLE=workshop;
    - uids 1007 sictl, 1010 sbox, 1011 sbgk, 1012 sbweb, 1201-1206 coders, 1210 bench, 1211 mirror, 1212-1213 shadow, 1221-1226 testrun;
    - the vault key moves to the trader-sbox env;
    - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*;
    - the wrappers run in trader-sbox.
  - L10: trader-release gains si-install, activate --canary, promote, rollback, repo-receive and repo-export; services start from the resolved release path (H-SI-02); prune keeps 10 plus LKG.
  - C1-C2 are re-pointed to C-SB1..C-SB3.
  - Kit: the sbox and workshop blocks, the WireGuard line to 172.31.2.2 tcp/844, and the relay policy route for 172.31.2.2.
- **MV ADDENDUM (2026-10-16, SAFE BOX).**
  - The MV5 signer implementations live in trader_safebox/sign; MV9 and MV10 keep their key-type decisions.
  - MV17 and MV18 build WriteRequests; their tables are planning SUBSETS of the safe-box allow-list.
  - MV19 private streams go through the sbox relay.
  - MV22 sealed intake and the connect wizard are served by the safe-box page (T-MV-03 closed).
  - MV29 drills go through the gate.
  - The split-egress addendum becomes "the sbox address through the relay".
  - MV17 must not use batch endpoints.
- **Brain AMENDMENT 6 (2026-10-16, SAFE BOX and SI).**
  - B6 runners send attest frames (4.7) to /run/trader-attest/attest.sock for FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT and CODE_REVIEW results.
  - B2: the FINAL and arming schemas embed the frozen AuthorityStatement v1 sub-object.
  - B8: the charter core block is stored in sbox (charter.get) and placed first; prompts.py composes the core rules plus the validated additions; registration happens when the decision is journaled.
  - New call kinds ENGINEERING and CODE_REVIEW, both in lockdown with no tools.
  - B7: CODING and REVIEW budget lanes below decisions.
  - B11: the sign-in flows also serve the workshop coder accounts.
  - B10: egress also blocks the Kraken hosts.
- **P10 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - OP13 SpareWriteConnection lives in the gate.
  - K6 (b) includes the gate; K6 (a) is unchanged.
  - The trigger and fast paths are CORE class.
  - Missed-opportunity reasons gain GATE_REFUSED and GUARD_BLOCKED.
- **P12 AMENDMENT 2 (2026-10-16).** The shadow engine (BT-20 = LE9) also serves the SI shadow twins (SI21). BACKTEST and SIMULATION use the pinned CeilingView fixture.
- **P17 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - FN4: the GO LIVE page, the ceilings and settings Save, resumes and START move to the safe-box page; the portal keeps the displays and the links.
  - FN12: the sender moves into sbox; core uses mail.send.
  - FN13: the Updates page becomes النسخ المنشورة within "التطوير الذاتي".
  - FN16: the key gate facts come from sbox.
  - FN17: the CA private key lives in sbox.
  - FN18 covers uids 1007, 1010-1012 and 1201-1226.
  - FN19 and C9 are amended by readme :173: the SI package path is automatic outside the safe box.
  - FN31: G0 "safe box READY"; the stage from the sbgk token; the G8 refinement for SI releases; the si peer.
  - FN32: .tbk1 is encrypted to sbox's X25519 public key.
  - FN33: watch.rsc checks sbox /healthz, so an sbox outage still produces a RouterOS e-mail.
  - FN34: the wizard steps "pair your phone with the safe box" and "trust the sbgk and bench keys".
  - FN35 runs together with SI28.
  - New portal page "التطوير الذاتي".
- **LEARNING AMENDMENT (2026-10-16, SI).**
  - N8 becomes "code changes only through the self-improvement pipeline; automatically outside the safe box".
  - The governance code (LE10 ChangeGate, ProbationMonitor, RollbackGuard, PromotionDesk) is CORE class.
  - The DSR worked example (SR0 0.1132, DSR 0.9004) and the PBO all-noise ≈ 0.5 goldens become frozen invariants in tests/invariants.
  - Every record carries release_id.
  - L12 strategy plugins arrive as LIGHT releases and trade only after the learning gates.
  - Working limits stay at or below the guard steps.
- **KR hand-off.** The Kraken write table, signer, private WebSocket relay and permission read (Withdrawal API "No Access") are safe-box modules. Their tasks follow kr-design's numbering and land in SI2, SI4, SI5 and SI6 as data rows.
- **H-SI-02 to H-SI-08** (named in the tasks above):
  - per-service resolved release paths;
  - the linux_gate per-test durations;
  - the P4 R9 m_release-free canary (the guard enforces it);
  - the P5 CIJ hook (SI21);
  - the P17 FN31 si peer and G8 refinement;
  - H3 recording durations and RSS;
  - the 600 s nested Hypothesis timeout re-budgeted from a measured factor.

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
