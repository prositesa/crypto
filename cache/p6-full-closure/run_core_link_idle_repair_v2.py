from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
base=root/".cache/p6-full-closure/core-link-idle-v1"
packet=base/"repair-selectors.json"
assert hashlib.sha256(packet.read_bytes()).hexdigest()=="8d95703852ec55a6cb71ccf600bc328b131e64c1908ffa4ef96b501c6503631e"
selectors=json.loads(packet.read_text(encoding="utf-8"))["selectors"]
normalized=list(dict.fromkeys(value.split("[",1)[0] for value in selectors))
assert len(selectors)==8 and len(normalized)==5
source=base/"native-repair/source/tests/unit/brain/test_link_client.py"
tree=ast.parse(source.read_text(encoding="utf-8"))
functions={node.name:node for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
actual_ids={}
for name in ("test_actual_partial_frame_has_one_bounded_deadline","test_actual_unix_eof_and_truncation_never_make_a_frame"):
    decorator=next(node for node in functions[name].decorator_list if isinstance(node,ast.Call) and any(key.arg=="ids" for key in node.keywords))
    ids=ast.literal_eval(next(key.value for key in decorator.keywords if key.arg=="ids"))
    requested={value.rsplit("[",1)[1][:-1] for value in selectors if "[" in value and value.split("::",1)[1].split("[",1)[0]==name}
    assert set(ids)==requested,(name,ids,requested)
    actual_ids[name]=ids
(base/"host-preflight-selector-normalization.json").write_text(json.dumps({"original_packet_sha256":hashlib.sha256(packet.read_bytes()).hexdigest(),"original_host_preflight":"cached frozen_native accepts only legacy literalSIGKILL[9]; rejected [header]/[body]/[eof] ids BEFORE any Linux launch", "production_native_status_after_host_error":"UNRUN, not a product failure", "exact_same_case_union":True,"static_literal_ids":actual_ids,"original":selectors,"normalized":normalized,"reason":"Each requested parameter ID exhausts the frozen literal IDs, so function selectors execute exactly the same 8cases without unsupported host-id handling; no test/assertion/source change or extra replay"},indent=2)+"\n",encoding="utf-8",newline="\n")
subprocess.run([sys.executable,"-I",str(root/".cache/p6-full-closure/frozen_native.py"),"pytest",str(base/"native-repair"),"P6-CORE-LINK-IDLE-REPAIR-fc8-v2","B",*normalized],cwd=root,check=True)
