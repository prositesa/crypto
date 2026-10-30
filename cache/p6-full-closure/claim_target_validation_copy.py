from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/target-validation-976"
base.mkdir(exist_ok=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,encoding="utf-8").strip()
assert head=="976a3479011285dbffa1e935f53a3074105c38bd"
review=root/".cache/p6-full-closure/integrated-review-20261030.json"
assert hashlib.sha256(review.read_bytes()).hexdigest()=="fd00da1cec82d4bde6b0248d829b2e3575b6073b3033d8fdeb88a7f525c4a7e6"
claim={"owner":"ROOT01a187fc / win-naji","source":head,
       "kind":"temporary managed detached review copy, no independent project/memory",
       "reason":"Active PR48 has disjoint worker untracked Corecrashtest; official target snapshot includesuntracked. Isolate immutable committed976 for concurrentvalidation without moving/removing/committing unfinished worker bytes.",
       "cache_and_memory_owner":"C:/Users/NSDAA/CRYPTO existing canonical only",
       "commands":"Existing official linux_gate.py router-pytest --leg B -- explicitclock/guard/newfactoryaffectedselectors. No emulation/producttests/RootSSH/RouterOS/deploy/sourcechanges. Actualsinglelock and all officialcleanup/judging unchanged.",
       "limits":"ActualUID1000 target does not prove Root/1120/Core1001/crosscontainerRO/P0. Source/pack/sourceidentity beforeafter; no skippedorfocusedresultaswholephase.",
       "lifecycle":"Reuse returnedreviewcopy for frozenchecks; archive createdmanagedcopy after no longer needed, preserveanyresultcanonical. No forcecheckout/reset/userprojectdeletion."}
(base/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" SAMEintegratedreviewfd00da1c retainsIR01-13CLOSED andIR14CorepublisherMAJOROPEN; otherproduction/clock/context sourcepinsheld, cleanupsourceindependentlyassessed/authoredtest898aexcluded. ROOTclaimtarget-validation-976 isolatedtemporarymanagedreviewcopy atcommitted976 onlyforofficialnativeARMchecks whileworkernewtestWIP remainsuntouched; canonicalcache/memoryonly/no newtasklane/sourcebranch."
row="| P6 native target frozen validation | ROOT01a187fc / win-naji | CLAIM target-validation-976/claim.json temporarymanageddetachedreviewcopy976; isolateofficialsnapshotfromactiveworkerWIP. Existingofficialrouter-pytest B/one-lock/cleanup, explicitnonrootclock/guard/newfactoryscope only. ActualRootbroker absent81d503d3; no Root/P0/RO/fullphaseclaim. Copycreation/nativeUNRUN; archiveafteruse. |"
assert not any(line.startswith("| P6 native target frozen validation |") for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i+1,row)
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" تُعزل نسخة تحقق مؤقتة من المصدر المحفوظ لتشغيل فحوص الراوتر الرسمية بالتوازي، دون لمس شاهد الانقطاع الجاري."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim isolated immutable target validation alongside crash control"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
