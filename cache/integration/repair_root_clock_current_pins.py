from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-clock';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-clock-v1';files=['tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_status_cancel_native.py','src/trader_domain/brain_specs.py','tests/unit/brain/test_specs.py']
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base=git('rev-parse','HEAD');assert base=='161a5e1ad6843e336bf3bfcadf2855e535dac935' and not git('status','--porcelain')
pg=json.loads((Q/'PAPER_CLOCK_CURRENT_DEFAULT_PREGATE_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==1 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
old={f:(W/f).read_text(encoding='utf-8') for f in files};new=dict(old);changes=[];suppliers={}
for f in files[:2]:
    mappings=[]
    for node in ast.walk(ast.parse(old[f])):
        if isinstance(node,ast.Dict):
            for key,value in zip(node.keys,node.values,strict=True):
                if isinstance(key,ast.Constant) and isinstance(key.value,str) and key.value in {'brain_spawn_helper.py','brain_root_policy.py','brain_account_homes.py','supervisor.py'} and isinstance(value,ast.Constant) and isinstance(value.value,str) and len(value.value)==64:
                    path='deploy/router/'+key.value;raw=subprocess.check_output(['git','show',base+':'+path],cwd=W);actual=hashlib.sha256(raw).hexdigest();suppliers[path]=actual
                    if value.value!=actual:mappings.append((value.value,actual,path))
    assert len(mappings)==3
    for previous,actual,path in mappings:
        assert new[f].count(previous)==1;new[f]=new[f].replace(previous,actual,1);changes.append({'consumer':f,'supplier':path,'old':previous,'new':actual})
f=files[0];kernel=next(n for n in ast.parse(old[f]).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_KERNEL_SHA' for t in n.targets));previous=ast.literal_eval(kernel.value);path='deploy/router/supervisor.py';actual=hashlib.sha256(subprocess.check_output(['git','show',base+':'+path],cwd=W)).hexdigest();assert previous!=actual and new[f].count(previous)==1;new[f]=new[f].replace(previous,actual,1);changes.append({'consumer':f,'supplier':path,'old':previous,'new':actual});suppliers[path]=actual
(Q/'PIN_SELECTOR_PREPARATION_REFUSAL.json').write_text(json.dumps({'grade':'AST_PREPARATION_REFUSAL_BEFORE_ANY_PROJECT_WRITE','cause':'Actual Supervisor pin is separate top-level _KERNEL_SHA, not entry in _PINS. Original expect4dictionaryentries refused before edits; actual ASTqualifies3+1 relay,3status,2decider literals.'},indent=2)+'\n',encoding='utf-8')
deciders='src/trader_safebox/attestd/data/deciders.toml';raw=subprocess.check_output(['git','show',base+':'+deciders],cwd=W);actual=hashlib.sha256(raw).hexdigest();assert actual=='2a1aa0e138e839eb52856717dd4fa5774e5dd561755e700360b61e6405cbff58';suppliers[deciders]=actual
for f in files[2:]:
    stale=[node.value for node in ast.walk(ast.parse(old[f])) if isinstance(node,ast.Constant) and isinstance(node.value,str) and len(node.value)==64 and node.value.startswith('6a217613c8f3')];assert len(stale)==1 and old[f].count(stale[0])==1;new[f]=new[f].replace(stale[0],actual,1);changes.append({'consumer':f,'supplier':deciders,'old':stale[0],'new':actual})
assert len(changes)==9
for f in files:
    inverse=new[f]
    for change in [c for c in changes if c['consumer']==f]:assert inverse.count(change['new'])==1;inverse=inverse.replace(change['new'],change['old'],1)
    assert ast.dump(ast.parse(inverse),include_attributes=False)==ast.dump(ast.parse(old[f]),include_attributes=False)
(Q/'NINE_CURRENT_PIN_MEASURED_CAUSE.json').write_text(json.dumps({'base':base,'grade':'ACTUAL_DEFAULT_PREGATE_RED_AND_EXACT_COMMITTED_SUPPLIER_BYTES','changes':changes,'suppliers':suppliers,'source_scope':'Pin-only currentdependency repair. Same class as Root1428pins, distinctactualSupervisor supplier66c qualified; no PAPERClockproduct/tests/originalmethod/assertion changes, no authority/permission claim.'},indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');header=next(x for x in hf.splitlines() if x.startswith('## Now (current entries only'));marker=header+'\n\n';assert hf.count(marker)==1;hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT/UID: ROOT CLAIM beforeedit9literal current-source pins ONLY onSAME155Clock161. Actual defaultPGRED withsameknown8 supplierclass+1Supervisorcurrent66c literal; all9actualcommittedsupplier bytes measured, no code/permission ornativeClocktests changes. Fourfiles relay/status +brain_specs/test_specs pins-only, wholemoduleinverseAST held; originalClock211product/test16 remains exact, native0. Existinginputpreflight rulesapply, originalPGRED preserved.\n',1);assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim exact current-source pin qualification on paper clock branch'],['git','push','origin','codex/p5-native-paper-clock']]:subprocess.run(command,cwd=W,check=True)
for f,text in new.items():(W/f).write_text(text,encoding='utf-8',newline='\n')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*files]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*files]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',*files])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'NINE_PIN_{name.upper()}.log').write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'tool':name,'exit':run.returncode});assert run.returncode==0,(name,run.stdout,run.stderr)
proof={'base':base,'checks':checks,'changes':changes,'suppliers':suppliers,'inverse':'Whole4module ASTs exact after inverse9string constants. ALL actualsupplier bytes andClock product/test16 unchanged.','native':'16UNRUN; freshcurrentPG next, originalREDpreserved'};(Q/'NINE_PIN_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT/UID: RootSAME155 corrected9exactactualsource literalpins only; whole4moduleinverseAST andALLsuppliers/Clock211product/test16 exact. Ruff/format/mypy4GREEN, actualoriginalPGRED retained. FreshdefaultPG/current16native/whole affected/nativeARM/full/review/merge remainOPEN; no metadataauthority claim. Evidence paper-native-clock-v1/NINE_PIN_SOURCE_PROOF.json.\n',1);row='| Native PAPER Clock current dependency pin qualification | Root01a187fc / win-naji / SAME155 | Original161 defaultPGRED9 measuredsourcepins; correctedONLY9literals on4files againstactualcommittedsupplierSHA, all4inverseAST/sourceClock211/test16/supplierbytes held. Ruff/format/mypy4GREEN, freshPG/native16/affected/nativeARM/full/merge OPEN; oldRED retained. |';lines=hf.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('| Task |'));lines.insert(idx+2,row);hf='\n'.join(lines)+'\n';assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--',*files,'docs/HANDOFF.md'],['git','commit','-m','fix: qualify paper clock branch pins against exact current suppliers'],['git','push','origin','codex/p5-native-paper-clock']]:subprocess.run(command,cwd=W,check=True)
proof['head']=git('rev-parse','HEAD');(Q/'NINE_PIN_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':proof['head'],'checks':checks,'native':0}))
