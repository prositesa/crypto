import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');O=pathlib.Path(__file__).parent;R=O/'lifetime-revision-v2'
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert not git(W,'status','--porcelain');assert git(W,'rev-parse','HEAD')=='9cb7b6741e615205d6d821f89cc0ccd9abd043ab'
ready=R/'SOURCE_READY.json';assert hashlib.sha256(ready.read_bytes()).hexdigest()=='589d692de41f26f6f38cdfe93fa7d7b0c3ce4dd1fe0389fcd782a81bfc3146ba'
git(W,'switch','-c','codex/p5-control-runtime','4b752cd2849df424549c7f05ae7579363296147a')
auth='src/trader/sys/control/authority.py';candidate=B/'.cache/p6-full-closure/p5-e16-authority-lifetime-20261104/files'/auth
def method(text,name):return ast.dump(next(n for n in next(n for n in ast.parse(text).body if isinstance(n,ast.ClassDef) and n.name=='AuthorityState').body if isinstance(n,ast.FunctionDef) and n.name==name))
for name in ('__init__','end_lifetime','live_authorized','lva','venue_authorized','vau'):
    assert method(candidate.read_text(encoding='utf-8'),name)==method((W/auth).read_text(encoding='utf-8'),name),name
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual control owner composition CLAIM'):
        lines[i]='- **P5 E17 actual control owner composition ADOPTION (ROOT01a187fc / win-naji):** SOURCE_READYv2589d/332prestyle. Rootcodex/p5-control-runtime/reusedcleanGoal3WT/9cbrefpreserved; actualdepsRAMlifetime4bARM86PASS5936+fallback9cbARMcausal1PASS2e8c+remaining32PASS160f/sourceheld. RequiredactualAuthorityinit/end/readmethodASTexacttocandidate179303; RootrestoreOR/reentrantgettermechanics qualifiedseparately. Sameactualstore/EJ/Clock/audit/openexistingfallback/AuthorityState; closeRAMbeforefallback/no borrowedownerclose/autogrant/provision/restore. NEXTsourceCAS/static/native/SAMEreview/finalCORE400/gates/actualappbinding+quiescence; no fullphaseclaim.'
    elif line.startswith('| P5 E17 actual control owner composition |'):
        lines[i]='| P5 E17 actual control owner composition | ROOT01a187fc / win-naji; codex/p5-control-runtime | Adoptv2589d onactualRAMend4b/ARM86+fallback9cb/ARM1+32; actualrequiredmethodASTheld. Static/native/SAMEreview/finalSIZE/gates/appbinding+quiescenceOPEN; no newLIVE/provision/restore. |'
    elif line.startswith('- **P5 E16 AuthorityState RAM lifetime-end CURRENT'):
        lines[i]=line.replace('NEXTfrozenLinux+ARM new10/affectedoldauthority/nativecontrol/SAMEreview/', 'ActualARM86PASS5936/full2042packcleanupheld; NEXTx86/SAMEreview/')
    elif line.startswith('| P5 E16 AuthorityState RAM lifetime-end |'):
        lines[i]=line.replace('nativeLinux/ARM unrun/', 'actualARM86PASS5936/fullpackcleanupheld/x86pending/')
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md');git(root,'commit','-m','docs: adopt actual control lifetime composition after native dependency passes')
paths=['src/trader/sys/service/control_runtime.py','tests/unit/service/test_control_runtime.py']
for path in paths:
    p=W/path;assert not p.exists();p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((R/'files'/path).read_bytes())
(O/'ROOT-V2-ADOPTION.json').write_text(json.dumps({'branch':git(W,'branch','--show-current'),'base':git(W,'rev-parse','HEAD'),'required_Authority_methods_AST_exact':True,'original_source_packet_preserved':True,'source_pins':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'static_native_unrun':True},indent=2),encoding='utf-8')
exe=str(B/'.venv/Scripts/python.exe');results={}
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/(name+'-adoption-first.log')).write_bytes(raw);results[name]=r.returncode;(O/'STATIC-ADOPTION-FIRST.json').write_text(json.dumps(results),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:4000],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
