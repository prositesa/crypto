import hashlib,hmac,json,cryptography
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
assert cryptography.__version__=="50.0.2"
prk=hmac.digest(bytes(32),bytes(range(32)),"sha256")
entry=hmac.digest(prk,b"trader-vault/1/entry"+bytes([1]),"sha256")
identifier=hmac.digest(prk,b"trader-vault/1/key-id"+bytes([1]),"sha256")[:16]
nonce=bytes(range(12));value=b"public entry canary"
aad=b"trader-vault/1/entry"+bytes([0])+identifier+b"trader-test"+bytes([0])+b"alpha"
ciphertext=AESGCM(entry).encrypt(nonce,value,aad)
assert len(ciphertext)==len(value)+16
print(json.dumps({"scope":"public deterministic vector; no candidate import; same AES backend not a second AES implementation", "cryptography":cryptography.__version__,"plaintext_bytes":len(value),"sealed_bytes":len(ciphertext),"sealed_sha256":hashlib.sha256(ciphertext).hexdigest(),"sealed_hex":ciphertext.hex(" "),"aad_hex":aad.hex(" ")},sort_keys=True))
