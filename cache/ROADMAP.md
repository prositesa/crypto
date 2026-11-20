# ROADMAP TO GO LIVE

Roadmap editor, 2026-10-15 (about 23:30 local). Read-only run: this file is the only write outside scratch. No product file, git state, gate slot, router or package was touched.

Sources read: `.cache/linux-design/PLAN.md` (LX, AMENDMENTS 1-4), `.cache/p4-design/PLAN.md` (P4, AMENDMENTS 1-4), `.cache/brain-design/PLAN.md` (BR, AMENDMENTS 1-4 and addenda), `.cache/p5-design/PLAN.md` (P5, AMENDMENTS 1-3), `.cache/learning-design/PLAN.md` (LE, with its amendment), `.cache/p10-design/PLAN.md` (OP, section 6.0 and AMENDMENT 1), `.cache/p12-design/PLAN.md` (BT, AMENDMENT 1), `docs/spec/readme-answers.md` rows of 2026-10-15 (lines 106-167), `docs/spec/master-prompt.md` M§84, and the gate run folders under `.cache/linux-gate/` and `C:/Users/NSDAA/CRYPTO-brain/.cache/linux-gate/`.

`.cache/p17-design/PLAN.md` does NOT exist yet (the folder holds only `requirements/mockup-text.txt`, written 23:01). Phases 17-20 are therefore one block, "design in progress", with a guessed size that must be replaced when that plan lands.

---------------------------------------------------------------------------------------------------

## ملخص الحالة الحالي — 2026-10-24

هذا التحديث يقرأ أحدث HANDOFF والأدلة المحفوظة، ولا يعيد فتح الأعمال المقبولة.

- المراحل1-3 منجزة حسب الخطة؛ العمل الجاري محرك المخاطر (المرحلة4) وتوسعات المنصات بالتوازي.
- R8 وR9 وR10 اجتازت بواباتها المسجلة. لا تعاد من الصفر؛ تبقى فحوص التكامل المطلوبة عند تغير المستهلك.
- R11: آخر بوابة شاملة RED محفوظة؛ إصلاحات الربط العامة نجحت في47 حالة Linux مركزة.
  R12: اكتمل الفحص المركّز باتحاد299حالة متميزة، مع إعادة المتأثر فقط. تبقى بيانات الإنتاج
  الثلاث المفقودة وفحص المستخدم الفعلي وهدف الوزن دون40 مفتوحة؛ المقاس السابق178.
- KR1: الحسابات وفحص خلط الوحدات وحملتا التحويرات محفوظة ومكتملة في نطاقها. أصلحت
  حالتا تغطية المدخلات ومرجع خاصية Kraken؛ لا يعاد بناؤها. بوابته القديمة RED محفوظة.
- MV8: التنفيذ في PR6؛ اتحاد139حالة OKX متميزة وأدلة Linux1199 السابقة محفوظة بنطاقها.
  البوابة القديمة انتهت RED؛ أصلحت أسبابها المشتركة وأعيد استخدام رقعة الإعدادات نفسها.
- KR5: التنفيذ محفوظ في PR5؛174 حالة نجحت على Windows وLinux. البوابة وARM وشرط الأرشيف
  الأصلي46960رسالة غير متاحة ما زالت ديونًا، فلا يُسجل اكتمال المهمة.
- H1/H2: استعيد العمل المحفوظ في PR8،755حالة Windows متميزة و1007حالة Linux ناجحة؛
  لا يعاد التنفيذ أو الحملات. كُشف خلل تكامل جديد لميزانية Kraken غير الموثقة وأُصلح
  برفض صريح؛3إخفاقات سببية قبل الإصلاح ثم7نجاحات Windows و7Linux، ومراجعة مستقلة مغلقة.
- PR9 يجمع PR4/5/6/7/8 بدمجات عادية تحفظ تاريخها، على المصدر المصحح180f343 وبصمات1255ملفًا.
  نجحت11حالة Linux للتداخل المالي، وخاصية P5 المعدلة في10000حالة بلا إخفاق؛ نتائج السجل
  أعيدت قراءتها دون تشغيل الاختبار ثانية. أُغلقت75حالة اختلاف في بصمات التقرير بعد
  تصحيح عدّ الصفقات17إلى3 مع مرجع عددي مستقل، وبقيت316ملف إنتاج دون تغيير.
  نجحت75حالة Linux المتأثرة ثم ARM الحالي926حالة؛ البوابة الشاملة انتهت RED في126حالة جديدة متميزة.
  أُغلقت أسبابها الأربعة على0431127:234نجاحًا Linux بلا فشل أو تخطٍّ، وكل126إخفاقًا سابقًا مغطاة مرة.
  استُعيد القاموس مع كل الإضافات وحُفظ السجل القديم؛ البوابة الحمراء الأصلية تبقى محفوظة.
  أُغلق تحقق أداةH4 المحدد ثم اعتمد302كشفًا سببيًا مختلفًا في نطاقها؛الباقي وبوابةH4 مفتوحة.
  نتائج المصدر السابق1f الحمراء وإيقاف بوابته محفوظة؛ لا يُسجل لها قبول.
  انتهى thorough الأصلي64نجاحًا دون إعادة:33خاصية بلغت10000حالة، وثلاث استنفدت نطاقاتها
  عند100/61/120. أُغلق نقص نطاق الثلاث لاحقًا في PR11 بنتائج10000لكل خاصية، دون إعفاء أو تضخيم للعدد.
- PR10 يضيف أساس KR6 الجديد: تصنيف الأخطاء وحاكم الطلبات العامة،117حالة متميزة ناجحة
  على Windows وLinux، ومراجعتان مغلقتان وتحوير سببي مقتول. العينات الخمس مطابقة في Git؛
  بقية KR6 وربطه بالتشغيل والإعدادات واعتماده الكامل مفتوحة، فلا يعاد بناؤه من الصفر.
- PR11 أغلق نقص نطاق الخصائص الثلاث:10000نجاح لكل واحدة على Linux بلا إخفاق أو حالات غير صالحة؛
  الفحوص الـ33 السابقة وP5 محفوظة دون إعادة. قبول V على الشجرة النهائية يظل شرطًا مستقلًا.
- PR12 استكمل H3 المحفوظ:177نجاحًا على Linux، وإصلاح الجلسة مثبت بحدود عددية مستقلة؛
  أُغلقت المراجعتان والتحويرات السبعة السببية، مع حفظ الناجي السابق قبل تقوية اختباره.
- جُمعت PR11/12 في PR9 دون تغيير بصماتها.اعتمدH4 عدد302تحويرًا مختلفًا:20جديدة،
  و56R10و130R9و94من القوائم الأخرى وحالتانR11.كُلها بأدلة فعلية واستعادة دقيقة؛
  كل عملياتها انتهت.تبقى قوائمR0-R8وR11غير المنفذة والديون وبوابةH4والقبول النهائي.
  لا تُعاد الحملات المغلقة ولا يُحتسب تكرار التقارير أو البصمات إنجازًا إضافيًا.
- PR4..12 غير مدمجة؛ دمج main للمستخدم، واعتماد المرحلة4 الكامل ما زال مفتوحًا.
  NEXT الدقيق وعمليات الفحص الحالية في HANDOFF؛ تقرأ نتائجها قبل إطلاق أي عملية جديدة.

الملخص التالي وإحصاءات القسم1 وتقديراته تعود إلى2026-10-15، وهي تاريخية. R2 RUNNING و5% والمواعيد
والطابور الواحد المذكورة هناك لا تصف الحالة الحالية، ولا تصلح لقياسها أو لإعادة مهام منجزة.
لا نسبة إنجاز أو موعد بديل بلا تدقيق كامل. تعديلات FV اللاحقة وجداول الاعتماد تظل نافذة.

## ملخص للمستخدم — تاريخي 2026-10-15

1. **وين صرنا:** المراحل 1-3 خلصت ومحمية، ونقل البرنامج إلى لينكس (الجزء A) خلص ومحفوظ. المرحلة 4 (محرك المخاطر): خلصت R0 وR1، وR2 شغالة الآن. العقول: B0 وB1 خلصت في النسخة المنفصلة، وB2 شغالة.
2. التصاميم جاهزة حتى المرحلة 16. تصميم المراحل 17-20 (اللوحة الكاملة، الأمان، التعافي) يُكتب الآن.
3. **المتبقي:** 160 مهمة معروفة، وتقديراً 25-45 مهمة للمراحل 17-20. يعني أنجزنا نحو 5% فقط من مهام التنفيذ.
4. **ليش التوازي محدود:** أغلب المهام تعدّل نفس الملفات الحساسة، وفحص لينكس ينسخ المشروع كله، واللابتوب يتحمل فحصاً واحداً مريحاً في المرة. لذلك 148 مهمة تمشي في طابور واحد.
5. **اللي يمشي بالتوازي الآن:** العقول B3-B5 في النسخة المنفصلة، ثم الحسابات الصافية للمرحلتين 10-11، ثم LE1 وLE2 وBT1 وBT2 وBT7. المجموع 12 مهمة ملفاتها جديدة فقط.
6. وبلا فحص: تصميم 17-20، وتجهيز بيانات الاختبار وجداوله، والتحقق من صفحات Binance غير المؤكدة. وتحميل أرشيف Binance شغال على الراوتر.
7. **المسار الحرج:** المرحلة 4، ثم نقل لينكس B وC والتركيب على الراوتر، ثم العقول (العقل المبكر يحلل للقراءة فقط)، ثم المرحلة 5، ثم الورقي والتعلم، ثم 10-11، ثم 12-13، ثم 14-16، ثم 17-19، ثم GO LIVE.
8. **طوله:** 151 خطوة في الطابور الرئيسي، زائد 24-44 للمراحل 17-19، يعني نحو 175-195 خطوة.
9. **الوقت:** من 175 إلى 320 ساعة تشغيل. بالتقويم: الأقل نحو 12 يوماً (حول 27 أكتوبر)، والأكثر نحو 30 يوماً (حول 14 نوفمبر).
10. **بصراحة:** حدود الاستخدام للجلسة توقف كل شيء مؤقتاً. لو كانت ساعات العمل الفعلية 8 في اليوم فقط، يصير الموعد آخر نوفمبر.
11. **محطات تشوفها بعينك:** بوابة البرنامج على الراوتر بعد نحو 2-5 أيام. العقل المبكر يحلل السوق بعد نحو 3-8 أيام. حسابك الحقيقي في البوابة بعد المرحلة 5.
12. **أشياء سوّها الآن توفّر وقت لاحقاً:** فحص P0 على الراوتر (10 دقائق)، وقياس سرعة الراوتر M0 (30 دقيقة)، وطلب IP ثابت من مزود الإنترنت.
13. **قبل GO LIVE لازم منك:**
    - UPS للراوتر.
    - إعادة إنشاء نظير WireGuard للجوال.
    - صلاحيات المفتاح حسب المنتجات اللي تشغّلها (تعديل FV 2026-10-23): السحب مقفل دائماً؛ Vanilla Options يبقى كما قررت ("خلها، يمكن نتطور")، والتفاصيل في قسم 0 وفي .cache/fv-design/PLAN.md القسم 15.
    - IP ثابت أو تجديد المفتاح كل نحو 90 يوماً.
    - بريد مرسل خاص بالبرنامج مع كلمة مرور تطبيق.
    - اتفاقية TradFi إن أردتها.
    - تمويل محفظة العقود.
    - ثم ضغطة واحدة على GO LIVE.

---------------------------------------------------------------------------------------------------

## 0. AMENDMENT FV (2026-10-23): every product on all four exchanges

The user formally amended the plan on 2026-10-23 (readme-answers sections "2026-10-23 — Every
product on Binance, Bybit, OKX and Kraken" and "FV plan accepted with the recommended defaults"):
Binance, Bybit, OKX and Kraken are built completely with every trading product; the bot trades
FUTURES ONLY by default; every other product stays OFF until he switches it on per exchange on the
safe-box page. Plan: .cache/fv-design/PLAN.md (LA-FV1..4, FV0..FV32, drills FV29-*, campaigns
FV30-*, hardening HX-FV1..7, verifier rows FV-V-*; slot table in its section 10). Placement:
- can start now (no gate or gate queued behind R11): LA-FV1 hand-offs and amendment texts,
  LA-FV3 keyless fixtures, FV2 L0 cash/margin kernels, FV3 L0 option/structure kernels;
- FV0 and FV1 after P4-V and before P5-E0/P5-E1 (about two gate slots);
- FV4..FV32 interleave with P5, MV and KR as their section-11 dependencies say;
- GO LIVE: Q-FV-29 default A (his rule: everything built before GO LIVE, OFF products need no
  drills first; ESTIMATE +1 to 3 weeks); alternative B (futures first) only if he chooses it.

### 0.1 FV task rows (LA-FV2; rows added 2026-10-23 by Kimi Code from .cache/fv-design/PLAN.md sections 9-12)

Gate labels (FV plan section 6.2): (a) `linux_gate.py gate --label FV<n>` (tools + both pytest
legs, ledger-exact); (b) `linux_gate.py arm64 --label FV<n>`; (c) `linux_gate.py container
--label FV<n>`. Mutations one at a time from `.cache/fv-impl/FV<n>/`; the named test must go
RED, tree restored, gate GREEN; verifiers re-run every list twice. Waves (section 10.1): 0 =
now (no main-tree slot, gates queue behind the R11 acceptance gate); 1 = after P4-V, before
P5-E0/E1; 2 = new files in the SAME checkout; 3 = main tree by product group FUT -> SPOT ->
MRG -> OPT -> OTH, each group closing with its drill, campaign, adversary, verifier rows and
the licence release he approves. Q-FV-29 = A: waves 1-3 all land before GO LIVE; the drills of
OFF products do not block GO LIVE. Totals added to the GO LIVE queue: 4 lead/router rows, 30
build tasks (FV0-FV32, no FV29/30), 5 drills, 5 campaigns, 7 hardening, 4 verifier rows.

| ID | What | Size | Gates | Wave | Lane | Needs | State |
|---|---|---|---|---|---|---|---|
| LA-FV1 | FV amendment texts into 8 plans + hand-offs H-FV1, H-FV3..9 + ROADMAP step-3 correction | - | - | 0 | cache appends | none | DONE 2026-10-23 |
| LA-FV2 | FV rows into readme-answers, RULES-PRECEDENCE, HANDOFF, ROADMAP | - | - | 0 | docs/cache | plan accepted | DONE 2026-10-23 (this row set closes the HANDOFF/ROADMAP part) |
| LA-FV3 | keyless fixtures (.cache/fv-fixtures, 22 files, 4 venues) | - | - | 0 | cache | none | DONE 2026-10-23 |
| LA-FV4 = RC-FV1 | router recorder: option chains 1/min, spot tops 1 Hz, borrow rates hourly, event/spread tops | - | deploy | blocked | router via sync deploy | RC-KR2..4 claim released | BLOCKED (recorder claim active; router SSH unreachable) |
| FV0 | scanner hole fix (FUNDS_MOVEMENT += transfer/borrow/repay/loan), product confinement pins, scope_fv.py, empty FV grant table | S | a | 1 | main | P4-V | open |
| FV1 | product vocabulary: 14 ContractFamilies, FV venue segments (fail-closed), products.py (OFFERED, DEFAULT_SWITCH, ReadinessItem, LICENSED_AT_SEAM), allowed_families futures tuple, CeilingView switch seam, GuardCode/RISK codes | M | a | 1 | main | FV0, KR0, KR1, P4-V | open (KR0 done 2026-10-23; KR1 pending) |
| FV2 | L0 cash/margin kernels (risk_cash.py: spot W/stress, interest_bound, margin liq prices, buffer law, debt headroom, OKX ML*) | M | a | 0 | new file | none | impl+reviews+fix DONE in Claude 85437152's session worktree; canonical-tree integration + gate pending (queued behind R11) |
| FV3 | L0 option/structure kernels (risk_options.py: Structure, payoff, max_loss, admissible, legging_reserve, greek grid, delta_equivalent, fee_reserve) | M | a | 0 | new file | none | same state as FV2 (test file named test_fv_options.py, plan said test_risk_options.py) |
| FV4 | product switch live: single writer verb, sbweb matrix page, G3 switch+readiness, sbox readiness publisher, drill admission, Arabic e-mails | M | a,c | 3 FUT | main sbox | FV1, SI7, SI8 | open |
| FV5 | key permissions per product: preflight stances, per-product judges (OKX Transfer/Loan/Earn FAIL), sbox G2 per product, key.check/connect texts | M | a,b | 3 FUT | main core+sbox | FV1, MV2, KR3, SI6 | open |
| FV6 | new futures kinds in Risk Engine: dated/inverse/USDC/X-Perp classification + risk rows, TradFi/pre-market rows, LIMIT_FAMILIES widening | M | a | 3 FUT | main | P4 exit, MV14, KR12, FV1 | open |
| FV7 | read adapters for new futures kinds (Bybit LinearFutures/USDC/inverse, OKX SWAP-inverse/FUTURES, Kraken FF_) + fixtures | L | a,b | 2 | new package files | FV0, FV1, MV7, MV8, KR6 | open |
| FV8 | trade faces + sbox allow-list rows (licensed: false) + futures-kind recon + futures-only product choice | L | a,b | 3 FUT | main arm64 | FV4, FV5, FV6, FV7, MV17, MV18, KR16, SI6 | open |
| FV9 | spot + margin in Risk Engine (lots, liabilities, debt cap incl. pending borrows, MarginModel rows, narrowed collateral rule) | L | a | 3 SPOT/MRG | main | FV2, FV6 | open |
| FV10 | options + structures in Risk Engine (StructureIntent, W = L* + fees, grid stress, premium/vega caps) | L | a | 3 OPT | main | FV3, FV9 | open |
| FV11 | SAFE BOX fence per product (Effect texts, G3 family resolution, slot scope, A_v terms, allow-list rows, private-stream relays, egress rows, L0 mirror, G-P7/G-P8) | L | a,b | 3 | main sbox | SI6, SI7, FV9, FV10 | open |
| FV12 | market data hubs: spot books, option chains/IV/Greeks, borrow rates (bounded watch sets, ages carried) | L | a,b | 3 | main arm64, perf | MV12, KR9, FV13-FV16 public parts | open |
| FV13 | Binance read adapters: spot, margin, options (EAPI), stocks, convert reads + private-stream parse | L | a,b | 2 | new files | FV0, FV1, Phase 2 Binance adapters | open |
| FV14 | Bybit read adapters: spot, option, spread instruments, SUB slot signed reads (settles U-FV-9) | M | a,b | 2 | new files | FV0, FV1, MV7, MV9 | open |
| FV15 | OKX read adapters: SPOT, MARGIN, OPTION, EVENTS, sprd + signed tier/rate reads | L | a,b | 2 | new files | FV0, FV1, MV8, MV10 | open |
| FV16 | Kraken read adapters + SPOT_API slot: api.kraken.com reads, HMAC-SHA512 spot signer, ws-auth private stream, Kraken egress rows (only owner), SUB options reads | L | a,b | 2 | new files (signer main/sbox) | FV0, FV1, KR6, KR7, SI4 | open |
| FV17 | fakes per product (4 venues, all products, private streams with gaps, wire_facts rows) | L | a | 2 | tests only | MV11, MV16, KR8, KR14, FV13-FV16 | open |
| FV18 | Binance trade faces: trade_spot.py, trade_margin.py (AUTO_BORROW_REPAY), trade_options.py + FV_WRITE_HOMES rows | L | a,b | 3 SPOT/MRG/OPT | main arm64 | P5-E8, FV4, FV11, FV13, FV17 | open |
| FV19 | Bybit trade faces: spot (MAIN), options (SUB only), spot margin (SUB, refused), spread | M | a,b | 3 SPOT/OPT/OTH | main arm64 | MV17, FV11, FV14, FV17, FV31 | open |
| FV20 | OKX trade faces: spot (tdMode cash), isolated margin, options, events, Nitro spreads | L | a,b | 3 SPOT/MRG/OPT/OTH | main arm64 | MV18, FV11, FV15, FV17 | open |
| FV21 | Kraken trade faces: spot/xStocks (SPOT_API), options RFQ requester (SUB only), spot margin built+refused | M | a,b | 3 SPOT/OPT | main arm64 | KR16, FV11, FV16, FV17, FV31 | open |
| FV22 | reconciliation + product ledgers (FIFO lots, FOREIGN holdings, liabilities/hourly interest, option exercise/settlement, bot_capital ledger); one part per product group | L | a,b | 3 per group | main | P5-E13 + group's FV18-FV21 parts | open |
| FV23 | PaperVenue/SimExchange/LabVenue per product (7 fill models, virtual pool per product wallet) | M | a | 3 SPOT | main | P5-E15, MV20, KR18, FV22 spot parts | open |
| FV24 | brains: DecisionV2 (append-only), evidence-pack product sections, product-aware tools, charter bump | L | a,b | 3 OPT | main | BR-B8, MV/KR brain amendments, FV1, FV12 | open |
| FV25 | routing over (venue, product) + contract_choice.py (expiry/strike rules; full cost rule replaces FV8's futures-only choice) | M | a,b | 3 SPOT/OPT | main arm64, perf | MV25, KR21, FV9, FV10, FV24 | open |
| FV26 | lab + learning per product (spot archive imports, recorded chain loaders, cost/fill models, BT-16 product_scope) | L | a,b | 3 | main | P12 BT gates, MV27, KR22, FV23, RC-FV1 history | open |
| FV27 | portal per product: switch-matrix wiring (link to sbweb), positions/orders per product, manual Trade page per product [SIMPLIFIED by RULES-REVIEW-20261120 #44: first version Limit, Market, Stop, TP/SL and Close; the options structure builder and the other order options come later; the symbol lock stays], close-all-on-this-product | L | a,c | 3 SPOT/OPT/OTH | main | MV28, KR23, SI8, FV4 + group's FV22 part | open |
| FV28 | other products: Binance Stocks (refused while flag false), Convert on 3 venues (stable-to-stable only) | M | a,b | 3 OTH | main | FV18-FV20, FV11 | open |
| FV31 | account slots: SUB + SPOT_API intake/vault/check-before-save/renewal/identity baseline (per-slot least-privilege judges) | M | a,b | 2 | main core+sbox | FV5, SI4, MV22, KR19 | open |
| FV32 | option legging coordinator (structure_coordinator.py: long-first legging, partial-fill caps, 30 s timeout, reserve = max over legging states) + non-futures TWO_LEG legs | M | a,b | 3 OPT | main arm64 | FV10, FV11, option parts of FV18-FV21, MV15, MV23 | open |
| FV29-FUT | drill D-FUT per new futures segment: entry LIMIT, VALID_STOP placed/read back, tighten, close | M | a,b,c | 3 FUT | main container | FV4, FV5, FV8, MV29, KR24 | open |
| FV29-SPOT | drill D-SPOT: buy minimum, spot stop placed/read back (settles VALID_STOP_SPOT), sell exactly the lot, fee-in-base booked | M | a,b,c | 3 SPOT | main container | FV22 spot parts, FV23, FV25, FV27 | open |
| FV29-MRG | drill D-MRG: isolated pair entry with borrow, interest after 1 h, exit with auto-repay, zero residual debt | M | a,b,c | 3 MRG | main container | FV29-SPOT, FV22 margin parts | open |
| FV29-OPT | drills D-OPT1 (long single, Greeks/mark read, close) + D-OPT2 (debit vertical legged by FV32; one settlement price per expiry) | M | a,b,c | 3 OPT | main container | FV22 option parts, FV25, FV27, FV31, FV32 | open |
| FV29-OTH | drill D-OTH: one event share, one stable-to-stable convert, a spread combo if both legs ON | M | a,b,c | 3 OTH | main container | FV28, FV22 other parts | open |
| FV30-FUT/-SPOT/-MRG/-OPT/-OTH | product campaigns: real-kill tests, restart recovery of lots/liabilities/structures, lost-switch-record case, every group mutation re-run twice | M each | a,b,c | 3 per group | main container | its FV29-<group> | open |
| HX-FV1 | futures-kind adversary: settlement inside a hold; XPERP funding; USD depeg; inverse pool drawing on foreign/lot coin; TradFi/gold declared crypto; READY before licence; dated entry at T-172,799 s by every path | - | - | 3 FUT | main | after FV30-FUT | open |
| HX-FV2 | spot adversary: selling his coins (foreign lots, deposits mid-trade, fee in base, BNB fees, partials); last-price stop gaps; unified-account collateral double use; exits trapped under OFF/HALT; uncovered spot under-counted in A_v | - | - | 3 SPOT | main | after FV30-SPOT | open |
| HX-FV3 | margin adversary: borrow left after cancel; interest past H; stacked resting borrows past debt cap; borrow-inventory failure mid-entry; standalone borrow by any route; cross-scope via mis-keyed request; liquidation at ML* (OKX conversion) | - | - | 3 MRG | main | after FV30-MRG | open |
| HX-FV4 | options adversary: naked shorts by legging tricks; calendars as verticals; stale Greeks; daily expiries; coin-settled; per-leg settlement prices; futures/loans through a SUB key; SUB liability growth; Kraken options reaching MAIN | - | - | 3 OPT | main | after FV30-OPT | open |
| HX-FV5 | others adversary: event "hit"/disputed markets; spread clearing rejection; stable-to-coin convert; brain-free convert; convert draining a margin pool; stocks without stops | - | - | 3 OTH | main | after FV30-OTH | open |
| HX-FV6 | switch + permission adversary: every process/socket trying to write the switch or a readiness item; unacknowledged newly-seen permission; missing permission for ON product; flips during in-flight order; lost/corrupt record; GO LIVE/restart/slot-connect/key-change not altering it | - | - | 3 | main | after FV4, FV5, FV31; BEFORE the first licence release | open |
| HX-FV7 | mutation round per group: every FV mutation of the group + meta-mutations, twice, then the fix round | - | - | 3 per group | main | with its group's HX round | open |
| FV-V-BN/-BY/-OK/-KR | verifier: one phase_gate row per product group per venue (4 venues x 5 groups); a segment becomes BUILT (then READY) only after its group's verifier row AND the safe-box licence release he approves; under Q-FV-29 = A every group's verifier rows land before GO LIVE | - | - | 3 per group | main | its group's HX round | open |

## 1. WHERE WE ARE NOW (2026-10-15, 23:30)

| Item | State | Evidence |
|---|---|---|
| Phases 1-3 (skeleton, exchange reads, market data, hardened) | done, committed | git log d343cfd, 8ee887c |
| Router image 0.1.2, NVMe only (D4 withdrawn) | done | git log f3d76a2, 6ef8fe1; LX AMENDMENT 3 |
| Linux port chunk A (L1-L5) | done, committed | git log 6ef8fe1; `.cache/linux-gate/L1..L5` |
| D4 store change (USB refused again) | done, uncommitted | git status (store, test_volume) |
| P4 R0, R1 | done, uncommitted | `.cache/linux-gate/P4-R0/run-0002`, `P4-R1/run-0002`; git status shows `src/trader_domain/risk_*.py` |
| P4 R2 | RUNNING (main tree) | `.cache/p4-impl/R2/` |
| Brain B0, B1 | done in the worktree `C:/Users/NSDAA/CRYPTO-brain` | `BR-B0/run-0001`, `BR-B1/run-0001` there |
| Brain B2 | RUNNING (worktree) | orchestrator note |
| Brain O2 captures for B5 | done | orchestrator note; `.cache/brain-design/captures/` |
| Recorder fix (P10 P0-2, P12 Q1) | done on the router | readme row "Phase 12-13 plan and its defaults" |
| Archive Stage 1 download | started on the router; Stage 2 follows; nightly sync | readme row "Archive downloads approved" |
| WireGuard phone peer | working, but its keys were pasted in chat: re-create before GO LIVE | readme row "WireGuard for the phone"; P5 U6 |
| Designs | P4, LX, BR, P5, LE, P10-11, P12-13 done; Phases 17-20 being written | `.cache/*-design/PLAN.md`; `.cache/p17-design/` |

Count: about 10 implementation tasks are done since the designs (L1-L5, the D4 fix, R0, R1, B0, B1). 160 known tasks remain, plus an estimated 24-44 for Phases 17-20. So about 5% of the implementation is behind us.

Measured pace (the base of every estimate below):
- A full gate runs three containers (tools, leg A, leg B) and takes about one pytest leg. The legs measured 615-635 s at L1, 850 s at P4-R0, 840 s and then 915-926 s at P4-R1 (the second run overlapped the brain B1 mutation runs, about 9% slower). The brain B1 gate in the worktree measured 786-823 s.
- One task takes about 45-60 minutes including its gate runs:
  - P4-R1: 22:04 to 23:03, two full gate runs plus 16 mutation runs;
  - brain B1: about 22:23 to 23:16;
  - port chunk A: about one hour per task, plus a 3.5 h fix round after L5.
- The legs grow as tests are added. The learning plan expects about 1,050-1,150 s per leg after P4, P5, the brain and learning (LE section 14), and more after Phases 10-13.

---------------------------------------------------------------------------------------------------

## 2. EVERY REMAINING TASK, IN ONE ORDERED LIST

How to read it:
- **Lane "main tree":** edits hot files (scope.py, test_tripwires.py, contracts.py, pyproject.toml, keys.py, registry.py, the Store, the service). These run one at a time in `C:/Users/NSDAA/CRYPTO`.
- **Lane "worktree (new files only)":** runs in a separate worktree and is merged by the lead at the MERGE step named.
- **Lane "acceptance only":** no code.
- The no-gate scratch and user items are listed separately in the S0 table, because they use no gate slot.
- **Sizes** are the plans' own. `M*` means the plan states no size and M is assumed. MERGE is a lead step (merge plus one gate run).
- **"Needs"** comes from each task's Needs or slot line, or from the plan's sequential order when it gives no other. Within a phase the tasks are sequential unless the plan says otherwise.
- **Order:** this is the recommended execution order. Interleaved consumers (for example BT-8 after P5-E4) sit where their needs are first met. Moving them later does not change the total.
- **Totals:**
  - 160 tasks: P4 18, LX 11, BR 22, LE 24, P10-11 28, P12-13 31, P5 26;
  - plus 3 MERGE steps and 1 acceptance step (164 rows);
  - 148 tasks plus the 3 merges (151 rows) are main tree, and 12 are worktree.

#### S0. Now, in parallel, without a gate slot (scratch, lead messages and user steps)

| ID | Plan | What | Lane | Time | Status / note |
|---|---|---|---|---|---|
| P17-DESIGN | P17 | Phases 17-20 design (FN tasks) | no-gate scratch | running | when it lands, replace the S12 guess |
| P10-P0-3 | OP | Send P10 sections 6.6 (trigger vocabulary) and 6.10 (ArmingV1, ReviewV1) to the brain lead (HB-01/HB-02) | lead message | minutes | URGENT: B2 is building the decision schema NOW; if missed, OP10 rebuilds it later |
| P12-P5a | BT | Hand-offs H-1 (ReservationLedger as L0 `risk_reservations.py`) and H-5 (`liquidity_input_admissible`, `authority_admissible`) to the P4 owner | lead message | minutes | must reach P4 before R9-R11 |
| P10-P0-4 | OP | HL-01: reserve TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine in LATER_PHASE_CLASSES in the next P4 hot-file edit | lead message | minutes | two words in a P4 edit |
| P12-P5b | BT | Hand-offs H-2, H-4, H-6 (P5), H-3 (P10, already met by the P10 plan), H-7 (learning), H-8, H-9, H-10 | lead message | minutes | before P5-E0 |
| P5-P1 | P5 | Re-read the official Binance pages for the P5 UNVERIFIED facts (COIN-M algo parameters, -4120 date, settlement prefix, delivery cancels, countdownCancelAll scope, TradFi agreement error, listenKey per account or key) into `.cache/p5-design/verify/` | no-gate scratch (web reading) | 2-4 h | |
| P5-P2 | P5 | Draft the FakeBinance wire_facts rows and the RC-FT / EX-T outcome tables into `.cache/p5-design/tables/` | no-gate scratch | 0.5 day | E6 copies them |
| P10-P0-5 | OP | FX-1 trims, the FX-3 pump-shape tables, Fraction oracles (trigger, ranker, liquidation), FX-4 crash-day klines (about 48 public GETs, at most 25 a minute) into `.cache/p10-design/fixtures/` | no-gate scratch | 0.5-1 day | public data only |
| P12-P3 | BT | Router benchmark kit for LE9/R-02 (bars per second per core, VenueCore cost, nice/SCHED_IDLE, memory) | no-gate scratch | 2-3 h | run later by the user |
| P12-P4 | BT | DSR, PBO, CPCV goldens and the SL-C1 parity fixture into `.cache/p12-design/fixtures/` | no-gate scratch | 0.5 day | |
| P12-P6 | BT | The card test rules as ExperimentSpec drafts (data only); the queue order is the CANON "Strategy Lab testing order" | no-gate scratch | 0.5-1 day | |
| BR-O1 | BR | P0 two-container socket-identity probe on the router (section 3.4) | user (router) | 10 min | needed before B10/B12 |
| BR-O3 | BR | Measurements on the router | user (router) | 20 min | PARTLY DONE: Claude 2.1.292 already ran on the router with the production flags (2.9-5.2 s per call, BR AMENDMENT 3), and the trial answers took 2-11 s, local model 340 s (BR AMENDMENT 1). Still open: VmHWM per call, the kernel version and the page size |
| P10-M0 | OP | Router benchmark plus a 10-minute public-stream soak (P10 lane P0-1) | user (router) | 30 min | needed before OP13; early is better |
| Done already | | P10 P0-2 / P12 P1 recorder fix; P12 P2 Stage 1 manifest and download (approved and started); BR O2 captures; BR O4 hand-off (folded into P5 AMENDMENT 1) | | | |

#### S1. Phase 4 on the main tree; brain Stage A and Lane E in worktrees

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 1 | P4-R2 | P4 | L0 decision vocabulary (+AMENDMENT 3 authority fields) | M | R1 (done) | main tree | RUNNING |
| 2 | BR-B2 | BR | Evidence pack and output schemas (SelfReview; should carry the P10 plan block and ArmingV1, HB-01/HB-02: confirm) | M | B1 (done) | worktree (new files only) | done: gate BR-B2 run-0001 GREEN, started 2026-10-15T21:07Z, 16,614 passed per leg (was CRYPTO-brain/.cache/linux-gate/BR-B2, now .cache/linux-gate/BR-B2/run-0001); BR-final run-0001 and run-0002 GREEN (2026-10-16) |
| 3 | P4-R3 | P4 | L0 inputs, ports, instrument filters both venues (+liquidity inputs) | M | R2 | main tree |  |
| 4 | BR-B3 | BR | Targets, labels, scoring, weights, calibration | L | B1 | worktree (new files only) |  |
| 5 | P4-R4 | P4 | Money and margin math | M | R3 | main tree |  |
| 6 | P4-R5 | P4 | Statistics (+2 crash days) | M/L | R4 | main tree |  |
| 7 | BR-B4 | BR | Pool, role routing, discussion state machine, records | M | B2, B3 | worktree (new files only) |  |
| 8 | P4-R6 | P4 | Sizing components (+m_event) | M | R5 | main tree |  |
| 9 | BR-B5 | BR | CLI output parsers, provider specs, Claude/Gemini fixture corpus | M | B1, O2 captures (done) | worktree (new files only) |  |
| 10 | P4-R7 | P4 | Book metrics and cap headroom | M | R6 | main tree |  |
| 11 | OPE-6 | P10 | Lane E: L0 part of OP6 (trigger vocabulary, armings, evaluator; no ParamSpec binding) | M | none (new files); B2 vocabulary handed over | worktree (new files only) |  |
| 11+1 | SI0 | SI | SAFE BOX guardrails, skeleton and wire types (gate a) | S | none; slot NOW, before P4-R8 (#12) and P5-E0 (#67) | main tree | done: commit f5e474cf (2026-10-18); gate SI0 run-0001 GREEN at 1651e230, 21,076 passed per leg; 10 of 10 mutations killed (.cache/p4-impl/SI0/mutation-results.json) |
| 11+2 | SI1 | SI | Guard kernel GR-1, pure, with an independent oracle (gates a, b; SI AMENDMENT FV seams) | M | SI0 (done); must land before SI6 | worktree-eligible (new files only), merged by the lead before SI5 |  |
| 11+3 | SI2 | SI | Allow-list and canonical request builders for four venues (gate a; SI AMENDMENT FV seams) | M | SI0 (done) | worktree-eligible, merged by the lead before SI5 |  |
| 11+4 | SI11 | SI | SI L0 vocabulary (gate a) | M | SI0 (done) | worktree-eligible, merged by the lead before SI12 |  |
| 12 | P4-R8 | P4 | Risk state and kill switch (+AMENDMENT 4 automatic resume, 30% total-loss stop) | M | R7 | main tree |  |
| 13 | OPE-7 | P10 | Lane E: L0 part of OP7 (scan features, BTC state, surges, regime v1, ranking) | M | none (new files) | worktree (new files only) |  |
| 14 | P4-R9 | P4 | decide(): sizing chain, caps, leverage, verifier (+liquidity caps, authority gate) | L | R8; P12 hand-offs H-1/H-5 received | main tree |  |
| 15 | OPE-15 | P10 | Lane E: L0 part of OP15 (position management, no P4 liquidation binding) | M | none (new files) | worktree (new files only) |  |
| 16 | P4-R10 | P4 | Gates, families, determinism, benchmark invariance | M | R9 | main tree |  |
| 17 | P4-R11 | P4 | Application layer trader.risk | M | R10 | main tree |  |
| 18 | P4-R12 | P4 | Runnable deliverable: ctl risk | M | R11 | main tree |  |
| 19 | P4-R13 | P4 | Phase 2 leverage cap from the limit set (D-14, taken) | S | R12 | main tree |  |
| 20 | P4-R14 | P4 | Phase exit (report, exit keys, thorough run) | S | R13 | main tree |  |
| 21 | P4-H1 | P4 | Hardening: limit bypass | M* | R14 | main tree |  |
| 22 | P4-H2 | P4 | Hardening: arithmetic | M* | R14 | main tree |  |
| 23 | P4-H3 | P4 | Hardening: data-quality gating | M* | R14 | main tree |  |
| 24 | P4-H4 | P4 | Hardening: mutation testing (about 100 lines) | M* | H1-H3 | main tree |  |
| 25 | P4-V | P4 | Phase 4 verifier; user runs ctl risk and approves the close; commit | V | H4 | main tree |  |

#### S2. Merge and groundwork (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 26 | MERGE-A | lead | Merge brain Stage A (B0-B5) into main; gate | MERGE | B2-B5 green; P4-V; P4 committed | main tree |  |
| 27 | LE-0 | LE | Authority and configuration groundwork (class S, adapt.*, promo.* H) | M | P4 R1, B0 (MERGE-A) | main tree |  |
| 28 | BT-0 | P12 | Guardrails before any Phase 12 code | M | P4 committed, MERGE-A | main tree |  |

#### S3. Linux port chunks B and C (main tree); second worktree batch beside it

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 29 | LE-1 | LE | L0 online statistics kernel | L | LE0 | worktree (new files only) |  |
| 30 | LE-2 | LE | L0 learning records and adaptation manifest | L | LE0, P4 R2 | worktree (new files only) |  |
| 31 | BT-1 | P12 | L0 lab vocabulary | M | canonical JSON (B1 or R2) | worktree (new files only) |  |
| 32 | BT-2 | P12 | Chunk codec and archive formats | M | BT1 | worktree (new files only) |  |
| 33 | BT-7 | P12 | Validation statistics kernel and splits | L | BT1, LE1 | worktree (new files only) |  |
| 34 | LX-L6 | LX | Encrypted file vault beside the old one | L | L5 (done), P4-V (agreed order) | main tree |  |
| =34 | SI3 | SI | The Linux vault in the safe box: LX-L6 (#34) retargeted to src/trader_safebox/vault/ with the temporary grant TMP-SB-L6 (gates a, b); the same task and gate slot as #34, not an extra one | L | slot #34 (LX-L6), after P4-V (#25) | main tree | parts built in .cache only, not adopted (HANDOFF board row "Linux SAFE BOX foundation") |
| 34+1 | SI4 | SI | Signers, key generation, sealed intake, approval and backup keys (gates a, b) | M | SI3; before the signing parts of MV9 and MV10 and before P5-E7 (#75) | main tree |  |
| 35 | LX-L7 | LX | Switch-over, Windows parts removed, ledger closes (gate strict) | M | L6 | main tree |  |
| 36 | LX-L8 | LX | Core service entry 24/7 (core.sock, read-only verbs) | L | L7 | main tree |  |
| 37 | LX-L9 | LX | Image 0.2.0: accounts, supervisor, key flow, wrappers, health | L | L8 (stub core ok) | main tree |  |
| 38 | LX-L10 | LX | Release channel: bundles, trader-release, deploy client | M | L9, L8 | main tree |  |
| 39 | LX-H1 | LX | Hardening: vault and key-flow security (25+ mutations) | M | L6-L10 | main tree |  |
| 40 | LX-H2 | LX | Hardening: scope tripwires keep their teeth | S | L10 | main tree |  |
| 41 | LX-H3 | LX | Hardening: Linux gate on x86_64 and arm64; router_selftest kit | M | H2 | main tree |  |
| 41+1 | SI10 | SI | Router baseline measurements (gate r); the sbox part is re-run after SI9 | S | any time after LX-H3 (#41) runs on the router | router, run by the lead (gate r) |  |
| 42 | LX-L11 | LX | Deployment into the router container (user: commit, R0-R4, vault key, market checks) | M | H3; user Q12 sign-out of trial CLIs before R4 | main tree |  |
| 43 | LX-L12 | LX | Early portal (health, live market, read-only Trade page; light style); user R5 firewall | L | L11 (code may start before the router step) | main tree |  |
| 44 | LX-V | LX | Port verifier | V | L12 | main tree |  |

#### S4. Brain Stage B: the EARLY BRAIN goes live read-only (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 45 | MERGE-B | lead | Merge worktree batch (LE1, LE2, BT1, BT2, BT7) into main; gate | MERGE | those green; LE0 | main tree |  |
| 46 | BR-B6 | BR | Runner in the brain container + Claude/Gemini provider modules | L | LX-V | main tree |  |
| 47 | BR-B7 | BR | Core side 1: link server, provider book, budgets, journal, admin verbs | L | B6, L8 | main tree |  |
| 48 | BR-B8 | BR | Core side 2: cycle, pack, prompts (charter), routing, scores, BrainProject | L | B7 | main tree |  |
| 48+1 | BR-AUTH | BR (si 6.C) | Brain AMENDMENT 6 (CA-19): DecisionV1 gains the required authority sub-object typed by the guard_wire mirror of AuthorityStatementV1; the B2 validator refuses a FINAL answer without it or disagreeing with the plan fields; never touches CRYPTO-brain; it rides BR-B8's change and gate run, so it adds no gate slot | S | after MERGE-A #26 and SI0, with BR-B8 #48, in the same change as the AMENDMENT 5 exclude_venues and TWO_LEG appends; before KR25 | main tree |  |
| 49 | LE-3 | LE | Brain weights and calibration under governance (freeze, change log) | M | B3, B4, B7, B8, LE1, LE2 | main tree |  |
| 50 | BR-B9 | BR | Discussion rounds (the brains talk to each other) | M | B8 | main tree |  |
| 51 | BR-B10 | BR | Image 0.2.1 ROLE=brain, container checks C8-C14, CLI bundles | L | B9; P0 probe result; Q6 download approvals | main tree |  |
| 52 | BR-B11 | BR | Portal: Brains tiles, sign-in, account switch, discussion room | L | B10, L12 | main tree |  |
| 53 | BR-HB1 | BR | Hardening: secret isolation | M | B11 | main tree |  |
| 54 | BR-HB2 | BR | Hardening: prompt injection | M | B11 | main tree |  |
| 55 | BR-HB3 | BR | Hardening: ABSTAIN / NO_DECISION integrity | S | B11 | main tree |  |
| 56 | BR-HB4 | BR | Hardening: quota and sign-in failure storms | S | B11 | main tree |  |
| 57 | BR-HB5 | BR | Hardening: mutation testing | M | HB1-HB4 | main tree |  |
| 58 | BR-B12 | BR | Dress rehearsal + router rollout: EARLY BRAIN live, read-only (user BR0-BR5, sign-ins) | M | HB5; user commit | main tree |  |
| 59 | BR-VB1 | BR | Brain verifier (after B12) | V | B12 | main tree |  |
| 60 | BR-B13 | BR | Providers wave 2: Codex, Grok, Copilot | M | B12 | main tree |  |
| 61 | BR-B14 | BR | Providers wave 3: Kimi and the local model | M | B13 | main tree |  |

#### S5. Early data slots (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 62 | OP-4 | P10 | Data extension, stream side (new kinds, warm/hot tiers, watch control) | L | Phase 3 only | main tree |  |
| 63 | BT-3 | P12 | Tape import and the temporary recorder's format | M | BT0, BT2 | main tree |  |
| 64 | BT-4 | P12 | Product tape recorder in core | L | BT3, L11 | main tree |  |
| 65 | BT-5 | P12 | Import plan, fetch and verify (archive) | L | BT2, LX-V | main tree |  |
| 66 | BT-6 | P12 | Universe, survivorship, REST backfill, nightly sync | M | BT5 | main tree |  |

#### S6. Phase 5 order management and reconciliation, with its consumers interleaved (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 67 | P5-E0 | P5 | Guardrails before any Phase 5 code | S | P4-V, LX-V, B12 (P5 AMENDMENT 1), U1 yes (taken) | main tree |  |
| 68 | P5-E1 | P5 | L0 vocabulary: ids, codes, write outcomes, venue models, ports | M | E0 | main tree |  |
| 69 | P5-E2 | P5 | L0 machines, dispatch plan, journal model | L | E1 | main tree |  |
| 70 | P5-E3 | P5 | L0 reconciliation model and user events | M | E2 | main tree |  |
| 71 | P5-E4 | P5 | Store: first migration, repositories, audit chain, RiskStore | L | E3 | main tree |  |
| 72 | BT-8 | P12 | Trial ledger, experiments, jobs, bundle ingest | L | E4, LE0 | main tree |  |
| 73 | P5-E5 | P5 | EmergencyJournal, VolatileJournal, replay | M | E4 | main tree |  |
| 74 | P5-E6 | P5 | FakeBinance wire truth model (tests only) | L | E5 | main tree |  |
| 74+1 | SI5 | SI | The sbox process and gate I/O (gates a, b, c) | L | SI1, SI2, SI4, P5-E6 (#74, FakeBinance); before P5-E7 (#75) | main tree |  |
| 75 | P5-E7 | P5 | Transport write path | M | E6, U1 | main tree |  |
| 75+1 | SI6 | SI | Guard view, permissions, backstops B1-B4 and canary (gates a, b; SI AMENDMENT FV seams; H-FV1 Special funding in G6F) | L | SI5, the MV11 and MV16 fakes; before P5-E8 (#76) | main tree |  |
| 75+2 | SI6A | SI | attestd and the attested authority (gates a, b, c; SAFE_BOX plus an IMAGE part) | M | SI6, BR-B10 (#51); before SI9; brain hand-off BR-AUTH (48+1) | main tree |  |
| 76 | P5-E8 | P5 | Binance trade face, recon reads, endpoint table, live-lock licence | L | E7 | main tree |  |
| 77 | P5-E9 | P5 | Private user-data streams | M | E8 | main tree |  |
| 78 | P5-E10 | P5 | VenueCore and SimExchange | L | E9 | main tree |  |
| 79 | P5-E11 | P5 | ExecEngine, dispatch, OMS, rate governor, P4 hand-offs | L | E10 | main tree |  |
| 80 | OP-5 | P10 | Data extension, REST polls and the tape | M | OP4, P4 R3, E11 | main tree |  |
| 81 | P5-E12 | P5 | Protection, Guard jobs, settings writes | L | E11 | main tree |  |
| 82 | P5-E13 | P5 | Recon, start recovery, AccountReader, RiskState restore | L | E12 | main tree |  |
| 83 | P5-E14 | P5 | Execution tools: GTX, IOC/FOK, slippage, TWAP, failover | M | E13 | main tree |  |
| 84 | BT-9 | P12 | Cost and latency models | L | BT4, E14 | main tree |  |
| 85 | P5-E15 | P5 | PaperVenue v1 | L | E14 | main tree |  |
| 86 | BT-10 | P12 | FM2 in VenueCore, LabVenue | L | E10, E15 | main tree |  |
| 87 | BT-11 | P12 | Replay loop, ReplayMarketFacts, look-ahead guards | L | BT3, BT6, BT10 | main tree |  |
| 87+1 | SI7 | SI | Ceilings, consent, approvals and the notary; P17 FN12's sender is built here (gate a; SI AMENDMENT FV: the product_switch record) | M | SI6; FV1 before the product_switch record (SI AMENDMENT FV); placed around P5-E16 (#88) as P5 AMENDMENT 5 orders | main tree | a pure mail budget policy (mail/core_budget.py) in .cache only, not adopted (HANDOFF board row "Linux SAFE BOX foundation") |
| 88 | P5-E16 | P5 | Sys control: authority, LiveGate, GO LIVE package (one press), STOP LIVE | L | E15 | main tree |  |
| 88+1 | SI8 | SI | The safe-box page, sbweb on tcp/844 (gates a, c; SI AMENDMENT FV: the read-only product matrix) | M | SI7, P5-E16 (#88, the GO LIVE package), the LX-L12 light style (#43) | main tree |  |
| 89 | P5-E17 | P5 | AdminApi on core.sock, service composition, portal wiring, manual intake | L | E16 | main tree |  |
| 89+1 | SI9 | SI | The trader-sbox container and the switch-over (gates a, b, c; IMAGE); does not wait for P17 FN18 | L | P5-E17 (#89), LX-L6 (#34), LX-L9 (#37), LX-L10 (#38), SI6A; before MV21, MV22 and P5-E19 (#92); his RouterOS act; the P0 result (BR-O1, E24) | main tree |  |
| 90 | BR-B16 | BR | Phase 4 hookup: dry-run every FINAL decision | M | P4-V, E17 (RiskGate in core) | main tree |  |
| 91 | P5-E18 | P5 | Early-brain PAPER intake on tool.sock (U3 yes, taken) | M | E17 | main tree |  |
| 92 | P5-E19 | P5 | Campaigns, real-kill tests, exit keys | M | E18 | main tree |  |
| 93 | P5-H1 | P5 | Hardening: duplicate-order adversary | M | E19 | main tree |  |
| 94 | P5-H2 | P5 | Hardening: unknown-state recovery adversary | M | E19 | main tree |  |
| 95 | P5-H3 | P5 | Hardening: write-path containment adversary | M | E19 | main tree |  |
| 96 | P5-H4 | P5 | Hardening: reconciliation drift adversary | M | E19 | main tree |  |
| 97 | P5-H5 | P5 | Hardening: mutation round | M | H1-H4 | main tree |  |
| 98 | P5-V | P5 | Phase 5 verifier; user acceptance checks (recon MATCH on his account) | V | H5 | main tree |  |

#### S7. Decisions reach PAPER; learning measurement (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 99 | BR-B17 | BR | Phase 5 hookup: decisions flow to PAPER orders | L | P5-V | main tree |  |
| 100 | BR-VB2 | BR | Brain verifier (after B17) | V | B17 | main tree |  |
| 101 | LE-4 | LE | Measurement core v0 (training examples, counterfactuals, C1 autopsy) | L | E19, B17, LE1, LE2 | main tree |  |
| 102 | LE-5 | LE | Adaptation core (AdaptBook, freeze, undo, m_learn in P4) | L | LE4, P4, E17 | main tree |  |
| 103 | LE-6 | LE | Decay watch, rule states, regime, exec and symbol throttles | L | LE5 | main tree |  |
| 104 | LE-H0 | LE | Early hardening of the TIGHTEN lane | S | LE6 | main tree |  |
| 105 | LE-14a | LE | Early Learning card in the portal (optional; LE14b supersedes) | M | LE5, L12 | main tree |  |
| 106 | LE-7 | LE | Brain routing order and debate count | S | LE5, B13 | main tree |  |
| 107 | LE-VL1 | LE | Learning verifier (after LH0) | V | LH0 | main tree |  |

#### S8. Phases 10-11: opportunities over every pair, triggers, fast lane, position management (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 108 | OP-0 | P10 | Guardrails before any Phase 10 code | S | E19, B12 merged, LE0 | main tree |  |
| 109 | OP-1 | P10 | Universe and authority corrections; key namespaces | S/M | OP0 | main tree |  |
| 110 | OP-2 | P10 | Phase 4 amendments for Phases 10-11 | M | P4 R14, OP1 | main tree |  |
| 111 | OP-3 | P10 | Phase 5 amendments for Phases 10-11 | M | E19, OP2 | main tree |  |
| 112 | MERGE-E | lead | Merge Lane E (OPE-6, OPE-7, OPE-15) into main; gate | MERGE | Lane E green; P4 R2; LE2 | main tree |  |
| 113 | OP-6 | P10 | Trigger vocabulary TV v1, armings, evaluator (binding part after Lane E) | M | R2, OP2, LE2, MERGE-E | main tree |  |
| 114 | OP-7 | P10 | Scan features, BTC state, surges, regime v1, ranking (binding part) | M | OP4, LE2, MERGE-E | main tree |  |
| 115 | OP-8 | P10 | Scout service: universe scan in a keyless process | L | OP4, OP7, L9 | main tree |  |
| 116 | OP-9 | P10 | Core intel: hot lane, regime keeper, OppEngine, candidates | L | OP7, OP8, P4 R11, B16 | main tree |  |
| 117 | OP-10 | P10 | Brain hookup: plan block, ArmingV1, arming cycle | L | B17, OP6, OP9, LE3 | main tree |  |
| 118 | OP-11 | P10 | ArmingBook, PlanBook, TriggerEngine | L | OP3, OP6, OP9, OP10, E11-E13, LE5 | main tree |  |
| 119 | OP-12 | P10 | RuleBook and code lineages v1 | L | OP11, LE5, LE6, OP7 | main tree |  |
| 120 | LE-8 | LE | Phase 10-11 hooks (ParamSpec, AdaptView reads, plan lifecycle, pump cell) | M | OP11, OP12 | main tree |  |
| 121 | OP-13 | P10 | FastLane, prepared entries, spare write connection, perf, router probe | L | OP12, M0 results, E14, E17 | main tree |  |
| 122 | OP-14 | P10 | Missed opportunities, path labeller, views; Phase 10 exit (user approval) | M | OP11-OP13, LE4 | main tree |  |
| 123 | OP-15 | P10 | L0 position management (binding part after Lane E) | M | P4 R4, OP6, MERGE-E | main tree |  |
| 124 | OP-16 | P10 | ExitEngine | L | OP15, OP11, E12 | main tree |  |
| 125 | OP-17 | P10 | Brain reviews of open positions | M | OP16, OP10 | main tree |  |
| 126 | OP-18 | P10 | Phase 11 campaigns, record completeness, phase exit | M | OP16, OP17, E19 | main tree |  |
| 127 | OP-H1 | P10 | Hardening: authority, budget and limit bypass | M* | OP18 | main tree |  |
| 128 | OP-H2 | P10 | Hardening: timing, concurrency, restarts | M* | OP18 | main tree |  |
| 129 | OP-H3 | P10 | Hardening: data quality and degraded feeds | M* | OP18 | main tree |  |
| 130 | OP-H4 | P10 | Hardening: position arithmetic and protection | M* | OP18 | main tree |  |
| 131 | OP-H5 | P10 | Hardening: mutation testing | M* | OP-H1..H4 | main tree |  |
| 132 | OP-V | P10 | Phase 10-11 verifier; user runs ctl plans/manage/bench and approves | V | OP-H5 | main tree |  |

#### S9. Phase 12 close: backtester (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 133 | BT-12 | P12 | BacktestRunner: the same decision code | L | P4 complete, E11-E14, OP L0 kernels, H-1/H-2/H-5 | main tree |  |
| 134 | BT-13 | P12 | Validation pipeline, Monte Carlo, crash suite, LAB gate | L | BT7, BT12 | main tree |  |
| 135 | BT-14 | P12 | SIMULATION rung | L | E19, BT12 | main tree |  |
| 136 | BT-15 | P12 | Replay-screen API, M§57 tools, AdminApi lab verbs | M | BT8, BT13, E17, E18 | main tree |  |
| 137 | BT-16 | P12 | Acceptance workload, Phase 12 exit (real-data runs on the archive) | L | BT0-BT15; OP-V (M§84 order) | main tree |  |

#### S10. Phase 13: paper engine and its hardening (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 138 | BT-17 | P12 | Paper feeds and latency measurement | M | Phase 12 accepted, E15 | main tree |  |
| 139 | BT-18 | P12 | PaperBroker = PaperVenue v2 | L | BT10, BT17 | main tree |  |
| 140 | BT-19 | P12 | Fill calibration | M | BT18, LE4, LE6 | main tree |  |
| 141 | BT-20 | P12 | Shadow engine (= learning LE9) | L | BT18, LE5, router benchmark | main tree |  |
| 142 | BT-21 | P12 | Paper evidence, readiness page (informational, not a lock), ladder | L | BT19, BT20, LE0, LE1, E16, E17 | main tree |  |
| 143 | BT-22 | P12 | Phase 13 campaigns and exit keys | M | BT17-BT21 | main tree |  |
| 144 | BT-BH1 | P12 | Hardening adversary: leakage | M* | BT22 | main tree |  |
| 145 | BT-BH2 | P12 | Hardening adversary: determinism | M* | BT22 | main tree |  |
| 146 | BT-BH3 | P12 | Hardening adversary: data integrity and survivorship | M* | BT22 | main tree |  |
| 147 | BT-BH4 | P12 | Hardening adversary: fill realism | M* | BT22 | main tree |  |
| 148 | BT-BH5 | P12 | Hardening adversary: statistics | M* | BT22 | main tree |  |
| 149 | BT-BH6 | P12 | Hardening adversary: paper separation and safety | M* | BT22 | main tree |  |
| 150 | BT-BH7 | P12 | Hardening adversary: resources | M* | BT22 | main tree |  |
| 151 | BT-BHfix | P12 | Hardening fix round | M* | BH1-BH7 | main tree |  |

#### S11. Phases 14-16: learning engine, Strategy Lab bridge, Champion/Challenger (main tree)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 152 | LE-10 | LE | Paired adaptation lane (Phase 14) | L | Phase 12 backtester, LE9 (BT20) | main tree |  |
| 153 | LE-11 | LE | Knowledge memory, AI autopsy, lessons, pattern discovery (Phase 14) | L | LE4, LE10 | main tree |  |
| 154 | LE-12 | LE | Lab bridge: re-tune, trial ledger, DSR, PBO, CPCV (Phase 15) | L | Phase 12, LE10 | main tree |  |
| 155 | LE-13 | LE | Champion/Challenger for MAJOR versions (Phase 16) | L | LE12 | main tree |  |
| 156 | LE-LH1 | LE | Hardening: learning simulator acceptance | M* | LE13 | main tree |  |
| 157 | LE-LH2 | LE | Hardening: safety properties and authority sweep | M* | LE13 | main tree |  |
| 158 | LE-LH3 | LE | Hardening: determinism and replay | M* | LE13 | main tree |  |
| 159 | LE-LH4 | LE | Hardening: failure isolation | M* | LE13 | main tree |  |
| 160 | LE-LH5 | LE | Hardening: coverage under dependence | M* | LE13 | main tree |  |
| 161 | LE-LH6 | LE | Hardening: adversarial | M* | LE13 | main tree |  |
| 162 | LE-VL2 | LE | Learning verifier (after LH6) | V | LH1-LH6 | main tree |  |

#### S12. Phases 17-20 (Phase 17-20 design still being written; only LE14b is known)

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 163 | LE-14b | LE | Full Learning Center (Phase 17) | L | LE13 | main tree |  |
| 163+1 | SI12 | SI | Classifier, tripwires, ratchet and policy (gate a); the safe box keeps its own copies of SI11's enums | M | SI11 | main tree |  |
| 163+2 | SI13 | SI | Import graph and runtime reach audit (gate a) | M | SI11 | main tree |  |
| 163+3 | SI14 | SI | The workshop container and the bench (gates a, b, c; IMAGE) | L | SI10, SI12, SI13, P17 FN30 (image 0.3.0); his RouterOS act (visit 2); the P0 result (E24) | main tree |  |
| 163+4 | SI15 | SI | Mutation catalogue and runner (gate a) | M | SI14 | main tree |  |
| 163+5 | SI16 | SI | Bundle builder, SI-CERT, mirror and the package path (gates a, b) | M | SI14 | main tree |  |
| 163+6 | SI17 | SI | sictl, the SI controller (gates a, b) | L | SI11, SI12, BR-B7 (#47, budgets), P5-E17 (#89, core.sock) | main tree |  |
| 163+7 | SI18 | SI | Proposal intake (gate a) | M | SI17, BR-B9 (#50), BR-B12 (#58), LE-4 (#101) | main tree |  |
| 163+8 | SI19 | SI | Coder sessions (gates a, c) | M | SI14, SI17, BR-B11 (#52, sign-in flows), BR-B13 (#60), BR-B14 (#61) | main tree |  |
| 163+9 | SI20 | SI | CODE_REVIEW (gate a) | M | SI19, SI6A (attestd) | main tree |  |
| 163+10 | SI21 | SI | Core input journal and the shadow harness (gates a, b) | L | P5-E15 (#85, PaperVenue), BT-20 = LE9 (#141, the shadow engine), OP-5 (#80, the tape) | main tree |  |
| 163+11 | SI22 | SI | Release integration (gates a, c; IMAGE part) | L | P17 FN31 and FN25, SI16, SI9 | main tree |  |
| 163+12 | SI23 | SI | Canary, watch, gain and rollback (gates a, b) | M | SI22, SI6 | main tree |  |
| 163+13 | SI24 | SI | Portal page and e-mails (gate a) | M | SI17, SI7, P17 FN13 | main tree |  |
| 163+14 | SI25 | SI | Repository of record and laptop sync (gate a) | S | SI22 | main tree |  |
| 163+15 | SI26 | SI | Nightly (gate a) | S | SI14, SI15 | main tree |  |
| 163+16 | SI27 | SI | The pipeline's own learning loop (gate a) | S | SI23 | main tree |  |
| 163+17 | SI28 | SI | Dress rehearsal and router drills, SI28-F and SI28-R (gates a, b, c, r) | M | SI0-SI27; together with or right after P17 FN35; before the hardening round and GO LIVE | main tree |  |
| 163+18 | SI-V | SI | SAFE BOX and SI verifier: the gate twice, every listed mutation twice, the container checks, the router results, the exit report | V | SI28 | main tree |  |
| 163+19 | HSI1 | SI | Hardening: key isolation (gates a, c) | M | SI28; with or after the P17 section-7 round | main tree |  |
| 163+20 | HSI2 | SI | Hardening: gate and guard bypass (gates a, b) | M | SI28; with or after the P17 section-7 round | main tree |  |
| 163+21 | HSI3 | SI | Hardening: consent and the approval channel (gates a, c) | M | SI28; with or after the P17 section-7 round | main tree |  |
| 163+22 | HSI4 | SI | Hardening: self-modification (gates a, c) | L | SI28; with or after the P17 section-7 round | main tree |  |
| 163+23 | HSI5 | SI | Hardening: prompt injection end to end (gate a) | M | SI28; with or after the P17 section-7 round | main tree |  |
| 163+24 | HSI6 | SI | Hardening: availability and resources (gates a, c, r) | M | SI28; with or after the P17 section-7 round | main tree |  |
| 163+25 | HSI7 | SI | Hardening: mutation round, at least 80 mutations (gates a, b) | M | SI28; with or after the P17 section-7 round | main tree |  |
| 163+26 | HSI-FIX | SI | Hardening fix round: every HSI finding fixed, never by weakening a test | M* | HSI1-HSI7 | main tree |  |
| 163+27 | SI-V2 | SI | Verifier after the hardening round: the gate twice, every mutation twice, the container checks, one router drill; GO LIVE opens only after SI-V2 is GREEN | V | HSI-FIX | main tree |  |

#### S13. GO LIVE

| # | ID | Plan | Task | Size | Needs | Lane | Status |
|---|---|---|---|---|---|---|---|
| 164 | BR-B18 | BR | LIVE gate acceptance (live lock phases 1-19 + LiveAuthorization) | ACC | Phases 1-19 green | acceptance only |  |

#### Not on the GO LIVE path

| ID | Plan | Task | Size | Why not on the path |
|---|---|---|---|---|
| BR-B15a | BR | Mistral (vibe_cli) | S | only if he accepts the stored Mistral API key (against "no API keys"); UNAVAILABLE until then |
| BR-B15b | BR | DeepSeek (dsh_cli) | S | only on his opt-in (prepaid, PRC storage, alpha tool, root step) |
| P20 | P17 | Phase 20 (was "Windows installer"; Windows is dropped) | ? | GO LIVE needs phases "through 19" (P12 AMENDMENT 1, readme "Live from the first day") |
| LE-14a | LE | Early Learning card | M | listed in S7 but optional: LE-14b replaces it in Phase 17; dropping it saves about 1 h |

#### The Phases 17-20 block (design in progress)

Known members: LE-14b (full Learning Center).

Expected contents, from the hand-offs already addressed to it:
- the full portal and Trade page with the order form [SIMPLIFIED by RULES-REVIEW-20261120 #44: first version Limit, Market, Stop, TP/SL and Close; every other order option comes later; the symbol lock stays];
- the GO LIVE page (one press, P5 AMENDMENT 3);
- the read verbs of P12 H-9;
- e-mail alerts (readme "Alerts by e-mail");
- the Binance key countdown;
- security hardening (Phase 18);
- crash recovery and drills (Phase 19, P12 H-10);
- Phase 20.

Size guess until its PLAN.md lands: 24-44 tasks, mostly main tree. Some portal UI (new static and template files in `trader_dash`) may qualify for a worktree lane. The P17 planner should look for such tasks, because they are the only ones that can come off the critical path.

---------------------------------------------------------------------------------------------------

## 3. THE CRITICAL PATH TO GO LIVE

**GO LIVE preconditions:**
- every phase through 19 passes its tests (M§84; P12 AMENDMENT 1; readme "Live from the first day");
- the live lock opens;
- he presses GO LIVE once on the GO LIVE page (P5 AMENDMENT 3), with the reconciliation clean at that moment;
- B18 also asks the FINAL brain to be CALIBRATED (n_eff >= 150), otherwise NO_TRADE BRAIN_UNCALIBRATED. The early brain starts collecting predictions at B12, weeks before GO LIVE, so this should be met. UNVERIFIED until the counts exist.

**The dependency chain alone**, ignoring the one-tree rule:
- P4 (16: R2-R14, hardening as one step, H4, V);
- P5 (23, starts after P4 and port V);
- B17 (1);
- LE4 and LE5 (2);
- OP11, OP12, OP13, OP14 (4; OP10 and LE6 run beside them);
- the OP hardening, H5 and V (3);
- BT16 to BT22 (6);
- BH and BH-fix (2);
- LE10, LE12, LE13 (3);
- LH and V-L (2);
- the Phases 17-19 depth (guess 8-15).

That is **about 62 known steps + 8-15 = about 70-77 steps**.

**The real critical path**, under the one-tree and one-gate rule: almost every task edits a hot file, and the gate snapshots the whole tree. So the critical path IS the main-tree queue:

| Station | Main-tree steps | Engineering hours (low-high, before growth) | Milestone the user can see |
|---|---|---|---|
| S1 Phase 4 | 18 | 14-21 | `ctl risk limits` / `ctl risk check` |
| S2 merge and groundwork | 3 | 2-3 | |
| S3 Linux port B and C, router deploy | 11 | 10-15 (+ his router time) | the program runs on the router; the portal at https://172.31.0.2:8443 |
| S4 brain Stage B (+ B13, B14) | 17 | 14-22 (+ his sign-ins) | the EARLY BRAIN analyses live markets, read-only |
| S5 early data | 5 | 5-8 | the product tape recorder in core |
| S6 Phase 5 (+ interleaved BT8-11, OP5, B16) | 32 | 30-46 | his REAL account live in the portal; recon MATCH |
| S7 PAPER and learning measurement | 9 | 9-13 | brain decisions become internal paper orders |
| S8 Phases 10-11 | 25 | 21-32 | scanner over all pairs, triggers, fast lane, exits |
| S9 Phase 12 close | 5 | 5-8 | backtests on the archive |
| S10 Phase 13 | 14 | 12-17 | |
| S11 Phases 14-16 | 11 | 10-15 | |
| S12 Phases 17-19 (design in progress) | 1 known + 24-44 guessed | 1 + 25-65 | full portal, alerts, GO LIVE page |
| S13 GO LIVE | 0 (B18 acceptance + his press) | | |
| **Total** | **151 known + 24-44 = about 175-195** | **134-202 known + 25-65 guessed** | |

**Length of the critical path:**
- **151 known main-tree steps** (148 tasks + 3 merges);
- **plus 24-44 guessed** for Phases 17-19;
- that is **about 175-195 steps**.

The gap between this and the 70-77-step dependency chain is the work that the single tree and the single gate force into a line.

---------------------------------------------------------------------------------------------------

## 4. WHAT CAN RUN IN PARALLEL AT EACH POINT

Rules that bound everything:
- Only ONE Linux gate runs comfortably on the laptop. A gate is three containers; SLOT_COUNT is 3.
- A task with mutations runs the full gate two or three times, plus about 15-25 single-leg mutation runs of about a minute each.
- The gate snapshots the whole tree, so two engineers cannot share one tree.
- **Consequence:** a second gate lane in a worktree adds at most about 1.5x throughput, because the shared gate saturates. A third gate lane adds nothing. No-gate scratch work and user steps are free.
- Measured: P4 legs ran about 9% slower while the brain B1 mutation runs overlapped.

| Point | Gate lane 1: main tree | Gate lane 2: worktree (new files only) | No gate: scratch, lead messages, design | User (router, accounts) |
|---|---|---|---|---|
| **A. Now until P4-V** (about 15-23 h) | P4 R2 to V | B2 (running), B3, B4, B5 in `CRYPTO-brain`; then Lane E OPE-6, OPE-7, OPE-15 in a new worktree from HEAD | P17 design (running); HB-01/HB-02 to B2 NOW; H-1/H-5 to P4 before R9; HL-01; P5-P1, P5-P2, P10-P0-5, P12-P3/P4/P6; archive download on the router | BR-O1 P0 probe, BR-O3, P10-M0; ask the ISP for a static IP; UPS; WireGuard peer re-create; sender mailbox |
| **B. P4-V until port V** (about 13-22 h) | MERGE-A, LE-0, BT-0, then L6 to LX-V | after the P4 commit, MERGE-A and LE-0: LE-1, LE-2, BT-1, BT-2, BT-7 (and the rest of Lane E) | as above | commit P4 when asked; before L11 R4 sign out the trial CLIs (BR Q12); L11 router steps R0-R4 (image import, vault key to the phone password manager, vault init, market checks); after L12, R5 firewall and pairing the laptop; make the container Binance key (Reading + Futures only) |
| **C. Port V until P5-E0** (about 21-35 h) | MERGE-B, B6 to B12 with LE-3, HB1-HB5, V-B, B13, B14, then OP-4, BT-3 to BT-6 | idle: nothing new-files-only is ready, so the main lane gets the gate alone | as above | approve the CLI bundle downloads (Claude 250.8 MB and agy 59.3 MB first, about 731 MB in wave 1, local model about 3.5 GB); BR0-BR5 on the router; sign in to Claude, then Gemini, then Codex, Grok, Copilot and Kimi from the portal |
| **D. Phase 5** (about 33-55 h) | E0 to V, with BT-8, OP-5, BT-9 to BT-11 and B16 interleaved | idle (see the option below) | as above | the P5 acceptance checks (`trader-ctl core recon` MATCH on his account) |
| **E. After Phase 5 to Phase 16** (about 63-104 h) | S7 to S11, one at a time | idle | the P17-20 plan, when ready | approve the phase closes; P10-M0 must exist before OP-13 |
| **F. Phases 17-19** | the FN tasks | whatever the P17 plan marks new-files-only (portal pages are candidates) | | the GO LIVE acts of section 6 |

Options the lead may take to shorten the path (not in the plans; each needs the lead's decision):

1. **One full gate per task.**
   - Use targeted `linux_gate.py pytest --leg B -- <ids>` while working and for the mutations, then run the full gate ONCE after the last mutation is restored and hash-checked.
   - No plan requires two full runs per task; only the verifiers run the gate twice by design.
   - Saving about half a gate run per task over about 150 tasks is about 25-45 h. This is the biggest single lever.
2. **P5 pure L0 work in a worktree during port B/C.**
   - E2 and E3 are new trader_domain files only, and E6 is test files only. E1 appends to outcomes.py and risk_codes.py.
   - Running E1-E3 and E6 during port B/C takes about 4 steps (about 4-7 h) off the main queue.
   - Cost: P5 start condition S2 says Phase 5 starts after port C, so this is a deliberate exception. It must be rebased after L7 makes the gate strict.
3. **B13/B14 in the brain worktree after B12.**
   - They touch brain files plus one keys.py line each, so they could run beside P5.
   - About 2 steps.
4. **The P17 planner should mark new-file portal work for a worktree.** It is the only large pool of parallel work left in the program.
5. **User steps done early never wait on the queue:**
   - P0 before B10;
   - M0 before OP-13;
   - the static IP, which has ISP lead time;
   - the UPS;
   - the WireGuard peer.

---------------------------------------------------------------------------------------------------

## 5. WALL-TIME ESTIMATE

Method:
- Each main-tree step is costed from its size at the measured pace, including its gate runs:
  - S 35-50 min;
  - M and M* 45-65 min (measured: R0, R1, B1, chunk A);
  - M/L 60-90 min;
  - L 70-110 min;
  - verifier 60-90 min (two gates plus arm64, container or thorough);
  - MERGE 25-40 min.
- Additions:
  - **Phases 17-19:** 24-44 guessed tasks, 25-65 h.
  - **Gate contention:** +3 to +6 h while the worktree lanes run (points A and B).
  - **Leg growth:** +10% (low) and +20% (high) on everything after the port. Legs went from about 10.5 min at L1 to about 15 min at P4, and the learning plan expects 17.5-19 min after P5 and learning.
- User steps (router, sign-ins, approvals) add about 1 to 3 calendar days.

| | Low | High |
|---|---|---|
| Known main-tree work | 134 h | 202 h |
| Phases 17-19 (guess) | 25 h | 65 h |
| Contention + leg growth | +16 h | +52 h |
| **Engineering hours, continuous** | **about 175 h** | **about 320 h** |
| Productive hours per day assumed | 16 | 12 |
| User steps | +1 day | +3 days |
| **Calendar** | **about 12 days: GO LIVE around 2026-10-27** | **about 30 days: GO LIVE around 2026-11-14** |

Milestones (low / high dates):

| Milestone | Low | High |
|---|---|---|
| Phase 4 done (S1) | 2026-10-16 | 2026-10-17 |
| Program and portal on the router (S3) | 2026-10-18 | 2026-10-20 |
| Early brain live (S4) | 2026-10-19 | 2026-10-23 |
| Phase 5 done, real account in the portal (S6) | 2026-10-22 | 2026-10-29 |
| Phases 10-11 done (S8) | 2026-10-24 | 2026-11-03 |
| Phases 12-16 done (S11) | 2026-10-26 | 2026-11-07 |
| GO LIVE possible (S12) | 2026-10-27 | 2026-11-14 |

Said plainly:
- **The session's usage limits can pause EVERYTHING:** both gate lanes, the scratch work and the design runs. Every hour paused moves every date above by an hour.
  - At about 8 productive hours a day the high case becomes about 43 days (late November).
  - Today's own record: about 8 main-tree tasks in about 15 hours, beside many design runs. That is about 1.9 h per task in calendar time, which lands inside this range (about 21-25 days at that rate).
- **The biggest unknown is the size of Phases 17-20.** The next is how often a gate turns RED and needs a fix round: L5 needed about 3.5 h of fixes.
- **Further risks:** the RouterOS facts still UNVERIFIED in the LX and BR plans (envlist form, stop-time with a caught SIGTERM, /container/shell form, dns=), and the uid-map identity across two containers (BR-O1 P0).

---------------------------------------------------------------------------------------------------

## 6. THE USER'S OWN ACTS BEFORE GO LIVE

| # | Act | Needed by | Note |
|---|---|---|---|
| 1 | **UPS for the router** | before GO LIVE (strongly advised now) | four power cuts are logged; the bot recovers by itself, but a cut mid-order is the worst case (P5 user actions) |
| 2 | **Re-create the WireGuard phone peer** | before GO LIVE (P5 U6) | its private and preshared keys were pasted in chat. One remove and re-add; the lead gives labelled commands with the "WG:" comment |
| 3 | **Binance key: Vanilla Options and FIX API OFF** | before the container key is used (L11) and before GO LIVE | revoke the old laptop key, which carries both. The new key is made INSIDE the container (`trader-vault key generate binance`) with Reading + Futures only, withdrawals OFF. Later delete the laptop Credential Manager entries (`cmdkey /delete:...`) |
| 4 | **Static IP, or key renewal** | before GO LIVE | ask the ISP for a static IP and put it on the key's IP allow-list. Otherwise renew the key when the e-mail countdown (30/14/7/3/1 days) arrives. The 90-day expiry for keys without an allow-list is UNVERIFIED: check the API Management page |
| 5 | **Sender mailbox for the e-mail alerts** | at the alerts setup (Phases 17-20) | a NEW Gmail account with 2-step verification and an app password. He types the app password into the program's hidden prompt, never in chat; it lives in the vault |
| 6 | **TradFi-Perps agreement** | before any TradFi LIVE entry, only if he wants TradFi | signed by him in the Binance app; the program never signs it. Without it TradFi entries stay blocked |
| 7 | **Fund the USDⓈ-M futures wallet** | before GO LIVE | the ladder starts at 10% of the money kept there and climbs by itself. USDC and COIN-M families trade only if those wallets are funded. The program never moves funds in |
| 8 | **Press GO LIVE once** | at the end | the page shows the exchange, masked account, reconciled balance, limits and withdrawal status. One press; no typed phrase (his M§77 amendment) |

Touch points on the way (short, when asked):
- commit when the lead asks: the P4 close, before the L11 bundle, before the B12 bundles;
- BR-O1 P0 probe, BR-O3, P10-M0;
- sign out the trial CLIs in trader-vps before the vault key (BR Q12);
- L11:
  - copy image 0.2.0 into nvme1 with WinBox;
  - R0-R4;
  - `trader-vault vault new-key`, with the tvk1 key saved in the phone's password manager and never pasted in chat;
  - vault init;
  - the Phase 3 market checks;
- after L12: R5 firewall and pairing the laptop;
- the container Binance key: generate, paste the PUBLIC key at Binance, `key set-id`, `exchange status`;
- B10/B12:
  - approve the CLI bundle downloads;
  - BR0-BR5;
  - sign in to each AI provider from the portal (Kimi's chip is NOT ALLOWED and needs his explicit enable);
- the phase acceptance checks and closes: P4 `ctl risk`, P5 recon MATCH, P10-11 `ctl plans status` / `ctl manage status` / `ctl bench trigger`;
- optional: delete `C:\Users\NSDAA\CRYPTO\.venv` after the router checks pass.

---------------------------------------------------------------------------------------------------

## 7. OPEN POINTS FOR THE LEAD

- Confirm that B2 (running now) carries the P10 HB-01/HB-02 vocabulary. If it does not, OP10 rebuilds the decision schema later.
- Send H-1 and H-5 to the P4 engineers before R9. R9-R11 are where they land.
- The P5 plan speaks of "Phase 4 chunk A / chunk B". No plan defines the split, so this roadmap treats P4 as one queue (R2 to V). A split changes nothing in the totals.
- Where B16 sits: its line says "after P4 R14 and the core service wiring of RiskEngine". That wiring is a P5 hand-off (BR section 10 item 4), assumed to land by P5-E17.
- When `.cache/p17-design/PLAN.md` lands, replace the S12 guess and re-run the totals. The scratch generator is in this session's scratchpad (`roadmap/tasks.py`).

---------------------------------------------------------------------------------------------------

## AMENDMENT FV (2026-10-23): correction of human step 3 (LA-FV1)

Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), block "ROADMAP correction (LA-FV1)" (conflict C-FV5 of its section 4), copied verbatim by the lead action LA-FV1 on 2026-10-23. Human step 3 is act 3 of section 6 above ("Binance key: Vanilla Options and FIX API OFF").

**ROADMAP correction (LA-FV1).** Human step 3 reads: "the new router key: Reading + Futures, withdrawals OFF. Add Spot or Options
permissions only when you switch that product ON (the safe-box page tells you which). Your laptop key keeps what readme :103 says."

Scope (added 2026-10-23 on review of LA-FV1): human step 3 appears in two places above and this correction applies to both: the Arabic summary at the top of this file, item 13, third bullet (line 28 when written: "إطفاء Vanilla Options وFIX API (المفتاح الجديد: قراءة + عقود فقط، والسحب مقفل)"), and act 3 of section 6 ("Binance key: Vanilla Options and FIX API OFF"); FV conflict C-FV5 cites both. Wherever either says to turn Vanilla Options and FIX API OFF, read the correction above instead. LA-FV1 only appends to this file; a pointer at that bullet or in section 0 is left to LA-FV2, which owns the ROADMAP FV rows.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

| Project | Owning phase/task seam | Planned delivery |
|---|---|---|
| CCXT | P5 existing venue adapters/reconciliation; MV17-22 and KR/FV equivalents; P12 BT5-6 | Capability/precision/limits/error comparison first; bounded public historical reads if useful; private execution only after separate signer/egress/SafeBox qualification. |
| Cryptofeed | Existing market-data owners MV5-8/MV12 and KR/FV equivalents; P12 BT3-6/BT11; P13 BT17 | Compare captured books/trades/funding/OI and gap/resync semantics; one feed owner per channel; optional qualified adapter and replay bridge. Do not reopen accepted P1-3. |
| OpenMausBot | P6-8 BR B5-7/B12-14; P9 B4/B9; P17 B11/FN8 | Verified CLI/quota cases, network/permission references, bounded discussion lifecycle; selective OSS UI components only if compatible. |
| TA-Lib | P10 OP analysis seam; P12 BT7/11-13; P15 LE12 | Selected indicator adapter and numerical oracle with warm-up/NaN/closed-bar and no-future-data proofs. |
| DuckDB | P12 BT2/5-6/8/11-13; P14-16 LE10-13 | Bounded analytical queries over immutable research exports; no financial Store replacement. |
| Freqtrade | P12 BT11-13; P13 BT17-22; P15 LE12 | External comparison/reference for lookahead, recursive warm-up, fees and paper assumptions; no second live engine. |
| VectorBT | P15 LE12; P16 LE13 consumes qualified candidates | Fast idea/parameter screening in isolated lab; all trials journaled, then existing FM2/cost/OOS/PAPER/promotion gates. |
| skfolio | P15 LE12; P16 LE13 | Correlation/risk/concentration-aware candidate weights; existing portfolio/risk/authority limits validate every output. |
| QuantStats | P12 BT13/15; P13 BT21-22; P16 LE13; P17 reports | Reconciled net-return tear sheets and metric cross-checks; explicit sampling/calendar/cash-flow conventions. |
| APScheduler | P14 LE11/P15 LE12; P17 schedule status | Optional noncritical reports/research/maintenance scheduler only after a gap is demonstrated; existing clock/recovery authority retained. |
| Lightweight Charts | P17 FN0/FN4 market views and chart consumer; existing FN8 overlay consumers | Qualified locally served candles/volume/price/trade markers with required attribution; custom depth/ring visuals retained as needed. React is not required or newly approved by this amendment. |

All rows are PLANNED/UNQUALIFIED. Library name does not prove coverage of every venue/product/channel. Planning task owner: Codex 01a1b741 / win-naji; implementation owner is the current claimed phase-task owner, assigned at execution, never a second source lane. The upstream decision supersedes contradictory library exclusions only within these bounded seams, not financial custody, gates or phase order.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

Hummingbot is the twelfth allocated project, supplementing EXTERNAL-COMPONENTS-20261107 rather than replacing its eleven dispositions. Affected phases: 5, 10, 11, 12, 13, 15, 16 (seven phases). No new P6 implementation or phase restart is introduced.

| Phase | Existing owner/seam | Required useful delivery |
|---|---|---|
| 5 | Existing OMS/reconciliation/venue owners; MV17-22 and KR/FV counterparts | Bounded source/test-case comparison of order tracking, late/partial fills, cancel races, lost/unknown orders, REST/WS convergence, fee/precision and shared rate budgets. Evidence-backed disposition; implement measured gaps only. |
| 10-11 | Existing opportunity/position-management execution consumers | Evaluate TWAP child scheduling, maker/taker, cancel/reprice and inventory-aware execution where the existing plan admits them. No automatic new strategy or second executor. |
| 12-13 | BT9-13 and BT17-22 | External simulation/paper assumptions comparison; fees, partial fills, stale/gapped feeds, slippage, adverse selection, cancel latency and restart. Existing FM2/PAPER remains authoritative. |
| 15 | LE12 Strategy Lab | Candidate market-making/inventory/TWAP and admissible two-venue hedging research, tested for router latency/liquidity/fees; no unsupported HFT/L3/DEX scope expansion. |
| 16 | LE13 Champion/Challenger | Existing detailed OOS/cost/PAPER/promotion acceptance for candidates; no automatic enablement. |

## AMENDMENT JESSE-20261108 - selective research/validation reference

Authority: docs/spec/readme-answers.md "2026-11-08 - Selective Jesse research integration" and RULES-PRECEDENCE. Supplement the existing external-component and Hummingbot allocations: thirteen distinct candidates, not thirteen runtime frameworks. Existing phase owners keep source leases;5/6 priority and scope remain. Pin upstream commit/file licenses/dependency graph before reuse, compare against our current implementation, document ADOPTED/REFERENCE_ONLY/NOT_SELECTED with measured rationale, qualify LinuxARM64/Python3.14/resources and normal affected gates/review/merge/deploy. No full framework/second executor/ledger/risk engine or blanket dependency installation, paid/premium action, account import, LIVE or router change is authorized. Original FM2/PAPER/learning/risk/SafeBox/brain boundaries remain.

Jesse is the thirteenth selective external-component candidate. It affects phases12,13,14,15,16,17 (six phases); phases5/6 and their current acceptance scope are unchanged by this supplement. Preserve existing5/6 priority and task leases.

| Owning phase/task | Useful selective delivery |
|---|---|
| P12 BT7/BT11-13 | External multi-symbol/timeframe alignment and no-future-data test cases; narrow next-bar rule significance/bootstrap and Monte Carlo reference/oracle comparisons. |
| P13 BT19/BT21-22 | Offline robustness/report comparison from our paper outcomes; external paper/live engine not required. |
| P14 LE10/LE11 | Point-in-time feature/label lineage, outcome availability and research dataset contracts; no automatic live model. |
| P15 LE12 | Optional Optuna-based parameter search, Monte Carlo and constrained ML research; log every trial and preserve held-out data. |
| P16 LE13 | Existing OOS/FM2/PAPER/Champion-Challenger and promotion acceptance; no library score auto-promotes. |
| P17 LE14b/FN research/replay views | Reference trade explanation: candles, known-at-time indicators, fills and entry/exit evidence; use our portal/chart adapters. |

## AMENDMENT AGENT-ENGINE-REFERENCES-20261108 - four selective candidates

Authority: matching readme-answers decision and RULES-PRECEDENCE; supplement external-components/Hummingbot/Jesse allocations to seventeen distinct candidates. These are approved scoped evaluation/qualified reuse tasks, NOT seventeen installed frameworks. Current phase owners and5/6 priority remain; no source lease transfer or completed-check replay. Freeze actual upstream commit, file license/NOTICE and dependency graph, compare measured gaps versus existing components, record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with evidence. Preserve one OMS/financial Store/risk/SafeBox authority and official provider/no-tools/UID boundaries. Qualify Python3.14/LinuxARM64/resources and affected normal gates/review/merge/deployment before actual adoption. No external registration/hosted connection/copy-trading/withdrawal/DEX/new venue/API subscription, paid call, credential import, LIVE or router change is authorized. Marketing, popularity, a successful comparison or an LLM risk opinion is not phase/risk acceptance.

| Project | Phases/tasks | Selective useful scope | License/disposition precondition |
|---|---|---|---|
| TradingAgents | 9 B4/B8/B9;12 BT7/11-13;14-16 LE10-13 | Role/debate/evidence aggregation, point-in-time context and outcome evaluation; bounded no-tools adaptation to our official providers. | Apache-2.0; pin selected source/notices/dependencies. |
| AI Hedge Fund (virattt) | 9 B4/B8/B9;12 BT7/13;15-16 LE12/13 | Analyst aggregation and portfolio proposal/reference evaluation; crypto-adapted input contracts; educational/non-executing reference. | MIT; do not copy README use advice as a substitute for actual license review. |
| NautilusTrader | 5 existing OMS/recon owners;12-13 BT9-13/17-22;15-16 LE12/13 | Event ordering/order-state/reference case comparisons and isolated differential simulation; no second live engine or Rust rewrite. | LGPL-3.0; selected source/linking/distribution obligations need compatible disposition before reuse. |
| HKUDS AI-Trader | 9 B4/B9;14-16 LE10-13;17 LE14b/FN research views | Agent experiment lineage, evaluation/score timing, background-worker separation and result views as local reference patterns. | README claims MIT but root LICENSE returned404 at review: copying/derivation BLOCKED until actual grant/scope is verified and recorded. |

The union of affected phases is5,9,12,13,14,15,16,17 (eight). No new Phase6 source scope. Stage owners below retain all active leases; phase5 starts with bounded reference coverage review, not replacement of its order machine. Existing13 project dispositions remain.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

## AMENDMENT PORTAL-REACT-TS-20261108 - official full portal framework

Official portal technology update: React+TypeScript adopted for full P17, then qualified in18/security,19/recovery,20/release. Earlier B11/L12 pages remain until verified migration. Existing17-component allocations unchanged; OpenMausBot OSS React components can now be evaluated for compatible bounded reuse, not wholesale imported. No change to active5/6 task ownership/acceptance.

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
