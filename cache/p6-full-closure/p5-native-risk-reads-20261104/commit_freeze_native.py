import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/project-status-remaining-dd262f';O=pathlib.Path(__file__).parent
paths=['src/trader/store/repos/risk_publication.py','src/trader/sys/service/native_risk_reads.py','tests/unit/service/test_native_risk_reads.py'];exe=str(B/'.venv/Scripts/python.exe');result={}
for path in paths:
    p=W/path;s=p.read_text(encoding='utf-8');r=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=W,input=s.encode('utf-8'),capture_output=True,check=True)
    assert ast.dump(ast.parse(s))==ast.dump(ast.parse(r.stdout.decode('utf-8')));p.write_bytes(r.stdout)
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr
    (O/(name+'-final2.log')).write_bytes(raw);result[name]={'exit':r.returncode,'sha256':hashlib.sha256(raw).hexdigest()}
    (O/'STATIC-FINAL2.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:2500],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
old=git(W,'show','HEAD:src/trader/store/repos/risk_publication.py');new=(W/paths[0]).read_text(encoding='utf-8')
def members(text):
    parsed=ast.parse(text);cls=next(n for n in parsed.body if isinstance(n,ast.ClassDef) and n.name=='RiskPublicationRepository');return {n.name:ast.dump(n) for n in cls.body if isinstance(n,ast.FunctionDef)}
before=members(old);after=members(new);assert all(after[n]==value for n,value in before.items());assert set(after)-set(before)=={'observe_head'}
text=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual native risk read source CLAIM'):
        lines[i]='- **P5 E17 actual native risk read source CURRENT (ROOT01a187fc / win-naji):** ActualDurableRiskPublication+SAMEExecutionStoreRuntime/writer/nativefinancialstore/Clock pinned; detachedLIVE snapshot/currentverifiedhead/remainingregisteredwait/no writes or newlimits. Addedonlyboundedobserve_head; everyoldRiskPublicationRepositorymethodASTexact. Newnativeintegrationcases cover closed/foreign/swapped actualwriter/equaldigest/changedclock/removedhead/realqueuetimeout/no-write; static3GREEN. NEXTnativefirst/finalCORE400/SAMEreview/gates/actualservicebinding; no readiness/phaseclaim.'
    elif line.startswith('| P5 E17 actual native risk read source |'):
        lines[i]='| P5 E17 actual native risk read source | ROOT01a187fc / win-naji; codex/p5-native-risk-reads | Actualnativepublishedstates/sharedwriter/boundedverifiedhead/no writes; oldrepositoryASTheld/static3GREEN. Nativefirst/finalSIZE/SAMEreview/gates/actualservicebindingOPEN. |'
new='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(new.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','feat: observe actual native risk states under the service wait budget' if root==W else 'docs: record actual native risk read implementation and static checks')
proof={'head':git(W,'rev-parse','HEAD'),'only_new_existing_repository_method':'observe_head','all_old_repository_method_AST_exact':True,'source_pins':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'static':result,'native_unrun':True,'final_actual_SIZE_HELD':True,'phase_closed':False}
(O/'SOURCE-COMMITTED.json').write_text(json.dumps(proof,indent=2),encoding='utf-8');print(json.dumps(proof),flush=True)
t=B/'.cache/p5-native-risk-reads-first1';wrapper=B/'.cache/p6-full-closure/frozen_native.py'
subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'freeze',str(W),str(t)],check=True)
selectors=['tests/unit/service/test_native_risk_reads.py','tests/unit/service/test_admin_risk_status.py','tests/architecture/test_import_contracts.py','tests/architecture/test_tripwires.py']
(O/'NATIVE-SELECTORS.json').write_text(json.dumps(selectors,indent=2),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'pytest',str(t),'P5-NATIVE-RISK-READS-FIRST','B',*selectors],check=True)
