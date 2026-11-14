from pathlib import Path
import hashlib,json,subprocess
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1/aa01-boundary-v1";e.mkdir(parents=True)
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,capture_output=True,text=True,encoding="utf-8",check=True).stdout
assert git("rev-parse","HEAD").strip()=="3f713cbe0c4544c4e0e722a6816ac8c815b906de"
assert not git("status","--porcelain") and not git("diff","--cached","--name-only")
p=h/"packaged-assets-aa01-boundary-claim-v1/CLAIM.json";raw=p.read_bytes();assert sha(raw)=="905dc528500058d6926b40f7b8869797bf243737ced67891a69a98eda198376f";claim=json.loads(raw)
for path,digest in {**claim["source2_before"],**claim["other4_source6_held"]}.items():assert sha((w/path).read_bytes())==digest,path
for path in (*claim["source2_before"],"docs/HANDOFF.md","AGENTS.md"):
    dest=e/"before"/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((w/path).read_bytes())
hf=w/"docs/HANDOFF.md";lines=hf.read_text(encoding="utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s];b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")];d=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 AA01 remainingboundary SOURCE CLAIMED originaltransport/win-naji afterRoot905dc/main de487 BEFOREEDIT. OwnHFclaimfirst; original3f/source2116/test8196/CP4039/static8543/17fn79ALLUNRUN retained. Independent9b518c closes02+03SOURCEONLY and original01read/successcleanup butfirstrootFSTAT-beforecapture/_open precaptureentry remainsOPEN1. FixONLYassets/test_assets: originalcleanupnativecaps beforefirstIO plusfresh_openentrygate; append genuine rootfstat/preopen zeroforeign/noFDleak/oldanchorsretired/restoration controls. Existing79 allbody/helper/decorator/payload/oracles fixed, other4/JS/font/OFL unchanged, no duplicateAGENTSlesson. NEXT boundedsource2/static/inverse/census/freeze/push thenRootdelta/gates; no imports/pytest/build/PG/native/main. Same199/HTTP/full6OPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; SAME199 AA01 boundary SOURCE ACTIVE; [Draft199](https://github.com/prositesa/crypto/pull/199) | Rootclaim905dc/main de487; ownHFfirst. Onlyassets/test_assets; old79UNRUN/allotherbytesheld. Review9b51 closed02+03/remaining01. NEXT beforefirstIOretention/openentryguard+causalcontrols/static/freeze; Roothealth198dependency/serving/gates/native/full6OPEN. |"
lines[d[0]]="- المرحلة٦ مفتوحة. مراجعة تغليف العربية أغلقت ملاحظتين مصدرًا، وبقي حد التقاط التنظيف قبل أولfstat والتحقق عند دخول الفتح. يجري إصلاحه دون تغيير الحالات الـ٧٩ أو الأصول، وكل اختبارات المنتج والتوزيعة مازالت غير مشغّلة. ربطHTTP وقبول الخدمة والمرحلة باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
git("add","--","docs/HANDOFF.md");assert git("diff","--cached","--name-only").splitlines()==["docs/HANDOFF.md"]
assert subprocess.run(["git","show",":docs/HANDOFF.md"],cwd=w,capture_output=True,check=True).stdout==hf.read_bytes()
git("commit","-m","Claim remaining package cleanup capture boundary before edits");git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head
assert not git("status","--porcelain")
result={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"claim_sha256":sha(raw),"source2_before":claim["source2_before"],"source_edits":False,"clean":True}
(e/"BEFOREEDIT_CLAIM_COMMIT.json").write_bytes((json.dumps(result,indent=2)+"\n").encode("utf-8"));print(json.dumps(result,indent=2))

