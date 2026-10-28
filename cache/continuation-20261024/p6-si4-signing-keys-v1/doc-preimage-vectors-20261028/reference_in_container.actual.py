import base64, hashlib, json, os, platform, shutil, ssl, subprocess, tempfile
from pathlib import Path
from urllib.parse import quote
INPUTS = json.loads('{\n  "status": "STATIC_PREPARED_REFERENCE_VALUES_PENDING_NATIVE_HOLD",\n  "source": "ba54513426968aab4110aeb83439f4b324127268",\n  "branch_claim": "6e2d0ca831e7f14b1cd2b6dce3cbf7814e927c3b",\n  "public_fixture": {\n    "rsa_url": "https://github.com/binance/binance-signature-examples/blob/master/python/private_key.pem",\n    "rsa_git_blob": "c22093af4ea9f387206714b654bc70f031a36a0f",\n    "classification": "Deliberately public vendor demonstration fixture only; not an account or user credential. Never contact an exchange with it.",\n    "ed25519_origin": "RFC8032 test1, existing tests/safebox/vault/test_keys.py SEED/PRIVATE_DER/PUBLIC_DER",\n    "ed25519_seed_hex": "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",\n    "rsa_pkcs8_der_b64": "MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQDPrfWMr2yqxJgJcIyA5TDFpZBlB9E3RMbbEcPZijmPDiciZjuRiD1Q6oQzi1MFGTZ523HwSXe9XG3RNQaLCjxi+VkLsvCoxzgurkWXoQr0VHJyEDxnyRaCzTyvvHQgt0LKCWfqalYNz0uedoxnYnde3DH/tFFXX0/rTkJyK6LpOyKOAqE0G7OhuQWkLvlUO8mqwtGNqdrtOgzvkTN5rhb5VeWB4JGWDcAYFb9CQI9wD7/JJU1XQGIOJEY3L/PjGLcjDEiROt57/RS3i6OVTiAgDcgA405tNLgS326hfbEchI5tKeOxqrFYVfvOK8+4o+rrUBnMhrBg0tJv1feQKeAnAgMBAAECggEAUdB8PZIWQyfzpTRbhaPElPhmbAaqWxWTKVZUS2zyw/KVZC3WJb0AOtJIhm3KpOWL2nGi70BiFY1GDfbPvxKnO25zr/IscLEa5vjsnZFp2VszQtA2m8RSQ/FKiQi6zvCjNSiDcYu2nvYdGi4lnczirdIdOFj2+m6n81D/SC78nNhjP/JLbSPFw+XOfVqOVelXHw7XGtMH9dgFjWDdB317HcJjZyPDahpQQ7s6PcecDwuvQucs+Hi4sAWiHOiwKusx3sT/NL5Og/jAvC5aMy1QswWFnPr90T3qFE4MN1GZszzXDmDkWaGaRwuwdpi/ocIZF3R9XX3m+WOVdEZRfzzcEQKBgQDt11achN666/j1kgQMxPdzo06eUUZb/JUtEXz8hU+AzRsN/eso/47pjaPq7nrXFYE4aEx7Je2I9S52Y+b/SLrctuza25VOxvqIpDynlvM/Iatg9WuTEIuOk7gkBFanDNjDjZDKFuDYSEfN+sX+UakFT7cm+xu12PWR8HlZmFZL5QKBgQDfiRrC8zADSIE74uFBJ5K88t6cwrktqdPH9QT69j+VpRXssyUoCfR4/zchKbEyTwSASvL1saJR14Opmvn6Le+0DKq+EV7Z1UM6svVIzd9pWWMhRh9G83CC5Krx9Ie+34QHNRxBf+rya5if/aBCDtBFedRGbR6Le8MByvrpT5hzGwKBgQCU2+QPjnHA2BQ3zq3OODEQJTP9jqzUwd+0F2/8tIsv+C9osHXQcTLHJqljTuN/XqxD27OSmAh1Yc80tg5L1P9vSOYxjKGEbrE7eF+mHKod5zrWMoSjxQUztWzYzgZWA4pfymjGs08Czypx1vS42e9JrbzaHuwXArWgI7wvwVKxqQKBgQCSByIZav7Zljr+oUdf5fdBQjPVGowYXZJBVTpMrCN7od4BxEIotuAjTy53lqHwaJhbKxsvED0m0/BqExjsq6ek6oV8JyLckSobJZ+BUSR60O8mZIW4Nv4wNCvMZl9rfN7mSnbL/0G/3jRViD1yCfVa/ayD2XMT0eThvfVOBzZjMwKBgB5jasP9TcDAyaEKta+g6glTM0MKUWfhZzYRbvDXdnatjjMEdixWm9aXwc0Nw+aN0KkdLBwvnDiVMtX+Xl2nBU2Gxxe3H8qrvkoi8zmzh3VWpqzfB+L3sXAq+6VNNYLEFLBR6D2u4DD86FvY+DsUmiJlY6JEKpSxvkrS04XrbvHk",\n    "rsa_pkcs8_der_sha256": "4b66093dff5923150526f2a1e0a044edd817dc439a22797835f0f046813088a7",\n    "rsa_pem_sha256": "c261c4f5242aaeb752784eed4ce0f7cf1245a28684dabbefbe2678eec44c901f"\n  },\n  "api_id": {\n    "value": "Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1x",\n    "origin": "Existing tests.safebox.sign.API_ID public synthetic64-char fixture. Bybit DOC10-char masked placeholder cannot pass retained native16-char minimum; substitution explicit, validator unchanged."\n  },\n  "cases": [\n    {\n      "id": "binance-ed25519-rest",\n      "algorithm": "ED25519",\n      "label": "binance",\n      "method": "POST",\n      "path": "/api/v3/order",\n      "query": "",\n      "body": "symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2",\n      "timestamp_ms": 1668481559918,\n      "recv_window_ms": 5000,\n      "payload": "symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2&recvWindow=5000&timestamp=1668481559918",\n      "expected_signature": "PENDING_INDEPENDENT_OPENSSL_LITERAL",\n      "raw_signature_bytes": 64,\n      "payload_sha256": "269b18df8e822238bb56c1dea3e1f67b53ec966eeb9d7786feb3d357b6be1273",\n      "payload_bytes": 112\n    },\n    {\n      "id": "binance-rsa2048-rest",\n      "algorithm": "RSA_2048",\n      "label": "binance",\n      "method": "POST",\n      "path": "/api/v3/order",\n      "query": "",\n      "body": "symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2",\n      "timestamp_ms": 1668481559918,\n      "recv_window_ms": 5000,\n      "payload": "symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2&recvWindow=5000&timestamp=1668481559918",\n      "expected_signature": "PENDING_INDEPENDENT_OPENSSL_LITERAL",\n      "raw_signature_bytes": 256,\n      "payload_sha256": "269b18df8e822238bb56c1dea3e1f67b53ec966eeb9d7786feb3d357b6be1273",\n      "payload_bytes": 112\n    },\n    {\n      "id": "bybit-rsa-get",\n      "algorithm": "RSA_2048",\n      "label": "bybit",\n      "method": "GET",\n      "path": "/v5/order/realtime",\n      "query": "category=option&symbol=BTC-29JUL22-25000-C",\n      "body": "",\n      "timestamp_ms": 1658384314791,\n      "recv_window_ms": 5000,\n      "payload": "1658384314791Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1x5000category=option&symbol=BTC-29JUL22-25000-C",\n      "expected_signature": "PENDING_INDEPENDENT_OPENSSL_LITERAL",\n      "raw_signature_bytes": 256,\n      "payload_sha256": "99b22952baa72bead442d248fef1bb0facfa781f4f1a7ddab3665f0845167bb1",\n      "payload_bytes": 123\n    },\n    {\n      "id": "bybit-rsa-post",\n      "algorithm": "RSA_2048",\n      "label": "bybit",\n      "method": "POST",\n      "path": "/v5/order/create",\n      "query": "",\n      "body": "{\\"category\\": \\"option\\"}",\n      "timestamp_ms": 1658385579423,\n      "recv_window_ms": 5000,\n      "payload": "1658385579423Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1x5000{\\"category\\": \\"option\\"}",\n      "expected_signature": "PENDING_INDEPENDENT_OPENSSL_LITERAL",\n      "raw_signature_bytes": 256,\n      "payload_sha256": "1d3b4e256f6e73d59c4340e78a15e489eb9743bf3cf02876c03bdbd05e8c8d73",\n      "payload_bytes": 103\n    },\n    {\n      "id": "bybit-rsa-websocket-auth",\n      "algorithm": "RSA_2048",\n      "label": "bybit",\n      "expires_ms": 1700000000123,\n      "payload": "GET/realtime1700000000123",\n      "official_source": "https://github.com/bybit-exchange/api-usage-examples/blob/master/V5_demo/wss_demo/python/ws_private_rsa_demo.py",\n      "official_blob": "ab99b5081726416b06bcfda59a6d848f8173708c",\n      "expected_signature": "PENDING_INDEPENDENT_OPENSSL_LITERAL",\n      "raw_signature_bytes": 256,\n      "payload_sha256": "c7848ed87e4c4d6c13c799118c130942540dce3ee6552ade3ad96f49a72aafd7",\n      "payload_bytes": 25\n    }\n  ],\n  "oracle_policy": "No production-derived expected values. OpenSSL reference signing HOLD; no Docker/pytest/actual signing now. Pending fields are not accepted test values or source edits.",\n  "next": "After ROOT idle release, record independent tool/image/version, commands, fixture/public fingerprints, payload hashes, raw/base64/wire signatures and verification; then render append-only test candidate and sole MANIFEST hash.",\n  "changes": {\n    "production": 0,\n    "tracked_tests": 0,\n    "manifest": 0,\n    "signing_or_native": 0\n  }\n}')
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
