from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1/callback-origin-repair-v1'
assert not E.exists()
def git(*args): return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
sha=lambda b:hashlib.sha256(b).hexdigest()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('status','--porcelain')==''
assert git('rev-parse','HEAD')=='45f38151829b4a396786ed35335e3d9bf422bf7c'
claim_path=H/'healthz-owned-callback-origin-claim-v1/CLAIM.json'
assert sha(claim_path.read_bytes())=='b9fc24911b6502756a5d2b15cc61e9509d4e017eda9411a8c20c9cea4592e1ff'
claim=json.loads(claim_path.read_text(encoding='utf-8'))
paths=[claim['added_path'],*claim['existing_paths_affected'],'AGENTS.md']
raw={p:(W/p).read_bytes() for p in paths}
assert sha(raw[claim['added_path']])==claim['added_path_before_sha256']
assert all(sha(raw[p])==v for p,v in claim['existing_paths_affected'].items())
E.mkdir()
for p,b in raw.items():
    dest=E/'before'/p; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(b)
hf=W/'docs/HANDOFF.md'; before=hf.read_bytes(); lines=before.decode('utf-8').splitlines(keepends=True)
idx=[i for i,line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ9 ' in line]
row=[i for i,line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx)==len(row)==1
lines[idx[0]]=(f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ10 OWNED_CALLBACK_ORIGIN_BEFOREEDIT; '
 'SBox sameHealthW/Draft198 source10+GitHF underRootclaimb9fc2491/main366cd026 publishedbeforeedit. Source45f/2544/static2426 and RootcurrentoriginalPG72GREEN retainedoriginalSOURCEONLY; runtimeUNRUN. '
 'MeasuredHEALTH04: top canonicalfunction/global object retention doesnotprove in-place helperCodeType/closure (_plain/_unique_keys); nativehealthdecoder consumes inheritedinstancecheck/constructor/getter paths too. '
 'AddedONLYcanonical_json.py beforef4e5109d definingappend EOF finiteprojecthealthcallbacks original code/globals/closure check/accessor/passivedeclarations; FULLoldprefix/publicalgorithms/JSON-moneygrammar/limits fixed. '
 'Existingwire/newhealthtest/AGENTS only supportpaths; alloriginal60 bodies/payloads/oracles held apartnecessaryimportmetadata. ActualModelMetaclass nativeinstancecheck shadow vsABCMetaMapping Pythonpath beingqualifiedfromdeclaredlocalpinnedsource; no inventedCodeType/cell/nativeproof. '
 'FirstownHFclaim commit/push precedes canonicaladdedpathedit. NEXT implementfiniteproducer/consumer/sourcepath guards+healthy-first donor0/restoration controls; exactstatic/inverse/frozenCP/sourcecommit thenHOLDreturn. '
 'No arbitrarypackagecrawler/serializer/framework/newroute/ABI/role/permission, no reopeningPhase1-4. Rootintegratedfinal10review/gates separate; no imports/pytest/Docker/native/currentPG/router/main/sharedmemory byauthor. Full6/default/TLS/cohort/pairedhealth/deployOPEN; realaccountsBLOCKEDP7P8.\n')
lines[row[0]]=('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox source10 finitecallbackrepair / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'BEFOREADDEDPATHEDIT Rootb9fc/main366 +ownHFclaim; source45/static9/PG72 originalheld, runtimeUNRUN. Appendfinitecanonicaldeclaringhelperorigins +wireactualPythoncode/closurepath +controls, old60fixed. NEXT source10static/proof/CP/push, RootfinalIR/gates separately; full6OPEN. |\n')
text=''.join(lines)
old='حُفظ مصدر فحص الصحة العام كاملًا في تسعة ملفات مع ستين حالة جديدة وضوابط رفض؛ الفحوص الثابتة وإثبات حفظ القديم ناجحة. أكد الفاحص الأصلي أن الزيادة اتصال صحة واحد فقط، والمراجعة النهائية ثم فحص التشغيل باقِيان؛ لم يبدأ التشغيل.'
new='مصدر فحص الصحة العام محفوظ، ونجح فحصه السابق للتشغيل على نسخته الأصلية. كشفت المراجعة بقاء دوال داخلية يمكن تبديل كودها مع ثبات أسمائها؛ أُسند تثبيت أصلها وضوابط رفضها دون تغيير رسائل الصحة أو الاختبارات الستين الحالية. التشغيل لم يبدأ.'
assert text.count(old)==1
text=text.replace(old,new)
assert hf.read_bytes()==before
hf.write_text(text,encoding='utf-8',newline='')
(E/'CLAIM_COMPANION_BEFORE_EDIT.json').write_text(json.dumps({'rootclaim_sha256':sha(claim_path.read_bytes()),'before_head':git('rev-parse','HEAD'),'before_pins':{p:sha(b) for p,b in raw.items()},'no_source_edits_yet':True,'allowed':'canonical append +wire/test/AGENTS finiteclosure only'},indent=2)+'\n',encoding='utf-8')
git('add','--','docs/HANDOFF.md'); assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
git('commit','-m','docs: claim finite health callback origins before producer edit')
git('push','origin','HEAD:refs/heads/codex/p6-public-core-healthz')
head=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/codex/p6-public-core-healthz').split()[0]==head
assert all((W/p).read_bytes()==b for p,b in raw.items())
result={'head':head,'tree':git('rev-parse','HEAD^{tree}'),'claim_sha256':sha((E/'CLAIM_COMPANION_BEFORE_EDIT.json').read_bytes()),'source10_not_started_claim_pushed_before_added_path_edit':True,'clean':git('status','--porcelain')==''}
(E/'CLAIM_PUBLISHED.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8'); print(json.dumps(result,indent=2))
