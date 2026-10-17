<script type="text/x-dc" data-dc-script data-props='{"$preview":{"width":1440,"height":6200}}'>
class Component extends DCLogic {
  renderVals() {
    var self = this;
    var s = this.state || {};
    var frozen = s.frozen === true;
    var safety = s.safety || '';
    var qf = s.qf || 'all';
    var selId = s.sel || 'p3';
    var dropped = s.dropped || {};
    var rb = s.rb || '';
    var rolled = s.rolled || {};
    var opened = s.opened === true;

    var CL = {
      std: { label: 'عادي', chip: 'background: #EFEDE8; color: #33312C;' },
      core: { label: 'أساسي', chip: 'background: #E4EBF6; color: #2B4A78;' },
      sb: { label: 'صندوق آمن', chip: 'background: #F7EDD5; color: #6E4C0F;' },
      dep: { label: 'مكتبة جديدة', chip: 'background: #EEF5F0; color: #24613C;' },
      own: { label: 'حدودك', chip: 'background: #FBEDEB; color: #6E1F17;' }
    };

    var waitItems = [
      { kindLabel: 'تغيير في الصندوق الآمن', chip: CL.sb.chip,
        title: 'حارس الحدود: حساب أدق لمسافة التصفية في عقود COIN-M',
        facts: [
          { text: 'يمس ملفاً واحداً في الصندوق الآمن: +28 سطراً، −6', dot: '#8E8A82' },
          { text: 'لا يوسّع أي صلاحية: يرفض أكثر ولا يسمح بأكثر (حسبه الصندوق الآمن بنفسه)', dot: '#2E8B57' },
          { text: 'راجعه Codex و Grok، وكلاهما وافق', dot: '#2E8B57' },
          { text: 'الفحوص كلها نجحت · 48 ساعة في الظل: 0 أوامر مسموحة زيادة، 3 رفض زيادة', dot: '#2E8B57' },
          { text: 'اقترحه Claude بعد 3 حالات رفض خاطئ يوم 14 أكتوبر', dot: '#8E8A82' }
        ],
        meta: 'طُلب 15 أكتوبر 22:10 · وصلك بريد واحد · التوصية: موافق' }
    ].map(function (w) {
      w.open = function () { self.setState({ opened: true }); };
      return w;
    });

    var stats = [
      { label: 'نُشر هذا الأسبوع (وحده)', big: '6', sub: '2 أساسي · 4 عادي · كلها بلا ضغطة منك' },
      { label: 'قيد البناء أو التجربة', big: '3', sub: 'بناء واحد · ظل واحد · تجربة صغيرة واحدة على Binance' },
      { label: 'رجوع تلقائي آخر 30 يوماً', big: '1', sub: 'من 14 نشراً · السبب: بطء حلقة المطابقة' },
      { label: 'حصة التطوير من العقول اليوم', big: '31%', sub: 'من الحد 30-40% · التداول له الأولوية دائماً' }
    ];

    var flow = [
      { n: '1', label: 'مقترح', desc: 'مشكلة بدليل من السجلات، وخطة، ومكسب يُسجَّل مسبقاً', who: 'أي عقل، أو كاشف أعطال آلي' },
      { n: '2', label: 'فرز وترتيب', desc: 'يُعاد حساب الدليل، ويُرفض ما لا يمكن قياسه', who: 'كود ثابت + رأي عقلين آخرين' },
      { n: '3', label: 'الكتابة', desc: 'في ورشة معزولة: نسخة منفصلة بلا مفاتيح ولا منصات', who: 'أداة برمجة رسمية لأحد العقول' },
      { n: '4', label: 'الفحوص', desc: 'المختارة بشبكة الاستيراد، والكاملة كل ليلة', who: 'مشغّل الفحوص، لا الكاتب' },
      { n: '5', label: 'التصنيف', desc: 'عادي، أساسي، أو صندوق آمن، من الفرق الفعلي', who: 'المصنّف (في الصندوق الآمن)' },
      { n: '6', label: 'المراجعة', desc: 'عقل من شركة مختلفة عن الكاتب يجب أن يوافق', who: 'مراجع مستقل' },
      { n: '7', label: 'الظل', desc: 'يعمل على البيانات الحية دون أوامر، ويُقارن بالحالية', who: 'تلقائي' },
      { n: '8', label: 'تجربة صغيرة', desc: 'للأساسي فقط: ربع الحجم على منصة واحدة', who: 'تلقائي، واحدة في كل مرة' },
      { n: '9', label: 'نشر وقياس', desc: 'نشر كامل، ثم قياس المكسب المسجّل ورجوع تلقائي إذا ساء', who: 'تلقائي، وبريد لك بعد الأساسي' }
    ];

    var classes = [
      { label: CL.std.label, chip: CL.std.chip, what: 'الاستراتيجيات كبرامج، البحث، البيانات، الأدوات، صفحات البوابة، نصوص العقول', rules: 'الفحوص + مراجع مستقل + الظل + رجوع تلقائي · يظهر في ملخص البريد اليومي' },
      { label: CL.core.label, chip: CL.core.chip, what: 'محرك المخاطر وحساب الحجم، تنفيذ الأوامر، المطابقة، أوامر الحماية، الحفظ وقاعدة البيانات، الإشعارات', rules: 'كل ما سبق + فحوص الخصائص والطفرات الأساسية + تجربة صغيرة على منصة واحدة · بريد لك بعد كل نشر مع زر رجوع' },
      { label: CL.sb.label, chip: CL.sb.chip, what: 'الخزنة والتوقيع، حارس حدودك وقائمة المنافذ، قفل السحب، منع وصول الأسرار للعقول، المصنّف والفحوص التي تحرس الصندوق', rules: 'كل ما سبق + مراجعان من شركتين مختلفتين + ضغطتك في صفحة الصندوق الآمن · ممنوع تماماً حتى بضغطتك: السحب والتحويل والتداول الفوري' }
    ];

    var props = [
      { id: 'p1', title: 'إعادة الاتصال ببث Bybit الخاص أسرع بعد الانقطاع', kind: 'إصلاح عطل', tab: 'fix', cls: 'core', who: 'Claude', gain: 'مدة انقطاع البث: من 41 إلى 10 ثوانٍ أو أقل (الوسيط)', prio: '0.92', state: 'قيد البناء', stColor: '#2B4A78' },
      { id: 'p3', title: 'تقليل الانزلاق: post-only أولاً في خطط الدخول البطيئة', kind: 'تنفيذ', tab: 'exec', cls: 'core', who: 'ChatGPT', gain: 'انزلاق الدخول: −3 bps على الأقل (الوسيط) دون نزول نسبة التنفيذ تحت 95%', prio: '0.74', state: 'في الظل', stColor: '#2B4A78' },
      { id: 'p2', title: 'جدول الحد الأدنى للأوامر في الذاكرة لكل منصة', kind: 'سرعة', tab: 'speed', cls: 'core', who: 'Gemini', gain: 'زمن قرار المخاطر p99: −0.4 ms على الأقل', prio: '0.61', state: 'في الطابور', stColor: '#4A4740' },
      { id: 'p4', title: 'قراءة إعلانات OKX من صفحتها الرسمية الجديدة', kind: 'بيانات', tab: 'data', cls: 'std', who: 'Grok', gain: 'إعلانات فائتة: من 4 إلى 0 في الأسبوع', prio: '0.55', state: 'في الطابور', stColor: '#4A4740' },
      { id: 'p5', title: 'استراتيجية كبرنامج: الارتداد بعد موجة تصفيات (SL-C6)', kind: 'استراتيجية', tab: 'strat', cls: 'std', who: 'Claude', gain: 'تدخل المختبر فقط: لا تتداول قبل اجتياز كل اختباراته', prio: '0.48', state: 'في الطابور', stColor: '#4A4740' },
      { id: 'p6', title: 'إزالة مكتبة غير مستخدمة من حزمة البرنامج', kind: 'صيانة', tab: 'fix', cls: 'dep', who: 'Copilot', gain: 'لا مكسب للتداول · حجم النسخة −4 MB', prio: '0.20', state: 'مؤجّل: الصيانة مرة في الأسبوع', stColor: '#6B6862' },
      { id: 'p7', title: 'رفع سقف الخسارة اليومية من 20% إلى 25%', kind: 'حدودك', tab: 'all', cls: 'own', who: 'نقاش العقول', gain: 'ليس تغييراً برمجياً: حدودك لا يغيّرها إلا أنت', prio: '—', state: 'أُرسل لك بريد كمقترح', stColor: '#6E1F17' }
    ];

    var tabDefs = [
      { id: 'all', label: 'الكل' }, { id: 'fix', label: 'إصلاحات وصيانة' }, { id: 'speed', label: 'سرعة' },
      { id: 'exec', label: 'تنفيذ ومخاطر' }, { id: 'data', label: 'بيانات وأدوات' }, { id: 'strat', label: 'استراتيجيات' }
    ];
    var qTabs = tabDefs.map(function (t) {
      var on = qf === t.id;
      return { label: t.label, on: on, style: on ? 'background: #E6E1D6; color: #1F1E1B; font-weight: 700;' : 'background: transparent; color: #4A4740;',
        pick: function () { self.setState({ qf: t.id }); } };
    });
    var visible = props.filter(function (p) { return qf === 'all' || p.tab === qf; });
    var qRows = visible.map(function (p, i) {
      var on = p.id === selId;
      var st = dropped[p.id] ? 'أوقفته أنت' : p.state;
      return { order: String(i + 1), title: p.title, kind: p.kind, classLabel: CL[p.cls].label, classChip: CL[p.cls].chip,
        who: p.who, gain: p.gain, prio: p.prio, state: st, stColor: dropped[p.id] ? '#6B6862' : p.stColor,
        rowStyle: on ? 'background: #F3F0E9; box-shadow: inset -3px 0 0 #9A3F22;' : 'background: #FFFFFF;',
        on: on, pick: function () { self.setState({ sel: p.id }); } };
    });

    var details = {
      p3: {
        problem: 'الدخول بأمر سوق في خطط الاختراق البطيئة كلّف انزلاقاً وسيطه 6.1 نقطة أساس على 212 دخولاً في 14 يوماً.',
        evidence: [
          '212 دخولاً بين 2 و 15 أكتوبر، وسيط الانزلاق 6.1 bps (من سجل التنفيذ)',
          '62% منها بقي شرط خطتها صالحاً أكثر من 30 ثانية (من سجل الخطط)',
          'مصدر الفكرة: سجلات البرنامج فقط، لا نص خارجي'
        ],
        plan: 'لخطط الدخول التي يبقى شرطها صالحاً أكثر من 30 ثانية: أمر post-only عند أفضل سعر ينتظر حتى 8 ثوانٍ، ثم IOC بحد الانزلاق الحالي. لا يتغير شيء في الأوقاف ولا في الحجم.',
        why: [
          'يمس src/trader/execution (تنفيذ الأوامر) ← أساسي',
          'لا يمس أي ملف من ملفات الصندوق الآمن (مقارنة بالبصمة)',
          'لا مكتبة جديدة، لا اتصال جديد، لا منفذ جديد'
        ],
        gain: [
          { k: 'المقياس الأساسي', v: 'EXEC.ENTRY_SLIPPAGE_BPS (الوسيط)' },
          { k: 'القيمة الحالية (حسبها البرنامج)', v: '6.1 bps' },
          { k: 'الهدف', v: '3.1 bps أو أقل' },
          { k: 'مقاييس يجب ألا تسوء', v: 'نسبة التنفيذ ≥ 95% · زمن الدخول p95 ≤ 10 ث · رفض المنصة لا يزيد' },
          { k: 'مدة القياس', v: '150 دخولاً أو 14 يوماً، أيهما أطول' },
          { k: 'الاختبار الإحصائي', v: 'مان-ويتني أحادي الجانب، ألفا 0.05 · يكفي 120 دخولاً لرؤية −3 bps' }
        ],
        votes: [
          { who: 'Gemini', v: 'يؤيد', color: '#24613C', note: 'الانزلاق أكبر تكلفة بعد الرسوم' },
          { who: 'Grok', v: 'يؤيد بتحفظ', color: '#8A5A12', note: 'قد يفوته الدخول في الحركات السريعة؛ الخطة تستثنيها' }
        ],
        cost: 'تقدير الكلفة: جلسة برمجة واحدة لـ ChatGPT (حوالي 1.2 مليون رمز) · بناء وفحوص حوالي 70 دقيقة'
      }
    };
    var selP = props.filter(function (p) { return p.id === selId; })[0] || props[1];
    var d = details[selP.id] || {
      problem: 'تفاصيل هذا المقترح تظهر هنا: المشكلة، والدليل المعاد حسابه، والخطة، والمكسب المسجّل.',
      evidence: ['—'], plan: '—', why: ['يحسبها المصنّف عند اكتمال الكتابة'],
      gain: [{ k: 'المقياس الأساسي', v: selP.gain }], votes: [], cost: '—'
    };
    var sel = { title: selP.title, problem: d.problem, evidence: d.evidence, plan: d.plan, why: d.why, gain: d.gain, votes: d.votes, cost: d.cost };

    var stepNames = ['مقترح', 'فرز', 'كتابة', 'فحوص', 'تصنيف', 'مراجعة', 'ظل', 'تجربة صغيرة', 'نشر'];
    function steps(cur) {
      return stepNames.map(function (nm, j) {
        var st = j + 1;
        var style = st < cur ? 'background: #E1F0E6; color: #24613C;' : (st === cur ? 'background: #9A3F22; color: #FFFFFF; font-weight: 700;' : 'background: #F3F0E9; color: #6B6862;');
        return { label: nm, style: style };
      });
    }
    var builds = [
      { title: 'إعادة الاتصال ببث Bybit الخاص أسرع', classLabel: CL.core.label, classChip: CL.core.chip,
        people: 'الكاتب: Claude · المراجع: Codex (ChatGPT)', steps: steps(4),
        facts: [
          { k: 'المدة حتى الآن', v: '48 دقيقة' },
          { k: 'الفحوص المختارة', v: '1,204 من 1,204 نجحت' },
          { k: 'الفحوص الكاملة', v: 'تعمل · 61%' },
          { k: 'المعالج والذاكرة', v: '4 نوى بأولوية منخفضة · 1.6 من 2 GB' },
          { k: 'حصة Claude المستخدمة', v: 'جلسة 1 من 2 اليوم' }
        ],
        log: ['22:41 بدأت الفحوص المختارة حسب شبكة الاستيراد (1,204)', '22:58 نجحت كلها', '23:02 بدأت الفحوص الكاملة الليلية (18,345)'] },
      { title: 'تقليل الانزلاق: post-only أولاً', classLabel: CL.core.label, classChip: CL.core.chip,
        people: 'الكاتب: Codex (ChatGPT) · المراجع: Claude', steps: steps(7),
        facts: [
          { k: 'في الظل منذ', v: 'يوم و4 ساعات' },
          { k: 'دخولات قورنت', v: '96 من 150' },
          { k: 'أوامر حقيقية أرسلها', v: '0 (الظل لا يرسل)' },
          { k: 'التجربة الصغيرة', v: 'تنتظر: توجد تجربة أساسية أخرى' },
          { k: 'آخر فحص صحة', v: 'سليم · قبل دقيقة' }
        ],
        log: ['15 أكتوبر 19:10 بدأ الظل على Binance و Bybit و OKX', '16 أكتوبر 06:00 96 دخولاً: الانزلاق الوسيط 2.4 bps مقابل 6.1', 'لا رفض من المنصات · نسبة التنفيذ 97%'] }
    ];

    var res = {
      title: 'تقليل الانزلاق: post-only أولاً', stage: 'في الظل · 96 من 150',
      blocks: [
        { head: 'الفحوص', dot: '#2E8B57', body: '18,345 نجحت · 0 فشل · فحوص التنفيذ المختارة 2,310 · الطفرات الأساسية: قُتلت 41 من 41' },
        { head: 'المراجعة المستقلة', dot: '#2E8B57', body: 'Claude: موافق. لا اتصال جديد، لا مساس بالأوقاف، فحص جديد لحالة عدم التنفيذ.' },
        { head: 'الظل', dot: '#B7791F', body: 'جارٍ: 96 دخولاً من 150 مطلوبة. لا يُرسل أي أمر.' },
        { head: 'التجربة الصغيرة', dot: '#B9B2A5', body: 'لم تبدأ. ستكون على Binance بربع الحجم، 20 دخولاً على الأقل، وتجربة أساسية واحدة في كل مرة.' }
      ],
      rows: [
        { m: 'انزلاق الدخول (الوسيط)', cur: '6.1 bps', neu: '2.4 bps', d: '−3.7', verdict: 'أفضل من الهدف', color: '#24613C' },
        { m: 'نسبة التنفيذ', cur: '100%', neu: '97%', d: '−3%', verdict: 'ضمن الحد (≥ 95%)', color: '#24613C' },
        { m: 'زمن الدخول p95', cur: '0.4 ث', neu: '8.6 ث', d: '+8.2', verdict: 'ضمن الحد (≤ 10 ث)', color: '#24613C' },
        { m: 'رفض أو أخطاء من المنصات', cur: '0', neu: '0', d: '0', verdict: 'لا تغيير', color: '#24613C' }
      ],
      verdict: 'إذا اكتمل الظل بهذه النتائج تبدأ التجربة الصغيرة تلقائياً بعد انتهاء التجربة الأساسية الحالية، ثم النشر الكامل، ويصلك بريد بعده.'
    };

    var relDefs = [
      { id: 'r3', ver: 'r-2026.10.16-3', cls: 'core', when: '16 أكتوبر 03:40', what: 'الحماية: إعادة وضع وقف الخسارة فوراً إذا رفضته OKX بسبب حدود السعر', gain: 'تحقق المكسب: مراكز بلا وقف 0 دقيقة (كانت حالتان)', gainColor: '#24613C', parent: 'r-2026.10.15-2' },
      { id: 'r2', ver: 'r-2026.10.15-2', cls: 'std', when: '15 أكتوبر 04:10', what: 'البوابة: سبب كل رفض من محرك المخاطر بالعربي', gain: 'لا يُقاس على التداول · بلا أخطاء منذ النشر', gainColor: '#4A4740', parent: 'r-2026.10.14-5' },
      { id: 'rx', ver: 'r-2026.10.14-4', cls: 'core', when: '14 أكتوبر 03:20', what: 'المطابقة: قراءة أوامر Bybit المعلقة صفحة صفحة', gain: 'رُجع تلقائياً بعد 37 دقيقة: زمن حلقة المطابقة صار 3 أضعاف', gainColor: '#A1271C', parent: '', done: true },
      { id: 'r1', ver: 'r-2026.10.13-1', cls: 'std', when: '13 أكتوبر 02:55', what: 'المختبر: اختبار SL-C2 (الفرق بين العقد الدائم والربعي)', gain: 'قيد القياس: 60% من المدة المسجّلة', gainColor: '#8A5A12', parent: 'r-2026.10.12-2' },
      { id: 'sb', ver: 'sb-1.0.2', cls: 'sb', when: 'آخر موافقة منك 14 أكتوبر', what: 'الصندوق الآمن: الخزنة والتوقيع وحارس حدودك وقفل السحب', gain: 'لا يتغير إلا بضغطتك في صفحة الصندوق الآمن', gainColor: '#6E4C0F', parent: '', sbRow: true }
    ];
    var rels = relDefs.map(function (v) {
      var isRolled = rolled[v.id] === true;
      var canRb = !v.done && !v.sbRow && !isRolled;
      return { ver: v.ver, classLabel: CL[v.cls].label, classChip: CL[v.cls].chip, when: v.when, what: v.what,
        gain: isRolled ? 'رجعتَ عنها بنفسك · عادت ' + v.parent : v.gain,
        gainColor: isRolled ? '#4A4740' : v.gainColor,
        canRb: canRb, noRb: !canRb,
        noRbText: v.sbRow ? 'الرجوع هنا من صفحة الصندوق الآمن' : (isRolled ? 'تم الرجوع' : 'رُجع تلقائياً'),
        rowStyle: v.sbRow ? 'background: #FFFDF7;' : '',
        rollback: function () { self.setState({ rb: v.id }); } };
    });
    var rbDef = relDefs.filter(function (v) { return v.id === rb; })[0];
    var rbText = rbDef ? 'ترجع ' + rbDef.ver + ' إلى ' + rbDef.parent + '؟ تتوقف الصفقات الجديدة دقائق ثم تعود وحدها بعد نجاح الفحوص. المراكز المفتوحة تبقى محمية. (نموذج: لن يُرسل شيء)' : '';

    var pays = [
      { k: 'إصلاح عطل', a: '9', b: '7', c: '6', d: '1', e: 'جلسة واحدة' },
      { k: 'تنفيذ ومخاطر', a: '5', b: '2', c: '1', d: '1', e: '3 جلسات' },
      { k: 'سرعة', a: '6', b: '3', c: '1', d: '0', e: '4 جلسات' },
      { k: 'بيانات وأدوات', a: '4', b: '2', c: '2', d: '0', e: 'جلستان' },
      { k: 'استراتيجيات كبرامج', a: '7', b: '4', c: '0 اجتازت المختبر', d: '0', e: '—' },
      { k: 'صيانة', a: '3', b: '1', c: '—', d: '0', e: '—' }
    ];
    var writers = [
      { n: 'Claude', t: 'كتب 8 · نجح في المراجعة 7 · بقي بعد 14 يوماً 6' },
      { n: 'ChatGPT (Codex)', t: 'كتب 5 · نجح 4 · بقي 3' },
      { n: 'Gemini', t: 'كتب 3 · نجح 2 · بقي 2' },
      { n: 'Grok', t: 'كتب 2 · نجح 1 · بقي 1' },
      { n: 'المراجعون', t: 'وافقوا على 15 · رُجع منها 1 لخلل في الكود · رفضوا 4' }
    ];
    var limits = [
      { k: 'بناءات في اليوم', v: '3 عادية + 1 أساسية' },
      { k: 'تجربة صغيرة أساسية في نفس الوقت', v: '1 فقط' },
      { k: 'نشر أساسي', v: '1 في اليوم · 3 في الأسبوع' },
      { k: 'حجم التجربة الصغيرة', v: 'ربع الحجم · منصة واحدة' },
      { k: 'حصة التطوير من كل عقل', v: 'جلستا برمجة في اليوم · التداول أولاً' },
      { k: 'مقترحات كل عقل', v: '3 في اليوم' },
      { k: 'أقل عمر لأي مكتبة جديدة', v: '14 يوماً' },
      { k: 'أكبر تغيير في بناء واحد', v: '800 سطر عادي · 400 أساسي · 200 صندوق آمن' }
    ];

    var safetyTexts = {
      stop: 'نموذج للعرض فقط، لم يُرسل شيء. في البوابة الفعلية يوقف هذا الزر كل دخول جديد على المنصات الثلاث فوراً، ويضع الصندوق الآمن قفلاً لا يرفعه إلا أنت.',
      emg: 'نموذج للعرض فقط، لم يُرسل شيء. في البوابة الفعلية يلغي هذا الزر كل الأوامر ويغلق كل المراكز على المنصات الثلاث فوراً.'
    };

    return {
      stopLive: function () { self.setState({ safety: 'stop' }); },
      emergency: function () { self.setState({ safety: 'emg' }); },
      closeSafety: function () { self.setState({ safety: '' }); },
      showSafety: safety !== '',
      safetyText: safetyTexts[safety] || '',

      waitItems: waitItems,
      waitCountText: waitItems.length === 0 ? 'لا شيء' : String(waitItems.length) + ' طلب',
      showOpenNote: opened,

      stats: stats,

      frozen: frozen,
      toggleFreeze: function () { self.setState({ frozen: !frozen }); },
      freezeStatus: frozen ? 'مجمّد · رفعه من صفحة الصندوق الآمن' : 'يعمل',
      freezeBtn: frozen ? 'مجمّد' : 'تجميد',
      freezePill: frozen ? 'background: #F7EDD5; color: #6E4C0F;' : 'background: #E1F0E6; color: #24613C;',
      freezeTrack: frozen ? 'background: #8A5A12; justify-content: flex-start;' : 'background: #CFC9BE; justify-content: flex-end;',
      freezeCard: frozen ? 'border: 1.5px solid #C9A659;' : 'border: 1px solid #E4DFD5;',

      flow: flow,
      classes: classes,

      qTabs: qTabs,
      qRows: qRows,
      queueMeta: '7 مفتوحة · 15 مقترحاً اليوم كحد أقصى',
      sel: sel,
      dropSel: function () { var x = {}; for (var k in dropped) x[k] = dropped[k]; x[selP.id] = true; self.setState({ dropped: x }); },
      dropText: dropped[selP.id] ? 'أوقفته (نموذج)' : 'أوقف هذا المقترح',

      builds: builds,
      res: res,

      rels: rels,
      showRb: rb !== '',
      rbText: rbText,
      confirmRb: function () { var x = {}; for (var k in rolled) x[k] = rolled[k]; x[rb] = true; self.setState({ rolled: x, rb: '' }); },
      cancelRb: function () { self.setState({ rb: '' }); },

      pays: pays,
      writers: writers,
      limits: limits
    };
  }
}
</script>
</body>
</html>
