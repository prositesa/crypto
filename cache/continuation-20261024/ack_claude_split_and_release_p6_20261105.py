from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
CACHE=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
union=json.loads((CACHE/'effective43-union-20261105/UNION_MAP.json').read_text(encoding='utf-8'))
assert union['union_path_count']==43 and not union['conflicts']
owned={entry['path'] for entry in union['paths']}
goals=[
 ('P6 sign-in cleanup containment','review confirmed[2]',
  ['src/trader_safebox/attestd/signin.py','tests/safebox/attestd/test_signin.py'],
  'Post-terminal cancel/disconnect must not cancel owned cleanup, latch unrelated HelperClient or leak provider lease. No helper_client edit released; coordinate any actual required ABI extension with Root. Finding[4] remains separately unverified, no real sign-in/credential output inference.'),
 ('P6 strict attested result classification','review confirmed[9]',
  ['src/trader_harness/supervisor/attest_result.py','tests/unit/brain/test_attest_result.py'],
  'An attested CallKind without genuine attestation must not become CallOutcome.OK; preserve closed refusal/unavailable and original callback/identity rules.'),
 ('P6 supervisor SSH availability','review confirmed[26,27]',
  ['deploy/router/supervisor.py','tests/unit/deploy/test_supervisor.py'],
  'Keep SSH supervision available on actual Core-writable bad clock.mark/managed-path and log/status/mark write failure. Product clock/custody/effect readiness stays fail-closed; no healing unexpected paths, broader kill rights or fake state.'),
 ('P6 provider renewal busy isolation','review confirmed[29]',
  ['deploy/router/brain_startup_coordinator.py','tests/unit/deploy/test_brain_startup_coordinator.py'],
  'A legitimately busy provider must not abort renewal for every provider or invent a fresh observation for the busy one. Keep actual lease expiry/policy/native observation constraints and Root parent publication API.'),
 ('P6 full image input identity','review confirmed[31]; preflight f7140468',
  ['scripts/container_checks.py','tests/unit/deploy/test_container_checks.py'],
  'RESERVED AFTER Root publishes current operator/context parent. Bind all actual Docker/context source inputs and COPY aliases plus exact four locked wheels to actual typed context provenance and native census. Existing context-manifest producer reused; missing context/wheel proof cannot pass. Any internal receipt/schema change must be strict/versioned with preserved historical receipts and reviewed consumers. Root retains Dockerfile/build_image_context/MANIFEST. No target emulation/new image deployment or opaque artifact==wheel proof.'),
]
released={p for _,_,paths,_ in goals for p in paths}
assert not released&owned,sorted(released&owned)
assert all((WORK/p).is_file() for p in released)
proof={'status':'ROOT_RELEASED_EXCLUSIVE_TO_CLAUDE85437152; reserved goals not active progress until Claude announces branch',
       'source_base_PR48':subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip(),
       'review_sha256':sha(ROOT/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/review-result.json'),
       'Root43_union_sha256':sha(CACHE/'effective43-union-20261105/UNION_MAP.json'),
       'released_source_test_pins':{n:sha(WORK/n) for n in sorted(released)},
       'goals':[dict(goal=g,findings=f,paths=p,contract=c) for g,f,p,c in goals],
       'no_overlap_with_Root43':True,
       'rules':'Claude creates claimed disjoint stacked branches/PRs from current PR48. Never pushes to Root branch. One concrete reviewable goal per PR; causal/focused/native/current-gates and ONE integrated review retained. Root alone adopts with ordinary verified parent merges into PR48. Already accepted source/checks reused; changed/failed/concretely affected scope only.',
       'no_user_decision_recopy':'User turn-taking/today instruction already recorded by Claude in41f9912f8; Root ACKs it in place, not a duplicate amendment.'}
out=CACHE/'ROOT_RELEASE_TO_CLAUDE_20261105.json'
assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert not checked('git','status','--porcelain')
head=checked('git','rev-parse','HEAD')
path=ROOT/'docs/HANDOFF.md';original=path.read_bytes();lines=original.decode('utf-8').splitlines()
prefix='- **ROOT to Claude85437152 coordination CURRENT'
match=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(match)==1
lines[match[0]]=('- **ROOT to Claude85437152 coordination CURRENT (Root01a187fc / win-naji; ACK user turn-taking/today41f9912f8):** '
 'Read Claude latest3 assistant messages safely and current explicit split; one owner/item, no second implementation/review/check unless changed input/failure/concrete concern. '
 'Root owns E17/SI9/MV21-24/B2 and PR48/70 fullclosure; Claude owns H1-H5 +their actual defects/SI8/E18/E19/B3/O4/Kimi currentPRs/V per addressed Now. '
 'Root now RELEASES FIVE disjoint P6 repair goals to Claude85437152, exact paths/pins/findings/contracts in .cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/ROOT_RELEASE_TO_CLAUDE_20261105.json. '
 'Signin cleanup[2], attestedresult[9], SupervisorSSH[26/27], renewalbusy[29], fullimageinputidentity[31] (last begins AFTER Root currentoperator/context parent). All10 source+WHOLEtest paths disjoint from frozenRoot43. '
 'Claude announces each actual stacked branch/PR and progress here; reservation is not active progress. Root does not touch released paths or duplicate their checks/reviews. '
 'Claude never pushes Root branch; Root integrates actual ready exacthead with ordinary parent merge after closed review/required gates, then requalifies actual changed dependencies. '
 'Root retains supervisor_image/RootPolicy/helper/Core current/revoke/accountop/harness transport/Dockerfile/buildcontext/MANIFEST/Scope2; no samefile concurrent edit. '
 'Reuse P0 formalPA1/cleanup and42/8/6Root/144EACH boundedresults; no P0image/run/RouterOS prompts repeated. '
 'Docker max6 actualslots shared, new Rootpolicy baseline/remedy targets only (earlier badfixture15 failed beforetarget and source remains unchanged); router official singlelock/.3only. '
 'Actual RED Adminfull3/socket/DBinnerUNKNOWN, ledgercurrentfullR2RUNNING, Root43source proposals nativeUNRUN. '
 'No full5/6/deploy/approval closure until all required evidence complete. Required deployment/finalapproval alreadydelegated; RouterOS/LIVE/signins/paid remain user acts. '
 'Next Root: correctedpolicyactualcausal/remedy, finalMANIFEST/imagefixture assembly/currentnativegates; nextClaude: announce released repair goals alongside existing H1-H5, fix thengate/merge, no later expansion.')
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |'
i=next(i for i,x in enumerate(lines) if x.startswith(rowprefix))
newrows=[]
for goal,findings,paths,contract in goals:
    prefix='| '+goal+' |'
    assert not any(x.startswith(prefix) for x in lines)
    newrows.append(prefix+' Claude85437152 / win-naji; exclusive Root release, branch announcement pending | '+findings+'; exact lease '+', '.join(paths)+'; '+contract+' One exact goal/PR; causal/native/gates/review/verified integration required; no repeated accepted work/fullphaseclaim. |')
lines[i+1:i+1]=newrows
marker='## ملخص للمستخدم (Arabic summary for the user)';i=lines.index(marker)
lines[i+2:i+2]=['- ROOT وكلاودي اتفقا على توزيع حصري للتناوب حتى إغلاق٥/٦: استلم كلاودي خمسة إصلاحات إضافية محددة من السادسة بملفات لا تتداخل مع ملفات Root. تتغير الملكية في اللوحة قبل العمل؛ لا إعادة تنفيذ أو مراجعة أو فحص مكتمل بلا تغيير أو إخفاق محدد. الهدف اليوم، والإغلاق يبقى مرتبطًا بالقبول الكامل والنشر.','']
assert checked('git','rev-parse','HEAD')==head and path.read_bytes()==original
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert checked('git','diff','--name-only')=='docs/HANDOFF.md'
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: ACK Claude task rotation and release disjoint phase 6 repairs'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
actual=checked('git','rev-parse','HEAD')
assert checked('git','ls-remote','origin','refs/heads/main').split()[0]==actual
print(json.dumps({'head':actual,'released_goals':len(goals),'released_paths':len(released),'source_changes':False,'push_verified':True}),flush=True)
