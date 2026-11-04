import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO');O=pathlib.Path(__file__).parent
path='tests/unit/service/test_native_risk_reads.py';exe=str(B/'.venv/Scripts/python.exe');p=W/path;s=p.read_text(encoding='utf-8')
r=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=W,input=s.encode('utf-8'),capture_output=True,check=True);assert ast.dump(ast.parse(s))==ast.dump(ast.parse(r.stdout.decode('utf-8')));p.write_bytes(r.stdout)
results={}
for name,args in [('ruff',['ruff','check','--no-cache',path]),('format',['ruff','format','--no-cache','--check',path]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-nonblocking'),path])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/(name+'-fixture-repair.log')).write_bytes(raw);results[name]=r.returncode;(O/'STATIC-FIXTURE-REPAIR.json').write_text(json.dumps(results),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:2000],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
old=ast.parse(git(W,'show','8bf2e2ee103424e6c41569b533dd5d0e9d9a3439:'+path));new=ast.parse(p.read_text(encoding='utf-8'))
target='test_actual_financial_head_deletion_refuses_old_ram_snapshot'
def tests(tree):return {n.name:ast.dump(n) for n in tree.body if isinstance(n,ast.FunctionDef) and n.name!=target}
assert tests(old)==tests(new)
def assertions(tree):return [ast.dump(n) for n in ast.walk(tree) if isinstance(n,ast.Assert)]
assert assertions(old)==assertions(new)
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual native risk read source CANDIDATE'):
        lines[i]='- **P5 E17 actual native risk read source CURRENT (ROOT01a187fc / win-naji):** Originald1a x86432P2F/raw6e326338 held: SQLboundary and deletionfixture append-onlyrefusal beforeintendedcorruption. SQLtranslation+capturednativewait/preIOguard+nonblockingroot/digest fixed; actualbaselineARM1FAILb4cf76 thenSAMEcaseARM1PASS7e5b9a/fullpackcleanupheld. Roottestsetup nowexplicitDROPonlydisposableDBdelete-trigger beforeoriginalDELETE; ALLassertions/otherfunctionsheld/no productionmigrationchange. Static4GREEN+changedtest3GREEN; NEXTcurrentremainingmodule/imports/tripwires native/finalSIZE/SAMEreview/gates/servicebinding; no phaseacceptance.'
    elif line.startswith('| P5 E17 actual native risk read source |'):
        lines[i]='| P5 E17 actual native risk read source | ROOT01a187fc / win-naji; source8bf + deletionfixture companion | Original432P2F6e32 retained; baselineARM1FAILb4cf→repairARM1PASS7e5b/currentpackheld. FixedSQL/wait/lock and explicitdisposablecorruptionsetup/allassertsheld/staticGREEN. Remainingnative/review/SIZE/gates/servicebindingOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line+' NativeRiskReadoriginal432P2F6e32held/lockrepairARM1PASS7e5b/currentremainingnativeNEXT; AuthorityRAMendARM86PASS5936.'
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*([path] if root==W else []));git(root,'commit','-m','test: reach real financial head corruption beyond its append only fence' if root==W else 'docs: preserve risk read first failures and native lock repair')
proof={'head':git(W,'rev-parse','HEAD'),'prior_source':'8bf2e2ee103424e6c41569b533dd5d0e9d9a3439','only_nonprocedural_change':path,'all_assertions_AST_exact':True,'all_other_function_AST_exact':True,'fixture_added':'DROP only disposable test DB risk_publication_no_delete trigger before same original DELETE; actual old fence refusal preserved','production_migrations_unchanged':True,'whole_phase_closed':False};(O/'DELETION-FIXTURE-COMPANION-PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
t=B/'.cache/p5-native-risk-read-nonblocking-fixture2';wrapper=B/'.cache/p6-full-closure/frozen_native.py';subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'freeze',str(W),str(t)],check=True)
nodes=ast.parse((t/'source'/path).read_text(encoding='utf-8')).body
selectors=[path+'::'+n.name for n in nodes if isinstance(n,ast.FunctionDef) and n.name.startswith('test_') and n.name!='test_real_busy_publication_lock_never_outlives_the_registered_read_wait']+['tests/architecture/test_import_contracts.py','tests/architecture/test_tripwires.py']
(O/'CURRENT-REMAINING-SELECTORS.json').write_text(json.dumps(selectors,indent=2),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_router_capture.py'),str(W),str(t),'P5-NATIVE-RISK-READ-REMAINING-ARM',*selectors],check=True)
