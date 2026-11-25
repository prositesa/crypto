تحضير فقط؛ لا تشغيل ثانٍ.
التغيير الوحيد في payload argv هو إضافة -c /work/pyproject.toml قبل selector الأصلي نفسه.
original e919 Gate يقبل rest كـargparse.REMAINDER ويمرره عبر pytest leg دون تعديل؛ network=False. pytest9.1.1 المصدر المحلي المطابق لنسخة lock يحدد rootdir إلى parent ملف config الصريح، والـcache المفعّل افتراضيًا إلى rootpath/.pytest_cache.
config bytes وكل warnings/assertions/34cases والـreport/basetemp والـlegB/deadlines تبقى كما هي. pythonpath النسبي الحالي ينتقل من /src إلى /work، وهما نسختان لنفس source e919؛ cache fixture والreader تبقيان في /src بالبايتات الأصلية.
أول RED وأرشيف37973 و34dots دون تقرير/دون PASS محفوظة. Root وحده يقرر وسمًا جديدًا وإذن أي قياس؛ لا fallback أو generic run أو sharedtool edit.
