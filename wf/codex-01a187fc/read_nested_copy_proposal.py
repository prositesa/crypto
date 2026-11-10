from pathlib import Path
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/DIAG-PAPER-CLONE3BD-ARM-A'
X = Path('\\\\?\\' + str(N))
raw = (X / 'UID_NESTED_CHECKED_COPY_CAUSAL_PROPOSAL.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'f47248ea50f9a09209da225dc043a34a2bfc18061f31de8c2665d1ea435c329c'
print(json.dumps(json.loads(raw), ensure_ascii=False, indent=2))
