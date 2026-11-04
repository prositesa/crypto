import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/wf_9d669769-6a3-9';O=pathlib.Path(__file__).parent;P=O.parent;R=O/'root-final-two';R.mkdir(exist_ok=False)
path='tests/unit/service/test_brain_installation_refresh.py';exe=str(B/'.venv/Scripts/python.exe');results={}
p=W/path;s=p.read_text(encoding='utf-8');c=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=W,input=s.encode('utf-8'),capture_output=True,check=True);assert ast.dump(ast.parse(s))==ast.dump(ast.parse(c.stdout.decode('utf-8')));p.write_bytes(c.stdout)
for name,args in [('ruff',['ruff','check','--no-cache',path]),('format',['ruff','format','--no-cache','--check',path]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(R/'mypy-cache'),path])]:
    c=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=c.stdout+c.stderr;(R/(name+'.log')).write_bytes(raw);results[name]=c.returncode;(R/'STATIC.json').write_text(json.dumps(results),encoding='utf-8');print(name,c.returncode,raw.decode('utf-8',errors='replace')[:2500],flush=True)
    if c.returncode:raise SystemExit(c.returncode)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
old=ast.parse(git(W,'show','662f7a72b081db0db318c8ea631de3367c601941:'+path));new=ast.parse(p.read_text(encoding='utf-8'))
def funcs(tree):return {n.name:ast.dump(n) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name!='_current_session'}
assert funcs(old)==funcs(new)
assert [ast.dump(n) for n in ast.walk(old) if isinstance(n,ast.Assert)]==[ast.dump(n) for n in ast.walk(new) if isinstance(n,ast.Assert)]
report=json.loads((B/'.cache/p6-main84-failed5-repair2/P6-MAIN84-FAILED5-REPAIR-ARM-router-result.json').read_text(encoding='utf-8'))['summary']['steps']['pytest-B']['report'];assert report['outcomes']=={'failed':2,'passed':3};selectors=[r['id'] for r in report['failures']]
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 current failed5 fixture repair CURRENT'):
        lines[i]='- **P6 current final2 fixture repair CURRENT (ROOT01a187fc / win-naji):** Actualv2662fARM3PASS2FAILcb4f6190/source2230packcleanupheld; prioraff7ARM10PASS retained/exactpassinghelperinputsheld. Final2fail atnewfixtureACCOUNT_ACTIVATE omitted mandatoryswitch_reason; RootaddsONLYSwitchReason.OTHER requiredbyexistingclosedwire/table. Alltestfunctions/asserts/params/payloads/deadlinesASTexact exceptnewfixturehelpercall; no productionguard/schema change/staticchanged1GREEN. NEXTactualONLYfinal2 thencurrentinputs/SAMEreview/gates/factory/P0; no fresh15wholeclaim/whole6OPEN.'
    elif line.startswith('| P6 current ARM failed15 fixture repair |'):
        lines[i]='| P6 current ARM failed15 fixture repair | ROOT01a187fc / win-naji; final2fixtureonly | Original15RED→10PASS+5FAIL→3PASS+2FAILcb4f retained separately. AddmandatoryexistingSwitchReason.OTHER tofixtureonly/alloldtestASTheld/staticGREEN; actualONLY2/nativecurrentinputs/SAMEreview/gates/phaseOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('fixtureaff7ARM10P5F; v2662f7a/failed5nativepending/no productionchange.', 'fixtureaff7ARM10P5F; v2662fARM3P2F; final2mandatorywirefieldfixturefix/no productionchange.')
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*([path] if root==W else []));git(root,'commit','-m','test: supply the mandatory account switch reason in current fixture' if root==W else 'docs: preserve three further Phase6 passes and final two wire fixtures')
head=git(W,'rev-parse','HEAD');(R/'COMMITTED.json').write_text(json.dumps({'head':head,'before':'662f7a72b081db0db318c8ea631de3367c601941','only_helper_change':'ACCOUNT_ACTIVATE requires account_id and switch_reason; add existing OTHER literal','all_old_test_function_and_assertion_AST_exact':True,'production_unchanged':True,'retained3_source_held':True,'selectors':selectors,'native_unrun':True},indent=2),encoding='utf-8');print(head,flush=True)
t=B/'.cache/p6-main84-final2-repair3';subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(t)],check=True)
old5=json.loads((O/'selectors-failed5.json').read_text(encoding='utf-8'));oldsel=[r['selector'] if isinstance(r,dict) else r for r in old5];source=(O/'frozen_failed5_router.py').read_text(encoding='utf-8');a='assert selectors == '+repr(oldsel);assert source.count(a)==1;q=R/'frozen_final2_router.py';q.write_text(source.replace(a,'assert selectors == '+repr(selectors)),encoding='utf-8')
(R/'SELECTORS.json').write_text(json.dumps(selectors),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(q),str(W),str(t),'P6-MAIN84-FINAL2-REPAIR-ARM',*selectors],check=True)
