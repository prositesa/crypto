from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1/callback-origin-repair-v1'
def git(*args): return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
assert git('rev-parse','HEAD')=='d1f75987710495c45b02ffcfd038a520f3c52d05'
assert git('status','--porcelain')==''
exception=H/'healthz-owned-callback-origin-claim-v1/EXACT_IMPORT_AND_DEPENDENCY_CORRECTION.json'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(exception.read_bytes())=='278d2ac573c2d2aa1b42d1ababa55fc4f7eeb555a4b6b43b3f469820d91bd84f'
hf=W/'docs/HANDOFF.md'; before=hf.read_bytes(); text=before.decode('utf-8')
anchor='FirstownHFclaim commit/push precedes canonicaladdedpathedit.'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+' Ownclaimd1f759 pushedbeforecanonicaledit; Rootexactimportexception278d2ac5/main8814ff25 nowpermitsONLYtwo newnames HEALTH_CANONICAL_ORIGINALS andhealth_canonical_check inexistingcanonical_json ImportFrom, oldCanonicalJsonError/canonical_bytes/loads_strict names/order/aliases/levelheld. ThisHF-onlycompanion pushesbeforewireimportedit; oldwireprefix becomesoneimportinverse, notbyteidentity. ActualModelMeta nativeinstancecheckdescriptor credited; ABCMetaMapping Pythoncode/closureguard andBaseModelgetattrcell actualpaths only.')
old='بقاء دوال داخلية يمكن تبديل كودها مع ثبات أسمائها؛ أُسند تثبيت أصلها وضوابط رفضها دون تغيير رسائل الصحة أو الاختبارات الستين الحالية.'
new='بقاء دوال داخلية يمكن تبديل كودها مع ثبات أسمائها؛ أُسند تثبيت أصلها وضوابط رفضها مع استيراد اسمي تحقق من منتجها الأصلي فقط، دون تغيير رسائل الصحة أو الاختبارات الستين الحالية.'
assert text.count(old)==1; text=text.replace(old,new)
row='BEFOREADDEDPATHEDIT Rootb9fc/main366 +ownHFclaim;'
assert text.count(row)==1; text=text.replace(row,'BEFOREIMPORTEDIT Root278d/main8814 +ownclaimd1f759; exactHEALTH_CANONICAL_ORIGINALS/health_canonical_check importnames only;')
assert hf.read_bytes()==before; hf.write_text(text,encoding='utf-8',newline='')
out=E/'EXACT_IMPORT_COMPANION_BEFORE_EDIT.json'; assert not out.exists()
out.write_text(json.dumps({'root_exception_sha256':sha(exception.read_bytes()),'producer_exports':['HEALTH_CANONICAL_ORIGINALS','health_canonical_check'],'old_import':'from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict','new_import_additions_only':True,'wire_all_other_old_prefix_bytes_held':True,'canonical_full_old_prefix_bytes_held':True,'actual_ModelMeta_instancecheck':'native type descriptor','actual_Python_instancecheck':'Mapping/ABCMeta; stdlib function closure empty','before_head':git('rev-parse','HEAD')},indent=2)+'\n',encoding='utf-8')
git('add','--','docs/HANDOFF.md'); assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
git('commit','-m','docs: claim exact declaring canonical imports before wire edit')
git('push','origin','HEAD:refs/heads/codex/p6-public-core-healthz')
head=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/codex/p6-public-core-healthz').split()[0]==head
record={'head':head,'claim_sha256':sha(out.read_bytes()),'before_wire_import_edit':True,'before_canonical_edit':True,'clean':git('status','--porcelain')==''}
(E/'EXACT_IMPORT_PUBLISHED.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8'); print(json.dumps(record,indent=2))
