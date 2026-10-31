from pathlib import Path
import ast
import hashlib
import json

HERE=Path(__file__).resolve().parent
names=['src/trader_safebox/gate/websock.py','tests/safebox/gate/test_websock.py']
claim=json.loads((HERE/'CLAIM.json').read_text(encoding='utf-8'))
def sha(data):return hashlib.sha256(data).hexdigest()
for name in names:assert sha((HERE/'before'/name).read_bytes())==claim['before_CAS'][name]
source=(HERE/'before'/names[0]).read_text(encoding='utf-8')
old='''def bybit_auth(key: VenueKey, *, expires_ms: int) -> str:
    api_key, expires, signature = wsauth.bybit(key, expires_ms=expires_ms)
    return _dump({"op": "auth", "args": [api_key, int(expires), signature]})


def okx_login(key: HmacSigningKey, *, timestamp_s: int) -> str:
    api_key, passphrase, stamp, signature = wsauth.okx(key, timestamp_s=timestamp_s)
    fields = {"apiKey": api_key, "passphrase": passphrase, "timestamp": stamp, "sign": signature}
    return _dump({"op": "login", "args": [fields]})
'''
new='''def _bybit_auth(key: VenueKey, *, expires_ms: int) -> tuple[str, tuple[str, ...]]:
    api_key, expires, signature = wsauth.bybit(key, expires_ms=expires_ms)
    frame = _dump({"op": "auth", "args": [api_key, int(expires), signature]})
    return frame, tuple(value for value in (api_key, signature) if value)


def bybit_auth(key: VenueKey, *, expires_ms: int) -> str:
    return _bybit_auth(key, expires_ms=expires_ms)[0]


def _okx_login(key: HmacSigningKey, *, timestamp_s: int) -> tuple[str, tuple[str, ...]]:
    api_key, passphrase, stamp, signature = wsauth.okx(key, timestamp_s=timestamp_s)
    fields = {"apiKey": api_key, "passphrase": passphrase, "timestamp": stamp, "sign": signature}
    return _dump({"op": "login", "args": [fields]}), tuple(
        value for value in (api_key, passphrase, signature) if value
    )


def okx_login(key: HmacSigningKey, *, timestamp_s: int) -> str:
    return _okx_login(key, timestamp_s=timestamp_s)[0]
'''
assert source.count(old)==1;source=source.replace(old,new)
anchor='''    def _inbound(self, text: str, listen: ListenKey | None, secrets: tuple[str, ...]) -> None:
'''
helper='''    @staticmethod
    def _has_secret(text: str, listen: ListenKey | None, secrets: tuple[str, ...]) -> bool:
        """Check original bytes and decoded strings, including duplicate JSON fields.

        Only session authentication values are held here, never signing keys. Keeping
        object pairs preserves even an overwritten value that a downstream parser may
        interpret differently. Malformed private data cannot prove it is secret-free.
        """
        def found(value: str) -> bool:
            return (listen is not None and listen.found_in(value)) or any(
                secret in value for secret in secrets
            )

        if found(text):
            return True
        if listen is None and not secrets:
            return False
        try:
            value: object = json.loads(text, object_pairs_hook=list, parse_constant=_refuse)
        except (ValueError, RecursionError):
            return True
        pending = [value]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                if found(item):
                    return True
            elif isinstance(item, (list, tuple)):
                pending.extend(item)
        return False

'''
assert source.count(anchor)==1;source=source.replace(anchor,helper+anchor)
old='if (listen is not None and listen.found_in(text)) or any(s in text for s in secrets):'
assert source.count(old)==1;source=source.replace(old,'if self._has_secret(text, listen, secrets):')
old='''            self._send(session, bybit_auth(key, expires_ms=self._stamp_ms() + AUTH_EXPIRY_MS))
            self._await(session, lambda doc: doc.get("op") == "auth" and doc.get("success") is True)
            return ()'''
new='''            frame, secrets = _bybit_auth(key, expires_ms=self._stamp_ms() + AUTH_EXPIRY_MS)
            self._send(session, frame)
            self._await(session, lambda doc: doc.get("op") == "auth" and doc.get("success") is True)
            return secrets'''
assert source.count(old)==1;source=source.replace(old,new)
old='''            self._send(session, okx_login(key, timestamp_s=self._stamp_ms() // _MS_PER_S))
            self._await(session, lambda doc: doc.get("event") == "login" and doc.get("code") == "0")
            return ()'''
new='''            frame, secrets = _okx_login(key, timestamp_s=self._stamp_ms() // _MS_PER_S)
            self._send(session, frame)
            self._await(session, lambda doc: doc.get("event") == "login" and doc.get("code") == "0")
            return secrets'''
assert source.count(old)==1;source=source.replace(old,new)
test=(HERE/'before'/names[1]).read_text(encoding='utf-8')
test+='''

@pytest.mark.parametrize(
    ("segment", "field"),
    [
        ("BYBIT_LINEAR", "apiKey"),
        ("BYBIT_LINEAR", "sign"),
        (OKX_SWAP, "apiKey"),
        (OKX_SWAP, "passphrase"),
        (OKX_SWAP, "sign"),
        (OKX_BUSINESS, "apiKey"),
        (OKX_BUSINESS, "passphrase"),
        (OKX_BUSINESS, "sign"),
    ],
)
@pytest.mark.parametrize("encoded", [False, True])
def test_actual_sent_authentication_echo_is_withheld_with_gap_before_next_event(
    certs: Certs, relay: Relay, segment: str, field: str, encoded: bool
) -> None:
    """Synthetic TLS venue echoes the actual captured auth, not a regenerated signature."""
    spec = spec_of(segment)
    ws = WsFake(certs, spec.venue)
    collected = Collected(relay.attach(spec.venue))
    stop, thread = running(session(certs, spec, ws, relay))
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))
        collected.items.clear()
        auth = json.loads(ws.received[0])
        value = (
            auth["args"][0 if field == "apiKey" else 2]
            if spec.venue is Venue.BYBIT
            else auth["args"][0][field]
        )
        assert type(value) is str
        assert value
        base = (
            {"topic": "order"}
            if spec.venue is Venue.BYBIT
            else {"arg": {"channel": "orders"}}
        )
        echo = json.dumps({**base, "data": [{"note": value}]})
        if encoded:
            escaped = "".join("\\\\u" + format(ord(char), "04x") for char in value)
            echo = echo.replace(json.dumps(value), '"' + escaped + '"')
            assert value not in echo
            assert json.loads(echo)["data"][0]["note"] == value
        ws.push(echo)
        event = json.dumps({**base, "data": []})
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [None, event]
        assert echo not in collected.items
        assert thread.is_alive()
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert not thread.is_alive()
'''
for name,text in zip(names,[source,test],strict=True):
    ast.parse(text)
    path=HERE/'files'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf-8',newline='\n')
print(json.dumps({name:sha((HERE/'files'/name).read_bytes()) for name in names}),flush=True)
