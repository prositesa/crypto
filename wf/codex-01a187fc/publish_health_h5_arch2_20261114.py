from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1/h5-actual-arch2-repair-v1';O=E/'checkpoint-001-final-h5-source10'
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(args):return subprocess.run(args,cwd=W,capture_output=True,check=True).stdout
def git(*args):return run(['git',*args]).decode('utf-8').strip()
assert not (O/'GIT_IDENTITY.json').exists()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('rev-parse','HEAD')=='717e469de6aebdf2d788ccd8f704566089e7d4a1'
assert git('diff','--cached','--name-only')=='' and git('ls-files','--others','--exclude-standard')==''
cp_path=O/'CHECKPOINT.json';assert sha(cp_path.read_bytes())=='63513b1c8b3564bdb51c2d40719e953dcc23368307e906da926c0ab7ea3fc945'
cp=json.loads(cp_path.read_text(encoding='utf-8'));changed=set(cp['changed_source3'])
assert set(git('diff','--name-only').splitlines())==changed|{'AGENTS.md'}
assert all(sha((W/p).read_bytes())==v for p,v in cp['source10'].items())
static=json.loads(Path(cp['static_path']).read_text(encoding='utf-8'))
assert all(v['exit']==0 for v in static['checks'].values()) and static['sources']==cp['source10']
assert sha(Path(cp['static_path']).read_bytes())==cp['static_sha256']
hf=W/'docs/HANDOFF.md';before=hf.read_bytes();lines=before.decode('utf-8').splitlines(keepends=True)
idx=[i for i,line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ10 ' in line]
row=[i for i,line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx)==len(row)==1
lines[idx[0]]=(f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ10 H5_ACTUAL_ARCH2_SOURCE_FROZEN_STATIC_PASS; '
 'SBox SAME198 underRoot3328/mainbf8d; ownbeforeedit717e/proposale6d9 pushed. Current source3 repair+boundedAGENTS companion is thiscommit; other7rawheld. '
 'Frozenpublic-healthz-author-v1/h5-actual-arch2-repair-v1/checkpoint-001-final-h5-source10/CHECKPOINT.json SHA63513b1c; FULL10Ruff/format/strictMypy PASS06a59f3a, whole3inverse/oldsecuritybodies+old67testbodies+old12channelmutants fixed. '
 'Onlyoldhealthzbodychanged: authenticatedoriginalprivatefactory retainslocalverifier/current/hold beforeyield, checksactualclass+instance/code/globals/closure forfinitecurrent/check/refuse+samefileerrorhelpers beforedispatch. Originalrefusalinvokedonlyifreauthenticated; fixedrequest-scopedCustodyHeldError bornbeforeyield usedotherwise, no changeddynamic_refuse. Primaryidentity/postchecknotes andoldread/write/bootstrapAPI preserved. '
 'Actualarch2sourcecausesrepaired: exactlyonecontextmanager purpose-specific retrieval whileoldgenericdecoratorbanbytefixed; originalMETHOD7prefix+ownedhealth2suffix9/tableidentity fixed. Literal17predicate AST-sourcequalification8b8884b6, no authorguardcallback/testexecution. '
 'Newruntime12+same-rawarch5=17cases; FOCUSED19plain4854d135=failed2+new17/5selectors, no original195/first2blanket. New17plain38947212; old67casebodies/payloads unchanged. Oldresponse-start/primarycontext3 priorPASS nowconcretelyaffected companioneee7c6c8 preparednotreleased; Rootalonequalifies/dispatches. Allnew17andnewsource runtimeUNRUN. '
 'Historicaloriginal9d/PG652c/first2PASS520a andremaining197RED195P2F/CLEAN7c60 retainedsourcebound; H5wasSOURCE_IRdb74, no measuredforeigndonor runtimefailure claimed. Initialstaticmechanicalrefusals056d/1e03/b5df/6f77 preserved, fixedonlytypes/newlints/format no waiver. '
 'Source/Git/index/HF/PR returnRoot afterremoteverifiedGitidentity; allsourceHOLD. NEXT integratedRootdeltaIR/currentoriginalPG thenonlyfailed/new/causallyaffected; no native1001/1002/default/TLS/cohort/fullgate/merge/release/phaseacceptance. No imports/pytest/Docker/native/gates/router/main/sharedmemory byauthor; full6OPEN/realaccountsBLOCKEDP7P8.\n')
lines[row[0]]=('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox H5+arch2 frozen source3 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'FrozenCP6351/static10PASS06a5/inverses/old67ASTheld; new17controlsUNRUN. Exactfailed2+new17=19plain4854, optionalcausaloldcontext3eee7 preparedonly. Original9d first2PASS520a/197RED195P2F7c60 retained. Source/GitHFreturnRootHOLD; NEXT finalIR/currentPG/releasedfocused, full6OPEN. |\n')
text=''.join(lines);old='أُسند إصلاحهما مع تقوية التحقق من أصل الاستدعاء بعد الإرسال؛ النسخة المعدلة تنتظر فحصها.'
new='حُفظ إصلاحهما وتقوية التحقق من أصل الاستدعاء بعد الإرسال، ونجح الفحص الثابت مع بقاء الاختبارات القديمة كما هي. سبعة عشر ضابطًا جديدًا جاهز، وفحص المصدر المعدل ينتظر المراجعة النهائية والتشغيل المحدد.'
assert text.count(old)==1;text=text.replace(old,new)
assert hf.read_bytes()==before;hf.write_text(text,encoding='utf-8',newline='')
git('add','--',*sorted(changed),'AGENTS.md','docs/HANDOFF.md')
assert set(git('diff','--cached','--name-only').splitlines())==changed|{'AGENTS.md','docs/HANDOFF.md'}
assert set(git('diff','--cached','--name-only','2f8f616235b873d544ffc254e9a4406e21fd4ff5').splitlines())==changed|{'AGENTS.md','docs/HANDOFF.md'}
git('commit','-m','fix(portal): seal resumed health delegates and exact architecture contexts')
head=git('rev-parse','HEAD')
for p,v in cp['source10'].items():assert sha(run(['git','show',head+':'+p]))==v and sha((W/p).read_bytes())==v
git('push','origin','HEAD:refs/heads/codex/p6-public-core-healthz')
assert git('ls-remote','origin','refs/heads/codex/p6-public-core-healthz').split()[0]==head
assert git('status','--porcelain')==''
body=('Public GET/HEAD `/healthz` relays one fresh original Core health exchange, returning empty 200 only for RUNNING and empty 503 for unavailable/other lifecycle states. Original wire schemas, JSON algorithms, private read/disable behavior and native ownership/cleanup remain fixed.\n\n'
      'The resumed health scope authenticates its actual nested class/instance delegates, code and closures before dispatch. It invokes only a reauthenticated original refusal or a fixed held exception retained before suspension. Two measured architecture predicate/input errors are repaired without changing generic decorator or capability rules.\n\n'
      'Validation: ten-file Ruff, format and strict Mypy passed; source inverses and literal predicates/selectors checked. Existing 67 case bodies are preserved; 12 response-start/primary controls and 5 same-raw architecture mutants added. On original source9d, first2 passed and remaining197 ended195passed/2architecture failures; those results stay historical. New repair runtime and focused failed2+new17 are unrun, pending integrated review/current qualification. Native roles/TLS/provisioning and full phase acceptance remain open.\n')
body_path=E/'PR198_H5_FINAL_BODY.md';assert not body_path.exists();body_path.write_bytes(body.encode('utf-8'))
gh='C:/Program Files/GitHub CLI/gh.exe';run([gh,'pr','edit','198','--repo','prositesa/crypto','--body-file',str(body_path)])
pr=json.loads(run([gh,'pr','view','198','--repo','prositesa/crypto','--json','headRefName,headRefOid,baseRefName,isDraft,state,url,body']))
assert pr['headRefOid']==head and pr['headRefName']=='codex/p6-public-core-healthz' and pr['baseRefName']=='main'
assert pr['state']=='OPEN' and pr['isDraft'] is True and pr['body'].replace('\r\n','\n')==body
identity={'head':head,'tree':git('rev-parse','HEAD^{tree}'),'count':len(git('ls-tree','-r','--name-only','HEAD').splitlines()),'source10':cp['source10'],'raw10_equals_Git_and_worktree':True,'checkpoint_sha256':sha(cp_path.read_bytes()),'static_sha256':cp['static_sha256'],'push_remote_verified':True,'clean':True,'PR198_draft_body_UTF8_LF_exact':True,'custody':'SOURCE_GIT_INDEX_HF_PR_RETURNED_ROOT_ALL_SOURCE_HOLD','new_runtime':'UNRUN','phase6':'OPEN'}
assert identity['count']==2544
(O/'GIT_IDENTITY.json').write_text(json.dumps(identity,indent=2)+'\n',encoding='utf-8');print(json.dumps(identity,indent=2))
