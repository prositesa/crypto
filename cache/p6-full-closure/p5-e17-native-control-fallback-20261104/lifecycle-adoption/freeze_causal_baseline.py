import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO')
W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
O=pathlib.Path(__file__).parent
paths=['src/trader/sys/service/control_fallback.py','tests/unit/service/test_control_fallback.py','tests/unit/service/test_control_fallback_temp_failure.py']
exe=str(B/'.venv/Scripts/python.exe')
result={}
for path in paths:
    p=W/path;s=p.read_text(encoding='utf-8')
    c=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],input=s.encode('utf-8'),cwd=W,capture_output=True,check=True)
    assert ast.dump(ast.parse(s))==ast.dump(ast.parse(c.stdout.decode('utf-8')))
    p.write_bytes(c.stdout)
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    c=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True)
    raw=c.stdout+c.stderr;(O/f'{name}-final.log').write_bytes(raw)
    result[name]={'exit':c.returncode,'sha256':hashlib.sha256(raw).hexdigest()}
    (O/'STATIC-FINAL.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(name,c.returncode,raw.decode('utf-8',errors='replace')[:1500],flush=True)
    if c.returncode:raise SystemExit(c.returncode)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert git(W,'branch','--show-current')=='codex/p5-control-fallback'
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 reducing-note lifecycle causal baseline CLAIM'):
        lines[i]='- **P5 E17 reducing-note lifecycle causal BASELINE (ROOT01a187fc / win-naji):** OriginalGoal3+NEWfirstTEMPfailuretest adopted; currentRuff/format/strictmypy3GREEN mechanicalguards/allassertionsretained. KnownMAJOR P5-E17-FALLBACK-01 remainsUNFIXED; explicitfailure-recordbaseline/notready. Remedy051d separatecacheNOTadopted. NEXTfrozenONEcausalnativecase on originalFiles/Flow beforeafter; finalSIZE/native/fullgates/review/actualownercompositionOPEN.'
    elif line.startswith('| P5 E17 reducing-note lifecycle'):
        lines[i]='| P5 E17 reducing-note lifecycle | ROOT01a187fc / win-naji; codex/p5-control-fallback BASELINE | Static3GREEN/originalbugUNFIXED/newcausaltest only next. FirstTEMPfailureMAJOROPEN; remedy051d separateNOTadopted; no readiness/finalSIZE/native/fullgates/review/actualownerclaim. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('lifecyclefirstTEMPfailurefindingOPEN/causalrepairauthoractive','lifecyclefirstTEMPfindingOPEN/static3GREEN/explicitUNFIXEDcausalbaselineNEXT/remedy051dNOTadopted')
new='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_text(new,encoding='utf-8')
    git(root,'add','docs/HANDOFF.md',*(paths if root==W else []))
    git(root,'commit','-m','test: preserve unfixed first allocation void failure causal baseline' if root==W else 'docs: record unfixed reducing note causal baseline')
head=git(W,'rev-parse','HEAD')
(O/'BASELINE-COMMITTED.json').write_text(json.dumps({'head':head,'known_major_unfixed':True,'remedy_adopted':False,'files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'static':result,'native_unrun':True},indent=2),encoding='utf-8')
target=B/'.cache/p5-control-void-causal-baseline1'
subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(target)],check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(target),'P5-CONTROL-VOID-CAUSAL-BASELINE','B','tests/unit/service/test_control_fallback_temp_failure.py::test_first_temp_allocation_failure_cannot_revive_actual_voided_authority'],check=True)
