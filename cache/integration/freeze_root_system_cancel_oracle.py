from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1';C=Q/'causal-controls-v1'
base='d011bcb61b3d4fb5efe843e94e4e616a830351c5'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==base
p=W/'tests/unit/service/test_runtime_inputs.py';now=p.read_bytes();original=git('show',base+':tests/unit/service/test_runtime_inputs.py')
old=b'                        assert isinstance(actual.exception(), RuntimeInputsUnavailableError)'
new=b'                        error = actual.exception()\n                        assert type(error) is RuntimeInputsUnavailableError\n                        assert str(error) == "NATIVE_SYSTEM_STARTUP_OWNER_CHANGED"'
assert now.count(new)==1 and now.replace(new,old)==original
product='src/trader/sys/service/runtime_inputs.py';assert (W/product).read_bytes()==git('show','d58fb5e26:'+product)
review={'base':base,'source_scope':'all source exact d58; independent UID f3bc source/test2 review retained','reviewer':'Root nonauthor of added causal5','actual_native5':'strict5PASS8.38/acfa/CID0 preserved, no product or native failure','disposition':'OPEN1_TEST_CAUSAL_ORACLE_BEFORE_THIS_CORRECTION','finding':'Held cancellation proves real original task/job retention and no Source/VenueStart, but broad isinstance(exception, RuntimeInputsUnavailableError) alone can accept another refusal. Require exact original postawait owner error/type from the frozen source. Other4 causal controls exact expected errors/no donated callback/physicalretirement held.','corrected_scope':'ONLY existing cancellation test three statements; wholemodule literal inverse exact; product/other4/old2 unchanged','next':'currentPG then changed1 only; reuse unchanged4+2; full159/productionbuilder/fullfactory/ARM/phase remainOPEN'}
(C/'ROOT_CAUSAL5_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
ap=W/'AGENTS.md';before=ap.read_bytes();a=before.decode('utf-8').replace('\r\n','\n');needle='  awaits; a missing result, error or cancelled operation is never an empty successful recovery.\n';assert a.count(needle)==1
a=a.replace(needle,needle+'  Cancellation controls must name the exact post-await owner refusal and retain the actual native\n  job through physical retirement; a broad exception type alone does not prove that causal fence.\n',1);assert ap.read_bytes()==before;ap.write_text(a,encoding='utf-8',newline='\n')
hp=W/'docs/HANDOFF.md';hb=hp.read_bytes();h=hb.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert h.count(marker)==1;stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE/ROOT: Rootnon-author reviewed UID159 new5 actualPASS8.38/acfa/sourceunchangedd58/CID0. Four swap/missingactor guard-specific oracles sound; heldcancel realTask/job/retirement/noSource sound, onebroadexception oracle strengthened to exactNATIVE_SYSTEM_STARTUP_OWNER_CHANGED/type. TESTONLY three-statement inverse exact; allproduct/allother4/old2 exact. Prior5PASS receipt retained aspassedoldoracle, no productbug/nativeRED invented. Ruff/format/mypy2GREEN, Rule64samefix. CurrentPG thenchangedcancel1ONLY, no4/2/1332 replay; allnativeproductionbuilder/fullfactory/full159/ARM/phaseOPEN.\n'
h=h.replace(marker,marker+note+'\n',1);lines=h.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('| P5 E17 restored execution inputs |'));lines[idx]='| P5 E17 restored execution inputs | Root01a187fc / win-naji / SAME159 | Productd58 exact; actual2originalordering+UID5causalPASS8.38/acfa/CID0 retained. UIDsource/test2reviewf3bc CLOSED0. Rootnew5review OPEN1 onlybroadcancelerrororacle, strengthened exactpostawaitowner type/error TESTONLY/wholemoduleinverse; unchanged4+2 eligible reuse. Ruff/format/mypy2GREEN/Rule64samefix. CurrentPG/changedcancel1 only next; productionbuilderkw SOURCEonly/full159/defaultfactory/ARM/phaseOPEN. |';assert hp.read_bytes()==hb;hp.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
proof={'base':base,'whole_test_module_literal_inverse_exact':True,'product_exact':'d58fb5e26e4354897e99c60aeb771bc3b87f5742','old_two_and_other_four_test_code_unchanged':True,'new_test_sha256':hashlib.sha256(now).hexdigest(),'native':'changed1UNRUN; old4+2 retained; not fresh7','rule':64}
(C/'EXACT_CANCEL_ORACLE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
for args in [('diff','--check'),('add','--','AGENTS.md','docs/HANDOFF.md','tests/unit/service/test_runtime_inputs.py'),('commit','-m','test: prove the exact native startup refusal after cancellation'),('push','origin','codex/p5-live-runtime-inputs')]:subprocess.run(['git',*args],cwd=W,check=True)
print(git('rev-parse','HEAD').decode().strip())
