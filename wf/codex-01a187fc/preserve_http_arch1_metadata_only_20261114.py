from pathlib import Path
import datetime, hashlib, json, subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-portal-arabic-assets'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
A=B/'portal-http-runtime-next-v1/arabic-http-actual16-architecture1-author-v1'
E=A/'preserve-source-only-v1'; E.mkdir(exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(w,*args,input=None):
 p=subprocess.run(['git','-C',str(w),*args],input=input,capture_output=True,check=True)
 return p.stdout.decode('utf-8').strip()
def save(name,obj):
 b=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8');(E/name).write_bytes(b);return sha(b)
assert sha((A/'SOURCE_PROOF_FINAL.json').read_bytes())=='a7bd494ae1afc7b16c04f8095dc671e5f321607f5b97832a5ad47e5bed470506'
proof=json.loads((A/'SOURCE_PROOF_FINAL.json').read_text(encoding='utf-8'))
assert sha((W/'tests/architecture/test_tripwires.py').read_bytes())==proof['source_ARCH_after_sha256']
claim=json.loads((B/'portal-http-runtime-next-v1/arabic-http-actual16-architecture1-claim-v1/CLAIM.json').read_text(encoding='utf-8'))
for n,h in claim['effective6'].items(): assert sha((R/n).read_bytes())==h,n
stamp=datetime.datetime.now(datetime.UTC).isoformat()
asset=(f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT ARCH1 SOURCE_ONLY_STATIC_PASS_REVIEW_OPEN_RUNTIME35_UNRUN. '
'Root author exact ARCH1+samefix docs2 after claim015d738b; source ARCH e7014d73cf1d4fb00a6164bf574ebec877e99b20fa7c87661273aa2ed453567c. '
'SOURCE_PROOF_FINAL a7bd494ae1afc7b16c04f8095dc671e5f321607f5b97832a5ad47e5bed470506 at H/arabic-http-actual16-architecture1-author-v1: byte and whole AST inverse exact; six old declarations changed, two finite helpers and two new controls; generic plain selector, all product4, unit04bb and original rules/grants held. '
'Static003 a9655e0622864976ae33a1c1478c7f10a1f8f396982dc1e7cd78a3c3bc351ad6 Ruff/format/strict-mypy PASS; prior literal/count/static refusals preserved. '
'Independent nonauthor p6_disable_role_review RUNNING; source review OPEN, no self acceptance. SELECTORS8FN35 c1792e54bd8075050fb55cdff55adb6f962394ac34eb4be01fa6b18f2f1a2dcf: 27 changed old contexts plus 8 new causal controls, all UNRUN. '
'Actual108 remains historical RED92PASS16FAIL/CLEAN7b78; first1PASS6e0e retained, no untouched81/first1 replay or whole109 GREEN. '
'CRITICAL required public bootstrap.example aliases protected Git OID007735 across frozen heads; named metadata receipt89a1da25c682d2237116b1d4e01092f36da612c37931e3702a33860dfa414367. No further alias read/stat/hash/copy/archive/fullRAW/currentPG/pack/runtime until sourceowner distinct safe public input remedy; old actual receipts retained with snapshot acceptance limitation. '
'NEXT independent exact delta review; sourceowner safe public template lease; then qualify current source and failed/changed35 only. Default/native/TLS/cohort/whole gates/batch/main/release/full6 OPEN.')
phase=(f'ANSWER {stamp} TO ROOT / CODEX-P5: PHASE6 FULL CLOSURE CURRENT OPEN. '
'Protected PAPER startup-oneorder-save-restart-recovery unproved under P5 owner. HTTP199 actual108 historical92PASS16FAIL/CLEAN7b78 and first1PASS6e0e retained; Root ARCH1 repair staticPASS a965, complete source inverse a7bd, independent review active, runtime35 UNRUN. '
'SSE200 actual134PASS/CLEANac1f and Meta202 actualfailed2PASS/CLEANe92c retained; previous REDs preserved, no synthetic whole-scope GREEN. '
'CRITICAL required public bootstrap.example has protectedOID007735 alias across fixed historical/current heads (named metadata89a1); historical full-snapshot acceptance UNQUALIFIED. STOP future fullRAW/pack/currentPG/runtime against these heads pending independently reauthored safe public template under exact sourceowner lease, without reading old alias bytes. Targeted allowed Python/config static work continues. '
'Native201 source3+docs2 source-only final freeze with required-public-input debt/HOLD; old155 actualPASS b612 retained as historical outcome, no actual build/download/Root/native/SSH grant. Fixed immutable metadata/OID custody, Root-owned preexisting /scratch base or HOLD, original180s, private Root verification/copies and exact leaf bounds remain obligations. '
'Core export READONLY/cache proposal claimed cc5f5e49 (main3040cef3), concrete runtime/wire/service draft progressing; no physical Core5/test6 or consumer3 lease/development join. Root-only release.schemas proposed ABI, actual two database facts only, no schema fabrication/financial write. '
'Full B12-L12/pairedSTREAM/fullpayload/IMAGE-SI9/default/cohort/TLS/whole x86-native gates/mutations/integrated phase review/verified main merges/release-deploy/HANDOFF-memory OPEN. Real account operations deferred to P7/P8 acceptance STEP. Original sync73287 LOCK1d2e2, watcher live/no override, cache-memory mirror UNCONFIRMED. Nothing required from user; no Root runtime job active.')
results=[]
for w,branch,names in [(W,'codex/p6-portal-arabic-assets',['AGENTS.md','docs/spec/mistakes-ledger.md','tests/architecture/test_tripwires.py','docs/HANDOFF.md']),(R,'main',['docs/HANDOFF.md'])]:
 old=git(w,'rev-parse','HEAD'); assert git(w,'symbolic-ref','--short','HEAD')==branch
 assert not git(w,'diff-index','--cached','--name-only',old,'--'),'preexisting staged changes'
 remote=git(w,'ls-remote','origin','refs/heads/'+branch).split()[0];assert remote==old,(branch,old,remote)
 hp=w/'docs/HANDOFF.md';raw=hp.read_bytes();lines=raw.decode('utf-8').splitlines()
 for marker,new in [('PORTALARABIC_ASSETS CURRENT',asset),('PHASE6 FULL CLOSURE CURRENT',phase)]:
  ids=[i for i,l in enumerate(lines) if l.startswith('ANSWER ') and marker in l];assert len(ids)==1,(branch,marker);lines[ids[0]]=new
 for marker,new in [('| P6 early local Arabic portal assets ','| P6 early local Arabic portal assets | RootP6Codex01a1d35d-6f16 acting ARCH1+docs2 / win-naji; [Draft199](https://github.com/prositesa/crypto/pull/199) | Source-only ARCH1 staticPASS a965/inverses a7bd; independent review active; runtime35 UNRUN. Historical108 RED92P16F7b78/first1PASS6e0e retained. Required-public-template protectedOID alias89a1 blocks fullRAW/currentPG/runtime; safe sourceowner remedy next. Product/rules/grants held; whole6 OPEN. |'),('| Phase 6 full closure ','| Phase 6 full closure (then 7, then 8) | RootCodex01a1d35d-6f16 / win-naji; P5 separate01a1d35d-362d | OPEN. Protected PAPER fullpath unproved. HTTP ARCH1 static/inverse PASS, review active,35UNRUN. SSE134P/Meta2P/Native155P historical actual outcomes held; protected public alias89a1 prevents full-snapshot acceptance and future pack/gates until safe template remedy. Native3 source-only HOLD; Core export cache proposal only. B12-L12/default/native/cohort/TLS/whole gates/batch/merges/release-deploy/shared-memory OPEN. |')]:
  ids=[i for i,l in enumerate(lines) if l.startswith(marker)];assert len(ids)==1;lines[ids[0]]=new
 ids=[i for i,l in enumerate(lines) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1
 lines[ids[0]]='- المرحلة٦ مفتوحة. صُححت أسباب إخفاقات المعمارية الـ١٦ داخل اختبارات الواجهة، واجتازت الفحوص الثابتة وإثبات حصر التغيير؛ المراجعة المستقلة جارية و٣٥ حالة متأثرة وجديدة لم تُشغّل. تعارض هوية القالب العام مع ملف محمي يمنع تجهيز نسخة الفحص حتى يصححه صاحب المصدر دون قراءة الملف المحمي. النتائج السابقة محفوظة بحدود قبولها؛ مسارPAPER الكامل والقبول النهائي باقيان، ولا إجراء مطلوب من المستخدم.'
 new=('\n'.join(lines)+'\n').encode('utf-8');assert hp.read_bytes()==raw
 (E/(branch.replace('/','_')+'_BEFORE_HANDOFF.md')).write_bytes(raw);hp.write_bytes(new)
 staged=[]
 for n in names:
  b=(w/n).read_bytes();oid=git(w,'hash-object','-w','--stdin',input=b)
  row=git(w,'ls-files','--stage','--',n).split();assert len(row)==4 and row[2]=='0',n
  staged.append((n,row[0],oid,sha(b)))
 index_input=''.join(f'{mode} {oid}\t{n}\n' for n,mode,oid,h in staged).encode('utf-8')
 git(w,'update-index','--index-info',input=index_input)
 changed=set(git(w,'diff-index','--cached','--name-only',old,'--').splitlines());assert changed==set(names),(branch,changed)
 git(w,'diff','--cached','--check','--',*names)
 tree=git(w,'write-tree')
 message='Preserve finite HTTP architecture repair and explicit public-input HOLD' if w==W else 'Update phase six source repair evidence and public-input blocker'
 head=git(w,'commit-tree',tree,'-p',old,input=(message+'\n').encode('utf-8'))
 git(w,'update-ref','refs/heads/'+branch,head,old)
 item={'branch':branch,'parent':old,'commit':head,'tree':tree,'files':[{'name':n,'mode':m,'oid':o,'sha256':h} for n,m,o,h in staged],'method':'normal linear parent commit; exact allowed blob hash + index-info; no refresh/status/archive/protected content','runtime':'UNRUN_REQUIRED_PUBLIC_INPUT_HOLD','review':'OPEN'}
 save(branch.replace('/','_')+'_LOCAL_COMMIT.json',item)
 git(w,'push','origin','HEAD:refs/heads/'+branch)
 assert git(w,'ls-remote','origin','refs/heads/'+branch).split()[0]==head
 item['remote_verified']=True;results.append(item);print(branch,head,flush=True)
print('RESULT_SHA',save('RESULT.json',{'at':stamp,'status':'SOURCE_ONLY_REPAIR_AND_HF_COMMITTED_PUSH_VERIFIED_NOT_READY','source_proof_sha256':sha((A/'SOURCE_PROOF_FINAL.json').read_bytes()),'protected_input_metadata_sha256':'89a1da25c682d2237116b1d4e01092f36da612c37931e3702a33860dfa414367','commits':results}),flush=True)
