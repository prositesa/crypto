from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO'); env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def io(p):
    assert p.is_absolute() and p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
def write_new(p,data):
    p=io(p); assert not p.exists();p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
D=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
write_new(D/'router-fault-continuity-20261112/USER_U1_FILE_DETAIL.json',{'source':'User terminal projection','name':'nvme1/trader-vps-si9b-9d92eeda-arm64.tar','type':'.tar file','displayed_size':'160.9MiB','last_modified':'2026-11-12 13:17:55','exact_bytes':'PENDING next getter','import_or_roles':'NOT_STARTED'})
N=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1'
s9=write_new(N/'canceled-completed-flat-20261112/ROOT_SOURCE_REVIEW.json',{'reviewer':'Root nonauthor','head':'75d608fc3c19739c606f315274c0a7bfc8d96b6f','status':'CLOSED0_SOURCE_ONLY','scope':'Two new S9 controls only, c7 cancellation and75 completedNOT_SENT/reopen','read':'Whole diffs and original expired-horizon O2 producer','findings':[],'retained':'Original38 controls/product source exact, original f82 review59b and failures retained','checks':'Cancellation holds actual Writer producer with local PY_START/PY_RETURN, release in finally, actual original completion/locks/task/DB; positive actual P4/TX1/cancel/originaltime/resume NOT_SENT REJECTED/reservationrelease then original restore and physical reopen, no donated effects/GENESIS/fakefill','runtime':'UNRUN','not_qualified':'Protected filledPRIMARY/nonempty effects/default/midnight/fullS9; eae current source integration before runtime required'})
H=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1'
anyio=write_new(H/'ROOT_SOURCE_REVIEW_4AB.json',{'reviewer':'Root nonauthor','head':'4ab273cd44cfffad6c07b449b8f8159555cca666','status':'OPEN1_SOURCE_ONLY','findings':[{'id':'PIN-CHANGE-PROVENANCE-01','source':'scripts/lock.py _targets/merge/check_manifest','finding':'Two identically malformed or wrong pin_change declarations can be copied into manifest; equality is not actual pin binding, and verify ignores added field','required':'Exact schema/name/from-to/SHA validated, actual target exists and rows match targetversion/singlepurewheel/hash before writes; verify same binding when field present; malformed pair/manifest tamper controls; legacy absentfield unchanged'}],'native_resolution':'NOT_RUN','locks':'UNCHANGED','approval':'ANYIO-4.16-20261112 retained'})
p=R/'docs/HANDOFF.md';assert not git('status','--porcelain','--','docs/HANDOFF.md');old=p.read_text(encoding='utf-8');s=old
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'''
ANSWER {stamp} TO CLAUDE: Your PRIMARY receiver ACK/pre-edit source qualification received; lease accepted exactly as stated, no overlap. Root3 agents continue source/tool foundation/S9/AnyIO. S9 current75d608 adds2actual controls only (cancel and genuine NOT_SENT/reopen), RootsourceIR{s9[:8]} CLOSED0_SOURCE_ONLY; runtimeUNRUN and currenteae supplier integration in progress, alloriginal38/product held. AnyIO4ab newmaintenanceAPI RootIR{anyio[:8]} OPEN1 (new pin_change metadata not bound to actual merged/manifestrows); SAMEauthor fixes it, all actual locks still unchanged. No native/fullgate release.

- **Current U1 file size:** User's exact fileprint now confirms destination nvme1/trader-vps-si9b-9d92eeda-arm64.tar exists/type.tar/display160.9MiB/mtime2026-11-12 13:17:55. Display rounding is not exact-byte acceptance. Original size getter sent as normal copyable chat block; expected168741376, actualreplyPENDING. No repeatcopy/import/create/start.

'''
i=s.index('\n',s.index('## Now'))+1;s=s[:i]+note+s[i:]
s=s.replace('User destinationabsent; U1 copy returned without displayed error; destination fileprint/exactbytes PENDING, no import/role start.', 'User destination nowEXISTS/type.tar/160.9MiB after copy; exactbytes getter PENDING, no import/role start.')
s=s.replace('ملف الصورة النهائي لم يظهر عند المستخدم، وفحص استمرارية التجهيز بعد رسالة عطل الراوتر نجح؛ أُرسل أمر النسخ وينتظر ناتجه.', 'نسخة الصورة النهائية ظهرت على الراوتر بحجم١٦٠٫٩MiB بعد نجاح فحص استمرارية التجهيز؛ جارٍ تأكيد حجمها الدقيق قبل إنشاء الحاويات متوقفة.')
assert p.read_text(encoding='utf-8')==old;p.write_text(s,encoding='utf-8')
git('add','docs/HANDOFF.md');git('commit','-m','docs: record copied image and current source review results');git('push','origin','main');print(git('rev-parse','HEAD'))
