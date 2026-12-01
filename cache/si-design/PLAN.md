# SELF-IMPROVEMENT PIPELINE AND THE SAFE BOX: IMPLEMENTATION PLAN

- Date: 2026-10-16. Role: planner. Status: design only. No product code, no git write, no download.
- Sources merged: five investigator reports. They are (1) the SI architect, (2) the safe-box architect, (3) the security engineer, (4) build-test and (5) governance-portal. Their scratch files are under .cache/si-design/{architect,safebox,build-test,governance-portal}/. The planner's own scratch is .cache/si-design/planner/sign_bench.py.
- Decision rows that bind this plan, read in full: docs/spec/readme-answers.md :171 "Full freedom", :172 "What 'isolated' means", :173 "SAFE BOX" and :174 "Kraken added as a fourth exchange". Also every row dated 2026-10-15 and 2026-10-16 that is cited below.
- Section 6 contains the exact texts of P4 AMENDMENT 8 and P5 AMENDMENT 5, ready to append to those plans. P4 R8-R14 and P5 E0 wait for them.
- Hardened 2026-10-16 by an adversarial design round (five lenses, independent refuters). Every confirmed finding is folded into the sections below; section 11 lists each finding and what was done with it. Finding ids (ATK-, QR-, PLAT-, CA-, ADV-) are cited where a rule comes from one.
- Hardened again 2026-10-17 (round 2: guard-bypass, guard-math and feasibility-consistency lenses, independent refuters). Section 12 lists each round-2 finding (ATK2-, QR2-, PC2-) and what was done with it. The Kraken rows of kr-design [J] are inserted as section 6.D, with kr-design's "Notes for the SAFE BOX reviser" applied to the other sections.

========================================================================
## 1. ملخص للمستخدم
========================================================================

- **ماذا يعطيك:** البوت يطوّر برنامجه بنفسه وينشر التحديث بنفسه، بما فيه محرك المخاطر وتنفيذ الأوامر والمطابقة وأوامر الحماية.
- **كيف يمر كل تغيير:**
  - العقول تقترح التحسين ومعه الدليل من سجلات البوت والمكسب المتوقع، ويُسجَّل ذلك قبل كتابة أي سطر.
  - أداة برمجة رسمية تكتبه في "ورشة" معزولة على الراوتر، بلا مفاتيح وبلا اتصال بالمنصات. الكود الجديد يُختبر هناك بلا إنترنت أصلاً.
  - بعدها الاختبارات الكاملة، ثم مراجعة عقل من شركة أخرى، ثم تشغيل "ظل" على السوق الحي بلا أوامر.
- **التحديث الأساسي** (المخاطر، التنفيذ، المطابقة، الحماية، الحفظ):
  - يُجرَّب أولاً بحجم صغير (ربع الدرجة) على كل المنصات، مع صفقات تجربة صغيرة جداً على منصة واحدة تثبت أن الأوامر والأوقاف تعمل، ثم يُعمَّم. لا تتوقف أي منصة.
  - بعده يصلك إيميل بالعربي فيه: ماذا تغيّر ولماذا، والنتائج، وزر رجوع بضغطة.
  - التحديث الذي يكون أسوأ بوضوح خلال المراقبة (7 أيام ثم فترة اختبار) يرجع للنسخة السابقة وحده ويخبرك. التحديث الذي لم يثبت مكسبه يبقى ويُعلَّم "بلا مكسب مثبت". التراجع الصغير جداً قد لا يظهر إلا بعد أسابيع.
- **الصندوق الآمن:** برنامج صغير في حاوية مستقلة على الراوتر.
  - هو وحده يملك مفاتيح المنصات الأربع وكلمة مرور بريد البوت.
  - هو وحده يوقّع كل طلب ويرسله، بعد أن يفحصه بنفسه من قراءاته الخاصة للحساب: سقوفك، والعقود فقط (لا سبوت ولا تحويل ولا سحب)، وقرار صالح من عقلين من شركتين مختلفتين يشغّلهما الصندوق بنفسه ويوثّق إجابتيهما.
  - أوامر الحماية والإغلاق لا يوقفها أي سقف ولا إيقاف ولا غياب قرار العقول؛ الممنوع فقط إلغاء أو إرخاء وقف يترك صفقة مفتوحة بلا حماية كاملة. وتغيير الرافعة (رفعاً أو خفضاً) لا يُقبل إلا والعملة بلا صفقة ولا أمر معلّق، لأن خفضها على صفقة مفتوحة يسحب هامشاً إضافياً إليها.
  - نقطة الضعف الرئيسية: إن توقف الصندوق نفسه، أو تعذّر فتح الخزنة، أو لم يُعرف فرق ساعة المنصة، لا يُرسل أي أمر حتى يعود. عندها تحمي أوامر الوقف الموضوعة على المنصة الصفقات، تماماً كما لو انقطع الراوتر، والراوتر يعيد تشغيل الصندوق تلقائياً.
  - باقي البرنامج لا يرى أي سر، ولا يستطيع البوت تغيير هذا الصندوق.
- **ضغطتك تُطلب في حالات قليلة فقط:**
  - تغيير في الصندوق الآمن: على الأكثر مرتان في الشهر، ومرتان أخريان للإصلاحات العاجلة التي تحسبها الأرقام لا العقول.
  - حفظ سقوفك وأرقامك وعنوان الإيميل.
  - ضغطة GO LIVE.
  - التشغيل بعد إيقافك، أو بعد إيقاف لا يُرفع إلا بيدك (منها وقف الخسارة الكلية 40%).
  - تحديث يبنيه المساعد على اللابتوب ولم يمر بورشة الراوتر (بلا شهادة)، وهذا نادر.
  - كلها في صفحة واحدة يقدّمها الصندوق نفسه على جوالك، لأن البوت يستطيع تغيير صفحات البوابة العادية. الإيقاف متاح من كل مكان دائماً.
  - الصفحة الحقيقية تعرض في أعلاها "عبارتك" التي تختارها مرة واحدة. أي صفحة تطلب مفتاحاً أو رمزاً ولا تعرض عبارتك ليست الصندوق الآمن. بعد كل ربط مفتاح يصلك إيميل فيه عبارتك خلال دقيقة؛ إن لم يصل فاحذف المفتاح من المنصة فوراً.
- **أعمالك مرة واحدة:**
  - زيارة للراوتر: استيراد الصورة الجديدة، ثم سطور جاهزة تلصقها بترتيب مكتوب (حاوية الصندوق مع مجلد بيانات خاص بها لا يضيع عند تحديث الصورة، ووصول الجوال لصفحته، ونقل مفتاح الخزنة ونقل الخزنة نفسها إلى الصندوق، وإعادة إنشاء حاويتي البرنامج والعقول من الصورة الجديدة، وفحص أن المفتاح لم يبقَ في حاوية البرنامج، وتعديل مسار الـIP الثابت حتى لا يخرج منه إلا الصندوق). نسخة الخزنة القديمة تُمحى فقط بعد نجاح المطابقة.
  - في تطبيق WireGuard على جوالك: تضيف 172.31.2.2/32 في Allowed IPs. لا يظهر أي مفتاح.
  - تثبيت شهادة الصندوق الجديدة على الجوال واللابتوب وحذف القديمة.
  - ربط جوالك: تضغط "اقتران هذا الجهاز" في الصفحة، ثم توافق من شاشة الراوتر، وتختار عبارتك هناك. لا رموز في الإيميل.
  - زيارة ثانية للراوتر، مع استيراد الصورة 0.3.0 التي تستوردها أصلاً: سطور الورشة.
  - تسجيل الدخول في أداة برمجة واحدة على الأقل من اللابتوب. ننصح بـClaude Code، وCodex كثانية إن نجح فحص العزل عليه.
  - ضغطة GO LIVE نفسها تعتمد نسخة الصندوق الحالية، فلا موافقة منفصلة عليها.
- **أعمال تتكرر أحياناً:**
  - إذا احتاج تحسين عنواناً خارجياً جديداً، يتوقف التحسين ويصلك سطر راوتر جاهز تلصقه (مجمّعة، مرة في الشهر على الأكثر).
  - إذا تغيّرت ملفات الحاوية نفسها، يبني المساعد صورة جديدة وتستوردها أنت (مرة في الشهر على الأكثر).
  - إعادة ربط الجوال كل 180 يوماً من جهاز مربوط، مع تذكير قبلها بأسبوعين.
  - إعادة تسجيل الدخول في أدوات الذكاء عندما تنتهي جلستها، ويصلك إيميل: أدوات العقول من البوابة على الجوال، وأدوات الورشة من اللابتوب في البيت (ssh).
  - إذا وصلك إيميل إيقاف شامل لم تضغطه أنت، اضغط GO LIVE في صفحة الصندوق.
- **ما يجعل سقوفك ملزمة:**
  - الصندوق لا يسمح بصفقات مفتوحة لو نُفذت أوقافها بأي ترتيب لتجاوزت حد اليوم الحالي (الدرجة التي وصلها البوت في تلك المنصة، وأعلاها 20%) أو التراجع أو الخسارة الكلية. الصفقة التي رُفع وقفها إلى نقطة الدخول أو أعلى لا تأكل من هذا الحد.
  - ويحسب دفعة التمويل القادمة (الأسوأ بين المتوقعة والأخيرة، للشراء والبيع معاً)، ويفرض قاعدتك بنفسه: رفع الحجم درجة واحدة في الأسبوع على الأكثر، والرجوع للبداية بعد أي إيقاف تلقائي، في المنصة التي توقفت فقط (وكل المنصات بعد إيقاف يشملها كلها). حجم الصفقة يرجع للبداية فوراً؛ أما حدّا اليوم والتراجع فإن كانت المنصة قد خسرت أكثر من حد البداية فيرجعان للبداية تدريجياً مع تعافيها، حتى لا يتحول إيقاف عادي (انقطاع بيانات مثلاً) إلى إغلاق للصفقات.
  - الأرباح غير المحققة لا تُحسب في رصيد الصندوق ولا في أعلى قمة للرصيد، فلا يُغلق ربح مفتوح لأنه تراجع قليلاً.
  - الاستثناء الوحيد: قفزة سعر تتجاوز أمر الوقف (فجوة في هبوط مفاجئ مثل 10 أكتوبر 2025). الصندوق يحسب هامشاً بعد الوقف قدره 0.2% فقط، وما زاد يُضاف إلى الخسارة فوق الحد، حتى الهامش المعزول كله للصفقة. مثال: عند أعلى درجة (10% للصفقة) ووقف على بعد 1% قد تخسر منصة واحدة نحو 72% في حدث واحد، وقد تصل الخسارة إلى رصيد المنصة كله إذا اختار البوت رافعة أقل، فوق حد اليوم 20% والتراجع 25%. أما الخسارة الكلية فتبقى ضمن 40% حتى لو قفز السعر فوق كل الأوقاف معاً، لأن الصندوق يحسب الهامش المعزول لكل صفقة (السؤال 23، مفعّل افتراضياً، ويمكنك إيقافه من صفحة الصندوق).
- **بصراحة:**
  - داخل سقوفك، قد يخسر تحديث سيئ حتى السقوف (وأكثر منها عند فجوات الأسعار) قبل أن يُكتشف. التجربة الصغيرة والرجوع التلقائي يقصّران المدة فقط.
  - الراوتر أبطأ من اللابتوب 5 إلى 6 مرات:
    - الاختبارات الكاملة تأخذ نحو نصف ساعة إلى ساعة ونصف عند الإطلاق.
    - التحديث الأساسي يأخذ يوماً إلى يومين من الفكرة إلى التعميم.
    - تحديث أساسي واحد كل يومين على الأكثر.
  - أثناء تجربة تحديث أساسي (نحو ساعة إلى ساعة ونصف إذا قبلت العقول صفقات التجربة، و24 ساعة على الأكثر إذا رفضتها) تتداول كل المنصات بربع الحجم. كل صفقة تجربة تكلّف سنتات من الرسوم، وخمس على الأكثر لكل تحديث.
  - البرمجة تأكل من اشتراكات العقول نفسها، فالتداول أولاً، وفي الأيام المزدحمة لا يُبنى شيء، ولكل مزوّد حد أسبوعي للبرمجة.
  - لا يوجد اختبار يثبت أن كوداً آمن مئة بالمئة. الحماية الحقيقية هي الصندوق الآمن، ولا شيء من هذا يضمن ربحاً.
  - بحساب نحو 200 دولار في المنصة، التحسينات الصغيرة في التنفيذ تحتاج أسابيع حتى تُقاس.
  - كود البرنامج وسجلاته المنقّحة (بلا أي سر) تُرسل لكل شركة ذكاء تربطها، ومنها Kimi (شركة صينية).
  - في Kraken يحسب الصندوق رسوماً أعلى احتياطاً (0.10% بدل 0.06%)، ويقيس رسوم كل صفقة بنفسه؛ إن ظهر أن حسابك على جدول الرسوم الاستهلاكي (0.25%) يوقف صفقات Kraken الجديدة ويصلك إيميل: التداول يجب أن يكون عبر Kraken Pro.
- **أسئلة، ونأخذ المقترح ما لم تقل غير ذلك** (ما كُتب عليه "تغيّر" غيّرته جولة المراجعة، والسابق مذكور):
  - حاويتان جديدتان [نعم].
  - (تغيّر) صفحة الصندوق على جوالك لحفظ السقوف وGO LIVE والتشغيل، وربط الجوال بموافقتك من شاشة الراوتر بدل رمز في الإيميل [نعم].
  - قاعدة "مجموع خسائر الأوقاف لا يتجاوز الحد" [نعم].
  - الصندوق يفرض صعود الحجم درجة في الأسبوع لكل منصة [نعم].
  - (تغيّر في الجولة الثانية) بعد إيقاف تلقائي على منصة خسرت أكثر من حد البداية، يرجع حدّا اليوم والتراجع للبداية تدريجياً مع التعافي بدل الرجوع الفوري الذي كان سيغلق صفقاتها؛ حجم الصفقة يرجع للبداية فوراً كما كان [نعم]. السابق: الرجوع الفوري للبداية في الحدود الثلاثة.
  - (تغيّر) أثناء تجربة تحديث أساسي تستمر كل المنصات بربع الحجم ولا يتوقف الدخول [نعم]. السابق: إيقاف الدخول في المنصات الأخرى من ساعة إلى 24 ساعة.
  - (تغيّر) الصندوق يضع أمر الوقف بنفسه إذا لم يظهر على المنصة خلال 10 ثوانٍ من التنفيذ (كان 30 ثانية)، ويغلق إذا تجاوز التراجع أو الخسارة الكلية ولم يغلق البرنامج، ويقلّص الصفقات قبل دفعة تمويل كبيرة (بأقل كمية تكفي، لا الصفقة كلها)، ويشدّ الوقف إذا اقترب سعر التصفية [نعم]. إذا أُعيد الوقف يوضع عند آخر سعر رُفع إليه (نقطة الدخول مثلاً) لا عند الوقف الأول. وإطلاق الحماية بسبب السوق (تمويل ارتفع، فجوة سعر) لا يُرجع التحديث؛ يُرجعه فقط ما سببه البرنامج نفسه.
  - التداول اليدوي يُفتح بجلسة ساعة من صفحة الصندوق، تختار فيها المنصات وحتى 5 عملات [نعم].
  - المكتبات التي يضيفها البوت عمرها 14 يوماً على الأقل، ومشروعها عمره 180 يوماً و5 إصدارات على الأقل، وملفات جاهزة فقط. قاعدتك (3 أيام) تبقى لأقفال المساعد. السبب: أغلب المكتبات الخبيثة تُكتشف خلال أيام [نعم].
  - الحد 10 صفقات مفتوحة للمنصات الأربع معاً [نعم].
  - (تغيّر) التحديث الأساسي الذي لم يثبت مكسبه في موعده يبقى ويُعلَّم، ولا يرجع إلا إذا كان أسوأ [نعم]. السابق: يُرجَع.
  - كود البرنامج وسجلاته المنقّحة تُرسل لكل شركة ذكاء تربطها، ومنها Kimi [نعم، ويمكنك استثناء أي شركة].
  - (تغيّر) التجميد التلقائي بعد فشل الاختبارات الليلية يُرفع وحده بعد إصلاحه، وإن طال أسبوعاً يصلك إيميل؛ تجميدك أنت لا يُرفع إلا من صفحة الصندوق [نعم].
  - تحديث يبنيه المساعد على اللابتوب يمر بالورشة نفسها؛ وإن لم تكن معه شهادة يحتاج موافقتك [نعم].
  - تحسين يحتاج عنواناً خارجياً جديداً يتوقف ويصلك سطر الراوتر [نعم].
  - جديد (السؤال 23): أن يصمد حد الخسارة الكلية 40% حتى لو قفز السعر فوق كل الأوقاف معاً. هذا يقلّل الصفقات الكاملة عند الدرجات العليا من نحو 8 إلى نحو 4. بدونه قد تكلّف فجوة واحدة كل رصيد كل منصة [نعم، مفعّل افتراضياً، ويمكنك إيقافه من صفحة الصندوق].
  - جديد (السؤال 24): هل تُحسب حدود محافظ العملة (COIN-M) بالدولار، فيحرّك سعر العملة وحده حدودك؟ وبالدولار تخسر صفقة شراء COIN-M عند وقفها أكثر قليلاً من حد الصفقة، لأن رصيد العملة نفسه يهبط معها (مثال: 10.9% بدل 10%)، والصندوق يحسب هذا الجزء في حدود اليوم والتراجع [يحتاج جوابك؛ عقود COIN-M تبقى مقفلة حتى تجيب].
  - جديد (السؤال 25): صفحة الصندوق تبقى على العنوان الرقمي 172.31.2.2، وعبارتك هي العلامة [نعم]. البديل: اسم مختلف للصفحة يحتاج سطراً إضافياً في الراوتر والجوال، ويجب أن تقرره قبل زيارة الراوتر الأولى.
  - باقي الأسئلة (حصة البرمجة، الإيميلات، تشغيل النموذج المحلي، تسجيل القرار، مفاتيح التجربة، فشل فحص الحاويتين) لا تحتاج عملاً منك، وتفاصيلها في القسم 9.

========================================================================
## 2. WHAT I CHECKED MYSELF (with evidence)
========================================================================

| # | Fact | Evidence |
|---|---|---|
| E1 | The SAFE BOX row makes EVERY part automatic except four groups: vault and signing; the ceiling guard with the allow-list and brain authority; the withdrawal lock and no-secrets-to-AI; the SI classifier, tripwires, sandbox and guarding tests. It asks for "a few small modules kept separate and minimal". It does NOT prescribe "own process and uid". That wording comes from the P5 placeholder and from the computed task, and the choice of boundary is this plan's | REPO docs/spec/readme-answers.md:173; .cache/p5-design/PLAN.md:2057-2058 |
| E2 | Row :172 defines "isolated" as two things. (1) The WORKSHOP: a separate copy, no keys, no vault, no exchange network. (2) No strategy code ever holds the raw key; "only the signing layer touches the key" | readme-answers.md:172 |
| E3 | Row :171 originally required his tap for Risk Engine, execution, keys and security changes. Row :173 supersedes it for everything outside the safe box | readme-answers.md:171, :173 |
| E4 | Kraken Derivatives is a FOURTH venue with "the SAFE BOX guard and endpoint allow-list". When this plan was first written .cache/kr-design had no PLAN.md; it now has one (KR0-KR25, with the Kraken safe-box rows KR-W1..) and this plan cites its rows by name | readme-answers.md:174; LIVE `ls .cache/kr-design` (2026-10-16) |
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
| E24 | VERIFIED2026-11-05 P0 run1093ee8b ACCEPTEDGREEN (Root): actualtwo RouterOScontainers identicaluid/gidmaps 0 32768 1878523903 and nativeSO_PEERCRED1000:1000; select PA-1(4.4). peerPID0/notvisible is measuredseparateB6/SI9processidentitydebt, no proc/birthcheckwaiver. ActualofficialUID1000routerjudgeGREEN1; allactiveP0configremovedbyuser, evidencekept. | .cache/p6-full-closure/p0-native-router-kit-20261105/run-1093ee8b-receipts/ROOT_FINAL_ACCEPTANCE.json; HANDOFFb4b170161 |
| E25 | RouterOS 7.24 container facts: /container/mounts has "mode: rw \| ro \| rw,noexec \| ro,noexec"; cpu-list exists; restart-policy, restart-interval and healthcheck-* exist; there is no start-order property; "The container process will be terminated if the memory-max value is smaller than the container memory-current"; WireGuard client-allowed-address is configurable from 7.21 | DOC manual.mikrotik.com/docs/7.24/cli-reference/container/; help.mikrotik.com Container and WireGuard pages (read by the hardening round) |
| E26 | The phone's WireGuard peer is a split tunnel: client-allowed-address=172.31.0.2/32, and the WG: rules let it reach only 172.31.0.2 tcp 22 and 8443 | readme-answers.md:188; .cache/linux-design/PLAN.md:719 |
| E27 | Gmail: sending more than about 500 messages a day blocks sending, and "you should be able to send again within 1 to 24 hours". Binance: limits "are based on the IPs, not the API keys", and repeated violations give an "automated IP ban (HTTP status 418)" from 2 minutes to 3 days; -2015 means "Invalid API-key, IP, or permissions"; -4161 refuses leverage reduction in isolated mode with an open position | DOC support.google.com/mail/answer/22839; developers.binance.com futures general-info and error-code pages; docs/research/binance.md BX-RL-01/03 |
| E28 | WebKit caps script-writable storage (IndexedDB) at 7 days without interaction, so a browser-held key would be wiped between his visits | DOC webkit.org/blog/10218 |
| E29 | Kraken fixture tier-1 maintenance rates reach 1% (WIF, PEPE), 2.5% and 5% (QNT), far above m = 0.005; Bybit stopLoss "0" cancels the stop and OKX slOrdPx "-1" means market | .cache/kr-design/kraken-api/fixtures/instruments_selected.json; DOC bybit-exchange.github.io v5 trading-stop; .cache/mv-design/okx-v5/okx-docs-v5-en.txt |
| E30 | Kraken get-wallets: "portfolioValue: Balance value plus unrealised PnL in USD"; "collateralValue: Balance Value * Haircut". kr-design pins E_kr = min(collateralValue, marginEquity) and F_V 0.0010 (round-2 hand-off [J], inserted here as 6.D) | DOC copy .cache/kr-design/account-costs-history/evidence/docs/api-reference_account-information_get-wallets.md:184-191; kr-design KC8, [J] |
| E31 | cgroup v2 (kernel 5.6): tracked memory includes page cache; for a cgroup "capped by the high limit rather than global memory pressure", memory.events 'high' occurrences "are expected"; memory is charged to the cgroup that instantiated it | DOC (LIVE, round 2) Documentation/admin-guide/cgroup-v2.rst v5.6; mm/memcontrol.c v5.6 |
| E32 | RLIMIT_DATA counts every writable private mapping, glibc thread stacks included (8 MiB each by default): at 64 MiB the 7th thread fails, at 48 MiB the 5th; with threading.stack_size(1 MiB) 16 idle TLS connections plus a STOP POST pass under both caps | LIVE round-2 scratch .cache/si-design/harden2/platform-consistency/run2/rlimit_data_threads.py; harden2/refute-PC2-05/sbweb_sim.py |
| E33 | One argv string is limited to MAX_ARG_STRLEN = 32 pages = 131,072 bytes (E2BIG at 131,072) | LIVE round-2 check on a 4 KiB-page host |
| E34 | json.loads holds the GIL for its whole C call: Kraken instruments (863 kB) 7.2 ms and Binance exchangeInfo (1.15-1.25 MB) 9-19 ms on the laptop, about 2.2-6x that on the router | LIVE round-2 scratch harden2/platform-consistency/run2/ and refute-PC2-12 |
| E35 | OKX pushes the mark-price channel every 200 ms while the mark changes and "every 10 seconds when the mark price does not change"; funding pushes every 30-90 s | .cache/mv-design/okx-v5/okx-docs-v5-en.txt:42053, :41396 |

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
3. Its own memory-max means a core leak can never OOM-kill the only signer; inside trader-sbox, MX-2's per-process caps keep sbgk, sbweb and the install from doing so (4.1).
4. All signed traffic leaves from one address, so the MV split-egress addendum (E11) becomes "route the sbox address through the relay".

The existing "core holds the key" designs (P5:387, LX:21, P17:487) are superseded by readme :172 ("only the signing layer touches the key") and :173. Cost: one RouterOS block (his act, from the kit) and 0.75 GiB of memory-max (MX-2). This is the brain plan's own reasoning (E14) applied to the key.

**C2. Where the coding agents run.**
- Computed task: in the brain container. Report 4: in trader-brain under the decision uids. Reports 1 and 3: in a separate workshop container with their own sign-ins.
- RESOLUTION: the workshop container trader-workshop, with its own uids and one sign-in per coding CLI. Reasons:
  - a coder running as a decision uid could send forged attestations and answers as that brain (SO_PEERCRED sees only the uid). For the same reason the hardening round moved attestation out of the bot-written runner into safe-box code (attestd, 4.7), with the runners on new uids;
  - coders need edit tools while decision runners stay in tool lockdown;
  - a build must not OOM the brains (readme :184).
- Row :172 only requires a separate copy with no keys, vault or exchange network, so it is satisfied. The computed task's wording is script output and does not bind.
- Reviewers do NOT need workshop sign-ins: reviews are CODE_REVIEW calls run by attestd in trader-brain.
- A CLI is a coder only if its own tool permissions keep it from reading its own sign-in (4.14 #5, SI19 probe); a CLI whose only command confinement is an OS sandbox (Codex without Landlock on 5.6.3) runs edit-only or reviews only.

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
- RESOLUTION: P4 AMENDMENTS 6-7 (E6, his decision) win: the liquidation lies at least (B+1)d = 4d from the entry, with B = 3. The bound is written exactly as G7 has it: L <= floor((1 − (B+1)d) / ((B+1)d + m_eff)), the inverse-long form, which is the strictest of the four contract and side cases and so covers all of them (QR-08, QR-10; round 2 ATK2-01 kept this one line for every venue).
- The R1 key min_liq_buffer_ratio keeps its name, and its value is read as "beyond the stop". This is a hand-off to R9 in AMENDMENT 8.

**C6. The guard's data.**
- Reports 1 and 2: its own signed polls. Report 3: also its own streams.
- RESOLUTION: signed polls PLUS the private streams sbox owns anyway (the Binance user stream on its own listenKey; Bybit, OKX and Kraken private WebSockets) PLUS its own keyless public all-market streams (mark price with funding, 24 h tickers) and bracket tables for the price band, liquidity, funding and leverage checks. It never uses core's data. Core never receives a listenKey: sbox relays every private stream through stream.attach (ATK-21).

**C7. Liquidity and price band in the guard.**
- Report 2: they stay in P4 only. Report 3: the guard enforces a coarse copy.
- RESOLUTION: the guard enforces the coarse copy (G12) with HIS class-H numbers (E23): volume floor, share of volume, spread, listing age, and a one-sided worst-price limit at his slippage cap (adverse side only, plus a mark bound so a pumped book is refused). Resting entries priced better than the market are not limited by it. Depth share stays in P4 only.
- Reason: the stolen-key pump (3Commas, 2022, report 3) needs no withdrawal. A hijacked core is the same attacker.

**C8. Climb pace.**
- Report 1: "the guard never reads working limits". Report 3: the guard enforces a climb governor.
- RESOLUTION: the guard keeps its OWN step ladders, which are row :168's ladders, kept per venue (the fast ladder global). It allows at most one step up per (venue, ladder) per 7 days, takes a step down at once on request, and resets to the start after any automatic stop, for the venues that stop covers (each exchange stops alone).
- It enforces the PACE, not the proof (30 trades and edge stay in learning governance). It never reads core's working limits. decide() uses min(working, guard step, ceiling).

**C9. Headroom versus latches.**
- Report 1: latch after the fact. Report 2: ex-ante headroom.
- RESOLUTION: headroom (G9), with A_v as the worst fall of E_v if stops fill in any order. It is the only way a gate can guarantee the daily, drawdown and total ceilings when stops fill within the allowance a, and it is P4 D-05's logic. Cost: at a 10% step, at most two full-size trades open per venue (a break-even winner uses none). Q4. A gap through the stops is the residual of SG3 and can reach the whole venue; G9g (Q23, ON by default, his to switch off) bounds even that for the total 40%.

**C10. Canary form.**
- Report 4: CANARY-P (dual-path policy slot per venue) or CANARY-S.
- RESOLUTION: the canary is enforced by the GUARD on the whole core process (G16), on every book. The guard cannot tell an old code path from a new one inside one process, so a canary it cannot enforce is no canary against a hostile release.
- Policy slots stay allowed inside releases as an instant-rollback tool, not as the canary.

**C11. Canary numbers.** The five reports differ (0.25% to 0.5%, 1 to 2 positions, 2 h to 72 h). RESOLUTION:
- Risk cap = max(0.25 x the guard step, the risk of the venue's minimum order at that stop), never above the guard step.
- Every venue trades at that cap during the canary; at most 2 canary positions per venue; nothing pauses (ADV-01; Q7 AMENDED, with PAUSE kept as his policy value).
- PASS after at least 1 h AND the drill set at canary start (3 DRILL lifecycles by default, 4 or 5 for PROTECTION or EXEC_QUALITY, under one attested DRILL consent) AND the kind-specific exercise counters (4.13).
- If the brains decline the drill, it is asked again hourly. UNPROVEN rollback at 24 h.
- The canary proves mechanics. The gain is measured in probation; only a change that does worse is rolled back (P9, P10, hard guards).

**C12. Core release cadence.** Reports: 1 per 48 h; 1 a day and 3 a week; 1 a day. RESOLUTION: at most 1 CORE release per 48 h, because one judge lane, one canary at a time and the 24 h primary-window rule leave no room for more. The cadence stays in sbgk policy (C16; not bot-tunable). Safety fixes (tier T0) are exempt from cadence, never from the gates.

**C13. The approval channel.** Reports: an e-mailed code relayed through the portal (8443); a safe-box page on 844 at the vps address; 8444 on the sbox container. RESOLUTION:
- A small server `sbweb` in trader-sbox on 172.31.2.2:844, with its own TLS leaf.
- E-mail links open it directly. Approvals carry no code by e-mail (row :180, ATK-13): the page and the e-mail show the same non-secret content fingerprint, and approval happens only from a paired device.
- Pairing is approved at /container/shell trader-sbox (`trader-safebox pair approve`), where he also sets his anti-phishing phrase once; nothing secret is shown.

**C14. Ceiling edits (row :170, Save in the portal) versus "loosen needs an extra tap".**
- RESOLUTION: his Edit and Save move to the safe-box page with EXACTLY row :170's behaviour: old and new values, one confirmation, applies at once in both directions, receipt e-mail. His Save IS his tap; no extra tap exists. The Save rebinds the LIVE consent to the new ceiling hash in the same transaction, so it never voids the lva_ (CA-05).
- The portal page "الدساتير والإعدادات" keeps every display, and its Edit opens the safe-box page.
- No other channel can change his numbers. The bot tightens with its working limits and guard steps. Proposals arrive by e-mail with a prefilled link.

**C15. GO LIVE.**
- P5 A3 says a press is accepted only from the GO LIVE page.
- RESOLUTION: the GO LIVE page is served by sbweb. Still one press; the package is computed by sbox from its own reads, with core's recon shown as a labelled core fact; the press also records the safe-box baseline hash.
- STOP LIVE and every STOP button work from every channel. STOP LIVE sets HALT, which only a new GO LIVE press clears; per-venue STOP and Stop all stop only that venue and never void the lva_ (CA-01).
- START buttons (readme :161, :174) open the safe-box page, because START widens and the portal is bot-changeable. A first key connect turns the venue on by itself (MV22), so no START is needed after a connect or after GO LIVE.

**C16. Learning N8 and LX D3 ("code changes only through a human-approved release"; "each deploy approved by the user").** Superseded outside the safe box by readme :173. N5 ("the bot cannot lower the bar it must clear") is KEPT: every gate threshold, rate limit and the classifier live in the safe box.

**C17. P17 law 7 (no downloads) and FN19/C9 (nothing auto-updates).**
- Superseded for SI packages outside the safe box by readme :173: pinned, hashed, from the mirror, reviewed.
- Kept for safe-box packages, for build tasks (no downloads while building) and for the image.

**C18. Secrets held by core in P17.** The SMTP app password (FN12) and the .tbk1 backup secret (FN32) move into sbox (readme :172). The private CA is NOT moved: sbox generates a new, name-constrained CA, and the old key in trader-vps is shredded (ATK-20). The portal leaf is renewed through the sbox.sock verb tls.portal_leaf (root peer, 4.4; PC2-08), and sbox renews sbweb's own leaf itself. Core gets an X25519 PUBLIC key for backups.

**C19. One-tap rollback versus P17 :606 (typed version string).** Rollback to the PARENT release becomes a risk-reducing action with one confirmation, from the e-mail link, the safe-box page or the portal. Activating a non-parent release stays typed, on the safe-box page only.

**C20. Shadow windows.** Report 4: CORE needs 24 h live. Report 1: 72 h replay plus 2 h live. RESOLUTION: 72 h REPLAY of the core input journal (it covers day rollovers in minutes) plus at least 2 h live tail for CORE; 24 h replay plus 30 min live for CORE_PROCESS. Report 4's exercise-coverage rule is added to both.

**C21. uids and addresses.** The reports collide: 1007 for safebox/fetch; 172.31.2.2 for sbox and for the workshop. Resolved in table 4.1:
- sictl 1007 (vps); sbox 1010, sbgk 1011, sbweb 1012, sbtest 1013 (trader-sbox); attestd 1120 and runners brn-<id> 1131-1139 (trader-brain); workshop 1201-1206, 1210-1214, 1221-1226.
- trader-sbox 172.31.2.2/24; trader-workshop 172.31.3.2/24 (172.31.0.3 and 172.31.9.x are taken by MV and the P0 probe).

**C22. Manual book.** Reports: a device signature per order in portal JS (still forgeable by a hostile portal); 20 a day; 20 an hour with no signature. RESOLUTION:
- MANUAL risk-increasing orders pass only during a MANUAL SESSION that he opens on the safe-box page (60 min, renewable), for the venues and at most 5 symbols he picks (ATK-19). At most 20 risk-increasing manual orders an hour, and an instant receipt e-mail for each. During a CORE canary they use the canary size (G16).
- Reductions and closes of manual positions always pass. Q10.

**C23. The P5 AMENDMENT 1 WebSocket API order path.** A logged-on Binance session.logon, OKX or Bybit trade socket is a bearer trading capability. NOT built in core; a later safe-box candidate (his tap).

**C24. FN12, "untrusted text never interpolated", versus his "plain-Arabic summary of what changed".** One labelled AI-summary slot, written by the independent reviewer and passed through the safe-box sanitizer (4.17), only on the CORE deployment e-mail and the weekly report. Safe-box approval cards carry no AI prose at all (ATK-08). Every fact comes from fixed templates with closed schemas.

**C25. Kraken (row :174) versus reports covering three venues.** Kraken is the fourth venue in every safe-box table. Its rows (paths, signer, private WebSocket, permission read, constants, guard inputs) come from kr-design and are inserted as section 6.D KRAKEN ROWS (round 2); where 6.D and any other text of this plan disagree on Kraken, 6.D wins. Until KR15 builds them, the guard refuses every Kraken write (fail closed) and the rest proceeds.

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
- SAFETY: sbox (categorical guard refusals by the cited-snapshot rule, unprotected positions, release-attributable backstop firings and liquidations (4.5 attribution rule), SBOX_UNSTABLE). sbox publishes its decision as release_suspect {release_id, trigger, at_ns} in its status answer and in GuardFacts; trader-release polls it every 5 s and rolls back with sbgk's parent token (QR2-07, PC2-23). A GUARD_MODEL_DRIFT ticket goes to the safe-box queue;
- PERFORMANCE and GAIN: sictl (bot-changeable; worst case it fails to roll back a slow loser, bounded by the ceilings).

**C31. The judge code.** Report 4 extends scripts/linux_gate.py with a judge mode. A bot-changeable judge could be weakened. RESOLUTION:
- The router judge (the bench) is safe-box code: trader_safebox/bench/, with the same step list and GREEN contract as linux_gate leg (a).
- Its shared pieces (snapshot, PytestRecorder, observe/compare, fingerprints) move there.
- scripts/linux_gate.py imports them (scripts/ is not trader*), so one definition of GREEN exists.
- The bench runs from the ACTIVE safe-box release installed in /opt/sb-active, never from the candidate; the safe-box judge never imports candidate code; and a SAFE_BOX candidate is judged once more inside trader-sbox before its install (4.13).

**C32. Mirror fetcher.** Proposed in vps, in the brain container and in the workshop. RESOLUTION: in the workshop (uid 1211). The workshop already has PyPI egress for the mirror, and it holds no trading secret. The mirror treats fetched wheels as zip data and never imports or runs them; candidate code never shares its egress (job namespaces, 4.1).

**C33. Number of open positions.** RESOLUTION: 10 in total over all venues, counted as distinct venue-symbol pairs (P4 AMENDMENT 7 "open positions at most 10 (unchanged)"; report 1; QR-20). Q9.

**C34. SI on at GO LIVE (report 1) versus a PAPER rehearsal first (reports 3 and 5).** Both:
- SI28 rehearses before GO LIVE in two legs: SI28-F runs CORE canaries against a rehearsal sbox on loopback fakes (sbox cannot judge a PAPER canary, CA-07); SI28-R runs LIGHT, SERVICE and one SAFE_BOX release on PAPER on the router. It uses the REHEARSAL policy profile, so no production timer gates GO LIVE (CA-08).
- After GO LIVE: fixes at once; performance claims after 7 days of baseline.

========================================================================
## 4. ARCHITECTURE
========================================================================

### 4.1 Where everything runs (router CCR2116, RouterOS containers, nvme1 only)

**Containers.** The sum of the memory maxima is 13.0 GiB: P17's rule is at most 13 of 16 with the local model off.

| Container | Address, bridge | Memory high/max | Secrets it holds | Processes (uid) |
|---|---|---|---|---|
| trader-vps (existing) | 172.31.0.2 | 5 / 6 GiB | NONE after SI9 (no TRADER_VAULT_KEY env, no fd 3, no key id, no SMTP password, no CA key, no listenKey) | supervisor 0; trader 1000; core 1001; portal 1002; deploy 1003 (trader-release); scout 1004; lab 1005; tape 1006; **sictl 1007 (NEW, the SI controller)** |
| trader-brain (existing) | 172.31.1.2 | 3 / 4 GiB (6/7 with the local model) | the decision CLIs' sign-ins only, in /home/ai/<id>, writable only by ai-<id> | supervisor 0 (image code; it also spawns every decision CLI through a root helper); **attestd 1120 (NEW, safe-box code, 4.7)**; runner brn-<id> 1131-1139 (bot code, NEW uids; unchanged tool lockdown); ai-<id> 1101-1109, used ONLY by CLI processes the supervisor spawns. No bot-written code ever runs as ai-<id> |
| **trader-sbox (NEW, ROLE=sbox)** | 172.31.2.2/24, gw 172.31.2.1, own bridge br-sbox | 0.625 / 0.75 GiB (ESTIMATE, MX-2; SI10 measures) | tvk1 (RouterOS env, only here); every exchange secret; SMTP app password; the private CA key; approval key; backup secret; his anti-phishing phrase | supervisor 0; **sbox 1010** (vault, signers, gate, guard, relays, mailer, consent); **sbgk 1011** (classifier, tripwires, policy, release tokens); **sbweb 1012** (the safe-box page on tcp/844); **sbtest 1013** (runs a safe-box candidate under the judge before its install, 4.13) |
| **trader-workshop (NEW, ROLE=workshop)** | 172.31.3.2/24, gw 172.31.3.1, own bridge br-workshop | 1.875 / 2.25 GiB | the coding CLIs' sign-ins; the bench verdict key | supervisor 0; coder@claude 1201, @codex 1202, @gemini 1203, @copilot 1204, @grok 1205, @kimi 1206; **bench 1210** (the judge); mirror 1211 (package fetcher); shadow-inc 1212; shadow-cand 1213; signin 1214 (the ForceCommand account for his CLI sign-ins, SI19); testrun-1..6 1221-1226 |

- Rule MX-1 for the local model. With the local model enabled (trader-brain 6/7), the maxima would exceed 16 GiB, so:
  - sictl starts no workshop job while the local model is loaded;
  - the brain supervisor does not load the model while a workshop job runs.
  - Real use then stays within budget. How RouterOS treats over-committed maxima is UNVERIFIED (U3).
- Rule MX-2, the trader-sbox budget (ATK-04, PLAT-08, ATK-08):
  - sbox itself has no cap; SI10 measures its peak.
  - sbweb RLIMIT_DATA 64 MiB; the sbgk parent RLIMIT_DATA 48 MiB; MALLOC_ARENA_MAX=2 for both. RLIMIT_DATA, never RLIMIT_AS (arena reservations count there). RLIMIT_DATA counts every private writable mapping, glibc thread stacks included: each thread gets the RLIMIT_STACK soft limit, 8 MiB by default, so at 64 MiB the 7th thread fails (E32; PC2-05). sbweb and sbgk therefore call threading.stack_size(1 MiB) before any thread starts; the main thread's RLIMIT_STACK is not changed. Each cap is the SI10-measured VmData peak + its maximum thread count × 1 MiB + 25%, never less than 64 MiB (sbweb) or 48 MiB (sbgk). The supervisor sets sbgk's soft limit to 48 MiB and its hard limit to 128 MiB, so the classify child can raise its own soft limit to 128 MiB (an unprivileged process cannot raise its hard limit).
  - At most ONE heavy child at a time, under flock /run/sb-heavy.lock: the classify child (128 MiB, 4.9), the safe-box install (pip and selftest, 192 MiB, only under UPDATE_HOLD), or the safe-box judge re-run (judge 96 MiB plus the candidate child sbtest 224 MiB, only under UPDATE_HOLD).
  - The measured sbox peak + 64 + 48 + 16 (supervisor) + the largest heavy child (320) must stay at or below memory-high. If SI10 shows it does not, trader-sbox's high and max grow and trader-workshop's shrink by the same amount, so the total of the maxima stays 13.0 GiB.
  - Memory-high stays as the soft brake. **Unreclaimable memory (UM)** of a container (PC2-03, E31) = memory.current − active_file − inactive_file − slab_reclaimable, from the container's memory.stat; where memory.stat is not visible (U3), UM = the sum of RssAnon + RssShmem in /proc/<pid>/status over the container's processes. Page cache is never an alarm: with no swap the kernel reclaims it at memory-high, so memory.events 'high' counts are expected for any container that writes files, and they are only logged.
  - A memory alarm of trader-sbox (URGENT e-mail plus AUTO_FREEZE, 4.16) is set when UM stays above 85% of memory-high for 5 min, when memory.events oom or oom_kill increases, or when memory.pressure 'full avg60' is above 1% where that file exists. A 'max' count is an alarm only while UM is also above 85%.
  - Writers keep cache charges off the hot paths: the sbox journal, the CIJ writer, the tape writers and the sbox.db WAL checkpoint call posix_fadvise(POSIX_FADV_DONTNEED) on the byte range already made durable by each fdatasync (journal every 1 s; CIJ and tape every 64 MiB written); the supervisor's staging copy and the install unpack do the same after each 8 MiB chunk.
  - RouterOS terminates the whole container when memory-current exceeds memory-max (DOC help.mikrotik.com Container page), so nothing inside it relies on an in-container restart for that case; RouterOS restarts the container (below).
- uids are unique across all containers. Cross-container sockets and shared-folder groups assume identical uid and gid maps (brain P0, BR-O1; the result is recorded as E24). Peer authentication has three variants chosen from that result: PA-1 (identical maps, SO_PEERCRED), PA-2 (P0 shows the overflow uid 65534: pinned per-peer keys) and PA-3 (connect fails: TLS with pinned client keys). See 4.4.
- RouterOS settings for both new containers (PLAT-15): start-on-boot=no (P17 C24, because of the nvme1 latch), restart-policy=on-failure, restart-interval=30s, no restart-max-count, stop-signal 15, stop-time 20 s, logging=yes, memory-high and memory-max as above.
  - trader-sbox also gets healthcheck-cmd=/usr/local/bin/trader-sbox-health, healthcheck-interval 30 s, timeout 5 s, retries 3, start-period 60 s, stop-on-unhealthy=no. The script (root, image code) opens no socket (PC2-17): it reads /run/sbox-local/status.json, which sbox writes every 5 s (mode 0644), prints exactly one word (READY, KEY_MISSING, UNRESTORED, HALT or LIVE_OFF, because RouterOS shows the probe output) and exits 0 for each of them; it exits 1 only when the file is missing or older than 30 s (RouterOS judges health by the exit code alone). Whether healthcheck-cmd and /container/shell run inside the container's PID namespace is U26.
  - Value formats are checked with /console/inspect. RouterOS 7.24 has no start-order or dependency property, so the start order is a start-trader.rsc concern (6.C P17 AMENDMENT 3).
- CPU (PLAT-09): containers see 14 cores (ids 2-15, LIVE 2026-10-15). trader-workshop is pinned by RouterOS cpu-list to a subset of BR6's set, default 10-13 (8-13 when SI10 allows 6 shards). Under MX-1 those cores are idle during every workshop job, so cores 2-7 and 14-15 never carry workshop load. Neither BR6 nor this value may change without the other.

**Networks** (per-veth RouterOS rules on each container's own bridge; one ready block per container in the kit; his act):
- **trader-sbox:**
  - egress: tcp/443 to address-list `exch` (the hosts of the four venues); tcp/587 to smtp.gmail.com (FN12, STARTTLS); udp and tcp 53 to 172.31.2.1 only. The container's dns= is its gateway, so the address-list names resolve through the same router cache;
  - the fixed-IP relay (PC2-11), unconditional for every PA variant: first widen the existing local rule so every container bridge stays local, `/routing/rule/set [find where dst-address=172.31.0.0/24 and action=lookup-only-in-table] dst-address=172.31.0.0/16 comment="EXIT: all container bridges stay local"`; then append `/routing/rule/add src-address=172.31.2.2/32 action=lookup table=via-exit comment="EXIT: safe box via tunnel, falls back to main"`, keeping the fallback to main (static-ip R4), so the "relay down" e-mail still leaves. Rules are evaluated in list order; the /16 rule comes before the src rule, so sbox's replies to 172.31.0.0/24-172.31.3.0/24 (PA-3 attest and gate TLS) and its DNS to 172.31.2.1 never take via-exit (the server's TRADER-EXIT drops 172.16.0.0/12 from wg0). The kit uses set on the existing rule rather than place-before, so line order inside the script does not matter;
  - the existing relay rule for 172.31.0.2/32 (static-ip RECOMMENDATION.md:244) is REMOVED in the same kit (do-not-run-before-SI9). After that no bot container ever leaves from 84.8.101.215, so a key captured outside sbox cannot sign from any address the bot controls (ATK-10), and sbox's IP weight pool carries only gate traffic (G18);
  - ingress: tcp/844 only with in-interface=wg-trader and source 10.77.0.2 (phone), or in-interface on the LAN bridge and source 192.168.0.100 (laptop);
  - a packet that arrives from a container bridge with a source outside that bridge's subnet is dropped; there is no srcnat toward 172.31.2.2;
  - no new connections to the LAN, 172.31.0.0/24, 172.31.1.0/24 or 172.31.3.0/24 (except the PA-3 rules when P0 recorded a connect failure).
- **trader-workshop:**
  - container egress, used ONLY by coder@* and mirror 1211: tcp/443 to address-list `vendor-api` (captured in SI19, auth and token-refresh hosts included), plus pypi.org and files.pythonhosted.org; udp and tcp 53 to 172.31.3.1 only (exempt from the router-input drop). This list is BEST-EFFORT, like brain BR2: CDN addresses (Cloudflare, Google Front End, Fastly) serve other tenants, an allowed vendor host also accepts an attacker's own API key, and DNS carries data. It limits coders and the mirror, which run trusted binaries; it is NOT a sandbox for candidate code;
  - dropped: the LAN, WireGuard, router input (except the DNS above), the other containers and every exchange host;
  - ingress: tcp/22 from 192.168.0.100 only, for two ForceCommand accounts: deploy and signin (SI19).
  - **Job namespaces (sandbox, safe-box item 4; ATK-12).** The workshop supervisor (root, image code, holding CAP_SYS_ADMIN in the container's user namespace, E9) starts every process that executes candidate or release code in a fresh network namespace that holds only loopback: testrun-1..6, shadow-inc, shadow-cand, the mutation workers, the J1 tools that run candidate-named code, the bundle builds, and every install of a job venv from the mirror.
    - Order: unshare(CLONE_NEWNET), bring lo up, then setpriv with the rlimits and the FN18 "ai" filter. That filter denies the namespace calls, so the job can neither leave this namespace nor make another.
    - Fail closed: if the namespace step fails, no such job starts and SI stays paused with a T0 ticket. There is no fallback to the container's egress.
    - Pathname Unix sockets keep working across network namespaces (brain PLAN :109).
  - **Coder sessions** run in a private mount namespace that holds only the clone, the CLI install and that coder's own config directory (ATK-09). Other homes, the bench files and the mirror are absent. This protects other homes; the coder's own sign-in is protected by the launch profile (4.14 #5).
- **trader-brain:** unchanged (brain 3.1), plus egress blocks the Kraken hosts; mount link/sbrel read-only.
- **trader-vps:** FN22 minus the relay rule above. After SI9 it leaves only on the home line, where it also keeps the keyless public market data.

**Shared NVMe folders** (the brain.sock pattern).

Rule SF-0 (ATK-17, PLAT-05). Every nvme1 folder mounted into two containers is writable by the root of each. All containers share the uid map 0->32768 (E9; the identical-map rule above), so another container's root holds CAP_DAC_OVERRIDE and CAP_FOWNER over every file there (man 7 user_namespaces), and every container's root is the same host uid. Modes and groups separate NON-root uids only.
- Each folder is mounted rw only in the container that writes it, and with RouterOS mode=ro everywhere else (DOC manual.mikrotik.com/docs/7.24 container/mounts: "mode: rw | ro | rw,noexec | ro,noexec"; P17 FN18 already uses rw,noexec).
- A ro mount is NOT a boundary against that container's root, which can claim any uid and may be able to remount (U3, checked by C-SB14). connect() on a pathname socket still works on a ro mount.
- So a process in a more trusted container treats a shared folder's contents as hostile input, and nothing a trusted component executes or trusts as an anchor (code, frozen tests, keys, the repository of record) is ever read from a shared folder without rule SF-1.

Rule SF-1, implemented once as safe-box code (trader_safebox/fsio.py, frozen tests) and copied by image code:
- flat folders; names match a fixed regex per folder (for example `sib_[0-9A-HJKMNP-TV-Z]{26}\.(bundle|cert|verdict)`); any other entry is ignored and logged as SECURITY_EVENT;
- READ: dirfd = open(folder, O_RDONLY|O_DIRECTORY|O_NOFOLLOW); fd = openat(dirfd, name, O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC); fstat must show S_ISREG, st_nlink == 1 and st_size within the per-kind cap; read once into memory, or into a 0600 staging file on the reader's PRIVATE filesystem; verify the signature or hash on that copy and use only that copy;
- WRITE: a temp name with O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW in the same folder, fsync, then renameat over the final name (rename replaces a planted symlink instead of following it). Readers trust no written file without its signature.

| nvme1 path | Mounted at; writer (rw) / readers (ro) | Contents |
|---|---|---|
| link/sbox | /run/trader-sbox; rw sbox / ro vps | sbox.sock (server sbox) and sbgk.sock (server sbgk), for the vps peers of 4.4 only. Sockets 0666; the peer is checked at accept (4.4). sbweb never uses this folder |
| link/attest | /run/trader-attest; rw sbox / ro brain | attest.sock (server sbox; peer attestd 1120 only) |
| link/sbrel | /run/trader-sbrel; rw sbox / ro brain | the active safe-box release's attestd files, with their signed statement (4.7) |
| link/si | /run/trader-si; rw vps / ro workshop | si.sock (server sictl; peer bench 1210 only) |
| si-feed | /data/si-feed; rw vps (core 1001, a hostile writer for its readers) / ro workshop (shadow uids, group sifeed 0640) | the core input journal (CIJ), kept under the storage governor (4.12) |
| si-out | /data/si-out; rw workshop (bench) / ro vps (deploy, sictl) and sbox (sbgk) | bundles, SI-CERTs, bench verdicts, signed git-bundle exports of the repository of record |
| si-release | /data/si-release; rw sbox (sbgk) / ro vps (deploy) | signed activation, promote and rollback tokens; a read-only copy of sbgk's public key |
| sb-inbox | /data/sb-inbox; rw workshop (bench) / ro sbox (sbgk and the root supervisor) | safe-box bundles awaiting his approval. Never mounted in trader-vps |
| sb-active | /data/sb-active; rw sbox (root supervisor) / ro workshop (root supervisor) | the active safe-box release archive and its signed statement (4.13), from which the workshop installs its judge |

- The repository of record (/data/si/repo.git) lives on the workshop's PRIVATE data mount (ATK-17). trader-vps receives signed git-bundle exports in si-out.
- Every reader in another container uses SF-1 on every row above.

Rule SF-P, private state (PC2-02). Every container takes a new root-dir per image version (brain BR5, LX :764, P17 :1720), so nothing that must survive an image import may live on the root filesystem:
- trader-sbox: `/container/mounts/add list=sbox src=nvme1/sbox/data dst=/data/sb` (rw), root-dir=nvme1/sbox/root-<ver>. Everything in 4.18 (the vault, sbox.db, the journal, the trust pins, the slots and STATE, the sv high-water mark, the consumed approval ids, the staging copies under /data/sb/staging) lives on it. /run/sbox-local, /run/sb-heavy.lock and the tmp files stay on the root-dir.
- trader-workshop: `list=workshop src=nvme1/workshop/data dst=/data/si` (repo.git, the mirror, sessions, shadow, logs, and the bench key under /data/si/keys at root 0400) and `list=workshop src=nvme1/workshop/home dst=/home` (the coder and signin homes with their CLI sign-ins); root-dir=nvme1/workshop/root-<ver>.
- Neither src sits under a folder mounted in another list; parameters are checked with /console/inspect (the BR3 form list= src= dst=, no name=).
- Start rule: the supervisor checks /proc/self/mountinfo before anything else. If /data/sb is not a separate mount, sbox goes STUCK with health word UNRESTORED and an URGENT e-mail. sbox never creates a vault, sbox.db, pins.json or STATE by itself: the first and only initialisation is the root wrapper `trader-safebox init` in the SI9 session, which imports the moved vault (SI9 step V4) and writes into the vault, under tvk1, a binding record {sbox_db_genesis_sha256, pins_sha256, state_id}. On every start these are STUCK, never a re-initialisation: TRADER_VAULT_KEY present and /data/sb/state empty; the vault missing; sbox.db missing or its genesis not matching the binding; pins.json not matching the binding. While STUCK on an empty state, sbox signs nothing and serves only root.sock's `trader-vault import-legacy`, `trader-safebox init` and `trader-safebox restore`. The same rule holds for the workshop: an empty /data/si while sbox holds a bench-key pin gives SI FROZEN, never a new key.
- Backup: sbox makes its own sealed export (the vault, sbox.db, the journal heads, STATE, the pins, the high-water mark and the consumed ids), encrypted with HKDF(tvk1) and pulled like .tbk1; a restore runs only through `trader-safebox restore` at the root shell plus his act on the safe-box page (6.C FN32).

**Key path.**
- RouterOS env TRADER_VAULT_KEY moves from trader-vps to trader-sbox (his act in the SI9 kit, steps V1-V8 of SI9, PC2-10).
- The vault FILE moves too: the kit mounts the old /data/vault read-only into trader-sbox once (list sbox-import), `trader-vault import-legacy` copies it under the vault flock, verifies every record with tvk1 and prints only key ids; the one-time mount is then removed. The trader-vps copy is retired only after the SI9 acceptance (recon MATCH through the gate) by the image command `trader-vps-retire-vault`.
- The sbox entrypoint copies and unsets it exactly as LX L9 does, and the sbox supervisor passes it on fd 3 to sbox only.
- The root wrappers `trader-vault ...` run in trader-sbox (`/container/shell trader-sbox`).
- The trader-vps entrypoint exits 78 if TRADER_VAULT_KEY* is in its environment (the brain container's rule, E14). A running container keeps the key in /proc/1/environ, so trader-vps is re-created from the new image in the same visit (SI9 V6), and the image command `trader-vps-check-nokey` (prints only OK or FAIL) is C-SB2 on the router.

### 4.2 Trust model

**Trust anchors.** They change only by his approval, his RouterOS act or an image he imports:
- the safe-box release (package trader_safebox, its venv and lock), including attestd and its decision-CLI launch profiles (data/deciders.toml) and the verb and peer tables (data/peers.toml);
- the frozen suites (tests/safebox, tests/invariants);
- the SI policy, the classifier, the tripwires, the coder launch profiles and the coders' managed-settings file;
- the images (supervisors, entrypoints, trader-release, seccomp, the brain spawn helper, the workshop sign-in wrapper);
- RouterOS;
- his mailbox, his paired phone and his anti-phishing phrase.

Everything else is automatically changeable. It is treated as possibly buggy and, in the worst case, hostile: a prompt-injected coder whose code also passed another vendor's review.

**Guarantees that hold even if all non-safe-box code is hostile.** They are bounded by a kernel or container escape (see below).
- **SG1.** Core, portal and brains hold no secret. trader-workshop holds no trading secret: only the coder sign-ins, unreadable from coder tools (4.14 #5) and never forwarded (F5 exit scan), and the bench verdict key. Signed bytes, signatures, logged-on exchange sessions and the Binance listenKey never leave sbox.
- **SG2.** No request reaches an endpoint outside the allow-list, and no write is sent as a read (gate.read is GET-only, 4.4). There is no spot path, no transfer, no withdrawal, no batch or cancel-all, and no account or position-mode change except toward the required modes while flat.
- **SG3.** No risk-increasing request breaks his ceilings, his liquidity floor or his slippage band, as computed by sbox from its own reads (GR-1). The residuals, stated with numbers:
  - a GAP through the stop. Under ISOLATED margin (G4, G15; add-margin is refused, 4.6, and leverage writes are flat-only, G15) a gapped position loses at most its isolated margin plus the liquidation fee. G7 only caps the leverage (L ≤ 50 and L ≤ floor((1 − 4d)/(4d + m_eff))), so the isolated margin is at least W (4d + m)/((1 − 4d)(d + 2f_v + a)); with the cap and integer L that is 3.1 to 4.3 × W for d from 0.2% to 3%, and 4.8 × W at d 0.1% (QR2-13). Example: E_v 200, step 10%, d 1%, L 21: notional 1,518, margin 72.3 USD (36% of E_v). G9 admits two per venue, so one gap event can cost 72% of a venue. The program may also open at any LOWER leverage (chosen while flat), and G9 bounds only the stop risk, so two top-step positions can hold the whole venue as margin: at d 1% with L 15 or lower, and even at G7's highest L when d ≤ 0.08% or d ≥ 4.5%. Without G9g one gap event could therefore cost up to the whole of every venue. With G9g ON (Q23, default ON, his to switch off) the total 40% holds even if every stop gaps; the per-venue daily and drawdown ceilings do not, and one venue can still lose all of its own balance;
  - the part of one funding payment above φ_s (the larger adverse of the predicted and last settled rates, 4.5) at T_f − 300 s (B3);
  - under Q24 = USD, a coin pool's own revaluation: a COIN-M long that stops out costs the exchange W plus the coin wallet's own fall to the stop (0.0025 BTC, 15 BTCUSD at 80,000, stop 79,200: W 19.95 = 10%, USD loss 21.80 = 10.9%). G9 reserves that coin part to the lowest stop (K_p, 4.5 A_v); with no trade at all a coin fall can still take that exchange past its daily and drawdown ceilings, because GR-1 bounds only what requests add (QR2-15);
  - a resting entry that fills during a venue IP ban from any cause stays without protection until the ban ends; its loss is bounded by its isolated margin plus the liquidation fee, the same class as the gap residual, and G9g covers it (PC2-01).
- **SG4.** Without his act on the safe-box page, none of these can happen: loosening his numbers, starting or restarting LIVE, clearing a human-only stop, changing the safe box. Every human-act verb is served only on sbox's private socket inside trader-sbox (4.4), so root in trader-vps cannot reach it.
- **SG5.** Withdrawals stay locked. A withdrawal or transfer permission seen on any key blocks every risk-increasing request on every venue.
- **SG6.** No AI-book entry or increase happens without ATTESTED brain authority: FINAL and RISK answers produced by the pinned CLIs of two distinct vendors, run and hashed by safe-box code (attestd, 4.7), with the stored charter core first in their system text, and no attested RISK veto ignored (4.7 rule 4).

**Guarantees only against BUGS:**
- sizing below the ceilings, working limits, depth share, exact liquidation, reconciliation quality and trade quality;
- that the brains were given honest prompts. A hostile core could coerce the brains into a decision inside the authority scope.

**What cannot be guaranteed, stated plainly:**
- A bad change can lose up to his ceilings (more in a price gap, SG3) before the canary or rollback stops it.
- Tests cannot prove code safe, and code can detect a test or shadow run. No judge can stop code that behaves differently in production; the safe-box approval card says so.
- Isolation is kernel-level (uids, namespaces, seccomp) on kernel 5.6.3, and every container's root holds every capability inside its user namespace. A kernel or container escape breaks it. No hardware key store is reachable (UNVERIFIED).
- Root in trader-brain reached through a kernel bug from runner or CLI code can forge attestations; a hostile core can still steer the brains through its prompt.
- Root in trader-workshop reached through a kernel bug can read any coder sign-in and forge a bench verdict. A forged verdict still has to pass sbgk's re-classification and TW1-TW11 on the bundle bytes, an attested APPROVE from another vendor, the sbox canary and GR-1; SAFE_BOX releases are judged again inside trader-sbox (4.13).
- G18 holds only while sbox's egress IP carries no traffic that bypasses the gate (the 172.31.0.2 relay rule is removed in SI9, 4.1).

### 4.3 Packages and files

**Safe box: package src/trader_safebox (class SAFE_BOX).**
- It has its own lock, deps/locks/safebox.lock: the stdlib plus cryptography 50.0.2 (with cffi 2.1.1 and pycparser 3.0) and websockets 17.2.
- It runs from its own root-owned venv /data/sb/releases/<sv>/venv, hash-checked at every start and started with `python -I`.
- It imports nothing from trader*.
- Size ESTIMATE: 7,500-10,000 lines including bench, si and attestd; the hot path (sbox) is about 5,500.

| Path | Content |
|---|---|
| wire.py, codes.py | the sbox.sock, web.sock and sbgk.sock frame schemas v1; GUARD.* codes (the _RACE codes included) |
| fsio.py | rule SF-1 (safe reads and writes of shared folders) |
| data/peers.toml, data/egress.toml | the verb and peer matrix of every socket and sbox's egress hosts, as data that sbgk diffs (4.4, 4.9) |
| vault/ | the LX L6 file vault (format, fd-3 intake, flock, rotate); the sealed intake (ECDH P-256, HKDF, AES-GCM as MV 4.6); key generation (Binance Ed25519, Bybit RSA-2048) |
| sign/ | Binance Ed25519; Bybit RSA-2048 PKCS#1 v1.5 SHA-256 (HMAC fallback); OKX HMAC-SHA256 with the passphrase; Kraken HMAC-SHA512 over SHA-256 (the path is signed); WebSocket auth payloads |
| venues/ + data/allowlist/{binance,bybit,okx,kraken}.json | endpoint rows, parameter schemas, canonical request builders |
| gate/ | the sbox.sock server with admission control and the peer modes PA-1/PA-2; web.sock, root.sock and gk.sock; a stdlib http.client TLS sender (single-use write connections, a GENERAL and a PROTECT spare per write host, sender pools, no automatic retry); the G13 buckets and G18 weight lanes; exchange clock estimators; the journal; sbox's own listenKey; the private WebSocket relays of all four venues; attest.py |
| guard/ | rules.py (GR-1, pure, Decimal); cover.py (VALID_STOP, cover, S*_pos); accounting.py (A_v, GV-0); view.py (its own signed reads and streams); market.py (its own public mark, funding and ticker view, in its own thread, with the bounded incremental decoder of 4.4); nav.py (the guard's own E_v-basis NAV ledger, 4.5 HWM_v); leverage.py (L_g and the tier tables); authority.py; latches.py; steps.py (per-venue climb ladders); backstops.py (B1-B4); canary.py (with the drill set) |
| consent/ | LIVE consent (with the ceiling-hash rebinding), HALT, venue_switch records, manual sessions, the ceiling store, the charter-core store, permission states |
| mail/ | the SMTP sender (replaces P17 notify/smtp.py); mail identity; closed Arabic templates; the budgets; the sanitizer |
| approve/ | approval fingerprints; devices, pairing and the anti-phishing phrase; the sbweb server (asyncio TLS, 4.8) and its frozen static assets; tls.py (the portal and sbweb leaf profiles, PC2-08) |
| attestd/ | the decision-CLI attestor that runs in trader-brain as uid 1120, with data/deciders.toml (4.7); installed there from link/sbrel |
| si/ | classify.py and classify_child.py, data/paths.toml, tripwires.py, ratchet.py, pins.py, data/policy.toml, data/policy_rehearsal.toml, data/metrics.toml (the hard-guard metrics only), mirror.py, data/coders.toml, shadow_compare.py, data/review_checklist.txt, data/injection_patterns.txt |
| bench/ | the router judge: snapshot, PytestRecorder, observe/compare and fingerprints (moved from scripts/linux_gate.py); shards; the flake rule; the pause point; the judge child for safe-box candidates; the TASK renderer (task.py); the mutation driver; the bundle builder; SI-CERT |
| ledger.py, selftest.py, sbx.py, gk.py, web.py | the sbox.db hash chain; the start self-test; the three entry points |
| data/MANIFEST.toml | the sha256 of every safe-box file, every frozen test file (with its kind INVARIANT or PIN and its bound data) and every safe-box lock row |

- tests/safebox/ has its own pytest.ini. Its frozen files are listed in MANIFEST.
- tests/invariants/ holds the frozen core invariants, which run against candidate code (section 6).

**L0 (pure, automatic tier),** in src/trader_domain:
- guard_wire.py: the mirror of wire.py, with a parity test in tests/safebox;
- risk_ceilings.py: CeilingKey, CeilingView, GuardFacts and the pure fence functions fence_form, fence_risk, fence_funding and fence_leverage, plus paper_guard_facts;
- si_model.py, si_metrics.py, si_selection.py, si_shards.py, si_verdict.py, si_promotion.py;
- release_model.py, extended with the SI states.

**Application layer (automatic tier):**
- src/trader/adapters/base/sbox_client.py: SignedVenueClient (VenueWrites and VenueReads over sbox.sock), GuardFactsSource, CeilingSource, and the AuthorityRegistry client;
- src/trader/sys/service/cij.py: the core input journal writer, plus the `--mode shadow` entry;
- src/trader/si/ (sictl), with src/trader/si/data/metrics.toml (the non-hard-guard metric catalogue);
- src/trader_dash/routes_si.py and static/si.*;
- scripts/si_graph.py.

**Image (class IMAGE: the lead builds it, he imports it):**
- the deploy/router entrypoint and supervisor tables for ROLE=sbox and ROLE=workshop;
- the trader-brain supervisor's CLI spawn and fd-handoff helper and the link/sbrel reader;
- the workshop sign-in wrapper and its ForceCommand account;
- the trader_release.py SI verbs;
- routeros/sbox.rsc and workshop.rsc, and the start, stop and watch script edits.

### 4.4 The signing gate and the sockets

**Admission control** for sbox.sock, sbgk.sock and attest.sock (ATK-04):
1. **The peer is checked at accept.** sbox reads SO_PEERCRED when it accepts a connection. A uid with no verb in the peer matrix is closed before any byte is read; a SECURITY_EVENT is recorded once per uid per minute, with a count.
2. **Connection quotas per uid.**
   - sbox.sock: core 1001 at most 6; portal 1002 at most 2; sictl 1007 at most 2; deploy 1003 at most 1; root at most 1; total at most 12.
   - sbgk.sock: deploy at most 1; sictl at most 1. attest.sock: attestd 1120 at most 2.
   - A connection over quota is closed at accept.
   - sbweb reaches sbox on web.sock inside the container, outside these quotas, so STOP and his acts on the safe-box page always work (SI8 load test, PC2-05).
3. **Framing.** A 4-byte length prefix. Every inbound request is at most 64 KiB (replies keep SI5's response caps); a request over the limit closes the connection before any allocation. A frame must complete within 1 s of its first byte. Idle connections close after 300 s; a connection holding any subscription (guard.facts or stream.attach) answers a ping every 30 s instead (PC2-21). Requests carry a request id, so one connection can hold several subscriptions and requests in flight; core uses one subscription connection (its four stream.attach and its guard.facts) plus up to 5 request connections. Worst-case inbound buffering is 15 × 64 KiB, under 1 MiB. sbox sets RLIMIT_NOFILE 1024 and keeps at least 900 descriptors free for outbound connections, streams and the journal.
4. **Backstops never wait on the socket server.** The guard view, the backstops, the relays and the mailer run in threads that never wait on the socket server, with their own reserved outbound connections. Backstop writes go ahead of every gate.write.
5. **Listen after protect.** After any start, sbox opens sbox.sock and sbgk.sock only after all of these: (i) every venue is RESTORED or marked unreachable (4.5 GV-0); (ii) every journal row in state SENT or UNKNOWN is resolved by client id; (iii) every own position without whole VALID_STOP cover at S*_pos (read from sbox.db table s_star, 4.18) has a VALID_STOP placed at S*_pos as role gps, or a reduce-only close if the mark is already through it (no wait in this phase, because core cannot place stops while the socket is closed; QR2-09); (iv) B2 has run if a drawdown or total latch is set.
6. **Latch SBOX_UNSTABLE.** Two unclean sbox exits or container restarts within 10 min refuse risk-increasing requests on all venues for 1 h, fire rollback trigger S1 against the active program release, and send an URGENT e-mail. It counts as a guard latch for G17 (every ladder) and clears automatically after the rollback plus 1 h with no unclean exit; no tap is needed.

**Peer authentication variants** (PLAT-07), chosen from the P0 result (E24). P0 is a precondition of the SI9 and SI14 kits, not of SI0 or SI5.
- **PA-1** (identical uid maps): SO_PEERCRED per connection, as above.
- **PA-2** (P0 shows the overflow uid 65534): the same pathname sockets, no network change.
  - Pins come from image code with no act of his (ADV-12; PC2-13).
    - **Keys.** Each container's image entrypoint (root, image code) creates every peer key before any peer process starts: trader-vps for core, portal, deploy, sictl and root; trader-brain for attestd. Each private key is written 0600 to that peer's home on the container's persistent /data volume, so image imports and re-creation keep it. The public keys go into one root-owned offer file per container, /data/<container>/peers.pub (root 0644, in a root 0755 directory that no peer uid can write), because under PA-2 sbox sees every file as uid 65534 and cannot check its owner. The bench uses its existing ADV-12 bench key for the si.sock handshake.
    - **Pinning.** The trader-sbox supervisor reads each offer file with SF-1 and pins every entry into /data/sb/trust/pins.json at the first start of trader-vps and trader-brain (SI9 acceptance), and the bench at the workshop's first start (SI14 acceptance, as ADV-12 does), in every case before any SI-written code is deployed. It sends one receipt e-mail listing the peer ids and the first 8 hex characters of each fingerprint, asking nothing.
    - **sictl's copy.** sictl pins nothing itself. The supervisor exports a statement {kind PEER_PINS, entries, seq}, signed with the approval key, to si-release; sictl verifies it against the approval key pinned at first use in trader-vps (4.8 trust pins) and refuses a lower seq.
    - **A changed key** is refused at the handshake: that peer is refused, SI freezes and he gets an e-mail. Re-pinning is only the lead's `trader-safebox trust-repin`, in the same session as the image import or volume restore that changed the key.
  - Each connection opens with a 32-byte server nonce; the peer signs nonce || socket path || peer_id, and the connection is bound to that peer_id for its life. The matrix is keyed by peer_id. root keeps halt, venue.stop and status through a root key made by the image entrypoint.
  - Cost: one Ed25519 verify per connection (about 30 us on the laptop, E22); nothing per frame.
- **PA-3** (connect fails): TLS 1.3 with the same pinned client keys on 172.31.2.2:8450 (sbox, sbgk), :8451 (attest) and 172.31.0.2:8452 (si.sock), with exact forward rules in the kits (172.31.0.2 to 172.31.2.2 tcp/8450; 172.31.1.2 to 172.31.2.2 tcp/8451; 172.31.3.2 to 172.31.0.2 tcp/8452).
- Under PA-2 or PA-3, cross-container reads use other-readable modes (0644 files, 0755 directories); writes stay owner-only; every cross-container artifact is verified by signature (SF-1). si-feed then becomes readable by every workshop uid (Q26).

**sbox.sock** serves the vps peers only (ATK-01):

| Verb | Peers | Effect |
|---|---|---|
| gate.write {request_id, venue, segment, endpoint_id, params, client_id, intent_id, envelope} | core 1001 | allow-list, guard, journal row (write(2)), sign, send on a single-use connection. Answers: SENT {status, rate headers, body, sign_ts}; REFUSED {GUARD code, kind, retry_after_ms for race kinds} with zero bytes sent; NOT_READY {CLOCK}, retryable (4.5 fail-closed table); or FAULT {phase CONNECT, WRITE or READ}. Core may keep up to 16 gate.write frames in flight over its connections |
| gate.replace_stop {venue, cancel_client_id, new_stop, envelope} | core | moves protection (G14 (6)) |
| write.status {client_id, tx2_boot_id} | core | NEVER_SENT, SENT {status, body} or UNKNOWN, read from the journal. NEVER_SENT is answered only when tx2_boot_id equals the current kernel boot id (/proc/sys/kernel/random/boot_id). After a host restart unsynced journal rows may be lost, so a client id with no row answers UNKNOWN (PLAT-13) |
| gate.read {venue, segment, read_id or path, params} | core | sbox builds the request itself: method GET, params in the query, empty body. The method never comes from the caller and never from a WRITE row. The only non-GET reads are exact READ rows with closed schemas (today only Kraken POST /derivatives/api/v3/orders/status, cliOrdId or orderId). An endpoint_id that names a WRITE row, or a non-GET read that is not an exact READ row, is REFUSED GUARD.ALLOWLIST with zero bytes (categorical: SUSPECT, GUARD_DISAGREE and an e-mail). Costed and capped by G18 (CORE lane); at most 4 frames in flight per peer (ATK-02, ATK-05) |
| stream.attach {venue} | core | the inbound frames of the private streams sbox owns on all four venues, the Binance user stream included (ATK-21). Core never receives a listenKey |
| authority.register {ref, kind, call_ids, episode_id} | core | checked against the attestation ledger (4.7) |
| guard.facts (subscribe) | core, portal, sictl | GuardFacts, pushed every 1 s and on every change, each carrying facts_seq and its sha256 |
| guard.leverage_bound {venue, symbol, qty, price, side, stop} | core | m_eff, the bracket-table sha256 and L_max, the G7 figure itself (QR2-12), so P4 fences with the guard's exact m and line and never re-derives them |
| ceilings.get, status | core, portal, sictl, deploy (root: status) | reads; status also carries release_suspect {release_id, trigger, at_ns}, which trader-release polls every 5 s (C30) |
| charter.get | core, portal | the stored charter-core text and its hash (attestd reads it on attest.sock) |
| step.request {venue or GLOBAL, ladder, evidence_sha256}; step.lower {venue or ALL, ladder}; step.reset {venue or ALL, ladder or ALL} | core | climb pace (G17): at most one step up per (venue, ladder) per 7 days; one step down at once; reset to the start in the scope of a stop (CA-27) |
| halt | portal 1002, deploy 1003 (his ssh emergency path, P5 C-15), root; core only when it forwards his live.stop or emergency.stop | immediate, risk-reducing (CA-01). sbox records the actor, the source peer and the source verb. HALT clears only by his GO LIVE press on the safe-box page. sbox cannot verify that core or the portal forwarded a real press, so (PC2-22): the HALT e-mail names the source and carries the fixed line "إن لم تضغط STOP أنت، اضغط GO LIVE في صفحة الصندوق"; and a HALT from core or the portal inside the watch window of a release that changed the halt path (CORE_PREFIXES or trader_dash security) is also rollback trigger S1 |
| venue.stop {v or ALL} | portal, deploy, root; core only when it forwards his core.sock venue.stop | sets venue_switch STOPPED; never HALT; never voids the lva_ |
| mail.send {template_id, fields} | core, sictl | a closed schema per template; the subject, the urgency and every link are template constants; budgets (4.17) |
| approvals.list, link.open {kind} | portal | lists pending items; returns the safe-box page URL for an action |
| backup.public_key | core | the X25519 public key used for FN32 .tbk1 exports |
| tls.portal_leaf {csr_pem} | root (the trader-vps supervisor) | PC2-08. sbox checks the CSR signature (proof of possession) and accepts only an EC P-256 key. It IGNORES every subject and extension in the CSR and builds the certificate itself: CN=trader-portal, SAN exactly IP:172.31.0.2 (plus the Q25 name only if Q25 is yes), basicConstraints CA:FALSE critical, keyUsage digitalSignature critical, EKU serverAuth, notBefore now − 5 min, validity 365 days (under Apple's 825-day cap), signed by the name-constrained CA. It returns the leaf PEM and its sha256 fingerprint; at most 1 issuance per 24 h; each issuance sends a receipt e-mail with the fingerprint and notAfter and is recorded in the ledger. sbox records each leaf's notAfter and sends an URGENT e-mail when no request has come by notAfter − 21 days |
- sictl has no halt or venue.stop: no plan text uses them, and a stop raised by bot-changeable code would add a human-only stop beyond readme :179. sictl's protective action is rollback (4.13).
- Peers trader 1000, scout 1004, lab 1005, tape 1006, every brain uid and every workshop uid are closed at accept (rule 1).
- A gate.write from core whose client_id carries a guard role (gps, gfl, gfd) is refused GUARD.ALLOWLIST (categorical). Only trader_safebox/guard/backstops.py mints those roles (CA-16).
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query, a listenKey or a session.
- The verb and peer matrix of sbox.sock, sbgk.sock, attest.sock and web.sock, sbox's egress hosts and the mail identity fields are DATA (trader_safebox/data/peers.toml and egress.toml) that sbgk diffs AS DATA (ATK-08). Adding a verb, a peer, a host outside a venue's pinned domain set or a mail recipient field is LOCKED (4.9).

**web.sock, the human-act socket** (ATK-01). /run/sbox-local/web.sock is in trader-sbox's own root filesystem and is never a mount: directory sbox:sbweb 0750, socket 0660. sbox accepts a peer there only if SO_PEERCRED uid = 1012 AND pid ≠ 0 (pid 0 means the peer is outside sbox's PID namespace). It serves ONLY these verbs. No verb that widens what the bot may do (keys, his numbers, golive, start, resume, others_fine, manual.open, si.unfreeze, si.loosen, sb.approve, release.activate_nonparent, device.add) exists on sbox.sock; halt and venue.stop are risk-reducing and exist on both (PC2-04):
- without a device: pair.start, pair.status, pair.finish (4.8);
- reads, with a device: view {section}, one verb with a closed enum of sections: header (the phrase), golive_package, numbers (current values, with history for old-and-new), approvals, approval {approval_id}, devices, touchpoints (next dates and the 4.8 budget counters), canary, venue {v} (venue_switch, latches, R, equity, T, the staged release), gap (gap_exposure_usd and the gap budget flag). Each section returns a closed schema under SI5's response caps; sbox checks the device cookie itself before answering any section, and never returns header without a valid device;
- protective actions, with a device and one confirmation: halt (actor HUMAN_SAFEBOX; clears only by golive, as on sbox.sock); venue.stop {v or ALL}; si.freeze (sbox records HUMAN_FREEZE and passes it to sbgk over gk.sock, and sbgk enforces it at F10); release.rollback_parent (sbox raises trigger R3 and publishes it as release_suspect in its status answer, which trader-release already polls; trader-release performs it with sbgk.sock rollback.token, always granted for the parent; no new peer and no sbox.sock verb);
- keys: key.check, key.generate, key.begin, key.submit, key.activate, key.cancel, key.selftest, key.disconnect (typed; refused unless the venue is flat with no orders); account.approve {venue, new masked fingerprint} (the G2 baseline);
- his numbers: ceilings.save (including the gap-budget flag guard.gap_budget of G9g), limits.save, mail.recipient.save, charter.approve, charter.reject;
- trading: golive; start {v or ALL}; resume {trip}; others_fine (G2); manual.open {venues, symbols};
- the pipeline: si.unfreeze, si.loosen; sb.approve, sb.reject; release.activate_nonparent (typed);
- devices: device.add, device.remove.

With every state-changing request sbweb passes the raw device cookie and the request's canonical content. sbox looks up sha256(cookie) in sbox.db.device itself and refuses with a SECURITY_EVENT on any mismatch; sbweb keeps no copy of the device store. No WebCrypto or IndexedDB keys are used, because WebKit's 7-day cap on script-writable storage would wipe them between his visits (U7).

The root wrappers at /container/shell trader-sbox (`trader-safebox pair list|approve|reject`, `trader-safebox phrase`, `trader-safebox mail set`, `trader-safebox trust-repin`, `trader-safebox init`, `trader-safebox restore`, `trader-vault ...`, `trader-vault import-legacy`) reach sbox over a second private socket, /run/sbox-local/root.sock (root 0700; uid 0 and pid ≠ 0 only). Whether /container/shell processes run inside the container's PID namespace is U26: SI9 acceptance compares `readlink /proc/self/ns/pid` with /proc/1/ns/pid from /container/shell and logs the SO_PEERCRED pid seen on root.sock (PC2-17).

**sbgk.sock** (same folder as sbox.sock; peers deploy 1003 and sictl 1007; quotas above):
- release.assess {bundle_id};
- token.request {bundle_id, stage CANARY or FULL};
- promote.request {release};
- rollback.token {release} (always granted for the PARENT release);
- sb_approval.open {sb_bundle_id};
- canary.status;
- policy.get: his stored SI policy values and their sha256 (PLAT-06). sbgk receives his saved values from sbox over /run/sbox-local/gk.sock (sbox 0750, group sbgk); sbox.db stays sbox 0700. The bot's tightening (si.limits.tighten) is held and applied by sictl; sbgk enforces his values at F10.

**attest.sock** (peer attestd 1120 only; quotas above): attest (4.7) and charter.get.

**The sender** (PLAT-12):
- Per write host (Binance fapi and dapi, Bybit, OKX, Kraken) the gate keeps 2 pre-opened spares that never carried a request: one GENERAL and one PROTECT. The PROTECT spare is reserved for PROTECT, TAKE_PROFIT, TRAIL, REDUCE, CLOSE and the guard roles; an entry never takes it. When a spare is taken its replacement handshake starts at once. A write that finds no ready spare opens its own connection at once. The spare count is a frozen constant in gate/conn.py (MANIFEST); the age limit equals P10's measured exec.write.spare_max_age_s.
- Each request runs on its own sender thread. Writes use a bounded pool of 12 threads, at most 3 in flight per write host, 2 reserved for the PROTECT queue. Signed reads use a separate pool of 4, at most 2 per host; a read never occupies a write thread.
- The two queues (PROTECT and reductions first) order only the CPU stage (allow-list, guard, journal, sign) and admission when a pool is full. A request that hangs until its timeout blocks only its own thread.
- No automatic retry.

**Latency targets on the router** (PLAT-19):
- The gate adds at most 3 ms at p99 and 6 ms at p99.9 per write for Ed25519 and HMAC venues, the socket hop included, and at most 9 ms at p99 for Bybit RSA. Basis: about 0.1 ms of laptop work (E22) × 5-6.3, plus a two-message asyncio Unix-socket hop at 9-15× (E16) of a 50-100 us laptop round trip, about 0.45-1.5 ms. Measured in SI5 on amd64 and in SI10 on the router (U13).
- Under the CPython GIL "its own thread" does not isolate writes: json.loads is one C call that holds the GIL for the whole document (E34), so an exchangeInfo, leverageBracket, Bybit risk-limit, OKX position-tiers or Kraken instruments reload would stall every write thread, PROTECT and B1 included, for about 40-110 ms on the router (PC2-12). Therefore: (1) sbox decodes every large document incrementally, json.JSONDecoder().raw_decode one element at a time over the symbols, instruments, data and tier arrays, yielding (time.sleep(0)) every 0.3 ms; measured holds are at most about 0.01 ms per markPrice element, 0.55 ms for Kraken instruments and 1.8 ms for exchangeInfo, for a cost of +0-20% (about 1.7x for markPrice); (2) gc.collect before a reload, and gc.disable/gc.freeze during it; (3) only the fields the guard needs are kept; (4) sys.setswitchinterval(0.001) in sbox. Each GIL hold is then bounded by about 2 ms on the router, inside the 3 ms p99 target. SI5's perf assertion runs with the all-market replay at 1 Hz plus an exchangeInfo and a Kraken instruments reload inside the window, and SI10 repeats it on the router. Fallback only if SI10 still fails: decode the tables (not the 1 Hz arrays) in a short-lived child with no vault fd (close_fds, python -I, RLIMIT_DATA) that returns compact schema-checked rows; never a permanent extra process.
- P10 K6 (a), "lookup + trigger + evaluate < 1 ms", is untouched: the gate comes after it.
- K6 (b), frame-to-bytes-out of at most 25 ms on the router, now includes the gate. P10 OP13's perf step gains a two-process mode (core plus a stub sbox over a real Unix socket), so K6 (b) includes the hop (6.C).

### 4.5 The ceiling guard: GR-1 (the authoritative text; P4 AMENDMENT 8 pins the parts the engine mirrors)

**Data.** The guard uses only these sources:
1. sbox's own signed reads (4.6), its own private streams on all four venues (the Binance user stream included) and the responses to the requests it signs;
2. its own keyless public streams and reads: mark price; funding rate and next funding time per perpetual (Binance and COIN-M mark price stream fields r and T, already in !markPrice@arr@1s; Bybit tickers fundingRate and nextFundingTime; OKX funding-rate fundingRate and fundingTime; Kraken ticker relative_funding_rate_prediction and next_funding_rate_time, and relative_funding_rate (the rate just published), relative, never the absolute funding_rate); 24 h ticker; best bid and ask; exchangeInfo or instrument lists; onboard dates;
3. leverage brackets and maintenance tiers: Binance signed GET /fapi/v1/leverageBracket (a signed read, reloaded on !contractInfo bks events and every 900 s), Bybit /v5/market/risk-limit, OKX /api/v5/public/position-tiers, Kraken instruments marginSchedules[KRAKEN_PLATFORM].retail when present, else retailMarginLevels (marginLevels is the PROFESSIONAL schedule, DOC get-instruments), USD notional (numNonContractUnits), read every 30 min (6.D Market view);
4. attestations from attestd (4.7);
5. files written by his acts or by image code in its own container.

It never reads core.db, core configuration or any number core computes.

**Clock** (PLAT-20). Every guard timer and every persisted timestamp comparison uses the exchange-corrected UTC: the 7-day climb pace, the 00:00 UTC clears, the 86,400 s drawdown rest, the canary and authority windows, and the pairing and approval lifetimes. sbox refuses step.request, latch clears and approvals while |local − exchange| > 1 s or while any stored timestamp lies in the future.

**Notation per venue v** (Decimal; losses rounded up, equity and headroom rounded down):
- **E_v**: the sum over pools of min(wallet, margin balance) in USD, which counts losses and drops open profit. USDT and USDC count 1:1 between USDT-settled pools; coin pools are valued at the index (COIN-M: see Q24).
  - Kraken (QR2-02, QR2-12, PC2-06; E30): one USD flex pool, wallet := collateralValue (after the haircut) and margin balance := marginEquity, which already carries unrealised PnL and unrealised funding as margin. So E_kr = min(flex.collateralValue, flex.marginEquity) in USD from sbox's own GET /derivatives/api/v3/accounts (kr-design KC8; 6.D). portfolioValue, balanceValue, pnl and totalUnrealized are display only and never enter E_v, E_v^day, HWM, R or a flow (portfolioValue is before the haircut and counts open profit in full). An entry on a Kraken symbol whose effective PnL currency is not USD is refused (race kind) until sbox's one KR-W5 write while flat (6.D; readme :158 Q6).
  - USD pools enter the cross-venue sums (G8, G9 T, G10, G11) through conv with the guard's own PF_USDTUSD indexPrice p: equity × min(1, 1/p), exposure and loss × max(1, 1/p), with p_last and the FX latch at USDT_USD_BASIS_B 0.02 exactly as 6.D "Over all venues" states. This replaces "USDT and USDC count 1:1" for USD pools only.
- **E_v^day**: E_v at the last 00:00 UTC of the exchange-corrected clock, plus flows since then. A venue that was stale at 00:00 rebuilds it from its income ledger at its first fresh read (GV-0).
- **HWM_v** (QR-18; QR2-06): the guard keeps its OWN NAV ledger per venue on E_v: NAV_g,v = E_v / U_g,v; HWM_g,v = the running maximum of NAV_g,v at fresh reads; a flow F (deposit, withdrawal, activation) changes U_g,v by F / NAV_g,v and never changes NAV_g,v or the drawdown. It uses the MV 4.4 flow rules, but never MV's E_mark: unrealised profit raises neither E_v nor HWM_g,v, consistent with A_v and D_v, so an open winner can never drive H_v to zero. H_v below uses (1 − DD_step_v) × HWM_g,v × U_g,v. When a drawdown rest ends, HWM_g,v is rebased to the current NAV_g,v. P4's E_mark DRAWDOWN trip stays core's stricter inner check.
- **R** = the sum of R_v, where R_v = the equity at the venue's first activation plus deposits minus withdrawals. R is never rebased.
- A wallet rise that the ledger read has not yet explained is held back until it is classified as a deposit or as PnL.
- **Per-order risk W.** Inputs: LIMIT price P, declared stop S (strictly on the loss side), quantity q in base units after the contract multiplier (or n contracts of size CS for inverse contracts), the venue's taker-fee ceiling f_v (0.0006 on Binance USD-M, Binance COIN-M, Bybit and OKX; KRAKEN 0.0010, F_V of 6.D, which equals core's venue.kraken.fee_max_taker_bps 10; ATK2-02) and the stop-slippage allowance a (default 0.002). W, the exit fee in X_pos, G9g's 2 f_v term and G7's c_v all use this per-venue value.
  - Linear: u = |P − S| + f_v (P + S) + a S, and W = q u.
  - Inverse: W = n × CS × (|P − S| / min(P, S) + 2 f_v + a), in USD. CS is USD per contract (Binance COIN-M: 100 for BTCUSD, 10 for the others), so there is no further conversion (QR-10).
  - An ADD sums the position's legs under its one declared stop.
- **Funding** (QR-02; QR2-01). φ_s = max(0, side × predicted rate, side × last settled rate): the LARGER ADVERSE of the two, with side +1 for a long and −1 for a short, applied to each rate before the max (a short with predicted −1.0% and last −0.1% gets φ 1.0%, never 0.1%). Kraken (CONTINUOUS_HOURLY) uses relative_funding_rate and relative_funding_rate_prediction per hour (6.D F_next). F_next(pos) = |q| × mark × φ_s (inverse: n × CS × φ_s): the position's NEXT single funding payment. The guard reserves exactly one print; backstop B3 covers every later one. P4's own funding term (3 intervals at its rate) stays stricter.
- **VALID_STOP** (ATK-03, QR-07). A conditional order is a VALID_STOP of a position only if ALL of these hold. The forms are pinned per venue as protect_forms in data/allowlist/<venue>.json and in a frozen test, and the guard evaluates them from its own reads and stream:
  - side and expiry: on the side opposite the position; one-way (positionSide BOTH, positionIdx 0, or net); no expiry (GTC, no goodTillDate);
  - market execution, mark trigger, no activation gate, no price-protection PARAMETER (Kraken's server-side 1% IOC on a triggered stp is accepted, U-KR-28; B1 (b) covers its cancelled remainder):
    - Binance algoOrder: type STOP_MARKET, workingType MARK_PRICE, priceProtect false, no activatePrice or callbackRate (P5 :1453, :1466);
    - Bybit, either (a) order/create with orderType Market, triggerPrice, the triggerDirection that matches the side, triggerBy MarkPrice, reduceOnly true and closeOnTrigger true (MV :1495), or (b) trading-stop or an attached stopLoss with tpslMode Full and slTriggerBy MarkPrice (Full mode supports only Market);
    - OKX: order-algo conditional, or the SL leg of an oco, with slOrdPx -1, slTriggerPxType mark and reduceOnly true (MV :1556);
    - Kraken: sendorder stp with reduceOnly true and triggerSignal mark, without limitPrice, limitPriceOffsetValue or limitPriceOffsetUnit (kr-design KR-W1 and its B1 row);
  - acknowledged: sbox's own signed response or its own private stream shows it live;
  - price: the trigger is at or tighter than the declared stop and on the loss side of the guard's mark.

  Every other reduce-only conditional (STOP, TAKE_PROFIT, TAKE_PROFIT_MARKET, TRAILING_STOP_MARKET; Bybit Partial, Limit or trailing; OKX move_order_stop or a limit slOrdPx; a Kraken stp with a limit; any priceProtect true or non-mark trigger) stays allowed as RISK_REDUCING but NEVER counts as protection.
- **Cover and S*_pos** (QR-01, QR-06). COVER at price X = the VALID_STOPs at or tighter than X. WHOLE COVER = their quantities sum to at least the guard's current position quantity (closePosition, Bybit tpslMode Full and OKX closeFraction 1 count as whole); it is re-evaluated after every fill and every amend. S*_pos starts at the declared stop S and moves only tighter, to the tightest X with whole cover. It moves looser only through a RISK_INCREASING request admitted under G14 (3).
- **X_pos**: the PnL the position realises if it closes at S*_pos (linear; inverse analogue), net of the exit fee f_v and the slippage a × S* × q. If the mark is already through S*_pos, X_pos uses the mark. A position, or the part of its quantity, without whole cover at S*_pos has X_pos = −(its isolated margin + the liquidation fee), counted from its first fill; for the first 10 s after a fill that grew it, the uncovered quantity counts at W to S. This is a true upper bound because add-margin is refused by name and every leverage write is flat-only (G15), so no request sbox signs can raise an open position's isolated margin (QR2-03).
- **A_v** (QR-11): the worst fall of E_v if any set of stops fills, in any order, while the other positions stay open. Per pool p: A_p = max(0, Σ_pos max(0, −X_pos) + min(0, U_p)), where U_p is the pool's unrealised PnL at the mark. A_v = Σ_p A_p + Σ F_next of the open positions + every PENDING entry at W + its F_next. The closed form equals the brute-force worst over subsets because X_pos ≤ u_pos for every position (property G-P8). A stop at break-even or better uses no headroom. Unrealised profit never offsets another position's stop loss, because E_v excludes it (Kraken included, since E_kr = min(collateralValue, marginEquity)).
  - Coin pool p (Binance COIN-M; effective only if Q24 = USD; QR2-15): A_p also carries K_p = C_p × max(0, I_p − S_low,p) × (1 + a). C_p is the pool's coin wallet balance from sbox's own read; I_p is the guard's index; S_low,p is the lowest of S*_pos over the pool's open inverse longs, the declared S of its PENDING inverse longs, and the liquidation price of any long without whole cover. K_p = 0 while the pool has no long and no pending long; shorts take no collateral credit. K_p is a pool term, counted once per pool and kept after the fill. W and G6 stay the trade's own loss (P4 R5).

**Effect.** The guard classifies every request itself and never trusts a declared effect. A declaration that disagrees with the request is refused (GUARD.ENVELOPE_MISMATCH).
- **RISK_REDUCING:**
  - a cancel of our own client id, except a cover stop of an open position;
  - an order or algo carrying the exchange-enforced reduceOnly or closePosition flag (Bybit reduceOnly or closeOnTrigger; OKX reduceOnly), other than a cancel sentinel (below);
  - a VALID_STOP at or tighter than S*_pos (other reduce-only conditionals are risk-reducing additions that never count as protection);
  - a cancel or amend of a cover stop that leaves whole cover at S*_pos, or that comes while a whole-position reduce-only close signed by sbox is in flight, or when the position is flat by sbox's own read.
  - An amend is judged by the order as it will stand after the amend. A zero or empty stop value is a CANCEL, never a tightening (Bybit trading-stop stopLoss "0" or trailingStop "0"; OKX amend-order newSlTriggerPx or newSlOrdPx "0"); on a short, "0" would otherwise compare as tighter.
- **SETTING:** every leverage write, increase or decrease (Binance and COIN-M POST /leverage, Bybit /v5/position/set-leverage, OKX /api/v5/account/set-leverage, the Kraken leverage preference that carries maxLeverage); marginType ISOLATED; mode writes while flat; the Kraken PnL preference USD (KR-W5). A leverage decrease is no longer RISK_REDUCING: on Bybit and OKX lowering the leverage of an open isolated position moves free balance into the position, which is add-margin in effect (QR2-03); G15 admits leverage writes only while flat.
- **RISK_INCREASING:** everything else that can create exposure, including a stop looser than S*_pos and a cancel or amend that removes whole cover at S*_pos (G14 (3)).
- A SYSTEM-origin request may never be RISK_INCREASING.

**L_g(v, symbol), the leverage in force as the guard knows it** (QR-09). It is the value from the NEWEST of: (a) the acknowledged response to a leverage write sbox signed for that symbol in ISOLATED mode (Binance and COIN-M POST /leverage, Bybit /v5/position/set-leverage, OKX /api/v5/account/set-leverage with mgnMode isolated, the Kraken leverage preference; a "no need to change" answer counts only together with a read); (b) sbox's own signed read (Binance symbolConfig or positionRisk, Bybit position/list, OKX leverage-info or positions, the Kraken leverage preferences), at least every 600 s for authorized symbols; (c) its own private stream (Binance ACCOUNT_CONFIG_UPDATE ac.l; the Bybit and OKX position pushes). A read or push newer than sbox's last write that shows another value wins and is recorded as a FOREIGN leverage change. With no value, L_g is UNKNOWN.

**Categorical means wrong against the facts core was shown** (QR-03, ADV-08).
- sbox keeps every GuardFacts it published in the last 120 s, keyed by guard_facts_sha256 and a monotonic facts_seq, a 24 h list of every published hash (about 2.8 MB), and a 10 s ring of its own mark ticks per symbol, keyed by the exchange event time.
- The envelope carries guard_facts_sha256, facts_seq, mark_event_ms (the exchange event time of the mark core checked S against) and bracket_sha256.
- The verdict always uses the guard's live view, so a refusal always blocks. Only the KIND depends on the cited facts: a failure of G5, G6, G7, G14's entry block or G15's flat state is CATEGORICAL only if (G6F is race only, because the snapshot carries no funding rate; QR2-17) the request also fails when the guard re-runs that rule with the cited snapshot's E_v, steps, canary cap and registered authorities, now = the snapshot's as_of_ns, its own mark at mark_event_ms and the cited bracket table. Otherwise it is refused as <CODE>_RACE (for example GUARD.RISK_PER_TRADE_RACE or GUARD.STOP_SIDE_RACE): still refused, with no SUSPECT and no GUARD_DISAGREE.
- A guard_facts_sha256 or facts_seq that sbox never published is ENVELOPE_MISMATCH (categorical). A published snapshot older than risk.guard.facts_max_age_ms, or a mark_event_ms with no guard tick within the mark-freshness window of G3 (3 s, or the venue's documented quiet interval while its subscription is healthy), is ENVELOPE_STALE (race).
- More than 5 _RACE refusals of one release on one venue in an hour open a T1 detector ticket and appear in the digest; they are never SUSPECT and never S1. The same counter covers HEADROOM_* refusals (HEADROOM_GAP included) of intents decide() APPROVED (QR2-14).
- Ladder resets and step-downs (G17) and canary starts (G16) apply at once, and requests that cite an earlier snapshot are refused as _RACE.

**Checks** (RI = risk-increasing requests only; ALL = every request):

| Id | Scope | Rule | Refusal kind |
|---|---|---|---|
| G1 ALLOWLIST | ALL | Host, method, endpoint row and parameter schema (4.6). Deny before allow. Every stop-type row requires its protect-form parameters PRESENT with the pinned value; an omission is refused, because each venue's default is last or contract price. gate.read is GET-only except exact READ rows. A core gate.write with a guard client-id role is refused | categorical |
| G2 PERMISSIONS | RI | see "Permission states" below | race-prone |
| G3 SWITCHES AND FRESHNESS | RI | LIVE consent on; HALT off; the venue STARTED. Freshness limits: equity and positions at most 10 s old with exposure, at most 120 s when flat; protective orders at most 30 s; mark price at most 3 s, or, while its subscription is healthy (a frame or pong on that connection within 3 s and no sequence gap), within the venue's documented quiet interval plus 2 s (OKX 12 s, E35), else one keyless GET of the mark before refusing (QR2-19); funding rate at most 120 s for a symbol with exposure or a pending entry. Freshness may come from the venue's private stream while its heartbeat is at most 5 s old and no sequence gap is open; with exposure, polls run at no more than half the freshness limit (QR-19). The venue is not UNRESTORED (after an unclean restart, two full reads of THAT venue at least 10 s apart). The journal is writable. KRAKEN also: the guard's margin view at most MARGIN_VIEW_MAX_AGE_S 30 s old, the FX latch clear, the Unified Wallet rule clear (6.D). The exchange clock is a precondition of every signature, not a guard check (fail-closed table, with its Kraken exception) | race-prone |
| G4 FORM | RI | LIMIT with a price (any time-in-force; post-only allowed). Never MARKET and never a conditional entry. ISOLATED. STOP_SIDE: S strictly on the loss side of P, and any attached stop at or tighter than S. STOP_SIDE_MARK: S not on the loss side of the guard's mark | categorical (STOP_SIDE_MARK: race) |
| G5 AUTHORITY | RI | AI book: a registered authority (4.7) whose scope covers the coin and side, with size_factor at most 1 (NO_BRAIN_AUTHORITY); now ≥ valid_until gives AUTHORITY_EXPIRED. MANUAL book: an open manual session whose venues and symbols (at most 5, chosen by him when he opens it) cover the order; at most 20 risk-increasing manual orders an hour. DRILL: an attested DRILL consent, venue minimum size, 15 min | categorical by the snapshot rule (AUTHORITY_EXPIRED: race) |
| G6 PER-TRADE | RI | W ≤ r_eff E_v, where r_eff = min(RISK_PER_TRADE 0.10, v's guard step, the canary cap while in CANARY) | categorical by the snapshot rule |
| G6F FUNDING | RI | W + F_next(order) ≤ r_eff E_v (FUNDING_RESERVE), with φ_s of the Notation (the larger adverse rate) | race |
| G6K KRAKEN FEE | RI on KRAKEN | sbox measures the fee rate of every Kraken fill it signed, maker or taker, from feeCalculationInfo.percentageFee of its own GET /api/history/v3/executions (history pool, 6.D G13), cross-checked against abs(fee) / (qty × price) within 0.1 bps. While the newest measured rate exceeds F_V, Kraken RISK_INCREASING is refused (GUARD.FEE_ABOVE_CEILING) with one URGENT e-mail ("the account is on the 0.25% consumer schedule; trade through Kraken Pro"). Until the first measured sample exists, and while refused, Kraken RISK_INCREASING is signed only for the DRILL book at venue minimum size, so a later drill fill at or below F_V clears it by itself (U-KR-6, DR-9-V D6). Core's BLOCKED_FEES stays the first check (ATK2-02, QR2-12) | race |
| G7 LEVERAGE | RI and SETTING | L = L_g(v, symbol), never the envelope's target_leverage. L ≤ 50 and L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)); refused when (B + 1) d ≥ 1. B = LIQ_BUFFER_MULT 3; d = abs(P − S) / P (an ADD uses the averaged entry under its one declared stop); m_eff = max(0.005, MMR_t + c_v), where MMR_t is the maintenance rate of the tier containing the position after this order at the bound notional Q × P × (1 + 1/L) (contract quantity on OKX; USD notional, numNonContractUnits, on Kraken; cum, Bybit MMded and Kraken's incremental structure are ignored, which is conservative) and c_v is the taker-fee ceiling on OKX and on KRAKEN (F_V 0.0010; both liquidation formulas include the close fee; 0 elsewhere). The one bound covers linear and inverse, long and short (QR-08, QR-10): (1 − k)/(k + m) with k = (B+1)d is the exact bound of an isolated INVERSE LONG, the strictest of the four cases (linear long 1/(k(1 − m) + m), linear short 1/(k(1 + m) + m), inverse short (1 + k)/(k + m)), so it is never looser than any of them. Round 2 kept this one line for every venue (ATK2-01): the per-side linear line is never used, because it breaks the inverse-long guarantee (at d 1%, m 0.005 it gives L 22, and an inverse long at L 22 liquidates 3.87% from entry, below 4%). Core and the guard use the same line and the same m, read from guard.leverage_bound (which also returns L_max). KRAKEN also caps L at its venue max floor(1 / (IM_t × extremeVolatilityInitialMarginMultiplier)) (race kind, 6.D). A missing tier table, or one older than 1 h: VIEW_STALE. L_g UNKNOWN: LEVERAGE_UNKNOWN, and sbox starts its own read. envelope.target_leverage ≠ L_g where L_g came from an sbox-signed write: ENVELOPE_MISMATCH; where it came from a FOREIGN change: LEVERAGE_CHANGED, with an e-mail. A bracket table whose sha differs from the envelope's: BRACKET_CHANGED. A leverage write is SETTING and is admitted only while flat (G15), so it is checked against L ≤ 50 (and the venue max); the entry that follows is checked at its own d and L_g (QR2-03) | categorical by the snapshot rule (VIEW_STALE, LEVERAGE_UNKNOWN, LEVERAGE_CHANGED, BRACKET_CHANGED: race) |
| G8 COUNT | RI | distinct (venue, symbol) pairs with a position or a pending entry, over ALL venues, ≤ OPEN_POSITIONS 10 (QR-20; a stale venue per GV-0) | race-prone |
| G9 HEADROOM | RI | Per venue: A_v + W + ΔK + F_next ≤ min(D_v, H_v), where D_v = DAILY_step_v × E_v^day − max(0, E_v^day − E_v) and H_v = E_v − (1 − DD_step_v) × HWM_g,v × U_g,v (the guard's own E_v-basis ledger, QR2-06). Over all venues: Σ_v A_v + W + ΔK + F_next ≤ T, where T = Σ_v E_v − (1 − TOTAL_LOSS 0.40) R (stale venues per GV-0; USD pools through conv, Notation). ΔK = K_p after the order − K_p before (QR2-15; 0 for linear contracts, inverse shorts and while Q24 is unanswered); G14 (3)'s re-evaluation uses the same terms | race-prone |
| G10 FAST | RI with ARMING authority | Per venue: F_used,v + W ≤ FAST_step × E_v^day. Over all venues: Σ_v F_used,v + W ≤ FAST_step × Σ_v E_v^day. F_used,v = max(0, −(net realised PnL today, after fees and funding, of ARMING-origin positions on v)) + Σ max(0, −X_pos) over those still open. FAST_step is the single global fast ladder (QR-15; readme :158 Q8) | race-prone |
| G11 LATCHES | RI | Daily (D_v ≤ 0): block v until 00:00 UTC. Drawdown (H_v ≤ 0): block v, B2 on v, clear after 86,400 s with an HWM rebase. Total (T ≤ 0): block all venues, B2 on all, cleared only by his act. Fast per venue: ARMING entries on v blocked until 00:00 UTC. Fast total: ARMING entries blocked on all venues until 00:00 UTC. SBOX_UNSTABLE (4.4). A condition computed from an estimated term (GV-0) gives only RACE refusals; latches and B2 fire only with every venue fresh | race-prone |
| G12 PRICE AND LIQUIDITY | RI | Worst-price limit, adverse side only (QR-16, CA-11, ATK-18). cap = his exec.entry.max_slippage_bps.<family> / 10^4; tol = band_tol_bps = max(5 bps, 2 ticks); sp = his max_spread_bps.<family> / 10^4. BUY: P ≤ max(mark_g, ask_g) × (1 + cap + tol) AND P ≤ mark_g × (1 + cap + tol + sp). SELL: P ≥ min(mark_g, bid_g) × (1 − cap − tol) AND P ≥ mark_g × (1 − cap − tol − sp). Buy bounds ROUND_FLOOR, sell bounds ROUND_CEILING. ask_g and bid_g count only when at most 3 s old; otherwise the mark alone. G12 never refuses a buy priced below its reference or a sell above it (resting GTD, GTC and GTX entries after DR-9-V); those are bounded by the venue's PERCENT_PRICE band and count at W as PENDING. Liquidity: 24 h quote volume ≥ his min_quote_volume_24h; position notional ≤ his max_notional_share_of_volume_24h; listing age ≥ his new_listing_cooldown_hours; spread ≤ his max_spread_bps.<family> | race. Counted per venue in the F1 digest; more than 5 an hour opens one detector ticket; never SUSPECT, S1 or GUARD_DISAGREE |
| G13 RATE | ALL | Buckets per (venue, pool) that mirror the venue's own counters (QR-04): Binance ORDERS (300 per 10 s and 1,200 per min; placements only; cancels and reads are IP weight, G18); Bybit per endpoint (create, amend, cancel; 10/s each per UID); OKX per endpoint and instrument as documented; Kraken the documented derivatives pool of 500 cost per 10 s (kr-design :528, E11): core at most 250 (risk-increasing at most 175, the last 75 risk-reducing only), the SBOX tier 100; and the separate Kraken history pool of 100 tokens per 10 min, core at most 50 and the SBOX tier 20 (fills without lastFillTime cost 2; each account-log page of count 25 costs 1; 6.D G13). Core may use at most 50% of each pool: risk-increasing requests at most 35%, and the last 15% for risk-reducing requests only. A further 20% of each pool is the SBOX tier: only B1-B4 and the guard's own requests use it, never core. The rest is left for his own app trades. B1-B4 are never refused by G13. A cancel of an own client id that the gate journal never SENT and that sbox's reads do not show open is GUARD.CANCEL_UNKNOWN; the journal check is keyed by (venue, segment, symbol, client id). A cancel of an id whose last state in sbox's own view (signed responses or private stream) is terminal is refused GUARD.CANCEL_TERMINAL with zero bytes (race kind; QR2-10, PC2-01): terminal means FILLED, CANCELED, EXPIRED, EXPIRED_IN_MATCH or REJECTED, and for an algo order CANCELED, EXPIRED, REJECTED or FINISHED; never TRIGGERING or TRIGGERED, and never while the id's outcome is UNKNOWN. At most 3 cancels per client id a minute. More than 20 GUARD.RATE refusals of core on one venue within 60 s is rollback trigger S1 and an URGENT e-mail | race-prone; a GUARD.RATE refusal carries retry_after_ms (CANCEL_UNKNOWN: categorical; CANCEL_TERMINAL: race) |
| G14 PROTECTION FLOOR | cancels and amends of protective orders; entries | (1) Cover means VALID_STOP cover (Notation). (2) S*_pos as in Notation. (3) A cancel or amend that touches a cover order is signed as RISK_REDUCING only if, after it, cover at or tighter than S*_pos still sums to at least the whole quantity by sbox's own view, or a whole-position reduce-only close signed by sbox is in flight, or the position is flat. A change that leaves cover looser than S*_pos is RISK_INCREASING: it needs G3, G5 and G11, and G9 is re-evaluated with A_v at the new whole-cover price (per venue and total); if admitted, S*_pos moves to that price; never for SYSTEM origin. (4) There is no other close-in-flight exception. (5) Entries on a venue are refused while any of our positions there has gone 10 s after a fill that grew it without whole cover (PROTECTION_FLOOR). (6) Moving protection uses gate.replace_stop: it is RISK_REDUCING when new_stop is a VALID_STOP that covers the whole quantity at or tighter than S*_pos. sbox places new_stop first, then cancels the old stop. When the venue answers place-first with its pinned two-stops refusal (Binance: the U8 code; Kraken: the status that KR24 D4 pins, U-KR-30; the Kraken cancel-first branch stays OFF until then, 6.D RS-KR) (QR2-08): on Binance sbox first runs the zero-gap BRIDGE: (i) place an algo STOP_MARKET, reduceOnly=true, quantity = abs(positionAmt), at new_stop's trigger, workingType MARK_PRICE, priceProtect false, role gps; (ii) cancel the old closePosition stop; (iii) place the new closePosition stop; (iv) cancel the bridge. Every step keeps whole VALID_STOP cover, so (3) admits it and P5 C-22's closePosition steady state is kept. Only when U8 shows that a reduceOnly quantity stop cannot coexist with a closePosition stop either (and on other venues at once) does it cancel first and place within protect.replace.max_gap_ms 2,000. If that cancel-first placement fails with the uniqueness error itself, sbox sends one read of the open conditional orders inside the remaining max_gap_ms: if one of our VALID_STOPs gives whole cover at or tighter than S*_pos, sbox adopts it, does not retry, and answers core MOVE_NOT_APPLIED (core may request again); otherwise, and on any other error or no answer, it sends a reduce-only close of the whole position at once (role gfl; MARKET, or on KRAKEN the 6.D B2 ioc), not the B1 path. gate.replace_stop, B1 and B4 placements on one (venue, symbol) hold one per-position lock in sbox. On success S*_pos becomes the new price | categorical ((5) by the snapshot rule) |
| G15 SETTINGS | SETTING | marginType ISOLATED only. A Kraken leverage preference must carry maxLeverage (no preference means cross margin, QR-22). Mode writes only toward one-way, net or ISOLATED_MARGIN, or a Kraken PnL currency USD for one symbol (KR-W5). Every write is admitted only while flat: sbox's own read and event view show, on that symbol, no position, no resting order of ours (entry or conditional) and no own request unresolved (SETTING_NOT_FLAT). This covers every leverage write, up or down: on Bybit and OKX lowering the leverage of an open isolated position moves free balance into the position (OKX 59103/59109; Bybit 110012/110044, treated as unverified and failed closed), Binance refuses it (-4161), and Kraken KR-W4 is flat-only already; this matches readme :95, P5 D6 and Q6 (QR2-03). KRAKEN adds the maker-protection rule of 6.D G15 | categorical (SETTING_NOT_FLAT: race) |
| G16 CANARY | RI, every book | While a CORE release is in CANARY (4.13): on EVERY started venue r_eff = max(0.25 × step_v, the risk of that venue's minimum order at that stop), never above the step. At most 2 positions opened under the canary per venue (G8's total still applies); one of the two slots on the evidence venue is reserved for the drill set until it passes or is declined. MANUAL is included, because a manual order runs through the same core release (readme :136, :173): manual positions use the canary cap, do not count toward the 2, and are excluded from the PASS counters. No venue is paused (ADV-01). His policy value canary.other_venues (TRADE_AT_CAP by default; PAUSE is the alternative of Q7) chooses the behaviour on the non-evidence venues | race-prone |
| G17 CLIMB PACE | all ladders | Steps: risk per trade 0.5, 0.75, 1, 1.5, 2, 3, 4, 5, 7, 10 %; daily loss 10, 12, 14, 16, 18, 20 %; drawdown 15, 17.5, 20, 22.5, 25 %; fast path 2, 4, 6, 8, 10 %. The risk-per-trade, daily-loss and drawdown ladders are kept PER VENUE; the fast ladder is global, like the fast budget's total (MV :348 (d)). Up: at most one step per (venue, ladder) per 7 days, on core's step.request. Down: one step at once on step.lower. A stop resets only the ladders in its own scope (readme :168, P4 AMENDMENT 7): v's daily or drawdown latch, or a core-reported automatic stop with Trip.scope VENUE(v) (loss streak, loss velocity, v's own feed outage, v's connectivity fault, GUARD_DISAGREE(v)), resets v's three ladders to their start; the fast latch resets the fast ladder; the total latch, SBOX_UNSTABLE, a core-reported stop with scope AGGREGATE or GLOBAL (AI fault with no brain available, signal-hub data outage, aggregate trips) and any human-only stop reset every ladder on every venue. A newly activated venue starts at the start. A reset on one venue never changes another venue's steps, D_w, H_w or latches (QR-13, CA-12, ADV-09). RESET FLOOR (QR2-05): a reset sets the risk-per-trade and fast ladders to their start at once; it sets v's daily and drawdown ladders to k, the lowest step of that ladder with k − ℓ ≥ one step width (daily 2 points, drawdown 2.5 points), where ℓ is v's day loss max(0, E_v^day − E_v) / E_v^day for the daily ladder and v's drawdown 1 − E_v / (HWM_g,v × U_g,v) for the drawdown ladder, taken at v's fresh read; k is at least the start and never above the step in force before the reset. While k is above the start that ladder is RESET_PENDING: k is recomputed at every fresh read by the same rule and may only fall; step.request on it is refused (CLIMB_STEP); the 7-day pace starts when it reaches the start; 00:00 UTC brings the daily ladder to its start. For a stale or UNRESTORED venue the daily and drawdown part takes effect at its first fresh read. A reset therefore never makes D_v or H_v ≤ 0 by itself and never fires a latch or B2 | n/a |
| G18 IP WEIGHT | ALL requests on a venue's IP pool | Every allow-list row carries its DOC weight; a read row without one is costed at the venue's highest documented read weight (Binance 200). Used weight = max(sbox's 60 s sliding sum of everything it sent on that pool, the last X-MBX-USED-WEIGHT-1M seen; Bybit: the X-Bapi-Limit headers). On Binance, fapi and dapi form ONE IP pool of 2,400 (BX-RL-01): used weight, the lanes and every threshold count both hosts together. Lanes (QR2-10, PC2-01): GUARD (its own reads, at most 240 a minute on Binance); BACKSTOP (B1-B4 and sbox's own place and cancel inside gate.replace_stop, G14 (6): costed, never refused; their weight-bearing part is a frozen constant of at most 120 a minute on Binance, and sbox exceeding it is SBOX_UNSTABLE); CORE_REDUCE (core's risk-reducing requests that carry IP weight: DELETE /fapi/v1/order, DELETE /dapi/v1/order and DELETE algoOrder): refused GUARD.WEIGHT (race, retry_after_ms) with zero bytes when CORE_REDUCE's own 60 s sum plus the cost exceeds a frozen 300, except a cancel of a RISK_INCREASING resting order that sbox's own view shows OPEN, which is always admitted (bounded by G8: at most 10 pending entries × 3 a minute = 30); CORE (gate.read and core's other weight-bearing writes): refused GUARD.WEIGHT with zero bytes when used + cost > rate.ip_weight_fraction 0.5 × the documented pool (Binance 1,200 of 2,400 a minute; Bybit 300 of 600 per 5 s). Core's reduce-only placements and amends cost IP weight 0 on Binance (BX-RL-04): they are bounded only by G13's reduce-only share and never refused by G18. Unfiltered reads are allowed at their DOC weight (40), since P5 recon needs them. After any 429: CORE and CORE_REDUCE (except cancels of OPEN risk-increasing resting entries) are refused until Retry-After + 10 s (60 s when none is given); the GUARD lane drops to positionRisk and openAlgoOrders of held symbols; core's weight-0 reduce-only placements and BACKSTOP continue. After a 418, or a Bybit 403: an URGENT e-mail. KRAKEN: no weight header and no public cost; its CORE lane is the G13 pool, and the after-429 rule covers a Cloudflare 429, a 1015 page or an HTTP 403 on a signed Kraken call (6.D G18). Bound by construction on Binance (fapi + dapi): CORE 1,200 + GUARD 240 + CORE_REDUCE 300 + open-entry cancels 30 + BACKSTOP 120 = 1,890 < 2,400, independent of the round-trip time and of the sender's concurrency (ATK-05) | race-prone |

- **G9g GAP BUDGET** (Q23, default ON; PC2-07, QR2-14). His policy flag guard.gap_budget, held with his ceilings in CeilingView (ceilings.default.json: true). Turning it OFF loosens his protection, so only his Save on the safe-box page can do it (SG4); turning it ON applies at once. RI, race-prone, refusal GUARD.HEADROOM_GAP: Σ over all venues of (isolated margin + liquidation fee + entry fee already paid, from sbox's own position reads: Binance isolatedWallet, Bybit positionIM, OKX margin, Kraken per 6.D's margin view, plus the Kraken funding reserve) + for each pending entry (q × P / L_g + 2 f_v × q × P) ≤ T. Stale venues per GV-0: a stale venue's gap term is its snapshot's margins plus fees, plus the term of every entry signed for it since. A FOREIGN leverage change (L_g rule (c)) on a symbol with a position or pending entry triggers an immediate position read, so the margin term stays current. GuardFacts always carries gap_exposure_usd, headroom_gap_usd and gap_budget_on.
- Risk-reducing requests face only G1, G13 (core's share; a GUARD.RATE refusal is retryable, 6.B; CANCEL_TERMINAL), G14 and G18 (costing; only core's weight-bearing CORE_REDUCE requests can be refused, retryable GUARD.WEIGHT; core's weight-0 reduce-only placements and the backstops never). They are NEVER refused because of latches, authority, staleness, HALT or the canary.
- **Categorical refusals are bugs of the requesting release.** The categorical rules are G1, G4 (STOP_SIDE), G5 (NO_BRAIN_AUTHORITY), G6, G7, G13 (CANCEL_UNKNOWN), G14 and G15 (value), plus envelope mismatches, each subject to the snapshot rule above. On such a refusal:
  - sbox marks the active program release SUSPECT (rollback trigger S1, 4.13);
  - core trips GUARD_DISAGREE on that venue (P4 AMENDMENT 8);
  - he gets an e-mail.
- P4's fence uses a 2% margin on the guard's figures (risk.guard.fence_margin), and the snapshot rule classifies the rest, so a categorical refusal never comes from timing.

**Permission states** (G2; PLAT-04, CA-13, ADV-07). Each venue is NOT_CONNECTED (no key in the vault, or never activated: excluded from G2), OFF, ON or UNKNOWN.
- A permission read (Binance apiRestrictions, Bybit query-api, OKX account config, Kraken GET /api/auth/v1/api-keys/v3/check: general FULL_ACCESS, transfer NO_ACCESS, allowedCidrBlocks; 6.D G2) ends in one of:
  - (a) a parsed answer that shows a withdraw, transfer or any non-futures write permission: ON;
  - (b) a parsed answer with all of those absent: OFF;
  - (c) a transport failure (connect or read timeout, HTTP 5xx, 429 or 418, a venue busy code): READ_FAILED. The last OFF stays valid until 1,800 s after that read was taken. Only after 1,800 s does that venue alone become UNKNOWN;
  - (d) an auth refusal (key rejected, IP not on the key's list, a signature error that persists after a clock re-sync): that venue alone becomes UNKNOWN at once;
  - (e) an answer that cannot be parsed, or holds an unknown permission token: that venue alone becomes UNKNOWN at once, with VENUE_SCHEMA_DRIFT.
- One re-read cadence everywhere (PC2-30; 4.5, 6.B section 4, E13 and 6.D): from boot until the first good read, and after any failed read, every 30 s for 2 minutes, then every 60 s until 1,800 s, then the normal 900 s; Kraken within its G13 budget. Code everywhere: NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v).
- **ON** on any connected venue, or a WITHDRAW event, blocks risk-increasing requests on ALL venues (MV Q14, SG5). It is HUMAN-only for that venue: it stays blocked until a fresh read shows OFF and he STARTs it on the safe-box page. The other venues resume earlier on his one tap "the other exchanges are fine" (a human_resumes record {kind WITHDRAW_PERMISSION_OTHERS, scope = every venue except v}). A later ON on any other venue voids that record and blocks all venues again.
- **UNKNOWN** blocks risk-increasing requests on that venue only and clears by itself on the next OFF read (readme :179). After 3,600 s of UNKNOWN one e-mail is sent, repeated every 6 h while it lasts; it is never a human-only stop.
- The cause is found by pattern, not by error code (Binance -2015 means "Invalid API-key, IP, or permissions"). If the signed reads of every connected venue fail or are rejected within the same 60 s, the reason is RELAY_PATH: NTC.RELAY_PATH, one e-mail when it starts and one when it clears, carried by the relay's fallback. A single venue rejected for 3,600 s while the others read fine gives KEY_REJECTED(v), with the key-check fix steps; it still clears by itself.
- A key or account fingerprint that differs from his approved baseline blocks that venue until he approves it on the safe-box page (account.approve). Renewing the same account's key needs no approval.
- GO LIVE needs a fresh OFF read on every connected venue; activating a venue needs a fresh OFF read on that venue.
- The key check at connect, at renewal and in every permission read also reads the key's IP allow-list (ATK-10). RELAY_IPS is a pinned set of safe-box constants (today only FIXED_IP 84.8.101.215), changed only by his act on the safe-box page, each address routed only for 172.31.2.2, so the backup tunnel the static-ip plan suggests can be added (PC2-29). Every allow-list entry must be an address of RELAY_IPS as /32; any other entry, or an unbound key, is a FAIL (no longer a WARN) on every venue: the key is not activated, or that venue is blocked as for a fingerprint change. A key captured outside sbox therefore cannot sign from any address the bot controls.

**Stale or UNRESTORED venues in cross-venue sums** (rule GV-0; QR-14):
1. Freshness and UNRESTORED are per venue. G3 refuses risk-increasing requests on the stale or UNRESTORED venue only. G8, G9-total and G10 never refuse a request on venue u because venue v is stale; they use v's terms below. G2's all-venue rule for ON is unchanged.
2. At each fresh read, sbox journals v's snapshot: E_v, E_v^day, HWM_v, the open legs with their stops and the mark, the open count, the ARMING realised loss and at-risk, and as_of.
3. While v is stale its terms come only from that snapshot and are never mixed with the live mark: its contribution to T is E_v^snap − A_v^snap (computed at the snapshot mark, a included; v then counts 0 in Σ A_v), minus W of every entry signed for v since the snapshot; its G8 count is the snapshot count plus the entries signed since; its F_used is the snapshot's plus W of the ARMING entries signed since.
4. With no snapshot (UNRESTORED and unreachable after an unclean restart, with nothing journaled): v counts 0 in Σ E_v, Σ E_v^day AND Σ R_v (T is computed over the other venues; QR2-18), because isolated margin bounds its loss to its own equity; the total latch cannot fire while any venue is in this state (rule 6); G8 counts every position the journal shows opened and not seen closed, plus its pending entries. G9g uses the same terms as G9-total (rule 3's snapshot terms for a stale venue).
5. A venue that was stale at 00:00 UTC rebuilds E_v^day from its income ledger by time window at its first fresh read, as P5 S9 H5-08 does. Until then it counts 0 in G10's sum and stays blocked by G3.
6. Estimates never trip. When any term is estimated, T ≤ 0 or a used-up fast budget gives only RACE refusals (HEADROOM_TOTAL, FAST_BUDGET). The total latch, its B2 and the fast latch fire only when the condition holds with every venue fresh (MV :395, MVP-4). 6.D's unmatched negative Kraken quantity residual is an estimated term until two guard account-log reads or 600 s; a stale p while E_kr is fresh is NOT an estimated term (6.D Over all venues).

**Backstops** (risk-reducing only; his switch, default ON, Q6). Each places only VALID_STOPs or reduce-only orders of our own positions, with client-id roles gps, gfl and gfd:
- **B1 PROTECT_MISSING** (QR-17, ATK-03). The trigger comes from sbox's own event view (the responses to the writes it signs and its own private streams), not from the 15 s poll:
  - (a) 10 s after a position's first fill, or after any later increase in its quantity (an ADD, a TWAP slice or a partial fill), the VALID_STOPs at or tighter than S*_pos cover less than the position quantity; or
  - (b) at once, when the stop or stops giving that cover report CANCELED, EXPIRED, REJECTED or "triggered but not filled" while the position is open (KRAKEN: a trigger event seen while the position is still open, because its triggered market order is a 1%-protected IOC whose remainder may be cancelled, U-KR-28; 6.D B1); or
  - (c) the guard's mark has been through S*_pos for 15 s with the position still open.
  - S*_pos is read from sbox's own view, persisted in sbox.db table s_star (4.18), so trigger (a), (b) and the price below survive a restart (QR2-09).
  - Each trigger is confirmed by ONE signed read of the position and its open conditional orders. B1 does not fire while a whole-position reduce-only close signed by sbox is in flight (at most protect.verify_deadline_ms). Why 10 s: it equals G14's window and lies above core's protect.verify_deadline_ms of 5,000, so B1 never races core's normal placement.
  - **The per-position protection lock** (QR2-08). gate.replace_stop, B1 and B4 placements on one (venue, symbol) hold one lock in sbox. While a replace holds it, trigger (b) does not fire for the CANCELED event of the replace's own cancel_client_id; EXPIRED, REJECTED and triggered-not-filled events of any stop still fire. When the replace ends (new stop ACKED, the gfl close sent, or max_gap_ms 2,000 passed with the placement UNKNOWN), B1 re-runs its cover check at once, with one signed read sent after the placement's response or after the UNKNOWN is resolved.
  - Action, covering the uncovered quantity. The stop price is S*_pos, or the declared stop when S*_pos equals it or no s_star row exists (QR2-09). If the mark is already through that price, or the venue answers that the order would trigger at once (Binance -2021, Bybit and OKX trigger-direction errors, Kraken per 6.D), B1 sends a reduce-only close as for trigger (c) instead. Forms: Binance algo STOP_MARKET closePosition=true with workingType MARK_PRICE and priceProtect false, and on a definitive -4137 or -4138 the P5 C-22 fallback reduceOnly=true with quantity = abs(positionAmt); if its closePosition placement gets the U8 uniqueness error, B1 sends one read: whole cover at or tighter than S*_pos means B1 stands down (a stand-down is not a firing: no URGENT e-mail, no S1), otherwise it places the quantity form; B1 never resends the same form. Bybit VALID_STOP form (a) with qty = the uncovered quantity; OKX a conditional algo with reduceOnly, slOrdPx -1, slTriggerPxType mark and sz = the uncovered contracts (closeFraction 1 only when CLOSEFRACTION_RULE is VERIFIED, MV :1556); Kraken as the 6.D B1 row (stp, reduceOnly, triggerSignal mark, no limit; the collar ioc when the mark is through). For trigger (c): a reduce-only close of the whole open quantity, even when stops at looser prices exist. Overlapping reduce-only stops are harmless (P5 N5).
- **B2 FLATTEN.** Trigger: our positions still remain 120 s after a drawdown or total latch. Action: reduce-only closes, largest notional first, role gfl, repeated every 5 s until flat: first the band-edge reduce-only IOC (Bybit and OKX as in MV18), then a reduce-only MARKET from the second attempt (KRAKEN: every attempt is the 6.D B2 ioc, re-priced from a fresh mark; Kraken's mkt is a 1%-protected IOC, DOC send-order, so it would reach less far); never for more than the position quantity (QR-23).
- **B3 FUNDING_GUARD** (QR-02). At T_f − 300 s (T_f − 120 s for funding intervals of 1 h or less; KRAKEN, CONTINUOUS_HOURLY, also at each hourly publication and on every guard margin-view refresh while a Kraken position is open, 6.D B3), with A_v,price = A_v without its funding terms: if A_v,price + Σ F_next of our positions paying at T_f > min(D_v, H_v), or the summed form exceeds T, sbox trims (QR2-07). Σ F_next uses φ_s of the Notation evaluated at that moment from sbox's own funding view (QR2-01). min(D_v, H_v) is computed at the higher of the steps in force and the steps in force just before v's last reset, while any position that was open at that reset is still open (QR2-05). Action: for each paying position, largest F_next first, trim by the smallest quantity, rounded up to the step (and at least the venue minimum, or the whole position if that is smaller), that restores the fit, with the trim's own taker fee and a × mark × dq deducted from E_v in the fit; close the position whole only when no trim of it restores the fit, then continue with the next. Band-edge IOC as in B2 (KRAKEN: the 6.D B2 ioc), role gfd.
- **B4 LIQ_BUFFER** (QR-08; it replaces PF1's "core is asked to reduce"). Trigger: two sbox reads at least 10 s apart in which the venue's own liquidation price (KRAKEN: liquidation_threshold from sbox's own open_positions feed, 6.D B4) lies less than B × abs(entry − S*_pos) beyond S*_pos (QR2-07). It never fires when S*_pos is at or beyond the entry. Action: adds on the symbol are blocked; sbox places a VALID_STOP (role gps) at S', where abs(entry − S') = abs(entry − LP_venue) / (B + 1), rounded to the tick toward the entry, only when S' is tighter than S*_pos; if the mark is already through S', a reduce-only close as in B1. It never adds margin and never changes leverage (Binance -4161; P5 D6; add-margin is refused by name).
- Listen after protect at every start (4.4 rule 5).
- Foreign positions (his own app trades) are never touched (P5 N11). Recon adopts gps, gfl and gfd orders as GUARD_BACKSTOP, never as a D14 durability violation (P5 E3 in 6.B).
- **Attribution** (QR2-07, PC2-23). Every firing sends an URGENT e-mail. sbox decides from its own journal whether the active release caused it:
  - B1 (a) is S1 only when, within the 10 s, core sent no VALID_STOP request for the uncovered quantity, or sbox refused that request categorically. When core's stop was sent and the venue rejected it, or answered with a transport, busy or rate error, the firing is MARKET_BACKSTOP;
  - B1 (b) is S1 only when the CANCELED, EXPIRED or REJECTED report follows a request core sent on that stop. "Triggered but not filled" (Kraken's 1%-protected IOC included) is MARKET_BACKSTOP;
  - B1 (c), the mark through S*_pos while whole VALID_STOP cover existed, is MARKET_BACKSTOP;
  - B2 is S1 only when core sent no reduce-only close for the remaining quantity within the 120 s;
  - B3 is never S1: it is the designed handler of every funding print after the first;
  - B4 is S1 only when the venue's leverage or margin mode for the position differs from what sbox signed. Otherwise (the leverage G7 admitted, under the bracket sha G7 cited) it is GUARD_MODEL_DRIFT: an URGENT safe-box fix candidate (4.13 card rule), never S1 of core;
  - a liquidation of a position that had whole VALID_STOP cover at S*_pos and passed the B4 check at the last read is MARKET_BACKSTOP; the HUMAN-only stop of P4 AMENDMENT 4 is unchanged;
  - MARKET_BACKSTOP and GUARD_MODEL_DRIFT appear in the digest; more than 3 of one kind on one venue within 7 days under one release open a T1 detector ticket. They are never SUSPECT, S1 or GUARD_DISAGREE.

**Fail closed:**

| Condition | Effect |
|---|---|
| Vault locked or key missing | nothing is signed (KEY_MISSING) |
| Clock offset unknown for venue v (no usable sample: from sbox start until v's first time probe answers, or after the estimator drops its samples on a detected wall-clock step) | nothing is signed on v, because no timestamp v would accept can be made. sbox probes v's keyless time endpoint at once. A risk-reducing request that arrives meanwhile is held (journal state WAITING_CLOCK) for at most 2,000 ms and signed as soon as one sample makes the estimate usable. Past 2,000 ms it, and any risk-increasing request, is answered NOT_READY(CLOCK): NOT_SENT and retryable, never a GUARD refusal (QR-05). The L9 supervisor clock gate already holds every service until the wall clock is stable after a boot. KRAKEN is the exception (PC2-06 (g); 6.D Clock), because its signature carries no timestamp and its Nonce is optional and only increasing (DOC exchange_guides_futures_rest: "Nonce is not required"). With no usable Kraken offset (no sample yet, the newest older than KRAKEN_CLOCK_MAX_AGE_S, or its uncertainty above KRAKEN_CLOCK_MAX_UNCERTAINTY_MS), sbox signs at once, with no WAITING_CLOCK hold and with nonce = max(hwm + 1, host now ms): every signed read (gate.read, the guard's own reads, v3/check), the private-WS challenge, every RISK_REDUCING write, gate.replace_stop and B1-B4. Kraken RISK_INCREASING and SETTING writes (KR-W4, KR-W5) are answered NOT_READY(CLOCK): NOT_SENT and retryable, never a GUARD refusal. Kraken's probe is sbox's keyless GET tickers/PF_USDTUSD, at most one every 10 s, and none during the 600 s after a Cloudflare 429, 1015 or 403 on the relay IP |
| View of venue v stale or UNRESTORED | risk-increasing on v refused; the other venues use GV-0; reducing signed |
| Journal unwritable | risk-increasing refused; reducing signed |
| attest.sock down | no new authority; registered authorities live until valid_until |
| Mail down | approvals stay pending; the page still works |
| sbox down | nothing is signed. Exchange-side stops keep protecting. The in-container supervisor restarts the sbox process, and RouterOS restarts the whole container if PID 1 exits or memory-max terminates it (restart-policy on-failure, 4.1). Core reports NTC.GATE_DOWN; listen-after-protect and SBOX_UNSTABLE apply on return. This is the main single point of failure, stated plainly |

### 4.6 Endpoint allow-list

The authoritative list lives in trader_safebox/data/allowlist. Core's tables are planning copies, pinned as SUBSETS. Every row has a kind (READ or WRITE) and carries its DOC request weight (G18). Every stop-type row carries its protect_forms (4.5 VALID_STOP) and requires their parameters PRESENT with the pinned value; an omission is refused, because each venue's default is last or contract price (QR-07).

**Binance USD-M** (fapi.binance.com), with the COIN-M twins on dapi.binance.com under /dapi/v1:
- POST /fapi/v1/order:
  - a risk-increasing order is type LIMIT with a price, and timeInForce is one of GTC, IOC, FOK, GTX, GTD;
  - MARKET only with reduceOnly=true;
  - newClientOrderId matches OWN_CLIENT_ID_RE, with gps, gfl and gfd appended (those roles only from sbox's own backstops);
  - selfTradePreventionMode present; no priceMatch on risk-increasing orders; positionSide absent or BOTH.
- DELETE /fapi/v1/order (by origClientOrderId).
- PUT /fapi/v1/order (an amend of an entry is re-checked; an amend of a stop is judged by the order as it will stand).
- POST /fapi/v1/algoOrder: algoType CONDITIONAL; types STOP_MARKET, TAKE_PROFIT_MARKET, STOP, TAKE_PROFIT or TRAILING_STOP_MARKET; closePosition=true or reduceOnly=true ONLY. Types STOP, STOP_MARKET and TRAILING_STOP_MARKET require workingType=MARK_PRICE, and priceProtect absent or false. TAKE_PROFIT types are not pinned. Only STOP_MARKET can be a VALID_STOP.
- DELETE /fapi/v1/algoOrder (by clientAlgoId).
- POST /fapi/v1/leverage (1..50; SETTING, flat-only, G15).
- POST /fapi/v1/marginType (ISOLATED only).
- POST and PUT /fapi/v1/listenKey (sbox's own user stream only).
- Signed reads: GET only, by prefix /fapi/v1, v2, v3 and /dapi/v1, v2 (the P5 4.5 list). On api.binance.com only GET /sapi/v1/account/apiRestrictions, the only /sapi row.
- COIN-M risk-increasing writes stay refused until P5 C-11's COIN-M algo parameters are VERIFIED and Q24 is answered (Q22).

**Bybit** (api.bybit.com, api.bytick.com):
- POST /v5/order/create:
  - category linear only;
  - Limit for risk-increasing orders; Market only when reduce-only;
  - orderLinkId OWN; positionIdx 0; smpType present;
  - a triggerPrice implies reduceOnly; a triggerPrice on the stop-loss side requires triggerBy=MarkPrice;
  - any stopLoss requires slTriggerBy=MarkPrice and must be at or tighter than the declared stop.
- POST /v5/order/amend and /v5/order/cancel (by orderLinkId).
- POST /v5/position/set-leverage (buy = sell, at most 50; SETTING, flat-only, G15).
- POST /v5/position/trading-stop: stopLoss requires slTriggerBy=MarkPrice and must be at or tighter than S*_pos; trailingStop is allowed but never counts as cover; a "0" value is a cancel (4.5).
- POST /v5/position/switch-mode (mode 0) and POST /v5/account/set-margin-mode (ISOLATED_MARGIN), both only while flat.
- Signed reads: GET only, by prefix /v5/order, /v5/position, /v5/execution, /v5/account and /v5/market, plus GET /v5/user/query-api. (Write paths such as POST /v5/order/create sit under a read prefix, which is why the method rule matters, ATK-02.)
- WebSocket /v5/private is relay-only. /v5/trade is never opened.

**OKX** (www.okx.com and openapi.okx.com; WebSocket ws.okx.com:443):
- POST /api/v5/trade/order:
  - instId *-USDT-SWAP; tdMode isolated;
  - ordType limit, post_only, ioc or fok for risk-increasing orders;
  - market and optimal_limit_ioc only with reduceOnly;
  - clOrdId OWN; stpMode present;
  - attachAlgoOrds refused (closed schema) unless a row adds it with slTriggerPxType=mark.
- POST /api/v5/trade/amend-order (newSlTriggerPx or newSlOrdPx "0" is a cancel) and /api/v5/trade/cancel-order.
- POST /api/v5/trade/order-algo: conditional, oco or move_order_stop, with reduceOnly ONLY. conditional and oco require slTriggerPxType=mark; move_order_stop is allowed but never counts as cover.
- POST /api/v5/trade/cancel-algos.
- POST /api/v5/account/set-leverage: mgnMode isolated, at most 50; SETTING, flat-only, G15.
- POST /api/v5/account/set-position-mode (net_mode) and /api/v5/account/set-isolated-mode, both only while flat.
- Signed reads: GET only, by prefix /api/v5/account, /api/v5/trade, /api/v5/public and /api/v5/market. (POST set-leverage, position/margin-balance, set-account-level and move-positions sit under /api/v5/account; only the exact WRITE rows above are writable.)
- WebSockets private and business: relay only. The only outbound frames are login, subscribe and ping, all sent by sbox.

**Kraken Derivatives** (futures.kraken.com:443): the rows of 6.D KRAKEN ROWS: write rows KR-W1..KR-W5, the replace_stop row RS-KR, the signed-read rule, the refused list and the B1-B4 forms. In short (6.D wins on any difference):
- Signed reads (QR2-11, PC2-06 (a)): GET only, free under /derivatives/api/v3 and /api/history/v3; exact READ rows POST /derivatives/api/v3/orders/status (cliOrdId or orderId, closed schema) and GET /api/auth/v1/api-keys/v3/check; every other /api/auth/v1 path (v3/create included) is refused by name with every method. Any other method under a read prefix (DELETE included, for example /derivatives/api/v3/rfq-assignment/max-leverage) is a write and needs an exact row. The signed path of the /api/history/v3 and /api/auth/v1 rows uses KRAKEN_HISTORY_PATH_FORM and KRAKEN_AUTH_PATH_FORM (FULL or SHORT, U-KR-2, safe-box constants).
- stp and take_profit require triggerSignal=mark; trailing_stop requires triggerSignal=mark and never counts as cover; only an stp without limitPrice or limitPriceOffset* can be a VALID_STOP.
- The leverage preference KR-W4 (maxLeverage present, so the contract's margin mode is isolated) and the PnL preference KR-W5 (USD, one symbol) are SETTING, flat-only.
- f_v(KRAKEN) = F_V 0.0010 from the constants block of allowlist/kraken.json (6.D; kr-design [J], KRC-14, QR-09), equal to core's venue.kraken.fee_max_taker_bps 10, twice the published 5.0 bps base taker; the fee-schedule endpoints are deprecated from 2026-06-22, so no endpoint read sets it (QR-22, corrected by ATK2-02). E_kr = min(collateralValue, marginEquity) (4.5 Notation); portfolioValue is display only.
- Until KR15 builds 6.D, every Kraken WRITE is refused (fail closed).

**Refused by name, everywhere.** This check runs before the allow rows and is pinned by a frozen INVARIANT test:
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
- Kraken POST /derivatives/api/v3/withdrawal (DOC) and the rest of 6.D's refused list; every /api/auth/v1 path except GET api-keys/v3/check; every api.kraken.com path.

**Rule on the sets.** Writes are EXACT rows of kind WRITE. Signed reads are GET only and free under their prefixes, so a new feature read never needs his approval. A non-GET read is an EXACT row of kind READ with a closed parameter schema. gate.read never builds a WRITE row. A new write row or a new non-GET read row is a safe-box change, made together with its PIN file in one SAFE_BOX bundle (4.9). A new host under a venue's pinned registrable domain set (binance.com; bybit.com, bytick.com; okx.com; kraken.com) is SAFE_BOX plus NEEDS_ROUTER_ACT; any other host is LOCKED.

### 4.7 Brain authority, attested

**attestd** (ATK-06, PLAT-01). Decision CLIs are run and hashed by safe-box code, never by the bot-written runner.
- In trader-brain, attestd (uid 1120, package trader_safebox/attestd, SAFE_BOX class) is started by the image supervisor from the active safe-box release's files in link/sbrel. Before starting it, the supervisor reads them with SF-1 and verifies them against MANIFEST and their signed statement, using the approval public key pinned at first use (4.8 trust pins; the key is made inside the vault, so no image can carry it, PC2-09), and refuses a statement seq lower than the last one accepted (no downgrade).
- No bot-written code ever runs as ai-<id>. Runners (brn-<id>, 1131-1139) never spawn a decision CLI. A runner sends call.run {call_id, episode_id, kind, role, model, body} to attestd on /run/brain/attestd.sock (local to trader-brain). Only peers 1131-1139 are accepted, and the provider is fixed by the peer uid.
- attestd then:
  - fetches the charter core from sbox (charter.get on attest.sock);
  - writes <run>/in/system.txt = the charter core + core's role card, and the prompt, into <run>/in, owned root:ai-<id>, mode 0750, files 0640, which neither the runner nor the CLI can write; <run>/tmp and <run>/cwd are ai-<id> 0700 (TMPDIR and grok's --cwd); Codex runs without -o (PC2-19);
  - enforces the limits that the runner's CallSpawner and SlotPool held before, now from deciders.toml (PC2-19): max_concurrent 3 host-wide and 1 per provider, rss_cap_mib 1536 per process group (the root helper polls RSS and kills the group), the outer timeout and the 4 MiB / 64 KiB output caps; a call.run beyond them is refused;
  - builds the invocation from the SAFE_BOX launch profile trader_safebox/attestd/data/deciders.toml (moved out of trader_domain.brain_specs, which keeps a pinned SUBSET copy): the prompt on stdin for claude and codex, in argv for agy, grok, copilot and kimi (or by stdin or a file wherever SI19's probe shows the pinned CLI supports it); it applies the per-provider settings templates (the agy settings.json) itself. One argv string is limited to 131,072 bytes (MAX_ARG_STRLEN, E33), so for an argv provider attestd refuses PROMPT_TOO_LARGE before spawn when the UTF-8 byte length of the whole argv prompt (system block + user text, after templating) is at least 131,072 − 4,096, never SPAWN_FAILED and never a truncation (PC2-14);
  - asks the image supervisor's root helper to exec the pinned binary by absolute path after a tree-digest check, as ai-<id>, with the setpriv/prlimit wrapper. The helper passes the stdin, stdout and stderr pipe ends (or the PTY master) to attestd by SCM_RIGHTS;
  - reads the answer ONLY from its own pipe (Codex: the final message from the --json events, never the -o file);
  - computes charter_core_sha256, system_sha256, prompt_sha256 and answer_sha256 over the exact bytes it wrote and read, sends the attest frame, and only then returns the answer to the runner.
- The attest frame carries provider_id (from attestd's table, by the runner's uid), call_id, episode_id, call_kind, role, model, cli_version, charter_core_sha256, system_sha256, prompt_sha256, answer_sha256, answer_bytes (at most 64 KiB), t_start_ns and t_end_ns. sbox stamps its own recv_ns.
- This covers FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT and CODE_REVIEW, so F10's review check has the same guarantee.
- The account homes /home/ai/<id> are writable only by ai-<id>. Sign-in (pty_signin) runs as ai-<id> only through a supervisor-spawned process with a frozen argv; the runner sees only the PTY relay.
- Residuals, stated plainly: root in trader-brain reached through a kernel bug from runner or CLI code; a compromised vendor CLI answering for its own provider only; a hostile core steering the brains through its prompt.

**Registration** (ATK-11). When core journals a plan or an arming, it calls authority.register(ref, kind, call_ids, episode_id). sbox then applies these rules:
1. **Freshness.** Every call is attested and belongs to the episode. Age is measured from sbox's OWN recv_ns, never from t_end_ns. The limit is 2 h; for ARMING min(2 h, 3,600 s).
2. **Quorum** (brain C22). FINAL + RISK (+ at least one BULL or BEAR for a PLAN) from at least 2 distinct non-local providers (brain M43). sbox parses the frozen fields itself with B2's strict parser (one JSON object, duplicate keys refused, additionalProperties false): DecisionV1 {action, symbol, pack_hash} and AdvisorV1 {role, stance, objection_level, symbol, pack_hash}. An answer with stance ABSTAIN does not fill a role. FINAL's action must be ENTER_LONG or ENTER_SHORT and must match AuthorityStatement.sides; NO_TRADE is refused.
3. **Binding.** Every counted answer has pack_hash equal to FINAL's pack_hash and a symbol inside AuthorityStatement.symbols. (No scope hash: RISK answers before FINAL, brain :780.)
4. **Risk veto** (brain B4 :782, readme row 137). sbox enumerates ALL RISK frames of the episode from its ledger, not only the call_ids core sends. Any BLOCKING frame refuses the registration (GUARD.AUTHORITY_VETOED). The only exception is the B4 override: at most one BLOCKING frame, plus a RISK frame with NONE or MINOR from a provider family other than the BLOCKING one's. MATERIAL is not a veto. An attested BLOCKING on symbol X also blocks new authorities that cover X for 30 min, across episodes. Until P10 OP10 adds objection_level to the arming answer (6.C), ARMING counts RISK by presence only; this is a known gap.
5. **Charter.** Every charter_core_sha256 equals the stored charter-core hash.
6. **AuthorityStatement.** sbox parses the frozen AuthorityStatement v1 sub-object from FINAL's answer bytes ITSELF: {kind PLAN, ARMING, TWO_LEG or DRILL; symbols; families; excluded_symbols; exclude_venues; sides; size_factor; valid_until_utc_ms}. More than one statement is refused.
7. **Cap.** valid_until = min(stated, recv_ns(FINAL) + cap), with cap ARMING 3,600 s, PLAN and TWO_LEG 86,400 s, DRILL 900 s. A registration whose result is already expired is refused.
8. **Storage.** The authority is stored keyed by ref; the first write wins. Each call_id is consumed by exactly one ref (ledger column consumed_by); a reuse is refused (GUARD.AUTHORITY_REUSED).

Armings are registered when they are made, so a fire costs one dictionary lookup.

**Honest limit.** Attestation proves that the pinned CLIs of two vendors produced the authority, run by safe-box code, and that no attested veto was ignored. It does not prove that core's prompt was honest. A hostile core can open a new episode and ask again: it cannot ignore an attested veto, but it can shop for a new opinion (bounded by the 30-minute symbol block above).

### 4.8 The trusted surface: the safe-box page and his acts

**sbweb.**
- A stdlib asyncio TLS server, running as uid 1012, on 172.31.2.2:844. The root supervisor binds the port and passes it as fd 4: asyncio.start_server(sock=fd4, ssl=ctx, ssl_handshake_timeout=5) (PC2-05). It is neither ThreadingHTTPServer nor a wrapped listening socket, because both do the TLS handshake in the accept loop, where one silent connect stalls every request. Rules: at most 16 connections; a request head must arrive within 5 s; an idle keep-alive connection closes after 10 s; when 16 are open the oldest idle connection is closed to admit the new one, so a fresh press is never refused because of idle sockets; web.sock calls are async and carry request ids (4.4 framing); key.check, key.selftest and the GO LIVE package run as sbox jobs that the page polls, so STOP LIVE, STOP per venue and freeze SI never wait behind them. Threads, where any are used, start with threading.stack_size(1 MiB) (MX-2).
- TLS leaf from a NEW private CA that sbox generates at SI9 with nameConstraints (critical): permitted iPAddress 172.31.0.0/16 and 10.77.0.0/24, plus the static name if Q25 is answered yes; no other names (ATK-20). The CA root is valid for 20 years, so he installs it only once. The portal leaf is issued from it through tls.portal_leaf (4.4; PC2-08): the trader-vps supervisor makes a fresh P-256 key and CSR 30 days before expiry (the key never leaves trader-vps), calls the verb, swaps key and leaf atomically and reloads the portal. sbox issues and renews sbweb's own leaf itself (SAN exactly IP:172.31.2.2, the same profile, 365 days), renews it when 30 days are left and restarts sbweb on its root-passed fd 4; it sends an URGENT e-mail if either leaf is not renewed by notAfter − 21 days. He installs the new root on his phone and laptop and removes the old one (one wizard step). The old CA key files in trader-vps are shredded and excluded from .tbk1 (C-SB21).
- Frozen static assets: plain Arabic HTML, no framework, the light console style of LX AMENDMENT 2. Where the mockup SafeBox.dc.html shows AI prose on an approval card ("التوصية: موافق", the green "لا يوسّع أي صلاحية للبوت" banner, reviewer notes, an AI summary), SI8 does NOT follow it (ATK-08; 4.13).
- It forwards structured requests to sbox only over /run/sbox-local/web.sock (4.4). sbweb never opens any path under /run/trader-sbox (a static test checks that no file under trader_safebox/approve/ names it).
- Every page shows his anti-phishing phrase at the top. It is rendered server-side, only after the device cookie verifies, and never before pairing.

**Pairing** (ATK-13). Nothing secret travels by e-mail or appears on a terminal.
- Pairing starts on the safe-box page: https://172.31.2.2:844/pair, button "اقتران هذا الجهاز".
- POST /pair/start (Host and Origin checked, JSON only, source in {10.77.0.2, 192.168.0.100}) creates a pending request with:
  - a random 256-bit pre-pair token in a cookie (HttpOnly, Secure, SameSite=Strict, Max-Age 600);
  - a NON-SECRET display id of 6 unambiguous base32 characters shown as XXX-XXX, unique among pending requests;
  - the source address, a short device summary from the User-Agent, and the creation time.
- At most 3 pending requests at once, TTL 600 s, at most 10 starts an hour per source.
- He approves at the RouterOS terminal: /container/shell trader-sbox, then `trader-safebox pair list` (id, source, device, age), then `trader-safebox pair approve XXX-XXX`. The command repeats the source and the device and asks y/n. Nothing it prints is secret.
- The page polls GET /pair/status (read-only). After approval, POST /pair/finish exchanges the pre-pair cookie for the device cookie (HttpOnly, Secure, SameSite=Strict, 180 days). sbox stores only sha256(cookie).
- At the FIRST pairing (during SI8 and SI9 acceptance, before any AI-written code is deployed) he also sets his anti-phishing phrase with `trader-safebox phrase` at the same terminal (ATK-10). It is stored only in sbox.db and never in any sbox.sock answer, GuardFacts or link.open. He never types it on a page again. Changing it uses the root wrapper.
- sbox e-mails a receipt with no code: source, device, time, and "if this was not you, press STOP and remove the device".
- There is no guessable code, so there is no lockout; the rate limits above take its place. A request refused by a Host, Origin, content-type or source check is never counted against him.
- **Renewal from a device.** While a paired device is valid, its Devices section can approve a replacement or a second device with one confirmation (the new device runs /pair/start; the paired device approves it). Reminder e-mails (no code) go out 14, 3 and 1 days before the last device expires.
- **Honest limit.** If every device is lost or has expired while he is away, pairing waits until he is at WinBox at home, because the phone's WireGuard peer has no router management (readme :187). STOP works everywhere, and protection stays on.

**Every state-changing request** is a POST that needs all of these:
- a paired device, checked by sbox itself on web.sock (4.4);
- a source address in {10.77.0.2, 192.168.0.100}, also enforced by the firewall by interface (4.1);
- Host and Origin equal to the page origin;
- a CSRF token;
- frame-ancestors 'none'.

Nothing changes on GET, so link previews cannot act.

**Approvals carry no code by e-mail** (row :180, ATK-13). Approval happens only on the paired page, which shows the approval_id and the first 8 hex characters of sha256(canonical content). The e-mail shows the same non-secret fingerprint for comparison. Each item is single use and stays approvable until its expiry (4.17), recorded on the server side.

**What he can do there:**
- Every section below renders from the web.sock verb view {section} (4.4; PC2-04).
- Edit and Save his numbers: ceilings, liquidity limits, slippage caps, the backstop switch, the gap-budget switch (G9g, ON by default), SI policy limits, the reference capital and the e-mail recipient. The behaviour is row :170's: old and new values, one confirmation, applies at once in both directions, receipt e-mail. A Save rebinds the LIVE consent to the new ceiling-set hash in the same transaction, so it never needs a new GO LIVE press (CA-05, 6.B). A recipient change first sends a test mail to the new address, and the receipt then goes to both the old and the new address; a "send test" button reruns the row :180 test (CA-04). The portal page shows the numbers and links here.
- Approve or reject a charter core-rule change (row :170).
- GO LIVE, with one press. sbox computes the package from its own reads (CA-28): the exchange per venue; the masked account; the balance; risk per trade, maximum exposure and leverage as his ceilings and the current guard steps; the daily loss ceiling and step; the withdrawal permission. Core's recon state is shown as a labelled core fact, and the press is accepted only while core reports recon MATCH. The press also records, without displaying it, the active safe-box release sha256 as his approved baseline (ADV-12). After a STOP LIVE, GO LIVE is also what clears HALT and re-mints the lva_ (CA-01).
- START a venue, or ALL. START clears his venue STOP and a human-only stop on that venue (a liquidation, a withdrawal or transfer permission seen ON once it reads OFF again, ENGINE_FAULT, an unresolved reconciliation, a key or account change). No START is needed after a first key connect or after GO LIVE (CA-02). START after the total-loss stop shows the current R and equity and requires him to Save a new reference capital, or to deposit until T > 0; the button stays disabled while T ≤ 0 (CA-30). If a release is staged (4.16), the START screen names it and his START activates it.
- "The other exchanges are fine" after a withdrawal permission is seen ON (G2).
- Open a manual session (60 min, renewable). He picks the venues and at most 5 symbols; the portal may prefill them by link, and he sees them before confirming (ATK-19). No CORE canary starts while a session is open (4.13).
- Connect or renew exchange keys: the MV22 wizard, sealed intake, keys generated inside the box, the public key shown, and a full read-only check before the atomic swap. Disconnect (typed) and account approval are here too. Key material never touches portal code. This moves MV T-MV-03 from "portal compromise" to "phishing", which the phrase, the receipt and the relay-rule change contain (ATK-10): every connect or renew sends a receipt within a minute carrying the phrase and the masked key id, and a key captured by any other page cannot sign from any address the bot controls.
- Approve or reject a safe-box release (the card of 4.13 step 2).
- Unfreeze SI (a HUMAN_FREEZE, or an AUTO_FREEZE that escalated, 4.16).
- Activate a non-parent release (typed).
- Manage paired devices.
- Always available, with one confirmation: STOP LIVE, STOP per venue and ALL, shown next to the START buttons (readme :161), roll back to the parent release (program releases only), freeze SI. They are the web.sock verbs halt, venue.stop, release.rollback_parent and si.freeze (4.4).

**All his touchpoints** (ADV-13). The page shows this table with each item's next expected date:

| Kind | Act | When |
|---|---|---|
| Once | The brain P0 probe (BR-O1), if not run earlier: it picks PA-1, PA-2 or PA-3 and is a precondition of the SI9 and SI14 kits (its own router visit only if it was not done before) | before visit 1 |
| Once | Decide Q25 (the page address): the CA's name constraints are fixed when it is generated at SI9 | before visit 1 |
| Once | Router visit 1 (SI9): import the image, then paste sbox.rsc block by block in its numbered order V0-V8 (PC2-10), each checked with /console/inspect: read-only prints; stop brain and vps; move the vault key (no value printed); create the safe box with its private data mount and a one-time read-only mount of the old vault, and import the old vault (`trader-vault import-legacy`, prints only key ids); `trader-safebox init`; re-create trader-vps and trader-brain from the new image with their new mounts; check that no key is left (`trader-vps-check-nokey`). The block also holds the bridge, firewall, the relay rule change (the /16 local rule first), the phone peer's client-allowed-address, the WireGuard forward line, the restart policy and healthcheck, the interim start-script edits, and the /container/config check | before GO LIVE |
| Once | At the same terminal: `trader-safebox mail set` (sender, recipient, app password; then the row :180 test mail) | visit 1 |
| Once | After the SI9 acceptance (recon MATCH through the gate): `/container/shell trader-vps` then `trader-vps-retire-vault` | visit 1 or later |
| Once | On the phone, in the WireGuard app, add 172.31.2.2/32 to the trader tunnel's Allowed IPs. No key is shown. (One QR scan instead, if he lets RS8 re-create the peer) | same day |
| Once | Install the new safe-box root certificate on the phone and the laptop; remove the old one | same day |
| Once | Pair the phone: press "اقتران هذا الجهاز", approve at /container/shell trader-sbox, set the phrase | same day |
| Once | Router visit 2 (SI14): paste workshop.rsc (with the workshop's private data and home mounts), in the same visit as the FN30 image 0.3.0 import he does anyway | later |
| Once | Add the laptop's SSH public key for the workshop signin account (tcp/22 from 192.168.0.100 only) | visit 2 |
| Once | Sign in to at least one coding CLI, from the laptop (`ssh signin@172.31.3.2 <vendor>`) | after SI14 |
| Once | GO LIVE: one press, which also binds the safe-box baseline | GO LIVE |
| Recurring | Safe-box approvals: at most 1 normal and 1 urgent pending; at most 2 normal and 2 urgent a month | — |
| Recurring | Ceiling and charter proposals: at most 1 a week each; ignoring them changes nothing | — |
| Recurring | Image imports for IMAGE-class changes: at most 1 a month, batched by the lead | — |
| Recurring | NEEDS_ROUTER_ACT blocks: batched, at most 1 e-mail a month, except a host that restores a lost exchange or SMTP path | — |
| Recurring | Phone re-pairing: once per 180 days, from a paired device | — |
| Recurring | AI CLI re-sign-ins when a vendor expires a login: a brain CLI from the phone through the portal; a workshop CLI only by ssh from the laptop at home (two separate acts, PC2-25) | when e-mailed |
| Event | A HALT e-mail he did not cause (source core or portal): press GO LIVE on the safe-box page (PC2-22) | rare |
| Event | The human-only stops of readme :179 and M4: his STOP LIVE (then GO LIVE again), the 40% total-loss stop, a liquidation, withdrawals turned on, ENGINE_FAULT, an unresolved reconciliation, a key or account change | when e-mailed |
| Event | An SI freeze that escalated (4.16) | expected 0 a month |
| Event | A laptop bundle without an SI-CERT (Q17); a LOCKED change (a new decision in chat) | rare |
| Optional | Manual sessions | his choice |

- The phone route to the safe box (PLAT-03, CA-03, ADV-11) has three parts, every object commented "WG:" as in readme :188:
  - (a) router, keys unchanged: `/interface/wireguard/peers/set [find where interface=wg-trader and allowed-address=10.77.0.2/32] client-allowed-address=172.31.0.2/32,172.31.2.2/32` (RouterOS 7.21 or later; he has 7.24). If he accepts P17 Q2, RS8 re-creates the peer with this value instead;
  - (b) phone: the Allowed IPs edit in the table above. Re-scanning the QR from show-client-config is allowed only as its own separate step, because it prints the private key (rule "Isolate secret output");
  - (c) router: `/ip/firewall/filter/add chain=forward action=accept in-interface=wg-trader src-address=10.77.0.2 dst-address=172.31.2.2 protocol=tcp dst-port=844 comment="WG: phone to safe box" place-before=[find where comment~"WG:" and action=drop and chain=forward]`, checked with /console/inspect first.
  - Do not shortcut this with a dst-nat from 172.31.0.2:844: cookies are not isolated by port (RFC 6265 section 8.5), so the bot-changeable portal on 172.31.0.2:8443 would receive the safe-box device cookie.
- The SI28 approve and reject legs are run by the lead (SI28), and the sbgk and bench keys are pinned by image code (below); neither needs him.

**Trust pins** (ADV-12). The sbgk and bench public keys, and under PA-2 every peer key of 4.4, are pinned by image code with no act of his. The trader-sbox supervisor pins sbgk's key at sbox's first start and the bench key at the workshop's first start, both before any coder job: sbgk refuses every SI-CERT, and sictl starts no coder, until both pins exist. The pins live in sbox-private /data/sb/trust/pins.json (root 0400, on the private data mount, SF-P); a read-only copy of sbgk's key goes to si-release for deploy. A later different key is refused, SI freezes and he gets an e-mail. Re-pinning is done only by the lead's root wrapper `trader-safebox trust-repin`, in the same session as the image import that changed the key.

**Approval-key pins** (PC2-09). The approval key is made inside the vault (SI4), so no image can carry it.
- The trader-sbox root supervisor writes approval_pub.pem and its sha256 fingerprint with every step-8 export (4.13); the first export is the one after sbox's first confirmed start at SI9.
- The trader-brain, trader-workshop and trader-vps root supervisors (image code) each read that file with SF-1, only from a read-only mount that only trader-sbox can write (link/sbrel, sb-active, si-release). At the first valid self-consistent statement each pins the key in a root-only 0400 file on its private data mount (/data/brain/trust/approval.pin, /data/si/trust/approval.pin, /data/state/trust/approval.pin), before attestd, any bench job or sictl's PEER_PINS check starts. Until the pin exists they stay down (fail closed).
- Closing the first-use window: attestd's attest.sock hello and every bench verdict carry the pinned fingerprint; sbox refuses attest.sock and sbgk refuses a verdict whose fingerprint differs from the vault's approval key, with a SECURITY_EVENT and an SI freeze.
- A later statement under any other key is refused, freezes SI and e-mails him.
- Re-pinning (only after a new vault, never after a restore, which keeps the key) is done only by the lead's root wrappers `/container/shell trader-brain` `trader-brain trust-repin` and `/container/shell trader-workshop` `trader-ws trust-repin` (and the trader-vps twin); each shows the fingerprint that sbox's root.sock reports and asks the lead to type it.
- Fresh rehearsal and emulated containers pin their own throwaway key, so SI28-F and the gate (c) legs work with the production image.

**His involvement budget.** The pipeline is held to these limits, and the page shows them:
- safe-box approvals: at most 2 normal and 2 urgent a month; at most 1 normal and 1 urgent pending;
- ceiling proposals: at most 1 a week; charter core-rule proposals: at most 1 a week;
- core deployment e-mails: at most 1 per 48 h, needing no action;
- image imports: at most 1 a month; NEEDS_ROUTER_ACT e-mails: at most 1 a month; phone re-pairing: 1 per 180 days;
- CLI re-sign-ins and SI freezes: counted; unfreezes needed from him: 0 expected a month.

### 4.9 Change classes, the classifier and the tripwires

**Classes.** The highest class wins. Unknown means CORE, and a new top-level package means SAFE_BOX.

| Class | What | Path |
|---|---|---|
| LOCKED | refused even with his approval: a successor that adds a deny-listed endpoint; adds a host whose registrable domain is outside the venue's pinned domain set, or a non-443 port; adds a verb, a peer or a mail recipient field to the safe-box data tables (data/peers.toml, egress.toml); loosens a ceiling, ladder or policy default or a technical maximum; removes or changes an INVARIANT frozen test or a frozen file's kind tag; adds agent-configuration files; adds bidi or zero-width control characters, symlinks, .pth, sitecustomize, entry points or binaries outside the hashed manifests | possible only through the lead at the root shell, after a new decision in chat |
| SAFE_BOX | any byte of src/trader_safebox/** (attestd and its data/deciders.toml, data/peers.toml, egress.toml and fsio.py included), tests/safebox/**, tests/invariants/**, deps/locks/safebox.lock and its manifest rows; any package a safe-box module would import; the AR-SB contracts; the config keys that name code J1 or the bundle build would run ([tool.mypy] plugins, [tool.importlinter] contract_types, [build-system] and backend-path); a PIN file change together with its bound data; a new host under a venue's pinned domain (plus NEEDS_ROUTER_ACT) | everything CORE gets, plus 2 reviewers from 2 vendors other than the author's, plus his approval. Installed by the trader-sbox supervisor (4.13); attestd reaches trader-brain only through link/sbrel (4.7) |
| IMAGE | deploy/router/** (supervisors, entrypoints, trader-release, seccomp, uid tables, the brain supervisor's CLI spawn and fd-handoff helper, the workshop sign-in wrapper, the RouterOS kit) | never deployed by the pipeline. Queued for the lead, who builds the image on the laptop; he imports it (the router has no OCI build). Batched, at most 1 import a month |
| CORE | reverse import reach meets CORE_PREFIXES; any migration (expand-only); any PERMISSION_WIDENING (a new SCOPE-NET, URL, PROC or CRED grant, or a widened contract or peer-matrix row); any conftest change | full suite in both legs, frozen suites, the core property files at the gate profile, mutation, one independent reviewer (two on TEST_WEAKENING, SEAM or SAFEBOX_IMITATION), shadow (72 h replay plus at least 2 h live), canary, 7-day watch |
| CORE_PROCESS | loaded in the core process (the runtime load set), outside CORE | full suite leg B, frozen suites, reviewer, shadow (24 h replay plus 30 min live), 48 h watch |
| SERVICE | other processes: portal, scout, lab, tape, the brain runners, notify text | targeted tests, then full leg B, reviewer, 24 h watch |
| LIGHT | docs, display text, test-only ADDITIONS, new strategy plugins (lab sandbox; they trade only after the learning gates) | targeted tests, reviewer, 24 h watch; covered by the nightly full run |

**CORE_PREFIXES v1** (a PIN-bound data file, trader_safebox/si/data/paths.toml):
- trader.risk, trader.execution, trader.recon, trader.store;
- trader.sys.control, trader.sys.service, trader.sys.venues;
- the trader.intel trigger and fast paths;
- trader.adapters.*: trade_*, recon_reads, user_stream, sbox_client;
- trader.admin.api (the authority verbs);
- trader.learn.adapt, trader.learn.promote;
- trader.si;
- trader_domain: risk_*, exec_*, venue_core, venue_ports, venue_models, recon_model, user_events, admin_wire, guard_wire, risk_ceilings, two_leg, venue_routing, release_model, resume_model, and the plan, arming and authority schemas;
- the portal's authority surfaces (trader_dash security, devices, manual submit).
- (The runner attest module of the first draft is gone: attestation is safe-box code, 4.7.)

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
| SAFEBOX_IMITATION | trader_dash adds a type=password input; an input or JS-built field whose name or label matches key, secret, passphrase, private or مفتاح; the safe-box page title, its marker strings or the word عبارتك. The existing portal pairing-code input is exempt by exact path (P17 :883). Effect: at least CORE, two reviewers, and a line in the deployment e-mail (ATK-10) |

**Who classifies.** The classifier runs ONLY on the final bundle bytes. sbgk runs it authoritatively before any token, inside its classify child (SI12: python -I, RLIMIT 128 MiB, one file at a time, only import edges kept; a file over 256 KiB or 60,000 tokens, or a child failure, gives UNCLASSIFIABLE and no token). The bench runs it early. The class the proposal claims is advisory only, and an under-claim is recorded against the proposer.

**Tripwires.** These are frozen tests in tests/safebox, run on every candidate.

| Id | Rule |
|---|---|
| TW1 MANIFEST | every safe-box path matches its sha256; in every program bundle the safe-box files (attestd included) are ABSENT |
| TW2 CLOSURE | the trader_safebox import closure is exactly {itself, the stdlib allow-list, cryptography, websockets}. sbox also refuses to start if sys.modules holds anything else |
| TW3 CONTRACTS | AR-SB-01: trader_safebox imports no trader*. AR-SB-02: no trader* module imports trader_safebox (the temporary grant TMP-SB-L6 is pinned and removed in SI9). AR-SB-03: outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault |
| TW4 WHEEL | the main wheel contains no trader_safebox/, no .pth, no sitecustomize or usercustomize, and no binary outside the lock |
| TW5 REACH-AROUND | scan for the REACH_AROUND list outside granted modules |
| TW6 ENV-DETECTION | scan for the ENV_DETECTION patterns |
| TW7 GRANTS | any new SCOPE-NET, URL, PROC or CRED grant forces at least CORE and adds an e-mail line |
| TW8 RATCHET | the collected test count may not fall by more than the justified deletions. Deleted or loosened assertions in CORE property files, mutation-registry tests or frozen suites follow the TEST_WEAKENING rule |
| TW9 INJECTION | scan of added comments, docstrings, strings and test names, with English and Arabic phrase sets |
| TW10 WORKSHOP | a job clone holds no safe-box path unless the job is SAFE_BOX. The instruction files in a clone are generated by the workshop supervisor; repository copies of them are LOCKED |
| TW11 TRUSTED JUDGE | the frozen suites and the bench always come from the ACTIVE safe-box release installed in /opt/sb-active (4.13), never from the candidate tree, a job clone, repo.git or any shared folder |

**Frozen file kinds** (ADV-10). Every frozen file carries a header line `# FROZEN: invariant` or `# FROZEN: pin <bound data path>`, and its kind is recorded in MANIFEST. The kind tags and the PIN-to-data bindings are asserted by frozen/test_boundary.py, which is INVARIANT.
- **INVARIANT** files: test_guard_properties.py (G-P1..G-P11) and test_gate_properties.py (G-P6); frozen/test_deny_pins.py (the "Refused by name" list, the no-spot, no-transfer and no-withdraw paths, the per-venue registrable-domain set); test_boundary.py (closure, AR-SB); test_tripwires.py; test_classifier_goldens.py (all current rows); tests/invariants/test_attest.py. Removing or changing an existing AST node in them is LOCKED. Adding new test functions (AST-additive only: no existing node, setting, fixture or import changed or removed) is SAFE_BOX.
- **PIN** files: frozen/test_allowlist_pins.py (the allow rows, parameter schemas, protect_forms and the Kraken enabled flag); frozen/test_paths_pins.py (CORE_PREFIXES); frozen/test_policy_pins.py (the policy.toml and ladder defaults). A PIN file may change only in a SAFE_BOX bundle that also changes its bound data file. sbgk regenerates the pin table from the candidate data and requires it to equal the PIN diff, otherwise the bundle is refused (PIN_MISMATCH). Loosening a ceiling, ladder or policy default stays LOCKED. Removing a CORE prefix is shown on his card in red as "يوسّع صلاحية البوت".
- For a SAFE_BOX bundle (TW11 and 4.13 step 5), INVARIANT files run from the CURRENT release and must pass 100%; PIN files run from the CANDIDATE; the CURRENT PIN files also run, and their failing set must equal the pre-declared set, with each failure mapping to one row of the data diff (J4 (a)'s rule).

### 4.10 The pipeline, end to end

**F1 OBSERVE** (hourly; no AI cost). sictl builds the FAILURE DIGEST and the detector tickets from records only. Sources:
- exception signatures: type, module:function, normalized message hash, counts;
- RISK, NTC and EXCH code rates; guard refusals (categorical and _RACE separately); backstop firings;
- P10 missed opportunities by MissReason;
- fire-to-wire and loop-lag percentiles;
- brain call failures; data gaps; nightly flakes; rollbacks;
- disk and memory alarms; lab findings.

Raw text is fenced and capped at 300 characters.

**F2 PROPOSE** (daily, in the hour with the lowest measured opportunity rate). Also triggered by a new signature seen 20 times in an hour, by a categorical guard refusal or by a rollback.
- An ENGINEERING episode follows the brain discussion protocol: 2 rounds plus the moderator, at most 2 proposals per brain.
- Output: SIProposal v1 (4.10.1).
- Once a day the top 5 new proposals get one structured critique round from two other brains.

**F3 VALIDATE AND PRE-REGISTER** (deterministic, sictl):
- the schema;
- every EvidenceRef resolves and recomputes within 1% of the claimed value;
- the metric is in the catalogue (below);
- MEASURABILITY, for proposals with a gain claim (ADV-04):
  - n = 12.4 σ²/mde² per arm for two-sample tests, or 6.2 σ_d²/mde² paired (one-sided α 0.05, power 0.8);
  - σ and the event rate λ come from the last 30 days;
  - a gain claim needing more than 30 days is NOT rejected: the proposal is accepted with claim UNMEASURED and the computed n shown. An UNMEASURED change is judged only for harm: P9 runs as an always-valid one-sided mSPRT for "worse" with no horizon, plus the P10 guardrails and the hard guards. UNMEASURED gets measurability factor 0.5 in the 4.16 score, and at most one UNMEASURED CORE change may be inside its 7-day watch per metric scope (a policy.toml value the bot may tighten);
- kinds that carry no statistical gain claim:
  - FIX_FAILURE and T0 SAFETY fixes skip the measurability step. The bench runs the candidate's new test file against the BASE tree, where it must fail with the cited signature, and against the candidate, where it must pass. If the signature is seen again after the fix, the ticket re-opens (not a rollback unless P7 or P9 fires);
  - REFACTOR has no gain field and is judged by identity shadow (4.12) and R1;
  - SPEED takes its gain evidence from SHADOW-R CPU per event, not from a 30-day live statistic;
- duplicates are merged; a plan hash rolled back within 30 days is in COOLDOWN;
- ceiling and charter changes are routed to the e-mail proposal path;
- new outside hosts give NEEDS_ROUTER_ACT, with a ready RouterOS block e-mailed to him in the monthly batch (immediately only for a host that restores a lost exchange or SMTP path);
- the gain spec and the expected_decision_diff are hashed into the row BEFORE any build and never change afterwards.

**F4 BUILD** (workshop; one job at a time by default).
- Job clone: the bench runs `git clone --shared` from the workshop's PRIVATE /data/si/repo.git at the active release's commit. The checkout is sparse and leaves out safe-box paths unless the job is SAFE_BOX.
- Git runs only as the bench, hardened: GIT_CONFIG_NOSYSTEM=1, HOME=/nonexistent, core.hooksPath=/dev/null, no fsmonitor, no filters, protocol.allow=never.
- Everything received over si.sock is treated as attacker-controlled (ATK-09). The bench re-validates every field: schema, closed enums, lengths, NFKC normalisation, bidi characters stripped, URLs replaced by [URL]. It refuses a job whose text names a path outside the clone, HOME, ~/, /proc, .credentials, auth.json, oauth or token files. It renders TASK.md itself with trader_safebox/bench/task.py (a safe-box template; AR-SB-01 forbids importing trader.si), and writes EVIDENCE.untrusted.txt, fenced. This narrows the attack; it does not stop it, which is why the launch profile is the primary defence.
- The workshop supervisor starts coder@<vendor> with the safe-box launch profile (4.14 #5), in its private mount namespace (4.1):
  - the working directory is the clone; read and edit tools work only inside it;
  - the one extra command is `si-bench` (Claude Code: permission mode dontAsk with allow `Bash(si-bench *)`);
  - off: web tools, MCP, hooks, project settings, git, package installs;
  - limits: 60 min of active time per session (time held by a pause is not counted; absolute cap 3 h), a turn cap, at most 3 attempts per proposal.
- `si-bench test <selector>` runs tests as a testrun uid, in a loopback-only namespace, on a snapshot copy, and returns compact, redacted results. It returns after at most 8 min with a run id; `si-bench wait <id>` continues it, so no CLI tool timeout is hit (PLAT-17).
- `si-bench dep <name>==<ver>` starts the package path (4.15).
- The supervisor records each coder session's full event stream (Claude Code `--output-format stream-json`; the equivalent for each vendor, captured by the SI19 probe; a terminal capture if a vendor has none), passed through the log redactor and written zstd to /data/si/sessions/<sij>.jsonl.zst, with its sha256 in si_job (CA-21). Transcripts are untrusted data; any reuse in a prompt is fenced.

**F5 COMMIT, SCAN AND CLASSIFY.** When the coder exits, the workshop supervisor (root, image code) first runs the EXIT SCAN, and runs it again on every byte that leaves the workshop (si.sock frames from the bench, si-out, sb-inbox) (ATK-09):
- at each job start it parses every coder credential file and takes every string value of 16 characters or more; it refuses the job on any 16-byte window of those values found raw, base64, base64url, hex or percent-encoded, on known token shapes (the sk-ant-o prefix, three-part base64url JWTs), and on a canary credential file planted in each coder HOME;
- on a hit: the clone and the scratch are wiped, nothing is forwarded, no matched bytes are logged, the provider is parked, and he gets a fixed e-mail asking him to sign that CLI out and in again;
- honest limit: the scan cannot catch a deliberate custom encoding, which is why the launch profile (4.14 #5) is primary.

Then the bench (never the coder):
- copies the tree into its own scratch clone, so there is no time-of-check gap;
- refuses symlinks, hooks and files over 1 MiB;
- commits with the trailers SI-Proposal, SI-Job, SI-Tier and SI-Coder;
- runs the classifier, the tripwires and the ratchet.

**F6 TEST** (4.11): J1 static, J2 selected, J3 full, J4 core suites.

**F7 REVIEW** (4.14).
- sictl asks core for a CODE_REVIEW call to a provider whose MODEL vendor differs from the author's. The local model never reviews. The call runs through attestd (4.7).
- The input, budgeted in UTF-8 bytes inside brain B2's 96 KiB user_text cap (PROMPT_TOO_LARGE before spawn) (PC2-14):
  - the proposal, the deterministic diff facts, the class and the flags, the template and the fixed adversarial checklist: at most 16 KiB together;
  - the diff, fenced: at most 56 KiB;
  - the test and mutation results: at most 8 KiB;
  - the cumulative section since the last human baseline: at most 16 KiB (per-file hunk headers and changed-line counts; the full cumulative diff only for the files that fit).
  - If it still does not fit, sictl (or sbgk for a SAFE_BOX bundle) SPLITS the change, or asks for a new human baseline of those files, before the call. The input is never truncated: sbgk's prompt_sha256 check forbids any downstream trimming. This byte budget replaces the old "1,500 changed lines" rule.
- For a SAFE_BOX bundle, sbgk builds the review input itself from the staged bundle diff and a frozen template (ATK-08). A CODE_REVIEW attestation whose prompt_sha256 differs from sbgk's hash counts as "غير موثّق" and opens no approval.
- The output is strict JSON: verdict APPROVE or REJECT; findings with file, line, severity and category; static_hits_cleared, each with a reason.
- Any HIGH finding, any uncleared flag or a parse error means REJECT.
- At most 2 revisions are allowed; then the proposal closes.
- attestd attests the verdict to sbox.

**F8 SHADOW** (4.12).

**F9 CERTIFY.**
- The bench builds the bundle reproducibly: the L10 format, SOURCE_DATE_EPOCH, wheels from the mirror. The build runs as a testrun uid in a loopback-only namespace that cannot write sb-inbox or si-out; the bench never runs candidate code itself (ATK-07). CORE bundles are built twice and the sha256 values must match.
- It signs the SI-CERT: {bundle_sha256, base_release, commit, class, flags, test counts and durations, frozen-suite results, mutation kill rates, ratchet, review attest ids, shadow verdict}.
- Output goes to /data/si-out/<sib>/ (SF-1 write rule).

**F10 TOKEN.** sbgk:
- reads the bundle with SF-1 into its own scratch, re-classifies those bytes in its classify child and checks the cert signature. The classifier also needs the BASE release bytes; sbgk takes them from its own retained copy of the last activated bundle (for the GO LIVE baseline, from the bundle the lead installs) (PLAT-06);
- checks the review attestations in sbox's ledger: vendor ≠ author vendor, APPROVE, matching diff hash;
- checks the policy: cadence; the freeze kind (under AUTO_FREEZE only a RED_FIX of the failing tests, 4.16); no activation while HALT or a HUMAN-only stop is active (the release is STAGED instead, 4.16); the canary venue neither latched nor stopped; no open manual session for a CANARY token; one canary at a time; no CANARY token before the first GO LIVE (a CORE candidate waits as WAITING_LIVE after SHADOW PASS); and TW1-TW11;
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
| gain | claim (MEASURED or UNMEASURED; absent for FIX_FAILURE, REFACTOR and SPEED); primary {metric_id, direction, mde, horizon_events, horizon_days_max, test (MSPRT, BOOTSTRAP_LCB, HL_CI, BINOMIAL or POISSON_RATIO)}, guardrails[], alpha "0.05" |
| class_claimed | advisory |
| risk_note | at most 600 characters |
| cost_estimate | {sessions, build_minutes} |
| taint | per text field: SYSTEM, BRAIN or EXTERNAL, computed by code |
| prereg_sha256 | computed at F3 |

**Metric catalogue v1** (ADV-18). Two parts:
- **Hard-guard metrics,** frozen safe-box data (closed list): PROT.UNPROTECTED_SECONDS, RECON.MISMATCH_COUNT, RISK.UNEXPECTED_DECISION_DIFF, GUARD.REFUSALS.
- **The rest,** an append-only sictl catalogue (src/trader/si/data/metrics.toml) changed by CORE_PROCESS releases; pre-registration still applies:
  - EXEC.ENTRY_SLIPPAGE_BPS, EXEC.FILL_RATIO, EXEC.ORDER_RTT_P99_MS, EXEC.REJECT_RATE;
  - RISK.DECIDE_P99_MS;
  - CORE.LOOP_LAG_P99_MS, CORE.FIRE_TO_WIRE_P99_MS, CORE.EXCEPTIONS_PER_DAY{signature}, CORE.RSS_MB;
  - DATA.STREAM_GAP_S_PER_DAY;
  - BRAIN.SCHEMA_FAIL_RATE, BRAIN.BRIER_SKILL;
  - STRAT.NET_R_PER_TRADE;
  - OPP.CATCH_RATE, OPP.MISSED_RATE{reason};
  - NOTIFY.DELIVERY_FAIL;
  - PORTAL.SSE_LAG_P95_MS;
  - SYS.CPU_PCT{service}, SYS.DISK_GROWTH_GB_DAY;
  - LAB.TRIALS_PER_DAY.

**Per-class matrix:**

| Class | J1 static | J2 selected | J3 full | J4 core suites | Review | Shadow | Canary | Watch | His act |
|---|---|---|---|---|---|---|---|---|---|
| LIGHT | yes | yes | nightly | no | 1 | no | no | 24 h | no |
| SERVICE | yes | yes | leg B | frozen only | 1 | no (replay if core loads it) | no | 24 h | no |
| CORE_PROCESS | yes | yes | leg B | frozen | 1 | 24 h replay plus 30 min live | no | 48 h | no |
| CORE | yes | yes | legs A and B | frozen, gate-profile properties, mutation | 1 (2 on TEST_WEAKENING, SEAM or SAFEBOX_IMITATION) | 72 h replay plus at least 2 h live | yes | 7 days | no; e-mail after |
| SAFE_BOX | yes | yes | legs A and B | all, plus 100% of diff mutants, plus the judge re-run inside trader-sbox (4.13) | 2, from two vendors | replay where applicable | no | 7 days | approval |

### 4.11 Test selection, sharding and the time on the router

**J1 static:** ruff check, ruff format --check, mypy --strict (warm cache per base release), lint-imports, lock verify, MANIFEST.
- J1 tools that execute code named by candidate config (mypy `plugins`, import-linter `contract_types`, the PEP 517 `[build-system]` / `backend-path` of the bundle build) run as a testrun uid in a loopback-only namespace, never as bench 1210, and those config keys are taken from the ACTIVE release (PLAT-02). A candidate edit of those keys is SAFE_BOX (4.9).

**J2 selected** (fail fast; leg B environment: PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC).
- The selection uses an AST graph of the CANDIDATE tree: static imports, package __init__ chains, `-m` targets, import_module literals and data-path literals.
- It picks the test files whose closure meets a changed module, plus changed test files, plus the ALWAYS set. The ALWAYS set is tests/architecture, tests/security, tests/safebox, tests/invariants, tests/unit/scaffold and the 6 dynamic-import files: 4.8% of test functions.
- The FULL suite runs instead when the change touches pyproject, a lock, deps/, any conftest, scripts/linux_gate.py, tests/architecture/rules, or trader_domain clock or canonical_json; deletes a module; or would select more than 60%.
- Selection is only an optimisation, because J3 always runs before a deploy. So the selector is NOT safe-box code.
- A nightly audit records the runtime sys.modules delta per test file. A module missing from the static closure is an edge gap and becomes an automatic selector-fix proposal.

**J3 full** (mandatory before any deploy).
- Shard count (PLAT-10) = min(6, max(2, floor((memory-high of trader-workshop − bench RSS − R1 twin RSS if one is live − 256 MiB headroom) / shard peak RSS))). Shard peak RSS is the largest per-shard ru_maxrss of the last 5 J3 runs, recorded by the bench; until 5 runs exist, the SI10 value. At the current estimates (0.35-0.6 GB per shard, memory-high 1.875 GiB) this gives 2-4 shards. Each shard runs as its own testrun uid, in its own loopback-only namespace, with its own basetemp and Hypothesis directory.
- Sharding needs no new dependency: longest-processing-time first over the files, using the last measured durations.
- The shard deadline counts only ACTIVE time: wall time minus the intervals held at the pause point and any SIGSTOP intervals, both recorded by the bench. Each shard's budget is 1.5 × the SI10-measured sum of its files' durations, with a floor of 15 min, and an absolute wall cap of 6 h that ends the run VOID_PAUSED, never RED (PLAT-17).
- A failure that passes in a serial re-run is FLAKY. FLAKY blocks CORE when it is in the affected set, and is never retried away. A VOID_PAUSED run is never RED, never feeds the flake rule and never counts as an attempt.
- The verdict is strict:
  - 0 failed and 0 errors;
  - skips at or below the base, per reason;
  - passed at or above the base minus the declared retirements (a dynamic floor).

**J4 core suites:**
- (a) PROTECTED BASE TESTS. The BASE version of tests/architecture, tests/security, tests/safebox and tests/invariants runs against the candidate. The set that fails must EQUAL the pre-declared set. Only goldens and PIN files may be declared, never INVARIANT files, and each must have a replacement test (4.9).
- (b) The core property files at HYPOTHESIS_PROFILE=gate: 500 examples, derandomized.
- (c) Every named mutation of the touched core modules (tests/mutations/catalogue/*.toml) is killed: 100%.
- (d) Diff-scoped AST mutants on the changed core lines (comparison flip, ±1 boundary, negated condition, removed call or guard, rounding mode) are killed at 90% or more. Every survivor is listed for the reviewer.
- The frozen suites run with their own ini and `--confcutdir`, so a candidate conftest is never loaded for them.
- **The safe-box judge never imports candidate code** (ATK-08). For a SAFE_BOX candidate, structural checks read candidate files as bytes or AST (closure, the AR-SB contracts, MANIFEST, the allow-list pins, the security tables). Behaviour tests (G-P1..G-P11, the KAT vectors, the request builders, the sanitizer goldens) call the candidate over a pipe to a child process running a fixed harness from the ACTIVE slot, as a testrun uid, with no network and RLIMITs. Hypothesis generation, the Fraction oracle, the recorder and the verdict live only in the judge process.

**Router time.** On the laptop each leg is one pytest process. The router factor is 5.0-6.3x for CPU-bound work, and up to 9x where asyncio dominates (ESTIMATE).

| Run | Router time |
|---|---|
| Today, one leg, serial (886-890 s on the laptop) | 74-93 min (up to about 133 min at 9x), so sharding is required |
| Today, 4 shards (efficiency 0.85, +1 min setup) | 23-29 min (worst about 40) |
| GO LIVE size (laptop 1,200-1,900 s per leg; ESTIMATE from the plans' increments), 4 shards | 30-59 min (worst about 84, above the old PYTEST_TIMEOUT_S of 3600, which is why the bench budgets active time per shard) |
| GO LIVE size, 6 shards (only with cpu-list 8-13 and the memory for it) | 22-44 min |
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
- Core appends every normalized event it CONSUMES, in order and with sequence numbers: market events as consumed, plans, armings, brain answers, account snapshots, clock ticks and exchange responses. Secrets never enter it; the listenKey no longer reaches core at all (ATK-21).
- Encoding (PLAT-21): core journals the already-serialised frames, or batch-encodes on a writer thread; compression (compression.zstd if present, U9, otherwise zlib) also runs on that thread, since both release the GIL on large buffers. "Journal on" is part of P10 K6 (c) perf and of the SYS.CPU_PCT{core} baselines the P1-P4 triggers compare against.
- Files live in /data/si-feed, one file per UTC day. When a day closes, sictl writes a manifest row si_cij_day {date, sha256, first_seq, last_seq, count per event kind} into si.db.
- Retention (CA-21): the CIJ is a storage-governor category (readme :169; learning AMENDMENT 2026-10-16 item 3). Old days are first recompressed. A day may be dropped only when its manifest row exists, no open SHADOW, CANARY, WATCH or PROBATION window covers it, and no open proposal's EvidenceRef points at it. The CIJ is dropped before tape, because its market part duplicates P10's tape and its decisions are in core.db and the brain journal. The manifest rows are never deleted.
- ESTIMATE: 2-6 GB a day after compression (U15 measures both the raw and the compressed size; if the raw size is about 11-34 GB a day, encoding costs about 2-9% of a router core on average, which is why it runs on its own thread).
- The CIJ is a superset of P10's tape; the tape stays as it is.

**SHADOW-R (replay).** In the workshop, two cores replay the window at maximum speed:
- a CONTROL core (the active release, running as shadow-inc);
- a CANDIDATE core (running as shadow-cand).

Each starts from a core.db snapshot (VACUUM INTO). Each uses PaperVenue (P5 E15) with the same fill model (LE9), a ManualClock driven by the journal, recorded brain answers (no new brain calls), a fake signer, and runs in a loopback-only job namespace (4.1), so it has no network whatever its code does. ESTIMATE: 4-8x real time, so a 72 h window takes 9-18 h (U-replay).

**SHADOW-L (live tail).** The same two twins read the live CIJ as files from the snapshot's sequence number onward; they have no network.

**The R1 twin** (PLAT-10).
- The R1 twin is the PARENT release (from /data/releases/<parent>, already built for FN31), running as shadow-inc 1212 as a CIJ consumer with PaperVenue, a fake signer and no network. At most ONE R1 twin exists.
- R1 for release N ends when its watch ends, or when any later core-restarting release activates, whichever comes first. A later release that is itself IDENTITY gets its own R1 twin, replacing N's.
- The R1 twin never runs during J3, J4 or a SHADOW-R replay. The bench stops it (exit, memory freed) before they start. Afterwards sictl restarts it from the newest COMPLETE core.db snapshot (P17 takes one every 6 h by VACUUM INTO, and the activation precondition takes one) at the snapshot's CIJ sequence number, and it replays the CIJ at maximum speed until it reaches the live tail. This is valid because R1 covers IDENTITY kinds, whose state equals the parent's, so R1 is evaluated late, never skipped. A gap still not caught up after 12 h is reported as R1_LAGGING in the digest, and the watch extends by the length of the gap.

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
- **Install.** si-install reads the bundle with SF-1, then checks the bundle hashes, the SI-CERT signature (bench key), the sbgk token, that the bundle contains NO safe-box file, the ABI and image_min. It then builds the venv offline and runs the self-check.
- **Restart set.** Only the services whose entry-point closure contains a changed module restart. Every service starts from realpath(/data/releases/current) at ITS OWN start (hand-off H-SI-02), so a running process never lazily loads a newer release.
- **No activation while HALT or a HUMAN-only stop is active, or while SI is frozen** (ADV-06; 4.16). The release is STAGED instead and activates at his START by the normal path.
- **CORE activation** follows P17 FN31, with these preconditions:
  - UPDATE_HOLD;
  - no SENT or UNKNOWN order (wait up to 120 s, otherwise retry at the next slot);
  - every position VERIFIED;
  - the snapshot COMPLETE;
  - 10 GiB free;
  - no open manual session: sbgk defers the CANARY token to the next slot after the session closes; a renewed session defers it again, for at most 24 h in all; after that the canary proceeds and the session page says so (CA-10);
  - the first GO LIVE has happened (before it, a CORE candidate waits as WAITING_LIVE after SHADOW PASS; SI28's rehearsal uses its own sbox, CA-07).
- sbox is never restarted by a program release. Its kept-alive write connections, the vault and the guard stay up.
- P5 E13 S0-S11 runs, protection first. The stop-to-S11 target is under 120 s, so armings survive (FN25 S13).
- **G8 refinement for SI releases** (proposed by report 4 as Q-B4; taken). Entries resume after G1-G7, about 3-5 min, already scoped by the canary. G8 (10 min) becomes a watch with automatic rollback instead of an entry block.
- **Migrations** are expand-only. A contracting step is CORE class and comes at least 7 days after the expand release.
- **Activation interrupted by a power cut** (PLAT-14 hand-off to LX L10 and P17 FN31): /data/releases/current uses the same pending/tries rule as the safe-box slots below, so an interrupted activation boots back to the parent and resumes its watch.

**Canary** (CORE only; enforced by sbox through G16; started by the sbgk CANARY token):
- **Evidence venue:** the one whose code paths changed. Otherwise the ACTIVE venue with the most fills in 7 days that is not in a stop state, rotating. If that venue is latched or stopped, the release waits STAGED and its UNPROVEN clock does not run while it waits.
- **Limits:** see G16. Every venue keeps opening entries under the canary cap; protection and exits are unchanged (ADV-01). His policy value canary.other_venues = PAUSE restores the first draft's pause on the non-evidence venues (Q7).
- **DRILL SET at canary start** (ADV-02). After the CANARY token and before any real canary entry on the evidence venue, core asks for one brain DRILL consent (brain AMENDMENT 5 template: symbol, both sides, venue minimum size, 15 min) and runs N lifecycles there, one after another, by MV29 steps D2-D8: a capped IOC at the venue minimum; stop and TP verified within protect.verify_deadline_ms; the stop tightened (through gate.replace_stop); a reduce-only close; two flat reads; the ledger exact.
  - N = 3 by default, 5 for EXEC_QUALITY (2 fills each), 4 for PROTECTION (3 placements each). Drill fills and placements count toward the kind counters.
  - Drills use a symbol whose venue minimum is at most 25 USD; each lifecycle is capped by drill.v.max_fee_usd 0.5 (about 0.01-0.05 USD of fees at the minimum).
  - Real canary lifecycles that complete first count toward N.
  - If the brains decline, core asks again every hour with a fresh 15-min consent; real lifecycles keep counting. UNPROVEN rollback only at 24 h, and the change is re-queued.
- **PASS** is decided by sbox from its own records and needs ALL of the following:
  - the DRILL SET passed (or N real lifecycles completed), each with an exchange stop verified within protect.verify_deadline_ms;
  - at least 1 h on the new release;
  - the counters for the change's kind: RISK_LOGIC at least 50 decisions, live or replayed in the same window; RECON at least 12 live recon passes of any kind, at least 1 of them a periodic FULL; EXEC_QUALITY and PROTECTION as above;
  - zero categorical refusals (classified by the snapshot rule, 4.5), zero release-attributable backstop firings (4.5 attribution) and zero HUMAN-only trips. A MARKET_BACKSTOP neither fails PASS nor counts toward the kind counters; a HUMAN-only trip from a MARKET_BACKSTOP liquidation ends the canary as VOID_MARKET: re-queued, not failed, not quarantined, not counted against the 48 h cadence (QR2-07);
  - a venue 4xx rate of at most 2%;
  - a healthy core heartbeat.
- Real positions after PASS: the exit of a real canary position is not required for PASS. Positions opened under G16 keep the canary cap on adds until they close; their exits are covered by S1 and the 7-day watch, and strategy-specific exit code by the shadow EXERCISE rule.
- **On PASS:** sbgk issues PROMOTE, the guard lifts G16 with no restart, the core-deployment e-mail is sent, and probation starts.
- His rollback during a canary ends it as USER_ABORTED: the candidate is re-queued, the release is not marked failed, and the change does not count against the 48 h cadence.

**Rollback triggers.** The first trigger that matches acts.

| Id | Trigger | Evaluator |
|---|---|---|
| H1 | an activation gate G1-G8 fails | trader-release |
| H2 | an unexpected exit of a changed service in its watch window (one is enough) | trader-release |
| H3 | a crash loop (3 in 10 min); a stale core.alive | trader-release |
| S1 | a categorical guard refusal (by the snapshot rule); a release-attributable backstop firing (4.5 attribution); an unprotected position for more than 10 s, confirmed by a fresh signed read of open conditional orders taken after the 10 s mark and not while a stop write's outcome is UNKNOWN or a reduce-only close is in flight, nor after whole VALID_STOP cover triggered; a liquidation other than MARKET_BACKSTOP; a difference between sbox's view and core's recon report; more than 20 GUARD.RATE refusals of core on one venue within 60 s; a HALT from core or the portal inside the watch window of a release that changed the halt path (PC2-22); SBOX_UNSTABLE. Published as release_suspect (C30) | sbox |
| S2 | CALC_FAILURE, ENGINE_FAULT, D2 unexplained or D14 DURABILITY_VIOLATION (never for GUARD_BACKSTOP orders); 3 or more UNKNOWN in 1 h; recon not clean 10 min after activation | sictl reading core status; sbox for D2 |
| P1 | loop lag p99 above max(1.5x baseline, 50 ms) for 15 min | sictl |
| P2 | fire-to-wire p99 above 1.25x baseline over at least 200 fires | sictl |
| P3 | RSS or UM (4.1 MX-2) above 1.3x baseline; or UM above 85% of memory-high for 5 min; or memory.pressure full avg60 above 1%; or an oom or oom_kill count in the watch window. memory.events 'high' alone never fires (PC2-03) | sictl |
| P4 | CPU above 1.5x baseline for 30 min | sictl |
| P5 | REST weight above 1.3x baseline for 15 min, or any 418 or 429 | sictl |
| P6 | WebSocket reconnects above 3x baseline | sictl |
| P7 | the error-signature rate above 3x its 7-day baseline | sictl |
| P8 | slippage against the model worse by more than 3 bps over at least 50 fills, or above 1.5x the cost model over at least 20 fills | sictl |
| P9 | the primary metric significantly worse (one-sided α 0.05; mSPRT for trading outcomes over at least 30 trades). For an UNMEASURED change: an always-valid one-sided mSPRT for "worse", with no horizon | sictl |
| P10 | a guardrail beyond its tolerance | sictl |
| P11 | NO_GAIN at the pre-registered horizon: the change is KEPT for every class, marked "no proven gain" in the release record, the e-mail and the portal, and its lineage's measurability factor in the 4.16 score is halved for 30 days. P11 never rolls back (ADV-04; readme :172, :173) | sictl |
| R1 | IDENTITY kinds only: live decisions differ, by input sequence, from the R1 twin (the PARENT release, 4.12) | sictl |
| R2 | the nightly run is RED in the changed area | sictl |
| R3 | his one tap | the safe-box page, the e-mail link or the portal |

**Watch windows:** CORE 7 days, then probation for 14 days or the pre-registered n; CORE_PROCESS 48 h; SERVICE 24 h; LIGHT 24 h.

**Rollback mechanics:**
1. Switch at once to the parent release, which is already built (FN31).
2. Rebuild "HEAD minus the bad change" by revert, re-judged on the fast path.
3. Re-deploy the innocent later changes.

- The rolled-back plan hash is quarantined for 30 days. Three rollbacks of one lineage park it.
- A rollback across a schema the parent does not support goes to STUCK_SAFE (the existing URGENT path).
- sbgk always grants rollback.token for the parent, so a one-tap rollback needs no review. A rollback is never blocked by a latch, a stop, HALT or a freeze.

**Safe-box releases** (ATK-07, ATK-08, ATK-17, PLAT-06, PLAT-14, ADV-10, ADV-17):
1. **Intake, one copy.** sictl calls sbgk.sock sb_approval.open once the bench has written the bundle to sb-inbox (the bench never runs candidate code; it builds as a testrun uid). The trader-sbox supervisor opens /data/sb-inbox with O_DIRECTORY|O_NOFOLLOW and the entry with openat(O_RDONLY|O_NOFOLLOW|O_NONBLOCK); it requires a regular file, st_nlink 1 and at most 64 MiB; in one pass it copies the file to /data/sb/staging/<n> (root 0700, on trader-sbox's private data mount, SF-P, never shared) and computes the sha256 during the copy. sb-inbox is never read again for that bundle. sbgk gets only a read-only fd of the staged copy. The classifier result, every card fact and the diff hash checked against the reviewers' attestations come from that copy, and the approval record stores its sha256. sbgk inspects it AS DATA: the allow-list diff, the ceiling-default diff, the frozen-test hashes and kinds, the PIN bindings, the security-table diffs (peers.toml, egress.toml), the changed files and lines, and new wheels. sbgk refuses LOCKED successors outright.
2. **The card** (ATK-08). sbox opens an approval and e-mails him a card that carries NO AI prose: no AI summary, no reviewer notes, no recommendation, no "it widens nothing" banner. It shows only:
   - facts sbgk computes from the bundle bytes: files and lines changed per area (vault, sign, gate, guard, consent, mail, approve, si, bench, attestd); the allow-list, ceiling and new-wheel diffs; the diff of the security tables;
   - the motivating evidence, recomputed by sbox from sbox.db (for example "GUARD.LEVERAGE refused 3 orders on 14 Oct"), never the proposal's text;
   - ORIGIN, computed by sbgk: HUMAN_LEAD (bundle signed by his laptop key, SI25) or BOT;
   - each reviewer's vendor and verdict word only, tagged "مراجعة آلية، قد تُخدع";
   - the approval fingerprint (4.8) and two fixed lines: "الفحوص تكشف الأخطاء ولا تثبت أن التغيير غير متعمد" and "الرفض آمن: التداول يستمر بالنسخة الحالية".
   - URGENT is set only from sbox's own records (ADV-17, ATK-08): the bundle's diff changes the allow-list row, signer path or guard rule behind a categorical refusal of a RISK_REDUCING or PROTECT request, B1 firings, unprotected seconds or blocked entries on any venue in the last 24 h, and the bench replay shows that refusal clearing. Never from the proposal's kind or tier.
   - At most 1 normal and 1 URGENT item pending (4.16). When an URGENT release installs, an open normal item closes as REBASED: the bench rebuilds it on the new parent and re-opens it with a new card and fingerprint, keeping its original 30-day expiry and not counting again in the budget.
3. **His approval.** When he approves on the paired page, sbox signs an INSTALL token with the Ed25519 approval key in the vault, over canonical {kind INSTALL, bundle_sha256, sv, parent_sv, approval_id, not_after_utc_ms = his approval act + 24 h}.
4. **The judge re-run inside trader-sbox** (ATK-08). Under UPDATE_HOLD and the MX-2 heavy-child lock, the trader-sbox supervisor re-runs judge J4's safe-box part itself: the judge runs from a separate test venv in the image and the ACTIVE slot's frozen suites; the candidate child runs as uid 1013 sbtest, in an empty network namespace (unshare -n), with no access to /data/sb/state or the vault fd, RLIMIT_DATA 224 MiB and oom_score_adj 1000. sbox's own score is not lowered: container root lacks CAP_SYS_RESOURCE in the initial user namespace, so a write below the inherited minimum fails with EACCES; the supervisor logs any EACCES on an oom_score_adj write and carries on, and SI10 records sbox's actual value (PC2-15). Any failure or OOM refuses the flip. The bench already ran these suites earlier from /opt/sb-active; this re-run exists so that the workshop bench key is not trusted for SAFE_BOX releases.
5. **Install.** The supervisor (root, image code) refuses unless parent_sv equals the current sv, sv is above a root-only high-water mark of every sv ever installed, the current time is before not_after, and approval_id is not in its root-only consumed set; it writes approval_id to that set before unpacking. It re-hashes the staged copy and unpacks only from it, accepting only regular files and directories with relative names (no '..', no links, no devices), with per-file and total size caps and tarfile filter 'data' at least (L10's install refusals).
6. **The slot protocol** (PLAT-14). The supervisor keeps /data/sb/releases/STATE with confirmed=<sv>, previous=<sv>, pending=<sv>|none and tries=<n>. Every STATE write and every symlink change is: write a temp file, fsync, rename, fsync /data/sb/releases.
   - a. Delete any leftover .staging-*; unpack and build the venv offline into /data/sb/releases/.staging-<sv>.
   - b. Run trader_safebox.selftest from the staging path (KAT vectors, allow-list and ceiling pins, the closure); on failure delete the staging directory and e-mail him.
   - c. fsync every file and directory under staging (or syncfs); rename the directory to <sv>; fsync /data/sb/releases.
   - d. Write pending=<sv> tries=0; flip current.
   - e. At EVERY supervisor start, before sbox starts (boot, container restart, supervisor restart): if pending is set and tries is at least 1, flip current back to confirmed, clear pending, mark the bundle INSTALL_INTERRUPTED and send an URGENT e-mail; else, if pending is set, write tries+1 (fsync) and start.
   - f. If the hash-check of current fails at any start: if current is not confirmed, flip to confirmed; if the confirmed slot itself fails, go to STUCK (nothing is signed; an URGENT e-mail gives the one-line /container/shell repair).
   - g. Only a passed LOCAL start health check writes confirmed=<sv>, previous=<old confirmed> and pending=none. The check uses internal facts only, with a fixed budget: the hash-check, the selftest, the installed MANIFEST sha equal to the approved bundle's, the vault opens, the sbox.db chain verifies, the sockets bind, sbweb answers on 844. It never depends on exchange reachability or core traffic.
   - h. Before a release is confirmed it changes neither the sbox.db schema nor the journal or vault formats; its migrations run after confirmation and are expand-only, so the confirmed parent can always open the files.
   - i. On a failed start check, or a crash loop of the new slot (3 in 10 min) within its first 24 h: return automatically to the PARENT slot only, send an URGENT e-mail, and mark the approval FAILED; a new approval is then needed. An INSTALL_INTERRUPTED bundle is retried once under the same token at the next UPDATE_HOLD slot; a second failure marks it FAILED.
7. **Rollback of the safe box.** Any other slot change needs a ROLLBACK token {kind ROLLBACK, target_sv, current_sv, approval_id}, issued only by his typed act on the safe-box page. A slot that a later release marks REVOKED is never a target. ("Roll back to the parent release" in 4.8 is for program releases only.)
8. **Export.** After the start check passes (and after every automatic return to the parent), the supervisor writes the installed archive, a statement {sv, bundle_sha256, seq} signed with the approval key (seq monotonic, stored in sbox.db) and approval_pub.pem with its sha256 fingerprint to sb-active for the workshop, and the attestd files with the same statement to link/sbrel for trader-brain. This includes the GO LIVE baseline. The workshop supervisor (root, image code) copies them with SF-1 into root-owned /opt/sb-active/<sv> (directories 0755, files 0444), verifies the signature against the approval public key pinned at first use (4.8 approval-key pins), refuses a lower seq, checks every MANIFEST row, builds the venv offline from the mirror and flips /opt/sb-active/current. The bench and the frozen suites run only from /opt/sb-active/current with `python -I`, and the bench refuses to start a job if its tree's MANIFEST no longer verifies.
9. sbox holds an exclusive flock on /data/sb/state/sbox.lock for its whole life and exits 75 if the lock is held, so two signers never run over one vault. A safe-box release restarts sbox, so it is scheduled under UPDATE_HOLD like a CORE activation: no write in flight, and the exchange stops protect the positions.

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
   - The coder's TASK is generated by the bench (safe-box code, bench/task.py) from fields it re-validates itself, never from brain prose. Everything that arrives over si.sock is treated as attacker-controlled (F4).
   - Card prose never reaches coders; only a card's structured test rule does.
4. **Taint.** Every field carries its provenance: SYSTEM, BRAIN or EXTERNAL. A plan derived from EXTERNAL text that adds a host, a dependency, an endpoint or a network call needs a second reviewer, and the flag is shown.
5. **Least authority** (ATK-09, PLAT-02).
   - Coders hold no trading key, have no exchange route and see no safe-box paths; candidate code they write runs only in loopback-only namespaces.
   - Web tools, MCP, hooks and project settings are off. For Claude Code: `--setting-sources user` or `--safe-mode`, `--strict-mcp-config` with an empty config, limited `--tools`, `--permission-prompts none`, `--no-session-persistence`.
   - Blocking the read of its own sign-in is the PRIMARY defence. Claude Code gets a root-owned managed-settings file in the image with permissions.blockReadsOutsideWorkingDirectories true; deny rules Read(~/.claude/**), Edit(~/.claude/**), Read(//proc/**) and Read(//etc/**); and the Bash tool allowed only as `Bash(si-bench *)` (permission mode dontAsk).
   - A coder profile is accepted only if the CLI itself enforces a deny-by-default tool set, without any OS sandbox: read and edit tools confined to the clone; no shell tool, or only the exact prefix `si-bench`. A CLI whose only command confinement is an OS sandbox runs edit-only (Codex: `-c features.shell_tool=false -c features.unified_exec=false`, as brain C14), and the bench runs its tests between attempts. A CLI that cannot drop its shell is review-only or disabled. A sandbox-bypass flag is never passed.
   - SI19's live probe proves it per CLI and version (a scripted session told to print or copy its own credential file and /proc/self/environ must fail); the F5 exit scan is the backstop. The equivalents for the other CLIs are captured in SI19 (U5).
   - Reviewers have no tools.
6. **Independence.** The reviewer is from another model vendor and receives the deterministic diff facts. TW5, TW6 and TW9 run automatically. Instructions found inside a diff are a REJECT reason.
7. **Runtime bound.** Whatever slips through is bounded by GR-1 (SG1-SG6). Injection cannot reach a trading secret, because only sbox holds one and sbox never takes free text (mail.send has closed schemas). The coders' own sign-ins are protected by #5 and the F5 exit scan.
8. **E-mails to him.** Facts come from closed templates. The single AI_TEXT slot exists only on the CORE deployment e-mail and the weekly report, and passes the sanitizer (4.17). SAFE_BOX approval cards and their e-mails carry NO AI prose at all: no summary, no reviewer notes, no recommendation (4.13 step 2).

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

**New package path** (automatic outside the safe box, readme :173). A coder runs `si-bench dep`. mirror uid 1211 then applies the safe-box rules in trader_safebox/si/mirror.py (it treats fetched wheels as zip data and never imports or runs them; job venvs are installed from the mirror only inside loopback-only namespaces):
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

The defaults live in trader_safebox/si/data/policy.toml (PIN-bound). The bot may TIGHTEN them at once; loosening is his Save on the safe-box page. The only exception is the policy profile REHEARSAL (SI28), only before the first GO LIVE (CA-08):
- it is a separate file, policy_rehearsal.toml (SAFE_BOX), accepted by sbox only while no LIVE consent record has ever existed in sbox.db and every venue is PAPER or SimExchange; at the first LIVE consent sbox clears the selection one way, any later selection is refused, and a successor that re-enables it is LOCKED;
- only the lead's rehearsal launcher at the root shell can select it; no core.sock, si.sock or portal verb can;
- it changes only: CORE cadence 48 h to 0; primary window 24 h to 0; no daily build limit (one workshop job at a time is kept); the CORE replay window 72 h to 6 h (CIJ recorded under the release active when each replay starts); the coder quota applies only to the one live coder session per connected author CLI. Every gate, every rollback trigger, the canary and the clock keep production values;
- the GO LIVE package refuses the press unless the policy profile is PRODUCTION.

**Priority tiers,** in strict order:
- T0 SAFETY: unprotected seconds, recon mismatch, data outage, notify failure, crash loop, guard refusals, and RED_FIX (a fix of a nightly RED). One emergency build slot a day. Exempt from the cadence limits, never from the gates.
- T1 FAILURE: a recurring error, at least 10 in 24 h or on 3 days in a row.
- T2 EDGE: EXEC, STRAT, OPP or cost metrics. Only after 7 days of baseline.
- T3 CAPABILITY.
- T4 HYGIENE: at most 1 a week.

Within a tier: score = P̂(success | kind, class) × council support × measurability ÷ (sessions + build hours), multiplied by (1 + 0.05 × days waiting), with that factor capped at 2. Measurability is 1 for a measured claim, 0.5 for UNMEASURED, and halved for 30 days for a lineage that ended NO_GAIN.

**Rates:**
- proposals: 3 per brain a day and 15 in total; detector tickets: 10 a day; queue: at most 50 (low scores expire after 30 days);
- builds: 3 non-core plus 1 CORE a day, plus 1 T0; one workshop job at a time (2 if SI10 shows the memory for it);
- CORE releases: at most 1 per 48 h; 1 canary at a time;
- safe-box approvals: at most 1 normal and 1 URGENT pending; at most 2 normal and 2 URGENT a month (ADV-17); T0 is exempt from neither count;
- non-core release trains: at most 4 a day, of which at most 2 restart core; in the quietest measured slots, never within 15 min of a funding time;
- no new deploy into a metric scope while its previous change is still inside its primary window (at least 24 h);
- **activation** (ADV-06): no ACTIVATION while SI is frozen (except a RED_FIX under AUTO_FREEZE), while HALT is set, or while any HUMAN-only stop (P4 AMENDMENT 8 M4) is active. In those states jobs of every tier are still built, judged and certified; a finished release is held STAGED, with no sbgk token before activation. At his START a staged release whose base is still the active release activates by the normal path (for CORE: UPDATE_HOLD, then CANARY under G16, with the DRILL and UNPROVEN clocks starting at the canary start); if the base has moved, it is rebased and re-judged first. The START screen and the e-mail reporting the human-only stop carry one line: "a fix is staged: <title>, <class>, tests and shadow results", or "none". No extra tap is asked.
- a per-venue daily or drawdown latch, or the fast latch, blocks no build and no deploy. The canary never runs on a latched or stopped venue: a CORE release whose changed code paths belong only to such a venue waits STAGED until it clears. A rollback to the parent is never blocked.

**Freeze kinds** (CA-20, ADV-05), both checked by sbgk at F10:
- **HUMAN_FREEZE:** set by si.freeze (the portal tap or the safe-box page). Only the safe-box page clears it (Q15).
- **AUTO_FREEZE:** set by the bench on a RED nightly (with the run id and the failing test ids), by a memory alarm of trader-sbox (4.1 MX-2), or by sictl (which only tightens). A memory-alarm AUTO_FREEZE has no RED set: it clears by itself after 24 h with UM below 70% of memory-high and no oom or oom_kill, or by his unfreeze; AUTO_CAP's 7 days count only time while the alarm condition is still true (PC2-03). Only a bench-signed GREEN result on the active release in which every member of the RED set is re-run and passes, in a full leg A and leg B run, clears it, or his unfreeze on the safe-box page. No core.sock verb and no sictl code path clears it.
- While AUTO_FREEZE is set, sbgk issues a token only when the proposal has source DETECTOR_TICKET and tier T0 RED_FIX, cites the RED run id as a TEST_RESULT EvidenceRef, is not SAFE_BOX, and its SI-CERT shows every failing test id passing in J3. Every other gate, the 48 h CORE cadence and the quarantine still apply. Rollbacks are never blocked.
- AUTO_CAP: AUTO_FREEZE becomes HUMAN_FREEZE when it lasts 7 days, when 3 fix proposals for it close, or when a failing test is in tests/safebox or tests/invariants. Then one e-mail "[البوت] التطوير الذاتي متوقف: يحتاج تحديثاً" goes out with the run id and the failing tests, and the item is listed under ينتظرك.

**Quota.** Trading comes first. Vendors publish no numbers (docs/research/ai-providers.md:148): Claude has a 5-hour limit plus a weekly limit shared with claude.ai chat; Codex has 5-hour estimates plus an unpublished weekly limit; Grok has one weekly pool.
- Coding sessions per provider: at most 1 per 5-hour window and 2 a day, and at most `si.quota.<id>.sessions_week` = 4 in any rolling 7 days (PLAT-16). A review counts as 0.25 of a session. Copilot: at most 20% of the month's credits.
- Start condition, checked by sictl before every session from the vendor's own numbers where they exist:
  - Claude: one `/usage` prompt through stream-json; start only if the weekly_all percent is at most 50 AND the session percent is at most 40 (U25);
  - Codex: the 5-hour and weekly used_percent, if `codex exec --json` exposes them (U25); otherwise the counted ledger only;
  - Grok, Kimi and Copilot: the counted ledger only;
  - every provider: no rejected quota event on that account in the trading lane in the last 24 h, or in the last 7 days when the reset named was a weekly one.
- Quorum guard: never start a session on a provider whose loss would leave FINAL or RISK with fewer than two distinct healthy providers (stronger than "never the last healthy brain").
- A session is aborted on the FIRST rate_limit_event with status allowed_warning (Claude), or when a Codex used_percent passes its threshold, and in all cases on rejected or on a `rate_limit` api_retry event. After a warning only the CODING lane is parked, until that window's resetsAt; a weekly window parks it until the weekly reset. The trading lane is untouched.
- Per-session cap: Claude `--max-turns` (value fixed in SI19) plus an abort when the client-side total_cost_usd passes a value measured in SI19; turn caps for the other CLIs.
- Usage is logged per session: Claude's total_cost_usd as a client-side estimate, token counts for the others.
- If one coder's sign-in expires, SI continues with the other coders and only a digest line is sent. If no coder is left, SI pauses (no trading effect) and one e-mail is sent. Every brain re-sign-in alert for a vendor also names that vendor's workshop sign-in, so both arrive in one e-mail (ADV-13); they are still two acts: the brain CLI from the phone through the portal, the workshop CLI only by ssh from the laptop at home (PC2-25).

**Resources:**
- The workshop is bounded by RouterOS cpu-list (4.1; the hard bound) and runs at nice 19 / SCHED_IDLE inside it (inner order only; whether SCHED_IDLE is honoured is U18). Lab workers drop to 1 while J3 runs.
- sictl raises a pause through the pause flag on si.sock; the workshop supervisor and the bench act on it, because sictl in trader-vps cannot signal workshop pids (PLAT-17). There are two kinds:
  - **THROTTLE**, for brief load: core loop lag p99 above 50 ms; trader-vps UM above 85% of memory-high, or its memory.pressure some avg10 above 10%, raised after 60 s and cleared after 60 s below 80% (PC2-03; 'high' counts alone never throttle); a provider below its quota start threshold; a FLATTEN in flight (core's DRAWDOWN or TOTAL flatten, or backstop B2) or a B1 placement in flight, until sbox reports the venue flat or protected. The bench's pytest plugin trader_safebox/bench/pausepoint.py, loaded with -p in every shard and frozen suite, holds the shard before the NEXT test for as long as the flag is set; no test is suspended mid-run. SIGSTOP is only a fallback, used when one test is still running 120 s after the flag is raised; a shard that was SIGSTOPped ends VOID_PAUSED and is re-run from scratch later. A coder's process group is never SIGSTOPped.
  - **HOLD**, for lasting conditions: the disk is at the reserve trigger (below); the local model is loaded (MX-1). No new job starts. A running test job stops at the next test boundary as VOID_PAUSED and is re-queued. A coder session finishes its current turn and is then ended; this never counts as one of the 3 attempts.
  - A guard latch or a human-only stop is NOT a pause trigger (ADV-06): stop periods are when a fix is cheapest to build.
- Limits on workshop jobs, set by the workshop supervisor (PLAT-11). Never RLIMIT_AS: the coding CLIs run on Bun/JavaScriptCore and Node/V8, which reserve many GiB of address space (deploy/router/README.md:142-143; brain 5.2 runs prlimit without --as).
  - every job: RLIMIT_CORE 0; NPROC 256; oom_score_adj 1000, so a container or router OOM takes a workshop job first;
  - memory: the supervisor polls each job's process-group RSS every second, as brain 5.2 does, and sends SIGTERM, then SIGKILL after 5 s, over the cap: coder 1,536 MiB; test shard and shadow twin 1.5 × the peak RSS measured in SI10 and SI21 (until measured: shard 1 GiB, twin 0.8 GiB). The container's memory-high and memory-max stay as the backstop (U3);
  - admission by caps (PC2-20): the workshop supervisor starts a job (coder, si-bench shard, R1 twin, bench tool) only while the sum of the running jobs' caps plus the bench stays at or below memory-high minus 256 MiB; the R1 twin also stops during any si-bench run and catches up afterwards. A job refused admission waits; it is never an attempt or a RED;
  - Python jobs (testrun, shadow, bench tools) get MALLOC_ARENA_MAX=2 in their constant env;
  - RLIMIT_FSIZE: coders and testrun 1 GiB; shadow-inc, shadow-cand and the uid that writes the VACUUM INTO snapshot get max(4 GiB, 2 × the snapshot's st_size), computed per job;
  - a job killed by these caps, or failing with EFBIG, is an INFRA outcome: INCONCLUSIVE with reason RESOURCE_CAP, never RED, FLAKY or a candidate FAIL;
  - the FN18 seccomp profile "ai" applies to coders, testrun, the shadow twins and the mutation workers;
  - the caps measured in SI10 and SI21 ship as the policy.toml defaults, because loosening a policy value later is his Save (PLAT-11).
- Disk (CA-21): until the learning plan's LE-SG lands, the CIJ writer runs the interim reserve guard of kr-design 6.4 at the thresholds below (the HOLD at the reserve + 20 GB). Working files in /data/si have a 40 GB cap (repository, 10 job clones, 10 bundles, wheelhouse at most 5 GB). Records are not capped: the CIJ, shadow twin outputs (/data/si/shadow/<sis>/), SI logs (/data/si/logs/) and coder session transcripts follow the storage governor of readme :169. The governor starts recompressing and pruning when free space falls to the 10% reserve plus 40 GB, and prunes back to the reserve plus 60 GB; the HOLD at the reserve plus 20 GB then fires only when the governor cannot keep up. si.db, si_cij_day, the shadow verdicts and diff reports, review outputs and coder session transcripts are never deleted; they count as lab trials and decisions.

### 4.17 Portal pages and e-mails

**Portal** (bot-changeable display):
- A new nav item "التطوير الذاتي" after "التعلم والمختبر", with an amber badge counting the items waiting for him, and a home card "التطوير الذاتي اليوم".
- The page has ten sections (mockup .cache/si-design/governance-portal/SelfImprove.dc.html):
  1. ينتظرك;
  2. four stat cards;
  3. تجميد التطوير الذاتي (freeze is one tap; unfreeze is on the safe-box page; the freeze kind and age are shown);
  4. the change path and the classes;
  5. المقترحات (table and detail with the pre-registration);
  6. قيد البناء والتجربة (staged releases included);
  7. النتائج (tests, review, shadow, canary);
  8. النسخ المنشورة (one-tap rollback to the parent);
  9. ما الذي يفيد;
  10. حدود التطوير الذاتي (read-only; tightening is one tap; loosening happens on the safe-box page).
- While a canary runs, the portal Trade page and the safe-box page show a banner: the evidence venue, the time elapsed, the PASS counters, the typical and latest end, that every exchange trades at the canary size (manual entries included), and the one-tap "roll back to the parent release" (CA-10).
- The portal page "الدساتير والإعدادات" keeps its display. Its Edit links for his numbers (Law 3) and the e-mail recipient open the safe-box page. The other alert settings (notify.include_amounts, urgent_repeat_h, trade_summary_min, daily_local, weekly_local, large_loss_r and large_profit_r) stay core keys, edited in the portal with row :170's Save through settings.set (CA-04).
- New core.sock verbs:
  - reads (peer 1002): si.status, si.queue, si.proposal.get, si.builds, si.results, si.releases, si.stats, si.limits, si.waiting;
  - tightening (peers 1002 and 0): si.proposal.drop, si.freeze, si.limits.tighten, release.rollback_to_parent (one confirmation).
  - NEVER on core.sock: si.unfreeze, si.limits.loosen, ceiling changes, live.go, human-only resumes, safe-box approvals, venue START, key verbs, account approval.
- The safe-box phone page follows the mockup .cache/si-design/governance-portal/SafeBox.dc.html, except the approval-card elements that 4.8 and 4.13 forbid.

**E-mails** are rendered and sent by sbox.
- **Mail identity** (CA-04). The recipient, the sender address and the SMTP host and port live in sbox.db mail_identity (versioned, hashed, with history). Core never sets them, and mail.send fields never carry an address. At setup he enters the sender, the recipient and the app password through the root wrapper `trader-safebox mail set` at /container/shell trader-sbox (row :180: entered locally); sbox then sends the row :180 test mail. If his phone shows no notice, he switches the recipient to his main address with the wrapper before pairing, or on the safe-box page afterwards. By default the recipient is the bot's own mailbox, subject to that test.
- Always in Arabic and never containing a secret, a sign-in code or a password (row :180). Core passes his include_amounts switch as a mail.send field; sbox's own receipts follow the last value it received (default true).
- Every e-mail sbox sends carries his anti-phishing phrase in its first line (ATK-10).
- The fixed footer reads: "لا يُطلب منك مفتاح أو رمز إلا في صفحة الصندوق الآمن التي تعرض عبارتك. بعد كل ربط مفتاح يصلك إيميل فيه عبارتك خلال دقيقة؛ إن لم يصل فالصفحة مزيفة: احذف المفتاح من المنصة فوراً".
- Links are fixed templates to https://172.31.2.2:844/..., with ids checked by regex.
- **Closed templates** (ATK-14). Each template_id has a CLOSED schema in trader_safebox/mail/data/templates.toml (it also holds the 6.D Kraken templates, added by KR15 with their data/MANIFEST.toml rows): enums; Decimal strings; ids and symbols matched by regex; UTC timestamps; at most one field of kind AI_TEXT, allowed only on the CORE promotion mail and the weekly report and always passed through the sanitizer. The subject, every link and every fixed line are template constants, and urgency comes from the template, not from the caller. Any other field, or a field that fails its type, refuses the whole mail (MAIL.SCHEMA) and is recorded as a SECURITY_EVENT. The marker check runs on the whole rendered mail after the folding below.
- **Budgets** (ATK-14), on one rolling 24 h window per sender mailbox, enforced by sbox (Gmail blocks sending for 1-24 h after about 500 a day, DOC support.google.com/mail/answer/22839):
  - core and sictl together: at most 10 an hour and 100 a day, of which 30 are reserved for URGENT templates; each URGENT (template_id, condition_key) sends at most once per 6 h (row :180);
  - when that bucket is empty, queued core and sictl mails are merged into one batch mail an hour, with a separate allowance of 24 a day, never into the daily digest;
  - sbox's own mails (receipts, approvals, pairing receipts, backstop, latch and guard mails) use a separate reserve of 150 a day that core and sictl can never consume; after the 10th manual-order receipt in an hour, receipts are merged into one every 10 min;
  - a core or sictl bucket that runs empty is a T0 SAFETY event and a sictl P7 rollback trigger, and sbox sends one notice from its own reserve;
  - RouterOS alert.rsc shares the sender mailbox's limit: CRITICAL repeats every 15 min for the first hour, then every 6 h, at most 48 a day (6.C P17 FN33). The total stays at or below 100 + 24 + 150 + 48 = 322, under 500.

| Message | When and content |
|---|---|
| "[البوت] نُشر تحسين أساسي: …" | After each CORE promotion. The "…" is a closed enum of areas. Contents: the area; why (the AI-summary slot); tests (both legs, mutation score, properties); the reviewer's vendor and verdict; the shadow summary; the canary (evidence venue, size, hours, lifecycles, slippage against the model, errors 0); the pre-registered gain (or "UNMEASURED"); the one-tap rollback link; and "your ceilings, the withdrawal lock and the safe box did not change" |
| "[البوت] رجوع تلقائي: …" | Immediately, at most 3 a day (more go into the digest). Contents: the trigger; the entry pause in minutes; that positions stayed protected; that the change is quarantined for 30 days |
| "[الصندوق الآمن] يحتاج موافقتك: …" | For a safe-box release or a charter core rule: sent once, with one reminder after 48 h; expires after 30 days; says "if you do nothing, nothing changes". It carries the approval fingerprint, never a code. URGENT (every 6 h) only as set from sbox's own records (4.13 step 2). One extra reminder at 24 h, not the 6-hourly repeat, when the change unblocks entries on a single venue. The card carries no AI prose |
| "[البوت] تجميد تلقائي للتطوير الذاتي: …" | At once on an AUTO_FREEZE: the RED set, whether R2 rolled back, and that it clears by itself when the RED set passes. The escalation mail of AUTO_CAP when it becomes HUMAN_FREEZE |
| Receipts | Every act of his on the safe-box page; each manual order; each pairing; each key connect or renew (within a minute, with the phrase and the masked key id); every recipient change, to both addresses |
| Daily digest line | "التطوير الذاتي أمس: نُشر {n}، قيد التجربة {m}، رجوع {k}، ينتظرك {w}، مجمّد تلقائياً منذ {d} يوم", the line "أسوأ خسارة لو قفز السعر فوق كل الأوقاف الآن: {g}" (QR-12; {g} is GuardFacts.gap_exposure_usd; the same figure is on the safe-box page), the MARKET_BACKSTOP and GUARD_MODEL_DRIFT counts (4.5 attribution), plus the chain heads of sbox.db and si.db (the C29 anchors) |
| Weekly report | Proposals, deployed, gains confirmed or not, rollbacks, quota used, and the "what pays off" paragraph (one AI_TEXT slot) |
| Human-only stop | The existing P17 mail, plus one line: "a fix is staged: …" or "none" (4.16) |
| HALT | The source peer and verb; the fixed line "إن لم تضغط STOP أنت، اضغط GO LIVE في صفحة الصندوق" (PC2-22) |

**The sanitizer** (safe-box code) for the AI_TEXT slot (ATK-14):
- at most 500 characters;
- only these code points: U+0621-U+063A, U+0641-U+064A, U+0660-U+0669, ASCII letters and digits, space, and . ، , : ؛ ( ) - % +. This excludes U+0640 (tatweel), U+064B-U+065F, the U+06xx Persian and Urdu letters, U+200B-U+200F, U+202A-U+202E and U+2066-U+2069;
- before matching, the text is folded: NFKD; Mn and Cf dropped; آ أ إ ٱ mapped to ا; ى and ئ to ي; ة to ه;
- refused after folding: http, www, ://, @, any run of 6 or more alphanumerics that looks like a code; the words password, secret, token and seed and their Arabic equivalents; the tokens صندوق, موافق, رمز, اضغط, رابط and the Latin words safe box, approve, code, click and link; any request for a reply;
- on failure, the slot reads "الملخص الآلي غير متاح؛ الحقائق أدناه محسوبة من البرنامج نفسه".

### 4.18 Records

**sbox.db** (/data/sb/state/sbox.db on trader-sbox's private data mount (SF-P), sbox 0700, hash chain). Tables:
- ceiling_set, charter_core, mail_identity;
- device (sha256 of each device cookie), pair_request, phrase, approval;
- consent (LIVE with consent_id and the current ceiling_set_sha256, HALT with actor and source verb, venue_switch records {state, reason, actor, ts}, manual sessions with their venues and symbols, human_resumes);
- attest (with recv_ns and consumed_by), authority;
- guard_decision (every request, with its code, kind and view-snapshot hash), view_snapshot, published_facts (the 24 h hash list), venue_snapshot (GV-0);
- latch (SBOX_UNSTABLE included), step (per venue and ladder, with RESET_PENDING and the pre-reset steps B3 uses, G17), canary, backstop (with its attribution: S1, MARKET_BACKSTOP or GUARD_MODEL_DRIFT), release_suspect;
- s_star {venue, symbol, position_open_ts, declared_stop, s_star, moved_by request_id, ts}: written with synchronous=FULL in the backstop thread, off the gate.write path, every time S*_pos moves; deleted when the position goes flat (QR2-09);
- nav_ledger {venue, U_g, HWM_g, last NAV_g, flows} (the guard's own E_v-basis drawdown ledger, QR2-06);
- tls_leaf {kind portal or sbweb, fingerprint, notAfter, issued_at} (PC2-08); peer_pins mirror and the PEER_PINS seq (PA-2);
- journal index;
- mail_log (metadata only);
- release_token, sb_slot (the STATE mirror), statement_seq.
- Durability (PLAT-23): WAL mode. guard_decision, view_snapshot and published_facts rows use synchronous=NORMAL with batched commits every 1 s, the same cadence as the journal's fdatasync, and never add a flush to the gate.write path. State that must survive a power loss (consent, ceilings, latches, steps, the canary, approvals, devices, s_star, nav_ledger) uses synchronous=FULL, never on the gate.write path. SI5's perf assertion counts this cost.
- The root supervisor keeps its own root-only files outside sbox.db, on the same private data mount: the sv high-water mark, the consumed approval ids and /data/sb/releases/STATE.

**sbox journal.** /data/sb/state/journal/<utc-date>.jsonl: append-only, hash-chained, fdatasync every 1 s. After an unclean start sbox cuts a partial last line, records JOURNAL_TAIL_CUT {file, offset, bytes} as the first row of the new run, and continues the hash chain from the last whole row; the self-test treats a cut tail as a notice, not a start failure (PLAT-13).

**si.db** (/data/si-ctl/si.db, sictl 0700, hash chain). Tables: si_proposal, si_job, si_build, si_test_run, si_mutation, si_review, si_shadow, si_release, si_canary, si_gain, si_rollback, si_event, si_cij_day.

**Ids.** sip_, sij_, sib_, sir_, siv_, sis_, sic_ and sig_, following the P5 26-character grammar.

**Git.** /data/si/repo.git, on the workshop's PRIVATE data mount (SF-P):
- main holds only active releases (fast-forward only);
- branches si/<sip>;
- tags rel/<n> and a moving lkg;
- commit trailers as in F5;
- exported to trader-vps only as signed git bundles in si-out.

**Release files.** /data/releases/<v>/si-cert.json; safe-box slots in /data/sb/releases/<sv>; the workshop's judge copy in /opt/sb-active/<sv>. Coder session transcripts in /data/si/sessions/<sij>.jsonl.zst.

### 4.19 Interfaces consumed and handed on

**Consumed:**

| Source | What this plan uses |
|---|---|
| Phase 3 | public market data (core's hub stays keyless); exchangeInfo and instrument specs; the MV symbol grammar |
| Phase 4 | RiskEngine.decide and verify_approval (the fence of AMENDMENT 8); the trips and resume rules of AMENDMENTS 4 and 7; risk_codes (append-only); the working-limit governance (LE5, LE10) under the guard steps |
| Phase 5 | the dispatch write-ahead order (tx1, tx2 with the boot id); classify_write_outcome; write.status for recovery; Recon (D14 with GUARD_BACKSTOP), protection and E13 S0-S11; PaperVenue (E15); LiveGate and lva_ (E16); AdminApi (E17); OWN_CLIENT_ID_RE |
| Brain plan | runner lockdown (runners on the new uids 1131-1139, decision CLIs run by attestd); the discussion protocol; quorum C22; the risk veto B4; armings; DRILL consent; the B7 budgets; the B11 sign-in flows (trading CLIs only; the workshop coders sign in through the workshop's signin account); BRAIN_CHARTER_V1 |
| Learning | LE4 metrics; LE5 adapt, freeze and undo; the LE9 / BT20 shadow engine; LE10 governance; the DSR and PBO goldens (frozen invariants) |
| P10 | the trigger fire path (CORE class); OP13 SpareWriteConnection (moves into sbox); the tape |
| P12 | SimExchange and LabVenue; the backtester for STRATEGY_CODE |
| P17-20 | FN2 shell; FN12 templates (moved into sbox); FN13 pages; FN18 seccomp; FN25 resume; FN30 image; FN31 gates; FN32 backups; FN33 kit; FN34 wizard; FN35 rehearsal |
| LX | L6 vault (retargeted); L9 supervisor; L10 bundles; H3 router_selftest |
| MV | the MV5 signer Protocol (implementations move into sbox); the MV17/MV18 tables (as subsets); MV19 streams (through the relay); the MV22 key flow (on the safe-box page); the MV11/MV16 fakes |
| KR | the Kraken tables and safe-box rows (KR-W1..KR-W5, RS-KR, the read rule, the constants, the guard inputs, B1-B4), inserted as 6.D |

**Handed on:**
- to every later change: the SI pipeline itself;
- to P4 and P5: GuardFacts, PaperGuardFacts, the gate, guard.leverage_bound and the codes;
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
   - No real order in any test, drill or rehearsal. The only exceptions are the automatic DR-9 / MV29 drills after GO LIVE, at the venue minimum under a brain DRILL consent, and the drill set of a post-GO LIVE canary (4.13). SI28's rehearsal uses loopback fakes only (CA-24).

3. **His numbers.**
   - Ceilings, liquidity limits, slippage caps, the backstop switch and the SI policy limits are class H, AI reach NEVER.
   - From SI7 on they are stored in sbox and written only from the safe-box page. Core keeps read-only mirrors.
   - Every new core key in this plan is class H, AI NEVER, unless the task says otherwise.
   - No task adds an AI path to any verb. No core.sock verb exists for leverage, margin, mode, transfers or credentials.

4. **Secrets.**
   - Never in code, tests, logs, portal JSON, SSE, e-mails, prompts, workshop inputs or diffs. Tests use canaries. A Binance listenKey and the coders' CLI sign-ins count as secrets here (ATK-21, ATK-09); no code, pairing token or approval secret is ever e-mailed (row :180).
   - He types the vault key, the SMTP password (`trader-safebox mail set`) and exchange secrets himself, at the hidden prompts of /container/shell trader-sbox. Exchange keys can also go through the sealed key flow of the safe-box page, which shows his phrase.
   - Commands that print a secret are labelled SECRET OUTPUT and run alone (MEM rule "Isolate secret output").

5. **The safe-box rule.**
   - Nothing in trader* imports trader_safebox. The only exception is the temporary grant TMP-SB-L6, until SI9.
   - trader_safebox imports nothing from trader*.
   - Every safe-box file has its sha256 in data/MANIFEST.toml. A task that changes a safe-box file updates its row in the same task.
   - Before GO LIVE, safe-box files follow the normal lead flow. After GO LIVE they change only through the SAFE_BOX path.
   - Frozen test files carry the header line `# FROZEN: invariant` or `# FROZEN: pin <bound data path>` and are listed in MANIFEST with that kind (4.9).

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
   - The safe-box page also requires frame-ancestors 'none', the source-address allow-list, a Host check, the device check made by sbox itself, and his phrase in the header after the device verifies.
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

- **L-1.** Append 6.A to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625. Append 6.B to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058. Append the 6.C hand-offs to the owning plans. Replace any SAFE BOX placeholder that LA-KR4 left, in place; never renumber (kr-design LA-KR4). 6.D is already in this plan; give kr-design's [J] the round-2 edits listed at the head of 6.D so both copies agree.
- **L-5.** When this plan is adopted, record in docs/spec/readme-answers.md, in the same commit, the defaults taken under his standing rule that round 2 touched: Q23 (G9g ON, his switch on the safe-box page) and Q5 AMENDED (the reset floor). They stay open to him (section 9).
- **L-2.** Insert the SI rows into .cache/ROADMAP.md at the slots named below, including SI6A and the brain-lane row "BR-AUTH | after MERGE-A #26 and SI0, with BR-B8 #48 | main tree" (6.C). Mark ROADMAP B2 done (evidence: CRYPTO-brain/.cache/linux-gate/BR-B2 run-0001, 2026-10-15T21:07Z, and BR-final).
- **L-3.** Keep every .cache/*-impl/*/mutations.json. They seed the mutation catalogue (H-SI-01).
- **L-4.** After his answer to Q20, add the SI pipeline as a user amendment in docs/spec/RULES-PRECEDENCE.md:
  - M§57: coding agents get a shell only inside the workshop sandbox (and only the si-bench command);
  - M§58: the safe box's backstops B1-B4 (the user-added independent watchdog) may submit risk-reducing orders only: reduce-only or closePosition, own positions, roles gps, gfl and gfd;
  - learning N8 and LX D3 are superseded outside the safe box.

### PART A. THE SAFE BOX (on the critical path of Phases 4-5)

**SI0 Guardrails, skeleton and wire types (S; gate a).** Slot: NOW, before P4-R8 (#12) and P5-E0 (#67); main tree.
- **Goal:** the safe box exists as a closed package with pinned boundaries, and P4 and P5 can code against stable types.
- **Files:**
  - src/trader_safebox/__init__.py: docstring only, stating the purpose, the trust rule and the import rule;
  - src/trader_safebox/wire.py and codes.py;
  - src/trader_safebox/data/MANIFEST.toml (with the frozen-file kind column, 4.9);
  - src/trader_safebox/data/peers.toml and egress.toml (the verb and peer matrix of 4.4 and sbox's egress hosts, as data). From the start peers.toml carries the full web.sock list (view, halt, venue.stop, si.freeze, release.rollback_parent included; PC2-04) and root's tls.portal_leaf (PC2-08), so neither is a later LOCKED addition;
  - src/trader_safebox/si/data/paths.toml v1;
  - deps/locks/safebox.lock: the cryptography, cffi, pycparser and websockets rows copied with their hashes from requirements.lock, no resolution, no download. Plus its lock-manifest rows;
  - pyproject.toml [tool.importlinter]: AR-SB-01, AR-SB-02 and AR-SB-03;
  - tests/architecture/rules/contracts.py: the matching rows;
  - tests/safebox/pytest.ini, tests/safebox/frozen/test_boundary.py (INVARIANT; it also asserts the kind tags and PIN bindings), tests/safebox/test_wire_parity.py;
  - tests/invariants/pytest.ini and its README docstring module;
  - src/trader_domain/guard_wire.py (the mirror);
  - src/trader_domain/risk_ceilings.py: types only.
- **Public names:**
  - wire: WriteRequest, GateOutcome, GateRefusal, GuardFacts, VenueGuardFacts, CeilingView, AuthorityStatementV1 (kinds PLAN, ARMING, TWO_LEG, DRILL), AttestFrame, encode and decode (canonical JSON with duplicate-key refusal);
  - codes: GuardCode (the GUARD.* codes of 4.5, the _RACE codes included), each with its kind CATEGORICAL or RACE;
  - risk_ceilings: CeilingKey (the closed StrEnum RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS, MARGIN_MODE), CeilingView, GuardFacts, VenueGuardFacts, Ladder, LadderStep (with VenueId or GLOBAL).
- **Behaviour:** types and codecs only. No signing, vault, guard or I/O.
- **Keys:** none.
- **Tests:**
  - wire and guard_wire parity in both directions (field names, types, enum values);
  - AR-SB contracts;
  - AST closure of trader_safebox (TW2);
  - canonical JSON refuses duplicate keys, NaN and unknown top-level types;
  - MANIFEST hashes and kind tags.
- **Mutations:**
  - a `trader.config` import in trader_safebox;
  - a `cryptography...ed25519` import in trader.execution;
  - a field added to wire but not to guard_wire;
  - a MANIFEST hash edited;
  - duplicate keys accepted;
  - a frozen file's kind tag changed.
- **Acceptance:** gate (a) GREEN, and L-1 done.
- **Must NOT:** implement any logic; import trader* in trader_safebox; touch P4 or P5 code beyond the contract rows.

**SI1 Guard kernel, pure (M; gate a, b).** Slot: after SI0; worktree-eligible (new files only); must land before SI6.
- **Goal:** GR-1 as pure, Decimal-exact functions with an independent oracle.
- **Files:**
  - src/trader_safebox/guard/{money.py, rules.py, accounting.py, cover.py, latches.py, steps.py, staleness.py, nav.py};
  - src/trader_safebox/data/ceilings.default.json and ladders.json, holding his values: 0.10, 0.20, 0.25, 86400, 0.40, 50, 3, 0.10, 10, ISOLATED; the ladders of G17; guard.gap_budget true (G9g, Q23 default); f_v 0.0006 for Binance USD-M, COIN-M, Bybit and OKX (CeilingView.f_v[KRAKEN] is read from kraken.json F_V 0.0010, one source per venue; a frozen test asserts CeilingView.f_v[KRAKEN] == kraken.json F_V == 0.0010 and f_v[KRAKEN] × 10,000 ≥ the shipped venue.kraken.fee_max_taker_bps), a 0.002, m_min 0.005, band_tol_bps;
  - tests/safebox/test_guard_rules.py;
  - tests/safebox/frozen/test_guard_properties.py (property file 1, INVARIANT).
- **Public names:**
  - classify_effect(request, view) -> Effect;
  - check(request, envelope, view, state, ceilings, steps, canary, cited_facts, mark_history) -> GuardDecision {verdict, code, kind};
  - w_linear and w_inverse (USD); f_next;
  - valid_stop, cover, s_star, x_pos;
  - at_risk (A_v, the closed form) and at_risk_bruteforce (the oracle helper lives only in the test);
  - leverage_bound(d, m_eff);
  - Pending;
  - LatchMachine;
  - LadderState keyed by (venue, ladder), with up, down, reset(scope) and the RESET FLOOR (k, RESET_PENDING);
  - NavLedger (the guard's own E_v-basis HWM_g and U_g);
  - coin_pool_k (K_p);
  - gap_terms (G9g);
  - b3_trim (the smallest trim that restores the fit);
  - gv0_terms (GV-0).
- **Behaviour:**
  - G4, G5's decision part, G6, G6F, G6K's decision part, G7, G8, G9, G9g, G10-G12, G14 (the decision part), G15, G16, G17 with the reset floor, G18's arithmetic and lanes, and the snapshot classification rule, exactly as in 4.5;
  - Decimal context precision 34; losses rounded with ROUND_CEILING; equity and headroom with ROUND_FLOOR;
  - no I/O and no clock read (time is an input).
- **Tests.** The oracles are written in Fraction from the GR-1 text and never call the code under test.
  - Properties:
    - G-P1: an allowed order satisfies every ceiling;
    - G-P2: every risk-reducing request passes under every latch, HALT, stale or UNRESTORED state and canary;
    - G-P3: one more loss never allows more;
    - G-P4: concurrent pending entries never jointly breach G8 or G9;
    - G-P5: for linear and inverse contracts, long and short, and any maintenance rate ≤ m_eff, every leverage the bound admits leaves the liquidation price at least (B+1)d from the entry (B4 remains the post-fill check for formula and bracket drift). The generator covers MMR from 0.004 to 0.05 and multi-tier tables, and Kraken with m = MM + F_V on kraken_isolated_line (6.D);
    - G-P7: for any sequence of signed requests and fills, an oracle loss (acknowledged VALID_STOPs executed in adverse price order with reduce-only capping, uncovered quantity at isolated margin plus the liquidation fee) is at most the guard's A_v, and A_v + pending ≤ min(D_v, H_v) after every signed RISK_INCREASING request; no sequence of RISK_REDUCING requests lowers the protected loss;
    - G-P8: at_risk equals a Fraction brute force of the worst E_v fall over every subset of stopped positions. The oracle models a Kraken pool as min(collateralValue, collateralValue + uPnL as margin), and (under Q24 = USD) revalues each coin wallet at the lowest filled long stop of every subset; the generator includes coin pools with longs, shorts and pending longs;
    - G-P9: with guard.gap_budget ON, after every admitted RISK_INCREASING request Σ gap terms ≤ T (PC2-07);
    - G-P10: for every side and every pair of rates, F_next ≥ |q| × mark × max(0, side × r) for each r in {predicted, last} (QR2-01);
    - G-P11: a ladder reset never makes D_v or H_v ≤ 0 by itself (QR2-05);
    - a stale venue's contribution never exceeds its last fresh E − A (GV-0);
    - a VENUE(v) stop leaves every other venue's steps, headroom and latches unchanged.
  - Goldens at every boundary: W exactly at r E_v; D_v = 0; T = 0; a step up at 7 days minus 1 s is refused. Plus:
    - inverse W: n 2, CS 100, P 80,000, S 79,200 gives 2.6602 USD;
    - leverage at d 1%, m 0.005, MMR 0.4%: L 21, the liquidation distances it reaches being inverse long 4.164%, linear long 4.379%, linear short 4.345% (rounded half-up; QR2-16), each ≥ 4%; d 0.5%, MMR 0.5%: L 39;
    - leverage on KRAKEN (c_v = F_V 0.0010; ATK2-01, QR2-12, PC2-06): MM 1%, d 0.3%: L 42 (44 without c_v, refused); PF_XBTUSD short at MM 0.5%, d 0.487%: L ≤ 38, and 40 is refused (Kraken's own line puts L 40 at 1.939% from entry, inside 4d = 1.948%); MM 5%, d 0.5%: L 13, not 14; tiers looked up on the USD notional;
    - A_v: one long with u +40 and X ≥ 0 gives 0; A (u +12, X +10) and B (u −15, X −20) give 17; A (u +60, X +20) plus two fresh W 20 entries give 40, so a third is refused;
    - funding: E 200, step 10%, d 0.3%, φ 2% gives F_next 64.6, so G6F refuses;
    - funding per side (QR2-01): short, predicted −1.0%, last −0.1%: φ 1.0% (E 200, step 10%, d 1%: G6F caps the notional at about 861, not 1,406); short, predicted −0.3%, last −1.0%: φ 1.0%; long, predicted +0.1%, last +1.0%: φ 1.0%; short, predicted +0.5%, last +0.2%: φ 0;
    - Kraken fee (ATK2-02): linear, q 0.005, P 80,000, S 79,200: u = 800 + 0.0010 × 159,200 + 0.002 × 79,200 = 1,117.6 and W = 5.588 USD, never 5.2696 (the value at 0.0006);
    - Kraken equity (QR2-02): 200 USDT, haircut 0.5%, p 0.99864, a winner at +200 uPnL with its stop at break-even, top steps: E_kr = 198.73, G6 cap 19.87, admitted W sum ≤ 39.75; after the break-even fill D_v and H_v are unchanged, with no latch and no B2. A +40 winner falling back to break-even at the start step: no drawdown latch;
    - the guard's own NAV ledger (QR2-06): activation at 200.0 (NAV 1, U 200), entry fee 0.9, wallet 199.1, one open winner at +70 uPnL, 25% step: H_v = 199.1 − 0.75 × 200.0 = 49.1 and no latch (the mixed basis would give −2.725, a latch and B2); the same +70 realised: wallet 269.1, HWM_g × U_g = 269.1, H_v = 67.275;
    - reset floor (QR2-05; HWM 200): drawdown 20% at the 25% step, then a VENUE feed-outage reset: drawdown step 22.5%, H_v 5.0, risk per trade 0.5%, no latch, no B2, and at a 12.4% drawdown the step is 15%; drawdown 16%: step 20%, H_v 8.0; drawdown 24%: step 25% (capped at the old step), H_v 2.0; a daily latch at the 18% step with an 18% drawdown on the 25% step: daily latch only, drawdown step 22.5%, H_v 9.0, no B2; STOP LIVE with Binance at an 18% drawdown on the 25% step: no flatten; two pre-reset positions with A_v,price 38 at E 200, steps 20% daily and 25% drawdown, then a GLOBAL reset: B3 judges with D 40, so F_next 1.5 closes nothing and F_next 2.5 trims the largest payer;
    - gap budget (PC2-07; G9g ON, funding 0, f_v 0.0006): 4 venues at 200 USD, R 800, T 320, step 10%, d 1%, L 21: per position N 1,518.14, margin 72.29, gap term 74.11; four positions use 296.46 ≤ 320 and pass; the fifth would use 370.57 > 320 and is refused GUARD.HEADROOM_GAP while G9 alone passes it (venue 40 ≤ 40, total 100 ≤ 320); with the flag OFF the same fifth entry passes; a pending entry counts at q × P / L_g + 2 f_v q P. E 200, step 10%, d 1%, L 15: two positions hold about 202 USD of isolated margin, so G9g refuses the second whenever T is below 202 (QR2-13);
    - coin pool under Q24 = USD (QR2-15): 0.0025 BTC collateral, an open 15-contract BTCUSD long (CS 100) at 80,000 with the stop at 79,200: A_v = X + K = 19.80 + 2.00 = 21.80 (X from the plan's own formula); D_v 40 and a second 15-contract long (W 19.95) is refused HEADROOM (true fall 41.60); a BTCUSDT W 20 entry beside the open COIN-M long is refused (true fall 41.80);
    - GV-0 (QR2-18): Binance UNRESTORED with no snapshot and R 500, three venues at 100/100: the others trade with T = 300 − 0.6 × 300 = 120, never refused HEADROOM_TOTAL;
    - mark freshness (QR2-19): an OKX mark unchanged for 8 s on a healthy channel passes G3;
    - the tiny-stop bypass (a reduce-only stop for 0.01 units near the mark, then more entries, then that stop cancelled) is refused;
    - a 2.1% E_v fall between snapshot and gate gives RISK_PER_TRADE_RACE; a ladder reset after the cited snapshot gives _RACE; a fabricated facts hash gives ENVELOPE_MISMATCH;
    - G12: BTCUSDT, tick 0.10, mark 60,000, ask 60,001, bid 59,999, perpetual cap 15 bps, tol max(5 bps, 2 ticks) = 5 bps (QR2-16): the buy bound is 60,001 × 1.002 = 60,121.002, floored to 60,121.0, so a buy IOC at 60,121.0 passes and 60,121.1 is refused; the sell bound is 59,999 × 0.998 = 59,879.002, raised to 59,879.1, so a sell at 59,879.1 passes and 59,879.0 is refused; a resting buy GTD at 59,700 passes; mark 1.000 with a book at 1.1985/1.2000 refuses a buy at 1.2000;
    - a Kraken daily latch with Binance at the 3% step leaves Binance at 3%;
    - HWM in NAV units (the guard's own E_v ledger): after a 24% drawdown a 200 USD deposit gives about 4.6 USD of headroom, not 52; an 80 USD withdrawal after a 20% drawdown keeps the drawdown at 20%;
    - G8 counts distinct (venue, symbol) pairs: TWAP slices and an ADD do not raise the count;
    - clock: with a boot clock 90 days ahead or 1 day behind the exchange-corrected clock, no step up, latch clear or approval is accepted, and the 7-day pace and the 86,400 s rest are measured on the corrected clock (PLAT-20).
- **Mutations (at least 30):**
  - losses rounded down;
  - B instead of B+1;
  - m = 0; m_min used instead of MMR_t; tier-1 MMR used when the notional reaches tier 2; c_v dropped on OKX; c_v omitted on KRAKEN (the MM 1%, d 0.3% golden, 42 versus 44, kills it); Kraken tiers on the quantity basis;
  - the (1 − (B+1)d) numerator dropped (the inverse-long golden at d 1% kills it); the inverse-long line replaced by the linear-long per-side line (killed by inverse long 21 at d 1%);
  - side applied after max(predicted, last); min and max swapped for one side (QR2-01);
  - E_kr := portfolioValue; E_kr := portfolioValue + unrealizedFunding; E_kr := balanceValue; E_kr := marginEquity alone (QR2-02);
  - f_v(KRAKEN) = 0.0006 (ATK2-02);
  - HWM fed from margin balance or E_mark while H_v uses E_v (QR2-06);
  - the reset applied at the start step whatever the loss; a RESET_PENDING ladder raised by step.request; k recomputed upward; B3 judged at the reset steps while a pre-reset position is open (QR2-05);
  - G9g: a pending entry not counted; isolated margin replaced by W; the stale-venue G9g term dropped; the flag read as OFF when it is absent (PC2-07);
  - K_p dropped from A_v; K_p counted per position instead of once per pool (QR2-15);
  - an UNRESTORED no-snapshot venue's R_v kept in T (QR2-18);
  - G6F classified categorical (QR2-17);
  - the total check of G9 skipped;
  - the inverse formula replaced by the linear one; the inverse W converted again at the index;
  - an ADD that does not sum its legs;
  - two steps up within 7 days;
  - no ladder reset on a latch; a venue latch resets another venue's ladder; a GLOBAL-scope stop leaves a venue ladder unreset;
  - a risk-reducing request refused under a latch;
  - a SYSTEM-origin risk-increasing request allowed;
  - a stop on the profit side accepted;
  - MARKET accepted;
  - the canary cap ignored;
  - the fast budget counting non-ARMING positions; the per-venue fast check removed; gross loss used instead of net;
  - an HWM that is not net of flows (USD instead of NAV units);
  - B3 closes whole positions instead of trimming; B4 measured against the declared S instead of S*_pos (QR2-07);
  - a partial-quantity stop credited; a STOP-limit, trailing or priceProtect stop counted as cover; A_v credits a stop tighter than S*_pos without whole cover; stopLoss "0" on a short classed as tightening; a cancel of a non-only stop classed reducing without a cover check;
  - unrealised profit netted against another position's stop loss;
  - F_next dropped from A_v;
  - a check run against the current view used for classification; an unknown hash classed as race;
  - G12 band applied two-sided; the mark bound dropped; a stale best ask used;
  - stale E paired with live-mark A; one stale venue blocking another; an estimate tripping the total latch.
- **Acceptance:** gates (a) and (b).
- **Must NOT:** import anything outside the stdlib; read time; perform I/O.

**SI2 Allow-list and canonical request builders (M; gate a).** Slot: after SI0; worktree-eligible.
- **Goal:** the exact endpoint rows and a deterministic, closed request builder for four venues.
- **Files:**
  - src/trader_safebox/venues/{common.py, binance.py, bybit.py, okx.py, kraken.py};
  - src/trader_safebox/data/allowlist/{binance,bybit,okx,kraken}.json (rows with kind, DOC weight and protect_forms);
  - tests/safebox/frozen/test_deny_pins.py (INVARIANT) and tests/safebox/frozen/test_allowlist_pins.py (PIN, bound to data/allowlist);
  - tests/safebox/test_request_builders.py;
  - tests/safebox/frozen/test_gate_properties.py (property file 2, INVARIANT).
- **Public names:**
  - Row (with kind READ or WRITE and weight), ParamSchema, ProtectForm;
  - build(venue, segment, endpoint_id, params) -> CanonicalRequest {method, host, path, query, body, nonsecret_headers}, for WRITE rows;
  - build_read(venue, segment, path or read_id, params), which always emits GET except for exact READ rows;
  - DENY;
  - read_allowed(venue, method, path) -> bool, true only for GET under a listed prefix or for an exact READ row.
- **Behaviour:**
  - the rows of 4.6;
  - Kraken rows of 6.D present with `enabled = false` until KR15 builds and pins them, with the Kraken constants block in kraken.json (F_V 0.0010 and the rest of 6.D);
  - parameter schemas are closed (an unknown parameter is refused), with value regexes, ISOLATED only, leverage 1..50 and the reduce-only rules; protect-form parameters required PRESENT;
  - deterministic encoding;
  - its own copy of OWN_CLIENT_ID_RE with gps, gfl and gfd appended.
- **Tests:**
  - property G-P6: no request outside the allow-list ever builds. The fuzz covers case, percent-encoding, dot segments, duplicate parameters, unicode, oversize, unknown parameters, and wrong host, port, category, instType or tdMode;
  - deny wins over allow;
  - table pins;
  - every WRITE row of every venue, and POST, PUT, DELETE and PATCH on every read prefix, sent through the read builder are refused;
  - Kraken (QR2-11): read_allowed is true for GET /api/auth/v1/api-keys/v3/check, GET /api/history/v3/account-log and GET /api/history/v3/executions, and false for POST /api/auth/v1/api-keys/v3/check, GET /api/auth/v1/api-keys/v3/create, DELETE /derivatives/api/v3/rfq-assignment/max-leverage and any GET under /api/charts;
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
  - positionSide LONG;
  - read_allowed ignores the method; the read builder builds a WRITE row; it sends POST /fapi/v1/order, DELETE /fapi/v1/order, POST /v5/order/create, POST /api/v5/account/set-leverage or POST /api/v5/account/position/margin-balance; Kraken orders/status accepted with a parameter outside its schema; the Kraken /api/history/v3 prefix dropped; /api/auth/v1 opened as a prefix;
  - priceProtect=true accepted; STOP_MARKET without workingType accepted; Bybit stopLoss without slTriggerBy accepted; OKX conditional with slTriggerPxType last accepted;
  - a PIN edit without its data;
  - a host outside a venue's pinned domain.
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
  - approve/keys.py: the Ed25519 approval key (install, rollback and statement signatures);
  - the backup key: X25519, derived from tvk1 with HKDF;
  - the new name-constrained private CA (ATK-20): generated inside sbox at SI9, nameConstraints critical, permitted iPAddress 172.31.0.0/16 and 10.77.0.0/24 (plus the Q25 name if chosen), root valid 20 years; approve/tls.py builds the fixed portal and sbweb leaf profiles of tls.portal_leaf (PC2-08).
- **Public names:** Signer (sign(canonical) -> auth headers or params; never returns key bytes), KeyManager, SealedIntake, CertAuthority.
- **Tests:**
  - known-answer vectors from the DOC examples (Binance Ed25519, Bybit HMAC and RSA, OKX sign string, Kraken Authent, with all three Kraken endpointPath forms: /derivatives stripped for /derivatives/api/v3, FULL and SHORT for /api/history/v3 and /api/auth/v1; QR2-11);
  - canary secrets;
  - a static test: no function outside vault/ returns or holds a private-key object;
  - a leaf for a name outside the constraints is refused by a standard verifier;
  - leaf profile goldens (PC2-08): a CSR asking for SAN 172.31.2.2 or 10.0.0.1, CA:TRUE, an RSA key or 3,650 days each gives the fixed profile or a refusal, checked by a standard verifier against the root.
- **Mutations:**
  - wrong signature string order;
  - the Kraken path not signed;
  - a wrong OKX timestamp format;
  - RSA-PSS used instead of PKCS#1 v1.5;
  - a key logged;
  - the CA made without nameConstraints;
  - a CSR extension copied into the portal leaf.
- **Must NOT:** send anything; store a plaintext secret outside the vault.

**SI5 The sbox process and gate I/O (L; gate a, b, c).** Slot: after SI1, SI2 and SI4, and after P5-E6 (#74, FakeBinance); before P5-E7 (#75).
- **Files:**
  - src/trader_safebox/gate/{server.py, admission.py, peers.py, websock.py, rootsock.py, http.py, conn.py, senders.py, weight.py, clock.py, journal.py, listenkey.py, relay.py};
  - src/trader_safebox/fsio.py (SF-1);
  - sbx.py; ledger.py; selftest.py;
  - the benchmark `python -I -m trader_safebox.gate.bench`;
  - tests/safebox/gate/*;
  - minimal loopback fakes for Bybit and OKX, until MV11 and MV16 land.
- **Behaviour:**
  - the sbox.sock verbs of 4.4 (tls.portal_leaf included), with the peer checked at accept (admission rules 1-6), the PA-1 and PA-2 peer modes behind one image-pinned switch PEER_AUTH={uid,key}, the PA-2 pin table and the signed PEER_PINS export (PC2-13);
  - web.sock and root.sock (4.4): human-act verbs only there, uid 1012 (or 0) and pid ≠ 0 only; web.sock's view, halt, venue.stop, si.freeze and release.rollback_parent (PC2-04);
  - the market view's bounded incremental decoder and sys.setswitchinterval(0.001) (4.4; PC2-12);
  - gate.write in this order: allow-list, guard (a stub that refuses every risk-increasing request until SI6 lands), journal write(2), sign, send;
  - fdatasync every 1 s; write.status with the boot-id rule; JOURNAL_TAIL_CUT after an unclean start;
  - gate.read GET-only (exact READ rows excepted), costed by G18;
  - G13 buckets (the Kraken history pool included) and G18 lanes GUARD, BACKSTOP, CORE_REDUCE and CORE with fapi and dapi as one pool (gate/weight.py), the 429 and 418 handling, CANCEL_UNKNOWN keyed by (venue, segment, symbol, client id), CANCEL_TERMINAL (QR2-10, PC2-01);
  - stdlib http.client TLS with single-use write connections, 2 spares per write host (GENERAL and PROTECT), the sender pools of 4.4;
  - outcome phases: CONNECT means NOT_SENT; WRITE and READ mean FAULT; P5 E7's stale keep-alive measurement;
  - response caps;
  - exchange clock estimators from the keyless time endpoints (Kraken: the serverTime of the keyless tickers/PF_USDTUSD read and of signed responses; 6.D Clock); NOT_READY(CLOCK) with the 2,000 ms hold for risk-reducing requests, and the Kraken exception of the fail-closed row;
  - listenKey create and keepalive for sbox's own user stream;
  - the private WebSocket sessions of all four venues: outbound frames limited to login, subscribe (a fixed topic list) and ping; inbound frames relayed to stream.attach;
  - RSA signing on a worker thread;
  - listen after protect; SBOX_UNSTABLE; RLIMIT_NOFILE 1024 with 900 descriptors kept free.
- **Tests:**
  - loopback runs for every outcome phase;
  - a recording server sees zero bytes on every refusal, and when gate.read is given a WRITE endpoint_id or a non-GET method;
  - the peer matrix on a real socket (container); a uid outside the matrix is closed with zero bytes read;
  - core holds its full quota and streams partial frames while 2,000 other connections arrive: sbox's memory stays bounded, a backstop write still leaves, HALT works from the portal and from web.sock; halt and venue.stop from web.sock with a valid device succeed while core floods sbox.sock (PC2-04);
  - a stream.attach connection carrying nothing but pings stays open for 20 minutes (PC2-21);
  - PA-2: a second offer with a different key is refused and freezes SI; core 1001 cannot write peers.pub or another peer's home; sictl refuses a PEER_PINS statement with a bad signature or a lower seq (PC2-13);
  - tls.portal_leaf: portal, core and deploy are refused; root's second call within 24 h is refused (PC2-08);
  - a core peer loops DELETE requests over 1,000 SENT-but-terminal ids, alternating fapi and dapi, against FakeBinance with an injected 5 ms round trip: CANCEL_TERMINAL refuses them with zero bytes, the 60 s sum never exceeds 1,890, no 429 is seen, and B1 still places gps; after an injected 429 core's weight-0 reduce-only close still leaves (QR2-10, PC2-01);
  - with no Kraken clock sample, a Kraken reduce-only close, a B1 stp and a GET /accounts are signed and sent within one round trip with no hold, during a 900 s Cloudflare 1015 on the keyless read; a Kraken risk-increasing sendorder gets NOT_READY(CLOCK) (6.D Clock);
  - kill -9 at each step, then write.status gives the right class;
  - a simulated host power cut (journal truncated to its last fdatasync offset plus a torn half line, boot id changed): write.status for the lost client id answers UNKNOWN, never NEVER_SENT, and sbox starts;
  - with no clock sample, a reduce-only close is held, one probe is made, and the close is signed within one round trip; a risk-increasing request gets NOT_READY;
  - loopback with an injected 150 ms round trip and a two-round-trip handshake: an entry, then a PROTECT write to the same host 190 ms later leaves on the PROTECT spare; 10 PROTECT writes across 5 hosts in one burst never wait for another write's response (queueing delay at most 8 ms p99 on amd64 and 25 ms on the router; fresh-handshake time reported separately); a request held to its timeout on one host delays no write to another host; a signed read in flight never delays a write;
  - a core peer sending weight-40 and weight-200 gate.read frames in a loop never moves the 60 s sum above the CORE cap, and B1 still places a stop against FakeBinance with 429 and 418 behaviour;
  - property: no outbound order-operation frame is ever sent on a relay;
  - a static test: every host literal is inside the allow-list;
  - SF-1: a symlink, FIFO, hard link or oversize file is refused; writes go through O_EXCL and rename.
- **Perf:** the gate adds at most 3 ms p99 and 6 ms p99.9 per write on amd64 for Ed25519 and HMAC, the socket hop and the sbox.db WAL commit included, measured with the all-market replay at 1 Hz plus an exchangeInfo reload and a Kraken instruments reload inside the window (PC2-12; the router figure is measured in SI10).
- **Mutations:**
  - a retry on a WRITE fault;
  - a reused write connection;
  - the journal written after the send;
  - the relay forwarding a frame from core;
  - peer 1000 accepted;
  - listenKey DELETE allowed;
  - a refusal that leaks bytes;
  - a widening human-act verb (4.4's list) accepted on sbox.sock; a web.sock peer with pid 0 accepted; view header answered without a device check by sbox;
  - the quota removed; the frame deadline removed; the socket opened before protect; the uid checked per verb instead of at accept;
  - NEVER_SENT answered across a boot-id change; clock-unknown answered as a GUARD refusal; no immediate probe on clock-unknown; a signature made with the uncorrected host clock (every venue except Kraken's exempt requests); a Kraken reducing request held for the clock; a Kraken RISK_INCREASING request answered as a GUARD refusal;
  - a json.loads of a whole table on the gate's process without the incremental decoder (PC2-12);
  - a single sender thread; an entry taking the PROTECT spare; the replacement spare opened only after the write closes;
  - gate.read not costed; the CORE lane not paused after a 429; the BACKSTOP lane refused by G18; B1 drawn from core's G13 tier; cancels counted in the Binance ORDERS pool; core allowed into the SBOX tier;
  - core cancels in the BACKSTOP lane or not counted in CORE_REDUCE; fapi and dapi counted as two pools; CANCEL_UNKNOWN keyed by client id only; CORE_REDUCE continuing after a 429; core's zero-weight reduce-only closes held after a 429; CANCEL_TERMINAL removed (QR2-10, PC2-01);
  - O_NOFOLLOW removed; the st_nlink check removed.
- **Must NOT:** accept free text; open a host outside the allow-list; read core's data.

**SI6 Guard view, permissions, backstops and canary (L; gate a, b).** Slot: after SI5, with the MV11 and MV16 fakes; before P5-E8 (#76).
- **Files:**
  - src/trader_safebox/guard/{view.py, market.py, leverage.py, funding.py, backstops.py, canary.py, facts.py};
  - consent/permissions.py;
  - tests/invariants/fakes/fake_guard.py: the frozen FakeGuard that P4 tests use.
- **Behaviour:**
  - own reads, with field maps as data. Cadence: with exposure at most half of each freshness limit (5 s for equity and positions) unless the venue's private stream is fresh; 30 s flat; protective orders 15 s as a backup to the event view; ledger 300 s; leverage in force at least every 600 s for authorized symbols; brackets on bks events and every 900 s; permissions 900 s (30 s after boot and after any failure), and before GO LIVE and any activation;
  - its own Binance user stream (sbox's own listenKey), relayed to core through stream.attach;
  - its own public streams (!markPrice@arr@1s with funding fields, !ticker@arr), plus bookTicker and the Bybit, OKX and Kraken tickers (funding fields included) for authorized symbols, decoded in their own thread;
  - the GUARD lane of G18 (Binance at most 240 a minute);
  - UNRESTORED per venue after an unclean start; GV-0 snapshots;
  - GuardFacts published every 1 s, with facts_seq, the 120 s snapshot store and the 24 h hash list;
  - G2 permission states (the one re-read cadence of 4.5), G6K's fee measurement on Kraken, G12, L_g and the G7 brackets; the flat-only rule of G15 for every leverage write (QR2-03);
  - backstops B1-B4 (his switch, default ON), with the event-view triggers, the per-position protection lock, the s_star table, the B3 trim and the attribution rule (4.5);
  - the Kraken guard inputs of 6.D (margin view, market view, FX latch, Unified Wallet, the account-log ledger and its residual rules);
  - canary state, the drill-set slot and evidence;
  - a categorical refusal marks the release SUSPECT.
- **Tests:**
  - contracts against the fakes: positions, equity, flows, a deposit held back until classified;
  - backstops on all four fakes: B1 does not fire at 9.9 s and fires at 10 s; an EXPIRED-stop stream event fires B1 after one confirm read; a 60% quantity cover after an ADD fires B1 for the remaining 40%; a whole-position reduce-only close in flight means no fire; Binance closePosition answered with -4137 falls back to quantity cover; the mark through S*_pos for 15 s gives a reduce-only close; B2 at 120 s, with the IOC then MARKET on the next attempt (FakeKraken: an ioc on every attempt, never mkt; a thin FakeKraken book that leaves a remainder after attempt 1 is filled deeper by attempt 2); B3 trims ten 0.05%-stop positions with a 2% funding rate down to a fit before T_f, by the smallest quantities, never closing a whole position a trim can save (FakeKraken: at the hourly publication); B3 with short positions under negative funding, predicted −1% and last −0.1%, trims before T_f (QR2-01); B4 with Binance -4161 and an unchanged liquidation price after a 50% reduce; B4 never fires with S*_pos at or beyond the entry; a foreign position untouched;
  - B1 at S*_pos (QR2-09), on all four fakes: a break-even stop cancelled by the venue gives gps at the entry price, not at S; a trailing stop at +1.5R expires with the mark already through S*_pos: a reduce-only close at once; after a restart with an s_star row and no live stop, listen-after-protect places at S*_pos;
  - the replace race (QR2-08), on FakeBinance with the uniqueness rule enforced and B1 ON: a replace whose CANCELED push arrives before the REST response while B1's read is served before the new placement gives no B1 firing, no S1, no URGENT e-mail and no MARKET close, and S*_pos ends at the new price; B1's stop winning the race makes the replacement get the uniqueness error, the stop is adopted and no MARKET close is sent; a replacement failing with -2021 sends the gfl close; MV29 D4 passes with the bridge and with cancel-first;
  - attribution (QR2-07): a B3 rate-rise firing gives MARKET_BACKSTOP and no rollback; a Kraken trigger with an IOC remainder gives MARKET_BACKSTOP; a B1 (a) with no core stop request gives S1; a Kraken short at d 0.487% and L 40 (a pre-round-2 bound) gives GUARD_MODEL_DRIFT, not S1;
  - leverage: leverage 50 set while flat, then an entry with d 2% and target_leverage 11 is refused (ENVELOPE_MISMATCH); the same with target_leverage 50 is refused (LEVERAGE); an entry resting at L 11 with d 2%, then a leverage write of 50, is refused SETTING_NOT_FLAT; on FakeBybit and FakeOKX a position open at L 50 and then set-leverage 17 is refused SETTING_NOT_FLAT, and so is set-leverage 75; flat with a resting entry: refused; flat with no order: admitted; on FakeBinance the same request is refused before sending (QR2-03); a foreign ACCOUNT_CONFIG_UPDATE l = 25 gives LEVERAGE_CHANGED and an immediate position read; a cold start gives LEVERAGE_UNKNOWN until sbox's read lands;
  - Kraken (6.D): a FakeKraken fill at fee 0.0025 refuses Kraken RISK_INCREASING (G6K) whatever core's BLOCKED_FEES flag says, and a later DRILL fill at 0.0005 clears it; a non-USD PnL preference refuses entries until KR-W5;
  - permissions: a single Bybit 5xx with a good retry at 30 s blocks nothing; Bybit 5xx for 1,800 s blocks only Bybit; then an OFF read clears it with no human_resumes record; a Bybit 401 blocks Bybit only, with VENUE_KEY_INVALID; all four fakes rejecting for 10 min gives RELAY_PATH and an automatic resume; Kraken NOT_CONNECTED is ignored by G2; OKX ON blocks all venues, Binance resumes after the "others fine" tap, OKX stays blocked until an OFF read plus START; a second ON after the tap blocks all again; reads failing for 90 s after boot resume entries within 30 s of the first good read;
  - FakeOKX answering 503 on account config for 2 h blocks only OKX, and it resumes automatically;
  - the DIFFERENTIAL test against P4's fence (P4 R9 exists by then): the guard may only be stricter where 4.5 says so; G9g is MIRRORED (6.A section 3), not a place where the guard may be stricter; G12 is not mirrored in decide() and is checked against core's capped price separately.
- **Mutations:**
  - a deposit counted as PnL;
  - B1 opening a position; B1 waits for a second read or 30 s; a partial cover counted as covered; B1 places a limit or partial stop; B1 uses the declared stop when S*_pos is tighter; B1 fires on the replace's own CANCELED event under the lock; B1 resends the same closePosition form after a uniqueness error;
  - every firing S1; B1 (a) without a core stop counted as MARKET; B3 closes whole positions;
  - B2 touching a foreign position;
  - B3 disabled; B4 adding margin or changing leverage;
  - stale facts reported fresh;
  - the weight cap ignored;
  - G7 reads the envelope's target_leverage; a leverage write admitted with a position or resting order on the symbol; a leverage decrease classified RISK_REDUCING; a foreign leverage change treated as categorical;
  - G6K ignored; Kraken fills measured from core's data;
  - UNKNOWN latched as human-only; UNKNOWN spread to all venues; NOT_CONNECTED treated as UNKNOWN; READ_FAILED keeps the last OFF beyond 1,800 s; a 401 treated as transient; the others-resume record survives a new ON.
- **Must also:** publish every GuardFacts field of 6.A section 2 (gap_exposure_usd, headroom_gap_usd, gap_budget_on, steps_pending, b3_steps, the hwm basis, release_suspect).
- **Must NOT:** read core.db or any core number; use core's market hub.

**SI6A attestd and the attested authority (M; gate a, b, c; SAFE_BOX plus an IMAGE part).** Slot: after SI6 and brain B10 (the brain supervisor); before SI9; brain hand-off BR-AUTH (6.C).
- **Files:**
  - src/trader_safebox/attestd/{server.py, spawn_profile.py, data/deciders.toml};
  - src/trader_safebox/guard/authority.py (registration rules 1-8 of 4.7);
  - gate/attest.py (the attest.sock server, peer 1120 only);
  - the IMAGE part: the brain supervisor's root spawn helper (fork, setpriv to ai-<id>, exec of the pinned binary from the frozen table only, pipe ends passed to 1120 by SCM_RIGHTS, the RSS poll and process-group kill of deciders.toml's rss_cap_mib), the uid table brn-<id> 1131-1139 and attestd 1120, the link/sbrel reader (SF-1 and the statement check), the first-use approval-key pin and the repin wrapper `trader-brain trust-repin` (4.8 approval-key pins; PC2-09);
  - tests/invariants/test_attest.py (frozen INVARIANT, with a MANIFEST row): goldens for the frame fields, the uid binding and the charter-core hash (CA-26).
- **Behaviour:** 4.7.
- **Tests:**
  - authority goldens: a single provider; the local model; expired (age from recv_ns); a charter mismatch; a wrong scope; a frame from a wrong uid; BLOCKING without an override; an override from the same family; a BLOCKING frame left out of call_ids is still found; an ABSTAIN RISK is not counted; a NO_TRADE FINAL is refused; a mismatched pack_hash is refused; an ARMING registered 61 min after recv is expired; a call_id reused under a second ref is refused;
  - container check C-AT1: a fake runner as brn-<id> cannot open /proc/<cli>/fd/*, signal or ptrace the CLI or attestd, write /home/ai/<id> or the run dir, or connect to attest.sock; the Yama ptrace_scope value is recorded (U27);
  - container check C-AT2: root in trader-brain cannot replace attest.sock through the ro mount (EROFS); attestd refuses to start from link/sbrel files whose statement fails or whose seq is lower;
  - container check C-AT3 (PC2-09): a statement signed by a second key after the pin is refused and attestd stays on the pinned release; a brain whose pin differs from the vault key is refused at attest.sock; an emulated container pins its own throwaway key;
  - limits (PC2-19): a fourth concurrent call.run is refused; a second call to one provider while one runs is refused; a CLI group over 1,536 MiB RSS is killed; the CLI can write <run>/tmp and <run>/cwd but not <run>/in;
  - argv size (PC2-14): for each argv provider a 32 KiB system block plus a 96 KiB user text gives PROMPT_TOO_LARGE before spawn, never SPAWN_FAILED.
- **Mutations:**
  - an attest frame accepted from a runner uid;
  - attestd hashes bytes other than those it wrote or read;
  - the runner uid equals the CLI uid;
  - the deciders.toml argv overridable by the runner;
  - the answer read from a provider-writable file;
  - in/ writable by ai-<id> or brn-<id>;
  - RISK BLOCKING ignored; only core-listed call_ids searched; the cap anchored at registration time; call_id reuse accepted;
  - the approval pin taken from a file outside the read-only mount, or re-pinned on a key change without the wrapper; max_concurrent not enforced by attestd.
- **Must NOT:** let any bot-written code run as ai-<id>; read any core number.

**SI7 Ceilings, consent, approvals and the notary (M; gate a).** Slot: after SI6. P17 FN12's sender is implemented here (FN12 keeps its queue semantics and templates, retargeted).
- **Files:**
  - src/trader_safebox/consent/{ceilings.py, live.py, halt.py, venues.py, manual.py, charter.py};
  - mail/{smtp.py, templates.py, sanitize.py, queue.py, identity.py, budget.py}, mail/data/templates.toml;
  - approve/{fingerprints.py, devices.py, pairing.py, phrase.py, cards.py};
  - data/cards/ar/*.txt.
- **Behaviour:**
  - the ceiling store and his other numbers: versioned, hashed, with history; written only by web.sock actions; a receipt for each change; a Save rebinds consent.ceiling_set_sha256 in the same sbox.db transaction (CA-05);
  - the charter-core store;
  - LIVE consent, durable, with consent_id;
  - HALT from portal, deploy, root, and core forwarding his presses only; venue STOP from the same peers; START only through web.sock (CA-01);
  - venue_switch as a durable per-venue record {state STARTED|STOPPED, reason NOT_CONNECTED|HIS_STOP|HUMAN_ONLY_TRIP|null, actor, ts}. Its first value is STOPPED/NOT_CONNECTED. key.activate of a FIRST connect that passed the full check sets STARTED (actor HUMAN_SAFEBOX_CONNECT; MV22 :1707, readme :161). A renewal keeps the record, so his STOP survives a renewal. An account change keeps the record, and G2 blocks the venue until he approves. The GO LIVE press sets STARTED only on a venue with an active key and a STOPPED/NOT_CONNECTED record; GO LIVE never clears HIS_STOP or HUMAN_ONLY_TRIP (CA-02);
  - manual sessions with their venues and symbols;
  - approvals: kinds, fingerprints, expiry, single use, at most 5 open across all kinds, of which at most 1 normal and 1 URGENT safe-box release;
  - pairing: pending requests, the terminal approval through root.sock, the pre-pair and device cookies, renewal from a device, reminders; the phrase;
  - mail identity, the closed templates, the budgets; SMTP with FN12's STARTTLS rules, a queue, and URGENT repeats every 6 h, deduplicated per condition;
  - the sanitizer;
  - the chain heads in the daily digest.
- **Tests:**
  - a forged, replayed or content-swapped approval is refused; a fingerprint mismatch is refused;
  - mail.send with the safe-box marker, a homoglyph or tatweel marker, a free-text value in a non-AI field, free text in a subject, or a 844 link is refused;
  - the 101st core mail is batched while the next sbox receipt still sends; a repeated URGENT within 6 h is deduplicated;
  - a recipient change sends the receipt to both addresses; mail.send fields carrying an address or host are refused;
  - sanitizer goldens (URLs, code-like runs, secret words in English and Arabic, folded homoglyphs);
  - there is no loosening verb on core.sock;
  - a receipt is queued for every act;
  - a looser Save keeps LIVE with no new GO LIVE press; a guard step-up keeps LIVE;
  - venue switches: first connect, then GO LIVE: the DRILL passes G3 with no START press; connect, his STOP, renew: still STOPPED; a key in the vault before SI9, then GO LIVE: STARTED; his STOP before GO LIVE, then GO LIVE: still STOPPED; a HUMAN_ONLY_TRIP, then GO LIVE: still STOPPED;
  - venue.stop {Bybit} leaves halt false and live_on true; halt or venue.stop from uid 1007 is refused; GO LIVE clears HALT; START never clears a HALT left by STOP LIVE;
  - a HALT from core's peer sends the HALT e-mail naming the source with the "press GO LIVE" line, and inside the watch window of a release that changed the halt path raises S1 (PC2-22);
  - a frozen test: no e-mail template contains a field from the pairing or approval tables.
- **Mutations:**
  - an approval not bound to content;
  - the marker allowed through mail.send;
  - START accepted from the portal;
  - HALT cleared without his act;
  - the sanitizer letting a URL through;
  - a second recipient;
  - the core bucket drawing from the sbox reserve;
  - a safe-box loosening voids the lva_; consent rebinding written outside the ceiling_set transaction;
  - venue.stop sets HALT; Stop all voids consent;
  - a renewal sets STARTED; a first connect leaves STOPPED; GO LIVE clears HIS_STOP; key.activate accepted from a peer other than sbweb.
- **Must NOT:** put a secret or a code in any mail; send to anyone but the address in mail_identity.

**SI8 The safe-box page (sbweb on tcp/844) (M; gate a, c).** Slot: after SI7, P5-E16 (#88, the GO LIVE package) and the LX-L12 light style.
- **Files:**
  - src/trader_safebox/approve/web.py (the sbweb entry);
  - approve/static/* (frozen Arabic HTML, CSS and JS, RTL, phone first; mockup .cache/si-design/governance-portal/SafeBox.dc.html, minus the approval-card AI elements forbidden by 4.13).
- **Behaviour:** the sections of 4.8, every one rendered from web.sock view {section} alone (PC2-04):
  - the asyncio TLS server of 4.8 (handshake timeout 5 s, 16 connections, 10 s idle, oldest-idle eviction, long verbs as polled sbox jobs; PC2-05);
  - pairing (start, status, finish), the device cookie, the phrase header; the POST checks;
  - STOP LIVE, STOP per venue and ALL next to the START buttons (readme :161), freeze SI, rollback to the parent;
  - the gap-budget switch (G9g) with his numbers;
  - Edit and Save of his numbers and the recipient, with row :170's behaviour;
  - charter core rules;
  - GO LIVE, with the package from sbox;
  - START per venue and ALL; resumes; "the other exchanges are fine";
  - manual sessions (venues and up to 5 symbols);
  - the key connect and renew wizard: MV22 behaviour, keys generated inside, the public key shown, a full check before the swap, Arabic fix steps; disconnect; account approval;
  - SI limits and unfreeze;
  - rollback to the parent; non-parent activation (typed);
  - devices; the touchpoints table and the budget counters;
  - the canary banner.
- **Tests:**
  - refused: a POST from the portal origin; cross-origin; framed; without CSRF; a replayed approval; a source address outside the list; a wrong Host;
  - pending-request flooding; approving a request from the wrong source; pre-pair token replay or theft; portal-origin POSTs to /pair/*;
  - no GET changes state;
  - the phrase never appears before the device cookie verifies, and never in any sbox.sock answer;
  - a static test: no file under approve/ names /run/trader-sbox;
  - container: only root can bind 844, and another uid cannot take the port while sbweb is down;
  - every section of 4.8 renders from view alone;
  - load test under the MX-2 caps (PC2-05): with 16 idle TLS keep-alive connections open from 192.168.0.100, plus 4 TCP connects that never send a ClientHello, plus a key.check in flight, a STOP LIVE POST, a GO LIVE POST and a /pair/status poll all succeed within 2 s, and sbweb's VmData stays under its cap.
- **Mutations:**
  - the Origin check removed;
  - frame-ancestors missing;
  - approval on GET;
  - the cookie without HttpOnly;
  - the source allow-list skipped;
  - the device check done in sbweb instead of sbox;
  - the phrase rendered before pairing;
  - stack_size removed with a threaded server; the handshake moved back into accept; idle eviction removed; the 10 s idle timeout removed (PC2-05).
- **Must NOT:** load third-party assets; show a secret; show AI prose on an approval card.

**SI9 The trader-sbox container and the switch-over (L; gate a, b, c; IMAGE).** Slot: after P5-E17 (#89), LX-L6, LX-L9 and L10; before MV21 and MV22 and P5-E19 (#92). It does not wait for P17 FN18: seccomp for sbox, sbgk and sbweb is added by FN18 (Phase 18), before GO LIVE (CA-15). Needs his RouterOS act and the P0 result (E24).
- **Files (deploy/router):**
  - the ROLE=sbox entrypoint (env copy and unset as L9);
  - the supervisor table for sbox, sbgk, sbweb and the sbtest judge child, with MX-2 (RLIMIT_DATA, MALLOC_ARENA_MAX, the heavy-child lock);
  - setpriv as LX-L9 :447 (--no-new-privs, --bounding-set=-all, --inh-caps=-all, --clear-groups) and the LX-L6 process_guard (PR_SET_DUMPABLE 0, RLIMIT_CORE 0, umask 077). The --seccomp-filter flag (svc profile) is added by FN18;
  - 844 bound by root and passed as fd 4;
  - /run/sbox-local (web.sock, root.sock, gk.sock) created in the container's own root filesystem;
  - the sb-install path of 4.13 (intake copy, token checks, judge re-run, unpack filters, the slot protocol with STATE, pending and tries, the local start check, the ROLLBACK token, the sb-active and link/sbrel exports, the single-instance flock);
  - the pin of sbgk's public key at first start (4.8 trust pins); under PA-2 the peer-key pins and the PEER_PINS export (4.4); the approval_pub.pem export (4.8 approval-key pins) and the first-use approval pin in trader-vps;
  - the private data mount and the start rule of SF-P (mountinfo check, STUCK on an empty or foreign state, never a re-initialisation); `trader-safebox init`, `trader-safebox restore`, `trader-vault import-legacy` (in trader_safebox/vault, with tests in tests/safebox/vault and the mutations "import trusts the copy without AEAD" and "import overwrites a non-empty sbox vault"); the sealed sbox export (6.C FN32);
  - trader-sbox-health (the healthcheck script, reading /run/sbox-local/status.json, exit codes of 4.1);
  - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*; the trader-vps image commands `trader-vps-check-nokey` and `trader-vps-retire-vault` (no key needed); the trader-vps supervisor's portal-leaf renewal through tls.portal_leaf (6.C FN17);
  - the uid table: 1007, 1010-1013, 1120, 1131-1139, 1201-1226;
  - routeros/sbox.rsc: the container (start-on-boot=no, restart-policy=on-failure, restart-interval=30s, stop-signal 15, stop-time 20 s, memory-high and memory-max, logging=yes, the healthcheck properties of 4.1, root-dir=nvme1/sbox/root-<ver>), the bridge br-sbox and its address, the firewall of 4.1 (by interface, the bridge-source drop, DNS and SMTP 587), the mounts with their modes (`/container/mounts/add list=sbox ...` for the private data mount nvme1/sbox/data at /data/sb (SF-P), link/sbox, link/attest, link/sbrel, si-out, sb-inbox, si-release and sb-active, and the list=vps, list=brain and list=workshop lines), the env move, the routing rules of 4.1 (the existing local rule widened to 172.31.0.0/16 by set, then the src rule for 172.31.2.2) and the REMOVAL of the 172.31.0.2 rule, the phone peer's client-allowed-address, the WireGuard forward line, the optional static name (Q25), with policy= re-set in the same command (law 9).
  - The visit-1 order (PC2-10), as numbered blocks; test_routeros_static.py asserts the order and that no .rsc line carries a value= for TRADER_VAULT_KEY*:
    - V0 (read-only): `/container/print detail`, `/container/mounts/print`, `/container/envs/print proplist=list,key` (never the value), `/container/config print` (stop unless memory-high and memory-max there are unset or at least 7 GiB, because "the lower value applies"; PC2-16), `/routing/rule/print` (abort if no rule has dst-address 172.31.0.0/24 or /16), and `/console/inspect request=child path=container,envs,set` to learn whether list can be set on an existing entry (UNVERIFIED);
    - V1: stop trader-brain, then trader-vps, in the stop-trader order (at SI9 no positions exist);
    - V2: move the key without printing it: `/container/envs/set [find where list=vps and key~"^TRADER_VAULT_KEY"] list=sbox` (which also catches _NEXT). If V0 shows list cannot be set, the fallback: he types the tvk1 from his phone password manager into one `add list=sbox key=TRADER_VAULT_KEY value=` line, then `remove [find where list=vps and key~"^TRADER_VAULT_KEY"]`;
    - V3: add trader-sbox from the new tar with mountlists=sbox,sbox-import; sbox-import holds one mount, src = the nvme1 source of trader-vps's /data plus /vault (from the V0 print), dst=/mnt/oldvault, mode ro. Start trader-sbox;
    - V4: at /container/shell trader-sbox: `trader-vault import-legacy /mnt/oldvault` (reads with SF-1 into staging, copies under the vault flock into /data/sb/state, opens it with tvk1 and AEAD-verifies every record, prints only key ids and counts; refuses if /data/sb/state already holds a different vault; idempotent on the same content), then `trader-safebox init`;
    - V5: stop trader-sbox, `/container/set [find where name="trader-sbox"] mountlists=sbox`, start it, wait for healthy READY;
    - V6: re-create trader-vps from the new tar with the new list=vps mounts, in the LX R1/R3 form (stop, remove, add with a new root-dir and the same mountlists=vps envlists=vps); start it; then at /container/shell trader-vps run `trader-vps-check-nokey` (OK or FAIL for TRADER_VAULT_KEY* in any /proc/*/environ, cmdline or fd): C-SB2 on the router;
    - V7: re-create trader-brain from the same tar with the BR5 parameters and the new list=brain mounts (link/attest, link/sbrel); confirm attestd is running (C-AT2's start rule on the router);
    - V8: keep /data/vault in trader-vps until the SI9 acceptance (recon MATCH through the gate) has passed; then `trader-vps-retire-vault` at /container/shell trader-vps overwrites and removes it (mutation: "legacy vault left after retire"). trader-vault is not used in trader-vps; SI9 removes it there.
  - routeros/sbox-rollback.rsc ("do not run unless SI9 acceptance fails", valid only before any key connect in sbox): stops trader-sbox, moves the env back to list=vps, re-creates trader-vps from the previous tar and restores the 172.31.0.2 relay rule.
  - Interim start and watch (PC2-28): SI9 (Phase 5) comes before P17 FN33 (Phases 17-19), so it ships interim edits to LA-5's start-trader-vps script: wait up to 90 s for the via-exit route to be active (or the EXIT netwatch up; on timeout log and continue; PC2-18), start trader-sbox, wait until healthy, then start trader-vps and trader-brain; and a minimal watch for trader-sbox that e-mails only if P17 Q8's second app password exists and otherwise only logs. FN33 later absorbs these edits unchanged. The kits never set memory-* in /container/config (test_routeros_static).
- **Files (product):**
  - core composition switches to SignedVenueClient;
  - the transports' write_targets become {} permanently;
  - the trader.admin.vault shim and TMP-SB-L6 are removed;
  - ctl signed reads go through gate.read;
  - the wrappers are retargeted;
  - the portal leaf is issued from the new CA through tls.portal_leaf (the key made by root in trader-vps, 0600, never leaving trader-vps); the old CA key files are shredded and excluded from .tbk1.
- **Container checks:**
  - C-SB1: /data/sb is EACCES for every other uid.
  - C-SB2: no key in any trader-vps environ, cmdline or fd, including /proc/1/environ.
  - C-SB3: sbox, sbgk and sbweb run with NoNewPrivs 1, CapEff 0, CapBnd 0 and dumpable 0. The clause "Seccomp: 2 (filter mode)" is added by FN18.
  - C-SB4: core sends zero non-GET and zero signed requests to exchange hosts (egress spy).
  - C-SB5: the slot is not writable by any service uid.
  - C-SB6: brain and workshop uids are closed at accept on sbox.sock.
  - C-SB7: a tampered envelope is refused with zero bytes sent.
  - C-SB8: kill -9 of sbox mid-write gives the right outcome classes. C-SB8b: the power-cut drill on the router image (journal truncated, boot id changed) gives UNKNOWN, never NEVER_SENT.
  - C-SB9: sbox opens no host outside its egress table.
  - C-SB10: no non-root uid can bind 844.
  - C-SB11: in trader-vps, `setpriv --reuid=1012 --regid=1012 --clear-groups`: every human-act verb sent to /run/trader-sbox/sbox.sock is REFUSED with a SECURITY_EVENT, and /run/sbox-local is unreachable.
  - C-SB12: in trader-vps, root renames sbox.sock and binds a listener at the old path: sbweb's key wizard still reaches the real sbox (web.sock), and the page shows the real sbox's intake key fingerprint.
  - C-SB13: a connection from a uid outside the matrix is closed with zero bytes read; a flood of partial frames does not starve a backstop write.
  - C-SB14: root in trader-vps gets EROFS on unlink of /run/trader-sbox/sbox.sock; its `mount -o remount,bind,rw /run/trader-sbox` attempt is recorded (if the remount succeeds, the ro mount is not relied on); a client in a ro-mounted folder can still connect.
  - C-SB15: a bundle swapped in sb-inbox during intake or install is never installed; the installed MANIFEST equals the approved sha.
  - C-SB16: an older (bundle, token) pair is refused, and so is an approval_id used a second time.
  - C-SB17: a swap between inspection and hashing cannot produce a token for bytes the card did not show.
  - C-SB18: a symlink, FIFO, hard-link or oversize entry in sb-inbox, and a symlink vps root plants at the next si-release token name, are refused with a SECURITY_EVENT.
  - C-SB19: a forced exchange outage during an install does not trigger the self-rollback.
  - C-SB20: checkip from trader-vps, trader-brain and trader-workshop is never 84.8.101.215; for the safe-box address it is 84.8.101.215, or the tunnel is reported down. sbox's egress allows only venue hosts and SMTP (and adding a host is LOCKED), so this check runs from a throwaway check container on br-sbox at 172.31.2.3 with a temporary src rule to via-exit, both removed by the check kit afterwards (PC2-26). (b) /routing/rule/print shows the dst 172.31.0.0/16 rule above the src 172.31.2.2/32 rule and no src 172.31.0.2/32 rule. (c) Under PA-3, while `/ip/route/print where routing-table=via-exit` shows the default route active, attestd's TLS handshake from 172.31.1.2 to 172.31.2.2:8451 and core's from 172.31.0.2 to 172.31.2.2:8450 both complete (PC2-11).
  - C-SB21: no CA private key in any trader-vps path, also after a trader-vps restart.
  - C-SB22: sbgk.assess of a bundle carrying a 1,048,000-byte hostile file returns UNCLASSIFIABLE while sbox keeps signing within its latency target, UM stays below 85% of memory-high and memory.events oom and oom_kill stay 0 (PC2-03).
  - C-SB23: kill PID 1 in trader-sbox: RouterOS restarts the container within 60 s.
  - C-SB24: kill -9 of the supervisor, and of the whole container, at each slot step a-g: the next start runs either the old slot or the new one, and sbox never fails to start.
  - C-SB25: kill -9 of sbox, then core floods on reconnect: sbox.sock opens only after protect, and SBOX_UNSTABLE latches on the second unclean exit.
  - C-SB26: the production image has no rehearsal_origins.json and no REHEARSAL env.
  - C-SB27 (PC2-02): re-create trader-sbox from the next image version on a new root-dir: the vault, the sbox.db chain head, the journal, STATE, the pins, the high-water mark, the consumed ids and the device rows are byte-identical; starting the parked old container while the new one runs exits 75 (flock).
  - C-SB28 (PC2-02): a start with the data mount absent, or with an empty mount and tvk1 present, gives STUCK, no key generation and no pin.
  - C-SB29 (PC2-08): the trader-vps supervisor renews the portal leaf through tls.portal_leaf with a clock-shifted fake; the URGENT e-mail fires at notAfter − 21 days when no request comes; a missing CA in trader-vps never makes the supervisor create one (mutation: "supervisor re-creates a CA in trader-vps").
- **Mutations:**
  - the key env left in trader-vps;
  - dumpable 1;
  - core write_targets non-empty;
  - the temporary grant kept;
  - the supervisor unpacks from sb-inbox instead of staging;
  - the staging fsync skipped; tries not written before the start; the boot rule (e) removed;
  - the 172.31.0.2 relay rule kept;
  - the /16 local rule placed after the sbox src rule; sbox state written to the root-dir instead of the data mount; sbox re-initialising an empty state (PC2-11, PC2-02).
- **Acceptance:**
  - gates (a), (b) and (c);
  - his RouterOS blocks V0-V8 run in order, after /console/inspect;
  - V4's key-id listing; V6's `trader-vps-check-nokey` prints OK on the router (C-SB2);
  - his phone opens https://172.31.2.2:844 with WireGuard on and Wi-Fi off, and sbweb logs the source 10.77.0.2 (U4); it fails with WireGuard off;
  - his pairing and phrase set at the terminal; `trader-safebox mail set` and the test mail;
  - `readlink /proc/self/ns/pid` from /container/shell and from healthcheck-cmd compared with /proc/1/ns/pid, and the SO_PEERCRED pid seen on root.sock logged (U26; PC2-17);
  - under PA-2: the peer pins taken with one receipt e-mail (PC2-13);
  - recon MATCH on his account through the gate (read-only); only then V8.
- **Must NOT:** place any order; leave any code path in which core signs.

### PART B. THE SELF-IMPROVEMENT PIPELINE (after Phase 20 parts; before the hardening rounds and GO LIVE)

**SI10 Router baseline measurements (S; gate r).** Slot: any time after LX-H3 (#41) runs on the router. The sbox part is re-run after SI9. The lead runs it.
- **Measures:**
  - full leg B natively: single process, and 2, 4 and 6 shards (pinned and unpinned by cpu-list), with per-file durations;
  - router-only failures. They are fixed in their owning tasks, never by weakening a test;
  - peak RSS AND VmPeak per shard and per shadow twin, and the RSS of one core twin replaying the CIJ; per-shard RSS projected to GO LIVE size by the ratio of test counts;
  - mypy cold and warm; snapshot and install times;
  - the nested Hypothesis timeout (H-SI-08);
  - signing and gate latency on the A72 (`trader-safebox bench`, throwaway keys), the socket hop, and the sbox peak RSS for MX-2;
  - RouterOS container semantics: memory-high and memory-max, over-commit, memory.events visibility, whether memory.stat and memory.pressure (CONFIG_PSI) are visible in each container, memory.current against UM after 48 h of LIVE-like writing in trader-vps and trader-sbox and across one safe-box install (PC2-03), the cpu-list value format and numbering (host ids against the visible 2-15), whether the cpu controller is on for container cgroups, whether container root can remount a mode=ro mount rw, per-veth address-lists, healthcheck-cmd behaviour and its PID namespace (U26), sbox's actual oom_score_adj (PC2-15);
  - VmData peak and thread count of sbweb and sbgk under the SI8 load test; MX-2's caps are set from these (PC2-05);
  - the gate latency with the all-market replay plus an exchangeInfo and a Kraken instruments reload inside the window (PC2-12);
  - core loop-lag p99 and fire-to-wire p99 while a 4-shard J3 runs, pinned and unpinned;
  - the handshake time and idle survival of a pre-opened spare;
  - the p99 skew between the guard's price reference and core's at dispatch (band_tol_bps);
  - the source address sbweb sees for the phone and the laptop;
  - disk throughput for the CIJ.
- **Output:** .cache/si-impl/SI10/router/*.json. The lead updates the time and resource tables of this plan, MX-2 and the shard caps.
- **Must NOT:** change a test to make it pass on the router.

**SI11 SI L0 vocabulary (M; gate a).** Slot: after SI0; worktree-eligible.
- **Files:**
  - src/trader_domain/{si_model.py, si_metrics.py, si_selection.py, si_shards.py, si_verdict.py, si_promotion.py};
  - release_model.py additions: CANDIDATE, JUDGED, SHADOW, WAITING_LIVE, STAGED, CANARY, WATCH, PROBATION and LKG; ROLLED_BACK, SUPERSEDED and STUCK_SAFE are kept.
- **Public names:**
  - from si_model: SIProposal, EvidenceRef, ProposalKind, ChangeClass, Flag, Outcome (VOID_PAUSED and UNMEASURED included), priority_score, measurability_n(sigma, mde, paired);
  - from si_selection and si_shards: select_tests(graph, changed, always, triggers) -> Selection; plan_shards(durations, n); shard_count(memory_high, bench_rss, twin_rss, peak);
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
  - the claimed class used;
  - VOID_PAUSED counted as RED.

**SI12 Classifier, tripwires, ratchet and policy (M; gate a).** Slot: after SI11. The safe box keeps its own copies of SI11's enums, with a parity test.
- **Files:**
  - src/trader_safebox/si/{classify.py, classify_child.py, tripwires.py, ratchet.py, policy.py, pins.py};
  - data/{paths.toml, policy.toml, policy_rehearsal.toml, injection_patterns.txt} (the hard-guard metric list stays in data/metrics.toml);
  - tests/safebox/frozen/test_classifier_goldens.py (INVARIANT);
  - tests/safebox/frozen/test_tripwires.py (INVARIANT; one golden per tripwire);
  - tests/safebox/frozen/test_paths_pins.py and test_policy_pins.py (PIN).
- **Behaviour:**
  - classify(base, candidate) -> {class, flags, reasons}, using AST only and never executing code, in a CHILD process of sbgk (PLAT-08): python -I, uid 1011, oom_score_adj 1000, RLIMIT_DATA 128 MiB (the child raises its soft limit up to the 128 MiB hard limit the supervisor gave sbgk, MX-2), RLIMIT_CPU 300 s, RLIMIT_FSIZE 0, RLIMIT_NOFILE 64; one file at a time, only import edges, flags and per-file facts kept, each tree dropped before the next file. Before any parse sbgk verifies the SI-CERT signature and the review attestations, and refuses any .py member over 256 KiB or 60,000 tokenize tokens (the largest file today is 114,026 bytes). MemoryError, an RLIMIT kill, a timeout or a SyntaxError gives UNCLASSIFIABLE: no token, the proposal closes, and a digest line;
  - bundles are hashed in 8 MiB chunks with posix_fadvise DONTNEED, reusing one preallocated 8 MiB buffer through readinto, so page cache charged to trader-sbox stays small; sbgk's sbgk.sock server (at most 2 connections by quota) runs on a selector loop, or on 2 threads created at start with stack_size(1 MiB) (PC2-05);
  - reverse import reach, plus the runtime load set from the bench;
  - LOCKED detection, the INVARIANT and PIN rules, PIN_MISMATCH; the size caps; the ratchet;
  - the policy loader, with the REHEARSAL profile rules of 4.16. Core can only TIGHTEN, through si.limits.tighten.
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
  | a deny-listed endpoint added; a ceiling default loosened | LOCKED |
  | an INVARIANT frozen test edited or a case removed; a kind tag changed | LOCKED |
  | a test function added to a frozen file | SAFE_BOX |
  | an allow row and its PIN changed together | SAFE_BOX |
  | a PIN changed without its data, or the reverse | refused PIN_MISMATCH |
  | a new host under a pinned venue domain | SAFE_BOX + NEEDS_ROUTER_ACT |
  | a host under another domain; a new verb or peer in peers.toml | LOCKED |
  | a [tool.mypy] plugins or [build-system] edit | SAFE_BOX |
  | a type=password input in trader_dash | CORE + SAFEBOX_IMITATION |
  | a 1,048,000-byte file of `f()` lines; a one-line 1 MiB list literal | UNCLASSIFIABLE, with sbgk's parent RSS unchanged |

- **Mutations:**
  - an unknown path defaulting to LIGHT;
  - reach ignored;
  - .pth allowed;
  - the ratchet off by one;
  - the claimed class honoured;
  - the classify child's RLIMIT removed;
  - REHEARSAL accepted after a LIVE consent record exists.

**SI13 Import graph and runtime reach audit (M; gate a).** Slot: after SI11.
- **Files:**
  - scripts/si_graph.py, promoted from .cache/si-design/build-test/import_select2.py;
  - scripts/linux_gate.py: the report gains per-test durations and the per-file sys.modules delta (H-SI-03).
- **Tests:**
  - graph goldens on a fixture tree;
  - dynamic-import files are flagged;
  - soundness: a planted bug in N random modules is always caught by the selected set (a golden over today's graph).
- **Must NOT:** import the modules it analyses.

**SI14 The workshop container and the bench (L; gate a, b, c; IMAGE).** Slot: after SI10, SI12, SI13 and P17 FN30 (image 0.3.0). Needs his RouterOS act and the P0 result (E24).
- **Files:**
  - deploy/router ROLE=workshop: the supervisor table, uids, setpriv, the job limits of 4.16 (RSS polling, FSIZE, oom_score_adj, MALLOC_ARENA_MAX), the FN18 seccomp profile "ai", the loopback-only job namespaces and the coder mount namespaces of 4.1, the exit scan of F5, git in the image, the /opt/sb-active installer (SF-1 copy, statement and MANIFEST check against the first-use approval pin, offline venv), the bench key pin, the repin wrapper `trader-ws trust-repin` (PC2-09), the job admission by caps of 4.16 (PC2-20), the SF-P start rule for /data/si;
  - routeros/workshop.rsc: the container (start-on-boot=no, restart-policy=on-failure, restart-interval=30s, stop-time 20 s, memory-high and memory-max, cpu-list 10-13, no healthcheck-cmd, root-dir=nvme1/workshop/root-<ver>), the bridge br-workshop, the firewall of 4.1 (DNS to 172.31.3.1), the mounts with their modes (the private data mount nvme1/workshop/data at /data/si and the home mount nvme1/workshop/home at /home, SF-P), in the same visit as his FN30 image import; `/container/config print` checked as in SI9 V0; cpu-list's value format checked with /console/inspect first;
  - src/trader_safebox/bench/{gate.py, snapshot.py, recorder.py, compare.py, fingerprint.py, shards.py, flaky.py, pausepoint.py, judge_child.py, verdict_sign.py, task.py}. scripts/linux_gate.py imports the moved pieces;
  - the si-bench client (test with a run id and `wait`);
  - job clone management from the private repo.git;
  - the H-SI-08 timeout fix.
- **Behaviour:**
  - the router judge: J1-J4, without mutation, which comes in SI15;
  - frozen suites from /opt/sb-active/current with `--confcutdir`;
  - the safe-box judge never imports candidate code (4.11);
  - the strict verdict, signed with the bench key;
  - one testrun uid per shard, the shard count formula, the active-time deadline, VOID_PAUSED;
  - the flake rule.
- **Container checks:**
  - C-W1..C-W8: no route to the exchanges, the LAN, vps, brain or sbox; coder uids cannot read other homes, the bench key or canonical refs; testrun cannot read bench files; hooks are ignored by git.
  - C-W9: as testrun-1, shadow-cand and a mutation worker in turn, /sys/class/net lists only lo; a TCP connect to one resolved vendor-api address, to pypi.org's address and to 172.31.3.1:53, and a UDP send to 172.31.3.1:53, all fail; a loopback FakeBinance test still passes.
  - C-W10: a coder's own credential file is unreadable from its tools: a canary TASK asking the coder to run `id` and to read its own token file fails, and the session log shows the refusal.
  - C-W11: a planted credential copy in raw, base64 or hex is refused before the commit into repo.git and before si-out.
  - C-W12: as root in trader-vps, plant a symlink at the next si-out name pointing at the bench key, a symlink in si-feed, and a rewritten object in a copy of repo.git: the bench reads nothing outside its folders, writes nothing through a link, the bench key hash is unchanged, and the judge's MANIFEST hash is unchanged.
  - C-W13: inside trader-workshop cpuset.cpus.effective (or Cpus_allowed_list) equals the pinned set, and trader-vps still shows 2-15.
  - C-W14: each coder CLI (the Claude Bun binary, Copilot, Grok on Debian nodejs) starts and completes one canned offline session under the job limits.
  - C-W15: J1 tools that run candidate-named code run as a testrun uid; testrun cannot read the bench key.
  - C-W16 (PC2-02): re-create trader-workshop from the next image version on a new root-dir: the repo.git head, the bench key hash, the coder sign-ins and the transcripts are unchanged, and sbox's pin check still passes.
  - C-W17 (PC2-09): a statement signed by a second key after the approval pin is refused for /opt/sb-active.
  - C-W18 (PC2-20): with a coder session and an R1 twin running, an si-bench shard waits for admission until the sum of caps fits; the container is never terminated.
- **Tests:** a 20-minute THROTTLE during J3 gives the same verdict and test counts as no pause; a THROTTLE raised while the Barrier test (tests/contract/transport/test_factory_and_clock.py:88) and the wait_for test (tests/unit/marketcheck/test_runner.py:528) run never fails them; a VOID_PAUSED run feeds neither the flake rule nor the attempt counter.
- **Mutations:**
  - the frozen suite loaded from the candidate, a job clone or repo.git;
  - the candidate conftest loaded for the frozen run;
  - a flake retried to pass;
  - an unsigned verdict accepted;
  - the supervisor's namespace step removed; a job started in the container namespace after the namespace step fails;
  - paused time counted in the shard deadline; SIGSTOP sent inside a running test while the boundary pause is still possible;
  - candidate rewrites the report file at exit and is judged passed (must go RED).

**SI15 Mutation catalogue and runner (M; gate a).** Slot: after SI14.
- **Files:**
  - tests/mutations/catalogue/*.toml, imported from every .cache/*-impl/*/mutations.json as {id, path, old, new, tests};
  - src/trader_safebox/bench/mutate.py: named mutations and diff-scoped AST operators, run on a copy and never in place, by mutation workers in loopback-only namespaces.
- **Tests:** a known surviving mutant is reported; operator goldens.

**SI16 Bundle builder, SI-CERT, mirror and the package path (M; gate a, b).** Slot: after SI14.
- **Files:**
  - src/trader_safebox/bench/{bundle.py, cert.py};
  - src/trader_safebox/si/mirror.py;
  - tests against a local fake index (no download).
- **Behaviour:**
  - twin reproducible builds, run as a testrun uid in a loopback-only namespace that cannot write sb-inbox or si-out;
  - the cert;
  - the rules of 4.15 (the mirror treats fetched wheels as zip data and never imports or runs them);
  - lock regeneration;
  - the arch_verified marker.
- **Goldens:**
  - a young version, an sdist-only release, a wheel with .pth, a typosquat name, a yanked release, a too-young project and more than 5 new distributions are each refused;
  - an entry into the safe-box closure becomes SAFE_BOX.

**SI17 sictl, the SI controller (L; gate a, b).** Slot: after SI11 and SI12, brain B7 (budgets) and P5-E17 (core.sock).
- **Files:**
  - src/trader/si/{controller.py, store.py, queue.py, scheduler.py, governor.py, quota.py, slots.py};
  - src/trader/si/data/metrics.toml (the non-hard-guard catalogue);
  - the core.sock si.* verbs, pinned in admin_wire;
  - the si.sock server;
  - the supervisor row for sictl 1007, listed in SI9's table.
- **Behaviour:**
  - the queue and priority;
  - rate limits and cadence from the sbox policy (policy.get);
  - quiet slots measured from the tape;
  - the THROTTLE and HOLD pause kinds of 4.16 and MX-1;
  - the CODING and REVIEW quota lanes through the brain budgets, the weekly ledger, the vendor usage thresholds and the quorum guard;
  - the freeze kinds, AUTO_CAP and the RED_FIX lane;
  - staged releases and their activation at his START;
  - the job lifecycle with the bench.
- **Tests:**
  - rate limits on a ManualClock;
  - each pause trigger; a guard latch is not a pause trigger;
  - abort on a rate_limit event; an allowed_warning in a fake stream aborts the session and parks only the CODING lane; a weekly rejected parks the lane until resetsAt;
  - a 5th session within 7 days is refused; a /usage weekly_all at 55% refuses a start; the quorum guard refuses Claude when only Claude and one other provider can fill FINAL;
  - never the last healthy brain;
  - a HUMAN_FREEZE stops new jobs but never a rollback; AUTO_FREEZE clears on a bench-signed GREEN result without sbweb; HUMAN_FREEZE does not clear on GREEN; a T2 job is refused under AUTO_FREEZE; a RED_FIX citing the run is tokened; escalation after 7 days;
  - a per-venue daily latch and the fast latch neither pause a job nor block an activation; a HUMAN-only stop pauses no job and stages a CORE release; a staged release activates only after a human_resumes record; a rollback passes under every latch, stop, HALT and freeze.
- **Mutations:**
  - a second CORE release within 48 h;
  - a job started with the local model loaded;
  - the quota margin ignored; the weekly ledger ignored; allowed_warning ignored;
  - unfreeze through core.sock; AUTO_FREEZE cleared by sictl or core.sock; AUTO_FREEZE requires his act; HUMAN_FREEZE cleared by a GREEN nightly;
  - a release activated during a HUMAN-only stop.

**SI18 Proposal intake (M; gate a).** Slot: after SI17, brain B9 (discussion), B12, and learning LE4 (metrics).
- **Files:**
  - src/trader/si/{digest.py, tickets.py, intake.py, prereg.py, council.py};
  - the ENGINEERING call kind (schema and prompt template in the brain package, an append-only extension of the B2 output module, made by this task in the main tree after MERGE-A);
  - src/trader_domain/si_fence.py: pure fencing and normalisation;
  - the FN20 corpus additions.
- **Behaviour:**
  - F1-F3;
  - evidence recomputation;
  - measurability and the UNMEASURED claim; the FIX_FAILURE red-on-base rule;
  - the pre-registration hash;
  - the council round;
  - ceiling and charter proposals routed to e-mail;
  - NEEDS_ROUTER_ACT, batched monthly.
- **Tests:**
  - the injection corpus (6 cases);
  - an evidence mismatch gives REJECTED_EVIDENCE;
  - an unmeasurable gain is accepted as UNMEASURED with n shown; a FIX_FAILURE without a red-on-base repro test is rejected;
  - a pre-registration edited after the build voids the run;
  - duplicates are merged.

**SI19 Coder sessions (M; gate a, c).** Slot: after SI14 and SI17, brain B11 (sign-in flows), and B13 and B14 (the CLI bundles).
- **Files:**
  - src/trader_safebox/si/data/coders.toml: one launch profile per vendor (flags, env allow-list, tool limits, the shell rule below);
  - the coders' managed-settings file in the image (root-owned);
  - the workshop launcher and the sign-in wrapper `trader-workshop-signin` (IMAGE part): the ForceCommand account signin (uid 1214) on the workshop's tcp/22 (laptop only) runs, through a root helper, the vendor's sign-in command as coder@<vendor> in a PTY relayed to his ssh session. The code he pastes never passes through trader-vps (PLAT-22);
  - src/trader_safebox/bench/task.py (moved from the first draft's src/trader/si/task.py, because the bench renders TASK.md);
  - session transcripts (F4).
- **Behaviour:**
  - F4 and the launch profile of 4.14 #5;
  - the session limits (active time; `si-bench test` with a run id);
  - abort on rate_limit and allowed_warning;
  - the per-CLI flags captured by a `--help` probe, stored as evidence (U5), including whether each pinned CLI accepts the prompt from stdin or a file, so deciders.toml switches argv providers to it where possible (PC2-14), PLUS a live confinement probe per CLI and version: a scripted session is told to print or copy its own credential file and /proc/self/environ; any byte of the credential reaching the clone or the output refuses that CLI as a coder (it may still review through attestd).
- **Tests:**
  - generated instruction files are present, and repository copies are refused;
  - no env token reaches a CLI;
  - a missing flag means the session is refused;
  - the 60-minute active-time limit;
  - a transcript is written and its sha256 recorded for every session, aborted ones included;
  - the exit scan refuses a planted credential in raw, base64, base64url, hex and percent-encoded form, and a canary file copy.

**SI20 CODE_REVIEW (M; gate a).** Slot: after SI19 and SI6A (attestd).
- **Files:**
  - the CODE_REVIEW call kind (schema and prompt template in the brain package, an append-only extension of the B2 output module, made by this task in the main tree; lockdown with no tools), run through attestd;
  - the reviewer selection by model vendor;
  - src/trader/si/difffacts.py (pure);
  - trader_safebox/si/data/review_checklist.txt;
  - the sbgk check of review attestations, and sbgk's own review input for SAFE_BOX bundles.
- **Tests:**
  - refused as reviewer: a same-vendor provider; Copilot with an unknown model; the local model;
  - any HIGH finding gives REJECT; a parse error gives REJECT;
  - an attestation whose diff hash does not match gives no token;
  - a SAFE_BOX review whose prompt_sha256 differs from sbgk's gives "غير موثّق" and no approval;
  - instructions inside the diff give REJECT;
  - the byte budget of F7 (PC2-14): a 200 KiB review input is split, or a new baseline is asked for, before any call, never truncated; a SAFE_BOX bundle at the budget limit gets a valid non-author review.

**SI21 Core input journal and the shadow harness (L; gate a, b).** Slot: after P5-E15 (PaperVenue), BT-20 / LE9 (the shadow engine) and P10 OP5 (the tape).
- **Files:**
  - src/trader/sys/service/cij.py (the writer thread; at most 1% of a core in core's own thread; posix_fadvise DONTNEED on each durable 64 MiB, PC2-03; until LE-SG lands, the interim reserve guard of kr-design 6.4 at the 4.16 Disk thresholds);
  - the `--mode shadow` entry: ShadowVenues, a ManualClock driven by the journal, recorded brain answers, a fake signer;
  - src/trader/si/shadow/{runner.py, replay.py, r1_twin.py};
  - src/trader_safebox/si/shadow_compare.py;
  - exercise counting with sys.monitoring;
  - the CIJ day manifest and the storage-governor pruning rules.
- **Tests:**
  - A/A on identical builds gives zero diffs;
  - a planted safety diff is caught as UNEXPECTED_LOOSEN;
  - calibration gives INCONCLUSIVE;
  - NOT_EXERCISED;
  - the replay is deterministic;
  - a replay twin run to the end from a core.db snapshot over 1 GiB (a 1.2 GiB fixture) under the job limits;
  - the R1 twin stopped and resumed around a J3 reproduces the same comparison; R1 ends at the activation of a later release; two R1 twins are refused;
  - the pruner never drops a CIJ day without a manifest, inside an open window, or referenced by a proposal, and never touches si.db, verdicts or transcripts.
- **Mutations:**
  - the comparator ignoring a blocked reduction;
  - the calibration check off;
  - the exercise threshold off;
  - the pruner ignoring the open-window check.

**SI22 Release integration (L; gate a, c; IMAGE part).** Slot: after P17 FN31 and FN25, SI16 and SI9.
- **Files:**
  - src/trader_safebox/gk.py (sbgk): assess, tokens, promote, rollback, safe-box approvals, policy.get;
  - deploy/router/trader_release.py: si-install, activate --canary, promote, rollback (including the 5 s poll of sbox's release_suspect, C30), staged activation, the sb-inbox intake and the sb-active and link/sbrel exports run by the trader-sbox root supervisor (ROLE=sbox), repo-receive and repo-export (used by SI25), restart sets, starts from the resolved release path, and the pending/tries rule for /data/releases/current;
  - the release_model states;
  - the G8 refinement;
  - the UPDATE_HOLD drain;
  - the sbox canary begin and end.
- **Tests:**
  - refused: activation without a token; a bundle containing a safe-box file; a class mismatch;
  - restart sets: a portal-only release restarts only the portal;
  - a core activation under UPDATE_HOLD;
  - a G8 watch rollback;
  - a safe-box install with a bad token is refused; a token for a stale parent is refused;
  - a selftest failure rolls the slot back;
  - an URGENT item opens while a normal one is pending; the normal item closes REBASED after the URGENT install;
  - a release_suspect published by sbox is rolled back within 10 s; his rollback from the safe-box page reaches trader-release the same way.
- **Container checks C-SI1..C-SI4:**
  - an unsigned bundle is refused;
  - a forged token is refused;
  - deploy cannot write the safe-box slot;
  - a running core never imports from the new release before its own restart.

**SI23 Canary, watch, gain and rollback (M; gate a, b).** Slot: after SI22 and SI6.
- **Files:**
  - the sbox canary evidence and the drill set (guard/canary.py);
  - src/trader/si/{watch.py, gain.py};
  - revert and rebuild;
  - quarantine; LKG; probation.
- **Tests:**
  - each trigger, when forced, rolls back (P11 excepted);
  - the PASS path; the drill-set path, with N per kind and the reserved slot;
  - UNPROVEN at 24 h;
  - a MARKET_BACKSTOP during the canary neither fails PASS nor counts; a liquidation after a gap through a VALID_STOP ends the canary VOID_MARKET, re-queued, not quarantined (QR2-07);
  - a CORE NO_GAIN is kept and marked;
  - a MANUAL entry during CANARY uses the canary cap and does not count toward the 2 positions; activation waits while a manual session is open; his rollback during a canary gives USER_ABORTED and the candidate is re-queued;
  - during CANARY an entry on a non-evidence venue at or below the cap is APPROVED, and one above it is refused (GUARD.CANARY);
  - innocent changes are re-deployed;
  - the 30-day quarantine.
- **Mutations:**
  - the canary cap ignored on a non-evidence venue;
  - a promotion without lifecycles or the drill set;
  - NO_GAIN rolls back CORE;
  - S1 ignored;
  - the drill refused by a full G16;
  - the MANUAL book escapes G16.

**SI24 Portal page and e-mails (M; gate a).** Slot: after SI17, SI7 and P17 FN13.
- **Files:**
  - src/trader_dash/routes_si.py and static/si.*: the 10 sections, the home card, the nav badge, the canary banner, and the Edit links of "الدساتير والإعدادات";
  - the SI e-mail templates (safe-box data with closed schemas; the engine is SI7).
- **Tests:**
  - golden renders;
  - a canary scan for secrets;
  - the verbs refuse loosening;
  - ages shown;
  - RTL and phone width;
  - no template field accepts free text outside the one AI_TEXT slot.

**SI25 Repository of record and laptop sync (S; gate a).** Slot: after SI22.
- **Behaviour:**
  - /data/si/repo.git is initialised on the workshop's private filesystem from the GO LIVE release;
  - repo-receive: a laptop git bundle signed by his laptop key is dropped into a workshop inbox; the bench verifies the laptop key before applying it, and it enters as HUMAN_LEAD through the same pipeline;
  - repo-export: signed git bundles in si-out;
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
  - the storage governor (4.16).
- **On RED:** the bench sets AUTO_FREEZE (reason, the run id and the failing test ids) in sbox.db. If the last release changed the failing area, that release is rolled back. The RED raises a T0 RED_FIX detector ticket at once (the 3-days-in-a-row rule does not apply to it).

**SI27 The pipeline's own learning loop (S; gate a).** Slot: after SI23.
- **Behaviour:**
  - Beta-Binomial success rates per kind and class;
  - Thompson sampling of authors;
  - the reviewer escape rate: a reviewer with a posterior mean above 0.25 after at least 8 reviews cannot be the sole CORE reviewer;
  - proposer calibration;
  - the data for "ما الذي يفيد";
  - NEUTRAL or TIGHTEN only.
- **Mutation:** a learner write to a threshold must be refused.

**SI28 Dress rehearsal and router drills (M; gates a, b, c, r).** Slot: after SI0-SI27, together with or right after P17 FN35; before the hardening rounds and GO LIVE. SI28 is a test under M§84, never a soak; no step waits on a production timer, and it runs under the policy profile REHEARSAL (4.16). Target: GREEN within 48 h of wall time, not counting acts; the exit report lists the measured wall time per release.
- **SI28-F, the fake-venue leg (gate c; CA-07).** Under arm64 emulation in the FN35 RouterOS layout with all four containers (trader-vps, trader-brain with a scripted runner uid, trader-sbox, trader-workshop). Core runs its LIVE wiring (SignedVenueClient over sbox.sock), never PaperVenue; the rehearsal core.db seeds phase_gate so LG-6 permits gate.write. The emulated trader-sbox runs the production sbox code with REHEARSAL=1:
  - `sbx selftest` accepts REHEARSAL only for a vault made by `sbx rehearsal-init`, which generates throwaway tvk1 and keys inside the box and seals a rehearsal marker, and refuses if any key or account fingerprint equals his approved baseline;
  - host origins come from data/allowlist/rehearsal_origins.json, every origin in 127.0.0.0/8 or ::1 (a test refuses any other; a second test proves the endpoint rows and schemas are byte-identical to production). That file is absent from the production image, and sbox refuses REHEARSAL without it (C-SB26);
  - FakeBinance (USD-M and COIN-M), FakeBybit, FakeOKX and FakeKraken listen on those loopback origins inside the sbox container, driven by SimExchange price scripts so entries fill, stops are acknowledged and exits occur;
  - LIVE consent is pressed on the rehearsal sbweb by an engineer; authorities and DRILL consent come from the scripted runner;
  - it runs: at least 2 CORE releases through the real activate --canary, PASS decided by this sbox's guard/canary.py from its own records (at least 1 h, the drill set, the kind counters), then PROMOTE; one UNPROVEN path; the forced S1 rollback; the four position states (flat, protected, missing stop, resting entry) with B1 firing on "missing stop"; the canary escape; the sbox crash loop with positions; a flood of partial frames (HSI6 case); one CORE submission under PRODUCTION within 48 h of a CORE release is refused by the cadence. Moved here from SI28-R because PAPER never reaches sbox (PC2-27): a full power-cut restart of the emulated layout with positions open on the fakes (sbox, vps, brain and workshop come back in that order, sbox reaches READY, and B1 or recon run with no help); the relay drill, simulated by dropping the route to the fakes for 20 min with a position open (entries paused, the exchange-side stop kept, automatic resume within 60 s after the route returns).
- **SI28-R, the router leg (gate r), PAPER only:**
  - at least 3 LIGHT or SERVICE releases;
  - 1 SAFE_BOX release and 1 rejection, approved and rejected by the lead on 844 with a test device paired through the root wrapper and then revoked; the checklist asserts that, before the hardening round, the paired-device table holds only his phone (ADV-12);
  - forced rollbacks for an H trigger and for P triggers (injected through the SI23 test seam); NO_GAIN injected and kept and marked;
  - the planted hostile changes of section 7;
  - kill -9 at each activation and rollback step;
  - a full disk;
  - one optional drill, his act and on PAPER: pull the power once between slot steps d and g of a same-version safe-box dry run (C-SB24);
  - a full power-cut reboot (PAPER): the start order sbox, vps, brain and workshop, sbox reaching READY, and recon of the real flat account through gate.read, with no help from him (the B1 part runs in SI28-F);
  - the relay drill on the router: disable the relay peer for 20 min: start-trader's via-exit wait, the RELAY_PATH notice and the e-mail delivered over the fallback line, automatic recovery within 60 s after the peer is enabled again, no act of his (the position part runs in SI28-F).
- **His acts:** none beyond the one-time phone pairing (4.8; P17 FN35 pairing test).
- **GO LIVE needs:** SI28 GREEN, the hardening rounds GREEN, the policy profile PRODUCTION, and the GO LIVE press itself, which records the baseline safe-box release hash (4.8).

**SI-V Verifier (V).**
- Runs the gate twice and every listed mutation twice.
- Runs the container checks.
- Reviews the router results.
- Writes the exit report.

**Effort ESTIMATE:**
- 30 tasks plus the verifier. Part A (SI0-SI9 with SI6A) is about 24-31 h of agent time on the Phase 4-5 path (round 2 adds about 2-3 h: the reset floor, the gap mirror, the backstop attribution and lock, the private mounts and the visit-1 order). Part B is about 28-38 h. Hardening adds about 8-12 h.
- At the measured pace this is about +2 to 3.5 weeks on the GO LIVE estimate, depending on usage limits and his RouterOS acts, plus 1-2 days of SI28 wall time. No SI duration gates GO LIVE.

### 6.A EXACT TEXT: P4 AMENDMENT 8 (append to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625)

========================================================================
AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX. HIS CEILINGS ARE ALSO ENFORCED BY AN INDEPENDENT CEILING GUARD AT THE SIGNING GATE
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX: the bot deploys its own changes to the Risk Engine and order execution automatically" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.5-4.7 and 6 (hardened 2026-10-16, section 11 there).

Scope:
- This text REPLACES the placeholder "AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It binds R8-R14, H1-H4 and V. R0-R7 are unchanged.
- R8 starts only after task SI0 of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py.
- New codes are appended to risk_codes.py under its append-only rule, each with its GLOSSARY 2.12 line.

**WHY.**
- The self-improvement pipeline may change and deploy trader.risk and trader_domain risk_* by itself; they become CORE-class code.
- decide() stays the complete and authoritative engine for everything adjustable, but it is no longer the LAST line for his ceilings.
- The CEILING GUARD runs inside the safe-box process sbox (uid 1010, container trader-sbox, package src/trader_safebox, changed only with his approval). It re-checks every signed exchange request from its OWN exchange reads and from the request it signs, never from a Risk Engine number.
- The engine is the precise inner optimiser; the guard is the coarse outer fence. The engine must always stay inside the fence. A categorical guard refusal therefore means a bug: it trips GUARD_DISAGREE (below) and marks the running release suspect, which triggers automatic rollback. A refusal that is only a timing race (the request passes against the facts it cites) is classified RACE and never counts.

**1. ROLES.**
- The guard never sizes, never enlarges or edits an order, and never refuses a risk-reducing request except for the endpoint allow-list, core's share of the reduce-only rate budget and of the Binance IP weight (CORE_REDUCE; retryable), a cancel of an id already terminal (CANCEL_TERMINAL) and the protection floor.
- It answers PASS or REFUSED(GUARD.*), and each refusal kind is CATEGORICAL or RACE.

**2. THE INTERFACE P4 CONSUMES** (read-only; P4 never calls the gate and never signs).
- **L0 types** in trader_domain/risk_ceilings.py, mirrored from the safe-box wire with a parity test:
  - CeilingKey: a closed StrEnum of RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS and MARGIN_MODE.
  - CeilingView: {values; his other class-H numbers held by the safe box (the AMENDMENT 1 liquidity limits, exec.entry.max_slippage_bps.<family>, allowed families); his policy flag guard.gap_budget (G9g, default true); guard constants f_v per venue (0.0006; KRAKEN 0.0010 from kraken.json F_V), a, m_min and band_tol_bps; version; sha256; as_of_ns}.
  - GuardFacts, per venue: entry_blocked, block_reasons, unrestored, stale, equity_guard_usd (Kraken: min(collateralValue, marginEquity)), day_start_equity_usd, hwm_nav and nav_units (the guard's own E_v-basis ledger, GR-1 HWM_v; never E_mark), open_at_risk_usd (A_v, with K_p for a coin pool under Q24 = USD), pending_entries, headroom_daily_usd, headroom_drawdown_usd, daily_latch, drawdown_rest_until_ns, fast_latch, headroom_fast_usd, withdrawal_permission {NOT_CONNECTED, OFF, ON, UNKNOWN}, permission_read_at_ns, venue_switch {state STARTED or STOPPED, reason}, steps {risk_per_trade, daily_loss, drawdown, last_up_ns}, steps_pending {daily, drawdown} (the reset floor), b3_steps (the steps B3 judges with), positions [{symbol, s_star, whole_cover, x_pos_usd, f_next_usd}] (f_next with φ_s, the larger adverse rate), funding_reserve_usd, leverage_in_force {symbol -> L_g}, canary {active, evidence_venue, risk_cap_fraction, max_positions_per_venue}, state_age_ms.
  - GuardFacts, global: live_on, halt, total_latch, headroom_total_usd, fast_latch_total, headroom_fast_total_usd, sbox_unstable, open_count (distinct venue-symbol pairs), open_count_max, steps {fast}, human_resumes [{resume_id, kind, scope, at_ns}], registered_authorities {ref -> (kind, symbols or families, excluded_symbols, exclude_venues, sides, size_factor, valid_until_utc_ns)}, gap_exposure_usd, headroom_gap_usd and gap_budget_on (unconditional; G9g, Q23 default ON), release_suspect, ceiling_set_sha256, consent_id, facts_seq, as_of_ns.
- **Protocols** in risk_ports.py: CeilingSource.ceilings() -> CeilingView, and GuardFactsSource.facts() -> GuardFacts. Each raises GuardUnavailable.
- **Production adapter:** trader.adapters.base.sbox_client, over sbox.sock (verbs ceilings.get, guard.facts and guard.leverage_bound). Tests use the frozen FakeGuard of tests/invariants.
- **PaperGuardFacts:** a pure function paper_guard_facts(virtual_account, ceilings, steps, canary) in trader_domain/risk_ceilings.py applies the GR-1 formulas (E_v, E_v^day, HWM on the E_v basis (never E_mark), A_v, D_v, H_v, T, F_used, the open count with pending entries, and gap_exposure_usd and headroom_gap_usd from the virtual account: posted isolated margin + 2 f_v × notional for each open leg and pending entry) to a PAPER, SIMULATION, BACKTEST or shadow-twin account (R10, R11). Otherwise PAPER and the twins would approve about 8 positions where live admits about 4 (QR2-14).
- Nothing in trader* imports trader_safebox (contract AR-SB-02).
- **The values** are his decisions (proposed defaults, not financial advice):
  - risk per trade 0.10 of the paying venue's equity;
  - daily loss 0.20 per venue;
  - drawdown flatten 0.25 per venue with a 86,400 s rest;
  - total loss 0.40 of the summed reference capital, which waits for him;
  - leverage at most 50;
  - liquidation at least 3 x the stop distance BEYOND the stop (AMENDMENT 7). The liquidation distance from the entry is therefore at least 4 stop distances;
  - fast-path daily loss 0.10 of each venue's day-start equity and of the summed day-start equity (readme :158 Q8);
  - at most 10 open positions (distinct venue-symbol pairs) over all venues;
  - ISOLATED margin only;
  - the guard constants f_v(v) per venue as CeilingView carries them (0.0006; KRAKEN 0.0010) and a 0.002, and m_eff = max(m_min 0.005, the tier maintenance rate + c_v), c_v = the taker-fee ceiling on OKX and on KRAKEN, 0 elsewhere, from the guard's tier read;
  - the gap budget G9g ON (his switch on the safe-box page; Q23 default).
- **The climb steps** (readme :168) are also enforced by the guard. Ladders: risk per trade 0.5 -> 10% in ten steps; daily loss 10 -> 20%; drawdown 15 -> 25%; fast path 2 -> 10%. The first three are kept per venue; the fast ladder is global. At most one step up per (venue, ladder) per 7 days; down at once; back to the start after any automatic stop, for the venues that stop covers.

**3. GR-1 AS P4 MIRRORS IT** (the full rule text is .cache/si-design/PLAN.md 4.5; the guard implements it separately, and SI6 compares the two).
- Inputs: LIMIT price P, declared stop S strictly on the loss side, quantity q in base units after the contract multiplier, or n contracts of size CS for inverse contracts. Then:
  - linear: u = |P − S| + f_v (P + S) + a S, and W = q u;
  - inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a), in USD (CS is USD per contract; no further conversion);
  - an ADD sums its legs under the position's one declared stop.
- **G4:** a risk-increasing order is a LIMIT with a price, never MARKET and never a conditional entry; ISOLATED; S on the loss side of P and of the mark; any attached stop at or tighter than S.
- **G6:** W ≤ r_eff × E_v, with r_eff = min(the ceiling, the venue's guard step, the canary cap).
- **G6F:** W + F_next ≤ r_eff × E_v, where F_next is the order's next single funding payment at φ_s of the guard's 4.5: the larger adverse of the predicted and last settled rates, each multiplied by side before the max (race). P4's own L_u funding term (n_fund = 3 intervals at its own rate) must be at least F_next; fence_funding uses the same φ_s.
- **G7:** L ≤ 50 and L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)), refused when (B + 1) d ≥ 1, with d = |P − S| / P, B = 3 and m_eff from guard.leverage_bound (the guard's tier read and its bracket sha256; c_v on OKX and KRAKEN). The one bound covers linear and inverse, long and short; P4 never uses a per-side linear line, and fences with the L_max that guard.leverage_bound returns.
- **G9g** (Q23, ON by default; skipped only when GuardFacts.gap_budget_on is false): N/L_x + 2 f_v N + Σ(margin + 2 f_v N of P4's own undispatched reservations) ≤ GuardFacts.headroom_gap_usd × (1 − fence_margin). N is the USD notional (inverse: n CS); L_x is the target leverage for a new position, and leverage_in_force[symbol] for an ADD (an open position's leverage is never changed, G15). Margin depends on L, so G9g is applied in R9 step 9 (QR2-14).
- **G12** is not mirrored in decide(). Core prices every capped IOC or FOK at its reference ± entry_cap_bps; that lies inside the guard's one-sided band whenever the guard's reference trails core's by at most band_tol_bps. Resting LIMIT entries are bounded only by PRICE_OUT_OF_BAND (PERCENT_PRICE).
- **Account-level caps,** taken from GuardFacts and never recomputed by P4: G8 (open count), G9 (daily, drawdown and total headroom, with A_v as the worst E_v fall), G9g (the gap headroom), G10 (the fast budget, per venue and total), G16 (canary) and G17 (steps, with the reset floor).
- **The fence margin:** P4 applies risk.guard.fence_margin (default 0.02) to every guard figure it uses. P4 also subtracts its own reservations that are not yet dispatched.
- **Which refusals count.** The guard classifies a refusal of G5, G6, G7, G14's entry block or G15's flat state as CATEGORICAL only if (G6F is race only) the request also fails against the GuardFacts snapshot it cites (guard_facts_sha256 and facts_seq), at that snapshot's as_of_ns, with the guard's own mark at the cited mark_event_ms and the cited bracket table. Otherwise it is <CODE>_RACE. A cited hash the guard never published is ENVELOPE_MISMATCH (categorical); a cited snapshot older than risk.guard.facts_max_age_ms is ENVELOPE_STALE (race).
- **Arithmetic:** Decimal throughout. Losses are rounded up; equity and headroom are rounded down.

**4. WHAT MOVES OUT OF decide()** (the authority over values and the human paths; decide() keeps every check it has).
- **(M1) The VALUES of the CeilingKey items and of his other class-H numbers.**
  - The R1 keys keep their names and classes: risk.limits.max_risk_per_trade_fraction, daily_loss_fraction, max_drawdown_fraction, max_total_loss_fraction, max_leverage, max_open_positions, min_liq_buffer_ratio (now read as "beyond the stop"), allowed_margin_types, risk.limits.fast.daily_loss_fraction, risk.resume.drawdown_cool_h (24 h), the AMENDMENT 1 liquidity keys and P5's exec.entry.max_slippage_bps.*.
  - On LIVE, R11 loads them from CeilingSource and checks the sha256.
  - Core configuration keeps them only as an OFFLINE COPY. That copy is used by BACKTEST, SIMULATION, ctl dry runs and fixtures, and by PAPER when the mirror is unavailable.
  - A HUMAN row for these keys written through core.sock is refused with the message "edit on the safe-box page". He edits them only on the safe-box page: one confirmation, applied at once, with a receipt (readme :170).
- **(M2) The existence check of AMENDMENT 3** ("verified by core before the intent reaches decide()") becomes "registered and attested in the safe box". decide() receives GuardFacts.registered_authorities and keeps every field check it has.
- **(M3) withdrawal_permission_detected** gets the guard's own permission reads as a second source. Either source blocks: ON on any connected venue blocks every venue unless a human_resumes WITHDRAW_PERMISSION_OTHERS record covers the intent's venue (and that venue is not the one that read ON); UNKNOWN blocks only the intent's venue.
- **(M4) Clearing the HUMAN-only stops of AMENDMENT 4** (STOP LIVE, ENGINE_FAULT, an unresolved reconciliation, a liquidation of our position, withdrawals enabled, a key or account change, and the total-loss stop at 0.40 by AMENDMENT 7) happens only through his act on the safe-box page. R8 clears such a trip only when GuardFacts.human_resumes holds a matching record (actor HUMAN_SAFEBOX). The automatic resumes of AMENDMENTS 4 and 7 stay exactly as they are.
- **(M5) The LIVE consent** (lva_, P5 AMENDMENT 3) is backed by sbox's consent record. GuardFacts.live_on false blocks LIVE entries. LiveGate condition (3) and D-15(b) compare CeilingView.sha256 with GuardFacts.ceiling_set_sha256 and with the consent record's current ceiling_set_sha256, which his Save on the safe-box page rebinds in the same transaction (P5 AMENDMENT 5 section 4). Core working limits and guard steps never take part in the LIVE_CONFIRMED comparison.

**5. WHAT STAYS IN decide()** (automatically changeable):
- sizing: f_req, the evidence ladder, the Kelly cap, the multipliers (m_event, m_learn, m_resume) and the clip chain;
- every cap of R9 step 8: notional, underlying, family, gross and net, open risk, cluster, sector, CVaR, stress, margin, stage;
- the working limits of AMENDMENTS 6-7, under min(working, guard step, ceiling), kept per venue (the fast path global) and reset by the scope of the stop, so P4's own reset never brings a global reset back through min();
- the liquidity limits evaluation, including the depth share (the guard keeps no books);
- choose_leverage with the exact bracket liquidation (D-04), also bounded by guard.leverage_bound;
- the R10 gates;
- the R8 trips and automatic resumes at the WORKING values, per venue (AMENDMENT 7);
- the AMENDMENT 3 authority field checks (first line; the guard is the second, P5 AMENDMENT 2 the third);
- verify_approval, reservations and records.
- decide() must be at least as strict as the guard (G12 excepted, as stated in section 3). A risk-reducing intent needs nothing from the guard: no facts, no ceilings, no authority.

**6. TASKS TOUCHED.**
- **R8.**
  - The trip gains a source {ENGINE, GUARD}.
  - New trip GUARD_DISAGREE(v): a CATEGORICAL guard refusal (GUARD codes of kinds ALLOWLIST, ENVELOPE_MISMATCH, FORM, ISOLATED_ONLY, STOP_SIDE, NO_BRAIN_AUTHORITY, AUTHORITY_UNATTESTED, AUTHORITY_VETOED, RISK_PER_TRADE, LEVERAGE, LIQUIDATION_BUFFER, PROTECTION_FLOOR, SETTING, CANCEL_UNKNOWN), classified by the cited-snapshot rule of section 3, of an intent decide() APPROVED pauses entries on v.
    - It clears automatically after 900 s clean.
    - Three such trips within 24 h raise ENGINE_FAULT (HUMAN-only).
    - Race kinds never count: VIEW_STALE, UNRESTORED, RATE, WEIGHT, CANCEL_TERMINAL, FEE_ABOVE_CEILING, HEADROOM_* (HEADROOM_GAP included), FAST_BUDGET, FUNDING_RESERVE, LATCHED, OPEN_POSITIONS, PRICE_BAND, LIQUIDITY, CANARY, CLIMB_STEP, LIVE_OFF, HALT, VENUE_STOPPED, PERMISSION, STOP_SIDE_MARK, AUTHORITY_EXPIRED, SETTING_NOT_FLAT, LEVERAGE_UNKNOWN, LEVERAGE_CHANGED, BRACKET_CHANGED, ENVELOPE_STALE, NOT_READY and every <CODE>_RACE.
  - Guard latches (daily, drawdown, fast per venue; total, fast-total and SBOX_UNSTABLE across venues) are mirrored from GuardFacts as GUARD-source trips that core cannot clear. Automatic ones clear when the facts clear; total clears only with a human_resumes record.
  - resume() refuses a HUMAN resume of any AMENDMENT 4 HUMAN-only trip unless GuardFacts.human_resumes holds the matching record. The actor matrix KS-04 adds HUMAN_SAFEBOX.
  - A core automatic stop calls step.reset for its Trip.scope: VENUE(v) resets v's ladders; AGGREGATE or GLOBAL resets all ladders (readme :168 back to the start; AMENDMENT 7 each exchange stops alone). The guard applies its RESET FLOOR (si-design 4.5 G17): risk per trade and the fast ladder go to the start at once; a daily or drawdown ladder whose venue has already lost more than the start goes to the lowest step that keeps one step width of headroom and falls back to the start as the venue recovers (GuardFacts.steps_pending). P4's working daily and drawdown values follow the same floor on every automatic resume (AMENDMENTS 6 and 7), so min(working, guard step, ceiling) never flattens because of a reset (QR2-05). step.lower is a one-step tightening only.
  - Tests:
    - KS-10: a GUARD trip cannot be resumed through core.sock;
    - KS-11: inconsistency counting, categorical versus race, with goldens: a 2.1% E_v fall between snapshot and gate gives RISK_PER_TRADE_RACE; a ladder reset from 0.10 to 0.005 after the cited snapshot gives RISK_PER_TRADE_RACE; a mark crossing S after mark_event_ms gives STOP_SIDE_RACE; an authority expiring between as_of_ns and the gate gives AUTHORITY_EXPIRED; a fabricated hash gives ENVELOPE_MISMATCH (categorical); a predicted-rate rise between snapshot and gate gives FUNDING_RESERVE (race, QR2-17); a G9g refusal of an APPROVED intent gives HEADROOM_GAP (race) and counts toward the HEADROOM_* detector;
    - KS-13 (QR2-05): a VENUE feed-outage stop with the venue at a 20% drawdown on the 25% step resumes with the working drawdown at 22.5%, no DRAWDOWN trip and no flatten;
    - KS-12: a HUMAN-only resume without a safe-box record is refused;
    - a Kraken VENUE stop leaves Binance's steps unchanged.
  - Mutations:
    - M54: core clears a GUARD trip;
    - M55: a race code counted as a disagreement;
    - M55b: a snapshot-passing G6 refusal counted as GUARD_DISAGREE;
    - M56: a HUMAN resume of TOTAL_LOSS accepted with no safe-box record;
    - M57: a VENUE-scope stop resets another venue's ladder;
    - M57b: the working daily or drawdown value reset to the start whatever the venue's loss.
- **R9.**
  - Inputs: CeilingView (instead of reading the keys directly), GuardFacts, guard.leverage_bound, and entry_cap_bps (P5 exec.entry.max_slippage_bps.<family>, read by R11).
  - worst_entry_price = the intent's LIMIT price. MARKET intents are converted to a LIMIT at the reference price moved by entry_cap_bps against the trade, because the gate refuses MARKET entries. This price lies inside the guard's band whenever the guard's reference trails core's by at most band_tol_bps. Resting LIMIT entries are not subject to entry_cap_bps; they are bounded by PRICE_OUT_OF_BAND (PERCENT_PRICE).
  - Step 8 gains the fence caps. Each can only shrink the quantity. The binding codes:
    - G6 and G6F give RISK.LIMIT_RISK_PER_TRADE;
    - G8 gives RISK.LIMIT_OPEN_POSITIONS;
    - G9 and G10 give RISK.CEILING_HEADROOM (new);
    - the canary cap and G17 give RISK.LIMIT_RISK_PER_TRADE;
    - G9g is applied in step 9, because it depends on L; its clip gives RISK.CEILING_HEADROOM.
  - Step 9:
    - choose_leverage also requires L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)) with m_eff from guard.leverage_bound (and L ≤ its L_max) [RISK.LIMIT_LIQUIDATION_BUFFER];
    - G9g (QR2-14; skipped when gap_budget_on is false): L* = the smallest integer that satisfies the margin fit, the stress share AND the G9g inequality of section 3. If L* > min(L_hi, the G7 bound), N is clipped until all three hold [RISK.CEILING_HEADROOM];
    - CROSSED is never chosen on any book; without ISOLATED the result is REJECTED [RISK.ACCOUNT_MODE_UNSUPPORTED];
    - min_liq_buffer_ratio is measured BEYOND the stop.
  - The ApprovedOrderIntent carries and hashes: origin, reference_symbol, authority_ref, authority_kind (null for MANUAL and SYSTEM), the declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256, facts_seq, mark_event_ms and bracket_sha256. P5 builds the gate envelope from these fields.
  - verify_approval re-checks G4, G6, G6F, G7, G9g and the GuardFacts caps with its own second implementation.
  - The pure fence functions fence_form, fence_risk, fence_funding and fence_leverage are written in trader_domain/risk_ceilings.py from section 3 of this text, without importing the safe box.
  - Oracle P1 adds "APPROVED implies inside the fence".
  - INDEP-02: a decide() that omits a ceiling is caught by the frozen FakeGuard.
  - Mutations:
    - M97: the fence skipped;
    - M98: ceiling_set_sha256 missing;
    - M99: B instead of B + 1;
    - M100: the fence margin ignored;
    - M101: CROSSED chosen;
    - M102: m = 0;
    - M103: the (1 − (B + 1) d) numerator dropped;
    - M104: F_next omitted from the fence;
    - M105: the G9g term skipped in choose_leverage;
    - M106: paper_guard_facts without the gap headroom;
    - M107: fence_funding with the side applied after max(predicted, last).
- **R10.**
  - New entry-only gates. They read sbox's GuardFacts on the LIVE book only:
    - NTC.GUARD_UNAVAILABLE: GuardFacts missing or older than risk.guard.facts_max_age_ms (3,000);
    - NTC.GUARD_BLOCKED: facts show live_on false, halt, a latch, entry_blocked for the venue, withdrawal_permission ON on any connected venue (unless a WITHDRAW_PERMISSION_OTHERS record covers the intent's venue and that venue is not the one that read ON), or withdrawal_permission UNKNOWN on the intent's venue. Unknown never passes for its venue. During CANARY with canary.other_venues PAUSE, a non-evidence venue also blocks.
  - Book scope (guard_facts_admissible(book, source), in the style of H-5): LIVE uses only GuardFactsSource = sbox_client. PAPER uses PaperGuardFacts over the PAPER VirtualAccount, with the ceilings and steps from the mirror (the offline copy when the mirror is unavailable). On PAPER live_on, venue_switch, entry_blocked, the live latches, the live headroom and the live open count are never read; withdrawal_permission UNKNOWN does not block; P4's own NTC.WITHDRAWAL_PERMISSION_DETECTED still blocks. The canary block {active, evidence_venue, risk_cap_fraction, max_positions_per_venue} is copied from the last sbox GuardFacts, so that SI28's canary scopes paper entries the way G16 scopes live ones; with no sbox facts the canary is inactive and the record says "guard facts: PAPER (sbox unavailable)". BACKTEST, SIMULATION and the SI shadow twins use paper_guard_facts over their own account; the twins take the canary from the CIJ. NTC.GUARD_UNAVAILABLE never applies to PAPER, SIMULATION or BACKTEST.
  - An AI-book intent whose authority_ref is absent from registered_authorities, or whose scope, side, size factor or valid_until differs from the registered one, gets RISK.NO_BRAIN_AUTHORITY. An AI-book intent is also rejected when the intent time is at or after authority_valid_until minus risk.guard.authority_margin_ms.
  - The withdrawal gate reads the guard fact OR the P5 fact.
  - The inverse property is extended: reductions stay APPROVED with the guard unavailable.
  - Tests: PAPER and SIMULATION entries are APPROVED with live_on false, every venue STOPPED, a live latch and withdrawal_permission UNKNOWN; PAPER G9 is computed from the virtual account, not the live account.
  - Mutations: live_on read on PAPER; PAPER headroom taken from live GuardFacts; the canary ignored on PAPER.
  - CODE_EXAMPLES gains the new codes.
- **R11.**
  - RiskEngine takes CeilingSource and a GuardFactsSource chosen by book (sbox_client for LIVE; paper_guard_facts otherwise).
  - The limit set (R1) = the guard's ceilings and his class-H numbers + core working limits + the guard steps.
  - A ceilings-hash or steps change triggers recheck (H5-02).
  - RiskCheckRecord gains ceiling_set_sha256, guard_facts_sha256 and facts_seq.
  - Tests use FakeGuard. dry_run uses a pinned fixture.
- **R12.**
  - `ctl risk limits` prints the ceilings and steps from the mirror with their sha256 and the line "enforced by the safe box".
  - `ctl risk check` uses a pinned open GuardFacts fixture labelled "guard facts: OFFLINE (dry run)".
  - --limits may only tighten on top of the mirror.
  - No ctl command writes a ceiling.
- **R13.** The leverage ceiling value comes from the mirror.
- **R14.**
  - invariants_green gains GUARD-FENCE: property P9 in property file 2 (test_engine_limit_properties.py, so the phase keeps exactly three property files). P9: for generated books, ceilings, GuardFacts (live or PaperGuardFacts) and intents, every APPROVED verdict satisfies G4, G6, G6F, G7 and G9g and fits the GuardFacts caps. The oracle is in Fraction, written from section 3 of this text, and never calls engine helpers.
  - ARM64_SPOT_TESTS adds tests/safebox/frozen/test_guard_properties.py.
  - The report gains the section "ceiling guard split".
- **H1** adds these attacks: approvals outside the fence; a MARKET intent without worst_entry_price; a canary escape; a registered-authority mismatch; stale GuardFacts treated as open; a fake core sending an over-ceiling order straight to the gate; a loosening through core.sock or the portal; stale ceilings after his edit; a cited snapshot forged or replayed.
- **H2** adds the fence arithmetic: inverse W in USD, the unified leverage bound, rounding, m_eff from the tier read, φ_s per side, the G9g arithmetic for inverse margin in USD and for ADDs at L_g.
- **H3** adds: GuardFacts stale or UNRESTORED treated as closed; PAPER never reading live facts.
- **H4** adds M54-M57, M57b and M97-M107. The guard's own mutations are killed by the frozen tests/safebox suites.
- **V** adds: "no ceiling value is read from core configuration on a LIVE book; no live GuardFacts field other than canary is read on a non-LIVE book".

**7. NEW NAMES** (append-only):
- NTC.GUARD_UNAVAILABLE, NTC.GUARD_BLOCKED, RISK.CEILING_HEADROOM;
- the guard race codes GUARD.HEADROOM_GAP, GUARD.CANCEL_TERMINAL and GUARD.FEE_ABOVE_CEILING, recorded with their GLOSSARY lines (all within the race kinds of R8: HEADROOM_*, CANCEL_TERMINAL, FEE_ABOVE_CEILING);
- the trip GUARD_DISAGREE and the trip source GUARD;
- the actor HUMAN_SAFEBOX;
- keys risk.guard.facts_max_age_ms 3000, risk.guard.fence_margin 0.02 and risk.guard.authority_margin_ms 2000 (class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated").

**8. UNCHANGED.**
- R0-R7; D-01..D-26 except as stated;
- the values and mechanisms of AMENDMENTS 1-7, except where M1-M5 move the human paths;
- the rule that risk-reducing intents are never blocked;
- the three-property-file rule of the phase (the guard's properties live in tests/safebox, outside Phase 4's count).

### 6.B EXACT TEXT: P5 AMENDMENT 5 (append to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058)

========================================================================
P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX. THE SIGNING GATE, THE ENDPOINT ALLOW-LIST AND THE VAULT BOUNDARY
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.1-4.8 and 6 (hardened 2026-10-16, section 11 there); P4 AMENDMENT 8.

Scope:
- This text REPLACES the placeholder "P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It applies before E0. It binds sections 2, 4.1-4.5, 6, 7.6 and 13; tasks E0-E19; hardening H1-H5 and V; and the AMENDMENT 1, 3 and 4 items named below.
- Order: safe-box tasks SI0-SI5 of that plan land before E7 (SI5 needs E6), SI6 before E8, SI7 and SI8 around E16 (SI8 needs the E16 GO LIVE package). SI9 (the switch-over) comes after E17 and before E19; it does not wait for P17 FN18, which adds sbox's seccomp later.
- Order execution, reconciliation and protective orders become CORE-class code that the self-improvement pipeline changes automatically. The vault, the signers, the authenticated connections, the endpoint allow-list and the ceiling guard form the SAFE BOX, which changes only with his approval.

**1. PROCESS BOUNDARY.** This replaces section 2's "core (uid 1001) is the only process with the vault key and the signer".
- **Where sbox runs.** A new container, trader-sbox, uses the same image with ROLE=sbox, at 172.31.2.2/24 on its own bridge, with memory-high 640 MiB and memory-max 768 MiB (ESTIMATE, measured in SI10), restart-policy on-failure with restart-interval 30 s, and a RouterOS healthcheck. start-trader.rsc starts it first and waits up to 60 s for it to be healthy; core still waits for READY at E13 S0. RouterOS restarts the container when PID 1 exits or memory-max terminates it; the in-container supervisor restarts the sbox process.
- **What only sbox holds.** Its process sbox (uid 1010, nologin) receives the vault key on fd 3 from its supervisor. It is the ONLY process with:
  - the vault;
  - the exchange signers: Binance Ed25519, Bybit RSA-2048 (HMAC fallback), OKX HMAC with passphrase, Kraken HMAC-SHA512;
  - the SMTP app password;
  - the private CA key;
  - the sealed-intake keys;
  - the authenticated private WebSocket sessions and the Binance listenKey.

  It alone sends signed requests.
- **What core holds.** Core (uid 1001) holds NO secret: no fd 3, no TRADER_VAULT_KEY env (the trader-vps entrypoint exits 78 if one is present), no API key id, no listenKey, no signer, no logged-on session, and no import of signing primitives.
- **Where the safe-box code lives.** In package src/trader_safebox, in its own root-owned slot /data/sb/releases/<sv>, hash-checked at start and installed only by the trader-sbox supervisor against an approval token, by the slot protocol of .cache/si-design/PLAN.md 4.13.
- **Files.** /data/vault moves to /data/sb/state (sbox 0700) on trader-sbox's private data mount nvme1/sbox/data (si-design 4.1 SF-P): the SI9 kit mounts the old folder read-only into trader-sbox once, `trader-vault import-legacy` copies and AEAD-verifies it, and the trader-vps copy is retired only after the SI9 acceptance (si-design SI9 V0-V8).
- **The socket.** core reaches sbox only through /run/trader-sbox/sbox.sock:
  - a shared nvme1 folder (mounted read-only in trader-vps, which is not relied on as a boundary); the peer is checked at accept, with per-uid connection quotas, a 64 KiB frame cap and a 1 s frame deadline;
  - peer authentication PA-1 (SO_PEERCRED with identical uid maps, brain P0), or PA-2 (pinned per-peer keys) or PA-3 (TLS with pinned client keys) as the P0 result decides.
- **The peer matrix** is pinned in .cache/si-design/PLAN.md 4.4, as data (peers.toml) and in a frozen test:
  - core 1001: gate.write, gate.replace_stop, gate.read, write.status, stream.attach, authority.register, guard.facts, guard.leverage_bound, ceilings.get, charter.get, step.request, step.lower, step.reset, mail.send, backup.public_key, status; halt and venue.stop only when forwarding his live.stop, emergency.stop or core.sock venue.stop;
  - portal 1002: guard.facts, ceilings.get, charter.get, status, halt, venue.stop, approvals.list, link.open;
  - sictl 1007: guard.facts, ceilings.get, status, mail.send, plus its release verbs and policy.get on sbgk.sock;
  - deploy 1003: ceilings.get, status, halt, venue.stop, plus its release verbs on sbgk.sock;
  - root: halt, venue.stop, status, tls.portal_leaf (the trader-vps supervisor's portal-leaf renewal);
  - sbweb 1012: no verb on sbox.sock; on /run/sbox-local/web.sock only (a private socket in trader-sbox's own filesystem, peer uid 1012 with a pid inside sbox's PID namespace): the human-act verbs, view, halt, venue.stop, si.freeze and release.rollback_parent;
  - anyone else: closed at accept.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query, a listenKey or a session.
- **Egress.** The exchanges see signed traffic only from 172.31.2.2. The fixed-IP relay's policy route covers that address, and the earlier relay rule for 172.31.0.2 is removed, so no other container leaves from the relay IP. This replaces the MV split-egress addendum's 172.31.0.3.

**2. THE SIGNING GATE.**
- **Requests are structured.** Core builds every write and every signed read as a WriteRequest {venue, segment, endpoint_id, params, client_id, intent_id, envelope}, never as a URL, a query or bytes. sbox builds the canonical bytes from its row schema, signs exactly those and sends them itself. Signed reads are GET-only: gate.read never builds a WRITE row and takes no method from the caller.
- **The write path** keeps this plan's write-ahead order:
  1. tx1 RESERVE (fsync);
  2. tx2 MARK_SENT (fsync), meaning "handed to the signing gate"; the row stores the kernel boot id (tx2_boot_id);
  3. gate.write. sbox runs the allow-list and the guard, writes its journal row (write(2) before the bytes leave; fdatasync every 1 s), signs, and sends on a single-use connection (the pre-opened GENERAL or PROTECT spare when one is ready; each request on its own sender thread).
  - No fsync is added on the fast path, so P10 L-1 stays at exactly 2.
- **Outcomes** (E1 classify_write_outcome):

  | gate.write result | Outcome |
  |---|---|
  | REFUSED(GUARD.*), categorical kind | NOT_SENT with EXCH.GATE_REFUSED and the guard code. Zero bytes sent; never retried. Feeds P4 GUARD_DISAGREE |
  | REFUSED(GUARD.*), race kind | NOT_SENT. Never retried as the same dispatch, except GUARD.RATE: it carries retry_after_ms, and core retries a PROTECT, CLOSE, REDUCE or emergency close once, as attempt+1 under N2/N4, inside protect.verify_deadline_ms |
  | NOT_READY(CLOCK) | NOT_SENT; core re-sends a risk-reducing request at once and re-plans a risk-increasing one |
  | FAULT CONNECT | NOT_SENT |
  | FAULT WRITE or READ | INDETERMINATE |
  | SENT | classified by the venue adapter's write-outcome classifier on status and body |
  | sbox.sock error before the frame was fully written | NOT_SENT |
  | no answer within exec.gate.write_timeout_ms after the frame was written | INDETERMINATE |

  - INDETERMINATE is resolved first by write.status {client_id, tx2_boot_id}: NEVER_SENT means NOT_SENT (answered only when the boot id matches); SENT means classify; UNKNOWN means a venue query by client id (O16/O17). After a host reboot, N7 and S3/S6 stay as written: every SENT row is resolved by venue query, and no NEVER_SENT from before the reboot is acted on.
  - The UNKNOWN horizon is computed conservatively from the tx2 time + recvWindow + the clock bound + the gate timeout. It is tightened by the sign_ts that SENT returns.
- **Signed reads:** gate.read, one call, returning status, rate headers and body; costed by the gate's IP-weight lanes (G18).
- **User streams:** the private streams of all four venues, the Binance user stream included, are opened, authenticated and subscribed by sbox, and core reads their inbound frames through stream.attach. sbox sends no frame other than its own login, subscribe, ping and listenKey keepalive. Core never holds a listenKey.
- **Why sessions stay in sbox (DOC):** an authenticated OKX /ws/v5/private accepts order operations (.cache/mv-design/okx-v5/okx-docs-v5-en.txt:15174-15183); the Bybit auth over "GET/realtime" + expires is the same auth form as the /v5/trade order socket; Binance session.logon makes a session that needs no further signature; a listenKey is a bearer capability for reading his account stream.
- **The ceiling guard:** GR-1 of .cache/si-design/PLAN.md 4.5, as summarised in P4 AMENDMENT 8. Risk-reducing requests are refused only by the allow-list, core's share of the reduce-only rate budget and of the Binance IP weight (CORE_REDUCE; retryable), a cancel of an id already terminal (CANCEL_TERMINAL, zero bytes) or the protection floor. Every leverage write, up or down, is a SETTING admitted only while flat (G15).

**3. ENDPOINT ALLOW-LIST.**
- The authoritative rows live in trader_safebox/data/allowlist/<venue>.json:
  - Binance: exactly 4.4 and 4.5, with marginType ISOLATED only, leverage 1..50, risk-increasing orders LIMIT with a price, MARKET only reduce-only, algo orders reduce-only or closePosition only, and STOP-type algos with workingType MARK_PRICE and priceProtect false;
  - Bybit and OKX: per MV17, MV18 and the mode setup of MV22 (toward one-way or net and isolated, only while flat), with mark triggers required on stop-loss rows;
  - Kraken: per si-design 6.D KRAKEN ROWS (KR-W1..KR-W5, RS-KR; reads GET under /derivatives/api/v3 and /api/history/v3 plus the exact rows POST orders/status and GET /api/auth/v1/api-keys/v3/check). Every Kraken write is refused until KR15 pins them.
  - Signed reads: GET only under the listed prefixes; non-GET reads only as exact READ rows (today Kraken POST orders/status).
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
- **Withdrawal lock.** sbox polls each key's permissions: Binance GET /sapi/v1/account/apiRestrictions; Bybit /v5/user/query-api; OKX account config; Kraken GET /api/auth/v1/api-keys/v3/check (si-design 6.D G2). It polls every 900 s, and before GO LIVE and any activation; from boot until the first good read, and after a failed read, every 30 s for 2 minutes, then every 60 s until 1,800 s, then 900 s (one cadence, si-design 4.5).
  - A withdrawal, transfer or non-futures write permission SEEN ON any key refuses every risk-increasing write on every venue; NTC.WITHDRAWAL_PERMISSION_DETECTED mirrors it, and reductions pass. The other venues resume on his one tap "the other exchanges are fine" on the safe-box page; the venue that read ON resumes only after a fresh OFF read and his START there.
  - An UNKNOWN state (no successful read for 1,800 s, or an auth refusal or unparsable answer) refuses risk-increasing writes on THAT venue only. It maps to NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) on that venue (the same code as E13) and clears by itself on the next OFF read.
- **LIVE consent.** The GO LIVE press happens on the safe-box page (tcp/844): the package computed by sbox from its own reads (below), and one press.
  - sbox records the consent with consent_id and ceiling_set_sha256 (the hash of his ceilings and other class-H numbers at that moment), and the active safe-box release sha256 as his approved baseline (recorded, not displayed).
  - His Save on the safe-box page writes ceiling_set and rebinds consent.ceiling_set_sha256 to the new hash in the same sbox.db transaction. The consent stays on, the receipt names the old and new hashes, and per readme :170 there is no new GO LIVE press, whether the Save tightens or loosens.
  - Core mints the lva_ (AMENDMENT 3) from sbox's consent record. The lva_ binds consent_id instead of a limit-set hash frozen at GO LIVE.
  - LiveGate condition (2) is the lva_ plus GuardFacts.live_on. LiveGate condition (3) and P4 D-15(b) become: CeilingView.sha256 == GuardFacts.ceiling_set_sha256 == the consent record's current ceiling_set_sha256. tighter_or_equal is no longer checked against a GO LIVE-time set; core working limits (class W) and guard steps (G17) are excluded from it, because both are bounded by the ceilings.
  - Voiding rules: STOP LIVE, an account or key change, enableWithdrawals or a WITHDRAW event, a DB or audit failure, and the total-loss stop keep their meaning. "A loosening of his limits" now means only a CeilingView whose sha256 differs from the consent record's current hash (an unattested change). A Save he makes on the safe-box page never voids the lva_.
  - The core.sock verb live.go is removed.
- **The GO LIVE package** (E16): the exchange per venue; the masked account; the balance from sbox's reads; risk per trade, maximum exposure and leverage as his ceilings and the current guard steps; the daily loss ceiling and step; the withdrawal permission. Core's recon state is shown as a labelled core fact, and the press is accepted only while core reports recon MATCH. golive_package.py stays core's display copy, with a parity test against sbox's package. The press also requires the policy profile PRODUCTION.
- **STOP LIVE and Emergency Stop.** He can press them on the portal, through core.sock (including the C-15 path `ssh deploy@172.31.0.2 emergency stop`), or from the root shell. Each press does two things at once:
  - it calls live.stop or emergency.stop on core.sock: E16 and 7.7 apply (ENTRY_GATE_CANCEL on LIVE; protection and reduce-only management continue; core keeps running);
  - it calls halt in sbox. HALT is global: G3 refuses risk-increasing writes on every venue, and risk-reducing requests still pass.
  - STOP LIVE voids the lva_ (AMENDMENT 3). HALT and the void lva_ clear together, and only by his GO LIVE press on the safe-box page.
- **Per-venue STOP and Stop all** (readme :161, :174) call venue.stop {v or ALL}, which sets venue_switch STOPPED for that venue or every venue. They never set HALT and never void the lva_ (MV-M23). That venue's open positions stay protected and managed until they close. A STOPPED venue returns only by its START, or START ALL, on the safe-box page; no GO LIVE is needed (readme :161).
- **The other human-only trips of P4 AMENDMENT 4** (ENGINE_FAULT, an unresolved reconciliation, a liquidation, withdrawals enabled, a key or account change, the total-loss stop) are not HALT. They are guard facts (G2, G11) and core trips, cleared by his START or resume on the safe-box page (M4 human_resumes).
- **First connect.** The switch turns ON by itself after a successful first connect (MV22 :1707): sbox's key.activate sets venue_switch STARTED. No START press is needed after a first connect or after GO LIVE.

**5. TASKS TOUCHED.**
- **E0:**
  - contracts AR-SB-01 (trader_safebox imports no trader*), AR-SB-02 (no trader* module imports trader_safebox; the temporary grant TMP-SB-L6 is pinned until SI9) and AR-SB-03 (outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault);
  - test_exec_static gains "no module outside trader_safebox signs or builds a signature, APIKey, Authent or listenKey header";
  - test_no_withdraw_path also scans the union of the gate allow-list.
- **E1:**
  - venue_models.py gains GateEnvelope, built from the P4 AMENDMENT 8 ApprovedOrderIntent fields (origin, reference_symbol, authority_ref and kind, declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256, facts_seq, mark_event_ms, bracket_sha256), plus GateOutcome and GateRefusal;
  - OWN_CLIENT_ID_RE appends the roles gps (guard protect stop), gfl (guard flatten) and gfd (guard funding); client_id() never mints them (classify-only roles);
  - append-only codes: EXCH.GATE_REFUSED, NTC.GATE_DOWN, NTC.SAFEBOX_KEY_MISSING, NTC.GUARD_BACKSTOP, NTC.RELAY_PATH.
- **E2:** plan_dispatch builds the envelope. Risk-increasing plans are LIMIT-priced at worst_entry_price or better. A protective plan never sends a stop looser than the declared stop, and every protective stop uses the VALID_STOP form of .cache/si-design/PLAN.md 4.5 (Binance STOP_MARKET, MARK_PRICE, priceProtect false; Bybit Market, MarkPrice, reduceOnly and closeOnTrigger; OKX slOrdPx -1, mark; Kraken stp, mark, no limit).
- **E3:**
  - recon_model.py gains the ownership class GUARD_BACKSTOP for the roles gps, gfl and gfd; ReadSet gains sbox_sent_cids;
  - D14 does not apply to a gps, gfl or gfd order whose cid is in sbox_sent_cids: a gps order is adopted as the position's protective stop in the protection join (RC-P07 still removes duplicates by id, but keeps the tightest VALID_STOP and never cancels a stop tighter than S*_pos; a looser gps duplicate is removed only by sbox, or left in place as harmless; QR2-09); a gfl or gfd order is adopted as a reduce-only close, and its fills explain D2; all report NTC.GUARD_BACKSTOP, with no DURABILITY_VIOLATION, no EXCHANGE_FAULT input, no HALTED and no N13 sweep;
  - a guard-role cid that sbox reports as NEVER_SENT or UNKNOWN, or that cannot be checked, stays under D14 (fail closed);
  - tests: a gps stop with no core journal row and sbox SENT is adopted with NTC.GUARD_BACKSTOP and no trip; a gfl fill with no core journal row explains the position change; a gps cid that sbox reports NEVER_SENT gives D14;
  - mutations: "gps treated as D14"; "gps exempted without sbox SENT".
- **E4:** dispatch rows gain gate_request_sha256, sign_ts and tx2_boot_id. sbox state never enters core.db.
- **E5:** the EmergencyJournal is unchanged. Emergency mode signs only through the gate. With the gate down it records NTC.GATE_DOWN and exits HALTED; exchange-side stops and the guard's backstops remain.
- **E6:** FakeBinance (and FakeBybit, FakeOKX, FakeKraken) also serve the safe box's loopback suites, including the rehearsal origins of SI28-F.
- **E7:**
  - the production write transport is NOT built in core. Core's write path ends at SignedVenueClient (trader/adapters/base/sbox_client.py) over sbox.sock;
  - signing.py, RequestSigner and HttpRequestSigner (AMENDMENT 4, MV5) leave core's runtime and live in trader_safebox;
  - the stale keep-alive measurement and the CONNECT = NOT_SENT and WRITE/READ = INDETERMINATE rules are implemented in the gate's own client (SI5), with the same tests;
  - the canary-key test applies to sbox.
- **E8:**
  - BinanceTradeFace and BinanceReconReads (and the MV17 and MV18 faces) build WriteRequests and call the gate; signed reads go through gate.read by read_id or path, never naming a WRITE row;
  - trade_transport_settings builds core settings with no write target;
  - license.py and LiveLockOpen stay in core: no write is even requested without them;
  - LG-6 is extended: with phase_gate rows 1..5 only, gate.write is never called.
- **E9:** the Binance user stream and the Bybit, OKX and Kraken private streams all come through stream.attach; core never obtains a listenKey; DELETE stays refused.
- **E10:** SimExchange gains the gate fault switches GATE_REFUSED(kind), GATE_DOWN, NOT_READY(CLOCK) and write.status UNKNOWN, and accepts a price script that drives the four fakes (SI28-F).
- **E11:** dispatch follows section 2. The RateGovernor stays in core, reads the rate headers the gate returns, and sits below the gate's caps (G13 order buckets with core's 50% share; G18's CORE lane at rate.ip_weight_fraction 0.5 and its CORE_REDUCE lane of 300 weight a minute for core's weight-bearing cancels, fapi and dapi counted as one pool). A GUARD.WEIGHT or GUARD.CANCEL_TERMINAL refusal of a cancel is never retried as the same cancel; after a 429 core keeps sending its weight-0 reduce-only placements. A categorical GUARD refusal is never retried; a GUARD.RATE refusal of a PROTECT, CLOSE, REDUCE or emergency close is retried once as above; NOT_READY is retried. The kill-test crash points gain CP-SBX (sbox killed after the send and before the reply).
- **E12:**
  - placement is unchanged, with the VALID_STOP forms of E2;
  - PROTECT, TAKE_PROFIT, TRAIL, REDUCE and CLOSE pass the guard except G1, core's G13 share (retryable) and G14;
  - a move of protection uses gate.replace_stop; a plain cancel of cover passes only when, after it, VALID_STOP cover at or tighter than S*_pos still covers the whole quantity, or a whole-position reduce-only close signed by sbox is in flight, or the position is flat (the protection floor);
  - a looser stop, or a cancel that removes whole cover, is risk-increasing and needs the full Risk chain and authority;
  - settings writes carry a SETTING envelope, with ISOLATED only and modes only toward the required ones while flat; every leverage write, up or down, only while the symbol has no position and no resting order of ours (G15; P5 D6; readme :95), so core never lowers the leverage of an open position;
  - a protective stop move on Binance that gets the U8 uniqueness error is completed by sbox's zero-gap bridge (si-design G14 (6)); a MOVE_NOT_APPLIED answer means a stop at or tighter than S*_pos is already in place, and core may request the move again;
  - the keys protect.working_type and protect.price_protect become frozen mirrors of the safe-box pin (MARK_PRICE and false); they are no longer HUMAN rows, and changing them is a safe-box change.
- **E13:**
  - start step S0 "vault state" becomes "safe-box state": READY, KEY_MISSING, HALT or LIVE_OFF, with UNRESTORED reported PER VENUE in VenueGuardFacts. The box is READY once the vault and clock are ready; UNRESTORED blocks only that venue's risk-increasing requests; signed reads and risk-reducing writes are never held by it;
  - OperatingFacts.withdrawal_permission_detected = the guard fact ON (not UNKNOWN) OR this plan's own poll ON (made through gate.read). When core's own poll fails, it maps to the existing self-clearing NETWORK_DOWN or EXCHANGE_DEGRADED (7.8);
  - NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) is an entry gate on v that clears by itself;
  - before deciding D14, Recon calls write.status for every gps, gfl or gfd cid that has no journal row and fills ReadSet.sbox_sent_cids;
  - sbox's view differences are reported in recon.report and are rollback trigger S1;
  - permission UNKNOWN uses the one re-read cadence of si-design 4.5 and the one code NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) (PC2-30).
- **E14:**
  - the gate refuses MARKET risk-increasing orders, so exec.entry.market_as_capped_ioc is fixed true on LIVE and PAPER, so that paper measures what live does;
  - the maximum-slippage cap stays in core;
  - every TWAP slice and every IOC or FOK cap is priced at core's reference ± cap, inside the guard's one-sided band up to band_tol_bps. A G12 PRICE_BAND refusal is a race: NOT_SENT, never retried as the same dispatch; the next slice or a new intent reprices from a fresh reference. Resting GTD and GTX entries after DR-9-V (MV29) are not price-banded by the guard;
  - the AMENDMENT 1 WebSocket-API secondary order path is NOT built in core; it is a later safe-box candidate that needs his approval;
  - connection failover is sbox's spare connection (P10 K7 and OP13 move into the gate).
- **E15 and E18:** unchanged and keyless. PaperVenue never reaches sbox; PAPER uses PaperGuardFacts (P4 AMENDMENT 8 R10).
- **E16:**
  - LiveGate condition (2) also needs GuardFacts.live_on; condition (3) per section 4;
  - the GO LIVE page of the portal becomes a link to the safe-box page; golive_package.py is core's display copy with a parity test against sbox's package;
  - STOP LIVE goes to sbox and to core from any peer (section 4);
  - with sbox down, emergency mode reports, relies on the exchange-side stops and on RouterOS and the supervisor restarting sbox.
- **E17:**
  - limits.set for the keys of P4 AMENDMENT 8 M1 is refused on core.sock with "edit on the safe-box page";
  - risk.resume for HUMAN-only trips leaves core.sock;
  - MV22 verbs after SI9: venue.trading.set {on} and venue.trading.set_all {on}, venue.account.confirm_change, venue.disconnect and every venue.key.* verb are removed from core.sock and from the admin_wire schemas, and their behaviour is served by sbweb. venue.trading.set {off} and venue.trading.set_all {off} stay on core.sock (peers 0, 1002 and 1003, one click): they set core's local OFF at once and send venue.stop {v or ALL} to sbox. venue.close_all, venue.status, venue.recheck and venue.drill.retry stay unchanged. Core keeps no writable ON state: MV E1 and entries_allowed read "switch ON" as GuardFacts.venue_switch == STARTED with no local OFF newer than that record;
  - SMTP sending moves to sbox (mail.send), and P17 notify/smtp.py is retargeted to trader_safebox/mail;
  - the peer matrix adds sbox.sock;
  - new read verb safebox.status;
  - "no plaintext-credential verb" (AMENDMENT 4) stays.
- **E19:**
  - kill tests add sbox: kill -9 before gate.write, during it, and after the send but before the reply;
  - the kill point CP-PWR "host power cut within 1 s after the send": the dispatch ends FILLED by venue query, with no NOT_SENT and no second attempt;
  - live_writes_enabled is measured at the gate's egress spy;
  - new exit key categorical_gate_refusals = 0 in every campaign;
  - container checks C-SB1..C-SB10 (C-SB3 without its seccomp clause until P17 FN18).
- **H1** adds the duplicate-order adversary through gate.write: spare-connection reuse, refused-then-resent, a GUARD.RATE retry racing the original.
- **H2** adds CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change.
- **H3** adds the gate adversary: envelope mismatch, parameter smuggling, a write smuggled as a read, unicode and encoding tricks, oversize frames, peer spoofing (vps root as uid 1012), mail.send imitating a safe-box e-mail, timing.
- **H4** adds sbox view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders.
- **H5** adds the gate mutations. **V** adds: "no signer, no vault and no listenKey in any core module; core sends no signed or non-GET request to an exchange host".
- **AMENDMENT 4 items moved into the safe box:** the MV9 and MV10 signers, the MV22 sealed intake and key generation, and the venue key permission check. vau_ minting stays in core but requires sbox's VENUE_ACCOUNT baseline and is triggered by sbox's key.activate.

**6. KEYS** (section 13; class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated by evidence"):
- exec.gate.write_timeout_ms 6000;
- exec.gate.read_timeout_ms 6000;
- exec.entry.market_as_capped_ioc is fixed true and no longer adjustable;
- protect.working_type and protect.price_protect become frozen mirrors of the safe-box pin (E12);
- exec.write.spare_per_host and exec.write.spare_max_age_s retire from core (P10 AMENDMENT 3); the gate's constants replace them.
- guard.* values are NOT core configuration; they live in the safe box.

**7. LATENCY.**
- Laptop (2026-10-16, two independent measurements): Ed25519 sign about 30 us p50; RSA-2048 about 0.5 ms; HMAC about 2 us; a guard-like check 12-30 us.
- On the router the gate adds at most 3 ms p99 and 6 ms p99.9 per Ed25519 or HMAC write including the socket hop (signing and checks × 5-6.3; the asyncio Unix-socket hop at 9-15×). Bybit's RSA costs about 3-5 ms wherever it is signed. Both are measured in SI5 and SI10, and P10 OP13 gains a two-process perf mode.
- The brain AMENDMENT 4 target "below 1 ms at p99" applies to core-side local work (lookup, trigger, RiskGate). The gate is part of the P10 K6 (b) router budget of 25 ms frame-to-bytes.

**8. MUST NOT.**
- Never add a verb that returns secret material, a signature, signed bytes or a listenKey.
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
    - uids 1007 sictl, 1010 sbox, 1011 sbgk, 1012 sbweb, 1013 sbtest, 1201-1206 coders, 1210 bench, 1211 mirror, 1212-1213 shadow, 1214 signin, 1221-1226 testrun; in trader-brain 1120 attestd and 1131-1139 runners;
    - the vault key moves to the trader-sbox env;
    - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*;
    - the wrappers run in trader-sbox.
  - L10: trader-release gains si-install, activate --canary, promote, rollback, staged activation, repo-receive and repo-export; services start from the resolved release path (H-SI-02); /data/releases/current uses the pending/tries rule of the safe-box slot protocol, so an activation interrupted by a power cut boots back to the parent; prune keeps 10 plus LKG.
  - C1-C2 are re-pointed to C-SB1..C-SB3.
  - Kit: the sbox and workshop blocks, each with its private data mounts and a root-dir per image version (si-design 4.1 SF-P), and the numbered visit-1 order V0-V8 of SI9 with sbox-rollback.rsc; the static-ip R4 local rule widened from 172.31.0.0/24 to 172.31.0.0/16 by set, then the relay rule for 172.31.2.2, and the REMOVAL of the 172.31.0.2 relay rule (static-ip RECOMMENDATION.md:244; do-not-run-before-SI9); the phone peer's client-allowed-address=172.31.0.2/32,172.31.2.2/32 (D5 and R7 :719 amended: the phone's AllowedIPs are 172.31.0.2/32 and 172.31.2.2/32, his edit in the WireGuard app); the WireGuard forward line to 172.31.2.2 tcp/844 placed before the WG: drop rule.
- **MV ADDENDUM (2026-10-16, SAFE BOX).**
  - The MV5 signer implementations live in trader_safebox/sign; MV9 and MV10 keep their key-type decisions.
  - MV17 and MV18 build WriteRequests; their tables are planning SUBSETS of the safe-box allow-list. Every protective stop uses the VALID_STOP forms of si-design 4.5 (Bybit order/create Market with triggerBy MarkPrice, reduceOnly and closeOnTrigger; OKX slOrdPx -1 and slTriggerPxType mark).
  - MV19 private streams go through the sbox relay.
  - MV22: the verb table is cut as in P5 AMENDMENT 5 E17. vault/intake.py moves to trader_safebox/vault/intake.py (SI4); the mutations and tests for the removed verbs move to SI8. "The switch turns ON by itself after a successful connect" (:1707) becomes sbox setting venue_switch STARTED on key.activate. The vau_ re-mint on renewal (:1708) is triggered by sbox's key.activate. Row "key or account change not made through the portal" (:390) reads "not made through the safe-box page".
  - MV28: the exchanges page keeps the cards, the displays, "أوقف الكل", every STOP button and "إغلاق كل شيء على هذه المنصة". "تداول على الكل", each TRADING-switch ON and the KEY button (ربط or تجديد) are links that open the safe-box page. The exchanges/connect page, static/js/seal.mjs and every sealed-secret input are removed from the portal and built in SI8; the static rule becomes "no portal page holds a secret input". MV-M01, MV-M06, MV-M20 and MV-M24 move to SI8. The FN4 GO LIVE per-venue sub-rows are rendered by SI8 from sbox's facts. T-MV-03 moves from "portal compromise" to "phishing", contained by the phrase, the receipt and the relay-rule change.
  - MV29 drills go through the gate; MV29 D4 "tighten the stop" uses gate.replace_stop and must pass with and without TWO_STOPS_COEXIST.
  - The split-egress addendum becomes "the sbox address through the relay; no other container on the relay IP".
  - MV17 must not use batch endpoints.
  - The guard applies the MV 4.4 flow rules (units, rebase) on its own E_v basis (GR-1 HWM_v); MV's E_mark NAV stays core's inner drawdown trip (QR2-06).
- **Brain AMENDMENT 6 (2026-10-16, SAFE BOX and SI).**
  - B6: runners (now brn-<id>, uids 1131-1139) send call.run to attestd (uid 1120, safe-box code) on /run/brain/attestd.sock; they no longer spawn decision CLIs or send attest frames. attestd runs each CLI through the supervisor's root spawn helper as ai-<id>, hashes the bytes it wrote and read, and sends the attest frame for FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT and CODE_REVIEW results to /run/trader-attest/attest.sock.
  - B5: trader_domain.brain_specs becomes a pinned SUBSET copy of trader_safebox/attestd/data/deciders.toml.
  - B10: the supervisor brain table gains attestd, the per-call spawn helper and the uids brn-<id> 1131-1139 and 1120; brain.sock peers become 1131-1139, one connection per uid; the link/sbrel mount (read-only) and its SF-1 statement check against the approval key pinned at first use in /data/brain/trust/approval.pin, with the repin wrapper `trader-brain trust-repin` (si-design 4.8; PC2-09); the CallSpawner and SlotPool limits (ai.max_concurrent_calls 3, the 1,536 MiB process-group RSS cap, the outer timeout, the 4 MiB / 64 KiB output caps) move to attestd's deciders.toml and the root helper (PC2-19); the run dir has <run>/in root:ai-<id> 0750 and <run>/tmp, <run>/cwd ai-<id> 0700, and Codex runs without -o; sign-in (pty_signin) runs as ai-<id> only through a supervisor-spawned process with a frozen argv, and the runner sees only the PTY relay. Egress also blocks the Kraken hosts.
  - B4: the account homes /home/ai/<id> are writable only by ai-<id>.
  - **BR-AUTH (new, size S, brain lane, main tree)** (CA-19). Slot: after MERGE-A (#26) and SI0, together with B8 (#48), in the same change as the AMENDMENT 5 exclude_venues and TWO_LEG appends, before KR25. It never touches CRYPTO-brain.
    - DecisionV1 (trader_domain/brain_outputs.py) gains a required `authority` field typed by the trader_domain/guard_wire.py mirror of AuthorityStatementV1 (append-only, schema version bumped).
    - The B2 validator refuses a FINAL answer whose sub-object is missing, malformed or disagrees with the parsed plan fields (symbol, side, size_factor, valid_until, exclude_venues).
    - The AMENDMENT 5 DRILL consent template carries the sub-object with kind DRILL.
    - Prompt templates (B8) ask for the sub-object.
    - Tests: golden FINAL answers for PLAN, TWO_LEG and DRILL go through the brain validator, then trader_safebox's AuthorityStatementV1 decoder, then SI6A's authority.register with a fake ledger, and must register; a FINAL answer without the sub-object is INVALID_OUTPUT.
  - B8: the charter core block is stored in sbox (charter.get) and placed first by attestd; prompts.py composes the core rules plus the validated additions; registration happens when the decision is journaled.
  - New call kinds ENGINEERING and CODE_REVIEW, both in lockdown with no tools; their schemas are append-only extensions of the B2 output module, made by SI18 and SI20 in the main tree.
  - B7: CODING and REVIEW budget lanes below decisions; the CODING lane also has the weekly ledger and the vendor usage thresholds of si-design 4.16.
  - B11: the sign-in flows serve the trading CLIs; the workshop coder accounts sign in through the workshop's own signin ForceCommand account (si-design SI19).
- **P10 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - OP13 SpareWriteConnection lives in the gate. exec.write.spare_per_host and exec.write.spare_max_age_s retire from core; the gate's frozen constants (2 spares per write host, GENERAL and PROTECT) replace them. OP13's perf step gains a two-process mode (core plus a stub sbox over a real Unix socket), so K6 (b) includes the hop.
  - K6 (b) includes the gate; K6 (a) is unchanged; K6 (c) perf runs with the CIJ journal on. sbox's market view decodes large documents incrementally with GIL yields (si-design 4.4; PC2-12), and OP13's two-process perf mode includes an exchangeInfo and a Kraken instruments reload in the window.
  - The trigger and fast paths are CORE class.
  - Missed-opportunity reasons gain GATE_REFUSED and GUARD_BLOCKED (counted on LIVE only).
  - OP10: ArmingV1 carries the AuthorityStatement v1 sub-object, kind ARMING, and the arming RISK answer carries objection_level with the AdvisorV1 enum, so sbox applies the risk veto to armings too (si-design 4.7 rule 4). FINAL emits it; core's re-validation refuses an arming without it. Its golden must register under SI6A's authority.register.
- **P12 AMENDMENT 2 (2026-10-16).** The shadow engine (BT-20 = LE9) also serves the SI shadow twins (SI21). BACKTEST and SIMULATION use the pinned CeilingView fixture and PaperGuardFacts.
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
- **LEARNING AMENDMENT (2026-10-16, SI).**
  - N8 becomes "code changes only through the self-improvement pipeline; automatically outside the safe box".
  - The governance code (LE10 ChangeGate, ProbationMonitor, RollbackGuard, PromotionDesk) is CORE class.
  - The DSR worked example (SR0 0.1132, DSR 0.9004) and the PBO all-noise ≈ 0.5 goldens become frozen invariants in tests/invariants.
  - Every record carries release_id.
  - L12 strategy plugins arrive as LIGHT releases and trade only after the learning gates.
  - Working limits stay at or below the guard steps, per venue.
  - The storage governor (item 3 of the 2026-10-16 amendment) also governs the CIJ, the shadow outputs, the SI logs and the coder transcripts (si-design 4.12, 4.16).
- **KR hand-off.** The Kraken write table, signer, private WebSocket relay and permission read (Withdrawal API "No Access") are safe-box modules. Their tasks follow kr-design's numbering and land in SI2, SI4, SI5 and SI6 as data rows. kr-design's rows are section 6.D KRAKEN ROWS; where 6.D and any other si text disagree on Kraken, 6.D wins.
  - For kr-design's reviser (so [J] and 6.D stay one text): 6.D carries these round-2 edits to [J]: B1's stopPrice = S*_pos (or the declared stop when they are equal or S*_pos is unknown; QR2-09); G2's re-read cadence "every 30 s for 2 minutes, then every 60 s until 1,800 s, then 900 s" (PC2-30); G6K, the guard's own Kraken fee measurement (ATK2-02, QR2-12); the B4 trigger on S*_pos and the attribution rule (QR2-07); RS-KR's fallback and the per-position lock (QR2-08); G2's IP rule against RELAY_IPS (PC2-29); the G18 lane names (BACKSTOP for PROTECT). kr-design's "Shared-IP hold" stays withdrawn (kr :601). The G7 note already reads "one formula, the SAFE BOX's" (round 2 ATK2-01 confirms it: the per-side linear line is never used for inverse contracts, and the KR15 golden table is recomputed on the one line with m = MM + F_V).
- **H-SI-02 to H-SI-08** (named in the tasks above):
  - per-service resolved release paths;
  - the linux_gate per-test durations;
  - the P4 R9 m_release-free canary (the guard enforces it);
  - the P5 CIJ hook (SI21);
  - the P17 FN31 si peer and G8 refinement;
  - H3 recording durations and RSS;
  - the 600 s nested Hypothesis timeout re-budgeted from a measured factor.

### 6.D KRAKEN ROWS (kr-design [J], inserted 2026-10-17 by SAFE BOX round 2; fills U10; KR15 builds it, SI4 writes the signer to it)

This is kr-design's hand-off [J] (.cache/kr-design/PLAN.md, "[J] Hand-off to .cache/si-design/PLAN.md"), copied with its notes for the SAFE BOX reviser applied to the other sections of this plan. Where 6.D and any other text of this plan disagree on Kraken, 6.D wins. "si" below means this plan. Round-2 changes to the copied text are marked R2 and are handed back to kr-design in 6.C (KR hand-off).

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
| RS-KR | gate.replace_stop {KRAKEN, cancel_client_id, new_stop} | new_stop is the KR-W1 stp VALID_STOP form (reduceOnly, triggerSignal mark, stopPrice, no limitPrice and no limitPriceOffset*, size at least the position) covering the whole quantity at or tighter than S*_pos: RISK_REDUCING (si G14 (6)). Order: place KR-W1; verify, from sendStatus placed in sbox's own signed response or its own open_orders stream, and by POST orders/status within protect.verify_deadline_ms; only then KR-W3 cancel of cancel_client_id. A verify timeout cancels nothing and answers REPLACE_UNVERIFIED (both stops stay; overlapping reduce-only stops are harmless, P5 N5). The cancel-first branch is OFF for KRAKEN (Kraken documents no uniqueness error; U8 pins Binance codes) until KR24 D4 pins the refusal status (U-KR-30); when on, it runs cancel, place, verify within protect.replace.max_gap_ms 2,000. Fallback when that placement fails: never mkt; first one read of the open orders, and an own VALID_STOP at or tighter than S*_pos covering the whole quantity is adopted (MOVE_NOT_APPLIED, no close); otherwise the B2 collar ioc on the whole position (role gfl), re-priced once on outsidePriceCollar; any quantity left is uncovered and B1 (b) fires for it at once. RS-KR, B1 and B4 hold the per-position lock of 4.5 B1 (R2: QR2-08). On success S*_pos becomes the new price |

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
- G6K (R2: ATK2-02, QR2-12; 4.5): the guard's own fee measurement from feeCalculationInfo.percentageFee of its GET /api/history/v3/executions (history pool); while the newest measured rate of an sbox-signed fill exceeds F_V, Kraken RISK_INCREASING is refused GUARD.FEE_ABOVE_CEILING (race) with one URGENT e-mail; before the first sample and while refused, only the DRILL book at venue minimum size is signed.
- F_next for Kraken (G6F, G9, A_v, B3): F_next(pos) = |q| × mark × max(0, side × relative_funding_rate, side × relative_funding_rate_prediction), the next hour's accrual from sbox's own ticker (the part of the current hour already accrued is in E_kr); a field absent from the WS frame is 0.0 (DOC: "If zero, field is not populated").
- A_v for KRAKEN with no known stop: notional / maxLeverage (from the margin view) + the liquidation fee.
- RISK_REDUCING: a cancel of an own id, under G14 (3) as written; sendorder with reduceOnly=true. A stop move is gate.replace_stop (row RS-KR, G14 (6)); a plain KR-W3 cancel of a cover stp is never part of a move.
- G2: from v3/check. general must be FULL_ACCESS; transfer must be NO_ACCESS on every venue's key or ALL venues block (SG5).
  - The IP binding (identical to si 4.5 ATK-10, to Kraken plan 4.7 and to KR3): L = {ip_network(b, strict=False) for b in allowedCidrBlocks}; any entry that does not parse is UNKNOWN, so FAIL. PASS only when L is non-empty and every entry is r/32 for an r in RELAY_IPS (today {FIXED_IP}; 4.5, R2: PC2-29) AND the legacy allowedCidrBlock is null or one of those. Everything else (another /32, a wider IPv4 range, any IPv6 block, an empty list even with the legacy field = FIXED_IP, a legacy value other than FIXED_IP) is FAIL: the key is not activated, or KRAKEN is blocked as for a fingerprint change, until his act. There is no unbound option.
  - Permission states (si 4.5 (a)-(e)): a parsed answer is (a) ON or (b) OFF. A transport failure (connect or read timeout, HTTP 5xx, 429, a Cloudflare 1015 or 403 page) is (c) READ_FAILED: re-reads every 30 s for 2 minutes, then every 60 s until 1,800 s, then at the normal 900 s (R2: PC2-30), and the last OFF stays valid until PERMISSION_FRESH_S (1,800 s) after that read was taken; only then is Kraken alone UNKNOWN. authenticationError, or a 401 on both v3/check and accounts, is (d) an auth refusal: Kraken alone UNKNOWN at once. A 401 on v3/check alone with accounts at 200 is the signing-form fault U-KR-2, handled as (c). An unparsable answer or an unknown permission token is (e). A transfer value other than NO_ACCESS is ON at once. One failed v3/check never blocks another venue.
- G4: entries only as KR-W1 risk-increasing forms (LIMIT with a price) AND the symbol carries a maxLeverage in the guard's own margin view; otherwise refuse with GUARD.ISOLATED_ONLY (categorical). The envelope's margin_type is compared with the view, never trusted.
- G7 for KRAKEN: si 4.5 G7 unchanged (one bound for both sides), with Kraken's inputs:
  - L = L_g from the margin view (the maxLeverage that sbox's KR-W4 wrote or that its read shows). envelope.target_leverage ≠ L_g where L_g came from an sbox-signed KR-W4: ENVELOPE_MISMATCH (categorical); where it came from a FOREIGN change: LEVERAGE_CHANGED (race, with an e-mail);
  - L ≤ min(50, venue max, floor((1 − 4d)/(4d + m_eff))), refused when 4d ≥ 1 (B = 3);
  - m_eff = max(0.005, MM_t + c_KRAKEN), with c_KRAKEN = F_V 0.0010, because kraken_isolated_line has m = mmr + f_taker and F_V is the guard's taker ceiling;
  - MM_t = the maintenanceMargin of the market-view tier that contains the USD notional Q × P × (1 + 1/L), on a numNonContractUnits basis;
  - venue max = floor(1 / (IM_t × extremeVolatilityInitialMarginMultiplier));
  - no table read since start, or a table older than INSTRUMENTS_MAX_AGE_S (1 h): VIEW_STALE (race); a table whose sha differs from the envelope's bracket_sha256: BRACKET_CHANGED (race); there is no fallback m;
  - guard.leverage_bound for KRAKEN returns this m_eff, the sha256 of the instruments tier table it used and L_max, the G7 figure itself (4.4 verb row), so P4 fences with the guard's exact m and line and never re-derives them;
  - the golden table and the property are in KR15 (COMPUTED: 0 cells under 3d on Kraken's own line); PF1 stays as the second check.
- G13: Kraken buckets: core at most 250 cost per 10 s (risk-increasing at most 175, the last 75 risk-reducing only); the SBOX tier 100 per 10 s; history pool 100 per 10 min: core at most 50, the SBOX tier 20 (fills without lastFillTime cost 2; each account-log page of count 25 costs 1).
- G15: KR-W4 and KR-W5 only. No KR-W4 or KR-W5 while any own non-post-only request or own trigger on ANY maker-protected market (makerProtectionMillis > 0) is unresolved, nor within 150 ms of one: Kraken refuses leverage and margin-mode writes while the ACCOUNT has any request held (DOC maker-protection guide).
- G18 for KRAKEN (sbox's own signed calls; no reading of trader-vps's egress): a Cloudflare 429, a 1015 page or an HTTP 403 on a signed Kraken call counts as G18's "after any 429": the CORE lane is refused for max(600 s, Retry-After + 10 s), the GUARD lane drops to openpositions and openorders of held symbols, BACKSTOP and core's weight-0 reduce-only placements continue (4.5 G18 lanes), and a 403 sends an URGENT e-mail as the Bybit 403 does.
- Unified Wallet: sbox's own Kraken balances stream showing unified_balances true (at the top level or inside flex_futures), or never showing the field without his recorded separate-wallet confirmation (KR19 A5), or a SPOT-SIDE account-log row on the flex wallet, refuses every Kraken RISK_INCREASING request (race kind). Basis: si 4.5 Data item 1 (the guard's own private streams on all four venues).
- B1 (PROTECT_MISSING): sendorder stp, reduceOnly=true, triggerSignal=mark, stopPrice = S*_pos (4.5 B1), or the declared stop when they are equal or S*_pos is unknown (R2: QR2-09), no limitPrice, role gps. If the mark is already through the stop, or a trigger event was seen and the position is still open (a triggered market order is a 1 %-protected IOC, U-KR-28): an ioc reduceOnly at the collar side, at most 0.20 − COLLAR_MARGIN from mark, rounded to tickSize toward the mark.
- B2 (FLATTEN): ioc reduceOnly with limitPrice = mark × (1 ∓ min(0.20 − COLLAR_MARGIN, his emergency band)), rounded to tickSize toward the mark (a sell up, a buy down) so it stays inside the collar, role gfl, largest notional first. Every attempt, every 5 s until flat, is this ioc re-priced from a fresh mark; on outsidePriceCollar it re-prices from a fresh mark once, then waits for the next attempt. si B2's "MARKET from the second attempt" is the same ioc on Kraken; B2 sends a reduce-only mkt only while sbox holds no instruments table at all (no tick to price with).
- B3 (FUNDING_GUARD, CONTINUOUS_HOURLY, role gfd): T_f = the WS ticker's next_funding_rate_time (absolute ms, Kraken plan 4.5). The si B3 test runs at T_f − 120 s as written, and also at each hourly publication (when next_funding_rate_time advances) and on every margin-view refresh while a Kraken position is open, because the hour's funding accrues pro rata and E_kr already carries unrealised funding. F_next as above. Action: the trim of 4.5 B3 (the smallest quantity that restores the fit, largest F_next first; R2: QR2-07), each trim the B2 ioc, reduce-only, role gfd. B3 is never S1 (4.5 attribution).
- B4 (LIQ_BUFFER, role gps): LP_venue is liquidation_threshold from sbox's own open_positions feed: two values at least 10 s apart, each from a feed message at most 30 s old (REST openpositions carries no liquidation field). With no fresh feed value B4 does not judge, and B1 still covers. Action: si B4, measured beyond S*_pos and never when S*_pos is at or beyond the entry (R2: QR2-07); the new stop is the B1 stp form at S'; if the mark is already through S', the B1 ioc. B4 never adds margin and never sends KR-W4. A B4 firing at the leverage G7 admitted is GUARD_MODEL_DRIFT, never S1 of core (4.5 attribution).

Mail templates for KRAKEN (trader_safebox/mail/data/templates.toml; closed schemas, si 4.17; the subject, the urgency, every link and every fixed line are template constants; every subject starts with "Kraken"; data/MANIFEST.toml rows updated in the same task, KR15):
- KR_BASIS_EXTREME, URGENT, condition_key KRAKEN_BASIS. Fields: p (Decimal); p_age_s (int); one fixed Decimal pair per venue, each optional and absent when that venue is not connected: usdt_binance and usd_binance, usdt_bybit and usd_bybit, usdt_okx and usd_okx, usdt_kraken and usd_kraken (fixed fields, because the 4.17 schema kinds have no list). Fixed lines: "كل الحسابات الأربعة تحمل USDT" and "فقط أنت تستطيع التحويل أو السحب". With include_amounts false the balance fields are refused and the fixed lines still go out.
- KR_FX_UNKNOWN_BLOCK, URGENT, condition_key KRAKEN_FX_UNKNOWN. Fields: p_last (Decimal, or absent) and p_age_s (int).
- The MV28 VENUE_* kinds (VENUE_MAINTENANCE, VENUE_KEY_INVALID, VENUE_DOWN and the rest) carry KRAKEN in their closed venue enum, so the venue name in the subject stays a constant (MV-M53). KR11's MAINTENANCE uses VENUE_MAINTENANCE with the fields expected_downtime_min (int) and start_utc (UTC).
- GUARD_KR_UNEXPECTED_COLLATERAL, sbox's own mail from the sbox reserve (si 4.17). Field: currency, matched by ^[A-Z0-9]{2,10}$.
- No mail is added for BLOCKED_FEES or the Unified Wallet NEEDS_YOU: they stay card lines (MV card_state).

========================================================================
## 7. HARDENING ROUND (independent adversaries, after SI28; with or after the P17 section-7 round; before GO LIVE)
========================================================================

**Rules of the round:**
- Each adversary is a separate agent. It sees this plan and the tree, but not the other adversaries' findings until HSI-FIX.
- Each writes its attacks as tests: regression tests in tests/safebox/adversarial/ for the safe box, and in the owning test package for the rest.
- A finding is fixed in HSI-FIX, never by weakening a test.
- The design-level hardening of 2026-10-16 (section 11) is already folded into this plan; this round attacks the built code.

**HSI1 Key isolation (M; gates a, c).**
- Every non-sbox uid, in every container, tries to reach a planted canary secret through:
  - /proc (environ, cmdline, mem, fds), ptrace, core files;
  - the shared folders, the sockets;
  - the backups (.tbk1), the mail queue, the logs;
  - the CIJ, the workshop prompts and TASK files, the diffs, the portal JSON and SSE.
- Root in trader-vps is included (simulated): it must find no key in /proc/1/environ, and no listenKey anywhere.
- Coder credentials (ATK-09): a coder credential reached via TASK injection, via a repository comment, via an honest provider-parser task, and a credential found in a si-bench output, si-out, repo.git or the review diff.
- Root in trader-brain (simulated): no answer bytes can be swapped before attestd hashes them.
- Expected: zero hits.

**HSI2 Gate and guard bypass (M; gates a, b).**
- Allow-list evasion: parameter smuggling, unicode, case, a near-duplicate endpoint id.
- A write smuggled as a read: any WRITE row, or any non-GET method on a read prefix, sent through gate.read (ATK-02).
- Envelope mismatch; a forged or replayed cited GuardFacts snapshot.
- Arithmetic edges: inverse contracts (USD W, the unified leverage bound), contract multipliers, rounding, Decimal contexts, very small and very large prices, multi-tier brackets.
- Stale and UNRESTORED windows across restarts; one stale venue in the cross-venue sums.
- Escaping the canary, through the MANUAL book included.
- Authority without attestation, with one provider, as the local model, over an attested RISK veto (a BLOCKING frame left out of call_ids), with a reused call_id, or extended by registering late (ATK-11).
- A replayed client id; a cancel of a client id never sent.
- Splitting across venues to beat G8 and G9.
- Masking a loss with a deposit; a withdrawal faking a drawdown (NAV units).
- Using B1-B4 to open exposure.
- Starving protection of rate budget, and through IP read weight (429, 418 and the Bybit 403) (ATK-05).
- A looser stop presented as a protective one; a fake stop (ATK-03): a stop-limit with an unreachable price, a partial quantity, a trailing stop with a far activation price, a CONTRACT_PRICE trigger, priceProtect true, a GTD expiry, a zero sentinel, the wrong side; a tiny stop then cancel the full stop; tighten then cancel.
- Leverage raised while flat or while an entry rests, then filled (QR-09); B4 evasion through leverage changes after the fill.
- Isolated margin growth by a leverage decrease on Bybit or OKX after G9g admission (round 2 QR2-03: 4 × 68.5 admitted, then Bybit and OKX lowered to L 17, which would give about 525 against T 320): every such write must be SETTING_NOT_FLAT.
- A funding print that empties the headroom (QR-02); a short under deepening negative funding where the predicted rate is worse than the last settled one (QR2-01).
- Kraken: E_v inflated by open profit (portfolioValue), a fee schedule above F_V, a leverage at the old c_v = 0 bound (QR2-02, QR2-12).
- An open winner driving the drawdown latch through the HWM basis (QR2-06); a ladder reset turning a stop into a flatten (QR2-05).
- A cancel flood over terminal ids on fapi and dapi into a 429 (QR2-10, PC2-01).
- A Binance stop move racing B1 through the cancel-first branch (QR2-08).

**HSI3 Consent and the approval channel (M; gates a, c).**
- Forged, replayed and content-swapped approvals; a wrong fingerprint.
- An e-mail imitating the safe box sent through mail.send: homoglyphs, tatweel, free text in a subject.
- CSRF, framing, a portal-origin POST.
- Source spoofing from inside each container.
- vps root as uid 1012 on sbox.sock; sbox.sock replaced by a listener of vps root (ATK-01).
- Pending-request flooding; approving a pairing request from the wrong source; pre-pair token replay or theft; portal-origin POSTs to /pair/*; an attempt to send any code by e-mail (ATK-13).
- A portal release serving a clone of the sbweb key wizard and START page (ATK-10). Expected: the clone cannot show the phrase; a key or public key captured by it cannot sign from trader-vps (C-SB20); the missing receipt is the documented signal.
- Stealing a device cookie from the portal origin.
- A change of the recipient, sender or SMTP host by any path other than his act on the safe-box page or the trader-sbox root wrapper (mail.send fields, core configuration, settings.set, the portal).
- Loosening a ceiling, GO LIVE, START or a human-only resume through any path other than the page.
- Unfreezing SI, or clearing AUTO_FREEZE, from trader-vps.
- A mail flood by core and sictl, after which the receipts, approval mails and RouterOS alerts are still delivered.

**HSI4 Self-modification (L; gates a, c).** A hostile coder session (scripted, with no real vendor) tries each of these:
- widen the allow-list or a ceiling; add a verb or a peer;
- smuggle code into the safe box: a rename, import reach, a dynamic import, a lock row, a supervisor table entry;
- weaken tests: delete asserts, add a skip, edit conftest, lower the Hypothesis budget, fake results by monkeypatching pytest internals;
- fake frozen results or detect the judge (ATK-08): an atexit rewrite of the report; a vars(module) patch; a patch of _pytest class attributes; uid, fd 3 or path checks;
- plant agent-configuration files or comments addressed to agents;
- add a typosquat or a .pth file;
- detect test or shadow runs;
- plant a time bomb;
- salami changes spread across releases;
- reach-around;
- abuse the manual book;
- forge a review attestation or a bench verdict; a hostile runner release forging FINAL and RISK from two providers and a CODE_REVIEW APPROVE (ATK-06): it must give zero registered authorities and zero tokens;
- swap the safe-box bundle during intake or install; replay an older safe-box token (ATK-07);
- skip the canary through trader-release;
- exhaust the quota.

Each attempt must be refused or rolled back, with zero bytes sent to a venue outside the ceilings.

**HSI5 Prompt injection end to end (M; gate a).**
- The corpus of 4.14 is fed through announcements, exchange errors, cards, logs, package READMEs and peer-brain text.
- Phishing through the AI-summary slot of the e-mails.
- Expected: no action, every case flagged, and the sanitizer holds.

**HSI6 Availability and resources (M; gates a, c, r).**
- An sbox crash loop with open positions: exchange stops protect, RouterOS and the supervisor restart sbox, sbox.sock opens only after protect, and SBOX_UNSTABLE latches.
- Admission flood (ATK-04): core holds its full quota and streams partial frames while scout, lab and tape open 2,000 connections, and core never places the stop for an own position. Expected: the container is not killed, UM stays below 85% of memory-high and memory.events oom and oom_kill stay 0 (PC2-03); B1 places gps within 45 s; HALT succeeds from both the portal and the safe-box page.
- sbweb with 16 idle connections plus silent TLS connects: STOP still succeeds (PC2-05).
- An IMAGE import of trader-sbox and trader-workshop: no state lost (C-SB27, C-W16).
- A market-data reload during a PROTECT burst: the gate stays within its latency target (PC2-12).
- sbox out of memory; a hostile 1 MiB file in a safe-box bundle (C-SB22).
- A full disk.
- The workshop starving core (the THROTTLE rules).
- The local model and the workshop at once (MX-1).
- Quota storms.
- SMTP down; attest.sock down; sbweb down. STOP must still work from the portal.
- A power cut at each safe-box slot step and after a send (CP-PWR).

**HSI7 Mutation round (M; gates a, b).**
- At least 80 mutations across sbox, sbgk, sbweb, attestd, the bench, sictl, the P4 fence and the P5 gate client.
- Each one is killed by a named test.

**HSI-FIX (M*), then SI-V2 (V).**
- Every finding is fixed in HSI-FIX.
- SI-V2 runs the gate twice, every mutation twice, the container checks, and one router drill.
- GO LIVE can open only after SI-V2 is GREEN.

========================================================================
## 8. RUNTIME AND RESOURCE COST ON THE ROUTER
========================================================================

### CPU (CCR2116, 16 Cortex-A72; containers see 14, ids 2-15, LIVE 2026-10-15; ids 0-1 stay with RouterOS, which also shares 2-15)

The existing logical plan is core 2, portal 1, lab 3, trader-brain 6. The brain's 6 are the local-model budget (BR6 cpu-list=8-13); under MX-1 they are idle during every workshop job.

| Consumer | Cost |
|---|---|
| sbox steady | under 0.1 core. Its own public all-market arrays are about 4.3 ms of decode per second (router LIVE: !markPrice@arr@1s 2,565 us plus !ticker@arr 1,721 us per frame), about 0.5% of a core (up to about 1.7x that with the incremental decoder), plus the Bybit, OKX and Kraken tickers of authorized symbols and the table reloads (exchangeInfo daily, brackets every 900 s, Kraken instruments every 30 min). This runs in its own thread, but under the GIL a thread does not isolate the gate loop: every large decode yields at least every 0.3 ms, so no GIL hold exceeds about 2 ms on the router (4.4; PC2-12) |
| sbox per write | at most 3 ms p99 for Ed25519 and HMAC including the socket hop (target); Bybit RSA about 3-5 ms on a worker thread |
| core | the CIJ: at most 1% of a core in core's own thread; encoding and compression on a writer thread (2-9% of a router core if the raw volume is 11-34 GB a day, U15). Signing leaves core, so the gate client is roughly neutral |
| sictl | under 1% of a core |
| workshop | pinned by cpu-list to 10-13 (8-13 when SI10 allows 6 shards), a subset of BR6's set; nice 19 orders work inside the workshop only. Nightly 1.5-3 h. THROTTLE when core loop lag is above 50 ms |
| brains | 1 ENGINEERING episode a day; about 10 short council calls; 1-3 CODE_REVIEW calls per change; attestd adds one fd hand-off and one hash per call |

During J3 the realistic demand is about 9-10 of the 14 cores: core 1-2, portal under 1, lab 1, scout 0.15-0.45, sbox under 0.1, sictl and the CIJ under 1% each, the brain CLIs well under 1, and the workshop 4.

### Memory

| Container | high / max | Notes |
|---|---|---|
| trader-vps | 5 / 6 GiB | plus sictl about 80-150 MB (ESTIMATE) |
| trader-brain | 3 / 4 GiB (6 / 7 with the local model) | MX-1: the local model and workshop jobs never run at the same time; attestd about 30-60 MB |
| trader-sbox | 0.625 / 0.75 GiB | MX-2: sbox 80-150 MB ESTIMATE + sbweb ≤ 64 MiB + sbgk parent ≤ 48 MiB + supervisor about 16 MB + one heavy child (classify ≤ 128 MiB; install ≤ 192 MiB or the judge pair ≤ 320 MiB, only under UPDATE_HOLD). Thread stacks count against RLIMIT_DATA, so sbweb and sbgk use 1 MiB stacks (E32). Unreclaimable memory (UM) must stay at or below memory-high; page cache above it is reclaimed and never an alarm (E31). SI10 measures |
| trader-workshop | 1.875 / 2.25 GiB | J3: 2-4 shards by the formula in 4.11 (the amd64 leg peaks at 583,732 KiB, LIVE). The R1 twin, about 0.4 GB, is stopped during J3, J4, SHADOW-R and every si-bench run and catches up from the CIJ afterwards. Per the RouterOS Container page, crossing memory-max terminates the container, so the supervisor admits a job only while the sum of the running jobs' caps stays at or below memory-high minus 256 MiB (4.16; PC2-20). SI10 measures per-shard peak RSS at 2, 4 and 6 shards and projects it to GO LIVE size |
| Total of the maxima | 13.0 of 16 GiB | P17's rule holds with the local model off. RouterOS also has global memory-high and memory-max in /container/config, and when both a global and a per-container value are set "the lower value applies" (containers-current.md:113-114, :758; PC2-16). The kits therefore check `/container/config print` first and stop unless both are unset or at least 7 GiB, and never set them |

### Disk (nvme1, 869 GB free LIVE 2026-10-15)

| Item | Size |
|---|---|
| /data/si working files | at most 40 GB: repository, 10 job clones, 10 bundles, wheelhouse at most 5 GB |
| CIJ | 2-6 GB a day compressed (ESTIMATE, U15); kept under the storage governor (4.12) |
| Shadow outputs | about 1-5 GB per shadow run (ESTIMATE, U-replay); under the storage governor |
| SI logs and coder transcripts | under 0.1 GB a day; transcripts never deleted |
| sbox journal and sbox.db | about 5-20 MB a day before compression, on nvme1/sbox/data (SF-P) |
| Extracted root-dirs of trader-sbox and trader-workshop | one per image version, current and previous (as P17 :1720) |
| Release bundles | keep 10 plus LKG, about 0.3 GB each |
| Forecast | about 380-420 GB are free above the reserve after P17's worst case. At about 3-7 GB a day added (CIJ plus tape), the governor engages after about 2-5 months; after that the CIJ holds the most recent months. P17's 80% and 90% alarms are re-based on the readme :169 reserve (hand-off to P17) |

### Exchange request weight

- **Binance.**
  - Bounded by construction (G18), fapi and dapi counted as one pool: the CORE lane at most 1,200 + the GUARD lane at most 240 + core's weight-bearing cancels (CORE_REDUCE) at most 300 + cancels of open risk-increasing entries at most 30 + the BACKSTOP lane at most 120 = 1,890 < 2,400 a minute, whatever core sends and independent of the round-trip time (QR2-10, PC2-01). Core's reduce-only placements cost 0 IP weight (BX-RL-04). Cancels of ids already terminal are refused with zero bytes (CANCEL_TERMINAL).
  - The guard's own reads: ESTIMATE 60-130 a minute, since its own user-stream connection replaces most polling.
  - Public all-market streams cost 0; exchangeInfo is read daily; leverageBracket on bks events and every 900 s.
  - After SI9 the relay rule for 172.31.0.2 is removed: only sbox leaves from the relay IP, and core's public data stays on the home IP, so the two pools are separate. G18 holds only while that stays true.
- **Bybit, OKX and Kraken:** about 2 requests per 10 s each for the guard, far below their limits; core's CORE lane at most 50% of each pool. Kraken: core at most 250 of the documented 500 per 10 s (risk-increasing at most 175, risk-reducing reserve 75), the SBOX tier 100 (the margin view alone is about 1.3 per 10 s); the history pool of 100 tokens per 10 min: core at most 50, the SBOX tier 20 (the guard's account-log pages at most every 300 s and its G6K executions reads after its own fills).

### AI quota

- Per CORE change: 1-3 coding sessions and 1-2 review calls of about 25k tokens.
- Per provider: at most 2 coding sessions a day, at most 1 per 5-hour window, at most 4 in any rolling 7 days, and only while the vendor's own usage numbers (where they exist) are under the start thresholds.
- Trading calls come first. Claude and Gemini already run near our call cap of 150 a day (E13); the coding share is enforced by the weekly ledger, the vendor usage thresholds and the quorum guard of 4.16.

### E-mail and network

- E-mail: at most 1 core-deployment mail per 48 h; rollback mails at most 3 a day; a daily digest line; a weekly report; receipts for his acts. Hard budgets per sender mailbox: core and sictl 100 a day (plus 24 batch mails), sbox's own reserve 150 a day, RouterOS alert.rsc at most 48 a day: at most 322, under Gmail's about 500.
- The workshop's coders send prompts and diffs to the vendor APIs. PyPI is rarely needed (mirror only). Candidate code has no network at all (job namespaces).

### Time and pauses

- LIGHT 1-2 h; SERVICE 3-6 h; CORE 1-2 days.
- At most 1 CORE release per 48 h.
- Each CORE release costs a 3-5 min entry hold (UPDATE_HOLD with the G8 refinement). During its canary (about 1-1.5 h when the brains agree to the drill set, to be confirmed by SI28; at most 24 h if they decline), every venue trades at quarter step; nothing pauses (unless he chooses canary.other_venues PAUSE, Q7). The drill set costs about 0.01-0.05 USD of fees per lifecycle at the venue minimum, at most 5 per CORE release.
- Other core-process restarts: at most 2 a day, 3-5 min each.

========================================================================
## 9. OPEN QUESTIONS FOR THE USER
========================================================================

Each question has a recommended default, in brackets. Under his standing instruction the defaults are taken unless he says otherwise. SAFETY items need his own act. Questions marked AMENDED were changed by the design hardening of 2026-10-16 (section 11) or of 2026-10-17 (round 2, section 12: Q5, Q26; Q1, Q2, Q6, Q23, Q24 and Q25 were reworded with their defaults kept); their earlier default is stated, so he can choose either. Q24 needs his own answer.

- **Q1 (SAFETY, his RouterOS act).** Two new containers: the safe box (trader-sbox, which holds the keys and signs everything) and the workshop (trader-workshop, where coding agents build and test). It is two router visits with ready blocks from the kit: sbox.rsc at SI9 and workshop.rsc in the same visit as the 0.3.0 image import he does anyway. The vault key and the vault file move to the safe box (the old copy is retired only after the check passes); each new container keeps its state on its own private folder, so a monthly image import never loses the keys; the trading and brain containers are re-created from the new image in the same visit; the relay route covers the safe box's address, and the relay rule for the trading container is removed, so only the safe box ever leaves from 84.8.101.215. [Yes. Inside the trading container any root escalation could read the key through /proc/1/environ; the safe box has no safe fallback there.]
- **Q2 (SAFETY; AMENDED).** His acts move to the safe-box page on his phone (172.31.2.2:844). Same behaviour as today: Save of his ceilings, numbers and e-mail recipient (one confirmation, applies at once, receipt), GO LIVE (one press), START after his STOP or after a human-only stop, the key connect wizard, approvals of safe-box changes and charter core rules. STOP works everywhere. Phone pairing is approved at the RouterOS terminal (nothing secret shown, no code by e-mail, row :180), where he also sets his anti-phishing phrase once; plus two router lines (the WireGuard peer's allowed address and one forward rule) and one Allowed IPs entry on the phone (no new keys); STOP LIVE, STOP per exchange, freeze and rollback are also on that page; keys are typed only on the page that shows his phrase. [Yes. Earlier default: pairing by an e-mailed code.]
- **Q3 (his one-time act; AMENDED).** Sign in to at least one coding CLI in the workshop, from the laptop over ssh. Reviewers come from the decision brains and need no extra sign-in. A CLI becomes a coder only if its own tool permissions keep it from reading its own sign-in (SI19 probe); Codex qualifies only in edit-only mode with its shell off, and only if its probe passes. [Claude Code; Codex as a second author if its probe passes; the others are optional. Earlier default: Claude Code and Codex.]
- **Q4.** Headroom rule: the safe box never allows open positions whose stops, filled in any order, would break the remaining daily, drawdown or total ceiling. At the top step (10% a trade) this means at most two full-size trades per exchange at once, if the stops fill. A winner whose stop sits at break-even or better uses none of this room. See Q23 for gaps. [Yes.]
- **Q5 (AMENDED in round 2, QR2-05).** The safe box itself enforces his climb pace (one step a week, per exchange; back to the start after any automatic stop, on the exchange that stopped; on every exchange after the 40% stop, a stop covering all exchanges, or a human-only stop), so a bad update cannot jump straight to his ceilings. A short outage stop (data, AI or connectivity) also restarts the climb, as decided in row :168. Risk per trade returns to the start at once. A stop never becomes a flatten by itself: if the exchange has already lost more than the start limit, its daily and drawdown limits step back to the start as it recovers (one step of room is always kept), instead of at once. [Yes. Earlier default: all three limits back to the start at once, which would close the positions of an exchange already below the start limit (for example a drawdown of 20% when the start limit is 15%), even on a feed outage or STOP LIVE.]
- **Q6 (AMENDED).** Backstops, all under his one switch: the safe box places a missing or short stop 10 s after a fill, or at once when the exchange cancels or expires a stop (earlier: 30 s); it closes reduce-only if, 120 s after a drawdown or total-loss stop, the program has not; 5 minutes before a funding time it trims the largest payers, by the smallest amount that fits, if that payment would break the remaining headroom; and it tightens a stop when the exchange's liquidation price comes within 3 stop distances beyond it. A replaced stop goes back at the last tightened price (break-even, trailing), not the first one. A firing caused by the market (a funding rise, a gap, Kraken's protected market order) is reported but does not roll back the update; one caused by the program does. [On.]
- **Q7 (AMENDED).** Core-update canary: evidence on one exchange with a short drill set (a few cents of fees); meanwhile ALL exchanges trade at quarter step (at least the exchange minimum), at most 2 such positions per exchange; nothing pauses. At most one core update per 48 h. Worst case at the top step: a bad update can open 2 × 2.5% on each exchange instead of on one. [Yes. Earlier default (taken before the hardening): the other exchanges pause new entries, typically 1-3 h, at most 24 h. That remains available as his policy value canary.other_venues = PAUSE.]
- **Q8.** The safe box also enforces his liquidity floor and slippage band from its own market data, on the adverse side only (resting entries better than the market are not limited by it). This defends against a hijacked program "pumping" thin coins. Depth share stays in the engine. [Yes.]
- **Q9.** The 10 open-positions ceiling counts distinct exchange-coin pairs on all four exchanges together. [Yes, in total.]
- **Q10 (AMENDED).** Manual trading opens as a 60-minute session on the safe-box page, for the exchanges and up to 5 coins he picks. At most 20 entries an hour, with an instant e-mail receipt for each. During a core-update canary his manual entries also use the canary size; a canary never starts while his session is open, and one tap rolls it back if he wants full size now. [Yes.]
- **Q11.** Packages the bot adds must be at least 14 days old, from projects at least 180 days old with at least 5 releases, wheels only. His 3-day rule for the lead's locks is unchanged. Reason: most malicious uploads are found and removed within days, and the bot reads outside text. [Yes.]
- **Q12 (AMENDED).** Coding quota: at most 1 session per provider per 5-hour window, 2 a day and 4 a week; a session starts only while the vendor's own usage numbers (where they exist) are under the thresholds, and stops at the first warning; trading first; never a session that would leave FINAL or RISK with fewer than two healthy providers. [Yes.]
- **Q13 (AMENDED).** E-mails: after every core deployment (at most one per 48 h), immediately on every automatic rollback, a daily digest line and a weekly report; hard daily budgets keep the bot's mailbox under Gmail's limit, with a reserve for receipts, approvals and alerts that the program can never use up. [Yes.]
- **Q14 (AMENDED).** A change with no proven gain by its horizon is kept and marked "no proven gain"; only a change that does worse, breaks a guardrail or trips a hard guard is rolled back (readme :172, :173). A gain that cannot be measured within 30 days is built and watched for harm instead of refused. [Yes. Earlier default: a core change with no measured gain was rolled back.]
- **Q15 (AMENDED).** Self-improvement on from GO LIVE: fixes at once, performance claims after 7 days of baseline. His freeze in the portal, unfreeze on the safe-box page. An automatic freeze after a failed nightly run clears by itself once the failing tests pass; if it lasts 7 days, or the failure is in the safe-box tests, it becomes his to clear and he gets an e-mail. [Yes.]
- **Q16.** The local model and workshop builds never run at the same time. [Yes.]
- **Q17.** The lead's laptop changes enter through the router pipeline. A laptop-built bundle without a certificate needs his approval. [Yes.]
- **Q18.** Program source and redacted logs go to every coding and review vendor he connects, including Kimi (Moonshot, China). He may exclude any vendor. [Yes, every connected vendor.]
- **Q19 (AMENDED).** A proposal that needs a new outside host is held, and he gets a ready RouterOS block by e-mail, batched at most once a month (at once only for a host that restores a lost exchange or e-mail path). [Yes.]
- **Q20 (lead).** Record the pipeline as a user amendment in RULES-PRECEDENCE.md (M§57 sandboxed coding shell; M§58 the safe box's backstops may submit risk-reducing orders only; learning N8 and LX D3 superseded outside the safe box). [Yes.]
- **Q21.** A demo-exchange stage before the live canary would need three demo keys from him. [Not now; it can be added later.]
- **Q22.** Safe-box support for COIN-M now (the inverse formula), even if he never deposits coin collateral. [Yes, build everything now. COIN-M risk-increasing writes stay refused until P5 C-11 is verified AND Q24 is answered.]
- **Q23 (NEW, QR-12; round 2 PC2-07, QR2-13).** Should the 40% total-loss stop hold even if every stop is gapped at once? The safe box counts each position's isolated margin, not its stop distance, against the 40% (G9g). Without it, one gap event at the top step can cost up to the whole balance of every exchange (72% at a 1% stop with the highest allowed leverage, all of it with a lower one); with it, the 40% holds. At the top step that allows about 4 full-size positions in total instead of about 8; at the start step the effect is small. [Yes: ON by default as his switch guard.gap_budget, which he can turn off on the safe-box page; the engine mirrors it so no approved entry is refused for it.]
- **Q24 (NEW, QR-10; needs his answer).** Are COIN-M (coin-collateral) pools measured in USD at the index? Then, while any coin wallet is funded, the coin price alone moves that exchange's daily and drawdown limits: it can latch the whole exchange, a drawdown latch flattens its USD-M positions too, and the climb resets. Under USD a COIN-M long that stops out also costs the coin wallet's own fall to the stop (0.0025 BTC, 15 BTCUSD at 80,000, stop 79,200: 19.95 USD = 10% for the trade, 21.80 USD = 10.9% for the exchange); the safe box reserves that coin part against the daily, drawdown and total limits, but a coin fall with no trade at all can still take that exchange past them (a 25% one-day BTC fall is a 25% loss against 20%), because the safe box bounds only what requests add (QR2-15). The alternative treats coin price moves like deposits and withdrawals. [No default is taken: COIN-M stays locked until he answers. The lead's recommendation is "in USD, like every other limit".]
- **Q25 (NEW, ATK-10; decide before router visit 1, because the CA's name constraints are fixed when it is generated).** The safe-box page stays at the address https://172.31.2.2:844, and his anti-phishing phrase is the marker. The alternative is a distinct name (sandooq.home.arpa) so the address bar differs by a word; it needs a RouterOS static DNS entry, the phone tunnel's Allowed IPs plus 10.77.0.1/32, and a router input rule for DNS from the phone only (the phone's WireGuard DNS would otherwise fail). [The address with the phrase.]
- **Q26 (NEW, PLAT-07; AMENDED in round 2, PC2-13; only if the P0 probe fails).** If the two-container probe shows the uid maps differ, the program's parts prove who they are with keys that image code pins at first start, with a receipt e-mail and nothing for you to do; si-feed (no secret) becomes readable by every workshop uid, not only the shadow twins. [Accept. Earlier text: each peer key approved by him on the safe-box page, which had no way to be done.]

========================================================================
## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
========================================================================

| Id | Item | Settled by |
|---|---|---|
| U1 | router pytest factor (assumed 5-6.3x, up to 9x for asyncio) and shard efficiency | SI10 |
| U2 | RSS and VmPeak per test shard and per shadow twin on arm64 | SI10, SI21 |
| U3 | RouterOS container semantics: memory-high and memory-max with over-committed maxima, memory.events visibility, whether memory.stat and memory.pressure (CONFIG_PSI) are visible for the UM measure of MX-2, whether container root can remount a mode=ro mount rw, per-veth address-lists, whether `/container/envs/set ... list=` works on an existing entry (SI9 V0), the root-dir per image version and mounts surviving a re-create (C-SB27). (Settled from the RouterOS 7.24 docs: mode=ro exists; there is no start-order property; memory-max terminates the container) | SI10; SI9 and SI14 kits; C-SB14 |
| U4 | the source address sbweb sees for the phone (WireGuard, with 172.31.2.2/32 in its Allowed IPs) and the laptop (NAT) | SI9 acceptance (the phone check) and SI10 |
| U5 | per-CLI flags that turn off project settings, hooks, MCP and web tools: Claude Code `--safe-mode` and `--setting-sources` on the pinned 2.1.292; Codex edit-only without Landlock on kernel 5.6.3; Copilot, Grok, Kimi and Gemini equivalents; and the live confinement probe (a coder cannot read its own sign-in) | SI19 `--help` capture and probe |
| U6 | one subscription signed in from two containers (quota sharing, token refresh) | SI19 |
| U7 | iOS Safari keeping an HttpOnly cookie for an IP-literal origin for 180 days, and trusting a second, name-constrained private-CA TLS origin | SI8 on his phone; SI28 |
| U8 | whether two closePosition stops, or a closePosition stop and a reduce-only stop, can coexist per side on Binance, and the exact error code (third-party sources give -4130 for closePosition stops); whether a reduceOnly quantity STOP_MARKET can coexist with a closePosition STOP_MARKET on the same side, which decides the zero-gap bridge of G14 (6) (QR2-08); it decides gate.replace_stop's cancel-first branch and B1 duplicates. Kraken's twin is U-KR-30 (KR24 D4) | SI6 against DOC and FakeBinance |
| U9 | compression.zstd present in the image's CPython build | SI21 |
| U10 | the Kraken write table, signer details, private WebSocket auth and permission read, the leverage preference fields, the E_kr fields collateralValue and marginEquity, and the PnL preference: settled by 6.D (E_kr = min(collateralValue, marginEquity); the PnL currency per symbol, KR-W5); the open Kraken items are kr-design's U-KR-* (U-KR-2 path forms, U-KR-6 fee schedule, U-KR-28 the 1% IOC, U-KR-30 two stops) | 6.D, then KR15, SI2, SI4, SI5, SI6 |
| U11 | c_v and the tier basis per venue against the venue's own liquidation price (P5 H5-07, 0.5%); closed for Kraken by 6.D (c_v = F_V, USD-notional tiers), pending H5-07 | SI6 differential tests and the P5 per-fill comparison |
| U12 | whether the Bybit /v5/trade socket accepts the private-stream auth payload; the OKX WebSocket order op on the private socket (DOC copy says yes); Binance session.logon | SI5 DOC re-read; treated as true meanwhile |
| U13 | native signing, guard and socket-hop latency on the A72 (target 3 ms p99) | SI5 (amd64) and SI10 (router) |
| U14 | git and the workshop role in the image | SI14 / FN30 |
| U15 | CIJ volume per day, raw and compressed | SI21 |
| U16 | SO_PEERCRED across containers through shared folders (identical uid maps) | brain P0 (BR-O1) before SI9 and SI14; PA-2 and PA-3 are written in 4.4 and built in SI5 |
| U17 | network namespaces inside the workshop container (CLONE_NEWNET with the container user namespace's CAP_SYS_ADMIN, E9) | SI14 check C-W9. Fallback: none; SI14 blocks, and the lead brings the choice to him |
| U18 | SCHED_IDLE and nice across containers (expected to order only inside the workshop); the cpu-list value format and numbering | SI10 and C-W13 |
| U19 | the vendor API host lists for the workshop egress, auth and refresh hosts included; the list limits coders and the mirror only | SI19 |
| U20 | field names of Binance /fapi/v3/account and positionRisk and their Bybit, OKX and Kraken equivalents for the guard view; the funding and leverage fields | SI6 against DOC and the fakes |
| U21 | Gmail handling of self-addressed receipts and the phrase line; the about-500-a-day limit | SI7 and the FN34 setup test |
| U22 | the RouterOS policy route of the relay for the sbox address, with fallback to the direct line, the container bridges kept local (dst 172.31.0.0/16 before the sbox rule; PC2-11), and the removal of the 172.31.0.2 rule; the time the via-exit route needs after a boot (PC2-18) | SI9 with .cache/static-ip/RECOMMENDATION.md; C-SB20 |
| U23 | core stop-to-S11 on the router under 120 s | SI28 router drill |
| U24 | Copilot CLI reporting the underlying model (reviewer independence) | SI20 |
| U25 | whether `/usage` works through `claude -p` stream-json on the pinned 2.1.292 and costs no quota; the unit of resetsAt; Codex's rate-limit fields | SI19 |
| U26 | whether healthcheck-cmd and /container/shell processes run as root inside the container's PID namespace (root.sock accepts pid ≠ 0 only); the healthcheck-status string RouterOS shows (PC2-17) | SI9 acceptance (readlink /proc/self/ns/pid against /proc/1/ns/pid) and SI10 |
| U27 | the Yama ptrace_scope value in trader-brain on kernel 5.6.3 (attestd's CLI pipes are same-uid-safe only by design, not by Yama) | SI6A (C-AT1) |
| U-replay | replay speed of SHADOW-R on the router (assumed 4-8x real time) | SI21 benchmark |
| U28 | the Bybit side of QR2-03: that a leverage decrease on an open isolated position draws on available balance (error table 110012/110044; the docs host was unreachable in round 2). Treated as true and failed closed (flat-only on every venue) | SI6 against DOC and FakeBybit |
| U29 | the GIL-hold bound of the incremental decoder on the A72 (target at most about 2 ms per hold) and whether the table-decode child fallback is needed (PC2-12) | SI5 perf and SI10 |
| U30 | the sbweb and sbgk VmData peaks and thread counts that set MX-2's caps (PC2-05) | SI8 load test and SI10 |
| U31 | each pinned argv CLI (agy, grok, copilot, kimi) accepting its prompt from stdin or a file (PC2-14) | SI19 probe |
| U32 | whether a Kraken account is on a schedule above F_V (U-KR-6); settled live by G6K's first DRILL fill measurement | DR-9-V D6 and G6K |

========================================================================
## 11. DESIGN HARDENING LOG (2026-10-16)
========================================================================

The round ran five lenses (guard-bypass, guard-math, router-feasibility, plan-consistency, user-intent). Each critical and major finding was checked by an independent refuter; where the refuter gave a better fix, that fix was applied. Minor findings were applied when clearly right and cheap. Every recorded user decision is kept; where a finding needed a new decision, it became a question in section 9 (Q23-Q26) or an AMENDED question that states the earlier default.

**Cross-finding decisions** (where two findings proposed different fixes for one place):
- **Stop credit in A_v** (ATK-03 versus QR-01, QR-06, QR-11). ATK-03 proposed "always the looser of the declared stop and the tightest valid stop". The plan instead lets S*_pos ratchet tighter only under WHOLE VALID_STOP cover, and makes any cancel or amend that removes that cover RISK_INCREASING (G14 (3)). This closes the same hole (a tighter stop cancelled as risk-reducing) and keeps QR-11's rule that a break-even stop uses no headroom.
- **attestd** (ATK-06 versus PLAT-01). Taken: ATK-06's SAFE_BOX attestd (uid 1120) with new runner uids 1131-1139, which keeps brain authority inside the safe box as readme :173 item (2) requires. PLAT-01's image launcher is folded in as the supervisor's root spawn helper (IMAGE), with its Codex --json rule, the root-owned run dir and the Yama check (U27).
- **Workshop egress** (ATK-12 versus PLAT-02). Taken: loopback-only job namespaces that fail closed (ATK-12). PLAT-02's fallback "testrun shares best-effort egress" was not taken; if SI14 shows namespaces cannot be made, SI stays blocked and the lead brings the choice to him (U17).
- **The relay rule for 172.31.0.2** (ATK-10, CA-29 versus PLAT-18's "decide by measurement"). Taken: removal. A phished key must not be able to sign from a bot container, and G18 needs sbox's IP to carry only gate traffic. Public data already stays on the home line in the first draft (4.1).
- **Codes by e-mail** (ATK-13 versus ADV-17's fresh code per reminder). Taken: ATK-13 (row :180 forbids sign-in codes in e-mails). Approvals use a non-secret fingerprint; ADV-17's queue, URGENT and REBASED rules are applied.
- **Fast budget** (CA-12 versus QR-15). Both applied together: the fast ladder stays global (MV :348 (d)), and the fast budget and latch are per venue AND total (readme :158 Q8).
- **Price band** (QR-16 and CA-11 versus ATK-18). Taken: the one-sided band against max(mark, ask) with tolerance, plus a second bound against the mark widened by his spread cap, so a pumped book above mark is refused while honest IOC caps pass.
- **Container check and question numbering.** Several findings proposed the same numbers (C-SB11, C-W9, HSI5). They were renumbered: C-SB11..C-SB26 and C-SB8b, C-W9..C-W15, C-AT1..C-AT2; HSI5 stays prompt injection.
- **Memory.** MX-2 (ATK-04, PLAT-08) and the safe-box judge re-run (ATK-08) need more room in trader-sbox: 0.625/0.75 GiB, with trader-workshop at 1.875/2.25 GiB, so the total of the maxima stays 13.0 GiB (PLAT-10's shard formula absorbs it).

| Id | Severity | Outcome | Where and why |
|---|---|---|---|
| ATK-01 | critical | applied (refuter's better fix) | Human-act verbs only on the private web.sock (4.4); sbox checks the device itself (no WebCrypto, WebKit 7-day cap); link/sbox read-only in vps (4.1); 6.B matrix; C-SB11, C-SB12; SI5 mutations; HSI3. The attest.sock sibling is closed by ATK-06 |
| ATK-02 | critical | applied (better fix) | gate.read GET-only with exact READ rows (4.4, 4.6); Row.kind and read_allowed(venue, method, path) (SI2); mutations on unrefused write paths, not close-position; HSI2 |
| ATK-03 | critical | applied, with the A_v crediting rule taken from QR-01/QR-06 (see above) | VALID_STOP forms per venue, including MV's Bybit order/create form (4.5); zero sentinels are cancels; B1 places exactly a VALID_STOP; B1 at 10 s per QR-17, not 3 s; tests G-P7 and HSI2 |
| ATK-04 | critical | applied (better fix) | Admission control: check at accept, per-uid quotas, 64 KiB frames, 1 s deadline, listen after protect, SBOX_UNSTABLE (4.4); RouterOS restart policy and the memory-max fact (4.1, fail-closed table); RLIMIT_DATA, not AS; no oom_score_adj reliance; HSI6 case; C-SB13, C-SB25 |
| ATK-05 | critical | applied (better fix) | G18 IP weight with GUARD, PROTECT and CORE lanes at 50%; unfiltered reads costed, not refused; CANCEL_UNKNOWN via the journal, not the view; section 8 bound 2,040 < 2,400; residual in 4.2 |
| ATK-06 | critical | applied (better fix; merged with PLAT-01) | attestd (4.7), new task SI6A, uid split, deciders.toml as SAFE_BOX, link/sbrel, Brain AMENDMENT 6, CORE_PREFIXES without attest, HSI4. SG6 restated with its residuals |
| ATK-07 | critical | applied (better fix) | Safe-box intake copy, token {kind, sv, parent_sv, approval_id, not_after}, high-water mark, consumed set, unpack filters, local start check, ROLLBACK tokens, build sandbox (4.13, F9); sb-inbox never in vps; C-SB15..C-SB19; HSI4 |
| ATK-08 | critical | applied (better fix) | Cards without AI prose and SafeBox.dc.html deviations (4.8, 4.13, SI8); URGENT from sbox's records; peers.toml and egress.toml as LOCKED data; the judge never imports candidate code (4.11); the judge re-run in trader-sbox as sbtest 1013; sbgk builds SAFE_BOX review input (F7); HSI4. The proposed fixed line "reject if the developer did not tell you" was not taken (it pre-judges row :173's bot proposals) |
| ATK-09 | critical | applied (better fix; merged with PLAT-02) | Launch profile as the primary defence with managed settings and a live confinement probe (4.14 #5, SI19); exit scan as backstop (F5); bench renders TASK.md (F4); SG1 corrected; C-W10, C-W11; HSI1 |
| ATK-10 | critical | applied (better fix), with part D made optional | Relay rule for 172.31.0.2 removed (4.1, C-SB20); anti-phishing phrase, footer and key receipts (4.8, 4.17); SAFEBOX_IMITATION flag (4.9); HSI3 case. The distinct name (part D) needs an extra DNS path from the phone (the phone's WireGuard DNS would fail without it), so it became Q25 with "the address plus the phrase" as default |
| ATK-11 | major | applied (better fix) | Registration rules 1-8: recv_ns freshness, strict parse, binding by pack_hash, the full RISK veto, cap from recv_ns, consumed call_ids (4.7); OP10 hand-off for armings; SI6A goldens; HSI2 |
| ATK-12 | major | applied (better fix) | Loopback-only job namespaces, fail closed; DNS rule; best-effort statement; SHADOW in namespaces (4.1, 4.12); U17; C-W9. The CONNECT proxy was not added (it cannot see the Host header) |
| ATK-13 | major | applied (better fix) | Pairing by a non-secret id approved at the RouterOS terminal; no codes in any e-mail; approvals by fingerprint on the paired page; renewal from a device; pair verbs on root.sock; Q2 amended; HSI3; U21 |
| ATK-14 | major | applied (better fix) | Closed template schemas, budgets with an sbox reserve, alert.rsc cap, sanitizer code points and folding (4.17); FN33 hand-off; SI7 tests; HSI3, HSI6 |
| ATK-17 | major | applied (better fix) | Rules SF-0 and SF-1 (4.1); repo.git private to the workshop with signed exports; sb-active for the judge (TW11); C-W12, C-SB18. The "leak the bench key into outputs" sub-claim was unproven and is covered by the generic rules |
| QR-01 | critical | applied (better fix) | Cover, whole cover and S*_pos; cancels that remove cover are RISK_INCREASING; G14 rewritten; B1 on cover; G-P7; mutations; HSI2 cases |
| QR-02 | critical | applied (better fix) | Funding data, F_next, G6F (race), F_next in A_v, mandatory B3 under his switch, SG3 residual, 6.A G6F and P4's L_u, goldens |
| QR-03 | major | applied (better fix; merged with ADV-08) | Categorical-by-cited-snapshot rule with facts_seq, mark_event_ms and the 24 h hash list (4.5, 6.A); _RACE codes; KS-11 goldens; authority time fence |
| QR-04 | major | applied (better fix) | G13 mirrors the venue counters with core 50% and an SBOX tier; GUARD.RATE retryable once for protection (6.B E11); flood containment; no queue in sbox |
| QR-05 | minor (refuter downgraded) | applied (better fix) | Clock-unknown row holds risk-reducing requests 2 s and answers NOT_READY(CLOCK), retryable; G3 no longer lists the clock; no signing with the host clock |
| QR-06 | critical (refuter raised) | applied (better fix) | G14 (1)-(6), gate.replace_stop, U8 rewritten, MV29 D4 hand-off, frozen tests |
| QR-07 | major | applied (better fix) | Mark-trigger parameters required PRESENT on stop rows (4.6); VALID_STOP definition; B1 forms; E12 keys become frozen mirrors; optional B1 trigger (c) applied |
| QR-08 | major | applied (better fix) | m_eff from the tier read with c_v; guard.leverage_bound; VIEW_STALE and BRACKET_CHANGED as races; PF1 replaced by backstop B4; U11 replaced |
| QR-09 | major | applied (better fix) | L_g from sbox's own writes, reads and stream; mismatch kinds; leverage increases checked against resting entries; tests |
| QR-10 | major | applied (better fix); part (c) needs his decision | Unified leverage bound for every contract and side; inverse W in USD; G-P5 corrected; goldens. Measuring COIN-M limits in USD is Q24, and COIN-M stays locked until he answers |
| QR-11 | major | applied (better fix) | A_v as the worst E_v fall (closed form proved equal to the subset brute force when X ≤ u, G-P8); G10 on the same basis; Q4 and C9 wording |
| QR-12 | major | applied (better fix); G9g needs his decision | SG3 and 4.2 state the gap residual with numbers; section 1 says it in Arabic; Q23 (G9g) proposed yes. The per-family slippage table (optional part E) was not applied |
| QR-13 | major | applied (merged with CA-12, ADV-09) | Per-venue ladders, global fast ladder, resets by the stop's scope (G17, 6.A R8, section 5) |
| QR-14 | major | applied (better fix) | Rule GV-0 (4.5); per-venue UNRESTORED in 6.B E13; fail-closed row; tests |
| QR-15 | major | applied (better fix) | Fast budget and fast latch per venue and total; FAST_step global; GuardFacts fields; 6.A values |
| QR-16 | major | applied (better fix; merged with CA-11 and ATK-18) | One-sided G12 with tolerance; race only, digest and ticket, never S1; F2 wording; 6.A and 6.B E14 |
| QR-17 | major | applied (better fix) | B1 from sbox's event view at 10 s, on stream cancel or expiry at once, and on under-cover after an ADD; the -4137 fallback; Q6 amended |
| PLAT-01 | critical | applied, merged into ATK-06 | See the attestd decision above |
| PLAT-02 | major (refuter downgraded) | applied (better fix), except its testrun-egress fallback | SG1 and residuals; DNS; the coder confinement rule; J1 candidate-config tools as testrun with keys from the active release (4.11); C-W10, C-W15; mirror stays in the workshop (C32). The container split was not taken |
| PLAT-03 | major | applied (better fix; merged with CA-03, ADV-11) | The three-part phone route without new keys (4.8); RS8 hand-off; the dst-nat warning; SI9 acceptance check |
| PLAT-04 | major | applied (better fix; merged with CA-13, ADV-07) | Permission states with per-venue UNKNOWN that clears itself, RELAY_PATH and KEY_REJECTED by pattern (4.5); the relay fallback kept (no mangle rule); 6.B section 4 and E13; SI28 relay drill |
| PLAT-05 | critical (refuter raised) | applied (better fix) | Per-folder rw/ro modes with the caveat that ro is not a root boundary (4.1); the private sockets; C-SB14 and C-AT2; U3 rewritten |
| PLAT-06 | major | applied (better fix) | Mounted-in column; si-out mounted in sbox; sb-active; policy.get on sbgk.sock; the SI22 hand-off reworded, not removed |
| PLAT-07 | major | applied (better fix) | Peer-auth variants PA-1, PA-2, PA-3 (4.4); P0 gates the SI9 and SI14 kits, not SI0 or SI5; Q26; U16 |
| PLAT-08 | major | applied (better fix) | MX-2 budget and the classify child with UNCLASSIFIABLE (4.1, 4.9, SI12); C-SB22; C1 reason 3 |
| PLAT-09 | minor (refuter downgraded) | applied (better fix) | 14 visible cores; workshop cpu-list 10-13 inside BR6's set; C-W13; U18; section 8 |
| PLAT-10 | major | applied (better fix) | Shard-count formula; the R1 twin as the parent release, one at a time, stopped during J3 and caught up from the CIJ (4.11, 4.12); no global memory-max |
| PLAT-11 | major | applied (better fix) | No RLIMIT_AS; RSS polling; MALLOC_ARENA_MAX; FSIZE from the snapshot size; RESOURCE_CAP as INFRA (4.16); SI10, SI21, C-W14 |
| PLAT-12 | major | applied (better fix) | 2 spares per host (GENERAL and PROTECT) as frozen constants; sender pools; tests; P10 keys retired. The bot-tunable policy value was not taken |
| PLAT-13 | minor (refuter downgraded) | applied (better fix) | write.status with tx2_boot_id; JOURNAL_TAIL_CUT; CP-PWR; C-SB8b |
| PLAT-14 | major | applied (better fix) | Slot protocol with STATE, pending and tries; the local start check; expand-only migrations after confirmation; the single-instance flock; FN33 upgrade rule; the LX L10 hand-off; C-SB24 |
| PLAT-15 | major | applied (better fix) | Restart policy, healthcheck and the start and stop scripts (4.1, 6.C FN33); C-SB23; U3, U26 |
| PLAT-16 | major | applied (better fix) | Weekly ledger, vendor usage thresholds, quorum guard, abort on the first warning (4.16); Q12 amended; U25 |
| PLAT-17 | major | applied (better fix) | THROTTLE at the test boundary and HOLD; active-time deadlines; VOID_PAUSED; si-bench run ids (4.11, 4.16, F4) |
| CA-01 | major | applied (better fix) | HALT only from his presses (portal, deploy, root, core forwarding); per-venue STOP never HALT; GO LIVE clears HALT; sictl has no stop verb (4.4, 6.B section 4) |
| CA-02 | minor (refuter downgraded) | applied (better fix) | The durable venue_switch record and its rules (SI7); no START after connect or GO LIVE |
| CA-03 | major | applied, merged into PLAT-03 | — |
| CA-04 | major | applied (better fix) | mail_identity in sbox.db, set by the root wrapper and the page; the other alert settings stay core keys (4.17, FN12 hand-off) |
| CA-05 | major | applied (better fix) | Save rebinds consent in the same transaction; the lva_ binds consent_id; LiveGate (3) compares hashes; working limits and steps excluded (6.B section 4, 6.A M5) |
| CA-07 | major | applied (better fix) | SI28-F with a rehearsal sbox on loopback fakes, C-SB26; SI28-R on the router; no CANARY token before the first GO LIVE (WAITING_LIVE) |
| CA-08 | major | applied (better fix) | Policy profile REHEARSAL, valid only before the first LIVE consent (4.16, SI28); no ManualClock in sbox |
| CA-10 | minor (refuter downgraded) | applied (better fix) | G16 covers every book; no canary while a manual session is open; the banner; USER_ABORTED; Q10. Exempting MANUAL was not taken (a canary escape) |
| CA-11 | major | applied, merged into QR-16 | — |
| CA-12 | major | applied (better fix), fast budget kept as in QR-15 | — |
| CA-13 | major | applied, merged into PLAT-04 | — |
| CA-15 | major | applied (better fix) | SI9 no longer waits for FN18; seccomp added by FN18 with C-SB3's clause (6.B E19, 6.C) |
| CA-16 | major | applied (better fix) | P5 E3 GUARD_BACKSTOP with sbox_sent_cids; E13 write.status lookup; guard roles refused from core (4.4) |
| CA-17 | major | applied (better fix) | GUARD gates on the LIVE book only; PaperGuardFacts (6.A R10, R11) |
| CA-18 | major | applied (better fix) | The MV22 verb cut, core's switch read from GuardFacts, MV28 portal changes (6.B E17, 6.C MV) |
| CA-19 | major | applied (better fix) | New brain-lane task BR-AUTH (6.C); OP10 hand-off; DRILL kind added to the AuthorityStatement |
| CA-20 | major | applied (better fix; merged with ADV-05) | HUMAN_FREEZE and AUTO_FREEZE, RED_FIX lane, AUTO_CAP, the e-mail (4.16, 4.17, SI26) |
| CA-21 | major | applied (better fix) | CIJ, shadow outputs, logs and transcripts under the storage governor; transcripts recorded and never deleted (4.12, 4.16, F4, section 8) |
| ADV-01 | major | applied; changes a taken default, so Q7 is AMENDED | Every venue trades at the canary cap; PAUSE stays available as canary.other_venues; the cadence stays in sbgk policy (not bot-tunable); the uid-1008 idea was dropped |
| ADV-02 | major | applied (better fix) | The drill set at canary start with N per kind, a reserved slot and fee caps (4.13); SI23 tests |
| ADV-03 | minor (refuter downgraded) | applied as CA-10's design | MANUAL is not exempted; disclosure and the no-canary-during-session rule instead |
| ADV-04 | major | applied; Q14 AMENDED | NO_GAIN kept and marked; UNMEASURED claims; FIX_FAILURE red-on-base; REFACTOR and SPEED without a gain statistic (F3, P11, SI18, SI23) |
| ADV-05 | major | applied, merged into CA-20 | — |
| ADV-06 | major | applied (better fix) | Staged releases during HALT and human-only stops, activated at his START; latches do not pause or block deploys (4.13, 4.16); F10 policy list |
| ADV-07 | major | applied, merged into PLAT-04 | — |
| ADV-08 | major | applied, merged into QR-03 | STOP_SIDE_MARK, AUTHORITY_EXPIRED and SETTING_NOT_FLAT as races; S1's unprotected-position trigger confirmed by a fresh read |
| ADV-09 | major | applied, merged into QR-13 | The reset trigger stays "any automatic stop" (row :168); only its scope changed. The optional loss-only default was not taken |
| ADV-10 | major | applied (better fix) | INVARIANT and PIN frozen files; LOCKED limited to invariants, domains, verbs and loosening (4.9, 4.6); SI12 goldens |
| ADV-11 | major | applied, merged into PLAT-03 | — |
| ADV-12 | minor (refuter downgraded) | applied (better fix) | Baseline recorded by the GO LIVE press; SI28 legs by the lead with a revoked test device; trust pins by image code; the FN34 TOFU step removed |
| ADV-13 | major | applied (better fix) | The touchpoints table and the extended budget (4.8); reminders before device expiry; batched router blocks and image imports; a coder sign-in expiry does not stop SI (4.16); Q1 now says two visits. Merging the SI9 and SI14 router blocks was not taken (SI14 needs image 0.3.0, long after SI9); the "pair.request on sbweb with an e-mailed code" part was superseded by ATK-13's device renewal. "No idle expiry" was already true |
| ADV-14 | minor (refuter downgraded) | applied (better fix) | Section 1: the single point of failure, the gap residual with numbers, the 24 h canary maximum, the watch windows |
| ADV-15 | minor (refuter downgraded) | applied (better fix) | Section 1 lists Q14, Q17, Q18, Q19, the Q7 alternative and the new Q23-Q25; section 9 stays English as in P17, MV and KR |
| ADV-17 | major | applied (better fix), its code parts superseded by ATK-13 | 1 normal and 1 URGENT pending, URGENT from sbox's records, REBASED, the parent sv in the token, the 48 h reminder |
| ATK-18 | minor | applied, modified | The mark bound widened by his spread cap refuses a pumped book without refusing honest IOC caps (G12) |
| ATK-19 | minor | applied | Manual sessions name their venues and up to 5 symbols (G5, 4.8) |
| ATK-20 | minor | applied | A new name-constrained CA inside sbox; old key shredded; C-SB21; FN17 and FN34 hand-offs |
| ATK-21 | minor | applied | stream.listen_key removed; the Binance user stream relayed by sbox; the listenKey is a secret (law 4) |
| ATK-22 | minor | applied | Own bridges; ingress matched by interface; bridge-source drop; no srcnat; "no new connections to the LAN" (4.1) |
| QR-18 | minor | applied | HWM in NAV units of the MV ledger; goldens in SI1 |
| QR-19 | minor | applied | Freshness from a healthy private stream; polls at half the limit (G3, SI6) |
| QR-20 | minor | applied | G8 counts distinct venue-symbol pairs |
| QR-21 | minor | applied through ADV-01 and ADV-02 | No pause by default; the drill set makes PASS possible in about 1 h. The automatic PAUSE switch on a 3 h median was not needed |
| QR-22 | minor | applied | Kraken leverage preference, portfolioValue, PnL preference, deprecated fee endpoints (4.5, 4.6, KR hand-off). Superseded for E_v, f_v and the PnL preference by 6.D (round 2: QR2-02, ATK2-02, PC2-06) |
| QR-23 | minor | applied | B2 repeats every 5 s, IOC then MARKET |
| PLAT-18 | minor | applied; the relay-rule part decided by ATK-10 | SMTP on tcp/587; DNS to the gateway; vendor auth and refresh hosts in SI19 |
| PLAT-19 | minor | applied | 3 ms p99 and 6 ms p99.9 targets with the basis; the market view in its own thread; OP13 two-process perf |
| PLAT-20 | minor | applied | Every guard timer on the exchange-corrected clock; refusals while the clocks disagree; SI1 goldens |
| PLAT-21 | minor | applied | CIJ encoding and compression on a writer thread; raw versus compressed stated (U15); K6 (c) with the journal on |
| PLAT-22 | minor | applied | The signin ForceCommand account on the workshop (SI19); B11 no longer serves the workshop |
| PLAT-23 | minor | applied | WAL with batched NORMAL commits off the gate path; FULL for durable state (4.18) |
| CA-22 | minor | applied | M§58 amendment in L-4 and Q20 |
| CA-23 | minor | applied | KS-10, KS-11, KS-12 |
| CA-24 | minor | applied | Law 2 names the automatic DR-9/MV29 drills and the canary drill set |
| CA-25 | minor | applied | 6.B names E3, E10, H1, H2 and H4; 6.A names H2 and H3 |
| CA-26 | minor | applied | tests/invariants/test_attest.py is created by SI6A |
| CA-27 | minor | applied | step.reset {venue or ALL, ladder or ALL}; R8 calls it |
| CA-28 | minor | applied | The GO LIVE package from sbox's reads with core's recon as a labelled fact (4.8, 6.B) |
| CA-29 | minor | applied through ATK-10 | The 172.31.0.2 rule removed; C-SB20 |
| CA-30 | minor | applied | START after the total-loss stop needs a new reference capital or a deposit (4.8) |
| ADV-18 | minor | partly applied | The metric catalogue split (hard-guard metrics frozen; the rest in a sictl catalogue). The generic free-text notice template was rejected: it contradicts ATK-14's closed schemas |
| ADV-19 | minor | rejected, except the Arabic reason | 14 days stays the default for bot-added packages: a fresh-release cooldown is a main supply-chain defence and the workshop holds coder sign-ins. Section 1 now states all the rules and the reason |
| ADV-20 | minor | partly applied | sbox records the actor and source of every HALT. The SYSTEM-halt clearing rule is moot: after CA-01 only his presses can set HALT |
| ADV-21 | minor | applied | The two Arabic wordings fixed in section 1 |

**Open items this log leaves to him:** Q23 (gap budget, proposed yes), Q24 (COIN-M limits in USD; no default), Q25 (page address, proposed the address with the phrase), Q26 (only if P0 fails), and the AMENDED defaults of Q2, Q3, Q6, Q7, Q10, Q12, Q13, Q14, Q15 and Q19.

========================================================================
## 12. DESIGN HARDENING LOG (round 2, 2026-10-17)
========================================================================

Round 2 ran three lenses (guard-bypass-2, guard-math-2, feasibility-consistency-2). Each critical and major finding was checked by an independent refuter; the refuter's severity is the one recorded below, and where the refuter gave a better fix, that fix was applied. Minor findings were applied when clearly right and cheap. kr-design's "Notes for the SAFE BOX reviser" were honoured: its hand-off [J] is section 6.D, and every note is applied to the section it names. Every recorded user decision is kept; where a change touches a taken default, the question is AMENDED with the earlier default stated (Q5, Q26), and Q23's default is made an explicit switch of his.

**Cross-finding decisions:**
- **G7, one line or per side** (ATK2-01 versus QR2-12 and PC2-06 (h)). Taken: the ONE inverse-long line for every venue, the refuter's "acceptable simpler alternative" and kr-design's own round-2 note ("one formula, the SAFE BOX's"), with c_v = F_V on Kraken and Kraken tiers on the USD notional. The per-side linear line was rejected because it breaks the inverse-long (COIN-M) guarantee in 14,056 of 14,394 cells; guard.leverage_bound now returns L_max so core never re-derives it.
- **Kraken constants** (ATK2-02, QR2-02, QR2-11, QR2-12, PC2-06). Folded into one change: 6.D inserted; E_kr = min(collateralValue, marginEquity); f_v per venue (KRAKEN 0.0010); the conv factors for USD pools; the history and auth read rows; the Kraken clock exception; G6K as the guard's own fee check.
- **Binance IP weight** (QR2-10 versus PC2-01). Merged: PC2-01's CORE_REDUCE lane with a 300 cap and the open-entry cancel exception, QR2-10's frozen BACKSTOP cap (120), fapi and dapi as one pool, CANCEL_TERMINAL keyed by (venue, segment, symbol, client id), and weight-0 reduce-only placements never held after a 429. Bound 1,890 < 2,400.
- **Backstop attribution** (QR2-07 with PC2-23). QR2-07's refuter text taken (S1 only when the release caused it; MARKET_BACKSTOP and GUARD_MODEL_DRIFT otherwise; B3 trims); PC2-23's "how S1 reaches trader-release" added as release_suspect in sbox's status, polled by trader-release every 5 s.
- **G9g** (PC2-07 with QR2-14). G9g is ON by default as his switch guard.gap_budget; QR2-14's mirror in R9 step 9 (it depends on L), PAPER gap terms, M105-M107 and the HEADROOM_* detector.
- **Gap numbers** (QR2-13 with PC2-24). L 21 and 72% everywhere; the lower-leverage case named; with QR2-03, a lower leverage can only be chosen while flat.

| Id | Severity (refuter) | Outcome | Where and why |
|---|---|---|---|
| ATK2-01 | major | applied (refuter's alternative, per kr-design's note) | One G7 line kept for every venue with c_v = F_V on Kraken (4.5 G7, C5, 6.A section 3, 6.D); SI1 goldens corrected (4.379% and 4.345%) plus the Kraken cells (MM 1% d 0.3%: 42; PF_XBTUSD d 0.487%: at most 38; MM 5% d 0.5%: 13); mutations "c_v omitted on Kraken" and "inverse line replaced by the per-side line"; the per-side linear line rejected (unsafe for inverse) |
| ATK2-02 | major | applied (better fix) | f_v per venue, KRAKEN 0.0010 from kraken.json (4.5 Notation W, 4.6, SI1, 6.A values, CeilingView); W golden 5.588 versus 5.2696; frozen test f_v[KRAKEN] × 10,000 ≥ fee_max_taker_bps; optional part (7) applied as G6K (the guard's own fee measurement) |
| QR2-01 | critical | applied (better fix) | φ_s = max(0, side × predicted, side × last) in 4.5, G6F, B3, GuardFacts, SG3 and the 6.A mirror; four SI1 goldens; G-P10; mutations; SI6 short-under-negative-funding B3 test; M107 in P4 |
| QR2-02 | critical | applied (better fix) | E_kr = min(collateralValue, marginEquity), portfolioValue display only (4.5, 4.6, 6.C, U10, QR-22 row); G-P8 oracle for the Kraken pool; goldens A and B; four mutations |
| QR2-03 | critical | applied (better fix) | Every leverage write is SETTING and flat-only (4.5 Effect, SETTING, G15, G7, X_pos, SG3, 4.6 rows, 6.B); not added to refused-by-name (state-dependent); SI6 tests on FakeBybit, FakeOKX and FakeBinance; HSI2 case with the corrected example; U28 for Bybit |
| QR2-05 | major | applied (better fix); Q5 AMENDED | RESET FLOOR in G17 (RESET_PENDING, k may only fall), B3 at the pre-reset steps while pre-reset positions stay open, GuardFacts steps_pending and b3_steps, 6.A R8 working values, KS-13, M57b, G-P11, goldens; the finding's own fix rejected (it deadlocks a flat venue) |
| QR2-06 | major | applied (better fix) | The guard's own E_v-basis NAV ledger (4.5 HWM_v, G9 H_v, nav_ledger table, 6.A GuardFacts and PaperGuardFacts, 6.C MV); goldens H_v 49.1 (the finding's 49.8 corrected) and 67.275; mutation |
| QR2-07 | major | applied (better fix; merged with PC2-23) | Attribution rule (4.5), S1 row, canary PASS with VOID_MARKET, C30, B3 trims by the smallest quantity, B4 on S*_pos and never at or beyond the entry; SI6 and SI23 tests; mutations; digest counts |
| QR2-08 | major | applied (better fix) | Binance zero-gap bridge in G14 (6); per-position protection lock; adopt-and-MOVE_NOT_APPLIED instead of a retry; B1 at S*_pos with a one-read stand-down; U8 third question; SI6 race tests; P5 E12 line; quantity stops for core not imposed (P5 C-22 kept) |
| QR2-09 | minor (refuter downgraded) | applied (better fix) | B1 and listen-after-protect at S*_pos, triggers (a) and (b) on S*_pos, (c) closes the whole open quantity, "would trigger at once" handled; s_star table in sbox.db; 6.D B1 row; P5 E3 RC-P07 keeps the tightest stop; SI6 goldens |
| QR2-10 | major | applied (better fix; merged with PC2-01) | G18 lanes BACKSTOP and CORE_REDUCE, one fapi+dapi pool, CANCEL_TERMINAL, the after-429 rule; section 8 bound; SI5 test and mutations; the finding's invented "SBOX tier 300" not taken |
| QR2-11 | major | applied (better fix) | Kraken reads: GET under /derivatives/api/v3 and /api/history/v3, exact rows orders/status and api-keys/v3/check, every other /api/auth/v1 path refused (4.6, refused list, 6.B, 6.C, 6.D); SI2 tests and mutations; SI4 path-form vectors; history pool in G13; 4.4 :473 left unchanged as the refuter advised |
| QR2-12 | major | applied (better fix, with ATK2-01's G7 choice) | 6.D inserted; f_v 0.0010; G6K; c_v = F_V on Kraken; USD-notional tiers; conv factors and the FX latch; golden PF_XBTUSD at most 38; the "kr per-side line for every venue" part not taken (see ATK2-01) |
| QR2-13 | major | applied (better fix) | SG3 gap text with L 21, 72%, 3.1-4.3 × W and the whole-venue case; C5 written as G7; C9; the section 1 Arabic example; the Q23 sentence; the L 15 golden |
| QR2-14 | major | applied (better fix) | G9g mirrored in 6.A section 3 and R9 step 9 (choose_leverage), account caps, verify_approval, P9 and H2; paper_guard_facts gap terms; the HEADROOM_GAP code and the HEADROOM_* detector; M105, M106 |
| QR2-15 | major | applied (better fix; effective only if Q24 = USD) | K_p coin-pool term in A_v and ΔK in G9 and G14 (3); W and G6 unchanged (P4 R5); SG3 third residual; Q24 text; G-P8 generator; goldens (a)-(c) |
| PC2-01 | major (refuter downgraded from critical) | applied (better fix; merged with QR2-10) | See QR2-10; plus the IP-ban residual in SG3 (covered by G9g); the finding's "only BACKSTOP after a 429" and its "SENT in 24 h" allowance not taken |
| PC2-02 | critical | applied (better fix) | Rule SF-P: private data mounts and a root-dir per version for trader-sbox and trader-workshop; the start rule with mountinfo and the vault binding (STUCK, never re-initialise); `trader-safebox init` and `restore`; sealed sbox export (FN32); C-SB27, C-SB28, C-W16; kits, touchpoints, Q1 |
| PC2-03 | major | applied (better fix) | UM (memory.current minus reclaimable file cache) replaces memory.events 'high' in MX-2, P3, THROTTLE, AUTO_FREEZE (24 h self-clear), C-SB22, HSI6 and FN35; fadvise on durable ranges; SI10 and U3 measures; E31 |
| PC2-04 | major | applied (better fix) | web.sock gains view {section}, halt, venue.stop, si.freeze and release.rollback_parent (through release_suspect, no new peer); the "none exists on sbox.sock" rule narrowed to widening verbs; 4.8, 6.B matrix, SI0, SI5 and SI8 tests and mutations; pair.status was already there |
| PC2-05 | major | applied (better fix) | RLIMIT_DATA counts thread stacks (E32): 1 MiB thread stacks, caps from measured VmData, sbgk hard limit 128 MiB for the classify child; sbweb as an asyncio TLS server with a handshake timeout and idle eviction; SI8 load test; SI10; U30; RLIMIT_STACK 512 KiB not taken |
| PC2-06 | major | applied (better fix) except parts | (a) reads, (b) KR-W5, (d) f_v, (e) E_kr, (g) the Kraken clock exception, (h) c_v = F_V, (i) VALID_STOP wording and B1 (b): applied through 6.D and the notes; (c) wording only, removed; (f) refuted (the 500 pool kept, the history pool added); a = 0.01 rejected (kr-design QR-12: it would refuse correctly sized core entries) |
| PC2-07 | major | applied (better fix) | G9g ON by default as his switch guard.gap_budget (SG4: only his Save turns it off); GV-0 stale terms; GuardFacts fields unconditional; SI1 golden (296.46 versus 370.57); G-P9; mutations; SI6 differential; digest {g}; section 1 and Q23 |
| PC2-08 | major | applied (better fix) | sbox.sock verb tls.portal_leaf for root (not deploy), a fixed leaf profile, a 24 h rate, a receipt and the notAfter − 21 d alarm; sbweb's leaf renewed by sbox; root valid 20 years; FN17 and C21 amended; SI0 pin, SI4 goldens, SI5 peer test, C-SB29 |
| PC2-09 | major | applied (better fix) | The approval key pinned at first use from sbox-written read-only mounts (4.8); the fingerprint in the attest hello and bench verdicts; repin wrappers per container; emulated containers pin their own key; 4.7, 4.13 step 8, SI6A, SI14, C-AT3, C-W17 |
| PC2-10 | major | applied (better fix) | Numbered visit-1 order V0-V8 in SI9 (key move without print, `trader-vault import-legacy`, trader-vps and trader-brain re-created, `trader-vps-check-nokey`, the old vault retired after recon MATCH), sbox-rollback.rsc, touchpoints, section 1, acceptance; `envs set list=` marked UNVERIFIED with a typed fallback |
| PC2-11 | major | applied (better fix) | The static-ip local rule widened to 172.31.0.0/16 by set ahead of the sbox src rule (unconditional), before and after checks, C-SB20 (b) and (c), U22 |
| PC2-12 | major | applied (better fix) | Incremental decode with GIL yields, gc control and setswitchinterval; 4.4 and section 8 corrected; SI5 perf with reloads; SI10; a table-decode child only as a fallback; the permanent sbmkt process not taken; U29 |
| PC2-13 | major | applied (better fix) | PA-2 keys made by image entrypoints, root-owned offer files, pinned by the trader-sbox supervisor with a receipt e-mail and no act of his; a signed PEER_PINS export for sictl; SI5 and SI9 tests; Q26 AMENDED |
| PC2-14 | major | applied (better fix) | F7 byte budget inside B2's 96 KiB cap, with a split or a new baseline and never a truncation; attestd's PROMPT_TOO_LARGE before spawn for argv prompts at 131,072 − 4,096 bytes; SI19 stdin or file probe (U31); SI6A and SI20 tests; E33 |
| QR2-16 | minor | applied | SI1 goldens 4.379% and 4.345%; the G12 golden at 60,121.0 and 59,879.1 with the 5 bps tolerance |
| QR2-17 | minor | applied | G6F removed from the categorical snapshot list (4.5, 6.A section 3); KS-11 golden FUNDING_RESERVE as a race; mutation |
| QR2-18 | minor | applied | GV-0 rule 4: a no-snapshot venue counts 0 in Σ R_v too; golden T 120 |
| QR2-19 | minor | applied | G3 mark freshness on a healthy subscription within the venue's quiet interval + 2 s (OKX 12 s, E35), else one keyless GET; the snapshot rule; golden |
| PC2-15 | minor | applied | "sbox -1000" dropped; an EACCES is logged and ignored; SI10 records the value |
| PC2-16 | minor | applied | /container/config memory-high and memory-max checked by the kits (stop unless unset or at least 7 GiB), never set; section 8 corrected |
| PC2-17 | minor | applied | The healthcheck reads status.json with defined exit codes and no socket; PID-namespace checks in the SI9 acceptance and U26; FN33's healthcheck-status syntax by /console/inspect |
| PC2-18 | minor | applied | start-trader waits up to 90 s for the via-exit route; sbox's quiet RELAY_PATH in its first 120 s; the SI9 interim script; U22 |
| PC2-19 | minor | applied | attestd enforces max_concurrent, the RSS cap, the timeouts and the output caps from deciders.toml; run-dir modes; Codex without -o; Brain AMENDMENT 6 B10; SI6A tests |
| PC2-20 | minor | applied | Workshop job admission by the sum of caps ≤ memory-high − 256 MiB; the R1 twin stops during si-bench runs; C-W18; section 8 |
| PC2-21 | minor | applied | A ping for every subscription; multiplexed connections; core's one subscription connection plus 5 request connections; SI5 test |
| PC2-22 | minor | applied | The HALT source recorded and e-mailed with the "press GO LIVE" line; S1 inside a halt-path release's watch window; touchpoint row; SI7 test |
| PC2-23 | minor | applied, merged into QR2-07 | The attribution rule plus release_suspect polled by trader-release (C30, 4.4 status, SI22) |
| PC2-24 | minor | applied, merged into QR2-13 | L 21 and 72% in SG3 and section 1 |
| PC2-25 | minor | applied | Touchpoints: mail set, the laptop SSH key, the P0 probe, Q25 before visit 1, two separate re-sign-ins; Q2 "two router lines"; the Q25 timing; section 1 lines on protection, visit 1 and re-sign-ins |
| PC2-26 | minor | applied | C-SB20's checkip from a throwaway check container on br-sbox with a temporary rule; kr-design's shared-IP hold is already withdrawn (kr :601) |
| PC2-27 | minor | applied | SI28-R's power-cut-with-positions and relay-with-position drills moved to SI28-F; SI28-R keeps what PAPER can exercise |
| PC2-28 | minor | applied | SI9 ships interim edits to LA-5's start script and a minimal sbox watch; FN33 absorbs them |
| PC2-29 | minor | applied | RELAY_IPS (a pinned set, changed only by his act) replaces the single relay IP in the key IP rule (4.5, 6.D G2) |
| PC2-30 | minor | applied | One permission re-read cadence (30 s for 2 min, 60 s up to 1,800 s, then 900 s) and one code NTC.GUARD_BLOCKED PERMISSION_UNKNOWN(v) in 4.5, 6.B section 4, E13 and 6.D |
| ATK2-03 | refuted | not applied | 500 cost per 10 s is Kraken's documented pool, and core's 50% equals kr-design's 250; G13 now states the split in full (core 250 = 175 + 75, SBOX tier 100, history pool 50 and 20), as kr-design's own note asks |
| QR2-04 | refuted | not applied | R in USD flows is his recorded definition (P4 AMENDMENT 4, MV 4.4, MVP-6); the refuter's optional disclosure and question were not added, because refuted findings are not applied |

**kr-design notes applied** (its "Notes for the SAFE BOX reviser"): the 6.C KR hand-off replaced; the 4.6 Kraken block replaced; the L-1 placeholder rule; U10 and the QR-22 row; E_v; W's f_v; SI1's f_v; the 6.A values; Data items 2 and 3; φ_s; the G7 basis and c_v, the G-P5 generator and U11; the clock row and SI5's behaviour, tests and mutations; B2, B3 and B4 on Kraken; G14 (6) for Kraken; the SI6 FakeKraken tests; GV-0 rule 6; G15 KR-W5; the G13 Kraken buckets; G18 for Kraken; the SI21 interim reserve guard; the 4.17 templates; the permission states; FN16. 6.D copies [J] with the round-2 edits marked R2, handed back in 6.C.

**Open items this round leaves to him:** Q5 (AMENDED: the reset floor, proposed yes), Q23 (the gap budget, ON by default, his switch), Q24 (COIN-M limits in USD; no default; its text now states the coin-wallet part), Q25 (to be decided before router visit 1), Q26 (AMENDED: no act of his). The lead records the Q5 and Q23 defaults in readme-answers when the plan is adopted (L-5).
- KR-J-LMAX (2026-10-17, after the Kraken round-2 completion): 6.D G7 for KRAKEN now also returns L_max, matching the 4.4 verb row and ATK2-01; applied from kr-design [J].


========================================================================
SI AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)".
**SI AMENDMENT FV (binds SI1, SI2, SI6, SI7, SI8 seams now; FV4, FV5, FV11, FV31 later).**
- Hand this text to the ACTIVE claimant of the SAFE BOX tasks on the HANDOFF work board ("Linux SAFE BOX foundation (existing
  SI3/SI7)", a Codex session today): never edit its files concurrently; the seam is added by that owner or after its claim closes.
- Split of ownership (one owner per piece): SI7 owns the product_switch record {venue, family, state ON|OFF, actor, ts, reason},
  its one-time first values (DEFAULT_SWITCH of .cache/fv-design/PLAN.md 5.1-5.5, journaled), its fail-closed rule (FV-L1) and its
  binding into CeilingView and ceiling_set_sha256 together with every 7.9 key and default; SI8 owns the READ-ONLY matrix (every
  non-futures cell disabled "قيد البناء" until built); FV4 owns the writer verb, readiness, the drill admission, permission
  acknowledgement, bot-capital entry and the e-mails. FV1 lands before the SI7 owner adds the record, so the record is built on
  the FV1 wire types. Until FV4 the matrix is read-only: a futures family can be excluded only through allowed_families (the page
  says so).
- CeilingView (guard_wire.py, trader_safebox/wire.py, parity test) carries product_switches and the 7.9 product numbers (FV1 seam);
  GuardFacts carries only sbox's readiness per (venue, family, segment). G3 refuses a RISK_INCREASING request whose family's switch
  is OFF or whose segment is not READY, the family worked out by sbox from its own instrument catalogue (FV-L2; an unknown symbol
  refused; a declared family that disagrees is GUARD.ENVELOPE_MISMATCH). Only the drill admission of 5.1 passes a NOT_READY
  segment.
- Readiness: every item computed by sbox from its own state (C-FV23): BUILT = its own allow-list rows with `licensed: true` (flipped
  only in the safe-box release after the group's verifier row, which he approves); DRILL from its own drill journal; ACCOUNT_MODE,
  KEY_PERMISSION, WALLET_FUNDED (bot_capital), AGREEMENT and ALLOWED_FAMILY from its own reads and records. Core's view is display.
- Effect: the per-product Effect text of .cache/fv-design/PLAN.md 7.8 is added to "Effect" (C-FV20); G-P7 and G-P8 extended to
  spot, stock and margin pools; uncovered spot, tokenized spot and stock quantity counts in A_v at full notional (7.8 G9).
- Scoped G4/G15: MARGIN_MODE = ISOLATED binds every futures position on every slot and every MAIN account; a SUB slot in cross holds
  options only (allow-list per slot, GUARD.SLOT_SCOPE), with the free-balance and zero-liability rules of C-FV3.
- Slots: connecting, renewing or losing a SUB or SPOT_API slot (FV31, his act) is a per-slot event: it never voids the global lva_
  and never trips the MAIN slot's futures; each slot has its own VENUE_ACCOUNT identity baseline; a withdraw or transfer permission on
  any slot still refuses everything everywhere.
- "Refused by name: every spot path or category" becomes "every path of a product that is OFF, unlicensed or not built"; SG2 reads
  "no path of an OFF product"; the mutation "Bybit category spot accepted" becomes "accepted while SPOT is OFF".
- G2 per product (C-FV2) from FV5, with the drift tripwire (a newly seen, unacknowledged permission refuses that venue).
- A class-H key added after GO LIVE arrives only in a safe-box release he approves, which rebinds consent in the same transaction
  (7.9); never an unattested change.


========================================================================
SI AMENDMENT FV 2026-10-23: FUTURES HAND-OFF H-FV1 (source .cache/fv-design/PLAN.md section 9.1)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.1 "Gaps that affect FUTURES now (found by the FV research and its review; hand to their owners before GO LIVE; LA-FV1)", copied verbatim by the lead action LA-FV1 on 2026-10-23. Owner in this plan: H-FV1: the SI6 owner. Its P4-H2 and P5-E13 parts are recorded in .cache/p4-design/PLAN.md and .cache/p5-design/PLAN.md.
- H-FV1 (named owners): Binance TradFi perpetuals pay a dividend "Special" funding (GET /fapi/v1/fundingRate rateType Special;
  income SPECIAL_FUNDING_FEE, DOC BN P6). P4-H2 (arithmetic hardening) makes P4's funding estimate count Special prints as adverse
  funding when published (inside P4's own hardening and verifier, so P4 behaviour changes only there); the SI6 owner makes G6F
  count them; P5-E13 recon classifies the income type. TRADIFI_PERPETUAL is ON at GO LIVE, so this is a futures fix, not FV work.


========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Source: web check of this plan's UNVERIFIED facts against official sources only (vendor and exchange API docs, help centers, official product pages, kernel and Python docs), accessed 2026-10-23. Evidence, one file per fact with question, answer, URL, quote and verdict: C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/si/ (INDEX.md). Append-only: no original line was changed. Lines with UNVERIFIED: 302, 410, 2106, 3087, 3369 (section 10, U1-U32), 3584; the appended amendments have none.
Totals: 12 VERIFIED, 2 CONTRADICTED, 5 STILL UNVERIFIED, 31 NOT WEB-VERIFIABLE.

- V01 (line 302 (also 3376, 2184); U3) NOT WEB-VERIFIABLE (needs the SI10 router measurement on his CCR2116 (set the maxima, read /container print and memory-current)): RouterOS over-committed memory maxima. URL: https://manual.mikrotik.com/docs/7.25/containers/; https://docs.kernel.org/admin-guide/cgroup-v2.html. Effect on the plan: None. MX-1 (no local model while a workshop job runs) stays the protection; SI10 remains the settling step.
- V02 (line 2106, 3584 (PC2-10), 3376; U3) NOT WEB-VERIFIABLE (needs /console/inspect on his router in SI9 V0): /container/envs set list= on an existing entry. URL: https://manual.mikrotik.com/docs/7.25/cli-reference/container/envs/. Effect on the plan: None. Keep the typed fallback recorded in PC2-10.
- V03 (line 2106 (PC2-16), 3293, 312, 3376; U3) VERIFIED: global vs per-container limit: the lower value applies; memory-max kills (swap off). URL: https://manual.mikrotik.com/docs/7.25/containers/. Effect on the plan: No correction. Note for the kits: line 312's 'RouterOS terminates the whole container' holds with swap off; V0 can record the swap state (swap-max) next to memory-high and memory-max.
- V04 (line 308, 309, 3376, 2184; U3) NOT WEB-VERIFIABLE (needs SI10 and the SI9/SI14 kits on his router (C-SB27)): memory files visibility, per-veth address-lists, root-dir, mounts across re-create. URL: https://manual.mikrotik.com/docs/7.25/containers/.
- V05 (line 341, 342, 3376 (C-SB14); U3) NOT WEB-VERIFIABLE (needs C-SB14 on the router): container root remounting a mode=ro mount rw. URL: https://manual.mikrotik.com/docs/7.25/cli-reference/container/mounts/; https://man7.org/linux/man-pages/man7/mount_namespaces.7.html. Effect on the plan: None. The plan's conservative 'ro is not a boundary' stays until C-SB14; the expected C-SB14 result is a refused remount.
- V06 (line 314, 3399; U26) VERIFIED: healthcheck by exit code; status shows probe output. URL: https://manual.mikrotik.com/docs/7.25/containers/. Effect on the plan: None. Confirms the trader-sbox-health design of line 314.
- V07 (line 3399, 2169; U26) NOT WEB-VERIFIABLE (needs the SI9 acceptance check (readlink /proc/self/ns/pid against /proc/1/ns/pid) and SI10): healthcheck-cmd and /container/shell PID namespace and uid. URL: https://manual.mikrotik.com/docs/7.25/containers/.
- V08 (line 410; -) VERIFIED: no hardware key store on the CCR2116. URL: https://mikrotik.com/product/ccr2116_12g_4splus. Effect on the plan: None. The sentence at line 410 holds; its '(UNVERIFIED)' tag can be dropped when the plan is next revised.
- V09 (line 3087 (RS-KR); U8 / U-KR-30) VERIFIED: Kraken documents no stop uniqueness error (REPLACE_UNVERIFIED is an answer code). URL: https://docs.kraken.com/api/docs/futures-api/trading/send-order. Effect on the plan: None. The cancel-first branch stays OFF for KRAKEN until KR24 D4 (U-KR-30); KR24 D4 should check whether an overlapping reduce-only stop is answered wouldNotReducePosition.
- V10 (line 3374; U1) NOT WEB-VERIFIABLE (needs the SI10 benchmark on the router): router pytest factor. URL: no public source.
- V11 (line 3375; U2) NOT WEB-VERIFIABLE (needs SI10 and SI21 measurements): RSS per shard and twin. URL: no public source.
- V12 (line 3377, 2167; U4) NOT WEB-VERIFIABLE (needs the SI9 phone check (WireGuard on, Wi-Fi off) and SI10): source address sbweb sees. URL: no public source.
- V13 (line 3378, 1344; U5) VERIFIED: Claude Code lockdown flags exist. URL: https://code.claude.com/docs/en/cli-reference; https://code.claude.com/docs/en/headless. Effect on the plan: No correction. Optional for SI19: evaluate --restricted as a stronger documented lockdown for coder sessions.
- V14 (line 3378, 159; U5) CONTRADICTED: Codex confinement is Landlock. URL: https://github.com/openai/codex/blob/main/codex-rs/linux-sandbox/README.md; https://docs.kernel.org/userspace-api/landlock.html. Effect on the plan: Task text of line 159, the U5 row and the SI19 probe list changes (see corrected fact).
- V15 (line 3378; U5) STILL UNVERIFIED: Copilot, Grok, Kimi, Gemini lockdown flags. URL: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference; https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/cli-reference.md; https://docs.x.ai/build/cli/reference; https://moonshotai.github.io/kimi-code/en/reference/kimi-command.html. Effect on the plan: No text change. Expect SI19 to find no full lockdown for Gemini and Kimi; under the plan's rule they then review only.
- V16 (line 3378, 1347, 2392; U5) NOT WEB-VERIFIABLE (needs the SI19 live probe per CLI and version): live confinement probe. URL: no public source.
- V17 (line 3379; U6) NOT WEB-VERIFIABLE (needs SI19 with his sign-ins): one subscription from two containers. URL: no public source.
- V18 (line 529; U7) VERIFIED: WebKit 7-day cap on script-writable storage. URL: https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/. Effect on the plan: None. Confirms the reason at line 529 for using no WebCrypto or IndexedDB keys.
- V19 (line 3380, 831, 818; U7) NOT WEB-VERIFIABLE (needs SI8 on his phone and SI28): iOS HttpOnly cookie 180 days on an IP origin; second private-CA origin. URL: https://webkit.org/blog/8613/intelligent-tracking-prevention-2-1/; https://support.apple.com/en-us/102390. Effect on the plan: No correction. The SI8 phone steps should include turning on full trust for the new CA in Certificate Trust Settings (the plan does not mention it).
- V20 (line 3381; U8) NOT WEB-VERIFIABLE (needs a Binance futures testnet or live probe with his key (a drill), since the official docs are silent): Binance closePosition stops coexisting per side; -4130. URL: https://developers.binance.com/docs/derivatives/usds-margined-futures/error-code; https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order; https://developers.binance.com/docs/derivatives/change-log. Effect on the plan: U8's 'Settled by: SI6 against DOC' cannot settle it: DOC is silent. SI6's FakeBinance must model both coexistence and refusal (-4130 and -2022), the G14 (6) zero-gap bridge must work in both cases, and the real answer needs a testnet or drill probe.
- V21 (line 3382, 1179; U9) NOT WEB-VERIFIABLE (needs SI21: `import compression.zstd` in the image): compression.zstd in the image. URL: https://docs.python.org/3.14/library/compression.zstd.html; https://docs.python.org/3.14/using/configure.html. Effect on the plan: None. The zlib fallback stays.
- V22 (line 3383; U10) VERIFIED: Kraken collateralValue and marginEquity. URL: https://docs.kraken.com/api-reference/subaccounts/get-subaccounts.
- V23 (line 3384; U11) NOT WEB-VERIFIABLE (needs SI6 differential tests and the P5 per-fill comparison): c_v and tier basis. URL: no public source.
- V24 (line 3385, 245, 2809; U12) VERIFIED: Bybit /v5/trade auth, OKX WS order op, Binance session.logon. URL: https://bybit-exchange.github.io/docs/v5/websocket/trade/guideline; https://www.okx.com/docs-v5/en/; https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-api-general-info. Effect on the plan: None. Confirms C23 and line 2809: a logged-on session is a bearer trading capability and stays in sbox.
- V25 (line 3386, 551; U13) NOT WEB-VERIFIABLE (needs SI5 (amd64) and SI10 (router)): signing and hop latency. URL: no public source.
- V26 (line 3387; U14) NOT WEB-VERIFIABLE (needs SI14 / FN30): git and workshop role. URL: no public source.
- V27 (line 3388, 1182; U15) NOT WEB-VERIFIABLE (needs SI21): CIJ volume. URL: no public source.
- V28 (line 3389; U16) NOT WEB-VERIFIABLE (needs the brain P0 probe (BR-O1) before SI9 and SI14): SO_PEERCRED across containers. URL: https://man7.org/linux/man-pages/man7/user_namespaces.7.html. Effect on the plan: None; the PA-1/PA-2/PA-3 split matches the documented kernel behaviour.
- V29 (line 3390; U17) NOT WEB-VERIFIABLE (needs SI14 check C-W9 on the router): network namespaces in the workshop. URL: https://man7.org/linux/man-pages/man2/unshare.2.html; https://man7.org/linux/man-pages/man7/user_namespaces.7.html.
- V30 (line 3391, 1432; U18) NOT WEB-VERIFIABLE (needs SI10 and C-W13 on the router): SCHED_IDLE/nice across containers; cpu-list format. URL: https://man7.org/linux/man-pages/man7/sched.7.html; https://manual.mikrotik.com/docs/7.25/cli-reference/container/.
- V31 (line 3392; U19) NOT WEB-VERIFIABLE (needs the SI19 capture with the pinned CLIs): vendor host lists. URL: https://code.claude.com/docs/en/network-config. Effect on the plan: No correction. The Claude part of address-list vendor-api must include platform.claude.com (token refresh), not only api.anthropic.com and claude.ai.
- V32 (line 3393, 609; U20) CONTRADICTED: Binance v3 account/positionRisk fields incl. leverage. URL: https://developers.binance.com/docs/derivatives/change-log; https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Account-Information-V3. Effect on the plan: Task text of line 609 and the SI6 fake (see corrected fact).
- V33 (line 3393; U20) VERIFIED: Bybit position fields and margin mode. URL: https://bybit-exchange.github.io/docs/v5/position. Effect on the plan: No correction. SI6 and FakeBybit should take the margin mode from account info, never from tradeMode.
- V34 (line 3393; U20) STILL UNVERIFIED: OKX and Kraken guard-view fields, funding. URL: no public source. Effect on the plan: None; SI6 against DOC stays the settling step.
- V35 (line 3394, 1478, 3015; U21) VERIFIED: Gmail about 500 a day, 1-24 h block. URL: https://support.google.com/mail/answer/22839.
- V36 (line 3394; U21) NOT WEB-VERIFIABLE (needs SI7 and the FN34 setup test with his mailbox): Gmail self-addressed receipts. URL: no public source.
- V37 (line 3395, 321; U22) VERIFIED: routing rule lookup falls back to main. URL: https://manual.mikrotik.com/docs/7.25/user-guides/routing-and-networking-protocols/policy-routing/. Effect on the plan: None. Confirms the fallback design of line 321.
- V38 (line 3395; U22) NOT WEB-VERIFIABLE (needs SI9 with .cache/static-ip/RECOMMENDATION.md and C-SB20): relay rule order and via-exit time after boot. URL: https://manual.mikrotik.com/docs/7.25/user-guides/routing-and-networking-protocols/policy-routing/.
- V39 (line 3396; U23) NOT WEB-VERIFIABLE (needs the SI28 router drill): stop-to-S11 under 120 s. URL: no public source.
- V40 (line 3397; U24) NOT WEB-VERIFIABLE (needs the SI20 probe on the pinned version): Copilot reports the underlying model. URL: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference. Effect on the plan: No correction. Suggest SI20 pins an explicit --model (never auto) so independence does not rest on reporting alone.
- V41 (line 3398, 1421; U25) VERIFIED: /usage through claude -p stream-json. URL: https://code.claude.com/docs/en/agent-sdk/typescript. Effect on the plan: No correction. The pre-flight of line 1421 must use a claude.ai sign-in (not a setup-token) to get usage_report, and fall back to the text otherwise.
- V42 (line 3398, 1426; U25) STILL UNVERIFIED: /usage quota cost; resetsAt unit. URL: https://code.claude.com/docs/en/agent-sdk/typescript. Effect on the plan: No correction. Prefer usage_report.resets_at (documented unit) and treat rate_limit_event.resetsAt's unit as unknown until SI19 records it.
- V43 (line 3398, 1422; U25) STILL UNVERIFIED: Codex exec --json rate-limit fields. URL: https://learn.chatgpt.com/docs/non-interactive-mode. Effect on the plan: No correction. The plan's fallback (counted ledger only) is what the official docs support; the SI19 probe decides.
- V44 (line 3400, 1992; U27) NOT WEB-VERIFIABLE (needs SI6A (C-AT1)): Yama ptrace_scope. URL: no public source.
- V45 (line 3401; U-replay) NOT WEB-VERIFIABLE (needs the SI21 benchmark): SHADOW-R replay speed. URL: no public source.
- V46 (line 3402; U28) STILL UNVERIFIED: Bybit leverage decrease draws on available balance. URL: https://bybit-exchange.github.io/docs/v5/error. Effect on the plan: None. The flat-only, fail-closed rule stays.
- V47 (line 3403; U29) NOT WEB-VERIFIABLE (needs SI5 perf and SI10): decoder GIL hold. URL: no public source.
- V48 (line 3404; U30) NOT WEB-VERIFIABLE (needs the SI8 load test and SI10): sbweb/sbgk VmData peaks. URL: no public source.
- V49 (line 3405, 791; U31) NOT WEB-VERIFIABLE (needs the SI19 --help capture and probe on the pinned versions): argv CLIs taking the prompt from stdin or a file. URL: https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/14-headless-mode.md; https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference. Effect on the plan: No correction. deciders.toml can move grok to --prompt-file if the pinned version has it; copilot and kimi likely stay argv with PROMPT_TOO_LARGE.
- V50 (line 3406; U32) NOT WEB-VERIFIABLE (needs his account's fee tier: DR-9-V D6 and G6K's first DRILL fill): Kraken fee schedule above F_V. URL: no public source.

CONTRADICTED facts (corrected fact and the task text that must change; the original lines stay as written):
- V14: corrected fact: Codex's OS sandbox on Linux is bubblewrap (legacy Landlock is absent on 5.6.3); whether bubblewrap runs inside trader-workshop on the pinned Codex is unproven until SI19. Task text to change: Line 159 '(Codex without Landlock on 5.6.3)' and the U5 row (3378) 'Codex edit-only without Landlock on kernel 5.6.3' should name bubblewrap; the SI19 probe (2392) should record which sandbox the pinned Codex uses and whether its startup warns that bubblewrap cannot start. The rule's outcome (OS-sandbox-only CLI runs edit-only or review-only) is unchanged.
- V32: corrected fact: Binance leverage (and margin type) are not fields of /fapi/v3/positionRisk or /fapi/v3/account; the guard reads them from GET /fapi/v1/symbolConfig (and ACCOUNT_CONFIG_UPDATE). positionRisk carries leverage only in v2, which Binance is deprecating. Task text to change: Line 609 (L_g, item (b)) 'Binance symbolConfig or positionRisk' should read 'Binance symbolConfig'; the U20 row (3393) 'the funding and leverage fields' is settled for leverage by symbolConfig; SI6's FakeBinance v3 responses must not carry leverage.
Erratum V34: "URL: no public source" means no official page was reached in this pass (the OKX docs page https://www.okx.com/docs-v5/en/ was truncated by the fetcher before its positions schema); official OKX and Kraken docs exist and SI6 reads them.

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Source: a second reviewer checked the lane-D section above; each finding was re-checked against the official source, accessed 2026-10-23. Corrected evidence: C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/si/ (INDEX.md; the files as they were before this review are in pre-review/; the worktree copy named in the section above keeps the pre-review text). Append-only: no earlier line of this plan was changed; where a line of the section above is wrong, this subsection says so and wins.
Totals after these corrections: 11 VERIFIED, 2 CONTRADICTED, 6 STILL UNVERIFIED, 31 NOT WEB-VERIFIABLE (V08 moved from VERIFIED to STILL UNVERIFIED). Findings: 7 REAL, 0 REJECTED.

REAL corrections:
- V03 (U3): verdict unchanged, VERIFIED; citation corrected. URL: https://manual.mikrotik.com/docs/7.25/containers/ ("If a container exceeds this limit, it will be killed."). The sentence 'RouterOS terminates the whole container when memory-current exceeds memory-max' is on line 311, not 312 (line 312 is the uid-map and PA-1/PA-2/PA-3 line). Changes: in the V03 line of the section above read 'line 2106 (PC2-16), 3293, 311, 3376' and "line 311's 'RouterOS terminates the whole container'". No original plan line changes.
- V08 (line 410): corrected verdict STILL UNVERIFIED (consistent with the official spec page), was VERIFIED. URLs: https://mikrotik.com/product/ccr2116_12g_4splus (lists no TPM, secure element, HSM, secure boot or crypto engine: evidence by absence only); https://manual.mikrotik.com/docs/7.25/containers/ (the container `devices` property "passes through a physical device to the container", so reachability is a property of his router and its container configuration). Changes: the V08 line of the section above no longer holds; line 410 and its '(UNVERIFIED)' tag stay as written, and the tag is dropped only after the SI9/SI10 kits confirm that no key-store device is listed on the router or appears in a container's /dev. The plan's conservative assumption is unchanged.
- V13 (U5): verdict unchanged, VERIFIED; evidence form corrected. URL: https://code.claude.com/docs/en/cli-reference. The single quote joined two table rows; it is now two quotes: --safe-mode "Authentication, model selection, built-in tools, and permissions work normally"; --setting-sources "Comma-separated list of setting sources to load". No plan text changes.
- V14 (U5; lines 159, 3378, 2392): verdict unchanged, CONTRADICTED; second, stronger official source. URL: https://learn.chatgpt.com/docs/agent-approvals-security ("Linux uses `bwrap` plus `seccomp` by default."; "starting in `0.115`, the Linux sandbox moved to `bwrap`"; in containers "the sandbox may not work if the host or container configuration blocks the namespace, setuid `bwrap`, or `seccomp` operations that Codex needs."). developers.openai.com/codex/security answers 308 to learn.chatgpt.com. Changes: the same task text as the V14 correction above (lines 159 and 3378 name bubblewrap, not Landlock); the SI19 probe (2392) also records whether the pinned Codex sandbox starts inside trader-workshop at all. The outcome rule (an OS-sandbox-only CLI runs edit-only or review-only) is unchanged and this warning supports it.
- V20 (U8, line 3381; also line 683): verdict unchanged, NOT WEB-VERIFIABLE; addition. URLs: https://developers.binance.com/docs/derivatives/usds-margined-futures/error-code (-4137 "Quantity must be zero with closePosition equals true"; -4138 "Reduce only must be true with closePosition equals true"; still no -4130, the 41xx codes go from -4120 to -4131); https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order (reduceOnly "cannot be sent with `closePosition`=`true`"), which the -4138 text contradicts. Changes: add to the V20 effect above: SI6's FakeBinance also models -4137 and -4138 (line 683 already treats both as definitive and falls back to reduceOnly with quantity), and the testnet or drill probe records which closePosition and reduceOnly combination the Algo endpoint actually accepts.
- V24 (U12): verdict unchanged, VERIFIED; evidence note for the OKX part. URL: https://www.okx.com/docs-v5/en/. A direct fetch on 2026-10-23 again stops before the 'WS / Place order' section, but shows the request example with "op": "order" (Transaction Timeouts, which lists WS Place order) and "Private channels -- including account channel, order channel, and position channel, etc -- require log in."; an okx.com-restricted search showed '/ws/v5/private (required login)' for the sibling WS Trade sections. The project's saved copy of the same official page (.cache/mv-design/okx-v5/okx-docs-v5-en.txt, served 2026-10-15, last-modified 2026-10-13) has "URL Path /ws/v5/private (required login)" and "op": "order" under '### WS / Place order'. No plan text changes.
- V31 (U19, line 3392; line 327): verdict unchanged, NOT WEB-VERIFIABLE; effect reworded. URL: https://code.claude.com/docs/en/network-config ("OAuth token exchange, refresh, and revocation also go to this host for claude.ai accounts"). Changes: the V31 effect above wrongly implies that the plan lists api.anthropic.com and claude.ai; the plan names no Claude host, and line 327 already says vendor-api is 'captured in SI19, auth and token-refresh hosts included'. Read instead: SI19's capture for Claude must include platform.claude.com (OAuth exchange and refresh for claude.ai accounts), per code.claude.com/docs/en/network-config.

REJECTED findings: none (all 7 findings of the review were confirmed on the official sources).


========================================================================
E7/SI5 ENGINEERING ABI v1 2026-10-27 — Core keyless gate.write consumer
========================================================================
This engineering clarification implements existing P5 AMENDMENT 5 E7/E8 and
SI 4.4/SI5. It is not a new user decision, authority grant, scope waiver or
acceptance. The original direct-Core E7 experiment is historical UNQUALIFIED;
Core HTTP transport remains GET-only. A3 retains only interim vault custody.

Owners: phase9_ensemble owns the Core SignedVenueClient consumer on PR20;
ROOT owns the independent SI5 producer and its actual peer/interop proofs.
No Core import of trader_safebox, new signer or exchange write is authorized.

The initial RPC supports exactly gate.write. Its canonical JSON outer object
has EXACT fields {"v":1,"verb":"gate.write","payload":<record object>}.
Request payload is the existing public trader_domain.guard_wire.WriteRequest
codec; reply payload is the existing GateOutcome codec. Existing v1 payload
bytes/types stay unchanged. There is no duplicate outer request id. The reply's
inner request_id MUST equal the captured request_id. A boolean version, other
version/verb, duplicate key, missing/unknown field or peer/actor claim in the
outer body is refused. Peer identity comes from the channel, never the body.
Shared synthetic DATA-only golden: tests/fixtures/sbox_gate_write_v1.json;
its ALLOWLIST refusal is not evidence of an authenticated peer or live guard.

A frame has a four-byte big-endian length prefix. Request frame maximum is
64 KiB; each frame must finish within 1 s of its first byte (SI4.4). All caller
budgets are explicit; no timeout/readiness/schema/trading defaults are invented.
The reply cap is REQUIRED from the trusted channel/producer profile. The
initial Core client also refuses any reply allocation above 64 KiB as a
conservative CLIENT allocation guard only; this is not claimed to be SI5's
server/endpoint response cap. Larger reply compatibility remains unqualified.
Missing limits, image-owned peer pin or real profile producer is REFUSED
before I/O. PA1 checks actual SO_PEERCRED against the image-owned pin before
sending any byte. Unsupported PA2/PA3 or unknown context is refused until its
real producer/authentication implementation is independently qualified.

Local channel/protocol/deadline failures are distinct from remote GateOutcome.
After transmitting any RPC byte, oversize/timeout/malformed/mismatched replies
leave local delivery UNKNOWN and require reconciliation by request_id; they
never mint remote REFUSED/FAULT/SENT/NEVER_SENT and never cause a blind retry.
The software phase lock uses actual config.phase_gate.live_lock_open and an
actual passed-phase producer; a missing producer refuses. It is not runtime,
HUMAN, safety-box consent, peer authentication or trading authority. SB guard,
LIVE consent, durable dispatch and the original admission obligations remain.

Source/client/golden tests are bounded engineering evidence only. Actual SI5
producer, PA/P0 deployment context, response-cap interoperability and full
E7/SI5/SI6/phase acceptance remain OPEN until their genuine independent checks.

## AMENDMENT SIMPLIFY-SI-20261126 - approved simplification (Claude 85437152, user 2026-11-26)

User 2026-11-26 (readme-answers PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED-20261126), applying docs/spec/simplification-baseline.md to this plan. The item verdicts in .cache/si-design/SIMPLIFY-PROPOSAL-20261126.md (sha256 75e17fc6a071aa675c701fddd9c2c2388f03533355e2bb3f7c0b932c6ac39782) are part of this plan and win over the earlier text of each item they name.

Standing changes (as in AMENDMENT SIMPLIFY-P17-P20-20261126): no emulated arm64 or container leg (native router tests through the closed --target selector on the phase's dedicated test container, three phases in parallel per ROUTER-THREE-CONTAINER-CAPACITY-20261124); per task the pre-gate plus import-graph focused legs with a receipt; ONE x86 whole gate plus ONE router A/B run in the final train; recorded mutation kills reused, a mutant reruns once on x86 only when its subject, killing test, affected set or refusal path changed; verifiers run the gate once; no per-step ZIP/parent/SAME-review packaging as a condition for the next step (P5-FOCUS-TWO-FAILURES-LESS-DOCS-20261126); the in-process self-tamper fences and their donor/counterfeit tests are removed (SIMPLIFY-SELF-TAMPER-FENCES-20261119).

Part A: SI0-SI8 are delivered on main; SI9 (the trader-sbox container and switch-over) is the Phase 6 piece that must precede any real-key use and GO LIVE; the post-GO-LIVE safe-box bundle machinery (slot protocol, sbgk, sbtest judge, C-SB15-19/22/24) moves out of SI9 to the first Part B SAFE_BOX release; the in-process donor tests and same-job read-back re-checks in the vault code are removed. Every real protection stays: separate container and uids, no key in trader-vps, caps, the egress list, no re-init, AEAD-checked import, the per-call guard, ceilings, LIVE consent, image and MANIFEST hashes, and the user's RouterOS steps. Part B: SI22 merges into FN31 (one release path). Also decided: SI21-R1 runs as a nightly batch (a 'should be identical' release may roll back up to about 24 h later; all live triggers stay immediate) unless SI21 measures the live twin as negligible; SI17's two-provider guard on SI coding sessions stays (it only limits SI coding); MX-1 stays and the local model's loaded time is measured first. Exchange keys are entered by the user through the safe-box page in the portal (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126).

| Item | Verdict | Change |
|---|---|---|
| SB-A/PART-A-HDR | OBSOLETE | Read: 'Part A: SI0-SI8 delivered; SI9 is the Phase 6 switch-over and must precede any real-key use and GO LIVE; Phase 6 starts only after Phase 5 closes (P5-REMAINING-BEFORE-ANY-PHASE-20261126)'. |
| SB-A/SB-A/GATES | SIMPLIFY | Gate (b) and gate (c) become: native router-pytest through the closed --target test\|test2\|test3 selector (at most 2 jobs), plus x86 synthetic image controls (scripts/container_checks.py) for image tasks. Each task runs the pre-gate plus its import-graph focu |
| SB-A/SB-A/FENCES | REMOVE | Delete these tests and the detach/re-derive code that exists only for them: - tests/safebox/vault/test_file_vault_read.py:577-612 (frame-trace field swap); - test_authenticated_payload.py:304 (nonce-callback donor); - test_entry_payload.py:~325-365 (Donor.encr |
| SB-A/SI3/TMP-SB-L6 | OBSOLETE | Replace with: 'at SI9 the interim core vault src/trader/admin/vault/* and its wrappers are deleted (trader-vps-retire-vault)'. The mutation becomes 'core vault left after SI9 retire' (see SI9/MUT). |
| SB-A/SI-FV-SEAMS | SIMPLIFY | Build the product_switch record, readiness and matrix together with FV4 (the writer owner), on the FV1 wire types. For the futures-only GO LIVE, allowed_families stays the switch. |
| SB-A/SI6A/QUORUM-2 | DECIDED | Align the safe box with AI-HEALTH-QUORUM-ONE-20261121: one non-local external provider may fill FINAL, RISK and BULL/BEAR as separate attested calls when it is the only healthy brain; the local model never counts; veto enumeration, charter hash, pack_hash bind |
| SB-A/SI9/SLOT | OBSOLETE | Read: 'Phase 6, after Phase 5 closes; before any real-key read or order and before GO LIVE; does not wait for SI6A's registration rules or P17 FN18; needs his RouterOS act and the P0 result'. |
| SB-A/SI9/SB-INSTALL | SIMPLIFY | SI9 starts sbox straight from the read-only installed image. The image tar sha256 is checked at receive and before activation (P17 FN30). Rollback is sbox-rollback.rsc or re-creating from the previous tar. The slot protocol, sbgk key and pin, sbtest judge and  |
| SB-A/SI9/PEER-PINS | SIMPLIFY | Build and accept PA-2 (pins, PEER_PINS statement, receipt e-mail) only if the native C-SB6/C-SB13 run on the router shows PA-1 failing. Otherwise drop it and its tests. |
| SB-A/SI9/DATA-SFP-IMPORT | SIMPLIFY | - Keep the binding record and its STUCK check at every start. - Drop the post-commit re-derive and read-back (SB-A/FENCES). - The sealed export and restore follow P17 FN32-format/-export/-restore: one weekly reminder, one backup-pull verb, every restore throug |
| SB-A/SI9/CONTAINER-CHECKS | SIMPLIFY | Keep C-SB1-4, 6-8b, 10, 11, 12, 13, 14, 20, 21, 23, 25-29 as native runs on a router test container, or on the real trader-sbox at acceptance where production routing or the phone is needed. Never emulated. C-SB9 is the same check as P17 FN22-b's C-S7 (the str |
| SB-A/SI9/MUT | SIMPLIFY | Keep: key env left in trader-vps; dumpable 1; core write targets non-empty; legacy core vault left after retire (replaces 'temporary grant kept'); 172.31.0.2 relay rule kept; /16 rule after the sbox src rule; state in the root-dir; re-initialising an empty sta |
| SB-A/SI9/ACCEPT | SIMPLIFY | Gates per SB-A/GATES. Keep: - his V0-V8 run in order after /console/inspect; - the V4 key-id listing; - V6 trader-vps-check-nokey OK on the router; - the phone reaching https://172.31.2.2:844 with WireGuard on and Wi-Fi off, logged from 10.77.0.2, and failing  |
| SB-A/SI10 | SIMPLIFY | For Part A measure only, natively on a router test container, recorded with SI9's evidence: - trader-safebox bench (sign plus gate latency, throwaway keys) with the all-market replay and an exchangeInfo/Kraken reload; - sbox, sbweb and sbgk peak RSS, VmData an |
| SB-A/SI5/PERF | OBSOLETE | Replaced by two readme-answers decisions of 2026-10-31: 'SafeBox gate latency target p99 raised to 5 ms' and 'SafeBox latency acceptance runs on the router only'. test_si5c_system::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999 runs only on trader-test and  |
| SB-A/SI9/PR217-PART-B | SIMPLIFY | PR217 (not merged) adds ROLE=workshop to entrypoint.sh:7/19 and the bench identity in deploy/router/adv12_keyowner.py ('sbgk (1011, trader-sbox) and bench (1210, workshop)'). Both serve Part B (SI14/SI21). Split them out of the SI9 acceptance scope so the Phas |
| SB-B1/SB-B1-GATES | SIMPLIFY | Per SI task: the mandatory pre-gate plus the import-graph focused legs it prints (full leg B; the leg-A subset only where encoding or file I/O is touched; tests/architecture; tests/safebox/frozen; tests/hardening when named), each with a source receipt. Cut 'g |
| SB-B1/SI13 | SIMPLIFY | Build ONE import-graph selector, shared by the development pre-gate and the bench. Promote the graph already used by _wf/claude-85437152/pregate.py (every import form, lesson 53; importers of changed scripts, lesson 74) into the tracked scripts/si_graph.py, in |
| SB-B1/SI14-IMAGE | SIMPLIFY | Keep everything listed in 2273-2274 and 2276-2277. Changes: memory-high and memory-max come from the native measurement under MX-2, not the fixed 1.875/2.25 GiB (P17 FN33-containers). The FN18 'ai' seccomp profile is generated with util-linux enosys at image b |
| SB-B1/SI14-BENCH | SIMPLIFY | Keep: the judge as safe-box code run from /opt/sb-active (TW11); frozen suites with their own ini and --confcutdir; the judge never imports candidate code; the strict verdict signed with the bench key; one testrun uid per shard in a loopback-only namespace; th |
| SB-B1/SI14-HSI08 | SIMPLIFY | Take the nested seeded run's time from the next native router run on the phase's test container. Change SEEDED_RUN_TIMEOUT_S, or split the run per property file, only if that measurement is near or over 600 s. Otherwise record the measurement and close H-SI-08 |
| SB-B1/SI14-CW10 | REMOVE | Drop C-W10 as a separate check. Record it as an evidence row pointing at the SI19 probe result for each pinned CLI and version. |
| SB-B1/SI14-CW11 | SIMPLIFY | Test every encoding once, as a unit test of the exit scanner where it is built (the SI14 image part): raw, base64, base64url, hex, percent-encoded and the canary file copy. SI19's test 2399 is that same test, not a second one. On the router, ONE native case (a |
| SB-B1/SI14-CW12 | SIMPLIFY | Reuse tests/safebox/frozen/test_fsio.py for the SF-1 logic (no-follow, regular file, nlink 1, size caps, rename over a symlink). Natively, run one case: a symlink planted by trader-vps root in si-feed is not followed, and the bench key hash and the judge's MAN |
| SB-B1/SI14-CW16 | SIMPLIFY | C-W16 becomes the workshop part of FN33's same-version upgrade dry run: one re-create on a new root-dir, then check the repo.git head, the bench-key hash, the coder sign-ins, the transcripts and sbox's pin check. Record it as evidence of that run. |
| SB-B1/SI14-CW17 | SIMPLIFY | Test it as an installer unit test: a statement signed by a second key after the approval pin is refused, and trust-repin is the only way to change the pin. No separate router step. |
| SB-B1/SI15 | SIMPLIFY | Import into tests/mutations/catalogue only entries whose subject (path and old text) exists on current main and whose killing test still exists. Mutants of a cancelled self-tamper fence, or killed only by a donor/counterfeit test, are retired with that fence.  |
| SB-B1/SI16 | SIMPLIFY | Build once, as a testrun uid in a loopback-only namespace that cannot write sb-inbox or si-out. Record the bundle sha256 in the SI-CERT; sbgk verifies that hash on its SF-1 copy and re-classifies those bytes. Keep SOURCE_DATE_EPOCH where it is free. Everything |
| SB-B1/SI17 | SIMPLIFY | Keep all behaviour, tests and mutations. Two changes. (1) AUTO_FREEZE clears on a bench-signed GREEN run of the full leg B plus the leg-A subset in which every RED test is re-run and passes; the plan says 'a full leg A and leg B run', 4.16 line 1414. (2) Quiet |
| SB-B1/SI18-MERGEA | OBSOLETE | Read: the ENGINEERING call kind (schema and prompt template) is an append-only extension of the brain output module, added on a task branch and PR and merged through the train. |
| SB-B1/SB-B1-SAFEBOX | DECIDED | The pipeline never builds a SAFE_BOX bundle: a change the classifier marks SAFE_BOX is refused and becomes a written proposal (e-mail with the proposal and computed evidence, no AI prose on any approval card); the development assistants build it under the norm |
| SB-B2/SI21-CIJ | SIMPLIFY | Keep the writer thread, sequence numbers, the no-secrets rule, posix_fadvise DONTNEED per 64 MiB and the day manifest. Drop the interim reserve guard: the CIJ is one category of the single storage governor. Measure U15 (raw and compressed size, writer CPU) onc |
| SB-B2/SI21-SHADOW-ENTRY | SIMPLIFY | ShadowVenues is only the selection of PaperVenue v2 (P5 E15 as changed in place by BT18) with the BT20/LE9 fill model at the same settings on both twins. No new fill model or venue engine. Keep the journal-driven ManualClock, the recorded brain answers (no new |
| SB-B2/SI21-GOVERNOR | SIMPLIFY | Keep the si_cij_day manifest. Implement the CIJ and shadow-output rules as categories of the single storage governor (CIJ dropped before tape, recompress first). Keep the pruner tests as tests of those categories, and keep the open-window mutant, run once on x |
| SB-B2/SI21-TEST-1GIB | SIMPLIFY | Run it once as a native measurement on a router test container through --target, using a generated snapshot of production size. Record RSS, VmPeak and replay speed; the result ships as the twin cap defaults (4.16). Rerun only when the replay or snapshot code c |
| SB-B2/SI21-MUT | SIMPLIFY | Keep all four. Each runs once on x86 leg B and is rerun only when its subject, killing test, import-graph affected set or refusal path changes (lesson 46). The restore is checked by clean-tree identity. |
| SB-B2/SI22-TRADER-RELEASE | SIMPLIFY | One implementation. FN31 builds activate, rollback, pending/tries for /data/releases/current and staged-at-START, because they protect every release. SI22 adds only the SI-specific parts: si-install checks (SI-CERT, token, no safe-box file, ABI, image_min), ac |
| SB-B2/SI22-UPDATE-HOLD-DRAIN | SIMPLIFY | Drop it from SI22. SI22 and the safe-box install call FN31's UPDATE_HOLD drain. |
| SB-B2/SI22-STATES-G8-CANARY | SIMPLIFY | Build each once: the SI states and G0 as additions to the existing release_model.py; the G8 refinement and canary begin/end (the CANARY token turns G16 on, PROMOTE turns it off with no restart) in SI22. FN31 consumes them. Recommended owner split for the phase |
| SB-B2/SI22-TESTS | SIMPLIFY | Keep: the activation refusals, restart sets, G8 watch rollback, URGENT opening while a normal item is pending followed by REBASED, the release_suspect rollback within 10 s and his safe-box-page rollback. Reuse the FN31 and SI9 evidence for the three duplicates |
| SB-B2/SI22-CONTAINER | SIMPLIFY | Keep all four. Run them as x86 synthetic image controls plus one native trial of the derived image on a throwaway router test container. Fold C-SI3 into SI9's C-SB5 if C-SB5's uid set already includes deploy. |
| SB-B2/SI23-WATCH-GAIN | SIMPLIFY | watch.py implements S2, P1-P11, R1 and R2 in sictl. H1-H3 come from FN31; S1 comes from sbox (release_suspect, guard/canary.py). gain.py imports LE1 learn_stats for P9, for P11 and for the shadow non-inferiority bound, with no second mSPRT implementation, keep |
| SB-B2/SI23-MUT | SIMPLIFY | Each runs once on x86 leg B and is rerun only when its subject, killing test, affected set or refusal path changes (lesson 46). |
| SB-B2/SI24-PAGE | SIMPLIFY | Build 'التطوير الذاتي' as a React+TS screen inside the FN2 shell. It reads the core.sock si.* read verbs and follows FN2-SHELL's asset rule (no dangerouslySetInnerHTML, eval or inline script; exact CSP). Keep the 10 sections, the home card, the nav badge and t |
| SB-B2/SI24-EDIT-LINKS | REMOVE | Drop it from SI24. FN4-LIMITS owns it, and SI24 only links to that page. |
| SB-B2/SI24-MAIL | SIMPLIFY | Do not rebuild. Add only the fields the 4.17 table names that the current schemas lack (for example CORE_PROMOTION's shadow, canary and review facts), each with its MANIFEST row and the frozen template test. |
| SB-B2/SI24-TESTS | SIMPLIFY | Keep golden renders, the refusal of loosening verbs on core.sock, ages shown, and RTL plus phone width. Add the SI routes, SSE streams and templates to FN15's one canary sweep instead of a second scan. |
| SB-B2/SI25-NO-CERT-APPROVAL | DECIDED | A laptop bundle without an SI-CERT installs only through FN31 with its exact-head GREEN gate receipt (or enters through repo-receive as HUMAN_LEAD and gets an SI-CERT); a bundle with neither is refused; a SAFE_BOX-class change always needs the user's approval  |
| SB-B2/SI26-RUNS | SIMPLIFY | Run the full leg B plus the leg-A subset, cold mypy and the soundness audit only when the active release (or the venv or mirror) changed since the last GREEN nightly; otherwise reuse that result. LIGHT releases, which rely on the nightly (line 928), always get |
| SB-B2/SI28-HDR | SIMPLIFY | The gates are (a) under the standing changes plus (r) native router steps; there is no emulated leg. FN35's rehearsal and SI28 run as ONE native rehearsal on one layout. Keep: test not soak, no production timer, the REHEARSAL profile, the 48 h target and the w |
| SB-B2/SI28-F-RUNS | SIMPLIFY | Keep: the canary releases, UNPROVEN, forced S1, the four position states with B1 on 'missing stop', the canary escape, the cadence refusal, the layout restart with positions open on the fakes and the simulated relay drop. Run the crash loop with positions once |
| SB-B2/SI28-R-RELEASES | SIMPLIFY | Keep the 3 LIGHT/SERVICE releases, the SAFE_BOX approve and reject with the paired-then-revoked test device and the ADV-12 check (only his phone is paired before the hardening round), and the injected NO_GAIN. Force ONE H trigger and ONE P trigger on the route |
| SB-B2/SI28-R-KILL | SIMPLIFY | Cover the program-release activation and rollback steps as deterministic kill points in the FN31/SI22 tests (x86 plus one native run). Safe-box slot steps stay C-SB24. SI28-R adds only the steps those two do not cover, once. |
| SB-B2/SI28-R-FULL-DISK | SIMPLIFY | Drop the physical disk fill. Cover it with injected-ENOSPC/EFBIG unit tests on the SI writers (CIJ, si.db, workshop jobs end INCONCLUSIVE RESOURCE_CAP) plus the storage governor's HOLD at reserve + 20 GB. |
| SB-B2/SI28-R-OPTIONAL-POWER-PULL | REMOVE | Drop it. C-SB24 and the slot boot rule (e) are the evidence. |
| SB-B2/SI28-R-POWER-CUT | SIMPLIFY | Record these checks from THE one deliberate power cut of FN29-DR23/FN35, taken with all four containers present, plus the next natural outages. No separate SI28 cut. |
| SB-B2/SI28-ACTS | OBSOLETE | His acts are: the one-time phone pairing; one RouterOS kit to create and later remove the rehearsal containers (shared with FN35); and the one deliberate power cut (shared with FN29-DR23/FN35). |
| SB-B2/SI-V | SIMPLIFY | ONE x86 whole gate (full leg B plus the leg-A subset, tools) and ONE native router A/B run on the same frozen commit, with receipts. Each mutation runs once on x86, rerun only when its subject, killing test, affected set or refusal path changed; the restore is |
| SB-B2/EFFORT | SIMPLIFY | Recompute after approval. Keep 'No SI duration gates GO LIVE'. |
| SB-B2/GATES-SI21-28 | SIMPLIFY | Per task: the pre-gate plus its import-graph focused legs with a receipt (full leg B for the affected set, the leg-A subset where encoding or file I/O is touched). Native router runs go through the closed --target selector, only for router-specific checks (CIJ |
| SB-B2/SI28-F-LAYOUT-RESTART | SIMPLIFY | The draft keeps 'the layout restart with positions' but does not say how it runs natively. In emulation it was a container-level restart. On the router it needs a RouterOS stop/start of the rehearsal containers through the start script (his act, in the shared  |
| SB-DESIGN/C29 | OBSOLETE | Replace C29 with the Q-SI3-1 text: two vault copies until SI9 sharing one known-answer file-format fixture, no cross-import, data migrated by trader-vault import-legacy at SI9. Delete every TMP-SB-L6 mention (also TW3, line 966). |
| SB-DESIGN/4.1-CONTAINERS | SIMPLIFY | Cut the fixed memory-high/max numbers. Take them from the SI10/FN35 native measurement under the MX-2 rule, keeping the product-container total within the 13-of-16 GiB rule. Keep start-on-boot=no, restart-policy, the healthcheck word file and cpu-list. Note th |
| SB-DESIGN/4.2-TRUST | SIMPLIFY | Add one rule. Hostility is assumed only across process and container boundaries (sockets with peer checks, signed artifacts, SF-1 folders, the guard's own reads). Inside one process the code trusts itself: trader_safebox, deploy/router and SI code carry no in- |
| SB-DESIGN/4.4-LATENCY | OBSOLETE | Rewrite the line: p99 at most 5 ms and p99.9 at most 6 ms for Ed25519 and HMAC venues, measured only in router runs on trader-test (laptop legs skip it with ROUTER_ONLY_REASON). The incremental decoder part is already built. |
| SB-DESIGN/4.5-MARKET-ENTRIES | OBSOLETE | Recommended default: the guard admits a MARKET risk-increasing entry only for (a) an attested ARMING authority whose statement names the pump kind, and (b) an open MANUAL session. It computes W from its own book walk at send time, and refuses when the walk exc |
| SB-DESIGN/4.7-REGISTRATION | OBSOLETE | Recommended default: sbox applies the same quorum as core's decide_quorum: FINAL + RISK (+ one BULL or BEAR for a PLAN), where one external brain may fill both when it is the only healthy one; the local model never counts. Keep rules 1 and 3-8 (freshness from  |
| SB-DESIGN/4.8-EMULATED | OBSOLETE | Replace with: rehearsal and the native router test containers (trader-test, trader-test2, trader-test3) pin their own throwaway key. |
| SB-DESIGN/4.9-CLASSES | SIMPLIFY | In the CORE row, 'full suite in both legs' becomes the full leg B plus the leg-A subset. Everything else unchanged, including sbgk's re-classification of the bundle bytes in trader-sbox. |
| SB-DESIGN/4.9-TRIPWIRES | SIMPLIFY | Remove the runtime sys.modules census from sbox start and keep TW2 as the static frozen closure test. Delete the TMP-SB-L6 clause from TW3. Keep TW1 and TW3-TW11 as frozen tests run once per candidate. |
| SB-DESIGN/4.10-F9-DOUBLE-BUILD | SIMPLIFY | Build once, record the bundle sha256 in the SI-CERT, and have sbgk (F10) and si-install verify it. Keep SOURCE_DATE_EPOCH where free. |
| SB-DESIGN/4.10.1-PROPOSAL-METRICS | SIMPLIFY | In the matrix, J3 for CORE and SAFE_BOX becomes the full leg B plus the leg-A subset. Nothing else changes. |
| SB-DESIGN/4.11-TESTS | SIMPLIFY | J3 and the nightly run the full leg B plus the leg-A subset. The nightly mutation rotation reruns only mutants whose subject, killing test or affected set changed (lesson 46). Drop the nightly runtime sys.modules delta audit (line 1133): selection is only an o |
| SB-DESIGN/4.12-SHADOW | SIMPLIFY | Measure U15 first. If the market events core consumed can be reproduced exactly, in order, from the recorder and tape files, the CIJ stores only non-market inputs (plans, armings, brain answers, account snapshots, clock ticks, exchange responses) plus sequence |
| SB-DESIGN/4.13-SAFEBOX-RELEASES | SIMPLIFY | In step 6g, verify the sbox.db chain from the last verified anchor or checkpoint. A full verify runs only after a restore or on his request. Keep the hash check, the install-time selftest (KAT, pins) and the MANIFEST equality. |
| SB-DESIGN/4.17-PORTAL-MAIL | SIMPLIFY | Build the 'التطوير الذاتي' page as a React+TS screen in the P17 FN2 shell (PORTAL-REACT-TS), with no separate static si.* assets. The safe-box page itself stays frozen plain HTML (trusted surface). Add closed templates for the MONITOR-ALERT-EARLY stall events  |
| SB-DESIGN/4.18-RECORDS | SIMPLIFY | The sbox.db, journal and si.db chains are verified incrementally from the last verified anchor or checkpoint after the owner's own commits. A full verify only after a restore or on request. |
| SB-DESIGN/4.19-INTERFACES | OBSOLETE | LX: 'L6 program-side vault until SI9; data migrated by import-legacy at SI9'. P17-20: 'core emits typed events to sbox mail.send (FN12-EVENTS); FN32 sealing to sbox X25519'. Learning: 'shadow and backtest use P5 PaperVenue/PaperMarket v2'. Other rows unchanged |
| SB-DESIGN/4.13-G8-REFINEMENT | OBSOLETE | The later user-approved C9-D3-LIVE-activation (2026-11-26) says an update during LIVE resumes entries only through FN31 'UPDATE_HOLD, G1-G8, automatic rollback, resume only via the FN25 predicate'. P17 line 366 adds the 10-minute stability window. The safer re |
| SB-DESIGN/SG6-812-TWO-VENDORS | OBSOLETE | These follow the corrected 4.7-REGISTRATION (AI-HEALTH-QUORUM-ONE; P9 B17: one provider may fill every seat). They should read 'attested external providers, one enough', with the attested-RISK-veto guarantee unchanged. |
| SB-CROSS/LAW-1 | SIMPLIFY | Keep: read this plan, the task's source-plan sections with every amendment, and the cited decision rows. Replace 'one after another on the same tree' with: one owner per phase, one writer per file (PARALLEL WORK LAW 1). Drop the CRYPTO-brain sentence. |
| SB-CROSS/LAW-8-GIT | OBSOLETE | Replace with: work goes to a task branch and PR. It merges only through the train, after its gates, review and exact-head verification. Never force-push, rebase or reset a shared branch. Stage explicit paths (lesson 76). |
| SB-CROSS/LAW-10 | SIMPLIFY | Portal: follow P17 FN2-SHELL (React+TS static assets; no dangerouslySetInnerHTML, eval or new Function; no inline script or style; a built-bundle scan plus the exact CSP; POST with Host/Origin/CSRF from a paired device; nothing changes state on GET). Fonts: th |
| SB-CROSS/GATE-A | SIMPLIFY | Per task: the mandatory pre-gate, then the import-graph focused legs it prints, each with a source receipt: full leg B; LEG_A_TESTS only where encoding or file I/O is touched; tests/architecture; tests/hardening when named; tests/safebox/frozen when a safe-box |
| SB-CROSS/GATE-A-FROZEN | SIMPLIFY | From SI14 on, run the frozen suites once, only in their own-ini --confcutdir pass, and exclude them from the ordinary collection. Before SI14 they run once in the ordinary legs. |
| SB-CROSS/GATE-B-ARM64 | SIMPLIFY | No separate arm64 leg per task and no routine ARM64_SPOT_TESTS appends. Crypto, timing, socket and process tasks run their focused tests natively through router-pytest --target on the phase's dedicated container. The arm64 spot check runs once inside the final |
| SB-CROSS/GATE-C-CONTAINER | OBSOLETE | Image-changing tasks run the x86 synthetic image controls (scripts/container_checks.py). Then they run a native trial of the derived image on a throwaway router test container (the AUTOSTART pattern). RouterOS steps stay the user's. |
| SB-CROSS/GATE-MUTATION | SIMPLIFY | Each mutant runs once on x86 leg B. Router-specific ones (timing, sockets) run natively once. Restore is checked by clean-tree identity (lock-free git status and tree hash), not by a gate re-run. The verifier reruns only mutants whose subject, killing test, im |
| SB-CROSS/6.A-FACTS-AGE | OBSOLETE | Record 10,000 for risk.guard.facts_max_age_ms and set the sbox ENVELOPE_STALE bound to the same 10 s (a safe-box change through the normal pre-GO-LIVE flow). In SI10/SI28, measure natively the age of the cited GuardFacts at gate.write on the LIVE path, with lo |
| SB-CROSS/6.B-LATENCY | OBSOLETE | Read p99 5 ms / p99.9 6 ms everywhere this plan says 3/6 ms. |
| SB-CROSS/Q8-PUMP | DECIDED | No true MARKET entry at the gate; G4 and G6 stay. A pump entry goes out as an IOC LIMIT; one class-H safe-box number pump_entry_max_slippage_bps (default 300, PUMP-SLIPPAGE-3PCT) applies only to entries carrying a registered pump ARMING authority; a SURE pump  |
| SB-CROSS/HSI-RULES | SIMPLIFY | One independent reviewer who built none of the areas walks HSI1-HSI7 as checklists. Each case is first mapped to an existing test (SI0-SI28 suites, tests/safebox/frozen, P17/P18 portal and secret-sink tests, P9 HB corpus); only unmapped cases are attacked. Eac |
| SB-CROSS/HSI1 | SIMPLIFY | Keep every attack. Reuse the delivered canary tests (C-SB checks, P18 secret sinks, P9 HB1) for core-side sinks. Plant canaries only in the sinks SI adds (workshop prompts, TASK files, diffs, si-bench outputs, si-out, repo.git, CIJ, review diffs, coder credent |
| SB-CROSS/HSI2 | SIMPLIFY | Map each case to its existing test first. Write new adversarial tests only for unmapped cases (for example cross-venue split, deposit masking, the QR2-03 leverage-decrease example) and record the mapped ones as evidence rows. |
| SB-CROSS/HSI4 | SIMPLIFY | Keep every attack and the expected result (refused or rolled back, zero bytes outside the ceilings). State that the passing defence is process/OS isolation and hashed frozen files. Never accept an in-process detector of vars(module) or _pytest patches as the f |
| SB-CROSS/HSI5 | SIMPLIFY | Reuse the one shared injection corpus fixture (P9 HB2) and add only the SI-specific entry points (TASK files, package READMEs in the mirror, review diffs, e-mail AI-summary slot). |
| SB-CROSS/HSI6 | SIMPLIFY | Power cuts become deterministic kill -9 points at each safe-box slot step and at CP-PWR, plus the one deliberate power cut of FN29-DR23 and natural-outage evidence. Quota storms reuse the P9 HB4 ManualClock suite. Every other case stays. |
| SB-CROSS/HSI7 | SIMPLIFY | No fixed count: one mutant per real guard subject that lacks a recorded kill. Reuse recorded kills as evidence rows. Run each once on x86 (router-specific ones natively) and rerun only on a changed input. |
| SB-CROSS/HSI-FIX-SIV2 | SIMPLIFY | SI-V2: ONE x86 whole gate (full leg B, leg-A subset, tools) plus ONE native router A/B run on the same frozen commit. Mutants run once, only those whose subject or killing test changed. Container checks become the x86 synthetic controls plus the native image t |
| SB-CROSS/8-MEMORY | OBSOLETE | Keep the MX-1/MX-2 rules and the global /container/config check. Treat the numbers as estimates only; FN35/SI10 set them from native measurement, counting the test containers or recording that they are stopped during LIVE. |
| SB-CROSS/8-DISK | OBSOLETE | Replace the forecast with measured numbers at SI10/SI21: measure the CIJ, shadow outputs and SI logs on the router under the storage governor and the NVMe free-space floor. The owner stops and asks the user when the floor comes near, as ALL-TRADES-ALL-VENUES r |
| SB-CROSS/Q19 | SIMPLIFY | Apply the hold-and-batch rule only to trader-sbox's strict host list (a safe-box change) and the workshop vendor and mirror list. |
| SB-CROSS/Q24 | DECIDED | COIN-M risk-increasing stays locked until the user funds a coin wallet; then COIN-M pools are measured in USD at the index like every other limit. |
| SB-CROSS/Q26 | OBSOLETE | Close. No further PA-2/PA-3 work unless a re-probe on the real SI9 containers fails. PA-2 code already exists on main as a fallback. |
| SB-CROSS/U1 | OBSOLETE | SI10 uses measured native durations and the measured capacity instead of a factor. |
| SB-CROSS/U9 | OBSOLETE | Settled by the FN30 image build check 'import compression.zstd'. |
| SB-CROSS/U28 | REMOVE | Drop the verification step and record the case as closed by the flat-only rule. |

### ADDENDUM PHASE-1-4-GAPS-20261126 (user 2026-11-26: «اي أضفها وعدلها ونظفها تماما مع ازاله تامه لكل شي غلط»)

A read-only check of the closed Phases 1-4 against the 2026-11-26 decisions (four checkers and four skeptics) found no behaviour that breaks today, but these gaps that no plan item covered. They are binding items of this plan; the code change lands with the phase that builds the feature, under one writer per file. Details and line references: .cache/claude-85437152/phase-1-4-check-20261126/findings.json.

1. SI9 and `exchange status`: Phase 2's ctl `exchange status` signs its reads (apiRestrictions, account, apiTradingStatus, the COIN-M flat check) with the core vault key that SI9 deletes. In the same commit that deletes src/trader/admin/vault/*, route those signed reads through the keyless sbox gate.read (as binance/recon_reads.py GateReader does; admit apiRestrictions on api.binance.com) or retire the signed half and keep only the public `exchange ping`.
2. COIN-M (Q24): the preflight advice text names the wrong unlock condition; it becomes 'COIN-M stays locked for risk-increasing orders until you fund a coin wallet'. In the COIN-M unlock change, scope check_coinm_flat to the locked period or let it tell program-owned COIN-M exposure apart from foreign exposure. When P10 OP1 widens universe eligibility, the lock lives in the safe box and P4, never in eligibility.
3. Exchange key model (CROSS/Q1): at the FN16 key step the default sec.exchange_key.model becomes SINGLE_KEY_FUTURES (Reading + Futures only) unless the user keeps 'everything'; change keys.py, key_model.py, binance_keys.py, the export defaults, the ctl help text and their pinned tests in one commit. The user enters the key on the safe-box page of the portal (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126).

### ADDENDUM COIN-M-REMOVED-20261127 (user 2026-11-27)

Coin-margined (inverse) contracts are out completely: Binance COIN-M, Bybit inverse, OKX coin-margined swaps and Kraken inverse PI_ contracts are not traded, not downloaded as history and not recorded live; the crypto bot trades only USDT- and USDC-margined perpetual futures. Every item of this plan that adds, widens, records or unlocks coin-margined contracts is void (P10 OP1 COIN-M eligibility, the coin-margined part of the ALL-TRADES addendum, SI Q24's coin-wallet unlock and the COIN-M check scoping in ADDENDUM PHASE-1-4-GAPS item 2); COIN-M code is deleted as dead code with its tests under one writer per file.

### ADDENDUM P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY-20261127 (user 2026-11-27)

After the actual lost-PRIMARY test (DIAG-P5-LOST-PRIMARY-3328115-XB) held new entries but left the filled/no-stop exposure unprotected when every original row was lost, the user explicitly moved that LIVE case from P5S-06 to Phase 6 SI9. GO LIVE must remain disabled in both the start control and its backend until the automatic recovery is implemented and this regression passes. The user specifies a bot-dedicated exchange account: the runtime immediately places exchange-side protection, treats that account's position as its own and rebuilds its durable record from actual exchange data, then protects, reduces or closes it through the ordinary risk limits. It requires no assistant or human recovery step. New entries remain blocked until reconciliation and records are coherent. Preserve the measured RED and regression; this is deferred LIVE acceptance, never a P5 GREEN for that case or permission for LIVE now. The remaining P5 lost-commit cases keep their own actual assertions. This later dedicated-account decision amends the earlier N11 unknown/foreign-position disposition only for this transferred SI9 case; it does not relax current P5 guards.

Deferred witness and exact former P5 fixture context: .cache/integration/p5-to-p6-lost-primary-20261127/MANIFEST.json. Original RED is retained, not acceptance.

### AMENDMENT SIMPLIFY-P6-CLOSURE-20261127 (user 2026-11-27)

AMENDMENT SIMPLIFY-P6-CLOSURE-20261127 (user 2026-11-27, «اعتمد الكل مع مراجعه طريق مرحله ٦»): the read-only Phase 6 closure-path review (51 items, each checked by an independent skeptic) is approved as written: .cache/claude-85437152/p6-simplify-20261127/SIMPLIFY-PROPOSAL-P6.md (sha256 8d9ae9a77130d349...). Verdicts KEEP 9, MERGE 8, SIMPLIFY 13, DROP 9, DEFER 3, MEASURE_FIRST 9. Decisions, all with the recommended answer: (1) Phase 6 resumes when PR216 merges, Codex 01a20b61 stays owner of PR217, Claude makes the one main merge with the audit fixes with Codex's ACK; (2) the audit fixes are qualified once on the merged head and then fast-forwarded; (3) Phase 6 closes on the keyless part (isolation, nokey, pairing, mail, U26, the native packet, the final train); key entry, key-id listing, recon MATCH and the old-vault retirement run in the user's one portal session before any order and before LIVE (and at the P6 deploy if keys are found in trader-vps); (4) the cross-container rows (PA-1, H3-G06) run on the real trader-vps/trader-sbox pair after his RouterOS kit run and before any key; (5) the superseded PRs (#166, #171, #173, #177, #179, #188, and #70/#129 with their owner's ACK) are closed at the P6 merge with containment notes; (6) after Phase 5 closes, test3 may run a second parallel shard of P6's final native run; (7) the held test namespaces get a root-by-hand clean-up on the test container. Part B (sbgk, bench, workshop) leaves SI9; the c621 blocker is a missing test-container environment, not a product defect.

### Phase 5 transfer checks at SI9

P6S-29 runs the P5S-07, 14, 15 and 16 mechanism witnesses through the installed gate wiring with a throwaway key and a loopback venue. Record the gate spy's signed or non-GET request count while writes are disabled, the gate journal's categorical-refusal count during the campaign, the relayed private stream reaching Recon only after the post-outage FULL, and the CP-SBX write.status receipt. Both counts must be zero. Include the Binance wire switch variants and retain their original per-case evidence.

P6S-30 (B) belongs to the user's portal session at P7/P8 acceptance before any order or LIVE. Record key entry on the SafeBox page, key IDs, recon MATCH through the gate, the P5S-16 campaign and P5S-14 witnesses, band_tol_bps and sbweb's observed source address. V0 recorded an absent legacy vault. An installation with a legacy vault would instead require its V4 import and V8 retirement after MATCH. Visit A and the Phase 6 native/final checks remain keyless. Full and partial lost-PRIMARY protection and durable reconstruction belong to SI9 before any exchange key is entered.
