from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1"; c=e/"checkpoint-002-final-source6"
def sha(raw:bytes)->str:return hashlib.sha256(raw).hexdigest()
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,text=True,encoding="utf-8",capture_output=True,check=True).stdout
def put(name:str,obj:object)->str:
    raw=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode("utf-8");(c/name).write_bytes(raw);return sha(raw)
cp_raw=(c/"CHECKPOINT.json").read_bytes();assert sha(cp_raw)=="09e75d41cda6946464d337cf35eff23a254d19a6bf3a10f8e7d4c7760e85f5af";cp=json.loads(cp_raw)
assert git("rev-parse","HEAD").strip()=="050a8aba7a26612d2fa714fb750b60d1857fccb4"
assert not git("diff","--cached","--name-only")
for path,digest in {**cp["source_paths6"],**cp["fixed_existing3"]}.items():assert sha((w/path).read_bytes())==digest,path
hf=w/"docs/HANDOFF.md";raw=hf.read_bytes();(c/"HANDOFF.before.bin").write_bytes(raw);lines=raw.decode("utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s];b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")];d=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 packaged initial6 FINAL_SOURCE_HOLD CP09e75d41 atH/packaged-assets-author-v1/checkpoint-002-final-source6; sourceproofd7f99552/static004226127PASS2/selectorsbac0c6e6 literal12fn39cases ALLUNRUN. Genuine noargfinitePortalAssets source has exact6 ownpackaged bytes/routes/MIME/originalSHELLvsHASHED_STATIC, anchorednofollow/nonblock/singlelink/size+one/hash/FD-pathcurrentness/read-onlycleanup, declaringhelpers+operands/ownedimmutableentry checks. pyprojectaddsONLY6literalresources+narrowstatic/static.* exclusion; index/CSS/PROV ONLY3hashrefs+4hashsizefacts, wholebyte/deepTOMLinverses exact. JSade5/fontce85/OFL07fc fixed; originalJS47/C0bc489+3d434/fontproof reused onlyunchangedinputs, preview4c3 historicalNOTcandidatequalification. CoherentWIP050a/initial7150Ruff2formatRED +teststatic3baaeRuff4Mypy4 +dd978Ruff1 and preparationTypeError/StopIteration/quotingSyntaxError retained; all corrected onlysourcepreparation, no runtimeREDcureclaim. Currentnew39 actualFS/source/entry/wheel/RECORD/installedproducer controls AUTHOREDnotexecuted. Root owns integratedsource review, qualified198H5 ordinarydependency/appsecurity servingclaim/grants/originalgates/runtime/browser/nativeUID/TLS/default/release. No app/core/security/Domain/Root edits; no HTTP/publicauthgrant inferred. Source+Gitcustody returned clean afterpush; SAME199/full6 remainOPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; packaged initial6 FINAL SOURCE HOLD; [Draft199](https://github.com/prositesa/crypto/pull/199) | CP09e75d41/proofd7f995/static226127PASS2/12fn39ALLUNRUN. Exactfinite package/hashlinks source6; fixedJS/font/OFL; allotherpathsheld. OldWIP/staticrefusals retained, no selfC0/runtimecredit. NEXT Rootintegratedreview+198H5qualifiedordinarymerge thenexplicitHTTPserving/package/grants/gates/actual39/browser/nativecohort. Full6OPEN; authorclean custodyreturn. |"
lines[d[0]]="- المرحلة٦ مفتوحة. اكتمل مصدر منتج تغليف أصول العربية وروابط المحتوى فيPR199 وفحوصه الساكنة، مع٣٩ حالة مكتوبة لم تُشغّل. ملفاتJS والخط والترخيص ثابتة، والأخطاء السابقة محفوظة. اعتمادالمراجعة وربطHTTP بعد دمجالصحة المؤهل واختباراتالتوزيعة والخدمة والتشغيلالأصلي مازالت مطلوبة؛ ليس هذا إغلاقًا للواجهة أوالمرحلة."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
paths=list(cp["source_paths6"])
git("add","--",*paths,"docs/HANDOFF.md")
# Three files already moved with WIP; this commit stages actual changed subset only.
staged=git("diff","--cached","--name-only").splitlines()
assert set(staged)<={*paths,"docs/HANDOFF.md"} and {"src/trader_dash/assets.py","tests/unit/dash/test_assets.py","docs/HANDOFF.md"}<=set(staged),staged
for path in (*paths,"docs/HANDOFF.md"):
    index=subprocess.run(["git","show",":"+path],cwd=w,capture_output=True,check=True).stdout
    assert index==(w/path).read_bytes(),path
git("commit","-m","Complete finite packaged Arabic asset producer source")
git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();remote=git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0];assert head==remote
assert not git("status","--porcelain")
for path,digest in cp["source_paths6"].items():
    published=subprocess.run(["git","show","HEAD:"+path],cwd=w,capture_output=True,check=True).stdout
    assert sha(published)==digest and published==(w/path).read_bytes(),path
receipt={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"tracked_count":len(git("ls-files").splitlines()),"remote_head":remote,"checkpoint_sha256":sha(cp_raw),"source_paths6":cp["source_paths6"],"fixed3":cp["fixed_existing3"],"staged_actual_names":staged,"clean":True,"runtime_tests":"39UNRUN","status":"SOURCE_ONLY_RETURN_CUSTODY"}
put("SOURCE_COMMIT.json",receipt)
# Preserve exact current PR metadata first, then update this owned draft only.
gh=Path("C:/Program Files/GitHub CLI/gh.exe")
def cli(*args:str)->bytes:return subprocess.run([str(gh),*args],cwd=w,capture_output=True,check=True).stdout
current=cli("pr","view","199","--repo","prositesa/crypto","--json","number,title,body,state,isDraft,headRefOid,headRefName,baseRefName")
(c/"PR.before.json").write_bytes(current);pr=json.loads(current)
assert pr["isDraft"] is True and pr["state"]=="OPEN" and pr["headRefName"]=="codex/p6-portal-arabic-assets" and pr["headRefOid"]==head
body="""Implements the minimum local Arabic portal assets and their finite package producer for the existing L12 interface. The package declares exactly six resources, uses content-hash URLs, and reads its own installed files through bounded Linux nofollow descriptors with file identity, single-link, size and hash checks. Original JavaScript, bundled font and OFL bytes remain fixed.

The new loader returns only its original immutable entries and checks the declaring operations and selected operands before IO and later use. Packaging adds six literal data paths with a narrow exclusion for the data-only static directories. HTML/CSS changes are resource references only.

Validation: Ruff, formatting, strict Mypy and compile/AST passed on both new Python files. Twelve test functions contain 39 literal cases covering the real Linux filesystem, source/entry substitutions, cleanup and the original offline wheel/RECORD/installed producer. These 39 cases have not run. Earlier preparation/static refusals and the original source checkpoints are retained in canonical evidence.

This draft remains open: integrated source review, the qualified health198 dependency, HTTP serving integration, authoritative gates, actual package/browser/native cohorts, TLS/default provisioning and Phase6 acceptance are still required. Earlier visual checks and JavaScript DATA controls are reused only for unchanged inputs and do not qualify current HTTP or packaging.
"""
body=body.replace("\r\n","\n")
body_path=c/"PR_BODY.txt";body_path.write_bytes(body.encode("utf-8"));assert body_path.read_bytes()==body.encode("utf-8")
cli("pr","edit","199","--repo","prositesa/crypto","--title","Add local Arabic portal assets and finite packaged resource producer","--body-file",str(body_path))
after=cli("pr","view","199","--repo","prositesa/crypto","--json","number,title,body,state,isDraft,headRefOid,headRefName,baseRefName")
(c/"PR.after.json").write_bytes(after);after_pr=json.loads(after)
assert after_pr["body"].replace("\r\n","\n").rstrip("\n")==body.rstrip("\n")
assert after_pr["headRefOid"]==head and after_pr["isDraft"] is True and after_pr["state"]=="OPEN"
put("PR_QUALIFICATION.json",{"head":head,"body_sha256":sha(body.encode("utf-8")),"draft":True,"open":True,"auto_merge_enabled_by_this_task":False})
assert not git("status","--porcelain") and not git("diff","--cached","--name-only")
print(json.dumps(receipt,indent=2))

