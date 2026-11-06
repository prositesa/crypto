"""Metadata rebinding of unchanged artifact bytes; never rebuild/retest/approval."""
from pathlib import Path
import hashlib,json,shutil,subprocess
R=Path("C:/Users/NSDAA/CRYPTO")
BASE=R/".cache/p6-full-closure/sbox-role-installed-cohort-20261106"
OLD=R/".cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-ARCH-FAILED24-20261106"
NEW=R/".cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-FIXTURE-34F648-20261106"
PACKET=BASE/"packet-9d6-actual-v1"
OUT=BASE/"packet-34f648-reused-v1"
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
a=json.loads((OLD/"manifest.json").read_text(encoding="utf-8"));b=json.loads((NEW/"manifest.json").read_text(encoding="utf-8"))
assert a["head"]=="9d6c2484cb98eb67ac12de05b250352c95a39416"
assert b["head"]=="34f648edbed67523d403e46158f78e0b23d73297"
assert len(a["files"])==len(b["files"])==2354
assert set(a["files"])==set(b["files"])
assert sha(OLD/"source.zip")==a["archive_sha256"]=="9e521705f8456a65e4903593f15d83ef18d1ffc4742df2b095619e4ae31c10c3"
assert sha(NEW/"source.zip")==b["archive_sha256"]=="dce554195dce385e4d567e881862026e93b76de1388c18e68761d5d4105e9b0d"
assert sha(PACKET/"ARTIFACT_PACKET.json")=="fda22f010203f5829cf5565b52506453b43ad1f044007bedb24552d2f0ec9fdd"
original=json.loads((PACKET/"ARTIFACT_PACKET.json").read_text(encoding="utf-8"));assert original["head"]==a["head"]
changed={n for n in a["files"] if a["files"][n]!=b["files"][n]}
assert changed=={"docs/HANDOFF.md","tests/unit/deploy/test_safebox_role.py"}
git_changed=set(subprocess.check_output(["git","diff","--name-only",a["head"],b["head"]],cwd=R,text=True).splitlines());assert git_changed==changed
inputs={n for n in a["files"] if n.startswith("src/trader_safebox/")}|{"scripts/deploy/build_sbox_bootstrap.py","deploy/router/release_manifest.py","deps/locks/safebox.lock"}
assert len(inputs)==156
for n in inputs:assert a["files"][n]==b["files"][n]
def check():
    assert sha(PACKET/"ARTIFACT_PACKET.json")=="fda22f010203f5829cf5565b52506453b43ad1f044007bedb24552d2f0ec9fdd"
    for archive,manifest in ((OLD,a),(NEW,b)):
        assert sha(archive/"source.zip")==manifest["archive_sha256"]
        for n,h in manifest["files"].items():assert sha(archive/"source"/n)==h
    for n,row in original["files"].items():assert (PACKET/n).stat().st_size==row["size"] and sha(PACKET/n)==row["sha256"]
check()
OUT.mkdir()
for n,row in original["files"].items():
    shutil.copyfile(PACKET/n,OUT/n)
    assert sha(OUT/n)==row["sha256"] and (OUT/n).stat().st_size==row["size"]
bound={**original,"status":"REUSED_COMPONENT_ARTIFACT_BYTES_NEW_SOURCE_BOUND_NATIVE_UNRUN","head":b["head"],"source_zip_sha256":b["archive_sha256"],"source_inventory_sha256":sha(NEW/"manifest.json"),"reused_original_packet_sha256":sha(PACKET/"ARTIFACT_PACKET.json"),"original_source_head":a["head"],"original_source_zip_sha256":a["archive_sha256"],"binding_script_sha256":sha(Path(__file__)),"byte_input_equality":{n:b["files"][n] for n in sorted(inputs)},"binding_scope":"Current2354Git source binding of reused7bytes ONLY; no rebuild/download/native4retest/new4PASS/IMAGEorRoleacceptance"}
(OUT/"ARTIFACT_PACKET.json").write_text(json.dumps(bound,indent=2)+"\n",encoding="utf-8")
check()
assert all(sha(OUT/n)==row["sha256"] for n,row in original["files"].items())
proof={"old_head":a["head"],"new_head":b["head"],"old_packet_sha256":sha(PACKET/"ARTIFACT_PACKET.json"),"new_packet_sha256":sha(OUT/"ARTIFACT_PACKET.json"),"new_manifest_sha256":sha(NEW/"manifest.json"),"changed_scope":sorted(changed),"equality_inputs":bound["byte_input_equality"],"all153SafeBox_plus_builder_verifier_lock_exact":True,"all7artifact_bytes_exact":True,"old_source_and_original_packet_before_after_held":True,"native_rebuilt_or_retested":False}
(BASE/"native-driver-v3/ARTIFACT_REUSE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:v for k,v in proof.items() if k!="equality_inputs"}),flush=True)
