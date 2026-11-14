"""Authorize one measured FILE digest companion before it is edited."""
import hashlib,json,subprocess
from datetime import UTC,datetime
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-version-durable-status'
V=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1'
E=V/'actual-old11-test-repair-claim-v1';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
claim=E/'CLAIM.json';assert sha(claim)=='b871cbbe7788b5c5016fa4860618747afb2539c77a16d99463925933eac3c44d'
mf=W/'src/trader_safebox/data/MANIFEST.toml';before=mf.read_bytes();assert sha(mf)=='ed22e6007ce1f15c2e925fad55b9facae0940c5fbfcb0c803d1161542fb79cdd'
target='tests/safebox/attestd/test_current_status_native_execution.py'
old='46118de4b01d4872ff8b44530da370bf9571c15bcc8bd7776723ebcb981330ee'
new='057c31d91888c732f27f4128c6bebb86f538cc584dde1fdbb338bd1366c2a7d6'
assert sha(W/target)==new
needle=f'path = "{target}"\nkind = "FILE"\nsha256 = "{old}"'.encode()
assert before.count(needle)==1
now=datetime.now(UTC).isoformat()
d={'at':now,'original_claim_sha256':sha(claim),'owner':'RootCodex01a1d35d-6f16 / transport / win-naji','path':'src/trader_safebox/data/MANIFEST.toml','before_sha256':sha(mf),'allowed_row_path':target,'old_FILE_sha256':old,'new_FILE_sha256':new,'allowed_delta':'ONE existing FILE row sha256 operand only; preserve all322 rows/order/keys and all LOCKS/PIN/INVARIANT rows byte-for-byte. No source/data/schema/permission/limits change.','scope':'Source2 tests + one manifest metadata companion; consumed30 unchanged, other27 held. Original source29 includes MF; additional existing SBox test accounts for30.','beforeedit_sequence':'Root main pointer published -> source owner records/pushes own HF-only amendment while preserving unstaged test2 -> verify that claim commit before the single MF edit -> source2+MF+AGENTS+latestHF/proof/static/freeze commit. Source author owns only own tree/index.','phase6':'OPEN; no runtime/native/gate/merge/release credit'}
p=E/'MANIFEST_COMPANION_AMENDMENT.json';assert not p.exists();p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8',newline='\n');pin=sha(p)
def run(*a):return subprocess.run(a,cwd=R,capture_output=True,encoding='utf-8',check=True).stdout.strip()
assert not run('git','diff','--cached','--name-only')
head=run('git','rev-parse','HEAD');hf=R/'docs/HANDOFF.md';raw=hf.read_bytes();nl='\r\n' if b'\r\n' in raw else '\n';lines=raw.decode('utf-8').splitlines(keepends=True)
def replace(pred,text):
 found=[i for i,s in enumerate(lines) if pred(s)];assert len(found)==1,found;lines[found[0]]=text+nl
replace(lambda s:s.startswith('ANSWER ') and 'VERSIONDURABLE29 ' in s,f'ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 CURRENT OLD11 REPAIR SOURCE2 AUTHORED/FROZEN_UNCOMMITTED awaiting measured MF companion. Beforeedit originalclaimb871/Rootreleasea96d/test Coreb91bbd48 +SBox057c31d9/static2PASS55ae4a/defaultCODEXproofd6ddd208 retained, initialRuffREDcb7c preserved. All11 actual OLD81 RED254PASS11FAIL/CLEAN7972 grouped76731; no runtime cure. Author correctly stopped before stale existing FILE manifest digest46118 could be published after test057c. Root BEFOREEDIT one-row MF amendment {pin} atV/actual-old11-test-repair-claim-v1/MANIFEST_COMPANION_AMENDMENT.json permits ONLY its FILE sha46118->057c; all322rows/order/LOCKS/PIN/INVARIANT remainfixed. Consumed30 unchanged, source2+MFmetadata1/other27 held. NEXT author HF-only amendment commit/push first, exact MF operand edit with complete inverse, then source2+MF+AGENTS+currentHF/sourceproof/static/checkpoint ordinarycommit/push and clean custody return. Original new154 separate receipts and old254 positives retained; defaultCODEX fixture invariance/no fake registry/historyadoption/no Root/UID/limits waiver required. Native8/cohort/default/required whole gates/phase review/verified main merge/release/deploy/full6 OPEN; real accounts BLOCKED until P7P8 acceptance STEP, P5 app/IMAGE/router window untouched.')
replace(lambda s:s.startswith('| P6 productive VERSION observation and durable admission |'),'| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport source2 + exact MF metadata companion / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | Actual OLD81 RED254P11F7972 retained. Source2 authored/staticPASS55ae/defaultproofd6dd; stopped before stale FILE digest. Exact322-row single-digest amendment beforeedit, source2+MF+AGENTS/currentHF commit next; all product/limits and other27 fixed. Runtime11/affected/native8/default/whole gates/merge/full6 OPEN. |')
replace(lambda s:s.startswith('- المرحلة٦ مفتوحة. اكتمل إصلاح حارس ترتيب التحقق'),'- المرحلة٦ مفتوحة. اكتمل إصلاح حارس التحقق وفحصه السابق، ويجري تشغيل الحالات المحددة. إصلاح تجهيزات التوافق اجتاز الفحص الثابت؛ أُجيز تحديث بصمة ملفه في سجل الحزمة قبل نشره، مع ثبات بقية السجل وشروط المنتج. مسارPAPER الكامل وبقية القبول الأصلي باقٍ.')
assert run('git','rev-parse','HEAD')==head and hf.read_bytes()==raw
hf.write_bytes(''.join(lines).encode('utf-8'));run('git','diff','--check','--','docs/HANDOFF.md');run('git','add','--','docs/HANDOFF.md');assert run('git','diff','--cached','--name-only')=='docs/HANDOFF.md'
run('git','commit','-m','docs: claim exact VERSION test manifest digest companion');run('git','push','origin','main');published=run('git','rev-parse','HEAD');assert run('git','ls-remote','origin','refs/heads/main').split()[0]==published
(E/'MANIFEST_AMENDMENT_MAIN.json').write_text(json.dumps({'amendment_sha256':pin,'main_beforeedit':published,'remote_verified':True},indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({'amendment_sha256':pin,'main_beforeedit':published}))
