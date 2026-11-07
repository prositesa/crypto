from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-system-startup-recovery';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/bounded-seed-preparation-v1';F='tests/unit/service/test_system_startup_recovery.py'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert git('rev-parse','HEAD').startswith('1c71a717f')
helper=ast.parse((R/'.cache/integration/repair_root_system_seed_preparation.py').read_text(encoding='utf-8'));values={}
for node in helper.body:
    if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in {'a','b'}:values[node.targets[0].id]=ast.literal_eval(node.value)
original=subprocess.check_output(['git','show','cbeb195ffca7459712ec1d650b9cd0561cf68aee:'+F],cwd=W).decode('utf-8');expected=original.replace(values['a'],values['b'],1).replace('from dataclasses import dataclass, replace\n','from dataclasses import dataclass, replace\nfrom functools import partial\n',1).replace('_HISTORY_ROWS = 20_000\n','_HISTORY_ROWS = 20_000\n_SETUP_BATCH_ROWS = 128\n',1)
assert ast.dump(ast.parse((W/F).read_text(encoding='utf-8')),include_attributes=False)==ast.dump(ast.parse(expected),include_attributes=False)
(Q/'INITIAL_RUFF_FAILURE.log').write_bytes((Q/'STATIC_RUFF.log').read_bytes())
prior_proof=json.loads((Q/'SOURCE_REMEDY_PROOF.json').read_text(encoding='utf-8')) if (Q/'SOURCE_REMEDY_PROOF.json').exists() else None
reuse=prior_proof is not None and prior_proof['test_sha256']==hashlib.sha256((W/F).read_bytes()).hexdigest() and all(x['exit']==0 for x in prior_proof['checks'])
if not reuse:
    run=subprocess.run([str(R/'.venv/Scripts/ruff.exe'),'format',F],cwd=W,capture_output=True,encoding='utf-8');assert run.returncode==0
assert ast.dump(ast.parse((W/F).read_text(encoding='utf-8')),include_attributes=False)==ast.dump(ast.parse(expected),include_attributes=False)
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=prior_proof['checks'] if reuse else []
for name,args in ([] if reuse else [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',F]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',F]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',F])]):
    r=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'FINAL_{name.upper()}.log').write_text(r.stdout+r.stderr,encoding='utf-8');checks.append({'tool':name,'exit':r.returncode});assert r.returncode==0,(name,r.stdout,r.stderr)
proof={'base':'cbeb195ffca7459712ec1d650b9cd0561cf68aee','checks':checks,'test_sha256':hashlib.sha256((W/F).read_bytes()).hexdigest(),'inverse':'Entire originalmodule AST exact after inverseONLY original seeding block/newpartialimport/setupconstant. Formatter wholeASTexact. Every original subject/state/cleanup assertion/native owner retained. All products unchanged.','explicit_fixture_change':'Historical DATA prep now128row originalproducer checked FULLs, notoriginalsingleFULL; no productcommit/native/Rootproof. Same20k IDs/records/methods once, same30sper-call and2s actualsubject.','native_after':'UNRUN; actual samecase afterfreshPG next, intendedblockingcause STILL_UNMEASURED.'}
(Q/'SOURCE_REMEDY_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');header=next(x for x in hf.splitlines() if x.startswith('## Now (current entries only'));marker=header+'\n\n';stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT/E11: Root boundedSYSTEMsetup source repaired128originalrecord checked FULL batches +pending3, all20kdata/methods/30sper-call/2sactualsubject/originalforeign-state-financial-cleanup held. WholemoduleinverseAST exactoutsideexplicitpreparation/import/constant; ALLproduct bytes unchanged. Ruff/format/mypy1GREEN, Rule49samefix, initial103columnRuff failure retainedandformatASTexact. Originalclean cbeb SETUP_TIMEOUT stillRED; actualSYSTEMblockingcause UNMEASURED. FreshPG/current samecase afterrepair next.\n',1)
lines=hf.splitlines();row='| P5 SYSTEM startup recovery | E11 originalsource / Root boundedsetup successor / win-naji | Actualcbeb cleanRED1 setupWriter30s beforetarget retained. Root128record checked FULL setupbatches+pending3 preserve20kdata/originalmethods/per-call30s/subject2s/alloldstateoracles. WholemoduleinverseAST exactoutsidepreparation, allproducts held; Ruff/format/mypy1GREEN, Rule49samefix. FreshdefaultPG +actualsamecase afterrepair pending; originalproductblockingcause UNMEASURED, no phaseacceptance. |';indices=[i for i,x in enumerate(lines) if x.startswith('| P5 SYSTEM startup recovery |')]
if indices:assert len(indices)==1;lines[indices[0]]=row
else:
    idx=next(i for i,x in enumerate(lines) if x.startswith('| Native pre-dispatch read context and audited baseline |'));lines.insert(idx+1,row)
hf='\n'.join(lines)+'\n';assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--',F,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','test: bound original SYSTEM history preparation without changing recovery subject'],['git','push','origin','codex/p5-system-startup-recovery']]:subprocess.run(command,cwd=W,check=True)
proof['head']=git('rev-parse','HEAD');(Q/'SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':proof['head'],'checks':checks,'native_after':'UNRUN'}))
