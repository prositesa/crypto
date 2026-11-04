import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/wf_9d669769-6a3-9';O=pathlib.Path(__file__).parent;P=O.parent
ready=O/'SOURCE_READY.json';assert hashlib.sha256(ready.read_bytes()).hexdigest()=='32530a441ba9b3acfd65fda6f805bc3eb00e80880b8103c3e111d0eec7d79edc'
d=json.loads(ready.read_text(encoding='utf-8'))
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert not git(W,'status','--porcelain');assert git(W,'rev-parse','HEAD')==d['input_source']
for path,pin in d['files'].items():
    assert hashlib.sha256((W/path).read_bytes()).hexdigest()==pin['before_sha256'],path
    raw=(O/'files'/path).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin['after_sha256'],path
    if pin['changed']:(W/path).write_bytes(raw)
rows=json.loads((O/'selectors-failed5.json').read_text(encoding='utf-8'));selectors=[r['selector'] if isinstance(r,dict) else r for r in rows]
report=json.loads((B/'.cache/p6-main84-failed15-repair1/P6-MAIN84-FAILED15-REPAIR-ARM-router-result.json').read_text(encoding='utf-8'))['summary']['steps']['pytest-B']['report'];assert len(selectors)==5 and set(selectors)=={r['id'] for r in report['failures']}
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 current failed15 setup fixture repair CURRENT'):
        lines[i]='- **P6 current failed5 fixture repair CURRENT (ROOT01a187fc / win-naji):** Firstaff7ARM10PASS5FAILd5a06c/source2230packcleanupheld; x86aff7QUEUED. Adoptedv232530a/3tests19lines: actualSTARTflush beforeunlinkfault, observeactualBrainServer.__init__ preservingclassidentity, opt-inlegacyFalse omitsfakeENABLE beforeactualAdminsetup. Alloldasserts/params/ProviderReportpayloads/deadlinesheld; passing10helperimpactproofretained/defaultlegacyTrue AST/orderexact; productionbytesunchanged. LockedRuff/mypyexactshadowinputchecksreused. NEXTactualONLYfailed5/currentpassinginputs/SAMEreview/gates/factory/P0; whole6OPEN.'
    elif line.startswith('| P6 current ARM failed15 fixture repair |'):
        lines[i]='| P6 current ARM failed15 fixture repair | ROOT01a187fc / win-naji; PR48 v232530a | Originalpaired2426P15F andfirstARM10P5F retained; 19-linefixture-onlyrepair/allassertspayloadsparamsdeadlinesheld/staticinputsheld. ActualONLYfailed5 next/passing10impact/SAMEreview/gates/phaseOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line+' P6failed5fixturev232530a adopted/19lines/no prodchange/failed5nativeNEXT.'
text='\n'.join(lines)+'\n';paths=[p for p,v in d['files'].items() if v['changed']]
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','test: preserve concrete factory identity and valid relay setup' if root==W else 'docs: adopt five remaining Phase6 fixture repairs')
head=git(W,'rev-parse','HEAD');(O/'ROOT-ADOPTION.json').write_text(json.dumps({'head':head,'parent_source':d['input_source'],'changed_paths':paths,'actual_source_test_diff':19,'all_asserts_payloads_params_deadlines_held':True,'no_production_changes':True,'retained_ARM10_source_impact_recorded':True,'native_unrun':True,'phase_closed':False},indent=2),encoding='utf-8');print(head,flush=True)
t=B/'.cache/p6-main84-failed5-repair2';subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(t)],check=True)
old=[r['selector'] for r in json.loads((P/'selectors-failed15.json').read_text(encoding='utf-8'))]
source=(P/'frozen_failed15_router.py').read_text(encoding='utf-8');a='assert selectors == '+repr(old);assert source.count(a)==1;code=source.replace(a,'assert selectors == '+repr(selectors));q=O/'frozen_failed5_router.py';q.write_text(code,encoding='utf-8')
def functions(text):return [ast.dump(n) for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)]
assert functions(source)==functions(code)
(O/'ROUTER-SCOPE-PROOF.json').write_text(json.dumps({'old':hashlib.sha256((P/'frozen_failed15_router.py').read_bytes()).hexdigest(),'new':hashlib.sha256(q.read_bytes()).hexdigest(),'only_change':'assert exactfailed5 instead of exactfailed15; all commands/guards/source/pack/budgets/functions unchanged'},indent=2),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(P/'frozen_failed15_native.py'),'pytest',str(t),'P6-MAIN84-FAILED5-REPAIR-X86','B',*selectors],check=True)
