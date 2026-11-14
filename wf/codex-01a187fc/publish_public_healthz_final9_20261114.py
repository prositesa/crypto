from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1'
O=E/'checkpoint-001-final-source9'
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(args):
    return subprocess.run(args,cwd=W,capture_output=True,check=True).stdout
def git(*args): return run(['git',*args]).decode('utf-8').strip()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('rev-parse','HEAD')=='91a33ce57dbfcfa2b279e5d89b424a359f628b29'
assert not (O/'GIT_IDENTITY.json').exists()
cp_path=O/'CHECKPOINT.json'
cp=json.loads(cp_path.read_text(encoding='utf-8'))
assert sha(cp_path.read_bytes())=='9b1cdd5b07690ca868ce1fb641467b406ba3b1b252391f3fffa41111d4d4f401'
paths=list(cp['source9'])
assert all(sha((W/p).read_bytes())==digest for p,digest in cp['source9'].items())
expected_changed=set(paths)-{'src/trader_dash/app.py','src/trader_dash/core.py'}
expected_staged=expected_changed-{'tests/unit/dash/test_http_healthz.py'}
expected_staged|={'AGENTS.md','docs/HANDOFF.md'}
assert set(git('diff','--cached','--name-only').splitlines())==expected_staged
assert set(git('diff','--name-only').splitlines())<=expected_changed
assert git('ls-files','--others','--exclude-standard')=='tests/unit/dash/test_http_healthz.py'
static=json.loads(Path(cp['static_path']).read_text(encoding='utf-8'))
assert all(r['exit']==0 for r in static['checks'].values())
assert static['sources']==cp['source9']
assert sha(Path(cp['static_path']).read_bytes())==cp['static_sha256']
assert sha((W/'AGENTS.md').read_bytes())==cp['AGENTS_companion']['after']
hf=W/'docs/HANDOFF.md'
before=hf.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=[i for i,line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ9 ' in line]
row=[i for i,line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx)==len(row)==1
lines[idx[0]]=(f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ9 FROZEN_SOURCE9_STATIC_PASS_RUNTIME_UNRUN_ROOT_REVIEW_PENDING; '
 'SBox source9 completeSOURCEONLY underclaim210960/amendd057+972, beforeeditinputcompanion91a/33b; ownDraft198. '
 'Final public-healthz-author-v1/checkpoint-001-final-source9/CHECKPOINT.json SHA9b1cdd5b; exact9Ruff/format/strictMypy PASS24265f3a; preservation494d9cf8/wholebyteinverse/oldwireprefix/read-disablebusiness/safector/factory3/oldmutantpayload-oracles held. '
 'Produceroriginalnativeadapterstorage/validator-serializer/inheritedconstructor-getter-metaclass/sourcecode paths guarded beforedispatch; nativeJSONhealth|error family BEFOREshareduniondecoder, no marketvalidator dispatch/newprotocol. Securitycontext retainsdeclaringdefinition/check BEFOREpostawaitcall. '
 'Sibling frozen46b978/3f55 old18testdefs/payloads unchanged, plusonecorrelatedvalidmarketfamily donor0/restoration appended; NEW47HTTP+13architecture=21fn60literalcases ASTprepared/reservedrequestabsent/ALLUNRUN, FIRSThealthyGET-HEAD2 prepared. '
 'Affectedoldarch5fn35 +reads-disable26fn72 +app14fn25 are preparedSOURCEINPUTscopes, notpasses orblanketreplay; actualRootpregate/importgraph decidesrelease. '
 'Originalscanner705255ce measured13raw on38fa, sameApp/Corebytes/fixedPOST andwire-securitydelta SOURCEONLYqualifier494d; Rootfinalreviewpending, no newscanner/runtime/nativecredit. '
 'Initialstatics/mechanicalrefusals preserved; WIP8publish staged-setguard stoppedbeforecommit/push becauseunchangedapp/corealreadycommittedc45f, indexretained thenexactfinalownedpathsqualified/noreset. '
 'AGENTSfiniteadapter/resumeddispatchlesson sameSourcecommit; MF321/noMFedit; no genuine1001/1002/1003cohort/TLS/provisioncredit. OldfullREDs/sourceboundpasses remainunchanged. '
 'NEXT Rootintegratedreview ALL9/tests thencurrentoriginalPG/firsthealthy2 onlyonexplicitrelease; source/GitHF custodyreturnedafterpushverifiedidentity. '
 'No productimports/pytest/Docker/native/router/main/sharedmemory byauthor. PublichealthznotReady; fullpairedhealthRootfacts/default/TLS/cohort/otherconsumers/wholegates/mutations/merge/release/deploy/full6OPEN; realaccountsBLOCKEDP7P8. Sync57150LOCKHELD1/nooverride/mirrorcredit.\n')
lines[row[0]]=('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox finalsource9 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'FrozenCP9b1c/static9PASS2426/proof494d; NEW47HTTP+13arch=60literalcases ALLUNRUN. Rootoriginalscanner13raw7052/sourcequalifier, finalIRpending. Oldbusiness/schema/payloads held exceptclaimedfinite3input; no native/full6 acceptance. Source9HOLD; Rootnextreview/PG/firsthealthy2 explicitrelease. |\n')
text=''.join(lines)
old='اجتازت ملفات فحص الصحة الثمانية الفحص الثابت وإثبات حفظ المصدر القديم؛ أكد الفاحص الأصلي أن الزيادة اتصال صحة واحد فقط. أُصلحت ملاحظات حفظ أصل المحلل واستئناف الحارس، وتُجمع الاختبارات الجديدة قبل التشغيل الذي لم يبدأ.'
new='حُفظ مصدر فحص الصحة العام كاملًا في تسعة ملفات مع ستين حالة جديدة وضوابط رفض؛ الفحوص الثابتة وإثبات حفظ القديم ناجحة. أكد الفاحص الأصلي أن الزيادة اتصال صحة واحد فقط، والمراجعة النهائية ثم فحص التشغيل باقِيان؛ لم يبدأ التشغيل.'
assert text.count(old)==1
text=text.replace(old,new)
assert hf.read_bytes()==before
hf.write_text(text,encoding='utf-8',newline='')
git('add','--',*paths,'AGENTS.md','docs/HANDOFF.md')
assert set(git('diff','--cached','--name-only').splitlines())==expected_changed|{'AGENTS.md','docs/HANDOFF.md'}
assert set(git('diff','--cached','--name-only',cp['base']).splitlines())==set(paths)|{'AGENTS.md','docs/HANDOFF.md'}
git('commit','-m','feat(portal): expose original public Core healthz with closed source guards')
head=git('rev-parse','HEAD')
for p,expected in cp['source9'].items():
    assert sha(run(['git','show',head+':'+p]))==expected
    assert sha((W/p).read_bytes())==expected
git('push','origin','HEAD:refs/heads/codex/p6-public-core-healthz')
assert git('ls-remote','origin','refs/heads/codex/p6-public-core-healthz').split()[0]==head
assert git('status','--porcelain')==''
body=('Public GET/HEAD `/healthz` performs one fresh original HealthRequest over the selected protected Core socket and returns an empty 200 only for current RUNNING; other lifecycle or unavailable states return an empty 503. Original Host/method/no-store policy, native owner/lifetime/cleanup checks, and existing private read/disable behavior remain in place.\n\n'
      'Declaring-source checks cover consumed wire adapters, constructor/getter paths and resumed security dispatch. Added 47 HTTP and 13 architecture cases; existing business payloads and wire schemas are preserved.\n\n'
      'Validation: exact nine-file Ruff, format and strict Mypy passed; source preservation and literal selector checks passed. Original scanner measured only one additional owned health connection. All 60 new runtime cases remain unrun; integrated review, authoritative gates, native role/provisioning/TLS and phase acceptance remain open.\n')
body_path=E/'PR198_FINAL_BODY.md'
assert not body_path.exists()
body_path.write_bytes(body.encode('utf-8'))
gh='C:/Program Files/GitHub CLI/gh.exe'
run([gh,'pr','edit','198','--repo','prositesa/crypto','--body-file',str(body_path)])
pr=json.loads(run([gh,'pr','view','198','--repo','prositesa/crypto','--json','headRefName,headRefOid,baseRefName,isDraft,url,state,body']))
assert pr['headRefOid']==head and pr['headRefName']=='codex/p6-public-core-healthz' and pr['baseRefName']=='main'
assert pr['isDraft'] is True and pr['state']=='OPEN'
assert pr['body'].replace('\r\n','\n')==body
identity={'head':head,'tree':git('rev-parse','HEAD^{tree}'),'tracked_count':len(git('ls-tree','-r','--name-only','HEAD').splitlines()),
          'source9':cp['source9'],'checkpoint_sha256':sha(cp_path.read_bytes()),'static_sha256':cp['static_sha256'],
          'source9_raw_equals_git_blobs_and_worktree':True,'clean':True,'push_remote_verified':True,'pr':pr['url'],'draft':True,
          'PR_body_utf8_LF_exact':True,'source_Git_index_HF_custody':'RETURNED_TO_ROOT_ALL_SOURCE_HOLD','runtime':'UNRUN','phase6':'OPEN'}
assert identity['tracked_count']==2544
(O/'GIT_IDENTITY.json').write_text(json.dumps(identity,indent=2)+'\n',encoding='utf-8')
print(json.dumps(identity,indent=2))
