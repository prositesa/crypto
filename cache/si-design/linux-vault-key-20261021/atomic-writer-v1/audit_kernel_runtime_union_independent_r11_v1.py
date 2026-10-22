"""Prepared terminal-only missing3 plus mapped originalA artifact audit."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
TEST="tests/safebox/vault/test_atomic_file_replace.py"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
def main():
    run_name,expected_terminal_sha=sys.argv[1:]
    run=(HERE/"fresh-runtime"/run_name).resolve()
    assert run.is_relative_to((HERE/"fresh-runtime").resolve())
    terminal_path=run/"terminal.json"
    assert sha(terminal_path)==expected_terminal_sha
    terminal=load(terminal_path)
    assert terminal["status"]=="ALL_THREE_MISSING_GREEN_NEW_MODULE_ONLY"
    assert [r["directory"] for r in terminal["legs"]]==["amd64-B","arm64-A","arm64-B"]
    grantfile=HERE/"fresh-runtime-root-grant-01a16039-v1.json"
    assert sha(grantfile)=="35f2f539b9164cb46297b20aef5a6c51bae57c18f3747bb3d402ffa4d2b2961d"
    grant=load(grantfile)
    release=HERE/"missing3-metadata-continuation-root-grant-01a16039-v1.json"
    assert sha(release)=="10a16eea7175f25ad96131ef92c172e27f007714fe8aae8d216b012eb207669c"
    packetfile=HERE/"source-static-preparation-packet-01a16039.json"
    assert sha(packetfile)==terminal["source_static_packet_sha256"]=="2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca"
    packet=load(packetfile);pins=packet["source21_pins"]
    assert terminal["source21_pins"]==pins and len(pins)==21
    assert terminal["grant_sha256"]==sha(grantfile) and terminal["old_suites_or_causal_executed"] is False
    prior=HERE/"fresh-runtime/epoch-1792645637543712300"
    peer=prior/"metadata-diagnosis-independent-r11-v1.json"
    assert sha(peer)=="65b6a4007b6ed435b81f02663e576758ea900bde67fda52d50d88bac4fd64c5c"
    old=load(peer)
    assert old["actual_pytest53_pass_observed"] and old["exact_unique_hook_vv_arrow_XML_correspondence"] and not old["all_four_leg_acceptance"]
    assert sha(prior/"terminal.json")==old["terminal_RED92_preserved_sha256"]=="e6a909314e908cb9e28f089a1e4afcc88c332b81d976f7d8d60e9b85e88067ea"
    assert sha(prior/"amd64-A/receipt.json")==old["receipt_RED92_preserved_sha256"]
    assert load(prior/"terminal.json")["status"]=="RED_STOPPED"
    assert all(sha(prior/"amd64-A"/n)==d for n,d in old["raw_pins"].items())
    canonical=old["canonical_names_metadata_only"]
    assert len(canonical)==len(set(canonical))==53
    prepared=load(HERE/"missing3-harness-preparation-proof-01a16039.json")
    assert prepared["continuation_grant_sha256"]==sha(release)
    host=HERE/"run_missing3_runtime_01a16039.py"
    assert sha(host)==prepared["new_host_runner_sha256"]=="1fbf91f58660f901d63bda4b7903609d449b984c23481328fca9efde475dd790"
    original=HERE/"run_fresh_runtime_01a16039.py"
    assert sha(original)==prepared["old_host_runner_sha256"]=="dd4fc3c39020974b301e5ffe5676107cbcd822d25903c59218f6e70aa9192101"
    reverse=host.read_text()
    for left,right in prepared["changes"]:
        assert reverse.count(right)==1
        reverse=reverse.replace(right,left)
    assert reverse==original.read_text()
    harness=load(run/"harness-pins.json")
    assert harness["host_runner"]==sha(host)
    for name,d in harness.items():
        if name!="host_runner":assert sha(run/name)==d
    scanners=load(run/"scanner13-pins.json")
    def stable():
        for name,d in pins.items():
            assert sha(HERE/"source"/name)==sha(HERE/"frozen-source21"/name)==sha(run/"source"/name)==d
        assert len(scanners)==13 and all(sha(HERE/"statics/run0007/scanners"/n)==d for n,d in scanners.items())
    stable()
    results={"amd64-A":{"observed_passed":53,"source_epoch":"original rootless-nodeid epoch; explicit metadata mapping/release","diagnosis_sha256":sha(peer),"original_harness_exit":92,"original_RED92_preserved":True}}
    raw_pins={}
    for row in terminal["legs"]:
        folder=run/row["directory"]
        assert sha(folder/"receipt.json")==row["receipt_sha256"] and row["exit"]==0 and row["status"]=="GREEN_NEW53_ONLY"
        receipt=load(folder/"receipt.json");proof=load(folder/"proof.json")
        assert receipt["exit"]==0 and receipt["status"]=="GREEN_NEW53_ONLY" and receipt["proof"]==proof
        arch,leg=row["directory"].split("-")
        assert receipt["architecture"]==proof["architecture"]==arch and receipt["leg"]==proof["leg"]==leg
        assert proof["all53_passed_no_skips_errors"] is True and proof["pytest_exit"]==0 and proof["collection_errors"]==[]
        assert receipt["source21_pins"]==pins and receipt["source_frozen_scanners_before_after_exact"] and proof["source21_before_after_exact"]
        assert receipt["source_static_packet_sha256"]==sha(packetfile) and receipt["grant_sha256"]==sha(grantfile)
        image=grant["image_amd64" if arch=="amd64" else "image_arm64"]
        assert receipt["image"]==image
        assert proof["python"].startswith("3.14.8 ") and proof["machine"]=={"amd64":"x86_64","arm64":"aarch64"}[arch]
        assert proof["uid"]==proof["gid"]==1000 and proof["HOME"]=="/home/tester"
        assert proof["LC_ALL"]==("C" if leg=="A" else "C.UTF-8") and proof["PYTHONUTF8"]==("0" if leg=="A" else "1") and proof["utf8_mode"]==(0 if leg=="A" else 1)
        assert leg!="B" or proof["TZ"]=="UTC"
        assert proof["network_interfaces"]==["lo"] and proof["security_status"]=={"CapEff":"0000000000000000","NoNewPrivs":"1"}
        assert proof["vault_test_mode"]=="0o700" and proof["unexpected_product_or_old_test_modules"]==[]
        command=receipt["command"]
        assert command[:2]==["docker","run"] and "--read-only" in command and "--pull=never" in command
        assert command[command.index("--platform")+1]=="linux/"+arch and command[command.index("--network")+1]=="none" and command[command.index("--user")+1]=="1000:1000"
        assert command[command.index("--memory")+1]=="512m" and "--cap-drop" in command and "ALL" in command and "no-new-privileges" in command
        mounts=[command[i+1] for i,v in enumerate(command) if v=="--mount"]
        assert len(mounts)==2 and all(str(run) in m and m.endswith(",readonly") for m in mounts)
        assert any(v.startswith("/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,") for v in command)
        expected_pytest=["--strict-markers","--rootdir=/tmp/source","-c","/control/pytest.ini","--confcutdir=/tmp/source/tests/safebox/vault","--import-mode=importlib","-p","no:cacheprovider","--basetemp=/tmp/pytest","-vv","--tb=short","--junitxml=/tmp/report.xml",TEST]
        assert proof["pytest_command"]==expected_pytest
        for channel in ("stdout","stderr"):assert sha(folder/(channel+".txt"))==receipt[channel+"_sha256"]
        assert (folder/"stderr.txt").read_bytes()==b""
        text=(folder/"stdout.txt").read_text(encoding="utf-8")
        assert "rootdir: /tmp/source" in text and "collecting ... collected 53 items" in text
        assert re.search(r"(?m)^=+ 53 passed in [0-9.]+s =+$",text)
        records=[json.loads(line.removeprefix("ATOMIC_RUNTIME_RESULT ")) for line in text.splitlines() if line.startswith("ATOMIC_RUNTIME_RESULT ")]
        assert len(records)==1
        record=records[0];xml=base64.b64decode(record.pop("junit_raw_base64"),validate=True)
        assert record==proof and xml==(folder/"report.xml").read_bytes() and hashlib.sha256(xml).hexdigest()==proof["junit_raw_sha256"]
        ids=proof["collected_unique_nodeids"]
        vv=re.findall(r"(?m)^(tests/safebox/vault/test_atomic_file_replace\.py::\S+) PASSED",text)
        assert vv==ids==receipt["successful_unique_vv_nodeids"]==canonical
        assert len(ids)==len(set(ids))==53 and len(proof["families"])==22
        assert len(proof["reports"])==159 and Counter((v["nodeid"],v["when"],v["outcome"]) for v in proof["reports"])==Counter((n,phase,"passed") for n in ids for phase in ("setup","call","teardown"))
        document=ET.fromstring(xml);suites=list(document.iter("testsuite"));cases=list(document.iter("testcase"))
        assert len(suites)==1 and {k:suites[0].attrib[k] for k in ("tests","failures","errors","skipped")}=={"tests":"53","failures":"0","errors":"0","skipped":"0"}
        assert len(cases)==53 and [c.attrib["name"] for c in cases]==[n.split("::",1)[1] for n in ids] and all(len(c)==0 for c in cases)
        assert receipt["original_reader70_composition133_and_old_suites_executed"] is False and receipt["causal_checks_executed"] is False
        raw_pins[row["directory"]]={n:sha(folder/n) for n in ("stdout.txt","stderr.txt","report.xml","proof.json","receipt.json")}
        results[row["directory"]]={"observed_passed":53,"all159_phases_passed":True,"environment_matches_grant":True,"receipt_sha256":sha(folder/"receipt.json"),"seconds":receipt["seconds"]}
    stable()
    out={"status":"CLOSED_INDEPENDENT_SEPARATE_EPOCH_FOUR_LEG_FUNCTIONAL53_UNION","reviewer":"/root/r11_feasibility","four_leg_observed53_each":True,"single_fresh_four_leg_epoch":False,"original_AMD64_A_RED92_relabeled":False,"AMD64_A_repeated":False,"root_continuation_release_sha256":sha(release),"original_AMD64_A_mapping_peer_sha256":sha(peer),"remaining3_terminal_sha256":sha(terminal_path),"source_static_packet_sha256":sha(packetfile),"source21_base20_frozen21_scanners13_exact_before_after":True,"per_leg":results,"all_four_canonical_ID_sets_equal53":True,"old_reader70_composition133_or_causal_rerun":False,"raw_pins":raw_pins,"harness_pins":harness,"review_operations":"Completed raw/JSON/XML/hash and harness-source read only; no product imports/test/Docker rerun or actual/source/shared-state edits.","functional_mechanics_evidence_only":True,"whole_or_SI3_actual_acceptance":False,"causal_release":False,"limits":"Private borrowed-FD/cooperative mechanics only. Original AMD-A harness92 remains RED with separate explicit mapping, remaining3 are fresh canonical-ID epochs. No source authority, public owner, flock5s/lostupdate/generation/time/nonce/backup/restore/antirollback/media-powerloss/service/actualSI3 acceptance.","findings":[],"auditor_sha256":sha(Path(__file__))}
    target=run/"runtime-union-independent-peer-r11-v1.json"
    assert not target.exists()
    target.write_text(json.dumps(out,indent=2)+"\n")
    print(str(target),sha(target))

if __name__=="__main__":
    main()
