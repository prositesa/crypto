"""Scratch (safe-box design): laptop micro-benchmark of the per-order work a ceiling guard would add.
No network, no key of the user (throwaway keys generated in memory), no file written.
Measures: Ed25519 sign, RSA-2048 PKCS1v15-SHA256 sign, HMAC-SHA256, and a representative guard check
(query parse, allow-list lookup, ~40 Decimal ops, canonical JSON + sha256 of an envelope, strict JSON
parse of a 400-byte body with duplicate-key refusal). Prints p50/p99 in microseconds.
Run: .venv/Scripts/python.exe -I bench_gate.py
"""
import hashlib, hmac, json, statistics, time
from decimal import Decimal, Context, ROUND_DOWN
from urllib.parse import parse_qsl
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes

def timeit(fn, n):
    out = []
    for _ in range(n):
        t = time.perf_counter_ns(); fn(); out.append((time.perf_counter_ns() - t) / 1000)
    out.sort()
    return round(out[len(out)//2], 1), round(out[int(len(out)*0.99)], 1)

payload = b"symbol=BTCUSDT&side=BUY&type=LIMIT&timeInForce=IOC&quantity=0.002&price=81300.0&newClientOrderId=entL0012345678901234567890ABCDEF&selfTradePreventionMode=EXPIRE_TAKER&recvWindow=3000&timestamp=1792000000000"
ed = Ed25519PrivateKey.generate()
rk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
sec = b"x" * 32
CTX = Context(prec=34, rounding=ROUND_DOWN)
ALLOW = {("POST", "fapi.binance.com", "/fapi/v1/order"), ("DELETE", "fapi.binance.com", "/fapi/v1/order")}
body = json.dumps({"category": "linear", "symbol": "BTCUSDT", "side": "Buy", "orderType": "Limit", "qty": "0.002", "price": "81300.0", "timeInForce": "IOC", "orderLinkId": "entL0012345678901234567890ABCDEF", "reduceOnly": False, "smpType": "CancelTaker"}).encode()

def no_dup(pairs):
    d = {}
    for k, v in pairs:
        if k in d: raise ValueError("dup")
        d[k] = v
    return d

def guard_check():
    q = dict(parse_qsl(payload.decode(), strict_parsing=True))
    assert ("POST", "fapi.binance.com", "/fapi/v1/order") in ALLOW
    b = json.loads(body, object_pairs_hook=no_dup)
    qty = Decimal(q["quantity"]); px = Decimal(q["price"]); stop = Decimal("80100.0")
    E = Decimal("212.37"); fee = Decimal("0.0005"); slip = Decimal("0.002")
    per = CTX.add(CTX.subtract(px, stop), CTX.add(CTX.multiply(px, fee), CTX.multiply(stop, CTX.add(fee, slip))))
    loss = CTX.multiply(qty, per)
    cap = CTX.multiply(Decimal("0.10"), E)
    openrisk = Decimal(0)
    for i in range(10):
        openrisk = CTX.add(openrisk, CTX.multiply(Decimal("0.001"), Decimal("1200.5")))
    head = CTX.subtract(CTX.multiply(Decimal("0.20"), E), Decimal("3.1"))
    d = CTX.divide(CTX.subtract(px, stop), px)
    lev_bound = CTX.divide(Decimal(1), CTX.add(CTX.multiply(Decimal(3), d), Decimal("0.005")))
    ok = loss <= cap and CTX.add(openrisk, loss) <= head and Decimal(20) <= lev_bound
    env = {"ti": "ti_ABC", "auth": "arm_XYZ", "stop": str(stop), "px": str(px), "qty": str(qty), "ok": ok}
    hashlib.sha256(json.dumps(env, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return ok

N = 5000
print("ed25519_sign_us p50,p99", timeit(lambda: ed.sign(payload), N))
print("rsa2048_sign_us p50,p99", timeit(lambda: rk.sign(payload, padding.PKCS1v15(), hashes.SHA256()), 1000))
print("hmac_sha256_us p50,p99", timeit(lambda: hmac.new(sec, payload, hashlib.sha256).hexdigest(), N))
print("guard_check_us p50,p99", timeit(guard_check, N))
