from pathlib import Path
import json,hashlib,subprocess
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1/actual-pregate-runner2-repair-v1";e.mkdir(parents=True)
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def git(*a:str)->str:return subprocess.run(["git",*a],cwd=w,capture_output=True,text=True,encoding="utf-8",check=True).stdout
assert git("rev-parse","HEAD").strip()=="b8f2f23576ff8af9292299ab7dd64fce2bb30328";assert not git("status","--porcelain")
p=h/"packaged-assets-actual-pregate-runner2-claim-v1/CLAIM.json";raw=p.read_bytes();assert sha(raw)=="643270d4ab8294c3393e392e35b9837e5bb210b31d4ed658002594c574220013";claim=json.loads(raw)
for path,digest in claim["source_paths"].items():assert sha((w/path).read_bytes())==digest
for path in (*claim["source_paths"],"docs/HANDOFF.md","AGENTS.md"):
 dest=e/"before"/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((w/path).read_bytes())
hf=w/"docs/HANDOFF.md";lines=hf.read_text(encoding="utf-8").splitlines()
a=[i for i,s in enumerate(lines)if"PORTALARABIC_ASSETS CURRENT"in s];b=[i for i,s in enumerate(lines)if s.startswith("| P6 early local Arabic portal assets |")];d=[i for i,s in enumerate(lines)if s.startswith("- المرحلة٦ مفتوحة.")];assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 actualrunner2 PGRED repair SOURCE CLAIMED originaltransport/win-naji afterRoot643270/main02dbfb BEFOREEDIT. OriginalPGb8f/2551 RESULT107b1b66 REDlesson6 at test_assets545/609 captured-pipe subprocess.run timeout; assetruntimeNONE/all85UNRUN. OwnHFclaimfirst; ONLY test_assets runner2calls+finite owned-session/file-backed stdoutstderr helper/causalcontrol asneeded. Allproduction/other5/JS/font/OFL/AGENTS held, all85oracles/argv/payload/timeouts/wheel/extractedflow fixed. RootAA01/all85source review3f64 CLOSED0_SOURCE_ONLY onb8f; notnewrunnerqualification. NEXT originalowned-session/nativeboundedreap/independentcleanup/primarysecondary helper, exactdelta/static/inverse/census/freeze/push thenRootreview/PG/actualassetcontrols/198dependency/serving; noimports/pytest/build/PG/Docker/native/main. Full6OPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; SAME199 actualPG runner2 SOURCE ACTIVE; [Draft199](https://github.com/prositesa/crypto/pull/199) | PG107bREDlesson6capturedtimeout runner2;85UNRUN. Root3f64AA01/product+85SOURCEC0onb8f retained. ONLYtest_assets runnerhelper/calls, productallheld. NEXT owned-session/file-backed boundedrunner/source-static-proof thenRootdelta/PG/runtime/198serving. Full6OPEN. |"
lines[d[0]]="- المرحلة٦ مفتوحة. مراجعة مصدر الأصول والـ٨٥حالة أغلقت على نسختها، لكن البوابة الأصلية رفضت مشغّلي subprocess ذوي أنابيب الالتقاط والمهلة. يجري إصلاح مشغّل الاختبار فقط دون تغيير الأصول أو الأوامر أو المهل أو الضوابط؛ لم تُشغّل اختبارات الأصول بعد، وربطHTTP والقبول الشامل باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
git("add","--","docs/HANDOFF.md");assert git("diff","--cached","--name-only").splitlines()==["docs/HANDOFF.md"]
assert subprocess.run(["git","show",":docs/HANDOFF.md"],cwd=w,capture_output=True,check=True).stdout==hf.read_bytes()
git("commit","-m","Claim actual package pregate runner fixture repair before edits");git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head;assert not git("status","--porcelain")
v={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"root_claim_sha256":sha(raw),"source1_before":claim["source_paths"],"source_edit":False,"clean":True}
(e/"BEFOREEDIT_CLAIM_COMMIT.json").write_bytes((json.dumps(v,indent=2)+"\n").encode("utf-8"));print(json.dumps(v,indent=2))

