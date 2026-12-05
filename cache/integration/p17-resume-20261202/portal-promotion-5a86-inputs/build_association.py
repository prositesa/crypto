"""DATA-only P17 workflow input association; no product imports or launches.

Default invocation derives the plan in memory. --write publishes only a NEW
owned child directory after the phase root clears claim and sync-cut ownership.
All framework and parent packets remain immutable.
"""
from __future__ import annotations
import argparse
import ast
import base64
import copy
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p17-resume-20261202")
REPO = Path("C:/Users/NSDAA/.codex/worktrees/phase17-closure/CRYPTO")
HEAD = "5a86f8c152"
NAME = "portal-promotion-5a86-inputs"
PROFILE = "deps/profiles/portal-v2-node-amd64.json"
CASE = "tests/browser/portal_v2.py"
MANIFEST = "9aa82c5e11aa97fdad0e0689734b68c40326b85b181063b45411d7cf307b223d"
PARENT = "portal-status-browser-59bc-inputs"
PARENTS = {
    "portal-workflow-composed-20261203": "8d979b556bf118a8f53568321fb30c36a8f146e848f1782c98cb5de309d2237b",
    "portal-84d-inputs": "f4c4552b7316c66de7843b8361ae87d58cfdc5772f670ff4024d3841a930e157",
    "portal-recovery-browser-94d-inputs": "6cccae9a66847a7f55ac2fdcc70fced1a82121c11dcbbb256e85a54390a18cff",
    PARENT: "a32ced40d783562b37b477e51bb3cf717cc579eef6be4834d8f30d2defe38fb6",
}
# These are receiver/provenance only, never public payloads or Node inputs.
EXTRA_RECEIVERS = {
    "library_read_source": [
        "src/trader_domain/portal_library.py",
        "src/trader_dash/portal_library.py",
        "src/trader_dash/portal_library_http.py",
    ],
    "library_private_publication": ["src/trader_dash/private/library.json"],
    "library_loader_package_prerequisites": ["src/trader_dash/assets.py", "pyproject.toml"],
    "library_direct_controls": [
        "tests/unit/domain/test_portal_library.py",
        "tests/unit/dash/test_portal_library.py",
        "tests/unit/dash/test_http_library.py",
        "tests/unit/scaffold/test_portal_bundle_packaging.py",
        "tests/unit/dash/test_portal_bundle.py",
    ],
    "promotion_read_source": [
        "src/trader_domain/promotion_catalogue_port.py",
        "src/trader_domain/portal_promotion_wire.py",
        "src/trader/admin/api/portal_promotion.py",
        "src/trader_dash/portal_promotion_http.py",
    ],
    "promotion_direct_controls": [
        "tests/unit/domain/test_portal_promotion_wire.py",
        "tests/unit/admin_api/test_portal_promotion.py",
        "tests/unit/dash/test_portal_promotion_http.py",
        "tests/unit/dash/test_core_promotion.py",
        "tests/unit/dash/test_http_promotion.py",
    ],
}

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def encoded(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPO)

def read(folder: str, name: str) -> dict:
    return json.loads((BASE / folder / name).read_bytes())

def pin(path: Path) -> dict:
    raw = path.read_bytes()
    return {"bytes": len(raw), "sha256": sha(raw)}

def frozen(ref: str, paths: set[str]) -> tuple[dict, dict]:
    # A closed selection from one actual tree avoids a Windows command-line limit.
    tree = {}
    for entry in git("ls-tree", "-rz", "--full-tree", ref).split(b"\0"):
        if entry:
            metadata, name = entry.split(b"\t", 1)
            mode, kind, oid = metadata.decode().split()
            decoded = name.decode()
            if decoded in paths:
                assert mode == "100644" and kind == "blob", decoded
                tree[decoded] = (mode, oid)
    assert set(tree) == paths, sorted(paths - set(tree))
    names = sorted(tree)
    result = subprocess.run(["git", "cat-file", "--batch"], cwd=REPO,
        input="".join(tree[n][1]+"\n" for n in names).encode(),
        capture_output=True, check=True).stdout
    offset, pins, bodies = 0, {}, {}
    for name in names:
        end = result.index(b"\n", offset)
        found, kind, length = result[offset:end].decode().split()
        mode, oid = tree[name]
        assert found == oid and kind == "blob"
        size = int(length)
        body = result[end+1:end+1+size]
        offset = end+size+2
        assert result[offset-1:offset] == b"\n"
        pins[name] = {"mode": mode, "git_blob": oid, "bytes": size, "sha256": sha(body)}
        bodies[name] = body
    assert offset == len(result)
    return pins, bodies

def apply_patch(before: bytes, patch: bytes) -> bytes:
    source = before.decode().splitlines(keepends=True)
    lines = patch.decode().splitlines(keepends=True)[2:]
    output, cursor, index = [], 0, 0
    while index < len(lines):
        found = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n", lines[index])
        assert found
        start = int(found[1])-1
        assert start >= cursor
        output.extend(source[cursor:start]); cursor, old, new, index = start, 0, 0, index+1
        while index < len(lines) and not lines[index].startswith("@@ "):
            line = lines[index]; assert line[0] in " +-"
            if line[0] != "+": assert source[cursor] == line[1:]; cursor += 1; old += 1
            if line[0] != "-": output.append(line[1:]); new += 1
            index += 1
        assert old == int(found[2] or 1) and new == int(found[4] or 1)
    return "".join([*output, *source[cursor:]]).encode()

def data_patch(before: object, operations: list[dict]) -> object:
    result = copy.deepcopy(before)
    for op in operations:
        parts = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].strip("/").split("/")]
        owner = result
        for part in parts[:-1]: owner = owner[part]
        if op["op"] == "test": assert owner[parts[-1]] == op["value"]
        else: assert op["op"] == "replace" and parts[-1] in owner; owner[parts[-1]] = op["value"]
    return result

def diff(before: bytes, after: bytes, path: str) -> bytes:
    return "".join(difflib.unified_diff(before.decode().splitlines(keepends=True),
        after.decode().splitlines(keepends=True), fromfile="a/"+path, tofile="b/"+path)).encode()

def derive() -> tuple[dict[str, bytes], dict]:
    verified = {}
    for folder, expected in PARENTS.items():
        raw = (BASE/folder/"packet.manifest.json").read_bytes(); assert sha(raw) == expected
        members = json.loads(raw)["files"]
        for name, expected_pin in members.items(): assert pin(BASE/folder/name) == expected_pin
        verified[folder] = {"sha256": expected, "members": len(members)}
    head = git("rev-parse", HEAD).decode().strip(); tree = git("rev-parse", head+"^{tree}").decode().strip()
    origin_main = git("rev-parse", "origin/main").decode().strip()
    included_main = git("merge-base", head, origin_main).decode().strip()
    capture = {"capture_commit": head, "capture_tree": tree,
        "included_main_ancestor": included_main, "observed_origin_main": origin_main,
        "observed_origin_main_is_ancestor": subprocess.run(["git","merge-base","--is-ancestor",origin_main,head],cwd=REPO).returncode == 0,
        "capture_role": "INPUT_PROVENANCE_ONLY_NOT_PERMANENT_RECEIPT_HEAD_GATE"}
    parent = read(PARENT,"inputs.manifest.json")
    profile_before = (BASE/PARENT/"source"/PROFILE).read_bytes()
    assert sha(profile_before) == "d3474f2822cdff105c39787cc53c0370f85d77b8da6504c00924ff31be45904d"
    profile = json.loads(profile_before)
    record_before = (BASE/PARENT/"immutable-inputs.json").read_bytes()
    assert sha(record_before) == "bcbb541d446b6fee434018539e53bbc4fd72c8bbf9214104217843c448e5873d"
    record = json.loads(record_before)
    manifest_raw = git("show",head+":frontend/portal/dist/assets.manifest.json")
    assert sha(manifest_raw) == MANIFEST
    manifest = json.loads(manifest_raw)
    assert len(manifest["sources"]) == 57 and len(manifest["files"]) == 26
    prefix, catalog = "frontend/portal/", "src/trader_dash/portal_bundle.py"
    common = {prefix+n for n in manifest["sources"]}|{prefix+"dist/"+f["path"] for f in manifest["files"]}|{prefix+"dist/assets.manifest.json",catalog}
    parent_common = set(parent["groups"]["direct_bundle_pin_proof"])-{"tests/unit/dash/test_portal_bundle.py"}
    groups = {"node_product_inputs": common|set(profile["source_extra_inputs"]),
        "browser_portal_v2_inputs": common|(set(parent["groups"]["browser_portal_v2_inputs"])-parent_common),
        "legacy_browser_inputs": set(parent["groups"]["legacy_browser_inputs"]),
        "direct_bundle_pin_proof": common|{"tests/unit/dash/test_portal_bundle.py"}}
    groups["browser_record_union_inputs"] = groups["browser_portal_v2_inputs"]|groups["legacy_browser_inputs"]|set(record["node_extra_input_paths"])
    inputs = set().union(*groups.values())
    receiver_parent = read(PARENT,"receiver-fixture-provenance.json")
    receiver_groups = copy.deepcopy(receiver_parent["groups"])
    assert not(set(receiver_groups)&set(EXTRA_RECEIVERS))
    receiver_groups.update(EXTRA_RECEIVERS)
    receiver_paths = set().union(*map(set,receiver_groups.values()))
    pins,bodies = frozen(head, inputs|receiver_paths)
    for n,h in manifest["sources"].items(): assert pins[prefix+n]["sha256"] == h
    for f in manifest["files"]:
        found = pins[prefix+"dist/"+f["path"]]; assert found["sha256"] == f["sha256"] and found["bytes"] == f["bytes"]
    assert pins["src/trader_dash/private/library.json"]["sha256"] == "23f95d4a744fa8839a221fd29596273d1b7efdb6828008f60a23d01f13036c3f"
    assert "src/trader_dash/private/library.json" not in inputs
    assert pins[CASE]["sha256"] == "635635222c09d2c2f7c1461ef24461ec780720e52692c4802867445575bfd009"
    assert pins["tests/unit/dash/test_http_accounts.py"]["sha256"] == "206d29d2aba25b171a1122201eab3266762824d82c3867883036803d1b0b23b8"
    for n in groups["legacy_browser_inputs"]: assert pins[n] == parent["files"][n]
    counts = {n:len(v) for n,v in groups.items()}
    counts.update(node_browser_fixture_union=len(groups["node_product_inputs"]|groups["browser_record_union_inputs"]),
        all_unique_component_git_inputs=len(inputs), receiver_fixture_provenance_unique=len(receiver_paths))
    assert {k:v for k,v in counts.items() if k!="receiver_fixture_provenance_unique"} == {
        "node_product_inputs":94,"browser_portal_v2_inputs":92,"legacy_browser_inputs":3,
        "direct_bundle_pin_proof":86,"browser_record_union_inputs":97,
        "node_browser_fixture_union":101,"all_unique_component_git_inputs":102}
    payloads = {}
    def save(name: str,value: object) -> None:
        assert not Path(name).is_absolute() and ".." not in Path(name).parts
        payloads[name] = value if isinstance(value,bytes) else encoded(value)
    save("inputs.manifest.json",{"status":"SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN","capture":capture,"counts":counts,
        "groups":{n:sorted(v) for n,v in groups.items()},"files":{n:pins[n] for n in sorted(inputs)},
        "manifest_sha256":MANIFEST,"manifest_bytes":len(manifest_raw),"production_sources":57,"production_payloads":26,
        "production_payload_bytes":sum(f["bytes"] for f in manifest["files"]),"catalog":pins[catalog]})
    save("portal.assets.manifest.json",manifest_raw)
    node_map = {n:pins[n]["sha256"] for n in sorted(groups["node_product_inputs"])}
    replacement_profile = copy.deepcopy(profile); replacement_profile.update(source_head=head,source_inputs_sha256=node_map)
    profile_raw = encoded(replacement_profile)
    assert {k for k in profile if profile[k]!=replacement_profile[k]} == {"source_head","source_inputs_sha256"}
    profile_delta = diff(profile_before,profile_raw,PROFILE); assert apply_patch(profile_before,profile_delta)==profile_raw
    save("source/"+PROFILE,profile_raw); save("profile-child.patch",profile_delta)
    save("node-profile-input-delta.json",{"status":"DATA_ONLY_NO_CODE_OR_ADOPTION","capture":capture,
        "parent_profile_sha256":sha(profile_before),"replacement_profile_sha256":sha(profile_raw),
        "replace_only":{"source_head":head,"source_inputs_sha256":node_map},
        "added":sorted(set(node_map)-set(profile["source_inputs_sha256"])),
        "removed":sorted(set(profile["source_inputs_sha256"])-set(node_map)),
        "source_extra_inputs9_unchanged":profile["source_extra_inputs"],"all_other_profile_fields_unchanged":True})
    record.update(head=head,manifest_sha256=MANIFEST,manifest_bytes=len(manifest_raw),manifest_source_count=57,
        manifest_payload_count=26,source_inputs_sha256={n:pins[n]["sha256"] for n in sorted(groups["browser_record_union_inputs"])},
        browser_input_paths=sorted(groups["browser_portal_v2_inputs"]))
    record_raw=encoded(record); save("immutable-inputs.json",record_raw)
    save("browser-receipt-input-delta.json",{"status":"DATA_ONLY_NO_CASE_SCOPE_CODE_CHANGE","capture":capture,
        "parent_immutable_record_sha256":sha(record_before),"replacement_immutable_record_sha256":sha(record_raw),
        "browser_count":counts["browser_portal_v2_inputs"],"fixture_record_count":counts["browser_record_union_inputs"],
        "replace_immutable_record_fields":{k:v for k,v in record.items() if v!=json.loads(record_before)[k]},
        "actual_case_pin":pins[CASE],"actual_original_http_fixture_pin":pins["tests/unit/dash/test_http_accounts.py"],
        "actual_installed_package_fixture_pin":pins["tests/unit/dash/test_portal_bundle.py"]})
    control=(BASE/"portal-84d-inputs/controller-overlay/controllers/browser_flow_controls.py").read_bytes()
    for folder in ("portal-recovery-browser-94d-inputs",PARENT): control=apply_patch(control,(BASE/folder/"controller-data-pins.patch").read_bytes())
    parent_meta=read(PARENT,"receipt-metadata-child.json"); assert sha(control)==parent_meta["controller_after_sha256"]
    constants={"INPUT_RECORD_SHA256":sha(record_raw),"SOURCE_HEAD":head,"MANIFEST_SHA256":MANIFEST}
    lines=control.decode().splitlines(keepends=True); changed=set()
    for node in ast.parse(control).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in constants:
            assert node.lineno==node.end_lineno; key=node.targets[0].id; lines[node.lineno-1]=key+" = "+json.dumps(constants[key])+"\n"; changed.add(key)
    assert changed==set(constants)
    controller_after="".join(lines).encode()
    code_nodes=lambda raw:[ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
    assert code_nodes(control)==code_nodes(controller_after); compile(controller_after,"UNAPPLIED_CONTROLLER_DATA_ONLY","exec")
    lint = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe","check","--no-cache","--select","E9,F","--stdin-filename","controllers/browser_flow_controls.py","-"],input=controller_after,capture_output=True,check=True)
    delta=diff(control,controller_after,"controllers/browser_flow_controls.py"); assert apply_patch(control,delta)==controller_after
    save("controller-data-pins.patch",delta)
    proposal=read("portal-workflow-composed-20261203","proposal.json")
    proposal=data_patch(proposal,read("portal-84d-inputs","receipt-metadata-child.json")["proposal_data_json_patch"])
    proposal=data_patch(proposal,read("portal-recovery-browser-94d-inputs","receipt-metadata-child.json")["proposal_capture_json_patch"])
    proposal=data_patch(proposal,parent_meta["proposal_data_json_patch"])
    assert sha(encoded(proposal))==parent_meta["replacement_effective_proposal_sha256"]
    replacements={"/source_pins/deps~1profiles~1portal-v2-node-amd64.json/candidate_text_sha256":sha(profile_raw),
        "/source_pins/deps~1profiles~1portal-v2-node-amd64.json/candidate_bytes":len(profile_raw),
        "/inputs/capture_head":head,"/inputs/node_product":counts["node_product_inputs"],
        "/inputs/browser":counts["browser_portal_v2_inputs"],"/inputs/fixture_record":counts["browser_record_union_inputs"],
        "/inputs/exported_controller_union":counts["node_browser_fixture_union"],
        "/inputs/unique_capture_git_inputs":counts["all_unique_component_git_inputs"]}
    operations=[]
    for path,value in replacements.items():
        old=proposal
        for part in path.strip("/").split("/"): old=old[part.replace("~1","/").replace("~0","~")]
        operations.extend([{"op":"test","path":path,"value":old},{"op":"replace","path":path,"value":value}])
    after_proposal=data_patch(proposal,operations); save("proposal-data-pins.json.patch",operations)
    save("receipt-metadata-child.json",{"status":"SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN","capture":capture,"parents":verified,
        "parent_effective_proposal_sha256":sha(encoded(proposal)),"replacement_effective_proposal_sha256":sha(encoded(after_proposal)),
        "proposal_data_json_patch":operations,"controller_before_sha256":sha(control),"controller_after_sha256":sha(controller_after),
        "controller_fixture_constants_only":constants,"new_node_profile_sha256":sha(profile_raw),"workflow_function_code_changes":False,
        "assembly":"NEW assembly: sealed8d then84d then94d thena32 data then this child; never reseal parents or overwrite live canonical tools."})
    receiver_files={}
    for name in sorted(receiver_paths):
        previous=receiver_parent["files"].get(name,{}).get("after")
        receiver_files[name]={"before_a32":previous,"after":pins[name],
            "change":"NEW_TO_PROVENANCE" if previous is None else("UNCHANGED" if previous==pins[name] else"CHANGED"),
            "component_membership":{k:name in v for k,v in groups.items()}}
    save("receiver-fixture-provenance.json",{"status":"SOURCE_ONLY_NOT_QUALIFICATION_SCOPE_OR_PRODUCER_ACCEPTANCE","capture":capture,
        "prior_capture":parent["capture"]["capture_commit"],"groups":receiver_groups,"files":receiver_files,
        "private_library_is_not_public_or_Node_input":True,"new_promotion_port_is_not_factory_or_effect":True,
        "P19_restart_source_is_not_native_lifecycle":True,"positive_OriginalCore_promotion_producer_is_missing":True})
    public=read(PARENT,"public-input-provenance.json")
    for row in public["archives"]:
        raw=(BASE.parent.parent/row["cache_relative"]).read_bytes(); assert len(raw)==row["bytes"] and sha(raw)==row["sha256"]
        if "integrity" in row: assert row["integrity"]=="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode()
    for row in public["standalone_public_licences"]:
        assert pin(BASE.parent.parent/row["cache_relative"])=={k:row[k] for k in("bytes","sha256")}
    save("public-input-provenance.json",(BASE/PARENT/"public-input-provenance.json").read_bytes())
    proof_paths=["promotion-recovery-9aa8-build/sourceproof.json","promotion-read-c68/sourceproof.json",
        "async-drivers-59c/sourceproof.json","account-test-repair-c68/sourceproof.json"]
    refs={n:pin(BASE/n) for n in proof_paths}
    save("source-proof-references.json",{"status":"EXACT_SOURCE_STATIC_REFERENCES_NOT_PRODUCT_ACCEPTANCE","capture":capture,
        "proofs":refs,"parent_sourceproof_reference":pin(BASE/PARENT/"source-proof-references.json"),
        "source_corpus":"Original200/198DOM+2originalproducerNULrefusals; no new corpus/campaign",
        "Node_browser_UNRUN":True,"Python_diagnostics_not_qualification":True})
    working={n:sha((REPO/n).read_bytes())==pins[n]["sha256"] for n in pins}
    assert all(working.values()),[n for n,ok in working.items() if not ok]
    for name,raw in payloads.items():
        if name.endswith((".json",".json.patch")): json.loads(raw)
    save("sourceproof.json",{"status":"SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN","capture":capture,"parents_reverified":verified,
        "counts":counts,"all_named_working_bytes_match_frozen_Git":True,"profile_only_two_data_fields_changed":True,
        "controller_only_three_constants_changed":constants,"controller_functions_classes_AST_unchanged":True,
        "profile_controller_and_RFC6902_patch_roundtrips":True,"all_JSON_parse":"PASS","compile_controller":"PASS_NO_EXECUTION","Ruff_controller_E9_F":lint.stdout.decode().strip(),
        "Node_source_extra_allowlist_change":False,"workflow_function_code_change":False,"public_archives_SRI_licences_unchanged":True,
        "Node_browser_SQL_build_install_SSH_Git_source_effects":"NONE","source_accepted":False,"phase_accepted":False})
    readme=("# Promotion / Library / retained-window input child\n\n"
        "This DATA-only child captures immutable published Git "+head+". It changes the Node profile's source map/informational head, "
        "the browser immutable input maps and exactly three controller DATA constants. Framework functions, rules, images, commands, "
        "archives, SRI values and licences are unchanged. Parent packets stay immutable.\n\n"
        "Measured sets: "+json.dumps(counts,sort_keys=True)+". Node entry.ts is separately included outside the browser record. "
        "Private Library bytes and Python consumer/control prerequisites are separate receiver provenance, never public/Node payloads.\n\n"
        "All Node/browser behavior and original lifecycle-control matrices remain UNRUN. Python diagnostic passes do not qualify this "
        "framework or product. P6 owner adoption, actual promotion factory/spec/lifetime injection and native test7 readiness remain OPEN. "
        "This capture is informational input provenance, not a permanent receipt-head gate; current main must be composed before qualification.\n")
    save("README.md",readme.encode())
    summary={"capture":capture,"counts":counts,"node_profile_sha256":sha(profile_raw),"immutable_record_sha256":sha(record_raw),
        "controller_after_sha256":sha(controller_after),"receiver_parent_changed":sum(v["change"]=="CHANGED" for v in receiver_files.values()),
        "receiver_new":sum(v["change"]=="NEW_TO_PROVENANCE" for v in receiver_files.values())}
    return payloads,summary

def main() -> None:
    parser=argparse.ArgumentParser(); parser.add_argument("--write",action="store_true")
    args=parser.parse_args(); payloads,summary=derive()
    if args.write:
        out=BASE/NAME; assert out.resolve().parent==BASE.resolve() and not out.exists()
        payloads["build_association.py"]=Path(__file__).read_bytes()
        out.mkdir()
        for name,raw in payloads.items():
            dest=out/name; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(raw)
        members={n:{"bytes":len(b),"sha256":sha(b)} for n,b in sorted(payloads.items())}
        manifest={"schema":"p17.promotion-5a86-input-child.v1","status":"SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN",
            "manifest_self_excluded":True,"capture":summary["capture"],"parents":PARENTS,"files":members}
        raw=encoded(manifest)
        pending=out/".packet.manifest.pending"
        pending.write_bytes(raw)
        pending.replace(out/"packet.manifest.json")
        summary.update(output=str(out),packet_manifest_sha256=sha(raw),members=len(members))
    else: summary["write_effects"]="NONE_PLAN_ONLY"
    print(json.dumps(summary,indent=2))

if __name__=="__main__": main()
