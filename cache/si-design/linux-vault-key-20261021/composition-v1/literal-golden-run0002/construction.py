import hashlib,hmac,json,cryptography
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
assert cryptography.__version__=="50.0.2"
prk=hmac.digest(bytes(32),bytes(range(32)),"sha256")
index=hmac.digest(prk,b"trader-vault/1/index"+bytes([1]),"sha256")
identifier=hmac.digest(prk,b"trader-vault/1/key-id"+bytes([1]),"sha256")[:16]
nonce=bytes(range(12));value=b'{"entries":[],"namespace":"trader","schema":1}'
header=b"TRDVAULT"+b"\x00\x01"*3+bytes(2)+identifier+(7).to_bytes(8,"big")+(11).to_bytes(8,"big")+nonce+(len(value)+16).to_bytes(4,"big")
assert len(header)==64
sealed=header+AESGCM(index).encrypt(nonce,value,header)
print(json.dumps({"scope":"public independent stdlibHMAC/manualheader/literalJSON; same AES backend not second AES implementation","cryptography":cryptography.__version__,"plaintext_bytes":len(value),"sealed_bytes":len(sealed),"sealed_sha256":hashlib.sha256(sealed).hexdigest(),"sealed_hex":sealed.hex(" ")},sort_keys=True))
