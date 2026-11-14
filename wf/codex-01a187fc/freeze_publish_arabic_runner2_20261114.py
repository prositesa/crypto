from pathlib import Path
from datetime import datetime,timezone
import ast,copy,difflib,hashlib,json,subprocess
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
h=Path("\\\\?\\"+str(h))
e=h/"packaged-assets-author-v1/actual-pregate-runner2-repair-v1";c=e/"checkpoint-002-final-source6";c.mkdir()
def sha(raw:bytes)->str:return hashlib.sha256(raw).hexdigest()
def put(name:str,v:object)->str:
 raw=(json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode("utf-8");(c/name).write_bytes(raw);return sha(raw)
def git(*a:str)->str:return subprocess.run(["git",*a],cwd=w,capture_output=True,text=True,encoding="utf-8",check=True).stdout
assert git("rev-parse","HEAD").strip()=="34ba4c739ae1d7f9318ca1eb13a1544e9cfd982d"
assert not git("diff","--cached","--name-only")
claimraw=(h/"packaged-assets-actual-pregate-runner2-claim-v1/CLAIM.json").read_bytes();assert sha(claimraw)=="643270d4ab8294c3393e392e35b9837e5bb210b31d4ed658002594c574220013"
oldcp=json.loads((h/"packaged-assets-author-v1/aa01-boundary-v1/checkpoint-001-final-source6/CHECKPOINT.json").read_bytes())
staticraw=(e/"static-007-source1/RESULT.json").read_bytes();assert sha(staticraw)=="6835ab025ca84afc449be0cc09f28e8c28105ac9daa80993c1f9f25a5e54e59a";static=json.loads(staticraw);assert static["status"]=="STATIC_PASS"
path="tests/unit/dash/test_assets.py";before=(e/"before"/path).read_bytes();after=(w/path).read_bytes()
assert sha(before)=="bf01cd73afc74cd60e8c273ef178c19c5382cf36e531f33ea9de62efc1d00aab" and static["after"][path]==sha(after)
old=ast.parse(before.decode("utf-8"));new=ast.parse(after.decode("utf-8"))
oldmap={n.name:n for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};newmap={n.name:n for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
modified=[name for name,node in oldmap.items()if ast.dump(node,include_attributes=False)!=ast.dump(newmap[name],include_attributes=False)]
target="test_actual_original_project_wheel_contains_all_six_exact_public_asset_bytes";assert modified==[target],modified
ocalls=[n for n in ast.walk(oldmap[target])if isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)and isinstance(n.func.value,ast.Name)and n.func.value.id=="subprocess"and n.func.attr=="run"]
ncalls=[n for n in ast.walk(newmap[target])if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=="_asset_command"]
assert len(ocalls)==len(ncalls)==2
callmap=[]
for index,(orig,current)in enumerate(zip(ocalls,ncalls,strict=True)):
 assert ast.dump(ast.Tuple(elts=orig.args,ctx=ast.Load()),include_attributes=False)==ast.dump(ast.Tuple(elts=current.args,ctx=ast.Load()),include_attributes=False)
 okw={n.arg:n.value for n in orig.keywords};nkw={n.arg:n.value for n in current.keywords}
 assert set(okw)=={"cwd","check","capture_output","timeout"} and set(nkw)=={"cwd","logs"}
 assert ast.dump(okw["cwd"],include_attributes=False)==ast.dump(nkw["cwd"],include_attributes=False)
 assert ast.literal_eval(okw["check"])is True and ast.literal_eval(okw["capture_output"])is True
 assert isinstance(okw["timeout"],ast.Name)and okw["timeout"].id=="_BUILD_TIMEOUT_S"
 assert isinstance(nkw["logs"],ast.BinOp)and ast.literal_eval(nkw["logs"].right)==("wheel-build-run","wheel-import-run")[index]
 callmap.append({"position":index,"argv_AST_sha256":sha(ast.dump(ast.Tuple(elts=orig.args,ctx=ast.Load()),include_attributes=False).encode()),"cwd_AST":"tmp_path unchanged","original_check_True":"native nonzero raises CalledProcessError before cleanup; original stdout/stderr assigned after independent cleanup","original_timeout":"_BUILD_TIMEOUT_S ==120 unchanged; new helper default consumes sameconstant","output_only_change":"file-backed exact own log prefix instead of captured pipes"})
inverse_fn=copy.deepcopy(newmap[target])
class Restore(ast.NodeTransformer):
 def __init__(self)->None:self.index=0
 def visit_Call(self,node:ast.Call)->ast.AST:
  if isinstance(node.func,ast.Name)and node.func.id=="_asset_command":
   restored=copy.deepcopy(ocalls[self.index]);self.index+=1;return restored
  return self.generic_visit(node)
restore=Restore();inverse_fn=restore.visit(inverse_fn);assert restore.index==2
assert ast.dump(inverse_fn,include_attributes=False)==ast.dump(oldmap[target],include_attributes=False)
timeout_old=next(n for n in old.body if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id=="_BUILD_TIMEOUT_S")
timeout_new=next(n for n in new.body if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id=="_BUILD_TIMEOUT_S")
assert ast.dump(timeout_old,include_attributes=False)==ast.dump(timeout_new,include_attributes=False)and ast.literal_eval(timeout_new.value)==120
helper=newmap["_asset_command"];assert isinstance(helper,ast.FunctionDef)and isinstance(helper.args.kw_defaults[-1],ast.Name)and helper.args.kw_defaults[-1].id=="_BUILD_TIMEOUT_S"
assert not any(isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)and n.func.attr=="communicate" for n in ast.walk(helper))
popen=next(n for n in ast.walk(helper)if isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)and n.func.attr=="Popen")
kw={n.arg:n.value for n in popen.keywords};assert ast.literal_eval(kw["start_new_session"])is True and all(isinstance(kw[n],ast.Name)for n in("stdout","stderr"))
delta=list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True),after.decode("utf-8").splitlines(keepends=True)))
assert "".join(difflib.restore(delta,1)).encode("utf-8")==before and "".join(difflib.restore(delta,2)).encode("utf-8")==after
inverse_sha=put("FULL_TEST_FILE_BYTE_INVERSE.json",delta)
census=[]
for node in new.body:
 if isinstance(node,ast.FunctionDef)and node.name.startswith("test_"):
  count=1
  for dec in node.decorator_list:
   if isinstance(dec,ast.Call)and isinstance(dec.func,ast.Attribute)and dec.func.attr=="parametrize":
    names=ast.literal_eval(dec.args[0]);names=names.split(",")if isinstance(names,str)else names;assert"request"not in[x.strip()for x in names]
    vals=dec.args[1];assert isinstance(vals,(ast.List,ast.Tuple));count*=len(vals.elts)
  census.append({"selector":path+"::"+node.name,"literal_cases":count,"old85":node.name in oldmap})
assert len(census)==22 and sum(n["literal_cases"]for n in census)==89
assert len([n for n in census if n["old85"]])==20 and sum(n["literal_cases"]for n in census if n["old85"])==85
selectors=put("SELECTORS.json",[n["selector"]for n in census]);new4=put("RUNNER4_SELECTORS.json",[n["selector"]for n in census if not n["old85"]])
source={}
for p,digest in oldcp["source_paths6"].items():
 raw=(w/p).read_bytes();dest=c/"SOURCE"/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw);source[p]=sha(raw)
 if p!=path:assert source[p]==digest,p
for p,digest in oldcp["fixed_existing3"].items():assert sha((w/p).read_bytes())==digest,p
assert (w/"AGENTS.md").read_bytes()==(e/"before/AGENTS.md").read_bytes()
for p,digest in oldcp["effective6"].items():
 actual=r/p if p.startswith(".cache/")else w/p;assert sha(actual.read_bytes())==digest,p
 if not p.startswith(".cache/"):assert sha((r/p).read_bytes())==digest,p
refs={p:sha((r/p).read_bytes())for p in("tests/unit/scaffold/test_hypothesis.py","tests/unit/deploy/test_image_supervisor.py","tests/unit/brain/test_fakecli.py")}
compile(after,path,"exec")
assert set(git("diff","--name-only").splitlines())=={path}
proof={"root_claim_sha256":sha(claimraw),"own_HF_beforeedit_head":"34ba4c739ae1d7f9318ca1eb13a1544e9cfd982d","original_actual_pregate_RED":"H/packaged-assets-aa01-current-pregate-v1/RESULT.json SHA107b1b668a78fd57e821bc19d9d2cd6ec212e7cb4ab0196d09d5abb00084f560 remainsRED onb8f; lesson6 call2, NOassetpytest ran","prior_ROOT_source_review":"3f64a5f6eeceb4fe99fc2b4cbf85c82116a86350ac6185427044d627a8a1f4cf C0 onb8f/product+old85; doesNOTqualifynewhelper","source6":source,"product_other5_all_exact":True,"fixed3":oldcp["fixed_existing3"],"AGENTS":"unchanged; no duplicate","effective6":oldcp["effective6"],"changed_old_definition":target,"all_other_old_test_helper_class_AST_exact":[n for n in oldmap if n!=target],"call2_full_AST_inverse":True,"old85_all_oracles_argv_payloads_cwd_120s_timeout_and_originalwheel_extractedflow_exact_after_two_call_inverse":callmap,"byte_inverse_sha256":inverse_sha,"runner_contract":"Own new session with exact original argv/cwd; regular file stdout/stderr. Native pidfd readiness uses original120s command budget; native waitid(WNOWAIT) observes terminal without reaping. ExitStack attempts independent original pidfd close, groupSIGKILL while leaderunreaped, bounded5s original child.wait/reap and both file closes. Subject failure object is retained; cleanup/capture failure secondary, never implicit Popen.__exit__/communicate indefinite wait. Nonzero raises original CalledProcessError semantics with bytes; no production or nativeRole approval.","original_repo_pattern_refs":refs,"controls":census,"census":{"old20fn85":"unrun and oraclesheld exceptcall2mapped","new2fn4":"unrun; originalsession/grandchild-outputholder normal/nonzero/timeout+nativeclose-secondary","all22fn89":"UNRUN"},"new_control_limits":"Same original command120s remains; only synthetic runner DATA control uses shorter5s. Actual own descendants birth/pidfd and reaping observed, no callerauth/RootUID/nativeprovider authority. Grandchild terminal is observed before fixturekill cleanup; sourcefailure retained.","static_sha256":sha(staticraw),"static":"Ruff/format/strictMypy/ASTcompile exactsource1 PASS; unchangedproductstatics notrerun","failures":{"static001":"b2da3f8344d13933091bc0c680cc052157da4f8d6224cc9c75d5b226018b2ab7","bad_raw_source":"STATIC001_SOURCE.py SHAae46bac37f9bd5ee0036be701f612c1cba4028fbbdd63963883cc4a350500fce","meaning":"Author helper insertion anchor split oldtesttail; caught by actualstatic, corrected witholdbody/call2 inverse beforecommit. Subsequentcomplexity/format/type-only refusalsstatic002/003/005/006 retained; no product/runtimefailure inference."},"status":"SOURCE_RUNNER2_REPAIR_PENDING_INDEPENDENT_DELTA_AND_FRESH_ORIGINAL_PG","remaining":"Root helperdelta review/currentoriginalPG2551 and originalLinuxhealthy/assets89/wheel; qualified198ordinarydependency/explicitHTTPserving/native/provision/TLS/default/Phase6OPEN."}
proofsha=put("SOURCE_PROOF.json",proof)
cp={"at":datetime.now(timezone.utc).isoformat(),"status":"FINAL_RUNNER2_SOURCE_ONLY_HOLD","source_paths6":source,"fixed_existing3":oldcp["fixed_existing3"],"source_proof_sha256":proofsha,"static_sha256":sha(staticraw),"selectors_sha256":selectors,"runner4_selectors_sha256":new4,"old85_call2_AST_inverse":True,"functions":22,"literal_cases":89,"runtime":"ALL89_UNRUN","effective6":oldcp["effective6"]}
cpsha=put("CHECKPOINT.json",cp)
hf=w/"docs/HANDOFF.md";hf_before=hf.read_bytes();(c/"HANDOFF.before.bin").write_bytes(hf_before);lines=hf_before.decode("utf-8").splitlines()
a=[i for i,s in enumerate(lines)if"PORTALARABIC_ASSETS CURRENT"in s];b=[i for i,s in enumerate(lines)if s.startswith("| P6 early local Arabic portal assets |")];d=[i for i,s in enumerate(lines)if s.startswith("- المرحلة٦ مفتوحة.")];assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 actualPG runner2 repair FINAL_SOURCE_HOLD CP{cpsha[:8]} atH/packaged-assets-author-v1/actual-pregate-runner2-repair-v1/checkpoint-001-final-source6/proof{proofsha[:8]}/static0076835PASS1/selectors{selectors[:8]}/runner4{new4[:8]}. Ownbeforeclaim34ba afterRoot643270/main02db precedescode. ONLYtest_assets originalcall2->finiteowned-session/file-backed runner; exactargv/cwd/checkTrue/120s/wheel/extractedoriginalflow andold85oracles preserved viafullfunction call2ASTinverse; allotheroldhelper/class/functionASTexact. Nativepidfd deadline/terminalWNOWAIT then originalgroupkill whileleaderunreaped/bounded5s reap and independent FD/filescleanup; actualprimary preserved withsecondary. Append2fn4session/grandchild/nonzero/timeout/close-secondary DATA controls =>22fn89ALLUNRUN. All5production/otherassetfiles/JS/font/OFL/AGENTS unchanged; Root3f64C0oldsource+85 retained, newhelperpendingdelta. OriginalactualPG107bREDonb8f staysRED; NOassetpytest/gateGreen inferred. AuthorstaticWIPb2daRuff14Mypy8/badrawae46 andsubsequentrefusals retained; helperanchor corrected beforecommit andold85oracles inverse exact. CurrentRuff-format-strictMypy+ASTcompilePASS1, no productimports/pytest/build/gates/native/main. NEXT Rootdelta/currentPG/actual89/198qualifiedordinarymerge/explicitHTTPserving/browser/native/provision/TLS/default/full6. CleanSourceGitcustodyreturnafterpush; same199OPEN."
lines[b[0]]=f"| P6 early local Arabic portal assets | originaltransport / win-naji; SAME199 runner2 FINAL SOURCE HOLD; [Draft199](https://github.com/prositesa/crypto/pull/199) | CP{cpsha[:8]}/proof{proofsha[:8]}/static6835PASS1; old85call2ASTinverse+new4=>22fn89ALLUNRUN. Productallheld/AGENTSunchanged. OriginalPG107bRED+authorWIPb2da preserved; Root3f64oldsourceC0 notnewhelper. NEXT Rootdelta/freshPG/actual89/198dependency/HTTPserving/native/full6; cleanreturn. |"
lines[d[0]]="- المرحلة٦ مفتوحة. حُفظ إصلاح مشغّلي اختبار التوزيعة بمخرجات ملفات وجلسة مملوكة وتنظيف وحصاد محدودين. نجحت الفحوص الساكنة، وثبت حفظ أوامر ومهل وضوابط الـ٨٥حالة بعد عكس تغييري الاستدعاء، وأضيفت٤ضوابط للمشغّل؛ جميع الـ٨٩غير مشغّلة. رفض البوابة الأصلي وأخطاء التحضير محفوظة، والمراجعة والبوابة الحالية وربطHTTP والقبول الشامل باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
paths=[path,"docs/HANDOFF.md"];git("add","--",*paths);assert set(git("diff","--cached","--name-only").splitlines())==set(paths)
for p in paths:assert subprocess.run(["git","show",":"+p],cwd=w,capture_output=True,check=True).stdout==(w/p).read_bytes(),p
git("commit","-m","Bound package test commands with owned sessions and file-backed output");git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head
for p,digest in source.items():assert sha(subprocess.run(["git","show","HEAD:"+p],cwd=w,capture_output=True,check=True).stdout)==digest
assert not git("status","--porcelain")
result={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"count":len(git("ls-files").splitlines()),"remote_head":head,"checkpoint_sha256":cpsha,"source_proof_sha256":proofsha,"static_sha256":sha(staticraw),"selectors_sha256":selectors,"runner4_selectors_sha256":new4,"source6":source,"old85_call2_AST_inverse":True,"all89":"UNRUN","clean":True,"custody":"SOURCE_AND_GIT_HF_RETURNED_ROOT","review":"PENDING_HELPER_DELTA_NOT_SELF_C0"}
put("SOURCE_COMMIT.json",result)
gh=Path("C:/Program Files/GitHub CLI/gh.exe")
def cli(*args:str)->bytes:return subprocess.run([str(gh),*args],cwd=w,capture_output=True,check=True).stdout
prev=cli("pr","view","199","--repo","prositesa/crypto","--json","body,state,isDraft,headRefOid");(c/"PR.before.json").write_bytes(prev);pr=json.loads(prev);assert pr["headRefOid"]==head and pr["isDraft"] and pr["state"]=="OPEN"
body="""Adds the minimum local Arabic assets and finite packaged resource producer for L12. Six resources have content-hash routes and bounded Linux nofollow/single-link/size/hash/path-FD checks. All production asset, package, JavaScript, font and OFL bytes are unchanged in the current fixture repair.

The actual original pre-gate rejected two captured-pipe timeout calls in the wheel test. They now use one finite file-backed owned-session helper with the same argv, cwd, check=True semantics and 120-second command deadline. Native pidfd/terminal observation retains the unreaped leader until original group cleanup, then bounded reaping and independent FD/file cleanup preserve the subject error and secondary failure.

Validation: current Ruff, format, strict Mypy and AST/compile passed on the one changed test file. A complete call2 inverse restores the original wheel test and every old assertion/payload; all other old definitions are exact. Four new controls cover actual session/grandchild/output-holder normal, nonzero, timeout and cleanup-secondary behavior. All 89 cases remain unexecuted. The original pre-gate RED and author static/preparation failures are preserved. Root's prior source review applies to the unchanged producer and old85 scope, not this new runner helper.

This remains a draft: the helper delta review, fresh original pre-gate and actual Linux package/assets tests, qualified health198 dependency, HTTP serving, authoritative gates, browser/native cohorts and TLS/default provisioning remain required. No Phase6/runtime acceptance is claimed.
"""
bodypath=c/"PR_BODY.txt";bodypath.write_bytes(body.encode("utf-8"));cli("pr","edit","199","--repo","prositesa/crypto","--body-file",str(bodypath))
after=cli("pr","view","199","--repo","prositesa/crypto","--json","body,state,isDraft,headRefOid");(c/"PR.after.json").write_bytes(after);pr=json.loads(after);assert pr["headRefOid"]==head and pr["isDraft"] and pr["state"]=="OPEN"and pr["body"].replace("\r\n","\n").rstrip("\n")==body.rstrip("\n")
put("PR_QUALIFICATION.json",{"head":head,"body_sha256":sha(body.encode("utf-8")),"draft":True,"open":True,"auto_merge_enabled_by_this_task":False})
assert not git("status","--porcelain")and not git("diff","--cached","--name-only")
print(json.dumps(result,indent=2))

