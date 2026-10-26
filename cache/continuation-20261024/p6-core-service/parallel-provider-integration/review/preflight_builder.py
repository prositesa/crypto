from pathlib import Path
import ast
import hashlib
import json

R=Path("C:/Users/NSDAA/CRYPTO")
C=R/".cache/continuation-20261024"
A=C/"linux-archives"
I=A/"P6-PROVIDERS-CORE-INTEGRATED-SOURCE"
B=A/"P6-CORE-FINAL-METADATA-REPAIRED-SOURCE"
O=A/"P6-L8-BOOTSTRAP-COPY-REPAIRED-SOURCE"
D=C/"p6-core-service/parallel-provider-integration/review"
D.mkdir(exist_ok=True)
def sha(data): return hashlib.sha256(data).hexdigest()
def load(path): return json.loads(path.read_bytes())
m,b,o=load(I/"manifest.json"),load(B/"manifest.json"),load(O/"manifest.json")
assert m["head"]=="127c2840dbed76cc4ece43141988120f91023d30" and len(m["files"])==1466 and len(b["files"])==1460
z=sha((I/"source.zip").read_bytes()); assert z.startswith("22e0e236")
for p,h in m["files"].items(): assert sha((I/"source"/p).read_bytes())==h,p
qpath=C/"p6-core-service/parallel-provider-integration/exact-source-qualification.json"
q=load(qpath)
missing=sorted(set(b["files"])-set(m["files"]))
changed=sorted(p for p,h in b["files"].items() if m["files"].get(p)!=h)
new=sorted(set(m["files"])-set(b["files"]))
assert not missing and changed==sorted(q["changed_old_files"]) and new==sorted(q["new_files"])
assert all(m["files"][p]==h for p,h in q["owned_pins"].items())
prod=[p for p in changed if p.startswith("src/")]
assert prod==["src/trader_harness/providers/claude/__init__.py","src/trader_harness/providers/gemini/__init__.py"]
shared={}
for p in ["tests/architecture/rules/scope_brain.py","tests/unit/brain/test_prep_grok.py"]:
 before=(B/"source"/p).read_bytes(); after=(I/"source"/p).read_bytes()
 targets={b'"trader_harness.providers.claude",',b'"trader_harness.providers.gemini",'}
 removed=[line for line in after.splitlines(True) if line.strip() in targets]
 assert len(removed)==2
 assert b"".join(line for line in after.splitlines(True) if line.strip() not in targets)==before
 shared[p]={"before":sha(before),"after":sha(after),"only_two_named_package_rows_added":True,"inverse_bytes_exact":True}
def declaration(tree,name):
 for n in tree.body:
  target=n.target if isinstance(n,ast.AnnAssign) else n.targets[0] if isinstance(n,ast.Assign) and len(n.targets)==1 else None
  if isinstance(target,ast.Name) and target.id==name:return ast.dump(n,include_attributes=False)
 raise AssertionError(name)
st=ast.parse((I/"source/tests/architecture/rules/scope_brain.py").read_bytes())
sb=ast.parse((B/"source/tests/architecture/rules/scope_brain.py").read_bytes())
for name in ["EARLY_BRAIN_GRANTS","PINNED_BRAIN_RESTRICTED"]:assert declaration(st,name)==declaration(sb,name)
assert m["files"]["tests/architecture/test_tripwires.py"]==b["files"]["tests/architecture/test_tripwires.py"]
p="tests/unit/config/test_properties.py"; cb=(O/"source"/p).read_bytes(); ca=(I/"source"/p).read_bytes()
line=b'    "runtime.heartbeat.interval_s",  # Linux plan L8: heartbeat interval in seconds\n'
assert ca.count(line)==1 and ca.replace(line,b"")==cb
ab=[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(cb)) if isinstance(n,ast.Assert)]
aa=[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(ca)) if isinstance(n,ast.Assert)]
assert ab==aa and len(aa)==23
vrpath=C/"p6-core-service/final-gate-failures/venue-static/ready.json"
vr=load(vrpath)
assert m["files"]["tests/architecture/test_venue_static.py"]==vr["source_sha256"]["tests/architecture/test_venue_static.py"]
parts=[]
for label,path,prefix in [
 ("Claude",C/"phase7-claude-continuation/integrated-review/by-phase9.json","a7bd414f"),
 ("Gemini",C/"phase8-gemini-continuation/integrated-review/by-phase7.json","ac7b6d21"),
 ("P9original",C/"phase9-ensemble-continuation/integrated-review/by-phase8.json","a38dd9c1"),
 ("P9repair",C/"phase9-ensemble-continuation/native-validation-repair/integrated-review/review.json","eaa0ec87")]:
 data=path.read_bytes(); assert sha(data).startswith(prefix); doc=json.loads(data)
 if label=="Claude":
  assert all(m["files"][e["path"]]==e["sha256"] for e in doc["owned_pins"])
 elif label=="Gemini":
  assert all(m["files"][e["path"]]==e["sha256"] for e in doc["exact_source_pins"])
 elif label=="P9original":
  assert m["files"]["tests/unit/brain/test_output_check.py"]==next(e["sha256"] for e in doc["files"] if e["path"].endswith("test_output_check.py"))
 else:
  assert m["files"]["src/trader/agent/brain/check.py"]==doc["source_pins"]["current_check.py"]
  assert m["files"]["tests/unit/brain/test_output_check.py"]==doc["source_pins"]["unchanged_test_output_check.py"]
 parts.append({"scope":label,"path":str(path),"sha256":sha(data),"reuse":"unchanged remainder only; false original bool-bypass claim superseded by eaa0+38PASS" if label=="P9original" else "exact matching source scope"})
specs=[
 ("P7","P7-CLAUDE-PREP-SOURCE","P7-CLAUDE-PREP-FIRST/run.log","d1964fac",113,["src/trader_harness/providers/claude/__init__.py","src/trader_harness/providers/claude/prep.py","tests/unit/brain/test_prep_claude.py","src/trader_domain/brain_specs.py","src/trader_harness/supervisor/env.py"]),
 ("P8","P8-GEMINI-PREP-SOURCE","P8-GEMINI-PREP-FIRST/run.log","84c9672d",76,["src/trader_harness/providers/gemini/__init__.py","src/trader_harness/providers/gemini/prep.py","tests/unit/brain/test_prep_gemini.py","src/trader_domain/brain_specs.py"]),
 ("P9","P9-OUTPUT-CHECK-TYPE-REPAIRED-SOURCE","P9-OUTPUT-CHECK-TYPE-REPAIR/run.log","8adf0f2b",38,["src/trader/agent/brain/check.py","tests/unit/brain/test_output_check.py","src/trader_domain/brain_wire.py","src/trader_domain/brain_pack.py","src/trader_domain/brain_outputs.py","src/trader_domain/clock.py"]),
 ("CoreMetadata","P6-CORE-FINAL-METADATA-REPAIRED-SOURCE","P6-CORE-FAILED-ROOT-REPAIRS/run.log","b369fdab",4,["tests/architecture/test_venue_static.py","tests/unit/config/test_properties.py","tests/unit/scaffold/test_hypothesis.py","src/trader/config/keys.py","src/trader/config/deferred.py"])]
proofs=[]
for label,folder,rawname,prefix,passed,inputs in specs:
 origin=A/folder; om=load(origin/"manifest.json"); rp=origin/rawname; data=rp.read_bytes();assert sha(data).startswith(prefix),label
 line=next(s for s in data.decode("utf-8").splitlines() if s.startswith("LINUX-GATE-RESULT "))
 native=json.loads(line.removeprefix("LINUX-GATE-RESULT "))["steps"]["pytest-B"]["report"]
 assert native["outcomes"]=={"passed":passed} and native["exit_status"]==0 and native["deselected"]==0 and not native["failures"] and not native["skips"]
 assert all(om["files"][p]==m["files"][p] for p in inputs),label
 census=om["files"].get("tests/unit/brain/test_prep_grok.py")==m["files"]["tests/unit/brain/test_prep_grok.py"]
 proofs.append({"scope":label,"source_head":om["head"],"files":len(om["files"]),"raw":str(rp),"sha256":sha(data),"passed":passed,"failed_errors_skipped_deselected":0,"matching_component_and_dependency_paths":inputs,"Grok_census_current_bytes_match":census,"credit":"Original bounded proof only; P7 contains112new+1old census, not113fresh current-source cases." if label=="P7" else "Original bounded proof only, not current whole-gate credit."})
receiptpath=C/"p6-core-service/parallel-provider-integration/receipt.json"; receipt=load(receiptpath)
assert [e["phase"] for e in receipt["integrations"]]==[7,8,9]
assert all(l["merged_head"]==r["prior"] for l,r in zip(receipt["integrations"],receipt["integrations"][1:]))
assert all(e["conflicts"]==["docs/HANDOFF.md"] for e in receipt["integrations"])
assert receipt["integrations"][-1]["merged_head"]==q["integrated_head_before_board"]
handoff=(I/"source/docs/HANDOFF.md").read_text(encoding="utf-8")
assert "<<<<<<< HEAD" not in handoff and "\n>>>>>>> " not in handoff
report={
 "format":1,"reviewer":"phase7_claude; integrated-source preflight with authorship exclusions",
 "source":{"head":m["head"],"files":len(m["files"]),"ZIP_sha256":z,"all_manifest_files_byte_verified":True,"manifest_sha256":sha((I/"manifest.json").read_bytes())},
 "qualification":{"path":str(qpath),"sha256":sha(qpath.read_bytes()),"baseline_head":b["head"],"baseline_files":len(b["files"]),"missing":[],"changed_old_files":changed,"new_files":new,"matches_saved_qualification":True,"all_old_production_outside_bounded_init_docs_exact":True,"old_prod_changes":prod},
 "shared_metadata":{"inverse_proofs":shared,"four_NET_grants_unchanged":True,"restricted_grants_empty_and_exact":True,"tripwires_byte_identical":True,"no_new_process_network_or_credential_permission":True},
 "config_independent_review":{"path":p,"source_sha256":sha(ca),"one_existing_heartbeat_key_int_type_oracle_literal_only":True,"inverse_bytes_exact":True,"assertions_AST_unchanged":23,"production_key_and_limits_unchanged":True},
 "authorship_exclusions":{"Claude":"Authored by this reviewer; independent a7bd source review is reused by exact OWN3 pins. No self-review claimed.","VEN":"Also authored by this reviewer; only frozen pin/inverse proof and4PASS are bound here. Independent ROOT/other reviewer disposition must explicitly close this small part if not already closed."},
 "VEN_binding":{"ready_path":str(vrpath),"ready_sha256":sha(vrpath.read_bytes()),"current_source_sha256":m["files"]["tests/architecture/test_venue_static.py"],"67assertions_16sites_and_only3path_literals":True,"not_independent_self_review":True},
 "saved_independent_parts":parts,"saved_native_qualifications":proofs,
 "merge_receipt":{"path":str(receiptpath),"sha256":sha(receiptpath.read_bytes()),"chain":receipt["integrations"],"only_HANDOFF_conflicts_recorded":True,"source_preservation_verified_via_manifests":True,"no_main_merge_as_recorded":receipt["no_main_merge"],"Git_parent_or_remote_query_performed":False},
 "source_findings":[],
 "documentation_findings":[
  {"priority":2,"path":"docs/HANDOFF.md","area":"Arabic summary line14","finding":"Still says P9=37PASS+1FAIL under repair, while current Now and saved corrected receipt qualify38PASS.","resolution":"Correct current summary in final source-bound handoff; preserve old RED as historical."},
  {"priority":2,"path":"docs/HANDOFF.md","area":"current Merge/NEXT paragraph","finding":"Still lists first provider sessions RUNNING and completed root metadata repairs as next, despite Now recording their results and integration.","resolution":"Replace obsolete current NEXT with actual integrated gate/review/runtime debt; do not change the frozen running archive or repeat gates for docs alone."}],
 "evidence_limits":[
  "P9 original a38d bool-bypass claim was falsified by saved37PASS+1FAIL7ff13ef9. Reuse only unchanged remainder; eaa0 source repair review plus exact38PASS8adf closes that issue.",
  "Core4PASS qualifies four failed roots. The two scaffold relay failures are left to required whole gate, not called two fresh passes.",
  "Original91df wholeRED37408+6 per leg remains RED. ARM1321d32f is retained original91df evidence, not a fresh ARM run on127c.",
  "Prep adds metadata/pure settings only. No login/readiness, actual credential custody/settings application/vendor honor or production factory is claimed. OutputCheck remains semantic DATA validation, not authentication, one-use consumption, quorum or Risk authority.",
  "Pre-launch qualification NOT YET RUN wording is historical. Full integrated gate startup on127c is saved; session13050 remains pending actual authoritative GREEN for this review."],
 "disposition":"NO_NEW_SOURCE_FINDINGS_IN_REVIEWED_SCOPE; full acceptance pending actual authoritative GREEN, current docs and explicit independent VEN-part disposition",
 "full_phase_or_merge_acceptance":False,"reviewer_new_native_pytest_static_or_Git_runs":0,"reviewer_source_docs_HANDOFF_mutations":0,
 "report_builder_note":"Initial cache-only inverse check assumed12-space Grok indentation and stopped before a report write. Corrected to remove the exact two named row lines and require full remaining bytes identical; no product/test execution."}
target=D/"integrated-preflight.json";assert not target.exists()
target.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"review_path":str(target),"review_sha256":sha(target.read_bytes()),"source_head":m["head"],"files":len(m["files"]),"ZIP_sha256":z,"changed_old_files":changed,"new_files":len(new),"native_counts":{e["scope"]:e["passed"] for e in proofs},"source_findings":0,"documentation_findings":2,"acceptance":False},indent=2))
