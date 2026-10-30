from pathlib import Path
import hashlib
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
base=root/".cache/p6-full-closure/account-custody-v1"
target=base/"core-context-crash/native-baseline-83f"
manifest=json.loads((target/"manifest.json").read_text(encoding="utf-8"))
assert manifest["head"].startswith("83fd7c03b")
packet=base/"old-input-preflight/selectors.json"
assert hashlib.sha256(packet.read_bytes()).hexdigest()=="35421bc5677333b1c76917d24bb4b686bf2a577f6110ec71506ccbe4c1956ea0"
document=json.loads(packet.read_text(encoding="utf-8"))
selectors=[v["selector"] for v in document["changed_input"]+document["narrow_changed_helper_lifecycle_regression"]]
assert len(selectors)==14
subprocess.run([sys.executable,"-I",str(root/".cache/p6-full-closure/frozen_native.py"),"pytest",str(target),"P6-OLD-CHANGED-INPUTS-83f","B",*selectors],cwd=root,check=True)
