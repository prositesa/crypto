"""Pin all five saved strict native trials after terminal completion; no reruns."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/P5-E0-EXACTPAIR"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def pin(path):
    return {"path":str(path),"sha256":sha(path.read_bytes())}
manifest=load(ARCHIVE/"manifest.json")
pack=load(HERE/"catalogue.json")
bundle=load(HERE/"bundle/bundle.json")
assert pack["source_head"]==manifest["head"]=="e1b4e89e7473f73a7b13d713ff74c683528c0412"
assert len(manifest["files"])==1261
causes={
 "P5-E0-M01":"The injected SCOPE-TRADE Grant reaches the exact empty-PHASE_5_GRANTS assertion. No missing-file or stale-grant side failure is used.",
 "P5-E0-M02":"The original source-text scanner reads the changed existing sim package and extracts POST /fapi/v1/batchOrders from WRITE_TABLE; its empty-builder assertion fails. No imported-target claim is made for this source-text consumer.",
 "P5-E0-M03":"Removing only trader.store from the native DISPATCH forbidden list makes the unchanged ordinary dispatch->store fixture KEPT; its exact BROKEN-set assertion fails. No fixture/test transplant or constructor/import error is used.",
 "P5-E0-M04":"Replacing the native GUARD trader.risk prohibition with a valid nonempty trader.config list makes the unchanged guard->risk fixture KEPT; its exact BROKEN-set assertion fails. Contract parsing remains valid.",
 "P5-E0-M05":"Removing the explicit BaseException names from the native crash scanner loses direct/qualified/aliased broad-catch findings, so the original named parameterized assertions fail. Bare-except control remains passing."
}
reviews=[]
union=set()
for row in pack["mutations"]:
    ident=row["id"]
    directory=HERE/"runs"/ident
    host=load(directory/"host-result.json")
    request=load(directory/"host-request.json")
    result=load(directory/"results.json")
    launcher=load(HERE/"launchers"/ident/"launcher-result.json")
    assert launcher["exit"]==host["exit"]==0 and not host["error"] and not host["timed_out"]
    assert host["source_unchanged"] and host["source_files_after"]==request["source_files_before"]==manifest["files"]
    assert result["source_unchanged"] and result["private_fully_restored"] and result["completed_selected_rows"]
    assert result["status"]=="COMPLETED_NEEDS_PRIMARY_REVIEW" and result["selected_ids"]==[ident]
    assert len(result["results"])==1 and len(result["baselines"])==1
    entry=result["results"][0]
    baseline=result["baselines"][entry["baseline"]]
    restored=entry["restored_recheck"]
    assert entry["status"]=="KILLED_CANDIDATE" and entry["byte_exact_restored"] and entry["whole_private_inventory_restored"]
    assert baseline["status"]==restored["status"]=="BASELINE_PASS"
    expected_count=4 if ident=="P5-E0-M05" else 1
    expected_fails=3 if ident=="P5-E0-M05" else 1
    nodes=entry["proof"]["collected_nodeids"]
    assert len(nodes)==expected_count and len(set(nodes))==expected_count
    assert nodes==baseline["proof"]["collected_nodeids"]==restored["proof"]["collected_nodeids"]
    union.update(nodes)
    stage_pins={}
    for stage,record,expected_sha in [("baseline",baseline,row["base_sha256"]),("mutant",entry,row["candidate_mutant_sha256"]),("restored",restored,row["base_sha256"])]:
        proof=record["proof"]
        expected_exit=1 if stage=="mutant" else 0
        assert record["exit"]==proof["pytest_exit"]==record["gate"]["exit_status"]==expected_exit
        assert proof["finished"] and proof["configured"] and not proof["integrity_errors"] and not record["unexpected_live_processes"]
        assert record["junit"]["cases"]==expected_count and record["junit"]["errors"]==record["junit"]["skipped"]==0
        assert record["junit"]["failures"]==(expected_fails if stage=="mutant" else 0)
        assert proof["profile"]==baseline["proof"]["profile"] and proof["profile"]["name"]=="gate" and proof["profile"]["max_examples"]==500
        assert proof["effective_test_settings"]==baseline["proof"]["effective_test_settings"]
        assert proof["version"]=="3.14.8" and proof["platform"]=="linux" and proof["machine"]=="x86_64" and proof["utf8_mode"]==1 and proof["hash_seed"]=="1"
        for key in ("target_before","target_after"):
            target=proof[key]
            assert target["sha256"]==expected_sha and target["kind"]==row["target_kind"] and target["path"]=="/work/"+row["path"]
            if row["target_kind"]=="python_module":
                assert proof["module_origins"][target["module"]]["sha256"]==expected_sha
        assert not proof["bytecode_before_imports"] and not proof["bytecode_after_tests"]
        xml_path=directory/record["junit_file"]
        xml=ET.parse(xml_path).getroot()
        cases=list(xml.iter("testcase"))
        assert len(cases)==expected_count and sum(len(case.findall("failure")) for case in cases)==(expected_fails if stage=="mutant" else 0)
        stage_pins[stage]={"cases":record["junit"],"native_seconds":record["seconds"],"pid":record["pid"],"gate":pin(directory/record["gate_report"]),"xml":pin(xml_path),"proof":pin(directory/record["import_proof"]),"log":pin(directory/record["log"]),"target_sha256":expected_sha}
    failures=entry["proof"]["failures"]
    assert len(failures)==expected_fails and all(f["actual_assertion"] and f["when"]=="call" and f["exception_type"]=="AssertionError" for f in failures)
    assert all(any(f["nodeid"]==node or f["nodeid"].startswith(node+"[") for node in row["primary_nodes"]) for f in failures)
    assert not (directory/"active-mutation.json").exists()
    backup=directory/"backups"/(row["base_sha256"]+".bin")
    assert sha(backup.read_bytes())==row["base_sha256"]
    extra_pins={path.name:pin(path) for path in directory.iterdir() if path.is_file()}
    reviews.append({"id":ident,"status":"AUTHOR_PRIMARY_CAUSAL_REVIEW_CLOSED_PENDING_INDEPENDENT_REVIEW","kind":row["target_kind"],"target":row["path"],"original_sha256":row["base_sha256"],"mutant_sha256":row["candidate_mutant_sha256"],"causal_review":causes[ident],"collected_nodes":nodes,"actual_failures":[{key:f[key] for key in ("nodeid","when","exception_type","message","longrepr")} for f in failures],"stages":stage_pins,"backup":pin(backup),"raw_files":extra_pins,"launcher":pin(HERE/"launchers"/ident/"launcher-result.json"),"process":pin(HERE/"launchers"/ident/"process.json"),"source_private_restore":True})
assert len(union)==8
output={"status":"FIVE_ORIGINAL_E0_NATIVE_MUTANTS_CAUSALLY_OBSERVED_SOURCE_RESTORED","source_head":manifest["head"],"source_files":1261,"manifest":pin(ARCHIVE/"manifest.json"),"catalogue":pin(HERE/"catalogue.json"),"bundle":pin(HERE/"bundle/bundle.json"),"strict_harness_unchanged":bundle["harness_sha256"],"original_E0_faults":5,"native_fresh_baseline_groups":5,"native_baseline_case_executions":8,"native_mutant_case_executions":8,"actual_named_call_assertions":7,"native_restored_case_executions":8,"distinct_primary_nodes":sorted(union),"zero_import_setup_collect_skip_errors":True,"rows":reviews,"independent_review_pending":True,"new_H4_own_credit":0,"formal_E0_acceptance":False,"formal_Phase5_acceptance":False,"remaining":["Independent raw primary review","Root-authorized final restored primary union if requested separately","Main Phase4/prerequisite integration and full authoritative E0 final gate"]}
target=HERE/"author-runtime-review.json"
with target.open("xb") as stream:
    stream.write((json.dumps(output,indent=2,sort_keys=True)+"\n").encode("ascii"))
print(json.dumps({"path":str(target),"sha256":sha(target.read_bytes()),"status":output["status"],"original_E0_faults":5,"fresh_baseline_groups":5,"distinct_primary_nodes":8,"actual_call_assertions":7,"all_source_private_restored":True}))
