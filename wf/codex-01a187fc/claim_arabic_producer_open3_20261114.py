from __future__ import annotations
import hashlib,json,subprocess
from datetime import datetime,timezone
from pathlib import Path
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1/open3-repair-v1";e.mkdir(parents=True)
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,text=True,encoding="utf-8",capture_output=True,check=True).stdout
assert git("rev-parse","HEAD").strip()=="5abcd7950abf4324585b380c0370dc7687b65943"
assert not git("status","--porcelain") and not git("diff","--cached","--name-only")
p=h/"packaged-assets-open3-repair-claim-v1/CLAIM.json";raw=p.read_bytes();assert sha(raw)=="30c75dca327fa3dc719b611dc93dea3988c85c81aaffc62e8e7c06aa4000db79";claim=json.loads(raw)
for path,digest in {**claim["source_paths2_before"],**claim["other4_source6_held"],**claim["fixed_existing3"]}.items():assert sha((w/path).read_bytes())==digest,path
for path in (*claim["source_paths2_before"],"AGENTS.md","docs/HANDOFF.md"):
    dest=e/"before"/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((w/path).read_bytes())
# Declared before changing private cleanup signatures; the old39 only consume original _read(rootfd,spec), which remains exact.
companion={"before_source":claim["source_paths2_before"],"private_change":"_close_all becomes a before-IO factory retaining native close/fstat and actual original _Handle slot descriptor getters; _finish becomes a before-IO factory retaining that real retire closure. _read/_load capture both before IO and call only retained closures after effects. _open protects every nativeFD before fallible constructor/registration and captures native fallback closer beforehand. __new__/metaclass constructors are finitely sealed.","public_and_existing_test_inputs":"PortalAssets noargs/select/check and _read(rootfd,spec)/_Spec/_SPECS remain unchanged. No old39 test/helper/decorator/payload/oracle change is needed; all old AST will be held. No incoming callback/path/authority API is added; closures are private actual cleanup operations only.","limits":"Source proposal inside Root claim only; no execution or closure claim."}
(e/"PRIVATE_COMPANION_BEFORE_EDIT.json").write_bytes((json.dumps(companion,indent=2)+"\n").encode("utf-8"))
hf=w/"docs/HANDOFF.md";lines=hf.read_text(encoding="utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s];b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")];c=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(c)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 OPEN3 repair SOURCE CLAIMED originaltransport/win-naji afterRoot30c75dca/main312460a BEFOREEDIT. Published5abcd/source6/CP09e/static226127 is historicalSOURCE ONLY39UNRUN; producerindependent418f6158 OPEN3 actualcleanupalias dispatch aftersourceHOLD, nativeopen-to-receipt allocationgap, missinginternal__new__ origin. No executedexploit/runtimeREDinferred. OwnHF-onlyclaim precedes source2+boundedAGENTS lesson; other4+fixedJS/font/OFL/app/core/security/Domain/grants held. BEFORE privatecleanupfactory companion saved atH/packaged-assets-author-v1/open3-repair-v1/PRIVATE_COMPANION_BEFORE_EDIT.json; old39 public/testinputs remain unchanged. NEXT retainoriginalcleanup/slot/nativeops beforeIO, exception-safe every acquiredFD, finiteactualconstructors +causalinterposition/sourcecontrols/static/inverses/freeze/push then cleanreturn. No productimports/pytest/build/PG/native/main; same199HTTP/full6OPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; SAME199 producerOPEN3 SOURCE REPAIR ACTIVE; [Draft199](https://github.com/prositesa/crypto/pull/199) | Rootbeforeclaim30c75/main312; ownHFclaimfirst. Onlyassets/test_assets+boundedAGENTS; old39UNRUN/allotherbytesheld. Independent418fOPEN3 sourceonly. NEXT retainedcleanup/immediateFDs/constructororigins+causaltests/static/freeze thenRootreview/gates; HTTP/package/native/full6OPEN. |"
lines[c[0]]="- المرحلة٦ مفتوحة. مصدر تغليف العربية محفوظ؛ أظهرت المراجعة ثلاث ثغرات مصدرية في تنظيف الموارد وتتبعFD وأصل الإنشاء. يجري إصلاحها مع ضوابط سببية قبل التشغيل، والاختبارات السابقة التسع والثلاثون مازالت غير مشغّلة. ربطHTTP وقبول الخدمة والمرحلة باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
git("add","--","docs/HANDOFF.md");assert git("diff","--cached","--name-only").splitlines()==["docs/HANDOFF.md"]
assert subprocess.run(["git","show",":docs/HANDOFF.md"],cwd=w,capture_output=True,check=True).stdout==hf.read_bytes()
git("commit","-m","Claim finite package producer source repairs before edits");git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head
assert not git("status","--porcelain")
result={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"claim_sha256":sha(raw),"source2_before":claim["source_paths2_before"],"clean":True,"source_edit":False}
(e/"BEFOREEDIT_CLAIM_COMMIT.json").write_bytes((json.dumps(result,indent=2)+"\n").encode("utf-8"));print(json.dumps(result,indent=2))

