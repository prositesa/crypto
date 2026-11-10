from pathlib import Path
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
SO = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1'
p = Path('\\\\?\\' + str(SO)) / 'DIAG-PAPER-FRESH71D-ARM-A/UID_GENERIC_CLONE_FRESH_ANNOTATION_FIX_PROPOSAL.json'
raw = p.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '31e273acf16fe946c8593111bcecc49009d30c6554e49814a53a1882c85586c7'
value = json.loads(raw)
print(json.dumps(value, ensure_ascii=False, indent=2)[:18500])
