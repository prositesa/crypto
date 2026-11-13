from pathlib import Path
from types import ModuleType
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
release_raw=io(B/'ROOT_BOOTSTRAP_RELEASE.json').read_bytes()
assert hashlib.sha256(release_raw).hexdigest()=='8e1c9c6deeb162b4772a9530f0c9d95018dc6a7bb7db3cd7b0c9b14fcc316ed7'
release=json.loads(release_raw)
p=B/'bootstrap_once_DRAFT.py';raw=io(p).read_bytes()
assert hashlib.sha256(raw).hexdigest()==release['caller_sha256']=='69d87bbdc858f9437d2c2468780b03e3cbcf2c2fc38942bef05e6cf6ee8d8aec'
module=ModuleType('_root_actual_bootstrap_once');module.__file__=str(p)
exec(compile(raw,str(p),'exec'),module.__dict__)
print('ORIGINAL_BOOTSTRAP_ONE_ATTEMPT_WAITING_FOR_ORIGINAL_MUTEX',flush=True)
done=module.bootstrap_once(release['ack_sha256'],release['binding_sha256'])
result=io(B/'ACTUAL_BOOTSTRAP_RESULT.json').read_bytes()
print('ACTUAL_BOOTSTRAP_RESULT_SHA256',hashlib.sha256(result).hexdigest(),flush=True)
print(result.decode('utf-8'),flush=True)
raise SystemExit(done.code)
