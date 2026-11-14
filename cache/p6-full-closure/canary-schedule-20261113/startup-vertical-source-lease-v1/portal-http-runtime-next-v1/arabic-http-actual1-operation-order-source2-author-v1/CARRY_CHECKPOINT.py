from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets')
E = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual1-operation-order-source2-author-v1')
F = E/'f1'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
assert sha(F/'CHECKPOINT.json') == 'efd8a3bd87281375aa916a66f169fb85cc41c6b4a39cdc82a6b088d1e32edec9'
cp = json.loads((F/'CHECKPOINT.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD') == cp['source_head']
assert not git('status','--porcelain')
for path,value in (cp['source2'] | cp['held_source2'] | cp['same_fix_docs2']).items():
    assert sha(W/path) == value, path
hf = W/'docs/HANDOFF.md'
before = hf.read_bytes()
assert hashlib.sha256(before).hexdigest() == cp['own_HF_sourcefix']
lines = before.decode('utf-8').splitlines(keepends=True)
markers = ('PORTALARABIC_ASSETS CURRENT', '| P6 early local Arabic portal assets |', '- المرحلة٦ مفتوحة.')
def chosen(s):
    return markers[0] in s or s.startswith(markers[1]) or s.startswith(markers[2])
assert all(sum(marker in s if i == 0 else s.startswith(marker) for s in lines) == 1 for i,marker in enumerate(markers))
replace = {
    markers[0]: 'ANSWER '+datetime.now(timezone.utc).isoformat()+' TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT FROZEN_SOURCE2_OPERATION_ORDER_REPAIR_54165_STATIC_ONLY_ACTUAL_FIRST1_RED_RETAINED_ROOT_CUSTODY. Frozenhead54165a9c867e07b4abc110dbed2b16a9b9389ada/tree0c98031181a6a81d8a278133a394b56be709375b/2553/CLEAN/remoteverified; CPefd8a3bd87281375aa916a66f169fb85cc41c6b4a39cdc82a6b088d1e32edec9 atH/arabic-http-actual1-operation-order-source2-author-v1/f1/CHECKPOINT.json. app5e0cd363 declarationorderonly/ARCH23d02d38 finiteCodeType graph+samefixAGENTS/ledger+ownHF; all22capsule name/owner/member/value rawAST + allproductbodiesbyteASTheld, all15localreferencesnowbeforecapture. Ruff2/format2/strictMypy2/ASTcompile2PASSf0ec4cc6; pureoriginalAST/CodeType healthy+normalizedPASS/fiveforwardmutantsREFUSED4179153f; wholebyte+ASTinverses/sourceproofabfabfd3/effective6/fixedfixtures/old103selectors+payloads+oracles/unit04bb/security9399held/noreservedrequest/all109=old103+newARCH6. OriginalactualFIRST1ec4d0P1F/CLEAN anddiagnosis2869preserved; no runtimecure/currentPG/remaining102/newARCH6run. Rootexclusivecustody source/PR/mainHF/windows afterthisHFonlycarrier; no furtherauthoredit. NEXT independentSOURCE2delta/currentPG thenoriginalfailed1FIRST underRootwindow; onlyifgenuinePASS proceedremaining102+newARCH6+concretelyaffectedlegacy originalcontexts. No productimports/pytest/Docker/build/SSH/native. Whole90/native/default/TLS/cohort/gates/main/release/full6OPEN.',
    markers[1]: '| P6 early local Arabic portal assets | RootP6Codex01a1d35d-6f16 / SOURCE2 54165/CPefd8a3 returned to Root review/runtime custody / win-naji; [Draft199](https://github.com/prositesa/crypto/pull/199) | Frozen54165/T0c980/2553/CLEAN/remoteverified: apporderonly+ARCHfinite22/15; static2PASSf0ec/pureASTPASS4179/proofabfabfd3/byte+ASTinverses/samefixdocs2. Old103/unit04bb/security9399 held; newARCH6UNRUN. PrioractualFIRST1 RED0P1F/CLEANec4d retained. NEXT independentdelta/currentPG→failed1FIRST→remaining102/new6/affectedlegacy onlyafterPASS; whole90/native/default/full6OPEN. |',
    markers[2]: '- المرحلة٦ مفتوحة. ثُبت إصلاح ترتيب سجلات هوية الواجهة في النسخة 54165 ورُفع إلى GitHub، مع حفظ أجسام المنتج والاختبارات السابقة وشروط الهوية. فحوص المصدر وضوابط الترتيب نجحت والدرس موثق بنفس الإصلاح. تسلم Root النسخة المجمدة للمراجعة والفحص الفعلي؛ تبدأ الحالة الفاشلة أولًا، ولم يثبت نجاح التشغيل بعد. بقية واجهة الويب ومسار PAPER والقبول الشامل لم تُغلق.',
}
afterlines=[]
for line in lines:
    match=next((m for m in markers if (m in line if m==markers[0] else line.startswith(m))),None)
    ending='\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else ''
    afterlines.append(replace[match]+ending if match else line)
after=''.join(afterlines).encode('utf-8')
assert b''.join(s.encode('utf-8') for s in after.decode('utf-8').splitlines(keepends=True) if not chosen(s)) == b''.join(s.encode('utf-8') for s in lines if not chosen(s))
(F/'HANDOFF_SOURCEFIX.bin').write_bytes(before)
hf.write_bytes(after)
git('diff','--check')
assert git('diff','--name-only').splitlines() == ['docs/HANDOFF.md']
git('add','--','docs/HANDOFF.md')
git('commit','-m','docs(portal): record frozen operation order source checkpoint')
carrier=git('rev-parse','HEAD')
assert not git('status','--porcelain')
assert git('diff','--name-only',cp['source_head'],'HEAD').splitlines() == ['docs/HANDOFF.md']
git('push','origin','HEAD:refs/heads/codex/p6-portal-arabic-assets')
remote=git('ls-remote','origin','refs/heads/codex/p6-portal-arabic-assets').split()[0]
assert remote==carrier
receipt={'at':datetime.now(timezone.utc).isoformat(),'source_head':cp['source_head'],'source_tree':cp['source_tree'],'checkpoint_sha256':sha(F/'CHECKPOINT.json'),'HF_only_carrier':carrier,'carrier_tree':git('rev-parse','HEAD^{tree}'),'remote_verified':remote,'physical_clean':True,'HF_before':hashlib.sha256(before).hexdigest(),'HF_after':hashlib.sha256(after).hexdigest(),'only_own3_HF_lines':True,'source2_held2_docs2_unchanged':True,'custody':'Root exclusive source/PR/runtime custody; author no further source edits'}
(F/'HF_CARRIER.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False,indent=2))
