from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure"
ready=base/"account-custody-v1/core-startup-recovery/READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="59bf181bbefad1ad671c1a21032eee542007c82ce35c722f36c75465f90ff253"
packet=json.loads(ready.read_text(encoding="utf-8"))
test=packet["source"]["path"]
assert hashlib.sha256((repo/test).read_bytes()).hexdigest()==packet["source"]["sha256"]=="3a7fee5069c9fbca0bc3b61178750ff3f22989c4a688f32deb2464075be0b1e5"
for name,pin in packet["input_pins"].items():
    assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==pin,name
bridge=base/"target-validation-976/official-failed29-28f/external-source-qualification.json"
assert hashlib.sha256(bridge.read_bytes()).hexdigest()=="417aabc3d3cf7675d1e852fae678d95c1fc40b3819e0ad01234ebe71dbc7fbfd"
qualified=json.loads(bridge.read_text(encoding="utf-8"))
assert qualified["qualified"] and qualified["actual_official_run"]["actual_outcomes"]=={"passed":29}
review=base/"integrated-review-20261030.json"
assert hashlib.sha256(review.read_bytes()).hexdigest()=="95177c481cf04b2c86535e9a04f5af1022eb3a7c0c5caae3d5d13a5b6515c23f"
native=base/"account-custody-v1/old-input-fixture-repair/native-first-56e/P6-OLD-ACCOUNT-FIXTURE-REPAIR-56e-result.json"
result=json.loads(native.read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"]==0 and not result["after"] and result["log_sha256"]=="9920537ea86495ab9de76b450ad87c37711307596389c657257c5a7651051a58"
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]="- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Whole6 OPEN then7then8; PR48draft/unready/noauto-merge/no maincode acceptance. Current actualproductionowners delivered Corebrain97cf/Admin2c46/context07b8/runtime7bff; IMAGEpolicy8a0/helper5c11/Home55fc/Probe9141/coordinator2449; SBoxCLOCK5+runtime50c, fixture2+MF2 committed56ee. ActualIR14e282/2015/ZIPcc6c B16PASSa126(new4+affected12), SAMEreview95177 CLOSED IR01-14; originalcausal83f1FAIL3PASS86fheld. DistinctIR15 startupowner gap OPEN; NEWtest3a7fee50(2functions/7cases) SOURCE/staticREADY59bf adopted, actualfactory afterfullypublishednlink1+SIGKILL/no directretire/guard5; firstnativecausalUNRUN/source readonlyuntilproof. Also privatepre-rename .account.<pid>.<seq> leftovers/collision retainedunderIR15debtaudit, no blindcleanup. Actualoldaccountfixtures56ee/2015/ZIP05653 B25PASS9920537e; original25interrupt84c08 andbounded2FAIL7355 preserved; MFonly2FILEhashrows/allkinds+depsheld. ActualARMfailed29only at28f/2015/ZIP4a2 correctedshortfixtureimports: CLIstrictGREEN/raw35dc+cleanuptrue; independentexternalexactsource/packbridge417aQUALIFIEDboundedB29, originalwrapper553f staysUNQUAL/headunknownmetadata. Originalfirst395PASS29FAIL2aa61 retainedRED; qualifiedretained395+fresh29 isseparateinput-basisunion, notfresh424orwholegate. Actualx86RootCLOCK3e282 peerpositiveHELD+2negativePASS b557/allsourceZIPimage+cleanupheld/defaultcapsunchanged; familyRED/no inferredexactcause/nativeRoot1120/P0 stillOPEN. Pureactual25imagecontextDATA976 twoidenticaloutputs/4lockedARMwheels held, originalextra-logsourceexit2preserved/diagnostic21bd; currentimagebuild/release stillOPEN. PublishedmainPR41/52 ordinaryintegrated39d/exactgrant/VENunion; actualaffectedarchitecture45PASS249a. Previous qualifiedsourcechecks remainonlytheirscopes/no replay. Remaining actual prerequisites: IR15 recovery, IMAGEHUMANselectioncaller/helperbarrier, approvedbaseline/SI9confirmedpublisher+DBseq, actualRoot/Core1001/1120/crosscontainerRO/P0/target/release/currentwheel+offlinepayload/fullauthoritativegates+mutations/finalintegratedreview/verifiedmainmerge/deploy. Claude85437152 owns5 andscripts/linux_gate.py; noKimi message. Latest sync46944 exit0 up4042/down0/conflicts0/wip10/backup204/routerreachable drift5; refused18443deletions respected/nooverride/no deploy. NEXT newIR15nativebaseline7 then causalownerrepair; savedotherpassed scopes notrerun."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR15 actual Core startup orphan recovery |"))
lines[i]="| P6 IR15 actual Core startup orphan recovery | ROOT01a187fc / helperworker test1 / win-naji | SOURCEnewtest3a7fee50/staticREADY59bf/2functions7cases: actualproductionfactory/Admin fsyncednlink1+SIGKILL9, distinctactualfactory/exclusiveJournal, no directretirecall; desiredsafeownedorphanrevocationbeforeAdmin/Server thenNEWexplicitHUMANstart. Guard5wronglineage/SID/foreignalias/malformed preservesbytes+typedstartupHELD. Factory97cf/publisher07b8/runtime7bff held; firstnativecausalUNRUN/IR15MAJOROPEN. Privatepre-renameorphanTempPIDcollision remainsseparateexplicitlifecycledebtaudit, neverblinddeleted. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 affected old account fixture qualification |"))
lines[i]="| P6 affected old account fixture qualification | ROOT01a187fc / signedworker / win-naji | ACTUAL56ee/2015/ZIP05653 B25PASS9920537e/allsourceZIPimageheld onexactfixtures165f+fd8a/MFonly2FILEhashrows. Realpipes/PTY/terminalv1/earlyclose/cancel andstrictv2metadata passwithdeclaredsyntheticaccountDATA; no nativeRoot/accountauthority. Original25interrupt84c08/ownstop143 andbounded2FAIL7355 preserved. No wholephaseacceptance/oldsuccessreplay. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[i]="| P6 native target frozen validation | ROOT01a187fc / win-naji | ActualARMfailed29ONLY corrected28f/2015/ZIP4a2/pack2014 CLIstrictGREEN29/raw35dc/cleanuptrue; independentexternalexactsource+pack bridge417aQUALIFIEDboundedB29. Originalwrapper553f remainsUNQUAL/headunknown from immutablegit_head linked.gitfile parser; no rawrewrite/29replay/runneredit. First976395PASS29FAIL2aa61preservedRED; retained395+fresh29 separateinput-basisunion, notfresh424/fullphase. Root1120/Core1001/crosscontainerRO/P0 unresolved; managedreviewcopyretainedfornexttargetqualification. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR14 Core context crash publication |"))
lines[i]+=" SAMEindependentintegratedreview95177 CLOSEDIR14boundedatomicgoal; IR15staysOPEN."
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]="- 2026-10-30 (ROOT الحالي): أُهل نجاح٢٩حالة الراوتر بدليل بصمة مستقل دون إعادة الفحص أو تغيير النتيجة الأصلية. إصلاح الانقطاع مؤهل١٦حالة ومراجع، وشواهد سياق الحساب نجحت٢٥حالة. شاهد استعادة تصاريح Core بعد الانهيار محفوظ وجاهز لفحصه الأول؛ القبول الكامل وصلاحيات Root المطلوبة والنشر لم تكتمل."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",test,"docs/HANDOFF.md"],["git","commit","-m","test(p6): freeze real Core restart controls and qualify preserved native results"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
source_lines=path.read_text(encoding="utf-8").splitlines()
path=root/"docs/HANDOFF.md"
original=path.read_bytes()
main=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(main) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
main[i]=next(line for line in source_lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).replace("- **P6 integrated startup CURRENT CLAIM","- **Phase 6 CURRENT FULL CLOSURE",1)+" Canonicalpointeronly/PR48sourcesnotmainaccepted."
prefixes=("| P6 IR14 Core context crash publication |","| P6 IR15 actual Core startup orphan recovery |","| P6 affected old account fixture qualification |","| P6 native target frozen validation |","| P6 actual Root module image context |","| P6 native peer CLOCK and Frozen boundary |")
for prefix in prefixes:
    value=next(line for line in source_lines if line.startswith(prefix))
    indexes=[i for i,line in enumerate(main) if line.startswith(prefix)]
    if indexes:
        assert len(indexes)==1
        main[indexes[0]]=value
    else:
        i=next(i for i,line in enumerate(main) if line.startswith("| Phase 6 full closure ("))
        main.insert(i+1,value)
i=next(i for i,line in enumerate(main) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
main[i]=next(line for line in source_lines if line.startswith("- 2026-10-30 (ROOT الحالي):"))
assert path.read_bytes()==original
path.write_text("\n".join(main)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): synchronize native qualification and exact Core recovery next step"],["git","push","origin","main"]):
    subprocess.run(command,cwd=root,check=True)
memory=Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original=memory.read_bytes()
mlines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(mlines) if line.startswith("CURRENT2026-10-30 user transfer:"))
mlines[i]="CURRENT2026-10-30 user transfer: "+next(line for line in source_lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).split("):** ",1)[1]
assert memory.read_bytes()==original
memory.write_text("\n".join(mlines)+"\n",encoding="utf-8",newline="\n")
