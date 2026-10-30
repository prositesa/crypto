from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1"
native=base/"core-context-crash/native-baseline-83f"
first=json.loads((native/"P6-OLD-CHANGED-INPUTS-83f-result.json").read_text(encoding="utf-8"))
proof=json.loads((native/"P6-OLD-INPUT-PRECONDITIONS-83f-result.json").read_text(encoding="utf-8"))
assert first["exit"]==3 and not first["qualified"] and first["log_sha256"]=="84c08a051edb5c72dd5a0cc898bdcc9e2714a63021d96e24c0c1dc5e04ad059e"
assert proof["exit"]==1 and not proof["qualified"] and proof["log_sha256"]=="7355f0f5665060add1bbdb757a289a68b025a9c00c1f1068d395385ff5d50fb0"
paths=["tests/safebox/attestd/test_execution.py","tests/safebox/attestd/test_runtime.py"]
claim={"owner":"ROOT01a187fc / signedworker fixture-only / win-naji",
       "paths":paths,"optional_new_shared_DATA_helper":"tests/safebox/attestd/account_fixtures.py",
       "before":{name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in paths},
       "causal":"Actual2failure7355 proves oldaccountless fixture maskscharter branch and RuntimeInputsdenyonlymissingmethods; earlier25attempt84c08 incomplete/manualstop143 after120sfaulthandler: read_input thread waitsforeofbecauseadmissionrefusesbeforegrant; no accepted25orpartialpasscounts.",
       "scope":"TESTFIXTUREONLY align direct owners with mandatoryAccountBindings/privatev2. Explicitlysynthetic account/context/prospectiveHOME metadata derivedfromactualBoundCall/fullraw6 hash AFTERmutated96KiBtext; canonicalvalidcal_/acc_/context paths andpayloads. Realpipes/pty/terminalv1/waitstatuses/4096pipe/5earlyclose/cancelcleanupassertions preserved. Pipes.grant andlocaltypedshims acceptactualbinding/accountskeyword; exactprivatev2request old8fields+4version/account/contextref/hash fields; no productionv1fallback/porttruth/nativeRootclaim. Preserve allparamrows andsemanticassertions; narrowformeraccount-message regexmayretargetonlyifnewactualtypedcontextboundaryproven withvalidbaseandexactonefieldmutations. RuntimeMissingProducers getsdeny-onlyfor_call/revalidate, neverreturnsfakeapproval. No production/HUMAN/grant/wire/terminalv1change.",
       "Root_only":"MFexactFILErowrefresh/newDATAhelperrowifneeded, nativefailed2+previouslyuncollectedaffected25, originalinterruption/REDpreservation/static/integratedreview/Git"}
out=base/"old-input-fixture-repair"
out.mkdir(exist_ok=True)
(out/"ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" Oldchanged-input25attempt83f incomplete/qualifiedfalse84c08a05: afterfirstF realread_inputthreadawaitsEOFwhenadmissionrefusesbeforegrant; ownlabelcontainer637990 stoppedafterfaulthandler120s/noresult(exit143/outer3), no25passclaims. Separateboundedactual2FAIL7355f0f5 confirmsmissingaccountfixture maskscharter andMissingProducers lacksnewmethods. SignedworkerFIXTUREONLYlease test_execution.py/test_runtime.py +optionalaccount_fixtures.py declaredsyntheticv2metadata/raw6hash/prospectiveHOME; realpipe/PTY/receiptv1/assertpayloads held, no prodv1fallback. MF/nativeRootonly."
row="| P6 affected old account fixture qualification | ROOT01a187fc / signedworker fixture-only / win-naji | CLAIM old-input-fixture-repair/ownership.json source2testfiles+optionalDATAhelper. Original25attempt84c08 incomplete/ownstop143/noacceptedcount; independentbounded2FAIL7355 missingaccount/RuntimeInputsfixturepreconditions. Retargetsyntheticv2account/raw6/private12fieldsshimsanddeny-onlyRuntimeprotocolmethods; preserveactualpipes/PTY/v1receipt/terminalpayload/semantics, no productionrelaxation. Static/nativeUNRUN; firstfailed2+uncollectedaffected25 onlynext. |"
assert not any(line.startswith("| P6 affected old account fixture qualification |") for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i+1,row)
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" تُحدّث شواهد التوصيل القديمة لتستخدم بيانات سياق الحساب الجديدة مع إبقاء ضوابط الأنابيب والإلغاء، بعد حفظ فشل شروطها السابقة."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): preserve old fixture failures and claim exact account ABI retarget"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
