"""One candidate-independent public vector, same pinned AES backend explicitly."""
from pathlib import Path
import hashlib
import json
import subprocess

here = Path(__file__).resolve().parent
out = here / "literal-golden-run0002"
out.mkdir()
script = r'''import hashlib,hmac,json,cryptography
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
'''
(out / "construction.py").write_bytes(script.encode())
command = ["docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
           "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--entrypoint", "/opt/venv/bin/python",
           "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
           "-I", "-B", "-c", script]
done = subprocess.run(command, capture_output=True, timeout=60, check=True)
for name, raw in [("stdout", done.stdout), ("stderr", done.stderr)]:
    (out / (name + ".txt")).write_bytes(raw)
value = json.loads(done.stdout)
assert value["sealed_bytes"] == value["plaintext_bytes"] + 64 + 16
record = {"command": command, "exit": done.returncode, "result": value,
          "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
          "candidate_import": False, "network": "none", "account_mounts": False, "root_repo_mount": False}
(out / "receipt.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps(value, sort_keys=True))
