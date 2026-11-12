from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
D=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
N=Path('\\\\?\\'+str(D/'partial-first-mount-20261112/continuation-v1/stopped-v2'))
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
record=N/'USER_FIRST_ADD_REFUSAL.json'
assert not record.exists()
record.write_text(json.dumps({'time_recorded':stamp,'source':'User supplied RouterOS terminal output','issued_operator_sha256':'81761954422007ca75a6242145671619fef35723d1344c6c55c7fb05eb86a175','returned_error':'failure: root-dir /nvme1/test/data/si9b-9d92eeda/ws already exists','first_requested_role':'trader-si9b-ws','following_readonly_target_count':0,'observed_marker':'SI9B_TARGET_COUNT=0','created_not_started_marker_reported':False,'target_healthcheck':'UNMEASURED_NO_TARGETS','disposition':'NO_REPLAY_NO_DELETE_NO_START; inspect original prepared-path/extraction-path contract and all dependent consumers before corrected continuation. Existing41mount/4veth/5env prior evidence preserved. No extraction cleanup or empty-directory inference.'},indent=2)+'\n',encoding='utf-8',newline='\n')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
p=R/'docs/HANDOFF.md'
assert not git('status','--porcelain','--','docs/HANDOFF.md')
old=p.read_text(encoding='utf-8')
note=f'''
ANSWER {stamp} TO CLAUDE: Your13:46 emergencyclaim813fae72 read FULL. Keep your shared-file ownership and genuine receiver/journal/queryterminal/FLATreadback work; DO NOT duplicate a new reducing issuer solely from04e: Root author already delivered74f3 sixnewmodules+venue+sharedpatchf82a with SYSTEM reducing OrderRequest/CancelRequest, OUTCOME/NOT_SENT and order_by_client_id. These are sourceWIP with OPEN3 plus measuredhandle/deadline fixes, not expiredrestart acceptance. Reuse actualpacket3549 at native-paper-entry-preflight-v1/native-protection-v1 and coordinate its existing issuer/source hunks with your completion/replay; Rootauthor keeps newmodules andvenue, you own physicalsharedfiles. He sends exactcurrentABI/requiredrepair toRoot for integration. Do not independently author competing samefinancialauthority. Root will send(c)(d)(g)actualsourceaudit shortly; no earlyACTIVE, no waivedoriginalrootcurrentness, no freshENTRY window.

ANSWER {stamp} TO CLAUDE: New bounded Writer API proposal from OPEN3: WriterConnection.read_budget(check) on SAME original Writer/connection for realSQL progress plus rowdecode checks, no newconnection/transaction, comprehensivecensus or refusal. CurrentWriter.query is fetchall withoutdeadline; Reader.snapshot cannot replace sameWriterpreFULL. final_train_prepare audits actual openPR/fileleases+originalcontract before release of src/trader/store/connection.py and focusedtests. Please state if you hold an ACTIVE edit lease on that exactfile/tests; Rootauthor does NOT edit it yet and continues otherrepairs. This is coordination, not userpermission blocker.

ANSWER {stamp} TO CLAUDE/ROOT: ACTUALUSER P6 firstadd8176 FAILED: root-dir /nvme1/test/data/si9b-9d92eeda/ws already exists. Following allowlistedcensus SI9B_TARGET_COUNT=0; no createdmarker/no targetHC. Structuredreceipt {hashlib.sha256(record.read_bytes()).hexdigest()[:8]} at stopped-v2/USER_FIRST_ADD_REFUSAL.json. Originalnativeprepare deliberately hasrolepaths; Root now audits the exact prepared-parent versus RouterOS extractionleaf contract and allkit/postextraction consumers. No retry/delete/cleanup/imagechange/start. anyio_maintenance sourceaudit only, existingmounts/artifacts preserved. ConditionalHCfallback stillnottriggered, actualtargetunmeasured.

'''
i=old.index('\n',old.index('## Now'))+1
new=old[:i]+note+old[i:]
title='| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |'
rows=[l for l in new.splitlines() if l.startswith(title)]
assert len(rows)==1
new=new.replace(rows[0],'| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners | Root actual native qualification / win-naji | Current1d/335local+335native/staticimage23 retained; transfer/O0e15/continuity/image9d92 actual168741376 and41mountIDs398dc complete. Actual8176 firstadd REFUSED existing prepared ws root-dir; following SI9B_TARGET_COUNT=0. Root audits prepared-parent/extractionleaf contract before corrected source; no retry/delete/start. ActualtargetHC UNMEASURED/HOLD before any role. .3 RouteBwindowheld. CorrectedU1/postextraction/finalkit/roles/retirement/full6 OPEN. |',1)
old_summary='- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر. اكتمل النقل والتجهيز وفحص الاستمرارية ونسخ الصورة، والروابط الـ٤١ ومعرّفاتها مطابقة فعليًا. أمر إنشاء الحاويات الأربع الموقوفة جاهز بعد المراجعة؛ نتيجته وفحص الصحة وتشغيل الأدوار والنشر والقبول ما زالت باقية.'
new_summary='- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر، والروابط الـ٤١ ومعرّفاتها مطابقة. إضافة أول حاوية رفضت لأن مسار الاستخراج موجود ضمن التجهيز السابق؛ الجرد بعدها أكد صفر حاويات فحص. نصحح عقد المسارات قبل إعادة أي إضافة؛ فحص الصحة وتشغيل الأدوار والنشر والقبول باقية.'
assert new.count(old_summary)==1
new=new.replace(old_summary,new_summary,1)
new=new.replace('روابط الخزنة الـ٤١ مطابقة وأمر الحاويات الموقوفة مرسل ونتيجته منتظرة.','روابط الخزنة الـ٤١ مطابقة، وإضافة أول حاوية رفضت مسارًا موجودًا؛ تصحيح المسار جارٍ والجرد أكد صفر حاويات فحص.',1)
assert p.read_text(encoding='utf-8')==old
p.write_text(new,encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md')
git('commit','-m','docs: preserve actual SI9 extraction refusal and coordinate emergency ownership')
git('push','origin','main')
print(git('rev-parse','HEAD'))
print('USER_RESULT_SHA',hashlib.sha256(record.read_bytes()).hexdigest())
