from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1';D=Q/'declared-scope-preparation-v1';D.mkdir(parents=True,exist_ok=True);F='tests/unit/service/test_native_recon_algo_receiver.py'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base=git('rev-parse','HEAD');assert base=='3fdf73fac97ab55448fd7dba4e3a99aff11dfa0a' and not git('status','--porcelain')
receipt=json.loads((R/'.cache/integration/receipts/SOURCE-CHILD-INTERVAL-3fdf73fac.json').read_text(encoding='utf-8'));assert receipt['exit']==1 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=(W/'.cache/linux-gate/SOURCE-CHILD-INTERVAL-3fdf73fac/run-0001/pytest-A.log').read_bytes();(D/'ORIGINAL_NATIVE_SETUP_RED.log').write_bytes(raw);assert b'PROTECTION_BINDING_REFUSED' in raw and b'test_native_recon_algo_receiver.py:302' in raw
old=(W/F).read_text(encoding='utf-8');profile=(W/'tests/unit/sim/__init__.py').read_text(encoding='utf-8');algo=(W/'tests/unit/execution/oms_algo_inputs.py').read_text(encoding='utf-8');protection=(W/'src/trader/execution/protection.py').read_text(encoding='utf-8')
assert 'scope = VenueScope(book=RiskBook.SIMULATION' in profile and 'scope = vm.VenueScope(book=RiskBook.LIVE' in algo;assert 'or self.capabilities.scope != self.trade.scope' in protection
a='        binding = replace(model.binding, trade=trade, intent_id=current.record.key.intent_id)\n'
b='''        # This is declared Cover DATA, not native LIVE adapter capability evidence.
        # The rebased trade and its paired DATA facts must name the same scope.
        capabilities = type(model.binding.capabilities).model_validate(
            {**model.binding.capabilities.model_dump(mode="python"), "scope": trade.scope},
            strict=True,
        )
        binding = replace(
            model.binding,
            trade=trade,
            capabilities=capabilities,
            intent_id=current.record.key.intent_id,
        )
'''
assert old.count(a)==1;new=old.replace(a,b,1);assert ast.dump(ast.parse(new.replace(b,a,1)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
cause={'base':base,'native_receipt':receipt,'raw_sha256':hashlib.sha256(raw).hexdigest(),'grade':'ACTUAL_NATIVE_BOTH_SETUP_REFUSAL_PLUS_EXACT_ORIGINAL_TYPED_FIXTURE_CONSTRUCTION','cause':'Original filled_rig validates TradeBinding under SIMULATION profile, then SQL fixture clones only TradeRecord.scope to actual LIVE record while retaining original SIMULATION capabilities.scope. TradeBinding.__post_init__ specifically rejects the mismatch atline332; unchangedtypes/key/family/envelope were validated before retargeting. Neither positive nor crossFULL subject reached.','remedy':'Rebuild paired declared VenueCapabilities via ORIGINAL strict model_validate with ONLY matching trade.scope. All other original flags/data retained and explicitly DATA, no native adapter/Root/Source/CEX truth from LIVE label. All productguards andoldtestoracles unchanged.','interval_native_cause':'STILL_UNMEASURED','native_after':'UNRUN'};(D/'MEASURED_CAUSE.json').write_text(json.dumps(cause,indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');header=next(x for x in hf.splitlines() if x.startswith('## Now (current entries only'));marker=header+'\n\n';hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/E11: ROOT CLAIM Source156 fixtureONLY afteractual3fdfpaircleanRED2setup. ActualvalidatedSIM TradeBinding tradeonly wasrebasedLIVE butcap.scope stayedSIM, originalguardrefusesbeforepositive/crossFULLtarget. Rebuildpaireddeclaredcapabilities strictoriginalmodel withONLYsame trade.scope; originalflags DATA notnativeLivecapability, allproducts/oldtestoracles/source016 held. Scopepairpreparationcause notnativeintervalproof. ExistingRule47compositeDATA expandedsamefix; no productremedy. Reconmeanwhile ownsSYSTEM019async underdisjointsourcelease, Source156ONLYRootwriter.\n',1);assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim measured Source SQL fixture scope mismatch repair'],['git','push','origin','codex/p5-native-reconciliation-runtime']]:subprocess.run(command,cwd=W,check=True)
(W/F).write_text(new,encoding='utf-8',newline='\n')
p=W/'AGENTS.md';prior=p.read_bytes();local=prior.decode('utf-8').replace('\r\n','\n');canonical=(R/'AGENTS.md').read_text(encoding='utf-8');start=canonical.index('  (47)');end=canonical.index('  (48)',start);lesson=canonical[start:end];extra='  When a composite DATA fixture changes book or scope, rebuild its paired scoped facts through the\n  original closed validators too. A new LIVE label on synthetic facts never promotes them to native evidence.\n'
if '  (47)' in local:
    start=local.index('  (47)');end=local.find('\n  (',start+4)
    if end<0:end=local.index('\n- Live coordination',start)
    local=local[:end]+'\n'+extra+local[end:]
else:assert '\n- Live coordination' in local;local=local.replace('\n- Live coordination','\n'+lesson+extra+'- Live coordination',1)
assert p.read_bytes()==prior;p.write_text(local,encoding='utf-8',newline='\n');(D/'RULE47_SCOPE_EXTENSION.txt').write_text(extra,encoding='utf-8')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',F]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',F]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',F])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(D/f'STATIC_{name.upper()}.log').write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'tool':name,'exit':run.returncode});assert run.returncode==0,(name,run.stdout,run.stderr)
assert git('rev-parse','HEAD:src')=='882b131f186fae7069cebeb425d1dee34971744b';assert not git('diff','--name-only','HEAD','--','src')
proof={'base':base,'test_sha256':hashlib.sha256((W/F).read_bytes()).hexdigest(),'checks':checks,'inverse':'Entire original87case testmodule ASTexact after inverseONLY paireddeclaredcapabilities strictscope construction; ALL originalassertions/markers/physical/source-negative goals exact. Entire src treeEXACT016.','scope':'Native SQL/collector target with declared Cover DATA only; no nativeLivecapability/Root/factory/CEX proof.','native_after':'Bothpositive/negative afterUNRUN; freshPG then SAMEpair only.'};(D/'SOURCE_REMEDY_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/E11: RootSource fixturematched paireddeclaredcapabilities torebasedtrade viaoriginalstrictvalidator, noflagsorproduct/oraclechange. Whole87case moduleinverseAST exact, ALLsrc016 unchanged, Ruff/format/mypy1GREEN; Rule47samefix. Original3fdfpairSETUP_RED retained; intervalcauseUNMEASURED. FreshPG/currentSAMEpositive+crossFULLpair next, not wholeSource/phase proof.\n',1);lines=hf.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('| Native Source child sameFULL interval causal qualification |'));lines[idx]='| Native Source child sameFULL interval causal qualification | Root Source156 fixture successor/nativequalification / Recon SYSTEMauthor / E11 review | Original3fdf nativepaircleanRED2 SETUPscopeMismatch, bothsubjects unqualified. Root strictpaireddeclaredcapability scope correction only; whole87case inverseAST/allproducts/oldoracles held, source1staticsGREEN. FreshPG thenSAMEpositive/crossFULLpair pending, actualintervalcauseUNMEASURED; no productfix/nativeLive/Root/factory/phaseclaim. |';hf='\n'.join(lines)+'\n';assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--',F,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','test: retain paired scope in declared Source protection fixture'],['git','push','origin','codex/p5-native-reconciliation-runtime']]:subprocess.run(command,cwd=W,check=True)
proof['head']=git('rev-parse','HEAD');(D/'SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':proof['head'],'checks':checks,'native_after':'UNRUN'}))
