from pathlib import Path
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" BEFOREMUTATION ROOTowns ordinaryintegration ONLY currentpublishedmain d742abe05 (sourcePR20verifiedmerge6d57/P5E4E11 anddocsuccessors), no mainwrite/auto-merge/phaseacceptance. ActivecoreWindows2andhelperobservationtest2pathsdisjointfromincomingmain; preserveWIPbytes/status, no stash/rebase/reset/force. Main docsconflicts reconcilecurrentP6Now/rows+allClaudeP5Now/decisions, sourceconflictmustinspectbeforeedit. ExistingCase/funcASTunchangedisNOTinputproof; qualify changedpackage/grant/config/API dependencies thenaffectedarchitecture BEFOREexpensivefullgate. ActualPR49published060b remainsseparatefuturedependency/unready; work-si5c4c7notmerged/copied. Reviewer batchcurrentprodsourcewillgetexactmergeinputdiff, no acceptedcomponentGREENreplaywithoutaffectedinputs."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: نجح تثبيتSAFEBOXوفحص هويته الفعلية فيLinuxالتطوير. بدأتُ دمج متطلبات الخامسة التي دُمجت فعليًا فيmainإلى فرع السادسة، ثم فحص أثرها قبل البوابة الشاملة؛ إصلاحا المراجعة وWindows مستمران بملكية منفصلة."
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim published main dependency integration"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
evidence=root/".cache/p6-full-closure/dependency-integration-20261030"
evidence.mkdir(exist_ok=True)
status=subprocess.check_output(["git","status","--short"],cwd=repo,text=True,encoding="utf-8")
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True,encoding="utf-8").strip()
protected=["scripts/deploy/build_image_context.py","tests/unit/deploy/test_image_context.py","deploy/router/brain_startup.py","tests/unit/deploy/test_brain_startup.py"]
import hashlib
records={p:{"sha256":hashlib.sha256((repo/p).read_bytes()).hexdigest()} for p in protected}
for p in protected:
    (evidence/(p.replace('/','--')+".before-main")).write_bytes((repo/p).read_bytes())
(evidence/"before-main.json").write_text(json.dumps({"head":head,"expectedmain":"d742abe05","status":status,"protected":records,"PR49":"UNMERGED/unready060b76312"},indent=2)+"\n",encoding="utf-8",newline="\n")
