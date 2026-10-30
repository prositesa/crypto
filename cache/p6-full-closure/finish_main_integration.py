from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
evidence=root/".cache/p6-full-closure/dependency-integration-20261030"
def git(*args):
    return subprocess.check_output(["git",*args],cwd=repo,text=True,encoding="utf-8").strip()
assert git("rev-parse","MERGE_HEAD")==git("rev-parse","d742abe05")
assert git("rev-parse","HEAD")==git("rev-parse","dfab36e3a")
assert not git("diff","--name-only","--diff-filter=U")
staged=git("diff","--cached","--name-only").splitlines()
protected={"scripts/deploy/build_image_context.py","tests/unit/deploy/test_image_context.py","deploy/router/brain_startup.py","tests/unit/deploy/test_brain_startup.py"}
assert not(set(staged)&protected)
for name in staged:
    if name.endswith(".py"):
        ast.parse((repo/name).read_text(encoding="utf-8"))
checks=json.loads((evidence/"resolved-main-static.json").read_text(encoding="utf-8"))
assert len(checks)==3 and all(check["exit"]==0 for check in checks)
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]=lines[ix].replace("Static/inputarchitecture/nativequalificationUNRUN", "Resolved3sourcefilesRuff/format/strictmypy3GREENoncurrentpyproject; inputarchitecture/nativequalificationUNRUN")
lines[ix]+=" MAINordinarymergeexpectedparentsdfab36e3a+d742abe05; stagedincomingallPythonASTparseGREEN, activeagentWindows2/observationtest1excludedfrommergeindex. Existingreviewad0fd3a1 qualifiesonlyb3fsource, mergedinputsneednewbatchqualification; no fullphase/PRmerge-ready."
ix=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[ix]+=" Ordinarypublishedmainintegrationdfab+d742 internalPR48/static3GREEN; changeddependencyarchitecture+nativeUNRUN, no mainmerge/releaseacceptance."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: حُلّت تعارضات دمج متطلباتmainمع حفظ مسار العقول وإعدادات المسارين. نجحت فحوص المصدر والتنسيق والأنواع للملفات الثلاثة؛ فحص الربط والمعمارية بعد الدمج باقٍ، ولا قبول كامل للسادسة أو نشر بعد."
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=repo,check=True)
subprocess.run(["git","commit","-m","Merge published main dependencies while preserving brain service composition"],cwd=repo,check=True)
head=git("rev-parse","HEAD")
parents=git("show","-s","--format=%P",head).split()
assert parents==[git("rev-parse","dfab36e3a"),git("rev-parse","d742abe05")]
receipt={"head":head,"parents":parents,"tree":git("rev-parse",head+"^{tree}"),"staged_incoming_files":len(staged),"source_AST_parse":True,"scoped_static_checks":checks,"active_WIP_excluded":sorted(protected),"status":git("status","--short"),"qualification":"INTERNAL_INTEGRATION_SOURCE_ONLY; affectedarchitecture/native/fullgates/review/target/verifiedmainPRmerge/release/deploy OPEN","user_decision_record":"docs/spec/readme-answers.md 2026-10-30 phases10-20dependencyreference"}
(evidence/"ordinary-main-merge.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","push","origin","claude/p6-attestd-runkinds"],cwd=repo,check=True)
print(json.dumps({"head":head,"parents":parents,"source_AST_parse":True,"scoped_static_GREEN":True,"qualification":"NATIVE_AND_ARCHITECTURE_UNRUN"}))
