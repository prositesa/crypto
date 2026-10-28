"""Only known R5 round1 and exact native X17 frame correction; no generic resume."""
import os,json,ast
from pathlib import Path
from si2_common import sha,load,require,normalize_recorders,qualify,causal_failures,edit_bytes
import r4_support as old4
import r5_support as old5
SOURCE_HEAD=old5.SOURCE_HEAD;MANIFEST_SHA=old5.MANIFEST_SHA;ZIP_SHA=old5.ZIP_SHA;SEMANTIC=old5.SEMANTIC;OLD_BUNDLE=old5.OLD_BUNDLE;OLD_RUN=old5.OLD_RUN
POLICY_SHA="20f3ab158b9778b3b9658479ed50168dd77c1dbf368b1b529f13ea1a097fe80f"
CONTRACT_SHA="a80a779ac03bae79b0fedf6b500a15c78c1536dd2ecc2866f27aa65d900fdcc4"
PROPOSAL_SHA="ee24eac9fda4dac377b0a8659bfea8026d53c843ccef0899bd6379aec741f545"
R6_BUNDLE=("controller.py","inner.py","strict_plugin.py","si2_common.py","contracts-r6.json","r6_support.py","r5_support.py","r4_support.py")
archive_identity=old5.archive_identity;initial_source_pins=old5.initial_source_pins;directories=old5.directories;bound_changes=old5.bound_changes

def prior5(control):
 c=control.parent/"r5-direct-casefold-v1"if os.name=="nt"else Path("/si2-r5-control")
 return c,c/"runs/SI2-STRICT-MUTATIONS-R5-20261028"
def contracts_checked(control,source,payload,archive):
 oc,_=prior5(control);original,effective,selectors=old5.contracts_checked(oc,source,payload,archive)
 require(sha((control/"contracts-r6.json").read_bytes())==CONTRACT_SHA and sha((control/"continuation-policy-r6.json").read_bytes())==POLICY_SHA,"R6 exact contract/policy pin")
 c=load(control/"contracts-r6.json");expected=json.loads(json.dumps(original))
 for w in expected["mutants"]["X17"]["semantic_witnesses"]:require(w["terminal_frame"]["line"]==477,"only known old terminal477");w["terminal_frame"]["line"]=478
 require(c==expected,"only both terminal477to478 contract delta allowed")
 require(sha((oc/"x17-actual-frame-preflight.json").read_bytes())==PROPOSAL_SHA,"exact actual-frame proposal")
 return c,effective,selectors

def actual_components(control,manifest,contracts):
 oc,p=prior5(control);original=load(oc/"contracts-r5.json");base=old5.actual_components(oc,manifest,original);completed=dict(base["completed"])
 require(sha((oc/"resume-seal-r5.json").read_bytes())=="a6beebcbdd7105faf2c2f014e9149f886ffa80cac0eb8cf3ea83702eb1b77c96","old exact40 seal")
 require(sha((oc/"root-release-r5.json").read_bytes())=="8115ee9461169d36648ed1881da8a344ce8fbdb1af3b8d16a8aec505ddedf5b6" and sha((p/"execution-release.json").read_bytes())=="1346d6d55959f8ad22d26f2c1695774839395f1f63098c2b8fbebe72b77eb103" and load(p/"execution-release.json")==load(oc/"root-release-r5.json"),"Root release/source copy exact bindings")
 require(sha((oc/"root-integrated-review-r5.json").read_bytes())=="e85351bc0afe2a2b8ef231a84d7bba834684d64c374d915b3dca5ab9db59a041","old integrated review")
 h=load(p/"qualified.json");r=load(p/"result.json");pf=load(p/"preflight.json");release=load(p/"execution-release.json");review=load(oc/"root-integrated-review-r5.json")
 require(sha((p/"qualified.json").read_bytes())=="23bfd059dd1b7554d5bc55570e6dea24cbbc476b94782586c0c98faf0183f5af" and sha((p/"result.json").read_bytes())=="2c970aa06a63413ca43106fb827a3496969c3b344477ac3bbe2e0afd73e757a6","known ended R5 raw outputs only")
 require(h["status"]==r["status"]=="RED_OR_UNQUALIFIED" and h["acceptance_exit"]==h["container_exit"]==1 and h["timed_out"]is False and h["host_source_and_control_before_after_exact"]is True and r["final_source_and_scratch_identity_exact"]is True and r["source_zip_before_after_exact"]is True,"R5 RED/final identity")
 require(h["source_head"]==r["head"]==SOURCE_HEAD and h["source_manifest_sha256"]==r["source_manifest_sha256"]==MANIFEST_SHA and h["source_zip_sha256"]==r["source_zip_sha256"]==ZIP_SHA and r["contracts_sha256"]==old5.CONTRACT_SHA and r["resume_seal_sha256"]=="a6beebcbdd7105faf2c2f014e9149f886ffa80cac0eb8cf3ea83702eb1b77c96","R5 exact current-source/input identity")
 require(h["bundle"]==pf["bundle"]==release["bundle"]==review["bundle"] and review["status"]=="CLOSED" and review["findings_count"]==0 and h["image_id"]==old5.IMAGE and r["python"]=="3.14.8" and r["machine"]=="x86_64" and r["platform"]=="linux","R5 executed tool/runtime/image identity")
 footer=[json.loads(l[len("LINUX-GATE-RESULT "):])for l in(p/"container.log").read_text(encoding="utf-8").splitlines()if l.startswith("LINUX-GATE-RESULT ")];require(footer==[h["official_result"]] and sha((p/"container.log").read_bytes())==h["container_log_sha256"],"R5 actual wrapper/footer")
 official=h["official_result"];require(official["python"]=="3.14.8" and official["machine"]=="x86_64" and official["steps"]["snapshot"]["files"]==1531 and official["steps"]["snapshot"]["skipped"]==0 and [official["steps"][n]["exit"]for n in("snapshot","install","run")]==[0,0,1],"R5 original wrapper runtime/prepare")
 baseline=old4.record_qualifies(p,r["baseline"],original,manifest["files"]);require(len(baseline["record"]["expected_node_ids"])==180 and baseline["record"]["selectors"]==contracts["effective_literal_selectors"] and baseline["record"]["expected_node_ids"]==sorted(contracts["effective_expected_ids"]),"current pristine180 baseline input scope")
 require(len(r["rounds"])==1 and r["rounds"][0]["round"]==1 and r["native_trials_executed"]==5 and r["actual_mutation_trials"]==4 and r["retained_mutation_trials"]==40,"only known R5 prefix")
 entries=r["rounds"][0]["mutations"];require([e["id"]for e in entries]==list(original["mutants"]),"R5 exact44 first-round entries")
 for e in entries[:40]:
  v=completed["1:"+e["id"]];require(e["killed"]is True and e["restored_all_source_exact"]is True and e["prior_trial_name"]==v["name"] and e["prior_artifacts"]==v["artifacts"] and e["prior_source_provenance"]==v["provenance"] and e["mutated_files"]==original["mutants"][e["id"]]["mutated_target_sha256"],"retained old40 provenance/digest")
 for e in entries[40:43]:
  require(e["id"]in{"X14","X15","X16"} and e["killed"]is True and e["restored_all_source_exact"]is True and e["mutated_files"]==original["mutants"][e["id"]]["mutated_target_sha256"],"new3 actual killed/restored")
  completed["1:"+e["id"]]={"round":1,"id":e["id"],"provenance":"CURRENT1531_R5_ASSERTION_RESTORED",**old4.record_qualifies(p,e["trial"],original,manifest["files"],e["id"],1)}
 e=entries[-1];require(e["id"]=="X17" and e["killed"]is False and e["restored_all_source_exact"]is True and "trial"not in e and e["mutated_files"]==contracts["mutants"]["X17"]["mutated_target_sha256"],"original X17 refused status immutable")
 bound=contracts["mutants"]["X17"];t=load(p/"X17-r1.qualified.json");require(t["name"]=="X17-r1" and t["problems"]==["semantic CALL class/args/frame/source identity differs"] and t["selectors"]==bound["selectors"] and t["expected_node_ids"]==bound["expected_ids"] and t["pytest_exit"]==1 and t["outcomes"]=={"failed":2},"actual original X17 refused record")
 require(sha((oc/"x17-actual-frame-preflight.json").read_bytes())==PROPOSAL_SHA,"actual source AST/raw proposal pin");proposal=load(oc/"x17-actual-frame-preflight.json");require(proposal["source_AST_generator_start_line"]==477 and proposal["source_AST_failing_self_specs_subscript_line"]==478 and proposal["original_contract_unchanged"]==original["mutants"]["X17"] and proposal["proposed_contract"]==bound,"exact actual AST/body correction")
 expected={**manifest["files"],**bound["mutated_target_sha256"]};raw={};refs={}
 for kind,field in(("official","official_sha256"),("observation","observation_sha256"),("log","log_sha256")):
  n="X17-r1"+("."+kind+".json"if kind!="log"else".log");path=p/n;require(not path.is_symlink() and path.is_file(),"X17 raw regular type");b=path.read_bytes();require(sha(b)==t[field],"X17 original raw digest");refs[n]=sha(b)
  if kind!="log":raw[kind]=json.loads(b)
 report,observation=normalize_recorders(raw["official"],raw["observation"],expected);problems=qualify(report,observation,1,bound["expected_ids"],kill=True,contract=bound,semantic_approved=True);_,classification=causal_failures([c for c in observation["calls"]if c["outcome"]=="failed"],bound,semantic_approved=True);require(not problems and classification["semantic_contract_breach_ids"]==bound["expected_ids"],"corrected exact X17 raw qualification")
 completed["1:X17"]={"round":1,"id":"X17","name":"X17-r1","provenance":"CURRENT1531_R5_EXISTING_RAW_EXACT_ROOT_FRAME478_ADJUDICATED","original_refused_record":t,"derived_corrected_contract_problems":problems,"derived_causal_classification":classification,"artifacts":refs}
 required={str(n)+":"+mid for n in(1,2)for mid in contracts["mutants"]};require(set(completed)=={"1:"+mid for mid in contracts["mutants"]},"exact whole round1 only");missing=sorted(required-set(completed));require(len(missing)==44 and all(k.startswith("2:")for k in missing),"only round2 remaining")
 return {"completed":completed,"required":sorted(required),"missing":missing,"baseline":baseline,"baseline_provenance":"RETAINED_CURRENT_SOURCE_R5_PRISTINE180_NOT_NEW_NATIVE","old_source_components":39,"current_source_components":5,"old_base_provenance":base["provenance"],"R5_provenance":old5.artifacts(p,["result.json","qualified.json","preflight.json","execution-release.json","container.log","X17-r1.qualified.json"]),"X17_adjudication_proposal_sha256":PROPOSAL_SHA,"original_R5_whole":"RED and original X17 problems/status retained; derived component only","required_order":"restored-r1 BEFORE anyround2, original44 round2, restored-r2"}

def make_seal(control,archive):
 m=archive_identity(archive);c=load(control/"contracts-r6.json");return {"schema":"SI2_FIXED_R5_EXACT_FRAME478_ROUND1_SEAL_V1","source_head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,"contracts_sha256":CONTRACT_SHA,"identity_policy_sha256":POLICY_SHA,"source_directories":sorted({".",*(p.as_posix()for n in m["files"]for p in Path(n).parents)}),"checkpoint":actual_components(control,m,c)}
def validate_seal(control,seal,manifest,contracts):
 require(seal["schema"]=="SI2_FIXED_R5_EXACT_FRAME478_ROUND1_SEAL_V1" and seal["source_head"]==SOURCE_HEAD and seal["source_manifest_sha256"]==MANIFEST_SHA and seal["source_zip_sha256"]==ZIP_SHA and seal["contracts_sha256"]==CONTRACT_SHA and seal["identity_policy_sha256"]==POLICY_SHA,"finite corrected-frame seal identity")
 actual=actual_components(control,manifest,contracts);require(actual==seal["checkpoint"],"actual fixed R5 components/baseline changed");return actual
