# حماية المشروع من الأخطاء أثناء البرمجة

مرجع مختصر للمطورين والوكلاء. القواعد التفصيلية الملزِمة في `AGENTS.md` ومنهجية التطوير M§84 وM§85. هذا الملف لا يستبدلها؛ يلخّصها بصيغة عملية.

---

## 1) المبادئ الأساسية

| المبدأ | الغرض |
|--------|--------|
| مهمة واحدة لكل فرع | عزل التغييرات ومنع اختلاط الأعمال غير المكتملة |
| الدمج مشروط ببوابة ناجحة | منع إدخال كود غير مُتحقق منه إلى الفرع الرئيسي |
| عدم إعادة الفحوص المكتملة دون مبرر | الحفاظ على نزاهة النتائج ومنع إخفاء الإخفاقات السابقة |
| الاحتفاظ بسجلات الإخفاق | تمكين التتبع ومنع تكرار الأخطاء بصمت |
| الرجوع إلى HANDOFF قبل أي تعديل | ضمان وضوح الملكية ونطاق العمل المفتوح |

---

## 2) قبل بدء التنفيذ

1. تحديد الملفات المسموح بتعديلها حصريًا ضمن نطاق المهمة.
2. الالتزام بالنطاق المعتمد وعدم توسيعه دون موافقة.
3. التمييز بين اكتمال مكوّن وبين قبول المرحلة كاملة.
4. إخضاع التعديلات على المخاطر أو التنفيذ أو الأسرار أو التخزين لمراجعة مشددة.

---

## 3) أثناء التنفيذ

- إرفاق الاختبارات مع التغيير، لا تأجيلها.
- عدم ابتلاع الاستثناءات أو إخفاء الأعطال.
- عدم افتراض حالات نجاح أو جاهزية دون مسار تحقق فعلي.
- عدم إدراج الأسرار في السجلات أو رسائل الخطأ.
- تفضيل التغييرات المحدودة والواضحة على الطلبات كبيرة الحجم.

---

## 4) قبل الدمج

- نجاح البوابة المطلوبة على نفس مصدر التغيير.
- إغلاق المراجعة المستقلة عند اشتراطها (المراجعة المجمّعة قبل الدمج وفق `AGENTS.md`).
- التأكد من عدم تضمين ملفات خارج نطاق المهمة.
- تحديث HANDOFF في نفس الالتزام عند تغيّر حالة العمل.
- الإبقاء على سجلات الإخفاق السابقة عند وجودها.

---

## 5) تنسيق العمل بين المطورين

- فصل النطاقات بين الفرق لتقليل التعارض.
- توحيد التكامل والدمج النهائي لدى جهة مسؤولة عن التحقق.
- منع التعديل المباشر على `main` لأعمال لم تُؤهَّل بعد.
- عدم تعديل نفس الملف من جلستين في وقت واحد.

---

## 6) مخاطر شائعة ومعالجاتها

| المخاطرة | المعالجة |
|----------|----------|
| دمج عمل غير مكتمل | البوابات، ورفض اعتبار اكتمال المكوّن قبولًا للمرحلة |
| كسر اختبارات سابقة | تشغيل الحالات المتأثرة والأرشيف المعتمد |
| تضارب مصادر الحالة | اعتماد GitHub وHANDOFF مصدرًا رسميًا واحدًا |
| إعلان اكتمال غير موثّق | الاشتراط: بوابة + مراجعة + دمج موثّق |
| تعارض على نفس الملفات | تنسيق الملكية قبل التعديل |

---

## الخلاصة

الانضباط أثناء البرمجة يقوم على: **نطاق محدد، تحقق فعلي، بوابة ناجحة، مراجعة عند الحاجة، دمج موثّق، وتحديث حالة العمل.**  
المعيار ليس سرعة الكتابة، بل جودة التحقق قبل الدمج.

تاريخ الإضافة: 2026-10-27 (بطلب المستخدم).

<<<<<<< HEAD

تاريخ الإضافة: 2026-10-27 (بطلب المستخدم).

- PRIMARY PAPER observation lesson (2026-11-09): stored PaperDelivery is scheduled DATA, not received STREAM. Preserve original Venue.events due/drop/duplicate/reception and cursor CAS; every scalar effect prefix must have actual FULL accounting before acknowledgement. Durable effect JSON remains debt until its real receiver completes it.

- PAPER Core DATA boundary (2026-11-09): retain the authoritative full request/envelope in its real Source/TX1-TX2/ENTRY and original Saved input digest. Only an authenticated original Source operation may project envelope=None for pure Core storage; every other typed/canonical field must match and restored history must rejoin both. Venue NEW maps to original E2 ACKED, not a new enum or evidence of a fill.

- Economic physical identity prevention (2026-11-09): graph SHA and outbox publication ID are independent. UNCHANGED preserves G1=G0 while the actual publication advances P0 to P1; verify each against its own original machine/source/receipt and keep graph SHA in the native graph slot. Do not alter the correct producer or weaken actual FULL witnesses to force equality.
- Strict native-model projection prevention (2026-11-09): model_dump(mode="python") recursively converts standard dataclass keys to dictionaries. For a strict Python revalidation, preserve original typed field objects in a shallow declared-field mapping; test typed keys independently. Never relax the Domain schema or use construct/copy as admission.

- Execution composition configuration (2026-11-09): resolve every consumed literal key against the actual registry and loaded Settings before the expensive native path. Planned keys require their registration, original cross-key rule, defaults export and glossary in the same fix. A clock cap comes from the existing original active clock policy; an unregistered proposed key or copied constant is not that policy.
- Transport boundary prevention (2026-11-09): concrete exchange transport classes stay inside the original transport implementation/factory package. Consumers use the protocol plus a finite readonly defining-origin checker before getters. Preserve original kind/Class/Code/globals/bound-owner guards; do not disguise a class alias, add a factory site or relax H3 to pass. Run the actual affected funding controls and the original failed H3 contract.

- Registration metadata prevention (2026-11-09): qualify independent default-decision/type-oracle tables and glossary namespace parsing with the key producer. Keep the oracle independent and all original assertions. An unrelated existing configuration-layer import failure remains RED until its authoritative architectural scope or source is corrected; never exempt it just to obtain GREEN.

Finite history-owner prevention (2026-11-09): package-wide pure-loader assumptions must be reconciled with the retained, explicitly owned E17 startup role through exact positive AST constraints and independent hostile fixtures. Pin imported names/TYPE-only context and the sole original loop refusal, keep every-file assertions and all other import bans; no bare filename exclusion or product authority follows.
- Transport boundary prevention (2026-11-09): concrete exchange transport classes stay inside the original transport implementation/factory package. Consumers use the protocol plus a finite readonly defining-origin checker before getters. Preserve original kind/Class/Code/globals/bound-owner guards; do not disguise a class alias, add a factory site or relax H3 to pass. Run the actual affected funding controls and the original failed H3 contract.

Default PAPER composition (2026-11-09): public Hub readiness is DATA, not MD16 freshness or financial admission. Use the original linked Hub/Tracker read definitions at one actual SystemClock mono, retain ALL supported listed members, and hold the entire startup on stale/unknown facts. Authenticate the defining Service/Store bridge before every constructor/getter/callback; preserve one startup/service and join actual Source/Hub/Clock/Runtime retirement before borrowed HTTP/Store. Keep original unsigned warm-up task/errors visible and distinct from unchanged LIVE execution. No fixture status/account adapter or None result becomes production readiness.


Defining read origins (2026-11-10, same-fix prevention): validate original defining completion before a cold downstream import can adopt current exported functions. Keep marketdata provenance inside its lawful lower layer; never repair origin with a forbidden Store/Core backedge or a disguised sys.modules lookup. Check exact module kind before fields, and assert cold-module absence before importing it. Metadata gives no financial/readiness grant.


Defining absence identity (2026-11-10, native collection failure): preserve one original missing-field marker across snapshot capture and comparison when extracting helpers. Different object() sentinels refuse unchanged genuine classes. Keep every surface/Code/closure check, and qualify a supported original healthy import before native collection. Old source review is historical/refuted when an actual execution exposes a missed cause; never relabel zero collected tests as passes.


Checked-copy virtual annotations (2026-11-10): Python3.14 native type annotation getters may retain cached annotations outside vars(class). Capture original native annotation descriptors and virtual annotator at defining completion; prove descriptor type/owner/name/binding and annotator function/Code/globals/closure/cells/defaults BEFORE annotation getter/evaluation. Check exact cached dict identity and every original member before value getters. Cache deletion changes the virtual annotator to None; refuse its changed binding before reading annotations. Restore actual native setter side effects, including original __annotate_func__ namespace storage, in negative controls. No annotation/schema/value cache replaces normal strict constructors or grants readiness.

قبل lookup في annotations أو خريطة Field الأصلية، ارفض المفاتيح غير str الأصلية حتى لا يُستدعى hash أو equality أجنبي. مقارنة kwdefaults تبقى بهوية الأعضاء بعد فحص المفاتيح والطول، لا بمساواة قيم أجنبية.

- MARKET source prevention (2026-11-09): a non-send refresh must retain its actual admission and Venue lock until the original Worker barrier, accounting and install finish. An observer cancellation revokes permission before effect, not committed truth after FULL. Use the actual typed fixture owner rather than guessed helper fields; pin the defining clock constructor/readers before new use and retain the exact original FundingCut instant without renewing it. Scheduled deliveries are not STREAM reception or effect completion.
- Cold interpreter controls (2026-11-09): use the existing run_bounded own-session runner for a captured-output process with a timeout. subprocess.run(timeout=...) can leave descendants holding pipes and is rejected by the official preparation guard; do not add a waiver or another runner. Preserve the original payload, environment, working directory, UTF-8 output and deadline.
=======
RouteB staged/frame test repair (2026-11-10): synthetic final transfers require the original parsed accepted-transfer DATA on the proper transition; a no-ACK fixture must retain exact ownership refusal and missing acceptance. Hostile log mutations must change exactly the original intended payload inside its unique complete frame, updating only the actual emitted line count for insertion. Never let empty-window mutation or a framing rejection stand in for the intended semantic guard. UTF8 is explicit even for ASCII-only fixture bytes. A forked functional daemon inherits the test runner descriptors: measure actual scalar soft/hard/open count and preserve owned stdout/stderr before attributing FD_HEADROOM; never relax selftest/limits or repin unreached state.

FD diagnostic closure: successful captured child values must be surfaced as exact typed bounded scalars (-rP in the focused diagnostic), not inferred from a fresh pass. An owned-pressure reproduction closes only its own descriptors; preserve original 1024/900, first-status/state-pin and physical cleanup assertions. No historical cause or full-gate claim from this bounded test.

Clean exec is test isolation, not transferred authority: use the existing own-session bounded runner and original verification of the SAME held inode/mode/canonical binding and existing SQLite/vault before original bootstrap. Same-byte inode replacement must refuse before the bootstrap helper; unexpected import/runtime errors cannot count as that refusal. Preserve parent-owned descriptors and all original assertions/deadlines.
>>>>>>> 81dd5fdb01092ad4d593bc51253680e5f6a1044a
