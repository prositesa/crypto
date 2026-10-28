"""Finite known R3(29), R4(10), direct-X13(1) source-bound continuation only."""
import io,json,os,zipfile
from pathlib import Path
from si2_common import TARGETS,PAYLOAD_SHA,sha,load,require,normalize_recorders,qualify,causal_failures
import r4_support as old
SOURCE_HEAD="e415766b11ff31a06fe3bdf3ea5d2fbc76da4cea"
MANIFEST_SHA="beb682f7f4dfb8a61eacdf5f11e3eb6169abc52a988748873a31635fb0523e85"
ZIP_SHA="cae35b02e19fdecd04c3fcc8148e10b941614b129df94a65e266cc25b78e73b9"
POLICY_SHA="a724fbf362974b4aa06ea882c9c5ae3df4f4b105e04a5a1dc60441a949d36081"
CONTRACT_SHA="22bea7f9398f5ce4c31eeb38f7c95c8e727d4a7f80e4ea53450eec5ec89ff670"
DELTA_SHA="bfeb91ae5fefda04a7c8606d1e9537d2616690f10ed4e82271d7179ae52ecf8a"
R4_SHA="1bf0543965677408880f6a375274163b07aa6c228ff1426a2f58d218c586993a"
SEMANTIC=old.SEMANTIC
OLD_BUNDLE=old.OLD_BUNDLE
OLD_RUN=old.OLD_RUN
R5_BUNDLE=("controller.py","inner.py","strict_plugin.py","si2_common.py","contracts-r5.json","r5_support.py","r4_support.py")
NODE="tests/safebox/test_deny_entry_casefold.py::test_permanent_deny_matches_uppercase_path"
IMAGE="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
directories=old.directories
initial_source_pins=old.initial_source_pins
bound_changes=old.bound_changes

def archive_identity(archive):
 b=(archive/"manifest.json").read_bytes();require(sha(b)==MANIFEST_SHA,"new manifest changed");m=json.loads(b);require(m["head"]==SOURCE_HEAD and len(m["files"])==1531,"new source scope")
 b=(archive/"source.zip").read_bytes();require(sha(b)==ZIP_SHA==m["archive_sha256"],"new ZIP changed")
 with zipfile.ZipFile(io.BytesIO(b))as z:
  es=[e for e in z.infolist()if not e.is_dir()];require(len(es)==1531 and {e.filename for e in es}==set(m["files"]),"ZIP inventory")
  require(all(sha(z.read(e))==m["files"][e.filename]for e in es),"ZIP member bytes")
 return m

def contracts_checked(control,source,payload,archive):
 require(sha((control/"contracts-r5.json").read_bytes())==CONTRACT_SHA and sha((control/"r4_support.py").read_bytes())==R4_SHA,"contract/original helper pin")
 c=load(control/"contracts-r5.json");m=archive_identity(archive);require(c["source_head"]==SOURCE_HEAD and c["source_manifest_sha256"]==MANIFEST_SHA and c["source_zip_sha256"]==ZIP_SHA and c["source_pins"]==1531 and c["payload_sha256"]==PAYLOAD_SHA,"new contract source")
 require(sha((control/"contracts-r3.original.json").read_bytes())==OLD_BUNDLE["contracts-r3.json"],"original contracts changed");original=load(control/"contracts-r3.original.json")
 require(sha((control/"frozen-source-input-delta-proof.json").read_bytes())==DELTA_SHA and sha((control/"continuation-policy.json").read_bytes())==POLICY_SHA,"input delta/policy pin")
 require(c["inherited_original_contracts_sha256"]==OLD_BUNDLE["contracts-r3.json"] and c["frozen_source_input_delta_proof_sha256"]==DELTA_SHA,"contract inheritance")
 expected=json.loads(json.dumps(original));expected.update(schema=c["schema"],source_head=SOURCE_HEAD,source_manifest_sha256=MANIFEST_SHA,source_zip_sha256=ZIP_SHA,source_pins=1531,inherited_original_contracts_sha256=c["inherited_original_contracts_sha256"],source_input_delta_proof_sha256=c["source_input_delta_proof_sha256"],frozen_source_input_delta_proof_sha256=DELTA_SHA,effective_literal_selectors=c["effective_literal_selectors"],effective_expected_ids=c["effective_expected_ids"])
 expected["mutants"]["X13"].update(selectors=[NODE],expected_ids=[NODE]);expected["selector_overlays"]["X13"]=[NODE];require(c==expected,"contract changed beyond explicit new-source/X13 overlay")
 effective=json.loads(json.dumps(payload));require(len(effective["mutations"])==44 and set(c["mutants"])=={x["id"]for x in effective["mutations"]},"original44")
 for item in effective["mutations"]:
  b=c["mutants"][item["id"]];require(item["tests"]==b["original_selectors"],"original selector payload changed");bound_changes(source,item,b);item["tests"]=b["selectors"]
 selectors=sorted({s for x in effective["mutations"]for s in x["tests"]});require(selectors==c["effective_literal_selectors"] and len(selectors)==55 and len(set(c["effective_expected_ids"]))==len(c["effective_expected_ids"])==180,"new effective scope")
 return c,effective,selectors

def component_paths(control):
 if os.name=="nt":
  root=control.parent;oc=root/"r4-fast-identity-v1"
  return root/"runs"/OLD_RUN,oc/"runs/SI2-STRICT-MUTATIONS-R4-20261028",oc,Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P6-SI2-SI3-UNION-SOURCE-20261028")
 return Path("/si2-prior"),Path("/si2-prior-r4"),Path("/si2-old-control"),Path("/si2-old-archive")

def artifacts(prior,names):
 for n in names:require(not(prior/n).is_symlink() and (prior/n).is_file(),"raw artifact regular type")
 return {str(n):sha((prior/n).read_bytes())for n in names}

def actual_components(control,manifest,contracts):
 p3,p4,oc,oa=component_paths(control);oldmanifest=old.archive_identity(oa);original=load(control/"contracts-r3.original.json")
 require(sha((oc/"resume-seal.json").read_bytes())=="08e60adf50ec24b61bd6921db555ad40cf2660aef2946ac5c0f7d96e46709628","R3 original seal")
 checkpoint=old.validate_seal(p3,load(oc/"resume-seal.json"),oldmanifest,original);completed={k:{**v,"provenance":"OLD_R3_SOURCE1530_COMPONENT_ONLY"}for k,v in checkpoint["completed"].items()}
 delta=load(control/"frozen-source-input-delta-proof.json");require(sha((control/"frozen-source-input-delta-proof.json").read_bytes())==DELTA_SHA,"frozen input delta")
 changed={n:{"before":d,"after":manifest["files"][n]}for n,d in oldmanifest["files"].items()if manifest["files"][n]!=d};added={n:d for n,d in manifest["files"].items()if n not in oldmanifest["files"]};require(changed==delta["changed_old_files"] and added==delta["added_only"] and set(changed)=={"docs/HANDOFF.md","docs/spec/readme-answers.md","src/trader_safebox/data/MANIFEST.toml"} and set(added)=={NODE.split("::")[0]},"actual frozen source delta differs")
 h=load(p4/"qualified.json");r=load(p4/"result.json");pf=load(p4/"preflight.json");release=load(p4/"execution-release.json");rootreview=load(oc/"root-integrated-review-r4.json")
 require(sha((p4/"execution-release.json").read_bytes())=="98e46f454c5da82158b7700c6b5adfc993c1f506c323f46087dd80bc2478c520" and sha((oc/"root-release-r4.json").read_bytes())=="0ebcfeed51d154ef5adcf1404149ebdd45048fdaf3c7e97f76c37373e6fd30ef" and release==load(oc/"root-release-r4.json") and sha((oc/"root-integrated-review-r4.json").read_bytes())=="7ffcfc2b3bae6849b1756e67f0e513d326dcc858428a994a543aed0a0dc343e1","R4 release/review")
 require(h["bundle"]==pf["bundle"]==release["bundle"]==rootreview["bundle"] and rootreview["status"]=="CLOSED" and rootreview["findings_count"]==0,"R4 exact reviewed bundle")
 require(h["status"]==r["status"]=="RED_OR_UNQUALIFIED" and h["acceptance_exit"]==h["container_exit"]==1 and h["timed_out"]is False and h["host_source_and_control_before_after_exact"]is True and r["source_zip_before_after_exact"]is True and r["final_source_and_scratch_identity_exact"]is True,"R4 actual RED cleanup")
 require(h["source_head"]==r["head"]==old.SOURCE_HEAD and h["source_manifest_sha256"]==r["source_manifest_sha256"]==old.MANIFEST_SHA and h["source_zip_sha256"]==r["source_zip_sha256"]==old.ZIP_SHA and h["payload_sha256"]==r["payload_sha256"]==PAYLOAD_SHA and r["contracts_sha256"]==OLD_BUNDLE["contracts-r3.json"],"R4 actual old-source binding")
 require(h["image_id"]==IMAGE and h["expected_runtime"]=={"python":"3.14.8","machine":"x86_64","platform":"linux","docker_platform":"linux/amd64"} and r["python"]=="3.14.8" and r["machine"]=="x86_64" and r["platform"]=="linux","R4 runtime/image")
 footer=[json.loads(x[len("LINUX-GATE-RESULT "):])for x in(p4/"container.log").read_text(encoding="utf-8").splitlines()if x.startswith("LINUX-GATE-RESULT ")];require(footer==[h["official_result"]] and sha((p4/"container.log").read_bytes())==h["container_log_sha256"],"R4 actual wrapper footer")
 official=h["official_result"];require(official["python"]=="3.14.8" and official["machine"]=="x86_64" and official["steps"]["snapshot"]["files"]==1530 and official["steps"]["snapshot"]["skipped"]==0 and [official["steps"][n]["exit"]for n in("snapshot","install","run")]==[0,0,1],"R4 official prepare/runtime")
 old.record_qualifies(p4,r["baseline"],original,oldmanifest["files"]);require(len(r["rounds"])==1 and r["rounds"][0]["round"]==1 and r["native_trials_executed"]==12 and r["actual_mutation_trials"]==11 and r["retained_mutation_trials"]==29,"known R4 shape only")
 entries=r["rounds"][0]["mutations"];require([x["id"]for x in entries]==list(original["mutants"])[:40],"known R4 prefix order")
 for e in entries[:29]:
  key="1:"+e["id"];v=completed[key];require(e["killed"]is True and e["restored_all_source_exact"]is True and e["provenance"]=="RETAINED_R3_SEALED_NOT_NEW_NATIVE" and e["prior_trial_name"]==v["name"] and e["prior_artifacts"]==v["artifacts"] and e["mutated_files"]==original["mutants"][e["id"]]["mutated_target_sha256"],"R4 retained29 aliases differ")
 for e in entries[29:39]:
  key="1:"+e["id"];require(key not in completed and e["killed"]is True and e["restored_all_source_exact"]is True and e["mutated_files"]==original["mutants"][e["id"]]["mutated_target_sha256"],"R4 exact restored new10")
  completed[key]={"round":1,"id":e["id"],"provenance":"OLD_R4_SOURCE1530_COMPONENT_ONLY",**old.record_qualifies(p4,e["trial"],original,oldmanifest["files"],e["id"],1)}
 require(entries[-1]["id"]=="X13" and entries[-1]["killed"]is False and entries[-1]["restored_all_source_exact"]is True and "trial"not in entries[-1],"R4 failed X13 must not be credited")
 direct=control/"native-controls-v2";dh=load(direct/"qualified.json");dr=load(direct/"result.json")
 require(sha((direct/"qualified.json").read_bytes())=="50a83f19608fff5b887cc11de28d250e1597fe5284c11b7eafbfb162c28d4d7f" and sha((direct/"result.json").read_bytes())=="9d63b67c6608704775ea1892c741ff1fe4a56ece959c97e8dea5073d11c8c7e2","direct actual qualification")
 require(dh["status"]==dr["status"]=="DIRECT_X13_ASSERTION_AND_METADATA_GREEN" and dh["acceptance_exit"]==dh["container_exit"]==0 and dh["timed_out"]is False and dh["host_source_archive_controls_image_before_after_exact"]is True and dr["full_source_work_zip_controls_before_after_exact"]is True and dr["X13_restored_all_source_exact"]is True and dh["head"]==dr["head"]==SOURCE_HEAD and dh["manifest_sha256"]==dr["manifest_sha256"]==MANIFEST_SHA and dh["source_zip_sha256"]==dr["source_zip_sha256"]==ZIP_SHA and dh["image_id"]==IMAGE,"direct source/runtime/restoration")
 require(dh["controls"]["run_direct_controls.py"]==sha((control/"run_direct_controls.py").read_bytes())=="bb385af7e91c0726f1e46054fd2f7a8dfacd0867d08ee556f6aaf45c75b11837","direct executed helper pin")
 require(dh["source_proof_sha256"]==delta["parent_precommit_proof_sha256"] and dh["controls"]==dr["controls"] and dh["controls"]["si2_common.py"]==OLD_BUNDLE["si2_common.py"] and dh["controls"]["strict_plugin.py"]==OLD_BUNDLE["strict_plugin.py"],"direct unchanged observation/input binding")
 require([t["name"]for t in dr["trials"]]==["pristine","X13-r1","restored","metadata-A","metadata-B"],"direct exact calibration/control shape")
 direct_artifacts={}
 for t in dr["trials"]:
  name=t["name"];kill=name=="X13-r1";expected={**manifest["files"],**(contracts["mutants"]["X13"]["mutated_target_sha256"]if kill else{})};raw={}
  for kind,field in(("official","official_sha256"),("observation","observation_sha256"),("log","log_sha256")):
   rel=name+("."+kind+".json"if kind!="log"else".log");require(not(direct/rel).is_symlink() and (direct/rel).is_file(),"direct raw regular type");b=(direct/rel).read_bytes();require(sha(b)==t[field],"direct raw artifact hash");direct_artifacts[rel]=sha(b)
   if kind!="log":raw[kind]=json.loads(b)
  report,obs=normalize_recorders(raw["official"],raw["observation"],expected);ids=[NODE]if name in{"pristine","X13-r1","restored"}else t["expected_node_ids"]
  require(t["problems"]==[] and t["outcomes"]==report["outcomes"] and not qualify(report,obs,t["pytest_exit"],ids,kill=kill,contract={"mode":"STRICT_NAMED_ASSERTION_ONLY"if kill else"BASELINE","require_complete_phases":True}),"direct strict raw causal proof")
  if name in{"pristine","X13-r1","restored"}:require(t["selectors"]==t["expected_node_ids"]==[NODE] and t["leg"]=="B","direct literal witness scope")
  if kill:
   _,classification=causal_failures([x for x in obs["calls"]if x["outcome"]=="failed"],contracts["mutants"]["X13"]);require(classification["primary_assertion_ids"]==[NODE],"proper X13 named assertion")
   completed["1:X13"]={"round":1,"id":"X13","name":"X13-r1","record":t,"artifacts":{n:h for n,h in direct_artifacts.items()if n.startswith("X13-r1.")},"provenance":"CURRENT1531_DIRECT_X13_ASSERTION_RESTORED","derived_causal_classification":classification}
 require(len(completed)==40,"exact29+10+1 required");required={str(n)+":"+mid for n in(1,2)for mid in contracts["mutants"]};missing=sorted(required-set(completed));require(len(missing)==48,"exact missing48 required")
 prior_refs={"R3_seal":sha((oc/"resume-seal.json").read_bytes()),"R4_run":artifacts(p4,["result.json","qualified.json","preflight.json","execution-release.json","container.log"]),"R4_review":sha((oc/"root-integrated-review-r4.json").read_bytes()),"direct_run":artifacts(direct,["result.json","qualified.json","container.log"]),"direct_raws":direct_artifacts}
 return {"completed":completed,"required":sorted(required),"missing":missing,"old_source_head":old.SOURCE_HEAD,"old_source_manifest_sha256":old.MANIFEST_SHA,"old_source_zip_sha256":old.ZIP_SHA,"old_source_components":39,"current_source_components":1,"old_whole_R3":"RED_OR_UNQUALIFIED with hostABSENT/footerMISSING retained","old_whole_R4":"RED_OR_UNQUALIFIED collection failure retained","source_input_delta_proof_sha256":DELTA_SHA,"provenance":prior_refs}

def make_seal(control,archive):
 m=archive_identity(archive);c=load(control/"contracts-r5.json");return {"schema":"SI2_FIXED_R3_R4_DIRECT_INPUT_DELTA_SEAL_V1","source_head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,"contracts_sha256":CONTRACT_SHA,"identity_policy_sha256":POLICY_SHA,"source_directories":sorted({".",*(p.as_posix()for n in m["files"]for p in Path(n).parents)}),"checkpoint":actual_components(control,m,c)}
def validate_seal(control,seal,manifest,contracts):
 require(seal["schema"]=="SI2_FIXED_R3_R4_DIRECT_INPUT_DELTA_SEAL_V1" and seal["source_head"]==SOURCE_HEAD and seal["source_manifest_sha256"]==MANIFEST_SHA and seal["source_zip_sha256"]==ZIP_SHA and seal["contracts_sha256"]==CONTRACT_SHA and seal["identity_policy_sha256"]==POLICY_SHA,"fixed input/source seal differs")
 actual=actual_components(control,manifest,contracts);require(actual==seal["checkpoint"],"fixed known raw components changed");return actual
