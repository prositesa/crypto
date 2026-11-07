from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-image-fixtures'
F='tests/unit/deploy/test_brain_clock_observer_lifecycle.py';S='deploy/router/supervisor.py'
g=lambda *a:subprocess.check_output(['git',*a],cwd=W).decode('utf-8').strip()
BASE=g('rev-parse','HEAD');assert BASE=='2cef21e509ba92f7cfd27c24cbe4482d1b929ead' and not g('status','--porcelain')
old=(W/F).read_text(encoding='utf-8');kernel=subprocess.check_output(['git','show',f'{BASE}:{S}'],cwd=W).decode('utf-8')
kt=ast.parse(kernel);cls=next(n for n in kt.body if isinstance(n,ast.ClassDef) and n.name=='Supervisor');ctor=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__');callee=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_reap_known_children')
assignment=[n for n in ast.walk(ctor) if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Attribute) and n.target.attr=='_source_migration']
assert len(assignment)==1 and isinstance(assignment[0].value,ast.Constant) and assignment[0].value.value is None
fixture=next(n for n in ast.parse(old).body if isinstance(n,ast.FunctionDef) and n.name=='_synthetic_reaper')
assert 'object.__new__(kernel.Supervisor)' in ast.unparse(fixture) and '_source_migration' not in ast.unparse(fixture)
assert '_source_migration' in ast.unparse(callee)
cause={'grade':'ACTUAL_NATIVE_ATTRIBUTEERROR_PLUS_EXACT_ORIGINAL_CTOR_AND_UNDERCONSTRUCTED_DATA_FIXTURE_AST','source':BASE,'fixture_ast_sha256':hashlib.sha256(ast.dump(fixture,include_attributes=False).encode()).hexdigest(),'constructor_initialization':ast.unparse(assignment[0]),'actual_callee':'Supervisor._reap_helper_group -> _reap_known_children accesses missing _source_migration before scheduling assertions','original_native_ids':['test_held_leader_is_last_and_unrelated_ready_exit_still_progresses','test_denied_census_holds_admission_but_does_not_starve_known_exit'],'original_native_error':"AttributeError: Supervisor has no attribute _source_migration",'remedy':'Set actual original constructor defaultNone ONLY in declared synthetic scheduling fixture; never in product fallback/getattr. No native/Root/process authority proof from DATA.'}
(Q/'REAPER_FIXTURE_MEASURED_CAUSE.json').write_text(json.dumps(cause,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
hp=W/'docs/HANDOFF.md';ho=hp.read_bytes();hf=ho.decode('utf-8');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1;stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: CLAIM BEFORE EDIT exact _synthetic_reaper in test_brain_clock_observer_lifecycle ONLY. Actual originalSupervisor ctor initializes_source_migration=None, underconstructedDATAfixture bypassesctor andomitsfield; native2AttributeError before scheduling subject. Add original defaultNone to thisfixture, no product/getattr fallback/expectedassertion changes. ExistingRule47covers explicitupstreamDATA input, nativeafterUNRUN/Root0.\n',1)
assert hp.read_bytes()==ho;hp.write_text(hf,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim measured reaper fixture constructor input repair'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
anchor='    owner.services = {"sshd": ordinary}\n    owner._installation_run = None\n';replacement=anchor+'    owner._source_migration = None\n';assert old.count(anchor)==1
new=old.replace(anchor,replacement,1);assert ast.dump(ast.parse(new.replace(replacement,anchor,1)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
(W/F).write_text(new,encoding='utf-8',newline='\n')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',F]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',F]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',F])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'REAPER_FIXTURE_{name.upper()}.log').write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'tool':name,'exit':run.returncode});assert run.returncode==0,(name,run.stdout,run.stderr)
proof={'base':BASE,'new_test_sha256':hashlib.sha256((W/F).read_bytes()).hexdigest(),'inverse':'Whole module ASTexact after inverseONE new original-default field in synthetichelper; every originaltestfunction/assertion exact, allproduct bytes unchanged','statics':checks,'native':'Actual failed2afterUNRUN; no native/permission/Root claim','rule':'47 explicit unitfixture input, no new defect class'}
(Q/'REAPER_FIXTURE_SOURCE_PROOF.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
hp=W/'docs/HANDOFF.md';ho=hp.read_bytes();hf=ho.decode('utf-8');hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root clockobserver2 fixture source repairedONE actualdefault_source_migration=None, inversewholemoduleAST exact/alloracles/product unchanged. CurrentRuff/format/mypy1GREEN, nativeafterUNRUN; measurednativeerror/ctorAST proof andsource proof inroot-image-fixtures/REAPER_FIXTURE_SOURCE_PROOF.json. Rule47 unitDATA notnativeauthority.\n',1)
row='| TRAIN7 reaper scheduling fixture repair | Root01a187fc / win-naji / SAME142 | Actual2nativeAttributeError traced to synthetic object.__new__ fixture missing realctor _source_migration=None. AddedONE originaldefault in fixture only, wholemoduleinverseAST/alloldoracles/product held; currentRuff/format/mypy1GREEN. Native2after/currentPG/affected/fulltrain acceptance pending, no productgetattr relaxation, Rule47sameclass. |'
lines=hf.splitlines();at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'));lines.insert(at+1,row);hf='\n'.join(lines)+'\n';assert hp.read_bytes()==ho;hp.write_text(hf,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--',F,'docs/HANDOFF.md'],['git','commit','-m','test: initialize original migration state in synthetic reaper fixture'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
print(json.dumps({'head':g('rev-parse','HEAD'),'checks':checks,'native':'UNRUN'}))
