"""Original deploy pre-copy check; no router operation, no synthetic test receipt."""
import hashlib
import json
from pathlib import Path
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
B = Path("\\\\?\\"+str(R/REL))
intent = json.loads((B/"ACTUAL_DEPLOY_INTENT_C186.json").read_text(encoding="utf-8"))
ack_raw = (B/"ROOT_DEPLOY_ACK_C186.json").read_bytes()
assert hashlib.sha256(ack_raw).hexdigest() == intent["ack_sha256"]
ack = json.loads(ack_raw)
raw = (B/"transport_host_c186.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == ack["adapter_sha256"]
module = ModuleType("_finite_anyio_local_check")
module.__file__ = str(R/REL/"transport_host_c186.py")
exec(compile(raw,module.__file__,"exec"),module.__dict__)
module.validate_ack(ack,intent["binding_sha256"],"DEPLOY_TEN_INPUTS",hashlib.sha256(raw).hexdigest())
module.bound_inputs(R/REL/"BOUND_TRANSPORT_C186.json",intent["binding_sha256"])
print("EXACT_TEN_PUBLIC_INPUTS_AND_CURRENT_BOUND_QUALIFICATION_PASS")
