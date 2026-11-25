"""Amend the text proposal with explicit incident/tool separation; no execution."""
from pathlib import Path
import hashlib
import json
import zipfile

A=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
old=A/'P7-SAME-CHECK-PROCESS-WITNESS-PROPOSAL.zip'
assert sha(old)=='fdfc14af5874b2f81e32353fdc965819dbac05c50588dba9439ac5a204b692d3'
addition='''
## هوية الحادثة وهوية الأداة والمستهلك الفعلي

مسار المستهلك الفعلي هو إجراء CACHE الخلف لـ `p7-test2-ttl-disposition-20261125/dispose_once.py`، وكذلك مضيف القراءة الخلف عند الحاجة. لا يعدل الاقتراح المضيف الحالي أو الحادثة. تحميل المضيف الحالي `gate = load(SOURCE / "scripts/linux_gate.py", ...)` من737 لا يمكن أن يوفر الخيار الجديد؛ يجب أن يغيره المالك في خلف صريح ومراجع فقط.

- `INCIDENT_SOURCE`: النسخة المجمدة737 ومسارها الحالي، وإيصالها الفاشل/creation/run28065/dev27ino36966953 ومالكها الأصلي؛ تبقى بلا تعديل أو إعادة توصيف. كل حقائق namespace/DATA/العمليات القديمة مرتبطة بهذه الحادثة.
- `TOOL_SOURCE`: نسخة نظيفة مجمدة من الالتزام W الجديد بعد تبني المالك للتغيير واختباره ومراجعته؛ **W غير موجود بهذا الاقتراح**. منها فقط يُحمّل `scripts/linux_gate.py` الذي يوفر خيار الشاهد. تسجل before/after منفصلتان للنسختين مع head/tree/index ومصدر المراجعة/الاختبارات وبايتات الأداة. لا يدعي المضيف أن737 يحتوي الواجهة الجديدة، ولا ينسخ Gate جديدًا فوق737.
- المضيف الخلف يبني `RouterLink.default("test2")` من الأداة الرسمية W، ثم يستدعي مرة واحدة `check_target(link, OUTPUT, process_witness=True)` ويحتفظ بنتيجتها المعادة في سجل هذا الاستدعاء. تأتي عينة عملية الفحص من ذلك الاتصال نفسه؛ لا يمرر المستدعي PIDs اختيارية أو ملف ثقة سابقًا.
- يربط الإجراء الثابت الشاهد الوارد بالاستدعاء المحفوظ لهذه المهمة فقط، ويعيد قياس كل صف نقل مطلوب من النواة مع PID/birth/PPID/PGID/SID/UID وboot/namespace. لا تفويض لمطابقة PID وحده أو قبول شاهد قديم أو عملية لا تقع ضمن السلسلة المثبتة. جميع العمليات الأخرى أو العينات المتغيرة تظل HOLD؛ لا استثناء مجهول أو قتل.
- تبقى فحوص source/creation/Root-role والدليل التاريخي على737، بينما فحوص واجهة النقل واختبارها علىW. Clock الأصلي والأرشيف الأصلي يحتفظان بالمدخلين وهويتيهما؛ لا بوابة/شهادة بديلة ولا إعادة توصيف لإيصال الحادثة. يستلزم أي تعديل مستهلك فعلي مراجعة SAME على الخلف قبل محاولة تأثير جديدة.

هذا تحديد لعقد الاستهلاك، وليس تنفيذًا لشاهد أو تعديلًا لحراسة التأثير. لا استعلام أو تأثير أو قائمة استثناءات تُنشأ الآن.
'''
with (A/'PROPOSAL.ar.md').open('a',encoding='utf-8') as f:f.write(addition)
sketch='''
CONSUMER CONTRACT ONLY — no current host edits:
  Current CACHE dispose_once.py loads Gate from incident SOURCE737; it cannot call the proposed API.
  Successor requires explicit INCIDENT_SOURCE737 + TOOL_SOURCE W (new reviewed/qualified source).
  Record/verify both clean identities independently before/after. Original failed receipt/creation/staging bind737.
  Load official RouterLink/check_target only from W; one process_witness=True check returns same-call witness.
  Preserve same invocation record; native fresh process rows must match exact observed lifetimes/full numeric chain.
  No historical PID inference, arbitrary trusted PID list, extra connection, automatic ignore or implemented effect.
'''
with (A/'PROPOSED_DELTA.sketch.txt').open('a',encoding='utf-8') as f:f.write(sketch)
context=json.loads((A/'SOURCE_CONTEXT.json').read_bytes())
context['consumer_contract']={'actual_current_CACHE_host':'p7-test2-ttl-disposition-20261125/dispose_once.py','current_host_cannot_call_new_API':'It loads incident737 Gate; no producer/API exists there','incident_source':'73768959738008a3ae79e310128c6d67f3198fbf immutable','tool_source':'W_NEW_OWNER_ADOPTED_TESTED_REVIEWED_CLEAN_COMMIT_NOT_CREATED','separate_before_after_identity_and_archive':True,'same_actual_check_invocation_witness_only':True,'fresh_rechecked_rows_required':['PID','birth','PPID','PGID','SID','UID','boot','namespace','complete ancestry'],'no_PIDlist_exemption_or_effect_implementation':True}
(A/'SOURCE_CONTEXT.json').write_text(json.dumps(context,indent=2)+'\n',encoding='utf-8')
m=json.loads((A/'MANIFEST.json').read_bytes())
for name in m['payload']:m['payload'][name]=sha(A/name)
m['incident_and_future_tool_source_separate']=context['consumer_contract']
m['initial_proposal_archive_preserved_sha256']=sha(old)
(A/'MANIFEST.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
packet=A/'P7-SAME-CHECK-PROCESS-WITNESS-PROPOSAL-R2.zip'
with zipfile.ZipFile(packet,'x',compression=zipfile.ZIP_DEFLATED) as z:
 for name in (*m['payload'],'MANIFEST.json'):z.write(A/name,name)
with zipfile.ZipFile(packet) as z:
 assert z.testzip() is None and len(z.namelist())==4
 for name in z.namelist():assert z.read(name)==(A/name).read_bytes()
r={'manifest_sha256':sha(A/'MANIFEST.json'),'packet_sha256':sha(packet),'unique_CRC_byte_verified_members':4,'initial_proposal_archive_preserved_sha256':sha(old),'no_source_edits_runtime_network_or_target_queries':True}
(A/'PACKET_ARCHIVE.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r))
