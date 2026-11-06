from pathlib import Path
import ast,hashlib,json,zipfile
ROOT=Path("C:/Users/NSDAA/CRYPTO")
BASE=ROOT/".cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106"
HERE=BASE/"peer-loop-composition-v1"
FROZEN=HERE/"FROZEN-33440EDE9"
OLD=BASE/"fixture-correction-v2-read-bounds/native-peer-driver-v5-functional"
NEW=HERE/"native-peer-driver-v6-composition"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
m=json.loads((FROZEN/"manifest.json").read_text(encoding="utf-8"))
assert m["head"]=="33440ede9025ba202fe2daf1275fb0afc4fcbfa1" and len(m["files"])==2149
with zipfile.ZipFile(FROZEN/"frozen.zip") as z:
 assert {n for n in z.namelist() if not n.endswith("/") }==set(m["files"])
 for n,h in m["files"].items():assert hashlib.sha256(z.read(n)).hexdigest()==h and sha(FROZEN/"source"/n)==h
(FROZEN/"producer-inventory.json").write_text(json.dumps({k:m[k] for k in ("head","files","archive_sha256")},indent=2),encoding="utf-8")
changes={OLD.relative_to(ROOT).as_posix():NEW.relative_to(ROOT).as_posix(),(BASE/"fixture-correction-v2-read-bounds/FROZEN-C942A6BBC").relative_to(ROOT).as_posix():FROZEN.relative_to(ROOT).as_posix(),"c942a6bbcdee5e11a83fc4a178d4e5a74a1b0981":m["head"],"b413314c8a287a6725266e72bf374199d2f4f7bd59c2f893b887e874e9ccb9ea":m["archive_sha256"],"867084a2f81c41653170a54b04afb9727bd08b7243179d7725931fece4943e45":sha(FROZEN/"producer-inventory.json"),"P5-E2-NATIVE-PEER5-FUNCTIONAL-C942":"P5-E2-NATIVE-PEER5-COMPOSITION-3344","579fb38f09533db17274f8f9ae87e6c7610a0407daf7daf75f05103014ff6bf2":m["files"]["tests/unit/adapters/test_gate_face_send_window.py"]}
raw=(OLD/"run_peer_checked.py").read_text(encoding="utf-8");new=raw
for x,y in changes.items():assert new.count(x)==1;new=new.replace(x,y)
inverse=new
for x,y in changes.items():inverse=inverse.replace(y,x)
assert inverse==raw;ast.parse(new);NEW.mkdir(exist_ok=True);(NEW/"run_peer_checked.py").write_text(new,encoding="utf-8");(NEW/"peer_inner.py").write_bytes((OLD/"peer_inner.py").read_bytes())
ready={"status":"SOURCE_AND_DRIVER_DELTA_READY_NATIVE_UNRUN","head":m["head"],"frozen":str(FROZEN),"files":2149,"zip_sha256":m["archive_sha256"],"normal_inventory_sha256":sha(FROZEN/"producer-inventory.json"),"driver_sha256":sha(NEW/"run_peer_checked.py"),"inner_sha256":sha(NEW/"peer_inner.py"),"driver_inverse_exact":True,"only_rebinds":changes,"AST_proof_sha256":sha(HERE/"AST_PROOF.json"),"test_sha256":m["files"]["tests/unit/adapters/test_gate_face_send_window.py"],"native":"UNRUN. First prior run aborted before first case body. Allfive remain unexecuted."}
(HERE/"SOURCE_READY.json").write_text(json.dumps(ready,indent=2),encoding="utf-8");(HERE/"SOURCE_FREEZE.json").write_text(json.dumps({str(p.relative_to(HERE)):sha(p) for p in (HERE/"SOURCE_READY.json",HERE/"AST_PROOF.json",NEW/"run_peer_checked.py",NEW/"peer_inner.py")},indent=2),encoding="utf-8");print(json.dumps({"ready":sha(HERE/"SOURCE_READY.json"),"freeze":sha(HERE/"SOURCE_FREEZE.json"),**ready},indent=2))
