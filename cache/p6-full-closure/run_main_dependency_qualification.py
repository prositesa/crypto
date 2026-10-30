from pathlib import Path
import hashlib
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
base=root/".cache/p6-full-closure/dependency-integration-20261030"
packet_path=base/"selector-packet.json"
assert hashlib.sha256(packet_path.read_bytes()).hexdigest()=="d1d660f8fd9f17d4aa0d2359c8a2c387dfb6bae136a084ce14e5ac32174466c8"
packet=json.loads(packet_path.read_text(encoding="utf-8"))
frozen=base/"native-first"
manifest=json.loads((frozen/"manifest.json").read_text(encoding="utf-8"))
assert manifest["head"]=="7e99b2ac57939615c56a742f0d4b658a7de805a0"
assert len(packet["selectors"])==29 and len(packet["architecture_after_this_focused_qualification"])==5
for name,pin in packet["source_sha256"].items():
    assert manifest["files"][name]==pin,name
    assert hashlib.sha256((frozen/"source"/name).read_bytes()).hexdigest()==pin,name
runner=root/".cache/p6-full-closure/frozen_native.py"
for label,selectors in (("P6-MAIN-INTEGRATION-FOCUSED-7e9",packet["selectors"]),("P6-MAIN-INTEGRATION-ARCH-7e9",packet["architecture_after_this_focused_qualification"])):
    subprocess.run([sys.executable,"-I",str(runner),"pytest",str(frozen),label,"B",*selectors],cwd=root,check=True)
