# حزمة CACHE للحالة المركّبة الأولى

المصدر الأساس بالضبط `4c2399027f0b965601146b8a547e6bbeddbb40fd`. لا تعديل متتبّع، ولا استيراد/تشغيل منتج أو pytest على Windows، ولا Docker/SSH/native/sign-in/provider request في هذا العمل. الفحوص AST/Ruff/format/strict Mypy تطويرية فقط. حالة P6 الكاملة على4c RED محفوظة وليست GREEN لهذه الحزمة.

المقترح الآن موصول **في الكود المقترح**: original `router_role_inner_main → _root_role_case(brain-b6-composed) → run_brain_composed_fixture → _root_fixture(composed=True)` مرة واحدة، ثم `native_composed_case(S01)` و`native_composed_case(S09)`. لا entry CLI جديد ولا متحكّم ثانٍ؛ حالة `brain-cli-approved-installed` ودليل installer55 لم يتغيرا ولم يعادا.

العامل UID1131 يمر عبر `AttestCallClient → invocation._WorkPort → BrainRunner`. العامل UID1120 يستعمل `relisten → AttestServer/SlotPool → HelperExecution → HelperClient` الأصلية. Root يستعمل global helper المحمّل من لقطة IMAGE المحمية بواسطة fixture الأصلية؛ مولّد `write_fake` والـcorpus الأصليان، و`tree_sha256` المقاس لملفات fake، بلا أي صف موافقة vendor أو استدعاء vendor. مصدر الحساب والـcharter هنا DATA اختبارية معلنة، وFORECASTER غير attested؛ `NoAttestation.submit` يرفض إن استُدعي. لا إثبات Core journal/HUMAN account/SF1/FINAL ACK أو fullB6.

## العمر والحدود

- القناة والمصدر والـnamespace هي machinery الأصلية: public sealed pack، source receipt، original Root uncertainty fence، مؤقت180s نفسه، pidfd/start_ticks و`_RoleChildren`، لا تجاوز refusals.
- prefixes الجديدة داخل هذه الحالة المحدودة فقط: `/run/brain` و`/data/bin` و`/home/ai`، بعد preabsence فعلية. `/data` يستعمل DataWindow الأصلي مع حفظ/استعادة الـinode والملكية والـentries؛ لا فتح bootstrap أو credential files. توجد13 wheel أصلية محليًا وكل hash مطابق؛ لا resolver/download/install عالمي.
- قبل worker R: `helper._close_except` يغلق كل FD موروث سوى stdio+أنابيب worker الخاصة+listener للعامل1120 فقط؛ يغلق FD3 الأصلي في العامل. ثم setsid وPDEATHSIG مع parent ملتقط **قبل fork**، إسقاط capabilities/groups/UID، إعادة PDEATHSIG بعد UID، و`guard_process` الأصلي (umask077/RLIMIT_CORE0/PR_SET_DUMPABLE0). يفحص العامل مجموعة FDs الحقيقية.
- Root يقرأ UID/GID/groups/caps/no_new_privs وstart_ticks من `/proc`، ويتحقق من session/group الأصلية وهوية الطفل الحي عبر pidfd **قبل G**. UID1120 يعيد listen ويتحقق من SO_PEERCRED الفعلي قبل L، ثم يبدأ1131. لا monkeypatch لpeer أوclock أوstart_call أوdrain أوsealed FD أوcleanup receipt.
- الموعد يلتقط fresh لكل حالة من الساعة الحقيقية؛ Root يعيد حساب remaining عند launch ويستعمل `timeout_budget_ms` الأصلي بهامشه. functional transport waits تستعمل FUNCTIONAL_JOURNAL_WAIT_MS؛ أصل TERM5s/C9/SafeBox deadlines لم يتغير.
- نجاح العامل1131 وreceipt helper الحقيقي يسبقان F وإغلاق1120. يثبت سحب slot، wait status0، actual CLI fds0–2 وempty cwd وstdin hash وallow-list/no-tools argv. عند أي فشل تُستعمل retirement الأصلية بميزانية containment2s الواحدة؛ كل حذف prefix بعد ثبوت تقاعد descendants، وعدم اليقين يبقي fence. مشاكل Root operator/caps/proc/metadata هي refusals حقيقية، لا بيانات صفرية بديلة.
- هذه ليست تجربة T-S7 عدائية: تشغيل guard_process أو اختلاف UID لا يثبت محاولة قراءة environ/mem من نفس UID. T-S1/T-S6/T-S7 وبقية S01–S26/sign-in/cancellation/orphan/fullB6 تبقى مفتوحة صراحة.

## اعتماد المالك

المالك P6 للسورين `scripts/linux_gate.py` و`scripts/linux_si9_root_control.py` ولـprecondition fixture المشترك؛ كل التعديل جاهز في full-index patch/manifest للمراجعة. التطبيق **contextual hunks فقط** فوق مصدر المالك الحالي؛ لا تنسخ كامل ملفات4c فوق إصلاحاته. `ROLE_LIBRARY_MODES` و`ROLE_REQUIRED_SOURCE` في المقترح ما زالا بقيم4c الأصلية؛ يجب حفظ انتقال المالك17+5=22. لا يعيد المقترح snapshots المتقادمة التي يصلحها scaffold4؛ test_linux_gate_retire whole-function hashes الحالية تحتاج اتحادًا contextual مع إصلاح المالك، لا تحديث hash لإخفاء تغيير. الحزمة لا تمنح source lease أو review/qualification/native إذنًا ذاتيًا.

بعد اعتماد المالك: نفس المراجعة المدمجة للمصدر الحقيقي، full official pre-gate/tool-selected B وكل required file-I/O A/importers؛ x86 أولًا لحراس Gate والـfixtures المتأثرة. ثم حالة kernel/native هذه عبر workflow الرسمي فقط إن أصبحت source-ready، على Phase7 `--target test2` دون استعارة. `run_brain_composed_fixture` يحتفظ عمدًا بعقد original ARM3.14.8/glibc2.41؛ لا تدّعي تشغيلًا x86 للـRoot courier ولا تبتكر runner بديلًا. يسجل المالك router load الحقيقي مع الاختبار. لا تعِد corpus537/installer55 بلا input تغير، ولا تحول DIAG أو هذه الحالتين إلى قبول B6/Phase7. whole phase17-project obligations/review/full gates/release/deploy لم تُغلق.

`preliminary/` يحفظ أول اقتراح definitions غير موصولة؛ superseded بالرقعة الكاملة الحالية. source/ وMANIFEST.json هما التسليم الحالي، لا shadow أوmypy-cache.
