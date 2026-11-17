"""Join only actual207 capture evidence. No PG, package read, test, fetch or sync."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import os
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/sync-prestatus-privacy-v1"
P = E / "input-binding207-v1"
D = P / "capture/input207-before-01"
O = Path(__file__).parent
F = R / ".cache/p56-sync-prestatus-cut207-c2a3"
SOURCE = {"head":"c2a3e78c6dfb3c6cc12811e27e8f2815c8f8362c","tree":"51fd0c2a1f18844531e71af71469d5be4ed912fe","count":2487}
ENV = {**os.environ,"GIT_OPTIONAL_LOCKS":"0","PYTHONDONTWRITEBYTECODE":"1"}
REFS = {}


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(value, reason):
    if not value: raise RuntimeError(reason)
def read(path, digest):
    raw = path.read_bytes(); require(sha(raw)==digest,"pinned evidence changed: "+path.name)
    REFS[str(path)] = digest
    return json.loads(raw)
def save(name, document):
    path=O/name; require(not path.exists(),"output already exists")
    path.write_bytes((json.dumps(document,indent=2)+"\n").encode("utf-8"))
def git(*args):
    require(args[0] in {"rev-parse","merge-base","ls-files"},"not metadata allowlist")
    return subprocess.run(["git","--no-optional-locks","-C",str(F),*args],env=ENV,capture_output=True,check=True).stdout

def context():
    head,tree,origin = git("rev-parse","HEAD","HEAD^{tree}","origin/main").decode().splitlines()
    base=git("merge-base","origin/main","HEAD").decode().strip()
    index=sha(git("ls-files","--stage","-z"))
    require(head==SOURCE["head"] and tree==SOURCE["tree"] and index=="6e05f873344c41b587129ba950725ce9c51da7c64b3a481cbc733096f6a4cc67","207 source/index changed")
    return {"head":head,"tree":tree,"origin_main":origin,"merge_base":base,"index_sha256":index}

result={"status":"HOLD","PG_executed":False,"package_bodies_reread":False,"capture_repeated":False}
try:
    before=context()
    receipt=read(D/"RESULT.json","cb97cc282b42723bea31d49f9c241d5c64ebb282730dfdbb713caf5e3a141dc8")
    actual=read(D/"INPUT_BEFORE207.json","1b8606b728efe6518f8f77b11547fd249280ef51a0bb0f9554d8302c78074a63")
    frozen=read(E/"cut207-source-c2a3-v1/RESULT.json","40d4b81f660682c54cbc9bf81ce1ee00304c41ecefe949c823b984e6cd8e6bfb")
    raw=read(E/"cut207-source-c2a3-v1/RAW.json","5790bdf2c6ad1aeb6d641c8d346e25aa8621a83b395ae658b7df0fb6e758f865")
    metadata=read(E/"reader-preflight207-v1/RESULT.json","6ddcf6cc2cd0c6cd525efddfbde34a5d78a782921f84a420bc56c207bbd6b076")
    git_context=read(P/"GIT_DELEGATION207.json","4884cd8a3b6fd92413d3e526c7f62b52529b3346cc5c5cd606743d3c56a816c6")
    contract=read(P/"TAIL_CONTRACT207.json","e32610a8c6536322e22d5aa1f3339920930239e30f0581ce96c5c95c8ae9f7c0")
    binding=read(P/"root-independent-review-v1/RESULT.json","f03fa2ae2c212ff3d7086a63db06530f96592c486beed0030500a1efaec4fea1")
    wrapper=read(P/"root-wrapper-review-v1/RESULT.json","bd24b2c881d0c31a5d5683aee8bb90871007de2462ce771002fff5ab1e6a1bdf")
    facts_root=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-formal7-preparation-v1/formal-v2"
    candidate=read(facts_root/"delegated-inputs-rsrc-tail-v1/DISTRIBUTION_COMPLETE_CANDIDATE.json","219e747db7683b422d2e4ac6735d913e7ecf4e081b5014d86dbc3263f1eaea77")
    lease=read(facts_root/"STATIC_INPUT_LEASE.json","726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5")
    require(receipt["status"]=="CAPTURE_COMPLETE_AWAITING_ROOT_INPUT_QUALIFICATION" and receipt["exit"]==0 and receipt["primary_error"] is None and receipt["after_errors"]==[],"capture did not succeed")
    require(receipt["source_tools_before_after_equal"] is True and receipt["input_capture_sha256"]==REFS[str(D/"INPUT_BEFORE207.json")],"capture provenance mismatch")
    require(receipt["source"]["head"]==SOURCE["head"] and receipt["source"]["tree"]==SOURCE["tree"],"capture source mismatch")
    require(json.loads((D/"BEFORE.json").read_text(encoding="utf-8"))==receipt["source"]==json.loads((D/"AFTER.json").read_text(encoding="utf-8")),"before/after source mismatch")
    for named,digest in receipt["source"]["tool_pins"].items(): require(sha(Path(named).read_bytes())==digest,"held tool/evidence changed")
    require(actual["status"]=="FINITE_DELEGATION_INPUTS_CAPTURED_NOT_STANDALONE_READER_C0" and actual["python"].startswith("3.14."),"wrong input producer")
    require(not any(actual["environment_nonempty"].values()) and actual["optional_orjson"]=="ABSENT","external input present")
    require(actual["packages"]==candidate["packages"] and len(actual["packages"])==61,"static reuse mismatch")
    require(actual["distribution_reuse"]=="REVIEWED_COMPLETED_JOURNAL_TAIL_ONLY" and contract["bytecode_immutability_claim"] is False,"wrong reuse contract")
    require(lease["status"]=="ATTESTED_NONBYTECODE_INPUT_LEASE" and lease["bytecode_immutable"] is False,"wrong external lease")
    ns=actual["bytecode_namespaces"]
    require(ns["completed_journal_sha256"]=="ec1b658ecc1019bf191a519a3f00027b00b175269db3a76b093f8ea0e22ba460" and ns["tail_contract_sha256"]==REFS[str(P/"TAIL_CONTRACT207.json")],"wrong completed facts")
    require(actual["compiled_caches"]==candidate["compiled_caches"] and len(actual["compiled_caches"])==1160,"current cache SHA mismatch")
    require(ns["current_cache_sha_matches"]==1160 and ns["reauthenticated_current_caches"]==[],"unexpected cache reauthentication result")
    require(ns["outside_executed_namespace"]==candidate["outside_executed_namespace"] and len(ns["outside_executed_namespace"])==2854,"outside namespace mismatch")
    hashes={row["path"]:row["sha256"] for row in raw}
    expected_src={name:digest for name,digest in hashes.items() if name.startswith("src/")}
    require(actual["src"]==expected_src and len(expected_src)==725,"actual207 editable source mismatch")
    require(actual["configuration"]["sha256"]==hashes["pyproject.toml"],"config hash mismatch")
    require([name.replace("\\","/") for name in actual["configuration"]["closer_config_ancestors"]]==["scripts","tests","tests/unit","tests/unit/scaffold"],"wrong Python2 config ancestors")
    roots=[F,R/".venv",Path("C:/Python314"),R/".venv/Lib/site-packages",R/".venv/Lib/site-packages/win32",R/".venv/Lib/site-packages/win32/lib",R/".venv/Lib/site-packages/pythonwin",R/".venv/Scripts",Path("C:/Python314/Lib"),Path("C:/Python314/DLLs"),R/"src"]
    require(set(actual["startup_absence"])=={str(p) for p in roots} and all(value in {"ROOT_ABSENT","ALL_SOURCE_BYTECODE_EXTENSION_PACKAGE_FORMS_ABSENT"} for value in actual["startup_absence"].values()),"startup scope mismatch")
    editable=actual["editable_compiled_caches"]
    require(len(editable)==355,"unexpected editable cache census")
    counts=Counter(proof.get("status",proof.get("mode")) for proof in editable.values())
    require(set(counts)<={"timestamp","hash","STALE_INACTIVE","ORPHAN_TAGGED_INACTIVE"},"unsupported cache classification")
    for proof in editable.values():
        if proof.get("status") in {"STALE_INACTIVE","ORPHAN_TAGGED_INACTIVE"}:
            require(proof.get("bytecode_payload_read") is False and proof["source_loader_sha256"]==actual["editable_source_loader_sha256"],"inactive cache payload or loader mismatch")
        else:
            require(re.fullmatch("[0-9a-f]{64}",proof["sha256"]) and proof["source_sha256"] in expected_src.values(),"active cache proof mismatch")
    journal_path=D/"INPUT_BEFORE207.pending.editable-cache-progress.jsonl"
    journal_raw=journal_path.read_bytes();require(journal_raw.endswith(b"\n"),"truncated editable journal")
    frames=[json.loads(line) for line in journal_raw.splitlines()]
    require([row["sequence"] for row in frames]==list(range(1,len(frames)+1)),"journal sequence mismatch")
    require(frames[0]["kind"]=="BEGIN" and frames[0]["data"]["cache_count"]==355 and frames[0]["data"]["helper_sha256"]==binding["capturer_sha256"],"journal origin mismatch")
    require(frames[-1]=={"sequence":357,"kind":"EDITABLE_CACHE_COMPLETE_ALL","data":{"count":355}},"journal terminal mismatch")
    require(all(row["kind"]=="EDITABLE_CACHE_COMPLETE" for row in frames[1:-1]),"journal failure present")
    journal_proofs={row["data"]["path"]:row["data"]["proof"] for row in frames[1:-1]}
    require(journal_proofs==editable and len(frames)==357,"journal/output proof mismatch")
    require(git_context["context_before"]["head"]==SOURCE["head"] and git_context["context_after"]==git_context["context_before"] and not any(git_context["environment_nonempty"].values()) and git_context["external_key_names"]==[],"Git207 provenance mismatch")
    require(frozen["source"]==SOURCE["head"] and frozen["source_and_index_unchanged"] is True and frozen["physical_raw_equal_git"]==2487,"frozen receipt mismatch")
    after=context();require(after==before,"source/default context changed while joining")
    qualified={"status":"QUALIFIED_ACTUAL_207_DELEGATION_BEFORE_READER_ADMISSION_PENDING","source":SOURCE,"exit":0,"capture":str(D/"INPUT_BEFORE207.json"),"capture_sha256":REFS[str(D/"INPUT_BEFORE207.json")],"wrapper_result_sha256":REFS[str(D/"RESULT.json")],"static_packages_reused":61,"current_compiled_SHA_matches":1160,"changed_compiled_reauthenticated":0,"outside_namespace":2854,"editable_source":725,"editable_cache_classifications":dict(counts),"editable_journal_sha256":sha(journal_raw),"scope":"Fresh207 capture plus recorded external nonbytecode lease; no206 acceptance transfer","after_PG_input_capture_required":True,"evidence":REFS}
    save("WINDOWS_INPUT_QUALIFICATION207.json",qualified)
    old=metadata["context_before"]
    default_match=all(before[k]==old[k] for k in ("head","tree","origin_main","merge_base","index_sha256"))
    result.update(status="READER_JOIN207_PROPOSED" if default_match else "HOLD_READER_ORIGIN_CHANGED_INPUT207_PASSED",input_status=qualified["status"],source=SOURCE,context_before=before,context_after=after,qualified_metadata_context=old,default_context_matches=default_match,input_qualification_sha256=sha((O/"WINDOWS_INPUT_QUALIFICATION207.json").read_bytes()),evidence=REFS,roles={"metadata":"STALE_DEFAULT_ORIGIN" if not default_match else "BOUND207","frozen":"REUSED2487_RAW_NO_REPLAY","git_delegation":"BOUND207_MEASURED","windows_input":"FRESH207_ACTUAL_PASS","reader_admission":"ROOT_REVIEW_PENDING"},limits=["No PG/Linux/sync execution","Current origin move requires Root decision/doc input and metadata qualification; old metadata is not retagged","Frozen source and successful capture remain preserved","No current full untracked/reparse reader-admission proof added here"])
except BaseException as error:
    result["error"]={"type":type(error).__name__,"message":str(error)}
save("READER_JOIN207.json",result)
print(json.dumps({"status":result["status"],"error":result.get("error"),"default_context_matches":result.get("default_context_matches")}))
if result["status"]=="HOLD":raise SystemExit(1)
