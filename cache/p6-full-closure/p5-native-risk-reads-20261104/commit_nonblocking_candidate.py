import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO');O=pathlib.Path(__file__).parent
assert json.loads((O/'STATIC-NONBLOCKING.json').read_text(encoding='utf-8'))=={'ruff':0,'format':0,'mypy':0}
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert git(W,'branch','--show-current')=='codex/p5-native-risk-reads-nonblocking'
path='src/trader/risk/durable_repository.py';old=ast.parse(git(W,'show','9397474c91b3b95b9ce6547ce2c2c3f9c2eaadb5:'+path));new=ast.parse((W/path).read_text(encoding='utf-8'))
def methods(parsed):return {n.name:ast.dump(n) for n in next(n for n in parsed.body if isinstance(n,ast.ClassDef) and n.name=='DurableRiskRepository').body if isinstance(n,ast.FunctionDef)}
before,after=methods(old),methods(new);assert all(after[n]==v for n,v in before.items());assert set(after)-set(before)=={'try_read_states','digest_is_current'}
for parsed in (old,new):
    cls=next(n for n in parsed.body if isinstance(n,ast.ClassDef) and n.name=='DurableRiskRepository');cls.body=[n for n in cls.body if not isinstance(n,ast.FunctionDef) or n.name not in {'try_read_states','digest_is_current'}]
assert ast.dump(old)==ast.dump(new)
paths=[path,'src/trader/store/repos/risk_publication.py','src/trader/sys/service/native_risk_reads.py','tests/unit/service/test_native_risk_reads.py']
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual native risk read source LOCK BASELINE'):
        lines[i]='- **P5 E17 actual native risk read source CANDIDATE (ROOT01a187fc / win-naji):** Originald1a/2037ZIPdeae known3MAJOR/SAMEa330/native49041queued preserved. SQLStoretranslation+capturednativewait/preIOdriftguard fixed; baseline939/2037ZIP99e/newactualheld-Lockcausalcase UNRUN remainscleanproject-statusWT. Parallelcandidatecodex/p5-native-risk-reads-nonblocking/reusedGoal2WT implements acquire(False) root+digest snapshot and finalnonblockingdigestcheck; ALLoldDurableRiskRepository/globalASTexact/new2readonlymethods/no financialstateorlimitwrite/static4GREEN. No acceptancebeforebaseline+repairnative; finalSIZE/SAMEreview/gates/actualservicebindingOPEN.'
    elif line.startswith('| P5 E17 actual native risk read source |'):
        lines[i]='| P5 E17 actual native risk read source | ROOT01a187fc / win-naji; baseline939 + nonblockingcandidate | Original3MAJORa330held; SQL+waitrepairs/new2nonblockingnativeobservers/static4GREEN/alloldrepoASTexact. BaselinecausalONE UNRUN/repairnative/SIZE/SAMEreview/gates/servicebindingOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('NativeRiskReadnewsource/static3GREEN/SQL+waitrepairs; blockingLockcausalbaselineOPEN.', 'NativeRiskReadbaseline939held/nativeUNRUN/nonblockingcandidate static4GREEN/actualcausal+repairNEXT.')
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','fix: observe native financial state without waiting on publication' if root==W else 'docs: retain risk lock baseline and record nonblocking candidate')
head=git(W,'rev-parse','HEAD');proof={'head':head,'baseline':'9397474c91b3b95b9ce6547ce2c2c3f9c2eaadb5','old_durable_repository_methods_and_global_AST_exact':True,'only_new_methods':['try_read_states','digest_is_current'],'static':json.loads((O/'STATIC-NONBLOCKING.json').read_text(encoding='utf-8')),'source_pins':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'baseline_and_repair_native_unrun':True,'merge_ready':False,'final_actual_SIZE_HELD':True}
(O/'NONBLOCKING-CANDIDATE-COMMITTED.json').write_text(json.dumps(proof,indent=2),encoding='utf-8');print(json.dumps(proof),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(B/'.cache/p5-native-risk-read-nonblocking1')],check=True)
