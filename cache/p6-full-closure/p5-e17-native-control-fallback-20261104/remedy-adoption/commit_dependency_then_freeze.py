import hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');O=pathlib.Path(__file__).parent
W2=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO');W3=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
def git(root,*args,check=True):return subprocess.run(['git','-C',str(root),*args],check=check,capture_output=True).stdout.decode('utf-8').strip()
proof=json.loads((O/'CAUSAL-CONSOLIDATION-PROOF.json').read_text(encoding='utf-8'));assert proof['same_causal_test_function_AST_except_exact_Storage_annotation_alias']
st=json.loads((O/'STATIC-SECOND.json').read_text(encoding='utf-8'));assert all(st['goal2-'+n]['exit']==0 for n in ('ruff','format','mypy'))
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 control companion custody CLAIM'):
        lines[i]='- **P5 E17 control companion custody CURRENT (ROOT01a187fc / win-naji):** Actualcausal41f38 baseline1FAIL/rawd5de atrestoreTrue; Rootadopted051d remedy heldHEAD_RDWR+same-width poison fsync BEFORETEMP, alloldidentity/flock/deadline guards retained. Goal2fullprojectstatic3GREEN; oldstaticstops retained. Nativeafterunrun/finalactualSIZE_HELDuntildepsmain/SAMEreview/fullgates/ownercompositionOPEN; initialzero-write/presyncpowerloss durability limits explicit.'
    elif line.startswith('- **P5 E17 reducing-note lifecycle causal BASELINE'):
        lines[i]='- **P5 E17 reducing-note lifecycle REMEDY WIP (ROOT01a187fc / win-naji):** Genuinebaseline41f38/newONE1FAILrawd5de atrestoreTrue/sourceZIPimageheld. Separate051d adoptedafterRED; original44cases+samecausalbody consolidated/typealias399source+tests/finalactualSIZE_HELD. StaticRuff+formatGREEN; firstmypyattrpoisonRED solely pendingGoal2dependency merge, no readiness. NEXTmergeactualGoal2/recheckstrictstatic/freeze/samecausalONE/nativeaffected/SAMEreview/fullgates/realownercomposition; allinitialwrite/fsynclimitsheld.'
    elif line.startswith('| P5 E17 control companion custody |'):
        lines[i]='| P5 E17 control companion custody | ROOT01a187fc / win-naji; codex/p5-control-fallback-files | Causalbaseline1FAILd5de then051dpoison-before-TEMP adopted/static3GREEN. Nativeafter/finalSIZE/SAMEreview/gates/ownercompositionOPEN; no all-writefailure durability claim. |'
    elif line.startswith('| P5 E17 reducing-note lifecycle |'):
        lines[i]='| P5 E17 reducing-note lifecycle | ROOT01a187fc / win-naji; codex/p5-control-fallback WIP | Baseline1FAILd5de held; repairafterRED/44old+samecausal1/399precoord. PendingactualGoal2poisondependency firstmypyRED; merge+static+nativecausal next; finalSIZE/gates/review/actualownerOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('ControlcodecGoal1ARM767PASS/x8698167RUNNING','ControlcodecGoal1current767PASSeach472499+6e1a/sourceheld').replace('lifecyclefirstTEMPfindingOPEN/static3GREEN/explicitUNFIXEDcausalbaselineNEXT/remedy051dNOTadopted','lifecycleactualbaseline1FAILd5de/remedy051dadoptedAFTERRED/Goal2static3GREEN/Goal3dependency+nativeNEXT')
new='\n'.join(lines)+'\n'
for root in (W2,B):
    (root/'docs/HANDOFF.md').write_bytes(new.encode('utf-8'))
    git(root,'add','docs/HANDOFF.md',*(['src/trader/sys/service/control_fallback_files.py'] if root==W2 else []))
    git(root,'commit','-m','fix: poison held control anchor before temporary allocation' if root==W2 else 'docs: preserve causal void failure and record bounded poison repair')
(W3/'docs/HANDOFF.md').write_bytes(new.encode('utf-8'))
git(W3,'rm','tests/unit/service/test_control_fallback_temp_failure.py')
git(W3,'add','src/trader/sys/service/control_fallback.py','tests/unit/service/test_control_fallback.py','docs/HANDOFF.md')
git(W3,'commit','-m','fix: preserve reducing note failure before commit allocation')
git(W3,'merge','--no-commit','--no-ff','codex/p5-control-fallback-files',check=False)
conflicts=git(W3,'diff','--name-only','--diff-filter=U').splitlines();assert set(conflicts)<={'docs/HANDOFF.md'},conflicts
if conflicts:
    for stage in (1,2,3):(O/f'dependency-HANDOFF-stage{stage}.md').write_text(git(W3,'show',f':{stage}:docs/HANDOFF.md'),encoding='utf-8')
(W3/'docs/HANDOFF.md').write_bytes(new.encode('utf-8'));git(W3,'add','docs/HANDOFF.md');git(W3,'commit','-m','Merge actual poison custody dependency before native repair proof')
paths=['src/trader/sys/service/control_fallback.py','tests/unit/service/test_control_fallback.py']
exe=str(B/'.venv/Scripts/python.exe');r=subprocess.run([exe,'-I','-B','-m','mypy','--strict','--no-incremental','--cache-dir',str(O/'goal3-mypy'),*paths],cwd=W3,capture_output=True)
(O/'goal3-mypy-actual-dependency.log').write_bytes(r.stdout+r.stderr)
print('actual dependency mypy',r.returncode,(r.stdout+r.stderr).decode('utf-8',errors='replace'),flush=True);assert r.returncode==0
head=git(W3,'rev-parse','HEAD');(O/'REMEDY-COMMITTED.json').write_text(json.dumps({'goal2_head':git(W2,'rev-parse','HEAD'),'goal3_head':head,'baseline_failure_held':True,'causal_body_exact':True,'goal3_source_tests_lines':sum(len((W3/p).read_text(encoding='utf-8').splitlines()) for p in paths),'mypy_actual_dependency_exit':r.returncode,'native_after_unrun':True,'final_actual_SIZE_HELD':True},indent=2),encoding='utf-8')
t=B/'.cache/p5-control-void-remedy1';wrapper=B/'.cache/p6-full-closure/frozen_native.py'
subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'freeze',str(W3),str(t)],check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'pytest',str(t),'P5-CONTROL-VOID-CAUSAL-REPAIR','B','tests/unit/service/test_control_fallback.py::test_first_temp_allocation_failure_cannot_revive_actual_voided_authority'],check=True)
