from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).parent/'system-leverage-producer-v1'
Q.mkdir(exist_ok=True)
def git(*args):
    return subprocess.check_output(['git',*args],cwd=R)
assert git('branch','--show-current').decode().strip()=='main'
assert not git('status','--porcelain'), 'canonical shared tree changed; preserve/re-read, do not overwrite'
before=git('rev-parse','HEAD').decode().strip()
hf=R/'docs/HANDOFF.md'
raw=hf.read_bytes()
text=raw.decode('utf-8')
assert 'E11 NATIVE PAPER SYSTEM SETTING PREFLIGHT CLAIM:' not in text
assert '| P5 native PAPER SYSTEM setting producer |' not in text
lines=text.splitlines(keepends=True)
now=next(i for i,line in enumerate(lines) if line.startswith('## Now ('))
board=next(i for i,line in enumerate(lines) if line.startswith('## Work board ('))
delimiter=next(i for i in range(board+1,len(lines)) if lines[i].strip()=='|---|---|---|')
lines.insert(delimiter+1,'| P5 native PAPER SYSTEM setting producer | E11 /root/e11_takeover read-only preflight / Root source+native / UID economic consumer / win-naji | Claimed bounded current P5d89 plan+AM5/setting clauses preflight; smallest genuine SYSTEM/SETTING_LEVERAGE actor/journal/financial-machine/FULL/Riskinstall producer before fresh native entry. Recon transfers exact read anchors; no new census or duplicated review. Read only actual frozen economic checkpoint once supplied; moving UID6source draft not authority. No PRIMARY alias/fixed leverage/approval target donation/copied reducer/new finance authority; no product lease/native/Docker. NEXT exact named producer flow/files/nodes+real positive/refusal recipe, Root grants implementation separately. Evidence economic-operation-v1/system-leverage-producer-v1; canonical R cache/memory only. |\n')
lines.insert(now+2,'E11 NATIVE PAPER SYSTEM SETTING PREFLIGHT CLAIM: /root/e11_takeover / Root01a187fc / win-naji, Root explicit reassignment from Recon exact partial trace. READONLY genuine missing SYSTEM/SETTING_LEVERAGE producer, within currentP5d89/AM5 and original settings guards; actual fresh nativeGR1 selected_native_leverage is unset, original Venue._setting/set_leverage must choose it. Native order actor currently refuses enter_system; original asyncSYSTEM recovery is not send authority. Need exact real Source operation context +SYSTEM actor/journal/TX1/TX2/O2/samePaperFULL/financial pair+Riskinstall, no PRIMARY alias/force1/target donation/copied reducer/default/READY grant. UID owns current economic6source/actor leaf, Root controls source leases/nativequeue; this preflight edits no product/test or other owner W. Current price734/sourceSAMEreviewCLOSED0 stays frozen underRootPG/native. Q .cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1. NEXT acquire exact UID frozen checkpoint, trace named existing APIs +plan controls, publish smallest concrete node lease/caller/acceptance proposal, then await explicit Root source lease while useful disjoint work continues. Claim committed+normal sync before source reads; no authornative/Docker/new project memory.\n\n')
summary=next(i for i,line in enumerate(lines) if line.startswith('## ملخص للمستخدم'))
lines.insert(summary+2,'- E11 يستلم مسارSYSTEM لضبط الرافعة الأصلية فيPAPER، وهو شرط أمام اختبار الدخول الاقتصادي الحقيقي. بدأ تحديد الربط الدقيق بين الممثل والسجل والحفظ؛ لا تُفرض رافعة ولا حالة جاهزة ولا يبدأ التنفيذ قبل حجز الملفات.\n\n')
assert git('rev-parse','HEAD').decode().strip()==before
assert hf.read_bytes()==raw
hf.write_text(''.join(lines),encoding='utf-8',newline='')
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md']
for args in (['diff','--check'],['add','docs/HANDOFF.md'],['commit','-m','Claim native PAPER SYSTEM setting producer preflight'],['push']):
    subprocess.run(['git',*args],cwd=R,check=True)
head=git('rev-parse','HEAD').decode().strip()
claim={'grade':'CLAIMED_READONLY_BEFORE_SOURCE','owner':'/root/e11_takeover / win-naji','canonical_claim_head':head,'parent_before':before,'handoff_sha256':hashlib.sha256(hf.read_bytes()).hexdigest(),'p5_plan_sha256':hashlib.sha256((R/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest(),'brain_plan_sha256':hashlib.sha256((R/'.cache/brain-design/PLAN.md').read_bytes()).hexdigest(),'source':'NO_PRODUCT_READ_OR_EDIT_YET','native':0,'scope':'ActualPAPER SYSTEM setting producer, not old asyncSYSTEM recovery or broad phase census','next':'Normal sync then frozen UID source/API/plan-only preflight; implementation only after exact Root file lease'}
(Q/'READONLY_CLAIM_E11.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
print(json.dumps(claim,indent=2))
