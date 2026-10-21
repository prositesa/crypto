"""Windows local pre-copy hashes + dedicated suite only; never contact router."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import time

root=Path(__file__).resolve().parent
project=root.parents[2]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
pins_path=root/"v6-v2-deploy-evidence-pins-01a16039.json"
assert sha(pins_path)=='67f8316f7f06c9cd1236be9e3d68e31b7abdfea1d9b3d1a9b6a292be272ee38c'
pins=read(pins_path)["pins"]
def check_pins():
    for name,row in pins.items():
        relative=PurePosixPath(name)
        assert not relative.is_absolute() and ".." not in relative.parts
        path=root/relative
        info=path.lstat()
        assert stat.S_ISREG(info.st_mode) and not path.is_symlink() and path.resolve().is_relative_to(root.resolve())
        assert info.st_size==row["bytes"] and sha(path)==row["sha256"],name
check_pins()
baseline=read(root/"router-v6-startup-baseline15-01a16039.json")
proposal=read(root/"router-v6-startup-proposed-manifest-01a16039.json")
active=read(project/".cache/sync-router/manifest.json")
assert len(baseline["entries"])==15 and len(proposal["entries"])==16
assert proposal["entries"][:15]==baseline["entries"]
assert {k:v for k,v in proposal.items() if k!="entries"}=={k:v for k,v in baseline.items() if k!="entries"}
assert active in (baseline,proposal),"active manifest differs from reviewed15/16"
assert proposal["entries"][15]["src"]=="cache/ai-tools/provider-subscription-audit-20261021/candidates-v6-startup-v2/install_verified_dsh.py"
assert proposal["entries"][15]["after"]==["/usr/local/bin/python3","-I","-S","-B","/home/trader/ai-setup/install_verified_dsh_v6_startup_diagnostic.py","--start-staged-install"]
assert sha(root/"install_verified_dsh.py")=="fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
assert sha(root/"candidates-v5-diagnostic/install_verified_dsh.py")=="7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
assert sha(root/"candidates-v5-diagnostic/test_install_verified_dsh.py")=="09f92109ce824ed8d0c844a016d35ad4d9d5c2aea89f12a252e0e567794c1e40"
assert sha(root/"candidates-v6-startup-v2/install_verified_dsh.py")=="6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f"
assert read(root/"v6-v2-root-review-01a16039.json")["status"]=="CLEAR_LOCAL_DIAGNOSTIC_ONLY_FOR_NORMAL_DEPLOY_PROPOSAL"
assert read(root/"v6-v2-peer-review-linux-mail-01a16039.json")["status"]=="CLEAR_FOR_EXACT_CACHE_DIAGNOSTIC_SOURCE_AND_LOCAL_EVIDENCE_ROOT_ADOPTION_SEPARATE"
packet=read(root/"v6-v2-local-packet-01a16039.json")
for name,record in packet["evidence"].items():
    directory=root/name
    receipt=read(directory/"receipt.json")
    assert receipt["exit"]==0 and receipt["source_unchanged"] is True
    for filename,digest in receipt["raw_sha256"].items():
        assert sha(directory/filename)==digest
    for filename,digest in receipt["pins"].items():
        assert sha(directory/"source"/filename)==digest
    for filename,digest in receipt["harness_pins"].items():
        assert sha(directory/"harness"/filename)==digest
    if "actual-cli" in name:
        value=json.loads((directory/"stdout.txt").read_bytes().splitlines()[-1])
        assert value["source_import_injection"] is False and value["worker_identity_injection"] is False and value["network"]=="none" and value["account_mounts"] is False
        assert value["real_terminal_restored_exactly"] is True
        assert value["terminal_bytes"]<=32768 and value["terminal"]["installed"] is False and value["terminal"]["install"] is None
wheel=root.parent/"dsh-account-router-20261021/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl"
assert stat.S_ISREG(wheel.lstat().st_mode) and not wheel.is_symlink() and wheel.stat().st_size==96833408
digest=hashlib.sha256()
with wheel.open("rb") as stream:
    while block:=stream.read(1048576):
        digest.update(block)
assert digest.hexdigest()=="71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"
assert sys.platform=="win32","Normal pre-copy suite is the reviewed Windows leg"
started=time.monotonic()
result=subprocess.run([sys.executable,"-I","-S","-B",str(root/"candidates-v6-startup-v2/run_unit_suite.py")],cwd=root,capture_output=True,timeout=120)
check_pins()
assert read(project/".cache/sync-router/manifest.json")==active
stem="v6-v2-precopy-"+str(time.time_ns())
raws={}
for suffix,data in ((".stdout",result.stdout),(".stderr",result.stderr)):
    path=root/(stem+suffix)
    with path.open("xb") as stream:
        stream.write(data)
    raws[path.name]=sha(path)
report={"status":"LOCAL_PRECOPY_PASS" if result.returncode==0 else "LOCAL_PRECOPY_FAIL","exit":result.returncode,"seconds":round(time.monotonic()-started,3),"host":sys.platform,"raw_sha256":raws,"pinned_files":len(pins),"source_sha256":"6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f","old_v5_source_and76_suite_hashes_verified":True,"old15_entries_and_settings_exact":True,"active_manifest_entries":len(active["entries"]),"public_wheel_sha256":digest.hexdigest(),"scope":"Diagnostic version only; installed=false. Isolated E9/F and format evidence, no full lint/strict mypy claim. Windows3PASS/43POSIXskip is not a new Linux46/actualCLI run. No router/deployment/cause/isolation claim.","router_commands":0,"active_manifest_writes":False}
with (root/(stem+".json")).open("x",encoding="utf-8",newline="\n") as stream:
    stream.write(json.dumps(report,indent=2,sort_keys=True)+"\n")
print(json.dumps(report,sort_keys=True))
raise SystemExit(result.returncode)
