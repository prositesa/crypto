"""READ ONLY: frozen AST selectors for remaining153; old inventory partial, no execution."""
from pathlib import Path
import ast,datetime,hashlib,json,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");F=R/".claude/worktrees/run-p6-version-healthy1-a"
V=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E=V/"remaining153-affected-preparation-v1";E.mkdir(exist_ok=False)
def sha(data):return hashlib.sha256(data).hexdigest()
def put(name,value):
 p=E/name;data=(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
 with p.open("xb") as f:f.write(data)
 return sha(data)
def git(*args):return subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=F,capture_output=True,check=True).stdout
H="3d0c2fac8a08bac672aa61fac272b682c0cc98ac";T="a31efabcfef25aa4d1dee13fd8d528a3b6ce0c7d"
def metadata():
 assert git("rev-parse","HEAD").decode().strip()==H and git("rev-parse","HEAD^{tree}").decode().strip()==T
 assert not git("branch","--show-current").strip() and not git("status","--porcelain=v1").strip()
 tree,index={},{}
 tr=git("ls-tree","-r","-z","HEAD");ix=git("ls-files","--stage","-z")
 for row in tr.split(b"\0"):
  if not row:continue
  meta,name=row.split(b"\t",1);mode,kind,oid=meta.decode().split();assert kind=="blob";tree[name.decode("utf-8")]=(mode,oid)
 for row in ix.split(b"\0"):
  if not row:continue
  meta,name=row.split(b"\t",1);mode,oid,stage=meta.decode().split();assert stage=="0";index[name.decode("utf-8")]=(mode,oid)
 assert tree==index and len(tree)==2546 and "deploy/router/bootstrap.toml" not in tree
 return {"head":H,"tree":T,"count":2546,"tree_metadata_sha256":sha(tr),"index_metadata_sha256":sha(ix),"index_matches_tree":True,"detached_clean":True,"protected_NAME_absent":True}
before=metadata();put("METADATA_BEFORE.json",before)
cp_path=V/"author-v1/clock-origin-repair-v1/checkpoint-002-final/CHECKPOINT.json";cp=json.loads(cp_path.read_text(encoding="utf-8"));assert sha(cp_path.read_bytes())=="513ad8daa82a3764d3a2e9026877366f2d83266e12213ca32e427ddc2b11d34e"
source_before={n:sha((F/n).read_bytes()) for n in cp["sources29"]};assert source_before==cp["sources29"]
review=V/"integrated-review-v1/INTEGRATED_SOURCE29_CLOSED.json";assert sha(review.read_bytes())=="6217ed29ac67442ea5680a13cebd27a978e0eda6cea6ec7649bc0f84343f8770"
pgp=V/"clock-origin-repair-v1/current-pregate-v1/RESULT.json";pg=json.loads(pgp.read_text(encoding="utf-8"));assert sha(pgp.read_bytes())=="e8274c95a5014b9256db5fabd975d92496927b0f3b33931f31e22abd465d45de" and pg["head"]==H and pg["tree"]==T and pg["exit"]==0 and len(pg["actual_affected_paths"])==68
healthy=V/"first-healthy-version1-preparation-v1/DIAG-P6-VERSION-HEALTHY1-A/ROOT_ACTUAL_RESULT.json";actual=json.loads(healthy.read_text(encoding="utf-8"));assert sha(healthy.read_bytes())=="6f476fa4fedefe1f1b4e6417396e407576fd0f1c648f620d7454b710f5c699bb" and actual["head"]==H and actual["outcomes"]=={"passed":1} and actual["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
healthy_selector=json.loads((V/"first-healthy-version1-preparation-v1/SELECTORS.json").read_text(encoding="utf-8"));assert len(healthy_selector)==1;healthy_selector=healthy_selector[0]
old_catalog=json.loads((V/"author-v1/checkpoint-004-source28-frozen/SELECTORS.json").read_text(encoding="utf-8"));clock_catalog=json.loads((V/"author-v1/clock-origin-repair-v1/checkpoint-002-final/SELECTORS.json").read_text(encoding="utf-8"));new_files=list(old_catalog["new_files"])

def nodes(name):return [n for n in ast.parse((F/name).read_text(encoding="utf-8")).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith("test_")]
def cases(name,node):
 result=1;params=[]
 for dec in node.decorator_list:
  if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
   arg=ast.literal_eval(dec.args[0]);names=arg.split(",") if isinstance(arg,str) else arg;assert "request" not in [v.strip() for v in names]
   vals=dec.args[1];assert isinstance(vals,(ast.List,ast.Tuple)),(name,node.name,ast.unparse(vals))
   result*=len(vals.elts);params.append({"names":list(names),"literal_length":len(vals.elts)})
 return {"selector":name+"::"+node.name,"cases":result,"line":node.lineno,"AST_sha256":sha(ast.dump(node,include_attributes=False).encode()),"parameters":params}
all_rows=[cases(name,node) for name in new_files for node in nodes(name)];assert len(all_rows)==46 and sum(row["cases"] for row in all_rows)==154
assert {row["selector"] for row in all_rows}=={row["selector"] for rows in clock_catalog["all6_new_files"].values() for row in rows}
selected=[row for row in all_rows if row["selector"]!=healthy_selector];removed=[row for row in all_rows if row["selector"]==healthy_selector];assert len(removed)==1 and removed[0]["cases"]==1
assert len(selected)==45 and sum(row["cases"] for row in selected)==153
new_array=[row["selector"] for row in selected];assert len(set(new_array))==45
new_sha=put("NEW153_SELECTORS.json",new_array)
# Only the clearly qualified old Core fixture dependency is sealed here.
core="tests/unit/service/test_brain_current_status.py";core_rows=[cases(core,node) for node in nodes(core)];assert len(core_rows)==32 and sum(row["cases"] for row in core_rows)==60
old_source=(V/"author-v1/before/SOURCE"/core).read_text(encoding="utf-8");original={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(old_source).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};current={n.name:ast.dump(n,include_attributes=False) for n in ast.parse((F/core).read_text(encoding="utf-8")).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert all(original[node.name]==ast.dump(node,include_attributes=False) for node in nodes(core));changed=[n for n in original if current.get(n)!=original[n]];assert changed==["startup_data"]
old_array=[row["selector"] for row in core_rows];old_sha=put("OLD_AFFECTED_SELECTORS.json",old_array)
put("SELECTOR_CASE_PROOF.json",{"new153":selected,"removed_actual_healthy1":removed,"qualified_old_Core60_only":core_rows,"old_Core32_bodies_parameters_oracles_AST_exact":True,"old_fixture_changed_functions":changed,"old_remaining_selection":"OPEN_SUPPLEMENTAL_NOT_IN_OLD_ARRAY","reserved_request_absent":True})

def covered_by_pg(name):
 matches=[item for item in pg["actual_affected_paths"] if name==item or name.startswith(item.rstrip("/")+"/")];assert matches,name;return matches
maps={name:covered_by_pg(name) for name in [*new_files,core]}
# Inventory only actual relevant node names, no import execution or whole-file implicit selection.
inventory={
 "tests/unit/brain/test_records.py":{"nodes":["test_every_kind_has_exactly_one_model","test_every_record_reads_back_to_itself","test_a_record_refuses_an_unknown_field_and_a_float","test_the_sample_journal_has_a_pinned_tip","test_dispatch_kind_is_appended_without_replacing_old_v1_corpus"],"cause":"SAMPLES=sample_records() now has original22 prefix plus2 kinds; RecordKind closed enum24/RECORD_PAIRS27 inputs. Two existing parametrize expressions list(RecordKind) are not literal lists; supplemental selection/cardinality qualification OPEN, not invented."},
 "tests/unit/brain/test_record_v2.py":{"nodes":["test_v2_brain_admin_records_the_plan_of_an_added_account_and_v1_stays_readable","test_v2_terminal_has_an_independent_literal_golden_and_exact_pair","test_exact_version_pairs_refuse_forged_envelopes","test_mixed_history_checkpoint_rotation_and_actual_reopen","test_native_journal_guard_refuses_string_kind_and_boolean_version"],"cause":"Reader revision8/pair27 and original sample_records inputs changed. Exact old goldens remain fixed; existing current reader/checkpoint/reopen controls require bounded supplemental qualification."},
 "tests/unit/brain/test_canary_verdict_journal.py":{"nodes":["test_new_canary_kind_has_independent_literal_golden_and_exact_native_version","test_new_kind_is_unknown_to_the_exact_unchanged_codec_with_frozen_revision_six_vocabulary","test_actual_new_kind_checkpoint_day_roll_reopen_keeps_original_projections"],"cause":"Current reader pair table changed; frozen revision6 DATA negative stays original. No installed-reader8 claim."},
 "tests/unit/deploy/test_brain_current_status_root.py":{"nodes":[node.name for node in nodes("tests/unit/deploy/test_brain_current_status_root.py")],"cause":"Every listed current16-family node calls original decode_context -> changed _current_status_reference purpose predicate; one negative purpose row was already changed under the finite extension to VERIFIED_VERSION_EXTRA. Supplemental oldRoot selection OPEN, not silently included in oldCore60."},
 "tests/safebox/attestd/test_current_status_context.py":{"nodes":["test_independent_exact16_context_matches_golden_and_dispatches_without_sid","test_closed_context_refuses_mutated_lineage_clock_and_foreign_family","test_context_raw_canonical_and_bound_checks_are_independent","test_actual_context_file_rechecked_after_cached_identity_observation","test_exact20_metadata_matches_actual_local_release_and_original_binding","test_actual_identity_registry_requires_original_object_and_current_native_owners"],"cause":"binding_data/original AccountBindings consumes accounts._decode_current_status and StatusBindingV2.__post_init__ fixed-purpose pair. Existing negative VERSION row does NOT recompute original STARTUP operationID, so it remains a mismatched-lineage negative; no fixture repair implied."},
 "tests/safebox/attestd/test_current_account_status_protocol.py":{"nodes":["test_request_is_exact_no_sid_data_and_generic_router_dispatches_closed_v2","test_old_version1_exact_bytes_models_and_codecs_remain_unchanged"],"cause":"Optional explicit old V1/V2 wire compatibility subset for the changed protocol module. Actual purpose binding is reached by context tests/new VERSION binding controls; these codec-only nodes do not themselves qualify the purpose predicate. Source codec functions are byte/AST held; supplemental selection OPEN."},
}
for name,row in inventory.items():
 row["status"]="OPEN_SUPPLEMENTAL_NOT_SELECTED_OR_RELEASED";row["sha256"]=sha((F/name).read_bytes());row["actual_PG_coverage"]=covered_by_pg(name);found={node.name:node for node in nodes(name)};assert all(node in found for node in row["nodes"])
 row["actual_nodes"]=[{"name":node,"line":found[node].lineno,"decorators":[ast.unparse(dec) for dec in found[node].decorator_list]} for node in row.pop("nodes")]
 row["literal_case_count"]="NOT_SEALED_NOT_AN_EXECUTION_SCOPE"
inputs=json.loads((V/"CLAIM_SCOPE_PREFLIGHT.json").read_text(encoding="utf-8"))["effective_inputs"];plans={}
for name,row in inputs.items():
 h=row["expected_sha256"];assert sha((R/name).read_bytes())==h
 if not name.startswith(".cache/"):assert sha((F/name).read_bytes())==h
 plans[name]=h
pins={"_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py":"4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2","_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py":"14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267","_wf/codex-01a187fc/archive_current_bounded_x86.py":"da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c","_wf/claude-85437152/run_with_receipt.py":"845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db","_wf/claude-85437152/pregate.py":"3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"};assert all(sha((R/n).read_bytes())==h for n,h in pins.items())
after=metadata();assert before==after;assert {n:sha((F/n).read_bytes()) for n in source_before}==source_before;put("METADATA_AFTER.json",after)
q={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"status":"READONLY_NEW153_QUALIFIED_AND_OLD_CORE60_PARTIAL_ONLY_NO_RUN_RELEASE","source_head":H,"source_tree":T,"metadata_count":2546,"metadata_before_after_exact":True,"frozen_raw29_before_after_exact":True,"source29_pins":source_before,"CP_sha256":sha(cp_path.read_bytes()),"source_C0_qualifier_sha256":sha(review.read_bytes()),"current_original_PG_sha256":sha(pgp.read_bytes()),"actual_healthy1_sha256":sha(healthy.read_bytes()),"first1":"ACTUAL_PASS1_CLEAN_DIAGNOSTIC_ONLY","NEW153":{"sha256":new_sha,"functions":45,"literal_cases":153,"derivation":"Actual frozen3d six new test AST modules ->46fn154 cases; remove exactly actual healthy plainselector1; CP004 old150 plus exact Clock4 catalogue matched; original body/parameter AST authority, no imports/collection","all_UNRUN":True},"OLD_AFFECTED":{"sha256":old_sha,"status":"PARTIAL_QUALIFIED_CORE32FN60_ONLY","functions":32,"literal_cases":60,"source_file":core,"source_file_sha256":source_before[core],"cause":"startup_data same native history/full original catalog setup changed while old32 body/parameters/payload/oracles held; actual factory/current installation history mandatory dependency also changed. No old GREEN transfer."},"actual_PG_path_mapping":maps,"old_remaining_inventory_OPEN":inventory,"not_selected":{"tests/safebox/attestd/test_accounts.py":"Do not blanket include unrelated original V1/clock file for the current-purpose-only decoder change; concrete current-purpose consumers are inventoried above.","tests/unit/deploy/test_brain_account_homes.py":"Original CALL/LOGIN and clock mechanics are not automatically a changed-purpose scope; exact whole68 later remains separate.","tests/unit/deploy/test_brain_status_root.py":"Original V1 POST_SIGNIN_STATUS branch/policy mechanics held; no blanket old scope from shared Homes import."},"schema_read_before":{"source_reader":"revision8/pair27 SOURCE ONLY, native installed/cohort/rollback STOP","record_source_sha256":source_before["src/trader_domain/brain_records.py"],"Root16_CheckV2_identity20_UID_argv_limits":"Fixed per independent current source qualifier; not reinterpreted by this preparation","new_helper_fields_or_runtime_flags":"NONE"},"effective_plan_pins":plans,"tool_pins":pins,"method":"AST/source bytes/Git metadata only on existing frozen detached3d; no product imports/pytest/Docker/router/new code/GitHF/memory edits","scope_limit":"NEW153 sealed immediately; OLD supplemental reader/root/native selection explicitly OPEN, not a complete affected gate. No next runtime authorization; preserve old RED/full-gate debt; no phase/native8 acceptance"}
print("QUALIFICATION",put("QUALIFICATION.json",q));print("NEW153",new_sha,"45fn153","CORE60",old_sha,"32fn60")
