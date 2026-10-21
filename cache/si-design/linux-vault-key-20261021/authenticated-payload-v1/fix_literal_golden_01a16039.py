"""Anchor exact public envelope bytes with a candidate-independent construction."""
from pathlib import Path
import hashlib
import json
import subprocess

here = Path(__file__).resolve().parent
out = here / "literal-golden-run0001"
out.mkdir(exist_ok=True)
script = '''import hashlib,hmac,json,cryptography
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
'''
assert (out / "construction.py").read_bytes() == script.encode()
argv = ["docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
        "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--entrypoint", "/opt/venv/bin/python",
        "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
        "-I", "-B", "-c", script]
done = subprocess.CompletedProcess(argv, 0, (out / "stdout.txt").read_bytes(), (out / "stderr.txt").read_bytes())
value = json.loads(done.stdout)
vector = bytes.fromhex(value["spaced_hex"])
assert len(vector) == value["bytes"] == 64 + len(b"public opaque canary, not JSON") + 16
assert hashlib.sha256(vector).hexdigest() == value["sha256"]
path = here / "source/tests/safebox/vault/test_authenticated_payload.py"
old = path.read_bytes()
(out / "test-before.py").write_bytes(old)
text = old.decode()
anchor = 'PUBLIC_PAYLOAD = b"public opaque canary, not JSON"\n'
assert text.count(anchor) == 1
literal = '\n# Public deterministic full-envelope KAT; independent HMAC/exact-offset construction.\nPUBLIC_GOLDEN = bytes.fromhex(\n'
hexes = vector.hex(" ").split()
for offset in range(0, len(hexes), 24):
    literal += '    "' + " ".join(hexes[offset:offset + 24]) + ' "\n'
literal += ')\n'
text = text.replace(anchor, anchor + literal)
anchor = '    assert actual == expected\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '    assert actual == PUBLIC_GOLDEN\n')
assert text.count("(64, 109)") == 1
text = text.replace("(64, 109)", "(64, 64 + len(PUBLIC_PAYLOAD) + 16)")
path.write_bytes(text.encode())
receipt = {"command": argv, "exit": done.returncode, "network": "none", "account_mounts": False,
           "root_repo_mount": False, "candidate_import": False, "result": value,
           "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
           "test_before_sha256": hashlib.sha256(old).hexdigest(), "test_after_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
           "scope": "Adds fixed public golden and covers final body/tag byte. Original72 tests/assertions retained; test-before snapshot and old72 x64/ARM runs remain their own epoch. Reuses already completed oracle raw after builder-only length guard failure; no oracle rerun or independent AES implementation claim."}
(out / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
print(value["bytes"], value["sha256"], receipt["test_after_sha256"])
