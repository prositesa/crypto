"""Complete manifest and stopped-container metadata binding, parse/hash only."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
packetpath=HERE/"runtime-red-completed-packet-linux-01a16039.json"
peerpath=HERE/"runtime-stopped-RED-independent-peer-r11-v2.json"
assert sha(packetpath)=="604aec56895638d2f4e6e2e45bca3bdb34d43676f8185a27e1f67a700630846d"
assert sha(peerpath)=="af5b5b5843057881b3d3aab924ef5590aecc11d0d75dc51dd4f67e8c400f7fb4"
packet,peer=read(packetpath),read(peerpath)
assert peer["findings"]==[] and peer["all_four_runtime_pass"] is False
evpath=HERE/packet["evidence"]["path"]
assert sha(evpath)==packet["evidence"]["sha256"]=="5a3b992f240a0911618e75b14344f1502f31fd2c4b90132004828440b56211b9"
evidence=read(evpath)
assert len(evidence)==packet["evidence"]["entries"]==1023
for relative,expected in evidence.items():
 path=(HERE/relative).resolve()
 assert path.is_relative_to(HERE) and ".claude" not in path.parts
 assert sha(path)==expected
for relative,expected in packet["external_pins"].items():
 path=(HERE/relative).resolve()
 assert path.is_relative_to(HERE) and sha(path)==expected
assert len(packet["external_pins"])==9
assert packet["terminal_sha256"]==peer["terminal_sha256"]
run=HERE/packet["runtime_epoch"]
for label in ("amd64-A","amd64-B","arm64-A"):
 row=next(v for v in packet["observed_legs"] if v["leg"]==label)
 receipt=read(run/label/"receipt.json")
 assert row["nodeids"]==receipt["successful_unique_vv_nodeids"]
 assert row["receipt_sha256"]==sha(run/label/"receipt.json")
 assert row["exit"]==receipt["exit"]
 assert row["observed_unique_vv_passed"]==len(row["nodeids"])
arm=run/"arm64-A"
receipt=read(arm/"receipt.json")
start=read(arm/"start.json")
command=receipt["command"]
assert command==start["command"]
for flag,value in (("--network","none"),("--user","1000:1000"),("--memory","512m"),("--cap-drop","ALL"),("--security-opt","no-new-privileges"),("--platform","linux/arm64")):
 assert command[command.index(flag)+1]==value
assert "--read-only" in command and "--pull=never" in command
ownedname=command[command.index("--name")+1]
check=read(arm/"posttimeout-owned-container-check.json")
assert check["command"]==["docker","ps","-a","--filter","name=^/"+ownedname+"$","--format","{{.Names}}"]
assert check["exit"]==0 and check["named_container_remaining"] is False
assert (arm/"posttimeout-owned-container-check.stdout.txt").read_bytes()==b""
assert (arm/"posttimeout-owned-container-check.stderr.txt").read_bytes()==b""
assert (arm/"timeout-kill-stdout.txt").read_bytes().strip()==ownedname.encode()
assert (arm/"timeout-kill-stderr.txt").read_bytes()==b""
assert not (run/"arm64-B").exists()
out=HERE/"runtime-stopped-RED-manifest-independent-addendum-r11-v1.json"
assert not out.exists()
result={"status":"INDEPENDENT_DURATION_RED_PACKET_MANIFEST_AND_LIFECYCLE_METADATA_CLOSED","base_peer_sha256":sha(peerpath),"packet_sha256":sha(packetpath),"evidence_pins_sha256":sha(evpath),"evidence_pins_recomputed_exact":1023,"external_pins_recomputed_exact":9,"author_node_lists_match_raw_receipt_checked_by_base_peer":True,"only_actual_owned_timeout_container_kill_and_absence_records_bound":ownedname,"ARM_A_runtime_environment_attestation":"Host command only; no completed inner payload, postrun private-source proof, hooks or XML was available. No inherited AMD runtime attestation is donated.","classification":"Original timeout124 RED retained; AMD47x2 completed, ARM45 raw-vv only, ARM-B0. Scope-law last visible start, suppression not observed; underlying latency cause UNPROVEN.","all_four_runtime_pass":False,"no_tests_product_imports_or_new_containers_by_reviewer":True,"actual_policy_owner_5s_UTC_or_full_R11_acceptance":False}
out.write_bytes((json.dumps(result,indent=2)+"\n").encode())
print(json.dumps({"output":str(out),"sha256":sha(out),"pins":1023,"external":9,"status":result["status"]}))
