from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
w=r/'.claude/worktrees/p5-native-paper-clock'
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1'
out=q/'measured-remedy-v1';out.mkdir(exist_ok=True)
base='8909860ca8c2401ad9b1a799443388cb844b26a1'
paths=['src/trader/sys/service/paper_clock.py','tests/unit/service/test_paper_clock.py']
oldtest=ast.parse(subprocess.check_output(['git','show',f'{base}:{paths[1]}'],cwd=w).decode('utf-8'))
newtest=ast.parse((w/paths[1]).read_text(encoding='utf-8'))
def functions(tree):
    return {n.name:n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
before=functions(oldtest);after=functions(newtest)
assert len(before)==8 and len(after)==10
fixture='test_replacing_observed_runtime_result_with_another_real_repository_is_refused'
for name,n in before.items():
    actual=copy.deepcopy(after[name])
    if name==fixture:
        sc=next(x for x in ast.walk(actual) if isinstance(x,ast.AsyncFunctionDef) and x.name=='scenario')
        assert isinstance(sc.body[0],ast.Assign) and sc.body[0].targets[0].id=='settings'
        settings_call=sc.body.pop(0).value
        for x in ast.walk(sc):
            if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='NativePaperRuntime':
                assert isinstance(x.args[0],ast.Name) and x.args[0].id=='settings'
                x.args[0]=copy.deepcopy(settings_call)
    assert ast.dump(n,include_attributes=False)==ast.dump(actual,include_attributes=False),name
selectors=[];cases=0
for name,n in after.items():
    count=1
    for d in n.decorator_list:
        assert isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize'
        assert isinstance(d.args[0],ast.Constant) and 'request' not in d.args[0].value.split(',')
        count*=len(ast.literal_eval(d.args[1]))
    cases+=count;selectors.append({'selector':paths[1]+'::'+name,'literal_cases':count})
assert cases==13
product=ast.parse((w/paths[0]).read_text(encoding='utf-8'))
retained=next(n for n in product.body if isinstance(n,ast.ClassDef) and n.name=='_RetainedClockService')
assert [x.name for x in retained.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))]==['_open_session']
measured=q/'causal-measurements-v2/CAUSES.json'
causes=json.loads(measured.read_text(encoding='utf-8'))
assert causes['source']==base
assert causes['identity_cause']['actual_890986_predicate_accepts_replaced_class_methods']
assert causes['fixture_cause']['same_path_second_mkdir_exception']=='FileExistsError'
proof={'status':'SOURCE_WIP_MEASURED_REMEDY_REVIEW_OPEN_NATIVE13_UNRUN','source_before':base,'files':{p:hashlib.sha256((w/p).read_bytes()).hexdigest() for p in paths},'measured_before_causes':{'path':str(measured.relative_to(r)),'sha256':hashlib.sha256(measured.read_bytes()).hexdigest(),'scope':'isolated stdlib process-loop causality +exact pure predicate/helper AST; NOT actual native owner/Store acceptance'},'source_fix':'actual owned task catches BaseException as private value/error outcome after original finally; transports SAME process interrupt to original observer after attempted truthful withdrawal+quiescence, retains cleanup debt; pinned immutable original runtime/service/reader/controller function references, not fresh mutable class comparisons; same Settings reused once in two-runtime fixture','controls':selectors,'native_cases':13,'original_eight_tests':'7 whole AST exact, one exact after inverse of only duplicate Settings construction repair; all old assertions unchanged','original_algorithms':'raw service still inherits every original clock algorithm and only overrides session opener; no estimator/Store/Writer/financial algorithm move or copy','statics':'current exact two-file Ruff/format/strict mypy GREEN from tool; no product/test/source change after those checks','import_graph':'prior actual-task32GREEN reused; nonstdlib product imports/architecture edges unchanged, stdlib MappingProxyType/cast only added','preserved_failures':['Original890 reviewOPEN3 and causal v1 disproved preparation expectation retained','Initial remedy source/test Ruff draft10 style findings corrected before native/commit; no gate followed failures'],'acceptance':'SOURCE ONLY; native13/parent65/market graph/S9/config-fees/prepared/factory/train/full/router/review/deploy/phase remain OPEN'}
(out/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
rules='  (37) A separately retained asyncio Task transports SystemExit/KeyboardInterrupt as an explicit error outcome after its original finally; its observer rethrows the SAME error after truthful owned cleanup. Task.exception() alone cannot prevent process interrupts escaping the event loop. Isolate actual interrupt controls in bounded process sessions and preserve unconfirmed resource debt.\n  (38) Original-method checks compare against function references captured at trusted module initialization, never fresh mutable class attributes that can compare a replacement to itself. Require actual owner binding; class-level replacement controls accompany the original instance replacement controls.\n  (39) A fixture helper that creates directories without exist_ok is not idempotent. Construct shared Settings once for multiple real runtimes, preserving the original assertions and runtime/Store identities; never hide FileExistsError with a broader fixture cleanup.\n'
state='Measured coherent remedy on SAME890 source: actual separate operation Task transports BaseException outcome after original finally; SAME SystemExit/KeyboardInterrupt reaches original observer after attempted owned quiescence, physical close failures remain debt. Captured immutable original runtime/service/reader/controller functions close mutable class comparison bypass. Two-runtime fixture shares actual Settings once. Original8 test bodies exact after ONLY declared Settings inverse; new class replacement1 +isolated actual process-interrupt4 give13 nativeUNRUN. Before causes measured in causal-measurements-v2/CAUSES.json (stdlib/actual predicate+helper AST only, not native acceptance); original reviewOPEN3 and v1 preparation failure retained. Current Ruff/format/strictmypy2GREEN; prior actual-source import32 graph reused/nonstdlib edges exact. measured-remedy-v1/SOURCE_PROOF.json pins exact source/selectors. Same-batch nonauthor remedy review NEXT; no full market lower-layer seam/S9/config-fee/prepared/factory/phase acceptance. F explicitly released Docker, but current clean pregate/all-owner affected source qualification required before new merge-supporting native/gates.'
for tree in [w,r]:
    ap=tree/'AGENTS.md';aold=ap.read_bytes();a=aold.decode('utf-8')
    assert '(37)' not in a and a.count('- Live coordination between assistants')==1
    a=a.replace('- Live coordination between assistants',rules+'- Live coordination between assistants')
    hp=tree/'docs/HANDOFF.md';old=hp.read_bytes();lines=old.decode('utf-8').splitlines()
    for prefix,replacement in [('- **ROOT native PAPER clock supplier CURRENT:','- **ROOT native PAPER clock supplier CURRENT:** '+state),('| Native PAPER public clock supplier |','| Native PAPER public clock supplier | Root01a187fc author / UID originalreview+E11 successor / win-naji | '+state+' |')]:
        ix=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ix)==1,prefix
        lines[ix[0]]=replacement
    if tree==r:
        ix=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
        stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
        lines[ix+2:ix+2]=[f'ANSWER {stamp} TO CLAUDE: Root clock measured coherent remedy13nativeUNRUN now source/static checkpoint, same-batch review next; no replacement algorithm/Store authority. NOTICE/release before source: E11 successor owns ONLY supplemental actual tests/unit/store/test_account_seed.py caller positions argument and tests/unit/deploy/test_brain_clock_daemon_relay.py +test_brain_status_cancel_native.py current-source literal pin repairs on SAME query branch, original pregateRED7 retained, productc0fa getter unchanged until actual causal run. Earlier service/test_account_seed path was wrong/absent and grants no file creation. Recon successor owns additive original protection.py prepare/install +Source/Store sameFULL consumer after actual UID no-active-writer RELEASE (PR149 inherited overlap only); Source complete native/full scope stays OPEN.']
        si=next(i for i,x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
        lines.insert(si+2,'- تصحيح ساعة PAPER محفوظ بأسباب مقاسة؛ الفحص الساكن ناجح، و١٣ حالة تنفيذية ومراجعة التصحيح باقية. لا تمثل الساعة وحدها تشغيل PAPER كاملًا أو إغلاق المرحلة.')
    assert hp.read_bytes()==old and ap.read_bytes()==aold
    hp.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n');ap.write_text(a,encoding='utf-8',newline='\n')
    stage=paths+['AGENTS.md','docs/HANDOFF.md'] if tree==w else ['AGENTS.md','docs/HANDOFF.md']
    for args in [['git','diff','--check'],['git','add','--',*stage],['git','commit','-m','fix: retain original PAPER clock interrupts and method identity'],['git','push','origin','codex/p5-native-paper-clock' if tree==w else 'main']]:subprocess.run(args,cwd=tree,check=True)
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
    if tree==w:(out/'SOURCE_COMMIT.json').write_text(json.dumps({'head':head,'files':proof['files'],'native':'13UNRUN'},indent=2)+'\n',encoding='utf-8')
    print(str(tree),head)
