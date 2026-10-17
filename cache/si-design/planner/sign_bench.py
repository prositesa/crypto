"""Planner check: signing and HMAC cost on the laptop (throwaway in-memory keys, no network)."""
import hashlib, hmac, json, statistics, sys, time
from decimal import Decimal, getcontext
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa, padding
from cryptography.hazmat.primitives import hashes

msg = b"symbol=BTCUSDT&side=BUY&type=LIMIT&timeInForce=GTC&quantity=0.002&price=60000.1&newClientOrderId=entL00ABCDEFGHJKMNPQRSTVWXYZ0123&timestamp=1797000000000&recvWindow=3000"

def bench(fn, n):
    t = []
    for _ in range(n):
        a = time.perf_counter_ns(); fn(); t.append(time.perf_counter_ns() - a)
    t.sort()
    return t[len(t)//2] / 1000, t[int(len(t)*0.99)] / 1000

ed = ed25519.Ed25519PrivateKey.generate()
rk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
sec = b"x" * 32
getcontext().prec = 34

def guard_like():
    d = json.loads('{"venue":"BINANCE","segment":"USDM","endpoint":"order.new","params":{"symbol":"BTCUSDT","side":"BUY","type":"LIMIT","quantity":"0.002","price":"60000.1"},"declared_stop":"59000","E":"1000.5"}')
    p = Decimal(d["params"]["price"]); s = Decimal(d["declared_stop"]); q = Decimal(d["params"]["quantity"]); e = Decimal(d["E"])
    f = Decimal("0.0006"); a = Decimal("0.002")
    u = abs(p - s) + f * (p + s) + a * s
    w = q * u
    ok = w <= Decimal("0.10") * e
    dd = abs(p - s) / p
    lev = int(Decimal(1) / (4 * dd + Decimal("0.005")))
    for _ in range(8):
        w = w + q * u - q * u
    hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return ok, lev

res = {
    "python": sys.version.split()[0],
    "ed25519_us_p50_p99": bench(lambda: ed.sign(msg), 5000),
    "rsa2048_pkcs1v15_sha256_us_p50_p99": bench(lambda: rk.sign(msg, padding.PKCS1v15(), hashes.SHA256()), 1000),
    "hmac_sha256_us_p50_p99": bench(lambda: hmac.new(sec, msg, hashlib.sha256).hexdigest(), 5000),
    "hmac_sha512_over_sha256_us_p50_p99": bench(lambda: hmac.new(sec, hashlib.sha256(msg).digest(), hashlib.sha512).digest(), 5000),
    "guard_like_us_p50_p99": bench(guard_like, 5000),
}
print(json.dumps(res, indent=1))
