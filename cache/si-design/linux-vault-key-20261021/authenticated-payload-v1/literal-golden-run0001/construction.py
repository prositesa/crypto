import hashlib,hmac,json,cryptography
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
assert cryptography.__version__=="50.0.2"
master=bytes(range(32));nonce=bytes(range(12));payload=b"public opaque canary, not JSON"
prk=hmac.digest(bytes(32),master,"sha256")
index=hmac.digest(prk,b"trader-vault/1/index"+bytes([1]),"sha256")
identifier=hmac.digest(prk,b"trader-vault/1/key-id"+bytes([1]),"sha256")[:16]
header=b"TRDVAULT"+(1).to_bytes(2,"big")*3+bytes(2)+identifier+(7).to_bytes(8,"big")+(9).to_bytes(8,"big")+nonce+(len(payload)+16).to_bytes(4,"big")
assert len(header)==64
data=header+AESGCM(index).encrypt(nonce,payload,header)
print(json.dumps({"scope":"public deterministic golden only; candidate not imported", "cryptography":cryptography.__version__,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"spaced_hex":data.hex(" ")},sort_keys=True))
