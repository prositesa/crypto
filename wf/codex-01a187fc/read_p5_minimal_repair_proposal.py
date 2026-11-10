from pathlib import Path
import hashlib
R=Path('C:/Users/NSDAA/CRYPTO')
p=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/UID_P5_MINIMAL_COPY_REPAIR_PROPOSAL.json'
assert p.is_relative_to(R)
p=Path('//?/' + p.as_posix())
raw=p.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='77da11c20e300326fc026c083f66108957b914ddf34789a70d0a2e10c51852b1'
print(raw.decode('utf-8'))
