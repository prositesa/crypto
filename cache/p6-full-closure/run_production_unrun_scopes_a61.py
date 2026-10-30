from pathlib import Path
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
base=root/".cache/p6-full-closure/account-custody-v1"
target=base/"production-native-first-a61"
packet=json.loads((base/"production-first-selector-packet.json").read_text(encoding="utf-8"))
for label,selectors in packet["scopes"][2:]:
    assert not (target/(label+"-result.json")).exists(),label
    subprocess.run([sys.executable,"-I",str(root/".cache/p6-full-closure/frozen_native.py"),"pytest",str(target),label,"B",*selectors],cwd=root,check=True)
