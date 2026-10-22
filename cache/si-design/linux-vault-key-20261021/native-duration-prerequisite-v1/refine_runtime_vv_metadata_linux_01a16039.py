"""Pre-execution metadata fix for legitimate spaces in parameter IDs; no pytest."""
import ast
import hashlib
import json
import re
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
history=HERE/"history/runtime-vv-preparation-revision"
history.mkdir(parents=True)
paths=("runtime_host_guarded_linux_01a16039.py","runtime-plan-linux-01a16039-v1.json","runtime-harness-preparation-linux-01a16039-v1.json")
for name in paths:shutil.copyfile(HERE/name,history/name)
host=HERE/paths[0]
raw=host.read_bytes()
old=b'rb"^(tests/\\S+::\\S+) PASSED"'
new=b'rb"^(tests/[^\\r\\n]+?::[^\\r\\n]+?) PASSED(?: \\[\\s*\\d+%\\])?\\r?$"'
assert raw.count(old)==1
updated=raw.replace(old,new,1)
ast.parse(updated)
host.write_bytes(updated)
pattern=re.compile(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$",re.MULTILINE)
synthetic=b"tests/unit/boundary/test_clock_rule.py::test_other_clock_routes_still_fail_inside_the_exact_duration_path[\\ndef another():\\n    return time.monotonic_ns()\\n] PASSED [ 23%]\n"
matches=pattern.findall(synthetic)
assert len(matches)==1 and matches[0]==synthetic.split(b" PASSED",1)[0]
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
plan_path=HERE/paths[1]
plan=json.loads(plan_path.read_bytes())
plan["host_runner"]["sha256"]=sha(host)
plan["pre_execution_vv_metadata_refinement"]="Parameterized source-string IDs legitimately contain spaces; vv matching anchors final PASSED/progress suffix rather than forbidding whitespace inside an exact hook-ID. Builtin re synthetic-only correspondence checked; no pytest collection/run."
plan_path.write_bytes((json.dumps(plan,indent=2)+"\n").encode("utf-8"))
prep_path=HERE/paths[2]
prep=json.loads(prep_path.read_bytes())
prep["host_sha256"]=sha(host)
prep["runtime_plan_sha256"]=sha(plan_path)
prep["pre_execution_vv_metadata_refinement"]=True
prep_path.write_bytes((json.dumps(prep,indent=2)+"\n").encode("utf-8"))
(history/"proof.json").write_bytes((json.dumps({"kind":"preexecution vv parameter-space parser fix only","old_host_sha256":hashlib.sha256(raw).hexdigest(),"new_host_sha256":sha(host),"source981_pins_unchanged":True,"inner_unchanged":True,"synthetic_re_check_only":True,"product_imports_pytest_collection_or_execution":0},indent=2)+"\n").encode("utf-8"))
print(json.dumps({"host_sha256":sha(host),"inner_sha256":sha(HERE/"runtime_inner_linux_01a16039.py"),"plan_sha256":sha(plan_path),"source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"execution":0}))
