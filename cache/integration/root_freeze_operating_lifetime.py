from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-operating-consumer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/lifetime-v1';Q.mkdir(exist_ok=True)
base='a07aa3a90591dfba68bc38134966cf13c9d7076c'
def git(*a):return subprocess.check_output(['git','-C',str(W),*a])
tp='tests/unit/service/test_native_operating_composition.py'
old=ast.parse(git('show',base+':'+tp).decode('utf-8'));new=ast.parse((W/tp).read_text(encoding='utf-8'))
original={getattr(n,'name',None):ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
for n in new.body:
    if getattr(n,'name',None) in original:assert ast.dump(n,include_attributes=False)==original[n.name]
assert len([n for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')])==7
for p in ['src/trader/sys/service/operating_reader.py','src/trader/sys/service/execution_bootstrap.py','tests/unit/service/test_operating_reader.py']:
    assert (W/p).read_bytes()==git('show',base+':'+p)
ag=W/'AGENTS.md';oldag=ag.read_text(encoding='utf-8');needle='  Consumer import is not the defining boundary:'
line=next(x for x in oldag.splitlines() if x.startswith(needle))
extra=' Recheck the retained source and its defining operations at each actual fact consumption: a constructor-only fence does not protect a later dynamic callback lookup. A refusal-only read guard carries no health, approval or new authority.'
assert extra not in line
ag.write_text(oldag.replace(line,line+extra,1),encoding='utf-8',newline='\n')
paths=['src/trader/risk/inputs.py','src/trader/sys/service/runtime_inputs.py',tp]
doc={'grade':'SOURCE_READY_LIFETIME_REMEDY_NATIVE_UNRUN','before':base,'prior':'Actuala07native29PASS/CLEAN/34.77; constructor-only bounded and lifetimeOPEN1 preserved.',
 'implementation':'RiskCollector optional typed operating_guard(currentport) defaultNone for existingcallers, checkedcallable. Invoke before EACH existing operating/global_quality lookup after instrument awaits. It returns no data/Boolean/permission and can onlyrefuse; no Sys import/layercycle. ActualRuntimeInputs supplies fixedpartial carrying originalretainedport+Hub/Clock/repository, rejects replacedport beforefields and reapplies originaldefinition/instance/owner fences at consumption. Legacy absentport originalclass/MRO/method/code/globals andinstance shadows fenced too; allfacts stillNone.',
 'existing_read_body':'Original venue/instrument/globalfact/quality/outcome/authorization/FX/shape/return code retained in original order; onlytwofailure-onlyguard branches added. No new retry/readiness/writer/time policy.',
 'old19_controls':'All old test/helper/class ASTnodes exacta07; 9postconstructionrealcollector native-shadow/clock/property/reader/owner controls +2actualabsentproducer shadowcontrols =>30total. Tests execute actualcollector._read onrealrestoredStore graph; emptykey/accountarguments ONLYexercise globalfact node, never inventory/ENTRY proof. Donor0 andhealthyrestoration asserted.',
 'static':'Ruffformat/check+mypy3GREEN, taskWsrc; initial102charline refusedbeforedependentchecks/formatfixed, no native onfailure',
 'sha256':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},
 'review':'SAMEUIDintegratedOPEN1 lifetime delta pending; no fullclosure before independentreview/currentnative/gates/merge',
 'remaining':'currentPG/new11+affectedold19+supplier9+actualoldNone1 native, integratedreview; fouractualhealth producers/approvedENTRY/fullruntime/default/phase OPEN'}
p=Q/'SOURCE_PROOF.json';p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n');sha=hashlib.sha256(p.read_bytes()).hexdigest()
hf=R/'docs/HANDOFF.md';cur=hf.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO UID/CLAUDE/E11/RECON/ROOT: RootOperatinglifetimeOPEN1 remedy SOURCE AUTHORED, operating-consumer-v1/lifetime-v1/SOURCE_PROOF SHA{sha}. ActualRiskCollector failure-onlyoptionalguard beforeBOTHexistingfactlookups; actualRuntimeInputs bindsretainedport+owners/methodfences, laterreader/method/clock/propertyshadow refusesbeforecallback. Absentproducer pinnedtoo; no Sysdependency/newregistry/healthBoolean/authority. Allold19testnodes andsupplier9/bootstrap exacta07; NEW9laternative+2absentproducer controls =30currentcases. Ruff/format/mypy3GREEN, sameRule59extends. Native29 boundedPASS retained/notlifetimeclosure; currentPG/SAMEintegratedreview/new11+affectedold19/supplier9/None1 native next. Fourhealthfacts/approvedENTRY/full5/6OPEN. Source-stage implementation continueswithUIDJOURNAL/E11READsemantic/Reconhistorical/ClaudeSI9.'
nh=cur.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);(W/'docs/HANDOFF.md').write_text(nh,encoding='utf-8',newline='\n')
subprocess.run(['git','add',*paths,'AGENTS.md','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Recheck operating source ownership before each fact consumption'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip();(Q/'SOURCE_HEAD_ANCHOR.json').write_text(json.dumps({'head':head,'source_proof_sha256':sha},indent=2)+'\n',encoding='utf-8',newline='\n');print(head,sha)
