# KRAKEN PLAN: Kraken Derivatives perpetuals as the fourth exchange, and the cross-exchange price-difference candidates

Planner, 2026-10-16, about 04:40-05:30 UTC (07:40-08:30 Riyadh). Revised the same day by the design-hardening reviser: every confirmed finding of the hardening round is applied in place, and the DESIGN HARDENING LOG at the end lists each finding id with applied or rejected and why. This run wrote no product code. Nothing under src, tests, config, docs, scripts, tools, deploy or pyproject was touched. No git command changed anything. The router, the relay and every account were left alone, and nothing was downloaded. This file is the only write outside scratch; scratch is .cache/kr-design/planner/ (five response bodies and the two text parts appended to this file). Revised again on 2026-10-17 by the round-2 reviser: every confirmed round-2 finding (three lenses: kraken-facts-2, money-math-2, consistency-2; each checked by an independent refuter, whose better fix is used where given) and the clearly right minor ones are applied in place, and the DESIGN HARDENING LOG (round 2) at the end lists each id with applied or rejected and why. The SAFE BOX rows ([J]) now follow the SAFE BOX text as revised in its round 1, and every si-design citation is anchored by quoted text, because that plan is being revised in parallel. That reviser was cut off by a usage limit after it had edited sections 1 to 6.3 (its [J] is .cache/kr-design/harden2/reviser/j_new.md, byte-identical to the text here); the same day a completing reviser checked every one of the 53 round-2 ids against the text, finished 6.4 and sections 7 to 10, brought [J] in line with the SAFE BOX's own round-2 copy (si 6.D, its R2 edits), and appended the round-2 log, which says for each id what the cut-off reviser had already applied and what was applied at completion. Backup of the text before completion: .cache/kr-design/harden2/PLAN.before-round2-completion.md.

Requests sent by the planner:
- 5 keyless GETs to futures.kraken.com and 1 to demo-futures.kraken.com, at least 4 s apart;
- 1 WebFetch of support.kraken.com article 360022835911;
- no request to Binance, Bybit or OKX;
- no key and no signed request.

Inputs:
- the four investigator reports:
  - kraken-api: scratch .cache/kr-design/kraken-api/, with 31 fixtures and their README;
  - account-costs-history: .cache/kr-design/account-costs-history/, with the saved official docs;
  - quant-xarb: .cache/kr-design/quant-xarb/;
  - integration: .cache/kr-design/integration/, with the draft kraken_key_check.py;
- docs/spec/readme-answers.md: every row dated 2026-10-15 and 2026-10-16, row "Kraken added as a fourth exchange, the same as the others" (:174) in full;
- docs/spec/RULES-PRECEDENCE.md, section "User amendment of the exchange scope", in full;
- .cache/mv-design/PLAN.md, read in full with its addenda;
- the P4, P5, brain, learning, P10, P12, P17, Linux and SAFE BOX (.cache/si-design) plans, the parts that touch venues, with every amendment;
- the tree at HEAD 6ef8fe1, plus the uncommitted P4 R0-R4, MV0, MV1 and MUT-MV work.

Evidence tags:
- DOC: an official page, as a URL or a saved copy under .cache/kr-design/account-costs-history/evidence/docs/;
- REPO: path:line;
- LIVE: a recorded measurement, with its file;
- COMPUTED: arithmetic on LIVE files;
- ESTIMATE: arithmetic on assumptions;
- UNVERIFIED: not confirmed, with the step that settles it.

Ids:
- tasks KR0..KR25;
- lead actions LA-KR1..LA-KR8;
- router changes RC-KR1..RC-KR4;
- adversaries HX-KR1..HX-KR6;
- verifier MV-V-KR;
- open questions Q-KR1..Q-KR19;
- unverified items U-KR-1..U-KR-32;
- new Strategy Lab candidates SL-C10, SL-C11 and SL-C12, which continue after SL-C9 of .cache/p12-design/PLAN.md:1534.

=====================================================================================================
## 1. ملخص للمستخدم
=====================================================================================================

1. منصة Kraken تُضاف رابعةً بنفس طريقة Binance وBybit وOKX في كل شيء. نتداول فيها العقود الدائمة متعددة الضمانات فقط، وللعملات الرقمية فقط، وبلا سبوت أبداً. تنطلق مع البقية من ضغطة GO LIVE الواحدة، ولها زر بدء وزر إيقاف خاصّان بها.
   - ولأن Kraken تنطلق مع البقية، تتأخر ضغطة GO LIVE بنحو 35-58 ساعة عمل إضافية، أي نحو 3-5 أيام في التقويم، وحتى 7-8 أيام إذا قلّت ساعات العمل بسبب حدود الاستخدام. هذا تقدير وليس وعداً.
2. كل شيء يعمل على الراوتر:
   - أسعار Kraken العامة تُقرأ بلا مفتاح من حاوية البرنامج، بنفس طريق بقية المنصات (اليوم عبر العنوان الثابت، وبعد تشغيل الصندوق الآمن عبر خط البيت)؛
   - الطلبات الموقّعة تخرج من "الصندوق الآمن" فقط، عبر العنوان الثابت 84.8.101.215.
3. الفرق الكبير عن البقية: Kraken تحسب الربح والخسارة والرسوم والتمويل بالدولار، والبقية تحسبها بـ USDT.
   - اليوم USDT أقل من الدولار بنحو 13 نقطة أساس.
   - البرنامج يحوّل بين العملتين بسعر حي، دائماً في الاتجاه الحذر.
   - إذا ابتعد USDT عن الدولار 1%، لا تُفتح صفقات ساقين جديدة تجمع الدولار مع USDT، وتُغلق المفتوحة منها.
   - وإذا ابتعد 2%، يتوقف الدخول الجديد على Kraken، وتصلك رسالة فوراً: حساباتك الأربعة كلها تحمل USDT، وأنت وحدك من يستطيع التحويل أو السحب. الحماية تبقى شغّالة في الحالتين.
   - هبوط USDT وحده لا يحرّك حد الخسارة الكلية 40% على المنصات الأربع: ضمان USDT في Kraken يُحسب بكميته من USDT. لكن حدود Kraken الخاصة (الخسارة اليومية والتراجع) تُقاس بالدولار، فهبوط كبير لـ USDT وحده (نحو 10% أو 15%) يوقف Kraken وحدها كأنه خسارة. السؤال (ط) أدناه.
4. التمويل في Kraken يُحسب كل ساعة وبشكل مستمر، فلا يوجد موعد دفع يمكن تفاديه.
5. Kraken صغيرة:
   - 13 عقداً فقط فيها تتجاوز حد السيولة عندك (5 ملايين دولار يومياً)؛
   - حجم تداولها نحو 1% من حجم المنصات الأربع.
   فوائدها:
   - أصغر كمية BTC فيها نحو 8 دولارات، فيصير BTC ممكناً بحساب 200 دولار (على Kraken وOKX فقط)؛
   - قراءة أسعارها من البيت تستغرق نحو 0.1 ثانية. أما زمن الأوامر عبر العنوان الثابت فلم يُقَس بعد، ويُقاس في أول اختبار؛
   - تنشر سجل التصفيات والعقود المفتوحة مجاناً منذ 2022-2023.
6. Kraken أغلقت منصتها التجريبية، فلا يوجد مكان للتجربة. لذلك:
   - نبني نسخة محاكاة لها ونختبر عليها كل شيء؛
   - ثم يجري اختبار حقيقي واحد بأقل كمية (نحو 8 دولارات) توافق عليه العقول.
7. فروق الأسعار بين المنصات، بصراحة:
   - النوع اللحظي (أجزاء الثانية) لا يُكسب من البيت، ولن نحاوله.
   - السوق الهادئ: على إغلاقات الدقيقة لأسبوع كامل، أكبر ابتعاد لـ BTC بين Kraken وBinance عن فرقهما المعتاد (نحو 5 نقاط) كان 5 نقاط أساس، وتكلفة الصفقة بساقين نحو 20 نقطة. وفي عيّنة لمدة ساعة، حين أُخذ السعران في الثانية نفسها، لم نجد أي فجوة تغطي الرسوم على عملة تتجاوز حد السيولة على المنصتين. أما مدة بقاء الفجوات القصيرة فلم تُقَس بعد، ويقيسها تسجيل عُشر الثانية الذي يبدأ الآن.
   - الانهيارات: في 10 أكتوبر 2025 هبطت XRP بنحو 49-51% وDOGE بنحو 62% على المنصات الثلاث، بينما هبطتا على Kraken بنحو 36% و32%، وبقيت الفجوة دقائق. لكنها حادثتان فقط، وخطرها كبير. وعند تطبيق حد الأمان نفسه الذي سيعمل به البرنامج (إغلاق الصفقتين إذا اتسعت الفجوة 1%) أُغلق نحو نصف صفقات ذلك اليوم بخسارة صغيرة، وصارت النتيجة بين خسارة صغيرة وربح صغير.
   - فروق التمويل صغيرة ونادرة: بضع صفقات في ثلاثة أشهر، تربح سنتات بحساب 200 دولار.
   - لذلك أضفنا إلى المختبر استراتيجيتين جديدتين ومرشِّحاً واحداً لتأكيد الحركة، وأضفنا Kraken إلى استراتيجيتي التمويل و"من يتحرك أولاً". لا يتداول أيٌّ منها إلا إذا نجح في الاختبار.
   - المؤكد أن كل العقول سترى المنصات الأربع (من تحرّك أولاً، والتمويل، والتصفيات). أما هل يحسّن ذلك نتائج الصفقات، فيقيسه المختبر ولم يُثبت بعد. والحركة التي لا تؤكدها منصة أخرى تُعامل بحذر.
8. البوابة فيها عشرة أزرار: بدء وإيقاف لكل من Binance وBybit وOKX وKraken والكل. أزرار البدء تفتح الصفحة الآمنة، وأزرار الإيقاف تعمل فوراً. بطاقة Kraken تعرض الرصيد بالدولار، ومعه سعر USDT وعمره.
9. التسجيل يبدأ الآن على الراوتر، لأن ما لا يُسجَّل اليوم يضيع:
   - كل صفقات Kraken وتصفياتها؛
   - أسعار المنصات الأربع لـ 13 عملة كل عُشر ثانية؛
   - أرشيف Kraken التاريخي، مع تحديث يومي تلقائي.
   يستهلك التسجيل عشرات الجيجابايت يومياً (نحو 2-6 ميغابت في الثانية في المتوسط)، وهذا قليل على خطك 300 ميغابت بلا حد شهري. لا يُحذف شيء بسبب عمره. وعند الاقتراب من حد الـ10% الفارغ يُضغط القديم أولاً، ثم تُحذف أقدم البيانات الخام التي لها ملخص محفوظ فقط؛ القرارات والصفقات والدروس لا تُحذف أبداً.
10. خطواتك (القائمة نفسها تظهر لك في الصفحة الآمنة عند الربط):
    - أكمل التحقق الكامل في Kraken؛
    - من Kraken Pro: Portfolio ثم Derivatives، ووافق على شروطه إن ظهرت؛
    - أودع USDT في المحفظة الفورية (Spot)، بالشبكة نفسها في جهة الإرسال وجهة الاستقبال، وجرّب مبلغاً صغيراً أولاً؛
    - حوّل نحو 200 USDT من Spot إلى Derivatives (المحفظة متعددة الضمانات). التحويل مجاني؛
    - لا تترك فيها إلا USDT أو الدولار. أي عملة أخرى يرفضها البرنامج ويخبرك بها؛
    - لا تفعّل "المحفظة الموحدة" (Unified Wallet) في Kraken Pro، حتى لو عرضت عليك Kraken مكافأة مقابل ذلك؛
    - انتظر رسالتنا أن أداة الفحص الجديدة جاهزة قبل إنشاء مفتاح الفحص، لأن Kraken تعرض المفتاح الخاص مرة واحدة؛
    - بعد الرسالة أنشئ مفتاح فحص: Kraken Pro ثم Settings ثم Connections & API ثم Futures trading API ثم Create API key، بهذه الإعدادات: General API = Read Only، وWithdrawal API = No Access، وفعّل IP address restriction واكتب فيه 84.8.101.215 وحده، بلا أي عنوان آخر. إن لم تجد حقل العنوان فلا تنشئ المفتاح، وأخبرنا؛
    - شغّل أداة الفحص (للقراءة فقط) وحدها في نافذة مستقلة، بالأمر الذي نرسله لك في سطر واحد يعمل في PowerShell (مثل: ssh -t trader@172.31.0.2 /data/recorder/venv/bin/python -I /home/trader/kraken_key_check.py)، ثم أرسل لنا فقط السطور تحت عنوان PASTE-BACK في آخر النتيجة (لا سر فيها)، ثم احذف مفتاح الفحص من Kraken؛
    - تنبيه: Kraken تعرض المفتاح الخاص مرة واحدة فقط. لا تحفظه في ملف أو ملاحظة، ولا تلصقه في أي محادثة؛
    - مفتاح التداول (General API = Full Access، وWithdrawal API = No Access، ومقيّد بالعنوان نفسه) لا تنشئه إلا حين تصلك رسالة أن الصفحة الآمنة جاهزة لـ Kraken، وتلصقه فيها مباشرة. وإن كنت أنشأت مفتاحاً كاملاً قبل ذلك، فاحذفه بعد الفحص؛
    - تداول من Kraken Pro فقط، لا من قسم "Perps" في التطبيق. البرنامج يتحقق من الرسوم في أول صفقة اختبار، ويوقف Kraken إن كانت 0.25%؛
    - أوامر الراوتر وفحص الأسعار نرسلها لك وقت الحاجة، وعلى كل منها "شغّل".
11. أسئلة، والمقترح يؤخذ ما لم تقل غير ذلك:
    - (أ) العملات الرقمية فقط على Kraken: نعم.
    - (ب) الضمان USDT مثل بقية المنصات. وإن أردت الدولار، تحوّله بنفسك مرة واحدة: المقترح USDT.
    - (ج) خطر صفقة الساقين يُحسب على كل ساق كاملة، بلا تخفيض للتحوط، حتى تنجح استراتيجية منها في المختبر: نعم.
    - (د) إذا لم يقبل نموذج المفتاح ربطه بالعنوان الثابت، لا يمكن ربط Kraken حتى يعطيك دعم Kraken مفتاحاً مقيّداً بالعنوان 84.8.101.215 وحده. نص الطلب بالإنجليزية جاهز في السؤال Q-KR12 للنسخ. لا يوجد خيار لمفتاح غير مقيّد ولا لمفتاح مقيّد بعناوين أخرى معه (هذه قاعدة الصندوق الآمن على كل المنصات). وإن طال الانتظار تختار في (هـ) أن تنطلق المنصات الثلاث.
    - (هـ) إذا تأخرت Kraken وحدها عند موعد الإطلاق: ننتظر المنصات الأربع (قرارك)، أو تنطلق الثلاث وتلحق Kraken وحدها عندما تنجح فحوصها. المقترح: ننتظر الأربع.
    - (و) إذا ظهر في أول صفقة اختبار أن حسابك على رسوم 0.25%، يبقى Kraken متوقفاً حتى تتداول من Kraken Pro برسوم 0.02/0.05%: المقترح نعم.
    - (ز) إذا ابتعد USDT عن الدولار 3% أو أكثر، هل نوقف الدخول الجديد على المنصات الأربع كلها؟ المقترح لا: كل منصة تتوقف وحدها كما قررت، والإيقاف لا يحمي قيمة USDT التي تملكها، ورسالة الـ 2% تخبرك لتتصرف أنت.
    - (ح) الحد الأقصى لخروج صفقة الساقين عند الابتعاد العكسي: 5% (رقمك). كل استراتيجية ساقين تختار خروجها بين 0.5% و5% بعد نجاحها في المختبر، وتبدأ من 1%: المقترح 5%.
    - (ط) حدود Kraken الخاصة (الخسارة اليومية والتراجع) تُقاس بالدولار، فهبوط USDT وحده نحو 15% يوقف Kraken وحدها 24 ساعة ويغلق مراكزها: المقترح نُبقيها بالدولار (عملة Kraken)، والمنصات الأخرى لا تتأثر. البديل: قياسها بكمية USDT.
    - (ي) رصيد Kraken يتحرك قليلاً مع سعر USDT، فقرب 1,000 دولار قد يتغير حجم الصفقات 10 مرات بسبب ذلك وحده: المقترح أن يبدأ السلّم عند 1,000 ولا يعود الرصيد الكامل إلا تحت 950، على كل المنصات.

=====================================================================================================
## 2. WHAT I CHECKED MYSELF (with evidence)
=====================================================================================================

| # | Check | Evidence | Consequence |
|---|---|---|---|
| K1 | A key-permission endpoint EXISTS. A keyless GET of https://futures.kraken.com/api/auth/v1/api-keys/v3/check answered HTTP 401 {"error":"api_key_not_found","message":"API key not found"} in 0.46 s. The official schema returns permissions {general, transfer}, each NO_ACCESS, READ_ONLY or FULL_ACCESS, plus createdAt and allowedCidrBlocks (and the older allowedCidrBlock). A 401 means "API key is not found or request signature is invalid". | LIVE .cache/kr-design/planner/check.json (04:54 UTC); DOC saved copy api-reference_api-keys_check-v3-api-key.md | Settles the conflict between the kraken-api report ("no endpoint returns permissions") and the other two reports. The read-only check, and the product's key verdict, can prove trading ON, withdrawal OFF and IP = 84.8.101.215/32 without any write (KC1). |
| K2 | The demo is gone. GET https://demo-futures.kraken.com/derivatives/api/v3/tickers/PF_XBTUSD answered 301 to https://www.kraken.com/gb/features/futures. | LIVE (04:54 UTC), the same as kraken-api live/demo_tickers_PF_XBTUSD.json | No testnet. Testing is FakeKraken plus the brain-consented minimum drill (KC2). Q-KR6 is moot. |
| K3 | Funding history paths:<br>- /derivatives/api/v3/historical-funding-rates answered 200 with 8,773 rows;<br>- /derivatives/api/v3/historicalfundingrates answered 404;<br>- /derivatives/api/v4/historicalfundingrates answered 200, identical.<br>First row 2025-10-15T08:00:00Z, last 2026-10-16T04:00:00Z. One hour earlier the kraken-api report saw the SAME first row with 8,772 rows. | LIVE planner/fr_v3h.json, fr_v4n.json; DOC saved copy (server /derivatives/api/v3, path /historical-funding-rates) | Use the v3 hyphen path (DOC). The window is not rolling hourly: it is a fixed cutover or rolls daily (U-KR-14). Either way older Kraken funding is gone, so the archive starts now (KC3). |
| K4 | Instrument census (COMPUTED from LIVE integration/live/instruments.json, 03:43 UTC):<br>- 229 instruments, of which 207 are PF_, all type flexible_futures, all fundingRateCoefficient 8;<br>- categories of PF_: DeFi 58, Layer 1 31, Meme 16, Community 15, xStocks 14, Equities 11, Gaming 10, Layer 2 9, AI 9, Web3 7, Commodities 6, Stablecoin 4 (USDC, USDT, PAXG, XAUT), Pre-IPO 4, Forex 3, Privacy 2, Utility 2, DePIN 2, DEX 1, Infrastructure 1, Real-world assets 1 (PF_CFGUSD), Indices 1;<br>- tradfi=true only on PF_EURUSD, PF_GBPUSD and PF_CHFUSD;<br>- countriesBanned is ["GB"] on 9 rows and empty elsewhere. | LIVE; COMPUTED | The crypto allow-list of 13 categories gives exactly 163 crypto PF_ (KC4). The tradfi flag cannot be used for admission. Saudi Arabia is never banned. |
| K5 | Liquidity among the 163 (one snapshot, LIVE snap_kraken_tickers.json):<br>- 13 pass 5,000,000 USD per 24 h: XBT, ETH, ZEC, SOL, XRP, NEAR, HYPE, DOGE, STRK, LINK, BNB, TAO, ADA;<br>- 37 pass 1 M and 7 pass 10 M;<br>- total 921.7 M USD per 24 h.<br>74 crypto PF_ carry makerProtectionMillis (20 ms); none of the 13 does. Negative contractValueTradePrecision appears on PEPE, SHIB, BONK, FLOKI and MOG (−3, so a lot of 1,000) and on TURBO (−2). | COMPUTED | Under P4 AMENDMENT 1, Kraken adds about 13 tradable coins. Maker protection never touches the tradable set today. Lots can be 10-1,000 units (KR6 tests). |
| K6 | Inverse futures end. The notice reads "Inverse futures are being delisted on October 30" and "all BTC, ETH, LTC and XRP inverse contracts settle at 16:00 UTC against CME CF reference rates". The page header says "Last updated: September 29, 2026". | DOC WebFetch support.kraken.com/hc/en-us/articles/360022835911 (today) | PI_ and FI_ are never mapped. Kraken has no COIN-M analog. |
| K7 | Fees:<br>- the futures fee-schedule endpoints are DEPRECATED (effective 2026-06-22 they no longer reflect the fees charged);<br>- the saved list holds "Consumer Linear Fees" and "Consumer MTF Linear Fees" at 0.25/0.25 %, and five schedules at 0.02/0.05 % at the 0 tier;<br>- every instrument's feeScheduleUid points at a 0.02/0.05 schedule (95 + 115 + 2 + 5 linear, 12 inverse); none points at a Consumer schedule. | DOC saved api-reference_fee-schedules_get-fee-schedules.md:7, :49; LIVE integration/live/feeschedules.json, instruments.json | The API account should pay 2.0 / 5.0 bps. The 0.25 % schedule is the app "Perps" product. The feeScheduleUid links and the fee volumes are deprecated data (DOC get-fee-schedule-volumes: since 2026-06-22 they "no longer reflect the fees actually charged"), so they prove nothing about his account: only the first drill fill proves the rate (D6, U-KR-6). A taker above venue.kraken.fee_max_taker_bps blocks Kraken (KC26). |
| K8 | Tree state:<br>- MV0, MV1 and the MUT-MV fix round are done, uncommitted (notes .cache/mv-impl/MV0, MV1, MUT-MV; gate dirs 04:28, 05:34, 07:45 local);<br>- P4-R4 gated at 03:23; no .cache/p4-impl/R5 exists, so P4-R5 (ROADMAP #6) has not started;<br>- venues.py: VenueId has BINANCE, BYBIT and OKX; CredentialKind.HMAC is documented as HMAC-SHA256 (:306-318);<br>- risk_money.py has the MarginModel term table (:126-135, VENUE_ROWS :135);<br>- scope.py has the MV default-deny rule venue_path_denied with VENUE_READ_GROUPS and VENUE_READS (:257-304). | REPO | KR0 and KR1 slot NOW: after the MUT-MV round, before MV2 and P4-R5. Every later total table is then born with four venues. Kraken needs its own default-deny path rule; the MUT-MV-01 lesson is that enumerated write lists leak (KR0). |
| K9 | The SAFE BOX plan already reserves Kraken:<br>- 4.6 lists "Kraken Derivatives ... sendorder, editorder, cancelorder and the leverage preference ... until they are pinned, every Kraken WRITE is refused";<br>- SI2 ships kraken.json with enabled = false;<br>- SI4 lists sign/kraken.py;<br>- U10 waits for this plan;<br>- G4 allows only LIMIT entries;<br>- E_v counts "USDT and USDC 1:1" (:417);<br>- batch, cancel-all and cancel-all-after are refused by name. | REPO .cache/si-design/PLAN.md as of 2026-10-16 (4.6 Kraken block, SI2, SI4, U10, G4, the E_v line; its line numbers have since moved, and since 2026-10-17 its section 6.D KRAKEN ROWS holds [J]) | Signing, the allow-list and the guard rows for Kraken live in the safe box, not in trader/adapters (KC20). Section 6 [J] gives the exact rows. The dead man's switch stays unwired (KC5). |
| K10 | Existing texts the merge must correct:<br>- the MV plan names the cross-venue carry "SL-C7 XV-CARRY" (:511, :568, :1853), while P12 AMENDMENT 1 names SL-C7 lead-lag, SL-C8 funding divergence and SL-C9 many small edges (:1534);<br>- the two-leg divergence test is parity abs(P_L/P_S − 1) ≥ 0.01 (:524, :1426);<br>- E3 dislocation is the raw abs(mid_v/mid_sig − 1) (:424);<br>- 4.4 values USDT at 1 (:333). | REPO .cache/mv-design/PLAN.md; .cache/p12-design/PLAN.md | KC10, KC12, KC13 and KC7. |
| K11 | RULES-PRECEDENCE already carries Kraken: "Later the same day the user added KRAKEN ... Kraken: .cache/kr-design/PLAN.md". Readme :174 says Kraken is the same as the others in everything, with five start and five stop buttons, a key bound to 84.8.101.215, and launch together. | REPO docs/spec/RULES-PRECEDENCE.md, section "User amendment of the exchange scope"; readme-answers.md:174 | No RULES-PRECEDENCE action is needed. The launch-together rule makes the Kraken lane part of the GO LIVE path (section 8). |
| K12 | The router tools:<br>- tape_recorder.py records Binance only: !forceOrder@arr, COIN-M forceOrder, 5m statistics, bookTicker every 5 min, 20-level depth every 30 min and ipwatch;<br>- venues.py has VENUES = ("bybit", "okx"), Bybit 3 req/s with 2 workers and the "user chose slow pace" note;<br>- start-venues.sh admits only the names bybit and okx. | REPO .cache/recorder/tape_recorder.py:1-30, :392-470; .cache/venues/venues.py:71-95; start-venues.sh | RC-KR2 and RC-KR3 extend them (section 6.4). |
| K13 | The draft kraken_key_check.py (226 lines) was reviewed in full. It sends signed GETs only, uses hidden prompts and prints no secret (account id masked). It checks general FULL_ACCESS, transfer NO_ACCESS, CIDR = 84.8.101.215, the flex wallet, the PnL currency, leverage preferences, open positions and orders. The selftest vector matches the DOC challenge example. | REPO .cache/kr-design/integration/kraken_key_check.py | Deployable after the changes of RC-KR1 (6.4), which also make it a check for a READ-ONLY check key that he deletes afterwards. |
| K14 | Fixtures exist: 31 trimmed files plus README, 411 KB, in the mv-design fixture format. The public WS frames (book snapshot and deltas with seq, trades including liquidations, ticker, heartbeat, alert) are in kraken-api/live/ws-probe.json and ws_errors_and_book_sol.json. | REPO .cache/kr-design/kraken-api/fixtures/README.md | LA-KR1 needs only a router capture of a few frames, not a new survey. |
| K15 | Cross-checked report numbers agree:<br>- laptop RTT 95-105 ms to Kraken (three reports), against 288-295 ms to Binance on the home line, and 187 / 150 / 248 ms for Binance / Bybit / OKX through the relay (MV addendum);<br>- the raw Kraken/Binance 1m-close level over 7 days is −0.9 (AVAX) to −5.5 (ETH) bps (planner re-read of quant-xarb/xv_kr-bn-7d.json level_mean_bps: BTC −4.95, ETH −5.46, AVAX −0.88). | LIVE files of the reports | The two "+ bps premium" figures (quant: +5.6..+10.3 after FX; integration: +0.7..+4.3 index to index) measure different things (1m closes against indices). Both say a stable few-bps level exists, so every comparison must be baseline-relative (KC13). |

=====================================================================================================
## 3. CONFLICTS AND HOW THEY ARE RESOLVED
=====================================================================================================

Rule: the existing designs win, unless a later decision of the user says otherwise. Each line names the winner.

KC1. Can a key's permissions be read?
- kraken-api: no.
- account-costs-history and integration: yes, through GET /api/auth/v1/api-keys/v3/check.
- WINNER: DOC plus LIVE (K1). The verdict judge_kraken uses it (KR3), and so do the read-only check RC-KR1, the safe box's G2 (KR15) and connect (KR19).
- "Withdrawal API: No Access" is proven by transfer = NO_ACCESS. Whether "transfer" is exactly the UI's Withdrawal API is U-KR-4; the rule is conservative either way, because anything but NO_ACCESS fails.

KC2. Demo environment.
- Two reports cite the docs ("same API").
- WINNER: LIVE 301 (K2). There is no Kraken testnet. MV Q21 (no demo keys) already holds.
- So FakeKraken fidelity (KR8, KR14) and the drill (KR24) carry the whole burden. That is why HX-KR2 and HX-KR5 exist.

KC3. Funding history path. quant-xarb said "v3 is 404, v4 works"; the others said v3 works.
- All three were checked (K3).
- WINNER: /derivatives/api/v3/historical-funding-rates (DOC). v4/historicalfundingrates is a tolerated alias and is never coded.

KC4. How many crypto contracts: 163, 164 or 168?
- The reports used different exclusions.
- WINNER: a CLOSED allow-list of 13 Kraken categories {DeFi, Layer 1, Layer 2, Meme, Community, Gaming, AI, Web3, Privacy, Utility, DePIN, DEX, Infrastructure}, which gives 163.
- An unknown or new category is family UNKNOWN: fail closed, watched only, as MV2 does for Bybit and OKX.
- The four Stablecoin perpetuals and PF_CFGUSD (Real-world assets) are watched, not traded (Q-KR1). PF_USDTUSD's index is still READ as the FX quote.

KC5. Dead man's switch.
- kraken-api: keep cancelallordersafter on.
- P5 U9, MV C24 and the SAFE BOX deny list: never.
- WINNER: the existing designs. Also, whether cancelallorders and cancelallordersafter cancel trigger orders is undocumented (U-KR-9).
- Not wired. Not granted. Refused by name in sbox.

KC6. PnL currency.
- account-costs-history: forbid PUT pnlpreferences.
- kraken-api: never write it (USD is the default).
- integration: write it once in mode_setup.
- WINNER: the user's Q6 pattern (program sets account modes once at activation while flat).
- RESOLUTION: connect READS the preferences. Kraken sets the PnL currency per market only: PUT pnlpreferences requires symbol and pnlPreference (DOC set-pnl-currency-preference; both are required query parameters), and GET returns accountWidePnlCurrency ("always populated: an account that has never chosen one settles in its platform's currency") plus per-market overrides (DOC get-pnl-currency-preferences). No account-wide write exists in the API.
  - The effective PnL currency of symbol s = preferences[s].pnlCurrency when s is listed, else accountWidePnlCurrency.
  - Before the first entry on s, in the same flat window as its KR-W4 leverage write, mode_setup sends PUT pnlpreferences symbol=s pnlPreference=USD if the effective currency is not USD, audited and read back (GET cost 2, PUT 10). Markets the bot does not trade are never written.
  - An entry on s whose effective currency is not USD is refused with RISK.ACCOUNT_MODE_UNSUPPORTED.
  - A non-USD account-wide value, or an override on a market the bot does not trade, is a NOTE at connect and never blocks.
- The guard's G15 admits that single value only, per symbol, while that symbol is flat (KR-W5).

KC7. One book across USD and USDT.
- quant-xarb: aggregate in USD; USDT equity counts at min(x, 1); latches at 100 and 300 bps.
- integration: aggregate unit stays USDT; USD amounts convert with conservative factors; one latch at 200 bps.
- WINNER: integration's unit and factors, so the three USDT venues stay byte-identical (MV 4.4 identity MVP-7). quant-xarb's earlier threshold is kept for mixed two-legs.
- Result:
  - |1 − p| ≥ 0.01 blocks NEW mixed USD/USDT two-legs;
  - |1 − p| ≥ 0.02 blocks NEW Kraken entries, protection on, e-mail;
  - both clear by themselves after 60 min below half their threshold.
- quant-xarb's 300 bps "pause all aggregate entries" is NOT adopted. The USDT venues account in USDT and their unit-free per-venue limits are unaffected. P4 AMENDMENT 7 says each exchange stops alone.
- A USDT/USD collapse does NOT show in the USDT venues' own equity: they are measured in USDT, and the recorded aggregate unit values USDT at 1 (MV 4.4). It is a loss of the USDT he holds, not a trading loss. It happens whether the bot trades or not, and the bot cannot avoid it (no spot, convert or transfer path, SAFE BOX SG2; moving money is out of scope, RULES-PRECEDENCE). A pause on all venues would save none of it, and it would add an all-exchange stop that P4 AMENDMENT 7 (readme :168) does not allow. The program's answer is the EXTREME e-mail. It is sent whether or not Kraken is connected or trading, and it tells him that all four accounts hold USDT and that only he can convert or withdraw (Q-KR17 records the choice).
- Kraken's USDT collateral counts in the aggregate as its USDT quantity after the haircut (4.4 component conversion), so a depeg moves no aggregate verdict, the 40 % total-loss stop included. Only Kraken's own USD-measured venue layer and the mixed two-legs react.
- Stated plainly: Kraken's own venue-layer latches are measured in USD, Kraken's unit, so a USDT fall alone is a Kraken venue loss. At the start steps a 10 % intraday fall trips Kraken's daily latch and a 15 % fall its drawdown latch (FLATTEN of Kraken only, a 24 h rest, Kraken's ladders reset); the other venues are unchanged. COMPUTED: 200 USDT at p 0.85 with a 0.5 % haircut is 169.2 USD, 14.9 % below 198.73. Q-KR18 asks whether he wants those latches measured in USDT instead (default: keep USD).

KC8. Kraken equity.
- Proposals: marginEquity (kraken-api), portfolioValue (account-costs-history), min(collateralValue, marginEquity) (integration).
- WINNER: the existing P4 R7 rule, equity_for_sizing = min(wallet, margin balance), mapped as wallet := collateralValue (after haircuts) and margin := marginEquity. That is integration's choice.
- portfolioValue is display only. "Full available balance" (readme :164) = marginEquity − initialMarginWithOrders, which equals availableMargin while no order rests (DOC get-wallets: availableMargin deducts the initial margin of positions only).
- The model assumes Kraken's default separate Spot and Derivatives wallets. Kraken's opt-in Unified Wallet merges Spot, margin and derivatives balances into one (DOC support introduction-unified-wallet, 2026-10-07). On such an account Kraken entries are refused (U-KR-27; KR1 AccountModes.unified_wallet; the guard rule in [J]).

KC9. Source of USDT/USD.
- Kraken spot api.kraken.com (account-costs-history), or the PF_USDTUSD index on the futures host (quant-xarb, integration).
- WINNER: the futures-host index p = indexPrice of PF_USDTUSD. It agreed with spot within 0.5 bps (quant-xarb F14).
- p has two sources: core's Kraken hub keeps a WS ticker subscription for PF_USDTUSD at all times (not counted in venue.kraken.watch_max; the LIVE ws-probe ticker frame carries "index"), and the REST /tickers poll's indexPrice. p = the newest valid value, each with its own as_of. When both are fresh and differ by more than 5 bps, each FxRole uses the worse of its two factors (EQUITY, REFERENCE and FLOW the smaller; EXPOSURE and LOSS the larger), and basis_state uses the p with the larger |1 − p|. A refused REST answer therefore leaves the quote fresh while the WS is up.
- The product never contacts api.kraken.com. This keeps the egress and the SAFE BOX host list to one host.

KC10. Numbering and the candidate set.
- MV27 says "SL-C7 XV-CARRY". P12 (the registry owner) says SL-C7 is lead-lag and SL-C8 is carry.
- quant-xarb proposed SL-C10 XV-DISLOC, SL-C11 KR-STAMP and SL-C12 XV-CONFIRM.
- integration proposed SL-C10 XV-GAP, SL-C11 XV-FUND-KR, SL-C12 USD-USDT-BASIS and SL-C13 XV-LEAD-KR.
- RESOLUTION (P12 wins):
  - SL-C10 XV-DISLOC merges both gap specs, with integration's pre-registered grid inside arm A;
  - SL-C11 KR-STAMP;
  - SL-C12 XV-CONFIRM;
  - XV-FUND-KR becomes the Kraken arm of SL-C8;
  - XV-LEAD-KR becomes the Kraken arm of SL-C7 (KR-FOLLOW);
  - USD-USDT-BASIS is NOT a candidate. Over 30 days USDT/USD ranged −14.4..+2.0 bps and its 60-min change has p99 2.1 bps, against a round trip of at least 20 bps. It is a risk input, a correction term, a latch and a brain feature.
- MV27's text is corrected by the MV addendum ([A]).

KC11. Arbitrage scope.
- RULES-PRECEDENCE's not-adopted list and MV C23 ("price arbitrage stays NOT adopted") against readme :174.
- WINNER: :174, which is later. The slower forms are Lab candidates traded through the two-leg primitive. The millisecond form stays not adopted.
- RULES-PRECEDENCE already says so (K11).

KC12. The two-leg divergence exit.
- MV 4.7 and MV15 test parity, |P_L/P_S − 1| ≥ two_leg.max_divergence (0.01). quant-xarb showed that this is wrong across USD and USDT:
  - the raw level is −1..−6 bps today and moves one for one with USDT/USD;
  - the parity test would close every Kraken–USDT pair in a depeg;
  - it would also misjudge any pair with a stable basis.
- RESOLUTION: the MV intent ("legs that diverge adversely close") is kept. The MEASUREMENT is fixed, and the exit becomes a strategy parameter inside an outer bound (readme :171 gives HOW the bot trades to the bot, inside his ceilings):
  - two_leg.max_adverse_widening = the class H OUTER BOUND on the adverse change since entry. Proposed default 0.05 (proposed default, not financial advice, to be calibrated); smaller is tighter. It is a backstop, not one of his ceilings: each leg's loss is bounded by its exchange-side stop and the per-trade working risk (4.11);
  - each TWO_LEG lineage declares its own exit W as a ParamSpec: lo 0.005, hi = the outer bound, step 0.005, default 0.01, direction when raised = LOOSEN. The primitive enforces min(lineage W, outer bound). A TwoLegIntent with no declared W uses 0.01. Learning L4 (RULE_PARAM) moves W inside its ParamSpec; a brain prompt never does. Tightening applies at once;
  - the coupled adverse exit evaluates two entry-relative measures and closes both legs (SYSTEM, reduce-only) when either reaches W: (i) the FX-converted ln(P_L·fx_L / P_S·fx_S), which measures coin divergence; (ii) the raw own-quote ln(P_L / P_S), each leg on its own venue's mark, which equals the pair's mark-to-market per unit notional for equal coin quantity and so carries the USD/USDT delta of a mixed pair. (ii) needs no p, so it also holds while BasisState is UNKNOWN. It is directional, so the favourable orientation in a depeg stays open;
  - the old key two_leg.max_divergence is replaced in the MV addendum before MV15 is coded.
- integration's "a lineage may declare up to 0.05" is ADOPTED in this form. SL-C10 arm B pre-registers W in {0.01, 0.03, 0.05}; these cells are ledgered and counted in the DSR/PBO trial count, and the cell that passes the Lab is the one that trades. The outer bound is his number (Q-KR8).

KC13. E3 dislocation and the premium term (MV 4.5).
- Today they compare raw mid ratios at par, which would mis-measure Kraken by about 13 bps of FX plus a stable few-bps level.
- RESOLUTION (quant-xarb and integration merged): both use the XV deviation
  z = ln(mid_v·fx_v / mid_sig·fx_sig) − b_v,sig,
  where b is the trailing 60-min median of that log ratio on 1 s samples (KR2, KR10).
- Until 30 min of samples exist, b is undefined and E3 falls back to the FX-adjusted raw ratio with the cap tightened to half.
- If p is unknown, Kraken is NO_ROUTE(KRAKEN, SETTLEMENT_FX_UNKNOWN).
- A TWO_LEG plan is never routed (both venues are fixed by the plan), so E3 does not apply to it. Its own declared bounds do.

KC14. A new knob xv.max_margin_fraction 0.25 (quant-xarb).
- NOT added. P4's notional cap (0.25 of E_v) already bounds each leg, and legs pass both layers gross (MV 4.7). MV C7 rejects duplicate knobs.

KC15. Kraken ticker cadence in the recorder: 5 min (kraken-api, integration) or 60 s (account-costs-history, quant-xarb).
- WINNER: 60 s. Premium, funding prediction and the USDT/USD index move inside 5 min. It costs about 46 MB a day gzip (LIVE 32 KB gzip per call).

KC16. The cross-venue top-of-book recorder.
- quant-xarb: a 250 ms grid for 13 coins plus 1 s for every coin listed on two or more venues, plus event windows.
- integration: 12 coins × 4 venues at 100 ms.
- RESOLUTION: the 13 Kraken-floor coins × 4 venues, change-driven and conflated to 100 ms (RC-KR4).
- The wider 1 s tier comes from the product hubs' 1 Hz tops recording (MV12 Q23 and KR10), not from the temporary recorder. Kraken's book feed is full depth with no server-side conflation. The inbound traffic (tens of GB a day) is small against his 300 Mbit/s line with no monthly cap (readme :153); the limit is CPU in a cascade, so RC-KR4 runs one process per venue (section 8).

KC17. Archive pace: 1 request per 6 s (kraken-api) or 2 per s (the others).
- WINNER: 1 request per second on one kept-alive connection for the first 24 h of the first fetch, raised to 2 per second only after a clean 24 h with no 429, 1015 or 403 (U-KR-12). Strikes as the deployed venues.py implements them (RC-KR2): HTTP 429 or 403 whatever the body, a Cloudflare 1015 page whatever the HTTP status, and apiLimitExceeded, none retried with backoff; the first pauses every Kraken request of the run for 600 s; a second in a row stops Kraken until the next run. Any refusal in the first fetch drops VENUES_KRAKEN_RPS to 1 for every later run.
- Kraken's historical-data guide teaches paginated collection, but its examples are SPOT endpoints on api.kraken.com and its safe interval is 1 s per call (1-2 s for trades), rate-limited per IP (DOC saved exchange_guides_general_historical-data.md). No futures figure is published, so the 1 s pace follows it by analogy.
- The stage-1 and stage-2 bulk fetches never run while Kraken is TRADING; only the daily run (about 740 calls) overlaps live trading.

KC18. Archive datasets. The reports listed different sets. Merged list in RC-KR2: trade 1m for all crypto PF_; mark and index 1m for the top 40 plus PF_USDTUSD and PF_USDCUSD; hourly funding; OI 5m; liquidation volume 1m for the top 40 and 1h for the rest; daily instrument snapshots, live and expired.

KC19. Rate-lane split.
- integration: product 50 %, half of it reserved.
- SAFE BOX G13: at most 50 % of the documented limit, 30 % of that reserved for risk-reducing requests.
- WINNER: the SAFE BOX (later). Kraken: 250 cost per 10 s for the product, 75 of them reserved.

KC20. Kraken signer location.
- integration: KrakenRequestSigner in trader/adapters/kraken.
- SAFE BOX: every signer in trader_safebox/sign.
- WINNER: the SAFE BOX (later decision, readme :173). SI4 writes sign/kraken.py from the exact spec in [J]. Core adapters build WriteRequests {venue, segment, endpoint_id, params} and call gate.read and gate.write; sbox builds the canonical bytes (SAFE BOX 6.B section 2; "never let core build signed URLs, queries or bodies"). KR7 tests the core side against a recording port double; the signer and the builder are tested in tests/safebox by SI4 and KR15.

KC21. Where the key is typed.
- MV28: the portal page.
- SAFE BOX: key verbs served on the safe-box page (sbweb).
- WINNER: the SAFE BOX. The Kraken wizard is a sealed two-field form on the safe-box page (KR19, KR23).

KC22. IP binding.
- Readme :174 says "bound to 84.8.101.215". kraken-api doubted that the key form has an IP field; the docs mention a separate "direct access" whitelist.
- Evidence for a per-key field:
  - allowedCidrBlocks ("Ranges of IP addresses that may use the API key") in the futures auth-service v3/check schema (K1);
  - the Kraken Pro "Add Futures API key" dialog (Settings > Connections & API > Futures trading API > Create API key) has an "IP address restriction" toggle and a "Comma delimited list of IPv4 or IPv6 IP addresses or ranges" field. This comes from vendor guides, not Kraken's own docs: help.haasonline.com/usage/exchanges/kraken-futures/ (the IP field), docs.insilicoterminal.com's Kraken key guide ("turn on IP address restriction and whitelist our server IPs" for the Futures key) and the bitsgap helpdesk Kraken Pro guide (its Futures setup lists "IP Address Restrictions: Off", so the field exists). U-KR-1 stays open until he sees the form.
  - Kraken's own futures key article (support 360022839451, updated 2026-10-07) describes the older Derivatives-settings flow and shows no IP field. exchange_guides_rest_api-keys.md:45 is the SPOT guide and is not futures evidence.
- RESOLUTION: bind it, to that address ALONE. Every listed range may use the key (DOC check-v3-api-key: allowedCidrBlocks "Ranges of IP addresses that may use the API key", format cidr, IPv4 or IPv6), so a list with any other entry is a FAIL on every check (4.7 judge_kraken, [J] G2, si 4.5 ATK-10). RC-KR1 proves it: allowedCidrBlocks is exactly {84.8.101.215/32} in v3/check, the legacy allowedCidrBlock is null or the same, plus a 200 from a line whose https://futures.kraken.com/cdn-cgi/trace ip equals 84.8.101.215 (the same Cloudflare hostname, so the same address family and route as the signed calls; an IPv6 answer is NOT READY, U-KR-31). (A "401 from the home line" is not used: no router container leaves on the home line before SI9, PLAT-02, and it would need his secret typed on the laptop.)
- If the form has no IP field (U-KR-1), Q-KR12: he asks Kraken support for a key bound to that address alone. There is no unbound option.
- The direct-access host api.futures.kraken.com is NOT used; adding a host is a SAFE BOX change.

KC23. Clock and day key. Kraken has no time endpoint.
- The offset estimator reads serverTime (ISO, ms) from kept-alive responses and the WS heartbeat time.
- The day key order is Binance, else Bybit, else OKX, else Kraken (MV D-24 extended).
- Signing does not depend on the clock: the nonce has a high-water mark (KR15 in sbox).
- sbox needs its own Kraken clock too (the SAFE BOX fail-closed row "Clock offset unknown for venue v", with the Kraken exception of [J]; the G9/G11 day boundary). It comes from the serverTime of sbox's own keyless PF_USDTUSD read and of every signed response ([J] "Clock"). An unknown Kraken offset answers Kraken RISK_INCREASING and SETTING writes with NOT_READY(CLOCK), never a GUARD refusal; signed reads, the private-WS challenge, risk-reducing requests and B1-B4 are signed at once with the host-clock nonce, because the Kraken signature carries no timestamp and the Nonce is optional and only increasing (DOC exchange_guides_futures_rest: "Nonce is not required").

KC24. Routing ties. Append KRAKEN last: venue.routing.order [BINANCE, BYBIT, OKX, KRAKEN] (Q-KR4).

KC25. Card currency. MV28's card shows USDT balances. The Kraken card shows USD, with the line "USDT/USD = p (age)". The aggregate tile converts at p for display and conservatively for limits.

KC26. Fee source.
- MV 4.5 reads the tier from each venue's fee endpoint. Kraken's is deprecated, and the real tier needs a SPOT key.
- RESOLUTION: no spot key (Q-KR5). Use the published base tier (2.0 / 5.0 bps) until fills exist, then the per-fill ledger. Routing and P4 cost gates use max(published, measured).
- The measured rate is feeCalculationInfo.percentageFee of the history execution (history pool cost 1), cross-checked against |fee| / (qty × price) within 0.1 bps. The WS fills fee_paid is booked only after a sign test against the history row on the first fill: its doc types it as a positive float while its own example is negative (DOC futures-websocket/fills).
- A measured taker percentageFee above venue.kraken.fee_max_taker_bps (10, class H) gives BLOCKED_FEES with one NEEDS_YOU line: "the account is on the 0.25 % consumer schedule". The guard's own f_v(KRAKEN) is 0.0010, equal to that cap ([J]).

KC27. Announcements.
- MV 4.8 is keyless. Kraken's /notifications needs a key.
- RESOLUTION: keyless instrument-list diffs always (new PF_, isExpired, postOnly, suspended, maxPositionSize and margin-level changes). /notifications is a signed read after connect. Its high-priority maintenance rows (expectedDowntimeMinutes) become VenueEvent MAINTENANCE.
- Kraken's keyless maintenance advisories for futures surfaces (SystemStatus and the WS v1 systemStatus message, extended to futures_* on 2026-09-01, DOC change-log) live on the spot host api.kraken.com, which law 4 forbids. That keyless notice is FORGONE: before connect, and whenever the signed /notifications read fails, Kraken maintenance is seen only as VENUE_DOWN. No host is added.

KC28. Key lifetime. Kraken documents no expiry and no inactivity deletion. No countdown and no keepalive; authenticationError gives KEY_INVALID at once (U-KR-8 behind a Fake switch).

KC29. CredentialKind. "HMAC" is pinned as SHA-256 (K8). Append HMAC_SHA512 so vault meta never confuses a Bybit HMAC fallback key with a Kraken key.

KC30. Scope package table. scope_mv.py stays byte-identical. A new scope_kr.py holds KR_PACKAGES, KR_GRANTS = () and PINNED_KR_RESTRICTED = (). AR-MV-INDEP widens to four adapters in KR0, which edits its pin.

KC31. Tasks inside MV tasks or after them. integration put KR rows "inside MV2-MV4".
- RESOLUTION: the MV tasks are not re-scoped.
- From KR0 on, any MV task that meets a total table keyed by VenueId or ContractVenue adds a FAIL-CLOSED Kraken placeholder row (UNKNOWN verdict, NoRoute(KRAKEN, NOT_BUILT), CALC_FAILURE), with a test that it refuses.
- The KR twin that runs right after fills it. MV tasks that run AFTER their KR prerequisites cover Kraken natively (their tests parametrize over VenueId).
- The table in section 6 lists each pair.

KC32. Launch timing.
- MV said Binance never waits for the other venues' verifiers. The later rows :157 and :174 say all launch together.
- WINNER: :174. GO LIVE waits for MV-V-KR too. If Kraken alone is late, Q-KR16 asks him.

=====================================================================================================
## 4. ARCHITECTURE SUMMARY
=====================================================================================================

### 4.1 Identity

- VenueId.KRAKEN, appended. It is the account identity: one key, one multi-collateral wallet, one reconciliation, one clock estimator, one rate-pool family, one kill or pause state and one NAV ledger.
- ContractVenue.KRAKEN_PF, appended. The listing segment is "Kraken Derivatives multi-collateral linear perpetuals". Symbols ^PF_[A-Z0-9]{1,30}USD$, quoted, margined and settled in USD.
  - venue_of(KRAKEN_PF) = KRAKEN; SEGMENTS_OF[KRAKEN] = (KRAKEN_PF,).
- QuantityUnit BASE: 1 contract = 1 base unit (contractSize 1 on all 207 PF_). The size step is 10^(−contractValueTradePrecision). It may be 10 to 1,000 units (K5).
- _SEGMENT_SIZES row for KRAKEN_PF: neither contract_size nor contract_value.
- _RULES row: (KRAKEN_PF, PERPETUAL) gives CRYPTO_PERPETUAL on COIN only for the 13 crypto categories; every other category gives UNKNOWN.
- MarginModel.KRAKEN_PF. CredentialKind.HMAC_SHA512.
- VENUE_DESCRIPTORS[KRAKEN] = ("Kraken", (KRAKEN_PF,), (HMAC_SHA512,)).
- CoinKey comes from the instruments field base, which says BTC for PF_XBTUSD and is the only crypto stem/base mismatch. Non-crypto bases may carry a lowercase x (18 xStocks and Pre-IPO rows such as GLDx, TSLAx, ANTHROPICx; LIVE harden/exchange-facts/instruments.json), so the parser fails per row (family UNKNOWN), never the whole list.
  - The ticker pair "XBT:USD" and the /accounts currency "xbt" never name a coin.
  - The PnL enum says BTC.
  - Multiplier 1 on every PF_. Binance's 1000PEPE and 1000000MOG are resolved by MV2's grammar on the Binance side; Kraken's PEPE and MOG are plain.
- Reference symbol rule: unchanged (Binance USD-M first, then Bybit, then OKX, then Kraken). A Kraken-only coin (today CSPR, TREAD and ZIG, all far below the floor) is written "<COIN>USDT" by the same grammar.
- Pool settlement asset: Binance USD-M pools are USDT or USDC; COIN-M pools are coins valued at the index (unchanged); Bybit and OKX USDT; Kraken "USD" (one pool per account: the flex wallet).

### 4.2 Packages and files

L0 (src/trader_domain; pure, Decimal, Fraction oracles in tests):

| File | Kraken content | Task |
|---|---|---|
| venues.py, contract_family.py (edit) | the 4.1 members and rows | KR0 |
| settlement.py (NEW) | SettlementAsset {USDT, USDC, USD}; SettlementQuote {usdt_usd, source, as_of_ms}; FxRole {EQUITY, EXPOSURE, LOSS, REFERENCE, FLOW} (REFERENCE and FLOW use the EQUITY factor in core, 4.4); to_aggregate_unit; BasisState {OK, TWO_LEG_BLOCKED, EXTREME, UNKNOWN}; basis_state with hysteresis | KR1 |
| risk_inputs.py, risk_money.py, venue_liquidation.py, risk_codes.py (edit) | the KRAKEN_PF segment rule row; the USD pool; MarginModel.KRAKEN_PF terms; kraken_isolated_line; appended codes | KR1 |
| xv.py (NEW) | cross-venue kernels: fx_log_ratio, rolling-median baseline, deviation z, executable gap g, two-leg round-trip cost C_rt, liquidation-burst flag, leader of a move, funding per hour | KR2 |
| coin_map.py, venue_keys.py, venue_status.py, venue_routing.py | Kraken rows: alias check on FX-adjusted prices; judge_kraken; VENUE_LINKS row; E3 and premium through xv.deviation | KR3 |
| ws_book.py | KrakenBookSync | KR5 |
| announcements.py | Kraken event kinds | KR11 |
| risk_aggregate.py | conversion of USD pools and exposures; the component conversion of collateral rows (a USDT row counts as its USDT quantity after the haircut, 4.4); the reference capital booked in the aggregate unit; the basis latch scope | KR12 |
| two_leg.py | SettlementAsset per leg; max_adverse_widening; hourly funding re-evaluation for a Kraken leg | KR13 |
| venue_profile.py | the KRAKEN profile row | KR18 |

Application layer:

| Package / file | Content | Task |
|---|---|---|
| trader/adapters/kraken/{settings, endpoints, budget, outcomes, parse_instruments, parse_market, market_client, history_reads, stream_catalog, stream_codec}.py | public REST and WS reads | KR6 |
| trader/adapters/kraken/key_reads.py | v3/check, accounts, preferences, notifications (signed reads through gate.read) | KR7 |
| tests/contract/venue/kraken_{venue,server,wire_facts,faults}.py, test_fake_fidelity_kraken.py, test_fake_determinism_kraken.py (new files only) | FakeKraken | KR8, KR14 |
| trader/marketdata/venue/ (config), scan poller rows | the Kraken hub instance, SettlementQuote publisher | KR9 |
| trader/intel/xv_monitor.py | runtime XV snapshots (1 s; 250 ms for armed coins), recording | KR10 |
| trader/adapters/kraken/announcements.py | instrument diffs and /notifications | KR11 |
| src/trader_safebox/venues/kraken.py, data/allowlist/kraken.json (enabled, with its constants block), sign/kraken.py (SI4 per [J]), guard view, market and rule rows, B1-B4 forms, gate/replace_stop.py Kraken form, gate/clock.py and consent rows, relay rows, mail templates | the safe-box side | KR15 |
| trader/adapters/kraken/{trade_endpoints, trade_face, recon_reads, parse_trade}.py, write outcomes | the trade face through gate.write | KR16 |
| trader/adapters/kraken/user_stream.py | private WS feeds relayed by sbox | KR17 |
| trader/adapters/kraken/mode_setup.py | PUT pnlpreferences symbol=s, USD, per traded symbol before its first entry, while that symbol is flat (KC6) | KR19 |
| trader/intel/route.py (rows), P10 fast-path gate | four-venue routing and the SL-C12 arm | KR21 |
| lab importer and BT-9 / BT-10 rows | Kraken data and costs; SL-C10..C12 specs | KR22 |
| dash Exchanges page, safe-box wizard rows | ten buttons, Kraken card, "فروق الأسعار" panel | KR23 |
| drill row and verifier row | DR-9-V Kraken and MV-V-KR | KR24 |
| src/trader/agent/brain/pack.py (built by B8) | the XV block | KR25 |

### 4.3 What runs where (router CCR2116)

- trader-vps, core (uid 1001):
  - the Kraken LinearVenueHub instance (WS ticker for the watch set; book for at most 10 armed or held symbols);
  - the Kraken scan poller (/tickers and /instruments/status every 60 s, keyless, on trader-vps's egress; see the egress note below);
  - the XV monitor;
  - routing;
  - the Kraken rows of RiskEngine and ExecEngine.
  Core holds no secret after SI9.
- trader-sbox (uid 1010):
  - the Kraken signer;
  - the allow-list, guard and journal;
  - the private WS to futures.kraken.com/ws/v1 (challenge signed inside, frames relayed to core);
  - the guard's own Kraken signed reads (v3/check, accounts, openpositions, openorders, leveragepreferences, account-log) and its own keyless reads (PF_USDTUSD, instruments, instruments/status);
  - egress through the fixed-IP relay (84.8.101.215).
- trader-brain: no key. A best-effort RouterOS tls-host reject for kraken.com, *.kraken.com and *.cryptofacilities.com (Kraken Futures' former domain); the real control is that brain code has no Kraken host (LA-KR2).
- Router recorder (/data/recorder) and archive (/data/archive): RC-KR2 to RC-KR4, keyless, inside trader-vps.
- Egress note (LIVE 2026-10-16, RECOMMENDATION R4; si-design 4.1): until the SI9 kit, the rule src-address=172.31.0.2/32 lookup via-exit covers the WHOLE trader-vps container, so core's keyless reads, the recorder, the archive and RC-KR1 leave through the fixed-IP relay. The SI9 kit removes that rule (si 4.1: "the existing relay rule for 172.31.0.2/32 ... is REMOVED in the same kit (do-not-run-before-SI9)"; C-SB20 proves it at SI9 acceptance). From then on trader-vps, Kraken's keyless reads, the recorder and the archive included, leaves only on the home line, and only trader-sbox uses 84.8.101.215. Kraken adds no route of its own. Every Kraken signer runs in sbox, created by that same kit, so core's keyless traffic and sbox's signed traffic never share an IP while anything is signed for trading (the read-only RC-KR1 check key before SI9 makes no entry).
- Nothing runs off the router. Co-location and the direct-access host are institutional products and are not used.

### 4.4 Money math across USD and USDT (binds P4 R5-R14 and MV14; P4 AMENDMENT 9)

Venue layer on Kraken. No conversion: equity, notional, fees, funding and PnL are all USD, and every P4 fraction is unit-free.
- wallet_balance := flex.collateralValue (haircut applied);
- margin_balance := flex.marginEquity;
- available := flex.marginEquity − flex.initialMarginWithOrders (equals flex.availableMargin while no order rests; DOC get-wallets: availableMargin deducts the initial margin of positions only);
- E_kr = min(collateralValue, marginEquity), the existing R7 rule.
- portfolioValue and balanceValue are display only. Currency rows {quantity, value, collateral} are kept for the haircut line on the card.
- COMPUTED example: 200 USDT at p = 0.99864 is 199.73 USD of value, and 198.73 USD of collateral after a 0.5 % haircut. E_kr = 198.73 USD. The haircut is never a constant in code: it is read live as collateral/value, and D6 records it. 0.5 % is Kraken's published USDT haircut for the derivatives multi-collateral wallet (DOC support 4843323030164 "Derivatives Collateral Currencies"; Kraken blog "New collateral options & updated haircuts for derivatives trading"); the 2 % of the Unified Wallet FAQ applies only under the Unified Wallet, which is refused (U-KR-8).
- Unified Wallet: the model holds only on Kraken's default separate wallets. On a Unified Wallet account every spot stablecoin balance would become collateral, so E_kr and every percentage limit would scale with his Kraken savings. KR1 AccountModes.unified_wallet refuses entries (U-KR-27).

Aggregate layer. The unit stays USDT, so the three USDT venues are byte-identical (MVP-7). Only USD pools and USD-denominated exposures and losses convert, with p = USD per USDT from PF_USDTUSD indexPrice, through conv:
- conv(x) for equity: x × min(1, 1/p); for exposure and loss: x × max(1, 1/p);
- Kraken's equity by component (a USDT collateral row is USDT, whatever Kraken reports it as in USD): E_kr_agg = A + conv(E_kr − C_usdt), where:
  - A = Σ over USDT rows c of quantity_c × (collateral_c / value_c), the USDT amount after the live haircut. It needs no p, so neither a depeg nor a stale p touches it;
  - C_usdt = the sum of those rows' collateral_c (USD);
  - the residual E_kr − C_usdt (the USD row, plus min(0, marginEquity − collateralValue), which holds open losses and accrued funding; all USD) is converted by conv with the EQUITY factor when ≥ 0 and the LOSS factor when < 0;
  - with USD collateral (the Q-KR2 option) A = 0 and the whole E_kr converts by conv;
  - COMPUTED (.cache/kr-design/harden2/refute-QR2-07/check.py): three USDT venues at E 291 of R 600, Kraken flat on 191.2 USDT at a 0.5 % haircut, R_kr_agg 199.00: A = 190.24 USDT and T = 291 + 190.24 − 0.6 × 799.00 = 1.84 at p 0.95, 0.98, 0.99864 and 1.02. Under the round-1 rule (all of E_kr × min(1, 1/p)) T fell to −1.80 in core and −4.23 in the guard at p 0.98 with no USDT lost, a false all-venue FLATTEN;
- reference capital and flows: R_kr_agg is booked in the aggregate unit and never revalued. Each Kraken flow F_agg is the change it makes in E_kr_agg at that instant: a USDT row's flow is its quantity change × (collateral/value); a USD flow is conv(F); R_kr_agg += F_agg. The venue ledger keeps F and R_kr in USD (F = the change it makes in collateralValue after the haircut, never the deposited quantity and never portfolioValue). NAV, drawdown and R − E are therefore flow-neutral (MV NavLedger law, MVP-6), and a later move in p is never a flow;
- p older than risk.inv.settlement.quote_max_age_ms (120,000), or missing: conv uses the worst case within risk.limits.settlement.max_usdt_usd_basis b (0.02), or the last fresh quote p_last if that is worse: equity × min(1/(1+b), min(1, 1/p_last)) and exposure and loss × max(1/(1−b), max(1, 1/p_last)). A is unaffected. UNKNOWN then returns to the state held before staleness, with its hysteresis;
- the worst-case FX factor applies only to approvals and to new-risk headroom (KR12's aggregate caps and the guard's G9 headroom). The total-loss trip and any FLATTEN are judged at p_last, the last fresh p, whatever its age; if no fresh p has been seen since start, at par (1:1, the pre-Kraken rule). A trip that holds at p_last still fires; a trip that holds only under the worst case does NOT fire. While the worst case would cross and p_last does not, entries on all venues stay blocked through the headroom and NTC.SETTLEMENT_FX_UNKNOWN, an URGENT e-mail is sent, and the block clears by itself once p is fresh (the MV :395 rule: an estimate may set entry latches, never FLATTEN or a total-loss trip).
- A stale p is NOT an estimated term in the GV-0 sense while E_kr itself is fresh: the total-loss verdict, the guard's G11 Total and their FLATTEN or B2 are judged at p_last and fire when they hold there (the 60-min change of p has p99 2.1 bps, so p_last is a sound value). A stale E_kr (Kraken's own view stale) remains a GV-0 estimate and never trips. Core and the guard use this same sentence ([J] Over all venues).
- Display uses p itself and always shows its age.

Basis state (hysteresis, one level at a time: EXTREME clears to TWO_LEG_BLOCKED after risk.inv.settlement.clear_s (3,600) with |1 − p| < 0.01, and TWO_LEG_BLOCKED clears to OK after clear_s with |1 − p| < 0.005; the clock restarts whenever |1 − p| is at or above the half):

| State | When | Effect |
|---|---|---|
| OK | abs(1 − p) < 0.01 | none |
| TWO_LEG_BLOCKED | abs(1 − p) ≥ risk.limits.settlement.two_leg_max_basis (0.01) | no NEW TWO_LEG plan mixing USD and USDT legs (NTC.SETTLEMENT_BASIS_TWO_LEG); open ones keep their own exits, including the raw-ratio adverse exit (KC12 ii); an OPEN mixed pair of any lineage also closes both legs on entering TWO_LEG_BLOCKED or EXTREME (not on UNKNOWN, which follows two_leg.unknown_hold_s) |
| EXTREME | abs(1 − p) ≥ risk.limits.settlement.max_usdt_usd_basis (0.02) | also no NEW Kraken entry (RISK.SETTLEMENT_BASIS_EXTREME); protection on; IMMEDIATE e-mail (sent whether Kraken trades or not; it lists each venue's USDT balance and its USD value at p, and says only he can convert or withdraw) |
| UNKNOWN | p stale (both sources, KC9) | aggregate approvals and headroom use the worst case (or p_last if worse); trips and FLATTEN use p_last; Kraken entries and new mixed two-legs refused with NTC.SETTLEMENT_FX_UNKNOWN |

Measured: the 7-day range was −7.3..−15.5 bps and the 60-min change has p99 2.1 bps (quant-xarb F14), so 100 bps is a real event.

- The total-loss stop sums R in the aggregate unit. Kraken's R_kr stays in USD at the venue layer; the aggregate uses R_kr_agg, booked at each flow and never revalued (above).
- The ladder rule "1,000 USD per account" (readme :164) compares Kraken's USD directly. E_kr moves with p and the haircut, so near 1,000 USD an FX move alone can switch the fraction between the full balance and 10 % (COMPUTED: 1,010 USDT is 1,003.58 USD at p 0.99864 and 999.93 at p 0.9950). Q-KR19 proposes a band for every venue (the ladder starts at 1,000; the full balance returns only below 950), handed to the P4 owners in [B].

Kraken-specific risk rows:
- Liquidation line kraken_isolated_line (ESTIMATE until P5 H5-07 compares it with the open_positions feed's liquidation_threshold within 0.5 %):
  - C = isolated margin + extra; m = mmr_band + f_taker;
  - long LP = (Q·EP − C) / (Q·(1 − m)); short LP = (Q·EP + C) / (Q·(1 + m));
  - tiers on a USD NOTIONAL basis (numNonContractUnits) with no deduction, from marginSchedules[venue.kraken.platform].retail when the instrument carries a schedule for his platform, else from the top-level retailMarginLevels. The difference is large (LIVE PF_XBTUSD: retailMarginLevels IM 0.01 / MM 0.005; europa.retail 0.10 / 0.05; dlt.retail 0.50 / 0.25); payward_digital_solutions, the expected platform (U-KR-7), has no explicit schedule today.
  - COMPUTED golden: long 0.0006 BTC at 81,871.5, L 5, C 9.8246, m 0.0055 gives LP ≈ 65,859.
- Partial liquidation starts at maintenance (DOC Liquidation FAQ 4402283092244, partial since 2026-03-26), so the line is conservative. Full liquidation fee = 50 % of the contract's minimum maintenance margin (BTC 0.25 % of notional).
- Isolation caveat, stated plainly: Kraken's isolated mode shares one wallet. A collapse of the collateral's value liquidates isolated and cross alike (DOC Liquidation FAQ). With USDT collateral that needs a USDT drop, which is exactly what the EXTREME latch watches.
- Funding of isolated positions is taken from the general wallet (DOC S-MARGIN). So R9 uses one rule (also [B] R9): available = the venue-layer available − Σ over open Kraken positions of max(0, side × r_h) × N_mark × venue.kraken.funding_reserve_h (24, class C), where r_h is the larger adverse of relativeFundingRate and relativeFundingRatePrediction per hour (REST /tickers; WS ticker relative_funding_rate and relative_funding_rate_prediction). COMPUTED from the LIVE 2026-10-16T03:51:10Z row: a PF_XBTUSD long of N 49 USD reserves 24 × 1.91e-05 × 49 ≈ 0.022 USD (the absolute fundingRatePrediction 1.5668 would reserve 1,842 USD).
- instruments/status:
  - experiencingDislocation gives RISK.INSTRUMENT_DISLOCATED, for entries only;
  - extremeVolatilityInitialMarginMultiplier > 1 multiplies IM, so it can only lower leverage.
- maxPositionSize, maxOpenInterestUsd and maxOpenInterestShare cap the approved quantity: RISK.VENUE_POSITION_CAP, appended.
- Minimums: size step only; no minimum notional is documented. The sendStatus tooManySmallOrders is mapped as rejected; the 8 USD drill entry (KR24 D2) shows whether any hidden minimum exists.
- BTC at 200 USD: the cap 0.25 × E is about 50 USD, so 0.0006 BTC ≈ 49 USD fits on Kraken (and on OKX). Binance and Bybit stay SIZE_BELOW_MINIMUM (MV K6).

### 4.5 Funding, fees and costs

- Funding model per venue: {DISCRETE(interval from data), CONTINUOUS_HOURLY}. Kraken PF_ is CONTINUOUS_HOURLY:
  - the rate is known an hour ahead (the mean of the middle 30 of 60 minutely premiums, divided by n = 8, capped at the instrument's maxRelativeFundingRate (and minRelativeFundingRate where present), no interest term). The cap is per instrument: 0.5 % per hour on 197 of the 207 PF_ today, 1-2 % per hour on PF_ACEUSD, PF_KAIAUSD and PF_KAITOUSD (LIVE harden/exchange-facts/instruments.json). KR6 keeps both fields; worst-case funding and the reserve use them, never a constant;
  - it accrues pro rata as unrealised PnL and settles hourly or when the position changes (DOC 4844359082772, updated 2026-10-02; LIVE fundingRateCoefficient 8 on all 207);
  - funding_paid(H) = Σ_hours relativeFundingRate_h × notional × overlap fraction;
  - loss per unit on CONTINUOUS_HOURLY (R9 builds CostTerms; loss_per_unit's code is unchanged, so the P4 R0-R4 goldens stay byte-identical): funding_rate = the larger adverse of relativeFundingRate and relativeFundingRatePrediction (REST /tickers; WS ticker relative_funding_rate and relative_funding_rate_prediction), per hour, each capped by the instrument's maxRelativeFundingRate and minRelativeFundingRate; funding_intervals = venue.kraken.funding_risk_h (24, class C), the wall-clock horizon of P4's 3 × 8 h. risk.inv.funding_intervals (3) applies to DISCRETE models only. The planned hold is not added, exactly as DISCRETE's n_fund ignores it;
  - PM-6 on CONTINUOUS_HOURLY (P10 AMENDMENT 4): at each hourly rate publication (WS next_funding_rate_time), F = the adverse funding paid since entry (account-log funding rows plus open_positions unrealised funding) + max(0, side × r_next) × N_mark, where r_next = the larger adverse of the just-published relative_funding_rate (the rate of the coming hour) and relative_funding_rate_prediction, from the WS ticker, else from REST /tickers (relativeFundingRate, relativeFundingRatePrediction), both capped by maxRelativeFundingRate and minRelativeFundingRate. ExitEngine CLOSEs (SYSTEM, reduce-only) when F ≥ manage.funding.phi_hard × R_usd (0.25). The pre-funding entry wait (T_f + 5 s) and the T_f − tau_f CLOSE test do not apply. Funding never widens a stop. A per-payment test would never fire on Kraken (the largest single hour in the LIVE NEAR event is 0.125 R).
- fundingRate and fundingRatePrediction (WS funding_rate and funding_rate_prediction) are ABSOLUTE (USD per contract per hour) and equal the relative value × the index at calculation time (DOC get-tickers: "fundingRatePrediction: The predicted absolute funding rate"; LIVE PF_XBTUSD 1.5668 against relativeFundingRatePrediction 1.91e-05, PF_DOGEUSD 1.70e-06 against 2.08e-05). The program never uses them as a rate. They are a logged cross-check only (NTC, never a gate or a refusal), because the index moves between calculation and now.
- A WS perpetual ticker frame without relative_funding_rate or relative_funding_rate_prediction means 0.0 (DOC futures-websocket/ticker: "If zero, field is not populated"), not stale. A REST row without relativeFundingRatePrediction uses relativeFundingRate alone.
- The WS ticker's next_funding_rate_time is an absolute epoch in ms (LIVE), not "time until" as the doc says.
- Fees: published base tier, maker 2.0 and taker 5.0 bps, then the fill ledger (KC26). Liquidations are taker for the liquidated party.
- Cost rows for routing and BT-9 (bps; LIVE medians over 130 snapshots, quant-xarb F13b):

| Coin | Kraken spread | Binance / Bybit / OKX spread | Two-leg round trip Kraken × Binance (4 takers plus both spreads) |
|---|---|---|---|
| BTC | 0.12 | 0.01 | 20.1 |
| ETH | 0.41 | 0.04 | 20.5 |
| SOL | 0.95 | 0.95 | 21.9 |
| XRP | 0.75 | 0.75 | 21.5 |
| BNB | 0.69 | 0.14 / 0.14 / 1.37 | 20.8 |
| DOGE | 1.23 | 1.23 | 22.5 |
| LINK | 2.42 | 0.81 | 23.2 |
| HYPE | 3.5 | 0.12 | 23.6 |
| ZEC | 4.5 | 0.08 | 24.6 |
| ADA | 4.4 | 4.4 | 28.7 |
| NEAR | 6.9 | 1.9 | 28.8 |
| TAO | 9.5 | 0.35 (OKX 3.5) | 29.8 |
| STRK | 11.8 | 1.18 | 33.0 |

- The BNB row is the reviser's re-read of quant-xarb snaps.jsonl (150 snapshots); the other rows are F13b.
- Single-venue Kraken round trip at Tier 1, taker both sides plus spread (= 10 + the Kraken spread of the table): BTC 10.1, ETH 10.4, SOL 11.0, XRP 10.8, BNB 10.7, DOGE 11.2, LINK 12.4, HYPE 13.5, ADA 14.4, ZEC 14.5, NEAR 16.9, TAO 19.5, STRK 21.8 bps. Maker both sides: 4.0 bps plus adverse selection. KR22 seeds L8 from the table, never from a separate line.
- Honest routing expectation: Kraken wins BTC and ETH sizes the others cannot reach, and rarely anything else. Its alt spreads are about 4 times the others' (median 3.2 against 0.75 bps over the 13).

### 4.6 Orders on Kraken (P5 AMENDMENT 6; SAFE BOX rows in [J])

VenueCapabilities(KRAKEN):

| Field | Value |
|---|---|
| margin_mode_scope | PER_SYMBOL (leverage preference) |
| ack_semantics | SYNC_STATE (sendStatus plus orderEvents in the response) |
| attached_stop | NONE (protect-first after the fill) |
| conditional_store | SAME_STORE: triggers appear in /openorders as stop and take_profit and in /api/history/v3/triggers (UNVERIFIED U-KR-9) |
| qty_unit | BASE |
| price_band | COLLAR: limit and taker prices within 20 % of mark; mkt is an IOC with 1 % protection |
| gtd | NONE (processBefore is a request deadline, not an order lifetime) |
| post_only_tif | "post" |
| dead_man | NEVER_WIRED |

Mapping from the P5 vocabulary:
- Leverage first: PUT leveragepreferences {symbol, maxLeverage = the P4 chosen leverage}. Only while that symbol has no position and no open order (Kraken: "margin mode can only be set before opening a position"). Kraken refuses leverage and margin-mode writes while the ACCOUNT has any request held by maker protection, on any market, and trigger-fired orders can be held noticeably longer than makerProtectionMillis (DOC maker-protection guide). So no leverage write while any own non-post-only request or own trigger on ANY maker-protected market (makerProtectionMillis > 0) is unresolved, nor within 150 ms of one; a refused write is retried after the next own order resolves. Read back with GET leveragepreferences.
- An ENTER on a symbol with no preference (that is, CROSS) is refused: RISK.ACCOUNT_MODE_UNSUPPORTED. Never cross (MV Q7).
- Entry: orderType ioc with limitPrice capped inside the collar and his 15 bps slippage cap. post (GTX) only after the drill (U2). lmt with the engine's own time-to-live.
- Protective stop: stp, stopPrice, triggerSignal mark, reduceOnly true, no limitPrice and no limitPriceOffset* (market on trigger). Never placed without reduceOnly.
  - A triggered stp without limitPrice becomes a market order (DOC send-order), and Kraken's market order is an IOC with 1 % price protection, so in a fast move the remainder may be cancelled (U-KR-28; FakeKraken STOP_TRIGGER_MKT_IOC_1PCT, default ON). Core and B1 therefore treat "trigger event seen and the position still open" as PROTECT_MISSING at once: an ioc reduceOnly at the collar edge.
- TP: take_profit, triggerSignal mark, reduceOnly.
- Trailing: trailing_stop with triggerSignal mark, trailingStopMaxDeviation and trailingStopDeviationUnit PERCENT, reduceOnly, ADDITIONAL to the fixed stop (si 4.6: "trailing_stop requires triggerSignal=mark and never counts as cover"; an omission is refused by G1) (P5 AMENDMENT 1). Kraken allows at most 50 active per account (DOC trailing-stop-orders); the bot keeps at most venue.kraken.trailing_max 30 (C).
- Tightening or resizing a stop: REPLACE, never edit (P5 5.2 "place-new, verify, cancel-old"; G14; P5 "a protective or reduce-only order is never amended; it is replaced"). Kraken's edit-order reference makes limitPrice mandatory when the edited order is an stp, as its worst fill price (DOC edit-order; U-KR-25), so an edit would either be refused or turn the market stop into a stop-limit that can skip a gap.
  - It is ONE core call, gate.replace_stop {KRAKEN, cancel_client_id = the old stp's cliOrdId, new_stop} (si G14 (6); P5 AMENDMENT 5 E12 "a move of protection uses gate.replace_stop"), never a sequence of gate.write calls. Inside sbox ([J] row RS-KR):
    - (1) KR-W1 sendorder stp, reduceOnly=true, triggerSignal=mark, stopPrice=new, no limitPrice and no limitPriceOffset*, size at least the position, with a new cliOrdId, role stp (P5 ownership grammar);
    - (2) sbox sees it live, from sendStatus placed in its own signed response or on its own open_orders stream, and confirms by POST orders/status within protect.verify_deadline_ms;
    - (3) only then KR-W3 cancelorder of the old stp by cliOrdId. G14 passes because a verified stop at an equal or tighter price now covers the position.
    - If (2) times out, sbox does not cancel: it answers REPLACE_UNVERIFIED and keeps both stops (overlapping reduce-only stops are harmless, P5 N5); core re-reads.
    - If the placement in (1) fails, sbox reads the open orders once and adopts an own stop at or tighter than S*_pos that covers the whole quantity (MOVE_NOT_APPLIED, no close); otherwise it closes with the B2 collar ioc, never mkt, and B1 covers any remainder ([J] RS-KR, as the SAFE BOX round 2 wrote it).
  - Core's own stream-and-REST verify is its post-check.
  - Whether two reduce-only stps can coexist on one Kraken position is U-KR-30 (FakeKraken switch TWO_STOPS_COEXIST, default true, the switch name si 6.C uses for MV29 D4). The cancel-first branch of RS-KR stays OFF for KRAKEN until D4 observes a refusal status. A core-sent plain cancel of the only stop is never part of a move: G14 (3) would class it RISK_INCREASING.
  - Cost: 20 units from the reduce lane of 75 per 10 s.
- editorder is used only for own lmt and post entries (re-checked as risk-increasing) and for a trailing_stop's deviation.
- Cancel: cancelorder by cliOrdId.
- Emergency close: ioc reduceOnly with limitPrice at mark ± min(0.20 − venue.kraken.collar_margin, his emergency band), rounded to tickSize toward the mark (a sell up, a buy down), with collar_margin 0.02 (C), so the limit sits at 18 % at most: Kraken rejects crossing limits more than 20 % from a mark that keeps moving (DOC support 360031471211; outsidePriceCollar). On outsidePriceCollar it re-prices from a fresh mark at once, with one retry, then the next tick.
- cliOrdId: the P5 AMENDMENT 4 grammar (32 dash-free characters). The REST maximum is 100 characters, but the charset is undocumented and the WS docs call it a UUID: U-KR-5, settled by drill D1 before any entry.
- Self-trade: the strategy (default REJECT_TAKER, DOC) is read at connect and shown; no write. A non-default value is a WARN line in the check. On maker-protected markets a released taker cancels our own resting order that it would match, overriding REJECT_TAKER (DOC maker-protection guide), so the trade face never places a risk-increasing taker on a symbol where it has a resting own lmt or post order. A risk-reducing taker there (the emergency close, the PROTECT_MISSING ioc, a reduce-only close of a mixed-pair exit) first cancels the own resting lmt or post order on that symbol (a cancel is risk-reducing) and then is sent at once; it never waits.
- processBefore, when sent, is at least makerProtectionMillis + 100 ms in the future (DOC: it must exceed the hold window).
- Maker protection holds non-post-only placements, never post-only placements or cancellations; the window is published per market as makerProtectionMillis (20 ms at launch, capped at 100 ms; at most 250 requests held at once per account; DOC maker-protection guide). A non-post-only limit order cancelled during its hold becomes immediate-or-cancel and can still fill at its release time (press reports of the 2026 rollout; U-KR-21). So on a market with makerProtectionMillis > 0, a cancel acknowledged within makerProtectionMillis + 50 ms of the order's placement is not final: the order is reconciled (fills and POST orders/status) for makerProtectionMillis + 1 s before its slot is free. At most 200 own requests are kept held at once. The rollout is still widening, so a makerProtectionMillis appearing on a traded symbol is a KR11 OTHER event that re-arms these rules for that symbol.
- Outcome classes (DOC send-order status enum, LIVE error shapes). Rule: result "success" means only that the request was parsed; the class comes from sendStatus.status and orderEvents.

| Class | Kraken values |
|---|---|
| accepted | placed, partiallyFilled, filled, edited, cancelled (for cancels) |
| rejected, resend after fixing | invalidPrice, invalidSize, tooManySmallOrders, insufficientAvailableFunds, wouldCauseLiquidation, maxPositionViolation, outsidePriceCollar, wouldIncreasePriceDislocation, postWouldExecute, iocWouldNotExecute, selfFill, wouldNotReducePosition, marketIsPostOnly, fixedLeverageTooHigh, wouldProcessAfterSpecifiedTime, cannotEditTriggerPriceOfTrailingStop, cannotEditLimitPriceOfTrailingStop, orderForEditNotAStop, editAlreadyHeld |
| state conflict, query by id | clientOrderIdAlreadyExist, notFound, orderForEditNotFound, and iocWouldNotExecute ON AN EDITORDER (the held edit was applied as immediate-or-cancel and the rest removed, DOC edit-order) (POST orders/status by cliOrdId) |
| alarm and HALT | authenticationError, accountInactive, invalidAccount, HTTP 403 code 95 (ContractAccessForbidden), clientOrderIdInvalid, clientOrderIdTooBig, invalidDomainConfiguration, a second nonceBelowThreshold or nonceDuplicate |
| rate | apiLimitExceeded, tooManyOrders, HTTP 429 |
| indeterminate | HTTP 5xx, timeouts, "Server Error", "Unavailable", unknownError, marketUnavailable, and any unknown status |
| venue not trading | marketSuspended, marketInactive |

- REST errors come in five shapes, and the parser accepts all five:
  - {"result":"error","error":"..."};
  - {"status":"BAD_REQUEST","result":"error","errors":[{"code":n,"message":...}]};
  - 404 {"status":"NOT_FOUND"};
  - plain text from charts;
  - the history service's rate limit: HTTP 429, text/plain, with header rate-limit-reset in seconds (DOC get-account-log RateLimited); rate class, retried after that many seconds.
- WS errors arrive as {"event":"alert","message":...}.
- Since 2026-05-18 several order and position enums (direction, orderType, trigger fields) may return "unknown" (DOC change-log). The parsers map "unknown" to INDETERMINATE for recon, with a fixture per field.
- Recon reads:
  - accounts, openpositions, openorders (open orders AND triggers; both must succeed), fills only WITHOUT lastFillTime (cost 2; with it the cost is 25), filtered client-side by fillTime;
  - POST orders/status by cliOrdId (open or ended within 5 s);
  - history executions and triggers;
  - account-log (funding, fees, conversions, liquidation) on the history pool (100 tokens per 10 min), always sort=asc, from = the last booked integer id + 1 (never booking_uid, which is a UUID), count=25 (cost 1; the default count 500 costs 3, the default sort is desc), paged until a page returns fewer than 25 rows: at most every 300 s and after fills. When the budget stops a catch-up, the last booked id stays at the last row actually read. The governor caps history reads at 50 tokens per 10 min; beyond 15 fill-triggered history reads per 10 min, the WS fills and account_log feeds are the source and REST history runs only on the 300 s cadence (each trade writes a balance row and a position row, so 13 fills are 26 rows).
- Exchange-generated ownership comes from fillType {liquidation, partialLiquidation, assignor, assignee, unwindBankrupt, unwindCounterparty} and the order types Liquidation, PartialLiquidation, CoveredLiquidation, Assignment, Unwind, Termination and Block.
- Rate lanes (G13): 500 cost per 10 s documented, product 250, of which 75 are reserved for reduce, cancel and stop.
  - Costs: sendorder, editorder and cancelorder 10; accounts, openpositions and openorders 2; fills 2 (25 with lastFillTime, never used); orders/status 1; GET and PUT leveragepreferences 2 and 10. History pool: executions and triggers 1 each; account-log 1 for count 1-25, 2 for 26-50, 3 for 51-1000, 6 for 1001-5000, 10 above (DOC ratelimits).
  - At 250 per 10 s that is about 2 single orders a second sustained, ample for his size.
  - Rate-limit scope (key, account or IP) is U-KR-11. The governor assumes per-IP and counts every signed Kraken call from the relay IP. Public endpoints have no cost (DOC ratelimits). After SI9 only sbox uses the relay IP (si 4.1), so this pool carries sbox's traffic alone.

### 4.7 Keys, the check, intake and permissions

- Kraken issues the key; the program cannot generate it. Intake is the SEALED form with two values on the safe-box page (si-design 4.4 key verbs):
  - the API key (public);
  - the private key. Leading and trailing whitespace is trimmed. A space or newline inside the key is refused with the Arabic line "انسخ المفتاح الخاص مرة أخرى كاملاً في سطر واحد". The key must then decode as strict standard base64 (validate=True, length divisible by 4, padding optional). Kraken's DOC examples are 88 characters with no padding, 66 bytes (the WS sign-challenge example; the 87-character REST example is not valid base64). No exact length is pinned: a decoded length outside 60..96 bytes is refused with the same copy-again line, which catches a truncated copy and the 42-byte public key pasted into the wrong field. If the API key field holds a value that decodes to 60..96 bytes while the secret field holds one under 60, the line is "الحقلان معكوسان". The shape check only catches paste mistakes early; A1's signed v3/check is the only proof that a secret is valid (authenticationError gives KEY_INVALID). The 60..96 band is a class C constant, never AI-writable; U-KR-26 settles the real length.
- Vault: venue_kraken_api_key and venue_kraken_secret (+ _next). The meta record holds no secret: {HMAC_SHA512, masked key, fingerprint, createdAt, allowedCidrBlocks, accountUid masked}.
- judge_kraken (KR3), a truth table over general × transfer × CIDR:
  - trade iff general = FULL_ACCESS;
  - transfer ≠ NO_ACCESS is FAIL (HUMAN; C26 pauses entries on every venue);
  - the IP binding (the same text as [J] G2 and KR3; identical to si-design 4.5 ATK-10 "Any entry other than the fixed relay IP/32, or an unbound key, is a FAIL (no longer a WARN) on every venue"):
    - parse the list: L = {ip_network(b, strict=False) for b in allowedCidrBlocks} (a bare 84.8.101.215 counts as /32); any entry that does not parse makes the verdict UNKNOWN, so FAIL;
    - PASS only when L == {venue.fixed_ip/32} (class H, 84.8.101.215) AND the legacy allowedCidrBlock is null or equals 84.8.101.215/32 (si 4.5 and 6.D state the same rule over the SAFE BOX's pinned set RELAY_IPS, today {84.8.101.215}, changed only by his act);
    - everything else is FAIL with the Arabic line "المفتاح مقيّد بعناوين أخرى غير 84.8.101.215: احذفه وأنشئ مفتاحاً مقيّداً بهذا العنوان وحده": another /32, any wider IPv4 range whether or not it contains the fixed IP, any IPv6 block, an empty list (even when the legacy field holds the fixed IP), a legacy value other than the fixed IP. Each listed range may use the key, so [84.8.101.215/32, 128.0.0.0/1] would let about 2.1e9 IPv4 addresses use a Full Access key;
    - there is no unbound option (si ATK-10); sbox's own read at activation is authoritative and core's judge_kraken mirrors it;
  - READ_ONLY general is FAIL with "make a Full Access key";
  - UNKNOWN is never PASS;
  - no expiry field.
- The check before save (readme :162), all reads. Before key.activate the candidate key exists only in sbox, so A1-A5 and A7 run in sbox (the key.check verb on web.sock, si 4.4; KR15 files); A6 and mode_setup run in core after key.activate:
  - A1: v3/check (permissions, CIDR, createdAt) and a signed accounts read;
  - A1b: clock in step (sbox side, its own Kraken clock row, [J] Clock): |offset| from the serverTime of the A1 responses ≤ KRAKEN_CLOCK_MAX_UNCERTAINTY_MS and the sample at most KRAKEN_CLOCK_MAX_AGE_S old (kraken.json constants; readme :162 "the clock is in step", which on Kraken a working signature does not prove, because the nonce has no time window). Core's venue.kraken.clock_alarm_ms stays core's own K3 alarm (KR18);
  - A2: judge_kraken;
  - A3: account fingerprint = hash(accountUid), shown masked;
  - A4: modes:
    - pnlpreferences read: accountWidePnlCurrency and preferences. A non-USD account-wide value, or an override on a market the bot does not trade, is a NOTE and never blocks, with the Arabic line "عملة الربح العامة في حسابك ليست USD: سيضبطها البرنامج على USD لكل عقد قبل أول صفقة فيه". No account-wide switch is promised (none is documented); mode_setup writes per symbol (KC6);
    - leveragepreferences listed; self-trade-strategy read;
    - the account platform: no documented read names it (DOC get-wallets, check-v3-api-key and get-instruments have no account platform field; the get-trading-instruments schema is unverified). If a field of GET trading/instruments (or accounts) found by RC-KR1 change 8 names it, it must equal venue.kraken.platform, else RISK.ACCOUNT_MODE_UNSUPPORTED. Otherwise U-KR-7 is UNVERIFIED: never a refusal by itself, but Kraken's VenueLicence (DR-9-V) needs U-KR-7 VERIFIED by KR24 D2, so no non-drill entry is sent before D2 passes. KR7 also records, as a diagnostic only, whether the accessible set holds a market whose public platformsPermitted is exactly [venue.kraken.platform] (today 7 such markets for payward_digital_solutions: PF_EURUSD, PF_GBPUSD, PF_CHFUSD, PF_ANTHROPICXUSD, PF_OPENAIXUSD, PF_OURAXUSD, PF_MOONSHOTXUSD); that is never VERIFIED, because payward_digital_solutions is permitted on all 207 PF_;
  - A5: private WS challenge, a balances snapshot, and unified_balances must be false (U-KR-27). The flag is read at the top level of the balances snapshot and delta AND inside flex_futures (the DOC names the boolean but the snippets do not place it); True at either place latches AccountModes.unified_wallet; absent at both is None, and A7's shape fingerprint records which path carried it. If it is absent, connect stops with a NEEDS_YOU line; it clears only by his one-time confirmation on the safe-box page that the account uses separate wallets, recorded in the vault meta with its date. A spot-side account-log row on the flex wallet ([J] flow classes) is a second Unified Wallet signal;
  - A6: full recon (flat or adopted);
  - A7: response-shape fingerprint.
  Then the atomic swap (MV22).
- Nonce (signed inside sbox): nonce = max(hwm + 1, Kraken-corrected now in ms), as the DOC suggests ("ideally the time in ms"), one counter per key.
  - hwm is persisted every 10 s, a safe-box constant in kraken.json (sbox may not read core configuration).
  - At start the counter resumes at max(corrected now_ms, persisted hwm + 10,000), the flush interval in ms. At our rate (well under one request per ms) no nonce issued after the last flush can be reused, even after a clock step back.
  - On nonceBelowThreshold or nonceDuplicate: one re-sign; a second gives HALT for Kraken.
  - The read-only check RC-KR1 runs with a separate, read-only CHECK key that he deletes afterwards. The check key is never the trading key, so its nonces cannot collide with sbox's.

### 4.8 Market data and recording

- Hub watch set at most venue.kraken.watch_max (40): WS ticker (about 1-1.6 Hz each), book (full-depth snapshot then per-level deltas, seq +1 per product, no checksum) for at most venue.kraken.depth_set_max (10) armed or held symbols, trade for armed or held, heartbeat. Ping every 30 s. A WS ticker for PF_USDTUSD is kept at all times, outside watch_max (the SettlementQuote's first source, KC9).
- Scan poller every venue.kraken.scan_poll_s (60):
  - /derivatives/api/v3/tickers (one call for all 229, 136 KB, about 32 KB with gzip): volumeQuote, bid and ask, mark, index, funding, OI, and the PF_USDTUSD indexPrice (the SettlementQuote's second source);
  - /instruments/status.
- Instruments daily and on events.
- Book-top cross-check (no checksum; REST has no seq). Time-windowed, two failures in a row, the same rule as the Binance top check (MD-33, MARKET_INTELLIGENCE.md :307); the details are in KR9. Comparing the latest ticker with the latest book without a time window is wrong and is not done (src/trader/marketdata/topcheck.py :15-19).
- Kraken REST budget for public reads: 2 per second. Cloudflare 429, 1015 or 403 stops core's Kraken public REST for 600 s; the SettlementQuote stays fresh from the WS ticker, and VENUE_DOWN for data covers only the REST-fed parts (instruments/status, the book cross-check). The budget assumes the archive and the recorder share the public IP.
- No shared-IP entry hold: core's keyless egress and sbox's signed egress never share an IP while anything is signed for trading (4.3 egress note; si 4.1 removes the 172.31.0.2 relay rule in the SI9 kit). A Cloudflare refusal on a SIGNED Kraken call is handled inside sbox by G18's after-429 rule ([J] G18 for KRAKEN). Refusals seen by the archive or the recorder are logged for the lead only; core never reads a file written by another uid for this.
- Clock from serverTime and the heartbeat.
- Recording (MV12 rule as amended by readme :169): the watch set's tops, funding and marks at 1 Hz, gzip JSONL, NO age prune, under the storage governor as raw high-volume tape with a 1-minute summary. Kraken's public trade-feed liquidations (all of them, sided by taker) are recorded too.

### 4.9 The XV information layer (KR2, KR10; the brains' view of four exchanges)

Per coin listed on two or more venues, every 1 s (every xv.armed_ms, 250, for armed coins):
- d_ab = ln(mid_a·fx_a / mid_b·fx_b), with fx = 1 for USDT pools and 1/p for USD pools;
- b_ab = the median of d_ab over xv.baseline_s (3,600) of 1 s samples;
- z_ab = d_ab − b_ab;
- executable gap g_ab = ln(bid_a·fx_a / ask_b·fx_b) − b_ab;
- per-venue deviation from the cross-venue median of z;
- funding per venue normalised per hour, Kraken's next hourly rate, next timestamps;
- the Kraken USD-level premium b against the USDT median;
- USDT/USD in bps;
- liquidation notional per venue over the last 5 min and the cascade flag. Burst = at least 3 forceOrder events on Binance in 60 s, or liquidation notional on Bybit, OKX or Kraken of at least 0.1 % of that venue's 1 h quote volume;
- the lead venue and its lag on the last move of at least 3·σ_1s (UNKNOWN until enough samples).

Consumers:
- routing E3 and premium (KC13);
- the brain pack XV block (KR25), numbers only with their age, never instructions;
- the SL-C12 gate (KR21);
- recording, for the Lab and the learning layer (L8, LE12).
- Rule: Kraken never confirms a move alone. It is 0.9 % of the four venues' volume and a follower in the measured cascade.

### 4.10 Price differences between exchanges: what is real (honest split)

Measured from public data on 2026-10-16 (quant-xarb; F-numbers refer to its report):
1. Millisecond arbitrage: NOT attempted.
   - We see a move 0.15-0.4 s late (P12 L_see), and need 0.4-0.8 s for two legs.
   - Co-located firms (London, Equinix; DOC colocation) take these gaps first.
2. Calm gaps lasting seconds to minutes: no edge at minute scale.
   - Over 7 days, max |z| was 5.4 bps on BTC and 9.2 on ETH; mid-caps reached 15-45 bps for about one minute.
   - Gross capture about 0, so net −15..−26 bps after about 20 bps of cost (F16, F16c).
   - The seconds scale is UNMEASURED and needs RC-KR4. It stays FORWARD_ONLY with a NO_EDGE prior (SL-C10 arm A).
   - Our 1-hour REST snapshot test (quant-xarb snaps.jsonl, 150 snapshots 20 s apart) cannot measure how long gaps last. The shared request pacer (quant-xarb net.py) held one venue's request back for up to 40 s while the history downloads used its budget, so the quotes in one "snapshot" were often about 40 s apart: Binance and OKX exchange timestamps were a median 39.5 s apart on the fee-covering pairs. Of 603 apparent fee-covering gaps, 596 paired quotes fetched more than 1 s apart (515 more than 30 s). With both quotes within 1 s (75 % of all 232,440 pairings), only 7 cleared four taker fees (FLOW, BRETT, POL; +0.6..+3.1 bps net). None was on a pair where both venues pass the 5 M USD floor (0 of 385). The earlier "98 % gone in 20-40 s" figure (F19) is withdrawn. Gap lifetimes are UNMEASURED (U-KR-23).
3. Cascade dislocations: the only price form with any positive descriptive evidence, and that evidence does not survive arm B's exits clearly.
   - On 2025-10-10, Kraken XRP, DOGE, LINK, SUI and AVAX fell 31-36 % while the USDT venues fell 50-79 %. Kraken bottomed 7-17 min later. Gaps above 50 bps lasted 4-16 min on average, up to 40 (F23).
   - A 1-minute replay (quant-xarb crash_fade.py, θ 200) that holds each trade until |z| < θ/3 or 30 min (no adverse-widening exit, no leg stops, hedge = the median of the other three venues; 30 of the 95 trades were Kraken dislocations) gave n 95, mean +368 bps, median +194, worst −1,102.
   - With a 1 % adverse-widening exit, 47 of 95 trades are stopped: mean +120 bps if each stop fills at exactly −100 bps, −159 bps if the exit is checked only on 1-minute closes; median −81, win rate 0.47. On real venue pairs (one bet per coin, θ_B/4 exit) the same day gives n 30: +582 held, +236 or −219 with the exit, median −120. 43 % of the held profit came from 10 trades that first moved 1,000+ bps against the position (the largest, Kraken SUI, 10,801 bps). The per-leg stops min(2 × entry dislocation, 15 %) are hit in 58 of 95 trades (the replay used the 15 % cap; the traded cap is d_max, about 12 %, 4.11).
   - 2024-08-05 at θ 200: n 7, mean +105 bps held, +82 with the exit.
   - Two events, at 1-minute resolution, without crash spreads or API outages: descriptive only (SL-C10 arm B; scratch .cache/kr-design/harden/advocate and refuter-adv2).
4. Funding differences.
   - Among Binance, Bybit and OKX on 8 liquid coins over 94 days, the mean pairwise difference was at most 0.47 bps per 8 h, and MV27's rule never fired (F20).
   - With Kraken as the high-funding leg: STRK and ZEC gave 4 non-overlapping trades in 94 days at k 3 and H 168 h (+65 and +17 bps). H 336 h lost (F21b).
   - Last 30 days, BTC: Kraken +56.2 bps against Binance +30.4.
   - Result: cents at 200 USD (SL-C8 Kraken arm).
5. USD against USDT: a correction term, a latch and a feature, never a trade (KC10).
6. Lead-lag as information: YES.
   - No lead at 1 min on BTC and ETH. Kraken's mid-cap trade prices lag (lag-1 correlation 0.11-0.18, partly stale prints).
   - Seconds-level leadership needs RC-KR4 (SL-C7 Kraken arm, SL-C12).
7. Funding-timestamp capture with a Kraken hedge: untested, weak prior (SL-C11).

What cannot work from a home router, plainly:
- millisecond arbitrage;
- cross-venue market making;
- simultaneous two-leg fills;
- moving collateral between exchanges (no transfer permission, by design);
- co-location and the direct-access host;
- thousands of taker trades a day.

### 4.11 Strategy Lab candidates (P12 AMENDMENT 3 carries them; KR22 encodes them as data)

Common laws, unchanged from P12 section 4.5 and LE12:
- net of costs at STRESS (spread, slippage, impact and latency doubled);
- trial ledger, walk-forward (class A for SL-C10 and SL-C12, class B for SL-C11), DSR, PBO and CPCV. Class A (P12 :501-508: train 90 d, test 30 d, step 30 d, at least 8 folds) needs about 330 days of T2 plus the 90-day locked test (P12 :499), so T2 is never pruned by age (readme :169);
- cross-venue confirmation;
- a matched random baseline;
- capacity estimate;
- NOTHING TRADES WITHOUT THE BRAINS (plan kind TWO_LEG, or an arming covering the lineage);
- every leg has its own exchange-side stop on its venue's mark (M§24);
- one bet per coin across venues, except inside one TwoLegIntent;
- each leg passes both risk layers gross;
- BasisState must be OK for any mixed USD/USDT plan.

Costs per exchange (bps; entry tier; LIVE spread medians in the 4.5 table):
- taker: Binance 5.0, Bybit 5.5, OKX 5.0, Kraken 5.0;
- maker: 2.0 each;
- funding: Binance 8 h (some 4 h, from data), Bybit fundingInterval, OKX nextFundingTime − fundingTime, Kraken 1 h continuous.

Capital across four accounts of about 200 USD each:
- No fixed split; no transfers ever. Each leg sizes on its own E_v.
- Per-leg risk = the working risk per trade × E_v = 0.5 % × 200 = 1.00 USD at the start (P4 AMENDMENT 7).
- N_leg = min(1.00 / s_leg, 0.25 × E_v), with each leg at most two_leg.max_leverage (2).
- Legging risk Q·P·(4·σ_1s·√T + unwind cap) must fit the first leg's per-trade risk (MV 4.7). At 50 USD and about 26 bps that is about 0.13 USD (COMPUTED by the integration report).
- BTC legs are possible only on Kraken and OKX at 200 USD.
- Honest: at 200 USD per account these trades earn cents. Their value now is information, learning and readiness. A hedge-aware pair risk would raise the useful size about 5-15 times; it is his decision (Q-KR7) and stays gross by default.

Two-leg primitive with Kraken (MV 4.7 as amended):
- the thinner venue first as a capped IOC (Kraken for every coin measured; its acknowledgement is synchronous; a public read takes about 0.1 s from the home line; the order RTT through the relay is U-KR-13, measured by LA-KR3 and D8);
- the second leg for exactly the filled quantity within two_leg.leg_timeout_ms (2,000);
- shortfall unwound by role lgu (SYSTEM, reduce-only);
- coupled exits;
- the coupled adverse exit measured entry-relative on both measures of KC12 (FX-converted, and raw own-quote) against the lineage's W, never above two_leg.max_adverse_widening;
- an OPEN mixed USD/USDT pair closes both legs on entering BasisState TWO_LEG_BLOCKED or EXTREME (4.4); the BasisState gate is evaluated once in decide_two_leg (MV15 both-or-neither), and the second leg and every unwind are never re-gated;
- a Kraken leg re-evaluates funding every hour;
- σ_1s comes from the thinner venue's own trades.

**SL-C10 XV-DISLOC: cross-venue dislocation convergence, two legs.** Arms A (calm), A-M (maker variant) and B (cascade).
- Universe: coins MATCHED in the coin map on at least two venues (FX-adjusted price check, KR3), each leg's venue passing the P4 AMENDMENT 1 limits. Today: 13 coins with a Kraken leg; all pairs among the USDT venues are extensible.
- Inputs: T2 (second-level) from RC-KR4 and KR10. Per venue: bid, ask, sizes, exchange ts and local receive ns.
- Signals: b_ab, z_ab and g_ab as 4.9. b is NEVER FX parity.
- C_rt(a,b) = fee_in_a + fee_out_a + fee_in_b + fee_out_b + spread_a + spread_b + impact_a + impact_b + latency drift.
- Entry:
  - Arm A: g_ab ≥ c·C_rt + 5 bps, with c ∈ {1.0, 1.5, 2.0}, on two consecutive book updates at least 250 ms apart, with both books fresher than 250 ms.
  - Arm A-M: the first leg posts at the rich venue's touch for at most 1 s; on a fill, the IOC hedge.
  - Arm B: as A, AND |z_ab| ≥ θ_B with θ_B ∈ {200, 400} bps, AND a liquidation burst on the dislocated venue in the last 60 s.
- Legs: short the rich venue, long the cheap one, equal coin quantity rounded to both steps; thinner first.
- Exit:
  - |z_ab| ≤ x with x ∈ {0, 2, 5} bps (A) or θ_B/4 (B);
  - or time T ∈ {60, 300, 1800} s (A) or 30 min (B);
  - or the lineage's adverse-widening W (ParamSpec, KC12; arm A 0.01; arm B W in {0.01, 0.03, 0.05}; never above two_leg.max_adverse_widening 0.05), on either KC12 measure;
  - or, for a mixed USD/USDT pair, BasisState TWO_LEG_BLOCKED or EXTREME;
  - any of these closes both legs.
  - Exchange-side stops per leg: s_leg A 1.5 %; B min(2 × the entry dislocation, 15 %, d_max), where d_max = (1 − m_eff)/8 of the stricter leg, rounded down to 0.1 % (m_eff 0.006 gives 12.4 %, m_eff 0.051 gives 11.8 %). G7's one bound (si 4.5 G7, [J]) admits no L ≥ 1 above d_max (at d 15 %: floor(0.4/0.606) = 0), so a cell whose dislocation needs a wider stop is not entered. Note for the Lab owner: these leg stops alone cut 58 of the 95 replay trades, so freeing W does not restore the held-replay mean; s_leg cells may be pre-registered by the P12 owner if the registry needs them.
- Baseline window grid: {3,600 s, 21,600 s}. The pre-registered grid per venue pair is c (3) × x (3) × T (3) × variant {A, A-M} (2) × window (2) = 108 cells for arms A and A-M; arm B has 2 θ_B × 2 windows × 3 W = 12 cells. All ledgered.
- Sizing at 200 USD: N_leg = 1.00 / s_leg, about 66.7 USD for A (capped at 50 USD by 0.25 × E), and for B about 8.1-25 USD (25 USD at a 200 bps entry, 12.5 USD at 400 bps, about 8.1-8.5 USD at the d_max cap from about 600 bps).
- Prior:
  - A NO_EDGE (F16, F16c; the F19 snapshot persistence figure is withdrawn because its quotes were not simultaneous; in the same hour, 0 of 385 fee-covering gaps on floor-passing pairs had both quotes within 1 s);
  - A-M unknown;
  - B UNCERTAIN: positive only without its exits; under the 1 % exit the median trade loses and the mean (−159..+120 bps) depends on how a stop fills in a crash (4.10 item 3; fat tails, F24).
- Validation route:
  - A and A-M are FORWARD_ONLY, because no T2 history exists before RC-KR4.
  - B: first a cross-venue CRASH REPLAY at T0 (1-minute, all four venues): 2025-10-10, 2024-08-05, 2022-11-08..10, 2022-06-13, plus P12 Q17 crash days with four-venue 1m. Sources: Kraken 1m since 2022-03, the OKX archive since 2021-09, the Binance archive, Bybit REST. Then FORWARD_ONLY. Labels DATA_WINDOW_LIMITED; n_eff counted per event.
- Kill:
  - A: after 60 days of T2, fewer than 1 net-positive executable gap lasting at least 1 s per day across the universe (a gap counts only while both venues' exchange_ts lie within 250 ms of each other and both books are fresher than 250 ms, the entry rule; every gap report prints the pairing-skew distribution), with no shadow; or shadow STRESS LCB90 < 0 at n_eff 300.
  - B: STRESS replay net LCB < 0 over at least 5 events; or any LIQUIDATION_PATH; or a SIMULATION legging-failure rate above 10 %; or unwind loss p95 above one leg's risk.
- Data from now on: RC-KR3, RC-KR4, KR10.

**SL-C11 KR-STAMP: funding-timestamp capture hedged on Kraken's continuous accrual.**
- Universe: Kraken-floor coins also on a USDT venue v whose next settlement time T is known (Binance premiumIndex nextFundingTime; Bybit tickers nextFundingTime; OKX fundingTime).
- Entry at T − Δ, Δ ∈ {120, 300} s, when |f_v| ≥ k·C_rt with k ∈ {2, 3} and C_rt = 2·(taker_v + taker_kr) + spread_v + spread_kr (20-33 bps).
  - Open the receiving side on v (long if f_v < 0, short if f_v > 0) and the opposite leg on Kraken (TwoLegIntent, thinner first).
- Exit at T + δ, δ ∈ {30, 120} s, after v's settlement row is seen; earlier on the KC12 adverse exit or, since the pair mixes USD and USDT, on BasisState TWO_LEG_BLOCKED or EXTREME.
- P&L = |f_v| − f_kr_hourly × (Δ + δ)/3,600 − Δbasis(T−Δ → T+δ) − costs.
- Stage-1 kill test before any backtest arm (descriptive, on archive data):
  - take every event in the last 12 months with |f_v| ≥ 20 bps (Binance and OKX funding archives, Bybit funding REST, Kraken 1m mark);
  - if median(|f_v| − Δbasis) ≤ C_rt, KILL;
  - then STRESS LCB < 0 kills.
- Prior: weak. No floor coin is near 60 bps today (F22), and the basis usually pre-adjusts.
- Note: this deliberately holds through a timestamp, the opposite of P10's "avoid paying"; it collects instead. It is allowed only as this lineage.
- Sizing as SL-C10 A.

**SL-C12 XV-CONFIRM: a cross-venue confirmation gate for FAST and INTRABAR lineages (a filter, not a strategy).**
- Scope: every FAST or INTRABAR lineage whose trigger fires on the signal venue (P10 OP11 unchanged).
- Gate: within Δc ∈ {250, 500, 1000} ms after the trigger event time, the median mid of the OTHER venues listing the coin must have moved in the trigger direction by at least ρ × the signal venue's move, ρ ∈ {0.5, 0.75}.
  - At least 2 other venues need books at most 250 ms old.
  - Kraken alone never confirms.
  - Unconfirmed fires go to the MissedLedger as XV_UNCONFIRMED.
- Arms: ungated; gated (6 ledgered cells); and a random veto at the gated veto rate (placebo).
- Metric: paired net R per fire at STRESS. Δc is added to L_dec (FM2). False-move rate = a retrace of at least 50 % within 60 s.
- Pass: gated minus ungated paired LCB90 > 0 AND gated beats the random veto with p ≤ 0.05.
- Kill: paired LCB < 0 at n_eff ≥ 300 fires, or the latency cost exceeds the false-move saving.

**SL-C7 Kraken arm (lead-lag; KR-FOLLOW, single leg on Kraken).**
- Tests on RC-KR4 data: cross-correlation of 100 ms mid returns at lags 0-5 s; an event study where the USDT-venue median moves at least 3·σ_1s within 1 s, then Kraken's move over the next 0.1-10 s.
- Trade arm: Kraken has moved less than 50 % of the others' median move within 300 ms → IOC on Kraken in the leaders' direction, capped at the implied price minus costs. Exit after τ ∈ {5, 30} s, at 90 % catch-up, or at the stop.
- Cost: Kraken's own round trip (BTC 10.1, mid-caps 12.4-21.8 bps).
- Prior weak: Kraken market makers hedge on the big venues in milliseconds.

**SL-C8 Kraken arm (cross-venue funding carry; the spec MV27 called "SL-C7 XV-CARRY").**
- Universe: coins passing the floor on BOTH venues.
- H ∈ {72, 168} h only (336 h measured negative).
- The short leg is the higher-funding venue (nearly always Kraken).
- Enter when λ·Σ_H (f̂_short − f̂_long)·N ≥ k_c·C_rt4, with λ = 0.5, k_c ∈ {2, 3, 4}, f̂ = EWMA over 24 or 72 h, and C_rt4 = 4 fees + 2 half spreads + impact + the 95th percentile of |premium_a − premium_b| over the last 7 days.
- Kraken's leg re-evaluates every hour.
- Exits: MV 4.7's coupled exits, a funding sign flip lasting 12 h, BasisState not OK.
- Backtest: 12 months (Kraken's funding since 2025-10-15, the OKX archive since 2021).
- Kill: 12-month STRESS LCB < 0, or fewer than 20 independent episodes in 12 months.
- Measured: 4 entries in 94 days on floor coins (F21b). Expected: small or REJECT.

### 4.12 Interfaces consumed

| From | Interface | Used by |
|---|---|---|
| Phase 3 | HttpTransport, StreamTransport, StreamSession, DecodedFrame, MarketStateStore and its kin, ClockOffsetEstimator, OutcomeClass, ContractRecord, BookView | KR4-KR6, KR9 |
| P4 | RiskGate.evaluate; RiskInputs; InstrumentRiskSpec; BracketTable (NOTIONAL); AMENDMENT 1 liquidity functions; liquidation_price, choose_leverage, cost_to_open, funding_estimate by MarginModel; risk codes; the NavLedger and scopes (AMENDMENT 5); working limits and ceilings (AMENDMENTS 6-8) | KR1, KR12, KR13 |
| MV | VenueId and segment tables, InstrumentKey, CoinMap, KeyPermissions, VenueState, choose_venue, VenueMarkets, VenueRegistry, the VenueEvent feed, TwoLegIntent and the coordinator, VenueProfile, DR-9-V, the Exchanges page | every KR task |
| P5 | VenueReads, VenueWrites, VenueEvents, VenueCapabilities, write_targets and licence, RateGovernor, recon, start sequence, VenueCore, SimExchange, PaperVenue, ExecEngine tx1, LiveGate (lva_, vau_) | KR14-KR20 |
| SAFE BOX | gate.read, gate.write, gate.replace_stop, stream.attach, guard.facts, guard.leverage_bound, mail.send, the Signer and KeyManager, the safe-box page key verbs (key.check, key.activate), G1-G18, B1-B4 | KR7, KR15-KR19 |
| Brain | pack builder (B8), charter (B8), plan kinds TWO_LEG and exclude_venues, DRILL consent, egress (B10) | KR24, KR25 |
| P10 | the OP11 fire path, OP13 FastLane and PreparedEntries, OP14 MissedLedger, OP8 scout, G8 cost gate, P10-M0 probes | KR21 |
| P12 and LE | BT-5/BT-6 import, BT-9 costs, BT-10 LabVenue, BT-13 crash suite, BT-16 confirmation; LE L8 COST_MODEL, LE12 bridge | KR22 |
| LX and P17 | L9 egress and wrappers, L12 early portal; FN4, FN12, FN13, FN15, FN16, FN22, FN28, FN29, FN34, FN35 | KR19, KR23, KR24 |

### 4.13 Interfaces handed to later phases

- SettlementQuote and BasisState: P4 aggregate, routing, two-leg, the portal, the brain pack and the Lab.
- XvSnapshot per coin (z, g, baselines, leader, funding per hour, cascade flag, USDT/USD): routing E3, brain pack, the SL-C12 gate, LE features, and the portal panel "فروق الأسعار".
- VenueProfile(KRAKEN), with the CONTINUOUS_HOURLY funding model: VenueCore, SimExchange, PaperVenue, LabVenue.
- The Kraken fill-fee ledger: BT-19 calibration, L8.
- Kraken liquidation prints: SL-C6 liquidation-cluster features, SL-C10 arm B trigger.
- The Kraken rows of the SAFE BOX: SI2, SI4-SI6.

=====================================================================================================
## 5. STANDING LAWS FOR EVERY TASK, AND THE GATE
=====================================================================================================

### 5.1 Laws (the MV laws of .cache/mv-design/PLAN.md 5.1 apply unchanged; these add to them)

1. Read first:
   - this plan;
   - the MV plan with its addenda;
   - the task's sections of the owning plans with EVERY amendment at their end: P4 up to AMENDMENT 9, P5 up to AMENDMENT 6, brain up to AMENDMENT 7, P10 up to AMENDMENT 4, P12 up to AMENDMENT 3, P17 up to AMENDMENT 4, LX up to AMENDMENT 7 (numbers 6, 3, 2, 3 and 6 are the SAFE BOX texts of .cache/si-design/PLAN.md 6.C), the learning plan's Kraken amendment, and the SAFE BOX plan with its section 6.D KRAKEN ROWS;
   - the readme rows cited (:156-:174).
2. One engineer at a time on the same tree.
   - Never touch C:/Users/NSDAA/CRYPTO-brain. KR25 runs on the main tree after MERGE-A, BR-B8 and KR10.
   - Never touch another phase's uncommitted files except where the task names them.
   - A task marked parallel touches new files only. The lead MAY run it in a worktree seeded with a byte-identical copy of the main tree.
3. The exchange:
   - read-only for every task;
   - order flow only through the Phase 5 order manager and the safe box (ExecEngine after RiskEngine and LiveGate, then sbox gate.write), and only in KR16-KR20 and KR24;
   - tests use FakeKraken (and the other Fakes), SimExchange or recorded fixtures ONLY; no test sends a request to a non-loopback origin;
   - the production-wiring spy keeps zero non-GET requests to futures.kraken.com until the live lock AND VenueLicence(KRAKEN) exist;
   - Kraken has NO testnet (K2). Nothing is "tried on Kraken" before the drill.
4. Kraken hosts: futures.kraken.com:443 only, REST and wss /ws/v1. Never api.kraken.com (spot), demo-futures.kraken.com, api.futures.kraken.com (direct access) or a FIX host. Each is a static finding.
5. Hard limits:
   - every new key in this plan is class H (HUMAN-owned, AI reach NEVER), class C (code constant he may configure, AI reach NEVER) or a venue.* switch, except the TWO_LEG lineage ParamSpec W of KC12, which learning L4 moves inside its class H outer bound (readme :171);
   - no learning layer writes a settlement threshold, a route rule, a venue switch, a key or a mode;
   - "proposed default, not financial advice, to be calibrated" is the label on every numeric limit.
6. Nothing trades without the brains (readme :151).
   - Every Kraken entry, add or two-leg entry carries a valid authority on its reference symbol.
   - The drill needs a brain DRILL consent.
   - Risk-reducing actions and his manual book are the only exceptions.
7. Forbidden: spot orders, ever; transfers; withdrawals; sub-account and account-level writes; cancel-all; cancel-all-after; batchorder. The only Kraken settings writes are:
   - PUT leveragepreferences, with maxLeverage, per symbol, while that symbol is flat;
   - PUT pnlpreferences, symbol required, USD only, in mode_setup, per traded symbol while that symbol is flat (KC6).
8. Settlement: no code may add a USD amount to a USDT amount except through trader_domain.settlement.to_aggregate_unit. Static rule SET-1 (KR1) enforces this in risk_*.py, venue*.py, two_leg.py and xv.py.
9. Secrets:
   - never in code, tests, logs, portal JSON, SSE, e-mail or prompts; tests use canaries in the DOC shape: 88 base64 characters with no padding (66 bytes), plus the padded form (86 characters + "==", 64 bytes). The log, SSE, portal, e-mail and prompt scrubbers must catch both;
   - intake only through the sealed envelope on the safe-box page or the shell wrapper;
   - commands that print secret-adjacent material are labelled SECRET OUTPUT and run alone (MEM "Isolate secret output").
10. No downloads of packages, wheels, images, fonts or JS libraries. No new Python dependency: HMAC-SHA512 and base64 come from the stdlib.
11. Static pins change only in the task that names them: scope tables, KR_GRANTS, verb lists, the key registry, the code catalogue, import-linter contracts and the safe-box allow-list. Never widen a table to make a test pass.
12. Git: engineers make no git writes. The lead commits only when the user asks.
13. Docs against live: Kraken's docs disagree with the live service in at least 13 places (kraken-api report, section O). Parsers follow the LIVE fixtures. Each discrepancy is a named test in KR6 or KR8.
14. UNVERIFIED facts sit behind a capability flag that defaults to the conservative branch.
    - The flag names its U-KR item (section 10).
    - No task flips a flag without the evidence row.
15. Commands sent to him run in his Windows PowerShell 5.1: every command is one line, or joins its steps with ";" or "if ($?) { ... }", never "&&" (his 2026-10-17 session showed "The token '&&' is not a valid statement separator in this version"). Each is labelled "run"; a router command he types names its ssh form in full.

### 5.2 THE GATE (every task leaves it GREEN)

- (a) `C:/Python314/python.exe -I scripts/linux_gate.py gate --label KR<n>`
  - tools: ruff check, ruff format --check, mypy --strict, lint-imports and lock verify;
  - plus the full pytest suite in legs A and B;
  - ledger-exact while scripts/linux_ledger.json exists (set equality, fingerprints, skip ceilings); strict once LX L7 deletes it.
- (b) `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label KR<n>`, for tasks marked arm64: signing, book sync, hub perf, routing perf and the XV monitor. The task extends ARM64_SPOT_TESTS where it says so.
- (c) `C:/Python314/python.exe -I scripts/linux_gate.py container --label KR<n>` (from LX L9), for tasks marked container.
- Every task that edits src/trader_safebox (KR15, KR19, KR23) also runs the tests/safebox suite, as the SAFE BOX plan's gate says.

Mutation discipline:
- each listed mutation is applied by a scratch script under C:/Users/NSDAA/CRYPTO/.cache/kr-impl/KR<n>/, one at a time;
- the named test must go RED, then the tree is restored and the gate re-run GREEN;
- the verifiers re-run every list twice;
- a surviving mutation is a finding to fix, never a test to delete.

Do not:
- retry a failure away;
- raise a skip ceiling;
- add a ledger entry.

A failure that does not reproduce is root-caused. Run the full gate ONCE per task, with targeted leg-B runs while working.

### 5.3 User decisions bound (docs/spec/readme-answers.md line numbers)

| Row | Decision | Where bound |
|---|---|---|
| :174 | Kraken is the same as the others in everything: adapter, market data, recorder, archive, key check and atomic swap, five start and five stop buttons, per-exchange stops, fixed IP, SAFE BOX allow-list, brains and learning across four, launch together. Price differences are used as information and as slower-form Lab candidates; the millisecond form is not attempted | whole plan |
| :156, :157 | built now; his only act is connecting the key; one GO LIVE press; exchanges launch together | KR19, KR24; KC32; section 8 (the added delay told to him in section 1) |
| :161, :162 | per-exchange buttons; key check before save, every problem listed in Arabic; atomic swap | KR19, KR23, RC-KR1 |
| :158, :159 | MV defaults: Q1 crypto only, Q6 modes once while flat, Q7 never cross, Q10 one bet, Q14 the C26 pause, Q16 drill consent, Q17 no dead man, Q18 two-leg strategies after the Lab, Q21 no demo keys | KC4, KC5, KC6; KR13, KR24 |
| :160 | fixed IP 84.8.101.215 through the relay | KC22; RC-KR1; LA-KR2 |
| :164 | full available balance | 4.4 (marginEquity − initialMarginWithOrders, equal to availableMargin while no order rests) |
| :166 | liquidity limits; capacity per strategy | 4.4; 4.11 |
| :168 | his ceilings; each exchange stops alone | P4 AMENDMENT 9 |
| :169 | record everything; use the disk, keeping 10 % free; near the reserve recompress first, then drop only the oldest summarised raw streams | RC-KR2, RC-KR3, RC-KR4 (no age prune, 1 s summaries, reserve guard), KR9, KR10; 4.8; the hand-off bullets in [A], [E], [F], [G], [H] |
| :153 | his line is 300 Mbit/s with no monthly cap | section 1 item 9; RC-KR4; Q-KR10 decided |
| :171-:173 | full freedom inside the box (every parameter that decides HOW the bot trades belongs to the bot inside his ceilings); SAFE BOX | KR15; KC12 (lineage W as a ParamSpec inside a class H outer bound); KC20, KC21 |
| :147, :150, :151 | SL-C1..SL-C6; fast path armed by the brains; nothing trades without the brains | 4.11; KR21 |

=====================================================================================================
## 6. TASKS (dependency order; one engineer at a time on the same tree)
=====================================================================================================

Sizes: S = up to 1 day, M = 1-3 days, L = 3-6 days (plan convention; agents measured about 45-60 min per task).

Every task ends with:
- its gate legs;
- its mutations killed;
- a short note in .cache/kr-impl/KR<n>/;
- its "Must NOT" honoured.

### 6.0 Slotting (names of .cache/ROADMAP.md, the MV plan and the SAFE BOX plan)

Lanes:
- "main" is the sequential main tree. Under the ROADMAP's one-tree, one-gate rule the main-tree queue IS the GO LIVE path (ROADMAP :381).
- "parallel" means new files only, eligible for a worktree; started early, it does not lengthen the critical path (a worktree lane adds gate contention, ROADMAP :415).
- "MV worktree" means the same worktree as the MV tasks whose files it edits, before MERGE-B; if that worktree is gone, main.
- Kraken launches with the others (KC32), so every task must be done before GO LIVE.

| KR | Runs after | Must land before | Lane |
|---|---|---|---|
| KR0 | MV1 and the MUT-MV fix round (done, uncommitted) | MV2 and #6 P4-R5 | main (NOW) |
| KR1 | KR0 | #6 P4-R5 | main (NOW) |
| KR2 | KR1 | MV4 | parallel |
| KR3 | MV4, KR2 | MV25 | MV worktree of MV2-MV4 (it edits their files), else main |
| KR4 | MV5 | KR6 | main |
| KR5 | MV6 | KR6 | MV worktree of MV6 (it appends to ws_book.py), else main |
| KR6 | MV8, KR4, KR5, LA-KR1 | KR7 | parallel |
| KR7 | MV10, KR6 (no signer needed: tests use a recording port double) | KR8 | main |
| KR8 | MV11, KR7 | KR9 | parallel (tests only, new files; like MV11/MV16), merged before KR9 |
| KR9 | MV12, KR8 | KR10 | main |
| KR10 | KR9, KR2 | MV25 if possible (E3 has a fallback) | main |
| KR11 | MV13, KR7 | OP-9 | main |
| KR12 | MV14 | #18 P4-R12 | main |
| KR13 | MV15 (built with the [A] widening rule) | MV23 | main |
| KR14 | MV16, KR8 | KR16 | parallel (tests only, new files; like MV11/MV16), merged before KR15 |
| KR15 | SI6, SI7 (the mail templates engine), KR14 | KR16 | main (safe box) |
| KR16 | MV18, KR15 | KR17 | main |
| KR17 | MV19, KR16 | KR19 | main |
| KR18 | MV20, MV21 | KR19 | main |
| KR19 | MV22, SI8, KR17, KR18 | KR20 | main |
| KR20 | MV23, MV24, KR13, KR19 | P5 H1 (#93) | main |
| KR21 | MV25, OP-13 (#121), KR10 | OP-V | main |
| KR22 | MV27 | BT-16 (#137) | main |
| KR23 | MV28 | FN35 | main |
| KR24 | MV29, KR19 | the HX-KR round | main |
| KR25 | MERGE-A, BR-B8 (#48), KR10 | BR-VB2 (#100) | main |

Fail-closed placeholders (KC31). From KR0 on, an MV task that meets a total table keyed by VenueId or ContractVenue BEFORE its KR twin has run adds the Kraken row as a refusal, and tests that it refuses:
- verdict UNKNOWN;
- NoRoute(KRAKEN, NOT_BUILT);
- CALC_FAILURE;
- the card قيد البناء.
The KR twin replaces the placeholder. An MV task that runs after its KR prerequisites covers Kraken natively, with tests parametrized over VenueId.

### 6.1 Lead actions (no gate)

- LA-KR1. Router fixture capture, keyless, at most 1 request a second, the total under 300 KB:
  - /tickers and /instruments/status;
  - (a) PF_XBTUSD book: the snapshot trimmed to 25 levels per side plus the first 500 deltas (about 70 KB; LIVE BTC runs about 600 deltas/s, so 60 s would be 4-6 MB);
  - (b) trade for 20 PF_ for 10 min, keeping the first 200 rows and every non-fill row;
  - (c) one connection held for 6 min with only websockets protocol pings (ping_interval 20 s) and no client message after the subscribe; any close code is recorded. This settles whether protocol pings satisfy Kraken's "ping at least every 60 seconds" rule for RC-KR3 and RC-KR4;
  - ticker PF_XBTUSD, heartbeat, and one alert for an invalid product.
  The laptop set (.cache/kr-design/kraken-api/fixtures, 31 files) covers the rest. The files go to KR6's test data folder with a README in the Phase 3 T8 style.
- LA-KR2. RouterOS rows, labelled "run" or "do not run" and syntax-checked with /console/inspect; he runs them:
  - before-check (run): `/routing/rule/print where table=via-exit`, so the record shows which egress applies to trader-vps today;
  - trader-sbox egress address-list `exch` adds futures.kraken.com (tcp/443, through the relay policy route);
  - trader-vps egress adds futures.kraken.com:443 on trader-vps's egress, whatever that is (until the SI9 kit the relay, through the whole-container rule src-address=172.31.0.2/32 lookup via-exit; after it the home line, si 4.1);
  - IPv6 (U-KR-31), before-check (run): `/ipv6/address/print` and `/interface/veth/print detail`, recording whether any container has an IPv6 address. Kraken key restrictions accept IPv6 ranges and futures.kraken.com is behind Cloudflare, so a container that reached Kraken over IPv6 would present another source than 84.8.101.215. If any container has IPv6, a row (run) rejects IPv6 forward traffic from trader-sbox and trader-vps to tcp/443;
  - "do not run": no Kraken-only routing rule; a destination exception is rejected because futures.kraken.com resolves to Cloudflare anycast addresses that other sites share (104.17.185-189.205, LIVE);
  - trader-brain, best-effort defence in depth: `/ip/firewall/filter/add chain=forward src-address=172.31.1.2 protocol=tcp dst-port=443 tls-host=*.kraken.com action=reject reject-with=tcp-reset comment="BRAIN: no Kraken"`, and the same rule for tls-host=kraken.com and tls-host=*.cryptofacilities.com. tls-host accepts GLOB syntax but cannot match a fragmented ClientHello (DOC MikroTik Common Firewall Matchers), and an IP deny would also block unrelated Cloudflare sites the brain may use. The real control is that brain code holds no key and no Kraken host.
  - Honest note: because the addresses are shared Cloudflare anycast, an IP address-list also admits other Cloudflare sites on those addresses. The real control is the safe-box allow-list (G1) and the SCOPE-URL grants.
- LA-KR3. P10-M0 extension, keyless:
  - 6 kept-alive GETs of /derivatives/api/v3/tickers/PF_XBTUSD from trader-vps, recorded as "trader-vps egress (relay today)", and the same 6 from the laptop on the home line (C:/Python314/python.exe -I), recording RTT and the serverTime offset; each U-KR-13 number names the egress it came from;
  - one keyless GET of https://futures.kraken.com/cdn-cgi/trace from trader-vps (U-KR-31): if Cloudflare answers there, RC-KR1's line check uses it (the same hostname, address family and route as the signed calls); if not, RC-KR1 falls back to 1.1.1.1/cdn-cgi/trace plus a check that the resolver used for futures.kraken.com returns only A records inside the container;
  - the next day, re-read the first row of /historical-funding-rates?symbol=PF_XBTUSD (U-KR-14);
  - after the SI9 kit, re-run the 6 GETs from trader-vps, recorded as "trader-vps egress (home line)". D8 keeps the order RTT through sbox's relay.
- LA-KR4. Append the texts [A]-[J] of 6.3 to the owning plans and update .cache/ROADMAP.md:
  - first insert the MV 4.12 slots, then the SI rows (SAFE BOX L-2), then the KR rows of 6.0, and the learning plan's storage-governor task LE-SG ([G]) together with the SI rows; re-total the ROADMAP (tasks, critical path and dates) with the scratch generator;
  - amendment numbers are fixed whatever the order. If the SAFE BOX L-1 texts are not yet in the owning plans when LA-KR4 runs, LA-KR4 first appends one placeholder line in each of the five plans: "Brain AMENDMENT 6 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER (exact text: .cache/si-design/PLAN.md 6.C)", and likewise P10 AMENDMENT 3, P12 AMENDMENT 2, P17 AMENDMENT 3 and LX AMENDMENT 6. L-1 later replaces each placeholder in place, as was done for P4 AMENDMENT 8 and P5 AMENDMENT 5. Only after the placeholders does LA-KR4 append the Kraken texts. LA-KR4 never waits for L-1.
- Rule for LA-KR5 to LA-KR7 (AGENTS.md section 3; readme :195, :198): router files change ONLY through `C:/Python314/python.exe -I scripts/sync_state.py deploy` from the laptop (tests first on the laptop, the entry's self-check on the router, rollback on failure). A new router file gets an entry in .cache/sync-router/manifest.json. RC-KR2..4 join the manifest one group per commit, each only after its review passes (readme :198); the 2026-10-16 reviews were made against the plan before round 1 and do not count (6.4 "Built state"). auto_deploy covers the whole manifest, so once a group is listed every save of its src files is a live deploy within about 2 minutes: edit a copy and replace the src only when it is finished. auto_deploy stays as he set it (there is no per-entry flag).
- LA-KR5. RC-KR1, the key check (manifest entry kraken_key_check, already on the router since 2026-10-17 with drift 0, HANDOFF):
  - its src .cache/okx-check/kraken_key_check.py exists only on the laptop (sync-state skips it as a possible secret), so LA-KR5 is done on the laptop: apply the changes of 6.4 RC-KR1 to that src and to the draft .cache/kr-design/integration/kraken_key_check.py, with their tests in .cache/okx-check/tests/test_kraken_key_check.py;
  - run sync: the laptop's loop deploys it by itself (the entry's laptop unittest first, then `--selftest` on the router as `after`, rolled back if that fails);
  - accepted when `deploy --dry-run` prints "deploy: nothing to deploy" and the router selftest line reads PASS with the new count (RC-KR1 change 3).
  He runs it ALONE in its own window with a READ-ONLY check key, then deletes that key (secret-adjacent prompts). RC-KR1 is valid until the SI9 kit: in the same visit the lead removes /home/trader/kraken_key_check.py AND its manifest entry (otherwise the next deploy puts the file back), and the portal's key-fix text points at the KR19 safe-box check. After SI9 the tool would print "this line is not the fixed IP".
- LA-KR6 and LA-KR7. RC-KR2 (venues.py for Kraken), then RC-KR3 and RC-KR4 (the recorder), each as one manifest group added after its review:
  - Test leg of every entry. The deploy runs it on Windows with the laptop's Python, and the code needs fcntl and websockets (venues.py :65, tape_recorder.py :63 and :81), so its argv is `{python} -I ../sync-router/docker_unittest.py`, with cwd cache/venues or cache/recorder. That wrapper (laptop only, not a router file) resolves the cwd to an absolute path and runs `docker run --rm --network none --pull=never` with a pinned Python 3.14 image already on the laptop, mounting the folder read-only and running `python -I -B -m unittest discover -s tests -t .` with START_SCRIPT_TEST unset. If Docker is down or the image is missing it exits non-zero, so the deploy is refused.
  - `after` of every entry: an offline `--selftest` added to venues.py, tape_recorder.py and xv_tops.py (6.4 code changes). It sends no network request, takes no lock, writes nothing under /data and prints "SELFTEST: PASS ..."; for tape_recorder.py and xv_tops.py it also checks that websockets is 17.2. The argv is `/data/recorder/venv/bin/python -I <dst> --selftest`; for a .sh entry `sh -n <dst>`; venues.enabled has after = null.
  - Restart: one idempotent helper per group, restart-venues.sh and restart-recorder.sh, is its own manifest entry with restart = null, listed FIRST in its group; every other entry of the group sets restart = ["sh", "<helper dst>"], because the deploy runs only the entries that changed and restarts after each one. The helper:
    - reads the pids from the lock files (.venues.lock and .venues-loop.lock for venues, with the pid lines of RC-KR2; /data/tape/.lock and each /data/tape/.xv-<venue>.lock for the recorder); finds each pid whose /proc/<pid>/fd entries link to exactly that lock file (never pgrep -f);
    - sends each pid SIGTERM and waits until held reports every lock free (at most 30 s for venues, 15 s for the recorder); the Bybit fetch resumes from its manifests and ledgers;
    - runs start-venues.sh (or start-recorder.sh) and requires the "started" lines: for venues a "venues: fetch ... started" line that names kraken plus "venues: sync loop started"; for the recorder "recorder started" plus four "xv tops recorder started" lines; "already running" counts as a failure;
    - if a start fails, puts back each `<dst>.sync-prev` of the group, starts again with the old files and exits non-zero, so the deploy reports "restart failed", which the lead treats as an alarm.
  - Manifest order inside a group: the helper, the start script, the data files (venues.enabled from cache/venues/venues.enabled, dst /data/archive/venues.enabled, value "okx,bybit,kraken", readme :174), then the .py files.
  - The RC-KR4 replay harness of LA-KR7 (a) and its frame file are manifest entries too (restart = null, after = its own --selftest), or a replay mode of xv_tops.py. He runs it from the deployed path.
  - Confirm every deploy with `deploy --dry-run` = "deploy: nothing to deploy" plus the selftest lines. The router drift count cannot confirm these: /data/archive and /data/tape are left out of the inventory (scripts/sync_state.py INVENTORY_PRUNE).
  - Lead checks after the RC-KR2 deploy: within 10 minutes the new /data/archive/kraken/funding_1h files (funding_1h is the first Kraken dataset: about 207 calls, under 4 minutes).
  - Lead checks after the RC-KR3 and RC-KR4 deploy:
    - within 5 minutes /data/tape/kraken/trades/<UTC day>.jsonl exists and is growing, and a new row has appeared under /data/tape/kraken/tickers/;
    - a `df` reading of /data with the archive sizes, replacing the 2026-10-15 figure in section 8, and whether nvme1 has ext4 root-reserved blocks (`tune2fs -l`, U-KR-32);
    - first-day checks: every Kraken trade type seen (U-KR-17); the inbound traffic (section 8); in each /data/tape/xv/<venue>.log the 10-minute traffic line shows top rows > 0 for binance, bybit, okx and kraken. A venue with zero rows in a 10-minute window is logged as ERROR and gets a gap row with why "silent". RC-KR4 is not accepted until all four venues are non-zero on the first day.
  - RC-KR4 acceptance on the router (QEMU cannot time arm64, P10 K6): (a) the lead prepares the read-only replay command, no network and no key, which he runs on the router: it replays captured frames into the kraken process at 6,000 msg/s and into each other venue at 3,000 msg/s for 120 s each, and records loop_p99 ≤ 20 ms and CPU ≤ 0.7 core; (b) in the first 24 h of LIVE lag rows, every process shows loop_p99 ≤ 20 ms outside flagged bursts. If either fails, the kraken process is split in two (BTC and ETH; the other 11 coins) before the 60-day evidence clock of U-KR-23 starts.
- LA-KR8. Send him his steps, in Arabic, plainly, as two lists (section 1 item 10 is the same text):
  - Now:
    - full verification on kraken.com;
    - Kraken Pro, Portfolio, Derivatives; accept its terms if shown;
    - deposit USDT to the spot wallet, with the same network on the sending and receiving side, a small test amount first;
    - transfer Spot to Derivatives (the multi-collateral wallet): free, at least 1 USDT, usually under 10 s (DOC 360022627692);
    - keep only USDT or USD there (other coins block Kraken trading under KR1's AccountModes rule);
    - do not turn on the Unified Wallet in Kraken Pro, even if Kraken offers a reward for it (U-KR-27);
    - the two check-key steps below are sent only after LA-KR5 is done (the router inventory hash of /home/trader/kraken_key_check.py equals the revised file and its --selftest shows the new count), with the Arabic line "انتظر رسالة أن أداة الفحص جاهزة قبل إنشاء مفتاح الفحص", because Kraken shows the private key once;
    - create a READ-ONLY check key: Kraken Pro > Settings > Connections & API > Futures trading API > Create API key; General API Read Only; Withdrawal API No Access; IP address restriction ON, and the field holds 84.8.101.215 alone, no other address. If the IP field is not there, do not create the key; tell the lead (Q-KR12). This key creation is also the form check for U-KR-1;
    - run the check alone, in its own window, with the one-line PowerShell command the lead sends (law 15; for example `ssh -t trader@172.31.0.2 /data/recorder/venv/bin/python -I /home/trader/kraken_key_check.py`); send back only the PASTE-BACK block at the end of its output (no secret; RC-KR1 change 10); then delete the check key in Kraken;
    - Kraken shows the private key once: it is not to be saved in a file, a note or any chat;
    - trade only through Kraken Pro, never the app's "Perps" section; the first drill fill shows the real fee schedule, and 0.25 % blocks Kraken.
  - At connect time (the KR23 wizard checklist):
    - create the trading key (General API Full Access, Withdrawal API No Access, IP address restriction ON with only 84.8.101.215) only when told the safe-box page is ready for Kraken, and paste it straight into the sealed form;
    - if a Full Access key was made earlier, delete it.
  - Router rows (LA-KR2) and `ctl market --venue kraken` (KR9) are sent when their task lands, each labelled "run".

### 6.2 Tasks

---------------------------------------------------------------------------------------------------
### KR0 Kraken vocabulary, tables, tripwires and contracts (M; gate a; main tree)
Slot: NOW. After the MUT-MV fix round, before MV2 and #6 P4-R5. The lead pauses chunk A at that boundary, as LA-MV6 did.

Goal: Kraken is a member of every venue table, and every path that could reach it is either a refusal or a static finding. Binance, Bybit and OKX behaviour stays byte-identical.

Files:
- src/trader_domain/venues.py:
  - VenueId.KRAKEN (appended);
  - the venue_of and SEGMENTS_OF rows;
  - MarginModel.KRAKEN_PF and its margin_model_of row;
  - CredentialKind.HMAC_SHA512 (appended), docstring: "a Kraken Derivatives API key and its base64 private key; Authent = base64(HMAC-SHA512(b64decode(secret), SHA256(postData + nonce + endpointPath)))";
  - the VENUE_DESCRIPTORS row ("Kraken", (KRAKEN_PF,), (HMAC_SHA512,)).
- src/trader_domain/contract_family.py:
  - ContractVenue.KRAKEN_PF appended, with its docstring line;
  - the _RULES row (PERPETUAL on COIN);
  - the _SEGMENT_SIZES row (neither size);
  - quantity_unit_of gives BASE.
- src/trader_domain/risk_money.py: the _CONTRACT_TERMS row (linear, no contract value), plus a placeholder liquidation entry that answers CALC_FAILURE until KR1.
- src/trader_domain/risk_inputs.py: the _SEGMENT_RULES row as a placeholder with families {UNKNOWN} (entries refused) until KR1.
- NEW src/trader/adapters/kraken/__init__.py, docstring only, naming this plan.
- tests/architecture/rules/scope.py:
  - _PROVIDER_HOST adds `kraken|cryptofacilities`;
  - a Kraken DEFAULT-DENY path rule, kraken_path_denied(text), wired into _stream_literal_hit (SCOPE-STREAM), with the same shape as venue_path_denied (the MUT-MV-01 lesson: never an enumerated write list):
    - every whitespace-free constant matching `(?i)(?<![\w.-])(?:derivatives/api/v[0-9]+|api/history/v[0-9]+|api/auth/v[0-9]+|api/charts/v[0-9]+)(?:/[\w.-]*)*` is a finding unless listed, whether bare, inside a URL, in upper case or with a query;
    - KRAKEN_READ_GROUPS (read-only MappingProxyType): "api/charts/v1" (all), "api/history/v3/market" (all), "derivatives/api/v3/tickers" and "derivatives/api/v3/instruments";
    - KRAKEN_READS (exact): derivatives/api/v3/{orderbook, history, historical-funding-rates, accounts, openpositions, openorders, fills, notifications, self-trade-strategy, trading/instruments}; api/history/v3/{executions, orders, triggers, positions, account-log}; api/auth/v1/api-keys/v3/check;
    - leveragepreferences and pnlpreferences (a GET read and a PUT write on one path) and orders/status (a read sent by POST) stay flagged and need exact grants (KR7, KR16, KR19);
    - every derivatives/api/v4 path, a bare base, a `..` segment and every other api/auth/v1 path is a finding;
  - _STREAM_STRING adds `\b(?:original_challenge|signed_challenge|open_orders_verbose|open_orders|open_positions|account_log|notifications_auth)\b` and `"event"\s*:\s*"challenge"`;
  - _STREAM_WRITE_NAME adds `sendorder|editorder|cancelorder|batchorder|cancelallorders(?:after)?|withdrawaltospotwallet|unwindqueue|assignmentprogram`;
  - LATER_PHASE_CLASSES adds KrakenTradeFace and KrakenUserStream.
- NEW tests/architecture/rules/scope_kr.py:
  - KR_PLAN = ".cache/kr-design/PLAN.md";
  - KR_PACKAGES = {"trader.adapters.kraken"};
  - KR_GRANTS = ();
  - PINNED_KR_RESTRICTED = ().
- tests/architecture/test_tripwires.py:
  - CODE_PACKAGES |= KR_PACKAGES; ALL_GRANTS += KR_GRANTS;
  - the restricted pin;
  - KR_PACKAGES disjoint from every earlier set;
  - every KR grant names an existing file and ".cache/kr-design".
- pyproject.toml plus tests/architecture/rules/contracts.py (a ContractSpec and a breaking fixture each):
  - AR-D-06-SEAM-KR and AR-D-06-WS-KR (source trader.adapters.kraken; forbidden lists equal to the pinned AR-D-06-SEAM's and AR-D-06-WS's);
  - AR-MV-INDEP modules += trader.adapters.kraken;
  - tests/architecture/test_import_contracts_mv.py: the VENUE_ADAPTERS pin becomes four.
- tests/architecture/test_venue_static.py: "kraken", "xbt" and "futures.kraken" join the forbidden words in risk_*.py, venue*.py, coin_map.py, two_leg.py, settlement.py and xv.py.
- NEW tests/unit/boundary/test_scope_kr_rule.py, with tests/unit/boundary/data/kraken_paths.txt and a README there:
  - it lists every write and deny path named in [J] and in the saved DOC copies under account-costs-history/evidence/docs (send-order, initiate-wallet-transfer, initiate-withdrawal-to-spot-wallet, set-leverage-settings and the others);
  - each must be a finding, and each listed read must be clean;
  - a hypothesis property: any unlisted derivatives/api/v3/<name> is denied.
- tests/unit/domain/test_venues.py, test_contract_segments.py, test_contract_family.py (member pin 5). The guard tests are parametrized over EVERY non-Binance segment: KRAKEN_PF raises ValueError on each Binance-only site of MV K1.
- docs/GLOSSARY.md rows: KRAKEN_PF, HMAC_SHA512, XBT is BTC.

Public names: VenueId.KRAKEN, ContractVenue.KRAKEN_PF, MarginModel.KRAKEN_PF, CredentialKind.HMAC_SHA512, kraken_path_denied, KRAKEN_READ_GROUPS, KRAKEN_READS.

Behaviour:
- Every existing result and golden is unchanged.
- KRAKEN_PF passed to any Binance-only function raises ValueError before any I/O.

Keys: none.

Mutations, each killed:
- K0-1 venue_of(KRAKEN_PF) = BINANCE;
- K0-2 KRAKEN_PF unit CONTRACT_LINEAR;
- K0-3 `kraken` dropped from _PROVIDER_HOST;
- K0-4 sendorder put on KRAKEN_READS;
- K0-5 kraken missing from AR-MV-INDEP;
- K0-6 the descriptor uses CredentialKind.HMAC;
- K0-7 a guarded Binance site rewritten as `!= ContractVenue.COIN_M`;
- K0-8 derivatives/api/v4/sendorder not flagged;
- K0-9 api/auth/v1/api-keys/v3/create not flagged;
- K0-10 the placeholder _SEGMENT_RULES row admits CRYPTO_PERPETUAL.

Acceptance: GATE (a) GREEN; no Binance, Bybit or OKX golden changed; KR_GRANTS empty.

Must NOT:
- add a grant or a key;
- touch the brain worktree;
- rename any member;
- change MV_GRANTS or scope_mv.py.

---------------------------------------------------------------------------------------------------
### KR1 Settlement in L0 and the Kraken risk rows (M; gate a; main tree)
Slot: right after KR0, before #6 P4-R5. LA-KR4 appends P4 AMENDMENT 9 at the same time.

Files:
- NEW src/trader_domain/settlement.py (no venue words):
  - SettlementAsset {USDT, USDC, USD};
  - SettlementQuote {usdt_usd: Decimal, source: str, as_of_ms: int};
  - FxRole {EQUITY, EXPOSURE, LOSS, REFERENCE, FLOW}; REFERENCE (reference capital R) and FLOW (deposits, withdrawals, activation) take the EQUITY factor, so a flow is NAV-neutral (4.4; MVP-6);
  - to_aggregate_unit(amount, asset, role, quote | None, p_last | None, now_ms, limits) -> Decimal, rounded down for EQUITY, REFERENCE and FLOW and up for EXPOSURE and LOSS; a stale quote gives the worse of the worst case within b and the factor at p_last (4.4);
  - BasisState {OK, TWO_LEG_BLOCKED, EXTREME, UNKNOWN};
  - basis_state(quote, now_ms, limits, previous, since_ms), with hysteresis, one level at a time: EXTREME clears to TWO_LEG_BLOCKED after risk.inv.settlement.clear_s with |1 − p| < 0.01, and TWO_LEG_BLOCKED clears to OK after clear_s with |1 − p| < 0.005; the clock restarts whenever |1 − p| is at or above the half; UNKNOWN returns to the state held before staleness.
- src/trader_domain/risk_inputs.py:
  - the KRAKEN_PF _SEGMENT_RULES row: families {CRYPTO_PERPETUAL, UNKNOWN}, BASE, minimum quantity = the step, no minimum notional;
  - PoolBalance asset "USD", admitted only for KRAKEN_PF;
  - AccountModes for KRAKEN:
    - one_way: True (net only, DOC S-FAQ);
    - single_asset_ok: True only when the flex wallet holds no collateral other than USD or USDT (Q-KR2: never other coins; a USDC balance is refused too, so no USDC quote is needed), else None, which refuses with RISK.ACCOUNT_MODE_UNSUPPORTED and the fix line "keep only USDT or USD in the Kraken derivatives wallet";
    - unified_wallet: bool | None (U-KR-27). True refuses entries with RISK.ACCOUNT_MODE_UNSUPPORTED (protection, reduce, cancel and B1-B4 stay allowed). False passes. None (the WS field absent) refuses at connect A5 with a NEEDS_YOU line until his one-time recorded confirmation. A later frame with True always latches the refusal;
    - trading_locked: general != FULL_ACCESS;
    - pnl_usd_symbols: the symbols whose effective PnL currency is USD (KC6: preferences[s] else accountWidePnlCurrency); an entry on a symbol outside it is refused with RISK.ACCOUNT_MODE_UNSUPPORTED until mode_setup has written and read back USD for it;
  - RiskInputs gains settlement: SettlementQuote | None, and basis: BasisState.
- src/trader_domain/venue_liquidation.py: kraken_isolated_line, as in 4.4.
- src/trader_domain/risk_money.py: the KRAKEN_PF row wired to the line; funding_estimate gains the CONTINUOUS_HOURLY model (pro rata), with the worst case capped by the instrument's maxRelativeFundingRate and minRelativeFundingRate (4.5), never a constant; the CONTINUOUS_HOURLY CostTerms for loss_per_unit use funding_intervals = venue.kraken.funding_risk_h (4.5), and risk.inv.funding_intervals applies to DISCRETE models only.
- src/trader_domain/risk_codes.py, appended (the regex is unchanged):
  - RISK.SETTLEMENT_BASIS_EXTREME;
  - NTC.SETTLEMENT_FX_UNKNOWN;
  - NTC.SETTLEMENT_BASIS_TWO_LEG;
  - RISK.INSTRUMENT_DISLOCATED;
  - RISK.VENUE_POSITION_CAP.
- Config (src/trader/config/keys.py, registry, defaults.export.toml, tests/unit/config/*):
  - risk.limits.settlement.max_usdt_usd_basis 0.02 (H; range 0.005..0.05; smaller is tighter);
  - risk.limits.settlement.two_leg_max_basis 0.01 (H; at most the first; smaller is tighter);
  - risk.inv.settlement.quote_max_age_ms 120000 (C);
  - risk.inv.settlement.clear_s 3600 (C);
  - venue.kraken.fee_max_taker_bps 10 (H; smaller is tighter). The loader refuses a value above the guard's CeilingView f_v(KRAKEN) × 10,000 (the same rule as max_usdt_usd_basis below), and so does a start-up check against a changed CeilingView, with the NEEDS_YOU line "Kraken fee cap above the safe box's fee ceiling" and its Arabic fix line, never KC26's consumer-schedule message. So the guard's W never understates fees, and an order of edits can never leave Kraken silently BLOCKED_FEES;
  - risk.limits.settlement.max_usdt_usd_basis must be at most the guard's CeilingView basis b (the loader refuses a larger value), so core's EXTREME latch is never looser than the guard's;
  - venue.kraken.funding_reserve_h 24 (C);
  - venue.kraken.funding_risk_h 24 (C), the loss-per-unit funding horizon on CONTINUOUS_HOURLY;
  - venue.kraken.collar_margin 0.02 (C), the distance kept inside the 20 % collar by the emergency close;
  - venue.kraken.trailing_max 30 (C);
  - venue.fixed_ip "84.8.101.215" (H), consumed by judge_kraken (the guard holds its own copy as a safe-box constant, [J]);
  - tighter_or_equal direction rows (P4 R2 law).
- tests/architecture/test_risk_static.py, rule SET-1: no `+` and no sum() over amounts of two different SettlementAsset values outside settlement.py. It is an AST check on typed helpers; the engineer records the exact rule.

Tests:
- Fraction oracles: for every p in [0.90, 1.10], the equity factor ≤ 1 ≤ the exposure factor; an unknown or stale quote gives the worse of the worst case within b and the factor at p_last (golden: p_last 0.95 then stale gives the loss factor 1/0.95, not 1/0.98); REFERENCE and FLOW equal the EQUITY factor.
- The CONTINUOUS_HOURLY loss-per-unit goldens: relativeFundingRate 1 bps per hour adverse gives a funding term of 24 bps, not 3; only relativeFundingRatePrediction adverse at 1 bps per hour (relativeFundingRate favourable) also gives 24 bps; from the LIVE 2026-10-16T03:51:10Z row, a PF_DOGEUSD long has r_h = 2.08e-05 (a 24 h term of 4.99 bps), not 1.32e-05, and a PF_XBTUSD long of N 49 USD has an R9 reserve of 24 × 1.91e-05 × 49 ≈ 0.022 USD, not 1,842 USD.
- Byte-identity: with no USD pool, every P4 R0-R4 golden and output is unchanged (the MVP-7 precursor).
- Goldens:
  - LP 65,859;
  - the NOTIONAL tier basis;
  - the hysteresis table on the ManualClock (the same list as the KR12 basis goldens, so KR1 and KR12 test one table);
  - the AccountModes truth table;
  - RISK.VENUE_POSITION_CAP at maxPositionSize.

Mutations:
- K1-1 equity with max(1, 1/p);
- K1-2 exposure with min(1, 1/p);
- K1-3 a stale quote treated as fresh;
- K1-4 the basis state never leaves OK;
- K1-5 the Kraken line without the fee term;
- K1-6 the QUANTITY tier basis;
- K1-7 a BTC-collateral wallet accepted as single_asset_ok;
- K1-8 funding_estimate for KRAKEN_PF as 8-hour discrete;
- K1-9 SET-1 blind to a USD + USDT sum through a helper;
- K1-10 unified_wallet True accepted;
- K1-11 the CONTINUOUS_HOURLY loss-per-unit term uses risk.inv.funding_intervals (3 h);
- K1-12 a USDC balance accepted as single-asset;
- K1-13 a stale quote ignores a worse p_last;
- K1-14 FLOW converted with the LOSS factor;
- K1-15 the absolute fundingRatePrediction used in r_h (killed by the PF_XBTUSD golden);
- K1-16 an entry on a symbol outside pnl_usd_symbols accepted.

Acceptance: GATE (a). P4 R0-R4 goldens unchanged.

Must NOT:
- change the meaning of an existing code;
- put a venue name in settlement.py;
- implement the aggregate layer (KR12).

---------------------------------------------------------------------------------------------------
### KR2 XV kernels in L0 (M; gate a, b; new files; parallel)
Slot: after KR1, before MV4.

Files:
- NEW src/trader_domain/xv.py;
- NEW tests/unit/xv/test_xv_properties.py (one property file, at most about 3 s at the dev profile);
- NEW tests/unit/xv/test_xv_goldens.py.

Public names:
- fx_factor(asset, quote, role);
- fx_log_ratio(mid_a, asset_a, mid_b, asset_b, quote);
- Baseline (an immutable window of (t_ms, d) samples) and baseline_value(window, now_ms, limits) -> Decimal | None;
- deviation(d, b);
- executable_gap(bid_a, ask_b, assets, quote, b);
- RoundTripCost and round_trip_cost(fees, spreads, impacts, latency_drift);
- burst_flag(events, quote_volume_1h, now_ms, limits);
- leader(moves) -> LeadResult {venue | UNKNOWN, lag_ms};
- funding_per_hour(rate, interval_s, model);
- XvSnapshot (frozen; every field carries its as_of).

Behaviour:
- d = ln(mid_a·fx_a / mid_b·fx_b), with fx = 1 for USDT and USDC and 1/p for USD.
- b = the median over xv.baseline_s; None below xv.min_baseline_s of samples.
- z = d − b; g = ln(bid_a·fx_a / ask_b·fx_b) − b.
- A burst is at least xv.burst_forceorders forceOrder events in 60 s, or a liquidation notional of at least xv.burst_share_1h × the venue's 1 h quote volume.
- leader orders the venues by EXCHANGE event time corrected by each venue's clock offset. Our receive time alone is never used; receive-time order is a flagged fallback.
- Decimal with an explicit context.

Keys (class C): xv.baseline_s 3600, xv.min_baseline_s 1800, xv.sample_ms 1000, xv.armed_ms 250, xv.burst_forceorders 3, xv.burst_share_1h 0.001, xv.move_sigma 3.

Tests:
- Properties:
  - a constant level L in d gives z → 0 (a stable basis is never a gap);
  - swapping a and b negates z and d;
  - g ≤ z when bid ≤ mid ≤ ask;
  - fx symmetry;
  - funding_per_hour of an 8-hour rate equals rate/8.
- Goldens from quant-xarb F15 and F16: BTC raw level −4.95 bps; z max 5.4 bps.

Mutations:
- X-1 b fixed at 0 (parity);
- X-2 fx ignored;
- X-3 g computed from mids;
- X-4 a single liquidation counted as a burst;
- X-5 the leader by receive time;
- X-6 an 8-hour rate passed through unscaled.

Acceptance: GATE (a), (b). The arm64 perf check: 40 coins × 6 pairs × 1 Hz in ≤ 2 ms of CPU per second.

Must NOT: perform I/O; read a clock; name a venue.

---------------------------------------------------------------------------------------------------
### KR3 Kraken rows in the coin map, key verdicts, venue links and routing (S; gate a; MV worktree of MV2-MV4, else main)
Slot: after MV4 and KR2. It replaces the placeholders that MV2-MV4 added. It edits files MV2-MV4 create, so it runs in their worktree before MERGE-B, or on the main tree (law 2: "parallel" is new files only).

Files: coin_map.py, venue_keys.py, venue_status.py and venue_routing.py (Kraken rows only), their tests, and trimmed fixtures (Kraken instruments under 100 KB).

Behaviour:
- Coin map:
  - the Kraken coin comes from instruments.base, never from the symbol stem, the ticker pair or the /accounts currency; multiplier 1;
  - every Kraken match is price-confirmed on FX-adjusted marks within map.max_price_dev (0.02), on map.confirm_reads (2) reads at least map.confirm_gap_s apart (MV2 now confirms EVERY cross-venue match, per [A]);
  - goldens: Kraken PEPE against Binance 1000PEPE gives MATCHED (multiplier 1000 on the Binance side); OKX QNT 36.82 against Kraken QNT 203.96 gives CONFLICT; Kraken XBT gives BTC.
- judge_kraken: the truth table of 4.7, exhaustive over general × transfer × CIDR {exact /32: PASS; the bare IP 84.8.101.215: PASS; it plus others (another /32, a wider IPv4 range such as 128.0.0.0/1): FAIL; it plus an IPv6 block (2001:db8::/32, ::/0): FAIL; an unparsable entry: FAIL; absent: FAIL; empty: FAIL} × the legacy allowedCidrBlock {null, equal to the fixed /32, anything else} × UNKNOWN. An empty list with the legacy field = the fixed IP is FAIL; a legacy value other than the fixed IP is FAIL.
- VENUE_LINKS: U-KR-15 is SETTLED: Kraken's official link is https://support.kraken.com/hc/en-us/articles/360022839451 (fetched 2026-10-16). That page describes the older Derivatives-settings flow and leaves out the IP step, so the portal card shows the link together with the LA-KR8 key-creation text (Kraken Pro > Settings > Connections & API > Futures trading API > Create API key; IP address restriction ON with only 84.8.101.215). The page is never the only instruction.
- Routing:
  - E3 and the premium term use xv.deviation (KC13);
  - with p unknown: NoRoute(KRAKEN, SETTLEMENT_FX_UNKNOWN); with BasisState EXTREME: NoRoute(KRAKEN, SETTLEMENT_BASIS_EXTREME);
  - funding_paid for KRAKEN uses the CONTINUOUS_HOURLY model;
  - venue.routing.order gains KRAKEN, last (H);
  - goldens: BTC at 200 USD gives Binance and Bybit SIZE_BELOW_MINIMUM, OKX 0.06 contracts (0.0006 BTC) and Kraken 0.0006 BTC. OKX wins by the tie rule (spread 0.01 against 0.12 bps); with OKX excluded, Kraken is chosen.

Mutations:
- K3-1 the coin from the ticker pair (XBT);
- K3-2 transfer READ_ONLY passes;
- K3-3 an empty CIDR list passes;
- K3-4 the premium at par (no fx);
- K3-5 a name match without price confirmation;
- K3-6 Kraken first in the tie order;
- K3-7 a legacy allowedCidrBlock outside allowedCidrBlocks ignored;
- K3-8 an extra block beside the fixed IP passes ([FIXED/32, HOME/32], [FIXED/32, ::/0], [FIXED/32, 128.0.0.0/1], or [] with the legacy field = FIXED).

Acceptance: GATE (a).

Must NOT: perform I/O; re-implement a P4 limit.

---------------------------------------------------------------------------------------------------
### KR4 Transport and stream seam rows for Kraken (S; gate a, b; main tree)
Slot: after MV5.

Files: stream_seam.py, scrub.py, tests/unit/transport/*, tests/unit/stream/*.

Behaviour:
- ControlDialect.KRAKEN: a WebSocket protocol ping every venue.kraken.ws_ping_s (30), with the heartbeat feed as the proof of liveness.
- StreamRoute.KRAKEN_PUBLIC (/ws/v1).
- Per-dialect bounds: subscribe frames are {"event":"subscribe","feed":F,"product_ids":[...]}; at most 100 requests a second per connection; at most 100 connections.
- scrub redacts the APIKey, Authent and Nonce headers and the JSON fields api_key, original_challenge and signed_challenge.
- Binance, Bybit and OKX control frames stay byte-identical.

Keys (class C): venue.kraken.ws_ping_s 30.

Mutations:
- K4-1 Authent not redacted;
- K4-2 a ping interval above 60 s;
- K4-3 a raw-send method added (static test).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR5 KrakenBookSync (S; gate a, b; MV worktree of MV6, else main)
Slot: after MV6. It appends to ws_book.py, which MV6 creates, so it runs in MV6's worktree before MERGE-B, or on the main tree.

Files: src/trader_domain/ws_book.py (KrakenBookSync appended); tests with the kraken-api ws-probe frames.

Behaviour:
- book_snapshot replaces the book (full depth);
- a delta with qty 0 deletes the level;
- seq must equal last + 1 PER PRODUCT, else GAP and a Resync (unsubscribe, then subscribe for a fresh snapshot);
- prices and sizes are exact Decimals from the frame;
- side buy goes to bids and sell to asks;
- last_confirmed_ms is the last frame with continuity proven; routing freshness uses it.
- No checksum exists. The time-windowed, two-in-a-row top check of KR9 covers integrity; a crossed or locked local top (bid ≥ ask) is reported at once.

Tests:
- a replay of the 46,960 captured deltas (zero gaps, uncrossed at the end);
- a property: random delta sequences against a dict oracle;
- a gap fixture.

Mutations:
- K5-1 a gap accepted;
- K5-2 qty 0 ignored;
- K5-3 seq tracked per connection instead of per product.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR6 Kraken public read adapter (L; gate a, b; new package files; parallel)
Slot: after MV8, KR4, KR5 and LA-KR1.

Files, src/trader/adapters/kraken/:
- settings.py: https://futures.kraken.com and wss://futures.kraken.com/ws/v1 are the ONLY SCOPE-URL grants, added to KR_GRANTS.
- endpoints.py, the public READ table (GET):
  - /derivatives/api/v3/{instruments, instruments/status, tickers, tickers/<PF>, orderbook, history, historical-funding-rates};
  - /api/charts/v1/{trade, mark, spot}/<PF>/<res>;
  - /api/charts/v1/analytics/<PF>/<type>;
  - /api/history/v3/market/<PF>/{executions, price}.
- budget.py: venue.kraken.public_rps (2). A Cloudflare 429, 1015 or 403 stops every Kraken public REST call of core for 600 s and raises VENUE_DOWN for the REST-fed data (the SettlementQuote stays fresh from the WS ticker, KC9). No entry hold follows (4.8: core and sbox never share an IP while anything is signed for trading). The budget assumes the archive and the recorder share that IP; their refusals are never read by core.
- outcomes.py: the read error table (the five REST shapes of 4.6, the history service's text/plain 429 with rate-limit-reset included; WS "alert"; plain-text charts errors), mapped to the L0 OutcomeClass.
- parse_instruments.py:
  - output: ContractRecord(KRAKEN_PF) plus InstrumentRiskSpec;
  - admitted only when all of these hold (4.1, KC4): type flexible_futures; ^PF_; tradeable; not suspended; not isExpired; a category in the 13-category allow-list (other categories give family UNKNOWN); tradfi false; countriesBanned without "SA"; platformsPermitted contains venue.kraken.platform (H, default payward_digital_solutions);
  - postOnly markets are watched, never entered;
  - a row that fails to parse (for example a lowercase-x non-crypto base such as GLDx) gives family UNKNOWN for that row only, never a failure of the whole list;
  - step = 10^(−contractValueTradePrecision); tick = tickSize;
  - BracketTable(NOTIONAL) = marginSchedules[venue.kraken.platform].retail when present, else retailMarginLevels; max leverage = 1/IM0 of the chosen table;
  - maxPositionSize, maxOpenInterestUsd, maxOpenInterestShare, makerProtectionMillis, maxRelativeFundingRate and minRelativeFundingRate are kept on InstrumentRiskSpec; openingDate gives onboard_ms.
- parse_market.py:
  - tickers: volumeQuote = 24 h USD; bid, ask, mark and index; relativeFundingRate and relativeFundingRatePrediction per hour (the absolute fundingRate and fundingRatePrediction are parsed and kept for the logged cross-check only, 4.5); openInterest in coins; the PF_USDTUSD index;
  - the full-depth orderbook (no seq);
  - history trades with their type;
  - historical funding;
  - instruments/status.
- history_reads.py, for the lab importer only:
  - decimal strings;
  - time units per analytics type (seconds, except funding in ms);
  - paging: more_candles, and more with an empty window means step forward;
  - at most 2,000 rows per call.
- stream_catalog.py and stream_codec.py:
  - feeds ticker, ticker_lite, book, trade and heartbeat; events info, subscribed and alert;
  - trade types {fill, liquidation, partialLiquidation, "partial liquidation", assignment, termination, block};
  - next_funding_rate_time is an absolute time in ms;
  - a perpetual ticker frame without relative_funding_rate or relative_funding_rate_prediction means 0.0 (DOC: "If zero, field is not populated"), not stale; a REST row without relativeFundingRatePrediction uses relativeFundingRate alone.

Tests:
- tests/unit/adapters/kraken/ with the fixtures (README);
- the admission count of 163 on the 2026-10-16 capture;
- one test per doc/live discrepancy (O1-O13 of the kraken-api report);
- the negative-precision lots (PEPE 1,000, PUMP 100);
- funding goldens from the LIVE 2026-10-16T03:51:10Z rows (kraken-api/live/tickers.json, fixtures/tickers_selected.json): PF_XBTUSD prediction 1.9108e-05, not 1.5668; a PF_PEPEUSD short has the adverse rate 3.24e-05 (relativeFundingRatePrediction), not 1.3e-10 (the absolute fundingRatePrediction); a WS frame with the prediction field absent parses as 0.0.

Mutations:
- K6-1 xStocks admitted;
- K6-2 PI_ admitted;
- K6-3 the step taken from tickSize;
- K6-4 the coin taken from the ticker pair;
- K6-5 a 429 does not stop the pool;
- K6-6 funding assumed 8-hourly;
- K6-7 liquidation trades dropped;
- K6-8 only one partial-liquidation spelling accepted;
- K6-9 the analytics funding time read as seconds;
- K6-10 a Stablecoin-category contract admitted;
- K6-11 a constant 0.005 funding cap instead of the instrument's maxRelativeFundingRate (golden PF_ACEUSD 0.02);
- K6-12 the top-level retailMarginLevels used for a platform with its own schedule (goldens: the europa schedule gives 10x, the dlt schedule 2x on PF_XBTUSD);
- K6-13 one unparsable row fails the whole instrument list;
- K6-14 an absolute funding field (fundingRatePrediction or funding_rate_prediction) used as a rate (killed by the PF_XBTUSD and PF_PEPEUSD goldens).

Acceptance: GATE (a), (b). KR_GRANTS gains exactly the settings.py SCOPE-URL rows, pinned.

Must NOT:
- sign anything;
- name a write path;
- open a private feed;
- contact api.kraken.com or demo-futures.kraken.com.

---------------------------------------------------------------------------------------------------
### KR7 Kraken key, account and preference reads (M; gate a, b; arm64; main tree)
Slot: after MV10 and KR6. No signer is needed: core never builds signed bytes (KC20).

Files: src/trader/adapters/kraken/key_reads.py and account_reads.py, with exact grants for the GET reads of leveragepreferences and pnlpreferences; tests.

Public names: read_key_permissions, read_account, read_account_modes, read_notifications.

Behaviour. These are signed reads sent as WriteRequests {venue, segment, endpoint_id, params} through the SAFE BOX's SignedVenueClient port. Tests use a recording SignedVenueClient double that asserts each WriteRequest and returns the KR6 shape fixtures; no signer or builder runs in KR7's tests.
- GET /api/auth/v1/api-keys/v3/check gives KeyPermissions through judge_kraken. The signed path forms are SAFE-BOX constants, one per service, KRAKEN_AUTH_PATH_FORM and KRAKEN_HISTORY_PATH_FORM {FULL, SHORT} in sign/kraken.py (KR15; default FULL, each settled by RC-KR1, U-KR-2), never a core flag.
- GET accounts: the flex values give the USD pool and AccountModes.single_asset_ok. Fields: collateralValue, marginEquity, availableMargin, initialMarginWithOrders, initialMargin, maintenanceMargin, unrealizedFunding, and currencies {quantity, value, collateral, available}. available := marginEquity − initialMarginWithOrders (4.4).
- GET pnlpreferences (accountWidePnlCurrency plus the per-market preferences; read_account_modes computes the effective currency per symbol and AccountModes.pnl_usd_symbols, KC6), leveragepreferences and self-trade-strategy.
- GET notifications.
- GET trading/instruments: the account's tradable set. No documented field names the account's platform (4.7 A4). If RC-KR1 change 8 finds such a field (or a per-account margin field), it must equal venue.kraken.platform, else RISK.ACCOUNT_MODE_UNSUPPORTED, and KR6 parse_instruments and the guard's market view use it in place of the configured platform. Otherwise U-KR-7 stays UNVERIFIED until KR24 D2, never a refusal by itself; the diagnostic of 4.7 A4 (a market permitted only to venue.kraken.platform is present) is recorded.

Tests:
- the WriteRequest contract per read: endpoint_id, segment and a closed params set for v3/check, accounts, pnlpreferences, leveragepreferences, self-trade-strategy, notifications and trading/instruments;
- a static test: no URL, query string or auth header is built in trader/adapters/kraken;
- shape fixtures for each read;
- the MV2 verdict wiring.

Mutations:
- K7-1 a read sent with an endpoint_id outside the planning table;
- K7-2 a query string built in core;
- K7-3 an unknown param passed to a read;
- K7-4 balanceValue used as equity;
- K7-5 a wallet holding BTC collateral accepted as single-asset;
- K7-6 availableMargin used while a resting entry is open (initialMarginWithOrders ignored);
- K7-7 a missing account-platform field read as a mismatch (Kraken refused for ever);
- K7-8 the account-wide PnL currency used for a symbol that has its own preference.

Acceptance: GATE (a), (b).

Must NOT: hold a secret in core; add a write path.

---------------------------------------------------------------------------------------------------
### KR8 FakeKraken, read side (L; gate a; tests only; parallel, new files only)
Slot: after MV11 and KR7; merged before KR9.

Files (NEW files only, so the task is worktree-eligible like MV11/MV16):
- NEW tests/contract/venue/kraken_venue.py, kraken_server.py and kraken_wire_facts.py;
- NEW test_fake_fidelity_kraken.py: each row cites a DOC URL and section, a LIVE fixture, or a named switch;
- NEW tests/contract/venue/kraken_faults.py, registered through the existing fault-name lookup, and NEW test_fake_determinism_kraken.py (PYTHONHASHSEED 0, 1, 4242). faults.py and test_fake_determinism.py are not edited.

Behaviour: an independent wire truth model (loopback HTTP and TLS, plus WS) sharing no code with src except the transport seam types and the L0 models.
- Authent verification, with both path forms behind AUTH_PATH_FORM, one setting per service (auth, history).
- Nonce rules: nonceBelowThreshold, nonceDuplicate and a short out-of-order tolerance.
- v3/check, with the CIDR enforced against the configured loopback source.
- flex accounts and preferences.
- Public endpoints, including the five error shapes (the history text/plain 429 with rate-limit-reset among them).
- /tickers and the WS ticker carry both the absolute and the relative funding prediction (DOC get-tickers.md:275-299; LIVE ws-probe.json), and a WS frame omits a zero relative field.
- Cloudflare 429 and 1015 (plain body).
- WS: info, subscribe, alert, the challenge flow, book seq, the ticker at about 1.6 Hz, heartbeat, and trades with every liquidation type.
- FORBIDDEN_CALLED on every NEVER path of [J].
- Switches: AUTH_PATH_FORM (per service), KEY_EXPIRES (U-KR-8), RATE_SCOPE_IP (U-KR-11), CF_BLOCK, MAINTENANCE, UNIFIED_BALANCES {true, false, absent} × location {top, flex_futures} (U-KR-27), PNL_ACCOUNT_WIDE {USD, EUR} with per-market overrides (KC6).
- The WS ticker of PF_USDTUSD carries "index" (the SettlementQuote's first source).

Meta-mutations, killed by the fidelity file:
- FK-01 nonce reuse accepted;
- FK-02 CIDR not enforced;
- FK-03 the transfer level ignored;
- FK-04 a book delta that skips seq accepted;
- FK-05 every error answered in one shape only.

Acceptance: GATE (a). About 80 read rows.

---------------------------------------------------------------------------------------------------
### KR9 Kraken hub, scan poller and the settlement quote (L; gate a, b; arm64, perf; main tree)
Slot: after MV12 and KR8.

Files:
- the Kraken rows in trader/marketdata/venue/{session, state, scan, verdicts, markets}.py (the MV12 components, configured for Kraken);
- NEW trader/marketdata/venue/settlement_quote.py;
- `ctl market --venue kraken`;
- the early portal card hook.

Behaviour (4.8):
- the hub instance with watch_max, depth_set_max and 5 Hz conflation;
- the scan poller: /tickers and /instruments/status every venue.kraken.scan_poll_s (60);
- the SettlementQuote has two sources (KC9): the always-on WS ticker of PF_USDTUSD (its "index") and the PF_USDTUSD indexPrice of the REST poll (never the mark). p = the newest valid value, each with its own as_of; when both are fresh and differ by more than 5 bps, each FxRole uses the worse of its two factors (EQUITY, REFERENCE and FLOW the smaller; EXPOSURE and LOSS the larger) and basis_state uses the p with the larger |1 − p| (KC9). A refused or failed REST answer (Cloudflare 429/403/1015, apiLimitExceeded, 5xx, maintenance) leaves BasisState unchanged while the WS is up;
- BasisState is computed on each new quote; entering EXTREME, and the stale-quote block of 4.4, send the [J] templates KR_BASIS_EXTREME and KR_FX_UNKNOWN_BLOCK through mail.send (the call sits in KR12's composition);
- book-top cross-check (no checksum; REST has no seq):
  - (1) Ring of top changes. For each depth-set symbol the hub keeps a ring of (WS book frame timestamp, best bid, best ask), adding an entry only when the top changes, over venue.kraken.topcheck_window_ms (2,000);
  - (2) Window match. When a /tickers poll returns with serverTime T, the REST bid passes if it equals the local best bid at any moment in [T − window, T + venue.kraken.topcheck_skew_ms (250)], within venue.kraken.topcheck_tol_ticks (0); the same for the ask. A symbol with no top change in the window is compared with its current top. No extra REST call is needed;
  - (3) Confirm before acting. A failure never resyncs by itself. It schedules one confirm read of /tickers/<PF> (one symbol, about 1 KB, inside public_rps) after venue.kraken.topcheck_confirm_s (5), judged the same way. Only two failures in a row mean DESYNC and a Resync (MD-33, MARKET_INTELLIGENCE.md :307, the Binance top-check rule). A crossed or locked local top (bid ≥ ask) resyncs at once;
  - (4) Log-only start. Each result and |Δ| in ticks is counted per symbol and shown on the Kraken card. The Resync stays log-only until the 1 h `ctl market --venue kraken` run on the router shows at least 99 % window matches on BTC and ETH (recorded in the run note);
- instruments daily and on events;
- the clock estimator from serverTime and the heartbeat;
- the watch set's tops, funding, marks and liquidation prints recorded at 1 Hz, gzip JSONL, NO age prune, under the storage governor of readme :169 as raw high-volume tape with a 1-minute summary.

Keys (class C): venue.kraken.watch_max 40, depth_set_max 10, conflate_hz 5, scan_poll_s 60, public_rps 2, topcheck_window_ms 2000, topcheck_skew_ms 250, topcheck_tol_ticks 0, topcheck_confirm_s 5.

Tests:
- the hub with FakeKraken streams; reconnect; coin-map integration;
- arm64 perf: a replay at the LIVE BTC rate (600 deltas/s) plus 40 tickers for 60 s, with core loop lag p99 ≤ 20 ms and the CPU recorded;
- top check: a REST top equal to a local top from 300 ms earlier is a PASS; a phantom level 1 tick inside the touch, held 10 s, is DESYNC after the confirm; a crossed top resyncs at once; a burst replay at book lag p99 (475 ms) causes zero Resyncs;
- FakeKraken CF_BLOCK on every REST path for 900 s with the WS ticker live gives a fresh quote, BasisState OK, and Kraken entries still admitted;
- two fresh sources that differ: WS 0.9990 and REST 0.9980 give the EQUITY factor min(1, 1/0.9980) = 1, the LOSS factor 1/0.9980, and basis_state judged at 0.9980.

Mutations:
- K9-1 a stale quote published as fresh;
- K9-2 the mark used for p;
- K9-3 the dislocation flag ignored;
- K9-4 no top cross-check;
- K9-5 the scan poller over its budget;
- K9-6 a Resync on a single mismatch;
- K9-7 the latest top compared without the time window;
- K9-8 a crossed top not resynced at once;
- K9-9 the quote taken from REST only.

Acceptance: GATE (a), (b). He runs `ctl market --venue kraken` on the router (public data). The CPU and memory numbers go into the note.

Must NOT: change the Binance MarketHub; subscribe books for the whole universe.

---------------------------------------------------------------------------------------------------
### KR10 The XV monitor at runtime (M; gate a, b; arm64; main tree)
Slot: after KR9 and KR2; before MV25 if possible (E3 has the KC13 fallback).

Files: NEW src/trader/intel/xv_monitor.py; core wiring; tests.

Public names: XvMonitor, xv_snapshot(coin), the XvSnapshot stream.

Behaviour:
- Inputs: the VenueMarkets tops of all four venues, the SettlementQuote, liquidation events per venue and funding per venue.
- Output: an XvSnapshot per coin listed on two or more venues, every xv.sample_ms (every xv.armed_ms for armed coins), with the 4.9 fields.
- Consumers: the precomputed routing scores (E3, premium), the brain pack builder, the SL-C12 gate and the recording.
- Recording: /data/state/xv/, gzip JSONL at 1 Hz (4 Hz for the 13 Kraken-floor coins), NO age prune; the storage governor keeps it as a summary class (deleted only after every raw class, never automatically before the reserve).
- After a restart the baselines rebuild within xv.min_baseline_s; meanwhile E3 uses its fallback.

Tests:
- Fakes for the four venues;
- a stale venue is excluded;
- a USDT shock on FakeKraken moves p, not z;
- Kraken alone never produces a "confirmed" flag;
- arm64 CPU for 40 coins.

Mutations:
- K10-1 z from the raw ratio;
- K10-2 a stale venue included;
- K10-3 Kraken alone confirms;
- K10-4 the baseline not rebuilt after a restart (a stale b used).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR11 Kraken announcements and maintenance notices (S; gate a, b; main tree)
Slot: after MV13 and KR7.

Files: src/trader/adapters/kraken/announcements.py; the VenueEvent kinds mapping; tests.

Behaviour:
- Keyless instrument diffs every venue.events.kraken_instruments_poll_s (900):
  - a new PF_ gives PERP_NEW;
  - isExpired gives DELISTING;
  - postOnly or suspended flips, and changes of margin level or maxPositionSize, give OTHER, shown to the brains;
  - a makerProtectionMillis appearing (or changing) on a traded symbol gives OTHER and re-arms the maker-protection rules of 4.6 for that symbol (the rollout is still widening);
  - an openingDate in the future gives LISTING_NEW.
- After connect, a signed GET /notifications every 300 s. Type maintenance with priority high and expectedDowntimeMinutes gives MAINTENANCE and an IMMEDIATE e-mail: the MV28 template VENUE_MAINTENANCE with KRAKEN in its closed venue enum and the fields expected_downtime_min (int) and start_utc (UTC), sent through mail.send ([J] Mail templates).
- No keyless maintenance notice exists on the allowed host (KC27): before connect, and whenever /notifications fails, maintenance is seen only as VENUE_DOWN.
- Events are deduped, mapped by the coin map, and given to the pack and OP9.
- URLs are never fetched.

Keys (class C): venue.events.kraken_instruments_poll_s 900.

Mutations:
- K11-1 notifications polled without a key (refused by a static test);
- K11-2 a URL fetched;
- K11-3 a margin-level change not emitted;
- K11-4 a new makerProtectionMillis on a traded symbol not emitted.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR12 The aggregate layer across USD and USDT (M; gate a, b; main tree)
Slot: right after MV14, before #18 P4-R12.

Files: src/trader_domain/risk_aggregate.py; the decide() composition; the P4 property files (properties APPENDED, no new file).

Behaviour (4.4):
- every aggregate sum of equity, exposure, loss, reference capital R and flows goes through to_aggregate_unit. Kraken's equity enters by component: E_kr_agg = A + conv(E_kr − C_usdt), A = Σ over USDT rows of quantity × (collateral / value), which needs no p; the residual converts with the EQUITY factor when ≥ 0 and the LOSS factor when < 0. The helper is pool_equity_agg(rows, quote, p_last, now_ms, limits) in risk_aggregate.py (no venue word; each row carries its asset, quantity, value and collateral);
- R_kr_agg is booked in the aggregate unit at each Kraken flow and never revalued: F_agg = the change the flow makes in E_kr_agg at that instant (a USDT row: its quantity change × collateral/value; a USD flow: conv(F) at the EQUITY factor, FxRole FLOW);
- the BasisState gates apply to Kraken entries and mixed two-legs;
- an UNKNOWN quote gives conv the worst case (or p_last if worse) for approvals and new-risk headroom, and refuses Kraken entries (NTC.SETTLEMENT_FX_UNKNOWN); A is unaffected; risk reductions always pass;
- a Kraken flow is USDT or USD moved into or out of the derivatives wallet, or the activation (the FLOW class of [J]'s account-log info values). The venue ledger books that F in USD: the change it makes in E_kr, collateralValue after the haircut, never the deposited quantity and never portfolioValue. The aggregate books F_agg as above. A later move in p is never a flow (MV NavLedger law, flow neutrality);
- the 40 % total-loss stop and any FLATTEN are judged at p_last (par if no fresh p since start), never on the stale worst case alone (4.4; MV :395). A stale p is not a GV-0 estimate while E_kr itself is fresh, so a trip that holds at p_last fires. While the worst case would cross and p_last does not, entries on all venues stay blocked through the headroom, an URGENT e-mail is sent, and the block clears once p is fresh;
- e-mails go through mail.send with the [J] templates: entering EXTREME sends KR_BASIS_EXTREME (fixed per-venue USDT and USD fields); the stale-quote block sends KR_FX_UNKNOWN_BLOCK;
- Kraken's own venue-layer trips are measured in USD and are unit-free (P4 AMENDMENT 7: it stops alone). A USDT fall alone is a Kraken venue loss there (KC7, Q-KR18).

Tests:
- MVP-7 with Kraken absent: byte-identical;
- MVP-8 (new): for p in [0.95, 1.05], the converted aggregate equity is at most the sum at p, and the exposure at least it;
- MVP-9 (new): venue-layer verdicts on a USDT venue never depend on p; with Kraken flat on USDT collateral only, no p in [0.90, 1.10] changes T, the total-loss verdict or any aggregate verdict (P4 AMENDMENT 7: each exchange stops alone; a USDT depeg is reported to him, not traded against);
- MVP-6 extended to Kraken (Fraction oracle): for every p in [0.95, 1.05] and for the UNKNOWN worst case, a Kraken deposit, withdrawal or activation leaves the venue and aggregate NAV, drawdown and R − E unchanged;
- MVP-10 (new): the total-loss verdict with a stale quote equals the verdict at p_last (or par when none), and the headroom with a stale quote is at most the headroom at p_last;
- basis goldens (one table; KR1 uses the same list):
  - p 0.975 gives EXTREME;
  - p 0.989 from OK gives TWO_LEG_BLOCKED;
  - p 0.995 within 3,600 s after a block stays TWO_LEG_BLOCKED (0.005 is not below 0.005);
  - p 0.995 from OK gives OK;
  - p 0.9951 (|1 − p| 0.0049) for 3,600 s after a block gives OK;
  - p 0.9949 (|1 − p| 0.0051) for 3,600 s after a block stays TWO_LEG_BLOCKED;
  - p 1.0049 for 3,600 s after a block gives OK; p 1.0051 for 3,600 s after a block stays TWO_LEG_BLOCKED (the mirror side, so a one-sided test on 1 − p or on p fails);
  - p 0.9951 for 3,599 s after a block stays TWO_LEG_BLOCKED (the clock boundary);
  - p 0.9951 for 3,000 s, then 0.9949 for 1 s, then 0.9951 for 3,599 s stays TWO_LEG_BLOCKED (the clear timer restarts);
  - from EXTREME, p 0.9951 for 3,600 s gives TWO_LEG_BLOCKED, not OK; a further 3,600 s below 0.005 gives OK (one level at a time);
  - a stale quote gives UNKNOWN;
- aggregate goldens:
  - three USDT venues at 600, NAV 1; Kraken activated with 200 USDT at p 0.99864 and a 0.5 % haircut gives the venue F = 198.73 USD and the aggregate ΔE = ΔR = ΔU = 199.00; NAV 1;
  - depeg: USDT venues at E 291 of R 600, Kraken flat on 191.2 USDT at a 0.5 % haircut, R_kr_agg 199.00: at p 0.95, 0.98, 0.99864 and 1.02, T = 1.844 every time, no trip (the round-1 rule gave −1.80 at p 0.98, a false all-venue FLATTEN);
  - stale quote, Kraken on USD collateral (the Q-KR2 option): R_agg 800 with R_kr_agg 200.00, USDT venues at E 292, E_kr 190 USD, p_last 0.99864 (T +2.00), p stale: the worst-case T = 292 + 190/1.02 − 480 = −1.73, so no trip and no FLATTEN; entries blocked; one URGENT e-mail KR_FX_UNKNOWN_BLOCK. With E_kr 192 USD the worst-case T is +0.24: no block and no e-mail;
  - Kraken flat on USDT collateral only, p stale: neither T nor the headroom changes;
  - fresh E_kr, p aged 2 h, total crossed at p_last: the total-loss stop and its FLATTEN fire.

Mutations:
- K12-1 a USD pool summed 1:1;
- K12-2 R summed without conversion;
- K12-3 EXTREME blocks the USDT venues;
- K12-4 UNKNOWN treated as OK;
- K12-5 a risk reduction refused under EXTREME;
- K12-6 hysteresis removed (flapping);
- K12-7 a Kraken USD flow booked at 1/p;
- K12-8 a Kraken flow booked as the deposited USDT quantity in the venue ledger;
- K12-9 R_kr revalued by p in the aggregate (any factor applied to R_kr_agg after booking);
- K12-10 the total-loss stop evaluated with the stale-quote factor;
- K12-11 the clear condition inverted or one-sided (clears on 1 − p > half, or on p < 1 − half);
- K12-12 the clear timer not restarted when |1 − p| returns to the half or above;
- K12-13 a USDT collateral row converted as USD (the whole E_kr × min(1, 1/p));
- K12-14 a stale p treated as a GV-0 estimate while E_kr is fresh (no trip at p_last).

Acceptance: GATE (a), (b). P4 goldens unchanged without Kraken.

Must NOT: size on E_agg; give hedge credit; add a knob beyond KR1's keys.

---------------------------------------------------------------------------------------------------
### KR13 Two-leg across settlement assets (S; gate a; main tree)
Slot: after MV15, which is built with the [A] rule two_leg.max_adverse_widening (outer bound) and the lineage W. If MV15 already shipped with parity, KR13 replaces it and re-pins MV15's goldens once, recording the old vectors in its note.

Files: src/trader_domain/two_leg.py; the risk engine's decide_two_leg; tests.

Behaviour:
- LegSpec gains asset: SettlementAsset;
- TwoLegIntent carries the lineage's W (a ParamSpec, KC12; default 0.01 when absent); the primitive enforces min(W, two_leg.max_adverse_widening);
- the coupled adverse exit evaluates both entry-relative measures of KC12 and closes both legs (SYSTEM, reduce-only) when either reaches W: (i) the FX-converted ln(P_L·fx_L / P_S·fx_S); (ii) the raw own-quote ln(P_L / P_S) on each venue's mark, which needs no p;
- a mixed USD/USDT TwoLegIntent is refused unless BasisState is OK (NTC.SETTLEMENT_BASIS_TWO_LEG). The gate is evaluated once in decide_two_leg (MV15 both-or-neither); the second leg and every unwind are never re-gated;
- an OPEN mixed pair of any lineage closes both legs on entering TWO_LEG_BLOCKED or EXTREME; on UNKNOWN it follows two_leg.unknown_hold_s;
- LeggingRisk uses σ_1s of the thinner venue;
- a Kraken leg's funding re-evaluation runs hourly (the MV rule "re-evaluate on a funding interval change" fires every hour on Kraken).

Tests:
- the depeg path (COMPUTED .cache/kr-design/harden2/quant-risk-r2/money_checks.py): Kraken long / Binance short, N 49.68, constant USD coin price:
  - fresh p falling from 0.9986: the FX-converted widening stays 0; TWO_LEG_BLOCKED closes both legs at p 0.99 (|1 − p| = 0.01; the raw own-quote move is then 0.86 %, below W), with a pair loss of about 0.43 USDT, before the raw-ratio exit and before the Binance 1.5 % stop (0.75 USDT);
  - p stale (UNKNOWN, so BasisState cannot fire) while the Binance mark rises at a constant Kraken USD mark: the raw-ratio exit (ii) fires at a 1.0 % move (the equivalent of p 0.98861), with a pair loss of about 0.50 USDT;
  - the reverse orientation (Kraken short / Binance long) is not closed by (ii), but is closed by the TWO_LEG_BLOCKED rule;
- entry-relative widening goldens;
- a lineage W above the outer bound is refused (CLASS_VIOLATION), and a TwoLegIntent without W uses 0.01;
- BTC legs on Kraken and OKX at 200 USD.

Mutations:
- K13-1 parity divergence;
- K13-2 a mixed plan allowed while TWO_LEG_BLOCKED;
- K13-3 an 8-hour re-evaluation for a Kraken leg;
- K13-4 σ_1s from the thicker venue;
- K13-5 the raw-ratio exit removed (FX loss ignored by the pair exit);
- K13-6 an open mixed pair closed on UNKNOWN;
- K13-7 the outer bound not applied to a lineage W.

Acceptance: GATE (a).

---------------------------------------------------------------------------------------------------
### KR14 FakeKraken, write side (L; gate a; tests only; parallel, new files only)
Slot: after MV16 and KR8; merged before KR15.

Behaviour, in NEW files that extend the KR8 model (kraken_venue_write.py and its fidelity rows; no existing file is edited):
- sendorder answers result "success" with sendStatus.status for EVERY outcome, rejects included (the full status enum of 4.6), plus orderEvents (PLACE, EXECUTION, REJECT, CANCEL, EDIT and the trigger events);
- an ioc remainder is cancelled;
- post is rejected with postWouldExecute;
- reduceOnly never grows a position (wouldNotReducePosition);
- stp, take_profit and trailing_stop trigger on mark, index or last; an stp without limitPrice fills as a market order; switch STOP_TRIGGER_MKT_IOC_1PCT, default ON (conservative): the triggered market order is an IOC with 1 % price protection and the remainder is cancelled (U-KR-28);
- editorder: switch EDIT_STP_NEEDS_LIMIT, default ON: an editorder on an stp without limitPrice gets invalidPrice (DOC edit-order, U-KR-25); an editorder held by maker protection and applied as IOC answers iocWouldNotExecute with the rest removed;
- switch TWO_STOPS_COEXIST (U-KR-30), default true, the same name as P5's FakeBinance switch and si 6.C's MV29 D4 text: when false, a second reduce-only stp on the same position is answered with a configurable status (default wouldNotReducePosition);
- trailing_stop needs triggerSignal (DOC send-order: triggerSignal applies "if placing a stp, take_profit or trailing_stop");
- leverage preference:
  - absent means cross;
  - with maxLeverage, isolated with fixed leverage;
  - GET leveragepreferences lists only the isolated symbols;
  - a change while a position exists is refused (switch);
  - fixedLeverageTooHigh; switch PLATFORM_SCHEDULE {retail, europa, dlt} (U-KR-7): on europa or dlt, a PUT maxLeverage above that schedule's first-tier cap (10x, 2x) is accepted and the next ioc at that leverage answers fixedLeverageTooHigh;
- cliOrdId: uniqueness (clientOrderIdAlreadyExist); more than 100 characters (clientOrderIdTooBig); the switch CLIORDID_UUID_ONLY (clientOrderIdInvalid);
- processBefore gives wouldProcessAfterSpecifiedTime;
- the 20 % collar gives outsidePriceCollar, with a case where the mark moves 1 % during the request;
- the maker-protection hold, switch MAKER_PROTECTION_MS: editAlreadyHeld; settings writes refused while ANY request of the account is held (account scope); trigger-fired orders held longer; on protected markets a released taker cancels the account's own resting order it would match, overriding REJECT_TAKER; switch CANCEL_DURING_HOLD_FILLS, default ON: a non-post-only limit order cancelled during its hold is acknowledged cancelled, then still fills as an IOC at its release time (U-KR-21);
- selfFill under REJECT_TAKER;
- partial liquidation, assignment and unwind fills;
- private feeds:
  - open_orders and open_orders_verbose with reasons;
  - fills with fee_paid, including a maker rebate (negative fee) fixture, and the history execution's feeCalculationInfo.percentageFee;
  - open_positions with liquidation_threshold;
  - balances, with flex_futures.unified_balances per the KR8 switch;
  - account_log;
- GET /api/history/v3/account-log with sort (default desc), from and to by integer id, count (default 500), and one fixture row per info class of [J] (FLOW, PNL, SPOT-SIDE, other), each with margin_account, asset, old_balance and new_balance, plus the position rows a trade also writes; the default Spot-to-Derivatives transfer row is info "cross-exchange transfer" on the flex wallet (U-KR-29); a 429 answered text/plain with rate-limit-reset;
- pnlpreferences: GET returns accountWidePnlCurrency plus per-market preferences; a PUT without symbol is refused (requiredArgumentMissing);
- the "unknown" enum fallback in direction, orderType and trigger fields (a fixture per field);
- the 500-per-10-s cost pool (apiLimitExceeded), fills costing 25 with lastFillTime, and the history pool of 100 per 10 min with the count-based account-log cost (1 / 2 / 3 / 6 / 10);
- switches TRIGGERS_IN_OPENORDERS (U-KR-9), INSUFFICIENT_CLOSING_MARGIN_AT_TRIGGER and POST_BODY_FORM {FORM, QUERY} (U-KR-3).

Meta-mutations, killed:
- FK-06 a duplicate cliOrdId accepted;
- FK-07 reduceOnly grows the position;
- FK-08 cross margin ignored when no preference exists;
- FK-09 a reject answered with result "error" (the fake must mimic "success");
- FK-10 a trigger fired on last when mark was asked;
- FK-11 an editorder on a no-limit stp accepted while EDIT_STP_NEEDS_LIMIT is on;
- FK-12 a settings write accepted while a request on another market is held;
- FK-13 a cancel during the maker-protection hold that never fills while CANCEL_DURING_HOLD_FILLS is on;
- FK-14 a PUT pnlpreferences without symbol accepted;
- FK-15 account-log rows returned in ascending order when no sort is given (the DOC default is desc).

Acceptance: GATE (a). About 90 more rows.

---------------------------------------------------------------------------------------------------
### KR15 The SAFE BOX rows for Kraken (L; gate a, b; main tree, safe box)
Slot: after SI6, SI7 (the mail templates engine) and KR14; before KR16. It fills the SAFE BOX plan's U10 with [J] (inserted there as section 6.D KRAKEN ROWS).

Files:
- src/trader_safebox/data/allowlist/kraken.json: the rows of [J], enabled = true, with the constants block of [J] (fixed IP, platform, nonce flush 10 s, basis b 0.02, f_v 0.0010, collar margin 0.02, clock limits, path forms, view ages), edited only on the safe-box page;
- the CeilingView builder: CeilingView.f_v[KRAKEN] is read from kraken.json F_V (one source per venue; ceilings.default.json keeps 0.0006 for the other venues);
- venues/kraken.py: canonical builders with closed parameter schemas;
- sign/kraken.py: confirmed against [J] (written in SI4), with the persisted nonce counter in the sbox state directory and the constants KRAKEN_AUTH_PATH_FORM and KRAKEN_HISTORY_PATH_FORM (default FULL, each settled by RC-KR1, U-KR-2);
- gate/clock.py, Kraken row: the serverTime estimator of [J] "Clock", with the Kraken exception of the fail-closed row (signed reads, the WS challenge, RISK_REDUCING and B1-B4 signed at once; RISK_INCREASING and SETTING answered NOT_READY(CLOCK));
- gate/replace_stop.py, the KRAKEN form ([J] row RS-KR);
- guard/view.py, Kraken rows: the guard's own signed reads of v3/check, accounts, openpositions, openorders, GET leveragepreferences (the margin view, every 15 s) and GET /api/history/v3/account-log (the ledger read for flow classification: sort=asc, from = the last booked integer id + 1, count=25, paged until a page returns fewer than 25 rows, at most every 300 s and after its own fills, on the history pool within the KR budget row of section 8); the relayed account_log feed as a second source; the unified_balances flag (top level and flex_futures) from sbox's own balances stream; liquidation_threshold from sbox's own open_positions feed (B4);
- guard/market.py, Kraken rows: the SI6 Kraken ticker for authorized symbols (mark at most 3 s old; relative_funding_rate and relative_funding_rate_prediction; no new connection), its own keyless PF_USDTUSD read, and its own keyless GET /derivatives/api/v3/instruments (about 818 kB) every 30 min and at start plus GET instruments/status (admitted crypto PF_ set, step, tick, openingDate, the margin tiers of KRAKEN_PLATFORM, extremeVolatilityInitialMarginMultiplier); the last good instruments table persisted in the sbox state directory for the backstops' tick and step only;
- guard/rules.py, Kraken rows: G6K (the guard's own fee measurement from the history executions' percentageFee; [J], si round 2), E_v and the flow classes, the component conversion in G9 T (trips at p_last), G3 freshness for the margin view, G4 forms AND the margin view (ISOLATED), G7 KRAKEN inputs to si G7, F_next for Kraken, A_v with no known stop, G13 buckets, G15 settings (account-wide maker protection; KR-W5 per symbol), G2 with the exact CIDR set (both fields) and the si permission states, the FX latch, the unified-wallet rule, the Kraken mapping of G18's after-429 rule;
- guard/backstops.py: the Kraken B1-B4 forms;
- gate/relay.py: the Kraken private WS. The challenge is signed inside sbox; the only outbound frames are {"event":"challenge"} (Kraken's login frame), subscribe and ping; a feed is dropped by closing and reopening the session, never by unsubscribe;
- consent/permissions.py: the Kraken v3/check poll (900 s, and before GO LIVE and any activation);
- consent/venues.py: Kraken START and STOP (G3 "the venue STARTED");
- consent/live.py: the Kraken GO LIVE sub-row computed from sbox's own reads (masked account, balance in USD with p and its age, withdrawal permission from transfer);
- key.check for KRAKEN (the 4.7 A1-A5 and A7 checks on the candidate key, in sbox before key.activate; KR19 is the core side);
- trader_safebox/mail/data/templates.toml: the [J] Kraken templates; data/MANIFEST.toml rows;
- the tests/safebox frozen pins, updated (this is the plan-named change of those pins).

Tests:
- property G-P6 over the Kraken rows: case, percent-encoding, dot segments, duplicate parameters, unknown parameters, the wrong host;
- known-answer tests: the DOC Authent and challenge vectors;
- endpointPath without /derivatives for /derivatives/api/v3 paths, and the FULL and SHORT forms for /api/history/v3 (KRAKEN_HISTORY_PATH_FORM) and /api/auth/v1 (KRAKEN_AUTH_PATH_FORM), each set on its own;
- postData byte-equal to the query or form body the gate writes (a recording loopback server; a value containing %2F and +);
- the guard's conversion property: its T never exceeds the sum at par for the USD part (conv), and the USDT part (A) is p-invariant; golden: Kraken on USD collateral, E_kr 100 USD, R_kr_agg 200 booked, p = 1.02 gives a T term of 98.04 − 120 = −21.96; golden: USDT venues at E 291 of R 600, Kraken flat on 191.2 USDT at a 0.5 % haircut, R_kr_agg 199.00: guard T = 1.844 at p 0.95, 0.98, 0.99864 and 1.02;
- G11 Total with a stale p equals G11 at p_last, and fires there while E_kr is fresh (a stale p is not a GV-0 estimate); G9's total headroom with a stale p is at most that at p_last;
- the margin view: an entry on a symbol absent from GET leveragepreferences is refused (GUARD.ISOLATED_ONLY); a flat account with the preference present, entry at view age 45 s: one on-demand read, then admitted; maxLeverage 10 and target_leverage 10.0 compare equal (Decimal);
- G7 KRAKEN golden table: si 4.5 G7's one bound for both sides, L ≤ min(50, venue max, floor((1 − 4d)/(4d + m_eff))), m_eff = max(0.005, tier MM + c_KRAKEN), c_KRAKEN = F_V 0.0010, venue max = floor(1/(IM_tier × extremeVolatilityInitialMarginMultiplier)) (IM = 2 × MM here):

  | MM | d 0.3 % | d 0.5 % | d 1 % | d 1.5 % | d 2 % |
  |---|---|---|---|---|---|
  | 0.5 % | 50 | 37 | 20 | 14 | 10 |
  | 1 % | 42 | 31 | 18 | 13 | 10 |
  | 2.5 % | 20 | 20 | 14 | 10 | 8 |

  (COMPUTED .cache/kr-design/harden2/consistency/g7_fix.py: 0 cells leave the liquidation less than 3d beyond the stop on Kraken's line with m = MM + F_V; tightest 3.04d). Plus: d 15 % is refused (L ≤ 0); the tier is looked up at the USD notional Q × P × (1 + 1/L);
- a G7 property: no approved (MM, d, side) leaves the liquidation less than 3d beyond the stop on kraken_isolated_line; regression points MM 1 % at d 0.37 % short and MM 2.5 % at d 1.12 % short (the old m = 0.005 rule gives 1.54x and 1.13x at the published 5 bps taker, 1.41x and 1.09x at F_V 10 bps);
- flow classes ([J]; COMPUTED .cache/kr-design/harden2/quant-risk-r2/money_checks.py):
  - flat, 200 USDT, a 0.5 % haircut: p 0.99864 → 0.95 → 0.99864 gives guard E_kr = collateralValue at each read (198.73, 189.05, 198.73) with zero held back; the haircut moving from 0.5 % to 0 % at unchanged quantity is counted at once;
  - an unexplained +50 USDT quantity is held back by its USD size (about 49.7 USD) until a deposit, transfer or cross-exchange transfer row arrives;
  - (a) E_kr^day 198.73 at DAILY 20 %, flat: a −3.10 USD realized_pnl row gives D_kr = 39.74 − 3.10 = 36.64 at once; E_kr^day stays 198.73, and the units and R_kr are unchanged;
  - (b) a +10 USD realized_pnl row leaves E_kr^day, the units and R_kr unchanged and raises E_kr and H_kr by 10 (D_kr stays capped at DAILY × E_kr^day);
  - (c) a futures trade row with fee −0.12 USD lowers D_kr by 0.12;
  - (d) a −50 USDT transfer row at ρ 0.99365 is a flow: R_kr falls by 49.68, and D_kr and NAV are unchanged;
  - (e) a 100 USD cross-exchange transfer out of 200 is a flow: no G11 trip and no total-loss trip;
  - (f) −5 USD of quantity with no row refuses RI at once with the headroom lowered by 5, sets no latch until two log reads or 600 s, then lowers D_kr by 5 for good; if a transfer row arrives first, it becomes a flow;
  - (g) quantity^B = 0 uses ρ at A, with no division error;
  - (h) ten trades each realizing −4 USD on 198.73 trip the daily latch at the 10th (cumulative 40 > 39.74);
  - (i) 30 rows between two reads are read in two asc pages with none skipped;
  - (j) a 0.30 USD fee credit is PnL; a spot trade row on the flex wallet refuses RISK_INCREASING;
  - after the dip and recovery, G9's H_kr equals the value computed from Kraken's collateralValue;
  - E_v: a 199.73 USD balance at a 0.5 % haircut with an open +40 USD unrealised PnL gives guard E_kr = 198.73 USD and a G6 limit of 0.10 × 198.73 USD (portfolioValue would say 239.73); when the position later closes at break-even, HWM_kr and H_kr are the same as when flat and no drawdown latch fires (KB-8b catches portfolioValue);
- the clock: with no Kraken sample, a Kraken reduce-only close, a B1 stp and a GET /accounts are signed and sent within one round trip with no WAITING_CLOCK hold, during a 900 s Cloudflare 1015 on the keyless read; a Kraken risk-increasing sendorder and a KR-W4 are answered NOT_READY(CLOCK), never a GUARD refusal; the day boundary comes from the Kraken-corrected clock;
- G2: one failed v3/check never blocks another venue; transport failures re-read at 30, 60, 120 and 240 s and keep the last OFF for 1,800 s, then Kraken alone is UNKNOWN; authenticationError or a 401 on both v3/check and accounts is an auth refusal (UNKNOWN at once); a 401 on v3/check alone with accounts at 200 is the signing-form fault U-KR-2, handled as a transport failure; a transfer value other than NO_ACCESS is ON at once; the CIDR set [FIXED/32] passes and [FIXED/32, HOME/32], [FIXED/32, ::/0], [FIXED/32, 128.0.0.0/1] and [] with legacy FIXED fail;
- unified_balances true (at the top level or inside flex_futures), or never shown on sbox's own stream, refuses every Kraken RISK_INCREASING request;
- CeilingView.f_v[KRAKEN] == kraken.json F_V == 0.0010 ≥ the shipped default of venue.kraken.fee_max_taker_bps / 10,000; the core W golden and the guard W golden for Kraken agree at f_v 0.0010; a Kraken order at d 2 %, r_eff 0.5 %, E 200, sized by core at the 0.98 fence, has guard W ≤ r_eff·E (the same order sized with f 0.0006 is refused: W = 1.0135 r_eff·E);
- KR-W1: a reduce-only stp, ioc or mkt on a symbol that the guard's view shows suspended, or absent because no table has been read, is NOT refused for the symbol; a reduce-only mkt from core is refused (GUARD.ALLOWLIST); a trailing_stop without triggerSignal=mark is refused; a gfd cliOrdId from sbox's B3 passes, from core it is refused;
- KR-W5: a request without a symbol, on a symbol that is not admitted, or while that symbol has a position or an open order, is refused; with account-wide EUR, each traded symbol is written once and read back as USD; golden from the DOC example (account-wide USD, PF_XBTUSD BTC): PF_XBTUSD is written only if admitted and about to trade, PF_ETHUSD never;
- RS-KR on FakeKraken: TWO_STOPS_COEXIST true gives place, verify, cancel; with the branch enabled and TWO_STOPS_COEXIST false, cancel-first with the gap ≤ 2,000 ms; a placement failure first reads the open orders and adopts an own VALID_STOP at or tighter than S*_pos (MOVE_NOT_APPLIED, no close), otherwise the B2 collar ioc, never mkt, with B1 for any remainder; a verify timeout cancels nothing; RS-KR, B1 and B4 hold the per-position lock;
- G6K: a FakeKraken fill whose history percentageFee is above F_V refuses the next Kraken RISK_INCREASING (GUARD.FEE_ABOVE_CEILING, race) with one URGENT e-mail; before the first sample only the DRILL book at venue minimum size is signed;
- B1-B4 on FakeKraken: PROTECT_MISSING at once when a trigger event is seen and the position is still open; B2's limit at 18 % from mark rounded to the tick toward the mark, every attempt an ioc re-priced from a fresh mark (a thin book that leaves a remainder after attempt 1 is filled deeper by attempt 2); B3 trims the largest adverse payer at the hourly publication, and a short with r_pred −0.5 %/h and r_last +0.01 %/h reserves 0.5 %/h; B4 from two liquidation_threshold values 10 s apart places the gps stp at S';
- the instruments read failing at sbox start with an open position and no stop: B1 places the stp within 10 s from the persisted table, and the start read is retried every 60 s;
- G18 for KRAKEN: a fake Cloudflare 403 on sendorder refuses the next RISK_INCREASING for 600 s, while a reduce-only stp still passes, and sends an URGENT e-mail;
- mail: each Kraken template's golden render; each refuses an extra field and a free-text value; include_amounts false strips every balance from KR_BASIS_EXTREME.

Mutations:
- KB-1 cancelallordersafter allowed;
- KB-2 PUT leveragepreferences without maxLeverage;
- KB-3 pnlPreference USDT allowed;
- KB-4 an stp without reduceOnly;
- KB-5 a mkt entry;
- KB-6 /transfer allowed;
- KB-7 the host api.kraken.com allowed;
- KB-8 E_v from balanceValue; KB-8b E_v from portfolioValue;
- KB-9 USD summed 1:1 in T;
- KB-10 the nonce counter not persisted (reuse after a restart);
- KB-11 a missing CIDR passes G2, a legacy allowedCidrBlock outside allowedCidrBlocks passes, or an extra block passes ([FIXED/32, HOME/32], [FIXED/32, ::/0], [FIXED/32, 128.0.0.0/1], [] with legacy FIXED);
- KB-12 an editorder on an stp or take_profit allowed;
- KB-13 limitPrice or limitPriceOffset on an stp allowed;
- KB-14 G7 m_eff ignores the tier (the global 0.005 admits L 20 on PF_STRKUSD at d = 1 %: 1.51x at the published 5 bps taker, 1.46x at F_V);
- KB-15 G7 uses the declared target_leverage instead of the read maxLeverage;
- KB-16 an entry on a symbol absent from the margin view passes;
- KB-17 a failed margin-view read treated as fresh;
- KB-18 Kraken revaluation held back as an unexplained wallet rise;
- KB-19 a quantity rise with no log row counted as PnL;
- KB-20 the Kraken clock taken from the host clock;
- KB-21 the clock bootstrapped only from signed responses (startup deadlock);
- KB-22 /derivatives included in the signed path;
- KB-23 decoded postData signed;
- KB-24 the secret not base64-decoded;
- KB-25 R_kr revalued by p in T (any factor applied to R_kr_agg after booking);
- KB-26 G11 Total or B2 fired on the stale-quote factor alone;
- KB-27 unified_balances true accepted for an entry;
- KB-28 one failed v3/check blocks another venue;
- KB-29 an unsubscribe frame sent on the private WS;
- KB-30 a settings write allowed while a request on another maker-protected market is held;
- KB-31 a stale or missing instruments table treated as categorical (it must be race-prone);
- KB-32 a realized_pnl, fee or funding quantity booked as a flow (case (h) catches it);
- KB-33 an unmatched negative ΔQ booked as a withdrawal;
- KB-34 an unmatched negative ΔQ firing a latch or B2 before two log reads or 600 s;
- KB-35 ρ computed as 0/0 when quantity^B = 0;
- KB-36 the account-log read with the default desc order or without paging (rows skipped), or from = booking_uid;
- KB-37 a reduce-only stp, ioc or mkt refused because the symbol is suspended or absent from the guard's view;
- KB-38 an admitted-set or step refusal of a risk-increasing order made categorical (or marking SUSPECT);
- KB-39 gfd refused by the KR-W1 regex;
- KB-40 B2 sends mkt while a tick table exists;
- KB-41 B3 skipped on Kraken, or evaluated only at T_f − 120 s;
- KB-42 F_next uses side × max(r_pred, r_last);
- KB-43 B4 absent on Kraken;
- KB-44 replace_stop KRAKEN cancels the old stp before the new one is verified;
- KB-45 the replace_stop KRAKEN fallback sent as mkt;
- KB-46 c_v(KRAKEN) = 0 in G7 (admits L 39 at MM 0.5 %, d 0.5 %, and L 44 at MM 1 %, d 0.31 % short: 2.90d);
- KB-47 a Kraken reducing request held for the clock;
- KB-48 a Kraken RISK_INCREASING request with the clock unknown answered as a GUARD refusal;
- KB-49 a KR-W5 without a symbol accepted;
- KB-50 a USDT collateral row converted as USD in T;
- KB-51 CeilingView.f_v[KRAKEN] taken from ceilings.default.json (0.0006);
- KB-52 a Kraken template's urgency taken from the caller;
- KB-53 a trailing_stop without triggerSignal=mark accepted;
- KB-54 a stale p treated as a GV-0 estimate while E_kr is fresh (G11 Total not fired at p_last);
- KB-55 G6K ignores a measured taker fee above F_V.

Acceptance: GATE (a), (b), and the tests/safebox suite.

Must NOT:
- add a host other than futures.kraken.com;
- allow any deny-listed path;
- return a signature or a key.

---------------------------------------------------------------------------------------------------
### KR16 Kraken trade face, write table, recon reads, licence row (L; gate a, b; arm64; main tree)
Slot: after MV18 and KR15.

Files, src/trader/adapters/kraken/:
- trade_endpoints.py: the WRITE_TABLE, pinned as a SUBSET of sbox kraken.json;
- trade_face.py (VenueWrites);
- recon_reads.py (VenueReads);
- parse_trade.py;
- the write outcomes (the 4.6 table);
- the licence row.

Behaviour (4.6):
- the leverage preference goes first (a SETTING through gate.write) and is read back;
- an entry on a symbol without a preference is refused;
- ioc entries capped inside the collar and his 15 bps cap;
- the stop as an stp, reduceOnly, on mark, with no limitPrice and no limitPriceOffset*; the TP as take_profit; trailing additional, with triggerSignal mark;
- tightening or resizing through ONE gate.replace_stop call (4.6, [J] RS-KR: place-new, verify, cancel-old inside sbox); never by editorder and never as separate gate.write calls; core's stream-and-REST verify is its post-check; cancel by cliOrdId;
- a trigger event seen while the position is still open is PROTECT_MISSING at once: an ioc reduceOnly at the collar edge (4.6, U-KR-28);
- the emergency close as an ioc reduceOnly at mark ± min(0.20 − venue.kraken.collar_margin, his emergency band), re-priced once on outsidePriceCollar;
- no risk-increasing taker on a symbol with a resting own lmt or post order on a maker-protected market; a risk-reducing taker there first cancels that own order, then is sent at once (4.6); a cancel acknowledged inside the hold window is reconciled before its slot is free (4.6);
- outcomes come from sendStatus.status, never from result; "unknown" enum values in direction, orderType or trigger fields map to INDETERMINATE;
- INDETERMINATE: first write.status (P5 AMENDMENT 5 section 2: NEVER_SENT means NOT_SENT; SENT means classify); on UNKNOWN, POST orders/status by cliOrdId within 5 s, else the open-orders and fills reads;
- recon reads as 4.6: open orders AND triggers are both read, or the read fails; fills without lastFillTime; account-log sort=asc from the last booked id + 1, count=25, paged.
- KR_GRANTS: SCOPE-TRADE "defines" in trade_face.py; SCOPE-STREAM literals in trade_endpoints.py and recon_reads.py; exact rows for POST orders/status. All pinned.
- Every write is NOT_SENT without VenueLicence(KRAKEN).

Tests:
- the VenueContractSuite on FakeKraken;
- the outcome table;
- a storm of rejects carried under result "success";
- the INDETERMINATE path.

Mutations:
- K16-1 an entry without a preference;
- K16-2 a stop without reduceOnly;
- K16-3 triggerSignal last;
- K16-4 the trailing stop replaces the fixed stop;
- K16-5 result "success" read as placed;
- K16-6 a timeout classed as rejected;
- K16-7 cancelallorders granted;
- K16-8 a leverage PUT while a position exists;
- K16-9 a stop tightened by editorder;
- K16-10 core sends the new stp and the old stp's cancel as separate gate.write calls instead of one gate.replace_stop;
- K16-11 a protective stp sent with limitPrice;
- K16-12 INDETERMINATE resolved by a venue query before write.status;
- K16-13 a trailing_stop without triggerSignal mark;
- K16-14 the emergency close withheld by the maker-protection taker rule;
- K16-15 a cancel inside the maker-protection hold treated as final.

Acceptance: GATE (a), (b).

Must NOT: grant any mode, transfer or account path (KR19 owns PUT pnlpreferences); widen another venue's WRITE_TABLE.

---------------------------------------------------------------------------------------------------
### KR17 Kraken private stream (M; gate a, b; arm64; main tree)
Slot: after MV19 and KR16.

Files: src/trader/adapters/kraken/user_stream.py; a private StreamRoute member relayed by sbox (stream.attach), with its SCOPE-STREAM rows.

Behaviour:
- feeds: open_orders (or open_orders_verbose), fills, open_positions, balances, account_log and notifications_auth;
- events are buffered, then the start-sequence REST reads run (the P5 E9 rule);
- fills are deduped by fill id;
- open_positions liquidation_threshold feeds H5-07;
- fee_paid feeds the fee ledger, after a sign test against the history execution's fee on the first fill (KC26);
- unified_balances is read from the balances snapshot and from every balances delta, at the top level AND inside flex_futures; True at either place latches AccountModes.unified_wallet (U-KR-27); the path that carried it is recorded in the A7 fingerprint;
- resubscribe on reconnect (sbox re-runs the challenge);
- the exact feed names and snapshot shapes are pinned by the A7 shape fingerprint at connect (U-KR-10).

Mutations:
- K17-1 events applied before the REST read;
- K17-2 a duplicate fill applied twice;
- K17-3 the balances snapshot ignored;
- K17-4 fee_paid not booked;
- K17-5 the unified_balances flag ignored in deltas.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR18 VenueProfile, PaperVenue, registry and start rows for Kraken (M; gate a, b; main tree)
Slot: after MV20 and MV21.

Behaviour:
- VenueProfile(KRAKEN):
  - fee source FILL_LEDGER (the published tier until measured);
  - funding CONTINUOUS_HOURLY;
  - BASE unit;
  - the KRAKEN_PF liquidation model, with partial liquidation;
  - the 20 % collar; no GTD; post-only "post"; SYNC_STATE;
  - the maker-protection hold: per symbol for order flow, ACCOUNT-WIDE for settings writes (4.6).
- PaperVenue(KRAKEN): keyless.
- VenueRegistry: the KRAKEN bundle with its own RateGovernor (the G13 numbers) and ClockOffsetEstimator. The K3 clock gate alarms at venue.kraken.clock_alarm_ms (2000, C).
- Start sequence: Kraken's S5-S8 run in parallel with the other venues'.

Mutations:
- K18-1 GTD accepted;
- K18-2 discrete funding;
- K18-3 a serial start;
- K18-4 a governor shared with another venue.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR19 Kraken connect (sbox key.check and core side) and mode setup (M; gate a, b, c; arm64, container; main tree)
Slot: after MV22, SI8, KR17 and KR18.

Split (si 6.B AMENDMENT 4: the MV22 sealed intake and the venue key permission check moved into the safe box; si 4.4: key.check, key.submit and key.activate are served only on web.sock):
- sbox key.check (the KR15 files): the intake shape; A1; A1b against KRAKEN_CLOCK_MAX_UNCERTAINTY_MS and KRAKEN_CLOCK_MAX_AGE_S from kraken.json; A2 judge_kraken (sbox copy); A3; the A4 reads; A5; A7. Before key.activate the candidate key exists only in sbox;
- core, after key.activate: A6 recon and mode_setup (KR-W5 through gate.write).

Files:
- src/trader/adapters/kraken/mode_setup.py, with one exact grant: PUT /derivatives/api/v3/pnlpreferences, symbol required, value USD only;
- the Kraken rows of the VenueSupervisor and of the safe-box page key verbs;
- the wrapper `trader-vault venue connect kraken`;
- the Arabic fix lines.

Behaviour:
- the sealed two-value intake (4.7), with the shape rules of 4.7 (trim; no inner whitespace; strict base64; decoded length 60..96 bytes; the swapped-fields line);
- CHECKING A1-A7 (with A1b) lists EVERY problem at once, each with a plain Arabic fix (readme :162), for example:
  - "General API ليست Full Access: أنشئ مفتاحاً جديداً بصلاحية Full Access";
  - "Withdrawal API ليست No Access: احذف المفتاح وأنشئ مفتاحاً بلا سحب";
  - "المفتاح غير مقيد بالعنوان 84.8.101.215";
  - "المفتاح مقيّد بعناوين أخرى غير 84.8.101.215: احذفه وأنشئ مفتاحاً مقيّداً بهذا العنوان وحده";
  - "المحفظة متعددة الضمانات فارغة";
  - "في المحفظة عملات غير USDT أو الدولار";
  - "انسخ المفتاح الخاص مرة أخرى كاملاً في سطر واحد";
  - "الحقلان معكوسان";
  - "الحساب على المحفظة الموحدة (Unified Wallet): أغلق كل مراكز وأوامر العقود، ثم أوقفها من الإعدادات > الحساب > منصة التداول، ثم حوّل الرصيد يدوياً إلى محفظة العقود متعددة الضمانات";
  - "لم تُظهر Kraken نوع المحفظة: أكّد في الصفحة الآمنة أن حسابك على محفظتين منفصلتين" (the field-absent case of A5);
  - "ساعة الراوتر غير متزامنة مع Kraken" (A1b);
- mode_setup writes pnlpreferences per symbol (KC6): before the first entry on symbol s, in the same flat window as its KR-W4 leverage write, PUT pnlpreferences symbol=s pnlPreference=USD only if s's effective currency is not USD, audited and read back; markets the bot does not trade are never written;
- the atomic swap;
- no countdown and no keepalive; KEY_INVALID on authenticationError;
- C26 when transfer is not NO_ACCESS.

Tests (intake; each official example is a public DOC value, not a secret):
- the WS DOC secret 7zxMEF5p...eMTm (88 characters, 66 bytes) is ACCEPTED;
- the 87-character REST and support example rttp4Azw...+eG is REFUSED with the copy-again line, as a truncated copy;
- the 56-character DOC public key in the secret field is REFUSED;
- a copy with an internal line break is REFUSED;
- the padded 64-byte form is ACCEPTED.

Mutations:
- K19-1 transfer READ_ONLY accepted;
- K19-2 the key stored before the check passes;
- K19-3 the PnL preference written while that symbol has a position or an open order;
- K19-4 the old key retired before the new one passes;
- K19-5 a missing CIDR, or an extra block beside the fixed IP, accepted;
- K19-6 an exact 64-byte length check (it would reject the WS DOC secret);
- K19-7 non-strict base64 (it would accept the 87-character example);
- K19-8 an absent unified_balances field accepted without his recorded confirmation;
- K19-9 a PnL write without a symbol, or on a market the bot does not trade;
- K19-10 key.check run in core on a candidate key (it must run in sbox).

Acceptance: GATE (a), (b), (c), and the tests/safebox suite (it edits safe-box page key verbs).

Must NOT:
- return a secret from any verb;
- write anything but USD to pnlpreferences, or write it without a symbol;
- write a leverage preference here (that is the trade face's per-symbol act).

---------------------------------------------------------------------------------------------------
### KR20 Four-venue campaign (M; gate a, b, c; container; main tree)
Slot: after MV23, MV24, KR13 and KR19; before P5 H1. The P5 H1-H5 adversaries then cover four Fakes.

Files: tests/sim/test_four_venue_campaign.py (or MV24's file, extended); exit keys.

Scenarios:
- C-KR-01: Kraken connected after GO LIVE: drill, TRADING, the lva_ unchanged.
- C-KR-02: a Cloudflare 429 storm on Kraken's public REST: the other venues keep trading; VENUE_DOWN for the REST-fed data after 300 s; no NTC.SETTLEMENT_FX_UNKNOWN while the WS ticker is live; Kraken entries still admitted while sbox's signed calls succeed; a 429 on a signed call refuses Kraken RISK_INCREASING for 600 s inside sbox (G18 for KRAKEN), reductions continue.
- C-KR-03: the transfer permission flips: entries paused on every venue (C26).
- C-KR-04: USDT/USD at 0.975: Kraken entries and mixed two-legs blocked, open mixed pairs closed, protection on, the SMTP fake receives KR_BASIS_EXTREME with no MAIL.SCHEMA refusal and no SECURITY_EVENT; it clears one level at a time (EXTREME to TWO_LEG_BLOCKED after 60 min below 0.01, then OK after 60 min below 0.005).
- C-KR-04b: Kraken key not connected, p 0.975: KR_BASIS_EXTREME is sent (no MAIL.SCHEMA), and no verdict changes on Binance, Bybit or OKX.
- C-KR-04c: p 0.845 with Kraken flat on 200 USDT at a 0.5 % haircut: the aggregate T and every verdict on Binance, Bybit and OKX are unchanged; Kraken's own USD-measured drawdown latch (168.16 USD, 15.4 % below 198.73, past the 15 % start step; at p 0.85 it is 14.9 % and does not trip) flattens Kraken only, and protection is kept (KC7, Q-KR18).
- C-KR-05: kill -9 with positions on four venues.
- C-KR-06: a partial liquidation reconciled as exchange-generated.
- C-KR-07: a symbol without a leverage preference is refused.
- C-KR-08: a Kraken–OKX BTC two-leg with Kraken going UNKNOWN mid-legging.
- C-KR-09: a clock step back by 5 s; the nonce never repeats.
- C-KR-10: BTC longs on Kraken and on OKX refused as two bets.
- C-KR-11: a storm of rejects carried under result "success" (no phantom orders).
- C-KR-12: a maker-protection hold on ANOTHER market delays a leverage write (account scope).
- C-KR-14: a stop tightened by gate.replace_stop while the price moves: the position is never without a verified stop; no editorder and no separate core cancel is sent; passes with TWO_STOPS_COEXIST true and false.
- C-KR-15: a Unified Wallet frame arrives mid-session: new Kraken entries refused, protection still works.
- C-KR-13: a Kraken leg (synchronous acknowledgement) against a Bybit leg (asynchronous) in one two-leg.

Exit keys: MV24's, plus cross_margin_entries 0, fx_misuse 0, nonce_reuse 0, phantom_orders 0 and mail_schema_refusals 0. The FN12 completeness test, retargeted: every Kraken EventKind maps to a template_id in templates.toml.

Acceptance: GATE (a), (b), (c).

---------------------------------------------------------------------------------------------------
### KR21 Routing at FIRE with four venues, and the SL-C12 gate arm (M; gate a, b; arm64, perf; main tree)
Slot: after MV25, OP-13 and KR10.

Behaviour:
- MV25's candidates include KRAKEN; PreparedEntries per (reference symbol, KRAKEN).
- E3 and the premium come from the precomputed XvSnapshot.
- The FAST latency term uses the measured Kraken acknowledgement time.
- SL-C12 XV-CONFIRM is an ablation ARM of FAST and INTRABAR lineages:
  - it applies only where a lineage version enables it; the default is the ungated champion until the Lab passes it;
  - unconfirmed fires go to the MissedLedger as XV_UNCONFIRMED;
  - Δc is counted in L_dec.

Tests:
- the fire path p99 < 1 ms with four venues (readme :150);
- exactly 2 fsyncs from trigger to dispatch;
- single-venue equivalence.

Mutations:
- K21-1 the gate applied to a lineage that did not enable it;
- K21-2 Kraken alone confirms;
- K21-3 a stale XvSnapshot used at fire.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR22 Lab and learning with Kraken (L; gate a, b; main tree)
Slot: after MV27; before BT-16.

Behaviour:
- BT-5 and BT-6 import /data/archive/kraken (the RC-KR2 layout) with survivorship. Each delisted series is cut at its true end: the last historical-funding-rates row + 1 h, else the last minute with volume above 0. The API keeps serving flat zero-volume candles after delisting (LIVE PF_BLURUSD).
- BT-9: the Kraken cost model (2.0 / 5.0 bps until the ledger has fills; spreads from recorded tops; CONTINUOUS_HOURLY funding).
- BT-10: LabVenue(KRAKEN).
- BT-13: the four cross-venue crash replays (2025-10-10, 2024-08-05, 2022-11-08..10 and 2022-06-13), frozen in the hashed list. The crash replays run arm B exactly as 4.11:
  - real venue pairs, never a median hedge;
  - the θ_B/4 and 30-min exits;
  - the lineage W cells {0.01, 0.03, 0.05} on both KC12 measures, checked at the finest available resolution, with the crash-spread fill model;
  - each leg's s_leg stop with coupled exits.
  The report lists per event n, mean, median, MAE quantiles and the counts stopped by the widening exit and by leg stops.
- BT-16: four-venue confirmation; Kraken alone never confirms.
- SL-C10, SL-C11 and SL-C12, and the Kraken arms of SL-C7 and SL-C8, as data (4.11).
- LE:
  - TrainingExample.venue_id KRAKEN;
  - L8 COST_MODEL rows seeded from the 4.5 table (never from a separate line);
  - XV features recorded with every decision.

Mutations:
- K22-1 Kraken funding at 8 h;
- K22-2 USD/USDT ignored in a cross-venue backtest;
- K22-3 Binance costs used for Kraken;
- K22-4 a delisted flat tail admitted;
- K22-5 the USD-USDT basis registered as a candidate (a registry test refuses it).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### KR23 Portal: ten buttons, the Kraken card and the price-differences panel (M; gate a, c; main tree)
Slot: with MV28 or right after it.

Behaviour:
- Ten buttons on the Exchanges page and on the controls page: "بدء التداول لـ Kraken" and "إيقاف التداول لـ Kraken" beside the existing eight. The Kraken START and START ALL buttons open the safe-box page (P5 AMENDMENT 5 section 4; venue.start left core.sock); STOP Kraken and STOP ALL act at once and also send venue.stop to sbox. Stopping never waits.
- The Kraken card:
  - USD balances, with "USDT/USD = p (age)" and the haircut line;
  - available margin, "used in full by the bot";
  - today's net PnL after fees and funding;
  - positions and per-venue limit use;
  - the key: masked id, created, CIDR;
  - permissions with their age, the drill status, write latency p50.
- A read-only panel, "فروق الأسعار". Per coin: the deviation per venue (bps against its baseline), funding per hour per venue, USDT/USD, and the last cascade with what the bot did. No exchange branding.
- The safe-box page wizard step for Kraken: two fields plus the LA-KR8 "at connect time" checklist (create the Full Access trading key now and paste it straight in), the official link of KR3 with the key-creation text, and the one-time separate-wallet confirmation of 4.7 A5 when needed.
- The Kraken card shows the book-top check counts (KR9) while that check is log-only.
- The Kraken e-mail templates are safe-box data ([J] Mail templates, built in KR15; subjects are template constants starting "Kraken"); KR23 shows them in the portal notification centre.

Mutations:
- K23-1 a Kraken button missing;
- K23-2 "stop all" skips Kraken;
- K23-3 the Kraken balance labelled USDT;
- K23-4 a number without its age;
- K23-5 a START button that calls a core verb.

Acceptance: GATE (a), (c), and the tests/safebox suite (it edits the safe-box wizard).

---------------------------------------------------------------------------------------------------
### KR24 The Kraken drill and the licence row (S; gate a, b, c; container; main tree)
Slot: with MV29, after KR19.

DR-9-V, the Kraken row:
- D0 preflight:
  - A1-A8;
  - flat on the drill symbol;
  - spread at most the cap;
  - estimated cost at most drill.v.max_fee_usd (0.5);
  - a brain DRILL consent.
- D1 flat-protect probe: a reduce-only stp far from the market while flat, with our 32-character cliOrdId, then cancelled by cliOrdId. Before any entry, it settles:
  - whether the cliOrdId is accepted (U-KR-5);
  - the POST body form (U-KR-3);
  - whether a reduce-only trigger rests while flat (U2: resting entries);
  - whether triggers appear in /openorders and in history/triggers (U-KR-9).
- D2, the platform probe (U-KR-7; no documented read names the account's platform, 4.7 A4):
  - (a) while flat on PF_XBTUSD, KR-W4 PUT leveragepreferences maxLeverage 11, read back with GET leveragepreferences. 11 is above europa's 10x and dlt's 2x first-tier caps (LIVE marginSchedules on PF_XBTUSD: europa IM 0.10, dlt IM 0.50), below the retail 100x, and inside his ceiling of 50 (readme :168). It is a drill-only probe value; the drill's loss is set by its stop distance, not by the leverage;
  - (b) the ioc of 0.0001 BTC (about 8.2 USD, margin about 0.75 USD), role drl, at that leverage. The D3 stop is at most 1.9 % from the fill, so G7's one bound admits L 11 (m_eff 0.006 gives d ≤ 0.934/48 = 1.95 %);
  - the account is on a stricter schedule if any of these occurs: the PUT is refused with anything other than a transient error, the read-back is not 11, or the ioc status is fixedLeverageTooHigh (a sendorder status, DOC send-order; the PUT itself may succeed on a stricter platform). Then Kraken is blocked with RISK.ACCOUNT_MODE_UNSUPPORTED, a NEEDS_YOU line in Arabic names the schedule, and DR-9-V FAILs;
  - a fill sets U-KR-7 VERIFIED for the retail table.
- D3 protect-first: the stp (at most 1.9 % from the fill, D2) and the take_profit are verified within protect.verify_deadline_ms (5000), on the stream and by REST; otherwise emergency close and FAIL.
- D4: tighten the stop through gate.replace_stop ([J] RS-KR: a reduce-only stp, no limit, placed, verified on the stream and by REST within 5000 ms, then the old stp cancelled by cliOrdId inside sbox); cancel the TP by cliOrdId. No editorder probe is sent: KR-W2 and G14 refuse an edit of a stop. D4 settles U-KR-30 (whether two reduce-only stps coexist; D1 and D3 place only one); a refusal of the second stp FAILs the drill to NEEDS_YOU. The FakeKraken rehearsal of D4 passes with TWO_STOPS_COEXIST true and false (si 6.C MV29 D4).
- D5: reduce-only close; two flat reads; leftovers cancelled.
- D6: fills, fees, funding accrual and PnL equal the ledger exactly. This is:
  - the first real fee sample (U-KR-6), measured as the history execution's feeCalculationInfo.percentageFee, cross-checked against |fee| / (qty × price) within 0.1 bps, and the WS fee_paid sign test: 5.0 bps taker expected; a taker percentageFee above venue.kraken.fee_max_taker_bps gives BLOCKED_FEES;
  - the first USDT haircut and conversion sample (U-KR-8).
- D7: every transition seen on the stream.
- D8: recon clean; the first router order RTT recorded (U-KR-13).
- One automatic retry after 900 s for transient failures; it re-runs D0, including a fresh brain DRILL consent (si G5: a DRILL consent lasts 15 min, so the first one has expired); otherwise NEEDS_YOU. Cost ESTIMATE: under 0.02 USD of fees, plus the spread.
- The MV-V-KR verifier row gives VenueLicence(KRAKEN).

Mutations:
- K24-1 the drill without brain consent (the retry included);
- K24-2 D2 before D1;
- K24-3 PASS with a failed step;
- K24-4 more than one automatic retry;
- K24-5 a fee above the cap accepted;
- K24-6 D4 by editorder, or by separate core writes instead of gate.replace_stop;
- K24-7 D2 probes at the drill's own leverage (≤ 2x), so a stricter schedule passes unseen;
- K24-8 the retry sent without re-running D0.

Acceptance: GATE (a), (b), (c).

---------------------------------------------------------------------------------------------------
### KR25 The brain pack XV block (S; gate a, b; main tree)
Slot: main tree, after BR-B8 (#48) and KR10 (so in or after S5); before BR-VB2 (#100). There is no separate brain lane after MERGE-A (ROADMAP S4 "main tree").

Split of the brain work (Brain AMENDMENT 7, [D]):
- B8 builds natively (VenueId.KRAKEN exists from KR0; Kraken quotes stay fail-closed until KR9): the charter line for four venues (ONE human-owned version bump, not two), the pack's per-venue quotes section with Kraken, exclude_venues naming KRAKEN, and TWO_LEG covering Kraken legs.
- B10 carries the Kraken egress block.
- KR25 (after KR10, which publishes XvSnapshot) adds the cross-venue block.

Behaviour:
- A cross-venue block per coin. Numbers only, each with its age, built by code, never instructions:
  - the per-venue deviation against the baseline, in bps;
  - funding per hour per venue;
  - the next Kraken hourly rate;
  - the lead venue on the last move;
  - USDT/USD in bps;
  - liquidation USD per venue over 5 min;
  - the cascade flag;
  - the fixed line "Kraken alone never confirms a move".
- Checks that B8 and B10 already carry the Kraken charter line, quotes, exclude_venues, TWO_LEG legs and egress block; adds them if a slot order left them out. The charter text (B8): "Binance, Bybit and OKX (USDT-settled) and Kraken (USD-settled) futures. Prices on different exchanges differ by a normal, stable basis; only gaps beyond each pair's own baseline AND beyond about 20-33 bps of two-leg cost matter. A move seen on one exchange only is weaker evidence. You decide WHAT and WHEN on a coin; code chooses the venue."

Mutations:
- K25-1 a value without its age;
- K25-2 a free-text field reaches the pack;
- K25-3 Kraken alone marked as confirmation.

Acceptance: GATE (a) and (b), as B8's acceptance (brain PLAN B8).

### 6.3 Amendment texts, ready to append (LA-KR4; minutes each; no gate)

**[A] Append to .cache/mv-design/PLAN.md:**

ADDENDUM 2026-10-16 (the lead): KRAKEN IS THE FOURTH VENUE
Source: readme row "Kraken added as a fourth exchange, the same as the others" (:174); design .cache/kr-design/PLAN.md, tasks KR0-KR25. Binds MV2-MV29 and HX-MV1..7.

- Members:
  - VenueId.KRAKEN and ContractVenue.KRAKEN_PF are appended by KR0 (after the MUT-MV round, before MV2 and P4 R5).
  - Every total table, iteration and pin includes them. "Three venues" reads "four venues" in every task not yet run: the MV12 hubs, the MV21 registry, the MV24 campaign, the MV28 page, the MV29 drill and HX-MV1..7.
  - An MV task that meets a total table before its KR twin has run adds a fail-closed Kraken row (UNKNOWN, NoRoute(KRAKEN, NOT_BUILT), CALC_FAILURE, قيد البناء) with a test that it refuses (Kraken plan KC31).
- MV2: EVERY cross-venue match, not only a multiplier match, is price-confirmed on FX-adjusted marks within map.max_price_dev. Goldens:
  - OKX QNT (36.82 against 203.96 elsewhere) gives CONFLICT;
  - OKX BB (about 1,022x the others) gives CONFLICT;
  - Kraken XBT is BTC (instruments.base).
- MV4 and 4.5:
  - E3 and the premium term measure the baseline-relative, FX-converted deviation z (Kraken plan 4.9, KR2), with the KC13 fallback;
  - route.max_cross_venue_dev_bps applies to |z|;
  - a TWO_LEG plan is not routed, so E3 does not apply to it;
  - venue.routing.order is [BINANCE, BYBIT, OKX, KRAKEN];
  - new NoRoute codes SETTLEMENT_FX_UNKNOWN and SETTLEMENT_BASIS_EXTREME.
- 4.4: "USDT valued at 1" is amended by Kraken plan 4.4 (KR1, KR12). The aggregate unit stays USDT. USD pools convert conservatively with p = the Kraken PF_USDTUSD index. BasisState latches.
- 4.7, MV15 and MV23 (before MV15 is coded):
  - two_leg.max_divergence (parity) is REPLACED by two_leg.max_adverse_widening, a class H OUTER BOUND (proposed default 0.05, smaller is tighter) on the adverse change since entry. Each TWO_LEG lineage declares its own W as a ParamSpec inside it (lo 0.005, step 0.005, default 0.01), moved only by learning L4; the primitive enforces min(W, outer bound). The MV 4.7 law "every new key class H or C" gets this one exception (readme :171);
  - the coupled adverse exit closes both legs when either entry-relative measure reaches W: (i) the FX-converted ln(P_L·fx_L / P_S·fx_S); (ii) the raw own-quote ln(P_L / P_S), which carries the USD/USDT delta of a mixed pair and needs no p;
  - legs carry SettlementAsset;
  - a Kraken leg re-evaluates funding every hour;
  - σ_1s comes from the thinner venue;
  - a mixed USD/USDT plan needs BasisState OK, evaluated once (both-or-neither); an OPEN mixed pair closes both legs on entering TWO_LEG_BLOCKED or EXTREME (UNKNOWN follows two_leg.unknown_hold_s).
- C4 for Kraken:
  - isolation is per symbol, by PUT leveragepreferences in the trade face before the first entry and only while that symbol is flat;
  - a symbol without a preference is refused (never cross);
  - the PnL currency is set per market only (no account-wide write exists): before the first entry on a symbol, in the same flat window as its leverage write, mode_setup writes USD for that symbol if its effective currency is not USD (Kraken plan KC6);
  - the position mode is net by design (no write).
- C14 and MV22:
  - Kraken keys have no documented expiry: no countdown, no keepalive;
  - the key check is GET /api/auth/v1/api-keys/v3/check (general, transfer, allowedCidrBlocks), run by sbox's key.check before key.activate; the IP set must equal {84.8.101.215/32} (si 4.5 ATK-10).
- MV29: the drill's one automatic retry after 900 s re-runs D0, including a fresh brain DRILL consent (si G5: a DRILL consent lasts 15 min); D4 tightens the stop through gate.replace_stop (si 6.C).
- C23 is superseded for the slower forms by readme :174 (RULES-PRECEDENCE already says so). The millisecond form stays not adopted.
- MV27:
  - its "SL-C7 XV-CARRY" spec is renamed SL-C8 (P12 :1534 owns the registry);
  - every "SL-C7" that names the cross-venue carry reads "SL-C8": MV :146, :511, :568, :642, :774, :1761, :1853, and p10-design :2470;
  - the new Kraken candidates are SL-C10..SL-C12 (P12 AMENDMENT 3).
- Fees: Kraken's fee endpoints are deprecated since 2026-06-22. Kraken fees come from the fill ledger, with the published 2.0 / 5.0 bps until measured.
- 4.8 and MV13: Kraken announcements are keyless instrument diffs plus the signed /notifications after connect.
- Portal (the eight-button addendum): TEN buttons, START and STOP for Binance, Bybit, OKX, Kraken and ALL. START buttons open the safe-box page; STOP buttons act at once and also send venue.stop to sbox.
- LX egress: futures.kraken.com:443 only. Until the SI9 kit, trader-vps (core keyless reads, the recorder, the archive and RC-KR1) leaves through the relay (rule src-address=172.31.0.2/32 lookup via-exit, RECOMMENDATION R4). The SI9 kit removes that rule (si 4.1, 6.C kit; C-SB20 proves it); from then on trader-vps, Kraken's keyless reads, the recorder and the archive included, leaves only on the home line, and only trader-sbox uses 84.8.101.215 (si 6.C: "the sbox address through the relay; no other container on the relay IP"). Kraken adds no route of its own. Signed traffic leaves from sbox through the relay, IPv4 only. trader-brain gets a best-effort tls-host reject for kraken.com, *.kraken.com and *.cryptofacilities.com.
- MV9 and MV10 (lead note for the SAFE BOX MV addendum): the signer and encoding tests (M9-2/M9-3, M10-1/M10-2) move to tests/safebox as KR7's did, and the core tasks test a recording WriteRequest port double, so all four venues stay consistent.
- Storage (readme :169 replaces P12 Q3's 90-day raw-tape prune, readme :152): the MV12 watch-set recordings (MV :1303, :1993, Q23 :2037) follow the STORAGE GOVERNOR of the learning plan's "(2026-10-16) RECORD EVERYTHING" bullet, item (3), inside its AMENDMENT 2026-10-15 block, learning-design/PLAN.md :1749: no age-based deletion; at the 10 % reserve, first recompressed losslessly, then the oldest raw days that already have summaries are dropped.
- Section 8 costs: Kraken plan section 8. Slots: Kraken plan 6.0.

**[B] Append to .cache/p4-design/PLAN.md:**

AMENDMENT 9 2026-10-16 (the user): KRAKEN, A FOURTH EXCHANGE SETTLED IN USD
Source: readme :174; .cache/kr-design/PLAN.md 4.4, KR0, KR1, KR12. Binds R5-R14, MV14 and H1-H4.

- RiskScope VENUE(KRAKEN) is the P4 design on Kraken's multi-collateral account:
  - one pool (KRAKEN_PF, "USD");
  - wallet := collateralValue (after haircuts); margin := marginEquity; E = the smaller of the two (the R7 rule);
  - available = marginEquity − initialMarginWithOrders (equal to availableMargin while no order rests), which is the "full available balance".
  - There is no conversion inside the venue layer: fractions are unit-free, and each exchange stops alone (AMENDMENT 7).
  - Kraken's opt-in Unified Wallet is refused (AccountModes.unified_wallet; Kraken plan U-KR-27).
- R4:
  - MarginModel.KRAKEN_PF;
  - kraken_isolated_line: C = isolated margin + extra; m = mmr_band + taker fee; USD NOTIONAL tiers from marginSchedules[venue.kraken.platform].retail when present, else retailMarginLevels; no deduction. ESTIMATE until P5 H5-07 compares it with the open_positions liquidation_threshold within 0.5 %;
  - funding model CONTINUOUS_HOURLY (pro rata, no timestamp), worst case capped by the instrument's maxRelativeFundingRate and minRelativeFundingRate;
  - loss per unit on CONTINUOUS_HOURLY: R9 builds CostTerms with funding_rate = the larger adverse of relativeFundingRate and relativeFundingRatePrediction per hour (REST /tickers; WS relative_funding_rate and relative_funding_rate_prediction; the absolute fundingRate and fundingRatePrediction are a logged cross-check only, never a rate), and funding_intervals = venue.kraken.funding_risk_h (24, C), the wall-clock horizon of 3 × 8 h; risk.inv.funding_intervals applies to DISCRETE models only; loss_per_unit's code and the R0-R4 goldens are unchanged;
  - note to the P4 owners: DISCRETE n_fund counts intervals, so Binance 4 h symbols (STRK, TAO, HYPE, TIA, LIVE) get 12 h; a wall-clock horizon via funding_times_within over 24 h would align all venues (not decided here).
- R5: statistics per CoinKey, unchanged; the Kraken coin comes from instruments.base (BTC for XBT).
- R7 and MV14: every aggregate sum passes through trader_domain.settlement.to_aggregate_unit:
  - USD equity × min(1, 1/p); USD exposure and loss × max(1, 1/p) (conv);
  - Kraken's equity enters by component: E_kr_agg = A + conv(E_kr − C_usdt), where A = Σ over USDT rows of quantity × (collateral / value), the USDT amount after the live haircut, which needs no p; with USD collateral A = 0 (Kraken plan 4.4). A USDT depeg therefore moves no aggregate verdict;
  - R_kr_agg is booked in the aggregate unit at each Kraken flow and never revalued: F_agg = the change the flow makes in E_kr_agg at that instant (a USDT row: its quantity change × collateral/value; a USD flow: conv(F) at the EQUITY factor); the venue ledger keeps F and R_kr in USD, F measured as the change in collateralValue, so flows stay neutral (MV law, MVP-6);
  - p = USD per USDT, from Kraken's PF_USDTUSD index (WS ticker and REST poll);
  - stale (older than risk.inv.settlement.quote_max_age_ms, 120000) gives the worse of the worst case within risk.limits.settlement.max_usdt_usd_basis and the factor at the last fresh quote p_last, for approvals and new-risk headroom only;
  - the 40 % total-loss stop and any FLATTEN are judged at p_last (par if no fresh p since start), never on the stale worst case alone (MV :395, MVP-4 extended as MVP-10); a stale p is not a GV-0 estimate while E_kr itself is fresh, so a trip that holds at p_last fires;
  - display uses p with its age.
  - USDC pools (note to the P4 owners, not decided here): Binance USD-M USDC pools still count USDC as USDT; the free PF_USDCUSD index could convert them through q = PF_USDCUSD / PF_USDTUSD. Kraken never holds USDC (Q-KR2).
- R8: the risk state per scope is unchanged. Day key: Binance, else Bybit, else OKX, else Kraken (Kraken's clock from serverTime).
- R9:
  - the Kraken minimum is the size step 10^(−contractValueTradePrecision) (BTC 0.0001, about 8.2 USD, LIVE 2026-10-16); no minimum notional;
  - maxPositionSize and maxOpenInterestUsd cap the quantity (RISK.VENUE_POSITION_CAP);
  - available = the venue-layer available − Σ over open Kraken positions of max(0, side × r_h) × N_mark × venue.kraken.funding_reserve_h (24), with r_h the relative rate of R4 (a PF_XBTUSD long of N 49 USD reserves about 0.022 USD at the LIVE 2026-10-16 rates), because isolated funding is paid from the general wallet.
- R10, codes appended:
  - RISK.SETTLEMENT_BASIS_EXTREME;
  - NTC.SETTLEMENT_FX_UNKNOWN;
  - NTC.SETTLEMENT_BASIS_TWO_LEG;
  - RISK.INSTRUMENT_DISLOCATED (instruments/status experiencingDislocation; entries only);
  - RISK.VENUE_POSITION_CAP.
  - RISK.ACCOUNT_MODE_UNSUPPORTED also covers: a Kraken symbol without a leverage preference; a symbol whose effective PnL currency is not USD (the PnL currency is set per market, Kraken plan KC6); collateral other than USD or USDT in the wallet; a Unified Wallet account; an account platform that a read names as other than venue.kraken.platform, or that the KR24 D2 probe shows to be on a stricter schedule (no documented read names the platform; Kraken plan U-KR-7).
  - extremeVolatilityInitialMarginMultiplier can only lower leverage.
- BasisState:
  - TWO_LEG_BLOCKED at |1 − p| ≥ risk.limits.settlement.two_leg_max_basis (0.01, H);
  - EXTREME at |1 − p| ≥ max_usdt_usd_basis (0.02, H): no new Kraken entry, protection on, an e-mail (the SAFE BOX template KR_BASIS_EXTREME, sent whether Kraken trades or not; it lists each venue's USDT balance and its USD value at p);
  - an OPEN mixed USD/USDT two-leg closes both legs on entering TWO_LEG_BLOCKED or EXTREME;
  - each clears automatically, one level at a time: EXTREME to TWO_LEG_BLOCKED after risk.inv.settlement.clear_s (3600) with |1 − p| < 0.01, TWO_LEG_BLOCKED to OK after clear_s with |1 − p| < 0.005; the clock restarts whenever |1 − p| is at or above the half;
  - it never blocks the USDT venues and never blocks a risk reduction.
- New keys (proposed defaults, not financial advice):
  - risk.limits.settlement.max_usdt_usd_basis 0.02 (H; at most the guard's CeilingView basis b);
  - risk.limits.settlement.two_leg_max_basis 0.01 (H);
  - risk.inv.settlement.quote_max_age_ms 120000 (C);
  - risk.inv.settlement.clear_s 3600 (C);
  - venue.kraken.fee_max_taker_bps 10 (H; at most CeilingView f_v(KRAKEN) × 10,000, refused by the loader and by a start-up check otherwise);
  - venue.kraken.funding_reserve_h 24 (C);
  - venue.kraken.funding_risk_h 24 (C);
  - venue.kraken.collar_margin 0.02 (C);
  - venue.fixed_ip "84.8.101.215" (H).
- G7 (AMENDMENT 8 mirror): core's choose_leverage, verify_approval and the P9 oracle use guard.leverage_bound's m_eff, its bracket sha256, its L_max and the one bound of AMENDMENT 8 (L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff))) for KRAKEN too, never a per-side line; there is no guard_mmr field. For KRAKEN, m_eff = max(0.005, tier MM + F_V 0.0010), the tier taken at the USD notional Q × P × (1 + 1/L) (Kraken plan [J]), so a correct core release never draws a categorical G7 refusal.
- The fence and the W mirror: P4's fence and its W mirror use CeilingView f_v(v) per venue (KRAKEN 0.0010), never a constant 0.0006. At d 2 %, r_eff 0.5 % and E 200, an order sized at the 0.98 fence with f 0.0006 has guard W = 1.0135 r_eff·E, a categorical G6 refusal.
- Note to the P4 owners (not decided here; Q-KR19): Kraken's E_kr moves with USDT/USD and the haircut, so near the readme :164 threshold of 1,000 USD an FX move alone flips the size between the full balance and the 10 % ladder step (1,010 USDT is 1,003.58 USD at p 0.99864 and 999.93 at p 0.9950). The same flip exists on every venue for a trading gain or loss near 1,000. Q-KR19's default: the ladder starts at 1,000 and the full balance returns only below 950, on every venue.
- Tests: the KR1 settlement properties; MVP-6 extended to Kraken flows, MVP-8, MVP-9 and MVP-10 (KR12); Binance, Bybit and OKX outputs byte-identical without a USD pool.
- TwoLegIntent risk stays gross per leg (no hedge credit) unless he decides otherwise (Kraken plan Q-KR7).

**[C] Append to .cache/p5-design/PLAN.md:**

P5 AMENDMENT 6 2026-10-16 (the user): KRAKEN
Source: .cache/kr-design/PLAN.md 4.6, KR14-KR20, KR24.

- E1: VenueCapabilities(KRAKEN) as Kraken plan 4.6.
  - OWN_CLIENT_ID_RE is unchanged.
  - Kraken's acceptance of cliOrdId is settled by DR-9-V D1 (U-KR-5). clientOrderIdInvalid means HALT for Kraken and NEEDS_YOU, and the plan then gets a per-venue encoding.
  - Maker protection: per symbol for order flow, ACCOUNT-WIDE for settings writes; processBefore is at least makerProtectionMillis + 100 ms ahead; no risk-increasing taker on a symbol with a resting own lmt or post order on a protected market, and a risk-reducing taker there first cancels that own order and is then sent at once; a cancel acknowledged within makerProtectionMillis + 50 ms of the placement is not final (the order can still fill as an IOC at its release time) and is reconciled for makerProtectionMillis + 1 s.
- E2: SYNC_STATE, so no ACCEPTED_PENDING. The outcome is sendStatus.status; result "success" never means placed. Outcome table: Kraken plan 4.6 (iocWouldNotExecute on an editorder is a state conflict, queried by id; "unknown" enum values are INDETERMINATE). INDETERMINATE is resolved first by write.status (AMENDMENT 5 section 2), then by orders/status by cliOrdId.
- E3: recon keyed by KRAKEN:
  - accounts, openpositions, openorders (orders AND triggers), fills without lastFillTime (cost 2, not 25);
  - orders/status by cliOrdId;
  - history executions and triggers;
  - account-log with sort=asc, from = the last booked integer id + 1, count=25 (cost 1 per page), paged until a page returns fewer than 25 rows, on the history pool of 100 per 10 min: at most every 300 s and after fills; beyond 15 fill-triggered history reads per 10 min the WS fills and account_log feeds are the source.
  - Exchange-generated ownership comes from fillType liquidation, partialLiquidation, assignor, assignee, unwindBankrupt and unwindCounterparty, and from the order types Liquidation, PartialLiquidation, CoveredLiquidation, Assignment, Unwind, Termination and Block.
- E7: signing in the SAFE BOX (sign/kraken.py): HMAC-SHA512 over SHA-256 of postData + nonce + the path without /derivatives, with a nonce high-water mark; the /api/history/v3 and /api/auth/v1 forms are the safe-box constants KRAKEN_HISTORY_PATH_FORM and KRAKEN_AUTH_PATH_FORM (U-KR-2). POST bodies are form-encoded (flag U-KR-3).
- 5.2 stop moves on Kraken go through gate.replace_stop (AMENDMENT 5 E12; Kraken form per si 6.D row RS-KR): place-new, verify, cancel-old inside sbox, never editorder (Kraken's edit of an stp demands a limitPrice, DOC edit-order) and never a core-sent cancel of the only stop. Its fallback close is the 6.D B2 collar ioc, never mkt (Kraken's mkt is a 1 %-protected IOC). FakeKraken TWO_STOPS_COEXIST (default true) carries the switch name of the MV29 D4 hand-off. editorder is used only for own lmt and post entries and a trailing_stop's deviation. A protective stp never carries limitPrice or limitPriceOffset*. A triggered stp seen with the position still open is PROTECT_MISSING at once (a triggered market order is a 1 %-protected IOC, Kraken plan U-KR-28).
- E8: WRITE_TABLE(KRAKEN):
  - POST sendorder, editorder (lmt, post, trailing_stop only) and cancelorder;
  - PUT leveragepreferences (trade face; symbol flat);
  - PUT pnlpreferences (mode_setup only; symbol required; USD only; per traded symbol while that symbol is flat);
  - exact grants for POST orders/status and for GET leveragepreferences and pnlpreferences;
  - pinned as a subset of sbox kraken.json.
- E9: the Kraken private WS (the challenge signed in sbox, frames relayed): open_orders, fills, open_positions, balances, account_log, notifications_auth.
- E10 and E15: VenueProfile(KRAKEN) and PaperVenue(KRAKEN).
- E11: RateGovernor(KRAKEN): 500 cost per 10 s documented; product 250; 75 reserved for reduce, cancel and stop (SAFE BOX G13); history 50 per 10 min.
- U9: cancelallorders and cancelallordersafter are never wired.
- U10, amended for Kraken: the leverage preference and, if needed, the PnL currency USD per symbol before each first entry (Kraken sets the PnL currency per market only).
- U11: the 15 bps entry slippage cap applies. Entries are ioc with limitPrice inside the 20 % collar. The emergency close prices at most 0.20 − venue.kraken.collar_margin (18 %) from mark and re-prices once on outsidePriceCollar.
- U2: resting entries on Kraken only after DR-9-V D1 proves that a reduce-only trigger rests while flat.
- H5-07: compare kraken_isolated_line with the open_positions liquidation_threshold. If the venue's liquidation_threshold differs from kraken_isolated_line by more than 0.5 % AND lies within 0.5 % of the line computed with another platform's marginSchedules retail table, Kraken RISK_INCREASING is blocked with RISK.ACCOUNT_MODE_UNSUPPORTED and a NEEDS_YOU line (a stricter platform schedule than configured). Any other miss keeps the existing ESTIMATE path (LIQ_REDUCE when the venue line is closer).
- DR-9-V: the Kraken row (KR24).
- Fees: the fill ledger, measured from the history execution's feeCalculationInfo.percentageFee and cross-checked against |fee| / (qty × price); the WS fee_paid sign is tested on the first fill. A taker percentageFee above venue.kraken.fee_max_taker_bps gives BLOCKED_FEES.

**[D] Append to .cache/brain-design/PLAN.md:**

Brain AMENDMENT 7 2026-10-16 (the user): KRAKEN, AND PRICE DIFFERENCES AS INFORMATION (B8, B10, KR25)
Source: .cache/kr-design/PLAN.md 4.9, KR25. (Brain AMENDMENT 6 is the SAFE BOX text of .cache/si-design/PLAN.md 6.C.)

- B8 (native; VenueId.KRAKEN exists from KR0; Kraken quotes stay fail-closed until KR9): the charter line becomes, as ONE human-owned version bump for four venues: "Binance, Bybit and OKX (USDT-settled) and Kraken (USD-settled) futures. Prices on different exchanges differ by a normal, stable basis; only gaps beyond each pair's own baseline AND beyond about 20-33 bps of two-leg cost matter. A move seen on one exchange only is weaker evidence. You decide WHAT and WHEN on a coin; code chooses the venue."
- B8: the pack's per-venue quotes section gains Kraken.
- KR25 (after KR10, which publishes XvSnapshot): a cross-venue block per coin. Numbers with their age, built by code, never instructions:
  - deviation per venue against its baseline;
  - funding per hour per venue and Kraken's next hourly rate;
  - the lead venue on the last move;
  - USDT/USD in bps;
  - liquidation USD per venue over 5 min;
  - the cascade flag;
  - the fixed line "Kraken alone never confirms a move".
- B8: exclude_venues may name KRAKEN. TWO_LEG covers Kraken legs. The DRILL consent template is unchanged.
- The brains arm SL-C10 arm B and gate SL-C12 like any fast lineage (AMENDMENT 4).
- B10: a best-effort RouterOS tls-host reject for kraken.com, *.kraken.com and *.cryptofacilities.com (the brain holds no Kraken key or host; an IP deny would also block shared Cloudflare addresses other brain providers may use).

**[E] Append to .cache/p10-design/PLAN.md:**

P10 AMENDMENT 4 2026-10-16 (the user): KRAKEN, AND THE CROSS-VENUE LAYER
Source: .cache/kr-design/PLAN.md 4.5, 4.9-4.11, KR10, KR21. (P10 AMENDMENT 3 is the SAFE BOX text of .cache/si-design/PLAN.md 6.C.)

- MV25 routing includes KRAKEN:
  - E3 and the premium come from the XvSnapshot;
  - the FAST latency term comes from the measured Kraken acknowledgement;
  - PreparedEntries include KRAKEN.
- PM-6 (OP15, OP16) is per funding model. For MarginModel KRAKEN_PF (CONTINUOUS_HOURLY):
  - at each hourly rate publication (WS next_funding_rate_time), F = the adverse funding paid since entry (account-log funding rows plus open_positions unrealised funding) + max(0, side × r_next) × N_mark, where r_next = the larger adverse of the just-published relative_funding_rate (the rate of the coming hour) and relative_funding_rate_prediction, from the WS ticker, else from REST /tickers (relativeFundingRate, relativeFundingRatePrediction), both capped by the instrument's maxRelativeFundingRate and minRelativeFundingRate; the absolute funding_rate and funding_rate_prediction are never used as a rate;
  - ExitEngine CLOSEs (SYSTEM, reduce-only) when F ≥ manage.funding.phi_hard × R_usd (0.25);
  - the T_f − tau_f CLOSE test and the "a bar-close plan waits until T_f + 5 s" rule do not apply; E_fund = pro rata over H; funding never widens a stop;
  - golden: the LIVE NEAR series from 2025-10-31T22:00Z, long, N = 49.68 USD, R = 0.99 USD: the rule closes at hour 20 having paid 0.249 R; holding the full 24 h would pay 0.749 R (COMPUTED .cache/kr-design/harden/refuter-qr02/fund_horizon.py);
  - mutation: "PM-6 per single hourly payment on CONTINUOUS_HOURLY", which must be killed (per payment never fires: the largest hour is 0.125 R);
  - test: on the LIVE 2026-10-16T03:51:10Z PF_XBTUSD row (relative prediction 1.91e-05, absolute 1.5668), a long of N 49 USD is NOT closed at the first publication; the mutation "the absolute fundingRatePrediction used as r_next" (which would close it: 1.5668 × 49 far above 0.25 R) must be killed.
- SL-C11 is the only lineage that deliberately holds through a discrete timestamp, and only under its own Lab gates.
- SL-C7 renaming: p10-design :2470 ("SL-C7 spec." in the block appended under P10 AMENDMENT 2) names the cross-venue carry and reads "SL-C8".
- Storage: tape.retention_days 90 is replaced by the STORAGE GOVERNOR of readme :169 (the learning plan's "(2026-10-16) RECORD EVERYTHING" bullet, item (3), inside its AMENDMENT 2026-10-15 block, learning-design/PLAN.md :1749). Until the governor task LE-SG lands, the product tape writer (OP5) runs the interim reserve guard of Kraken plan 6.4; its 90-day prune is removed only in the same task that adds the guard.
- OP7 features add the XV block (information only; it never opens a trade).
- OP8: the scout covers four venues; the Kraken scan poller moves by configuration (MV26).
- SL-C12 XV-CONFIRM is an ablation arm of FAST and INTRABAR lineages (KR21):
  - MissedLedger code XV_UNCONFIRMED;
  - Δc is counted in L_dec;
  - Kraken never confirms alone.
- SL-C10 arm B is a FAST lineage under arming (the cascade family of brain AMENDMENT 4).
- Kraken trade-feed liquidations (all of them, sided) feed the liquidation-cluster features (SL-C6) for Kraken coins, and the XV cascade flag.
- P10-M0: the Kraken keyless RTT and clock probe (LA-KR3).

**[F] Append to .cache/p12-design/PLAN.md:**

AMENDMENT 3 2026-10-16 (the user): KRAKEN DATA, FOUR-VENUE CONFIRMATION AND THE CROSS-EXCHANGE CANDIDATES
Source: readme :174; .cache/kr-design/PLAN.md 4.5, 4.10, 4.11, KR22; research .cache/kr-design/quant-xarb/. (P12 AMENDMENT 2 is the SAFE BOX text of .cache/si-design/PLAN.md 6.C.)

- BT-5 and BT-6 import /data/archive/kraken (RC-KR2):
  - 1m trade candles of every crypto PF_ (live and delisted, each delisted series cut at its true end);
  - mark and index 1m for the top 40, plus the PF_USDTUSD and PF_USDCUSD index;
  - hourly funding (from 2025-10-15);
  - OI at 5m (from 2023-03-07);
  - liquidation volume at 1m for the top 40 and 1h for the rest;
  - daily instrument snapshots.
- BT-9: Kraken costs are maker 2.0 and taker 5.0 bps (DOC; replaced by the fill ledger once measured); spreads from recorded tops; funding continuous hourly.
- FM2: the funding of a Kraken leg = −side × |Q| × P_mark × relativeFundingRate per hour, pro rata over the hold.
- BT-10: LabVenue(KRAKEN).
- BT-13: the crash suite adds CROSS-VENUE replays at T0 of 2025-10-10, 2024-08-05, 2022-11-08..10 and 2022-06-13 on all four venues, frozen in the hashed list, run before any SL-C10 arm B trial. They run arm B exactly as Kraken plan 4.11: real venue pairs (never a median hedge); the θ_B/4 and 30-min exits; the lineage W cells on both measures at the finest available resolution with the crash-spread fill model; each leg's s_leg stop with coupled exits. The report lists per event n, mean, median, MAE quantiles and the counts stopped by the widening exit and by leg stops.
- BT-16: cross-venue confirmation runs over four venues. Kraken (about 0.9 % of the volume, a follower venue) never confirms alone.
- Numbering (this plan owns the registry):
  - SL-C7 = lead-lag, with a Kraken arm (KR-FOLLOW);
  - SL-C8 = the cross-venue funding carry (the spec the MV plan called "SL-C7 XV-CARRY"), with a Kraken arm;
  - new: SL-C10 XV-DISLOC (arms A, A-M, B), SL-C11 KR-STAMP and SL-C12 XV-CONFIRM, with the exact rules, costs, sizes, kill criteria and data of .cache/kr-design/PLAN.md 4.11;
  - the USD-USDT basis is NOT a candidate (a risk input, latch and feature).
- SL-C10 arm B pre-registers the lineage W in {0.01, 0.03, 0.05} (2 θ_B × 2 windows × 3 W = 12 cells), ledgered and counted in the DSR/PBO trial count; W is a ParamSpec inside the class H outer bound two_leg.max_adverse_widening (Kraken plan KC12).
- Walk-forward class A needs about 330 days of T2 plus the 90-day locked test (:499-508), so T2 is never pruned by age.
- Honest priors:
  - SL-C10 arm A: NO_EDGE (at minute scale, calm gaps above 20 bps were rare and lasted about a minute, mid-caps up to 45 bps; convergence trades after about 20 bps of cost averaged −15..−26 bps; seconds scale unmeasured; the earlier snapshot persistence figure F19 is withdrawn because its quotes were not simultaneous);
  - SL-C10 arm B: UNCERTAIN. Positive only without its exits (n 95, +368 bps held, median hedge). Under the 1 % exit the median trade loses and the mean (−159..+120 bps) depends on how a stop fills in a crash;
  - SL-C11: weak; SL-C12: unknown;
  - SL-C8 Kraken arm: small (4 trades in 94 days);
  - SL-C7 Kraken arm: weak.
- Storage: readme :169 replaces Q3's 90-day raw-tape prune (readme :152). learn.tape.retention_days is removed; BT4, :855 and :1463 follow the STORAGE GOVERNOR (the learning plan's "(2026-10-16) RECORD EVERYTHING" bullet, item (3), inside its AMENDMENT 2026-10-15 block, learning-design/PLAN.md :1749). Until the governor task LE-SG lands, the BT-4 tape writer runs the interim reserve guard of Kraken plan 6.4; its 90-day prune is removed only in the same task that adds the guard.
- SL-C10 arm B leg stops: s_leg = min(2 × the entry dislocation, 15 %, d_max), d_max = (1 − m_eff)/8 of the stricter leg (about 11.8-12.4 %), because the SAFE BOX G7 bound admits no leverage of 1 or more above it (Kraken plan 4.11).
- LE:
  - TrainingExample.venue_id KRAKEN;
  - L8 COST_MODEL rows for KRAKEN seeded from Kraken plan 4.5;
  - the routing formula is never learned.

**[G] Append to .cache/learning-design/PLAN.md:**

AMENDMENT 2026-10-16 (the user): KRAKEN AND THE CROSS-VENUE FEATURES
Source: .cache/kr-design/PLAN.md KR22, KR25.

- Every learning record keyed by venue gains KRAKEN: TrainingExample.venue_id, L7 throttles per (venue_id, symbol), and L8 COST_MODEL per (venue_id, family, tercile), seeded from the measured Kraken costs.
- LE12 cross-venue confirmation includes Kraken under the rule "a follower venue never confirms alone".
- The XV features (deviation, executable gap, lead venue, funding per hour per venue, USDT/USD, cascade flag) are recorded with every decision and every missed opportunity, for attribution.
- No learning layer writes a settlement threshold (risk.limits.settlement.*), the routing order or a venue switch. L4 (RULE_PARAM) may move a TWO_LEG lineage's W inside its ParamSpec, never above the class H outer bound two_leg.max_adverse_widening (Kraken plan KC12).
- Storage: readme :169 replaces the 90-day raw-tape prune. learn.tape.retention_days (:1617) and Q11 are removed. This plan gains the task LE-SG STORAGE GOVERNOR (M) that BUILDS the STORAGE GOVERNOR of the "(2026-10-16) RECORD EVERYTHING" bullet, item (3), inside the AMENDMENT 2026-10-15 block (:1749) and its registry of stream classes: raw high-volume (recompress first, then drop the oldest days that have a read-back summary), summary (dropped only after every raw class), never-delete. /data/tape/xv has drop rank LAST among raw streams (it is the only T2 source; its summary is KR10's /data/state/xv and the RC-KR4 1 s summary); raw streams with an external archive copy (Binance aggTrades and bookDepth, the Bybit, OKX and Kraken archives) are dropped first. LE-SG has one policy and one stream-class registry; deletion runs as the owner of each folder: /data/tape and /data/archive by a governor process in the recorder family in trader-vps (the tape uid); the CIJ by sictl under the SI21 pruning rules (si 4.12); the workshop-private records by the workshop supervisor; never from a read-only mount (si 4.1: the workshop mounts si-feed read-only). SI26 only reports. Slot: before SI21 writes the CIJ on the router, and at the latest 60 days before the Kraken plan section 8 forecast date; LA-KR4 inserts its ROADMAP row with the SI rows. Until LE-SG lands, every writer under /data on nvme1 runs the interim reserve guard of Kraken plan 6.4 (the recorder's Binance streams and mirror.py included), and at the reserve + 60 GB with no governor present the guard logs ERROR and P17 shows an URGENT line: "the storage governor is not built; raw recording pauses in about N days".

**[H] Append to .cache/p17-design/PLAN.md:**

P17 AMENDMENT 4 2026-10-16 (the user): KRAKEN, TEN BUTTONS
Source: readme :174; .cache/kr-design/PLAN.md KR23. (P17 AMENDMENT 3 is the SAFE BOX text of .cache/si-design/PLAN.md 6.C.)

- The Exchanges page and the controls page show TEN buttons: START and STOP for Binance, Bybit, OKX, Kraken and All ("بدء التداول لـ Kraken", "إيقاف التداول لـ Kraken"). The Kraken START and START ALL buttons open the safe-box page (P5 AMENDMENT 5 section 4); STOP Kraken and STOP ALL act at once and also send venue.stop to sbox.
- The Kraken card shows USD balances, with the USDT/USD line and its age, and the haircut line.
- A read-only panel, "فروق الأسعار", on the Exchanges page.
- The connect wizard for Kraken is the sealed two-field form on the safe-box page, with the KR23 checklist.
- FN rows:
  - FN4: four venue sub-rows;
  - FN12: Kraken events are rendered by sbox from the SAFE BOX 6.D Kraken templates (P17 AMENDMENT 3 FN12: the sender moves into sbox; core uses mail.send); subjects are template constants starting "Kraken";
  - FN15: canaries for the Kraken secret shape (base64, 88 characters, no padding = 66 bytes; also the padded 64-byte form);
  - FN16: the Kraken key gate facts come from sbox (v3/check: general, transfer, and the CIDR set, which must equal {84.8.101.215/32}; P17 AMENDMENT 3 FN16);
  - FN22: threats T-KR-01 (an unbound key), T-KR-02 (transfer permission), T-KR-03 (the consumer fee schedule), T-KR-04 (nonce reuse), T-KR-05 (a USDT depeg), T-KR-06 (the Unified Wallet) and T-KR-07 (a protective stop edited into a stop-limit);
  - FN28: the guard table row;
  - FN29: DR-9-V for Kraken;
  - FN34: the wizard step;
  - FN35: the rehearsal with four venues.
- Storage: P17 :1555 and :1715 follow the STORAGE GOVERNOR of readme :169 (no 90-day raw-tape prune).

**[I] Append to .cache/linux-design/PLAN.md:**

LX AMENDMENT 7 2026-10-16 (the user): KRAKEN
Source: .cache/kr-design/PLAN.md 4.3, LA-KR2. (LX AMENDMENT 6 is the SAFE BOX text of .cache/si-design/PLAN.md 6.C.)

- L9 egress:
  - trader-vps adds futures.kraken.com:443 (keyless public REST and WS) on trader-vps's egress. Until the SI9 kit that is the fixed-IP relay: the live rule src-address=172.31.0.2/32 lookup via-exit (2026-10-16, RECOMMENDATION R4) covers the whole container, the recorder, the archive and RC-KR1 included. The SI9 kit removes that rule (si 4.1; C-SB20); from then on trader-vps, Kraken's keyless reads included, leaves only on the home line. Kraken adds no route of its own;
  - trader-sbox adds futures.kraken.com:443 (signed traffic, through the fixed-IP relay, IPv4 only; LA-KR2's IPv6 before-check, U-KR-31);
  - api.kraken.com, demo-futures.kraken.com, api.futures.kraken.com and FIX hosts are NOT allowed.
- The wrapper `trader-vault venue connect kraken` runs in trader-sbox.
- trader-brain: a best-effort RouterOS tls-host reject for kraken.com, *.kraken.com and *.cryptofacilities.com (tls-host misses a fragmented ClientHello; an IP deny would block shared Cloudflare addresses). The real control is that brain code has no Kraken host.
- L12 early portal: four venue cards, read-only.
- The recorder and archive (RC-KR2 to RC-KR4) stay keyless inside trader-vps, on its egress.

**[J] Hand-off to .cache/si-design/PLAN.md (fills U10; insert as "### 6.D KRAKEN ROWS" directly after section 6.C OTHER HAND-OFFS and before section 7; KR15 builds it, SI4 writes the signer to it):**

Notes for the SAFE BOX reviser. They change si-design text outside 6.D; apply them with the insert. Each note names the si section and quotes the text it changes. The line numbers are those of 2026-10-17 and may have moved (the SAFE BOX plan is in its own round 2), so the quoted text is the anchor. The round-1 notes that cited si :2317, :1265, :1441, :479, :445, :1313, :1960, :1970 and :2451 are withdrawn; this list replaces them.

Hand-off and placeholders:
- 6.C "KR hand-off" bullet (:2871): keep its first two sentences ("The Kraken write table, signer, private WebSocket relay and permission read (Withdrawal API "No Access") are safe-box modules. Their tasks follow kr-design's numbering and land in SI2, SI4, SI5 and SI6 as data rows.") and replace the rest ("kr-design pins also: ... f_v stays the 0.0006 ceiling because the futures fee-schedule endpoints are deprecated from 2026-06-22.") with "kr-design's rows are section 6.D KRAKEN ROWS; where 6.D and any other si text disagree on Kraken, 6.D wins."
- 4.6 "Kraken Derivatives" block (:719-724): replace its bullets with "the rows of 6.D KRAKEN ROWS: write rows KR-W1..KR-W5, the replace_stop row RS-KR, the signed-read rule (GET under /derivatives/api/v3 and /api/history/v3, the exact READ row POST orders/status, the exact GET /api/auth/v1/api-keys/v3/check), the refused list and the B1-B4 forms". This removes "E_v is portfolioValue including unrealizedFunding; ... f_v stays the 0.0006 ceiling" and "Signed reads: free for GET under /derivatives/api/v3 ..., plus one exact READ row", which 6.D supersedes.
- L-1 (:1589, "Append the 6.C hand-offs to the owning plans."): add "Replace any SAFE BOX placeholder that LA-KR4 left, in place; never renumber" (Kraken plan LA-KR4).
- U10 (:3093, "the Kraken write table, signer details, private WebSocket auth and permission read, the leverage preference fields, portfolioValue and the PnL preference"): "settled by 6.D: E_kr = min(collateralValue, marginEquity); the PnL currency per symbol (KR-W5)". QR-22 log row (:3224): append "superseded for E_v, f_v and the PnL preference by 6.D".

Equity, fees, tiers and funding:
- 4.5 Notation E_v (:542): replace "Kraken uses portfolioValue in USD including unrealizedFunding, and its PnL currency preference must be USD, otherwise entries are refused (QR-22)" with "Kraken: E_kr = min(flex.collateralValue, flex.marginEquity) in USD, from sbox's own GET /accounts (P4 R7: wallet := collateralValue after the haircut, margin := marginEquity; 6.D); portfolioValue and balanceValue are display only (portfolioValue is before the haircut and counts open profit in full, which would break this section's 'E_v excludes it'). An entry on a Kraken symbol whose effective PnL currency is not USD is refused (6.D KR-W5)". DOC get-wallets: "portfolioValue: Balance value plus unrealised PnL in USD"; "collateralValue: Balance Value * Haircut".
- 4.5 Notation, Per-order risk W (:547): "the venue's taker-fee ceiling f_v (default 0.0006)" becomes "the venue's taker-fee ceiling f_v (0.0006 on Binance, Bybit and OKX; KRAKEN 0.0010, F_V of 6.D)".
- SI1 (:1640), ceilings.default.json "f_v 0.0006": "f_v 0.0006 for Binance, Bybit and OKX; CeilingView.f_v[KRAKEN] is read from kraken.json F_V (0.0010), one source per venue; a frozen test asserts CeilingView.f_v[KRAKEN] == kraken.json F_V == 0.0010".
- 6.A (:2454): "the guard constants f_v 0.0006 and a 0.002, and m_eff = max(m_min 0.005, the tier maintenance rate + the OKX close fee)" becomes "the guard constants f_v(v) per venue as CeilingView carries them (0.0006; KRAKEN 0.0010) and a 0.002, and m_eff = max(m_min 0.005, the tier maintenance rate + c_v), c_v = the taker-fee ceiling on OKX and on KRAKEN, 0 elsewhere".
- 4.5 Data item 3 (:533) "Kraken instruments marginLevels": "Kraken instruments marginSchedules[KRAKEN_PLATFORM].retail when present, else retailMarginLevels (marginLevels is the PROFESSIONAL schedule, DOC get-instruments), USD notional (numNonContractUnits), read every 30 min (6.D Market view)". Data item 2 (:532), after "Kraken ticker relative_funding_rate_prediction and next_funding_rate_time": add "and relative_funding_rate (the rate just published)".
- 4.5 Funding (:551): "φ_s = max(0, side × max(predicted rate, last settled rate))" becomes "φ_s = max(0, side × predicted rate, side × last settled rate)" on every venue; the old form under-reserves a short (pred −0.5 %/h with last +0.01 %/h gives 0.0001 instead of 0.005). The same change in 6.A G6F wherever it repeats the form.

G7 (one formula, the SAFE BOX's):
- 4.5 G7 (:600): "(quantity basis on OKX and Kraken; cum, Bybit MMded and Kraken's incremental structure are ignored, which is conservative)" becomes "(contract quantity on OKX; USD notional, numNonContractUnits, on Kraken; cum, Bybit MMded and Kraken's incremental structure are ignored, which is conservative)"; "c_v is the OKX taker-fee ceiling (OKX's liquidation formula includes the close fee; 0 elsewhere)" becomes "c_v is the taker-fee ceiling on OKX and on KRAKEN (F_V 0.0010; both liquidation formulas include the close fee); 0 elsewhere". LIVE: all 1,097 tier levels of the 207 PF_ use numNonContractUnits. 6.D G7 adds no formula of its own; it gives Kraken's inputs.
- SI1 G-P5 (:1664): the generator also covers Kraken with m = MM + F_V on kraken_isolated_line.
- U11 (:3094, "c_v and the tier basis per venue against the venue's own liquidation price"): closed for Kraken by 6.D, pending H5-07.
- The round-1 note "G7 for EVERY venue ... per-side line" and its guard_mmr mirror are withdrawn: si round 1 (QR-08) already made G7 one bound, and P4 mirrors it through guard.leverage_bound.

Clock:
- 4.5 fail-closed row "Clock offset unknown for venue v" (:663): append "KRAKEN is the exception, because its signature carries no timestamp and its Nonce is optional and only increasing (DOC exchange_guides_futures_rest: 'Nonce is not required'). With no usable Kraken offset (no sample yet, the newest older than KRAKEN_CLOCK_MAX_AGE_S, or its uncertainty above KRAKEN_CLOCK_MAX_UNCERTAINTY_MS), sbox signs at once, with no WAITING_CLOCK hold and with nonce = max(hwm + 1, host now ms): every signed read (gate.read, the guard's own reads, v3/check), the private-WS challenge, every RISK_REDUCING write, gate.replace_stop and B1-B4. Kraken RISK_INCREASING and SETTING writes (KR-W4, KR-W5) are answered NOT_READY(CLOCK): NOT_SENT and retryable, never a GUARD refusal. Kraken's probe is sbox's keyless GET tickers/PF_USDTUSD, at most one every 10 s, and none during the 600 s after a Cloudflare 429, 1015 or 403 on the relay IP."
- 4.5 G3 (:595, "The exchange clock is a precondition of every signature, not a guard check") stays clock-free.
- SI5 (:1805) "exchange clock estimators from the keyless time endpoints": add "(Kraken: the serverTime of the keyless tickers/PF_USDTUSD read and of signed responses; 6.D Clock)".
- SI5 tests (:1817): add "with no Kraken clock sample, a Kraken reduce-only close, a B1 stp and a GET /accounts are signed and sent within one round trip with no hold, during a 900 s Cloudflare 1015 on the keyless read; a Kraken risk-increasing sendorder gets NOT_READY(CLOCK)".
- SI5 mutations (:1834): "a signature made with the uncorrected host clock" applies to every venue except Kraken's exempt requests; add "a Kraken reducing request held for the clock" and "a Kraken RISK_INCREASING request answered as a GUARD refusal".

Backstops and moving protection:
- 4.5 B2 (:651): after "then a reduce-only MARKET from the second attempt" insert "(KRAKEN: every attempt is the 6.D B2 ioc, re-priced from a fresh mark; Kraken's mkt is a 1 %-protected IOC, DOC send-order, so it would reach less far)". B3's "band-edge IOC as in B2" is the same ioc on KRAKEN.
- 4.5 B3 (:652): for KRAKEN (CONTINUOUS_HOURLY) the test also runs at each hourly publication and on every guard margin-view refresh while a Kraken position is open (6.D B3), because the hour's funding accrues pro rata.
- 4.5 B4 (:653) "the venue's own liquidation price": on KRAKEN, liquidation_threshold from sbox's own open_positions feed (6.D B4).
- G14 (6) (:607): "it sends a reduce-only MARKET close of the whole position at once (role gfl)" gains "(KRAKEN: the 6.D B2 ioc)"; "the uniqueness error pinned by U8" becomes "the venue's pinned two-stops refusal (Binance: the U8 code; Kraken: the status that KR24 D4 pins, Kraken plan U-KR-30)".
- SI6 tests (:1858): "B2 at 120 s, with the IOC then MARKET on the next attempt" adds "(FakeKraken: an ioc on every attempt, never mkt; a thin FakeKraken book that leaves a remainder after attempt 1 is filled deeper by attempt 2)"; "B3 closes ten 0.05%-stop positions with a 2% funding rate" adds "(FakeKraken: at the hourly publication)".
- 6.C MV29 D4 (:2814, "must pass with and without TWO_STOPS_COEXIST"): holds for FakeKraken under the same switch name (Kraken plan KR14).
- GV-0 rule 6 (:642, "Estimates never trip"): 6.D's unmatched negative Kraken quantity residual is an estimated term until two guard account-log reads or 600 s; a stale p while E_kr is fresh is NOT an estimated term (6.D Over all venues).

Settings, rate and egress:
- G15 (:608, "Mode writes only toward one-way, net or ISOLATED_MARGIN"): add "or a Kraken PnL currency USD for one symbol (KR-W5), while that symbol is flat by sbox's own read".
- G13 (:606, "Kraken the 500-cost-per-10 s pool (kr-design)"): add "core at most 250 (risk-increasing at most 175, the last 75 risk-reducing only); the SBOX tier 100 per 10 s; on the history pool of 100 tokens per 10 min, core at most 50 and the SBOX tier 20".
- G18 (:611): add "KRAKEN: no weight header and no public cost (DOC ratelimits); the CORE lane is the G13 pool (rate scope assumed per IP, Kraken plan U-KR-11). The 'after any 429' rule covers a Cloudflare 429, a 1015 page or an HTTP 403 on a signed Kraken call: the CORE lane is refused for max(600 s, Retry-After + 10 s), the GUARD lane drops to openpositions and openorders of held symbols, PROTECT continues; a 403 sends an URGENT e-mail as the Bybit 403 does".
- U22 / SI9: Kraken relies on 4.1's removal of the 172.31.0.2 relay rule in the SI9 kit (:309, :2807) and on C-SB20. No 6.D row reads trader-vps's egress, and the Kraken governor counts sbox's own traffic only (:3024, "the two pools are separate"). The round-1 note asking the Binance weight estimate to count a shared IP is withdrawn.
- SI21 (the CIJ writer): until the learning plan's LE-SG lands, the CIJ writer runs the interim reserve guard of Kraken plan 6.4, at the 4.16 Disk (:1389) thresholds (the HOLD at the reserve + 20 GB).

Mail, keys and P17:
- 4.17 closed templates (:1420): SI7's templates.toml gains the 6.D Kraken templates (KR15 adds them, with their data/MANIFEST.toml rows).
- 4.5 Permission states (:625-628) and ATK-10 (:634): Kraken follows them as written; 6.D G2 maps the Kraken read onto (a)-(e) and uses the same exact-set IP rule.
- 6.C P17 FN16 (:2844, "the key gate facts come from sbox"): Kraken's are v3/check general, transfer and the CIDR set.

Host: futures.kraken.com:443 only, for REST and wss /ws/v1, over IPv4 (an AAAA answer is ignored; Kraken plan U-KR-31).
- api.futures.kraken.com (direct access) would be a new host, which is a safe-box change and is not requested.
- api.kraken.com and demo-futures.kraken.com are refused by name.

Safe-box constants for KRAKEN (the constants block of kraken.json; edited only on the safe-box page; si 4.5 Data: the guard "never reads core.db, core configuration or any number core computes"):
- FIXED_IP "84.8.101.215" (G2);
- KRAKEN_PLATFORM "payward_digital_solutions" (the tier-table key of the market view and G7; core's venue.kraken.platform must equal it, pinned by a KR15 test; Kraken plan U-KR-7);
- NONCE_HWM_FLUSH_S 10;
- USDT_USD_BASIS_B 0.02 (the worst-case basis and the guard's FX latch; core's risk.limits.settlement.max_usdt_usd_basis must be at most it);
- F_V 0.0010 (the taker-fee ceiling, CeilingView.f_v[KRAKEN]; core's venue.kraken.fee_max_taker_bps 10 must be at most F_V × 10,000);
- A 0.002 (the slippage allowance in W);
- COLLAR_MARGIN 0.02 (B2's limit stays 18 % from mark at most);
- KRAKEN_CLOCK_MAX_UNCERTAINTY_MS 500 and KRAKEN_CLOCK_MAX_AGE_S 180;
- KRAKEN_AUTH_PATH_FORM FULL and KRAKEN_HISTORY_PATH_FORM FULL (U-KR-2, each settled by RC-KR1);
- PERMISSION_FRESH_S 1800; MARGIN_VIEW_MAX_AGE_S 30; INSTRUMENTS_MAX_AGE_S 3600 (si G7: "A missing tier table, or one older than 1 h: VIEW_STALE").

Signer (sign/kraken.py):
- Authent = base64(HMAC-SHA512(base64decode(secret), SHA256(postData + nonce + endpointPath))).
- endpointPath is the request path with the leading "/derivatives" removed (DOC example "/api/v3/orderbook").
  - History and auth are separate services, each with its own spec (DOC get-account-log: server https://futures.kraken.com/api/history/v3, security APIKey and Authent only; check-v3-api-key: server .../api/auth/v1). For /api/history/v3/... the form is KRAKEN_HISTORY_PATH_FORM and for /api/auth/v1/... KRAKEN_AUTH_PATH_FORM: FULL by default, each settled by RC-KR1 (U-KR-2).
- postData is the exact URL-encoded string sent: the query for GET, the form body for POST and PUT (flag POST_BODY_FORM, U-KR-3).
- Headers: APIKey, Nonce, Authent.
- The nonce is strictly increasing per key: max(hwm + 1, the Kraken-corrected now in ms; the host now while the offset is unknown or aged out). The nonce never needs the exchange clock (DOC: "Nonce is not required"; "Our system tolerates nonces that are out of order for a brief period of time"). The hwm is persisted every NONCE_HWM_FLUSH_S; after a restart the counter resumes at the persisted hwm + 10,000.
- WS challenge: signed_challenge = base64(HMAC-SHA512(base64decode(secret), SHA256(challenge))). The DOC vector c100b894-1729-464d-ace1-52dbce11db42 gives 4JEpF3ix...lMb3A== (known-answer test; reproduced in .cache/kr-design/integration/kraken_key_check.py --selftest). The DOC secret is 88 base64 characters with no padding (66 bytes); the signer never assumes 64 bytes.
- Never returns key bytes, a signature or a signed request.

Clock (gate/clock.py, Kraken row; Kraken has no time endpoint):
- Samples come from the serverTime (ISO, ms) of sbox's own keyless GET /derivatives/api/v3/tickers/PF_USDTUSD (the same poll that gives p, at most every 60 s; while the offset is unknown, at most one probe every 10 s, and none during the 600 s after a Cloudflare 429, 1015 or 403 on the relay IP), through the relay, and from the serverTime of every response to a request sbox signs. Either source makes the offset KNOWN, because signed requests are no longer held for the clock.
- offset = serverTime − (t_send + t_recv)/2; uncertainty = RTT/2 + 1 ms. Keep the lowest-uncertainty sample of the last 10.
- The offset is KNOWN while the newest accepted sample is at most KRAKEN_CLOCK_MAX_AGE_S old and its uncertainty is at most KRAKEN_CLOCK_MAX_UNCERTAINTY_MS.
- The si fail-closed row "Clock offset unknown for venue v", with its Kraken exception (notes above): an unknown or stale Kraken offset answers Kraken RISK_INCREASING and SETTING writes (KR-W4, KR-W5) with NOT_READY(CLOCK), NOT_SENT and retryable, never a GUARD refusal. Signed reads, the private-WS challenge, RISK_REDUCING writes, gate.replace_stop and B1-B4 are signed at once with the host-clock nonce; there is no WAITING_CLOCK hold on Kraken.
- E_v^day and the G9/G11 00:00 UTC boundaries for KRAKEN use this clock.

Write rows (EXACT; closed parameter schemas; an unknown parameter is refused):

| Row | Method and path | Rules |
|---|---|---|
| KR-W1 | POST /derivatives/api/v3/sendorder | EVERY sendorder (G1, categorical): symbol matches ^PF_[A-Z0-9]{1,30}USD$ (no lowercase; no PI_, FI_ or FF_); side buy or sell; size > 0; cliOrdId matches OWN_CLIENT_ID_RE with gps, gfl and gfd appended (those roles only from sbox's own guard/backstops.py, si 4.6); RISK_INCREASING only when orderType ∈ {lmt, post, ioc, fok} WITH limitPrice and reduceOnly absent or false; orderType ∈ {stp, take_profit, trailing_stop} ONLY with reduceOnly=true; orderType mkt is REFUSED from core (Kraken's mkt is an IOC with 1 % price protection, DOC send-order; every close is an ioc with limitPrice) and allowed only with a guard role and reduceOnly=true while sbox holds no instruments table at all (B2's last resort, no tick to price with); stp, take_profit and trailing_stop need triggerSignal=mark (an omission is refused, si G1); stp and take_profit need stopPrice; limitPrice, limitPriceOffsetValue and limitPriceOffsetUnit are REFUSED on stp (the protective stop is market on trigger) and allowed only on a reduce-only take_profit; trailingStopMaxDeviation and trailingStopDeviationUnit (PERCENT) are required on, and only allowed on, a reduce-only trailing_stop; processBefore allowed, at least makerProtectionMillis + 100 ms ahead; broker absent. RISK_INCREASING only: the symbol is in the guard's own admitted crypto PF_ set (market view) and the size is a multiple of its step; a refusal of these two is RACE-PRONE (GUARD.MARKET_VIEW, G3 class), never categorical, because the guard's view lags (instruments every 30 min here, every 900 s in core). reduceOnly=true: no admitted-set, listing-state or step test; Kraken's reduceOnly and its marketSuspended and marketInactive answers are the bound (DOC send-order) |
| KR-W2 | POST /derivatives/api/v3/editorder | by cliOrdId (or orderId) of an OWN order whose orderType is lmt or post (re-checked as risk-increasing), or trailing_stop (trailingStopMaxDeviation and trailingStopDeviationUnit only). Any editorder on an stp or take_profit is REFUSED: protection moves by gate.replace_stop (row RS-KR), under G14. limitPrice on a trailing_stop is refused. qtyMode absent |
| KR-W3 | POST /derivatives/api/v3/cancelorder | by cliOrdId (or orderId) of an OWN order; G14 as written: the only acknowledged stop of an open position is cancelled only while a full reduce-only close is in flight or another verified stop covers at least the whole position at an equal or tighter price |
| KR-W4 | PUT /derivatives/api/v3/leveragepreferences | symbol admitted; maxLeverage REQUIRED (absence would set CROSS), an integer 1..50 within G7; only while the guard's own read shows no position and no open order on that symbol; not while any own request or trigger on ANY maker-protected market is unresolved, nor within 150 ms of one (G15); SETTING |
| KR-W5 | PUT /derivatives/api/v3/pnlpreferences | symbol REQUIRED (DOC set-pnl-currency-preference: symbol and pnlPreference are both required query parameters) and in the guard's own admitted crypto PF_ set; pnlPreference=USD only; only while the guard's own read shows no position and no open order on THAT symbol (the KR-W4 condition); not while any own request or trigger on ANY maker-protected market is unresolved, nor within 150 ms of one (G15); SETTING. A request without a symbol is refused and never forwarded |
| RS-KR | gate.replace_stop {KRAKEN, cancel_client_id, new_stop} | new_stop is the KR-W1 stp VALID_STOP form (reduceOnly, triggerSignal mark, stopPrice, no limitPrice and no limitPriceOffset*, size at least the position) covering the whole quantity at or tighter than S*_pos: RISK_REDUCING (si G14 (6)). Order: place KR-W1; verify, from sendStatus placed in sbox's own signed response or its own open_orders stream, and by POST orders/status within protect.verify_deadline_ms; only then KR-W3 cancel of cancel_client_id. A verify timeout cancels nothing and answers REPLACE_UNVERIFIED (both stops stay; overlapping reduce-only stops are harmless, P5 N5). The cancel-first branch is OFF for KRAKEN (Kraken documents no uniqueness error; U8 pins Binance codes) until KR24 D4 pins the refusal status (U-KR-30); when on, it runs cancel, place, verify within protect.replace.max_gap_ms 2,000. Fallback when that placement fails: never mkt; first one read of the open orders, and an own VALID_STOP at or tighter than S*_pos covering the whole quantity is adopted (MOVE_NOT_APPLIED, no close); otherwise the B2 collar ioc on the whole position (role gfl), re-priced once on outsidePriceCollar; any quantity left is uncovered and B1 (b) fires for it at once. RS-KR, B1 and B4 hold the per-position lock of si 4.5 B1 (si round 2: QR2-08). On success S*_pos becomes the new price |

Signed reads:
- GET only, free under /derivatives/api/v3 and /api/history/v3. Any other method (DELETE included, for example /derivatives/api/v3/rfq-assignment/max-leverage) is a write and needs an exact row;
- the exact row POST /derivatives/api/v3/orders/status (a read);
- GET /api/auth/v1/api-keys/v3/check (exact).

Refused by name (pinned by a frozen test):
- /derivatives/api/v3/{batchorder, cancelallorders, cancelallordersafter, withdrawal, transfer, transfer/subaccount, subaccount/*, unwindqueue, assignmentprogram/*, rfqs/*, rfq-assignment/*, options-mm-*, portfolio-margining/*}, with every method;
- the withdrawal to the spot wallet;
- PUT self-trade-strategy; DELETE pnlpreferences;
- every /derivatives/api/v4 write;
- every other /api/auth/v1 path;
- every api.kraken.com path; FIX.

Private WS, relay only: the outbound frames are {"event":"challenge","api_key"} (Kraken's form of login), subscribe for feed ∈ {open_orders, open_orders_verbose, fills, open_positions, balances, account_log, notifications_auth} with api_key, original_challenge and signed_challenge, and pings. A feed is dropped by closing and reopening the session, never by unsubscribe (round-1 KRC-13; si 4.4 stream.attach relays inbound frames only). (Kraken has no order entry on WS.)

Guard notation and rules for KRAKEN:
- E_kr = min(collateralValue, marginEquity) in USD from the guard's own GET /accounts, exactly as Kraken reports it; portfolioValue and balanceValue are never used.
- Flow classification on Kraken (the si 4.5 held-back rule) runs on per-currency QUANTITY, never on the USD figures:
  - between two consecutive guard reads A and B of GET /accounts, for each currency c in flex.currencies: ΔQ_c = quantity_c^B − quantity_c^A. Its USD size is ΔQ_c × ρ_c, where ρ_c = collateral_c^B / quantity_c^B, or collateral_c^A / quantity_c^A when quantity_c^B = 0; if both quantities are 0, ΔQ_c = 0. The rest of Δcollateral_c is revaluation;
  - matching rows: an account-log row matches only if its margin_account is the flex wallet and its asset is c (each trade also writes a position row, which never matches); it explains at most its own new_balance − old_balance; its info value (DOC get-account-log info enum) gives its class:
    - FLOW, booked as F (the change in collateralValue) into E_kr^day flows, HWM_kr units and R_kr, and into T as F_agg (Over all venues), and nothing else: deposit, withdrawal, transfer, admin transfer, subaccount transfer, cross-exchange transfer, cross-exchange transfer failed, and the activation. Kraken support (360057072571) says a Cross-Exchange Transfer is money moving between the Spot and Derivatives wallets, the path his LA-KR8 steps use (U-KR-29);
    - PNL, counted in E_kr at once (so in D_v, H_v and T), never in E_kr^day, the units or R_kr: futures trade (realized_pnl, fee and realized_funding are fields of this row, not info values), funding rate change, settlement, futures liquidation, futures partial liquidation, futures assignment, futures assignor, futures assignee, futures_unwind, futures unwind bankrupt, futures unwind counterparty, covered liquidation, fee credit, kfee applied, transfers fee, conversion and conversion credit (the legs of one conversion net to its cost), interest payment, interest payment credit, referral, revenue share, futures tax withheld, futures tax refund, tax conversion;
    - SPOT-SIDE: spot trade, spot fee credit, margin trade, margin position settlement, loan transfer. On the flex wallet such a row is held back if positive, and it refuses Kraken RISK_INCREASING (race kind) as a second trigger of the Unified Wallet rule below, with an URGENT e-mail naming it. The guard never writes core's AccountModes;
    - any other value (legacy, position transfer, portfolio auctioning, the external custody values, options trade, hedging trade, rfq, the funding rate payment values, or a new one): VENUE_SCHEMA_DRIFT and a WARN e-mail naming it; a positive amount is held back, a negative one is PnL;
  - residual per currency = ΔQ_c − the sum of that currency's matched row amounts:
    - a positive residual is held back by its USD size until a row classifies it; held-back amounts are re-tested against every later row;
    - a NEGATIVE residual counts as a loss at once in E_kr for G6, G9 and G10 headroom (risk-increasing requests refused, race kind). It is an ESTIMATED term in the sense of si GV-0 rule 6: the daily and drawdown latches and B2 do not fire on it until it has stayed unmatched across two guard account-log reads or for 600 s; after that it is booked as PnL for good. A later FLOW row re-books it as a flow and restores D_v and H_v. So a realized loss is never booked as a withdrawal, and his manual withdrawal whose log row lags never trips a latch;
  - revaluation is mark-to-market PnL, counted at once in both directions. It covers USDT/USD and haircut changes at unchanged quantity, and every change in totalUnrealizedAsMargin. It is never a flow and never changes E_kr^day flows, HWM_kr flows or R_kr;
  - the ledger source is the guard's own GET /api/history/v3/account-log: sort=asc (the DOC default is desc), from = the last booked integer id + 1 (never booking_uid, a UUID), count=25, paged until a page returns fewer than 25 rows; each page costs 1 on the history pool, within 50 tokens per 10 min; at most every 300 s and after its own fills; when the budget stops a catch-up, the last booked id stays at the last row actually read. The relayed account_log feed is a second source;
  - a flex currency other than USD or USDT with quantity > 0 blocks Kraken RISK_INCREASING with GUARD.VIEW_UNEXPECTED_COLLATERAL (race kind) and sends the mail GUARD_KR_UNEXPECTED_COLLATERAL (Q-KR2: never other coins).
- Margin view: the guard's own signed GET /derivatives/api/v3/leveragepreferences (cost 2), refreshed right after every KR-W4 response it signs and every 15 s at all times (about 1.3 cost per 10 s of the 500 pool). A RISK_INCREASING request that finds the view older than MARGIN_VIEW_MAX_AGE_S (after failed reads) starts one immediate read and is answered race with retry_after_ms = that read's RTT. A symbol absent from the list is CROSS. maxLeverage (a number, DOC get-leverage-settings) and the envelope's target_leverage are compared as Decimals (10 equals 10.0). A failed read leaves the view stale.
- Market view: the SI6 guard/market.py Kraken ticker for authorized symbols (mark at most 3 s old; relative_funding_rate, relative_funding_rate_prediction and next_funding_rate_time; no new connection), plus its own keyless GET /derivatives/api/v3/instruments (about 818 kB) every 30 min and at start, and GET instruments/status, giving: the admitted crypto PF_ set (the 13-category allow-list) and contractValueTradePrecision (step) for KR-W1's risk-increasing checks; tickSize; openingDate for G12 listing age; the margin tiers (marginSchedules[KRAKEN_PLATFORM].retail when present, else retailMarginLevels; USD notional, no deduction); extremeVolatilityInitialMarginMultiplier.
  - A failed start read is retried every 60 s until it succeeds. While a held symbol shows suspended or not tradeable, or a signed request returned marketSuspended or marketInactive, instruments and instruments/status are re-read every 60 s until clear.
  - sbox keeps the last good instruments table (sha256, as_of) in its state directory and loads it at start, for the backstops' tick and step only, never for risk-increasing admission (which needs a read since start).
- G3 for KRAKEN: the margin view is at most MARGIN_VIEW_MAX_AGE_S (30 s) old (race-prone). The Kraken clock is not a G3 check (si G3 is clock-free; the fail-closed row answers NOT_READY(CLOCK), Clock above).
- Over all venues (G8, G9 T, G10, G11), a USD amount enters the sum through conv with the guard's OWN read of PF_USDTUSD indexPrice (at most every 60 s): conv(x) = x × min(1, 1/p) for equity, x × max(1, 1/p) for exposure and loss. Kraken's equity enters by component, from the guard's own GET /accounts: E_kr_agg = A + conv(E_kr − C_usdt), where A = Σ over USDT rows c of quantity_c × collateral_c / value_c (no p) and C_usdt = those rows' collateral; the residual takes the EQUITY factor when ≥ 0 and the LOSS factor when < 0. R_kr_agg is booked in the aggregate unit at each FLOW row (a USDT row: ΔQ_c × collateral_c / value_c; a USD row: conv(F)) and never revalued. This replaces "USDT and USDC count 1:1" for USD pools only, and the round-1 rule "R_kr × max(1, 1/p)". A USDT depeg therefore moves no T term while Kraken holds USDT, and the USD part of T is never above its value at par. The guard is a backstop, not a NAV ledger.
  - p older than 120 s: conv uses the worse of the worst case within USDT_USD_BASIS_B and the factor at the last fresh p (p_last), for G9's headroom only; A is unaffected;
  - G11 Total (T ≤ 0) and its B2 are judged at p_last (par if no fresh p since start), never on the stale worst case alone (the MV :395 rule). A stale p is not a GV-0 estimated term while E_kr itself is fresh: a Total that holds at p_last fires. A stale E_kr remains a GV-0 estimate. Core uses the same sentence (Kraken plan 4.4).
- FX latch: Kraken RISK_INCREASING is refused while the guard's own |1 − p| ≥ USDT_USD_BASIS_B or its p is older than 120 s (race-prone).
- W for Kraken uses the linear formula with f_v = F_V (0.0010) and a = A (0.002).
- G6K (si round 2: ATK2-02, QR2-12; si 4.5): the guard's own fee measurement from feeCalculationInfo.percentageFee of its GET /api/history/v3/executions (history pool); while the newest measured rate of an sbox-signed fill exceeds F_V, Kraken RISK_INCREASING is refused GUARD.FEE_ABOVE_CEILING (race) with one URGENT e-mail; before the first sample and while refused, only the DRILL book at venue minimum size is signed.
- F_next for Kraken (G6F, G9, A_v, B3): F_next(pos) = |q| × mark × max(0, side × relative_funding_rate, side × relative_funding_rate_prediction), the next hour's accrual from sbox's own ticker (the part of the current hour already accrued is in E_kr); a field absent from the WS frame is 0.0 (DOC: "If zero, field is not populated").
- A_v for KRAKEN with no known stop: notional / maxLeverage (from the margin view) + the liquidation fee.
- RISK_REDUCING: a cancel of an own id, under G14 (3) as written; sendorder with reduceOnly=true. A stop move is gate.replace_stop (row RS-KR, G14 (6)); a plain KR-W3 cancel of a cover stp is never part of a move.
- G2: from v3/check. general must be FULL_ACCESS; transfer must be NO_ACCESS on every venue's key or ALL venues block (SG5).
  - The IP binding (identical to si 4.5 ATK-10, to Kraken plan 4.7 and to KR3): L = {ip_network(b, strict=False) for b in allowedCidrBlocks}; any entry that does not parse is UNKNOWN, so FAIL. PASS only when L is non-empty and every entry is r/32 for an r in RELAY_IPS (today {FIXED_IP}; si 4.5, si round 2: PC2-29) AND the legacy allowedCidrBlock is null or one of those. Everything else (another /32, a wider IPv4 range, any IPv6 block, an empty list even with the legacy field = FIXED_IP, a legacy value other than FIXED_IP) is FAIL: the key is not activated, or KRAKEN is blocked as for a fingerprint change, until his act. There is no unbound option.
  - Permission states (si 4.5 (a)-(e)): a parsed answer is (a) ON or (b) OFF. A transport failure (connect or read timeout, HTTP 5xx, 429, a Cloudflare 1015 or 403 page) is (c) READ_FAILED: re-reads every 30 s for 2 minutes, then every 60 s until 1,800 s, then at the normal 900 s (si round 2: PC2-30), and the last OFF stays valid until PERMISSION_FRESH_S (1,800 s) after that read was taken; only then is Kraken alone UNKNOWN. authenticationError, or a 401 on both v3/check and accounts, is (d) an auth refusal: Kraken alone UNKNOWN at once. A 401 on v3/check alone with accounts at 200 is the signing-form fault U-KR-2, handled as (c). An unparsable answer or an unknown permission token is (e). A transfer value other than NO_ACCESS is ON at once. One failed v3/check never blocks another venue.
- G4: entries only as KR-W1 risk-increasing forms (LIMIT with a price) AND the symbol carries a maxLeverage in the guard's own margin view; otherwise refuse with GUARD.ISOLATED_ONLY (categorical). The envelope's margin_type is compared with the view, never trusted.
- G7 for KRAKEN: si 4.5 G7 unchanged (one bound for both sides), with Kraken's inputs:
  - L = L_g from the margin view (the maxLeverage that sbox's KR-W4 wrote or that its read shows). envelope.target_leverage ≠ L_g where L_g came from an sbox-signed KR-W4: ENVELOPE_MISMATCH (categorical); where it came from a FOREIGN change: LEVERAGE_CHANGED (race, with an e-mail);
  - L ≤ min(50, venue max, floor((1 − 4d)/(4d + m_eff))), refused when 4d ≥ 1 (B = 3);
  - m_eff = max(0.005, MM_t + c_KRAKEN), with c_KRAKEN = F_V 0.0010, because kraken_isolated_line has m = mmr + f_taker and F_V is the guard's taker ceiling;
  - MM_t = the maintenanceMargin of the market-view tier that contains the USD notional Q × P × (1 + 1/L), on a numNonContractUnits basis;
  - venue max = floor(1 / (IM_t × extremeVolatilityInitialMarginMultiplier));
  - no table read since start, or a table older than INSTRUMENTS_MAX_AGE_S (1 h): VIEW_STALE (race); a table whose sha differs from the envelope's bracket_sha256: BRACKET_CHANGED (race); there is no fallback m;
  - guard.leverage_bound for KRAKEN returns this m_eff, the sha256 of the instruments tier table it used and L_max, the G7 figure itself (si 4.4 verb row), so P4 fences with the guard's exact m and line and never re-derives them;
  - the golden table and the property are in KR15 (COMPUTED: 0 cells under 3d on Kraken's own line); PF1 stays as the second check.
- G13: Kraken buckets: core at most 250 cost per 10 s (risk-increasing at most 175, the last 75 risk-reducing only); the SBOX tier 100 per 10 s; history pool 100 per 10 min: core at most 50, the SBOX tier 20 (fills without lastFillTime cost 2; each account-log page of count 25 costs 1).
- G15: KR-W4 and KR-W5 only. No KR-W4 or KR-W5 while any own non-post-only request or own trigger on ANY maker-protected market (makerProtectionMillis > 0) is unresolved, nor within 150 ms of one: Kraken refuses leverage and margin-mode writes while the ACCOUNT has any request held (DOC maker-protection guide).
- G18 for KRAKEN (sbox's own signed calls; no reading of trader-vps's egress): a Cloudflare 429, a 1015 page or an HTTP 403 on a signed Kraken call counts as G18's "after any 429": the CORE lane is refused for max(600 s, Retry-After + 10 s), the GUARD lane drops to openpositions and openorders of held symbols, BACKSTOP and core's weight-0 reduce-only placements continue (si 4.5 G18 lanes), and a 403 sends an URGENT e-mail as the Bybit 403 does.
- Unified Wallet: sbox's own Kraken balances stream showing unified_balances true (at the top level or inside flex_futures), or never showing the field without his recorded separate-wallet confirmation (KR19 A5), or a SPOT-SIDE account-log row on the flex wallet, refuses every Kraken RISK_INCREASING request (race kind). Basis: si 4.5 Data item 1 (the guard's own private streams on all four venues).
- B1 (PROTECT_MISSING): sendorder stp, reduceOnly=true, triggerSignal=mark, stopPrice = S*_pos (si 4.5 B1), or the declared stop when they are equal or S*_pos is unknown (si round 2: QR2-09), no limitPrice, role gps. If the mark is already through the stop, or a trigger event was seen and the position is still open (a triggered market order is a 1 %-protected IOC, U-KR-28): an ioc reduceOnly at the collar side, at most 0.20 − COLLAR_MARGIN from mark, rounded to tickSize toward the mark.
- B2 (FLATTEN): ioc reduceOnly with limitPrice = mark × (1 ∓ min(0.20 − COLLAR_MARGIN, his emergency band)), rounded to tickSize toward the mark (a sell up, a buy down) so it stays inside the collar, role gfl, largest notional first. Every attempt, every 5 s until flat, is this ioc re-priced from a fresh mark; on outsidePriceCollar it re-prices from a fresh mark once, then waits for the next attempt. si B2's "MARKET from the second attempt" is the same ioc on Kraken; B2 sends a reduce-only mkt only while sbox holds no instruments table at all (no tick to price with).
- B3 (FUNDING_GUARD, CONTINUOUS_HOURLY, role gfd): T_f = the WS ticker's next_funding_rate_time (absolute ms, Kraken plan 4.5). The si B3 test runs at T_f − 120 s as written, and also at each hourly publication (when next_funding_rate_time advances) and on every margin-view refresh while a Kraken position is open, because the hour's funding accrues pro rata and E_kr already carries unrealised funding. F_next as above. Action: the trim of si 4.5 B3 (the smallest quantity that restores the fit, largest F_next first; si round 2: QR2-07), each trim the B2 ioc, reduce-only, role gfd. B3 is never S1 (si 4.5 attribution).
- B4 (LIQ_BUFFER, role gps): LP_venue is liquidation_threshold from sbox's own open_positions feed: two values at least 10 s apart, each from a feed message at most 30 s old (REST openpositions carries no liquidation field). With no fresh feed value B4 does not judge, and B1 still covers. Action: si B4, measured beyond S*_pos and never when S*_pos is at or beyond the entry (si round 2: QR2-07); the new stop is the B1 stp form at S'; if the mark is already through S', the B1 ioc. B4 never adds margin and never sends KR-W4. A B4 firing at the leverage G7 admitted is GUARD_MODEL_DRIFT, never S1 of core (si 4.5 attribution).

Mail templates for KRAKEN (trader_safebox/mail/data/templates.toml; closed schemas, si 4.17; the subject, the urgency, every link and every fixed line are template constants; every subject starts with "Kraken"; data/MANIFEST.toml rows updated in the same task, KR15):
- KR_BASIS_EXTREME, URGENT, condition_key KRAKEN_BASIS. Fields: p (Decimal); p_age_s (int); one fixed Decimal pair per venue, each optional and absent when that venue is not connected: usdt_binance and usd_binance, usdt_bybit and usd_bybit, usdt_okx and usd_okx, usdt_kraken and usd_kraken (fixed fields, because the 4.17 schema kinds have no list). Fixed lines: "كل الحسابات الأربعة تحمل USDT" and "فقط أنت تستطيع التحويل أو السحب". With include_amounts false the balance fields are refused and the fixed lines still go out.
- KR_FX_UNKNOWN_BLOCK, URGENT, condition_key KRAKEN_FX_UNKNOWN. Fields: p_last (Decimal, or absent) and p_age_s (int).
- The MV28 VENUE_* kinds (VENUE_MAINTENANCE, VENUE_KEY_INVALID, VENUE_DOWN and the rest) carry KRAKEN in their closed venue enum, so the venue name in the subject stays a constant (MV-M53). KR11's MAINTENANCE uses VENUE_MAINTENANCE with the fields expected_downtime_min (int) and start_utc (UTC).
- GUARD_KR_UNEXPECTED_COLLATERAL, sbox's own mail from the sbox reserve (si 4.17). Field: currency, matched by ^[A-Z0-9]{2,10}$.
- No mail is added for BLOCKED_FEES or the Unified Wallet NEEDS_YOU: they stay card lines (MV card_state).

### 6.4 Router changes (deployed only through `C:/Python314/python.exe -I scripts/sync_state.py deploy` from the laptop: AGENTS.md section 3, readme :195 and :198; lead actions LA-KR5 to LA-KR7)

Interim reserve guard (until the learning plan's task LE-SG STORAGE GOVERNOR lands, [G]). Every writer under /data on nvme1 that the lead deploys runs it:
- all streams of tape_recorder.py: the check sits in DayFiles when a day or unit file is opened, so the Binance call sites stay byte-identical;
- venues.py, before each new data file;
- xv_tops.py, before each new day or summary file;
- mirror.py (the Binance archive, about 0.15 GB a day), before each new download file; a paused stage resumes from its manifests. mirror.py is not one of RC-KR2..4: its guard is its own small change, reviewed and added to the manifest the same way (readme :198);
- until LE-SG lands, the product tape writers (P10 OP5, P12 BT-4, [E] and [F]) and the SAFE BOX CIJ writer (SI21, [J] note) run the same guard.
Rule: free = f_bavail × f_frsize and filesystem = f_blocks × f_frsize of the filesystem holding the writer's root; statvfs is read before each new file and at most once a minute otherwise; a failing statvfs lets the write go on (WARNING). Below 10 % of the filesystem + 20 GB free (the SAFE BOX HOLD level, si 4.16 Disk: "HOLD at the reserve + 20 GB") the writer stops raw writes, writes one gap row {reason: "disk_reserve"} and logs ERROR at once and then once an hour; it resumes by itself above 10 % + 30 GB. Between the reserve + 30 GB and + 60 GB, with no governor present, it logs ERROR once a day with the days left at the measured fill rate, and P17 shows an URGENT line "the storage governor is not built; raw recording pauses in about N days". Whether nvme1 carries ext4 root-reserved blocks (which f_bavail already excludes) is UNVERIFIED (U-KR-32, recorded at LA-KR7). No writer ever deletes a file by age; deletion is the governor's job (readme :169). Before round 1 none of tape_recorder.py, venues.py or mirror.py checked free space, and on ENOSPC record_stream looped on reconnect while poll_books and poll_depth died silently under gather(return_exceptions=True).

Built state (2026-10-17; docs/HANDOFF.md):
- RC-KR1: the copy built on 2026-10-16, before round 1, has been on the router since 2026-10-17 through the laptop's auto-deploy (manifest entry kraken_key_check, drift 0). It still judges a READ_ONLY key NOT READY, says "Keep the key", reports extra IP ranges as a NOTE, prints the deprecated fee-schedule lines and promises an account-wide PnL write. Its src .cache/okx-check/kraken_key_check.py exists only on the laptop (sync-state skips it as a possible secret), so LA-KR5 is done on the laptop, and the auto-deploy delivers the revised copy once its tests pass. LA-KR8's check-key steps wait for that (section 1 item 10).
- RC-KR2, RC-KR3 and RC-KR4: rebuilt offline on 2026-10-17 against this plan as it stood before the round-2 completion (artifacts .cache/kr-design/harden-scripts/RC-KR{2,3,4}/rev/): venues.py with VENUES_KRAKEN_RPS 1, kraken_rps_cap, the pid lines, SYNC_BUDGET_S, the reserve guard and --selftest; tape_recorder.py, xv_tops.py and start-recorder.sh with reserve guards, one xv process per venue with its own lock, compression=None, lag rows, the heap book, no age prune, settlement-aligned funding snapshots, trade gap rows and --selftest. None is in the manifest; nothing is deployed. The requirements that the round-2 completion changed are listed in the round-2 log ("Router-script requirements changed at completion").
- Rule: no RC-KR2..4 file enters the manifest until it meets this section as it now reads, its tests are changed and it is re-reviewed; the 2026-10-16 reviews do not count.

**RC-KR1. kraken_key_check.py.** Draft: .cache/kr-design/integration/kraken_key_check.py, reviewed in full (K13); deployed copy: .cache/okx-check/kraken_key_check.py, on the router since 2026-10-17 as manifest entry kraken_key_check (6.4 "Built state"). Every change below is applied to BOTH, with tests in .cache/okx-check/tests/test_kraken_key_check.py, on the laptop (LA-KR5). Anchors are function and test names, not line numbers.

Changes before the revised copy is deployed:
1. The PnL lines (KC6: Kraken sets the PnL currency per market only; no account-wide write exists in the API). PNL_NOTE becomes "Kraken sets the PnL currency per market; the program sets USD on each market it trades, before its first trade there; or set it yourself in Kraken Pro". It stays a NOTE, never NOT READY, for a non-USD account-wide currency and for a non-USD market override alike; "sets it to USD once while the account is flat" never appears, in the output or the docstring. Tests: test_a_market_not_in_usd_is_a_note_and_never_blocks asserts the new exact PNL_NOTE; test_an_account_wide_currency_other_than_usd_is_a_note gains the same note assert.
2. Keep "run alone in its own window". The old nonce note is dropped from the docstring and the output: the check runs with a separate check key, which is never the trading key (4.7).
3. The check key and the IP binding (Kraken shows a private key once; a Full Access key must not wait weeks for the safe-box page; the IP rule is the exact-set rule of 4.7, [J] G2 and si 4.5 ATK-10):
   - accept a key with General API Read Only or Full Access and Withdrawal API No Access; General API No Access stays NOT READY;
   - judge_key: READ_ONLY passes, with the NOTE "this is a check key; the trading key is made at connect time"; NEW_KEY names the check-key settings;
   - finish(): the READY line becomes "READY. The account and the IP binding fit the bot. Delete this key in Kraken now. Make the trading key (General API Full Access, Withdrawal API No Access, IP 84.8.101.215 alone) only when the safe-box page says Kraken is ready to connect, and paste it straight into that page." The same line is printed when a Full Access key was used. "Keep the key" never appears;
   - judge_ip: the effective set is allowedCidrBlocks (each entry parsed with ipaddress.ip_network(strict=False); a bare 84.8.101.215 counts as /32) plus the legacy allowedCidrBlock when non-null. READY only when the list is exactly {84.8.101.215/32} and the legacy field is null or the same. Any other range (another /32, a wider IPv4 range, any IPv6 block, an unparsable entry), an absent or empty list (even when the legacy field holds the fixed IP) and a legacy value outside the set are NOT READY with the fix "remove the other addresses; the key's IP restriction must hold 84.8.101.215 alone" (an unbound key: "turn the key's IP restriction ON with 84.8.101.215 alone; if Kraken's form has no IP field, ask Kraken support (Q-KR12); there is no unbound option; delete this key now"). The NOTE "other addresses may use the key too" is removed;
   - tests: test_general_must_be_full_access becomes "READ_ONLY passes and NO_ACCESS fails"; a test that the READY text never contains "Keep"; test_extra_ranges_beside_the_fixed_ip_are_a_note becomes test_extra_ranges_beside_the_fixed_ip_are_not_ready (exit 1); test_the_legacy_single_field_is_joined_to_the_list and test_the_legacy_single_field_is_read_when_the_list_is_missing expect NOT READY; test_accepted_from_another_line_that_the_key_also_allows_is_fine expects NOT READY because of the extra range, while the U-KR-1 enforcement probe test (test_accepted_from_another_line_while_bound_only_to_the_fixed_ip) stays as it is;
   - --selftest gains judge_key cases (READ_ONLY passes, NO_ACCESS fails, "Keep" never printed) and judge_ip cases ([FIXED/32, HOME/32] and [FIXED/32, ::/0] are NOT READY), so its count rises above the built 11; LA-KR5 accepts the deploy on that new count.
4. Read order and signed path forms (DOC check-v3-api-key: a 401 means "key not found or signature invalid"; history and auth are separate services, U-KR-2):
   - read GET /derivatives/api/v3/accounts first (the documented Authent form);
   - then v3/check in the FULL form, then SHORT, then a third form with no Nonce header;
   - then GET /api/history/v3/account-log?sort=desc&count=25 (cost 1; a read-only key is enough, DOC security general-api-key-read-only) in the FULL form, then SHORT; print which form worked for each service ("auth: FULL|SHORT|none", "history: FULL|SHORT|none");
   - of those account-log rows print only each row's info value and margin_account, never an amount or an id (U-KR-29: which info value a Kraken Pro Spot-to-Derivatives transfer writes; run after his transfer);
   - if accounts returns 200 and every v3/check form returns 401, print "key and IP accepted; the key-check endpoint's signing form is unknown, tell the lead (U-KR-2)" and mark NOT READY for the lead, not as a key problem.
5. Prompt and parse safety:
   - before the first prompt: if not (sys.stdin.isatty() and sys.stdout.isatty()), print "run this in an interactive SSH window (ssh -t); nothing was asked" and exit 2. Also set warnings.simplefilter("error", getpass.GetPassWarning), so a fallback aborts instead of echoing (DOC docs.python.org getpass: without a terminal it reads stdin WITH echo);
   - guard every response parse: a non-JSON or non-object body becomes {"result":"error","error":"HTTP <status>, not JSON"};
   - HTTP 403 and 429 get their own line: "Kraken's network edge refused this IP for a while; the key is not at fault; try again in 10 minutes";
   - test: run with stdin from a pipe and assert exit 2 and no echo.
6. The Unified Wallet (U-KR-27): with the check key, one private WS session to wss://futures.kraken.com/ws/v1: the challenge, signed exactly as in --selftest, one subscribe of the balances feed, the snapshot read, then the session closed (no other frame). Print "Unified Wallet: on (top level | flex_futures) / off / not shown". For "not shown" keep the line "confirm in Kraken Pro, Settings > Account > Trading platform, that it is off; the program checks it again at connect". "on" is NOT READY with the KR19 Arabic fix. The REST /accounts schema has no mode field, so this WS read is the only one.
7. The line check (U-KR-1, U-KR-31). As built, the tool asks Kraken's own trace https://futures.kraken.com/cdn-cgi/trace (the same Cloudflare hostname, so the same address family and route as the signed calls) and never prints the address. Added: an answer whose ip is IPv6 prints "this line reaches Kraken over IPv6; a key bound to 84.8.101.215 will be refused there" and is NOT READY; another IPv4 address prints "this line is not the fixed IP" (as built). If LA-KR3 finds that the trace does not answer on futures.kraken.com, the fallback is 1.1.1.1/cdn-cgi/trace plus a check that the resolver used for futures.kraken.com returns only A records inside the container.
8. The account platform (U-KR-7; no documented read names it, 4.7 A4): one signed GET /derivatives/api/v3/trading/instruments with the check key. Print only the response's top-level key names, the key names of the PF_XBTUSD row, the row count, and whether any of the 7 markets permitted only to payward_digital_solutions (PF_EURUSD, PF_GBPUSD, PF_CHFUSD, PF_ANTHROPICXUSD, PF_OPENAIXUSD, PF_OURAXUSD, PF_MOONSHOTXUSD) is present. No value is printed. This settles before KR7 is built whether a platform or per-account margin field exists (KR7, KR6 parse_instruments and the guard's market view then use it).
9. The fee lines (K7: the fee-schedule volumes and links are deprecated since 2026-06-22 and "no longer reflect the fees actually charged"): judge_fees and the reads of /feeschedules and /feeschedules/volumes are removed; the tool prints only "Kraken says its old fee figures are no longer accurate; the first drill fill (D6) shows the real fee". test_volume_on_the_consumer_schedule_is_a_note and test_volume_on_the_futures_schedule_gives_no_consumer_note are replaced by one test that asserts that line and that no feeschedules request is sent.
10. PASTE-BACK (section 1 item 10, LA-KR8): the output ends with a block headed "PASTE-BACK (no secret; send only these lines to the lead)", one line each: RESULT (READY or NOT READY, and the problem count); the signed path forms for auth and history (change 4); the General API and Withdrawal API levels; the IP verdict (exact, other ranges, unbound or not shown) and the line check (fixed IPv4, other IPv4, IPv6 or unknown); the decoded private-key length in bytes (U-KR-26; a number); the Unified Wallet verdict and its path (change 6); the account-wide PnL currency (USD or not USD); the trading/instruments key names and the payward-only diagnostic (change 8); the account-log info and margin_account values (change 4). Never an amount, an account id, an address or key material. Test: the block holds none of the canary key and secret strings and no balance figure.

Deploy: /home/trader/kraken_key_check.py with --selftest as the manifest after-check (LA-KR5). It sends signed GETs only, plus the one read-only WS session of change 6; it uses hidden prompts and prints nothing secret. Valid until the SI9 kit (KRC2-07): from then on trader-vps leaves on the home line (si 4.1) and the tool would print "this line is not the fixed IP". In that same visit the lead removes /home/trader/kraken_key_check.py AND its manifest entry (otherwise the next deploy puts the file back), and the portal's key-fix text points at the KR19 safe-box check.

**RC-KR2. .cache/venues/venues.py: Kraken added (governed by /data/archive/venues.enabled).**

Code:
- VENUES = ("bybit", "okx", "kraken");
- KRAKEN_API = "https://futures.kraken.com";
- KRAKEN_RPS = float(env VENUES_KRAKEN_RPS, "1"); KRAKEN_WORKERS = 1. The lead raises VENUES_KRAKEN_RPS to 2 only after a clean first 24 h (no 429, 1015 or 403 in the log, U-KR-12). Any refusal in a run writes kraken_rps_cap = 1 into the archive's own state, which caps every later run at 1 (KC17);
- an Api object for Kraken with a wrapper, because three answer shapes exist:
  - charts {candles, more_candles};
  - analytics {result: {timestamp, data, more}, errors};
  - REST {result, ...} with the four error shapes;
- strikes, as the deployed venues.py implements them (:54-56, :158-161, :1622-1663): HTTP 429 or 403 whatever the body, a Cloudflare 1015 page whatever the HTTP status (1015 arrives inside an HTTP 429 page), and apiLimitExceeded. None is retried with backoff. The first pauses every Kraken request of the run for 600 s; a second in a row stops Kraken until the next run. The strike rule stops the archive, never the product;
- KRAKEN_SYMBOL_RE = r"PF_[A-Z0-9]{1,30}USD";
- safe_path, parse_args and USAGE accept kraken;
- start-venues.sh: `case bybit|okx|kraken`;
- funding_1h is the FIRST dataset of every Kraken stage (U-KR-14: its window may roll daily). It makes one call per symbol per run, caches the rows in memory for that run, and slices every unit (month and day files) of that symbol from the cache; requests use Accept-Encoding gzip (the endpoint returns the whole served history, about 1 MB, on every call, LIVE planner/fr_v3h.json);
- venues.py writes its pid into .venues-loop.lock (loop). A fetch or sync writes its pid into .venues.lock after taking the flock, truncating the file first, so a stop step can read the pids as it does for the recorder;
- each venue's sync pass stops taking new files after SYNC_BUDGET_S = 20 h, and the next day's sync takes the rest. A Kraken first fetch that ended incomplete (a strike stop, U-KR-12) then never delays the Bybit and OKX daily syncs by more than one day;
- the interim reserve guard (6.4 head), including its once-a-day ERROR with the days left between the reserve + 30 GB and + 60 GB;
- `venues.py --selftest`: offline, no network request, no lock, nothing written under ROOT; prints "SELFTEST: PASS (n of n ...)" and exits 0 only when every check passed. It is the manifest after-check (LA-KR6); start-venues.sh's after-check is `sh -n`.

Universe:
- GET /derivatives/api/v3/instruments, plus ?expired=true (delisted PF_ kept);
- daily snapshots to kraken/instruments/ALL/;
- crypto by the 13-category allow-list.

Datasets (gzip CSV per symbol, with the Bybit month and day sealing rules):

| Dataset | Source | Scope | Columns |
|---|---|---|---|
| funding_1h (first) | /derivatives/api/v3/historical-funding-rates?symbol= (one call per symbol per run, cached; every unit sliced from it) | every PF_ | funding_time_ms, funding_rate_abs, funding_rate_rel |
| klines_1m | /api/charts/v1/trade/{sym}/1m?from&to (2,000 a call; follow more_candles) | every crypto PF_, live from openingDate; delisted ones in stage 2, cut at the last funding row + 1 h, else the last minute with volume > 0 | open_time_ms, open, high, low, close, volume |
| mark_1m, index_1m | /api/charts/v1/{mark,spot}/{sym}/1m | top 40 by 24 h volume, plus the index of PF_USDTUSD and PF_USDCUSD | open_time_ms, open, high, low, close |
| oi_5m | /api/charts/v1/analytics/{sym}/open-interest?since&interval=300 (2,000 buckets a call; an empty window with more=true steps since forward by 2,000 × interval) | every crypto PF_, from 2023-03-07 | timestamp_ms, oi_open, oi_high, oi_low, oi_close |
| liqvol_1m, liqvol_1h | /api/charts/v1/analytics/{sym}/liquidation-volume, intervals 60 and 3600 | 1m for the top 40, 1h for the rest; every crypto PF_ at 1m from the first sync on | timestamp_ms, liquidation_volume |

Time units: analytics timestamps are SECONDS except funding (ms). The fetcher writes ms everywhere.

- Optional, off by default: public executions for the top 5 inside hours whose liquidation volume is in the top 1 % (sided liquidation history). A few thousand calls.
- Schedule: the daily 16:00 UTC loop, with the others (Kraken days are UTC). The stage-1 and stage-2 bulk fetches never run while Kraken is TRADING (they finish before launch); only the daily run overlaps live trading.
- Size (COMPUTED or ESTIMATE):
  - stage 1 (live): about 250k calls (klines about 125k, mark and index about 65k, liqvol 1m about 32k, oi about 25k);
  - stage 2 (delisted): up to about 115k calls;
  - pace: about 86k calls in the first 24 h at 1 req/s, the rest at 2 req/s if raised: about 63 h in all (about 101 h if it stays at 1 req/s);
  - about 8-11 GB of gzip on disk, plus about 0.2 GB of funding rows once;
  - daily: about 740 calls (about 6-12 min), about 25-35 MB stored, plus about 0.2 GB of raw funding download (207 × about 1 MB; less with gzip on the wire).
- Terms: Kraken's Global Terms §8 allow use "for your own benefit"; §9 forbids bots and scrapers on "Our Content". Kraken's own API docs publish a historical-data guide for paginated collection "for backtesting and research". This is the same class of risk he accepted for Bybit (readme :174 adopts the Kraken archive): personal research only, no redistribution, a gentle pace. The switch is venues.enabled.
- Tests: tests/test_kraken.py with fakes. Cases: the three answer shapes, paging, the empty-window step, the time units, the delisted cut, strikes (a fake 429 with a 1015 HTML body stops the archive at once, with no backoff retry), the rps cap after a refusal, the funding cache (one call per symbol per run), the pid lines in both lock files, SYNC_BUDGET_S, the reserve guard on a fake statvfs (pause, resume, the once-a-day ERROR below the reserve + 60 GB), safe_path, --selftest with every real connection refused.

**RC-KR3. .cache/recorder/tape_recorder.py: Kraken streams.**
- One WebSocket to wss://futures.kraken.com/ws/v1:
  - feed trade for every live PF_ (all 207, so non-crypto liquidations are recorded too), the list refreshed hourly from /instruments, new listings subscribed on the open socket;
  - ping every 30 s (the keepalive mechanism is settled by LA-KR1 (c));
  - record_stream(name, url_of, stop, folder=ROOT/"liquidations", subscribe=None, ready=lambda m: True). The Binance calls keep the defaults and stay byte-identical. For Kraken:
    - folder ROOT/"kraken"/"trades", gaps in ROOT/"kraken"/"trades-gaps";
    - a gap closes at the first message whose feed is trade or trade_snapshot (the first frame is {"event":"info"}, LIVE ws_errors_and_book_sol.json);
    - every (re)subscribe re-delivers up to 100 past trades per product (trade_snapshot); a per-product gap row {product, from, to} is written only when that product's trade_snapshot does not reach back to its last recorded trade time;
    - a sender task sends subscribe and unsubscribe for the hourly listing diff on the open socket (the public recorder socket, not the sbox relay);
    - analysis de-duplicates by trade uid.
  - Stored as /data/tape/kraken/trades/YYYY-MM-DD.jsonl, one {"rt", "m"} row per message, gzipped daily by the existing DayFiles path.
  - Every trade type is kept. Types other than fill (liquidation, partialLiquidation, "partial liquidation", assignment, termination, block) are the Kraken counterpart of !forceOrder@arr, with the taker side and EVERY print, not one a second.
- REST /derivatives/api/v3/tickers every 60 s to /data/tape/kraken/tickers/: every ticker row as Kraken sends it, so mark, index, bid and ask, the funding rate and prediction in both forms (absolute and relative; only the relative ones are rates, 4.5), OI, 24 h volume, and the PF_USDTUSD index (the USDT/USD history).
- REST /instruments/status every 5 min, writing changes only, to /data/tape/kraken/status/.
- REST /orderbook (full depth, trimmed to 20 levels per side) for the 13 Kraken-floor coins every 30 min, evenly spaced, to /data/tape/kraken/depth/.
- Funding snapshots of the other venues, for SL-C8 and SL-C11 evidence, to /data/tape/funding/{bn,by,ok}/:
  - Binance /fapi/v1/premiumIndex (weight 10);
  - Bybit /v5/market/tickers?category=linear;
  - OKX /api/v5/public/funding-rate?instId=ANY;
  - aligned to UTC multiples of 300 s, plus extra snapshots at T − 300, T − 120, T + 30 and T + 120 s around each venue's next settlement time T (taken from the previous snapshot): about 4 extra calls per venue per settlement. SL-C11 needs exactly those instants; a free-running 300 s timer lands anywhere within ±150 s of them.
- Kraken REST in the recorder uses its KrakenRest class: 403/429, 1015 or apiLimitExceeded pause all of the recorder's Kraken REST calls for max(600 s, Retry-After); the refusal is logged for the lead, never read by core.
- No age prune; the interim reserve guard (6.4 head), in DayFiles, so it covers the Binance streams too while their call sites stay byte-identical.
- `tape_recorder.py --selftest`: offline, no network, no lock, nothing under /data; it also checks that websockets is 17.2. It is the manifest after-check (LA-KR7).
- ESTIMATE: trades 25-60 MB a day gzip; tickers about 46 MB a day; depth about 5 MB; funding about 60 MB plus the settlement-time extras.

**RC-KR4. .cache/recorder/xv_tops.py: the cross-venue top-of-book recorder (new, in the recorder process family). ONE PROCESS PER VENUE: xv_tops.py --venue binance|bybit|okx|kraken.**
- Processes:
  - each has its own flock /data/tape/.xv-<venue>.lock; start-recorder.sh starts the four in a loop, each unless its lock is held;
  - each writes /data/tape/xv/<venue>/YYYY-MM-DD.jsonl, with its own gzip and gap rows;
  - rt_ns comes from the same CLOCK_REALTIME in every process, so the files join by rt_ns; a slow venue can no longer delay another venue's rt_ns;
  - the start price check stays cross-venue: each process makes the 4 public REST GETs (16 GETs per restart in all);
  - every websockets.connect passes compression=None, on all four venues (P10 AMENDMENT 1: deflate adds 40-70 % CPU per message; readme :153: traffic is not a constraint). The connect log line of Sec-WebSocket-Extensions must show none.
- Coins: the 13 Kraken-floor coins (BTC, ETH, ZEC, SOL, XRP, NEAR, HYPE, DOGE, STRK, LINK, BNB, TAO, ADA), mapped by an FX-free name table with a price check at start (ratios within 2 % after the 1000x units).
- Streams:
  - Binance <sym>@bookTicker for the 13 coins on ONE combined connection wss://fstream.binance.com/public/stream?streams=<a>@bookTicker/<b>@bookTicker/... Use the /public route only. Never /market (bookTicker is acknowledged there and silent, LIVE 2026-10-10, stream_names.py ROUTE_RULES, BX-ENV-02) and never the legacy /ws or /stream. This is the URL already built in xv_tops.BINANCE_WS;
  - Bybit orderbook.1.<sym> on wss://stream.bybit.com/v5/public/linear;
  - OKX bbo-tbt on wss://ws.okx.com:443/ws/v5/public (never 8443);
  - Kraken book for the 13 PF_ (a local book with seq checks; top extracted). The best price is kept without an O(depth) rescan when the best level is removed: a heapq per side with lazy deletion, stdlib only;
  - the kraken process also subscribes feed ticker for PF_USDTUSD and writes {venue: "kraken", symbol: "PF_USDTUSD", index, rt_ns} at most once a second; no REST.
- Rows, one JSON object per line (UTC days of rt), gzipped daily, NO age prune:
  - top {venue, symbol, bid, ask, bid_qty, ask_qty, exchange_ts, rt_ns}:
    - written only when (bid, ask, bid_qty, ask_qty) changed, at most once per 100 ms per (venue, symbol);
    - the first change is written at once; later changes inside the 100 ms are merged, and the latest is written when the 100 ms end, with its own rt_ns;
  - gap {gap: venue, symbol: null for the whole venue or one symbol, from, to, why, rt_ns}:
    - why start: from the last record of the previous run (last_record_ms) to the venue's first data;
    - why reconnect: from the last frame of the lost connection to the first data of the next one;
    - why seq: a Kraken book seq jump, from that book's last good frame to its new snapshot;
    - why silent: a venue with zero top rows in a 10-minute window;
    - why disk_reserve: the interim reserve guard;
    - a gap still open at a clean stop is written with to = the stop time;
    - after a gap, the next top of each symbol it covers is written even if unchanged;
  - lag, every 10 s per process: {"lag": venue, "loop_p99_ms", "loop_max_ms", "frames", "cpu_s" from /proc/self/stat, and per symbol p50/p99 of (rt_ns/1e6 − exchange_ts)}; loop delay = how late a 10 ms asyncio sleeper wakes.
- Reading rule for the Lab (the SL-C10 arm A kill count, the SL-C7 Kraken arm, SL-C12 replays):
  - a top row's state holds until the next top row of that (venue, symbol);
  - the state is UNKNOWN inside any gap row that covers it, and after a gap until that symbol's first new top row (Binance bookTicker sends no snapshot on subscribe);
  - an executable gap is counted only over time when both books' states are known and both venues' exchange_ts lie within 250 ms of each other;
  - the SL-C7, SL-C10 and SL-C12 analyses FLAG (never drop) 10 s windows with loop_p99 > 50 ms and report the flagged share of every cascade event; a venue whose windows are flagged in a cascade has its lead-lag result for that event marked UNRELIABLE;
  - the live freshness gates (SL-C10 "fresher than 250 ms", SL-C12 "at most 250 ms old") are KR10's XvSnapshot rules, not the tape's.
- Storage (readme :169; the learning plan's "(2026-10-16) RECORD EVERYTHING" bullet, item (3), inside its AMENDMENT 2026-10-15 block, learning-design/PLAN.md :1749): the folder is RAW HIGH-VOLUME tape under the storage governor, with drop rank LAST among raw streams (it is the only T2 source):
  - near the 10 % free reserve the governor first recompresses old days (stdlib lzma, preset 9);
  - then it may delete the OLDEST raw xv days, and only those whose 1 s summary exists and was read back;
  - a daily job (nice 19, in the recorder process family) writes /data/tape/xv-1s/YYYY-MM-DD.jsonl.gz from each finished day: one row per (second, venue, coin) with the last bid, ask, bid_qty and ask_qty; the max bid and min ask in the second, so the executable-gap extremes survive; the row count; the age of the freshest book at the second's end; the gap rows. Summaries are never deleted;
  - until the governor exists, xv_tops.py deletes nothing and runs the interim reserve guard.
- Code changes to the 2026-10-16 draft (applied in the 2026-10-17 rebuild, 6.4 "Built state"; the line numbers are those of the 2026-10-16 file, byte-identical to harden-scripts/RC-KR4/fixed): remove KEEP_DAYS (:82), prune() (:282-300) and its call in maintain() (:298), and the "90-day prune" docstring lines (:47, :953); the one LOCK_NAME ".xv.lock" (:79) becomes one lock per venue, .xv-<venue>.lock; split main() into one venue per process, and start-recorder.sh (:28-36) starts the four processes in a loop and requires four "xv tops recorder started" lines; add compression=None, the lag rows, the heap book, the PF_USDTUSD ticker row, the reserve guard and `xv_tops.py --selftest` (offline, no network, no lock, nothing under /data; it also checks that websockets is 17.2; the manifest after-check, LA-KR7). In tests/test_xv_tops.py replace the prune tests and the KEEP_DAYS pins (:145, :993, :1012, :1030) with a "never deletes by age" test and a reserve-guard test.
- ESTIMATE:
  - stored about 0.3-0.5 GB a day gzip (about 110-180 GB a year; the 1 s summaries about 15-25 GB a year);
  - CPU about 0.25-0.4 core quiet in total (about 3,000-4,000 messages a second: LIVE Kraken BTC 599/s and ETH 255/s; Binance BTC 153/s, SOL 90/s, DOGE 37/s; Bybit level 1 and OKX bbo-tbt at most 100/s per symbol by doc; about 70-85 µs each with P10 AMENDMENT 1's receive and JSON cost plus book and conflation). In a cascade, about 4x on Binance and Kraken with Bybit and OKX capped at 1,300/s each: about 10,000-13,000 msg/s, about 0.85-1.1 core in total, at most about 0.6 core in the kraken process;
  - INBOUND traffic about 20-60 GB a day (LIVE: 194 KB/s for two Kraken books plus trades is already about 17 GB a day), at most about 6 Mbit/s on average against his 300 Mbit/s line with no monthly cap (readme :153); while trader-vps leaves through the relay, about 0.6-1.8 TB a month of Oracle's free 10 TB outbound (static-ip RECOMMENDATION :7, :353); measured on the first day.
- Tests (in .cache/recorder/tests): fakes for the four venues; a book seq gap leading to a resubscribe and a seq gap row; conflation with the trailing write of a merged change; start, reconnect and seq gap rows; open gaps written at stop; the forced top after a gap; the flock per venue; no file ever deleted by age; the reserve guard; (a) the Binance URL is taken from xv_tops.BINANCE_WS and its path starts with /public/stream; (b) the Binance fake acknowledges a bookTicker subscription on /market and then sends nothing, and pushes frames only on /public, so a wrong-route build writes zero Binance top rows and the test fails; (c) a static check that every bookTicker or depth name in xv_tops.py is paired with /public, and that /market appears only in tape_recorder.py for forceOrder; a replay where the best Kraken level is removed 10,000 times on a book of 3,000 levels, checked against a brute-force top; compression=None on every connect.
- Acceptance on the router: LA-KR7 (QEMU cannot time arm64, P10 K6, and .cache/recorder is outside linux_gate).

=====================================================================================================
## 7. HARDENING ROUND (independent adversaries after KR24, with or after the HX-MV round; each writes findings, then a fix round)
=====================================================================================================

- HX-KR1, settlement and identity adversary:
  - FX misuse (a USD amount summed as USDT through any path);
  - a stale or poisoned quote (p from the mark, a frozen index);
  - a depeg path from 0.9986 to 0.95 and back (latch flapping, hysteresis);
  - XBT against BTC;
  - the QNT and BB aliases; 1000x units;
  - a stablecoin, RWA or tradfi contract admitted;
  - delisted flat candles in the Lab;
  - a Unified Wallet account with spot USDT 2,000 and a manual spot-margin position: no entry, protection still works;
  - a Kraken flow at p ≠ 1 (MVP-6), and a USDT/USD revaluation in the guard (no ratchet);
  - the guard's flow classes: a realized loss, a fee and an hour of funding are PnL, never flows; a fee credit; a cross-exchange transfer in and out; a manual withdrawal whose account-log row lags (no latch before two reads or 600 s); 30 rows between two reads (asc pages, none skipped); quantity^B = 0;
  - a USDT depeg with Kraken flat on USDT collateral: no aggregate verdict moves (MVP-9); Kraken's own USD-measured drawdown latch alone fires at p 0.845 (C-KR-04c);
  - a stale quote during a depeg already beyond 2 % (p_last worse than the worst case); a total-loss trip on the stale factor alone.
- HX-KR2, write-containment and outcome adversary on FakeKraken:
  - rejects carried under result "success";
  - the five REST error shapes (the history service's text/plain 429 with rate-limit-reset included); WS alerts;
  - every NEVER path of [J] (FORBIDDEN_CALLED);
  - an entry on a cross (no preference) symbol, sent by a core that skips its own check; the guard alone must refuse;
  - G7 on a 1 %-MM or 2.5 %-MM coin with the declared target_leverage differing from the read maxLeverage;
  - PnL writes while not flat;
  - cancelallorders, batchorder and transfer;
  - the api.kraken.com and demo hosts;
  - any editorder on an stp or take_profit; a protective stp carrying limitPrice or limitPriceOffset; the old stop cancelled before the replacement is verified;
  - a triggered stp whose IOC remainder is cancelled (STOP_TRIGGER_MKT_IOC_1PCT);
  - a leverage PUT without maxLeverage, or while a request on another maker-protected market is held;
  - a PnL write without a symbol, on a symbol not admitted, or on a symbol with a position or an open order;
  - an IP list with an extra block ([FIXED/32, HOME/32], [FIXED/32, ::/0], [FIXED/32, 128.0.0.0/1], [] with the legacy field = FIXED): never activated;
  - a reduce-only mkt from core (refused); B2 and the RS-KR fallback never send mkt while a tick table exists; a gfd close from B3 passes;
  - Kraken lifts a suspension while the guard's view still says suspended: core's reduce-only close and B1 pass; core's entry is refused race-prone, with no SUSPECT;
  - a stop move by separate core writes instead of gate.replace_stop; a replace whose verify times out (both stops kept, nothing cancelled).
- HX-KR3, signing, nonce and clock adversary:
  - nonce regression after a restart or a clock step;
  - duplicate nonces across two sbox instances (the flock);
  - endpointPath with /derivatives; decoded against encoded postData;
  - a forged challenge;
  - a key swap mid-flight;
  - CIDR removed at Kraken mid-LIVE (the poll finds it);
  - sbox starting with the keyless PF_USDTUSD read failing (no Kraken risk-increasing signing, NOT_READY(CLOCK) and never a GUARD refusal; signed reads, reducing requests and B1-B4 still signed at once, with no hold);
  - sbox starting with the instruments read failing and an open position with no stop: B1 places the stp within 10 s from the persisted table; B2 prices its ioc from that table's tick (a reduce-only mkt only if no table was ever read); the start read is retried every 60 s;
  - a 401 on v3/check alone with accounts at 200 (the signing-form fault, never an auth refusal); a Cloudflare 403 on a signed sendorder (G18 for KRAKEN: risk-increasing refused 600 s, protection continues);
  - a pasted secret of the wrong shape (64-byte padded, 66-byte DOC, 87-character truncated, the public key in the secret field).
- HX-KR4, two-leg and XV adversary:
  - mixed legs during a depeg;
  - Kraken's synchronous acknowledgement against Bybit's asynchronous one;
  - a maker-protection hold;
  - baseline poisoning (a slow drift absorbed by b while a two-leg is open; the entry-relative exit must still hold);
  - SL-C12 adding latency to the fast path beyond K6;
  - a Kraken-alone confirmation;
  - a mixed pair in a depeg with constant coin prices (the raw-ratio exit must fire); a lineage W above the outer bound;
  - hourly funding over 24 h on a Kraken leg (PM-6 cumulative, the NEAR 2025-10-31 series).
- HX-KR5, data-fidelity adversary:
  - all 13 doc/live discrepancies in FakeKraken and the parsers;
  - book seq gaps under load; a full-depth snapshot of more than 3,000 levels;
  - Cloudflare 429, 1015 and 403, with the SettlementQuote kept fresh from the WS ticker;
  - the book-top check at book lag p99 (no false Resync) and a phantom inner level (DESYNC after the confirm);
  - recorder gap rows; archive strikes; the reserve guard;
  - the cross-venue recorder in a replayed cascade (loop lag, per-venue processes, the Binance /public route);
  - analytics time units.
- HX-KR6, mutation round: every KR mutation and meta-mutation, twice, then the fix round. There are 234 listed (K0..K25, X, FK, KB), so 468 single-leg runs at about 1 min each (ROADMAP :413), about 7.8 h: HX-KR6 is sized L+ and split by task group (L0 KR0-KR2 and KR12-KR13; the adapters KR3-KR11 and KR16-KR19; FakeKraken FK; the safe box KB), each part with its own note.
- Verifier MV-V-KR: runs after HX-KR1..6 and the HX-MV round. It writes the KRAKEN phase_gate row from which VenueLicence(KRAKEN) is minted. Under "launch together" (KC32), GO LIVE waits for it unless he answers Q-KR16 otherwise.

=====================================================================================================
## 8. RUNTIME AND RESOURCE COST ON THE ROUTER
=====================================================================================================

| Item | Cost | Basis |
|---|---|---|
| Kraken hub (core) | WS ticker for at most 40 symbols at about 1-1.6 Hz (≤ 65 msg/s) plus books for at most 10 armed or held symbols (BTC alone about 600 deltas/s); worst case about 1,500 msg/s, about 0.1-0.15 core at 55-60 µs per message | LIVE ws-probe rates; P10 AMENDMENT 1 per-message cost; ESTIMATE |
| Kraken scan poller | 2 requests a minute: /tickers 136 KB (about 32 KB gzip) and /instruments/status; about 0.2 GB a day raw | LIVE sizes |
| XV monitor | 40 coins × up to 6 pairs at 1 Hz (4 Hz for 13): about 0.01 core | ESTIMATE; KR2 arm64 check |
| Memory | about +80-150 MB in core (full-depth books of 3,000+ levels for BTC, the instrument table of 229 rows, XV windows of 3,600 samples per pair) | ESTIMATE |
| Safe box | HMAC-SHA512 sign 3.3 / 5.9 µs p50 / p99 on the laptop (SAFE BOX E22), at most about 40 µs on the router. The guard's own Kraken reads add the instruments list (about 818 kB) every 30 min and at start, about 39 MB a day (G7's 1 h VIEW_STALE rule), the PF_USDTUSD read every 60 s, the margin view every 15 s and its account-log pages | LIVE laptop × 5-6.3; LIVE sizes |
| Kraken private budget | product at most 250 cost per 10 s; recon polls about 8 cost a minute (fills without lastFillTime, cost 2); the guard's margin view at most 2 cost per 15 s; history pool (100 tokens per 10 min): account-log 10 cadence reads plus catch-up pages per 10 min, each page of count 25 costing 1, sort=asc and paged; all core history reads within 50 tokens per 10 min and the guard's within 20 | DOC costs (ratelimits guide) |
| Binance request weight | nothing new from the product. The recorder adds premiumIndex weight 10 every 5 min | DOC weights |
| Bybit and OKX budget | the recorder adds 1 Bybit tickers call (678 KB) and 1 OKX funding call every 5 min | LIVE sizes |
| Recorder (RC-KR3) | trades 25-60 MB a day gzip; tickers about 46 MB a day; depth about 5 MB; funding snapshots about 60 MB | ESTIMATE; LIVE gzip size |
| XV tops (RC-KR4) | stored 0.3-0.5 GB a day gzip, no age prune (about 110-180 GB a year; the 1 s summaries about 15-25 GB a year); CPU about 0.25-0.4 core quiet, about 0.85-1.1 core in a cascade, spread over four processes (at most about 0.6 core in the kraken one); INBOUND about 20-60 GB a day, at most about 6 Mbit/s on average against his 300 Mbit/s line with no monthly cap | ESTIMATE from LIVE 194 KB/s for two Kraken books, LIVE per-stream rates and P10 AMENDMENT 1 per-message cost |
| Archive (RC-KR2) | first fetch about 365k calls (about 63 h at 1 req/s for the first 24 h then 2 req/s; about 101 h if it stays at 1 req/s), about 8-11 GB, funding first; daily about 740 calls (about 6-12 min), about 25-35 MB stored plus about 0.2 GB of raw funding download | COMPUTED or ESTIMATE |
| Disk total | about 0.45-0.7 GB a day new Kraken and XV tape (RC-KR3 0.14-0.17 + RC-KR4 0.3-0.5, plus the 1 s summaries), about 165-245 GB a year, plus about 11 GB once. With the Binance product tape and the MV tape (P10 :2329, MV :1993) and mirror.py's nightly 0.15 GB, about 1.25-2.1 GB a day in all. MEASURED 2026-10-19 12:29 UTC: df -B1 /data reports /dev/nvme0n1 ext4, total 983,351,140,352 bytes, used 177,592,483,840, available 755,731,636,224 (20% used); du -sk reports archive 164,709,276 KiB and tape 2,301,248 KiB. statvfs f_bfree minus f_bavail is 50,027,020,288 bytes excluded from the unprivileged writer; tune2fs is unavailable in the container, so the on-disk reserved-block count remains unverified (U-KR-32). Evidence: harden-scripts/router-resume-20261019/followup-growth.json. At these estimated rates the reserve +20 GB (10% of the measured filesystem +20 GB) is reached in about 0.83-1.40 years; with CIJ adding 2-6 GB/day, about 2.6-6.5 months. These are scenario estimates, not a measured fill forecast. LE-SG STORAGE GOVERNOR ([G]) must land before SI21 writes the CIJ; interim guard ERROR/URGENT starts at reserve +60 GB | MEASURED disk; ESTIMATE rates/forecast |
| Gate time | about +40-80 s per leg after all KR tasks (a fourth Fake with about 170 fidelity rows, fixtures, three property files); container leg +2-4 min | ESTIMATE |
| Agent time | About 35-58 h added to the GO LIVE path (COMPUTED by the method of .cache/kr-design/harden2/consistency/golive_delay.py, with this plan's own counts). On the main tree, which is the GO LIVE path under ROADMAP section 3's one-tree, one-gate rule (ROADMAP :381): 19 KR tasks (KR0, 1, 4, 7, 9-13, 15-24), about 15-23 h at the ROADMAP section 5 pace (S 35-50, M 45-65, L 70-110 min); KR25 after BR-B8, 0.6-0.8 h; HX-KR1..5 (M each), 3.8-5.4 h; HX-KR6, about 7.8 h (234 listed mutations × 2 runs at about 1 min, ROADMAP :413; sized L+ and split, section 7); MV-V-KR, 1-1.5 h; the fix round, 0.75-3.5 h (the ROADMAP's M*, and L5's took 3.5 h, ROADMAP :62, :492); KR3 and KR5 up to 1.7 h if their MV worktree is gone and they run on main (HANDOFF). All of that × 1.1-1.2 for leg growth after the port (ROADMAP :463), plus 3-6 h of longer gates (+40-80 s per leg on about 100 later tasks). In the worktree lanes: KR2, KR6, KR8, KR14 (parallel, new files) and KR3, KR5 (the MV worktrees), about 5.5-8 h, plus gate contention per ROADMAP :415 | ESTIMATE at the ROADMAP pace |

Honest notes:
- Because Kraken launches with the others, GO LIVE waits for the Kraken main-tree tasks and the HX-KR round: about 35-58 h added to the ROADMAP queue, about 2.2-3.6 calendar days at 16 productive hours a day, 2.9-4.8 at 12 and 4.4-7.3 at the ROADMAP's 8-hour case (ROADMAP :471-491). Only the worktree-lane tasks run beside it. Section 1 item 1 tells him this (an estimate, not a promise), and Q-KR16 records the alternative.
- What cannot work from the router, plainly:
  - millisecond cross-venue arbitrage;
  - cross-venue market making;
  - simultaneous fills of two legs;
  - moving collateral between exchanges;
  - co-location or the direct-access host;
  - thousands of taker trades a day (costs about 10 bps per Kraken round trip on BTC and about 20-33 bps per two-leg round trip).

=====================================================================================================
## 9. OPEN QUESTIONS FOR THE USER (the recommended default is taken unless he says otherwise)
=====================================================================================================

| # | Question | Recommended default |
|---|---|---|
| Q-KR1 | Which Kraken contracts to trade? | Crypto PF_ perpetuals only (163 today, of which 13 pass his liquidity floor). The xStocks, equities, commodities, pre-IPO, FX, index, stablecoin and RWA perpetuals are watched and recorded, never traded. The inverse PI_ and FI_ contracts (delisted on October 30) and the dated FF_ contracts are never used |
| Q-KR2 | Collateral in the Kraken derivatives wallet | USDT, like the other exchanges (0 % conversion fee; the haircut is read live as collateral/value: 0.5 % is Kraken's published USDT haircut for the derivatives multi-collateral wallet (DOC support 4843323030164), about 1 USD of margin on 200; the 2 % of the Unified Wallet FAQ applies only under the Unified Wallet, which is refused; D6 records the live value, U-KR-8). Option: USD, which he converts himself once (no haircut and no USDT exposure on that account). Never other coins, USDC included |
| Q-KR3 | PnL currency | USD on every market it trades. Kraken sets the PnL currency per market only (no account-wide write exists, KC6), so the program writes USD for a market before its first trade there, while that market is flat, when its effective currency is not USD; markets it does not trade are never written, and a non-USD account-wide value is only a note |
| Q-KR4 | Routing tie order | Binance > Bybit > OKX > Kraken |
| Q-KR5 | A separate Kraken SPOT read key only to read the fee tier | No. Fees are learned from fills; the first drill fill proves the rate |
| Q-KR6 | Kraken demo keys or a sub-account | No and no. The demo no longer exists (K2) |
| Q-KR7 | Two-leg risk: count each leg in full (no hedge credit), or as one pair risk (about 5-15 times larger useful size) | Gross per leg until a two-leg strategy passes the Lab; then the bot may propose the change to him by e-mail (it touches the SAFE BOX ceiling guard) |
| Q-KR8 | The two-leg adverse-widening OUTER BOUND (his number; each two-leg strategy picks its own exit inside it after the Lab proves it, readme :171) | 5 % (class H, edited on his limits page, readme :170; it is a core bound enforced by the two-leg primitive, not a guard ceiling: each leg's loss stays bounded by its exchange-side stop and the guard's per-trade, daily and drawdown checks). Each two-leg lineage starts at 1 % and may move only inside 0.5-5 %. Note: at a 1 % exit the 2025-10-10 replay stops about half the cascade trades (mean −159..+120 bps instead of +368 held); the held winners first moved up to 10,800 bps against the position, past the leg stops, so no exit width restores the held result. No answer needed unless he wants a different bound |
| Q-KR9 | USDT/USD latches | Mixed USD/USDT two-legs stop at 1 %; new Kraken entries stop at 2 %; each clears by itself, one level at a time, after 60 min below half its threshold |
| Q-KR10 | DECIDED (readme :153 his line is 300 Mbit/s with no monthly cap; :169 record everything; :174 Kraken recorder streams and history archive). Recording runs now: all Kraken trades and liquidations, Kraken tickers every 60 s, other venues' funding every 5 min, and the four-venue top of book for 13 coins (about 20-60 GB a day of internet traffic, 0.3-0.5 GB a day of disk, kept under the 10 % reserve rule of readme :169, no age prune) | Yes, 13 coins (no question) |
| Q-KR11 | DECIDED (readme :174 "history archive with automatic updates"). The Kraken history archive (about 8-11 GB, about 3 days to fetch, then about 6-12 min a day), for personal research only, the same class of terms risk he accepted for Bybit | Yes (no question) |
| Q-KR12 | If the Kraken key form offers no IP restriction, or the bound key fails on futures.kraken.com | He asks Kraken support (or an account manager) for an IP-restricted key. Kraken stays NOT_CONNECTED until the key's list is exactly 84.8.101.215/32. There is no unbound option and no extra address beside it (SAFE BOX si 4.5 ATK-10, on every venue): a yes to an unbound key would be a SAFE BOX change, not a Kraken setting. With Q-KR16's default the launch waits for Kraken; he may choose Q-KR16's alternative (launch the three). Ready text to copy: "Hello, I need a Kraken Derivatives (Futures) API key restricted to one IPv4 address, 84.8.101.215, with General API: Full Access and Withdrawal API: No Access. The Create API key form under Settings > Connections & API > Futures trading API does not show an IP address restriction on my account. Could you enable it, or tell me how to set allowedCidrBlocks for my key? Thank you." |
| Q-KR13 | Kraken coins below his 5 M USD floor as carry legs (for example BAT, the largest funding gap) | No. The liquidity limits stay unchanged |
| Q-KR14 | If his account is on Kraken's 0.25 % "consumer" fee schedule | Kraken stays blocked and he is asked to trade through Kraken Pro's futures schedule (0.02 / 0.05 %) |
| Q-KR15 | DECIDED (readme :163 one announcements reader for every exchange; :174). Kraken's own notices | Instrument-list changes always (keyless); Kraken's maintenance notifications after the key is connected; before connect, maintenance shows only as VENUE_DOWN (KC27) |
| Q-KR16 | If only Kraken is late at GO LIVE time | Wait for all four (his decision to launch together). Alternative he may choose: launch three, and Kraken joins by itself when its checks pass. Shown to him in Arabic (section 1 item 11 (هـ)), with the added delay (section 1 item 1) |
| Q-KR17 | Pause new entries on all four venues while USDT/USD is off by 3 % or more? | No. Each exchange stops alone (P4 AMENDMENT 7, readme :168), and a pause would not protect the USDT balance: the loss of USDT value happens whether the bot trades or not. The 2 % e-mail tells him to act (convert or withdraw, or choose USD collateral on Kraken, Q-KR2) |
| Q-KR18 | Kraken's own venue-layer latches (daily loss and drawdown) are measured in USD, Kraken's unit, so a USDT fall alone is a Kraken venue loss: at the start steps about a 10 % intraday fall trips Kraken's daily latch and about 15 % its drawdown latch (FLATTEN of Kraken only, a 24 h rest, Kraken's ladders reset). Keep USD, or measure them on Kraken's USDT quantity (the component conversion of 4.4)? | Keep USD (Kraken's unit, the P4 R7 rule): the other venues and the 40 % total stop are untouched (4.4 component conversion), protection stays on, and the 2 % e-mail tells him first. Shown to him as section 1 item 11 (ط) |
| Q-KR19 | The 1,000 USD ladder threshold (readme :164) flips the size between the full balance and the 10 % step when equity crosses 1,000; Kraken's USD equity crosses it on USDT/USD and haircut moves alone (1,010 USDT is 1,003.58 USD at p 0.99864 and 999.93 at p 0.9950), and every venue crosses it on a small gain or loss | A band on every venue: the ladder starts at 1,000 and the full balance returns only below 950 (handed to the P4 owners in [B]; not decided in this plan). Shown to him as section 1 item 11 (ي) |

=====================================================================================================
## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
=====================================================================================================

| # | Item | Settled by |
|---|---|---|
| U-KR-1 | The Futures key form has an IP-restriction field (three vendor guides show it for Kraken Pro's Futures key: help.haasonline.com kraken-futures, docs.insilicoterminal.com's Kraken key guide and the bitsgap helpdesk Kraken Pro guide; Kraken's own article 360022839451 does not), and a key bound to 84.8.101.215 works on futures.kraken.com behind Cloudflare | his check-key creation (LA-KR8: no IP field means no key and Q-KR12); RC-KR1: allowedCidrBlocks exactly {84.8.101.215/32} and the legacy allowedCidrBlock null or the same in v3/check (change 3), plus a 200 from a line whose https://futures.kraken.com/cdn-cgi/trace ip equals 84.8.101.215 (change 7) |
| U-KR-2 | The signed path form (full or short) for /api/auth/v1 and for /api/history/v3, one per service (DOC: history and auth are separate services, each with its own spec) | RC-KR1 change 4 prints the form that worked for each service; the safe-box constants KRAKEN_AUTH_PATH_FORM and KRAKEN_HISTORY_PATH_FORM |
| U-KR-3 | POST parameters as a form body or as a query, and postData for each | DR-9-V D1 (the first signed write); FakeKraken accepts both behind POST_BODY_FORM |
| U-KR-4 | The key-check field "transfer" equals the UI's "Withdrawal API" | RC-KR1 output against what he set. The rule is conservative either way |
| U-KR-5 | Kraken accepts our 32-character dash-free cliOrdId (the WS docs say UUID) | DR-9-V D1 (clientOrderIdInvalid otherwise) |
| U-KR-6 | His real fee schedule (0.02 / 0.05 % or the 0.25 % consumer schedule) | DR-9-V D6 |
| U-KR-7 | His platform (payward_digital_solutions expected) and its margin schedule. No documented read names the account's platform (DOC get-wallets, check-v3-api-key, get-instruments; the get-trading-instruments schema is unverified) | RC-KR1 change 8 (the trading/instruments key names) if a field exists; else KR24 D2, the maxLeverage 11 probe (a refusal, a read-back other than 11 or fixedLeverageTooHigh on the ioc means a stricter schedule). UNVERIFIED blocks the licence, never connect; H5-07 cross-checks the liquidation line after the first fill |
| U-KR-8 | No key expiry or inactivity deletion; the USDT haircut (0.5 % published for the derivatives multi-collateral wallet, DOC support 4843323030164; 2 % only under the refused Unified Wallet; the code reads it live) and the conversion spread | FakeKraken switch KEY_EXPIRES; the connect read and D6 |
| U-KR-9 | Triggers appear in /openorders and in history/triggers; a reduce-only stp rests while flat; whether cancelallorders cancels triggers (irrelevant: never wired) | DR-9-V D1 and D3 |
| U-KR-10 | Exact private feed names and snapshot shapes (open_positions or open_position) | the A7 shape fingerprint at connect; FakeKraken |
| U-KR-11 | Rate-limit scope: per key, per account or per IP (the spec text says "the calling IP address") | the campaign logs after launch; the governor assumes per IP |
| U-KR-12 | Cloudflare limits on the public charts, analytics and history endpoints (Kraken documents none; its spot guide suggests 1 s per call) | RC-KR2's first fetch at 1 req/s, raised to 2 after a clean 24 h; if any refusal is recorded, VENUES_KRAKEN_RPS stays 1 for every later run, and the lead records the refused path (to learn whether Kraken's Cloudflare rule covers /derivatives/api/v3 or only /api/charts and analytics) |
| U-KR-13 | Router RTT and clock offset to Kraken, through the relay and on the home line (laptop: 95-105 ms); no router container leaves on the home line before the SI9 kit | LA-KR3 (trader-vps egress, which is the relay today, and the laptop for the home line; each number names its egress); after the SI9 kit LA-KR3 re-runs the 6 GETs from trader-vps on the home line; DR-9-V D8 for the order RTT through sbox's relay |
| U-KR-14 | The funding history start (2025-10-15T08:00Z): a fixed cutover or a daily rolling window (K3 shows it does not roll hourly) | LA-KR3 re-reads it the next day |
| U-KR-15 | SETTLED 2026-10-16: the official page is https://support.kraken.com/hc/en-us/articles/360022839451 (updated 2026-10-07). It leaves out the IP step, so it is never shown alone (KR3) | settled |
| U-KR-16 | The liquidation fee details for Multi-M (full: 50 % of the minimum MM; partial: price distance) | KR18 profile; the first liquidation sample, if any |
| U-KR-17 | The complete set of live trade types on the WS feed (both partial-liquidation spellings already seen) | RC-KR3's first-day log |
| U-KR-18 | The location of Kraken's matching engine (London, Equinix, per the colocation guide) and the Cloudflare path | honesty only; not needed by the design |
| U-KR-19 | The legal reading of Kraken's terms (§8 own benefit, §9 no bots) for the archive | his accepted risk class (Bybit precedent); the lead re-reads the terms at RC-KR2 |
| U-KR-20 | Saudi residence: whether Kraken Pro shows a non-EEA client a questionnaire | his verification in the app |
| U-KR-21 | A maker-protection hold on our taker orders (74 thin crypto markets; none of the 13 tradable today), and whether a non-post-only order cancelled during its hold can still fill at its release time (press reports of the 2026 rollout) | FakeKraken MAKER_PROTECTION_MS and CANCEL_DURING_HOLD_FILLS (default ON); 4.6 reconciles such a cancel before its slot is free; KR11 re-arms the rules when a traded symbol gains makerProtectionMillis; measured if a held coin ever passes the floor |
| U-KR-22 | SETTLED: no compression on any venue (readme :153 traffic is not a constraint; P10 AMENDMENT 1 deflate costs 40-70 % CPU per message) | RC-KR4's first-day log shows no extension negotiated |
| U-KR-23 | The seconds-scale behaviour of cross-venue gaps and lead-lag (only minute-scale was measured; the 1-hour REST snapshot test cannot measure gap lifetimes, its quotes were up to 40 s apart) | 60 days of RC-KR4 data (SL-C10 A, SL-C7 Kraken arm, SL-C12); a gap counts only while both venues' exchange_ts lie within 250 ms of each other and both books are fresher than 250 ms; every gap report prints the pairing-skew distribution |
| U-KR-24 | The cascade edge (two events at 1-minute resolution, without crash spreads or outages; the quoted +368 bps replay has no widening exit, no leg stop and a median hedge) | the BT-13 cross-venue replays run exactly as arm B, then forward evidence (SL-C10 B) |
| U-KR-25 | Kraken's edit-order doc requires limitPrice when editing an stp (it becomes the worst fill price); placing a no-limit stp is allowed | Nothing to settle: editing a market stp is never relied on; stops move by replace (4.6); FakeKraken EDIT_STP_NEEDS_LIMIT default ON |
| U-KR-26 | The real secret length (both DOC examples imply 88 characters with no padding, 66 bytes; Kraken never states it) | RC-KR1 prints only the decoded length, as SECRET-ADJACENT output run on its own (memory note "Isolate secret output"); if a real key falls outside 60..96 bytes the band is changed (class C, never AI-writable) |
| U-KR-27 | The Unified Wallet mode: (a) where unified_balances sits in the balances feed (top level or inside flex_futures; the DOC names the boolean but does not place it) and whether it is present on a separate-wallet account; (b) what REST /accounts flex reports on a unified account; (c) whether spot-margin positions show in the flex values (DOC introduction-unified-wallet 2026-10-07, understanding-wallets-kraken-pro, futures-websocket/balances) | RC-KR1 change 6 (one WS balances read with the check key); A5 at his first connect, reading both places; the KR8 switch UNIFIED_BALANCES × location; a SPOT-SIDE account-log row on the flex wallet is a second signal ([J]) |
| U-KR-28 | A triggered stp or take_profit without limitPrice executes as the 1 %-protected IOC market order and cancels the remainder | FakeKraken STOP_TRIGGER_MKT_IOC_1PCT default ON; core and B1 treat a trigger seen with the position still open as PROTECT_MISSING at once; observed only if a stop ever triggers in a fast move |
| U-KR-29 | Which account-log info value and margin_account a Kraken Pro Spot-to-Derivatives transfer writes (default from Kraken support 360057072571: "cross-exchange transfer" on the flex wallet; "transfer" is the holding-wallet path) | RC-KR1 change 4 after his transfer (info and margin_account only); the KR14 FakeKraken default follows that output |
| U-KR-30 | Whether two reduce-only stps can coexist on one Kraken position, and the status Kraken returns if not (Kraken documents no uniqueness error; U8 pins Binance codes only) | KR24 D4 (D1 and D3 place one stp only); until then RS-KR's cancel-first branch is OFF; a refusal of the second stp FAILs the drill to NEEDS_YOU; FakeKraken TWO_STOPS_COEXIST |
| U-KR-31 | Whether any container reaches futures.kraken.com over IPv6 (Kraken key restrictions accept IPv6 ranges; futures.kraken.com is behind Cloudflare), which would present another source than 84.8.101.215 | LA-KR2's IPv6 before-check and, if needed, its reject row; LA-KR3's keyless trace GET; RC-KR1 change 7 (an IPv6 answer is NOT READY); sbox signs over IPv4 only ([J] Host) |
| U-KR-32 | Whether nvme1 carries ext4 root-reserved blocks (the interim reserve guard uses f_bavail, which already excludes them) | LA-KR7: `tune2fs -l`, recorded with the df reading |

=====================================================================================================
## DESIGN HARDENING LOG
=====================================================================================================

Reviser, 2026-10-16. Inputs: the confirmed findings of the five hardening lenses (kraken-facts, money-math, consistency, router-scripts, honesty-intent), each checked by an independent refuter, and the minor findings. Where the refuter gave a better fix, that fix was applied. Every recorded user decision is kept. No new user decision is taken here: Q-KR8 is re-worded with a new recommended default and Q-KR17 is added, both with defaults. Reviser scratch: .cache/kr-design/harden/reviser/ (g7_table.py recomputes the G7 golden table at f_v 0.0010; the BNB spread row is a re-read of quant-xarb snaps.jsonl).

Severity column: finder's severity → refuter's verdict.

### Confirmed findings (critical and major as filed)

| Id | Severity | Outcome | What changed, or why not |
|---|---|---|---|
| KR-EF-01 | major → major | APPLIED (better fix) | Stops move by replace, never edit (4.6, KR16, D4, [C] 5.2/E8); the replacement uses the P5 role stp (the better fix's role rpl is an entry role in the P5 grammar). KR-W2 refuses any edit of an stp or take_profit; the G14 misquote is replaced by G14 as written (KR-W3); KR-W1 refuses limitPrice and limitPriceOffset* on stp; the editorder clause left RISK_REDUCING. FakeKraken EDIT_STP_NEEDS_LIMIT (default on) and TWO_STOPS_REFUSED, FK-11, KB-12, KB-13, K16-9..K16-11, K24-6, C-KR-14, HX-KR2, U-KR-25. No editorder probe in D4 (KR-W2 and G14 refuse it). |
| KR-EF-02 | major → minor | APPLIED (better fix) | KC22 evidence corrected (the cited file is the SPOT guide; the futures field is allowedCidrBlocks, the Kraken Pro dialog comes from a vendor guide). Exact key path in section 1 item 10 and LA-KR8, with "no IP field means no key, tell the lead". U-KR-15 settled; the official page is never shown alone (KR3). judge_kraken, G2, RC-KR1, KB-11 and K3-7 read the legacy allowedCidrBlock too. Q-KR12, Q-KR16 and KC32 unchanged (they already cover the no-field branch). |
| KR-EF-03 | major → major | APPLIED (better fix) | Intake no longer pins 64 bytes: strict base64, 60..96 decoded bytes, no inner whitespace, swapped-fields line (4.7, KR19). Canaries in the DOC shape (law 9, FN15). KR19 intake tests with the public DOC values, K19-6, K19-7, U-KR-26. |
| KR-EF-04 | major → major | APPLIED (better fix) | Unified Wallet: KC8, 4.4, KR1 unified_wallet (None needs his one-time recorded confirmation, True latches), K1-10, A5, KR17 and K17-5, the guard rule in [J] and KB-27, KR8 switch, HX-KR1 case, KR19 Arabic line, LA-KR8 and section 1 step, RC-KR1 line, Q-KR2 haircut text, U-KR-27. The interest claim was not added (no interest below 30,000 USD). |
| KR-EF-05 | major → major | APPLIED (better fix) | The single-shot 2-tick ticker check is replaced by a time-windowed, confirm-then-two-in-a-row top check (the MD-33 rule), log-only until a 99 % match run (KR9, 4.8, KR5). Keys topcheck_*, tests, K9-6..K9-8. The finder's per-symbol /orderbook replay and top-5 trigger were dropped as the refuter advised. |
| QR-01 | critical → major | APPLIED (better fix, adjusted) | G7 for KRAKEN uses the per-symbol tier m + f_v, the read maxLeverage, the venue max with the volatility multiplier, and race-prone (never categorical) refusals on a stale or missing table ([J]). A hand-off note changes G7 for every venue in the SAFE BOX plan and mirrors guard_mmr into P4 AMENDMENT 8 ([J] notes, [B]). KR15 view/market/rules, golden table, property test, KB-14, KB-15. Adjustments: f_v(KRAKEN) is 0.0010 (KRC-14), so the golden table was recomputed (scratch g7_table.py: 0 cells violate 3d); the stale-table fallback m is 0.051 (the largest first-tier MM among the 163 admitted crypto PF_ is 0.05; the refuter's PF_OPENAIXUSD 0.10 is a Pre-IPO contract, not admitted). |
| QR-02 | major → major | APPLIED (better fix) | CONTINUOUS_HOURLY loss-per-unit horizon venue.kraken.funding_risk_h 24 (4.5, KR1, [B] R4, K1-11); the reserve is one rule (4.4, [B] R9); PM-6 on CONTINUOUS_HOURLY is cumulative with a golden (4.5, [E]); the P4 owners get a note on Binance 4 h symbols. No funding term was added to the guard's W or A_v (marginEquity already carries unrealised funding; W has no funding term on any venue). Superseded in round 2: the SAFE BOX now has F_next (G6F, A_v, B3), and [J] defines it for Kraken (KR-QR2-10). |
| QR-03 | major → minor | APPLIED (better fix) | KC7's false sentence corrected; the EXTREME e-mail is sent whether Kraken trades or not and lists the USDT balances (4.4, [B], section 1 item 3); C-KR-04b; MVP-9 note; Q-KR17 added with default No. The finder's USDT_COLLAPSE all-venue latch, NTC code, USD-measured total-loss stop and C-KR-14 were NOT added: they would break P4 AMENDMENT 7 (readme :168) and save no USD value. |
| QR-04 | major → minor | APPLIED (better fix) | The coupled exit also checks the raw own-quote ratio (KC12 ii); an open mixed pair closes on TWO_LEG_BLOCKED or EXTREME (not UNKNOWN) for every lineage (4.4, 4.11 SL-C10 and SL-C11, KR13, [A], [B]); KR13 depeg golden replaced; K13-5, K13-6. The finder's re-gating fix (c) was dropped as redundant (MV15 both-or-neither), kept as one clarifying line. |
| QR-05 | major → major | APPLIED (better fix) | Kraken flow classification runs on per-currency quantity; revaluation is PnL at once; the guard reads account-log itself; unexpected collateral blocks Kraken RI ([J], KR15 tests, KB-18, KB-19). E_kr stays Kraken's own collateralValue. |
| KRC-01 | critical → critical | APPLIED (better fix) | The guard reads leveragepreferences (margin view), the instruments list and status (market view); G4 needs a maxLeverage in its own view (GUARD.ISOLATED_ONLY); G7 uses the read L; A_v with no stop uses notional/maxLeverage; G3 freshness ([J], KR15, KR14, HX-KR2, section 8). KR15 is resized from M to L for this and the other guard rows (counted in section 8). The finder's extra WS ticker was dropped (SI6 already gives the guard the Kraken ticker). |
| KRC-02 | major → minor | APPLIED (better fix) | Kraken texts renumbered after the SAFE BOX ones: Brain AMENDMENT 7, P10 AMENDMENT 4, P12 AMENDMENT 3, P17 AMENDMENT 4, LX AMENDMENT 7; [J] is "6.D KRAKEN ROWS"; law 1, 4.11 and [A] references; LA-KR4 placeholders so it never waits for L-1; notes for the SAFE BOX reviser in [J]. |
| KRC-03 | major → major | APPLIED (better fix, with QR-14) | sbox Kraken clock from serverTime of its keyless PF_USDTUSD read and signed responses, bootstrap rule, safe-box constants (not core's clock_alarm_ms) ([J] Clock, KC23, KR15, KB-20, KB-21); A1b clock-in-step check and Arabic line (4.7, KR19); "corrected now" in 4.7; SI5 note. With QR-14, an unknown Kraken offset refuses RISK_INCREASING only. |
| KRC-04 | major → minor | APPLIED (better fix) | KC20 corrected; KR7 tests a recording WriteRequest port double and no longer needs SI4; KRAKEN_AUTH_PATH_FORM moved to the safe box; the signer and encoding tests and K7-1..3 moved to KR15 as KB-22..24; K7-1..3 replaced; MV9/MV10 lead note in [A]. The finder's KR15a split was not applied (it would delay the Kraken hub by a phase and break venue sameness). |
| KRC-05 | major → major | APPLIED (better fix) | Kraken flows and R_kr use the EQUITY factor in the NavLedger, flows measured as the change in collateralValue (4.4, KR12, [B], FxRole REFERENCE and FLOW in KR1); MVP-6 extended, the activation golden, K12-7..K12-9. In the guard, R_kr uses the LOSS factor so T never exceeds par ([J], KB-25). |
| KRC-06 | major → minor | APPLIED (better fix, partly) | Trips and FLATTEN judged at p_last, never on the stale worst case alone; entries blocked and an URGENT e-mail meanwhile (4.4, KR12 MVP-10 and golden, K12-10, [B], [J], KR15, KB-26). Its "R takes the LOSS factor" part is applied in the guard only: in the core NavLedger KRC-05's EQUITY factor wins, because a LOSS-factor R breaks MVP-6 flow neutrality. |
| KRC-07 | major → major | APPLIED (merged with PLAT-07) | No age prune anywhere; the storage governor of readme :169 (4.8, KR9, KR10, RC-KR4, Q-KR10, section 8, 4.11 walk-forward note, 5.3); xv drop rank LAST; the interim reserve guard; hand-off bullets in [A], [E], [F], [G], [H]; code changes for xv_tops.py and its tests listed in RC-KR4. |
| KRC-08 | major → minor | APPLIED (better fix) | The data-cap question and the 6-coin branch removed (section 1, RC-KR4, Q-KR10 now DECIDED); traffic estimate corrected to 20-60 GB a day. Q-KR11 also marked decided (readme :174). |
| KRC-09 | major → major | APPLIED (better fix) | Agent time rewritten at the ROADMAP pace: about 21-32 h on the main tree, about 2-4 calendar days of delay, told to him in section 1 item 1; KR8 and KR14 now new files only and moved to the parallel lane; Q-KR16 and Q-KR14 shown to him in Arabic ((هـ), (و)). The finder's "one to two days" line was replaced by the refuter's ROADMAP-method numbers. |
| KRC-10 | major → major | APPLIED (better fix) | KR25 on the main tree after BR-B8 and KR10, before BR-VB2 (#100), gate (a) and (b); law 2 and 4.2 corrected; Brain AMENDMENT 7 labels each bullet B8, B10 or KR25, so there is one charter bump. |
| PLAT-02 | major → major | APPLIED (better fix, with one adjustment) | trader-vps's egress is the relay today (the whole-container rule), stated in 4.3, [A], [I], LA-KR2, LA-KR3, KC22, U-KR-1, U-KR-13; no Kraken-only route; the home-line half of LA-KR3 runs on the laptop; RC-KR1 validity; U22/SI9 note. The shared-IP entry hold (4.8, KR6, KR9, [J]) is triggered only by core's own keyless refusals and sbox's own signed refusals; the recorder-written cf_block file was dropped because PLAT-03's refuter showed a file from the tape uid that core obeys is an unwanted control channel. The finder's fixes (2) remove-the-rule and (5) slow-first-fetch were dropped as the refuter advised. |
| PLAT-03 | major → minor | APPLIED (better fix) | The SettlementQuote has two sources (the always-on WS ticker of PF_USDTUSD and the REST poll), so a REST refusal no longer stales p (KC9, 4.8, KR9, KR8, C-KR-02, K9-9); RC-KR2 strike text matches the deployed venues.py; U-KR-12 rps rule. No router-wide cooldown file. |
| PLAT-01 | major → minor | APPLIED (better fix) | Binance bookTicker on /public/stream only, with the wrong-route fake test and the static pairing check (RC-KR4); four-venue non-zero first-day check (LA-KR7). |
| PLAT-04 | major → major | APPLIED (better fix) | LA-KR6 and LA-KR7 stop the running loop, fetch and recorder by their lock files and require the started lines; funding_1h first; pids written into the venues lock files; SYNC_BUDGET_S 20 h (RC-KR2). The separate Kraken lock and the bootstrap subcommand were dropped. |
| PLAT-05 | major → major | APPLIED (better fix) | One xv_tops process per venue, compression=None everywhere, lag rows flagged (never dropped), a heap-based Kraken book, corrected CPU estimate, acceptance on the router not in gate (b) (RC-KR4, LA-KR7, KC16, section 8); U-KR-22 settled. |
| PLAT-06 | major → minor | APPLIED (better fix) | The RC-KR4 row text now matches the built recorder: trailing-edge conflation, start/reconnect/seq gap rows, and the Lab reading rule. No alive or state rows (they duplicate the gap rows). |
| PLAT-07 | major → major | APPLIED (merged with KRC-07) | As KRC-07, plus the 1 s summary job, the read-back rule before any drop, and the learning plan's governor-building task ([G]). |
| ADV-1 | major → major | APPLIED (better fix) | The "98 % gone in 20-40 s" figure is withdrawn with the pacer explanation and the corrected counts (4.10, 4.11 prior, [F], section 1 item 7); the gap-pairing skew rule added to SL-C10 kill A and U-KR-23. |
| ADV-2 | major → minor | APPLIED (better fix) | The cascade replay is described honestly with arm B's exits (4.10 item 3, 4.11 prior, [F], U-KR-24, Q-KR8 note, section 1 item 7); BT-13 replays run arm B exactly (KR22, [F]). The finder's "positive only when held through 1,000+ bps" wording was not used (refuted: 43 % of the held profit, not all). |
| ADV-3 | major → major | APPLIED (better fix) | two_leg.max_adverse_widening becomes a class H outer bound (proposed 5 %); each lineage's exit W is a ParamSpec inside it, default 1 %, moved only by learning L4 (KC12, 4.11, [A], law 5 exception, KR13, [F], [G], 5.3). Arm B pre-registers W in {1, 3, 5} %. Q-KR8 keeps an open-question row with the new recommended default; his number is the outer bound. The finder's class W working-limit form was not used (a lineage that fails at 1 % could never earn a wider step). Note recorded that arm B's leg stops alone cut 58 of 95 replay trades. |
| ADV-4 | major → major | APPLIED (better fix) | The early check uses a READ-ONLY check key that he deletes; the Full Access key is created only at connect time and pasted straight into the safe-box page; no "Keep the key" (section 1 item 10, LA-KR8 split into now / at connect, RC-KR1 change 3 on both copies with tests, 4.7 nonce note, KR23 wizard). |
| ADV-5 | major → minor | APPLIED (better fix) | Section 1 item 10 is now the same list as LA-KR8 (spot deposit with the same network and a small test, keep only USDT or USD, Kraken Pro not the Perps section, no Unified Wallet). Router rows and the `ctl market` run are sent when their task lands, not listed now. |

### Minor findings

| Id | Outcome | What changed, or why not |
|---|---|---|
| KR-EF-06 | APPLIED | Maker protection is account-wide for settings writes; trigger-held orders; self-trade override; processBefore ≥ makerProtectionMillis + 100 ms; iocWouldNotExecute on an edit is a state conflict (4.6, G15, KR-W4, KR18, KR14, [C], KB-30, FK-12, C-KR-12). |
| KR-EF-07 | APPLIED | fills without lastFillTime (2, not 25); account-log count ≤ 25; history governor cap and WS fallback (4.6, [C], G13, KR14, KR16, section 8). |
| KR-EF-08 | APPLIED (partly) | KC17 justification corrected; 1 req/s for the first 24 h, then 2 if clean; bulk fetch never while TRADING (KC17, RC-KR2, section 8). The "archive pauses while kraken.live exists" part (KRC-24) is not adopted: it adds a core-to-tape control file, and the bulk fetch ends before launch. |
| KR-EF-09 | APPLIED | Funding cap per instrument (maxRelativeFundingRate, minRelativeFundingRate) in 4.5, KR6, KR1, [B]; K6-11. |
| KR-EF-10 | APPLIED | Margin tiers from marginSchedules[platform].retail when present; platform mismatch refused at connect (4.4, KR6, KR7, 4.7 A4, [B], [J] market view); K6-12. |
| KR-EF-11 | APPLIED | Emergency close and B2 stay 18 % from mark (collar margin 0.02), re-price once on outsidePriceCollar (4.6, KR16, [C], [J], KR1 key, KR14 case). |
| KR-EF-12 | APPLIED | available = marginEquity − initialMarginWithOrders (KC8, 4.4, [B], KR7 fields, K7-6, 5.3). |
| KR-EF-13 | APPLIED (option b) | The keyless futures maintenance advisory lives on api.kraken.com, which law 4 forbids; it is forgone, and maintenance before connect shows as VENUE_DOWN (KC27, KR11, Q-KR15). No host added. |
| KR-EF-14 | APPLIED | Trailing stops 50 per account (bot keeps 30); lowercase-x non-crypto bases fail per row; signed reads GET only (DELETE is a write); "unknown" enum fallback mapped to INDETERMINATE (4.1, 4.6, KR6 K6-13, KR14, KR16, [J]). |
| KR-EF-15 | APPLIED | RC-KR1 reads accounts first, tries three v3/check forms, separates a signing-form problem from a key problem, reads both CIDR fields (RC-KR1 change 4). |
| KR-EF-16 | APPLIED | Fee measured from the history execution's percentageFee, fee_paid sign-tested, maker-rebate fixture (KC26, D6, KR17, KR14, [C]). |
| QR-06 | APPLIED | KR12 basis goldens corrected (p 0.995 from OK is OK; within the hold after a block it stays blocked). |
| QR-07 | APPLIED (partly) | FxRole REFERENCE and FLOW added and defined. Its LOSS-factor-once rule for flows was rejected: it breaks MVP-6 flow neutrality (KRC-05, major, wins). |
| QR-08 | APPLIED | A stale quote uses the worse of the worst case within b and the factor at p_last (4.4, KR1 golden, K1-13, [B], [J]). |
| QR-09 | APPLIED | f_v(KRAKEN) 0.0010 in the guard; core's fee cap and basis key may not exceed the guard's CeilingView values; the guard has its own FX latch ([J], KR1, [B], KR15 test). |
| QR-10 | APPLIED | The single-venue Kraken round-trip line now equals 10 + the table's Kraken spread; BNB row added from a re-read of snaps.jsonl (Kraken 0.69, Binance 0.14, Bybit 0.14, OKX 1.37 bps); L8 seeds from the table (4.5, KR22). |
| QR-11 | APPLIED (partly) | Kraken never holds USDC (KR1 single_asset_ok USD or USDT only, K1-12, [B], Q-KR2, the guard rule), so no Kraken USDC quote is needed. Converting Binance USDC pools through PF_USDCUSD is handed to the P4 owners as a note in [B], not decided here: it changes the three USDT venues' aggregation, beyond this plan and not cheap. |
| QR-12 | APPLIED (partly) | U-KR-28, FakeKraken STOP_TRIGGER_MKT_IOC_1PCT default on, and a trigger seen with the position still open is PROTECT_MISSING at once in core and B1 (4.6, KR16, [C], [J]). Raising the guard's a to 0.01 was rejected: it would make the guard refuse correctly sized core entries (the categorical G6 problem QR-01's refuter described). |
| QR-13 | REJECTED | A leverage decrease on an open position would need a new guard write row, and the drill cannot probe it (KR-W4 refuses writes on a held symbol; the same reason KR-EF-01's refuter rejected an editorder probe). KR-W4 stays flat-only, matching his Q6 "modes once while flat"; PF1's remedy stays a reduce-only partial close. |
| QR-14 | APPLIED (merged into KRC-03) | An unknown Kraken offset refuses RISK_INCREASING only; reducing requests and B1/B2 are signed with the host clock ([J] Clock and the note for the SAFE BOX fail-closed row). |
| KRC-11 | APPLIED | Kraken START buttons open the safe-box page; STOP acts at once and tells sbox (KR23, K23-5, [A], [H], section 1 item 8). |
| KRC-12 | APPLIED | Consent modules (permissions, venues, live) in KR15; every task that edits src/trader_safebox runs tests/safebox (5.2, KR19, KR23). |
| KRC-13 | APPLIED | No unsubscribe frame on the private WS; a feed is dropped by reopening the session ([J], KR15, KB-29). |
| KRC-14 | APPLIED | f_v(KRAKEN) = 0.0010, with a test that it covers fee_max_taker_bps ([J], KR15). |
| KRC-15 | APPLIED | Kraken permission freshness 1,800 s; one failed v3/check never blocks another venue ([J] G2, KR15, KB-28). |
| KRC-16 | APPLIED | venue.fixed_ip registered in KR1; the guard's fixed IP, nonce flush, basis b, f_v, collar margin and clock limits are safe-box constants in kraken.json ([J], 4.7, KR15). |
| KRC-17 | APPLIED | Every "SL-C7" naming the carry listed for renaming ([A] MV27, [E]). |
| KRC-18 | APPLIED | KR3 and KR5 run in the MV worktree whose files they edit, else main (6.0, headers). |
| KRC-19 | APPLIED | LA-KR4 inserts the MV slots, then the SI rows, then the KR rows, and re-totals the ROADMAP. |
| KRC-20 | APPLIED | INDETERMINATE is resolved by write.status first (KR16, [C], K16-12). |
| KRC-21 | APPLIED (in PLAT-15's form) | The brain block is a best-effort tls-host reject, not wildcard address-lists (shared Cloudflare addresses) (4.3, LA-KR2, [D], [I]). |
| KRC-22 | APPLIED (merged into QR-02) | PM-6 named and defined per funding model in [E] and 4.5. |
| KRC-23 | APPLIED (superseded by PLAT-02 (7)) | RC-KR1's validity is tied to trader-vps leaving through the relay, not to SI9. |
| KRC-24 | APPLIED (partly) | The archive's strike rule stops the archive, never the product, and the product budget notes the shared IP (RC-KR2, KR6). The kraken.live pause file was not adopted (see KR-EF-08). |
| KRC-25 | APPLIED | Q-KR11 and Q-KR15 marked decided (readme :174, :163); LA-KR6 cites readme :174. |
| PLAT-08 | APPLIED | The interim reserve guard for every writer (6.4 head); the 869 GB figure replaced by a df reading at LA-KR7 (section 8). |
| PLAT-09 | APPLIED | The kraken xv process subscribes the PF_USDTUSD ticker and writes its index at most once a second (RC-KR4). |
| PLAT-10 | APPLIED | record_stream generalised for the Kraken trade stream: folder, ready rule, trade_snapshot-aware gaps, on-socket subscribe diff, de-duplication by uid (RC-KR3). |
| PLAT-11 | APPLIED | funding_1h one call per symbol per run, cached and sliced; size lines corrected (RC-KR2, section 8). |
| PLAT-12 | APPLIED | RC-KR1 refuses to prompt without a terminal and turns GetPassWarning into an error; parse guard; its own 403/429 line (RC-KR1 change 5). |
| PLAT-13 | APPLIED | LA-KR1 capture trimmed to fit 300 KB and given a 6-minute protocol-ping keepalive test. |
| PLAT-14 | APPLIED (merged into KRC-08) | No data-cap branch; the Oracle 10 TB outbound note added to RC-KR4. |
| PLAT-15 | APPLIED | tls-host reject rows for the brain container, labelled best effort (LA-KR2, [D], [I]). |
| PLAT-16 | APPLIED | Other-venue funding snapshots aligned to UTC 300 s plus the four SL-C11 instants around each settlement (RC-KR3). |
| ADV-6 | APPLIED | Crash depths corrected in Arabic: XRP 49-51 %, DOGE about 62 %, Kraken 36 % and 32 %. |
| ADV-7 | APPLIED (merged into KRC-08) | The data-cap question removed. |
| ADV-8 | APPLIED | The 0.1 s figure is a public read from home; order RTT through the relay is unmeasured (section 1 item 5, 4.11). |
| ADV-9 | APPLIED | Section 1 item 7: two new strategies and one filter; the information benefit is not yet proven. |
| ADV-10 | APPLIED | The SL-C10 arm A prior in [F] corrected (mid-caps up to 45 bps for about a minute). |
| ADV-11 | APPLIED | Arm B leg size 6.7-25 USD by entry threshold (4.11). |
| ADV-12 | APPLIED | Section 1 item 11 (د): he asks Kraken support; the lead prepares the English text. |
| ADV-13 | APPLIED (merged into KRC-09) | The launch delay and the Q-KR16 and Q-KR14 defaults are now in section 1, with KRC-09's numbers (the finder's 6-8 h was too low). |

=====================================================================================================
## DESIGN HARDENING LOG (round 2, 2026-10-17)
=====================================================================================================

Round 2 ran three lenses (kraken-facts-2, money-math-2, consistency-2). Each critical and major finding was checked by an independent refuter; none was refuted. Input: .cache/kr-design/harden2/reviser-input.json (27 confirmed, 26 minor). Where the refuter gave a better fix, that fix was applied; the severity column is finder → refuter.

How this round was applied. The first round-2 reviser was cut off by a usage limit after editing sections 1 to 6.3 in place (its [J] scratch .cache/kr-design/harden2/reviser/j_new.md is byte-identical to [J] here); it recorded no result and no log. A completing reviser (scratch .cache/kr-design/harden2/reviser2/) diffed the text against f2d27e0 (the plan before round 2) and against the backup .cache/kr-design/harden2/PLAN.before-round2-completion.md, checked every id below against the text, and applied what was missing: section 6.4 (heading, interim reserve guard, built state, RC-KR1 changes 1-10, RC-KR2..4 lines), sections 7, 8, 9 (Q-KR2, Q-KR3, Q-KR8, Q-KR9, Q-KR12, new Q-KR18 and Q-KR19), 10 (U-KR-1, -2, -7, -8, -13, -21, -27, new U-KR-29..32), the header, a few stale citations and this log. "cut-off" below means the cut-off reviser applied it; "completion" means the completing reviser did.

Every recorded user decision is kept. No new user decision is taken: Q-KR18 and Q-KR19 are new open questions with recommended defaults (section 1 item 11 (ط) and (ي) already showed them to him); Q-KR12's default drops the unbound-key option, which was a default and never his answer, because the SAFE BOX rule ATK-10 (si 4.5) forbids it on every venue.

### Confirmed findings (critical and major)

| Id | Severity | Outcome | What changed, or why not |
|---|---|---|---|
| KR2-EF-01 | major → major | APPLIED (cut-off, better fix) | relativeFundingRatePrediction (WS relative_funding_rate_prediction) replaces the absolute field in 4.4 R9, 4.5 loss per unit, KR6 parse_market and [B] R4/R9; r_next defined in 4.5 PM-6 and [E] as the larger adverse of the just-published relative rate and the prediction, capped; the absolute fields are a logged cross-check only (4.5); a WS frame without the field means 0.0 (4.5, KR6); goldens PF_XBTUSD 1.91e-05 and PF_DOGEUSD 2.08e-05 (KR1, KR6); K1-15, K6-14; [E] PM-6 test |
| KR2-EF-02 | major → major | APPLIED (cut-off; completion for RC-KR1 and Q-KR12) | The exact-set IP rule (list == {84.8.101.215/32}, legacy null or the same; any other range, IPv6 block, unparsable entry or empty list FAIL) in 4.7, KR3 truth table, [J] G2, KC22; K3-8, KB-11, K19-5, KR15 G2 test (cut-off). Completion: RC-KR1 change 3 judge_ip and the four built tests inverted (the three named by the refuter plus test_the_legacy_single_field_is_read_when_the_list_is_missing), the NOTE removed, --selftest cases; Q-KR12 has no unbound option |
| KR2-EF-03 | major → major | APPLIED (cut-off; completion for RC-KR1 and U-KR-7) | 4.7 A4 and KR7: no documented read names the platform; UNVERIFIED blocks the licence, never connect; diagnostic only; KR24 D2 maxLeverage 11 probe with read-back and the ioc status, D3 stop ≤ 1.9 %, K24-7; [J] constant KRAKEN_PLATFORM; [C] H5-07 schedule-match block; KR14 PLATFORM_SCHEDULE; K7-7 (cut-off). Completion: RC-KR1 change 8 (trading/instruments key names, row count, payward-only diagnostic, no values); U-KR-7 row |
| KR2-EF-04 | major → major | APPLIED (cut-off; completion for section 8, RC-KR1 and U-KR-29) | [J] flow classes over the DOC info enum (FLOW, PNL, SPOT-SIDE, other), the guard never writes AccountModes; account-log sort=asc, from = last integer id + 1, count 25, paged (4.6, [J], [C] E3, KR16, KR15 view); KR14 fixtures per class and FK-15; KR15 goldens (e), (i), (j); KB-36 (cut-off). Completion: section 8 budget row "10 cadence reads plus catch-up pages"; RC-KR1 change 4 prints each account-log row's info and margin_account; U-KR-29 |
| KR2-EF-05 | major → major | APPLIED (cut-off, better fix) | [J] notes rewritten against the current si text, anchored by quoted text: E_v at 4.5, 4.6, 6.C and U10; f_v per venue at 4.5 W, SI1, 6.A; tiers at Data item 3; G7 basis and c_v; one G7 formula; the stale notes withdrawn. si round 2 applied them (si 12 "kr-design notes applied") |
| KR2-EF-06 | major → major | APPLIED (cut-off, better fix) | KR-W1 refuses mkt from core (a guard-role reduce-only mkt only while sbox holds no instruments table at all, the QR2-04 last resort); [J] notes for si B2, B3, G14 (6) and the SI6 test; 4.6 and KR16 move stops through gate.replace_stop; [C] 5.2; the switch names kept apart as the refuter said (FakeKraken's renamed TWO_STOPS_COEXIST under KRC2-06); KB-40, KB-45 |
| KR2-EF-07 | major → major | APPLIED (cut-off, better fix) | The Kraken exception written into the si fail-closed row note (signed reads, the WS challenge, RISK_REDUCING, replace_stop and B1-B4 signed at once; RISK_INCREASING and SETTING NOT_READY(CLOCK)); si G3 stays clock-free; SI5 tests and mutations; [J] Clock and G3 for KRAKEN; KC23; KR15 gate/clock.py and its test; KB-47, KB-48. Completion: HX-KR3 line restated |
| KR2-EF-08 | major → major | APPLIED (cut-off; completion for RC-KR1 and Q-KR3) | PnL currency per market only: KC6, KR-W5 (symbol required, per-symbol flat), KR19 mode_setup, 4.7 A4 note and Arabic line, law 7, 4.2 table, KR1 pnl_usd_symbols and K1-16, KR7 and K7-8, KR14 switch and FK-14, KR15 tests and KB-49, [A] C4, [B] R10, [C] U10/E8, K19-9 (cut-off). Completion: RC-KR1 change 1 PNL_NOTE and its two tests; Q-KR3 |
| KR-QR2-01 | critical → critical | APPLIED (cut-off, better fix) | [J] residual rule: matched rows by class (realized PnL, fees and funding are PnL, never flows), positive residual held back, negative residual a loss at once in headroom and an ESTIMATED term for latches until two log reads or 600 s, ρ at A when quantity^B = 0; KR15 goldens (a)-(h); KB-32..KB-35 |
| KR-QR2-02 | major → major | APPLIED (cut-off, better fix) | [J] G7 for KRAKEN gives Kraken's inputs to si's one bound (c_KRAKEN = F_V, USD-notional tier at Q × P × (1 + 1/L), venue max, VIEW_STALE at 1 h, BRACKET_CHANGED, no fallback m), instruments every 30 min; [B] G7 mirror; KR15 golden table (0 cells under 3d) and d 15 % refused; regression multiples kept with both fee bases; 4.11 and [F] s_leg capped at d_max, sizing 8.1-25 USD; KB-46. Completion: guard.leverage_bound also returns L_max (si 4.4, si round 2), in [J] and [B]; section 8 instruments cadence |
| KR-QR2-03 | major → major | APPLIED (cut-off, better fix) | [J] notes for E_v, f_v (5 places), SI5 and the fail-closed row; si G3 left clock-free; [B] fence and W mirror per venue; KR15 parity golden (W = 1.0135 r_eff·E at f 0.0006); KB-8b |
| KR-QR2-04 | major → major | APPLIED (cut-off; completion for section 7) | KR-W1 split: admitted-set and step checks for RISK_INCREASING only and race-prone; reduce-only orders have no listing or step test; market view retries, re-reads while suspended, persists the last good table for the backstops; B2 rounds to the tick toward the mark, mkt only with no table ever read; KR15 tests, KB-37, KB-38 (cut-off). Completion: the HX-KR2 suspension-lift case and the HX-KR3 instruments-read-failing case. The isExpired case was dropped (Kraken settles at delisting), as the refuter said |
| KR-QR2-05 | major → major | APPLIED (cut-off, better fix) | KR-W1 admits gps, gfl and gfd from sbox's own backstops; [J] B3 (hourly CONTINUOUS_HOURLY evaluation, gfd) and B4 (liquidation_threshold from sbox's own feed) rows; "B1-B4" in 4.12, KC23 and the clock rules; KR15 files and tests; KB-39, KB-41, KB-43 |
| KR-QR2-06 | major → major | APPLIED (cut-off, better fix) | The clear rule made explicit (one level at a time, clock restarts) in 4.4, KR1 and [B]; KR12 goldens 0.9951/0.9949, the mirror side 1.0049/1.0051, the 3,599 s boundary, the timer restart and EXTREME → TWO_LEG_BLOCKED → OK; K12-11, K12-12; KR1 points at the same list |
| KR-QR2-07 | major → major | APPLIED (cut-off, better fix (a)) | Component conversion: E_kr_agg = A + conv(E_kr − C_usdt), A = USDT quantity after the haircut with no p; R_kr_agg booked in the aggregate unit and never revalued (4.4, KC7, KR12, 4.2, [B] R7, [J] Over all venues); MVP-9 restated; depeg golden T 1.844 at p 0.95-1.02 (core and guard); activation golden 199.00; K12-13, KB-50; section 1 item 3 |
| KRC2-01 | major → major | APPLIED (cut-off, better fix) | As KR2-EF-01, plus the PF_PEPEUSD short golden (3.24e-05, not 1.3e-10), the FakeKraken fidelity row with both prediction fields (KR8) and the KR1 golden where only the prediction is adverse |
| KRC2-02 | major → major | APPLIED (cut-off, better fix) | [J] note: f_v per venue in 5 si places (KRAKEN 0.0010 from kraken.json); KR1 loader and start-up check (refused above CeilingView f_v × 10,000, own NEEDS_YOU line, never KC26's message); [B] same; KR15 CeilingView builder, test and KB-51. si round 2 applied it (ATK2-02) |
| KRC2-03 | major → major | APPLIED (cut-off; completion for the open-profit test) | [J] note for si 4.5, 4.6, 6.C, U10 and QR-22; KB-8b (cut-off). Completion: the KR15 E_v test with an open +40 USD (guard E_kr 198.73, HWM unchanged at break-even, no latch) |
| KRC2-04 | major → major | APPLIED (cut-off; completion for section 8) | As KR-QR2-02: one si formula with Kraken's inputs, INSTRUMENTS_MAX_AGE_S 3600, 30-min reads, no guard_mmr, [B] through guard.leverage_bound, the golden table, KB-46 (cut-off). Completion: the section 8 safe-box row (39 MB a day) |
| KRC2-05 | major → major | APPLIED (cut-off; completion for Q-KR12, U-KR-1 and RC-KR1) | As KR2-EF-02, plus section 1 (د) (no unbound option; the English request; launch three via (هـ)), KC22, A5 "with its date" (cut-off). Completion: Q-KR12 default and ready text; U-KR-1; RC-KR1 change 3 on both copies |
| KRC2-06 | major → major | APPLIED (cut-off; completion for U-KR-30) | ONE gate.replace_stop call (4.6, KR16, [C] 5.2, D4, C-KR-14); [J] row RS-KR (place, verify, cancel; timeout cancels nothing; cancel-first OFF until D4; fallback never mkt); FakeKraken switch renamed TWO_STOPS_COEXIST (default true); KR15 tests, KB-44, KB-45; K16-10, K24-6 (cut-off). Completion: U-KR-30 row; 4.6 states the si round-2 adopt-existing-stop fallback |
| KRC2-07 | major → major | APPLIED (cut-off; completion for RC-KR1 validity and U-KR-13) | The SI9 kit removes the 172.31.0.2 relay rule; trader-vps then leaves on the home line and only sbox uses 84.8.101.215 (4.3, 4.6 rate scope, [A], [I], LA-KR2, LA-KR3); the shared-IP entry hold deleted (4.8, KR6, KR9, C-KR-02, [J]); G18 for KRAKEN covers a Cloudflare 429/1015/403 on a signed call; [J] U22/SI9 note; LA-KR5 removes the tool and its manifest entry at SI9; section 1 item 2 (cut-off). Completion: RC-KR1 validity in 6.4; U-KR-13; the HX-KR3 G18 case. The PLAT-02 round-1 row stays as history |
| KRC2-08 | major → major (refuter: real but overstated) | APPLIED (completion, better fix) | 6.4 "Built state (2026-10-17)": RC-KR1 is live on the router and still judges the old way, its src is laptop-only; RC-KR2..4 were rebuilt offline on 2026-10-17 and are not in the manifest; the rule that no group enters the manifest before it meets 6.4 as it now reads. RC-KR1 change 3 adds --selftest judge_key and judge_ip cases and a new count; LA-KR8 and section 1 item 10 wait for it (cut-off). RC-KR4 line references corrected (:79, :82, :282-300, :298, :47, :953; tests :145, :993, :1012, :1030). The finding's per-entry auto_deploy flag was not used (it does not exist; his decision stands) |
| KRC2-09 | major → major | APPLIED (cut-off; completion for the 6.4 heading) | LA-KR5..7 through sync_state.py deploy: the Docker test wrapper, offline --selftest as `after`, restart helpers listed first in their group with rollback to .sync-prev, the manifest order, deploy --dry-run as the confirmation (cut-off). Completion: the 6.4 heading; --selftest written into RC-KR2, RC-KR3 and RC-KR4 |
| KRC2-10 | major → major | APPLIED (cut-off, better fix) | [J] Mail templates (KR_BASIS_EXTREME with fixed per-venue fields, KR_FX_UNKNOWN_BLOCK, VENUE_* with KRAKEN, GUARD_KR_UNEXPECTED_COLLATERAL); KR15 slot after SI7, templates.toml and MANIFEST rows, tests, KB-52; template ids named in KR9, KR11, KR12; KR20 C-KR-04/04b assert no MAIL.SCHEMA, FN12 completeness; KR23 and [H] FN12 restated; no mail for BLOCKED_FEES or the Unified Wallet line |
| KRC2-11 | major → major | APPLIED (cut-off, better fix) | gfd in KR-W1; B2 every attempt an ioc, never mkt; B3 at each hourly publication and margin-view refresh with F_next = max(0, side × r_last, side × r_pred); B4 from sbox's own open_positions feed; KR15 tests; KB-39..KB-43; the φ_s note for si (si round 2 applied it as QR2-01) |
| KRC2-13 | major → major | APPLIED (cut-off; completion for 6.4 and section 8) | [G] LE-SG as a real task with owners per folder, slot before SI21, the +60 GB URGENT line; [E], [F] and the [J] SI21 note put the product tape and CIJ writers under the interim guard; LA-KR4 inserts the LE-SG row (cut-off). Completion: the 6.4 head (every writer under /data on nvme1, the check in DayFiles, mirror.py, f_bavail and f_blocks, si 4.16's HOLD level cited by text, U-KR-32) and section 8 Disk total (0.8-1.3 years on 700 GB, 2-5 months after SI21) |

### Minor findings

| Id | Outcome | What changed, or why not |
|---|---|---|
| KR2-EF-09 | APPLIED (cut-off; completion for RC-KR1 and U-KR-27) | unified_balances read at the top level and inside flex_futures (A5, KR17, KR8 switch × location, [J], KR15) (cut-off). Completion: RC-KR1 change 6 (one read-only WS balances read with the check key: on, off or not shown); U-KR-27 with the account-log second signal |
| KR2-EF-10 | APPLIED (cut-off) | Margin view every 15 s at all times plus an on-demand read; Decimal comparison of maxLeverage ([J], KR15 test) |
| KR2-EF-11 | APPLIED (cut-off; completion for U-KR-21) | A cancel inside the hold is not final and is reconciled; at most 200 held; KR11 re-arms on a new makerProtectionMillis (4.6, KR14 CANCEL_DURING_HOLD_FILLS and FK-13, KR11 K11-4, KR16 K16-15, [C]) (cut-off). Completion: U-KR-21 |
| KR2-EF-12 | APPLIED (cut-off; completion for RC-KR1 and U-KR-31) | KC22, LA-KR2 IPv6 before-check, LA-KR3 trace GET, [J] IPv4 host, [I] (cut-off). Completion: RC-KR1 change 7 (the built tool already asks futures.kraken.com/cdn-cgi/trace; an IPv6 answer is NOT READY); U-KR-31. The finding's "replace 1.1.1.1" was already true of the built tool |
| KR2-EF-13 | APPLIED (cut-off; completion for RC-KR1, U-KR-2 and HX-KR2) | KRAKEN_HISTORY_PATH_FORM beside KRAKEN_AUTH_PATH_FORM ([J], KR7, KR8, KR15, [C] E7); the fifth REST error shape (4.6, KR6, KR8, KR14) (cut-off). Completion: RC-KR1 change 4 tries both forms on account-log and prints the form per service; U-KR-2; HX-KR2 "five error shapes" |
| KR2-EF-14 | APPLIED (cut-off; completion for Q-KR12 and U-KR-1) | KC22 cites the three vendor guides (cut-off). Completion: the ready English support text in Q-KR12 (section 1 (د) points at it); U-KR-1 |
| KR2-EF-15 | APPLIED (cut-off; completion for Q-KR2 and U-KR-8) | 4.4: 0.5 % is the published derivatives-wallet USDT haircut, 2 % applies only under the refused Unified Wallet (cut-off). Completion: Q-KR2, U-KR-8 |
| KR2-EF-16 | APPLIED (cut-off; completion for RC-KR1) | K7: the fee links and volumes are deprecated data, only D6 proves the rate (cut-off). Completion: RC-KR1 change 9 removes the fee-schedule reads and prints one line; the two Fees tests replaced |
| KR-QR2-08 | APPLIED (cut-off, adapted) | The stale-quote golden recomputed for the component conversion (Kraken on USD collateral: worst-case T −1.73 blocks and e-mails, E_kr 192 gives +0.24 and no e-mail); with USDT collateral a stale p changes neither T nor the headroom (KR12) |
| KR-QR2-09 | APPLIED (cut-off) | KR13 depeg golden split: TWO_LEG_BLOCKED closes at p 0.99 (about 0.43 USDT); with p stale the raw-ratio exit fires at a 1.0 % move (about 0.50 USDT) |
| KR-QR2-10 | APPLIED (cut-off; completion for the round-1 log) | [J] F_next for Kraken with max(0, side × r_last, side × r_pred); the φ_s note for si (cut-off). Completion: the round-1 QR-02 row marked superseded |
| KR-QR2-11 | APPLIED (cut-off) | The margin view every 15 s at all times plus the on-demand read; KR15 test at view age 45 s |
| KR-QR2-12 | APPLIED (cut-off; completion for Q-KR18) | Stated in KC7 and 4.4; C-KR-04c (p 0.845 flattens Kraken only); section 1 item 3 and (ط) (cut-off). Completion: Q-KR18 with the default "keep USD" |
| KR-QR2-13 | APPLIED (cut-off; completion for Q-KR19) | 4.4 and [B] note to the P4 owners; section 1 (ي) (cut-off). Completion: Q-KR19 with the default band 1,000 / 950 on every venue, not decided here |
| KR-QR2-14 | APPLIED (cut-off) | A risk-reducing taker first cancels the own resting order on a maker-protected symbol and is sent at once (4.6, KR16, K16-14, [C]) |
| KR-QR2-15 | APPLIED (cut-off) | Each FxRole uses the worse of its two factors; basis_state the p with the larger |1 − p| (KC9, KR9 golden WS 0.9990 / REST 0.9980) |
| KR-QR2-16 | APPLIED (completion) | Q-KR8: edited on his limits page (readme :170); a core bound, not a guard ceiling |
| KRC2-12 | APPLIED (cut-off; completion for section 8 and section 7) | Section 1 item 1 (cut-off, 32-57 h). Completion: section 8 Agent time and Honest notes recomputed with this plan's own count of 234 listed mutations (HX-KR6 about 7.8 h, sized L+ and split), giving about 35-58 h; section 1 item 1 updated to 35-58 h and "up to 7-8 days" |
| KRC2-14 | APPLIED (cut-off; completion for the rest) | [J] notes cite si by section and quoted text, the stale numbers withdrawn; G15, G13, G18 notes; [H] FN16 (cut-off). Completion: K9's si line numbers replaced by section names; the 6.4 head cites si 4.16 Disk by text; the learning citation reads "the (2026-10-16) RECORD EVERYTHING bullet, item (3), inside its AMENDMENT 2026-10-15 block" everywhere |
| KRC2-15 | APPLIED (cut-off) | trailing_stop needs triggerSignal=mark, the deviation fields and reduceOnly (KR-W1, 4.6, KR16, K16-13, KR14, KB-53) |
| KRC2-16 | APPLIED (cut-off) | [J] G2 follows the si permission states (a)-(e) with the auth-refusal and signing-form branches; the clock is not a G3 check; KR15 G2 test. si round 2 later changed the re-read cadence (PC2-30); [J] now carries that cadence (below) |
| KRC2-17 | APPLIED (cut-off) | KR19 split: sbox key.check (A1-A5, A7, A1b against kraken.json constants) and core A6 and mode_setup; 4.7; K19-10 |
| KRC2-18 | APPLIED (cut-off) | The automatic retry re-runs D0 with a fresh DRILL consent (KR24, K24-1, K24-8; [A] MV29) |
| KRC2-19 | APPLIED (cut-off; completion for RC-KR1) | Section 1 item 10 and LA-KR8: wait for the ready message, the one-line PowerShell command, send back only the PASTE-BACK block; law 15 (cut-off). Completion: RC-KR1 change 10 defines the PASTE-BACK block (it was referenced but did not exist) and LA-KR8 points at it |
| KRC2-20 | APPLIED (cut-off) | Section 1 item 9 states the reserve rule; (ح) shows Q-KR8 |
| KRC2-21 | APPLIED (cut-off) | One shared sentence: a stale p is not a GV-0 estimate while E_kr is fresh (4.4, KR12, [B], [J], si GV-0 note); KR12 and KR15 goldens; K12-14, KB-54 |

### [J] brought in line with the SAFE BOX's round-2 copy (si 6.D)

The SAFE BOX round 2 inserted [J] as si 6.D and edited some rows (marked R2 there, handed back through si 6.C). To keep one text, [J] now carries those edits verbatim, with "si" added before bare section numbers and "R2:" written "si round 2:": RS-KR (adopt an own valid stop before the fallback close; the per-position lock), G6K (the guard's own fee measurement; KR15 rules, test and KB-55 added), G2 (the IP set stated over RELAY_IPS, today {84.8.101.215}; 4.7 says so), the permission re-read cadence (30 s for 2 min, 60 s up to 1,800 s, then 900 s), G18 (BACKSTOP and core's weight-0 reduce-only placements continue), B1 (stopPrice S*_pos), B3 (the si 4.5 trim, never S1), B4 (measured beyond S*_pos; GUARD_MODEL_DRIFT). The one [J] change that si 6.D does not yet have: the G7 bullet "guard.leverage_bound for KRAKEN returns this m_eff, the sha256 of the instruments tier table it used and L_max ...", which follows si's own 4.4 verb row. si edit needed: in si 6.D, replace the G7 bullet "guard.leverage_bound for KRAKEN returns this m_eff and the sha256 of the instruments tier table it used, so P4 fences with the guard's exact m;" with "guard.leverage_bound for KRAKEN returns this m_eff, the sha256 of the instruments tier table it used and L_max, the G7 figure itself (4.4 verb row), so P4 fences with the guard's exact m and line and never re-derives them;". No other si text needs a change from this completion.

### Router-script requirements changed at completion (RC-KR2, RC-KR3, RC-KR4)

The scripts were rebuilt on 2026-10-17 against the text before completion (6.4 "Built state"). Against that text, the completion changed or added only these requirements:
1. Every writer (venues.py included): between the reserve + 30 GB and + 60 GB with no governor, ERROR once a day with the days left at the measured fill rate (6.4 head; RC-KR2 code and tests). tape_recorder.py and xv_tops.py already do this; venues.py's guard does not.
2. The interim guard reads statvfs before each new file and at most once a minute otherwise, and a failing statvfs lets the write go on (6.4 head): the rebuilt guards already behave so; written down now.
3. --selftest is now written into RC-KR2, RC-KR3 and RC-KR4 (offline, no network, no lock, nothing under /data or ROOT; tape_recorder.py and xv_tops.py also check websockets 17.2): the rebuilt scripts already have it (14 checks); start-venues.sh and start-recorder.sh take `sh -n` as their after-check.
4. RC-KR3: the Kraken tickers file keeps every ticker row as Kraken sends it (both funding prediction forms); the reserve guard sits in DayFiles so it covers the Binance streams: the rebuilt tape_recorder.py already does both.
5. RC-KR4: the code-change list now names the per-venue lock .xv-<venue>.lock, start-recorder.sh's four-process loop and the corrected 2026-10-16 line numbers: text only, the rebuild already did this.
6. mirror.py gets the interim guard as its own reviewed change (not RC-KR2..4).
Not new at completion, but still unbuilt (written by the cut-off reviser in LA-KR6 and LA-KR7): the restart helpers restart-venues.sh and restart-recorder.sh, and the laptop-only wrapper sync-router/docker_unittest.py.

- **KR hand-off.** The Kraken write table, signer, private WebSocket relay and permission read (Withdrawal API "No Access") are safe-box modules. Their tasks follow kr-design's numbering and land in SI2, SI4, SI5 and SI6 as data rows. kr-design's rows are section 6.D KRAKEN ROWS; where 6.D and any other si text disagree on Kraken, 6.D wins.
  - For kr-design's reviser (so [J] and 6.D stay one text): 6.D carries these round-2 edits to [J]: B1's stopPrice = S*_pos (or the declared stop when they are equal or S*_pos is unknown; QR2-09); G2's re-read cadence "every 30 s for 2 minutes, then every 60 s until 1,800 s, then 900 s" (PC2-30); G6K, the guard's own Kraken fee measurement (ATK2-02, QR2-12); the B4 trigger on S*_pos and the attribution rule (QR2-07); RS-KR's fallback and the per-position lock (QR2-08); G2's IP rule against RELAY_IPS (PC2-29); the G18 lane names (BACKSTOP for PROTECT). kr-design's "Shared-IP hold" stays withdrawn (kr :601). The G7 note already reads "one formula, the SAFE BOX's" (round 2 ATK2-01 confirms it: the per-side linear line is never used for inverse contracts, and the KR15 golden table is recomputed on the one line with m = MM + F_V).


========================================================================
KR AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)".
**KR AMENDMENT FV (binds laws 4 and 7, KR-W1, KR0, KR1, KR13, KR15, KR3, KR19, KR23).**
- KR0 and KR1 are OVERDUE (slot "NOW, before MV2 and P4-R5"; R5 is done) and are hard predecessors of FV1.
- Law 4 adds: "api.kraken.com is the SPOT_API slot of Kraken: refused while every Kraken spot family is OFF; never WalletTransfer,
  AccountTransfer, Earn, withdrawal or address paths."
- Law 7 "spot orders, ever" reads "spot orders outside FV21's granted module, or of an OFF product".
- KR-W1 admits FF_ only through FV8's rows (Q-KR1 "FF_ never used" superseded by the 2026-10-23 decision); PI_ and FI_ stay refused
  (delisted).
- [J] :2552: rfqs/open-rfqs and accept-offer become FV21 rows (requester only), on the Kraken SUB slot only, refused while Kraken
  OPTION is OFF; an OF_ request with the MAIN key is refused by name; options-mm-*, rfq-assignment, assignmentprogram,
  portfolio-margining writes stay refused by name.
- KR19: connect text and check gain H-FV9 ("never enable options on the MAIN account"; MAIN not unified, not portfolio-margined);
  slot intake for SPOT_API and SUB is FV31's.
- KR13: as MV15 in the MV AMENDMENT FV (legs keyed by family).
- Q-KR5 becomes "a spot key only when he switches a Kraken spot family ON" (Q-FV-9).


========================================================================
KR AMENDMENT FV 2026-10-23: FUTURES HAND-OFFS H-FV3, H-FV7, H-FV9 (source .cache/fv-design/PLAN.md section 9.1)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.1 "Gaps that affect FUTURES now (found by the FV research and its review; hand to their owners before GO LIVE; LA-FV1)", copied verbatim by the lead action LA-FV1 on 2026-10-23. Owner in this plan: H-FV3: the KR owner; H-FV7: the KR owner; H-FV9: KR19 and the KR owner.
- H-FV3 (KR owner): Kraken maker protection. The held-request cap of 500 is already in force; from 2026-10-29 08:00 UTC leverage
  and margin-mode changes are allowed while requests are held, and the new error editAlreadyHeld appears (DOC KR P1). KR 4.6 "no
  leverage write while any own request is held" stays the stricter rule until a drill proves the new behaviour; FakeKraken gains
  editAlreadyHeld.
- H-FV7 (KR owner): Kraken PI_/FI_ settle on 2026-10-30; leftover Coin-M collateral moves to spot after 2026-11-15 08:00 UTC (DOC KR
  P4). Nothing to trade; recon must not alarm on that automatic movement in his account (a FOREIGN ledger class).
- H-FV9 (KR19/KR owner, futures account safety): Kraken turns portfolio margin on for options users and cross-margins options and
  futures in one wallet (K-FV21). The KR19 connect check and the safe-box key text add: "never enable options on this (MAIN)
  account"; sbox reads whether MAIN is unified or portfolio-margined where an API shows it (UNVERIFIED U-FV-33) and otherwise asks
  him to confirm and raises an alarm on any margin field outside the isolated model; a positive read stops Kraken futures entries
  (HUMAN trip, like a key or account change).

========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Source: lane D web verification on 2026-10-23 of every line of this plan that contains UNVERIFIED (official sources only: vendor API
docs, help centres, official announcements and repositories, man pages; no login, key, account, router action or test). Evidence, quotes
and access dates: C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/mv-kr/ (INDEX.md and one file per fact). The original lines above are not edited; this section records verdicts.
Lines :29, :38, :838 and :2907 only define the tag or index the table and carry no fact; REPLACE_UNVERIFIED (:514, :2544) is a status name.
- KR-01 [VERIFIED (document level); 'a reduce-only stp rests while flat' is NOT WEB-VERIFIABLE (needs DR-9-V D1/D3)] settles :494 (conditional_store), :2920 (U-KR-9): openorders orderType enum lmt/stop/take_profit with stopPrice and triggerSignal; /api/history/v3/triggers lists trigger events; rests-while-flat stays for D1/D3; parser accepts 'stop' (enum) and 'stp' (description). URL: https://docs.kraken.com/api-reference/order-management/get-open-orders; https://docs.kraken.com/api-reference/account-history/get-trigger-events; https://docs.kraken.com/api-reference/order-management/cancel-all-orders. File: KR-01_U-KR-9_triggers-openorders-history.md.
- KR-02 [VERIFIED (no documented read names the account platform; the trading/instruments schema is now published); his platform and margin schedule stay NOT WEB-VERIFIABLE (RC-KR1 change 8, KR24 D2)] settles :582 (4.7 A4), :1387, :2918 (U-KR-7), :3063 (KR2-EF-03): the trading/instruments schema is now published and has no platform field (platformsPermitted is public-only); no documented read names the platform; his platform/schedule stays for RC-KR1 change 8 and KR24 D2. URL: https://docs.kraken.com/api-reference/instrument-details/get-trading-instruments; https://docs.kraken.com/api-reference/instrument-details/get-instruments; https://docs.kraken.com/api-reference/account-information/get-wallets. File: KR-02_U-KR-7_account-platform-read.md.
- KR-03 [NOT WEB-VERIFIABLE (needs the KR24 D4 drill)] settles :514 and :2544 (REPLACE_UNVERIFIED in RS-KR), :2941 (U-KR-30): no stop-uniqueness status in the 33-value send-order status enum (nearest: wouldNotReducePosition); coexistence only by KR24 D4. URL: https://docs.kraken.com/api-reference/order-management/send-order. File: KR-03_U-KR-30_two-reduce-only-stops.md.
- KR-04 [NOT WEB-VERIFIABLE (needs `tune2fs -l` on the router, LA-KR7)] settles :2627, :2866 (disk row); device naming also at :2413, :3087: router fact; the recorded f_bfree - f_bavail gap is 5.09 % of the filesystem, matching mke2fs's 5 % default (COMPUTED, not tune2fs); the plan says nvme1 but the measurement shows /dev/nvme0n1. URL: https://man7.org/linux/man-pages/man8/mke2fs.8.html; https://man7.org/linux/man-pages/man3/statvfs.3.html. File: KR-04_U-KR-32_ext4-reserved-blocks.md.
- KR-05 [STILL UNVERIFIED] settles :3171 (H-FV9): no documented field states it; candidates: optional flex.portfolioMarginBreakdown on GET accounts, the pre-prod/demo-only portfolio-margining endpoints, the WS unified_balances flag; PM is on by default for options users. URL: https://docs.kraken.com/api-reference/account-information/get-wallets; https://docs.kraken.com/api-reference/account-information/get-portfolio-margin-parameters; https://www.kraken.com/pro/options. File: KR-05_U-FV-33_kraken-unified-or-portfolio-read.md.
CONTRADICTED: none in this plan.
Other text these verdicts make stale (task owners apply when they reach it; no web contradiction):
- :582 and :2918 'the get-trading-instruments schema is unverified': the schema is now published and has no platform field;
  RC-KR1 change 8 checks the live key names against it; the licence rule (U-KR-7 VERIFIED only by KR24 D2) is unchanged (KR-02).
- :494 / KR parsers: REST openorders gives orderType 'stop' (enum) for an stp order; accept 'stop' and 'stp' until D1 records the live value (KR-01).
- :2413, :2627 and :3087 say 'nvme1', while the measurement at :2866 shows /data on /dev/nvme0n1; check against the router inventory (KR-04).
- FakeKraken TWO_STOPS_REFUSED: answer with the documented reduce-only refusal wouldNotReducePosition (KR-03).

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Source: the review of the lane D section above (C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/review-findings.json, group mv-kr),
each finding re-checked on the official source on 2026-10-23 (no login, key, account, router action or test). Corrected evidence:
C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/mv-kr/ (INDEX.md and the per-fact files, corrected in place;
originals in pre-review/). The evidence path named in the section above (under .claude/worktrees/...) still holds the pre-review
copy. Earlier lines are not edited; where this subsection differs from the section above, this subsection wins.
REAL corrections:
- KR-04 (:2413, :2627, :3087 vs :2866): the stale-text item above ("the plan says nvme1 but the measurement shows /dev/nvme0n1;
  check against the router inventory") is WITHDRAWN. nvme1 is the RouterOS disk name of the router's internal M.2 NVMe and
  /dev/nvme0n1 is the Linux kernel name of the same disk inside the container. MikroTik's Apps page says: "The system
  automatically detects available formatted disks (nvme1, usb1, disk1, etc.)." URL:
  https://help.mikrotik.com/docs/spaces/ROS/pages/343244823/Apps; the linux-design PLAN :764 records nvme1/vps/data -> /data.
  Plan text it changes: none (the nvme1 lines are correct). The verdict (NOT WEB-VERIFIABLE, tune2fs at LA-KR7) and the 5.09 %
  computation are unchanged.
- KR-02 (:582, :1387, :2918 U-KR-7): verdict unchanged. Addition: RC-KR1 change 8 also records the mtf and restricted values of
  his authenticated trading/instruments rows as a supporting, non-settling indicator. trading/instruments: mtf "True if this market
  is provided under the MTF license."; restricted "True if the account is restricted (to position-reducing orders) on this
  market." The public instruments also carry mtf ("True if currently has MTF status."), so only an authenticated mtf value that
  differs from the public one, or restricted, is account-specific. URLs:
  https://docs.kraken.com/api-reference/instrument-details/get-trading-instruments;
  https://docs.kraken.com/api-reference/instrument-details/get-instruments. U-KR-7 stays VERIFIED only by KR24 D2.
- Coverage: the section above covered only lines that contain the word UNVERIFIED; of U-KR-1 to U-KR-32 only U-KR-7, 9, 30 and 32
  were checked (U-KR-15 and U-KR-22 are already SETTLED). Not checked: U-KR-1, 2, 3, 4, 5, 6, 8, 10, 11, 12, 13, 14, 16, 17, 18,
  19, 21, 23, 24, 25, 26, 27, 28, 29, 31; U-KR-20 is a country item, excluded. The review names U-KR-1, 2, 5, 8, 11, 12, 16, 18,
  21, 25, 27, 28 and 29 as web-checkable; U-KR-8 (key expiry or inactivity deletion) has priority given the Binance finding in the
  MV plan. They stay as written in section 10; a follow-up lane D pass over them is open.
REJECTED findings for this plan: none.

========================================================================
KR AMENDMENT 2026-10-23 (the user): KR0 SAFE BOX ROW AND TWO KR0 DECISIONS
========================================================================
Source: docs/spec/readme-answers.md "2026-10-23 — Kraken in the SAFE BOX wire and the KR0 decisions approved".
- KR0's file list left out three rows; now done: coin_map.py KRAKEN_PF reference row (KC31 placeholder until
  KR3), src/trader_safebox/wire.py Venue.KRAKEN with its MANIFEST sha (user-approved; Codex/Kimi reviews
  requested), guard_wire.py docstring.
- KR7, KR16, KR19: Kraken private-path exceptions use a pinned, identity-checked exact SCOPE-STREAM grant table
  (the raw tripwire test_src_never_names_the_private_side... forbids plain grants). KR7 adds GET self-trade-strategy.
- ALLOWED_KRAKEN_KERNELS ratifies the five FV2 kraken_* spot-margin kernel names.


========================================================================
KR4 IMPLEMENTATION RECONCILIATION 2026-10-24 (Codex continuation of Claude 85437152)
========================================================================
This applies the existing user-approved KR AMENDMENT 2026-10-23 exact/identity-pinned
grant mechanism at KR4, where private field names occur solely for redaction. KR4 owns
exactly two SCOPE-STREAM findings in src/trader/adapters/base/transport/scrub.py:
literal 'original_challenge' and literal 'signed_challenge'. Both rows are in KR_GRANTS,
PINNED_KR_RESTRICTED and PINNED_KR_STREAM. The lead adopts those exact rows and the raw
tripwire's identity check now; no private subscription/signing/write authority is added.
Each row must match exactly one finding, and no other grant table may exempt a stream
finding. The corresponding standing assertions belong to tests/architecture/test_tripwires.py;
seeded adversaries belong to tests/unit/boundary/test_scope_kr_rule.py.

venue.kraken.ws_ping_s is a class C / NEVER configuration key, default 30, strict int
bounds 1..50, matching the already repaired StreamSettings protocol ping safety margin
below Kraken's 60 s requirement. KR9 must pass the configured value when composing its
future hub. A registered key alone does not claim KR9 wiring.

KR4 generalized StreamBudgetLedger's hourly implementation to _requests_in_window.
The existing MV5 M5-X5 comparator anchor and M5-X13 dispatch mutant therefore need
re-anchoring, preserving their original test intent. The original table/evidence remains
in the stopped linked checkout; the canonical SAME relative mutations.json is updated
in place, with old/new rows and hashes in continuation-20261024/mv5-reanchor.json.
Only those two changed-anchor probes are rerun; previous unaffected results are reused.
This reconciliation is implementation bookkeeping under the approved plan; acceptance
still requires current-source Linux evidence and the task's gates.
