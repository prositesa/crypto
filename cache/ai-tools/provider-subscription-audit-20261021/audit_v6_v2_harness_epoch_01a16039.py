"""Document per-run harness bytes; no execution of candidate or test suite."""
import ast
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
name="run_v6_v2_startup_local_01a16039.py"
unit=root/"v6-v2-development-linux-unit-01a16039/harness"/name
actual=root/"v6-v2-actual-cli-full-01a16039/harness"/name
before=unit.read_bytes()
after=actual.read_bytes()
old=b'timeout=1080 if MODE == "full" else 75'
new=b'timeout=1080 if MODE == "full" else 200 if MODE == "missing" else 75'
assert before.count(old)==1
assert before.replace(old,new)==after
assert (root/name).read_bytes()==after
assert (root/"v6-v2-development-windows-unit-01a16039/harness"/name).read_bytes()==before
assert (root/"v6-v2-actual-cli-missing-01a16039/harness"/name).read_bytes()==after
ast.parse(before)
ast.parse(after)
result={"status":"EXACT_ONE_EXPRESSION_DIFF_ONLY_NO_RUNTIME_RERUN","unit_and_Windows_harness_sha256":hashlib.sha256(before).hexdigest(),"actual_missing_full_current_frozen_harness_sha256":hashlib.sha256(after).hexdigest(),"old_expression":old.decode(),"new_expression":new.decode(),"reason":"Five explicit negative-status CLI controls after the genuine missing-wheel terminal add up to ten additional separately bounded CLI calls. Host evidence wrapper permits200 seconds only for missing mode. Product worker900/check90/version15/cleanup2 and every inner CLI timeout10 remain unchanged.","mode_effects":{"unit":"75 seconds in both snapshots; exact same executed branch/command/source/test bytes","windows":"75 seconds in both snapshots; exact same executed branch/command/source/test bytes","full":"1080 seconds in both snapshots","missing":"host wrapper75 to200; inner50-second poll budget and product timeouts unchanged"},"claims":"Each run snapshot matches that run's recorded digest. Current-final harness bytes are NOT claimed to have executed the unit/Windows runs. The complete one-expression delta is proven by literal byte replacement plus parsed AST; no unit rerun is needed to establish the unchanged unit branch.","source_and_tests_changed":False,"source_sha256":"6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f"}
path=root/"v6-v2-harness-epoch-addendum-01a16039.json"
with path.open("x",encoding="utf-8",newline="\n") as stream:
    stream.write(json.dumps(result,indent=2,sort_keys=True)+"\n")
print(hashlib.sha256(path.read_bytes()).hexdigest())
