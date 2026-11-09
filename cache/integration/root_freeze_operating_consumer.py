from pathlib import Path
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-operating-consumer'; Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1'
base='a85fff5c2'
paths=['src/trader/sys/service/execution_bootstrap.py','src/trader/sys/service/runtime_inputs.py','tests/unit/service/test_native_operating_composition.py']
def git(*args): return subprocess.check_output(['git','-C',str(W),*args])
for path in paths[:2]:
    old=ast.parse(git('show',base+':'+path).decode('utf-8')); new=ast.parse((W/path).read_text(encoding='utf-8'))
    new.body=[n for n in new.body if not (isinstance(n,ast.ImportFrom) and n.module=='trader.sys.service.operating_reader') and getattr(n,'name',None)!='_check_native_operating_reader']
    if path.endswith('execution_bootstrap.py'):
        node=next(n for n in ast.walk(new) if isinstance(n,ast.FunctionDef) and n.name=='_restore_inputs')
        call=next(n for n in ast.walk(node) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='RuntimeInputs')
        call.keywords=[k for k in call.keywords if k.arg!='operating']
    else:
        cls=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='RuntimeInputs'); ctor=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
        ctor.body=[n for n in ctor.body if not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_check_native_operating_reader')]
    assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False),path
tree=ast.parse((W/paths[2]).read_text(encoding='utf-8'))
assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')])==3
assert '"request"' not in (W/paths[2]).read_text(encoding='utf-8')
assert not git('diff','--name-only',base,'--','tests/unit/service/test_operating_reader.py').strip()
ag=W/'AGENTS.md'; oldag=ag.read_text(encoding='utf-8')
needle='  (23) Source-proof preparation reads the actual typed catalogue/constructor first:'
assert needle in oldag
line=next(x for x in oldag.splitlines() if x.startswith(needle))
extra=' Preflight the existing constructor complexity budget before adding guards: keep NEW optional-input validation in a small dedicated helper rather than adding a new lint waiver. In controls, narrow a protocol-typed collaborator to its actual concrete type before inspecting concrete private fields; never suppress the type failure.'
ag.write_text(oldag.replace(line,line+extra,1),encoding='utf-8',newline='\n')
prep={'grade':'PREPARATION_REFUSALS_FIXED_BEFORE_NATIVE','ruff_initial':['RuntimeInputs.__init__ complexity15>12/branches14>12','newguardhelper reduced complexity but remaining extra if gave13>12; new helper now owns optionalNone check and constructor adds unconditional call, original expression unchanged'], 'mypy_initial':'PreviewSource has no attribute _operating; fixed actual type assertion RiskCollector before concrete inspection, no cast/ignore', 'scope':'No native launched on these failures; final Ruff/format/mypy3 GREEN; no existing product function/body moved or lint/type allowance expanded'}
(Q/'PREPARATION_REFUSALS.json').write_text(json.dumps(prep,indent=2)+'\n',encoding='utf-8',newline='\n')
doc={'grade':'SOURCE_STATIC_READY_NATIVE_UNRUN','base':git('rev-parse',base).decode().strip(), 'supplier026_original2files':'exact normally cherry-picked a85; unchanged new9tests/source', 'inverse':'Whole execution_bootstrap AST exact after removing only newimport/newoperatingKW. Whole runtime_inputs AST exact after removing only newimport/newhelper/newctorcall. No oldbody/grant/collector/math/wait changed.', 'source_sha256':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}, 'new_cases':7, 'case_scope':'Actual native Store restored bundle/Hub/Clock bootstrap passes real reader and observedquality, unknown clock/4healthunknown maintained; foreignreader refused beforegetters; 5 actual native-field ownership mismatches refused before financial mutation.', 'statics':'Ruff/format/mypy3 GREEN, actual tasksrc MYPYPATH; no WindowsStore/test imports', 'remaining':'currentPG/integratedreview/native7+affectedexistingruntime/defaultsourcecontrols/authoritativefullunion/verifiedmerge/deploy; producer9 supplied separate UNRUN native', 'not_claimed':'No db/audit/AI/fault producer or approvedENTRY/fullPAPER/phase'}
p=Q/'SOURCE_PROOF.json'; p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n'); sha=hashlib.sha256(p.read_bytes()).hexdigest()
canon=R/'docs/HANDOFF.md'; current=canon.read_text(encoding='utf-8'); stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: Root actualOperatingReader consumer SOURCE AUTHORED temporarycodex/p5-operating-consumer, SOURCE_PROOF SHA{sha}; exactClaude026 supplier2 untouched. ProductionBootstrap._restore_inputs nowpassesactualHub/Clock/financialrepository reader, RuntimeInputs newguard pinsreader/public+ownedClock/repository identities beforecollector. Whole2oldmoduleASTinverse EXACT exceptnewimport/oneKW/newguardcall+newhelper; no oldmethodmove/math/gate/waitchange. NEW7 realrestoredStore/nativeHub/Clock composition/refusalcontrols authored, Ruff/format/mypy3 GREEN; staticprep complexity/type refusals preserved/fixed+Rule23 extendsinSAMEcommit. SourceONLY/currentPG/ONEreview/native7+preciselyaffected/defaultsourcecontrols next; 4OperatingFacts/approvedENTRY/fullphaseOPEN. Native44PASS retained/no replay; RootDocker0 whileClaude7F.'
newh=current.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
newh=newh.replace('| P5 actual operating-reader service composition | Root01a187fc / win-naji; Claude026 source supplier | CLAIMED consumer twofiles+NEWwhole controls; temporary codex/p5-operating-consumer feeds existing5/6 task. Actual Hub/Clock/repository identities, quality asobserved/staleUNKNOWN, fourhealthfacts unknown; no ENTRY permission or defaultreadiness. Source/currentPG/review/native/fullacceptance UNRUN. |','| P5 actual operating-reader service composition | Root01a187fc / win-naji; Claude026 source supplier | Actual source2consumerfiles+NEW7realcomposition controls authored; supplied2files exact026. Wholeold2ASTinverse exact, currentRuff/format/mypy3GREEN. Actual Hub/Clock/repository+ownedclock identities, observedquality/4factsunknown, no ENTRY/defaulthealth claim. SOURCE_PROOF inoperating-consumer-v1; currentPG/ONEintegratedreview/native7+affected/defaultsourcecontrols/fullunion/merge/deploy/phase OPEN. |')
(W/'docs/HANDOFF.md').write_text(newh,encoding='utf-8',newline='\n')
subprocess.run(['git','add',*paths,'AGENTS.md','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Compose native operating reader in actual execution bootstrap'],cwd=W,check=True)
subprocess.run(['git','push','-u','origin','HEAD'],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip(); doc['head']=head; p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n')
print('SOURCE_HEAD',head,'FINAL_PROOF_SHA',hashlib.sha256(p.read_bytes()).hexdigest())
