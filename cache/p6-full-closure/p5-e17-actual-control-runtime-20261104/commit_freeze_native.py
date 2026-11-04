import hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');O=pathlib.Path(__file__).parent
assert json.loads((O/'STATIC-ADOPTION-FOURTH.json').read_text(encoding='utf-8'))=={'ruff':0,'format':0,'mypy':0}
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
paths=['src/trader/sys/service/control_runtime.py','tests/unit/service/test_control_runtime.py']
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual control owner composition ADOPTION'):
        lines[i]='- **P5 E17 actual control owner composition CURRENT (ROOT01a187fc / win-naji):** Adoptedv2589d onactualRAM4b/86PASSeach+fallback9cb/causal1+remaining32PASSeach/sourceheld. SameactualStore/EJ/Clock/registeredbudget/Writer/audit/fallback/AuthorityState; closeendsRAMbeforeownedfallback/neverborrowedowners. Rootproductionasserts→explicitclosedfailure; samebefore/afterLVA+livebooltupleoracles retainbothchecks; custodyrenameFileNotFoundErrorstronger; Clock|NoneannotationhonestlyretainsmandatoryNone-refusal. Static3GREEN; initialstyle/mypyfalse-narrowfailurespreserved. NEXTfrozennew10+imports/tripwire native/SAMEintegratedreview/finalactualCORE400/gates/actualappbinding+quiescence; no fullE17phaseclaim.'
    elif line.startswith('| P5 E17 actual control owner composition |'):
        lines[i]='| P5 E17 actual control owner composition | ROOT01a187fc / win-naji; codex/p5-control-runtime | Actualownercompositionv2589d+Rootguard/oraclemechanics/static3GREEN/actualdepspairednativeheld. Newnative10+architecture/SAMEreview/finalSIZE/gates/appbinding+quiescenceOPEN. No autoLIVE/provision/restore. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line+' ActualControlRuntimeadopted/static3GREEN/newnative+architectureNEXT.'
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','feat: compose the actual native control authority lifetime' if root==W else 'docs: record actual control owner static qualification')
size=sum(len((W/p).read_text(encoding='utf-8').splitlines()) for p in paths);assert size<=400,size
head=git(W,'rev-parse','HEAD');(O/'ROOT-COMMITTED.json').write_text(json.dumps({'head':head,'source_tests_lines':size,'source_pins':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'static3_GREEN':True,'native_unrun':True,'final_actual_SIZE_HELD_until_dependencies_main':True,'phase_closed':False},indent=2),encoding='utf-8');print(head,size,flush=True)
t=B/'.cache/p5-control-runtime-first1';wrapper=B/'.cache/p6-full-closure/frozen_native.py';subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'freeze',str(W),str(t)],check=True)
selectors=['tests/unit/service/test_control_runtime.py','tests/architecture/test_import_contracts.py','tests/architecture/test_tripwires.py'];(O/'NATIVE-SELECTORS.json').write_text(json.dumps(selectors,indent=2),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'pytest',str(t),'P5-CONTROL-RUNTIME-FIRST-X86','B',*selectors],check=True)
