"""Bounded saved-artifact inspection after one terminal trial; no execution."""
from pathlib import Path
import hashlib
import json
import sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
ident=sys.argv[1]
root=HERE/"runs"/ident
pack=json.loads((HERE/"catalogue.json").read_bytes())
row=next(item for item in pack["mutations"] if item["id"]==ident)
host=json.loads((root/"host-result.json").read_bytes())
result=json.loads((root/"results.json").read_bytes())
assert host["exit"]==0 and not host["error"] and host["source_unchanged"] and not host["timed_out"]
assert result["status"]=="COMPLETED_NEEDS_PRIMARY_REVIEW" and result["source_unchanged"] and result["private_fully_restored"]
assert result["selected_ids"]==[ident] and result["completed_selected_rows"] and len(result["results"])==1
entry=result["results"][0]
assert entry["status"]=="KILLED_CANDIDATE" and entry["byte_exact_restored"] and entry["whole_private_inventory_restored"]
baseline=result["baselines"][entry["baseline"]]
restored=entry["restored_recheck"]
assert baseline["status"]==restored["status"]=="BASELINE_PASS"
assert baseline["proof"]["collected_nodeids"]==entry["proof"]["collected_nodeids"]==restored["proof"]["collected_nodeids"]
assert entry["base_sha256"]==row["base_sha256"] and entry["mutant_sha256"]==row["candidate_mutant_sha256"]
for stage,record,expected_sha in [("baseline",baseline,row["base_sha256"]),("mutant",entry,row["candidate_mutant_sha256"]),("restored",restored,row["base_sha256"])]:
    proof=record["proof"]
    assert proof["finished"] and proof["configured"] and not proof["integrity_errors"]
    assert record["junit"]["errors"]==record["junit"]["skipped"]==0
    for key in ("target_before","target_after"):
        assert proof[key]["sha256"]==expected_sha and proof[key]["kind"]==row["target_kind"]
    assert proof["profile"]==baseline["proof"]["profile"] and proof["effective_test_settings"]==baseline["proof"]["effective_test_settings"]
    xml=ET.parse(root/record["junit_file"]).getroot()
    assert len(list(xml.iter("testcase")))==record["junit"]["cases"]
assert all(failure["when"]=="call" and failure["actual_assertion"] and failure["exception_type"] in {"AssertionError","Failed"} for failure in entry["proof"]["failures"])
print(json.dumps({"id":ident,"status":entry["status"],"baseline_cases":baseline["junit"],"mutant_cases":entry["junit"],"restored_cases":restored["junit"],"target_kind":row["target_kind"],"target_before_after_sha256":[row["base_sha256"],row["candidate_mutant_sha256"],row["base_sha256"]],"source_private_restored":True,"source_head":result["source_head"],"primary_nodes":entry["primary_nodes"],"collected":entry["proof"]["collected_nodeids"],"actual_failures":entry["proof"]["failures"]},indent=2))
