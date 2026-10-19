import sys, base64, hashlib
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")
from decimal import Decimal
from trader_domain.canonical_json import canonical_bytes, content_id, crockford_base32
from trader_domain.brain_ids import *
from trader_domain.brain_catalog import ProviderId, Role
c = cycle_id_of(1792000800000)
e = episode_id_of(c, "BTCUSDT")
d = decision_id_of(e)
p = prediction_id_of(c, "BTCUSDT", ProviderId.CLAUDE_CLI, "claude-sonnet-4-5", Role.FORECASTER)
l = label_id_of(p, 3600, 1)
ld = label_id_of(d, 14400, 1)
r = request_id_of(c, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0)
r2 = request_id_of(e, Role.BULL, ProviderId.AGY_CLI, 1, round_no=2)
for name, v in [("cycle", c), ("episode", e), ("decision", d), ("prediction", p), ("label", l), ("label_d", ld), ("request", r), ("request2", r2)]:
    print(name, v)
sha = hashlib.sha256(b"pack").hexdigest()
print("pack", sha, pack_ref_of(sha))
sample = {"z": [Decimal("1.50"), Decimal("-0.000"), Decimal("1E+2"), Decimal("0.00012300"), Decimal("-12.5")], "a": {"\u00e9": "\u03a9\u20ac\U0001F600", "b": None, "c": True, "d": -7, "f": False}, "m": (Role.BULL, ProviderId.AGY_CLI), "q": "\"\\n\t\x01/"}
print(canonical_bytes(sample))
print(hashlib.sha256(canonical_bytes(sample)).hexdigest())
table = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", "0123456789ABCDEFGHJKMNPQRSTVWXYZ")
dig = hashlib.sha256(b'{"boundary_exch_ms":1792000800000,"v":1}').digest()
print(base64.b32encode(dig).decode().rstrip("=").translate(table) == crockford_base32(dig))
print("cyc_" + crockford_base32(dig)[:26] == c)
print(crockford_base32(b"\x00"), crockford_base32(b"\xff"), crockford_base32(b"\xff\xff\xff\xff\xff"), crockford_base32(b""))
