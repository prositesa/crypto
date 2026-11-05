from pathlib import Path
import hashlib
import json
import shutil
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
def sha(data):return hashlib.sha256(data).hexdigest()
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
def record(work,commit,replacements,summary,add_now=None,add_row=None):
    assert not git(work,'status','--porcelain')
    head=git(work,'rev-parse','HEAD');p=work/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
    for prefix,text in replacements:
        ids=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ids)==1,(prefix,ids)
        lines[ids[0]]=text
    if add_now:
        at=next(i for i,l in enumerate(lines) if l.startswith('## Now'));lines[at+2:at+2]=[add_now,'']
    if add_row:
        at=next(i for i,l in enumerate(lines) if l.startswith('| P6 PR48 frozen inventory/count hygiene |'));lines.insert(at,add_row)
    start=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i,l in enumerate(lines) if i>start and l.startswith('## '))
    # Superseded Root result summaries remain in Git. Keep one current Root summary here.
    lines[start+1:end]=[l for l in lines[start+1:end] if not l.startswith('- ROOT')]
    lines[start+2:start+2]=[summary,'']
    assert git(work,'rev-parse','HEAD')==head and p.read_bytes()==before
    p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    assert git(work,'diff','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','diff','--check'],cwd=work,check=True)
    subprocess.run(['git','add','docs/HANDOFF.md'],cwd=work,check=True)
    subprocess.run(['git','commit','-m',commit],cwd=work,check=True)
    branch=git(work,'branch','--show-current');subprocess.run(['git','push','origin',branch],cwd=work,check=True)
    new=git(work,'rev-parse','HEAD');assert git(work,'ls-remote','origin','refs/heads/'+branch).split()[0]==new
    print(json.dumps({'branch':branch,'head':new}),flush=True);return new

ledger_work=ROOT/'.claude/worktrees/existing-ledger-startup'
raw=ledger_work/'.cache/linux-gate/P6-LEDGER-OPENER-REMEDY-ARM/run-0001'
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':43} and summary['router']['removed']
ledger_cache=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/opener-contract-remedy'
shutil.copytree(raw,ledger_cache/'native-remedy-7b5')
ledger=('**P6 existing ledger startup precondition CURRENT (Root01a187fc / win-naji; PR106DRAFT):** '
 'Actual original full-R1 cb1/2054ZIP306d REDff7: ToolsGREEN, A47512P2F/B47511P3F+exactSI5targetskip retained. '
 'Four architecture failures caused by legitimate second ledger RO observer vs old1 pin, TW1 hashes match; B CP3 claim_sent DB_WRITE_FAILED BEFORE expected crash hook, inner causeUNKNOWN. '
 'After source review9b5c CLOSED0 adopt ONLY whole test_single_writer097a /7b5e96e85: exact2+ROclosing/pragma shape and7mutants, wrong1/extra3/core/market/Store/package refusals; other20 originalAST/runtimecases exact. '
 'FIRST affected WHOLE single_writer43PASS EACH: ARMf2fa1583 (aarch64/Python3.14.8/2054 files/strictremovedtrue), x864c8c2516, frozen7b5/ZIP579bfe1c and pre/postsourceheld. '
 'Raw evidence .cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/opener-contract-remedy. '
 'This closes bounded architecture failure only; original fullRED/CP3UNKNOWN not upgraded. No unchanged full-gate replay. '
 'Current-main qualification, SI9 root.sock-only STUCK/UNRESTORED/init and genesis-vault binding, integrated review/gates/verified merge/deploy/fullP6 remain OPEN. P0 separately accepted PA1.')
ledger_head=record(ledger_work,'docs: record both native ledger ownership checks and preserve full-gate RED',[
 ('- **P6 existing ledger startup precondition CURRENT','- '+ledger),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / win-naji; PR106DRAFT | '+ledger+' |')],
 '- ROOT إصلاح ملكية قواعد البيانات اجتاز43 فحصًا على الراوتر و43 على اللابتوب. عولج سبب إخفاقات المعمارية فقط؛ إخفاق CP3 والبوابة الكاملة الحمراء ما زالا مفتوحين.')

pr48_work=ROOT/'.claude/worktrees/p6-attestd-runkinds'
raw=pr48_work/'.cache/linux-gate/P6-PR48-HYGIENE-REMEDY-ARM/run-0001'
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':144} and summary['router']['removed']
hygiene_cache=ROOT/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/known-hygiene-7ac'
shutil.copytree(raw,hygiene_cache/'native-remedy-b0f')
hygiene=('**P6 PR48 frozen inventory/count hygiene CURRENT (Root01a187fc / win-naji):** '
 'Actual old e704/2271ZIP610e native3FAILdd0cb1fa, sourceheld/removed; strict0pass floor is extra finding not fourthcase. '
 'Repair7db only4 FILE hashes+2 FILE rows (289to291), count test10to13; metadata/PIN/INVARIANT/deps/all other test AST/assertions exact, production/scanner unchanged. '
 'FIRST remedy b0f/2271ZIPf73d actualARM144PASS0d3b5c9c (twoTW1+WHOLEcontainer_checks), sourceheld/official2270expectedbootstrapexclusion/removedtrue; x86same144RUNNING. '
 'Proof/raw .cache/p6-full-closure/claude-integrated-review-pr48-20261105/known-hygiene-7ac; two hostreader/quoting failures preserved and fixed before sourcewrites, no native rerun. '
 'Complete Dockerfile source/wheel/alias binding still OPEN; bounded144 does not qualify image/deploy. Final integrated review/current authoritative gate/phase OPEN.')
pr48_head=record(pr48_work,'docs: record native frozen inventory remedy without claiming full image acceptance',[
 ('- **P6 PR48 frozen inventory/count hygiene CURRENT','- '+hygiene),
 ('| P6 PR48 frozen inventory/count hygiene |','| P6 PR48 frozen inventory/count hygiene | Root01a187fc / win-naji | '+hygiene+' |')],
 '- ROOT جرد الخزنة والحاوية اجتاز144 على الراوتر بعد الإخفاقات الثلاثة المحفوظة؛ تشغيل اللابتوب مستمر. ثبت عطل صلاحيات العامل فعليًا، وتجربة إصلاحه مستمرة. المراحل٥/٦ والنشر النهائي لم تُقبل بعد.')

logout=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
contract=logout/'CONTRACT.json';assert sha(contract.read_bytes())=='6e8f40c992963b9c81a082c6c21bd485838fe42221b76f7e27daa982c1c23c1d'
value=json.loads(contract.read_text(encoding='utf-8'))
extra=['deploy/router/Dockerfile','scripts/deploy/build_image_context.py','tests/unit/deploy/test_image_context.py']
ack={'contract_sha256':sha(contract.read_bytes()),'state':'ROOT_ACK_V4_BOUNDED_CACHE_IMPLEMENTATION_ONLY',
 'previous_ACK_sha256':'b47278c61331d363d672118fd67f130d689be292c012c0194c6deb7ac32de778',
 'four_original_deadline_DATA_fields':['boot_id','time_namespace','issued_mono_ns','expires_mono_ns'],
 'deadline_source':'ONLY actual original protected Core context; RUN/CANCEL strictfields, Core/attestd/Root independently compare; native runner positive domain checks; missing global-domain producer stays HELD, no caller time authority or model/frame budget borrowing',
 'ready_addendum':'ROOT_READY_ADDENDUM.json strict3field correlation after native guards and durable Root claim, no effect/cleanup authority',
 'prior_constraints':'All V3 ACK mandatory native factory/category/approvedcapture/peer/domain/one-shot/review/gate/release/deploy constraints still apply',
 'Root_serialized_additional_source_lease':extra,
 'reason':'Actual Dockerfile does not COPY new owned brain_account_operations.py; frozen context ROUTER_FILES omits it and exact original test pins19/25. Before source edits Root extends same coherent operator-image producer by these3paths; preserve all original checks and actual measured source bytes, no realbuild/targetacceptance inferred.',
 'total_exact_leased_paths':38,'product_native_phase_accepted':False}
(logout/'ROOT_V4_ACK_AND_IMAGE_PREFLIGHT.json').write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
paths=value['exact_35_path_lease'];assert len(paths)==35
paths=[x if isinstance(x,str) else x['path'] for x in paths]
assert not set(paths)&set(extra)
logout_now=('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM (ROOT01a187fc; E11 Core/Domain, UID attestd/harness, p6 Root; win-naji):** '
 'Current frozen V4 contract6e8f40c9 / SOURCE_READYe08c; Root V3ACKb472 plus ROOT_V4_ACK_AND_IMAGE_PREFLIGHT.json and ready addendum authorize exact38 disjoint cache implementation ONLY. '
 'Original source base PR48production9eb+fixture-onlyd5; not acceptedmain. Effective Brainc588/SI7298/precedenceebf512, QSI3A3 custody and e3 deploydelegation unchanged. '
 'Distinct private approved30000ms/range1..300000 ONEwholedeadline. RUN/CANCEL carry original boot/domain/issued/expires DATA from actual protectedcontext; native current/Core/Root independentlycompare, runner cannot borrowmodel/framebudgets or inferglobaldomainfrommissingns. '
 'Stable semantic approved policy may survive timestamp-only newobservation, immutable admitted evidence/no deadline renewal. Separate Root0444 policy under installed mount; original VERSION grammar unchanged. '
 'Actual Core journalfsync then protected current/claim witnessfsync beforeACK; Root independently revalidates before effects. Existing /run/trader-brain-context/operations flatcurrent/context category, CoreRW/RootRO, missing actual provisioner/topology HELD. '
 'Genuine captured official logout then version/stream/rawstatus-bound Root signedout proof then eligible owned inactive HOME anchored deletion; unsupported capture/provider/menu/version remainsHELD. '
 'Root sole supervisor_image/MANIFEST +extraDockerfile/build_image_context/test_image_context source owner; other authors no samefileedit. No new UID grants/vault/automaticrotation/UNKNOWNretry/realCLI/credentials/paid/RouterOS. '
 'Actual target global-domain/category factory producer OPEN; cache/Dockerfixtures/decoded DTOs never authority. Preserve original48/R7/STATUS/Root invariants. '
 'All implementation/source integrated review/native/mutations/currentgates/verified merge/release/deploy/fullHIGH2/fullP6 remain OPEN.')
image_claim=('- **P6 Root account-operator IMAGE context CLAIM (Root01a187fc / win-naji):** BEFORE source edits exact same-goal extension adds deploy/router/Dockerfile, scripts/deploy/build_image_context.py, tests/unit/deploy/test_image_context.py to serialized Root lease (35to38). '
 'Actual new Root operator module is not currently copied or admitted to frozen build context; current test exact router19/output25. Add only actual owned operator bytes/COPY and explicit inventory/witnesses, preserve all existing frozen source/wheel/target/refusal assertions. '
 'Native source/role/factory/globalclock/provisioner acceptance remains OPEN. Separate container_checks complete image-source/wheel/alias coverage is still OPEN and needs its own exact lease/producer qualification; bounded13 correction is not full image binding.')
main_lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
exact_prefix='  Exactlease:'
assert sum(x.startswith(exact_prefix) for x in main_lines)==1
integrated=next(x for x in (pr48_work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines() if x.startswith('- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT'))
h1row=next(x for x in (pr48_work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines() if x.startswith('| P6 HIGH1 runner release access |'))
replacements=[
 ('- **P6 existing ledger startup precondition CURRENT','- '+ledger+' Branch record '+ledger_head+'.'),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / win-naji; PR106DRAFT | '+ledger+' |'),
 ('- **P6 PR48 frozen inventory/count hygiene CLAIM','- '+hygiene+' Branch record '+pr48_head+'.'),
 ('| P6 PR48 frozen inventory/count hygiene |','| P6 PR48 frozen inventory/count hygiene | Root01a187fc / win-naji | '+hygiene+' |'),
 ('- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT',integrated+' Root remedy nativeX86 sixcontrols RUNNING.'),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | ROOT01a187fc / E11 Core / UID attestd-harness / p6 Root | FrozenV4contract6e8f/e08c, V3ACKb472+V4addendum; exact38 disjoint cache implementation, actual current/journal/policy/HOME/native original deadline. Missing category/target-global-domain/capturedlogout HELD; no fakeproof orretry. Full native/gates/review/merge/deploy/phaseOPEN. |'),
 ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM',logout_now),
 (exact_prefix,'  Exactlease (38 paths; original35 + Root-serialized3): '+', '.join(paths+extra)+'.')]
# main may not have the specific H1 row (the integrated row still carries the result).
record(ROOT,'docs: reconcile native remedies and approve exact logout image producer inputs',replacements,
 '- ROOT آخر النتائج: إصلاح ledger اجتاز43 على كل جهاز، وجرد الخزنة والحاوية اجتاز144 على الراوتر واللابتوب قيد التشغيل. ثبت رفض صلاحيات العامل بالنسخة القديمة ويجري فحص إصلاحه. مسار الخروج يعمل عليه ثلاثة أصحاب بملفات منفصلة؛ القبول الكامل والنشر النهائي ما زالا مفتوحين.',
 add_now=image_claim,add_row='| P6 Root account-operator IMAGE context | Root01a187fc / win-naji | Exact3 integration paths added before edits, total38; actual operator COPY/frozencontext/test inventory producer only. Native build/full imagebinding/factory/deploy/phaseOPEN. |')
