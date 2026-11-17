from pathlib import Path
import hashlib
import json

P = Path(__file__).parent
D = P / "source-cut-v1"
T = P / "delegated-inputs-orphan-rsrc-v1"
helper_sha = "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d"
driver_sha = "914464f1110abd0df389aab21dabd7ea216d0ae7e473032c5a27f7d45cb8428c"
review_sha = "d1fd7111338e94c747102f494dbb385413780ebbf5b2ada23b353ee8869c0671"
new = (T / "PROPOSED_DELEGATED_INPUTS.py").read_bytes()
assert hashlib.sha256(new).hexdigest() == helper_sha
assert hashlib.sha256((T / "TAIL_ONLY_v5.py").read_bytes()).hexdigest() == driver_sha
assert hashlib.sha256((T / "root-independent-review-v1/RESULT.json").read_bytes()).hexdigest() == review_sha
old = (P / "DELEGATED_INPUTS.py").read_bytes()
assert hashlib.sha256(old).hexdigest() == "ce91ab8f78d9f9d7a9848380b66743137a4f66d3253916af286f45f9aec8102b"
(T / "DELEGATED_INPUTS.ce91.before.py").write_bytes(old)
(P / "DELEGATED_INPUTS.py").write_bytes(new)
contract = json.loads((D / "TAIL_CONTRACT.json").read_text(encoding="utf-8"))
contract.update(helper_sha256=helper_sha, driver_sha256=driver_sha, independent_source_review_sha256=review_sha)
path = D / "ORPHAN_TAIL_CONTRACT.json"
assert not path.exists()
path.write_bytes((json.dumps(contract, indent=2) + "\n").encode("utf-8"))
text = (P / "RUN_TAIL_CAPTURE.py").read_text(encoding="utf-8")
text = text.replace("delegated-inputs-rsrc-tail-v1/TAIL_ONLY_v4.py", "delegated-inputs-orphan-rsrc-v1/TAIL_ONLY_v5.py")
text = text.replace("TAIL_CONTRACT.json", "ORPHAN_TAIL_CONTRACT.json").replace("INPUT_BEFORE4", "INPUT_BEFORE5")
text = text.replace("ce91ab8f78d9f9d7a9848380b66743137a4f66d3253916af286f45f9aec8102b", helper_sha)
text = text.replace("b223deafde71d882046cd435b6daa7a1c1695db48439e8f469a8320a2e7a8798", driver_sha)
target = P / "RUN_TAIL_CAPTURE_V5.py"
assert not target.exists()
compile(text, str(target), "exec")
target.write_bytes(text.encode("utf-8"))
print(hashlib.sha256(path.read_bytes()).hexdigest())
