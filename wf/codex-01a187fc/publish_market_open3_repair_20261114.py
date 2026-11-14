from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-public-market-stream'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-market-sse-open3-repair-author-v1'
D=E/'checkpoint-002-final-source2'
sha=lambda b:hashlib.sha256(b).hexdigest()
def call(*args):return subprocess.check_output(list(args),cwd=W).decode('utf-8').strip()
def git(*args):return call('git',*args)
def run(*args):subprocess.run(list(args),cwd=W,check=True)
assert git('branch','--show-current')=='codex/p6-public-market-stream'
assert git('rev-parse','HEAD')=='51907fb5aea2936546bbf2c622205dd28ae8471c'
assert not git('diff','--cached','--name-only')
paths=['src/trader_dash/core.py','tests/unit/dash/test_core_market.py']
assert set(git('diff','--name-only').splitlines())==set(paths)
assert sha((D/'CHECKPOINT.json').read_bytes())=='92e00bfdeac5dc3c4d6ca6999909803e9429c9854ec6eb9180efa96938f303ab'
cp=json.loads((D/'CHECKPOINT.json').read_text(encoding='utf-8'))
raw={p:(W/p).read_bytes() for p in cp['source7']}
assert {p:sha(b) for p,b in raw.items()}==cp['source7']
assert all((D/p).read_bytes()==b for p,b in raw.items())
gh='C:/Program Files/GitHub CLI/gh.exe'
pr=json.loads(call(gh,'pr','view','200','--repo','prositesa/crypto','--json','number,state,isDraft,headRefName,headRefOid,baseRefName,body'))
assert pr['isDraft'] and pr['state']=='OPEN' and pr['baseRefName']=='main'
assert pr['headRefName']=='codex/p6-public-market-stream' and pr['headRefOid']==git('rev-parse','HEAD')
assert not (D/'GIT_IDENTITY.json').exists()
hf=W/'docs/HANDOFF.md';before=hf.read_bytes();lines=before.decode('utf-8').splitlines()
now='ANSWER P6-MARKET-CORE-TRANSPORT CURRENT';row='| P6 original Core market subscription transport |'
assert sum(x.startswith(now) for x in lines)==1 and sum(x.startswith(row) for x in lines)==1
summary='- المرحلة٦ مفتوحة. بدأ إصلاح ملاحظات نقل السوق الثلاث في ملفين فقط: حراسة مالك نقطة الاتصال قبل الاستدعاء، وإبقاء التنظيف الفعلي متاحًا عند فساد منطق العمل، وتوثيق أصل فاحص التنظيف الداخلي. الحالات السابقة الـ٤١ ثابتة ولم تُشغّل؛ التحقق التشغيلي والمخطط والربط والقبول الشامل باقية.'
assert lines.count(summary)==1
for i,line in enumerate(lines):
    if line.startswith(now):
        lines[i]=now+' SOURCE2 REPAIR FROZEN CP92e00bfd/corea4383c33/test21eff551/static2b1cf1259 PASS Ruff/format/strictMypy, all18fn52casesUNRUN. Claimac77/reviewc330 OPEN3 preservedsourceonly; finite endpoint owner/rawstorage/bound-self checked beforeopen/check andafteryield; finite physicalcleanup independentof next/subscribe/current consumption, knownresourcesretiredwithoutdiscardingnativeunknown-close debt; selecteddynamiccheck code/globals/closure/cells checkedBEFOREcall, invalidchecknevercalled/heldoriginalcleanupattempted. Rootbeforeeditcompanionda048 renamedONEoldfn3cases to actualphysicalretirement oracles BEFORErestore; other14fn38 byte/ASTheld, alloldhelpers+scalar/Endpoint/peer/lifetimeprefixinverseexact, other5Domain/Rootarch2/effective6 held. New3fn11genuineCoreHubcontrolsUNRUN. Firststaticc559/source mechanical failures andprestaticquotingrefusal saved; static297priorWIP notfinalcompanion. Sourcecommit/Gitrawidentity savedwithCP; NEXT Rootnonauthorintegrateddelta/originalrawscanner/exactarch2/currentPG/LinuxafterP5window. No sourceC0/runtime/native/HTTP/fullL12/full6 acceptance; source7HOLD afterpublication.'
    elif line.startswith(row):
        lines[i]=row+' originalSBox / Codex source2 author / win-naji; [Draft200](https://github.com/prositesa/crypto/pull/200) | SOURCE2 FROZEN CP92e00bfd/staticb1cf0; corea438/test21ef, 18fn52UNRUN (old41+new11). Rootcompanionda048 ONEfn3oracle+rename/other14fn38exact; oldreviewOPEN3 preserved, no selfC0. Domain5/Rootarch2/HTTPheld. NEXT Rootreview/scanner/arch2/PG/Linux; Full6OPEN. |'
    elif line==summary:
        lines[i]='- المرحلة٦ مفتوحة. حُفظ إصلاح ملاحظات نقل السوق الثلاث في ملفين، ونجحت فحوصهما الثابتة. أُضيفت١١ حالة لضبط الحواف، وصُحح تأكيد تنظيف واحد ذي٣ حالات بتوثيق مسبق؛ بقية٣٨ حالة قديمة ثابتة. جميع٥٢ حالة غير منفذة؛ المراجعة المستقلة والفحوص التشغيلية ومخطط السوق والربط والقبول الشامل باقية.'
after=('\r\n'.join(lines)+'\r\n').encode('utf-8')
assert hf.read_bytes()==before
(E/'HANDOFF_BEFORE_SOURCE_COMMIT.md').write_bytes(before)
hf.write_bytes(after)
run('git','add','--',*paths,'docs/HANDOFF.md')
assert set(git('diff','--cached','--name-only').splitlines())==set([*paths,'docs/HANDOFF.md'])
run('git','commit','-m','fix(portal): bind stream endpoint and retain original cleanup')
head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
for p,b in raw.items():assert subprocess.check_output(['git','show',head+':'+p],cwd=W)==b
assert not git('status','--porcelain')
run('git','push','origin','HEAD')
assert git('ls-remote','origin','refs/heads/codex/p6-public-market-stream').split()[0]==head
body='''The native Core market subscription client now verifies its original endpoint instance, storage and bound owner before dispatch. Original cleanup remains available when unrelated consumption delegates change, and the selected per-channel cleanup check is authenticated before invocation.

This PR supplies only the existing SubscribeRequest/Subscribed/future MarketUpdate transport over the protected Core Unix socket. It retains one stream child alongside the original scalar client, framing/caps/deadlines, native peer policy, sequence/loss checks and honest cleanup debt. Existing market schemas and algorithms remain unchanged.

The OPEN3 source review is preserved. The repair changes core.py and its test only; the five Domain producers and Root architecture inputs are held. A published before-edit companion renames one old three-case cleanup test and replaces its incorrect business-source FD-debt expectation with actual task/socket/FD/parent-slot retirement observations before restoration. The other 14 old test functions/38 cases remain source and AST exact. Three new functions add 11 genuine Core/MarketHub controls.

Validation: exact repair Ruff, formatting and strict Mypy pass; old bodies, original endpoint/scalar lifetime, fixed inputs and source inverses are qualified in the frozen packet. All 18 functions/52 runtime cases are UNRUN. Native role values in these unit fixtures are explicitly DATA. Independent integrated delta review, original scanner and finite architecture companion, current source pregate and governed Linux execution remain pending. HTTP SSE, idle authentication, full L12 payloads, native deployment and whole Phase 6 remain open.

Frozen repair: `.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-market-sse-open3-repair-author-v1/checkpoint-002-final-source2/CHECKPOINT.json` (92e00bfd). Original source packet 9caf and review c330 are retained. No runtime or whole-phase pass is claimed.
'''
bodypath=E/'PR200_REPAIR_BODY.md';bodypath.write_bytes(body.encode('utf-8'))
run(gh,'pr','edit','200','--repo','prositesa/crypto','--body-file',str(bodypath))
readback=json.loads(call(gh,'pr','view','200','--repo','prositesa/crypto','--json','isDraft,headRefOid,body'))
assert readback['isDraft'] and readback['headRefOid']==head
assert readback['body'].replace('\r\n','\n')==body
assert all((W/p).read_bytes()==b for p,b in raw.items())
data={'at':datetime.now(timezone.utc).isoformat(),'source_commit':head,'tree':tree,'tracked_count':len(git('ls-files').splitlines()),'source7':cp['source7'],'raw_frozen_Git_blob_exact':True,'remote_head_verified':True,'clean_index_worktree':True,'pr':200,'draft':True,'pr_body_LF_readback_exact':True,'runtime':'ALL52_UNRUN','source_custody':'RETURNED_ROOT_HOLD'}
(D/'GIT_IDENTITY.json').write_bytes((json.dumps(data,indent=2)+'\n').encode('utf-8'))
print(json.dumps(data,indent=2))
