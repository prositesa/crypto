from pathlib import Path

p = Path("src/trader_safebox/gate/bench.py")
s = p.read_text(encoding="utf-8")
old = s[s.index("def _own_id(number: int) -> str:") : s.index("def _frame(")]
new = '''def _own_id(number: int) -> str:
    tail = ""
    value = number
    for _ in range(26):
        tail = _ID_TAIL[value % 32] + tail
        value //= 32
    return "clsL01" + tail


def _close(number: int) -> wire.WriteRequest:
    """A Binance reduce-only MARKET close (provably risk-reducing for the SI5 guard stub)."""
    client_id = _own_id(number)
    params = {
        "symbol": "BTCUSDT", "side": "SELL", "type": "MARKET", "quantity": "1",
        "reduceOnly": "true", "newClientOrderId": client_id,
        "selfTradePreventionMode": "EXPIRE_MAKER",
    }  # fmt: skip
    return wire.WriteRequest(
        request_id=f"B{number}",
        venue=Venue.BINANCE,
        segment="USD_M",
        endpoint_id="BN-UM-ORDER-NEW",
        params=params,
        client_id=client_id,
        intent_id=None,
        envelope=None,
    )


'''
s = s.replace(old, new)
s = s.replace(
    '_ID_TAIL: Final = "0123456789ABCDEFGHJKMNPQRS"',
    '_ID_TAIL: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"',
)
a = s.index("class _Keys:")
b = s.index("    def send(\n", a)
s = s[:a] + '''class _SignOnly:
    """Sign as the senders do (HMAC), every second write also with Ed25519 (the cost of an
    Ed25519 venue), and answer at once: the venue's round trip is not the gate's."""

    def __init__(self) -> None:
        self._key = HmacSigningKey(Secret(b"bench-binance-secret"), "BENCHKEY", None)
        self._nonces = Nonces()
        self._ed25519 = Ed25519PrivateKey.generate()
        self._count = 0

    def ready(self, venue: Venue) -> bool:
        return venue is Venue.BINANCE

''' + s[b:]
old = '''        del protect
        key = self._keys.key(venue)
        if key is None:
            raise RuntimeError("bench key missing")
        signed = sign_request(venue, request, key, basis_ms=sign_basis_ms, nonces=self._nonces)
        if venue is Venue.BINANCE:
            self._ed25519.sign(repr(signed).encode())
        return Delivered(200, {}, b'{"status":"NEW"}')'''
new = '''        del protect
        signed = sign_request(
            venue, request, self._key, basis_ms=sign_basis_ms, nonces=self._nonces
        )
        self._count += 1
        if self._count % 2 == 0:
            self._ed25519.sign(signed.query.encode() + signed.body)
        return Delivered(200, {}, b'{"status":"NEW"}')'''
assert old in s
s = s.replace(old, new)
s = s.replace("    for venue in (Venue.BINANCE, Venue.OKX):\n", "    for venue in (Venue.BINANCE,):\n")
a = s.index("class _Unlimited(RateBook):")
b = s.index("def main(", a)
s = s[:a] + '''class _Unlimited(RateBook):
    """G13 is not what the bench measures: its buckets would stop a 3,000-write burst."""

    def check(
        self,
        row_id: str,
        cost: int,
        *,
        drawer: Drawer,
        risk_increasing: bool,
        now_ms: int,
        pool: tuple[str, tuple[Bucket, ...]] | None = None,
    ) -> tuple[GuardCode | None, int | None]:
        del row_id, cost, drawer, risk_increasing, now_ms, pool
        return None, None


''' + s[b:]
s = s.replace(
    "from trader_safebox.gate.weight import RateBook, WeightBook\n",
    "from trader_safebox.codes import GuardCode\n"
    "from trader_safebox.gate.weight import Bucket, Drawer, RateBook, WeightBook\n",
)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
