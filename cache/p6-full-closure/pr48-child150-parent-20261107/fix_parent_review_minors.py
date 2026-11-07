from pathlib import Path
from datetime import datetime,timezone,timedelta
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';Q=Path(__file__).parent
def run(a):return subprocess.check_output(a,cwd=W,text=True,encoding='utf-8').strip()
assert not run(['git','status','--porcelain'])
base=run(['git','rev-parse','HEAD']);assert base=='bb109b6f4cfa3a1582ad1748b202e85ab674ba1d'
p=W/'tests/unit/deploy/test_brain_version_startup.py';t=p.read_text(encoding='utf-8');old='owner.resolve(_version(kind="STATUS", model="sonnet"))';assert t.count(old)==1
p.write_text(t.replace(old,'owner.resolve(_version(kind="STATUS", model="sonnet", timeout_ms=5000))',1),encoding='utf-8',newline='\n')
p=W/'tests/unit/deploy/test_brain_root_policy.py';t=p.read_text(encoding='utf-8');old='''    with pytest.raises(helper.HelperError):
        loaded.resolve(b'{"helper_mode":"LOGIN","provider":"claude_cli","timeout_ms":1}')''';assert t.count(old)==1
new=old+'''
    with pytest.raises(helper.HelperError, match="invalid account request fields"):
        loaded.resolve(_table_request("LOGIN", timeout_ms=1))'''
p.write_text(t.replace(old,new,1),encoding='utf-8',newline='\n')
files=['scripts/linux_gate.py','scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_linux_gate.py'];proof=[]
for f in files:
 p=W/f;before=p.read_bytes();canonical=subprocess.check_output(['git','show','ebb2840e7:'+f],cwd=W)
 assert ast.dump(ast.parse(before.decode('utf-8')),include_attributes=False)==ast.dump(ast.parse(canonical.decode('utf-8')),include_attributes=False),f
 p.write_bytes(canonical);proof.append({'path':f,'source':'ebb2840e7f0b80f9b352d1b9a465d28466395c1c','old_sha256':hashlib.sha256(before).hexdigest(),'current_sha256':hashlib.sha256(canonical).hexdigest(),'all_ast_exact':True})
p=W/'AGENTS.md';prior=p.read_bytes();t=prior.decode('utf-8');line=next(x for x in t.splitlines(keepends=True) if x.startswith('- Fixture API evolution (Root'))
t=t.replace(line+'\n','',1)
rule='- Refusal controls (Root, 2026-11-07): start with the complete currently valid request, including mandatory budgets and account/context selectors, then change only the field being refused. Preserve the valid control that reaches the intended boundary, so an earlier missing-field or unbound-owner refusal cannot make the test pass.\n\n'
anchor='## 5. Before you stop';assert t.count(anchor)==1;t=t.replace(anchor,rule+anchor,1)
assert p.read_bytes()==prior;p.write_text(t,encoding='utf-8',newline='\n')
results=[];paths=['tests/unit/deploy/test_brain_root_policy.py','tests/unit/deploy/test_brain_version_startup.py']
for argv in [[str(R/'.venv/Scripts/ruff.exe'),'check',*paths],[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*paths],[str(R/'.venv/Scripts/mypy.exe'),'--strict',*paths]]:
 c=subprocess.run(argv,cwd=W,text=True,encoding='utf-8',capture_output=True);results.append({'argv':argv,'exit':c.returncode,'output':c.stdout+c.stderr});(Q/'MINOR_FIX_STATICS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8');print(c.stdout,c.stderr)
 if c.returncode:raise SystemExit(c.returncode)
body='Claude single parent-delta review ACCEPT_WITH_FIXES (0 blocker/major/medium); fourMINORs corrected: STATUS model-negative now includes validmandatory5000timeout, LOGIN timeoutnegative now ALSO carries validv2boundcontext and exactfieldrefusal, threegatefiles now byte-exact reviewedPR148ebb2840e7 with fullASTunchanged, duplicate oldFixtureAPI rule removed because mainlesson16 alreadykeepsit. Added samefix valid-base/one-field refusal rule. Existing originalnative14 remainsqualified on02c; no fresh14/replay. Only TWO changed originalcase nodes will run on currentimmutable successor; allotheroldtests/productAST exact exceptdeclarativecomments/sourcebytes alreadyPR148. Source/negative-control fix statics2GREEN, native2UNRUN. WholePR48batch/ARM/pin witnesses/childresiduals/fullgates/release/full5/6 OPEN.'
p=W/'docs/HANDOFF.md';prior=p.read_bytes();t=prior.decode('utf-8');lines=t.splitlines()
for i,line in enumerate(lines):
 if line.startswith('- **ROOT child150 parent integration CURRENT:'):lines[i]='- **ROOT child150 parent integration CURRENT:** '+body
 if line.startswith('| PR48 child150 parent integration |'):lines[i]='| PR48 child150 parent integration | Root01a187fc / win-naji | '+body+' |'
assert p.read_bytes()==prior;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(Q/'MINOR_REVIEW_PROOF.json').write_text(json.dumps({'base':base,'review':'Claude 85437152 actual HF12:10 ACCEPT_WITH_FIXES','status':'SOURCE_FIXED_NATIVE2_UNRUN','gate_exact_bytes_proof':proof,'retained_native14':'f3dd8dc58aedc06f075727a4c841008e16cafa74cfdf723f272de227e322d42f','no_other14_replay':True},indent=2)+'\n',encoding='utf-8')
for a in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md',*files,*paths],['git','commit','-m','test: make parent refusal controls reach their intended boundary'],['git','push','origin','claude/p6-attestd-runkinds']]:subprocess.run(a,cwd=W,check=True)
head=run(['git','rev-parse','HEAD']);assert run(['git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds']).split()[0]==head
print(head)
