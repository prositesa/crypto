from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
ready=json.loads((root/".cache/p6-full-closure/full-offline-release-v1/ready-static.json").read_text(encoding="utf-8"))
path=repo/ready["file"]
raw=path.read_bytes()
assert b"\r\n" not in raw and hashlib.sha256(raw).hexdigest()==ready["sha256"]
for name,sha in ready["actual_frozen_inputs_sha256"].items():
    assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==sha,name
handoff=repo/"docs/HANDOFF.md"
lines=handoff.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]=lines[ix].replace("sourcefull-offlinetest1staticREADY46216f32 returnedROOT/nativeUNRUN", "ADOPTEDfull-offlinetest1exact46216f32/staticGREEN/2ordinary+6actualROOTcontrolsUNRUN")
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 full offline SafeBox release runtime qualification |"))
lines[ix]="| P6 full offline SafeBox release runtime qualification | ROOT01a187fc / win-naji; integratedPR48 | Exactnewtest46216f32/staticGREEN; unchangedloadera30f/runtime757d/main09d/export7beb/all175MANIFESTrowsheld. Twoordinarynegativecontrols andactualtwo-stageROOT6UNRUN. Preparergeneratesactual87moduleclosure/allMANIFESTrows/RFCpublicfixtureEd25519; Linux-ownedexportvolumethenRO+4lockedx86wheelvolume, noST_RDONLY/identity/guardwaiver. Earlierrecovery26stillruntime_buildUNRUN; noARM/wholephaseacceptance. |"
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: حُفظ شاهد تثبيت الإصدار الكامل من الحزم المقفلة؛ فحوص المصدر ناجحة، والتنفيذ الفعلي داخلLinuxلم يبدأ بعد. إصلاح بياناتWindowsالثاني لدى مالك الأداة، وكل الإخفاقات محفوظة. السادسة مفتوحة."
handoff.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add",ready["file"],"docs/HANDOFF.md"],["git","commit","-m","test(p6): qualify complete offline SafeBox installation and real process identity"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
