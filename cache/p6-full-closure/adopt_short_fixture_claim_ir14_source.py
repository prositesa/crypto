from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure"
ready=base/"target-validation-976/short-fixture-repair/ready-static.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="6162e72e9dedbab5c1235e20d92258e897a829fcbf41d33b843ea468ef56303b"
packet=json.loads(ready.read_text(encoding="utf-8"))
rows=packet["sources"]
assert len(rows)==7
pins={row["path"]:row["sha256"] for row in rows}
for name,pin in pins.items():
    assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==pin,name
result=json.loads((base/"account-custody-v1/core-context-crash/native-baseline-83f/P6-IR14-BASELINE-83f-result.json").read_text(encoding="utf-8"))
assert result["exit"]==1 and not result["qualified"] and not result["after"]
assert result["log_sha256"]=="86f27c9b738b6bcb7b5c8f6b8c4d3bc069a17a7e2ceb94b05b1453f0562d838f"
context=base/"account-custody-v1/image-context-v2/actual-25-976-clean/result.json"
ctx=json.loads(context.read_text(encoding="utf-8"))
assert ctx["qualified"] and ctx["output_count"]==25 and ctx["reproducible2"] and ctx["source_zip_wheels_before_after_held"]
claim={"owner":"ROOT01a187fc / win-naji",
       "production":"src/trader/sys/service/brain_account_context.py",
       "before":"0edda17722319716a16241e1cbc83e88def0c8fb7fbee3248406ee3282120442",
       "methods_only":["AccountContextPublisher._publish"],"new_helper":"_rename_new(directory, temporary, target) actualLinuxlibcrenameat2RENAME_NOREPLACE withinverifiedsamehelddirFD, no overwrittenentry/linkfallback/nativecap",
       "test_hook_only":"tests/unit/service/test_brain_context_crash.py::_child_publish",
       "scope":"Actual83f/ZIP6d5c5b48 B1FAIL3PASS86f27c9b actualforkSIGKILL/status9/sharedinode0444nlink2/durablejournal/newowner78 proves IR14. ReplaceONLYlink/unlinkpublication with actualatomicno-replace nativeLinuxrename; exactexistingcustody/identity/freshness/ownedfinallycleanup retained, no legacyaliasdeletion/autoREADY. Testhookonly actualnewrename syscall->fsync->Sbarrier, allrestassertions/payload/kill/restart unchanged. Old3guardsmustrequalifyonnewsource since baselineearlyhardlinkpredicatecouldmaskdeeperguards.",
       "separate_debt":"ActualCorefactoryvolatilependingstate/stalepermitrestartcaller read-onlyauditpending, not claimed solved bythisboundedatomicfix. Whole6OPEN."}
(base/"account-custody-v1/core-context-crash/source-repair-ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" Shortnativefixture7 SOURCE/staticGREEN adopted6162e72e/all548asserts+247defsheld; only6imports+newshortownedtemporaryfixture. Failed29targetrerunUNRUN. IR14actual83f/2014/ZIP6d5c5b48 B1FAIL3PASS86f27c9b/causeactualSIGKILL9+sameinodenlink2+restartedownerHELD78 proven; ROOTsourceleaseonly_publish+newatomicrenamehelper/stdlibimports andtesthook_child_publish, oldguardsrequalifynext. SeparateCorefactoryorphan-restartcaller underreadonlyaudit. Actualpure25contextDATA976 twoidenticaloutputs/current4lockedARMwheels/inputheld GREEN actual-25-976-clean/result.json; originalextra-native-logsourceexit2 remainsRED, diagnostic21bdheld/no limitschange."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR14 Core context crash publication |"))
lines[i]="| P6 IR14 Core context crash publication | ROOT01a187fc / win-naji source1+testhook | ACTUAL83f/2014/ZIP6d5c5b48 B1FAIL3PASS86f27c9b; SIGKILL9 afterrealfsyncedlink leavesalias+targetsameinode0444nlink2, genuinejournal/newpublisherretireHELD78. CausalREDpreserved; old3negativeguardsmaymaskdeeperpredicate. CLAIM source-repair-ownership only_publish+newactualLinuxrenameNOREPLACE +_child_publishHOOKONLYrealrename/fsync/Sbarrier; custody/assertions/payload/debt held, no legacyaliasadoption. Repair/static/nativeUNRUN; IR14MAJOROPEN/whole6OPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[i]+=" Shortfixture7 SOURCE/staticGREEN6162e72e nowadopted; all548asserts/247defs/moduleASTexceptimportsheld; firstfailed29nativeUNRUN."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 actual Root module image context |"))
lines[i]="| P6 actual Root module image context | ROOT01a187fc / win-naji | Actualpure25DATAcontext976/2013/ZIPdc8d816f twoidenticaloutputs/4existinglockedARMwheels/sourceZIPwheelinventoryheld GREEN actual-25-976-clean/result.json; explicitHome55fc+Probe9141Root0555/coor2449Root0644DockerDATA. Originalreuse_native_sourceextra2logexit2refused preservedRED/diagnostic21bd; no limits/sourcechange. PriorB52PASS873f scopedcontextchecks retained. Imagebuild/actualmodes/nativeRoot/P0/release/deploy/full6OPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]="- 2026-10-30 (ROOT الحالي): حُفظ تصحيح مسارات الشواهد لإعادة٢٩حالة الراوتر فقط. ثبت خلل الانقطاع بعملية SIGKILL فعلية ومالك جديد؛ يبدأ إصلاح النشر الذري مع حفظ الضوابط. سياق الصورة الفعلي المكوّن من٢٥ملفًا تطابق في نسختين دون تغيير الحدود. السادسة كاملة مفتوحة."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",*pins,"docs/HANDOFF.md"],["git","commit","-m","test(p6): retain short native fixtures and claim proven Core atomic repair"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
