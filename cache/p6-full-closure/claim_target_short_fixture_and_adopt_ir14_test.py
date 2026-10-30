from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure"
target=base/"target-validation-976/official-first/result.json"
result=json.loads(target.read_text(encoding="utf-8"))
assert result["exit"]==1 and not result["qualified"] and result["source_before_after_held"]
assert result["log_sha256"]=="2aa61f49ec9b49d7a9dc08bc7f81e4a226a54cb5c122fbfafabeb0d2b5e335b4"
report=result["summary"]["steps"]["pytest-B"]["report"]
assert report["outcomes"]=={"failed":29,"passed":395} and report["deselected"]==0 and report["skips"]=={}
assert result["summary"]["router"]["removed"] is True
paths=sorted({v["id"].split("::",1)[0] for v in report["failures"]})
assert len(paths)==6
assert all("AF_UNIX path too long" in str(v) or "Unix socket path and its NUL must fit 108" in str(v) for v in report["failures"])
claim={"owner":"ROOT01a187fc / coreworker fixture-only / win-naji","files":paths,
       "new_fixture":"tests/unit/brain/short_paths.py",
       "scope":"Actualfirsttarget976aarch64Py3.14.8 B395PASS29FAIL2aa61f49 allpreconditionUnixpathlength. Test-only explicit shared short_tmp_path fixture creates native owned tempfile.TemporaryDirectory prefix br- under existing systemtemp, yieldsactualPath and alwayscleansownedonly; importreexport withscopedfixture name tmp_path in exactlysixaffectedmodules. No schema/runtime108ceiling/productionpaths/officialrunner change. All existing testfunction/class/payload/assert/decorator ASTs held; onlyfixture imports+newsharedfixture. Existingactualfiles/mode/uid/kernelchecks remain. If any test needs itsoriginal pytest temp fixture semantics, preserve its unmodifiedtest and use narrowly owned shorter runtime socket leaf instead, not fake stat or address.",
       "before":{name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in paths},
       "failed_selectors":list(dict.fromkeys(v["id"].split("[",1)[0] for v in report["failures"])),
       "original_result":str(target),"passing395_reuse":"No replay withoutnewaffectedinput; rerun only29failedtargetcases first (functionselectors expand exactlysamefailedparamcases)"} 
(base/"target-validation-976/short-fixture-ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
ready=base/"account-custody-v1/core-context-crash/READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="fdcb8c72e0bb8860d7791ee3e4dffac0a47a2870b993cab6e2d59324a3633faf"
test="tests/unit/service/test_brain_context_crash.py"
assert hashlib.sha256((repo/test).read_bytes()).hexdigest()=="7730c5adbaf025eb7290f52d2b83c4b07884183c094b1466a3e40ffc0d3c4407"
assert hashlib.sha256((repo/"src/trader/sys/service/brain_account_context.py").read_bytes()).hexdigest()=="0edda17722319716a16241e1cbc83e88def0c8fb7fbee3248406ee3282120442"
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" Actualofficialtarget976 B395PASS29FAIL/raw2aa61f49/noSkip/cleanuptrue/sourceZIPheld; all29 preconditionslongUnixpaths (108byteceilingheld), no wholeGREEN. CoreworkerFIXTUREONLYclaimshort-fixture-ownership6modules+newnativeownedshorttmphelper; alloldtestAST/assert/payloadheld, failed29onlynext/no395replay. IR14newtest7730 source/staticREADYadopted testONLY2functions/4cases actualforkSIGKILL/restartedJournal, publisher0eddaheld; firstcausalnativeUNRUN. Actual25contextDATAfirstexit2refused retainedqualifiedfalse; read-onlydiagnosispending/no limitsrelaxation."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR14 Core context crash publication |"))
lines[i]="| P6 IR14 Core context crash publication | ROOT01a187fc / helperworker test-only / win-naji | SOURCEtest7730c5ad READYfdcb8c72/staticGREEN2functions4cases; realfork/SIGKILL/postlinkdirfsync, distinctnewpublisher+sameactualJournal/admin/add/mintlineage; safeexactretirementthenNEWjournaledpublication andwrongsession/foreignalias/corruptguards. Production0eddabyteheld; firstnativecausalproofUNRUN. IR14MAJOROPENfd00da1c; no expectedfailure/autoREADY/adoption. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[i]="| P6 native target frozen validation | ROOT01a187fc / coreworker fixture-only / win-naji | Actualmanagedcopy976/2013 pack2012(onebootstraprefusal)/ZIPdc8d816f officialB395PASS29FAIL/raw2aa61f49/sourceheld/one-lock/ownrunremovedtrue/no skip. All29too-longUnixsocketpathpreconditions, product108limitunchanged. Claimshort-fixture-ownership6testmodules+newshortownedtempfixture, alloldAST/assert/payloadheld. NEXTfailed29onlynativeafterfixturequalification; retained395notfreshnewpass. Root/P0/RO/fullphaseunproven; copyretaineduntilrerun. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 actual Root module image context |"))
lines[i]+=" Firstactual25DATAartifact976exit2refused/qualifiedfalse preservedactual-25-976/result.json, diagnosispending; nativeB52 remainsseparate."
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]="- 2026-10-30 (ROOT الحالي): فحص الراوتر الفعلي سجل٣٩٥ناجحة و٢٩فاشلة، كلها عند تجهيز مقابس Unix بمسارات شواهد طويلة؛ تُصحح مسارات الشواهد فقط وتُعاد الحالات الفاشلة. شاهد الانقطاع الجديد محفوظ وجاهز لفحصه الأول. نتيجة تجهيز سياق الصورة المرفوضة محفوظة للتشخيص؛ لا إقفال كامل للسادسة."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",test,"docs/HANDOFF.md"],["git","commit","-m","test(p6): freeze Core crash controls and claim actual ARM fixture correction"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
