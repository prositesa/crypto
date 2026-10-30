from pathlib import Path
import hashlib
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
base=root/".cache/p6-full-closure/core-link-idle-v1"
packet=base/"repair-selectors.json"
assert hashlib.sha256(packet.read_bytes()).hexdigest()=="8d95703852ec55a6cb71ccf600bc328b131e64c1908ffa4ef96b501c6503631e"
selectors=json.loads(packet.read_text(encoding="utf-8"))["selectors"]
assert len(selectors)==8
subprocess.run([sys.executable,"-I",str(root/".cache/p6-full-closure/frozen_native.py"),"pytest",str(base/"native-repair"),"P6-CORE-LINK-IDLE-REPAIR-fc8","B",*selectors],cwd=root,check=True)
