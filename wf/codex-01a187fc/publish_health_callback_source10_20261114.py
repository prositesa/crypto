from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1/callback-origin-repair-v1'; O=E/'checkpoint-001-final-source10'
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(args):return subprocess.run(args,cwd=W,capture_output=True,check=True).stdout
def git(*args):return run(['git',*args]).decode('utf-8').strip()
assert not (O/'GIT_IDENTITY.json').exists()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('rev-parse','HEAD')=='dc995444d910d0b8896001d6a30fe46713151aca'
assert git('diff','--cached','--name-only')==''
allowed={'src/trader_domain/canonical_json.py','src/trader_domain/health_wire.py','tests/unit/dash/test_http_healthz.py','AGENTS.md'}
assert set(git('diff','--name-only').splitlines())==allowed
assert git('ls-files','--others','--exclude-standard')==''
cp_path=O/'CHECKPOINT.json'; assert sha(cp_path.read_bytes())=='c43acb1b3e2a5a38ce6d1e5ff4b22915652191dcf877cdf46e04345062f2a370'
cp=json.loads(cp_path.read_text(encoding='utf-8'))
assert all(sha((W/p).read_bytes())==v for p,v in cp['source10'].items())
static=json.loads(Path(cp['static_path']).read_text(encoding='utf-8'))
assert all(v['exit']==0 for v in static['checks'].values())
assert static['sources']==cp['source10'] and sha(Path(cp['static_path']).read_bytes())==cp['static_sha256']
hf=W/'docs/HANDOFF.md'; before=hf.read_bytes(); lines=before.decode('utf-8').splitlines(keepends=True)
idx=[i for i,line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ10 ' in line]
row=[i for i,line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx)==len(row)==1
lines[idx[0]]=(f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ10 CALLBACK_ORIGIN_SOURCE_FROZEN_STATIC_PASS_RUNTIME_UNRUN; '
 'SBox SAME198 finiteHEALTH04 repair underRootb9fc/main366 andexact2exportimportexception278d/main8814; ownclaims d1f759+dc995 pushedbeforecanonical/importedits. '
 'Frozen public-healthz-author-v1/callback-origin-repair-v1/checkpoint-001-final-source10/CHECKPOINT.json SHAc43acb1b; FULL10Ruff/format/strictMypy PASS2f92cdf3; actualsource/compile inheritedtrace, all3wholebyteinverses, canonicalfulloldprefix/algorithms/grammar/limits held. '
 'Wireprefix qualifiedONLYoneImportFrom twoactualproducerexports HEALTH_CANONICAL_ORIGINALS/health_canonical_check, oldnames/order/aliases/level held; oldschemas/codecs/healthstate semantics unchanged. Other7originalsource9 rawheld; MF321/86e3 canonical-wireNOTLISTED/noMFedit. '
 'Truecanonicalproducer retains finite10projectcallbacks plusactualMappingABCinstancecheck code/globals/closure anderrorconstructororigin; consumer authenticates definingbundle beforeoriginalcodec/afterawait. ActualModelMeta instancechecknativealias correctedfrominstalled2.13.5 source, no inventedPythoncelltest; BaseModelgetattractual__class__cell andModelMeta getter/constructor paths checked. '
 'Original60bodies/payload/oracles fixed exceptnecessarytestimports; append3fn7healthy-first donor0/restoration controls. All67=24fnASTprepared/reservedrequestabsent/UNRUN; NEW7plain1d77d1c3/ALL67ad4df1fc/FIRSTGETHEAD2unchanged7cc5f972. SharedABCfault confines synchronousguard andrestoresbeforeunrelatedASGI; no all-library guarantee. '
 'Initialnewteststatic8fc46849 refusal preserved (statementlimit+Mappingexport); helperextraction/import-onlyfix no waiver. AGENTSlesson sameSourcecommit. Source45/2544/static9/currentoriginalPG72GREEN retainedoriginalonly, notretaggedafterfix; no health runtime started. '
 'NEXT Rootfinalintegrated10review includingalltests thennewcurrentPG/firsthealthy2 byexplicitrelease. Afterpushverifiedidentity source/Git/index/HF/PR custodyreturnsRoot, allsourceHOLD. '
 'No product/helperimports/pytest/Docker/runtime/native/currentPG/router/main/sharedmemory byauthor; no packagecrawler/newserializer/framework/route/ABI/role/permission/Phase1-4reopen. Full6/pairedhealthRootfacts/default/TLS/cohort/wholegates/release/deployOPEN; realaccountsBLOCKEDP7P8.\n')
lines[row[0]]=('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox finalsource10 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'Source10callbackrepair frozenCPc43a/static10PASS2f92; canonicalprefix+onewireimportinverse/old60ASTheld. NEW7+old60=67cases ALLUNRUN, actualnativeModelMeta/MappingABCpathcorrected. Source45PG72 originalonly. Source/GitHFHOLDreturnRoot; NEXT finalIR/newPG/firsthealthy explicitrelease, full6OPEN. |\n')
text=''.join(lines)
old='مصدر فحص الصحة العام محفوظ، ونجح فحصه السابق للتشغيل على نسخته الأصلية. كشفت المراجعة بقاء دوال داخلية يمكن تبديل كودها مع ثبات أسمائها؛ أُسند تثبيت أصلها وضوابط رفضها مع استيراد اسمي تحقق من منتجها الأصلي فقط، دون تغيير رسائل الصحة أو الاختبارات الستين الحالية. التشغيل لم يبدأ.'
new='حُفظ إصلاح أصل الدوال الداخلية لفحص الصحة واجتاز الفحص الثابت لعشرة ملفات. الاختبارات الستون السابقة محفوظة وأضيفت سبعة ضوابط رفض واستعادة؛ جميعها تنتظر التشغيل، وفحص النسخة السابقة لا يقبل المصدر المعدل. المراجعة النهائية والفحص الأصلي هما التاليان.'
assert text.count(old)==1; text=text.replace(old,new)
assert hf.read_bytes()==before; hf.write_text(text,encoding='utf-8',newline='')
git('add','--',*sorted(allowed),'docs/HANDOFF.md')
assert set(git('diff','--cached','--name-only').splitlines())==allowed|{'docs/HANDOFF.md'}
assert set(git('diff','--cached','--name-only',cp['before_source45']).splitlines())==allowed|{'docs/HANDOFF.md'}
git('commit','-m','fix(portal): authenticate defining health callbacks before dispatch')
head=git('rev-parse','HEAD')
for p,digest in cp['source10'].items():
    assert sha(run(['git','show',head+':'+p]))==digest and sha((W/p).read_bytes())==digest
git('push','origin','HEAD:refs/heads/codex/p6-public-core-healthz')
assert git('ls-remote','origin','refs/heads/codex/p6-public-core-healthz').split()[0]==head
assert git('status','--porcelain')==''
body=('Public GET/HEAD `/healthz` uses one fresh original HealthRequest over the selected protected Core socket. It returns an empty 200 only for RUNNING and empty 503 for other lifecycle or unavailable states, preserving original Host/method/no-store policy and native lifetime/cleanup checks.\n\n'
      'Finite defining-source checks cover wire adapters, owned JSON callbacks, actual constructor/getter code and closures, and resumed security dispatch. Original JSON algorithms, wire schemas and private read/disable behavior remain unchanged. The native ModelMetaclass descriptor and actual Mapping/ABC Python path are qualified separately.\n\n'
      'Validation: exact ten-file Ruff, format and strict Mypy passed; source inverses and selector checks passed. Original 60 test bodies are preserved and seven callback controls added (54 HTTP +13 architecture, all 67 runtime cases unrun). Earlier scanner/current-pregate results remain tied to their original source; final integrated review, new authoritative qualification, native roles/TLS/provisioning and phase acceptance remain open.\n')
body_path=E/'PR198_CALLBACK_FINAL_BODY.md'; assert not body_path.exists(); body_path.write_bytes(body.encode('utf-8'))
gh='C:/Program Files/GitHub CLI/gh.exe'
run([gh,'pr','edit','198','--repo','prositesa/crypto','--body-file',str(body_path)])
pr=json.loads(run([gh,'pr','view','198','--repo','prositesa/crypto','--json','headRefName,headRefOid,baseRefName,isDraft,state,url,body']))
assert pr['headRefOid']==head and pr['headRefName']=='codex/p6-public-core-healthz' and pr['baseRefName']=='main'
assert pr['isDraft'] is True and pr['state']=='OPEN' and pr['body'].replace('\r\n','\n')==body
identity={'head':head,'tree':git('rev-parse','HEAD^{tree}'),'tracked_count':len(git('ls-tree','-r','--name-only','HEAD').splitlines()),'source10':cp['source10'],'source10raw_equals_Git_and_worktree':True,'checkpoint_sha256':sha(cp_path.read_bytes()),'static_sha256':cp['static_sha256'],'clean':True,'push_remote_verified':True,'PR198_draft_body_utf8_LF_exact':True,'source_Git_index_HF_PR_custody':'RETURNED_TO_ROOT_ALL_SOURCE_HOLD','runtime':'UNRUN','phase6':'OPEN'}
assert identity['tracked_count']==2544
(O/'GIT_IDENTITY.json').write_text(json.dumps(identity,indent=2)+'\n',encoding='utf-8')
print(json.dumps(identity,indent=2))
