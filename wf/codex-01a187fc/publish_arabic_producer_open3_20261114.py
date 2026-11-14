from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1/open3-repair-v1";c=e/"checkpoint-002-final-source6"
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,text=True,encoding="utf-8",capture_output=True,check=True).stdout
def put(name:str,value:object)->str:
    raw=(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode("utf-8");(c/name).write_bytes(raw);return sha(raw)
raw=(c/"CHECKPOINT.json").read_bytes();assert sha(raw)=="4039f1189dbb1d10e9032db10893a72a39fb6ebbf22a18d294467478eb6bd203";cp=json.loads(raw)
assert git("rev-parse","HEAD").strip()=="a81a120f0527a7038b57f55eceaac87d9cc65c10"
assert not git("diff","--cached","--name-only")
for path,digest in {**cp["source_paths6"],**cp["fixed_existing3"]}.items():assert sha((w/path).read_bytes())==digest,path
assert (w/"AGENTS.md").read_bytes()==(e/"before/AGENTS.md").read_bytes()+(e/"AGENTS_LESSON.txt").read_bytes()
put("QUALIFICATION_REFUSALS.json",{"first_freeze":"checkpoint-001-final-source6/REFUSAL.json","cause":"AST collector included deferred _Handle annotation as actual runtime consumption; corrected collector excludes deferred annotations only. Actual code/static/source identity unchanged.","other":"Three apply_patch context refusals from formatter layout before any effects; no source mutation or product execution on refused calls.","status":"PREPARATION_ONLY_NOT_PRODUCT_FAILURE_OR_RUNTIME_CREDIT"})
hf=w/"docs/HANDOFF.md";before=hf.read_bytes();(c/"HANDOFF.before.bin").write_bytes(before);lines=before.decode("utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s];b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")];d=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 producerOPEN3 source repair FINAL_HOLD CP4039f118 atH/packaged-assets-author-v1/open3-repair-v1/checkpoint-002-final-source6; producer2116298e/test8196d18f/sourceproof7245e384/static0078543PASS2/selectorsc16be3c8 new40selectors22da4f8a. Ownbeforeclaim a81a afterRoot30c75/main312 precedes edits. _read/_load capture original localretirement/failureclosures beforeIO; nativeclose/fstat/originalslotgetters-setter/identity comparison retained, nevercurrentmutablecleanuphelpers afterHOLD. _open protects actualFD throughconstructor/registration/identity allocations, partialappend receipt removedbeforefallback; actual__new__/metaclass/consumedsetters sealedbeforeconstruct. Old12fn39 allhelper/class/body/decorator/payload/oracleAST EXACT; added5fn40causalcases =>17fn79 ALLUNRUN, actualread/successcloseinterposition+allocationMemoryError/nativeclosesecondary/debt+zeroForeigndonor/allFDrestoration controls authored only. Other4+JS/font/OFL byteEXACT; no app/core/security/Domain/grants/API/assetpayload change. OneAGENTS lesson in samecommit; RootoriginalOPEN3 418f/source5ab/CP09e/static226127 retained notruntimeRED. RepairebaeRuff2Mypy1/e3deRuff1/1cc5Ruff1 and annotationcollector preparationrefusal preserved; currentexact007Ruff-format-strictMypy+compileAST PASS2. Sourcefixes pendingindependentdelta, NOselfC0/79runtime/native/build/gatecredit. NEXT Root independentdelta+198H5qualifiedordinarymerge/explicitservingclaim/originalPG/actual79/package/browser/nativeUID/TLS/default/full6. Source+Gitcustodyreturned clean afterremoteverify; SAME199/full6OPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; SAME199 OPEN3 repair FINAL SOURCE HOLD; [Draft199](https://github.com/prositesa/crypto/pull/199) | CP4039f118/proof7245e384/static8543PASS2; old39ASTexact+new40=17fn79ALLUNRUN. Other4/fixed3 held; oneAGENTS lesson. Original418fOPEN3/source5ab retained; no selfC0/runtimeclaim. NEXT Root independentdelta/198H5ordinarydependency/explicitHTTPserving/gates/actual79/package/browser/native/provision; full6OPEN. Clean authorcustodyreturn. |"
lines[d[0]]="- المرحلة٦ مفتوحة. حُفظ إصلاح مصدر تنظيف موارد تغليف العربية وتتبعFD وأصل المنشئين فيPR199. نجحت الفحوص الساكنة الحالية، وبقيت٣٩حالة سابقة بنصوصها وأضاف الإصلاح٤٠حالة سببية؛ جميعها غير مشغّلة. المراجعة المستقلة وربطHTTP واختبارات التوزيعة والخدمة والتشغيل الأصلي والقبول الشامل باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
paths=["src/trader_dash/assets.py","tests/unit/dash/test_assets.py","AGENTS.md","docs/HANDOFF.md"]
git("add","--",*paths);assert set(git("diff","--cached","--name-only").splitlines())==set(paths)
for path in paths:
    index=subprocess.run(["git","show",":"+path],cwd=w,capture_output=True,check=True).stdout;assert index==(w/path).read_bytes(),path
git("commit","-m","Retain original package resource cleanup and protect every acquired FD")
git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head
assert not git("status","--porcelain")
for path,digest in cp["source_paths6"].items():
    blob=subprocess.run(["git","show","HEAD:"+path],cwd=w,capture_output=True,check=True).stdout
    assert sha(blob)==digest and blob==(w/path).read_bytes(),path
result={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"tracked_count":len(git("ls-files").splitlines()),"remote_head":head,"checkpoint_sha256":sha(raw),"source6":cp["source_paths6"],"fixed3":cp["fixed_existing3"],"AGENTS_sha256":sha((w/"AGENTS.md").read_bytes()),"current_static":"8543a63588df9b1ba3a0df8fa16f1dbf96436b92b12ad95f46fdc68d9d3bc7e8","old39_AST_exact":True,"all79_runtime":"UNRUN","source_review":"PENDING_INDEPENDENT_DELTA_NOT_SELF_C0","index_empty":True,"clean":True,"custody":"RETURNED_ROOT_SOURCE_AND_GIT_HF"}
put("SOURCE_COMMIT.json",result)
gh=Path("C:/Program Files/GitHub CLI/gh.exe")
def cli(*args:str)->bytes:return subprocess.run([str(gh),*args],cwd=w,capture_output=True,check=True).stdout
previous=cli("pr","view","199","--repo","prositesa/crypto","--json","number,title,body,state,isDraft,headRefOid,headRefName");(c/"PR.before.json").write_bytes(previous);pr=json.loads(previous)
assert pr["headRefOid"]==head and pr["isDraft"] is True and pr["state"]=="OPEN"
body="""Adds the minimum local Arabic portal assets and their finite packaged resource producer for L12. Exactly six literal resources have content-hash routes and bounded Linux nofollow, single-link, size/hash and FD/path checks. Original JavaScript, font, OFL and the other package/hash-reference bytes remain fixed in the current repair.

The producer now retains original cleanup/native/field operations before IO and uses those retained operations on both failure and success paths. Every acquired descriptor is protected through constructor and registration failures, and the actual internal constructor hooks are checked before use. The original operation error, cleanup secondary and outstanding ownership remain distinct.

Validation: current Ruff, format, strict Mypy and compile/AST pass on both Python files. All original 39 cases and helper/test/class/decorator/payload/oracle ASTs are unchanged; 40 new causal cases cover actual open/read/close interposition, original allocation/close failures, constructor origins, zero foreign dispatch and healthy restoration. All 79 cases are unexecuted. Original source review OPEN3 and all earlier source/static/preparation evidence remain preserved; current independent delta closure is still required.

This remains a draft. The qualified health198 dependency, actual HTTP serving, authoritative gates and package/browser/native cohorts, TLS/default provisioning and Phase6 acceptance are open. Earlier JS/font/visual evidence is reused only for unchanged inputs and is not current HTTP or packaging acceptance.
"""
body_path=c/"PR_BODY.txt";body_path.write_bytes(body.encode("utf-8"))
cli("pr","edit","199","--repo","prositesa/crypto","--body-file",str(body_path))
after=cli("pr","view","199","--repo","prositesa/crypto","--json","body,state,isDraft,headRefOid");(c/"PR.after.json").write_bytes(after);after_pr=json.loads(after)
assert after_pr["headRefOid"]==head and after_pr["isDraft"] is True and after_pr["state"]=="OPEN"
assert after_pr["body"].replace("\r\n","\n").rstrip("\n")==body.rstrip("\n")
put("PR_QUALIFICATION.json",{"head":head,"body_sha256":sha(body.encode("utf-8")),"draft":True,"open":True,"auto_merge_enabled_by_this_task":False})
assert not git("status","--porcelain")
print(json.dumps(result,indent=2))

