نتيجة مراقبة واحدة فعلية؛ diagnostic فقط وNEVER MERGE.

المصدر المختبر `c4da3ccdc0fe12e478a5fed3f73605987aff2848`؛ 2PASS، وJSON واحد صالح بثلاث نوافذ و72 صفًا. ملف الخاصيتين الأصلي byte64b487e0 لم يتغير.

| النافذة | inline seconds المرصودة | إجمالي calls | وظائف فريدة |
|---|---:|---:|---:|
| collection | 10.912892 | 21,020,052 | 11,658 |
| account-sequence | 104.518483 | 177,748,152 | 1,800 |
| runner-sequence | 0.405935 | 708,947 | 1,212 |

أعلى self rows؛ الأرقام الكاملة محفوظة في observer.json وMEASURED_COST_SUMMARY.json.

| النافذة | الوظيفة | total calls | self seconds | cumulative seconds |
|---|---|---:|---:|---:|
| collection | <builtin>:<built-in method builtins.compile> | 2,053 | 2.190028 | 2.190028 |
| collection | rewrite.py:traverse_node | 4,338,996 | 1.002469 | 2.169912 |
| account-sequence | <builtin>:<built-in method posix.fsync> | 1,874 | 14.730899 | 14.730899 |
| account-sequence | inspect.py:_shadowed_dict | 9,738,144 | 5.666912 | 5.666912 |
| account-sequence | <builtin>:<built-in method builtins.isinstance> | 22,993,437 | 3.496389 | 19.747915 |
| account-sequence | inspect.py:_check_class | 2,086,656 | 3.107079 | 6.983374 |
| account-sequence | inspect.py:getattr_static | 2,086,656 | 2.575408 | 13.365094 |
| runner-sequence | data.py:_draw | 3,104 | 0.012252 | 0.049621 |
| runner-sequence | <builtin>:<built-in method builtins.isinstance> | 87,125 | 0.010274 | 0.010813 |

الاستنتاج المحدود: نافذة account-sequence هي الأكبر في هذا التشغيل المرصود. posix.fsync هو أكبر صف self منفرد، وتوجد كلفة وأعداد مرتفعة في inspect/reflection أيضًا؛ هذا لا يثبت أن fsync وحده سبب الإجمالي ولا يحدد caller وراء inspect. أعلى12 cumulative يغلب عليها pytest/Hypothesis wrappers.

cProfile يقيس elapsed في thread الحالي، بما فيه انتظار؛ cumulative شامل وغير قابل للجمع. Overhead غير معزول؛ لا speed/regression credit من مقارنة115.92s المرصودة بالـbaseline الأصلي54.10s. startup قبل sessionstart والـthreads/processes الأخرى خارج المراقبة. لم يتم إصلاح سرعة أو تشغيل آخر أو mutation.

زمن pytest المرصود115.92s، الخطوة الرسمية118.1s، snapshot96.4s، install2.0s، الجدار223.706460s، maxRSS230504KiB. source identity/index مثبتان. Official archive d6018199543453b1a6677e5d065f5f6d26ea8a28e4d9bd3f03d484706c98ee99 يضم11 عضوًا CRC/byte-verified قبل q.cleanup؛ freeze والحاوية ذات label التشغيل أُثبت غيابهما.

الفرع التشخيصي NEVER MERGE؛ أصل property4 يبقى حصريًا Root P7-owned ولا توجد custody جديدة لـP6.
