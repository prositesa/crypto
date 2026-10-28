import base64, hashlib, json, os, platform, shutil, ssl, subprocess, tempfile
from pathlib import Path
from urllib.parse import quote
INPUTS = json.loads(__PINNED_INPUT_JSON__)
openssl = shutil.which("openssl")
assert openssl, "OPENSSL_NOT_INSTALLED_IN_PINNED_IMAGE"
records = []
def checked(args):
    command = [openssl, *map(str, args)]
    done = subprocess.run(command, capture_output=True)
    record = {"command": command, "exit": done.returncode, "stdout": done.stdout.decode("utf-8", "backslashreplace"), "stderr": done.stderr.decode("utf-8", "backslashreplace")}
    records.append(record)
    assert done.returncode == 0, record
    return done.stdout
version = checked(["version", "-a"]).decode("utf-8")
# These bytes are only public test fixtures; no account or application file is mounted/read.
seed = bytes.fromhex(INPUTS["public_fixture"]["ed25519_seed_hex"])
ed_private = bytes.fromhex("302e020100300506032b657004220420") + seed
ed_public_known = bytes.fromhex("302a300506032b6570032100d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
rsa_private = base64.b64decode(INPUTS["public_fixture"]["rsa_pkcs8_der_b64"], validate=True)
assert hashlib.sha256(rsa_private).hexdigest() == INPUTS["public_fixture"]["rsa_pkcs8_der_sha256"]
# DER parsing only for an independent public RSA verification: no private exponent is used.
def tlv(data, pos=0):
    tag = data[pos]; size = data[pos + 1]; at = pos + 2
    if size & 128:
        count = size & 127
        size = int.from_bytes(data[at:at + count], "big"); at += count
    end = at + size
    assert end <= len(data)
    return tag, data[at:end], end
with tempfile.TemporaryDirectory(prefix="public-si4-kat-", dir="/tmp") as temp:
    root = Path(temp)
    key_inputs = {"ED25519": ed_private, "RSA_2048": rsa_private}
    keys = {}; publics = {}; fixtures = {}
    for algorithm, data in key_inputs.items():
        key = root / (algorithm + "-PUBLIC-DEMO.der"); key.write_bytes(data); os.chmod(key, 0o600)
        public = root / (algorithm + "-public.der")
        checked(["pkey", "-inform", "DER", "-in", key, "-pubout", "-outform", "DER", "-out", public])
        spki = public.read_bytes()
        if algorithm == "ED25519": assert spki == ed_public_known, "RFC8032_PUBLIC_KEY_MISMATCH"
        keys[algorithm] = key; publics[algorithm] = public
        fixtures[algorithm] = {"private_public_test_der_sha256": hashlib.sha256(data).hexdigest(), "public_spki_der_sha256": hashlib.sha256(spki).hexdigest(), "public_spki_der_b64": base64.b64encode(spki).decode("ascii"), "origin": "RFC8032 test1 public seed" if algorithm == "ED25519" else "Official Binance public demo key blob c22093af4ea9f387206714b654bc70f031a36a0f"}
    tag, body, end = tlv(publics["RSA_2048"].read_bytes()); assert tag == 48
    _, _, at = tlv(body); tag, bits, end = tlv(body, at); assert tag == 3 and bits[0] == 0
    tag, rsa_body, end = tlv(bits[1:]); assert tag == 48
    tag, modulus_bytes, at = tlv(rsa_body); assert tag == 2
    tag, exponent_bytes, end = tlv(rsa_body, at); assert tag == 2
    modulus = int.from_bytes(modulus_bytes, "big"); exponent = int.from_bytes(exponent_bytes, "big")
    assert modulus.bit_length() == 2048 and exponent == 65537
    fixtures["RSA_2048"]["public_modulus_bits"] = modulus.bit_length()
    fixtures["RSA_2048"]["public_exponent"] = exponent
    vectors = []
    for case in INPUTS["cases"]:
        algorithm = case["algorithm"]; payload = case["payload"].encode("ascii")
        assert hashlib.sha256(payload).hexdigest() == case["payload_sha256"]
        message = root / (case["id"] + ".payload"); signature = root / (case["id"] + ".signature")
        message.write_bytes(payload)
        if algorithm == "ED25519":
            checked(["pkeyutl", "-sign", "-rawin", "-inkey", keys[algorithm], "-keyform", "DER", "-in", message, "-out", signature])
            checked(["pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", publics[algorithm], "-keyform", "DER", "-in", message, "-sigfile", signature])
        else:
            checked(["dgst", "-sha256", "-keyform", "DER", "-sign", keys[algorithm], "-out", signature, message])
            checked(["dgst", "-sha256", "-keyform", "DER", "-verify", publics[algorithm], "-signature", signature, message])
        raw = signature.read_bytes(); assert len(raw) == case["raw_signature_bytes"]
        independent_rfc8017 = None
        if algorithm == "RSA_2048":
            digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(payload).digest()
            expected_em = b"\x00\x01" + b"\xff" * (256 - len(digest_info) - 3) + b"\x00" + digest_info
            recovered = pow(int.from_bytes(raw, "big"), exponent, modulus).to_bytes(256, "big")
            assert recovered == expected_em, "INDEPENDENT_RFC8017_PUBLIC_VERIFICATION_FAILED"
            independent_rfc8017 = True
        b64 = base64.b64encode(raw).decode("ascii")
        vectors.append({"id": case["id"], "algorithm": algorithm, "payload": case["payload"], "payload_sha256": hashlib.sha256(payload).hexdigest(), "payload_bytes": len(payload), "raw_signature_hex": raw.hex(), "raw_signature_bytes": len(raw), "signature_base64": b64, "signature_percent_encoded": quote(b64, safe=""), "signature_sha256": hashlib.sha256(raw).hexdigest(), "openssl_public_verify": True, "independent_rfc8017_public_math_verify": independent_rfc8017})
result = {"status": "INDEPENDENT_OPENSSL_REFERENCE_VERIFIED", "python": platform.python_version(), "platform": platform.system(), "machine": platform.machine(), "openssl_path": openssl, "openssl_binary_sha256": hashlib.sha256(Path(openssl).read_bytes()).hexdigest(), "openssl_version": version, "python_ssl_version": ssl.OPENSSL_VERSION, "public_fixtures": fixtures, "vectors": vectors, "commands": records, "production_or_vendor_code_imported": False, "network": "none; no mounts; readonly container and ephemeral public tmpfs only", "qualification": "DOC-field/preimage conformance with explicit public API_ID substitution, independently computed literals; NOT vendor-published signature answers", "real_credentials_or_API_calls": 0}
print(json.dumps(result, indent=2))
