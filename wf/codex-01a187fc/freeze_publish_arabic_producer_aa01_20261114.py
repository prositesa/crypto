from pathlib import Path
import ast,difflib,hashlib,json,subprocess
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1/aa01-boundary-v1";c=e/"checkpoint-001-final-source6";c.mkdir()
def sha(raw:bytes)->str:return hashlib.sha256(raw).hexdigest()
def put(name:str,obj:object)->str:
    raw=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode("utf-8");(c/name).write_bytes(raw);return sha(raw)
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,text=True,encoding="utf-8",capture_output=True,check=True).stdout
claimraw=(h/"packaged-assets-aa01-boundary-claim-v1/CLAIM.json").read_bytes();assert sha(claimraw)=="905dc528500058d6926b40f7b8869797bf243737ced67891a69a98eda198376f";claim=json.loads(claimraw)
assert git("rev-parse","HEAD").strip()=="e9009d58cecfa35756cd0fa1c00aab94a5f9be5a"
assert not git("diff","--cached","--name-only")
oldcp=json.loads((h/"packaged-assets-author-v1/open3-repair-v1/checkpoint-002-final-source6/CHECKPOINT.json").read_bytes())
source={}
for path in (*claim["source2_before"],*claim["other4_source6_held"]):
    raw=(w/path).read_bytes();p=c/"SOURCE"/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);source[path]=sha(raw)
for path,digest in {**claim["other4_source6_held"],**oldcp["fixed_existing3"]}.items():assert sha((w/path).read_bytes())==digest,path
assert (w/"AGENTS.md").read_bytes()==(e/"before/AGENTS.md").read_bytes()
for path,digest in oldcp["effective6"].items():
    actual=r/path if path.startswith(".cache/") else w/path
    assert sha(actual.read_bytes())==digest,path
    if not path.startswith(".cache/"):assert sha((r/path).read_bytes())==digest,path
oldtest=ast.parse((e/"before/tests/unit/dash/test_assets.py").read_text(encoding="utf-8"));newtest=ast.parse((w/"tests/unit/dash/test_assets.py").read_text(encoding="utf-8"))
oldnodes={n.name:n for n in oldtest.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newnodes={n.name:n for n in newtest.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
for name,node in oldnodes.items():assert ast.dump(node,include_attributes=False)==ast.dump(newnodes[name],include_attributes=False),name
oldprod=ast.parse((e/"before/src/trader_dash/assets.py").read_text(encoding="utf-8"));newprod=ast.parse((w/"src/trader_dash/assets.py").read_text(encoding="utf-8"))
olddefs={n.name:n for n in oldprod.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};newdefs={n.name:n for n in newprod.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
changed=[name for name,node in olddefs.items() if ast.dump(node,include_attributes=False)!=ast.dump(newdefs[name],include_attributes=False)]
assert changed==["_open","_read"],changed
# Exact original source guard at _open entry precedes all alias captures/acquisition.
op=newdefs["_open"];assert isinstance(op,ast.FunctionDef) and isinstance(op.body[0],ast.If)
assert isinstance(op.body[1],ast.Expr) and isinstance(op.body[1].value,ast.Call) and isinstance(op.body[1].value.func,ast.Name) and op.body[1].value.func.id=="_ORIGINAL_ORIGIN"
rd=newdefs["_read"];assert isinstance(rd,ast.FunctionDef)
first_try=next(n for n in rd.body if isinstance(n,ast.Try))
assignments={n.targets[0].id:n for n in rd.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
assert {"close_all","finish","native_stat"}<=assignments.keys()
assert all(assignments[name].lineno<first_try.lineno for name in ("close_all","finish","native_stat"))
assert isinstance(first_try.body[0],ast.Assign) and isinstance(first_try.body[0].value,ast.Call) and isinstance(first_try.body[0].value.func,ast.Name) and first_try.body[0].value.func.id=="native_stat"
assert isinstance(first_try.body[1],ast.Expr) and isinstance(first_try.body[1].value,ast.Call) and isinstance(first_try.body[1].value.func,ast.Name) and first_try.body[1].value.func.id=="_ORIGINAL_ORIGIN"
inverse={}
for path in claim["source2_before"]:
    before=(e/"before"/path).read_bytes();after=(w/path).read_bytes();delta=list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True),after.decode("utf-8").splitlines(keepends=True)))
    assert "".join(difflib.restore(delta,1)).encode("utf-8")==before and "".join(difflib.restore(delta,2)).encode("utf-8")==after
    dest=c/"INVERSE"/(path+".json");dest.parent.mkdir(parents=True,exist_ok=True);raw=(json.dumps(delta,ensure_ascii=False)+"\n").encode("utf-8");dest.write_bytes(raw);inverse[path]={"before":sha(before),"after":sha(after),"complete_reversible_byte_delta":sha(raw)}
census=[]
for node in newtest.body:
    if isinstance(node,ast.FunctionDef) and node.name.startswith("test_"):
        count=1
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
                names=ast.literal_eval(dec.args[0]);names=names.split(",") if isinstance(names,str) else names;assert "request"not in [x.strip() for x in names]
                vals=dec.args[1];assert isinstance(vals,(ast.List,ast.Tuple));count*=len(vals.elts)
        census.append({"selector":"tests/unit/dash/test_assets.py::"+node.name,"literal_cases":count,"old79":node.name in oldnodes})
assert len(census)==20 and sum(x["literal_cases"] for x in census)==85
assert len([x for x in census if x["old79"]])==17 and sum(x["literal_cases"] for x in census if x["old79"])==79
selectors=put("SELECTORS.json",[x["selector"] for x in census]);newselectors=put("NEW6_SELECTORS.json",[x["selector"] for x in census if not x["old79"]])
staticraw=(e/"static-002-all2/RESULT.json").read_bytes();static=json.loads(staticraw);assert static["status"]=="STATIC_PASS"
for path,digest in static["after"].items():assert source[path]==digest,path
for path in claim["source2_before"]:compile((w/path).read_bytes(),path,"exec")
assert set(git("diff","--name-only").splitlines())==set(claim["source2_before"])
proof={"rootclaim_sha256":sha(claimraw),"own_beforeedit_claim_head":"e9009d58cecfa35756cd0fa1c00aab94a5f9be5a","review_open_boundary":"9b518c086a7af7cb8fdfe59aa461f188d65a181030e1786a6f8dcab4c61464bc","changed_product_functions":changed,"other_product_definitions_AST_exact":[name for name in olddefs if name not in changed],"all_old79_test_helper_class_body_decorator_payload_oracles_AST_exact":list(oldnodes),"public_private_input_signatures":"UNCHANGED","source_remedy":"Original cleanup factories and native root-stat captured before first root-stat/any owned IO; native root stat occurs inside original retained cleanup try and fresh original-source check precedes downstream helper use. _open starts with exact origin/code guard before capturing close/stat/open and before any acquisition, then uses retained native open. Existing FD registration/fallback/constructor/primary-secondary/success cleanup unchanged.","whole_byte_inverse2":inverse,"source6":source,"other4_exact":claim["other4_source6_held"],"fixed3_exact":oldcp["fixed_existing3"],"AGENTS":"Existing before-IO rule unchanged; no duplicate.","effective6":oldcp["effective6"],"controls":census,"cases":{"old79_AST_exact":79,"new_cases":6,"all85":"UNRUN"},"current_static_sha256":sha(staticraw),"static_scope":"Ruff/format/strictMypy/compileAST exact2 only; no imports, pytest, build, PG, Docker/native/router.","reuse":"Original source3f/CP4039/static8543/oldreviews418f+9b51 retained on their sources; all79 remainedUNRUN. JS47/font/OFL/browser no reexecution or newcandidate runtimecredit.","status":"AA01_SOURCE_REMEDY_PENDING_INDEPENDENT_DELTA_NOT_SELF_C0","remaining":"Root independent producer delta and tests/full6 source review/currentPG2551; actual85/build/wheel; qualified198dependency+HTTPserving; nativeRole/provision/TLS/default/fullPhase6 OPEN."}
proofsha=put("SOURCE_PROOF.json",proof)
cp={"at":datetime.now(timezone.utc).isoformat(),"status":"FINAL_AA01_BOUNDARY_SOURCE_HOLD_PENDING_DELTA","source_paths6":source,"fixed_existing3":oldcp["fixed_existing3"],"source_proof_sha256":proofsha,"current_static_sha256":sha(staticraw),"selectors_sha256":selectors,"new6_selectors_sha256":newselectors,"functions":20,"literal_cases":85,"old79_AST_exact":True,"runtime":"ALL85_UNRUN","effective6":oldcp["effective6"]}
cpsha=put("CHECKPOINT.json",cp)
hf=w/"docs/HANDOFF.md";before=hf.read_bytes();(c/"HANDOFF.before.bin").write_bytes(before);lines=before.decode("utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s];b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")];d=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 AA01 boundary source repair FINAL_HOLD CP{cpsha[:8]} atH/packaged-assets-author-v1/aa01-boundary-v1/checkpoint-001-final-source6; proof{proofsha[:8]}/staticb8ba0e41PASS2/selectors{selectors[:8]}/new6{newselectors[:8]}. Ownbeforeclaim e900 afterRoot905dc/main de487 precedes source2. ONLY_open/_read productASTchanged: cleanup/nativecaps retained beforefirstrootFSTAT/anyI/O, rootstat inside originalretainedcleanuptry+postsourcecheck; fresh_openentryguard beforecapturingclose/stat/open/acquiring. AllfixedFDreceipt/constructors/successretirement/primarysecondary logic exact. Allold17fn79 helpers/classes/body/decorators/payload/oraclesASTexact; append3fn6 literal rootfstat c_call/c_return/direct+owner/preopen/lateranchor zeroforeign/noFDleak/oldanchorsretired/restoredhealthy =>20fn85ALLUNRUN. Other4+JS/font/OFL/package refs/pyproject+AGENTS unchanged. Original418f/9b51/3f/CP4039/static8543 preserved sourceonly, NOexecutedexploit/runtimeREDcure/selfC0. ExactcurrentRuff-format-strictMypy/compileAST PASS2; no productimports/tests/build/gates/native/main. NEXT Rootdelta/testsreview/currentPG/actual85/qualified198H5ordinarydependency/explicitHTTPserving/browser/nativeUID/provision/TLS/default/full6. Same199/full6OPEN; source+Gitcustody returned clean afterremoteverify."
lines[b[0]]=f"| P6 early local Arabic portal assets | originaltransport / win-naji; SAME199 AA01 FINAL SOURCE HOLD; [Draft199](https://github.com/prositesa/crypto/pull/199) | CP{cpsha[:8]}/proof{proofsha[:8]}/staticb8baPASS2; old79ASTexact+new6 =>20fn85ALLUNRUN. Only_open/_read productiondelta; other4/fixed3/AGENTS held. Review9b51 originalOPEN1retained pendingcurrentdelta. NEXT Rootreview/currentPG/actual85+198qualifiedordinarymerge/HTTPserving/native/provision/full6. Authorclean custodyreturn. |"
lines[d[0]]="- المرحلة٦ مفتوحة. حُفظ إصلاح حد التقاط تنظيف تغليف العربية قبل أولfstat والتحقق عند دخول الفتح. نجحت الفحوص الساكنة، وبقيت الحالات الـ٧٩ بنصوصها وأُضيفت٦حالات حدية؛ جميع الـ٨٥ غير مشغّلة. المراجعة الحالية وربطHTTP واختبارات التوزيعة والخدمة والتشغيل الأصلي والقبول الشامل باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
paths=[*claim["source2_before"],"docs/HANDOFF.md"];git("add","--",*paths);assert set(git("diff","--cached","--name-only").splitlines())==set(paths)
for path in paths:assert subprocess.run(["git","show",":"+path],cwd=w,capture_output=True,check=True).stdout==(w/path).read_bytes(),path
git("commit","-m","Capture package retirement before root stat and guard open entry");git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head
assert not git("status","--porcelain")
for path,digest in source.items():assert sha(subprocess.run(["git","show","HEAD:"+path],cwd=w,capture_output=True,check=True).stdout)==digest
result={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"count":len(git("ls-files").splitlines()),"remote_head":head,"checkpoint_sha256":cpsha,"proof_sha256":proofsha,"source6":source,"fixed3":oldcp["fixed_existing3"],"static_sha256":sha(staticraw),"selectors_sha256":selectors,"new6_selectors_sha256":newselectors,"all85":"UNRUN","old79_AST_exact":True,"clean":True,"custody":"SOURCE_GIT_HF_RETURNED_ROOT","review":"PENDING_DELTA_NOT_SELF_C0"}
put("SOURCE_COMMIT.json",result)
gh=Path("C:/Program Files/GitHub CLI/gh.exe")
def cli(*args:str)->bytes:return subprocess.run([str(gh),*args],cwd=w,capture_output=True,check=True).stdout
previous=cli("pr","view","199","--repo","prositesa/crypto","--json","body,state,isDraft,headRefOid");(c/"PR.before.json").write_bytes(previous);pr=json.loads(previous)
assert pr["headRefOid"]==head and pr["isDraft"] is True and pr["state"]=="OPEN"
body="""Adds the minimum local Arabic portal assets and their finite packaged resource producer for L12. Six literal resources use content-hash routes and bounded Linux nofollow, single-link, size/hash and FD/path checks. JavaScript, font, OFL, package declarations and hash-linked resource bytes remain fixed in this repair.

The producer retains original cleanup/native/field operations before its first root stat or owned IO. Private open entry checks original source before capturing operations or acquiring a descriptor. Actual FD receipt allocation, constructor origins and primary/secondary cleanup remain protected. Current changes are limited to the two original producer functions and appended causal controls.

Validation: current Ruff, format, strict Mypy and compile/AST pass on both Python files. All prior 79 test/helper/class/decorator/payload/oracle ASTs are unchanged. Six added cases target the first actual root-fstat boundary, direct pre-open refusal and a later anchor open with original-anchor retirement and healthy restoration. All 85 cases are unexecuted. Original OPEN3 and its producer-only delta remain preserved; current independent delta closure and integrated test/package review are still required.

This remains a draft. Qualified health198 dependency integration, actual HTTP serving, authoritative gates, package/browser/native cohorts, TLS/default provisioning and Phase6 acceptance are open. Earlier JS/font/visual evidence is reused only for unchanged inputs and is not current HTTP or packaging acceptance.
"""
bodypath=c/"PR_BODY.txt";bodypath.write_bytes(body.encode("utf-8"));cli("pr","edit","199","--repo","prositesa/crypto","--body-file",str(bodypath))
after=cli("pr","view","199","--repo","prositesa/crypto","--json","body,state,isDraft,headRefOid");(c/"PR.after.json").write_bytes(after);pr=json.loads(after)
assert pr["headRefOid"]==head and pr["isDraft"] is True and pr["state"]=="OPEN" and pr["body"].replace("\r\n","\n").rstrip("\n")==body.rstrip("\n")
put("PR_QUALIFICATION.json",{"head":head,"body_sha256":sha(body.encode("utf-8")),"draft":True,"open":True,"auto_merge_enabled_by_this_task":False})
assert not git("status","--porcelain") and not git("diff","--cached","--name-only")
print(json.dumps(result,indent=2))

