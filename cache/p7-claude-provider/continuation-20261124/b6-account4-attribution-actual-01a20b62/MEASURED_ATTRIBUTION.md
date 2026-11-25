نتيجة R7b فعلية واحدة — diagnostic فقط، plugin NEVER MERGE.

المصدر المختبر `eeddeaaefc91983d17996be01923236be87a4eb6`، والنهائي النظيف المدفوع `3b23732d8d93ce7de9bfcb155560fc4ce5397729` بعده docs-only. الأصل64b/profile/owners/durability محفوظ. 2PASS، وJSON unique3windows صالح؛144function rows/39direct edges/46paths، account product_functions241، unresolved0.

| أعلى PRODUCT cumulative | calls | cumulative seconds |
|---|---:|---:|
| keys.py:default_registry:3043 | 312 | 79.731066 |
| registry.py:__init__:403 | 312 | 79.729091 |
| registry.py:_adapter_of:430 | 125,424 | 79.575169 |
| brain_admin.py:__init__:440 | 104 | 28.185896 |
| brain_admin.py:snapshot:240 | 104 | 26.812522 |
| settings.py:build_settings:228 | 104 | 26.427518 |
| journal.py:append:185 | 974 | 14.563186 |
| journal.py:_append:409 | 1,356 | 13.250568 |

هذه الصفوف متداخلة ولا تُجمع. source read يؤكد أن default_registry ينشئ Registry جديدًا متحققًا كل مرة، و_adapter_of ينشئ TypeAdapter ويعيد rebuild؛ هذا تفسير المصدر، وليس measured direct caller-edge جديدًا لـregistry.

| native direct edge | calls | self seconds | cumulative seconds |
|---|---:|---:|---:|
| journal.py:_append:409 → <builtin>:<built-in method posix.fsync>:0 | 1,356 | 12.533261 | 12.533261 |
| journal.py:_restore:265 → <builtin>:<built-in method posix.fsync>:0 | 104 | 1.381434 | 1.381434 |
| brain_admin.py:__init__:440 → <builtin>:<built-in method posix.fsync>:0 | 104 | 0.775122 | 0.775122 |
| journal.py:_day_for:341 → <builtin>:<built-in method posix.fsync>:0 | 243 | 0.472651 | 0.472651 |
| typing.py:__instancecheck__:2035 → inspect.py:getattr_static:1732 | 1,043,328 | 1.789746 | 8.151932 |
| inspect.py:_check_class:1693 → inspect.py:_shadowed_dict:1719 | 3,825,744 | 2.148549 | 2.148549 |
| inspect.py:getattr_static:1732 → inspect.py:_shadowed_dict:1719 | 1,043,328 | 1.145809 | 1.145809 |
| inspect.py:getattr_static:1732 → inspect.py:_check_class:1693 | 1,043,328 | 1.782373 | 3.931007 |
| <builtin>:<built-in method builtins.isinstance>:0 → typing.py:__instancecheck__:2035 | 1,043,952 | 1.572618 | 10.634729 |
| _known_annotated_metadata.py:expand_grouped_metadata:107 → <builtin>:<built-in method builtins.isinstance>:0 | 2,087,280 | 0.597723 | 11.232451 |
| typing.py:get_origin:2495 → <builtin>:<built-in method builtins.isinstance>:0 | 6,906,432 | 0.981292 | 0.981292 |

الحواف هي native subentry measurements بين وظائف مجمعة عبر call sites؛ line بداية التعريف، لا سطر statement. cumulative شامل وغير قابل للجمع. مسارات canonical_json/secret_scan نحو inspect تعني reachability فقط ولا تحمل زمنًا أو تنسب إليها كلفة inspect الكاملة. builtin-isinstance له179incoming edges طُبع8 فقط؛ ancestor paths capped/truncated كما فيJSON.

زمن pytest115.58s، step117.7s، snapshot91.8s/install1.8s، wall220.221219s، maxRSS238520KiB. jobs متزامنة disjoint مسجلة؛ overhead/random traces/load غير معزولة. لا مقارنة سرعة أو regression مع54.10s/115.92s، ولا مصدر31 أو إصلاح سرعة أو تشغيل آخر.

Official archive f15bdfb68c85fe0487053edbb3438fff066debd58877f5163c5d039e2877370a CRC/byte-verified11members؛ observeraf960a99 validated e32؛ source/index held، q.cleanup freeze والحاوية ذاتlabel غائبان. الملكية RETURN Root P7 ONLY؛ الفرع لا يدمج.
