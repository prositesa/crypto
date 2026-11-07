from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-clock'
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1/combined-interrupt-close-v1'
paths=['src/trader/sys/service/paper_clock.py','tests/unit/service/test_paper_clock.py']
baseline=ast.parse(subprocess.check_output(['git','show','8909860ca8c2401ad9b1a799443388cb844b26a1:'+paths[1]],cwd=w).decode('utf-8'))
current=ast.parse((w/paths[1]).read_text(encoding='utf-8'))
tests=lambda t:{n.name:n for n in t.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
before=tests(baseline);after=tests(current);assert len(before)==8 and len(after)==11
for name,node in before.items():
    new=copy.deepcopy(after[name])
    if name=='test_replacing_observed_runtime_result_with_another_real_repository_is_refused':
        sc=next(n for n in ast.walk(new) if isinstance(n,ast.AsyncFunctionDef) and n.name=='scenario')
        setting=sc.body.pop(0);assert setting.targets[0].id=='settings'
        for n in ast.walk(sc):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='NativePaperRuntime':
                assert isinstance(n.args[0],ast.Name) and n.args[0].id=='settings';n.args[0]=copy.deepcopy(setting.value)
    assert ast.dump(node,include_attributes=False)==ast.dump(new,include_attributes=False),name
selectors=[];cases=0
for name,node in after.items():
    c=1
    for d in node.decorator_list:
        assert d.func.attr=='parametrize' and 'request' not in d.args[0].value.split(',');c*=len(ast.literal_eval(d.args[1]))
    cases+=c;selectors.append({'selector':paths[1]+'::'+name,'cases':c})
assert cases==16
actualsha=hashlib.sha256((w/paths[0]).read_bytes()).hexdigest()
causes={name:json.loads((q/name).read_text(encoding='utf-8')) for name in ['BEFORE_HOST_MEASUREMENT.json','AFTER_HOST_MEASUREMENT.json','INVALIDATE_BEFORE_HOST_MEASUREMENT.json','INVALIDATE_AFTER_HOST_MEASUREMENT.json']}
assert all(x['outcome_is_secondary_close_failure'] for x in causes['BEFORE_HOST_MEASUREMENT.json']['results'])
assert all(x['outcome_is_original_interrupt'] and x['actual_secondary_failure_retained'] and not x['session_closed'] for x in causes['AFTER_HOST_MEASUREMENT.json']['results'])
assert causes['AFTER_HOST_MEASUREMENT.json']['source_sha256']==actualsha
assert causes['INVALIDATE_AFTER_HOST_MEASUREMENT.json']['source_sha256']==actualsha
assert not causes['INVALIDATE_BEFORE_HOST_MEASUREMENT.json']['invalidate_is_captured']
assert causes['INVALIDATE_AFTER_HOST_MEASUREMENT.json']['invalidate_is_captured']
proof={'status':'SOURCE_WIP_COHERENT_COMBINED_REMEDY_REVIEW_OPEN_NATIVE16_UNRUN','source_before':'e5bbe0e331275c3bce71e887421b14d0a0965836','files':{p:hashlib.sha256((w/p).read_bytes()).hexdigest() for p in paths},'measured_causes':{name:hashlib.sha256((q/name).read_bytes()).hexdigest() for name in causes},'scope':'Exact product AST host semantics only, declared fixture objects; NOT actual native owner/Root/Writer/Store/phase acceptance','fix':'Actual original session send retains SAME first process interrupt on actual operation loan before original finally; distinct actual close failures retained, no fake closed witness. Owned run returns original interrupt outcome after original finally; first actual close debt preserved through quiescence. Consumed service invalidate is captured, checked and called by original function, original algorithms unchanged.','original8tests':'exact whole AST after only prior approved Settings inverse; no old assertion changed','native':{'cases':cases,'status':'UNRUN','selectors':selectors},'statics':'Current exact Ruff/check/format/mypy2GREEN; prior32 imports graph reused (no nonstdlib import change)','review':'E11d4b5 original3 sourceCLOSED/newcombined+invalidate OPEN2 retained; UID SAMEBATCH current remedy review NEXT','failures_preserved':['e5 baseline combined host result shows secondary close error masking both process interrupts','initial after-host namespace missed real _close_failure field; PREPARATION_FAILURE preserved/corrected host fixture only','Initial new Ruff unusednoqa/51statements refused; reasoned single actual child lifetime kept, checks nowGREEN'],'acceptance':'No integration/native/factory/market/S9/config-fees/prepared/full/release/phase acceptance'}
(q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
rule='  (40) Inventory every actually consumed method in an original-function fence, including synchronous invalidation. Capturing a subset does not protect a dynamic call omitted from that subset; qualify the exposed path with real owner class-replacement refusal and unchanged original positive behavior.\n'
state='PR155DRAFT; combined measured remedy over exacte5. E11d4b5 source-CLOSED original3, newOPEN2 retained historical. Exact actual SessionLoan/run/calibrate AST host measurement proved closeerror replaced original SystemExit/KeyboardInterrupt; SAME first interrupt now retained on actual operation loan before finally, secondary original close failure retained separately, no false physical close. Exact consumed invalidate AST class-replacement cause measured; method now captured/checked/called original. Four new interrupt cases extendto6 (send/close/send+closefailure ×2), plus actual consumed class-invalidate refusal/positive control; total16nativeUNRUN. Original8 tests exact after only prior Settings inverse. Ruff/check/format/mypy2GREEN; import32graph reused/no new nonstdlib edge. combined-interrupt-close-v1/SOURCE_PROOF.json pins measured before/after with host-only limits; actual Linux/Root/native acceptance remains OPEN. UID SAMEBATCH inverse review NEXT; then current-source integration/pregate/all-owner focus/full/router. Full market seam/S9/config-fees/prepared/factory/phase OPEN.'
for tree in [w,r]:
    p=tree/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
    for prefix,replace in [('- **ROOT native PAPER clock supplier CURRENT:','- **ROOT native PAPER clock supplier CURRENT:** '+state),('| Native PAPER public clock supplier |','| Native PAPER public clock supplier | Root01a187fc author / UID+E11 samebatch review / win-naji | '+state+' |')]:
        ix=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ix)==1,prefix;lines[ix[0]]=replace
    ap=tree/'AGENTS.md';aold=ap.read_bytes();a=aold.decode('utf-8');assert '(40)' not in a
    a=a.replace('- Live coordination between assistants',rule+'- Live coordination between assistants')
    needle='Isolate actual interrupt controls in bounded process sessions and preserve unconfirmed resource debt.'
    assert a.count(needle)==1
    a=a.replace(needle,needle+' Retain the actual first process interrupt before an original finally can replace it, and retain distinct secondary close failures without reporting a failed close as retirement.')
    if tree==r:
        stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');ix=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
        lines.insert(ix+2,f'ANSWER {stamp} TO CLAUDE: Explicit21:00 exact Store fixture hunk RELEASE received and sent to E11, no other hunk edited. Root clockPR155 coherent measured combined fix16UNRUN/current staticsGREEN frozen for UID review; native custody not inferred from host AST cause. Existing F actualmerge verified; TRAIN7focus171 staysyours1slot, Root<=2 allowed but0currently; await announce before next exclusive full. Recon actual prepared ALGO foundationa2d/b95 source6DATAUNRUN, sameFULL/completion wiring continuing; SYSTEM startup original resume_system has NO service caller and must run before first _submitted/write, actual startup consumer proposal pending, no fake recovery. UID backend75 native71UNRUN frozen reviewed in SAMEbatch, ctor-owner replay selfaudit measured before remedy; no component/phase closure.')
        for i,x in enumerate(lines):
            if x.startswith('- **P5 E13/E17 native reconciliation runtime CURRENT') or x.startswith('| P5 E13/E17 native reconciliation runtime |'):
                value='Recon successor SAME134 actualb95/a2d prepared Desk foundation source only, original48methodAST inverse exact, new6 DATA controls UNRUN; actual Source/Store sameFULL completion/install/pending wiring INPROGRESS. QUERYd860 reviewf384 OPEN1 earlier-discarded reception vs later exact effect, original-source causal test preserved/query11UNRUN, absence6UNRUN/originalraw fence unchanged until actualmeasure. PregateRED10 current expanded pins+arity outside ownscope routed E11/Root. Original resume_system no startup consumer measured; exact runtime_inputs proposal requested, external replay held. Full source/runtime/PAPER/SYSTEM/ALGO/native/gates/deploy/5/6 OPEN.'
                lines[i]=('- **P5 E13/E17 native reconciliation runtime CURRENT:** '+value) if x.startswith('-') else '| P5 E13/E17 native reconciliation runtime | recon_takeover SAME134 / Root coordinator / win-naji | '+value+' |'
    assert p.read_bytes()==old and ap.read_bytes()==aold
    p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n');ap.write_text(a,encoding='utf-8',newline='\n')
    stage=paths+['AGENTS.md','docs/HANDOFF.md'] if tree==w else ['AGENTS.md','docs/HANDOFF.md']
    for args in [['git','diff','--check'],['git','add','--',*stage],['git','commit','-m','fix: preserve the first clock interrupt and original invalidation'],['git','push','origin','codex/p5-native-paper-clock' if tree==w else 'main']]:subprocess.run(args,cwd=tree,check=True)
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
    if tree==w:(q/'SOURCE_COMMIT.json').write_text(json.dumps({'head':head,'files':proof['files'],'native':'16UNRUN'},indent=2)+'\n',encoding='utf-8')
    print(str(tree),head)
