"""Offline source-context proposal; no source edits, imports, tests or target access."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import zipfile
from datetime import datetime, timezone

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).resolve().parent
HEAD='1c6ce335f957223713717f71166d114ab99835e5'
BASE='73768959738008a3ae79e310128c6d67f3198fbf'
paths=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py')
sha=lambda raw:hashlib.sha256(raw).hexdigest()

def git(*args):
    result=subprocess.run(['git','-C',str(C),*args],capture_output=True,check=True)
    return result.stdout

sources={p:git('show',HEAD+':'+p) for p in paths}
contexts={}
for path,raw in sources.items():
    tree=ast.parse(raw)
    names=('ssh_argv','remote_command','target_command','target_answer_problems','_router_process','RouterLink','check_target') if path==paths[0] else ('test_the_target_check_is_a_fixed_command_that_creates_nothing','test_only_the_test_container_without_product_data_is_a_target','test_each_target_accepts_only_its_own_host_name')
    found={x.name:x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}
    contexts[path]={'before_head':HEAD,'before_blob':git('rev-parse',HEAD+':'+path).decode().strip(),'before_sha256':sha(raw),'bytes':len(raw),'same_bytes_as_failed737':raw==git('show',BASE+':'+path),'anchors':{name:{'start':found[name].lineno,'end':found[name].end_lineno,'source':ast.get_source_segment(raw.decode(),found[name])} for name in names}}
assert contexts[paths[0]]['same_bytes_as_failed737']
context={'format':'p7.same-check-process-witness.source-context.v1','read_utc':datetime.now(timezone.utc).isoformat(),'source_owner':'P6 current owner; Root must request actual owner adoption or explicit bounded lease','source_head':HEAD,'failed_source':BASE,'paths':contexts,'source_edits':False,'network_runtime_or_target_access':False,'prior_transport_contract_manifest':'e2d4361d670b4e96d7f2b8fddd5e16b0e23d77503029d330595bbb49ec3db618','first_limitation':'check_target has no witness hook: one remote(target_command) call, original marker validation, return None; RouterLink/_router_process return only exit/text and export no remote lifetime association.','no_CACHE_proxy_or_runner_argv_rewrite':True}
(A/'SOURCE_CONTEXT.json').write_text(json.dumps(context,indent=2)+'\n',encoding='utf-8')
proposal='''# اقتراح محلي فقط: شاهد عملية من اتصال فحص الهدف نفسه

النتيجة المباشرة: يلزم تعديل رسمي محدود في `scripts/linux_gate.py` يملكه P6؛ لا توفر الواجهة الحالية طريقة لإلحاق الشاهد بنفس `check_target` دون تغيير أمر النقل. لن نستخدم وكيل CACHE أو إعادة كتابة argv أو قراءة SSH أخرى.

## التغيير المقترح

المساران فقط في طلب المصدر الأولي:

1. `scripts/linux_gate.py`: إضافة خيار داخلي صريح `process_witness=False` إلى `check_target` مع نتيجة شاهد أو `None`؛ السلوك الافتراضي يبقى الأمر والعودة الحاليين. في وضع الشاهد، يبني مساعد داخلي مغلق أمرًا واحدًا يحتوي `target_command()` الأصلي حرفيًا ثم `&& exec /usr/local/bin/python3.14 -I -S -B -c <fixed-witness>`. لا وسيط PID أو مسار أو شيفرة أو أمر حر، ولا CLI جديد.
2. `tests/unit/scaffold/test_linux_gate_router.py`: إبقاء اختبارات الأمر والرفض الافتراضية، وإضافة ضوابط الواجهة وشاهد Linux الفعلي المحددة أدناه. أي مستهلك حرفي آخر يثبته محدد النطاق الأصلي يُعرض على مالكه؛ لا تفويض ضمني لتغيير ملفات أخرى.

تبقى `RouterLink.remote` و`ssh_argv` و`remote_command` و`_router_process` بلا تعديل. يبقى عدد اتصالات `check_target` واحدًا، ويظل `QUICK_TIMEOUT_S=120` كما هو. يجري منتج الشاهد المحدود خلال مهلة timerfd الحقيقية البالغة ثانيتين المستخدمة في آلية القراءة المراجعة؛ لا استعارة أو تمديد مهلة. يجب تثبيت شيفرة المنتج الرسمية والمحلل تحت ملكية المصدر قبل أي تنفيذ.

## الحقول والعمر الحقيقي

ينفذ `exec` داخل اتصال الفحص الأصلي بعد طباعة علامة الهدف؛ لذلك عينة self ووالديها تنتمي إلى نفس طلب الفحص، ولا تأتي من اتصال لاحق. يعيد المنتج سجلًا وحيدًا بعلامة مغلقة، يتضمن boot/namespace العامة وself PID ثم السلسلة الرقمية الكاملة إلى PID1. لكل عينة: PID وbirth ticks وPPID وPGID وSID وUID/GID، مع pidfd وstat/status/stat وإعادة فحص السلسلة الكاملة قبل الإخراج. يعاد استخدام آلية `proc_record` و`observed_ancestor_chain` المراجعة نفسها؛ لا اسم عملية أو argv أو env أو exe أو منافذ أو أسرار مطلوبة لهذا الشاهد.

الغائب أو المتبدل أو المرفوض أو السلسلة غير المكتملة أو المهلة المنتهية يبقى رفضًا/UNKNOWN. يحافظ المنتج على جميع الإغلاقات وسبب الخطأ الأصلي. المحلل يرفض الحجم الزائد والعلامة المفقودة/المكررة والبنية أو الأنواع غير الصحيحة؛ ولا يقبل الشاهد إلا بعد تشغيل `target_answer_problems(code, output, expected=link.target.hostname)` الأصلي ونجاحه. تظل علامات hostname/UID/protected paths الأصلية دون تعديل، وأي exit غير صفري أو هدف/UID/مسار محمي غير صالح يبقى رفضًا مهما كان الشاهد.

## استهلاك الشاهد قبل أي تأثير

ينادي مضيف الإجراء النسخة الرسمية المراجعة مرة واحدة مع `process_witness=True`، ويحفظ النتيجة مع سجل الأمر وClock/source-before/after والأرشيف الأصلي. تمر هذه النتيجة إلى الإجراء الثابت كواقعة من هذه الاستدعاء نفسه، لا كقائمة PIDs موثوقة يكتبها المستدعي. قبل أي استثناء لحالة نقل مثبتة يجب ربط العينات الحالية بنفس boot/namespace وبنفس PID/birth وPPID/PGID/SID/UID والسلسلة المعاد فحصها، وبنفس استدعاء الفحص المحفوظ. تبقى حراسة العملية/المجموعة/UID والمهل والمسار وDATA والنواة كما هي؛ أي عملية غير مرتبطة أو متغيرة تبقى HOLD. الشاهد وحده ليس ترخيص تنظيف أو قتل أو شهادة قبول.

هذا الربط لا يثبت بأثر رجعي أن 6414/33310753 و6416/33310762 كانا من الفحص الماضي؛ يبقيهما مجهولين. الحراسة المستقبلية تقيس غيابهما الطبيعي أو ترفض وجودهما، دون قراءة منفصلة لملاحقة PID جديد. إن بقيا حيّين بلا دليل ارتباط، يتوقف الإجراء؛ لا وعد بأن إضافة الشاهد وحدها تحل الحالة السابقة.

## ضوابط Linux المقترحة قبل تبني المصدر

- الاختبارات الحالية تبقى كما هي للفرع الافتراضي. ضابط الواجهة يثبت اتصال remote واحدًا، ووجود الأمر الأصلي حرفيًا، وعدم تغيير خيارات SSH أو مهلة120s أو ترتيب رفض الهدف؛ لا اتصال ثالث ولا وكيل runner.
- طفل Linux حقيقي في جلسة مملوكة ومحدودة يخرج شاهد self/ancestry؛ يقارن الأب PID/birth/PGID/SID وpidfd الفعلية. لا تزوير Root أو ARM أو نواة؛ نجاح UID1000 يثبت آلية الميتاداتا فقط.
- ضابط عبر قنوات مملوكة يغيّر عمر أحد الأسلاف أو يعيد نسب الطفل بين العينة وإعادة الفحص، فيثبت UNKNOWN/رفضًا بدل سلسلة مستقرة زائفة. لا busy spin؛ تستخدم الانتظارات الوظيفية الأصلية وجلسات الأطفال المحدودة.
- مهلة timerfd فعلية منتهية عند إعادة الفحص يجب أن ترفض بلا شاهد نجاح؛ لا تعديل لمهلة الإنتاج أو constructor/clock override.
- الهدف الخاطئ وUID غير Root والمسار المحمي وexit غير الصفر تبقى حالات رفض أصلية حتى مع شاهد صحيح شكليًا. الشاهد الناقص/المكرر/المتغير/خارج الحجم يرفض، ولا يدخل سبب الخطأ الخاص أو payload في السجل.
- بعد static الكامل والمحدد الرسمي B/requiredA ومراجعة المصدر نفسها: عينة أصلية واحدة مؤهلة بالتفويض الحالي للتحقق من ربط اتصال الفحص الفعلي؛ دليل x86 ليس ارتباط SSH أصليًا أو قبول native/phase.

## الملكية والحالة

هذا اقتراح نصي على بايتات P6 الفعلية `1c6ce335`، وليس patchًا جاهزًا للتشغيل. يضم `SOURCE_CONTEXT.json` before hashes وGit blobs والأسطر الفعلية. يطلب Root التبني من المالك أو إفراجًا محدودًا عن هذين المسارين قبل أي تعديل. لا تغييرات مصدر أو اختبارات أو اتصالات أو آثار نُفذت بهذا الاقتراح، ولا يوجد مراجع جديد.
'''
(A/'PROPOSAL.ar.md').write_text(proposal,encoding='utf-8')
sketch='''DESIGN SKETCH ONLY — NOT AN IMPLEMENTED OR APPLY-READY PATCH.
Owner lease/adoption is required. Native fixed producer/schema/parser implementation must be reviewed before execution.

scripts/linux_gate.py — existing check_target hunk, optional internal parameter/result:

- def check_target(link: RouterLink, cwd: Path) -> None:
+ def check_target(link: RouterLink, cwd: Path, *, process_witness: bool = False) -> dict[str, Any] | None:
      # Existing default command bytes, transport and refusal remain unchanged.
-     code, output = link.remote(target_command(), cwd=cwd)
+     command = target_command()
+     if process_witness:
+         command = _target_process_witness_command(command)
+     code, output = link.remote(command, cwd=cwd)
      problems = target_answer_problems(code, output, expected=link.target.hostname)
      if problems:
          raise InfraError(...)  # EXACT existing body and reason, no witness-based override.
+     return _target_process_witness_answer(output) if process_witness else None

scripts/linux_gate.py — new CLOSED helpers, no generic command/PID options:
  _target_process_witness_command(original_target_command: str) -> str
    Uses actual unchanged target_command bytes and fixed exec of original ROUTER_PYTHON.
    Literal producer only self + complete rechecked numeric ancestor chain, real2s timer/pidfds/FD cleanup.
  _target_process_witness_answer(output: str) -> dict[str, Any]
    Requires exactly one bounded marker and closed schema after original target validation succeeded.

tests/unit/scaffold/test_linux_gate_router.py — ADD only relevant named controls:
  test_target_process_witness_uses_same_single_remote_check_and_original_validation
  test_actual_own_child_session_witness_matches_pidfd_and_complete_ancestry
  test_actual_changed_ancestor_or_expired_timer_refuses_witness
  test_target_negative_validation_cannot_be_overridden_by_process_witness
  test_process_witness_closed_schema_rejects_missing_duplicate_changed_and_oversize

UNCHANGED: default target_command/check validation; RouterLink/runner/SSH options; ordinary target mapping;
all actual ownership/freshness/UID/deadline/path/DATA/kernel protections; no new CLI; no historical PID association.
'''
(A/'PROPOSED_DELTA.sketch.txt').write_text(sketch,encoding='utf-8')
files=('SOURCE_CONTEXT.json','PROPOSAL.ar.md','PROPOSED_DELTA.sketch.txt')
m={'format':'p7.same-check-process-witness.proposal.v1','status':'OFFLINE_PROPOSAL_OWNER_SOURCE_LEASE_REQUIRED_NOT_IMPLEMENTED','source_head':HEAD,'source_paths':{p:{k:contexts[p][k] for k in ('before_blob','before_sha256','same_bytes_as_failed737')} for p in paths},'payload':{p:sha((A/p).read_bytes()) for p in files},'no_source_edits_runtime_network_or_target_queries':True,'no_CACHE_proxy_argv_rewrite_PIDlist_or_unknownRoot_exemption':True,'historical6414_6416_association':'UNKNOWN_NOT_RETROACTIVELY_INFERRED','new_reviewer':False}
(A/'MANIFEST.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
packet=A/'P7-SAME-CHECK-PROCESS-WITNESS-PROPOSAL.zip'
with zipfile.ZipFile(packet,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for path in (*files,'MANIFEST.json'):z.write(A/path,path)
with zipfile.ZipFile(packet) as z:
    assert z.testzip() is None and len(z.namelist())==4
    for name in z.namelist():assert z.read(name)==(A/name).read_bytes()
r={'manifest_sha256':sha((A/'MANIFEST.json').read_bytes()),'packet_sha256':sha(packet.read_bytes()),'unique_CRC_byte_verified_members':4,'source_paths':m['source_paths'],'no_execution':True}
(A/'PACKET_ARCHIVE.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r))
